"""Synthetic fixtures for heading-only changes, late evidence and opt-in reading copies."""
import shutil
import stat
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_early_benchmark_128 as fixtures
from analysis.reproduce import PROOFS
from manuscript.assemble import assemble, normalize_h1
from pubmed.build_library import to_bibtex
from wfcore import earlyreview as early
from wfcore.checks import Ctx
from wfcore.checks.numbers import numbers_have_provenance
from wfcore.gatecache import Receipts
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.reviewexport import export

METHODS = "07_manuscript/methods.md"
FULL = "07_manuscript/full_manuscript.md"


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        base = self.base = fixtures.EarlyScientificReviewTests("runTest")
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.project = base.project
        self.text = base.text

    def test_title_variants_keep_nested_headings(self):
        for title in ("", "## Methods", "# Methods\n\n## Methods", "### **Materials and Methods**"):
            body = normalize_h1(title + "\n\n## Participants\n\nAdults were enrolled.", "Methods")
            self.assertEqual(body.count("Methods"), 1)
            self.assertIn("## Participants", body)
        self.assertIn("## Patients\n### Inclusion", normalize_h1("# Patients\n## Inclusion\nAdults only.", "Methods"))
        for value in ("## Methods", "## Patients\n## Patients\nAdults.", "## Patients\n## Outcomes\nDeaths."):
            with self.assertRaises(ValueError):
                normalize_h1(value, "Methods")

    def prepare(self, verdict="GO"):
        record = early.start(self.project, "/root")
        early.attach(self.project, self.base.report(record, verdict))
        self.base.state.data["current"] = "S17_assemble"
        self.base.state.save()
        return self.project / record["report_destination"]

    def test_h1_repair_reuses_review_prose_change_needs_focused_reading(self):
        old = self.prepare()
        source = "## Methods\n\n" + (self.project/METHODS).read_text(encoding="utf-8")
        self.text(METHODS, source)
        self.assertFalse(early.verify(self.project))
        self.assertEqual(early.start(self.project, "/root")["id"], "E001")
        self.text(METHODS, source + " A previously used adjustment is now described.")
        self.assertTrue(early.verify(self.project))
        record = early.start(self.project, "/root")
        self.assertEqual(record["changed_since_previous"], [METHODS])
        self.assertTrue(early.verify(self.project))
        early.attach(self.project, self.base.report(record))
        self.assertFalse(early.verify(self.project))
        old.write_text("Altered", encoding="utf-8")
        self.assertTrue(early.verify(self.project))

    def test_assembly_must_not_replace_analysis_review(self):
        self.prepare()
        self.text("03_analysis/code/analyse.R", "z <- x / coefficient")
        with self.assertRaisesRegex(ValueError, "S17"):
            early.start(self.project, "/root")

    def test_assembly_cannot_replace_non_go(self):
        self.prepare("NO_GO")
        self.text(METHODS, "Changed.")
        with self.assertRaisesRegex(ValueError, "GO"):
            early.start(self.project, "/root")

    def evidence(self):
        source, script = "00_input/manual.txt", "03_analysis/code/analyse.R"
        result, replay = "03_analysis/results/main.json", ".wf/reproduction/main-fixture.json"
        code = "calibrated <- raw * 3.275"
        passage = "Multiply by 3.275 for calibration."
        self.text(source, passage)
        self.text(script, code)
        inputs = {"01_protocol/protocol_final.md": _sha256(self.project/"01_protocol/protocol_final.md")}
        producer = _sha256(self.project/script)
        output = {"estimate": 0.67, "environment": {"writer": "medpaper-results-v1", "script": script,
                  "script_sha256": producer, "inputs": inputs}}
        for path in (result, replay):
            atomic_json(self.project/path, output)
        fingerprint = _sha256(self.project/result)
        atomic_json(self.project/PROOFS, {result: {"identity": {"output": fingerprint, "script": producer,
                    "inputs": inputs}, "replayed": replay, "replay_sha256": _sha256(self.project/replay)}})
        row = {"path": METHODS, "text": "Values were multiplied by 3.275.", "value": "3.275",
               "source_path": source, "source_sha256": _sha256(self.project/source), "locator": "Calibration",
               "excerpt": passage, "script": script, "code": code, "result": result, "result_sha256": fingerprint}
        self.text(METHODS, "## Methods\n\n" + row["text"])
        atomic_json(self.project/"07_manuscript/claim_bindings.json",
                    {"schema_version": 1, "claims": [], "method_constants": [row]})
        return row

    def check(self, rel):
        ctx = Ctx(None, self.base.state, self.project, SimpleNamespace(id="S17_assemble"), {"path": rel})
        return numbers_have_provenance(ctx)

    def test_evidence_inherits_exact_scope_only(self):
        row = self.evidence()
        self.assertTrue(self.check(METHODS).ok)
        text = "# Methods\n\n" + row["text"] + "\n\n# Results\n\nNo other observations."
        for rel in (FULL, "08_submission/integration/full_manuscript.md"):
            self.text(rel, text)
            self.assertTrue(self.check(rel).ok)
            self.text(rel, text + " Another 3.275.")
            self.assertFalse(self.check(rel).ok)
        self.text(METHODS, row["text"].replace("multiplied", "divided"))
        self.assertFalse(self.check(METHODS).ok)

    def test_actual_source_changes_invalidate_check_receipts(self):
        row = self.evidence()
        receipts = Receipts(self.project, SimpleNamespace(targets={}), self.base.state)
        receipts.engine = {}
        def key():
            return receipts.identity(SimpleNamespace(id="S17_assemble"),
                                     {"check": "numbers_have_provenance", "path": METHODS})
        before = key()
        for rel in (row["script"], row["source_path"], ".wf/reproduction/main-fixture.json", row["result"]):
            path = self.project/rel
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            self.assertNotEqual(key(), before)
            self.assertFalse(self.check(METHODS).ok)
            path.write_bytes(data)

    @unittest.skipUnless(shutil.which("pandoc"), "Reader rendering requires Pandoc")
    def test_real_reader_conversion_preserves_editable_citations(self):
        for name, text in {"title": "# A synthetic example for an assembly test",
                           "keywords": "Keywords: adult, therapy, follow-up", "abstract": "Abstract text.",
                           "introduction": "Prior work [@Fixture].", "methods": "## Methods\n## Patients\nAdults.",
                           "results": "## Results\nSee Figure 1.", "discussion": "Interpretation."}.items():
            self.text("07_manuscript/" + name + ".md", text)
        entry = {"citekey": "Fixture", "authors": [{"last": "Example", "first": "Synthetic"}],
                 "title": "Synthetic reading fixture", "year": "2000", "journal": "Fixture"}
        atomic_json(self.project/"06_refs/library.json", {"entries": [entry]})
        self.text("06_refs/refs.bib", to_bibtex([entry]))
        source = self.text(FULL, assemble(self.project))
        original = source.read_bytes()
        with patch("wfcore.refproof.validate_local_proof", return_value=(True, [], 1)):
            folder = export(self.project, "manuscript", "请制作第三方阅读副本")
        for file in folder.rglob("*"):
            if file.is_file():
                self.assertFalse(file.stat().st_mode & stat.S_IWUSR)
                file.chmod(file.stat().st_mode | stat.S_IWUSR)
        text = (folder/FULL).read_text(encoding="utf-8")
        self.assertIn("Synthetic reading fixture".lower(), text.lower())
        self.assertIn("[Figure 1](../05_figures/out/Figure1.svg)", text)
        self.assertNotIn("@Fixture", text)
        self.assertNotIn("{#refs}", text)
        self.assertEqual(original, source.read_bytes())
        self.assertIn(b"@Fixture", original)

    def test_dangling_reader_references_fail_before_export(self):
        for text in ("As shown in Figure 9.", "[Table](../missing.xlsx)", "Unknown [@missing].",
                     "# Study\n# Methods\n# Results\nFindings.", "# Methods\n\n## Methods\nWe enrolled adults."):
            self.text(FULL, text)
            with self.assertRaises(ValueError):
                export(self.project, "manuscript", "请制作第三方阅读副本")
            self.assertFalse((self.project/".wf/external_review").exists())


if __name__ == "__main__":
    unittest.main()
