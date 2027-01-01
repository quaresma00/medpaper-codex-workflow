#!/usr/bin/env python3
"""Route a user-requested revision to its earliest owning workflow stage."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from wfcore import paths, registry  # noqa: E402
from wfcore.state import State  # noqa: E402
from wfcore import revision as scoped  # noqa: E402


ROUTES = {
    "study-design": "S03_protocol",
    "data": "S04_data",
    "analysis": "S05_analysis",
    "final-protocol": "S06_protocol_final",
    "artifact-plan-or-legend": "S07_artifacts",
    "methods": "S08_methods",
    "results-wording": "S09_results",
    "tables": "S10_tables",
    "figures": "S11_figures",
    "references": "S13_reflib",
    "introduction": "S14_introduction",
    "discussion": "S16_discussion",
    "title-abstract-keywords": "S17_assemble",
    "journal": "S20_journal",
    "journal-switch": "S20_journal",
    "journal-format": "S23_package",
    "title-page-or-statements": "S21_authors",
    "cover-letter-or-package-structure": "S23_package",
    "journal-figure-layout": "S23_package",
    "journal-table-layout": "S23_package",
    "figure-layout": "S11_figures",
    "table-layout": "S10_tables",
    "methods-wording": "S08_methods",
}

ROUND_SCHEMA = 2
REVIEW_STAGES = {"S12_reconcile", "S19_human_review", "S24_package_human_review", "S25_submission_audit"}
PREPRODUCTION_CORRECTION_STAGES = {"S07_artifacts", "S08_methods", "S10_tables", "S11_figures", "S17_assemble"}

# Only decisions whose evidence can be changed by the requested kind are invalidated in a
# batch revision. Owner stages supply rules without resetting the stage tail.
COMMON_MANUSCRIPT_INVALIDATION = {
    "independent_publishability", "manuscript_human_reviewed", "polish_reviewed",
    "submission_files_visually_confirmed", "submission_package_user_confirmed",
    "submission_package_independent_audit",
}
PACKAGE_INVALIDATION = {
    "submission_files_visually_confirmed", "submission_package_user_confirmed",
    "submission_package_independent_audit",
}
INVALIDATE_BY_KIND = {
    "study-design": COMMON_MANUSCRIPT_INVALIDATION | {
        "analysis_converged", "go_nogo_2", "tables_visually_confirmed",
        "figures_visually_confirmed", "journal_chosen",
    },
    "data": COMMON_MANUSCRIPT_INVALIDATION | {
        "analysis_converged", "go_nogo_2", "tables_visually_confirmed",
        "figures_visually_confirmed", "journal_chosen",
    },
    "analysis": COMMON_MANUSCRIPT_INVALIDATION | {
        "analysis_converged", "go_nogo_2", "tables_visually_confirmed",
        "figures_visually_confirmed", "journal_chosen",
    },
    "final-protocol": COMMON_MANUSCRIPT_INVALIDATION | {
        "analysis_converged", "go_nogo_2", "journal_chosen",
    },
    "artifact-plan-or-legend": COMMON_MANUSCRIPT_INVALIDATION | {
        "tables_visually_confirmed", "figures_visually_confirmed", "journal_chosen",
    },
    "methods": COMMON_MANUSCRIPT_INVALIDATION,
    "results-wording": COMMON_MANUSCRIPT_INVALIDATION,
    "tables": COMMON_MANUSCRIPT_INVALIDATION | {"tables_visually_confirmed"},
    "figures": COMMON_MANUSCRIPT_INVALIDATION | {"figures_visually_confirmed"},
    "references": COMMON_MANUSCRIPT_INVALIDATION,
    "introduction": COMMON_MANUSCRIPT_INVALIDATION,
    "discussion": COMMON_MANUSCRIPT_INVALIDATION,
    "title-abstract-keywords": COMMON_MANUSCRIPT_INVALIDATION,
    # At S24 this edits only the journal integration copy. The S19 branch below upgrades
    # it to COMMON_MANUSCRIPT_INVALIDATION because the accepted scientific master is then
    # still the file under review.
    "manuscript-copyedit": PACKAGE_INVALIDATION | {"polish_reviewed"},
    "journal": PACKAGE_INVALIDATION | {"journal_chosen", "polish_reviewed"},
    "journal-switch": PACKAGE_INVALIDATION | {"journal_chosen", "polish_reviewed"},
    "journal-format": PACKAGE_INVALIDATION,
    "title-page-or-statements": PACKAGE_INVALIDATION | {"polish_reviewed"},
    "cover-letter-or-package-structure": PACKAGE_INVALIDATION,
    "word-format-only": PACKAGE_INVALIDATION,
    "journal-figure-layout": PACKAGE_INVALIDATION,
    "journal-table-layout": PACKAGE_INVALIDATION,
    "figure-layout": PACKAGE_INVALIDATION | {"manuscript_human_reviewed", "figures_visually_confirmed"},
    "table-layout": PACKAGE_INVALIDATION | {"manuscript_human_reviewed", "tables_visually_confirmed"},
    "methods-wording": PACKAGE_INVALIDATION | {"manuscript_human_reviewed"},
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _round_dir(state: State) -> Path:
    return state.dir / "revisions"


def _round_path(state: State, round_id: str) -> Path:
    return _round_dir(state) / f"{round_id}.json"


def _load_round(state: State) -> tuple[Path, dict]:
    round_id = state.data.get("active_revision_round")
    if not round_id:
        raise ValueError("no active revision round")
    path = _round_path(state, str(round_id))
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"invalid revision round: {path}")
    return path, payload


def _write_round(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _next_round_id(state: State) -> str:
    numbers = []
    for path in _round_dir(state).glob("R*.json") if _round_dir(state).exists() else []:
        if path.stem[1:].isdigit():
            numbers.append(int(path.stem[1:]))
    return f"R{max(numbers, default=0) + 1:03d}"


def _valid_project_rel(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    path = Path(value.replace("\\", "/"))
    return not path.is_absolute() and ".." not in path.parts


def _read_batch_plan(path: Path, kinds: list[str], review_stage: str, pipe) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("revision plan must contain one JSON object")
    feedback = str(payload.get("feedback_verbatim", "")).strip()
    origin = payload.get("feedback_origin", "unspecified")
    if origin not in {"unspecified", "author", "independent_review", "executor"}:
        raise ValueError("feedback_origin must distinguish author, independent_review or executor")
    interpretation = str(payload.get("interpretation", "")).strip()
    ambiguous = payload.get("ambiguous_or_requires_user_decision", [])
    domains = payload.get("quality_domains", [])
    if not isinstance(domains, list) or any(d not in {"prose","references","displays"} for d in domains):
        raise ValueError("quality_domains may list prose, references or displays")
    if len(feedback) < 10 and not (origin == "author" and feedback):
        raise ValueError("feedback_verbatim is missing or too short")
    if len(interpretation) < 40:
        raise ValueError("interpretation must explain the requested outcome in at least 40 characters")
    if not isinstance(ambiguous, list):
        raise ValueError("ambiguous_or_requires_user_decision must be an array")
    if ambiguous:
        raise ValueError("revision plan still contains an unresolved ambiguity/user decision")
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("revision plan must contain at least one atomic item")
    normalized = []
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"items[{index}] is not an object")
        kind = item.get("kind")
        if kind not in kinds:
            raise ValueError(f"items[{index}].kind must be one of {kinds}")
        request = str(item.get("request", "")).strip()
        sources = item.get("affected_sources")
        acceptance = item.get("acceptance_criteria")
        if len(request) < 10:
            raise ValueError(f"items[{index}].request is missing or too short")
        if not isinstance(sources, list) or not sources or not all(_valid_project_rel(x) for x in sources):
            raise ValueError(f"items[{index}].affected_sources must list project-relative source paths")
        sources = [source.replace("\\", "/") for source in sources]
        if (not isinstance(acceptance, list) or not acceptance or
                not all(isinstance(x, str) and len(x.strip()) >= 8 for x in acceptance)):
            raise ValueError(f"items[{index}].acceptance_criteria must contain substantive checks")
        owner = resolve_route(kind, review_stage, pipe)
        default_type = ("layout" if kind in {"figure-layout", "table-layout", "word-format-only",
                        "journal-figure-layout", "journal-table-layout"} else
                        "wording" if kind in {"manuscript-copyedit", "methods-wording"} else
                        "administrative" if kind in {"title-page-or-statements", "journal", "journal-switch", "journal-format",
                        "cover-letter-or-package-structure"} else "scientific")
        change_type = item.get("change_type", default_type)
        if change_type not in {"layout", "wording", "administrative", "scientific"}:
            raise ValueError("change_type must distinguish layout, wording, administrative or scientific")
        if kind in scoped.SCIENTIFIC_KINDS and change_type != "scientific":
            raise ValueError("data/design/model changes cannot be downgraded to cosmetic revisions")
        if kind in {"journal-format", "title-page-or-statements", "word-format-only"} and change_type == "scientific":
            raise ValueError("Use administrative journal-format for CSL or title-page-or-statements for declarations. "
                             "Real scientific changes require a separate item at the approved scientific source.")
        narrative_item = scoped.discussion_wording_item({"kind": kind, "change_type": change_type, "owning_stage": owner})
        if change_type != "scientific" and any(s.replace("\\", "/").startswith(("02_data/", "03_analysis/", "01_protocol/protocol", "01_protocol/analysis_contract"))
                and not (narrative_item and s == "03_analysis/notes.md") for s in sources):
            raise ValueError("non-scientific revision may not edit scientific analysis sources")
        if change_type == "layout" and any(s.replace("\\", "/").endswith(".md") for s in sources):
            raise ValueError("Markdown wording changes are not layout-only")
        if any(s.replace("\\", "/").startswith((".wf/", "temp/", "08_submission/releases/", "08_submission/journal_archives/")) for s in sources):
            raise ValueError("workflow controls, scratch and immutable releases are not editable revision sources")
        if item.get("changed_fields"):
            raise ValueError("field-level pruning is not supported; declare file consumers conservatively")
        if pipe.stage(owner).index > pipe.stage(review_stage).index:
            raise ValueError(f"{kind} belongs after {review_stage}; finish the current review first")
        if kind in {"journal-format", "journal-figure-layout", "journal-table-layout"} and any(
                not rel.replace("\\", "/").startswith("08_submission/") for rel in sources):
            raise ValueError("journal layout changes must name derived submission sources only")
        normalized.append({
            "kind": kind,
            "request": request,
            "owning_stage": owner,
            "change_type": change_type,
            "affected_sources": sources,
            "acceptance_criteria": acceptance,
            "status": "pending",
            "resolution": None,
            "changed_files": [],
            "validated_by": [],
        })
    return {
        "feedback_verbatim": feedback,
        "feedback_origin": origin, "quality_domains": domains,
        "feedback_sha256": _sha256_text(feedback),
        "interpretation": interpretation,
        "items": normalized,
    }


def _clear_decisions(state: State, names: set[str]) -> list[str]:
    decisions = state.data.get("decisions", {})
    removed = sorted(name for name in names if name in decisions)
    for name in removed:
        del decisions[name]
    if removed:
        state.event("revision_decisions_invalidated", ", ".join(removed))
        state.save()
    return removed


def _checkpoint(state):
    from wfcore.rebuildhistory import freeze_expected, historical_freeze
    from wfcore.scientificfreeze import FREEZE_REL
    if state.current in REVIEW_STAGES:
        return state.current
    if state.current not in PREPRODUCTION_CORRECTION_STAGES:
        raise ValueError("Start a scoped correction at an allowed production or review checkpoint")
    if (state.decision("manuscript_human_reviewed")
            or (((state.project / FREEZE_REL).exists() or freeze_expected(state)) and not historical_freeze(state))):
        raise ValueError("A frozen manuscript requires its review checkpoint and approval-preserving route")
    return state.current


def _preview(record, *, duplicate=False) -> int:
    print(json.dumps({"read_only": True, "duplicate": duplicate, "checkpoint": record["review_stage"],
                      "owners": [i["owning_stage"] for i in record["items"]],
                      "candidate_dependants": record["rebuild_files"],
                      "validation_stages": record["validation_stages"],
                      "assembly_route": record.get("assembly_route"),
                      "scientific_items": [i["request"] for i in record["items"] if i["change_type"] == "scientific"],
                      "meaning": "Planned scope only. Existing acceptance and authorization requirements still apply."},
                     ensure_ascii=False))
    return 0


def _cmd_batch(args, project: Path, pipe, state: State, kinds: list[str], *, preview=False) -> int:
    review_stage = _checkpoint(state)
    active = state.data.get("active_revision_round")
    if active:
        round_path, revision = _load_round(state)
        if revision.get("schema_version") != 2:
            raise ValueError("finish the existing legacy round before opening a scoped revision")
        if revision["review_stage"] != review_stage:
            raise ValueError("Return to the active correction checkpoint before extending its scope")
    else:
        round_id = _next_round_id(state)
        round_path = _round_path(state, round_id)
        revision = {
            "schema_version": ROUND_SCHEMA,
            "round_id": round_id,
            "review_stage": review_stage,
            "origin_stage": review_stage,
            "created_at": _now(),
            "status": "collecting",
            "full_builds": 0,
            "feedback_updates": [],
            "items": [],
            "baseline": scoped.snapshot(project),
            "baseline_documents": {"01_protocol/artifact_plan.json":
                json.loads((project / "01_protocol/artifact_plan.json").read_text(encoding="utf-8"))}
                if (project / "01_protocol/artifact_plan.json").is_file() else {},
        }
    plan = _read_batch_plan(args.plan.resolve(), kinds, review_stage, pipe)
    from wfcore.journalrevision import context_for_items, scoped_item
    context = context_for_items(project) if any(scoped_item(item) for item in plan["items"]) else {}
    context_id = context.get("context_id")
    if ("presentation_baseline" not in revision and review_stage in REVIEW_STAGES
            and (project / "07_manuscript/scientific_master_freeze.json").is_file()):
        from wfcore.rebuildhistory import historical_freeze
        from wfcore.presentationdelta import snapshot
        if not historical_freeze(state):
            revision["presentation_baseline"] = snapshot(project, revision["baseline"])
    if any(update.get("feedback_sha256") == plan["feedback_sha256"] and update.get("journal_context_id") == context_id
           and update.get("feedback_origin", "unspecified") == plan["feedback_origin"]
           for update in revision["feedback_updates"]):
        if preview:
            return _preview(revision, duplicate=True)
        print("identical feedback already recorded; no duplicate items or rebuild")
        if args.sealed and revision.get("status") == "collecting":
            return _seal_round(state, pipe, args.why or plan["feedback_verbatim"],getattr(args,"confirm_scientific_route",False))
        return 0
    revision["status"] = "collecting"
    used_ids = {item["id"] for item in revision["items"]}
    used_ids.update(row["item"]["id"] for row in revision.get("retired_journal_items", []))
    used_ids.update(item["id"] for item in revision.get("deferred_package_items", []))
    first_new = max((int(identifier.rsplit("-", 1)[-1]) for identifier in used_ids), default=0) + 1
    for offset, item in enumerate(plan["items"]):
        item["id"] = f"{revision['round_id']}-{first_new + offset:02d}"
        if context_id and scoped_item(item):
            item["journal_context_id"] = context_id
            item["journal_build_id_at_intake"] = context.get("seal", {}).get("build_id")
        revision["items"].append(item)
    revision["feedback_updates"].append({
        "at": _now(), "feedback_verbatim": plan["feedback_verbatim"],
        "feedback_origin": plan["feedback_origin"], "quality_domains": plan["quality_domains"], "item_ids": [i["id"] for i in plan["items"]],
        "feedback_sha256": plan["feedback_sha256"], "interpretation": plan["interpretation"],
        "journal_context_id": context_id,
    })
    revision["earliest_stage"] = min(
        (item["owning_stage"] for item in revision["items"]),
        key=lambda stage_id: pipe.stage(stage_id).index,
    )
    revision["updated_at"] = _now()
    revision.pop("validation", None)
    scoped.plan_scope(project, pipe, revision)
    if preview:
        return _preview(revision)
    _write_round(round_path, revision)
    state.data["active_revision_round"] = revision["round_id"]
    state.event("revision_round_opened" if not active else "revision_round_extended",
                f"{revision['round_id']}: {len(revision['items'])} item(s)")
    state.save()
    print(f"collected {revision['round_id']}: {len(revision['items'])} item(s); builds deferred")
    if not args.sealed:
        print("When the user has finished this feedback batch, run seal --why <their instruction>.")
        return 0
    return _seal_round(state, pipe, args.why or plan["feedback_verbatim"],getattr(args,"confirm_scientific_route",False))


def _seal_round(state: State, pipe, why: str, confirm_scientific_route: bool = False) -> int:
    if len(why.strip()) < 10:
        raise ValueError("seal requires the user's end-of-batch or apply-now instruction")
    round_path, revision = _load_round(state)
    if revision.get("review_stage") == "S17_assemble" and _checkpoint(state) != revision["review_stage"]:
        raise ValueError("Seal the correction at its assembly checkpoint")
    project = state.dir.parent
    if revision.get("schema_version") != 2:
        raise ValueError("legacy active round: finish its recorded work before opening a v1.6 scoped round; do not discard its evidence")
    if revision.get("baseline") is None:
        raise ValueError("revision lacks its pre-edit baseline")
    revision["presentation_candidate"] = bool(revision.get("presentation_baseline") and all(
        item["change_type"] != "scientific" and item["kind"] not in {"journal", "journal-switch", "references"}
        and "00_input/author_info.json" not in item["affected_sources"]
        and not any(source.startswith(("01_protocol/", "02_data/", "03_analysis/", "06_refs/")) for source in item["affected_sources"])
        for item in revision["items"]))
    if revision.get("review_stage") in {"S24_package_human_review", "S25_submission_audit"} and not revision["presentation_candidate"] and any(
            any(s.startswith(("01_protocol/", "02_data/", "03_analysis/", "04_tables/", "05_figures/", "06_refs/", "07_manuscript/"))
                for s in item["affected_sources"]) for item in revision["items"]):
        if not confirm_scientific_route:
            raise ValueError("Scientific approval would be invalidated: run preview and obtain actual authorization, then seal --confirm-scientific-route --why <specific instruction>. State/approvals remain unchanged.")
        science = [i for i in revision["items"] if any(not s.startswith(("00_input/", "08_submission/"))
                                                    for s in i["affected_sources"])]
        if any(any(s.startswith("08_submission/") for s in i["affected_sources"]) for i in science):
            raise ValueError("split scientific sources and journal-package sources into separate items")
        for item in science:
            if item["kind"] == "manuscript-copyedit":
                item["owning_stage"] = "S19_human_review"
        revision["deferred_package_items"] = [i for i in revision["items"] if i not in science]
        revision["items"] = science
        revision["review_stage"] = "S19_human_review"
        state.data["current"] = "S19_human_review"
        state.data["resume_package_revision"] = revision["round_id"]
        state.save()
    elif revision["review_stage"] == "S25_submission_audit" and not revision["presentation_candidate"]:
        # A different target or a newly composed package cannot inherit this audit.
        revision["review_stage"]="S24_package_human_review"
    scoped.plan_scope(project, pipe, revision)
    revision.update({"status": "active", "sealed_at": _now(), "seal_instruction": why})
    _write_round(round_path, revision)
    review_stage = revision["review_stage"]
    if state.current=="S25_submission_audit" and review_stage=="S24_package_human_review":
        state.stage_info(state.current)["status"]="pending"
        state.data["current"]=review_stage
        state.stage_info(review_stage)["status"]="active"
        state.event("package_reconfirmation","New package needs S24 author review and S25 audit; prior releases preserved")
    invalidations: set[str] = set()
    for item in revision["items"]:
        if revision["presentation_candidate"]:
            continue  # Active batch blocks advance; actual content classification decides, not the label.
        names = set(INVALIDATE_BY_KIND[item["kind"]])
        if item["change_type"] != "scientific":
            names.discard("independent_publishability")
        if review_stage == "S19_human_review":
            names.add("manuscript_human_reviewed")
        invalidations.update(names)
    removed = _clear_decisions(state, invalidations)
    state.add_note(f"[SCOPED REVISION] {revision['round_id']}; owner rules execute in place; no stage tail reset")
    print(f"revision round {revision['round_id']}: {len(revision['items'])} total item(s)")
    print(f"review return point: {review_stage}; earliest owner: {revision['earliest_stage']}")
    print(f"invalidated decisions: {', '.join(removed) if removed else 'none'}")
    print(f"current checkpoint: {state.current}; stage completion history preserved")
    print("run tools/rework.py status after context compaction; do not reread the full conversation")
    return 0


def _cmd_verify(project, pipe, state):
    """Read the existing receipts without creating or validating a new amendment."""
    from wfcore.checks import Ctx
    from wfcore.checks.revisions import revision_rounds_closed
    from wfcore.rebuildhistory import freeze_expected, historical_freeze
    from wfcore.scientificfreeze import FREEZE_REL, verify

    problems = []
    result = revision_rounds_closed(Ctx(pipe, state, project, pipe.stage(state.current), {}), findings=problems)
    if not result.ok and not problems:
        problems.append(result.detail)
    frozen = "not_recorded"
    if historical_freeze(state):
        frozen = "previous_rebuild_version"
    elif (project / FREEZE_REL).exists() or freeze_expected(state):
        ok, errors, _ = verify(project)
        frozen = "current" if ok else "invalid"
        problems.extend(errors)
    print(json.dumps({"read_only": True, "operation": "verification", "checkpoint": state.current,
                      "revisions": result.detail if result.ok else "failed", "scientific_freeze": frozen,
                      "blocker_count": len(problems), "blockers": problems}, ensure_ascii=False))
    return 2 if problems else 0


def _cmd_status(state: State, full: bool = False) -> int:
    try:
        _, revision = _load_round(state)
    except ValueError:
        print("no active revision round")
        return 0
    print(f"{revision['round_id']}  status={revision['status']}  return={revision['review_stage']}")
    print(f"earliest owner: {revision['earliest_stage']}; current stage: {state.current}")
    print(f"full builds: {revision.get('full_builds', 0)}; affected closure: {len(revision.get('rebuild_files', []))} files")
    affected = revision.get("rebuild_files", [])
    for rel in affected if full else affected[:20]:
        print(f"    affected/recheck (not automatic rewrite): {rel}")
    if not full and len(affected) > 20:
        print(f"    {len(affected) - 20} additional candidates; use status --full")
    print(f"check only: {', '.join(revision.get('validation_stages', []))}")
    print(f"reuse/protect: {len(revision.get('reuse_files', []))} unchanged files")
    items = revision["items"] if full else [i for i in revision["items"] if i.get("status") != "done"]
    print(f"completed items omitted: {len(revision['items']) - len(items)}; use status --full for history")
    from wfcore.journalrevision import obsolete_items
    obsolete = set(obsolete_items(state.dir.parent, revision))
    if obsolete:
        print("Obsolete journal work awaiting explicit settlement: " + ", ".join(sorted(obsolete)))
    history = revision.get("retired_journal_items", [])
    print(f"Retired journal items: {len(history)}; see status --full for links and reasons")
    if full:
        for row in history:
            print(f"  [{row['disposition']}] {row['item']['id']} -> {row['successor_id']}; {row['archive']}; {row['reason']}")
    for item in items:
        print(f"  [{item['status']}] {item['id']} {item['kind']} -> {item['owning_stage']}")
        print(f"      {item['request']}")
        print(f"      sources: {', '.join(item['affected_sources'])}")
        print(f"      acceptance: {'; '.join(item['acceptance_criteria'])}")
    return 0


def _cmd_mark(args, project: Path, state: State) -> int:
    path, revision = _load_round(state)
    if revision.get("status") == "collecting":
        raise ValueError("cannot mark while collecting feedback; seal the batch first")
    if state.current != revision["review_stage"]:
        raise ValueError(
            f"mark items only after the gated workflow returns to {revision['review_stage']}; "
            f"current={state.current}"
        )
    item = next((entry for entry in revision["items"] if entry["id"] == args.item), None)
    if item is None:
        raise ValueError(f"unknown item {args.item}")
    from wfcore.journalrevision import obsolete_items
    if args.item in obsolete_items(project, revision):
        raise ValueError("This item belongs to a previous journal; record its actual disposition with supersede-journal")
    if len(args.summary.strip()) < 30:
        raise ValueError("mark summary must state what changed in at least 30 characters")
    checked_files = []
    if not args.changed_file and not getattr(args,"checked_file",[]) and not getattr(args,"deleted_file",[]):
        raise ValueError("mark needs --changed-file or --checked-file evidence")
    if not args.validated_by:
        raise ValueError("mark requires at least one --validated-by check or inspection")
    changed = []
    changed_names: set[str] = set()
    for rel in args.changed_file:
        if not _valid_project_rel(rel):
            raise ValueError(f"unsafe changed-file path: {rel}")
        source = project / rel
        if not source.is_file():
            raise ValueError(f"changed file does not exist: {rel}")
        normalized = Path(rel).as_posix()
        changed_names.add(normalized)
        from wfcore.determinism import receipt
        proof = receipt(source, normalized)
        if revision.get("baseline",{}).get(normalized,"").casefold() == proof["sha256"].casefold():
            checked_files.append(proof)
        else:
            changed.append(proof)
    for rel in getattr(args,"checked_file",[]):
        normalized, source = scoped._safe_path(project,rel)
        if not source.is_file() or normalized not in revision.get("baseline",{}):
            raise ValueError("checked-only source must exist in the round's baseline")
        digest = _sha256_file(source)
        if revision["baseline"][normalized].casefold() != digest.casefold():
            raise ValueError("checked-only source changed; use --changed-file")
        checked_files.append({"path":normalized,"sha256":digest}); changed_names.add(normalized)
    for rel in getattr(args, "deleted_file", []):
        normalized, source = scoped._safe_path(project, rel)
        from wfcore.journalrevision import archived_source
        archived = archived_source(project, revision, item, normalized)
        if source.exists() or (normalized not in revision.get("baseline", {}) and not archived):
            raise ValueError("deletion receipt needs an absent baseline source or a verified move in this journal switch")
        changed.append({"path": normalized, "deleted": True, "sha256": "DELETED", **(archived or {})})
        changed_names.add(normalized)
    required_sources = {Path(rel).as_posix() for rel in item.get("affected_sources", [])}
    missing_sources = sorted(required_sources - changed_names)
    if missing_sources:
        raise ValueError(
            "mark must hash every declared affected source; missing: " + ", ".join(missing_sources)
        )
    item.update({
        "status": "done", "resolution": args.summary.strip(), "changed_files": changed, "checked_files":checked_files,
        "validated_by": args.validated_by, "completed_at": _now(),
    })
    revision["updated_at"] = _now()
    _write_round(path, revision)
    print(f"recorded implementation of {args.item}; {len(changed)} changed file(s), {len(args.validated_by)} reported inspection(s); round closure is separate")
    return 0


def _cmd_close(args, state: State) -> int:
    path, revision = _load_round(state)
    if revision.get("status") == "collecting":
        raise ValueError("cannot close while collecting feedback; seal and implement the batch first")
    from wfcore.journalrevision import context_for_items, obsolete_items
    obsolete = obsolete_items(state.dir.parent, revision)
    if obsolete:
        raise ValueError("Settle obsolete journal items before closing: " + ", ".join(obsolete))
    pending = [item["id"] for item in revision["items"] if item.get("status") != "done"]
    if pending:
        raise ValueError("cannot close; pending items: " + ", ".join(pending))
    if state.current != revision["review_stage"]:
        raise ValueError(
            f"cannot close until the gated workflow returns to {revision['review_stage']}; current={state.current}"
        )
    if len(args.summary.strip()) < 40:
        raise ValueError("close summary must describe the completed round in at least 40 characters")
    if revision.get("schema_version") == 2:
        checked = revision.get("validation", {})
        observed = scoped.snapshot(state.dir.parent)
        if not checked.get("ok") or checked.get("input_signature") != scoped.input_signature(state.dir.parent, revision, observed):
            raise ValueError("run rework.py check on the final files; typed validation labels alone cannot close a round")
        checked_at = datetime.fromisoformat(checked.get("checked_at", ""))
        if not 0 <= (datetime.now(timezone.utc) - checked_at).total_seconds() < 86400:
            raise ValueError("scoped validation expired; rerun checks before closing")
        for item in revision["items"]:
            for receipt in [*item.get("changed_files", []),*item.get("checked_files", [])]:
                from wfcore.determinism import holds
                if not scoped.renewable(receipt["path"]) and not holds(state.dir.parent, receipt):
                    raise ValueError("a marked file changed; mark its final version again before closing")
        refreshed = scoped.refresh_evidence(state.dir.parent, registry.load(state.config()), state, revision, observed=observed)
        if refreshed is not None and checked.get("input_signature") != scoped.input_signature(state.dir.parent, revision, refreshed):
            raise ValueError("source changed while refreshing evidence; rerun scoped checks")
        if revision.get("presentation_candidate") and (state.dir.parent/"08_submission/package_review_freeze.json").is_file():
            from wfcore.authorhandoff import require_current
            require_current(state.dir.parent)
        unchanged = (not any(item.get("changed_files") for item in revision["items"])
                     and not scoped.validated_deletions(revision)
                     and all(revision["baseline"].get(rel) == observed.get(rel)
                             for rel in checked.get("artifact_hashes", {})))
        revision["operation"] = "verification" if unchanged else "correction"
    revision.update({"status": "complete", "completed_at": _now(), "completion_summary": args.summary.strip()})
    if state.current in {"S24_package_human_review", "S25_submission_audit"}:
        context_id = context_for_items(state.dir.parent).get("context_id")
        if context_id:
            revision["closed_journal_context_id"] = context_id
    _write_round(path, revision)
    if revision.get("schema_version") == 2:
        from wfcore.rebuildhistory import scoped_correction
        scoped_correction(state, revision, path)
    state.data.pop("active_revision_round", None)
    state.save()
    if revision.get("presentation_candidate") and revision.get("operation") != "verification":
        from wfcore.presentationdelta import commit
        commit(state.dir.parent, revision, args.summary.strip())
    state.event("revision_round_closed", revision["round_id"])
    state.add_note(f"[REVISION COMPLETE] {revision['round_id']}: {args.summary.strip()}", state.current)
    state.save()
    if revision.get("operation") == "verification":
        print(f"closed {revision['round_id']}; verification only, no authored changes")
    else:
        print(f"closed {revision['round_id']}; " + ("presentation amendment validated; prior approval retained, report changes without another confirmation" if revision.get("presentation_candidate") else "user review may now continue"))
    return 0


def _cmd_finish(args, project, pipe, state):
    """Fail-fast orchestration of existing checks, explicit resolutions and close."""
    if not args.completion:
        raise ValueError("finish needs --completion JSON with explicit items, resolutions and actual inspections")
    from wfcore.revisionservice import completion_marks, preflight
    payload = json.loads(args.completion.read_text(encoding="utf-8"))
    path, record = _load_round(state)
    marks = completion_marks(project, record, payload)
    report = preflight(project, state, record, full=True)
    if report["blockers"]:
        raise ValueError(f"Revision preflight blocked ({report['blocker_count']}): " + "; ".join(report["blockers"]))
    if args.meaning_review:
        record["meaning_review"] = json.loads(args.meaning_review.read_text(encoding="utf-8"))
        _write_round(path, record)
    if report["validation_current"] and not args.meaning_review:
        print("Reusing current source/rule/config-bound scoped validation; no full check replay")
    else:
        result = scoped.check_round(project, pipe, state, path, record)
        if result: return result
    for mark in marks:
        result = _cmd_mark(mark, project, state)
        if result: return result
    return _cmd_close(argparse.Namespace(summary=payload["summary"]), state)


def _cmd_supersede_journal(args, project, pipe, state):
    if not args.item or not args.successor or not args.why:
        raise ValueError("supersede-journal requires --item, --successor and --why")
    from wfcore.journalrevision import retire_item
    path, record = _load_round(state)
    retire_item(project, record, args.item, args.successor, args.why, args.archive)
    record["earliest_stage"] = min((item["owning_stage"] for item in record["items"]),
                                   key=lambda stage_id: pipe.stage(stage_id).index)
    record["updated_at"] = _now()
    scoped.plan_scope(project, pipe, record)
    _write_round(path, record)
    print(f"Settled {args.item} as journal history with successor {args.successor}; current checks remain required")
    return 0


def resolve_route(kind: str, current: str, pipe) -> str:
    if kind == "manuscript-copyedit":
        current_index = pipe.stage(current).index
        if current_index < pipe.stage("S19_human_review").index:
            raise ValueError("manuscript-copyedit routing is available from S19 onward")
        return ("S22_polish" if current_index >= pipe.stage("S22_polish").index
                else "S19_human_review")
    if kind == "word-format-only":
        current_index = pipe.stage(current).index
        if current_index < pipe.stage("S23_package").index:
            raise ValueError("word-format-only routing is available after the package is built")
        return ("S23_package" if current == "S23_package"
                else "S24_package_human_review")
    return ROUTES[kind]


def main() -> int:
    kinds = sorted([*ROUTES, "manuscript-copyedit", "word-format-only"])
    parser = argparse.ArgumentParser(
        description="plan, route and persist user-requested medpaper revision rounds")
    parser.add_argument("command", choices=["plan", "preview", "verify", "preflight", "finish", "classify", "start", "batch", "seal", "build", "status", "refresh", "depend", "mark", "close", "check", "supersede-journal"])
    parser.add_argument("--successor", help="current journal item replacing the obsolete request")
    parser.add_argument("--archive", help="exact journal archive to attribute a legacy unbound administrative item")
    parser.add_argument("--completion", type=Path, help="explicit executor per-item completion JSON for fail-fast finish")
    parser.add_argument("--confirm-scientific-route",action="store_true",help="actual author authorization to renew scientific approval; never inferred from a numbered label")
    parser.add_argument("--input", help="known affected input for a discovered dependency")
    parser.add_argument("--output", help="newly discovered project-relative consumer")
    parser.add_argument("--checked-file",action="append",default=[],help="inspected but unchanged source")
    parser.add_argument("--deleted-file", action="append", default=[], help="actual removed baseline source")
    parser.add_argument("--meaning-review", type=Path, help="executor's actual before/after clinical-meaning assessment")
    parser.add_argument("--full", action="store_true", help="include completed feedback items")
    parser.add_argument("--sealed", action="store_true", help="user already asked to apply this complete batch now")
    parser.add_argument("--scope", choices=["full", "targeted"], default="targeted")
    parser.add_argument("--kind", choices=kinds)
    from wfcore.argtext import add
    add(parser,"--why",help="specific user-requested change and why this route owns it")
    parser.add_argument("--plan", type=Path,
                        help="JSON plan for a new or extended multi-item revision round")
    parser.add_argument("--item", help="revision item id for mark")
    parser.add_argument("--changed-file", action="append", default=[],
                        help="project-relative changed source; repeat as needed")
    parser.add_argument("--validated-by", action="append", default=[],
                        help="completed gate/test/inspection; repeat as needed")
    parser.add_argument("--summary", help="resolution or round-completion summary")
    parser.add_argument("--project", type=Path, default=None)
    args = parser.parse_args()
    project = args.project.resolve() if args.project else paths.project_dir().resolve()
    try:
        pipe = registry.load()
        state = State(project, pipe.layout.get("state_dir", ".wf")).load()
        pipe = registry.load(state.config())
        if args.command == "verify":
            return _cmd_verify(project, pipe, state)
        if args.command == "preflight":
            from wfcore.revisionservice import preflight
            _, record = _load_round(state)
            report = preflight(project, state, record, full=args.full)
            print(json.dumps(report, ensure_ascii=False))
            return 2 if report["blockers"] else 0
        if args.command == "finish":
            return _cmd_finish(args, project, pipe, state)
        if args.command == "supersede-journal":
            return _cmd_supersede_journal(args, project, pipe, state)
        if args.command=="preview":
            if not args.plan: raise ValueError("preview needs the proposed --plan; it never writes or invalidates state")
            return _cmd_batch(args, project, pipe, state, kinds, preview=True)
        if args.command == "status":
            return _cmd_status(state, args.full)
        if args.command=="classify":
            from wfcore.presentationdelta import classify
            _,record=_load_round(state)
            if args.meaning_review: record["meaning_review"]=json.loads(args.meaning_review.read_text(encoding="utf-8"))
            result=classify(project,record)
            print(json.dumps({"read_only":True,**result},ensure_ascii=False))
            return 0 if result["class"]=="presentation" else 3 if result["class"]=="needs_executor_meaning_review" else 2
        if args.command == "depend":
            if not args.input or not args.output or not args.why:
                raise ValueError("depend requires --input, --output and --why")
            path, revision = _load_round(state)
            scoped.add_dependency(project,pipe,path,revision,args.input,args.output,args.why)
            print("Discovered dependency added; feedback/history preserved, validation invalidated")
            return 0
        if args.command == "refresh":
            path, revision = _load_round(state)
            if revision.get("schema_version") != 2 or revision.get("status") != "active":
                raise ValueError("refresh requires an active sealed scoped revision")
            scoped.plan_scope(project, pipe, revision)
            revision.pop("validation", None)
            _write_round(path, revision)
            return _cmd_status(state)
        if args.command == "seal":
            return _seal_round(state, pipe, args.why or "",args.confirm_scientific_route)
        if args.command == "check":
            path, revision = _load_round(state)
            if args.meaning_review:
                revision["meaning_review"] = json.loads(args.meaning_review.read_text(encoding="utf-8"))
                _write_round(path, revision)
            return scoped.check_round(project, pipe, state, path, revision)
        if args.command == "build":
            path, revision = _load_round(state)
            if revision.get("status") == "collecting":
                raise ValueError("feedback collection is open; seal before building")
            if args.scope == "full" and revision.get("full_builds", 0) >= 2:
                raise ValueError("two full builds already used; identify unstable input and use targeted correction")
            if args.scope == "full":
                revision["full_builds"] = revision.get("full_builds", 0) + 1
            else:
                if not args.why:
                    raise ValueError("targeted build needs --why naming the changed artifacts")
            revision.setdefault("builds", []).append({"at": _now(), "scope": args.scope, "why": args.why})
            _write_round(path, revision)
            print(f"{args.scope} build recorded; use the persisted dependency closure")
            return 0
        if args.command in {"batch", "start"}:
            if args.plan is None:
                raise ValueError("revision needs --plan with affected sources; start no longer rewinds the stage tail")
            if args.command == "start":
                args.sealed = True
            return _cmd_batch(args, project, pipe, state, kinds)
        if args.command == "mark":
            if not args.item or not args.summary:
                raise ValueError("mark requires --item and --summary")
            return _cmd_mark(args, project, state)
        if args.command == "close":
            if not args.summary:
                raise ValueError("close requires --summary")
            return _cmd_close(args, state)
        if not args.kind or not args.why:
            raise ValueError(f"{args.command} requires --kind and --why")
        if len(args.why.strip()) < 20:
            raise ValueError("rework reason is too short; name the requested change and affected artifact")
        current = state.current
        target = resolve_route(args.kind, current, pipe)
    except (FileNotFoundError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(f"rework route error: {exc}", file=sys.stderr)
        return 2
    if pipe.stage(target).index > pipe.stage(current).index:
        print(f"rework route error: {target} is ahead of current stage {current}", file=sys.stderr)
        return 2
    print(f"revision route: {args.kind}: {current} -> {target}")
    if args.command == "plan":
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
