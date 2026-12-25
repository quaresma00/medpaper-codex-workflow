"""Outgoing Word bibliography checks against locally verified synthetic PubMed XML."""
import unittest

from docx import Document

import test_reference_view_12914 as fixture
from wfcore import referenceformat as rf
from wfcore.readiness import atomic_json


class Examples(fixture.ReferenceViewTests):
    def raw(self):
        text = super().raw()
        text = text.replace("<JournalIssue>", "<JournalIssue><Volume>12</Volume><Issue>Suppl 1</Issue>", 1)
        text = text.replace("</Article>", "<Pagination><MedlinePgn>e1092</MedlinePgn></Pagination></Article>", 1)
        return text.replace("<JournalIssue><PubDate>", "<JournalIssue><Issue>7</Issue><PubDate>")


class RenderedReferences(unittest.TestCase):
    def setUp(self):
        self.f = Examples()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.project = self.f.project
        self.main = self.project / rf.MAIN
        self.main.parent.mkdir(parents=True)
        self.main.write_text("# Introduction\nTest [@article101].", encoding="utf-8")
        self.rel = "08_submission/bundle/article.docx"
        self.doc = self.project / self.rel
        self.doc.parent.mkdir()
        self.item = {"role":"manuscript","file":self.rel}
        self.good = "1. Fixture A. Synthetic clinical question one. Journal. 2026;12(Suppl 1):e1092."
        self.sources = {}

    def measure(self, *lines, required=None):
        d = Document()
        d.add_heading("References", 1)
        for line in lines:
            d.add_paragraph(line)
        d.add_heading("Figure legends", 1)
        d.add_paragraph("Excluded metadata Suppl 1 e1092 or 7.")
        d.save(self.doc)
        atomic_json(self.project/rf.MANIFEST_REL, {"items": [self.item]})
        if required:
            atomic_json(self.project/rf.RULES, {"guide_rules": [
                {"topic":"references","status":"required","check":{
                    "type":"manual","roles":["manuscript"],"reference_fields":required}}]})
        return rf.measure(self.project, {self.rel:self.doc}, self.sources)[0]

    def test_real_supplement_number_and_locator_in_final_docx(self):
        row = self.measure(self.good)
        self.assertEqual(row["status"], "PASS", row)
        self.assertIn("supplement=1", row["checks"])
        self.assertIn("elocation=1", row["checks"])
        self.assertEqual(set(self.sources), {rf.LIB,rf.MAIN})
        self.assertNotIn("issue_only", row["checks"])

    def test_missing_or_changed_supplement_warns_unless_required(self):
        for text in (self.good.replace("(Suppl 1)", ""), self.good.replace("Suppl 1", "Suppl 2")):
            row = self.measure(text)
            self.assertEqual(row["status"], "WARN", row)
            self.assertIn("supplement", row["defects"][0])
        row = self.measure(self.good.replace("(Suppl 1)", ""), required=["supplement"])
        self.assertEqual(row["status"], "FAIL", row)

    def test_issue_without_volume_and_no_ordinary_issue_quota(self):
        self.main.write_text("# Introduction\nTest [@article202].", encoding="utf-8")
        row = self.measure("1. Test article 2026;(7):345. doi:10.1000/two.")
        self.assertEqual(row["status"], "PASS", row)
        self.assertIn("issue_only=1", row["checks"])
        row = self.measure("7. Test article 2026:345. doi:10.1000/two.")
        self.assertEqual(row["status"], "WARN", row)
        self.assertEqual(rf._locators("42", "6", "49-52"), {"volume":"42"})

    def test_ambiguous_mapping_needs_reading_never_automatic_failure(self):
        row = self.measure(self.good, self.good, required=["elocation"])
        self.assertEqual(row["status"], "WARN", row)
        self.assertIn("no unique", row["defects"][0])

    def test_no_cross_reference_lending_or_supplement_leakage(self):
        self.item["legend_scope"] = "main"
        self.main.write_text("# Introduction\nTest [@article101].\n# Figure legends\n"
                             "## Figure 1. Main\nExample\n## Figure S1. Supplement\nSee [@article202].",
                             encoding="utf-8")
        row = self.measure(self.good.replace("e1092", "e9012"), "2. Other e1092.", required=["elocation"])
        self.assertEqual(row["status"], "FAIL", row)
        self.assertNotIn("issue_only", row["checks"])
        self.assertIn("elocation", row["defects"][0])

    def test_missing_proof_stops_even_when_formatted_word_is_present(self):
        (self.project/rf.VER).unlink()
        row = self.measure(self.good)
        self.assertEqual(row["status"], "FAIL", row)
        self.assertIn("evidence", row["defects"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
