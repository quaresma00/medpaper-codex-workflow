"""Numeric scope regressions using synthetic prose only; no real study or reference."""
import json
from pathlib import Path
import tempfile
import unittest

from wfcore import claims, registry, sourceclaims
from wfcore.checks import Ctx, load_all
from wfcore.checks.numbers import _offenders, _prose_offenders, normalize_grouping, numbers_cross_match, numbers_have_provenance
from wfcore.manuscript_scope import chapters, prose_sentences
from wfcore.state import State


class NumericScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="numeric-scope-134-")
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)
        self.pipe = registry.load()
        self.state = State(self.project).create("medpaper", self.pipe.meta["version"], "S17_assemble")
        self.state.data["engine_pin"] = "1.25.0"
        self.state.save()
        load_all()

    def write(self, rel, text):
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def data(self, rel, value):
        return self.write(rel, json.dumps(value))

    def context(self, path="07_manuscript/full_manuscript.md"):
        return Ctx(self.pipe, self.state, self.project, self.pipe.stage("S17_assemble"),
                   {"check": "numbers_have_provenance", "path": path})

    def test_grouped_numbers_next_to_prose_punctuation_are_one_number(self):
        for text in ("There were 1,284.", "Of 1,284, 650 were exposed.", "Counts were 1\u202f284 and 650."):
            with self.subTest(text=text):
                self.assertEqual(_offenders(text, {1284, 650}, {"1284", "650"}, set()), [])
                self.assertTrue(_offenders(text, {1, 284, 650}, {"1", "284", "650"}, set()))
        self.assertEqual(normalize_grouping("-1,284.50, -2,501.75."), "-1284.50, -2501.75.")
        self.assertTrue(_offenders("-1,284.50", {1284.5}, {"1284.5"}, set()))

    def test_lists_and_malformed_grouping_are_not_joined(self):
        for text in ("1, 284, 650", "1,28", "1,234,56", "1,234.56.7"):
            self.assertEqual(normalize_grouping(text), text)

    def test_adjacent_own_result_does_not_turn_non_numeric_citation_into_comparison(self):
        text = "The hazard ratio in our cohort was 1.87. Earlier studies reported a similar association [@prior]."
        self.assertEqual(sourceclaims.mask(self.project, "07_manuscript/discussion.md", text)[1], [])
        external = "The hazard ratio was 1.87 in the earlier cohort [@prior]."
        self.assertTrue(sourceclaims.mask(self.project, "07_manuscript/discussion.md", external)[1])
        # A citation placed after punctuation still belongs to the numeric assertion.
        self.assertTrue(sourceclaims.mask(self.project, "07_manuscript/discussion.md", "Earlier risk was 1.87. [@prior]")[1])
        self.assertTrue(sourceclaims.mask(self.project, "07_manuscript/discussion.md", "Earlier risk was 1.87. [@prior] Our findings were similar.")[1])

    def test_sentence_boundaries_keep_abbreviations_decimals_and_external_numbers(self):
        text = "Smith et al. reported a risk ratio of 1.87 (P=0.02) [@prior]. Our findings were similar."
        sentences = list(prose_sentences(text))
        self.assertEqual(len(sentences), 2)
        self.assertIn("1.87", sentences[0])
        self.assertTrue(sourceclaims.mask(self.project, "07_manuscript/discussion.md", text)[1])

    def test_explicit_external_numeric_sentence_cannot_borrow_own_number_pool(self):
        for text in (
            "In the previous cohort, the risk ratio was 1.87. That study enrolled older adults [@prior].",
            "Smith et al. reported a risk ratio of 1.87. Their cohort was older [@prior].",
            "An earlier clinical trial reported a risk ratio of 1.87. Its design differed.",
        ):
            with self.subTest(text=text):
                self.assertTrue(sourceclaims.mask(self.project, "07_manuscript/discussion.md", text)[1])
        own = "In our cohort, the risk ratio was 1.87. A previous cohort also found an association [@prior]."
        self.assertEqual(sourceclaims.mask(self.project, "07_manuscript/discussion.md", own)[1], [])

    def test_full_manuscript_external_scan_excludes_methods_but_checks_real_discussion(self):
        text = "# Abstract\n\n## Discussion\nAbstract summary.\n\n# Methods\nWe used 4 knots [@method].\n\n# Discussion\nEarlier evidence was consistent [@prior]."
        self.assertEqual(sourceclaims.mask(self.project, "07_manuscript/full_manuscript.md", text)[1], [])
        bad = text.replace("Earlier evidence was consistent", "Earlier risk was 9.42")
        self.assertTrue(sourceclaims.mask(self.project, "07_manuscript/full_manuscript.md", bad)[1])
        # Renaming the section uses only the active journal mapping, not global guesses.
        self.data("08_submission/target_journal.json", {"main_text_headings": {"Discussion": "Interpretation"}})
        journal = bad.replace("# Discussion\nEarlier", "# Interpretation\nEarlier")
        self.assertTrue(sourceclaims.mask(self.project, "08_submission/integration/full_manuscript.md", journal)[1])

    def test_references_excluded_without_swallowing_following_legends(self):
        text = "# Results\nThere were 1284 participants.\n\n# References\nSmith A. 2024;12:456–462. doi:10.1000/test.\n\n# Figure legends\nThere were 9999 events."
        bad = _prose_offenders(self.context(), "07_manuscript/full_manuscript.md", text, {1284}, {"1284"}, set())
        self.assertEqual(bad, [(8, "9999")])
        text = text.replace("There were 9999 events.", "Study selection diagram.")
        self.assertEqual(_prose_offenders(self.context(), "07_manuscript/full_manuscript.md", text, {1284}, {"1284"}, set()), [])

    def test_abstract_reference_subheading_does_not_hide_unbound_numbers(self):
        text = "# Abstract\n\n## References\nThere were 9999 events.\n\n# References\nSmith A. 2024;12:456."
        self.assertEqual(_prose_offenders(self.context(), "07_manuscript/full_manuscript.md", text, set(), set(), set()), [(4, "9999")])
        self.assertIn("9999", claims.results_text(text, "07_manuscript/full_manuscript.md"))

    def test_journal_reference_alias_and_scientific_scope_are_separate(self):
        self.data("08_submission/target_journal.json", {"main_text_headings": {"References": "Literature cited", "Results": "Findings"}})
        journal = "# Findings\nThere were 1284 participants.\n\n# Literature cited\nSmith A. 2024;12:456."
        rel = "08_submission/integration/full_manuscript.md"
        self.assertEqual(_prose_offenders(self.context(rel), rel, journal, {1284}, {"1284"}, set()), [])
        self.assertIn("1284", claims.results_text(journal, rel, self.project))
        self.assertNotIn("1284", claims.results_text(journal, "07_manuscript/full_manuscript.md", self.project))

    def test_fenced_headings_do_not_change_chapter_scope(self):
        text = "# Results\n```text\n# References\n```\nThere were 9999 events.\n# Discussion\nInterpretation."
        self.assertEqual([row[0] for row in chapters(text)], ["results", "discussion"])
        self.assertIn("9999", claims.results_text(text, "07_manuscript/full_manuscript.md"))

    def test_methods_constants_cannot_authorize_results_or_external_claims(self):
        methods = "# Methods\nWe used 4 knots [@method]."
        self.write("07_manuscript/methods.md", methods)
        self.write("01_protocol/protocol.md", "The analysis uses 4 knots.")
        self.write("03_analysis/results/number_allowlist.tsv", "4\tconstant\t01_protocol/protocol.md\tThe number of spline knots is a design constant.\n")
        full = methods + "\n\n# Results\nThe risk ratio was 4."
        self.assertEqual(_prose_offenders(self.context(), "07_manuscript/full_manuscript.md", full, set(), set(), set()), [(5, "4")])
        self.assertTrue(sourceclaims.mask(self.project, "07_manuscript/discussion.md", "The earlier risk ratio was 4 [@prior].")[1])

    def test_assembled_gate_checks_actual_findings_while_ignoring_reference_metadata(self):
        context = {"outcome": "mortality", "population": "eligible patients", "comparison": "exposed versus control",
                   "model": "adjusted model", "timepoint": "one year", "unit": "risk ratio", "denominator": "eligible patients"}
        self.data("03_analysis/results/primary.json", {"result": {"context": context, "values": {"n": 1284, "estimate": 1.87}}})
        self.data("01_protocol/study_facts.json", {"numeric_facts": {"mortality": {"source": "03_analysis/results/primary.json", "pointer": "/result", "context": context}}})
        rel = "07_manuscript/full_manuscript.md"
        claim = "The mortality risk ratio was 1.87 among 1,284."
        self.data("07_manuscript/claim_bindings.json", {"schema_version": 1, "claims": [{"path": rel, "text": claim, "fact_ids": ["mortality"]}]})
        text = "# Results\n" + claim + "\n\n# References\nSmith A. 2024;12:456–462. doi:10.1000/test."
        self.write(rel, text)
        self.assertTrue(numbers_have_provenance(self.context()).ok)
        self.write(rel, text.replace("1,284", "1,285"))
        self.assertFalse(numbers_have_provenance(self.context()).ok)

    def test_table_crossmatch_normalizes_grouping_and_ci_conventions(self):
        from openpyxl import Workbook
        path = self.project / "04_tables/main/Table1.xlsx"
        path.parent.mkdir(parents=True)
        book = Workbook()
        book.active.append(["Participants", "Risk ratio (95% CI)"])
        book.active.append(["1,284", "1.87 (1.34 to 2.61)"])
        book.save(path)
        book.close()
        self.data("01_protocol/artifact_plan.json", {"main_tables": [{"id": "Table 1", "file": "04_tables/main/Table1.xlsx"}]})
        self.write("07_manuscript/results.md", "# Results\nAmong 1,284 participants, the risk ratio was 1.87 (95% CI 1.34 to 2.61) (Table 1).")
        self.assertTrue(numbers_cross_match(self.context()).ok)
        self.write("07_manuscript/results.md", "# Results\nAmong 1,299 participants, the risk ratio was 1.87 (Table 1).")
        self.assertFalse(numbers_cross_match(self.context()).ok)

    def test_table_crossmatch_respects_exact_table_and_sheet_and_sign(self):
        from openpyxl import Workbook
        plan = {"main_tables": [], "supp_tables": []}
        for path, group, sheets in [
                ("04_tables/main/Table1.xlsx", "main_tables", [("1", "11.26")]),
                ("04_tables/main/Table11.xlsx", "main_tables", [("11", "33.71")]),
                ("04_tables/supplementary/all.xlsx", "supp_tables", [("S1", "-2.41"), ("S2", "77.33")])]:
            file = self.project / path
            file.parent.mkdir(parents=True, exist_ok=True)
            book = Workbook()
            for index, (num, val) in enumerate(sheets):
                sheet = book.create_sheet() if index else book.active
                sheet.title = "Data " + num
                sheet.append(["Change", val])
                plan[group].append({"id":"Table "+num, "file":path, "sheet":sheet.title})
            book.save(file)
            book.close()
        self.data("01_protocol/artifact_plan.json",plan)
        for citation, value, ok in [
                ("Table 11", "11.26", False), ("Table 1", "33.71", False),
                ("Table 1", "11.2", False), ("Table 1", "11.3", True),
                ("Table S1", "77.33", False), ("Supplementary Table 1", "11.26", False),
                ("Supplementary Table 1", "−2.41", True), ("Suppl. Table 1", "−2.41", True),
                ("Table S1", "2.41", False), ("Tables S1–S2", "77.33", True),
                ("Table S2", "77.33", True), ("Table S3", "77.33", False),
                ("Tables S1 and S2", "77.33", True), ("Tables S1–S2", "11.26", False)]:
            with self.subTest(citation=citation,value=value):
                self.write("07_manuscript/results.md",f"The change was {value} ({citation}).")
                self.assertEqual(numbers_cross_match(self.context()).ok,ok)
        self.write("07_manuscript/results.md","The change was 77.33 (Table S1); it was −2.41 (Table S2).")
        self.assertFalse(numbers_cross_match(self.context()).ok)


if __name__ == "__main__":
    unittest.main(verbosity=2)
