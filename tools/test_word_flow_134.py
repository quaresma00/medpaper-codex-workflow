"""Actual Word pagination and section boundaries, using synthetic fixtures only."""
import os
import subprocess
import sys
import unittest
from copy import deepcopy

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION_START
from docx.enum.text import WD_BREAK
from docx.oxml.ns import qn

import test_submission_structure_127 as specimens
from manuscript.build_docx import audit_docx, load_style, normalize_docx
from wfcore import submissionlayout as layout
from wfcore.submission import docx_sections


class WordFlowTests(unittest.TestCase):
    def fixture(self):
        sample = specimens.SubmissionStructureTests()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        return sample

    def test_explicit_legacy_tables_use_the_same_paged_layout_and_preserve_notes(self):
        sample = self.fixture()
        # No journal layout profile: the explicit --tables-json path still
        # has to place tables before the legends, without adding author data.
        (sample.project / layout.TARGET).unlink()
        entries = sample.plan["main_tables"]
        entries[0]["caption"] = "Table 1: Synthetic characteristics"
        entries[-1]["orientation"] = "landscape"
        spec = sample.data("08_submission/integration/table_layout.json", {"tables": entries})
        output = sample.project / "08_submission/bundle/manuscript.docx"
        command = [sys.executable, str(specimens.ROOT/"tools/manuscript/build_docx.py"),
                   "build", "--kind", "manuscript", "--input", str(sample.source),
                   "--style-config", str(sample.style), "--output", str(output), "--tables-json", str(spec)]
        proc = subprocess.run(command, env={**os.environ, "MEDPAPER_PROJECT": str(sample.project)},
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        doc = Document(output)
        self.assertEqual([s.orientation for s in doc.sections],
                         [WD_ORIENT.PORTRAIT, WD_ORIENT.PORTRAIT, WD_ORIENT.LANDSCAPE, WD_ORIENT.PORTRAIT])
        self.assertFalse(doc.element.xpath(".//w:br[@w:type='page']"))
        body = list(doc.element.body)
        refs = body.index(layout.section_heading(doc, "References"))
        legends = body.index(layout.section_heading(doc, "Figure legends"))
        self.assertEqual(len(doc.tables), 2)
        for table in doc.tables:
            self.assertTrue(refs < body.index(table._tbl) < legends)
            self.assertTrue(all(row._tr.xpath("./w:trPr/w:cantSplit") for row in table.rows))
            self.assertEqual(len(table._tbl.xpath(".//w:tblHeader")), 1)
        _, sections, _ = docx_sections(output)
        self.assertEqual(sections["Tables"].count("All values are invented"), 2)
        self.assertNotIn("invented", sections["References"] + sections["Figure legends"])
        sample.preview(output, "WordFlowMixed.docx")
        doc.sections[-1].orientation = WD_ORIENT.LANDSCAPE
        doc.save(output)
        issues = audit_docx(output, load_style(sample.style), "manuscript", ["Figure 1"])
        self.assertTrue(any("portrait orientation" in issue for issue in issues), issues)

    def test_no_tables_aliases_one_break_only_and_reject_lost_pagination(self):
        sample = self.fixture()
        sample.plan["main_tables"] = []
        sample.data(layout.PLAN, sample.plan)
        sample.target["main_text_headings"] = {"References": "Bibliography", "Figure legends": "Figure captions"}
        sample.data(layout.TARGET, sample.target)
        output = sample.successful()
        style = {**load_style(sample.style), "reference_number_separator": "."}
        normalize_docx(output, style, "manuscript")
        doc = Document(output)
        refs = layout.section_heading(doc, "Bibliography")
        legends = layout.section_heading(doc, "Figure captions")
        body = list(doc.element.body)
        gap = body[body.index(refs)+1:body.index(legends)]
        breaks = [b for item in gap for b in item.iter(qn("w:br")) if b.get(qn("w:type")) == "page"]
        self.assertEqual(len(breaks), 1)
        self.assertEqual(audit_docx(output, style, "manuscript", ["Figure 1"]), [])
        for br in breaks:
            br.getparent().remove(br)
        doc.save(output)
        issues = audit_docx(output, style, "manuscript", ["Figure 1"])
        self.assertTrue(any("fresh page" in issue for issue in issues), issues)

    def test_continuous_section_or_break_before_reference_does_not_count(self):
        doc = Document()
        doc.add_heading("References", 1)
        p = doc.add_paragraph()
        p.add_run().add_break(WD_BREAK.PAGE)
        p.add_run("Reference on the current page.")
        doc.add_section(WD_SECTION_START.CONTINUOUS)
        heading = doc.add_heading("Figure legends", 1)
        self.assertFalse(layout.starts_new_page(heading._p))
        layout.ensure_legend_page(doc, {})
        self.assertTrue(layout.starts_new_page(heading._p))
        self.assertEqual(len(doc.element.xpath(".//w:br[@w:type='page']")), 2)
        self.assertFalse(doc.element.xpath(".//w:pageBreakBefore"))

    def test_returned_word_lost_table_break_and_duplicate_table_are_detected(self):
        sample = self.fixture()
        output = sample.successful()
        doc = Document(output)
        second = doc.tables[1]._tbl
        boundary = second.getprevious().getprevious()
        self.assertTrue(boundary.xpath("./w:pPr/w:sectPr"))
        boundary.getparent().remove(boundary)
        second.addnext(deepcopy(second))
        doc.save(output)
        issues = layout.docx_problems(output, sample.project, "manuscript")
        self.assertTrue(any("Table 2: each main table" in issue for issue in issues), issues)
        self.assertTrue(any("table inventory" in issue for issue in issues), issues)


if __name__ == "__main__":
    unittest.main(verbosity=2)
