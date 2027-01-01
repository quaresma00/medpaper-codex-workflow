"""Checkpoint-scoped revisions and retryable review closure, using synthetic sources."""
import argparse
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from wfcore import journalcontext as jc, registry, revision, revisionservice, reviewrounds
from wfcore.checks import Ctx, load_all
from wfcore.checks.revisions import revision_rounds_closed
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.state import State


class RevisionCheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="medpaper-revision-checkpoints-")
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.pipe = registry.load()
        load_all()
        self.state = State(self.project).create("medpaper", self.pipe.meta["version"], "S12_reconcile")

    def text(self, rel, text="Synthetic current content"):
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def completed(self, number, stage, rel):
        digest = _sha256(self.project / rel)
        row = {"schema_version": 2, "round_id": f"R{number:03d}", "status": "complete", "review_stage": stage,
               "baseline": {}, "allowed_files": [rel],
               "validation": {"ok": True, "input_signature": "isolated synthetic proof", "results": [{"check": "fixture", "ok": True}],
                              "artifact_hashes": {rel: digest}},
               "items": [{"id": f"R{number:03d}-01", "status": "done", "validated_by": ["fixture"],
                          "changed_files": [{"path": rel, "sha256": digest}]}]}
        atomic_json(self.project / f".wf/revisions/R{number:03d}.json", row)
        return row

    def check(self, stage=None):
        return revision_rounds_closed(Ctx(self.pipe, self.state, self.project, self.pipe.stage(stage or self.state.current), {}))

    def advance(self, earlier, current):
        self.state.stage_info(earlier)["status"] = "done"
        self.state.data["current"] = current
        self.state.save()

    def test_passed_early_checkpoint_allows_later_writing_but_current_drift_blocks(self):
        rel = "07_manuscript/claim_bindings.json"
        self.text(rel, '{"claims": []}')
        row = self.completed(1, "S12_reconcile", rel)
        self.assertTrue(self.check().ok)
        self.text(rel, '{"claims": [{"path": "07_manuscript/introduction.md"}]}')
        self.assertFalse(self.check().ok)
        self.advance("S12_reconcile", "S19_human_review")
        self.assertTrue(self.check().ok, self.check().detail)
        # Explicit diagnosis of the old checkpoint still checks its own receipt.
        self.assertFalse(self.check("S12_reconcile").ok)
        self.completed(2, "S19_human_review", rel)
        self.text(rel, '{"claims": [{"path": "07_manuscript/results.md"}]}')
        self.assertFalse(self.check().ok)
        row["validation"]["ok"] = False
        atomic_json(self.project / ".wf/revisions/R001.json", row)
        self.assertIn("R001.json", self.check().detail)

    def test_current_stage_alone_does_not_prove_earlier_checkpoint_passed(self):
        rel = "07_manuscript/claim_bindings.json"
        self.text(rel)
        self.completed(1, "S12_reconcile", rel)
        self.text(rel, "Changed after closure")
        self.state.data["current"] = "S19_human_review"
        self.state.save()
        self.assertFalse(self.check().ok)

    def test_active_and_incomplete_historical_rounds_stay_blocking(self):
        rel = "07_manuscript/claim_bindings.json"
        self.text(rel)
        row = self.completed(1, "S12_reconcile", rel)
        self.advance("S12_reconcile", "S19_human_review")
        self.state.data["active_revision_round"] = "R001"
        self.assertFalse(self.check().ok)
        self.state.data.pop("active_revision_round")
        row["items"][0]["status"] = "pending"
        atomic_json(self.project / ".wf/revisions/R001.json", row)
        self.assertFalse(self.check().ok)

    def test_passed_journal_checkpoint_still_verifies_archived_attempt(self):
        rel = "08_submission/cover_letter.md"
        self.text(rel, "Original accepted journal letter")
        row = self.completed(1, "S24_package_human_review", rel)
        row["closed_journal_context_id"] = "previous-context"
        atomic_json(self.project / ".wf/revisions/R001.json", row)
        archive = "08_submission/journal_archives/20261203T123456123456Z"
        archived = self.text(f"{archive}/cover_letter.md", "Original accepted journal letter")
        self.advance("S24_package_human_review", "S25_submission_audit")
        self.text(rel, "Current journal letter")
        with patch("wfcore.journalrevision.context_for_items", return_value={"context_id": "current-context"}), \
             patch("wfcore.journalrevision.archive_locations", return_value={"previous-context": archive}):
            self.assertTrue(self.check().ok)
            archived.write_text("Untracked old archive edit", encoding="utf-8")
            self.assertFalse(self.check().ok)

    def test_real_scoped_validation_records_deletion_and_later_reappearance_fails(self):
        from rework import _cmd_close, _cmd_mark
        self.state.data["current"] = "S19_human_review"
        source = "07_manuscript/note.md"
        output = "04_tables/previews/Table1_p2.png"
        self.text(source, "# Note\n\nOriginal source")
        old_output = self.text(output)
        self.completed(1, "S19_human_review", output)
        row = {"schema_version": 2, "round_id": "R002", "status": "active", "review_stage": "S19_human_review",
               "baseline": revision.snapshot(self.project), "baseline_documents": {},
               "allowed_files": [source, output], "checks": [{"stage": "S17_assemble", "spec": {
                   "check": "md_sections", "path": source, "headings": ["Note"]}}],
               "items": [{"id": "R002-01", "status": "pending", "affected_sources": [source], "kind": "copyedit",
                          "owning_stage": "S17_assemble", "change_type": "wording"}]}
        path = self.project / ".wf/revisions/R002.json"
        atomic_json(path, row)
        self.state.data["active_revision_round"] = "R002"
        self.state.save()
        old_output.unlink()
        self.text(source, "# Note\n\nCorrected source with redundant preview removed")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(revision.check_round(self.project, self.pipe, self.state, path, row), 0)
            self.assertEqual(row["validation"]["deleted_files"], [output])
            _cmd_mark(argparse.Namespace(item="R002-01", changed_file=[source], checked_file=[], deleted_file=[],
                validated_by=["actual md_sections check"], summary="Corrected the source and checked the affected current text and generated preview inventory."), self.project, self.state)
            _cmd_close(argparse.Namespace(summary="Completed the requested source correction with actual scoped checks and removed the redundant dependent preview."), self.state)
        self.assertTrue(self.check().ok, self.check().detail)
        self.text(output, "Reappeared deleted output")
        self.assertIn("reappeared", self.check().detail)

    def test_old_validated_survivor_inventory_recognizes_deletion_without_rebasing(self):
        source, output = "07_manuscript/note.md", "04_tables/previews/Table1_p2.png"
        self.text(source)
        old = self.text(output)
        self.completed(1, "S19_human_review", output)
        row = self.completed(2, "S19_human_review", source)
        row.update(baseline={output: _sha256(old)}, allowed_files=[source, output])
        old.unlink()
        atomic_json(self.project / ".wf/revisions/R002.json", row)
        self.state.data["current"] = "S19_human_review"
        self.assertTrue(self.check().ok, self.check().detail)
        row["validation"]["deleted_files"] = ["07_manuscript/unrelated.md"]
        atomic_json(self.project / ".wf/revisions/R002.json", row)
        self.assertFalse(self.check().ok)

    def test_summary_failure_leaves_independent_review_open_and_retryable(self):
        report = self.text("review.md", "Synthetic independent report")
        row = {"id": "M001", "scope": "manuscript", "schema_version": 1, "before": {},
               "report": {"path": "review.md", "sha256": _sha256(report)}, "mode": "full"}
        reviewrounds.save(self.project, row)
        with patch.object(reviewrounds, "inputs", return_value={}):
            with patch.object(reviewrounds, "summary", side_effect=OSError("Synthetic handoff failure")):
                with self.assertRaises(OSError): reviewrounds.close(self.project, "manuscript", [], [])
            self.assertNotIn("closed_at", reviewrounds.latest(self.project, "manuscript"))
            result = reviewrounds.close(self.project, "manuscript", [], [])
        self.assertTrue(result["closed_at"])
        self.assertTrue((self.project / "07_manuscript/human_review.md").is_file())
        self.assertNotIn("user_decision", result)

    def test_author_package_summary_failure_keeps_author_checkpoint_open(self):
        row = {"id": "P001", "scope": "package", "schema_version": 6, "before": {}, "review_kind": "author_package"}
        reviewrounds.save(self.project, row)
        with patch.object(reviewrounds, "inputs", return_value={}), patch.object(reviewrounds, "_author_package_checks"):
            with patch.object(reviewrounds, "summary", side_effect=OSError("Synthetic handoff failure")):
                with self.assertRaises(OSError): reviewrounds.close(self.project, "package", [], [])
            self.assertNotIn("closed_at", reviewrounds.latest(self.project, "package"))
            result = reviewrounds.close(self.project, "package", [], [])
        self.assertTrue(result["closed_at"])
        self.assertTrue((self.project / "08_submission/package_human_review.md").is_file())
        self.assertNotIn("user_decision", result)

    def test_atomic_summary_failure_preserves_prior_handoff(self):
        path = self.text("07_manuscript/human_review.md", "Prior accepted handoff")
        with patch.object(Path, "replace", side_effect=OSError("Synthetic locked destination")):
            with self.assertRaises(OSError): reviewrounds._write_summary(path, ["Updated handoff"])
        self.assertEqual(path.read_text(encoding="utf-8"), "Prior accepted handoff")
        reviewrounds._write_summary(path, ["Updated handoff"])
        self.assertEqual(path.read_text(encoding="utf-8"), "Updated handoff")

    def test_only_office_lock_files_in_working_output_trees_are_transient(self):
        paper = self.text("08_submission/bundle/manuscript.docx")
        row = {"baseline": revision.snapshot(self.project), "items": []}
        self.text("08_submission/bundle/~$nuscript.DOCX")
        self.text("04_tables/~$Table1.xlsx")
        self.assertEqual(revision.scope_problems(self.project, row), [])
        row["baseline"]["04_tables/~$removed.xlsx"] = "legacy temporary lock file"
        self.assertEqual(revision.scope_problems(self.project, row), [])
        self.text("02_data/raw/~$input.xlsx")
        self.text("08_submission/bundle/~$unexpected.txt")
        self.text("08_submission/bundle/~$folder.docx/real.md")
        paper.write_text("Unexpected change in a real file")
        self.assertEqual(len(revision.scope_problems(self.project, row)), 4)

    def transfer(self):
        self.state.data["current"] = "S20_journal"
        self.state.save()
        target = {"journal": "Synthetic A", "issn": "1234-5678", "article_type": "Original article"}
        freeze = {"freeze_id": "synthetic fixture", "review_round_id":"M001"}
        jc.selection_request(self.state, freeze, words="Prepare the first synthetic target journal", action="target")
        with patch("wfcore.scientificfreeze.verify", return_value=(True, [], freeze)):
            original = jc.begin(self.project, target)
            self.state.load()
            self.state.data["current"] = "S24_package_human_review"
            self.state.save()
            self.text(".wf/benchmark_journal_lock.json", "Old journal benchmark")
            self.text(".wf/benchmark_science_lock.json", "Scientific benchmark")
            self.text("08_submission/independent_submission_audit.md", "Approved old audit")
            rel = "08_submission/bundle/old-journal-only.pdf"
            item = {"id": "R001-01", "status": "pending", "kind": "journal-switch", "owning_stage": "S20_journal",
                    "journal_context_id": original["context_id"], "change_type": "administrative",
                    "affected_sources": [jc.TARGET, rel]}
            row = {"schema_version": 2, "round_id": "R001", "status": "active", "review_stage": self.state.current,
                   "baseline": revision.snapshot(self.project), "items": [item]}
            revision.plan_scope(self.project, self.pipe, row)
            atomic_json(self.project / ".wf/revisions/R001.json", row)
            self.state.load()
            self.state.data["active_revision_round"] = "R001"
            self.state.save()
            self.text(rel, "Generated before the journal switch within this same round")
            new = jc.begin(self.project, {**target, "journal": "Synthetic B"})
        self.state.load()
        return revision.active(self.project), rel, new["previous_archive"]

    def test_same_round_created_then_archived_source_has_stable_receipts(self):
        import rework
        row, rel, archive = self.transfer()
        self.assertNotIn(rel, row["baseline"])
        self.assertEqual(revision.scope_problems(self.project, row), [])
        self.assertNotIn("08_submission/independent_submission_audit.md", row["allowed_files"])
        self.assertNotIn("final_copy_verified", {r["spec"]["check"] for r in row["checks"]})
        self.assertIn("scientific_master_unchanged", {r["spec"]["check"] for r in row["checks"]})
        payload = {"summary": "Transferred the old submission and reviewed the current context.",
                   "items": [{"id": "R001-01", "summary": "Inspected the actual old journal file and replacement target.",
                              "validated_by": ["Synthetic file bytes and journal context inspected."]}]}
        mark = revisionservice.completion_marks(self.project, row, payload)[0]
        self.assertEqual(mark.deleted_file, [rel])
        with contextlib.redirect_stdout(io.StringIO()):
            rework._cmd_mark(mark, self.project, self.state)
        row = revision.active(self.project)
        archived = f"{archive}/bundle/old-journal-only.pdf"
        proof = next(r for r in row["items"][0]["changed_files"] if r["path"] == rel)
        self.assertEqual(proof["archived_to"], archived)
        self.assertEqual(proof["archived_sha256"], _sha256(self.project / archived))
        row.update(status="complete", validation={"ok": True, "input_signature": "synthetic", "results": [{"ok": True}]},
                   closed_journal_context_id=jc.current(self.project)["context_id"])
        atomic_json(self.project / ".wf/revisions/R001.json", row)
        self.state.data.pop("active_revision_round")
        self.advance("S24_package_human_review", "S25_submission_audit")
        self.assertTrue(self.check().ok, self.check().detail)
        self.text(archived, "Old journal attachment changed after closure")
        self.assertIn("old-journal-only.pdf", self.check().detail)
        self.text(f"{archive}/independent_submission_audit.md", "Old review changed after closure")
        self.assertIn("independent_submission_audit.md", self.check().detail)

    def test_undeclared_archives_and_changed_locks_are_not_transfer_evidence(self):
        from wfcore.journalrevision import archived_source
        row, rel, archive = self.transfer()
        item = row["items"][0]
        self.assertIsNone(archived_source(self.project, row, {**item, "id": "wrong-item"}, rel))
        self.assertIsNone(archived_source(self.project, {**row, "journal_transfers": []}, item, rel))
        other = "08_submission/journal_archives/20000101T000000000000Z"
        old_copy = self.text(f"{other}/target_journal.json")
        old_copy.write_bytes((self.project / archive / "target_journal.json").read_bytes())
        self.assertTrue(any(other in err for err in revision.scope_problems(self.project, row)))
        control = next(iter(row["journal_archive_controls"]))
        self.text(control, "Old benchmark changed")
        self.assertTrue(any(control in err for err in revision.scope_problems(self.project, row)))
        self.text(".wf/benchmark_science_lock.json", "Unrelated scientific benchmark changed")
        self.assertTrue(any("benchmark_science" in err for err in revision.scope_problems(self.project, row)))
        self.text(f"{archive}/bundle/old-journal-only.pdf", "Changed after switch")
        with self.assertRaisesRegex(ValueError, "missing, changed or from another attempt"):
            archived_source(self.project, row, item, rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
