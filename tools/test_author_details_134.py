"""Journal-specific title-page declarations and review-facing identity protection."""
import unittest
from unittest.mock import patch

from docx import Document

import test_submission_structure_127 as fixtures
from wfcore import journalspec as js, submissionlayout as sl


class AuthorDetailsTests(unittest.TestCase):
    def setUp(self):
        case = fixtures.SubmissionStructureTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.case, self.project = case, case.project
        case.authors["authors"][0]["degrees"] = ["MD", "PhD"]
        case.authors["corresponding"]["tel"] = case.authors["corresponding"].pop("phone")
        case.authors.update(funding="Funding: Supported by grant TEST-2026-123.",
                            conflicts="The authors declare no competing interests.",
                            acknowledgements="This unrelated field must stay out of the title page.")
        case.data(sl.AUTHOR_FACTS, case.authors)
        self.spec = {"heading": "Declarations", "fields": [
            {"field": "funding", "label": "Funding"}, {"field": "conflicts", "label": "Competing interests"}]}

    def configure(self, *, blind=False, separate=False):
        case = self.case
        case.target["blinded_main_manuscript"] = blind
        passage = "Include funding and competing interests on the title page, in that order."
        with patch.object(fixtures, "GUIDE", fixtures.GUIDE + "\n" + passage):
            case.captured_override(separate_title_page=separate)
        context = fixtures.jc.current(self.project)
        source = next(iter(context["sources"].values()))
        settings = case.target["submission_layout"]
        settings["title_page_statements"] = self.spec
        settings["evidence"]["title_page_statements"] = {
            "source_id": source["id"], "quote": passage, "locator": "Title page", "status": "required"}
        case.data(sl.TARGET, case.target)
        requirements = fixtures.jc.load(self.project, fixtures.jc.REQUIREMENTS)
        for row in requirements["guide_rules"]:
            if row["topic"] == "layout": row["check"]["value"] = settings
        case.data(fixtures.jc.REQUIREMENTS, requirements)
        fixtures.jc.seal(self.project)

    def test_real_title_page_and_anonymous_manuscript(self):
        self.configure(blind=True)
        statements = self.case.text("08_submission/integration/statements.md", "# Declarations and Statements\n\n"
                                    "## Funding\n\nSupported by grant TEST-2026-123.\n\n"
                                    "## Conflicts of interest\n\nThe authors declare no competing interests.\n")
        main = self.case.successful()
        page = self.case.successful("title_page")
        self.case.preview(page, "StructuredAuthorPage.docx")
        self.assertNotIn("TEST-2026-123", "\n".join(p.text for p in Document(main).paragraphs))
        doc = Document(page)
        lines = [p.text for p in doc.paragraphs if p.text]
        self.assertIn("Synthetic Author, MD, PhD (1)", lines)
        self.assertTrue(any("Synthetic Road 42" in line and "+8613800123456" in line for line in lines))
        self.assertEqual(lines[-5:], ["Declarations", "Funding", "Supported by grant TEST-2026-123.",
                                      "Competing interests", self.case.authors["conflicts"]])
        self.assertNotIn(self.case.authors["acknowledgements"], lines)
        self.assertEqual(sl.docx_problems(page, self.project, "title_page"), [])
        receipts = fixtures.buildproof.load(self.project)
        self.assertIn(str(statements), receipts[page.relative_to(self.project).as_posix()]["sources"])
        self.assertNotIn(str(statements), receipts[main.relative_to(self.project).as_posix()]["sources"])
        doc.add_paragraph("Unverified statement.")
        doc.save(page)
        self.assertTrue(sl.docx_problems(page, self.project, "title_page"))

    def test_optional_fields_in_separate_file_only_with_current_evidence(self):
        del self.spec["heading"]
        self.spec["fields"][0]["label"] = "Financial support"
        self.configure(separate=True)
        self.assertIn("Financial support: Supported by grant TEST-2026-123.", sl.admin_lines(self.project, "title_page"))
        self.assertNotIn("TEST-2026-123", " ".join(sl.admin_lines(self.project)))
        self.case.target["submission_layout"]["evidence"]["title_page_statements"]["status"] = "allowed"
        self.case.data(sl.TARGET, self.case.target)
        with self.assertRaisesRegex(ValueError, "required guide clause"): sl.policy(self.project)

    def test_missing_or_duplicate_declarations_do_not_create_a_second_source(self):
        self.configure()
        self.assertIn("Funding", sl.admin_lines(self.project))
        self.case.authors.update(funding="Funding: pending")
        self.case.data(sl.AUTHOR_FACTS, self.case.authors)
        with self.assertRaisesRegex(ValueError, "Missing confirmed"): sl.admin_lines(self.project)
        self.spec["fields"][0]["value"] = "Alternate wording"
        self.case.data(sl.TARGET, self.case.target)
        with self.assertRaisesRegex(ValueError, "second declaration"): sl.policy(self.project)

    def test_stale_reference_metadata_and_unlisted_correspondent(self):
        self.case.source.write_text("# Title\n\nOne [@first] and two [@first; @second].", encoding="utf-8")
        self.case.authors["title_page_fields"] = {"References": 58}
        self.case.data(sl.AUTHOR_FACTS, self.case.authors)
        self.assertIn("References: 2", sl.admin_lines(self.project))
        self.case.authors["corresponding"]["name"] = "Unlisted Author"
        self.case.data(sl.AUTHOR_FACTS, self.case.authors)
        with self.assertRaisesRegex(ValueError, "ordered author list"): sl.admin_lines(self.project)

    def test_conflicting_or_duplicated_existing_statements_stop_before_build(self):
        self.configure()
        for body in ("## Funding\n\nAnother funder.", "Funding: A different grant.",
                     "## Funding\n\nSupported by grant TEST-2026-123.\n\n## Funding\n\nSupported by grant TEST-2026-123."):
            self.case.text("08_submission/integration/statements.md", "# Declarations and Statements\n\n" + body)
            with self.assertRaisesRegex(ValueError, "conflicting declarations"): sl.admin_lines(self.project)

    def test_blind_scan_rejoins_runs_and_inspects_supplement_headers(self):
        self.case.target["blinded_main_manuscript"] = True
        self.case.data(sl.TARGET, self.case.target)
        doc = Document()
        para = doc.sections[0].header.paragraphs[0]
        para.add_run("Synthetic Au")
        para.add_run("thor").bold = True
        doc.add_paragraph("+8613800123456")
        output = self.project/"supplement.docx"
        doc.save(output)
        problems = js.blind_problems(output, self.project, "supplementary")
        self.assertTrue(any("Synthetic Author" in problem for problem in problems))
        self.assertTrue(any("+8613800123456" in problem for problem in problems))

    def test_registered_grant_is_excluded_only_in_administrative_sections(self):
        text = ("# Results\n## Ethics\nTEST-2026-123 and 17.\n# Declarations and Statements\n## Funding\n"
                "Supported under TEST-2026-123, with 17 observations.\n# Discussion\nTEST-2026-123.")
        masked = js.admin_scrub(text, self.project, "08_submission/integration/full_manuscript.md")
        self.assertEqual(masked.count("TEST-2026-123"), 2)
        self.assertEqual(masked.count("17"), 2)
        self.assertEqual(len(masked), len(text))


if __name__ == "__main__":
    unittest.main(verbosity=2)
