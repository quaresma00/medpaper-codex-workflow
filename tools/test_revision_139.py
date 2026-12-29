"""Synthetic rebuild lineage, assembly routing and read-only verification."""
import argparse
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import rework
import test_review_rounds as review_fixture
import test_revision_checkpoints_134 as revision_fixture
from wfcore import cli, gates, rebuildhistory as history, reviewrounds, revision, scientificfreeze
from wfcore.checks import Result
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json


class RevisionHistoryTests(unittest.TestCase):
    def setUp(self):
        self.fx = revision_fixture.RevisionCheckpointTests()
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)
        self.root, self.state, self.pipe = self.fx.project, self.fx.state, self.fx.pipe
        self.state.data["current"] = "S19_human_review"
        self.state.stage_info(self.state.current)["status"] = "active"
        self.state.save()
        self.rel = "07_manuscript/discussion.md"
        self.target = self.pipe.stage("S16_discussion")

    def loop(self, owner="S16_discussion"):
        with patch.object(cli, "_load", return_value=(self.pipe, self.state, self.root)), \
                contextlib.redirect_stdout(io.StringIO()):
            return cli.cmd_loop(argparse.Namespace(to=owner, why="Explicit test authorization for a new scientific draft"))

    def verify(self):
        log = io.StringIO()
        original = self.state.file.read_bytes()
        with contextlib.redirect_stdout(log):
            rc = rework._cmd_verify(self.root, self.pipe, self.state)
        self.assertEqual(original, self.state.file.read_bytes())
        return rc, json.loads(log.getvalue())

    def test_same_version_in_place_requires_real_advance_and_preserves_previous_round(self):
        self.fx.text(self.rel)
        self.fx.completed(1, self.state.current, self.rel)
        source = self.state.dir / "revisions/R001.json"
        previous = source.read_bytes()
        self.assertEqual(self.loop(), 0)
        self.fx.text(self.rel, "# Discussion\n\nA newly written clinical comparison.")
        # Isolate lifecycle behavior with the real file and Markdown checks only.
        self.target.gate[:] = [{"check": "outputs_exist"},
                              {"check": "md_sections", "path": self.rel, "headings": ["Discussion"]}]
        self.assertTrue(all(r.ok for r in gates.run_stage(self.pipe, self.state, self.root, self.target)))
        self.assertFalse(self.fx.check().ok, "Diagnostic success must not replace past evidence")
        with patch.object(cli, "_load", return_value=(self.pipe, self.state, self.root)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.cmd_advance(argparse.Namespace(note="Actual checks on revised Discussion.", force=False)), 0)
        self.assertTrue(self.fx.check().ok, self.fx.check().detail)
        self.fx.advance("S17_assemble", "S19_human_review")
        self.assertEqual(self.verify()[0], 0)
        self.assertEqual(source.read_bytes(), previous)
        self.fx.text(self.rel, "Unreviewed modification after successful checks.")
        self.assertIn(self.rel, self.fx.check().detail)

    def test_upgrade_alone_never_authorizes_new_bytes(self):
        self.fx.text(self.rel)
        self.fx.completed(1, self.state.current, self.rel)
        self.state.data["pipeline_version"] = "1.38.0"
        self.state.migrate_pipeline(self.pipe.meta["version"], [s.id for s in self.pipe.stages])
        self.fx.text(self.rel, "Unvalidated draft")
        self.assertFalse(self.fx.check().ok)
        self.assertEqual(self.loop(), 2)
        self.assertNotIn("rebuilds", self.state.data)
        self.fx.text(self.rel)
        self.assertEqual(self.loop(), 0)
        row = self.state.data["rebuilds"][-1]
        self.assertEqual(row["previous_version"], "1.38.0")
        self.assertEqual(row["scope"][self.target.id], [self.rel])
        self.assertIn("S19_human_review", row["reopened"])
        self.assertEqual(row["version"], self.pipe.meta["version"])

    def test_unrelated_unstable_incomplete_and_changed_history_block(self):
        other = "00_input/source.md"
        self.fx.text(self.rel)
        self.fx.text(other)
        self.fx.completed(1, self.state.current, self.rel)
        self.fx.completed(2, self.state.current, other)
        self.assertEqual(self.loop(), 0)
        self.fx.text(self.rel, "New version")
        before = history.observed(self.state, self.pipe, self.target)
        checks = [Result(True, g["check"]) for g in self.target.gate]
        history.record(self.state, self.pipe, self.target, before, checks[:-1])
        history.record(self.state, self.pipe, self.target, before, checks + [Result(False, "failed")])
        self.assertFalse(self.state.data["rebuilds"][-1]["validated"])
        self.fx.text(self.rel, "Different at finish")
        with self.assertRaisesRegex(ValueError, "changed"):
            history.record(self.state, self.pipe, self.target, before, checks)
        self.fx.text(self.rel, "New version")
        history.record(self.state, self.pipe, self.target, before, checks)
        self.state.complete(self.target.id, "S17_assemble")
        self.fx.text(other, "Unplanned change")
        self.assertIn(other, self.fx.check().detail)
        self.fx.text(other)
        self.assertTrue(self.fx.check().ok)
        self.fx.text(".wf/revisions/R001.json", "{}")
        self.assertIn("original revision missing or changed", self.fx.check().detail)

    def test_read_only_verify_returns_all_blockers_and_does_not_create_a_fix(self):
        for number in range(1, 13):
            rel = f"07_manuscript/section{number}.md"
            self.fx.text(rel)
            self.fx.completed(number, self.state.current, rel)
            self.fx.text(rel, "Unreviewed drift")
        rc, report = self.verify()
        self.assertEqual(rc, 2)
        self.assertEqual(report["blocker_count"], 12)
        self.assertEqual(len(report["blockers"]), 12)
        self.assertEqual(len(list((self.state.dir / "revisions").glob("*.json"))), 12)
        self.assertEqual(self.loop(), 2)

    def test_assembly_scoped_followup_replaces_only_the_prior_owner_and_final_bytes(self):
        self.fx.text(self.rel)
        self.fx.completed(1, self.state.current, self.rel)
        self.assertEqual(self.loop(), 0)
        self.fx.text(self.rel, "First rebuild")
        before = history.observed(self.state, self.pipe, self.target)
        history.record(self.state, self.pipe, self.target, before, [Result(True, g["check"]) for g in self.target.gate])
        self.state.complete(self.target.id, "S17_assemble")
        self.fx.text(self.rel, "Checked follow-up after a focused assembly finding.")
        revised = self.fx.completed(2, "S17_assemble", self.rel)
        revised.update(validation_stages=[self.target.id], baseline=before)
        path = self.state.dir / "revisions/R002.json"
        atomic_json(path, revised)
        history.scoped_correction(self.state, revised, path)
        self.state.complete("S17_assemble", "S19_human_review")
        self.assertTrue(self.fx.check().ok, self.fx.check().detail)
        self.fx.text(self.rel, "First rebuild")
        self.assertFalse(self.fx.check().ok)
        self.fx.text(self.rel, "Checked follow-up after a focused assembly finding.")
        path.unlink()
        self.assertIn("R002.json", self.fx.check().detail)

    def test_unchanged_real_check_closes_as_verification(self):
        self.fx.text(self.rel, "# Discussion\n\nExisting comparison retained.")
        row = {"schema_version": 2, "round_id": "R001", "status": "active", "review_stage": self.state.current,
               "baseline": revision.snapshot(self.root), "allowed_files": [self.rel],
               "checks": [{"stage": self.target.id, "spec": {"check": "md_sections", "path": self.rel,
                                                            "headings": ["Discussion"]}}],
               "items": [{"id": "R001-01", "status": "pending", "affected_sources": [self.rel],
                          "kind": "discussion", "owning_stage": self.target.id, "change_type": "wording"}]}
        path = self.state.dir / "revisions/R001.json"
        atomic_json(path, row)
        self.state.data["active_revision_round"] = "R001"
        self.state.save()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(revision.check_round(self.root, self.pipe, self.state, path, row), 0)
            rework._cmd_mark(argparse.Namespace(item="R001-01", changed_file=[], checked_file=[self.rel],
                              validated_by=["md_sections"], summary="Verified existing Discussion, no edit made."),
                              self.root, self.state)
            rework._cmd_close(argparse.Namespace(summary="No change was needed after inspecting the current Discussion."), self.state)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["operation"], "verification")
        self.assertTrue(self.fx.check().ok)

    def test_historical_freeze_only_after_legitimate_reset_and_unchanged_receipt(self):
        fx = review_fixture.ReviewRoundTests()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        fx.ready()
        reviewrounds.decide(fx.project, "manuscript", "no_further_review", "我确认这一版")
        path, _, _ = scientificfreeze.write(fx.project, "1.12.0")
        st = fx.state.load()
        st.complete("S19_human_review", "S20_journal")
        manuscript = "07_manuscript/full_manuscript.md"
        previous = (fx.project / manuscript).read_bytes()
        fx.text(manuscript, "Post-approval untracked change")
        with self.assertRaisesRegex(ValueError, "freeze failed"):
            history.begin(st, self.pipe, self.target, "Requested reset")
        (fx.project / manuscript).write_bytes(previous)
        row = history.begin(st, self.pipe, self.target, "Requested reset")
        self.assertEqual(row["prior_freeze_sha256"], _sha256(path))
        st.rewind(self.target.id, row["why"], rebuild=row)
        st.complete(self.target.id, "S17_assemble")
        self.assertTrue(history.historical_freeze(st))
        self.assertEqual(rework._checkpoint(st), "S17_assemble")
        path.unlink()
        with self.assertRaisesRegex(ValueError, "frozen"):
            rework._checkpoint(st)

    def batch(self, rel, kind="discussion", preview=False):
        self.state.data["current"] = "S17_assemble"
        self.state.save()
        path = self.root / "temp/plan.json"
        atomic_json(path, {"feedback_origin": "executor", "feedback_verbatim": "Synthetic finding on " + rel,
            "interpretation": "Repair only the identified source and preserve the rest of this synthetic paper.",
            "items": [{"kind": kind, "request": "Reconcile the affected evidence with its original source.",
                       "affected_sources": [rel], "acceptance_criteria": ["Reassemble from correct source."]}]})
        args = argparse.Namespace(plan=path, why=None, sealed=True)
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            self.assertEqual(rework._cmd_batch(args, self.root, self.pipe, self.state,
                                              list(rework.ROUTES), preview=preview), 0)
        return json.loads(log.getvalue()) if preview else revision.active(self.root)

    def test_assembly_discussion_preview_matches_seal_without_unrelated_permissions(self):
        self.fx.text(self.rel)
        preview = self.batch(self.rel, preview=True)
        self.assertFalse((self.state.dir / "revisions").exists())
        active = self.batch(self.rel)
        self.assertEqual(active["feedback_updates"][0]["feedback_origin"], "executor")
        self.assertEqual(active["status"], "active")
        self.assertEqual(active["assembly_route"], "first_assembly")
        self.assertEqual(preview["validation_stages"], active["validation_stages"])
        self.assertEqual(preview["candidate_dependants"], active["rebuild_files"])
        self.assertEqual(set(active["validation_stages"]), {"S16_discussion", "S17_assemble"})
        self.assertIn("07_manuscript/full_manuscript.md", active["allowed_files"])
        self.assertFalse(any(rel.startswith(("04_tables/", "08_submission/")) for rel in active["allowed_files"]))
        gates_used = {row["spec"]["check"] for row in active["checks"]}
        self.assertTrue({"early_original_article_review", "assembly_matches_sources", "reference_provenance",
                         "writing_ready", "numbers_have_provenance", "data_acquisition_complete"} <= gates_used)
        self.assertTrue(any(row["spec"].get("source") == "tables" for row in active["checks"]))
        self.assertEqual(self.loop(), 2)

    def test_assembly_reviewed_methods_require_owner_and_early_review(self):
        active = self.batch("07_manuscript/methods.md", "methods")
        self.assertEqual(active["assembly_route"], "reviewed_science")
        self.assertTrue({"S08_methods", "S12_reconcile", "S17_assemble"} <= set(active["validation_stages"]))
        self.assertTrue(revision.permits(self.root, "S12_reconcile"))
        self.assertIn(".wf/early_review.json", active["allowed_files"])
        self.assertNotIn("07_manuscript/independent_publishability_review.md", active["allowed_files"])

    def test_assembly_rejects_direct_splice_future_or_frozen_sources(self):
        for preview in (True, False):
            for rel in ("07_manuscript/full_manuscript.md", "08_submission/cover_letter.md",
                        "07_manuscript/independent_publishability_review.md", "00_input/author_info.json"):
                with self.subTest(path=rel, preview=preview), self.assertRaises(ValueError):
                    self.batch(rel, preview=preview)
        self.fx.text(scientificfreeze.FREEZE_REL)
        for preview in (True, False):
            with self.assertRaisesRegex(ValueError, "frozen"):
                self.batch(self.rel, preview=preview)
        self.assertIsNone(revision.active(self.root))


if __name__ == "__main__":
    unittest.main()
