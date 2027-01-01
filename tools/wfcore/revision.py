"""Scoped revisions: owners supply rules; a review checkpoint is not rewound."""
from __future__ import annotations

import hashlib
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path

from .packagefreeze import _safe_path, _sha256
from .readiness import atomic_json
from .evidence import renewable

SCIENTIFIC_KINDS = {"study-design", "data", "analysis", "final-protocol"}
LIFECYCLE_CHECKS = {
    "no_future_artifacts", "single_section_written", "temp_clean", "revision_rounds_closed",
    "manuscript_review_package_current", "s19_review_release_explicit", "review_round_approved", "scientific_master_frozen",
    "bundle_matches_freeze", "submission_audit_matches_freeze",
}
REVIEW_OUTPUTS = {"07_manuscript/human_review.md", "07_manuscript/scientific_master_freeze.json",
                  "08_submission/package_human_review.md", "08_submission/package_review_freeze.json",
                  "08_submission/independent_submission_audit.md"}


def discussion_wording_item(item: dict) -> bool:
    return (item.get("kind") == "discussion" and item.get("change_type") == "wording"
            and item.get("owning_stage", "S16_discussion") == "S16_discussion")


def active(project: Path) -> dict | None:
    state = project / ".wf/state.json"
    if not state.is_file():
        return None
    data = json.loads(state.read_text(encoding="utf-8"))
    round_id = data.get("active_revision_round")
    return json.loads((state.parent / "revisions" / f"{round_id}.json").read_text(encoding="utf-8")) if round_id else None


_AUTHOR_DELIVERY = "08_submission/submission_packages"
_SNAPSHOT_EXCLUDED = {"temp", "08_submission/releases", "07_manuscript/review_packages", _AUTHOR_DELIVERY}
_TRACKED_WORKFLOW_WRITING = {".wf/discussion_materials.md", ".wf/discussion_outline.md"}


def _office_lock(rel):
    return (rel.startswith(("04_tables/", "08_submission/")) and rel.rsplit("/", 1)[-1].startswith("~$")
            and rel.lower().endswith((".docx", ".xlsx", ".pptx")))


def project_baseline(record):
    """Legacy snapshots may contain editable handoff copies tracked by delivery-status."""
    return {rel: identity for rel, identity in record.get("baseline", {}).items()
            if not rel.startswith(_AUTHOR_DELIVERY + "/") and not _office_lock(rel)}


def _snapshot_excluded(rel, name):
    if name in {"__pycache__", ".gitkeep"} or rel in _SNAPSHOT_EXCLUDED:
        return True
    if not rel.startswith(".wf/"):
        return False
    return not (rel in _TRACKED_WORKFLOW_WRITING or (
        rel.startswith((".wf/executor_acceptance_", ".wf/benchmark_")) and rel.endswith(".json")
    ))


def _regular_files(root, *, skip, include_file=None, skipped_links=None):
    """Walk local data without entering excluded directories or following mount links."""
    pending = [(root, "")]
    while pending:
        directory, prefix = pending.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                rel = f"{prefix}/{entry.name}" if prefix else entry.name
                if skip(rel, entry.name):
                    continue
                metadata = entry.stat(follow_symlinks=False)
                attributes = getattr(metadata, "st_file_attributes", 0)
                is_directory = stat.S_ISDIR(metadata.st_mode)
                if stat.S_ISLNK(metadata.st_mode) or (
                    is_directory and attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                ):
                    # In particular, a Windows junction may report itself as a directory.
                    # External scientific inputs continue to use their own declared receipts.
                    if skipped_links is not None:
                        skipped_links.add(rel)
                    continue
                if is_directory:
                    pending.append((entry.path, rel))
                elif stat.S_ISREG(metadata.st_mode) and (include_file is None or include_file(rel)):
                    yield Path(entry.path), rel, metadata


def _file_identity(path, rel, metadata):
    if rel.startswith("02_data/raw/") or "/cache/" in rel or "/fulltext/" in rel:
        return f"stat:{metadata.st_size}:{metadata.st_mtime_ns}"
    return _sha256(path)


def snapshot(project: Path, *, progress=None, skipped_links=None) -> dict[str, str]:
    """Bind deliverables, sources and small evidence; large raw/cache trees use file stats.

    This detects accidental scope drift, not malicious same-privilege timestamp forgery.
    Acquisition/reference integrity gates still independently validate their real receipts.
    """
    result = {}
    for path, rel, metadata in _regular_files(project, skip=_snapshot_excluded, skipped_links=skipped_links,
                                              include_file=lambda rel: not _office_lock(rel)):
        if progress is not None:
            progress(rel.split("/", 1)[0] if "/" in rel else "project root", len(result))
        result[rel] = _file_identity(path, rel, metadata)
    return result


def input_signature(project: Path, revision: dict, files: dict | None = None, *, progress=None) -> str:
    from . import paths
    from .state import State
    state = State(project).load()
    root = paths.repo_root()
    engine = {}
    for folder in ("tools", "pipeline", "reference"):
        directory = root / folder
        if not directory.is_dir():
            continue
        for path, rel, _ in _regular_files(directory, skip=lambda rel, name: name == "__pycache__",
                                            include_file=lambda rel: Path(rel).suffix.lower() in {".py", ".r", ".toml", ".md"}):
            if progress is not None:
                progress(f"engine {folder}", len(engine))
            engine[f"{folder}/{rel}"] = _sha256(path)
    files = snapshot(project, progress=progress) if files is None else files
    # Project-local join files already participate in snapshot. Follow only actually
    # consumed external references using cheap stat identity, not full source rereads.
    join_external_inputs = {}
    acquisition = project / "02_data/acquisition_manifest.json"
    if acquisition.is_file():
        manifest = json.loads(acquisition.read_text(encoding="utf-8"))
        analysis = manifest.get("analysis_dataset", {})
        if isinstance(analysis, dict) and analysis.get("relationship") == "complex_join":
            from .datasources import input_path
            steps = analysis.get("join_steps", [])
            if not isinstance(steps, list):
                raise ValueError("complex_join join_steps must be an array, not silently ignored")
            for step in steps:
                if not isinstance(step, dict) or not isinstance(step.get("inputs"), list) or not isinstance(step.get("output"), dict):
                    raise ValueError("complex_join step input/output references are invalid")
                for item in [*step["inputs"], step["output"]]:
                    if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                        raise ValueError("complex_join data reference is missing")
                    ref = item["path"]
                    if ref.startswith("data:") and ref not in join_external_inputs:
                        source = input_path(project, ref)  # Missing/unauthorized references fail.
                        if not source.is_file():
                            raise ValueError(f"complex_join data reference is not a file: {ref}")
                        stat = source.stat()
                        join_external_inputs[ref] = {"resolved_path": str(source), "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    from .buildproof import load as build_receipts
    allowed = set(revision.get("allowed_files", []))
    resolved_project = project.resolve()
    source_identities = {}
    observed={}
    for output,receipt in build_receipts(project).items():
        if output not in allowed:continue
        inputs={}
        for name in receipt.get("sources",{}):
            if name in receipt.get("engine_inputs",[]):continue
            if name not in source_identities:
                path = Path(name)
                try:
                    rel = path.resolve().relative_to(resolved_project).as_posix()
                    digest = files.get(rel)
                except ValueError:
                    digest = None
                source_identities[name] = digest if digest is not None else _sha256(path) if path.is_file() else None
            inputs[name] = source_identities[name]
        observed[output]={"inputs":inputs,"entrypoints":receipt.get("entrypoints",[]),"parameters":receipt.get("parameters",{})}
    payload = {"files": {r: h for r, h in files.items() if not renewable(r)},
               "engine": engine, "decisions": state.data.get("decisions", {}),
               "pipeline_version": state.data.get("pipeline_version"), "engine_pin": state.data.get("engine_pin"),
               "config": state.config(), "scope": revision.get("allowed_files", []),
               "checks": revision.get("checks", []), "stages": revision.get("validation_stages", []),"observed_build_inputs":observed,
               "join_external_inputs": join_external_inputs}
    if revision.get("journal_archive_controls"):
        from .journalrevision import archive_control_hashes
        payload["journal_archive_controls"] = archive_control_hashes(project, revision)
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def permits(project: Path, stage: str) -> bool:
    revision = active(project)
    return bool(revision and revision.get("schema_version") == 2 and revision.get("status") == "active"
                and stage in revision.get("validation_stages", []))


def guard_outputs(project: Path, outputs: list[Path]) -> None:
    revision = active(project)
    if not revision:
        return
    if revision.get("status") == "collecting":
        raise ValueError("feedback collection is open; seal the batch before building")
    if revision.get("schema_version") != 2:
        return  # Finish an already-open legacy round using its existing stage gates.
    allowed = set(revision.get("allowed_files", []))
    for path in outputs:
        try:
            rel = path.resolve().relative_to(project.resolve()).as_posix()
        except ValueError as exc:
            raise ValueError("revision output leaves the project") from exc
        if rel not in allowed:
            raise ValueError(f"out-of-scope build: {rel}; declare its dependency before writing")


def scope_problems(project: Path, revision: dict, files: dict | None = None, *, reference_problems=None, check_journal_items=True) -> list[str]:
    before, now = project_baseline(revision), snapshot(project) if files is None else files
    allowed = set(revision.get("allowed_files", []))
    changed = {rel for rel in set(before) | set(now) if before.get(rel) != now.get(rel)}
    archived = {rel: digest for rel, digest in revision.get("journal_archive_files", {}).items() if not _office_lock(rel)}
    archived_origins = {"08_submission/" + rel.split("/", 3)[-1] for rel in archived}
    from .journalrevision import archive_control_hashes
    archived_controls = revision.get("journal_archive_controls", {})
    archived_origins.update(".wf/" + rel.split("/", 3)[-1] for rel in archived_controls)
    # Only renewable source receipts/cache and backstage QC can be control maintenance.
    # Manuscripts, results, scripts, figures and tables are never exempt.
    def maintenance(rel):
        if renewable(rel):
            return True
        if rel in archived_origins and rel in before and rel not in now:
            return True  # Restoration/drift of the archived copy is checked separately below.
        return False
    # Only journal.py begin can register a move. An extra copy in an older archive
    # must not be accepted merely because its bytes also match an active file.
    problems = [f"unplanned change: {rel}" for rel in sorted(changed - archived.keys())
                if rel.startswith("08_submission/journal_archives/") or (rel not in allowed and not maintenance(rel))]
    problems.extend(f"journal archive missing or changed: {rel}" for rel, expected in sorted(archived.items()) if now.get(rel) != expected)
    problems.extend(f"journal archive missing or changed: {rel}" for rel, actual in archive_control_hashes(project, revision).items()
                    if actual != archived_controls[rel])
    if check_journal_items:
        from .journalrevision import obsolete_items
        obsolete = obsolete_items(project, revision)
        if obsolete:
            problems.append("Obsolete journal items need explicit settlement with rework.py supersede-journal: " + ", ".join(obsolete))
    if revision.get("presentation_candidate"):
        if reference_problems is None:
            from .evidence import reference_renewal_problems
            reference_problems = reference_renewal_problems(project, before, now)
        problems.extend(reference_problems)
    narrative_guard = revision.get("discussion_notes_guard")
    if narrative_guard:
        from .discussion import notes_outside_discussion_hash
        notes = project / "03_analysis/notes.md"
        if (not notes.is_file() or notes_outside_discussion_hash(notes.read_text(encoding="utf-8")) != narrative_guard):
            problems.append("non-Discussion analysis notes changed in a narrative-only revision; use a scientific source-owned item")
    return problems


def plan_scope(project: Path, pipeline, revision: dict) -> None:
    from .dependencies import closure
    sources = sorted({rel.replace("\\", "/") for item in revision["items"] for rel in item["affected_sources"]})
    assembly = revision["review_stage"] == "S17_assemble"
    later_outputs = {rel for stage in pipeline.stages_after("S17_assemble") for rel in stage.outputs} if assembly else set()
    forbidden = {r.casefold() for r in later_outputs} | {"07_manuscript/full_manuscript.md"}
    for rel in sources:
        normalized, _ = _safe_path(project, rel)
        if assembly and (rel != normalized or rel.casefold().startswith(("00_input/", "08_submission/"))
                         or rel.casefold() in forbidden):
            raise ValueError("At S17 name the actual pre-review source. Reassemble the complete paper from its sections.")
        if rel.startswith("08_submission/journal_archives/"):
            raise ValueError("journal archives are immutable; edit the current submission source")
    narrative_notes = ("03_analysis/notes.md" in sources and all(discussion_wording_item(item)
                       for item in revision["items"] if "03_analysis/notes.md" in item["affected_sources"]))
    if narrative_notes and "discussion_notes_guard" not in revision:
        from .discussion import notes_outside_discussion_hash
        notes = project / "03_analysis/notes.md"
        if not notes.is_file() or revision.get("baseline", {}).get("03_analysis/notes.md") != _sha256(notes):
            raise ValueError("Declare the Discussion narrative revision before editing analysis notes")
        revision["discussion_notes_guard"] = notes_outside_discussion_hash(notes.read_text(encoding="utf-8"))
    elif not narrative_notes:
        revision.pop("discussion_notes_guard", None)
    validity_sources = [r for r in sources if not (narrative_notes and r == "03_analysis/notes.md")]
    early_checkpoint = revision["review_stage"] in {"S07_artifacts", "S08_methods", "S10_tables", "S11_figures", "S12_reconcile"}
    rebuild = set()
    for item in revision["items"]:
        rebuild.update(closure(project, item["affected_sources"], change_type=item["change_type"],
                               baseline_documents=revision.get("baseline_documents"), extra_edges=revision.get("dependency_edges"),
                               materialized_only=early_checkpoint))
    journal_change = any(i["kind"] in {"journal", "journal-switch"} for i in revision["items"])
    if journal_change:
        # Choosing a different journal legitimately affects its whole derived package,
        # never the accepted scientific master. It still does not replay completed stages.
        from .journalrevision import managed_path
        rebuild.update(rel for rel in revision["baseline"] if managed_path(rel) and (project / rel).is_file())
        rebuild.update(output for sid in ("S20_journal", "S21_authors", "S22_polish", "S23_package")
                       for output in pipeline.stage(sid).outputs if output.startswith("08_submission/"))
    # Never automatically rewrite a journal layer while scientific approval is pending.
    if assembly or revision["review_stage"] == "S19_human_review":
        rebuild = {r for r in rebuild if not r.startswith("08_submission/")}
    if assembly:
        rebuild.difference_update(later_outputs)
    stages = {item["owning_stage"] for item in revision["items"]}
    if any(r.startswith("03_analysis/") or r in {"01_protocol/protocol_final.md", "01_protocol/analysis_contract.json"} for r in validity_sources):
        stages.add("S06_protocol_final")
        rebuild.update({"01_protocol/study_facts.json", "01_protocol/writing_readiness.json",
                        "01_protocol/analysis_contract.json", "01_protocol/protocol_final.md", "01_protocol/protocol_diff.md"})
    if any(r.startswith("04_tables/") for r in rebuild):
        stages.add("S10_tables")
    if any(r.startswith("05_figures/") for r in rebuild):
        stages.add("S11_figures")
    if any(r.startswith("08_submission/bundle/") for r in rebuild):
        stages.add("S23_package")
    if set(rebuild) & {"08_submission/integration/full_manuscript.md", "08_submission/integration/supplementary_methods.md"}:
        stages.add("S22_polish")
    # The shared ledger is also an output of Results and tables. Regenerating
    # manuscript bindings at assembly must not grant table-builder permissions.
    # Keep the ledger consumers' actual numeric checks below.
    shared = "07_manuscript/claim_bindings.json"
    binding_consumer = assembly and shared in rebuild and shared not in sources
    for stage in pipeline.stages:
        if stage.id in {"S18_independent_review", "S19_human_review", "S24_package_human_review", "S25_submission_audit"}:
            continue
        if (set(stage.outputs) & rebuild) - ({shared} if binding_consumer else set()):
            stages.add(stage.id)
    if any(r.startswith("07_manuscript/") for r in rebuild):
        stages.add("S17_assemble")
    if ".wf/early_review.json" in rebuild:
        stages.add("S12_reconcile")
    substantive = any(i["change_type"] == "scientific" for i in revision["items"])
    scientific_inputs = substantive or any(r.startswith(("02_data/", "03_analysis/")) or r in {
        "01_protocol/protocol_v1.md", "01_protocol/protocol_final.md", "01_protocol/analysis_contract.json"} for r in validity_sources)
    if substantive and revision["review_stage"] == "S19_human_review":
        stages.add("S18_independent_review")
        if any(r.startswith(("04_tables/", "05_figures/", "03_analysis/results/")) for r in rebuild):
            stages.add("S12_reconcile")
    stages.discard(revision["review_stage"])
    stages.update(revision.get("extra_validation_stages", []))
    if assembly:
        # Initial assembly has owners on both sides of S12. A Discussion edit
        # retains the earlier verdict only when its actual inputs still verify.
        from .earlyreview import ASSEMBLY_SECTIONS
        if (set(sources) & ASSEMBLY_SECTIONS.keys() or any(r.startswith(
                ("01_protocol/", "02_data/", "03_analysis/", "04_tables/", "05_figures/"))
                for r in validity_sources)):
            stages.add("S12_reconcile")
        if any(r.startswith("02_data/") for r in validity_sources):
            stages.add("S04_data")
        if any(r.startswith(("02_data/", "03_analysis/")) for r in validity_sources):
            stages.add("S05_analysis")
        stages.add("S17_assemble")
        if any(pipeline.stage(sid).index > pipeline.stage("S17_assemble").index for sid in stages):
            raise ValueError("An assembly correction cannot authorize a future review or package stage")
        revision["assembly_route"] = ("reviewed_science" if "S12_reconcile" in stages else "first_assembly")
    if early_checkpoint:
        # Early scientific corrections cannot demand a not-yet-written manuscript
        # or construct future publication assets just because they are consumers.
        cutoff = pipeline.stage(revision["review_stage"]).index
        stages = {sid for sid in stages if pipeline.stage(sid).index <= cutoff}
        if revision["review_stage"] != "S12_reconcile":
            stages.add(revision["review_stage"])
        rebuild = {rel for rel in rebuild if (project/rel).exists() or rel in sources}
    # A copyedit owned by S19 still uses content checks, not S19's approval lifecycle.
    checks = []
    if binding_consumer:
        for sid in ("S10_tables", "S09_results", "S19_human_review"):
            for spec in pipeline.stage(sid).gate:
                if spec["check"] == "numbers_have_provenance":
                    checks.append({"stage": "S17_assemble", "spec": spec})
    for sid in sorted(stages, key=lambda s: pipeline.stage(s).index):
        for spec in pipeline.stage(sid).gate:
            if spec["check"] in LIFECYCLE_CHECKS:
                continue
            if spec["check"] == "journal_workspace_ready" and revision["review_stage"] == "S19_human_review":
                continue
            # Pristine means a first journal copy, not a revised integration layer.
            if spec["check"] == "journal_workspace_ready":
                spec = {**spec, "require_pristine": False}
            if not assembly and not scientific_inputs and spec["check"] == "data_acquisition_complete":
                continue  # Unplanned raw/manifest drift is still rejected by scope/signature checks.
            if not assembly and not scientific_inputs and spec["check"] == "writing_ready":
                spec = {**spec, "reuse_analysis": True}
            checks.append({"stage": sid, "spec": spec})
    consistency = ("manuscript_structure", "assembly_matches_sources", "supplementary_methods_clean",
                   "citekeys_resolve", "numbers_have_provenance", "artifact_refs_consistent", "executor_acceptance")
    if revision["review_stage"] == "S19_human_review":
        for spec in pipeline.stage("S19_human_review").gate:
            if spec["check"] in consistency:
                checks.append({"stage": "S19_human_review", "spec": spec})
    elif revision["review_stage"] in {"S24_package_human_review","S25_submission_audit"}:
        for spec in pipeline.stage("S24_package_human_review").gate:
            if spec["check"] not in LIFECYCLE_CHECKS | {"outputs_exist", "md_sections", "decision_recorded"}:
                checks.append({"stage": "S24_package_human_review", "spec": spec})
    unique = {json.dumps(row, sort_keys=True): row for row in checks}
    if not assembly and not scientific_inputs:
        unique={k:row for k,row in unique.items() if row["spec"]["check"]!="data_acquisition_complete"}
    controls = set()
    for stage, control in (("S07_artifacts", ".wf/benchmark_science_lock.json"),
                           ("S20_journal", ".wf/benchmark_journal_lock.json"),
                           ("S17_assemble", ".wf/executor_acceptance_science.json"),
                           ("S22_polish", ".wf/executor_acceptance_journal_pre.json"),
                           ("S23_package", ".wf/executor_acceptance_journal_final.json")):
        if stage in stages: controls.add(control)
    if any(sid[:3] in {"S13", "S14", "S15", "S16", "S17"} for sid in stages):
        controls.add("06_refs/usage.json")
    for sid in stages:
        for output in pipeline.stage(sid).outputs:
            if (output.endswith(("manifest.json", "qc_report.json", "_review.md", "_qc.md", "moved_to_legend.md"))
                    or output in {"08_submission/package_content_baseline.json", "08_submission/portal_fields.json"}):
                controls.add(output)
    if any(r.startswith("08_submission/bundle/") for r in rebuild):
        controls.update({"08_submission/bundle/manifest.json", "08_submission/package_content_baseline.json",
                         "08_submission/portal_fields.json"})
    if revision.get("resume_from_science"):
        controls.add("08_submission/integration/journal_workspace.json")
    if "S20_journal" in stages:
        controls.add("08_submission/journal_context.json")
    if "S21_authors" in stages and "00_input/author_info.json" in sources:
        # A new journal can require one previously unanswered author decision.
        # Allow its source-bound receipt only for a scoped shared-author edit.
        controls.add("01_protocol/governance.json")
    if "S05_analysis" in stages:
        controls.update({"03_analysis/analysis_log.md", "03_analysis/notes.md", "03_analysis/method_scan.md"})
    if "S16_discussion" in stages:
        controls.update({".wf/discussion_materials.md", ".wf/discussion_outline.md"})
    if "S12_reconcile" in stages:
        controls.add("07_manuscript/reconciliation.md")
    if "S12_reconcile" in stages or revision["review_stage"] == "S12_reconcile":
        controls.add(".wf/early_review.json")
        early = project/".wf/early_review.json"
        sequence = json.loads(early.read_text(encoding="utf-8")).get("sequence",0) if early.is_file() else 0
        controls.update(f".wf/review_inbox/E{n:03d}.md" for n in (max(1,sequence),sequence+1))
    if "S22_polish" in stages:
        controls.update({"08_submission/integration/polish_report.json", "08_submission/integration/polish_log.md"})
        controls.add("08_submission/integration/presentation_map.json")
        controls.update("08_submission/integration/prepolish/"+name for name in
                        ("facts.json","full_manuscript.md","supplementary_methods.md","title_page.md",
                         "statements.md","figure_legends.md","supplementary_figure_legends.md"))
        if revision.get("resume_from_science") or any(i["change_type"] == "administrative" for i in revision["items"]):
            controls.update({"08_submission/integration/prepolish/" + name for name in
                             ("facts.json", "full_manuscript.md", "supplementary_methods.md", "title_page.md", "statements.md")})
    if substantive:
        for sid in stages & {"S18_independent_review"}:
            controls.update(pipeline.stage(sid).outputs)
    revision.update({"rebuild_files": sorted(rebuild), "validation_stages": sorted(stages),
                     "checks": list(unique.values()), "allowed_files": sorted((rebuild | controls) - REVIEW_OUTPUTS),
                     "requires_independent_science_review": substantive,
                     "reuse_files": sorted(set(revision.get("baseline", {})) - ((rebuild | controls) - REVIEW_OUTPUTS))})


def add_dependency(project: Path, pipeline, path: Path, revision: dict, source: str, output: str, why: str) -> None:
    """Extend a discovered consumer edge, not user feedback or permission to edit its inputs."""
    if revision.get("schema_version") != 2 or revision.get("status") != "active" or len(why.strip()) < 30:
        raise ValueError("dependency extension needs an active sealed round and a concrete reason")
    source, _ = _safe_path(project, source); output, _ = _safe_path(project, output)
    if source not in revision["allowed_files"]:
        raise ValueError("dependency must originate in the existing affected closure")
    if output.startswith((".wf/", "temp/", "02_data/raw/", "08_submission/releases/", "08_submission/journal_archives/")):
        raise ValueError("dependency cannot authorize raw, control or frozen-release writes")
    if not any(i["change_type"]=="scientific" for i in revision["items"]) and (
            output.startswith(("02_data/","03_analysis/")) or output in {
                "01_protocol/protocol_v1.md","01_protocol/protocol_final.md","01_protocol/analysis_contract.json","01_protocol/study_facts.json"}):
        raise ValueError("a presentation dependency cannot authorize scientific input/result changes")
    if revision["review_stage"] in {"S24_package_human_review","S25_submission_audit"} and not output.startswith("08_submission/"):
        raise ValueError("journal dependency cannot authorize changing the scientific master")
    if revision["review_stage"] == "S17_assemble" and (output.startswith(("00_input/", "08_submission/"))
            or any(output in stage.outputs for stage in pipeline.stages_after("S17_assemble"))):
        raise ValueError("An assembly correction cannot add a future review or submission output")
    row = {"input":source, "output":output, "why":why.strip()}
    edges = revision.setdefault("dependency_edges", [])
    if not any(e["input"] == source and e["output"] == output for e in edges):
        edges.append(row)
    plan_scope(project,pipeline,revision); revision.pop("validation",None)
    atomic_json(path,revision)


def _selected_checks(state, revision):
    """The same pinned, de-duplicated rules apply at validation and evidence refresh."""
    seen = set()
    for row in revision["checks"]:
        spec = row["spec"]
        if spec["check"] == "literature_coverage" and spec.get("since") == "1.42.0":
            from .benchmarkmetrics import current_rules
            if not current_rules(state.project):
                continue
        if spec["check"] in {"prose_not_lists", "display_numbering_consistent", "journal_profile_valid", "discussion_ready", "early_original_article_review", "section_medical_polished"} and state.pin_excludes(row["stage"], spec.get("since")):
            continue
        contextual = spec["check"] in {"outputs_exist", "handoff_recorded", "decision_recorded", "reference_provenance"}
        identity = json.dumps([row["stage"] if contextual else None, spec], sort_keys=True)
        if identity in seen:
            continue
        seen.add(identity)
        yield row


def validate(project: Path, pipeline, state, revision: dict, *, check_identities: dict | None = None,
             files: dict | None = None) -> tuple[list, str, dict]:
    from . import checks
    from .checks import Ctx, Result
    checks.load_all()
    files = snapshot(project) if files is None else files
    problems = scope_problems(project, revision, files)
    results = [Result(not problems, "revision_scope_unchanged",
                      f"{len(problems)} issue(s): " + "; ".join(problems) if problems else "unaffected files preserved")]
    if problems:
        # Resolve the actual scope first; no expensive dependent check has passed yet.
        return results, input_signature(project, revision, files), files
    from .gatecache import Receipts, descriptor
    receipts = Receipts(project,pipeline,state)
    recorded = []
    from .timings import CheckTiming
    from .gates import PREREQUISITE_CHECKS
    timing = CheckTiming(project, "revision")

    def evaluate(row):
        spec = row["spec"]
        stage = pipeline.stage(row["stage"])
        fn = checks.get(spec["check"])
        cache_id = None
        started = timing.start(stage.id, spec["check"])
        reused = False
        try:
            cache_id = receipts.identity(stage,spec)
            result = receipts.get(cache_id)
            reused = result is not None
            stable = True
            if result is None:
                result = fn(Ctx(pipeline, state, project, stage, spec))
                stable = cache_id == receipts.identity(stage, spec)
                if stable:
                    receipts.put(cache_id,result)
            if cache_id and not stable:
                result = Result(False, spec["check"], "check inputs changed during validation; rerun after inputs settle")
            if check_identities is not None:
                key = descriptor(stage, spec)
                if cache_id and result.ok and stable:
                    check_identities[key] = cache_id
                else:
                    check_identities.pop(key, None)
        except Exception as exc:
            result = Result(False, spec["check"], f"{type(exc).__name__}: {exc}")
        if "severity" in spec and not result.ok:
            result.severity = spec["severity"]
        timing.end(stage.id, spec["check"], started, result, reused)
        timing.save()
        return result, cache_id

    for row in _selected_checks(state, revision):
        result, cache_id = evaluate(row)
        if cache_id:
            recorded.append((len(results), row, cache_id))
        results.append(result)
        if result.blocking and result.check in PREREQUISITE_CHECKS:
            results.append(Result(False, "dependent_checks_pending", "Required inputs failed; remaining scoped checks are pending."))
            break
    # A later live-source gate may renew evidence consumed by an earlier pure check.
    # Recheck only those changed identities once, without repeating live requests/stages.
    for index, row, old_identity in recorded:
        if old_identity != receipts.identity(pipeline.stage(row["stage"]), row["spec"]):
            results[index], _ = evaluate(row)
    receipts.save()
    # Checks may renew evidence, but must never alter authored sources while certifying them.
    after = snapshot(project)
    drift = {r for r in set(files) | set(after) if not renewable(r) and files.get(r) != after.get(r)}
    if drift:
        results.append(Result(False, "validation_source_drift", ", ".join(sorted(drift))))
    if revision.get("presentation_candidate"):
        from .evidence import reference_evidence, reference_renewal_problems
        if any(reference_evidence(r) and files.get(r) != after.get(r) for r in set(files) | set(after)):
            problems = reference_renewal_problems(project, revision.get("baseline", {}), after)
            results.append(Result(not problems, "reference_evidence_unchanged",
                                  "; ".join(problems[:8]) or "new retrieval events preserve verified source identity/content"))
    return results, input_signature(project, revision, after), after


def validated_deletions(revision: dict) -> list[str]:
    """Read checked removals, including older receipts that recorded only survivors."""
    proof = revision.get("validation", {})
    if not proof.get("ok") or not isinstance(proof.get("artifact_hashes"), dict):
        return []
    allowed = set(revision.get("allowed_files", []))
    baseline = project_baseline(revision)
    missing = {rel for rel in baseline if rel in allowed and rel not in proof["artifact_hashes"] and not renewable(rel)}
    deleted = proof.get("deleted_files", sorted(missing))
    if not isinstance(deleted, list) or any(not isinstance(rel, str) or rel not in missing for rel in deleted):
        raise ValueError("deleted-file validation must name absent, allowed baseline files")
    return sorted(set(deleted))


def check_round(project: Path, pipeline, state, path: Path, revision: dict) -> int:
    if revision.get("status") != "active":
        raise ValueError("seal the feedback batch before checking")
    if revision.get("schema_version") != 2:
        raise ValueError("finish the legacy round through its recorded stage gates")
    current = snapshot(project)
    if revision.get("presentation_candidate"):
        from .presentationdelta import classify
        revision["content_classification"] = classify(project, revision, current=current)
        atomic_json(path, revision)
        if revision["content_classification"]["class"] != "presentation":
            print(json.dumps(revision["content_classification"], ensure_ascii=False))
            print("Changed science needs its source-owned scientific item; uncertain wording needs actual --meaning-review, never a numeric-only waiver.")
            return 2
    previous = revision.get("validation",{})
    try:
        age = (datetime.now(timezone.utc)-datetime.fromisoformat(previous.get("checked_at",""))).total_seconds()
    except (ValueError, TypeError):
        age = -1
    evidence = {r:h for r,h in current.items() if renewable(r)}
    if (previous.get("ok") and 0 <= age < 86400 and
            previous.get("input_signature") == input_signature(project,revision,current) and
            previous.get("renewable_evidence") == evidence and
            not any(r["stage"] in {"S13_reflib","S25_submission_audit"} for r in revision["checks"])):
        print("Scoped checks reused: exact files/rules/configuration/evidence unchanged; freshness not extended")
        return 0
    check_identities = {}
    results, signature, files = validate(project, pipeline, state, revision, check_identities=check_identities, files=current)
    from .determinism import content_sha256
    revision["validation"] = {"input_signature": signature, "ok": not any(r.blocking for r in results),
                              "checked_at": datetime.now(timezone.utc).isoformat(),
                              "artifact_hashes": {rel: (h if not h.startswith("stat:") else _sha256(project / rel))
                                                  for rel, h in files.items() if rel in revision["allowed_files"] and not renewable(rel)},
                              "deleted_files": sorted(rel for rel in project_baseline(revision)
                                                      if rel in revision["allowed_files"] and rel not in files and not renewable(rel)),
                              "artifact_content": {rel: content_sha256(project / rel) for rel in files
                                                   if rel in revision["allowed_files"] and not renewable(rel)
                                                   and (Path(rel).suffix.lower() in {".docx", ".xlsx"}
                                                        or rel in {"04_tables/manifest.json", "05_figures/qc/qc_report.json"})},
                              "renewable_evidence": {r: h for r, h in files.items() if renewable(r)},
                              "check_identities": check_identities,
                              "results": [{"check": r.check, "ok": r.ok, "detail": r.detail,
                                           "severity": r.severity} for r in results]}
    atomic_json(path, revision)
    for result in results:
        if not result.ok:
            print(f"[{result.label}] {result.check}: {result.detail}")
    print(f"Scoped checks: {sum(r.ok for r in results)}/{len(results)}; checkpoint remains {state.current}")
    return 0 if revision["validation"]["ok"] else 2


def refresh_evidence(project: Path, pipeline, state, revision: dict, *, observed=None):
    """On close, changed evidence reruns its actual gates, not every manuscript check."""
    from . import checks
    from .checks import Ctx
    all_current = snapshot(project) if observed is None else observed
    current = {r: h for r, h in all_current.items() if renewable(r)}
    if revision.get("presentation_candidate"):
        from .evidence import reference_renewal_problems
        problems = reference_renewal_problems(project, revision.get("baseline", {}), all_current)
        if problems:
            raise ValueError("renewed evidence is invalid: " + "; ".join(problems[:8]))
    if current == revision.get("validation", {}).get("renewable_evidence"):
        return None
    checks.load_all()
    # Reuse a pure check only when the exact successfully validated inputs still match.
    # A check being cacheable does not exempt it from changed reference/guideline evidence.
    # Unknown/live checks remain conservative, including in legacy rounds without identities.
    from .gatecache import INPUTS, Receipts, descriptor
    receipts = Receipts(project, pipeline, state)
    checked = revision.get("validation", {})
    identities = dict(checked.get("check_identities", {}))
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(checked.get("checked_at", ""))).total_seconds()
    except (ValueError, TypeError):
        age = -1
    bound_round = bool(checked.get("ok") and 0 <= age < 86400
                       and checked.get("input_signature") == input_signature(project, revision, all_current))
    failures = []
    refreshed = []
    rows = list(_selected_checks(state, revision))
    # Renew live/unknown evidence before checking pure consumers of that evidence.
    rows.sort(key=lambda row: row["spec"]["check"] in INPUTS)
    for row in rows:
        spec = row["spec"]
        stage = pipeline.stage(row["stage"])
        key = descriptor(stage, spec)
        cache_id = receipts.identity(stage, spec)
        if bound_round and cache_id and identities.get(key) == cache_id:
            continue
        result = receipts.get(cache_id)
        stable = True
        if result is None:
            result = checks.get(spec["check"])(Ctx(pipeline, state, project, stage, spec))
            stable = cache_id == receipts.identity(stage, spec)
            if stable:
                receipts.put(cache_id, result)
        if cache_id and not stable:
            from .checks import Result
            result = Result(False, spec["check"], "check inputs changed during evidence refresh; rerun scoped checks")
        if "severity" in spec and not result.ok:
            result.severity = spec["severity"]
        if result.blocking:
            failures.append(f"{result.check}: {result.detail}")
        if cache_id and result.ok and stable:
            identities[key] = cache_id
        else:
            identities.pop(key, None)
        refreshed.append({"check": result.check, "ok": result.ok, "detail": result.detail,
                          "severity": result.severity})
    receipts.save()
    for row in rows:
        stage, spec = pipeline.stage(row["stage"]), row["spec"]
        key = descriptor(stage, spec)
        if key in identities and identities[key] != receipts.identity(stage, spec):
            failures.append(f"{spec['check']}: evidence changed during refresh; rerun scoped checks")
    after = snapshot(project)
    if revision.get("presentation_candidate"):
        from .evidence import reference_evidence, reference_renewal_problems
        if any(reference_evidence(r) and all_current.get(r) != after.get(r) for r in set(all_current) | set(after)):
            failures.extend(reference_renewal_problems(project, revision.get("baseline", {}), after))
    if failures:
        raise ValueError("renewed evidence is invalid: " + "; ".join(failures[:8]))
    # Preserve the original checked_at: evidence renewal must not extend proof freshness.
    checked["check_identities"] = identities
    checked["renewable_evidence"] = {r: h for r, h in after.items() if renewable(r)}
    checked["evidence_refresh_results"] = refreshed
    return after


def record_build(project: Path, output: Path, sources: list[Path], *, entrypoints=None, tool=None, parameters=None) -> None:
    """A real builder receipt, not a user-typed 'validated' label."""
    from .buildproof import record
    receipt = record(project, output, sources, entrypoints=entrypoints, tool=tool, parameters=parameters)
    revision = active(project)
    if not revision or revision.get("schema_version") != 2:
        return
    rel = output.resolve().relative_to(project.resolve()).as_posix()
    revision.setdefault("build_receipts", {})[rel] = receipt
    atomic_json(project / ".wf/revisions" / f"{revision['round_id']}.json", revision)


def baseline_capture_allowed(project: Path) -> bool:
    """Only source-based package jobs may renew the content baseline in-place at S24."""
    revision = active(project)
    if not revision or not permits(project, "S23_package"):
        return False
    if all(i["change_type"] == "layout" for i in revision["items"]):
        return False
    from .packagecontent import build_baseline, BASELINE_REL
    try:
        current = build_baseline(project)
    except (OSError,ValueError):
        return False
    old_path = project / BASELINE_REL
    previous = json.loads(old_path.read_text(encoding="utf-8")) if old_path.is_file() else {}
    old = {r["path"]: r for r in previous.get("records", [])}
    for row in current["records"]:
        prior = old.get(row["path"], {})
        if (row.get("content_sha256",row.get("visible_text_sha256")) == prior.get("content_sha256",prior.get("visible_text_sha256")) and
                row.get("source_sha256") == prior.get("source_sha256") and
                row.get("upstream_sha256") == prior.get("upstream_sha256")):
            continue
        receipt = revision.get("build_receipts", {}).get(row["path"], {})
        from .buildproof import content_digest
        if (receipt.get("sha256") != _sha256(project / row["path"]) and
                receipt.get("content_sha256") != content_digest(project / row["path"])) or not receipt.get("sources"):
            return False
        if any(not Path(p).is_file() or _sha256(Path(p)) != h for p, h in receipt["sources"].items()):
            return False
        if row.get("source") and str((project / row["source"]).resolve()) not in receipt["sources"]:
            return False
    return True


def resume_package(project: Path, pipeline, state) -> str:
    """After renewed S19 approval, reopen only the package dependency closure at S24."""
    from .dependencies import closure
    prior_id = state.data["resume_package_revision"]
    directory = state.dir / "revisions"
    prior = json.loads((directory / f"{prior_id}.json").read_text(encoding="utf-8"))
    if prior.get("status") != "complete":
        raise ValueError("scientific revision must close before package adaptation resumes")
    numbers = [int(p.stem[1:]) for p in directory.glob("R*.json") if p.stem[1:].isdigit()]
    round_id = f"R{max(numbers, default=0) + 1:03d}"
    current_files = snapshot(project)
    changed = [rel for rel in prior["rebuild_files"]
               if prior["baseline"].get(rel) != current_files.get(rel)]
    dependants = [rel for rel in closure(project, changed) if rel.startswith("08_submission/")]
    # Rebinding the origin does not copy over journal edits. The agent merges only changed
    # scientific passages, then the rebase tool verifies changed destinations before binding.
    dependants.append("08_submission/integration/journal_workspace.json")
    items = prior.get("deferred_package_items", []) + [{
        "kind": "cover-letter-or-package-structure", "change_type": "administrative",
        "owning_stage": "S23_package", "affected_sources": sorted(set(dependants)),
        "request": "Merge the newly approved scientific delta into the existing journal copies and affected uploads; preserve unrelated journal edits.",
        "acceptance_criteria": ["Journal origin matches the new S19 freeze", "Changed science and all actual consumers agree", "Unrelated files are preserved"],
        "status": "pending", "resolution": None, "changed_files": [], "validated_by": [],
    }]
    for index, item in enumerate(items, 1):
        item["id"] = f"{round_id}-{index:02d}"
    revision = {"schema_version": 2, "round_id": round_id, "status": "active",
                "review_stage": "S24_package_human_review", "origin_stage": "S24_package_human_review",
                "earliest_stage": "S20_journal", "resume_from_science": prior_id,
                "created_at": datetime.now(timezone.utc).isoformat(), "full_builds": 0,
                "feedback_updates": prior["feedback_updates"], "items": items,
                "baseline": snapshot(project), "extra_validation_stages": ["S20_journal", "S22_polish", "S23_package"]}
    plan_scope(project, pipeline, revision)
    atomic_json(directory / f"{round_id}.json", revision)
    state.data.pop("resume_package_revision", None)
    state.data["active_revision_round"] = round_id
    state.complete("S19_human_review", "S24_package_human_review")
    state.event("revision_package_resumed", f"{prior_id} -> {round_id}; completed stages preserved")
    state.save()
    return round_id
