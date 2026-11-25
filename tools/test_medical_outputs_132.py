"""Synthetic upload coverage controls; these are not real manuscript reviews."""
from pathlib import Path
import tempfile
import unittest

from wfcore import medicalstyle as m
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.state import State


class FinalMedicalOutputs(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="medpaper-output-coverage-")
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)
        State(self.project).create("medpaper", "1.15.0", "S23_package")
        atomic_json(self.project / "08_submission/integration/artifact_plan.json",
                    {"main_figures": [], "main_tables": [], "supp_figures": [], "supp_tables": []})

    def pdf(self, rel, text="Synthetic methods for a controlled test fixture."):
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
        writer = PdfWriter()
        page = writer.add_blank_page(612, 792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"):
            DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        writer.write(path)
        return path

    def manifest(self, items):
        atomic_json(self.project / "08_submission/bundle/manifest.json", {"items": items})

    def report(self, upload=None, render=None):
        report = {"medical_style_version": 1, "display_findings": {}}
        if upload:
            render = render or upload
            report["document_layout"] = [{
                "upload": upload, "source_sha256": _sha256(self.project / upload),
                "render": render, "render_sha256": _sha256(self.project / render),
                "locator": "Synthetic first-page test fixture.",
                "observation": "Controlled page-layout interface fixture; this is not a real medical review.",
            }]
        return report

    def test_specific_supplement_roles_scan_actual_pdf_text(self):
        for role in ("supplementary_methods", "supplementary_tables", "supplementary_figures",
                     "supplementary_figure_legends", "supplementary"):
            with self.subTest(role=role):
                rel = f"08_submission/bundle/{role}.pdf"
                self.pdf(rel, "As an AI language model, I can help.")
                self.manifest([{"file": rel, "role": role}])
                issues = m.scan(self.project, "journal", True)
                self.assertEqual({row["path"] for row in issues}, {rel})
                self.assertIn("assistant_voice", {row["kind"] for row in issues})

    def test_pdf_methods_need_current_layout_observation(self):
        rel = "08_submission/bundle/Supplemental_File_1_Supplementary_Methods.pdf"
        self.pdf(rel)
        self.manifest([{"file": rel, "role": "supplementary_methods"}])
        self.assertTrue(any("DOCX/PDF layout" in problem
                            for problem in m.verify(self.project, self.report(), "journal", True)))
        report = self.report(rel)
        self.assertEqual(m.verify(self.project, report, "journal", True), [])
        self.assertEqual(m.layout_inputs(self.project, report), {rel: _sha256(self.project / rel)})
        self.assertFalse((self.project / "08_submission/evidence").exists())

    def test_changed_pdf_cannot_reuse_old_layout_reading(self):
        rel = "08_submission/bundle/methods.pdf"
        self.pdf(rel)
        self.manifest([{"file": rel, "role": "supplementary_methods"}])
        report = self.report(rel)
        self.pdf(rel, "Changed wording in the synthetic methods fixture.")
        self.assertTrue(any("current upload/render bytes" in problem
                            for problem in m.verify(self.project, report, "journal", True)))

    def test_pdf_layout_can_reuse_existing_render_with_drift_detection(self):
        from PIL import Image
        rel = "08_submission/bundle/methods.pdf"
        preview = "08_submission/evidence/methods-page.png"
        self.pdf(rel)
        self.manifest([{"file": rel, "role": "supplementary_methods"}])
        path = self.project / preview
        path.parent.mkdir(parents=True)
        Image.new("RGB", (20, 20), "white").save(path)
        report = self.report(rel, preview)
        self.assertEqual(m.verify(self.project, report, "journal", True), [])
        Image.new("RGB", (20, 20), "black").save(path)
        self.assertTrue(m.verify(self.project, report, "journal", True))

    def test_one_pdf_observation_cannot_cover_two_uploads(self):
        methods = "08_submission/bundle/methods.pdf"
        tables = "08_submission/bundle/tables.pdf"
        self.pdf(methods)
        self.pdf(tables)
        self.manifest([{"file": methods, "role": "supplementary_methods"},
                       {"file": tables, "role": "supplementary_tables"}])
        report = self.report(methods)
        self.assertTrue(m.verify(self.project, report, "journal", True))
        report["document_layout"].extend(self.report(tables)["document_layout"])
        self.assertEqual(m.verify(self.project, report, "journal", True), [])

    def test_unlisted_pdf_cannot_be_used_as_direct_upload_render(self):
        actual = "08_submission/bundle/methods.pdf"
        other = "08_submission/bundle/unlisted.pdf"
        self.pdf(actual)
        self.pdf(other)
        self.manifest([{"file": actual, "role": "supplementary_methods"}])
        with self.assertRaisesRegex(ValueError, "inspected PDF upload"):
            m.layout_inputs(self.project, self.report(other))

    def test_missing_or_non_pdf_bytes_are_not_layout_evidence(self):
        rel = "08_submission/bundle/methods.pdf"
        path = self.pdf(rel)
        self.manifest([{"file": rel, "role": "supplementary_methods"}])
        report = self.report(rel)
        path.unlink()
        with self.assertRaises(ValueError):
            m.layout_inputs(self.project, report)
        path.write_text("Not an actual PDF.", encoding="utf-8")
        from pypdf.errors import PdfReadError
        with self.assertRaises(PdfReadError):
            m.layout_inputs(self.project, report)

    def test_non_upload_working_files_are_excluded(self):
        rel = "08_submission/bundle/unused-methods.pdf"
        self.pdf(rel, "As an AI language model, I can help.")
        self.manifest([{"file": rel, "role": "supplementary_methods", "upload": False}])
        self.assertEqual(m.scan(self.project, "journal", True), [])
        self.assertEqual(m.verify(self.project, self.report(), "journal", True), [])
        with self.assertRaises(ValueError):
            m.layout_inputs(self.project, self.report(rel))

    def test_docx_keeps_existing_render_contract(self):
        from docx import Document
        rel = "08_submission/bundle/methods.docx"
        preview = "08_submission/evidence/methods.pdf"
        path = self.project / rel
        path.parent.mkdir(parents=True)
        doc = Document()
        doc.add_paragraph("Synthetic methods document for interface testing.")
        doc.save(path)
        self.pdf(preview)
        self.manifest([{"file": rel, "role": "supplementary_methods"}])
        self.assertEqual(m.verify(self.project, self.report(rel, preview), "journal", True), [])
        with self.assertRaises(ValueError):
            m.layout_inputs(self.project, self.report(rel))


if __name__ == "__main__":
    unittest.main(verbosity=2)
