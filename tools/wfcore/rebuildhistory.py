"""Bind old working-file receipts to new owner checks after an explicit workflow loop."""
from __future__ import annotations

import json

from .packagefreeze import _safe_path, _sha256
from .evidence import renewable
from .scientificfreeze import FREEZE_REL
from .state import _now


def revisiting(state, owner: str) -> bool:
    """A migration, a diagnostic check and a direct stage edit never open this route."""
    history = state.data.get("rebuilds", [])
    return bool(history and state.current == owner and state.status_of(owner) == "active"
                and owner in history[-1]["reopened"] and owner not in history[-1]["validated"])


def historical_freeze(state) -> bool:
    """Keep the old freeze on disk as history while an authorized new paper is pending."""
    path = state.project / FREEZE_REL
    if not path.is_file() or state.is_done("S19_human_review") or state.decision("manuscript_human_reviewed"):
        return False
    history = state.data.get("rebuilds", [])
    return bool(history and "S19_human_review" in history[-1]["stages"]
                and history[-1].get("prior_freeze_sha256") == _sha256(path))


def freeze_expected(state) -> bool:
    """An earlier freeze cannot silently disappear when its stages are reopened."""
    history = state.data.get("rebuilds", [])
    return bool(state.is_done("S19_human_review") or history and history[-1].get("prior_freeze_sha256"))


# These specific additional consumers inspect shared files or backstage sources.
# Never extend this mapping to whole directories, raw data, author files or freezes.
_CONSUMERS = {
    "S07_artifacts": {"medical_benchmark": (".wf/benchmark_science_lock.json",)},
    "S09_results": {"medical_display_production": ("01_protocol/display_review.json",)},
    "S16_discussion": {"discussion_ready": (".wf/discussion_materials.md", ".wf/discussion_outline.md")},
    "S17_assemble": {"executor_acceptance": (".wf/executor_acceptance_science.json",),
                     "numbers_have_provenance": ("07_manuscript/claim_bindings.json",)},
}


def _owners(state, pipe, stage):
    # Custom support outputs only receive presence checks. Presence cannot replace
    # the byte receipt of an earlier revision.
    if not pipe.stage("S06_protocol_final").index <= stage.index <= pipe.stage("S18_independent_review").index:
        return set()
    checks = {g["check"] for g in stage.gate}
    declared = next(row["outputs"] for row in pipe.raw["stage"] if row["id"] == stage.id)
    files = set(declared) & set(stage.outputs) if "outputs_exist" in checks else set()
    for check, consumers in _CONSUMERS.get(stage.id, {}).items():
        if check in checks:
            files.update(consumers)
    # Only actual plan entries in the display owner's own tree can qualify.
    plan = state.project / "01_protocol/artifact_plan.json"
    if stage.id in {"S10_tables", "S11_figures"} and "medical_display_production" in checks and plan.is_file():
        kind, prefix = ("tables", "04_tables/") if stage.id == "S10_tables" else ("figures", "05_figures/")
        data = json.loads(plan.read_text(encoding="utf-8"))
        for group in ("main_" + kind, "supp_" + kind):
            for item in data.get(group, []):
                for field in ("file", "script", "pdf", "preview"):
                    rel = item.get(field)
                    if isinstance(rel, str) and rel.startswith(prefix):
                        files.add(rel)
    return files


def begin(state, pipe, target, why):
    """Prepare an explicit reset without modifying a revision, freeze or project source."""
    from .checks import Ctx
    from .checks.revisions import revision_rounds_closed
    from .scientificfreeze import verify

    if not why.strip():
        raise ValueError("Record the actual authorization and reason for this rebuild")
    if state.data.get("active_revision_round"):
        raise ValueError("Close the active revision before starting a new rebuild")
    current = pipe.stage(state.current)
    prior = revision_rounds_closed(Ctx(pipe, state, state.project, current, {}))
    if not prior.ok:
        raise ValueError(prior.detail)
    stages = [stage.id for stage in pipe.stages[target.index:]]
    reopened = [stage.id for stage in pipe.stages[target.index:] if stage.index <= current.index
                or state.stage_info(stage.id).get("completed_at") or state.is_done(stage.id)]
    previous = state.stage_info("S19_human_review").get("completed_version")
    row = {"from": current.id, "to": target.id, "why": why.strip(), "at": _now(),
           "previous_version": previous or state.data.get("previous_pipeline_version", state.data["pipeline_version"]),
           "version": state.data["pipeline_version"], "stages": stages, "reopened": reopened,
           "rounds": {}, "scope": {}, "validated": {}}
    path = state.project / FREEZE_REL
    if "S19_human_review" in stages and (path.is_file() or freeze_expected(state)):
        if not historical_freeze(state):
            ok, errors, _ = verify(state.project)
            if not ok:
                raise ValueError("Existing freeze failed before rebuild: " + "; ".join(errors))
        row["prior_freeze_sha256"] = _sha256(path)
    candidates = set()
    for path in sorted((state.dir / "revisions").glob("R*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("review_stage") not in stages or record.get("status") != "complete":
            continue
        row["rounds"][path.name] = _sha256(path)
        candidates.update(record.get("validation", {}).get("artifact_hashes", {}))
        for item in record["items"]:
            for key in ("changed_files", "checked_files"):
                candidates.update(r["path"] for r in item.get(key, []) if not r.get("deleted"))
    for sid in reopened:
        paths = candidates & _owners(state, pipe, pipe.stage(sid)) if candidates else set()
        paths = {rel for rel in paths if not renewable(rel)}
        if paths:
            row["scope"][sid] = sorted(paths)
    return row


def observed(state, pipe, stage):
    """Observe only earlier revision paths with a real check at this reopened owner."""
    if not revisiting(state, stage.id):
        return {}
    paths = state.data["rebuilds"][-1]["scope"].get(stage.id, [])
    if not paths:
        return {}
    result = {}
    for rel in sorted(set(paths) & _owners(state, pipe, stage)):
        _, source = _safe_path(state.project, rel)
        if source.is_file() and source == state.project / rel:
            result[rel] = _sha256(source)
    return result


def record(state, pipe, stage, before, results):
    """Called only by advance. A failed, partial or unstable check yields no replacement."""
    if not before:
        return
    checks = [r.check for r in results]
    if any(r.blocking for r in results) or checks != [g["check"] for g in stage.gate]:
        return
    if any(state.pin_excludes(stage.id, spec.get("since")) for spec in stage.gate):
        return
    if before != observed(state, pipe, stage):
        raise ValueError("Rebuild files changed during owner validation. Rerun after inputs settle.")
    state.data["rebuilds"][-1]["validated"][stage.id] = {
        "at": _now(), "version": state.data["pipeline_version"], "checks": checks, "files": before,
    }


def scoped_correction(state, revision, path):
    """A later S12/S17 batch may have rechecked an already rebuilt owner in place."""
    history = state.data.get("rebuilds", [])
    if not history or state.current not in {"S12_reconcile", "S17_assemble"}:
        return
    row = history[-1]
    if state.current not in row["reopened"]:
        return
    proof = revision.get("validation", {})
    if (revision.get("status") != "complete" or not proof.get("ok")
            or revision.get("operation") == "verification"):
        return
    for owner in revision.get("validation_stages", []):
        prior = row["validated"].get(owner)
        if not prior or not state.is_done(owner):
            continue
        for rel, sha in proof.get("artifact_hashes", {}).items():
            if rel in prior["files"] and revision["baseline"].get(rel) != sha:
                prior.setdefault("corrections", {})[rel] = {"round": path.name, "sha256": sha}
                row.setdefault("correction_hashes", {})[path.name] = _sha256(path)


def replacements(state, problems):
    """Supersede only named old records, with the actual accepted bytes of each file."""
    bound = {}
    verified = {}
    for row in state.data.get("rebuilds", []):
        for name, digest in {**row["rounds"], **row.get("correction_hashes", {})}.items():
            if name not in verified:
                path = state.dir / "revisions" / name
                verified[name] = _sha256(path) if path.is_file() else None
            if verified[name] != digest:
                problems.append(f"{name}: original revision missing or changed since authorized rebuild")
                continue
            if name not in row["rounds"]:
                continue
            for owner, proof in row["validated"].items():
                if owner not in row["reopened"] or not state.is_done(owner) or not proof.get("checks"):
                    continue
                for rel, sha in proof["files"].items():
                    if rel in row["scope"].get(owner, ()):
                        correction = proof.get("corrections", {}).get(rel)
                        if correction and correction["round"] in row.get("correction_hashes", {}):
                            sha = correction["sha256"]
                        bound[name, rel] = {"path": rel, "sha256": sha, "owner": owner}
    return bound
