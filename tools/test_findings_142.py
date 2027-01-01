"""Synthetic review evidence. No actual paper, authorization or reviewer verdict."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from wfcore import reviewfindings as findings
from wfcore.determinism import receipt
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.state import State

MASTER = "07_manuscript/full_manuscript.md"
SECTION = "07_manuscript/introduction.md"
ISSUE = {"id": "L1", "section": "Required revisions", "category": "objective",
         "text": "The closest prior evidence is missing from the clinical rationale.",
         "affects_science": True, "locator": "Introduction, paragraph 2", "file": MASTER}
CLI = Path(__file__).resolve().with_name("review_round.py")


class FindingInventory(unittest.TestCase):
    def setUp(self):
        self.meta = {"finding_inventory_complete": True, "findings": [dict(ISSUE)],
                     "section_verdicts": {h: "no_actionable_findings" for h in findings.MANUSCRIPT_HEADINGS}}
        self.meta["section_verdicts"][ISSUE["section"]] = "findings_listed"
        self.contents = {h: "Test-only review of synthetic material." for h in findings.MANUSCRIPT_HEADINGS}
        self.contents["Critical barriers"] = "None."
        self.contents["Required revisions"] = "- [finding:L1] " + ISSUE["text"]

    def check(self, previous=()):
        text = "\n".join(f"## {k}\n{v}" for k, v in self.contents.items())
        return findings.catalogue(text, self.meta, ("Reader comprehension", "Medical presentation"),
                                  reviewed={MASTER: "digest"}, strict=True, previous=previous)

    def test_bound_mandatory_item_and_all_sections(self):
        self.assertEqual(self.check(), [ISSUE])
        self.meta["section_verdicts"].pop("Scientific validity")
        with self.assertRaisesRegex(ValueError, "Scientific validity"):
            self.check()

    def test_hidden_required_item_or_different_prose_refused(self):
        for line in ("Add direct comparators.", "", "None.\nCheck selection.", "[finding:L1] mislabeled."):
            with self.subTest(line=line), self.assertRaises(ValueError):
                self.contents["Critical barriers"] = line
                self.check()
        self.contents["Critical barriers"] = "None."
        self.contents["Required revisions"] = "[finding:L1] " + ISSUE["text"] + " Fix the denominator."
        with self.assertRaises(ValueError):
            self.check()

    def test_mandatory_item_cannot_be_a_preference(self):
        self.meta["findings"][0].update(category="preference", affects_science=False)
        with self.assertRaisesRegex(ValueError, "mandatory"):
            self.check()

    def test_no_unknown_file_blank_locator_or_repurposed_id(self):
        for updates in ({"file": SECTION}, {"locator": " "}, {"locator": "Discussion, paragraph 1"},
                        {"affects_science": False}, {"category": "numbers"}):
            self.meta["findings"] = [{**ISSUE, **updates}]
            with self.subTest(changes=updates), self.assertRaises(ValueError):
                self.check(previous=[ISSUE])

    def test_legacy_explicit_opt_out_and_default_mandatory_detection(self):
        report = "## Reader comprehension\nReadable.\n## Required revisions\nCorrect the denominator."
        meta = {"finding_inventory_complete": True, "findings": [],
                "section_verdicts": {"Reader comprehension": "no_actionable_findings"}}
        self.assertEqual(findings.catalogue(report, meta, ["Reader comprehension"], strict=False), [])
        with self.assertRaisesRegex(ValueError, "Required revisions"):
            findings.catalogue(report, meta, ["Reader comprehension"])


class ScopedCorrections(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="medpaper-fix-142-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        (self.root/MASTER).parent.mkdir(parents=True)
        (self.root/MASTER).write_text("Rebuilt article with prior evidence.", encoding="utf-8")
        (self.root/SECTION).write_text("Prior evidence now cited.", encoding="utf-8")
        self.now = {MASTER: _sha256(self.root/MASTER)}
        self.record = {"schema_version": 7, "findings": [dict(ISSUE)],
                       "before": {MASTER: "old"}, "started_at": "2026-11-01T01:00:00+00:00",
                       "finding_origins": {"L1": {"sha256": "old", "attached_at": "2026-11-01T02:00:00+00:00"}}}
        self.proof = {"round_id": "R001", "status": "complete", "review_stage": "S19_human_review",
                      "completed_at": "2026-11-01T03:05:00Z", "baseline": {MASTER: "old"},
                      "validation": {"ok": True, "checked_at": "2026-11-01T03:00:00+00:00",
                                     "artifact_hashes": dict(self.now),
                                     "results": [{"check": "literature_coverage", "ok": True}]},
                      "items": [{"status": "done", "changed_files": [receipt(self.root/SECTION, SECTION)]}]}
        self.fix = {"status": "fixed", "locator": ISSUE["locator"], "check": "literature_coverage",
                    "reason": "Compared prior evidence and checked passage citations after rebuilding.",
                    "revision_round": "R001", "files": [SECTION]}

    def check(self):
        atomic_json(self.root/".wf/revisions/R001.json", self.proof)
        return findings.close(self.record, self.now, [[MASTER, self.fix["reason"]]], [],
                              {"L1": self.fix}, self.root)

    def test_real_source_to_rebuilt_output(self):
        self.assertEqual(self.check(), {"L1": self.fix})
        self.fix["files"] = [MASTER]
        self.assertEqual(self.check(), {"L1": self.fix})

    def test_unrelated_file_missing_check_or_stale_position_cannot_close(self):
        unrelated = "07_manuscript/other.md"
        (self.root/unrelated).write_text("Unrelated file", encoding="utf-8")
        self.proof["items"][0]["changed_files"].append(receipt(self.root/unrelated, unrelated))
        original = copy.deepcopy(self.fix)
        for updates in ({"files": [unrelated]}, {"locator": "Abstract"}, {"check": "outputs_exist"},
                        {"check": "not_run"}, {"revision_round": None}):
            self.fix = {**original, **updates}
            with self.subTest(changes=updates), self.assertRaises(ValueError):
                self.check()

    def test_unchanged_or_unvalidated_reviewed_file_cannot_close(self):
        for value in ("old", "new-unvalidated"):
            self.now[MASTER] = value
            with self.assertRaisesRegex(ValueError, "reviewed file"):
                self.check()

    def test_revalidation_repeating_finding_needs_a_new_fix(self):
        self.record["finding_origins"]["L1"]["attached_at"] = "2026-11-02T03:00:00+00:00"
        with self.assertRaisesRegex(ValueError, "predates"):
            self.check()

    def test_mandatory_issue_not_waivable(self):
        with self.assertRaisesRegex(ValueError, "preference"):
            findings.close(self.record, self.now, [], [["L1", "Writer preference"]], {}, self.root)


class MachineCLI(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="medpaper-json-142-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def call(self, *args, success=True):
        proc = subprocess.run([sys.executable, str(CLI), "--project", str(self.root), *args, "--json"],
                              capture_output=True, timeout=25)
        self.assertEqual(proc.returncode, 0 if success else 2, (proc.stdout, proc.stderr))
        self.assertEqual(len(proc.stdout.splitlines()), 1, proc.stdout)
        result = json.loads(proc.stdout.decode("utf-8"))
        self.assertIs(result["ok"], success)
        return result

    def test_help_invalid_arguments_and_missing_state_are_parseable(self):
        self.assertIn("help", self.call("--help"))
        self.assertEqual(self.call("start", success=False)["error"]["code"], "invalid_arguments")
        self.assertEqual(self.call("status", "--scope", "manuscript", success=False)["error"]["code"],
                         "state_unavailable")

    def test_real_legacy_start_status_duplicate_start_and_restart(self):
        State(self.root).create("medpaper", "1.12.0", "S19_human_review")
        atomic_json(self.root/"01_protocol/artifact_plan.json", {"main_figures": [], "main_tables": []})
        for path in (MASTER, "05_figures/legends.md", "04_tables/table_captions.md"):
            (self.root/path).parent.mkdir(exist_ok=True)
            (self.root/path).write_text("Synthetic paper", encoding="utf-8")
        scope = ("--scope", "manuscript")
        started = self.call("start", *scope)
        self.assertEqual(started["round"], "M001")
        self.assertIn(MASTER, started["reviewed_artifacts"])
        self.assertEqual(self.call("start", *scope, success=False)["error"]["code"], "review_refused")
        self.assertEqual(self.call("status", *scope)["record"]["id"], "M001")
        self.assertEqual(self.call("restart", *scope, "--why", "测试阅读时发现输入版本发生变更")["round"], "M002")


if __name__ == "__main__":
    unittest.main()
