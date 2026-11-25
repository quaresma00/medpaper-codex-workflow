"""Local equivalent wording needs real, version-bound before/after medical assessment."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from wfcore import buildproof, sectionwriting as sw
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.state import State


BEFORE = "No participants had missing age data."
AFTER = "Age data were complete for every participant."
PREFIX = "# Methods\n\nWe conducted a retrospective observational cohort study.\n\n"
SUFFIX = "\n\nThe analysis included 120 participants (P = 0.03; Table 2) [@cohort].\n"
SOURCE = "Age was recorded for every participant in the eligible cohort; no age values were missing."


class LocalWordingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="medpaper-wording-132-")
        self.addCleanup(self.tmp.cleanup); self.project = Path(self.tmp.name)
        State(self.project).create("medpaper", "1.32.0", "S08_methods")
        self.rel = "07_manuscript/methods.md"; self.source_rel = "01_protocol/protocol_final.md"
        self.path = self.put(self.rel, PREFIX + BEFORE + SUFFIX)
        self.source = self.put(self.source_rel, SOURCE)
        sw.begin(self.project, "methods", [self.source_rel])
        self.original = _sha256(self.path)
        self.put(self.rel, PREFIX + AFTER + SUFFIX)

    def put(self, rel, text):
        path = self.project / rel; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8"); return path

    def review(self, before=BEFORE, after=AFTER):
        return {
            "quote": after,
            "clinical_reading": "The Methods state that age was available for every participant in the cohort.",
            "fact_readback": "I read the protocol's age completeness statement against both passages; the population, measure and completeness agree.",
            "wording_equivalence": {
                "verdict": "UNCHANGED_SCIENCE", "baseline_sha256": self.original,
                "current_sha256": _sha256(self.path),
                "passages": [{"before": before, "after": after,
                    "medical_meaning": "Both sentences report complete age observations for all participants.",
                    "direction_negation_uncertainty": "No missing age data and complete age data express the same universal completeness claim; neither adds uncertainty or a subgroup.",
                    "source_readback": {"path": self.source_rel, "quote": SOURCE,
                        "interpretation": "The declared protocol states that every participant has an age value, supporting the completeness claim in both passages."}}]}}

    def accept(self, review=None):
        return sw.accept(self.project, "methods", self.review() if review is None else review)

    def test_equivalent_local_wording_records_real_evidence_without_a_scientific_reset(self):
        review = self.review(); self.accept(review)
        self.assertEqual(sw.problems(self.project, ["methods"]), [])
        params = buildproof.load(self.project)[self.rel]["parameters"]
        self.assertEqual(params["original_sha256"], self.original)
        self.assertEqual(params["wording_equivalence"], review["wording_equivalence"])
        self.assertNotIn("original_text", params)
        self.assertFalse((self.project / ".wf/revisions").exists())

    def test_equivalent_wording_without_actual_assessment_stays_pending(self):
        review = self.review(); review.pop("wording_equivalence")
        with self.assertRaisesRegex(ValueError, "protected content.*negation"): self.accept(review)
        self.assertTrue(sw.problems(self.project, ["methods"]))

    def test_hashes_bind_both_real_versions_and_stale_review_cannot_pass(self):
        for key in ("baseline_sha256", "current_sha256"):
            with self.subTest(key=key):
                review = self.review(); review["wording_equivalence"][key] = "F" * 64
                with self.assertRaisesRegex(ValueError, "stale"): self.accept(review)
        review = self.review(); self.put(self.rel, PREFIX + AFTER + SUFFIX + "\nFurther wording.\n")
        with self.assertRaisesRegex(ValueError, "stale"): self.accept(review)

    def test_resume_preserves_original_paragraph_and_file_fingerprints(self):
        before = deepcopy(buildproof.load(self.project)[self.rel]["parameters"])
        self.assertTrue(sw.begin(self.project, "methods", [self.source_rel])["preserved_baseline"])
        self.assertEqual(before, buildproof.load(self.project)[self.rel]["parameters"])
        self.accept()

    def test_fabricated_or_unbound_before_and_after_passages_cannot_pass(self):
        for key in ("before", "after"):
            with self.subTest(key=key):
                review = self.review(); review["wording_equivalence"]["passages"][0][key] = "A passage absent from this version."
                with self.assertRaisesRegex(ValueError, "do not match"): self.accept(review)

    def test_omitted_changed_block_cannot_be_hidden_by_the_selected_quote(self):
        self.put(self.rel, PREFIX.replace("# Methods", "# Study methods") + AFTER + SUFFIX)
        with self.assertRaisesRegex(ValueError, "every changed paragraph"): self.accept()

    def test_all_changed_blocks_can_be_reviewed_without_whole_paper_rewriting(self):
        old_intro = "We conducted a retrospective observational cohort study."
        new_intro = "We undertook a retrospective observational cohort study."
        self.put(self.rel, PREFIX.replace(old_intro, new_intro) + AFTER + SUFFIX)
        review = self.review()
        # Adjacent edited paragraphs form one block, so supply both exact paragraphs together.
        passage = review["wording_equivalence"]["passages"][0]
        passage.update(before=old_intro + "\n\n" + BEFORE, after=new_intro + "\n\n" + AFTER)
        self.accept(review)

    def test_bare_negation_reversal_cannot_use_the_assessment_override(self):
        reversal = "Participants had missing age data."
        self.put(self.rel, PREFIX + reversal + SUFFIX)
        with self.assertRaisesRegex(ValueError, "bare negation reversal"):
            self.accept(self.review(after=reversal))

    def test_declared_changed_meaning_requires_scientific_revision(self):
        review = self.review(); review["wording_equivalence"]["verdict"] = "CHANGED_SCIENCE"
        with self.assertRaisesRegex(ValueError, "scientific correction"): self.accept(review)

    def test_source_passage_must_exist_in_declared_current_factual_source(self):
        for key, value in (("path", "01_protocol/other.md"), ("quote", "The source never says this."),
                           ("interpretation", "PASS")):
            with self.subTest(key=key):
                review = self.review(); review["wording_equivalence"]["passages"][0]["source_readback"][key] = value
                with self.assertRaises(ValueError): self.accept(review)
        self.source.write_text(SOURCE + " Eligibility changed.", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "factual reading source changed"): self.accept()

    def test_boolean_or_generic_judgment_cannot_pass(self):
        for key in ("medical_meaning", "direction_negation_uncertainty"):
            for value in ("PASS", True):
                review = self.review(); review["wording_equivalence"]["passages"][0][key] = value
                with self.assertRaisesRegex(ValueError, "same medical proposition"): self.accept(review)

    def test_numeric_pvalue_citation_design_and_display_changes_remain_hard_blocks(self):
        current = PREFIX + AFTER + SUFFIX
        for old, new in (("120", "121"), ("P =", "P <"), ("@cohort", "@other"),
                         ("retrospective", "prospective"), ("Table 2", "Table 3")):
            with self.subTest(old=old):
                self.put(self.rel, current.replace(old, new))
                with self.assertRaisesRegex(ValueError, "protected content"): self.accept()

    def test_direction_changes_remain_hard_blocks(self):
        # A fresh actual baseline is needed, never reset an unfinished edit to hide a change.
        self.put(self.rel, PREFIX + BEFORE + "\n\nHigher age was associated with admission.\n")
        buildproof_path = self.project / buildproof.RECEIPTS; buildproof_path.unlink()
        sw.begin(self.project, "methods", [self.source_rel])
        self.original = _sha256(self.path)
        self.put(self.rel, PREFIX + AFTER + "\n\nLower age was associated with admission.\n")
        with self.assertRaisesRegex(ValueError, "protected content.*direction"): self.accept()

    def test_valid_direction_synonym_does_not_require_scientific_revision(self):
        before = "Participants with the exposure had higher admission risk."
        after = "Participants with the exposure had greater admission risk."
        source_rel = "03_analysis/results/clinical_summary.md"
        self.put(source_rel, before)
        result_path = self.put("07_manuscript/results.md", "# Results\n\n" + before + "\n")
        sw.begin(self.project, "results", [source_rel])
        result_path.write_text("# Results\n\n" + after + "\n", encoding="utf-8")
        review = {"quote": after,
                  "clinical_reading": "The same exposed participants had an increased risk of admission; greater replaces higher without changing the comparison.",
                  "fact_readback": "I compared both statements with the declared analysis summary; the population, admission endpoint and direction remain the same."}
        sw.accept(self.project, "results", review)
        self.assertEqual(sw.problems(self.project, ["results"]), [])
        self.assertFalse((self.project / ".wf/revisions").exists())

    def test_direction_synonym_with_negation_rephrasing_still_needs_bound_assessment(self):
        before = BEFORE + " Participants with the exposure had higher admission risk."
        after = AFTER + " Participants with the exposure had greater admission risk."
        source_rel = "03_analysis/results/clinical_summary.md"
        source = SOURCE + " Participants with the exposure had higher admission risk."
        self.put(source_rel, source)
        result_path = self.put("07_manuscript/results.md", "# Results\n\n" + before + "\n")
        sw.begin(self.project, "results", [source_rel]); original = _sha256(result_path)
        result_path.write_text("# Results\n\n" + after + "\n", encoding="utf-8")
        review = self.review(before, after)
        assessment = review["wording_equivalence"]
        assessment.update(baseline_sha256=original, current_sha256=_sha256(result_path))
        assessment["passages"][0].update(
            medical_meaning="Both passages report complete age observations and higher admission risk in exposed participants.",
            direction_negation_uncertainty="No missing age data means complete age data; higher and greater refer to the same increased admission risk without changing the population or uncertainty.",
            source_readback={"path": source_rel, "quote": source,
                             "interpretation": "The current analysis summary supports both age completeness and the unchanged direction of the admission comparison."})
        without_assessment = {key: value for key, value in review.items() if key != "wording_equivalence"}
        with self.assertRaisesRegex(ValueError, "protected content.*negation"):
            sw.accept(self.project, "results", without_assessment)
        sw.accept(self.project, "results", review)
        self.assertEqual(sw.problems(self.project, ["results"]), [])

    def test_legacy_baseline_is_not_silently_reconstructed_to_allow_an_override(self):
        rows = buildproof.load(self.project); params = rows[self.rel]["parameters"]
        params["schema"] = 1; params.pop("paragraph_sha256"); params["facts_before"].pop("direction")
        atomic_json(self.project / buildproof.RECEIPTS, rows)
        self.assertFalse(sw.comparison(self.project, "methods")["local_equivalence_available"])
        with self.assertRaisesRegex(ValueError, "Historic baselines cannot be reconstructed"): self.accept()
        self.put(self.rel, PREFIX + BEFORE + SUFFIX)
        ordinary = self.review(after=BEFORE); ordinary.pop("wording_equivalence")
        self.accept(ordinary)


if __name__ == "__main__": unittest.main(verbosity=2)
