#!/usr/bin/env python3
"""Manage S18/S19 manuscript and S24 package subagent review rounds."""
from __future__ import annotations

import argparse
import json
import sys
from contextlib import nullcontext, redirect_stdout
from pathlib import Path

from wfcore import paths
from wfcore import reviewrounds as rounds
from wfcore.state import State


class _ArgumentError(ValueError):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        if self.machine:
            raise _ArgumentError(message)
        super().error(message)


def _arguments(argv, machine):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.machine = machine
    parser.add_argument("--json", action="store_true", help="Emit exactly one UTF-8 JSON object on stdout, including on error. Read status before retrying a failed parse.")
    parser.add_argument("command", choices=["start", "prepare-revalidation", "ingest", "attach", "close", "decide", "status", "reader-copies", "restart", "export", "present"])
    parser.add_argument("--project", type=Path)
    parser.add_argument("--executor-id", help="Actual executor identity for manuscript start/restart; never use the reviewer's identity")
    parser.add_argument("--scope", choices=list(rounds.SCOPES), required=True)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--delta",action="store_true",default=None)
    mode.add_argument("--full",action="store_true",help="explicit full reread; later rounds otherwise use actual delta")
    parser.add_argument("--independent",action="store_true",help="Explicitly request an additional independent package pre-review; final S25 review remains required")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--from-file", type=Path, help="actual saved reviewer Markdown reply; never a host state dump")
    parser.add_argument("--revalidation", action="store_true", help="attach actual post-scientific-fix independent revalidation; retains original report")
    parser.add_argument("--change", nargs=2, action="append", default=[])
    parser.add_argument("--kept", nargs=2, action="append", default=[])
    parser.add_argument("--unresolved", type=int, default=0)
    parser.add_argument("--answer", choices=["another_round", "no_further_review"])
    from wfcore.argtext import add
    add(parser,"--words")
    add(parser,"--why")
    parser.add_argument("--author-decisions",type=Path)
    parser.add_argument("--resolutions",type=Path,help="complete finding-ID disposition map for the existing review report")
    if machine and any(arg in {"-h", "--help"} for arg in argv):
        return None, parser.format_help()
    args = parser.parse_args(argv)
    if args.independent and (args.command!="start" or args.scope!="package"):
        parser.error("--independent is a package start-only request; closing author QA never creates an independent review")
    if args.executor_id is not None and args.command not in {"start", "restart"}:
        parser.error("--executor-id applies only to start or restart")
    return args, None


def _dispatch(args):
    project = (args.project or paths.project_dir()).resolve()
    state = State(project).load()
    allowed = {"S18_independent_review", "S19_human_review"} if args.scope == "manuscript" else {"S24_package_human_review"}
    if args.command not in {"status", "reader-copies"} and state.current not in allowed:
        raise ValueError("review control must run at its own review checkpoint")
    if args.scope == "manuscript" and args.command in {"close", "decide"} and state.current != "S19_human_review":
        raise ValueError("S18 only obtains the independent report; corrections/closure/user decision belong to S19")
    data = {}
    if args.command in {"start", "restart", "prepare-revalidation"}:
        if args.command == "start":
            record = rounds.start(project, args.scope, delta=False if args.full else args.delta,
                                  author_only=False if args.independent else None, executor_id=args.executor_id)
        elif args.command == "restart":
            record = rounds.restart(project, args.scope, args.why or "", executor_id=args.executor_id)
        else:
            record = rounds.prepare_revalidation(project, args.scope)
        request = record.get("revalidation_request", {})
        data = {"round": record["id"], "mode": record["mode"],
                "review_kind": record.get("review_kind", "independent"),
                "reader_copies": record.get("reader_copies", {}),
                "report_destination": request.get("report_destination", record.get("report_destination")),
                "reader_task": request.get("reader_task", record.get("reader_task")),
                "assessment_task": request.get("assessment_task", record.get("assessment_task")),
                "changed": request.get("changed", record.get("changed_since_previous")),
                "reviewed_artifacts": request.get("inputs", record["reviewed_artifacts"]),
                "deleted_since_previous": record["deleted_since_previous"]}
    elif args.command in {"attach", "ingest"}:
        if args.command == "ingest":
            if not args.from_file:
                raise ValueError("--from-file must name the actual saved reviewer reply")
            from wfcore.reviewguard import extract
            from wfcore.packagefreeze import _safe_path
            record = rounds.latest(project, args.scope)
            if not record or record.get("closed_at") or record.get("review_kind") == "author_package":
                raise ValueError("An open independent review round is required")
            request = record.get("revalidation_request") or {}
            if bool(request) != args.revalidation or bool(record.get("report")) != args.revalidation:
                raise ValueError("Check status before ingesting a reply. Use --revalidation only after prepare-revalidation.")
            body = extract(args.from_file.read_text(encoding="utf-8-sig"))
            destination = request.get("report_destination", record["report_destination"])
            args.report = _safe_path(project, destination)[1]
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(body, encoding="utf-8")
        if not args.report:
            raise ValueError("--report must name the actual independent review")
        record = rounds.attach(project, args.scope, args.report, revalidation=args.revalidation)
    elif args.command == "close":
        decisions = json.loads(args.author_decisions.read_text(encoding="utf-8-sig")) if args.author_decisions else None
        resolutions = json.loads(args.resolutions.read_text(encoding="utf-8-sig")) if args.resolutions else None
        record = rounds.close(project, args.scope, args.change, args.kept, args.unresolved, decisions, resolutions)
    elif args.command == "decide":
        if not args.answer or not args.words:
            raise ValueError("--answer and --words are required")
        record = rounds.decide(project, args.scope, args.answer, args.words)
    elif args.command == "reader-copies":
        if not args.why or len(args.why.strip()) < 8:
            raise ValueError("Extra reader copies require the actual explicit request in --why; they are not default deliverables")
        copies = rounds.reader_copies(project, rounds.inputs(project, args.scope), f".wf/review_copies/{args.scope}")
        return {"reader_copies": copies}, None
    elif args.command in {"present", "export"}:
        author = args.command == "present"
        if author and (args.scope != "manuscript" or state.current != "S19_human_review"):
            raise ValueError("Present only the closed S19 manuscript")
        if not author and (not args.words or len(args.words.strip()) < 8):
            raise ValueError("Preserve the user's explicit request for an external reviewer copy in --words")
        from wfcore.reviewexport import export
        path = export(project, args.scope, (args.why or "") if author else args.words, author=author)
        return {"path": str(path)}, None
    else:
        record = rounds.latest(project, args.scope)
        return {"record": record, "round": (record or {}).get("id")}, None
    return data or {"round": record["id"]}, f"review round {record['id']}: {args.command}; no review ZIP generated"


def _emit(machine, payload, note=None, code=0):
    if machine:
        # Use UTF-8 even with Windows pipe defaults. Never mix command chatter into stdout.
        line = json.dumps(payload, ensure_ascii=False, allow_nan=False) + "\n"
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(line.encode("utf-8"))
        else:
            sys.stdout.write(line)
        if note:
            print(note, file=sys.stderr)
    elif code:
        print(f"review round refused: {payload['error']['message']}")
    else:
        command = payload.pop("command")
        payload.pop("ok")
        if command in {"present", "export"}:
            print(payload["path"])
        elif command in {"status", "reader-copies", "start", "restart", "prepare-revalidation"}:
            output = payload.get("record") if command == "status" else payload["reader_copies"] if command == "reader-copies" else payload
            print(json.dumps(output, ensure_ascii=False, indent=2))
        if note:
            print(note)
    return code


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    try:
        with redirect_stdout(sys.stderr) if machine else nullcontext():
            args, help_text = _arguments(argv, machine)
            if help_text:
                data, note = {"command": "help", "help": help_text}, None
            else:
                data, note = _dispatch(args)
                data["command"] = args.command
        return _emit(machine, {"ok": True, **data}, note)
    except _ArgumentError as exc:
        kind, message = "invalid_arguments", str(exc)
    except SystemExit as exc:
        if not machine:
            raise
        kind, message = "state_unavailable", str(exc)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        kind, message = "review_refused", str(exc)
    except Exception as exc:
        if not machine:
            raise
        kind, message = "internal_error", f"{type(exc).__name__}: {exc}"
    return _emit(machine, {"ok": False, "error": {"code": kind, "message": message}}, code=2)


if __name__ == "__main__":
    raise SystemExit(main())
