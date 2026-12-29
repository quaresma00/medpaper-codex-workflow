#!/usr/bin/env python3
"""Prepare/attach/check the one S12 independent Original-article review."""
import argparse
import json
from pathlib import Path
from wfcore import earlyreview,paths


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("start","restart","attach","resolve","check","status"))
    parser.add_argument("--project",type=Path)
    parser.add_argument("--executor-id",help="Actual current executor identity, not a fabricated reviewer")
    parser.add_argument("--report",type=Path,help="Complete actual independent reviewer Markdown reply")
    parser.add_argument("--reconsider",action="store_true",help="Explicitly obtain a corrected independent opinion on unchanged scientific inputs; never grants GO")
    parser.add_argument("--why",help="Concrete disputed interpretation/clarification for reconsideration, >=40 characters")
    parser.add_argument("--revision-round",help="Actual completed scoped Rxxx correction, for resolve")
    parser.add_argument("--resolution",type=Path,help="JSON findings mapping plus optional hash-bound meaning_review, for resolve")
    args=parser.parse_args();project=(args.project or paths.project_dir()).resolve()
    if (args.reconsider and args.command!="start") or (args.why and args.command not in ("start","restart")):
        parser.error("Use --reconsider only on start. Use --why for reconsideration or interrupted review recovery")
    if (args.revision_round or args.resolution) and args.command!="resolve":
        parser.error("--revision-round/--resolution are resolve-only controls")
    try:
        from wfcore.engineintegrity import verify_engine
        verify_engine(Path(__file__).resolve().parents[1])
        if args.command in {"start","restart"}:
            from wfcore import maturity
            if maturity.enabled(project):
                pending = maturity.reporting_problems(project, early=True)
                if pending:
                    raise ValueError("; ".join(pending[:8]))
            record=earlyreview.start(project,args.executor_id,reconsider=args.reconsider,why=args.why,restart=args.command=="restart")
            print(json.dumps({key:record.get(key) for key in ("id","input_schema","report_destination","reader_task","reviewed_artifacts","changed_since_previous","verdict","reconsideration")},ensure_ascii=False,indent=2))
        elif args.command=="attach":
            if not args.report: raise ValueError("Supply the actual independent report")
            record=earlyreview.attach(project,args.report)
            print(json.dumps({"review":record["id"],"verdict":record["verdict"],"report":record["report"]["path"],
                              "author_notice_required":record["verdict"]!="GO","presentation_findings":[row["id"] for row in record["findings"] if row["category"]=="objective" and not row["affects_science"]]},ensure_ascii=False))
        elif args.command=="resolve":
            payload=json.loads(args.resolution.read_text(encoding="utf-8")) if args.resolution else {}
            record=earlyreview.resolve(project,args.revision_round,resolutions=payload.get("findings"),meaning_review=payload.get("meaning_review"))
            print(json.dumps({"review":record["id"],"verdict":record["verdict"],"presentation_round":args.revision_round,
                              "problems":earlyreview.verify(project)},ensure_ascii=False))
        elif args.command=="status":
            record=earlyreview.load(project,earlyreview.RECORD)
            if not record.get("report"):
                record["pending_changes"] = earlyreview.pending_changes(project,record)
            print(json.dumps({key:record.get(key) for key in ("id","verdict","marginal_analysis_value","report","pending_changes")},ensure_ascii=False))
        else:
            problems=earlyreview.verify(project)
            print(json.dumps({"ok":not problems,"problems":problems},ensure_ascii=False))
            return 2 if problems else 0
        return 0
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError) as exc: print("Early review pending: "+str(exc));return 2


if __name__=="__main__": raise SystemExit(main())
