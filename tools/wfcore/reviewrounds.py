"""Version-bound, read-only independent reviews followed by scoped executor fixes.

These records are workflow evidence, not a security sandbox or proof of independence.
The executor must actually delegate; a main-agent self-review is never independent.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .packagefreeze import _safe_path, _sha256, expected_files
from .readiness import atomic_json, reader_inputs
from .authorhandoff import require_current

SCOPES = {
    "manuscript": ("M", "manuscript_human_reviewed", "NO_FURTHER_REVIEW", "07_manuscript/human_review.md"),
    "package": ("P", "submission_package_user_confirmed", "OK", "08_submission/package_human_review.md"),
}
ROOT = ".wf/review_rounds"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def inputs(project: Path, scope: str, *, protocol_context: bool | None = None, early_context: bool | None = None) -> dict[str, str]:
    if scope == "manuscript":
        if protocol_context is None:
            protocol_context = (latest(project, scope) or {}).get("schema_version", 1) >= 5
        files = reader_inputs(project, protocol_context=protocol_context)
        for rel in ("06_refs/refs.bib", "06_refs/refs.ris"):
            if (project / rel).is_file():
                files[rel] = _sha256(project / rel)
        if early_context is None: early_context=bool((latest(project,scope) or {}).get("early_science_context"))
        if early_context:
            from . import earlyreview
            problems=earlyreview.verify(project)
            if problems: raise ValueError("Current scientific review context required: "+"; ".join(problems))
            early=json.loads((project/earlyreview.RECORD).read_text(encoding="utf-8"))
            for rel in (earlyreview.RECORD,early["report"]["path"]):
                files[rel]=_sha256(_safe_path(project,rel)[1])
            from . import readerfirst
            if readerfirst.enabled(project):
                comparator = readerfirst.closest(project)
                files[comparator["fulltext"]] = comparator["sha256"].upper()
        from .benchmarkmetrics import current_rules
        if current_rules(project):
            from .benchmark import acceptance_files, acceptance_rel
            for rel in acceptance_files(project, "science") | {acceptance_rel("science"), ".wf/benchmark_science_lock.json"}:
                if rel not in files:
                    files[rel] = _sha256(_safe_path(project,rel)[1])
        return dict(sorted(files.items()))
    if scope != "package":
        raise ValueError("unknown review scope")
    files = expected_files(project)
    for rel in ("08_submission/bundle/manifest.json", "08_submission/target_journal.json",
                "08_submission/guidelines_extract.md", "08_submission/submission_requirements.json",
                "08_submission/docx_style.json"):
        path = project / rel
        if path.is_file():
            files[rel] = path
    from .journalcontext import enabled,current,CONTEXT
    if enabled(project):
        context=current(project);files[CONTEXT]=project/CONTEXT
        for source in context["sources"].values():
            for field in ("raw","text"): files[source[field]]=project/source[field]
    return {rel: _sha256(path) for rel, path in sorted(files.items())}


def latest(project: Path, scope: str) -> dict | None:
    path = project / ROOT / f"{scope}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def save(project: Path, record: dict) -> None:
    atomic_json(project / ROOT / f"{record['id']}.json", record)
    atomic_json(project / ROOT / f"{record['scope']}.json", record)


def changed(before: dict, after: dict) -> list[str]:
    return sorted(rel for rel in set(before) | set(after) if before.get(rel) != after.get(rel))


def input_drift(project: Path, before: dict, after: dict, containers: dict | None = None) -> list[str]:
    from .presentationdelta import covered
    from .determinism import content_sha256
    result = []
    for rel in changed(before, after):
        if rel not in before or rel not in after:
            result.append(rel); continue
        if containers and rel in containers and content_sha256(project / rel) == containers[rel]: continue
        if not covered(project, rel, before[rel], after[rel]): result.append(rel)
    return result


def start(project: Path, scope: str, *, delta: bool | None = None, author_only: bool | None = None, executor_id=None) -> dict:
    previous = latest(project, scope)
    from .state import State,version_tuple
    version=str(State(project).load().data.get("pipeline_version","0"))
    pin=str(State(project).load().data.get("engine_pin") or version)
    from . import draftquality as quality
    strict = scope == "manuscript" and quality.current_rules(project)
    if strict and not quality.normal(executor_id):
        raise ValueError("Record the actual --executor-id for independent manuscript assessment")
    if author_only is None: author_only=scope=="package" and version_tuple(pin)>=(1,29,0)
    if author_only and scope!="package": raise ValueError("Author-only presentation applies only to the package; manuscript independent review remains required")
    if delta is None: delta=bool(previous)
    if previous and (not previous.get("closed_at") or not previous.get("user_decision")):
        raise ValueError("finish this review round and obtain its user answer before starting another")
    early_context=scope=="manuscript" and version_tuple(pin)>=(1,29,0)
    current = inputs(project, scope, protocol_context=version_tuple(version)>=(1,21,0),early_context=early_context)
    selection = dict(current)
    differences = changed(previous.get("after", {}), current) if previous else list(current)
    mode = "full"
    if delta and differences and previous and previous.get("report") and (previous.get("user_decision") or {}).get("value") != "abandoned":
        # Deletions are retained explicitly. Unknown dependencies widen to a full review.
        from .dependencies import closure
        try:
            affected = set(closure(project, differences)) | set(differences)
            selection = {rel: digest for rel, digest in current.items() if rel in affected}
            mode = "delta"
        except (OSError, ValueError, TypeError, KeyError):
            mode = "full (dependency uncertainty)"
    # Journal switches remove only the active package pointer, keeping historical Pxxx
    # records immutable. Never restart at P001 and overwrite the previous journal's review.
    prefix=SCOPES[scope][0]
    prior=[int(p.stem[1:]) for p in (project/ROOT).glob(prefix+"[0-9][0-9][0-9].json")]
    number=max([int(previous["id"][1:]) if previous else 0,*prior])+1
    record = {"schema_version": 5 if version_tuple(version)>=(1,21,0) else 4 if version_tuple(version)>=(1,19,0) else 3 if version_tuple(version)>=(1,16,0) else 2, "id": f"{SCOPES[scope][0]}{number:03d}", "scope": scope,
              "started_at": now(), "mode": mode, "before": current,
              "reviewed_artifacts": selection, "changed_since_previous": differences,
              "deleted_since_previous": [rel for rel in differences if rel not in current],
              "previous_round": previous["id"] if previous else None,
              "report": None, "closed_at": None, "after": {}, "changes": [], "kept": [],
              "user_decision": None}
    if strict:
        record.update(schema_version=7, executor_id=executor_id, assessment_task=quality.assignment(project))
        if mode == "delta":
            selection[quality.MASTER] = current[quality.MASTER]
            record["reader_task"] = readerfirst_task(project, current, differences)
    if author_only:
        record.update(review_kind="author_package",schema_version=6,mode="author presentation",
                      presented_artifacts=current,findings=[],reports=[])
    if early_context: record["early_science_context"]=True
    if scope=="manuscript" and version_tuple(pin)>=(1,39,0):
        record["preapproval_required"] = True
        record["revision_at_start"] = max((int(p.stem[1:]) for p in (project/".wf/revisions").glob("R*.json")
                                           if p.stem[1:].isdigit()), default=0)
    if (scope=="manuscript" and version_tuple(pin)>=(1,35,0) and mode!="delta"
            and "07_manuscript/full_manuscript.md" in selection):
        record["clinical_reading_required"]=True
        if version_tuple(pin)>=(1,36,0):
            from . import readerfirst
            record["reader_task"]=readerfirst.assignment(project,current)
            if version_tuple(pin) >= (1,38,0):
                record["maturity_required"] = True
    record["report_destination"]=f".wf/review_inbox/{record['id']}.md"
    if record["schema_version"] >= 5:
        from .reviewguard import snapshot
        record["reading_guard"] = snapshot(project)
    if author_only:
        # Present the real destinations before asking the author to edit or confirm.
        notes = _package_notes(project)
        if notes:
            lines = [f"# Package author review {record['id']}", "", "作者审阅中，尚未确认。", "",
                     *[f"- {rel}" for rel in current], "", *notes]
            _write_summary(project/SCOPES[scope][3], lines)
    save(project, record)
    # Old approval cannot silently release a newly opened round, even with identical files.
    from .state import State
    if (project / ".wf/state.json").is_file():
        state = State(project).load()
        state.data.get("decisions", {}).pop(SCOPES[scope][1], None)
        state.save()
    return record


def readerfirst_task(project, current, differences):
    from .readerfirst import assignment
    return assignment(project, current, set(differences))


def restart(project: Path, scope: str, why: str, *, executor_id=None) -> dict:
    record = latest(project, scope)
    if not record or len(why.strip()) < 8:
        raise ValueError("restart requires an existing round and a specific recovery reason")
    if (record.get("user_decision") or {}).get("value") == "no_further_review":
        raise ValueError("Preserve the approved review. Use a scoped correction for new changes")
    if record.get("schema_version") == 7:
        executor_id = executor_id or record["executor_id"]
    record["closed_at"] = record.get("closed_at") or now()
    record["user_decision"] = {"value": "abandoned", "words": why, "at": now()}
    record["recovery_reason"] = why
    save(project, record)
    return start(project, scope, executor_id=executor_id)


def prepare_revalidation(project: Path, scope: str) -> dict:
    record = latest(project, scope)
    if not record or record.get("closed_at") or not record.get("report"):
        raise ValueError("Prepare revalidation only after the original report and scoped corrections")
    from .reviewguard import snapshot
    current = inputs(project, scope)
    record["revalidation_request"] = {"inputs": current, "reading_guard": snapshot(project)}
    if record.get("schema_version") == 7:
        from .draftquality import assignment
        differences = changed(record.get("reviewed_after", record["before"]), current)
        record["revalidation_request"].update(assessment_task=assignment(project),
            reader_task=readerfirst_task(project, current, differences), changed=differences,
            report_destination=f".wf/review_inbox/{record['id']}.review{len(record['reports'])+1}.md")
    save(project, record)
    return record


def verify_clinical_reading(project,bodies,require_intro=False):
    """Anchor the existing clinical critique to the manuscript, without scoring judgment."""
    from .manuscript_scope import chapters
    text=(project/"07_manuscript/full_manuscript.md").read_text(encoding="utf-8")
    normalize=lambda s: " ".join(s.split())
    discussion=[normalize(text[content:end]) for h,_,content,end in chapters(text) if h=="discussion"]
    critique=bodies.get("Reader comprehension","")
    quotes=re.findall(r'["“「]([^"”」\n]+)["”」]',critique)
    if not any(normalize(q) in passage and len(normalize(q).split())>=4
               for passage in discussion for q in quotes):
        raise ValueError("Reader comprehension needs a quoted passage from the actual Discussion and a clinical interpretation")
    if require_intro:
        intro=[normalize(text[content:end]) for h,_,content,end in chapters(text) if h=="introduction"]
        if not any(normalize(q) in passage and len(normalize(q).split())>=4
                   for passage in intro for q in quotes if not any(normalize(q) in d for d in discussion)):
            raise ValueError("Quote a distinct current Introduction passage in Reader comprehension and assess the clinical need and gap")
    if normalize(critique)==normalize(bodies.get("Medical presentation","")):
        raise ValueError("Give display-specific clinical findings separately from the argument critique")


def attach(project: Path, scope: str, report: Path, *, revalidation: bool = False) -> dict:
    record = latest(project, scope)
    if record and record.get("review_kind")=="author_package":
        raise ValueError("This is an author package checkpoint, not an independent report; request an explicit independent round instead")
    if not record or record.get("closed_at") or (record.get("report") and not revalidation):
        raise ValueError("an open round without an attached report is required")
    current = inputs(project, scope)
    if record.get("schema_version", 1) >= 5:
        from .reviewguard import verify
        request = record.get("revalidation_request") if revalidation else {
            "inputs": record["before"], "reading_guard": record.get("reading_guard")}
        if not request or request.get("inputs") != current or not isinstance(request.get("reading_guard"), dict):
            raise ValueError("Prepare the current independent reading inputs before attaching this report")
        verify(project, request["reading_guard"])
    if not revalidation and current != record["before"]:
        raise ValueError("inputs changed while the independent reviewer was reading; restore or restart explicitly")
    if not revalidation:
        for copy in record.get("reader_copies", {}).values():
            if _sha256(_safe_path(project, copy["path"])[1]) != copy["sha256"]:
                raise ValueError("reviewer text copy changed during reading; regenerate and restart this review")
    text = report.read_text(encoding="utf-8")
    metadata = [json.loads(block) for block in re.findall(r"```json\s*\n(.*?)\n```", text, re.S)]
    evidence = [item for item in metadata if isinstance(item, dict) and "reviewed_artifacts" in item]
    selection = current if revalidation else record["reviewed_artifacts"]
    if len(evidence) != 1 or evidence[0]["reviewed_artifacts"] != selection:
        raise ValueError("review report must bind the exact selected input hashes")
    headings = ("Reader comprehension", "Medical presentation") if scope == "manuscript" else (
        "Reader comprehension", "Editorial screening and low-level errors", "Guideline compliance")
    if scope=="package" and record.get("schema_version",1)>=4:
        headings+=("Medical presentation",)
    from .reviewfindings import sections
    bodies=sections(text)
    if record.get("clinical_reading_required") and not revalidation:
        from . import readerfirst
        verify_clinical_reading(project, bodies,require_intro=bool(record.get("reader_task")))
        readerfirst.verify(record.get("reader_task"),evidence[0],project)
        if record.get("maturity_required"):
            from .maturity import verify_critique
            verify_critique(project, bodies, record["reader_task"])
    for heading in headings:
        if len(bodies.get(heading, "")) < 80:
            raise ValueError(f"review needs substantive {heading} findings")
    strict = record.get("schema_version") == 7
    if strict:
        from . import draftquality as quality, readerfirst
        review_request = record["revalidation_request"] if revalidation else record
        if report.resolve() != _safe_path(project, review_request["report_destination"])[1].resolve():
            raise ValueError("Use the assigned report_destination or ingest the exact saved reply")
        if revalidation or not record.get("clinical_reading_required"):
            readerfirst.verify(review_request.get("reader_task"), evidence[0], project)
        task = review_request["assessment_task"]
        if quality.objections(project) != task["objections"]:
            raise ValueError("Author quality feedback changed during reading")
    if record.get("schema_version",1)>=3:
        from .reviewfindings import catalogue
        catalogue(text, evidence[0], headings, strict=strict,
                  previous=record.get("findings",[]) if revalidation else (), reviewed=selection)
    if strict:
        verdict = quality.verify_assessment(project, record, task, evidence[0], bodies, selection)
    history = record.setdefault("reports", [])
    relative = f"{ROOT}/{record['id']}.review{len(history) + 1}.md"
    destination = project / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8")
    record["report"] = {"path": relative, "sha256": _sha256(destination), "attached_at": now()}
    history.append(record["report"])
    incoming=evidence[0].get("findings", [])
    if strict:
        from .state import State
        record.update(assessment_task=task, verdict=verdict, reviewer=evidence[0]["reviewer"])
        record["report"]["verdict"] = verdict
        for row in incoming:
            record.setdefault("finding_origins", {})[row["id"]] = {
                "sha256": selection[row["file"]], "attached_at": record["report"]["attached_at"]}
        if not revalidation:
            _write_summary(project/quality.PUBLISHED, [text])
        State(project).load().record_decision("independent_publishability", verdict,
            f"Independent manuscript review {record['id']} at {relative}, {record['report']['sha256']}")
    if revalidation and record.get("schema_version",1)>=3:
        merged={r["id"]:r for r in record.get("findings",[])}
        merged.update({r["id"]:r for r in incoming}); incoming=list(merged.values())
    record["findings"] = incoming
    if revalidation:
        record["reviewed_after"] = current
        record["reviewed_artifacts"] = selection
        record.pop("revalidation_request", None)
    save(project, record)
    return record


def _author_package_checks(project):
    from .packagecontent import verify_baseline
    from .submissionqc import verify
    from .benchmark import verify_acceptance
    from .journalcontext import guard
    guard(project)
    ok,problems,_=verify_baseline(project)
    problems=([] if ok else problems)+verify(project)+verify_acceptance(project,"journal",final=True)
    if problems: raise ValueError("Package executor QA remains incomplete: "+"; ".join(problems[:5]))


def _close_author_package(project,record,changes,kept,unresolved):
    if record.get("closed_at") or record.get("report") or kept or unresolved:
        raise ValueError("Close an open author checkpoint only after objective defects are resolved; do not invent an independent report or waive findings")
    state=json.loads((project/".wf/state.json").read_text(encoding="utf-8"))
    if state.get("active_revision_round"): raise ValueError("Complete scoped source corrections and their real checks first")
    if any(len(row)!=2 or not all(str(x).strip() for x in row) for row in changes):
        raise ValueError("Each actual changed file needs its concrete correction reason")
    _author_package_checks(project)
    current=inputs(project,"package")
    missing=set(changed(record["before"],current))-{row[0] for row in changes}
    if missing: raise ValueError("Record each changed/removed upload or context: "+", ".join(sorted(missing)))
    from .determinism import content_sha256
    record.update(after=current,closed_at=now(),changes=changes,kept=[],unresolved=0,
                  container_inputs={rel:content_sha256(project/rel) for rel in current})
    summary(project,record);save(project,record)
    return record


def preapproval(project):
    """Run the real S19 checks before asking the author. No simulated approval or freeze."""
    from dataclasses import replace
    from . import registry, gates
    from .state import State
    state = State(project).load()
    if state.current != "S19_human_review":
        raise ValueError("Present a scientific draft for approval only at S19")
    from .draftquality import require_draft
    require_draft(project, latest(project, "manuscript"), closing=True)
    pipeline = registry.load(state.config())
    stage = pipeline.stage(state.current)
    # The human summary is emitted by close itself, before the real reply.
    deferred = {"outputs_exist", "md_sections", "review_round_approved", "scientific_master_frozen"}
    ready = replace(stage, gate=[spec for spec in stage.gate if spec["check"] not in deferred])
    failures = [r for r in gates.run_stage(pipeline,state,project,ready,reuse=True,record=True) if r.blocking]
    if failures:
        raise ValueError("S19 before author confirmation: " + " | ".join(f"{r.check}: {r.detail}" for r in failures))


def close(project: Path, scope: str, changes: list, kept: list, unresolved: int = 0, author_decisions: dict | None = None, resolutions: dict | None = None) -> dict:
    record = latest(project, scope)
    if scope=="package": require_current(project)
    if record and scope=="package" and record.get("review_kind")=="author_package":
        return _close_author_package(project,record,changes,kept,unresolved)
    if not record or record.get("closed_at") or not record.get("report"):
        raise ValueError("attach the actual independent report before closing an open round")
    report = record["report"]
    if _sha256(project / report["path"]) != report["sha256"]:
        raise ValueError("independent report drifted")
    state_path = project / ".wf/state.json"
    if state_path.is_file() and json.loads(state_path.read_text(encoding="utf-8")).get("active_revision_round"):
        raise ValueError("complete the scoped source revision and its real checks first")
    if unresolved < 0:
        raise ValueError("unresolved defect count cannot be negative")
    for entries in (changes, kept):
        if any(len(entry) != 2 or not all(str(value).strip() for value in entry) for entry in entries):
            raise ValueError("every change or unadopted finding needs a location/ID and concrete reason")
    current = inputs(project, scope)
    if record.get("schema_version",1)>=3:
        from .reviewfindings import close as close_findings
        resolutions=close_findings(record,current,changes,kept,resolutions,project)
    findings={r.get("id"):r for r in record.get("findings",[])}
    author_decisions=dict(author_decisions or {})
    for key,reason in kept:
        finding=findings.get(key,{})
        # Unknown/untyped findings cannot be self-dismissed as personal preferences.
        if finding.get("category")=="preference" and finding.get("affects_science") is False:
            continue
        decision=(author_decisions or {}).get(key,{})
        if decision.get("reuse_from"):
            from .reviewdecisions import reuse
            decision=reuse(project,{**record,"after":current},finding,decision)
            author_decisions[key]=decision
        if (decision.get("report_sha256")!=report["sha256"] or decision.get("inputs")!=current
                or len(str(decision.get("author_words","")))<8 or len(str(decision.get("rationale","")))<20):
            raise ValueError(f"{key}: numerical/grouping/conclusion-strength or untyped findings require correction or actual version-bound author adjudication, not executor preference")
    missing = set(changed(record["before"], current)) - {entry[0] for entry in changes}
    if missing:
        raise ValueError("record each changed/removed review artifact: " + ", ".join(sorted(missing)))
    from .determinism import content_sha256
    if scope=="manuscript" and record.get("preapproval_required"):
        if unresolved and record.get("schema_version") == 7:
            raise ValueError("Working draft. Resolve all required corrections before author handoff")
        preapproval(project)
        if inputs(project,scope) != current:
            raise ValueError("Review sources changed during preapproval checks")
        # Keep exact words in their original batch. Never recast a reviewer or executor as the author.
        record["author_feedback"] = []
        for path in sorted((project/".wf/revisions").glob("R*.json")):
            if not path.stem[1:].isdigit() or int(path.stem[1:]) <= record.get("revision_at_start",0):
                continue
            batch = json.loads(path.read_text(encoding="utf-8"))
            if batch.get("review_stage") != "S19_human_review" or batch.get("status") != "complete":
                continue
            for i, item in enumerate(batch.get("feedback_updates",[])):
                if item.get("feedback_origin") == "author":
                    record["author_feedback"].append(f"{path.stem}.json / feedback_updates[{i}]")
    record.update(after=current, closed_at=now(), changes=changes, kept=kept, unresolved=unresolved, author_decisions=author_decisions or {}, finding_resolutions=resolutions or {},
                  container_inputs={rel: content_sha256(project / rel) for rel in current})
    summary(project, record)
    save(project, record)
    return record


def decide(project: Path, scope: str, answer: str, words: str) -> dict:
    from .argtext import intact
    intact(words)
    record = latest(project, scope)
    if not record or not record.get("closed_at"):
        raise ValueError("a closed round awaiting the actual user answer is required")
    if answer not in {"another_round", "no_further_review"} or len(words.strip()) < 2:
        raise ValueError("preserve the explicit user answer; generic continuation is not approval")
    if answer == "no_further_review" and words.strip() != "我确认这一版":
        raise ValueError("Ask for exactly 我确认这一版, referring to this displayed round and current files; do not infer approval from phrasing")
    current = inputs(project, scope)
    if input_drift(project, record["after"], current, record.get("container_inputs")):
        raise ValueError("review files/context changed after closure; do not reuse this approval")
    if answer == "no_further_review" and record.get("unresolved"):
        raise ValueError("unresolved objective defects/user-owned facts prevent approval; preferences may be kept with reasons")
    if scope=="manuscript" and answer=="no_further_review":
        from .draftquality import require_draft
        require_draft(project, record, current=current)
    if scope=="package" and answer=="no_further_review":
        require_current(project)
    existing = record.get("user_decision")
    if scope == "manuscript" and answer == "no_further_review" and not existing and record.get("author_copy"):
        from .reviewexport import verify_author_copy
        verify_author_copy(project, record)
    if existing:
        if existing.get("value") != answer or existing.get("words") != words:
            raise ValueError("An existing author answer cannot be replaced; start the correct review round")
    else:
        record["user_decision"] = {"value": answer, "words": words, "at": now()}
    # Publish the summary first. A failed write leaves the same round retryable.
    # If a later write failed, retry this same answer without a second decision.
    summary(project,record)
    if not existing:
        save(project,record)
    if (latest(project,scope)!=record or
            json.loads((project/ROOT/f"{record['id']}.json").read_text(encoding="utf-8"))!=record):
        raise ValueError("Review records changed; cannot confirm")
    if answer == "no_further_review":
        from .state import State
        state = State(project).load()
        key,value = SCOPES[scope][1:3]
        prior=state.decision(key) or {}
        why=f"{record['id']}: Actual author statement: {words}. Acceptance binds this closed review round and its exact current files; it is not inferred from continuation."
        if prior.get("value")!=value or prior.get("rationale")!=why:
            if existing and (prior or state.data.get("active_revision_round")):
                raise ValueError("Cannot reinstate an invalidated decision during a new review")
            state.record_decision(key,value,why)
    return record


def _write_summary(path: Path, lines: list[str]) -> None:
    """Publish the human handoff before committing closed state; failure stays retryable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("\n".join(lines), encoding="utf-8")
    temporary.replace(path)


def _package_notes(project):
    from . import abbreviations, declarations
    return [line for note in (declarations.summary(project), abbreviations.summary(project)) if note
            for line in (note,"")]


def summary(project: Path, record: dict) -> None:
    scope = record["scope"]
    if record.get("review_kind")=="author_package":
        lines=[f"# Package author review {record['id']}",""]
        for heading,body in (
            ("Package presented","\n".join(f"- `{rel}`" for rel in record["after"])),
            ("User modifications","\n".join(f"- {rel}: {why}" for rel,why in record["changes"]) or "No source correction required."),
            ("Revalidation","Current executor medical/content/visual and upload checks passed. Independent final review remains pending at S25."),
            ("User confirmation",json.dumps(record.get("user_decision"),ensure_ascii=False)),
            ("Frozen package","Freeze the exact approved uploads; S25 must actually independently review that freeze.")):
            lines.extend(["## "+heading,"",body,""])
        _write_summary(project/SCOPES[scope][3], lines+_package_notes(project))
        return
    headings = ("Materials presented", "Independent verdict", "User-requested revisions", "Revalidation", "Approval to proceed") if scope == "manuscript" else (
        "Package presented", "User modifications", "Revalidation", "User confirmation", "Frozen package")
    lines = [f"# {scope.capitalize()} review {record['id']}", ""]
    content = ["\n".join(f"- `{rel}`" for rel in record["after"]),
               f"Independent report: `{record['report']['path']}`; mode: {record['mode']}",
               "\n".join(f"- Changed {rel}: {why}" for rel, why in record["changes"]) or "No source correction required.",
               "\n".join(f"- Not adopted {key}: {why}" for key, why in record["kept"]) or "No unadopted findings.",
               json.dumps(record.get("user_decision"), ensure_ascii=False)]
    if scope == "manuscript":
        if record.get("schema_version") == 7:
            verdicts = " → ".join(r["verdict"] for r in record["reports"])
            content[1] = f"独立审阅结论 {verdicts}。S12 只评估科学可行性。\n\n" + content[1]
            content[3] += "\n\n" + "\n".join(
                f"- {k} · {v['locator']} · {v['reason']} ({v['revision_round']}, {v['check']})"
                for k,v in record.get("finding_resolutions", {}).items())
            if not record.get("user_decision"):
                content[4] = "完整初稿，待作者审阅。尚未确认，未授权选刊或投稿。"
        author = record.get("author_feedback")
        if record.get("schema_version") == 7:
            from .draftquality import MASTER
            content[0] = "\n".join(f"- {rel}" for rel in record["after"] if rel == MASTER or rel in {
                "07_manuscript/supplementary_methods.md", "06_refs/refs.bib", "06_refs/refs.ris"
            } or rel.startswith(("04_tables/", "05_figures/")))
            assessment = record["assessment_task"]
            labels = {"prose":"正文论证与篇幅","references":"文献覆盖与实际引用","displays":"图表数量与临床表达"}
            signals = "、".join(labels[key] for key in assessment["signals"])
            content[1] += ("\n\n独立读者已重点核查" + signals + "。" if signals else "\n\n未发现需额外解释的数量差异。")
            if assessment["objections"]:
                content[3] += "\n\n本轮已核对的作者异议见 " + "、".join(
                    row["source"] for row in assessment["objections"].values())
        content[2] = ("Author feedback in .wf/revisions/ " + ", ".join(author) if author else
                      "No separate author request recorded in this review round.") + "\n\nExecutor corrections and reasons\n\n" + content[2]
    if scope == "package":
        content = [content[0], content[2] + "\n" + content[3],
                   f"Independent report: `{record['report']['path']}`; unresolved defects: {record.get('unresolved', 0)}",
                   content[4], "Freeze follows explicit approval; verify package_review_freeze.json before final audit."]
    # This is the concise current handoff. Complete prior rounds remain in .wf, not chat.
    for heading, body in zip(headings, content):
        lines += [f"## {heading}", "", body, ""]
    _write_summary(project / SCOPES[scope][3], lines+(_package_notes(project) if scope=="package" else []))


def approved(project: Path, scope: str) -> dict:
    if scope=="package": require_current(project)
    record = latest(project, scope)
    author=bool(record and scope=="package" and record.get("review_kind")=="author_package")
    if not record or not record.get("closed_at") or (not author and not record.get("report")) or record.get("unresolved"):
        raise ValueError("no complete independent review round")
    if author:
        if record.get("schema_version")!=6 or record.get("report") or record.get("reports") or record.get("findings"):
            raise ValueError("Author package checkpoint cannot claim an independent report/findings")
        _author_package_checks(project)
    current = inputs(project, scope)
    if scope == "manuscript":
        from .draftquality import require_draft
        require_draft(project, record, current=current)
    if (record.get("user_decision") or {}).get("value") != "no_further_review":
        raise ValueError("the user has not explicitly ended this review round")
    if input_drift(project, record["after"], current, record.get("container_inputs")):
        raise ValueError("approved review inputs/context drifted")
    if json.loads((project / ROOT / f"{record['id']}.json").read_text(encoding="utf-8")) != record:
        raise ValueError("review index and sealed round disagree")
    for report in record.get("reports", [] if author else [record["report"]]):
        if _sha256(_safe_path(project, report["path"])[1]) != report["sha256"]:
            raise ValueError("review report/history drifted")
    return record


def reader_copies(project: Path, files: dict[str, str], folder: str) -> dict:
    """Full local extracts, not substitutes for inspecting actual figures and page images."""
    from .packagecontent import visible_text
    result = {}
    for rel, digest in files.items():
        path = _safe_path(project, rel)[1]
        if _sha256(path) != digest:
            raise ValueError(f"source drifted before extraction: {rel}")
        suffix = path.suffix.lower()
        if suffix == ".docx":
            content = visible_text(path)
            import zipfile
            from xml.etree import ElementTree as ET
            with zipfile.ZipFile(path) as archive:
                for name in sorted(archive.namelist()):
                    if re.fullmatch(r"word/(header\d+|footer\d+|footnotes|endnotes)\.xml", name):
                        root = ET.fromstring(archive.read(name))
                        paragraphs = ["".join(node.text or "" for node in paragraph.iter(
                            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")) for paragraph in root.iter(
                            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p")]
                        content += "\nPart: " + name + "\n" + "\n".join(paragraphs)
        elif suffix == ".xlsx":
            from openpyxl import load_workbook
            workbook = load_workbook(path, read_only=True, data_only=False)
            try:
                content = "\n\n".join(f"Sheet: {sheet.title}\n" + "\n".join(
                    "\t".join("" if value is None else str(value) for value in row)
                    for row in sheet.iter_rows(values_only=True)) for sheet in workbook)
            finally:
                workbook.close()
        else:
            continue
        if _sha256(path) != digest:
            raise ValueError(f"source changed during extraction: {rel}")
        import hashlib
        name = hashlib.sha256(rel.encode()).hexdigest()[:16] + ".txt"
        relative = f"{folder}/{name}"
        destination = _safe_path(project, relative)[1]
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(f"Source: {rel}\nSHA-256: {digest}\n\n{content}\n", encoding="utf-8")
        result[rel] = {"path": relative, "source_sha256": digest, "sha256": _sha256(destination)}
    return result
