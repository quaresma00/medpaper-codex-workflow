"""Gates for source-routed manuscript and submission-package revisions."""
from __future__ import annotations

import hashlib
import json

from . import Ctx, Result, check
from ..packagecontent import verify_baseline
from ..journalworkspace import verify as verify_journal_workspace
from ..reviewpackage import verify as verify_review_package
from ..evidence import renewable
from ..scientificfreeze import verify as verify_scientific_freeze
from ..determinism import holds


@check("review_round_approved")
def review_round_approved(ctx: Ctx) -> Result:
    from ..reviewrounds import approved, SCOPES
    scope = ctx.spec.get("scope", "manuscript")
    try:
        record = approved(ctx.project, scope)
        decision = ctx.state.decision(SCOPES[scope][1]) or {}
        if decision.get("value") != SCOPES[scope][2] or not str(decision.get("rationale", "")).startswith(record["id"] + ":"):
            raise ValueError("user approval is not bound to this review round")
        kind="author package QA/confirmation; independent S25 remains pending" if record.get("review_kind")=="author_package" else "independent review, scoped fixes and explicit user answer"
        return Result(True, "review_round_approved", f"{record['id']}: {kind} recorded")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return Result(False, "review_round_approved", str(exc), ["Use tools/review_round.py; do not generate a review ZIP or infer user approval."])


@check("submission_measurements_current")
def submission_measurements_current(ctx: Ctx) -> Result:
    from ..submissionqc import verify
    problems = verify(ctx.project)
    return Result(not problems, "submission_measurements_current", "; ".join(problems[:6]) or "actual upload measurements match final files and rules")


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@check("revision_rounds_closed")
def revision_rounds_closed(ctx: Ctx, *, findings=None) -> Result:
    from ..rebuildhistory import replacements
    problems = findings if findings is not None else []
    active = ctx.state.data.get("active_revision_round")
    if active:
        try:
            active_payload = json.loads(
                (ctx.state.dir / "revisions" / f"{active}.json").read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError):
            active_payload = {}
        if isinstance(active_payload, dict) and active_payload.get("schema_version") == 1 and active_payload.get("review_stage") != ctx.stage.id:
            return Result(
                True, "revision_rounds_closed",
                f"revision round {active} is in transit to {active_payload.get('review_stage')}",
            )
        problems.append(f"revision round {active} is still active" if active_payload
                        else f"active round {active} is unreadable")
    directory = ctx.state.dir / "revisions"
    rebuilt = replacements(ctx.state, problems)
    if not directory.exists() and not problems:
        return Result(True, "revision_rounds_closed", "no revision rounds recorded")
    count = 0
    latest_receipts: dict[str, tuple[str, str, dict]] = {}
    stage_indices = {stage.id: stage.index for stage in getattr(getattr(ctx, "pipeline", None), "stages", [])}
    current_index = stage_indices.get(ctx.state.current)
    checked_index = getattr(getattr(ctx, "stage", None), "index", None)
    locations = None
    for path in sorted(directory.glob("R*.json"), key=lambda p: (len(p.stem), p.stem)):
        if path.stem == active:
            continue
        count += 1
        try:
            revision = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            problems.append(f"{path.name}: unreadable ({exc})")
            continue
        if not isinstance(revision, dict) or revision.get("schema_version") not in {1, 2} or revision.get("status") != "complete":
            problems.append(f"{path.name}: not a completed supported revision round")
            continue
        checkpoint = revision.get("review_stage")
        checkpoint_index = stage_indices.get(checkpoint)
        # Completion receipts protect a checkpoint, not every later use of a shared
        # working file. Passed checkpoints have their own science/review/freeze gates.
        # An unknown checkpoint or a diagnostic check at the old stage stays strict.
        passed_checkpoint = (checkpoint_index is not None and current_index is not None and checked_index is not None
                             and checkpoint_index < min(checked_index, current_index)
                             and ctx.state.is_done(checkpoint))
        owner = revision.get("closed_journal_context_id")
        archive = None
        if owner:
            from ..journalrevision import archive_locations, context_for_items
            try:
                if owner != context_for_items(ctx.project).get("context_id"):
                    if locations is None:
                        locations = archive_locations(ctx.project)
                    archive = locations.get(owner)
                    if not archive:
                        raise ValueError("closed journal attempt archive is missing")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                problems.append(f"{path.name}: {exc}")
                continue

        def retain(rel, item_id, receipt):
            if not renewable(rel):
                if archive:
                    from ..journalrevision import historical_path
                    archived_rel = historical_path(rel, archive)
                    if passed_checkpoint and archived_rel == rel:
                        return
                    rel = archived_rel
                    receipt = {**receipt, "path": rel}
                elif passed_checkpoint:
                    return
                latest_receipts[rel] = (path.name, str(item_id), receipt)

        if revision.get("schema_version") == 2:
            proof = revision.get("validation", {})
            if (not proof.get("ok") or not proof.get("input_signature") or not proof.get("results")
                    or any(not isinstance(r, dict) or not r.get("ok") and r.get("severity") != "warn"
                           for r in proof["results"])):
                problems.append(f"{path.name}: no actual scoped-check evidence")
            for rel, expected in proof.get("artifact_hashes", {}).items():
                retain(rel, "scoped validation", {"path":rel, "sha256":expected,
                                                 "content_sha256":proof.get("artifact_content", {}).get(rel)})
            from ..revision import REVIEW_OUTPUTS, validated_deletions
            # A transfer moves the old review and locks out of the current namespace.
            # Preserve their byte receipts even after this checkpoint has passed.
            for rel, digest in revision.get("journal_archive_controls", {}).items():
                latest_receipts[rel] = (path.name, "archived journal control", {"path": rel, "sha256": digest})
            for rel, digest in revision.get("journal_archive_files", {}).items():
                if "08_submission/" + rel.split("/", 3)[-1] in REVIEW_OUTPUTS:
                    latest_receipts[rel] = (path.name, "archived review", {"path": rel, "sha256": digest})
            try:
                for rel in validated_deletions(revision):
                    retain(rel, "scoped validation", {"path": rel, "sha256": "DELETED", "deleted": True})
            except ValueError as exc:
                problems.append(f"{path.name}: {exc}")
        items = revision.get("items")
        if not isinstance(items, list) or not items:
            problems.append(f"{path.name}: no revision items")
            continue
        for item in items:
            item_id = item.get("id", "unknown")
            if item.get("status") != "done" or not item.get("validated_by"):
                problems.append(f"{path.name}/{item_id}: not completed and validated")
                continue
            changed = item.get("changed_files")
            inspected = item.get("checked_files", [])
            if not isinstance(changed, list) or not (changed or inspected):
                problems.append(f"{path.name}/{item_id}: no changed-file proof")
                continue
            for receipt in [*changed,*inspected]:
                rel = receipt.get("path") if isinstance(receipt, dict) else None
                expected = receipt.get("sha256") if isinstance(receipt, dict) else None
                if not rel or not expected:
                    problems.append(f"{path.name}/{item_id}: malformed changed-file proof")
                    continue
                if receipt.get("archived_to"):
                    destination = receipt["archived_to"]
                    digest = receipt.get("archived_sha256")
                    if not digest or revision.get("journal_archive_files", {}).get(destination) != digest:
                        problems.append(f"{path.name}/{item_id}: archived source lacks a matching transfer receipt")
                        continue
                    latest_receipts[destination] = (path.name, str(item_id), {"path": destination, "sha256": digest})
                # A later completed revision may legitimately supersede the same source.
                # Keep every old receipt as history, but compare the working tree only
                # with the newest receipt at a checkpoint still in force.
                retain(str(rel), item_id, receipt)
    replaced = 0
    for rel, (round_name, item_id, expected) in latest_receipts.items():
        source = ctx.project / rel
        if isinstance(expected, dict) and expected.get("deleted"):
            if source.exists(): problems.append(f"{round_name}/{item_id}: deleted source reappeared ({rel})")
            continue
        replacement = rebuilt.get((round_name, rel))
        if replacement:
            expected = replacement
            item_id += f" via {replacement['owner']}"
            replaced += 1
        if not source.is_file():
            problems.append(f"{round_name}/{item_id}: changed source missing ({rel})")
        elif not (holds(ctx.project, expected) if isinstance(expected,dict) else _sha256(source).casefold() == expected.casefold()):
            problems.append(f"{round_name}/{item_id}: changed source drifted after latest closure ({rel})")
    if problems:
        return Result(False, "revision_rounds_closed", f"{len(problems)} issue(s): " + "; ".join(problems),
                      ["Run tools/rework.py verify for a read-only inventory. Complete active items through their owner checks."])
    return Result(True, "revision_rounds_closed", f"{count} revision round(s) closed with source hashes and validations"
                  + (f"; {replaced} receipt(s) revalidated by reopened owners" if replaced else ""))


@check("manuscript_review_package_current")
def manuscript_review_package_current(ctx: Ctx) -> Result:
    ok, details, manifest = verify_review_package(ctx.project)
    if not ok or manifest is None:
        return Result(
            False,
            "manuscript_review_package_current",
            "; ".join(details[:8]),
            [
                "This check belongs to a historical ZIP-based workflow; preserve the old archive.",
                "Use tools/review_round.py for current review work. Do not rewind or create a new review ZIP.",
            ],
        )
    return Result(
        True,
        "manuscript_review_package_current",
        f"S19 review ZIP v{manifest['package_revision']:03d} matches "
        f"{len(manifest['source_files'])} current review file(s)",
    )


@check("s19_review_release_explicit")
def s19_review_release_explicit(ctx: Ctx) -> Result:
    ok, details, manifest = verify_review_package(ctx.project)
    if not ok or manifest is None:
        return Result(
            False, "s19_review_release_explicit",
            "current S19 review ZIP is not valid: " + "; ".join(details[:6]),
            ["Historical ZIP approval only; current review uses tools/review_round.py with the actual author statement."],
        )
    decision = ctx.state.decision("manuscript_human_reviewed")
    if not decision or decision.get("value") != "NO_FURTHER_REVIEW":
        return Result(
            False, "s19_review_release_explicit",
            "the user has not explicitly stated that no further review is needed for the current ZIP",
            [
                "Remain at S19 and invite the user or a third party to review the listed materials.",
                "Advance only after an explicit no-further-review statement; generic 'continue' is insufficient.",
            ],
        )
    package_token = str(manifest["package_id"])[:12]
    rationale = str(decision.get("rationale", ""))
    if package_token not in rationale:
        return Result(
            False, "s19_review_release_explicit",
            f"approval is not bound to current S19 review package {package_token}",
            ["Record the exact presented ZIP revision/package ID in the decision rationale."],
        )
    if str(decision.get("at", "")) < str(manifest.get("created_at", "")):
        return Result(
            False, "s19_review_release_explicit",
            "approval predates the current S19 review ZIP; present the new ZIP and ask again",
        )
    return Result(
        True, "s19_review_release_explicit",
        f"user explicitly ended review for S19 ZIP v{manifest['package_revision']:03d} "
        f"({package_token})",
    )


def _scientific_freeze_result(ctx: Ctx, check_name: str) -> Result:
    ok, details, freeze = verify_scientific_freeze(ctx.project)
    if not ok or freeze is None:
        return Result(
            False, check_name, "; ".join(details[:8]),
            [
                "Do not edit the accepted 07_manuscript scientific master for journal formatting.",
                "At S19, record explicit no-further-review approval and run "
                "tools/manuscript/scientific_freeze.py freeze.",
                "For a real scientific correction, route the request to its owning stage, "
                "then repeat S19 review and create a new freeze.",
            ],
        )
    decision = ctx.state.decision("manuscript_human_reviewed")
    token = str(freeze.get("review_round_id") or freeze.get("review_package_id", ""))[:12]
    if (not decision or decision.get("value") != "NO_FURTHER_REVIEW" or
            token not in str(decision.get("rationale", ""))):
        return Result(
            False, check_name,
            "scientific freeze is not bound to the current explicit S19 approval",
        )
    if str(freeze.get("created_at", "")) < str(decision.get("at", "")):
        return Result(False, check_name, "scientific freeze predates the current S19 approval")
    return Result(
        True, check_name,
        f"journal-independent scientific master {str(freeze['freeze_id'])[:12]} is unchanged "
        f"and bound to S19 review {token}",
    )


@check("scientific_master_frozen")
def scientific_master_frozen(ctx: Ctx) -> Result:
    return _scientific_freeze_result(ctx, "scientific_master_frozen")


@check("scientific_master_unchanged")
def scientific_master_unchanged(ctx: Ctx) -> Result:
    return _scientific_freeze_result(ctx, "scientific_master_unchanged")


@check("journal_workspace_ready")
def journal_workspace_ready(ctx: Ctx) -> Result:
    pristine = bool(ctx.spec.get("require_pristine", False))
    ok, problems, workspace = verify_journal_workspace(
        ctx.project, require_pristine=pristine
    )
    if not ok or workspace is None:
        return Result(
            False, "journal_workspace_ready", "; ".join(problems[:8]),
            [
                "Run tools/manuscript/journal_workspace.py init after the target journal is recorded.",
                "Edit only project/08_submission/integration for journal-specific requirements.",
            ],
        )
    state = "pristine" if pristine else "active"
    return Result(
        True, "journal_workspace_ready",
        f"{state} integration workspace for {workspace.get('journal')} derives from "
        f"scientific freeze {str(workspace.get('scientific_freeze_id', ''))[:12]}",
    )


@check("package_content_matches_baseline")
def package_content_matches_baseline(ctx: Ctx) -> Result:
    ok, details, count = verify_baseline(ctx.project)
    if not ok:
        return Result(
            False,
            "package_content_matches_baseline",
            "; ".join(details[:8]),
            [
                "For content edits, run tools/rework.py and rebuild from the owning source stage.",
                "For format-only edits, restore the original visible text; recapture only at S23 after a legitimate rebuild.",
            ],
        )
    return Result(True, "package_content_matches_baseline",
                  details[0] if details else f"{count} DOCX visible-text baseline(s) match")
