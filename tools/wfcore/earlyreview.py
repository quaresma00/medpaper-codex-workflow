"""One source-bound scientific review before Abstract; no extra workflow stage.

Identity fields record actual delegation; they cannot manufacture or prove a host tool call.
The executor must really use a separate read-only agent and preserve its complete report.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .packagefreeze import _safe_path, _sha256
from .readiness import atomic_json, load

RECORD=".wf/early_review.json"
OWNER="S12_reconcile"
ASSEMBLY_SECTIONS = {"07_manuscript/methods.md": "Methods",
                     "07_manuscript/supplementary_methods.md": "Supplementary Methods",
                     "07_manuscript/results.md": "Results"}
HEADINGS=("Methods and validity", "Results and uncertainty", "Figures and tables",
          "Original article suitability", "Further analysis value", "Required revisions")


def enabled(project):
    from .state import State,version_tuple
    if (project/RECORD).is_file(): return True
    return version_tuple(str(State(project).load().data.get("engine_pin","0"))) >= (1,28,0)


def _declared_analysis(project):
    """Follow approved results and the bundled writer's declared producer dependencies.

    Data themselves remain under the acquisition/replay gates, not in a reader handoff.
    Incomplete legacy provenance widens the handoff instead of guessing unused helpers.
    """
    facts=load(project,"01_protocol/study_facts.json")
    roots=facts.get("result_sources")
    if not isinstance(roots,list) or not roots: return None
    roots=set(roots)
    roots.update(row.get("source") for row in facts.get("numeric_facts",{}).values() if isinstance(row,dict))
    plan=load(project,"01_protocol/artifact_plan.json")
    for group in ("main_figures","main_tables","supp_figures","supp_tables"):
        for row in plan.get(group,[]): roots.update(row.get("source_results",[]))
    roots.discard(None)
    if any(not isinstance(rel,str) or not rel.startswith("03_analysis/results/") or not rel.endswith(".json") for rel in roots):
        return None
    files=set();pending=list(roots)
    while pending:
        rel=pending.pop()
        if rel in files: continue
        _,path=_safe_path(project,rel)
        if not path.is_file(): return None
        files.add(rel)
        if not rel.startswith("03_analysis/results/"): continue
        environment=load(project,rel).get("environment",{})
        script=environment.get("script");declared=environment.get("inputs")
        if (environment.get("writer")!="medpaper-results-v1" or not isinstance(script,str)
                or not script.startswith("03_analysis/code/") or not isinstance(declared,dict) or not declared
                or not re.fullmatch(r"[0-9a-fA-F]{64}",str(environment.get("script_sha256","")))
                or any(not isinstance(key,str) or not re.fullmatch(r"[0-9a-fA-F]{64}",str(value)) for key,value in declared.items())):
            return None
        pending.append(script)
        # Original/private records are not documents for a manuscript reader. Their
        # receipt hashes are already bound by this result and the acquisition manifest;
        # real acquisition/replay checks still validate them independently.
        pending.extend(key for key in declared if not key.startswith(("02_data/","data:")))
    return files


def _new_input_schema(project):
    return "declared-results-v2" if _declared_analysis(project) is not None else "legacy-directory-v1"


def inputs(project, *, schema=None):
    """Actual scientific artifacts only; neither Abstract nor full manuscript is needed."""
    files={"01_protocol/protocol_final.md","01_protocol/analysis_contract.json",
           "01_protocol/study_facts.json","01_protocol/artifact_plan.json",
           "01_protocol/artifact_benchmark.md","07_manuscript/methods.md",
           "07_manuscript/results.md","05_figures/legends.md","04_tables/table_captions.md"}
    # Discussion notes and the aggregate claim-binding file gain writing-only
    # material later; they are not scientific dependencies of this early review.
    for rel in ("01_protocol/protocol_v1.md","01_protocol/protocol_diff.md",
                "07_manuscript/supplementary_methods.md","02_data/acquisition_manifest.json"):
        if (project/rel).is_file(): files.add(rel)
    if schema is None:
        previous=load(project,RECORD) if (project/RECORD).is_file() else None
        schema=previous.get("input_schema","legacy-directory-v1") if previous else _new_input_schema(project)
    if schema=="declared-results-v2":
        declared=_declared_analysis(project)
        if declared is None: raise ValueError("Declared early-review analysis provenance is incomplete; restore true producers/inputs, never silently shrink review coverage")
        files.update(declared)
    elif schema=="legacy-directory-v1":
        for pattern in ("03_analysis/code/**/*","03_analysis/results/*.json"):
            files.update(p.relative_to(project).as_posix() for p in project.glob(pattern)
                         if p.is_file() and "__pycache__" not in p.parts and p.suffix not in {".pyc",".log",".tmp"})
    else: raise ValueError("Unknown early-review input schema")
    if not any(p.startswith("03_analysis/code/") for p in files) or not any(p.startswith("03_analysis/results/") for p in files):
        raise ValueError("Early scientific review needs the executed analysis code and actual result JSONs")
    plan=load(project,"01_protocol/artifact_plan.json")
    review_path=project/"01_protocol/display_review.json"
    rendered=load(project,"01_protocol/display_review.json").get("final_reviews",{}) if review_path.is_file() else {}
    for group in ("main_figures","main_tables","supp_figures","supp_tables"):
        for row in plan.get(group,[]):
            rel=row.get("file","")
            if not rel: raise ValueError("Every planned display needs an actual rendered file for independent reading")
            files.add(rel)
            for field in ("script","pdf","preview"):
                if row.get(field) and _safe_path(project,row[field])[1].is_file(): files.add(row[field])
            observed=rendered.get(row.get("id"),{})
            preview=observed.get("rendered_preview")
            if preview:
                preview_rel,path=_safe_path(project,preview)
                if (observed.get("reviewed_file")!=rel or not path.is_file()
                        or observed.get("rendered_sha256")!=_sha256(path)):
                    raise ValueError("Production reading preview is missing/stale for "+str(row.get("id")))
                files.add(preview_rel)
    from .benchmark import dossier
    files.update(row["fulltext"] for row in dossier(project)["comparators"])
    result={}
    for rel in sorted(files):
        rel,path=_safe_path(project,rel)
        if not path.is_file(): raise ValueError("Early-review source missing: "+rel)
        result[rel]=_sha256(path)
    return result


def _owner(project, *, assembly=False):
    from .state import State
    from .revision import permits
    state=State(project).load()
    if state.current == OWNER or permits(project, OWNER):
        return False
    if (assembly and state.current == "S17_assemble" and not state.data.get("active_revision_round")
            and not (project/"07_manuscript/scientific_master_freeze.json").exists()):
        return True
    raise ValueError("Prepare/attach early scientific review at S12 or its scoped owner correction; do not rewind stages")


def current_policy(project):
    from .state import State, version_tuple
    return version_tuple(str(State(project).load().data.get("engine_pin", "0"))) >= (1,39,0)


def pending_changes(project, record):
    """Identify both input drift and collateral changes without moving any project files."""
    from .reviewguard import differences, snapshot
    now = snapshot(project)
    inputs_before = record["reviewed_artifacts"]
    before = record["reading_guard"]
    selected = {p: now[p] for p in inputs_before if p in now}
    for rel in inputs_before.keys() - before.keys():
        path = _safe_path(project,rel)[1]
        if path.is_file():
            selected[rel] = _sha256(path)
    failure = None
    try:
        selected = inputs(project, schema=record.get("input_schema","legacy-directory-v1"))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        failure = str(exc) or type(exc).__name__  # Never accept an unreadable selection.
    other = (now.keys() | before.keys()) - selected.keys() - inputs_before.keys()
    return {key: value for key, value in {
        "input_error": failure,
        "review_inputs": differences(inputs_before, selected),
        "protected_only": differences({p: before[p] for p in other if p in before},
                                      {p: now[p] for p in other if p in now})
    }.items() if value}


def start(project,executor_id, *, reconsider=False, why=None, restart=False):
    assembly = _owner(project, assembly=True)
    if not isinstance(executor_id,str) or not executor_id.strip(): raise ValueError("Record the actual executor identity before delegating")
    if type(reconsider) is not bool: raise ValueError("Reconsideration must be an explicit boolean request")
    if restart and reconsider:
        raise ValueError("Restart an interrupted reading separately from reconsidering an attached opinion")
    if why and not reconsider and not restart: raise ValueError("Use --reconsider with --why only for an explicit independent opinion reconsideration")
    modern = current_policy(project)
    if modern:
        note = _safe_path(project,"07_manuscript/reconciliation.md")[1]
        if not note.is_file() or not note.read_text(encoding="utf-8").strip():
            raise ValueError("Complete 07_manuscript/reconciliation.md before independent reading")
    current=inputs(project)
    previous=load(project,RECORD) if (project/RECORD).is_file() else None
    interrupted = None
    if restart:
        if not previous or previous.get("report") or not str(why or "").strip():
            raise ValueError("Restart only a pending review with a specific recovery reason")
        changed = pending_changes(project, previous)
        previous_report = _safe_path(project, previous["report_destination"])[1]
        if not changed and previous_report.is_file():
            from .reviewguard import extract
            try:
                report_evidence(extract(previous_report.read_text(encoding="utf-8")),previous,project)
            except (ValueError,KeyError,TypeError,IndexError,AttributeError) as exc:
                changed["unaccepted_report"] = str(exc)[:300] or "Invalid report"
        if not changed:
            raise ValueError("No drift. Resume the existing pending review or attach the valid report")
        if assembly and (not previous.get("assembly_delta") or any(
                rel not in ASSEMBLY_SECTIONS or rel not in current or rel not in previous["reviewed_artifacts"]
                for paths in changed.get("review_inputs",{}).values() for rel in paths)):
            raise ValueError("A changed scientific input outside the original S17 scope needs its actual owner")
        interrupted = {"id": previous["id"], "reason": why.strip(), "changes": changed,
                       "status":"stale_unaccepted", "at":datetime.now(timezone.utc).isoformat()}
        if previous_report.is_file():
            interrupted.update(path=previous["report_destination"],sha256=_sha256(previous_report))
    elif modern and previous and not previous.get("report"):
        drift = pending_changes(project, previous)
        if drift:
            raise ValueError("Pending reading has drifted. Preserve the files and use early_review.py restart --why. "
                             + json.dumps(drift,ensure_ascii=False)[:900])
    if assembly and not restart:
        if not previous or reconsider:
            raise ValueError("S17 permits only a focused follow-up to an existing scientific review")
        if not previous.get("report"):
            if previous.get("assembly_delta") and previous["reviewed_artifacts"] == current:
                return previous
            raise ValueError("Preserve the pending independent review and its inputs")
        prior = previous["report"]
        report = _safe_path(project, prior["path"])[1]
        if _sha256(report) != prior["sha256"]:
            raise ValueError("The original independent review changed")
        _check_previous_reports(project, previous)
        evidence = report_evidence(report.read_text(encoding="utf-8"), previous)
        if evidence["verdict"] != "GO" and not (previous.get("assembly_delta") and evidence["verdict"] == "REVISE"):
            raise ValueError("Assembly cannot substitute for an independent scientific GO")
        drift = _drift(project, previous, current)
        if any(rel not in ASSEMBLY_SECTIONS or rel not in current or rel not in previous["reviewed_artifacts"]
               for rel in drift):
            raise ValueError("Only existing Methods, supplementary Methods and Results prose can receive S17 delta review")
    reconsideration=None
    if reconsider:
        if not isinstance(why,str) or len(why.strip())<40 or not re.search(r"[A-Za-z\u4e00-\u9fff]",why):
            raise ValueError("Explicit reconsideration needs a concrete --why (>=40 characters): identify the disputed reading or author/source clarification")
        if not previous or not previous.get("report"):
            raise ValueError("Reconsider an attached independent opinion only; resume the pending/first actual review normally")
        if _drift(project,previous,current):
            raise ValueError("Scientific inputs changed; use ordinary start for focused scientific revalidation, not same-input reconsideration")
        old_path=_safe_path(project,previous["report"]["path"])[1]
        if not old_path.is_file() or _sha256(old_path)!=previous["report"]["sha256"]:
            raise ValueError("Prior independent report is missing/changed; preserve its actual identity before reconsidering")
        report_evidence(old_path.read_text(encoding="utf-8"),previous)
        reconsideration={"reason":why.strip(),"previous_review":previous["id"],"previous_report":dict(previous["report"]),
                         "basis":"Same scientific inputs; a new actual independent opinion is required, not an executor override"}
    if not restart and not reconsider and previous and (previous.get("reviewed_artifacts")==current or (previous.get("report") and not _drift(project,previous,current))):
        # Both pending handoffs and completed unchanged reviews are resumed, not reissued.
        return previous
    schema=previous.get("input_schema","legacy-directory-v1") if reconsider or assembly else _new_input_schema(project)
    current=inputs(project,schema=schema)
    from .reviewguard import snapshot
    from .determinism import content_sha256
    number=int(previous.get("sequence",0))+1 if previous else 1
    if modern and restart:
        occupied=[int(p.stem[1:]) for p in (project/".wf/review_inbox").glob("E*.md")
                  if p.stem[1:].isdigit()]
        number=max([number,*[i+1 for i in occupied]])
    record={"early_review_version":1,"input_schema":schema,"finding_contract_version":2,"sequence":number,"id":f"E{number:03d}",
            "executor_id":executor_id,"prepared_at":datetime.now(timezone.utc).isoformat(),
            "reviewed_artifacts":current,"reading_guard":snapshot(project),
            "container_content":{rel:content_sha256(project/rel) for rel in current if Path(rel).suffix.lower() in {".xlsx",".docx"}},
            "report_destination":f".wf/review_inbox/E{number:03d}.md","report":None,
            "changed_since_previous":[rel for rel in set(current)|set(previous.get("reviewed_artifacts",{}))
                                      if current.get(rel)!=previous["reviewed_artifacts"].get(rel)] if previous else list(current),
            "previous_review":previous.get("id") if previous else None}
    from .presentationdelta import snapshot as presentation_snapshot
    record["presentation_baseline"]=presentation_snapshot(project,current)
    if modern and (project/record["report_destination"]).exists():
        raise ValueError("The new review destination already exists. Preserve the existing report")
    if previous and previous.get("interrupted_readings"):
        record["interrupted_readings"] = previous["interrupted_readings"]
    if interrupted:
        record["interrupted_readings"] = [*record.get("interrupted_readings", []), interrupted]
        if (project/record["report_destination"]).exists():
            raise ValueError("The new review destination already exists. Preserve the old report")
        for key in ("assembly_delta", "earlier_reports", "reconsideration"):
            if key in previous:
                record[key] = previous[key]
        record["changed_since_previous"] = sorted(set(previous["changed_since_previous"]) |
                                                set(record["changed_since_previous"]))
    if assembly and not restart:
        if (project/record["report_destination"]).exists():
            raise ValueError("The next S17 review destination already exists. Preserve the original report")
        record["assembly_delta"] = dict(prior)
        record["earlier_reports"] = _previous_reports(previous)
        record["changed_since_previous"] = drift
    if reconsideration:
        if (project/record["report_destination"]).exists():
            raise ValueError("The next independent report path already exists; preserve/reconcile it rather than overwrite review history")
        record["reconsideration"]=reconsideration
    from .benchmark import plan_hash,dossier
    record["benchmark_plan_hash"]=plan_hash(dossier(project))
    from . import readerfirst
    if readerfirst.enabled(project):
        changed = set(record["changed_since_previous"]) if previous and previous.get("report") and not reconsider else None
        record["reader_task"] = readerfirst.assignment(project,current,changed)
    from .revision import guard_outputs
    guard_outputs(project,[project/RECORD])
    atomic_json(project/RECORD,record)
    return record


def report_evidence(text,record,project=None):
    from .reviewfindings import sections,catalogue
    blocks=[json.loads(block) for block in re.findall(r"```json\s*\n(.*?)\n```",text,re.S)]
    selected=[r for r in blocks if isinstance(r,dict) and r.get("early_review_version")==1]
    if len(selected)!=1: raise ValueError("The actual early-review report needs one early_review_version=1 evidence block")
    evidence=selected[0]
    if evidence.get("review_id")!=record["id"] or evidence.get("reviewed_artifacts")!=record["reviewed_artifacts"]:
        raise ValueError("Independent early report must identify the exact current scientific input version")
    reviewer=evidence.get("reviewer",{})
    if (not isinstance(reviewer,dict) or reviewer.get("role")!="independent_subagent"
            or not isinstance(reviewer.get("agent_id"),str) or not reviewer["agent_id"].strip()
            or reviewer["agent_id"]==record["executor_id"]
            or reviewer["agent_id"].casefold() in {"main","executor","primary","self","simulation"}):
        raise ValueError("Use an actual independent subagent, never executor self-review or a typed simulation")
    if evidence.get("verdict") not in {"GO","REVISE","NO_GO"} or evidence.get("article_type")!="original_article":
        raise ValueError("Judge SCIE Original article suitability explicitly with GO, REVISE or NO_GO")
    if evidence.get("marginal_analysis_value") not in {"material","low","none"}:
        raise ValueError("Independently assess whether further analysis can materially change publication prospects")
    bodies=sections(text)
    if any(len(bodies.get(title,"").strip())<40 for title in HEADINGS):
        raise ValueError("Review actual methods, results, figures/tables, Original article suitability, further-analysis value and required corrections in prose")
    findings=catalogue(text,evidence,HEADINGS)
    from . import readerfirst
    readerfirst.verify(record.get("reader_task"),evidence,project)
    scientific=lambda row: row.get("affects_science") or row.get("category") in {"numbers","grouping","conclusion_strength"}
    incompatible=any(scientific(row) for row in findings) if record.get("finding_contract_version",1)>=2 else any(r.get("category")!="preference" or r.get("affects_science") for r in findings)
    if evidence["verdict"]=="GO" and incompatible:
        raise ValueError("GO cannot conceal unresolved scientific/objective defects; revise their actual sources first")
    if evidence["verdict"]=="REVISE" and not findings:
        raise ValueError("REVISE needs concrete located findings, not an unspecified request for more analysis")
    return evidence


def attach(project,report):
    assembly = _owner(project, assembly=True)
    record=load(project,RECORD)
    if assembly and not record.get("assembly_delta"):
        raise ValueError("S17 may attach only its own pending scientific delta review")
    _check_previous_reports(project, record)
    if record.get("report"): raise ValueError("An attached independent report is immutable; reuse it or prepare the changed scientific inputs")
    modern = current_policy(project)
    if modern:
        drift = pending_changes(project, record)
        if drift:
            raise ValueError("Files changed during independent reading. Preserve the current files, inspect status, "
                             "then restart --why. " + json.dumps(drift,ensure_ascii=False)[:900])
    if not modern and inputs(project)!=record["reviewed_artifacts"]:
        raise ValueError("Scientific inputs changed during reading; prepare the current version before another actual review")
    from .reviewguard import verify,extract
    if not modern:
        verify(project,record["reading_guard"])
    text=extract(Path(report).read_text(encoding="utf-8"))
    evidence=report_evidence(text,record,project)
    _,destination=_safe_path(project,record["report_destination"])
    if modern and destination.exists() and extract(destination.read_text(encoding="utf-8")) != text:
        raise ValueError("The pending report destination contains another reading. Preserve it and inspect status")
    from .revision import guard_outputs
    guard_outputs(project,[destination,project/RECORD])
    destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_text(text,encoding="utf-8")
    record.update(verdict=evidence["verdict"],marginal_analysis_value=evidence["marginal_analysis_value"],
                  reviewer=evidence["reviewer"],findings=evidence["findings"],
                  report={"path":record["report_destination"],"sha256":_sha256(destination)})
    atomic_json(project/RECORD,record)
    return record


def resolve(project, revision_round, *, resolutions=None, meaning_review=None):
    """Close ordinary presentation work without relabelling an independent opinion."""
    _owner(project);record=load(project,RECORD)
    if not record.get("report") or record.get("finding_contract_version",1)<2:
        raise ValueError("Presentation closure needs a real new-contract independent report; legacy reports keep their original rules")
    report_path=_safe_path(project,record["report"]["path"])[1]
    if _sha256(report_path)!=record["report"]["sha256"]: raise ValueError("The attached independent report changed")
    evidence=report_evidence(report_path.read_text(encoding="utf-8"),record)
    if evidence["verdict"]!="GO": raise ValueError("Only an independent scientific GO permits presentation closure; REVISE/NO_GO needs actual independent revalidation")
    if not isinstance(revision_round,str) or not re.fullmatch(r"R\d+",revision_round): raise ValueError("Supply the real completed scoped correction round")
    proof_rel=f".wf/revisions/{revision_round}.json";proof=load(project,proof_rel)
    validation=proof.get("validation",{})
    if (proof.get("status")!="complete" or not validation.get("ok") or not validation.get("results")
            or not proof.get("items") or any(item.get("change_type")=="scientific" for item in proof["items"])):
        raise ValueError("Presentation closure needs a completed non-scientific source-owned correction with actual scoped checks")
    # The rework CLI records seconds; compare at that observed resolution. Exact
    # before/after hashes below still bind the correction to this reviewed version.
    prepared=datetime.fromisoformat(record["prepared_at"]).replace(microsecond=0)
    if datetime.fromisoformat(proof["completed_at"])<prepared:
        raise ValueError("The scoped correction predates this independent review")
    current=inputs(project);before=record.get("presentation_after",record["reviewed_artifacts"])
    changed={rel for rel in set(before)|set(current) if before.get(rel)!=current.get(rel)}
    if not changed: raise ValueError("No changed early-review sources to resolve")
    if any(rel not in before or rel not in current or not rel.startswith(("04_tables/","05_figures/","07_manuscript/")) for rel in changed):
        raise ValueError("Scientific dependencies or display inventory changed; obtain actual independent delta review")
    from .determinism import holds,content_sha256
    receipts={receipt["path"] for item in proof["items"] for receipt in item.get("changed_files",[])
              if receipt.get("path") and holds(project,receipt)}
    if (not changed<=receipts or any(proof.get("baseline",{}).get(rel)!=before[rel]
             or validation.get("artifact_hashes",{}).get(rel)!=current[rel] for rel in changed)):
        raise ValueError("Changed reading files need the same before-version, final hashes and actual completed correction receipts")
    from .presentationdelta import classify,snapshot
    baseline=record.get("presentation_snapshot",record.get("presentation_baseline",{}))
    classification=classify(project,{"baseline":before,"presentation_baseline":baseline,
        "meaning_review":meaning_review or proof.get("meaning_review",{})},current=current,reference_problems=[])
    if classification["class"]!="presentation":
        raise ValueError("Scientific/uncertain display or wording change needs true source correction or an actual hash-bound meaning review: "+json.dumps(classification,ensure_ascii=False))
    pending=[row for row in evidence["findings"] if row["category"]!="preference" and row["id"] not in record.get("resolved_findings",{})]
    from .reviewfindings import close
    resolutions=resolutions or {}
    supplied={key:{**row,"revision_round":revision_round} for key,row in resolutions.items()}
    close({"findings":pending,"before":before,"started_at":prepared.isoformat()},current,
          [(rel,"") for rel in changed],[],supplied,project)
    record.setdefault("resolved_findings",{}).update(supplied)
    record.setdefault("presentation_corrections",[]).append({"round":revision_round,"proof":proof_rel,
        "proof_sha256":_sha256(project/proof_rel),"changed":sorted(changed),
        "before":{rel:before[rel] for rel in changed},"after":{rel:current[rel] for rel in changed},
        "resolutions":supplied,"meaning_review":meaning_review or proof.get("meaning_review",{})})
    record["presentation_after"]=current
    record["presentation_snapshot"]=snapshot(project,current)
    record["presentation_container_content"]={rel:content_sha256(project/rel) for rel in current if Path(rel).suffix.lower() in {".xlsx",".docx"}}
    from .revision import guard_outputs
    guard_outputs(project,[project/RECORD]);atomic_json(project/RECORD,record)
    return record


def _previous_reports(record):
    prior = record.get("assembly_delta") or record.get("reconsideration", {}).get("previous_report")
    return record.get("earlier_reports", []) + ([prior] if prior else [])


def _check_previous_reports(project, record):
    for prior in _previous_reports(record):
        if _sha256(_safe_path(project, prior["path"])[1]) != prior["sha256"]:
            raise ValueError("The preserved prior independent report changed; reconsideration cannot rewrite review history")


def verify(project):
    if not enabled(project): return []
    try:
        record=load(project,RECORD)
        if not record.get("report"): return ["Independent scientific review is required before Abstract/assembly; run early_review.py start and actually delegate"]
        drift=_drift(project,record,inputs(project))
        if drift: return ["Early scientific review is stale only for changed inputs: "+", ".join(drift[:8])+"; use scoped owner fixes and actual independent delta reading, not a full stage replay"]
        path=_safe_path(project,record["report"]["path"])[1]
        if _sha256(path)!=record["report"]["sha256"]: return ["The independent early-review report changed after attachment"]
        _check_previous_reports(project, record)
        evidence=report_evidence(path.read_text(encoding="utf-8"),record)
        if evidence["verdict"]!="GO":
            return [f"Early independent verdict {evidence['verdict']}; notify the author now with report and exact barriers. Do not draft Abstract or spend on low-yield extra analyses. Correct true sources in scope, or obtain the author's pivot/stop decision"]
        corrected=dict(record["reviewed_artifacts"]);proven={}
        for correction in record.get("presentation_corrections",[]):
            proof=_safe_path(project,correction["proof"])[1]
            if not proof.is_file() or _sha256(proof)!=correction["proof_sha256"]:
                return ["Early-review scoped presentation proof is missing/changed; preserve the actual completed correction"]
            closed=json.loads(proof.read_text(encoding="utf-8"));checked=closed.get("validation",{})
            receipts={receipt.get("path"):receipt.get("sha256") for item in closed.get("items",[]) for receipt in item.get("changed_files",[])}
            if (closed.get("status")!="complete" or not checked.get("ok") or not checked.get("results")
                    or set(correction["before"])!=set(correction["after"])
                    or any(corrected.get(rel)!=old or closed.get("baseline",{}).get(rel)!=old
                           or checked.get("artifact_hashes",{}).get(rel)!=correction["after"][rel]
                           or receipts.get(rel)!=correction["after"][rel] for rel,old in correction["before"].items())):
                return ["Early-review presentation version chain does not match its actual scoped correction"]
            corrected.update(correction["after"]);proven.update(correction.get("resolutions",{}))
        if corrected!=record.get("presentation_after",record["reviewed_artifacts"]) or proven!=record.get("resolved_findings",{}):
            return ["Early-review presentation resolutions require actual version-bound scoped evidence, not a typed PASS"]
        required={row["id"] for row in evidence["findings"] if row["category"]!="preference"}
        resolved=set(record.get("resolved_findings",{}))
        if required-resolved:
            return ["Independent science is GO; resolve presentation findings in a scoped correction, then early_review.py resolve: "+", ".join(sorted(required-resolved))]
        return []
    except (OSError,ValueError,KeyError,TypeError) as exc: return [str(exc)]


def _drift(project,record,current):
    from .reviewrounds import input_drift
    from .benchmark import plan_hash,dossier,SCIENCE
    drift=input_drift(project,record.get("presentation_after",record["reviewed_artifacts"]),current,
                      record.get("presentation_container_content",record.get("container_content")))
    # S13–S16 legitimately complete supporting citekeys/passages in the same document.
    # Retain its actual originally read bytes; use the already-existing protected
    # benchmark plan to distinguish those mappings from changed science/display choices.
    if SCIENCE in drift and record.get("benchmark_plan_hash")==plan_hash(dossier(project)):
        drift.remove(SCIENCE)
    # A source heading alone can change without changing a word of the reviewed
    # chapter. Trust only a prior snapshot that reproduces its original file hash.
    before = record.get("presentation_after", record["reviewed_artifacts"])
    snapshots = record.get("presentation_snapshot", record.get("presentation_baseline", {}))
    for rel in set(drift) & ASSEMBLY_SECTIONS.keys():
        prior = snapshots.get(rel, {}).get("text")
        if not prior or rel not in current or not any(
                hashlib.sha256(value.encode()).hexdigest().upper() == before.get(rel)
                for value in (prior, prior.replace("\n", "\r\n"))):
            continue
        from manuscript.assemble import normalize_h1
        chapter = ASSEMBLY_SECTIONS[rel]
        def body(value):
            return normalize_h1(value, chapter).partition("\n")[2].lstrip("\n")
        if body(prior) == body((project/rel).read_text(encoding="utf-8")):
            drift.remove(rel)
    return drift
