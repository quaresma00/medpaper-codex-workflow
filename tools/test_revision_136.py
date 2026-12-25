"""Synthetic journal amendments, verified issue data and managed DOCX cleanup."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from docx.shared import Inches
from manuscript import build_docx
from text import polish
import test_pubmed_id_scope_1291 as xml_fixture
import test_renewable_evidence_12914 as refs
from test_source_aligned import DEFAULT_STYLE
from wfcore import buildproof, rebuild, revision, presentationdelta as delta
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.state import State


class RevisionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="medpaper-revision-136-")
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.state = State(self.project).create("medpaper", "1.36.0", "S23_package")
        self.source = self.project / "08_submission/integration/full_manuscript.md"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("# Results\n\nThe threshold was 45 mg.\n", encoding="utf-8")
        self.output = self.project / "08_submission/bundle/letter.docx"
        self.output.parent.mkdir()
        self.rel = self.output.relative_to(self.project).as_posix()
        self.settings = self.project / "08_submission/docx_style.json"
        self.facts = self.project / "00_input/author_info.json"
        self.staged = self.project / "temp/repaginated.docx"
        self.staged.parent.mkdir()
        env = patch.dict(os.environ, {"MEDPAPER_PROJECT": str(self.project)})
        env.start()
        self.addCleanup(env.stop)

    def batch(self):
        baseline = revision.snapshot(self.project)
        self.batch_record = {"round_id": "R002", "schema_version": 2, "baseline": baseline, "status": "active",
                             "validation_stages": ["S23_package"], "allowed_files": [self.rel],
                             "presentation_baseline": delta.snapshot(self.project, baseline)}
        self.round_path = self.project / ".wf/revisions/R002.json"
        atomic_json(self.round_path, self.batch_record)
        self.state.data["active_revision_round"] = "R002"
        self.state.save()

    def result(self):
        return delta.classify(self.project, self.batch_record)["class"]

    def test_conflicts_synonyms_only_on_confirmed_declaration(self):
        atomic_json(self.facts, {"conflicts": "No conflicts of interest."})
        old = self.source.read_text() + "\n## Conflicts of interest\n\nThe authors declare no competing interests."
        self.source.write_text(old)
        self.batch()
        new = old.replace("The authors declare no competing interests.", "None declared.")
        self.source.write_text(new)
        self.assertEqual(self.result(), "presentation")
        self.source.write_text(new.replace("45 mg", "54 mg"))
        self.assertEqual(self.result(), "scientific")
        self.source.write_text(new.replace("None declared.", "The authors report a financial conflict."))
        self.assertEqual(self.result(), "author_confirmation_required")
        self.source.write_text(old)
        atomic_json(self.facts, {"conflicts": "The authors report a financial conflict."})
        self.assertEqual(self.result(), "author_confirmation_required")

    def test_word_clinical_negation_needs_scientific_review(self):
        doc = Document()
        paragraph = doc.add_paragraph("The intervention did not reduce mortality.")
        doc.save(self.output)
        self.batch()
        paragraph.text = "The intervention did reduce mortality."
        doc.save(self.output)
        self.assertEqual(self.result(), "scientific")

    def test_no_blanket_declaration_or_negation_exemption(self):
        old = "Competing interests: No conflicts of interest."
        self.source.write_text(old)
        self.batch()
        self.source.write_text("Competing interests: None.")
        self.assertEqual(self.result(), "author_confirmation_required")
        self.source.write_text("No differences were seen.\n" + old)
        self.assertEqual(self.result(), "scientific")

    def test_snapshot_replaced_only_by_real_pre_edit_round(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(polish.cmd_snapshot(argparse.Namespace(force=False)), 0)
            self.source.write_text("# Results\n\nThe threshold was 60 mg.\n")
            self.batch()
            self.assertEqual(polish.cmd_snapshot(argparse.Namespace(force=False, new_round=True)), 0)
        self.assertEqual(self.result(), "presentation")
        copy = self.source.parent / "prepolish/full_manuscript.md"
        copy.write_text("60 mg was actually 65 mg.")
        self.assertNotEqual(self.result(), "presentation")

    def test_same_round_postedit_snapshot_cannot_hide_clinical_change(self):
        self.batch()
        self.source.write_text("The threshold was 65 mg.")
        with self.assertRaisesRegex(ValueError, "before editing"):
            polish.cmd_snapshot(argparse.Namespace(force=False, new_round=True))
        self.assertEqual(self.result(), "scientific")

    def test_supplement_issue_checked_against_real_matching_xml_and_context(self):
        # Reuse the bundled synthetic XML verifier, not a boolean-only test receipt.
        fake = refs.RenewableReferenceTests()
        xml = xml_fixture.article().replace("<JournalIssue>", "<JournalIssue><Volume>7</Volume><Issue>Suppl 1</Issue>")
        with patch.object(refs.xml_fixture, "article", return_value=xml):
            fake.setUp()
        self.addCleanup(fake.doCleanups)
        output = fake.project / "08_submission/bundle/test.docx"
        output.parent.mkdir(parents=True)

        def doc(suffix="", threshold=30):
            d = Document()
            for p in ("Results", f"The cutoff was {threshold} mg.", "References",
                      f"1. Fixture A. Synthetic primary clinical article. Synthetic Clinical Journal 2026;7{suffix}:12.",
                      "Figure legends", "Figure 1. Population characteristics."):
                d.add_paragraph(p)
            d.save(output)
        doc()
        fake.row["baseline"] = revision.snapshot(fake.project)
        fake.row["presentation_baseline"] = delta.snapshot(fake.project, fake.row["baseline"])
        doc(" (Suppl 1)")
        self.assertEqual(fake.classification()["class"], "presentation")
        doc(" (Suppl 2)")
        self.assertNotEqual(fake.classification()["class"], "presentation")
        doc(" (Suppl 1)", 31)
        self.assertEqual(fake.classification()["class"], "scientific")
        doc(" (Suppl 1)")
        (fake.project / fake.verifier_cache).write_text(xml.replace("Suppl 1", "Suppl 2"))
        self.assertNotEqual(fake.classification()["class"], "presentation")

    def managed(self):
        atomic_json(self.settings, DEFAULT_STYLE)
        atomic_json(self.output.parent / "manifest.json", {"items": [{"file": self.rel, "role": "cover_letter"}]})
        doc = Document()
        doc.add_paragraph("Dear Editor,")
        doc.add_paragraph("Synthetic letter for layout testing.")
        doc.save(self.output)
        build_docx.normalize_docx(self.output, DEFAULT_STYLE, "cover_letter")
        self.original = buildproof.record(self.project, self.output, [self.source, self.settings],
            entrypoints=[self.source], tool="tools/manuscript/build_docx.py",
            parameters={"kind": "cover_letter", "style": str(self.settings), "inputs": [str(self.source)]})
        doc = Document(self.output)
        doc.paragraphs[1].paragraph_format.left_indent = Inches(0.25)
        doc.save(self.staged)

    def finalize(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return build_docx.finalize(argparse.Namespace(output=self.output, style_config=self.settings,
                layout_copy=self.staged, kind="cover_letter"))

    def test_managed_cleanup_tracks_final_bytes_and_rebuilds_from_original_sources(self):
        self.managed()
        staged = self.staged.read_bytes()
        self.batch()
        self.assertEqual(self.finalize(), 0)
        final = buildproof.load(self.project)[self.rel]
        self.assertEqual(final["sha256"], _sha256(self.output))
        self.assertNotEqual(final["sha256"], self.original["sha256"])
        self.assertEqual(final["finalization"]["original_build_sha256"], self.original["sha256"])
        self.assertEqual(final["content_sha256"], self.original["content_sha256"])
        self.assertEqual(final["sources"], self.original["sources"])
        self.assertEqual(self.staged.read_bytes(), staged)
        self.assertEqual(revision.active(self.project)["build_receipts"][self.rel], final)
        self.assertEqual(rebuild.plan(self.project), [])
        self.source.write_text("A source correction follows.")
        self.assertEqual([r["output"] for r in rebuild.plan(self.project)], [self.rel])

    def test_no_untracked_author_edit_can_be_adopted_as_cleanup(self):
        self.managed()
        doc = Document(self.output)
        doc.add_paragraph("Author's own wording.")
        doc.save(self.output)
        original = self.output.read_bytes()
        with self.assertRaisesRegex(ValueError, "outside"):
            self.finalize()
        self.assertEqual(self.output.read_bytes(), original)
        with self.assertRaisesRegex(ValueError, "outside"):
            rebuild.plan(self.project)

    def test_hidden_author_change_or_stale_input_cannot_be_finalized(self):
        self.managed()
        doc = Document(self.staged)
        doc.core_properties.author = "Hidden author"
        doc.save(self.staged)
        with self.assertRaisesRegex(ValueError, "metadata"):
            self.finalize()
        self.source.write_text("A new version.")
        with self.assertRaisesRegex(ValueError, "inputs changed"):
            self.finalize()
        self.assertEqual(_sha256(self.output), self.original["sha256"])

    def test_cleanup_rolls_back_if_receipt_write_fails(self):
        self.managed()
        self.batch()
        def write(path, value):
            if path == self.round_path:
                raise OSError("synthetic write failure")
            atomic_json(path, value)
        with patch("wfcore.buildproof.atomic_json", side_effect=write), self.assertRaisesRegex(OSError, "synthetic"):
            self.finalize()
        self.assertEqual(_sha256(self.output), self.original["sha256"])
        self.assertEqual(buildproof.load(self.project)[self.rel], self.original)
        self.assertNotIn("build_receipts", revision.active(self.project))


if __name__ == "__main__":
    unittest.main()
