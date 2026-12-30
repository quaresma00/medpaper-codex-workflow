"""Synthetic reading scopes and real CLI lint. No project records or web access."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from text import polish
from wfcore import abbrtext, registry
from wfcore.checks import Ctx
from wfcore.checks.polish import style_consistent
from wfcore.readiness import atomic_json
from wfcore.state import State

ROOT=Path(__file__).resolve().parents[1]
FULL="08_submission/integration/full_manuscript.md"
DEFINED="Quantitative response testing (QRT) informed care. QRT clinics performed QRT."


class Terms(unittest.TestCase):
    def test_statistical_terms_and_mixed_case_are_not_generic_exemptions(self):
        text="The 95% CI for HbA1c used the fibrosis-4 index (FIB-4)."
        outcome=abbrtext.scan(text)
        self.assertEqual(outcome.undefined,{"CI","HbA1c"})
        self.assertEqual(outcome.definitions,{"FIB-4":[(text.index("FIB-4"),"fibrosis-4 index")]})
        self.assertNotIn("FIB",outcome.uses)
        self.assertEqual(abbrtext.scan("The fibrosis‑4 index (FIB‑4). FIB-4.").undefined,set())

    def test_definition_forms_and_scientific_word_shapes(self):
        cases={
            "The 95% confidence intervals (CIs) were narrow. CI values differed.":"CI",
            "The 95% confidence interval (95% CI) was wide.":"CI",
            "Odds ratios (ORs; 95% confidence intervals) were estimated.":"OR",
            "The CI (confidence interval) was wide.":"CI",
            "We measured glycated hemoglobin (HbA1c).":"HbA1c",
            "We measured haemoglobin A1c (HbA1c).":"HbA1c",
            "Interleukin-6 (IL-6) concentrations.":"IL-6",
            "Patients with type 2 diabetes (T2D) participated.":"T2D",
            "Estimated glomerular filtration rate (eGFR).":"eGFR",
            "Body mass index (BMI).":"BMI",
            "Body mass index (BMI, kg/m2).":"BMI",
        }
        for text,term in cases.items():
            with self.subTest(text=text):
                result=abbrtext.scan(text)
                self.assertEqual(set(result.uses),{term})
                self.assertEqual(result.undefined,set())
                self.assertEqual(result.uncertain,set())

    def test_labeled_list_and_unlabeled_sentences_cover_the_same_terms(self):
        terms={f"Q{i}" for i in range(1,10)}
        cases=["Abbreviations: "+"; ".join(f"Q{i}, quality metric {i}" for i in range(1,10)),
               "\n".join(f"Q{i}, quality metric {i}" for i in range(1,10)),
               " ".join(f"Q{i} denotes quality metric {i}." for i in range(1,10)),
               "\n".join(f"| Q{i} | quality metric {i} |" for i in range(1,10))]
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(set(abbrtext.scan(text).definitions),terms)
                self.assertFalse(abbrtext.scan(text).undefined)
        text="Abbreviations: CI = confidence interval, HR = hazard ratio, eGFR = estimated glomerular filtration rate."
        self.assertEqual(set(abbrtext.scan(text).definitions),{"CI","HR","eGFR"})

    def test_conflicting_definitions_are_not_overwritten(self):
        first="Q1, quality metric 1"
        text=first+"; Q1, a different comparison."
        self.assertEqual(abbrtext.scan(text).conflicts,{"Q1"})
        self.assertEqual(abbrtext.scan(text,glossary=True).conflicts,{"Q1"})
        self.assertFalse(abbrtext.scan(first+"; "+first).conflicts)
        self.assertTrue(abbrtext.equivalent("confidence interval","Confidence intervals"))
        self.assertFalse(abbrtext.equivalent("confidence interval","credible interval"))

    def test_numbers_references_and_contributors_do_not_generate_definitions(self):
        text="AB and CD independently reviewed Figure S1. J.A. used 8 mmHg [@RX]. OR (95% CI, 0.7–1.9)."
        result=abbrtext.scan(text)
        self.assertEqual(result.undefined,{"OR","CI"})
        self.assertFalse(result.definitions)
        self.assertEqual(abbrtext.scan("QRT, age at baseline.").uncertain,{"QRT"})
        self.assertEqual(abbrtext.scan("QRT (95% CI, 1.2 to 3.1)").undefined,{"CI","QRT"})
        for sentence in ("Two reviewers (AB and CD) independently examined reports.",
                         "Jane M. Smith (JMS) and Hui Wang (HW) independently reviewed reports."):
            self.assertEqual(abbrtext.scan(sentence).uses,{})

    def test_precise_targets_override_defaults(self):
        self.assertFalse(abbrtext.scan("Blood pressure in mmHg.").uses)
        self.assertEqual(abbrtext.scan("Measured in mmHg.",known=["mmHg"]).undefined,{"mmHg"})
        self.assertEqual(abbrtext.scan("CI and eGFR",exempt=["CI"]).undefined,{"eGFR"})
        self.assertEqual(abbrtext.scan("Tests of cTnT.", known=["cTnT"]).undefined,{"cTnT"})


class Scopes(unittest.TestCase):
    def test_independent_abstract_and_body_before_and_after_assembly(self):
        separate=[("07_manuscript/abstract.md",DEFINED),("07_manuscript/methods.md",DEFINED)]
        main="# Clinical population study\n# Abstract\n## Results\n"+DEFINED+"\n# Methods\n"+DEFINED
        self.assertEqual(polish.lint_abbreviations(separate),[])
        self.assertEqual(polish.lint_abbreviations([(FULL,main)]),[])
        self.assertEqual(polish.lint_abbreviations(separate+[(FULL,main)]),[])

    def test_standalone_abstract_and_focused_lint(self):
        text="# Abstract\nThe 95% CI for HbA1c used the fibrosis-4 index (FIB-4)."
        for rel in ("abstract.md","07_manuscript/abstract.md","08_submission/integration/abstract.md"):
            out=polish.lint_abbreviations([(rel,text)])
            self.assertEqual([(r["scope"],r["line"],r["term"]) for r in out],
                             [("abstract",2,"CI"),("abstract",2,"HbA1c")])

    def test_title_byline_keywords_references_and_declarations_use_their_own_scopes(self):
        doc=("# Clinical prediction with QRT\nAB Zhang, CD Jones\n# Abstract\n"
             "Reported outcome.\nKeywords: CT, BMI\n# Methods\nWe assessed HR.\n"
             "# Author contributions\nAB, CD and EF.\n# References\nAuthors. J XXX. PMID 987654.")
        rows=polish.lint_abbreviations([(FULL,doc)])
        self.assertEqual([(r["scope"],r["term"]) for r in rows],[("title","QRT"),("body","HR")])

    def test_same_legend_read_once_other_legend_and_supplement_still_need_a_definition(self):
        legend="# Figure legends\n## Figure 1.\n"+DEFINED+"\n## Figure 2.\nQRT clinics."
        docs=[("08_submission/integration/figure_legends.md",legend),
              (FULL,"# Main paper\n# Introduction\n"+DEFINED+"\n# References\n\n"+legend),
              ("08_submission/integration/supplementary_methods.md","# Methods\nQRT clinics.")]
        rows=polish.lint_abbreviations(docs)
        self.assertEqual([r["scope"] for r in rows],["figures:Figure 2","supplements:supplementary_methods.md"])
        self.assertTrue(all(r["kind"]=="abbrev_undefined" for r in rows))

    def test_body_aggregates_chapters_but_cannot_borrow_late_definition(self):
        doc="# Introduction\nA QRT measure.\n# Methods\n"+DEFINED+"\n# Discussion\nQRT remained uncertain."
        rows=polish.lint_abbreviations([(FULL,doc)])
        self.assertEqual([(r["kind"],r["line"]) for r in rows],[("abbrev_used_before_defined",2)])

    def test_aliases_and_explicit_first_use_survive_generic_style_exception(self):
        target={"journal":"Synthetic","main_text_headings":{"Abstract":"Summary","Methods":"Design"},
                "abbreviation_policy":{"abstract":{"mode":"avoid"},"body":{"mode":"first_use"}}}
        doc="# Summary\nA 95% CI.\n# Design\nA 95% CI."
        rows=polish.lint_abbreviations([(FULL,doc)],target)
        self.assertEqual([(r["scope"],r["severity"]) for r in rows],
                         [("abstract","advisory"),("body","blocking")])
        allowed={polish.style_exception_key(rows[1]):"A previous editor gave a broad exemption that is no longer valid."}
        self.assertEqual(polish.apply_style_exceptions(rows,allowed)[1]["severity"],"blocking")
        next_journal=polish.lint_abbreviations([(FULL,doc)],dict(target,journal="Other"))
        self.assertNotEqual(polish.style_exception_key(rows[1]),polish.style_exception_key(next_journal[1]))

    def test_solely_local_rule_allows_footnote_after_first_use(self):
        docs=[("table_captions.md","# Table captions\n## Table 1.\nQRT was measured.\n"
               "Abbreviations: QRT, quantitative response testing.\n## Table 2.\nQRT was measured.")]
        rows=polish.lint_abbreviations(docs,{"abbreviation_policy":{"tables":{"mode":"local_required"}}})
        self.assertEqual([(r["scope"],r["term"],r["severity"]) for r in rows],
                         [("tables:Table 2","QRT","blocking")])

    def test_later_ambiguity_cannot_weaken_a_clear_first_use_rule(self):
        target={"abbreviation_policy":{"body":{"mode":"first_use"}}}
        docs=[("methods.md","QRT scores were recorded.\nQRT (local reference) was also available.")]
        rows=polish.lint_abbreviations(docs,target)
        self.assertEqual([(r["kind"],r["line"],r["severity"]) for r in rows],
                         [("abbrev_undefined",1,"blocking"),("abbrev_ambiguous",2,"advisory")])

    def test_conflict_location_is_the_first_actual_mismatch(self):
        docs=[("methods.md","QRT denotes quantitative response testing.\n"
               "QRT denotes quantitative response testing.\nQRT denotes quality review team.")]
        rows=polish.lint_abbreviations(docs)
        self.assertEqual([(r["kind"],r["line"],r["severity"]) for r in rows],
                         [("abbrev_conflict",3,"blocking")])

    def test_supplementary_figure_is_separate_despite_same_number(self):
        docs=[("figure_legends.md","## Figure 1.\n"+DEFINED),
              ("supplementary_figure_legends.md","## Figure 1.\nQRT clinics.")]
        rows=polish.lint_abbreviations(docs)
        self.assertEqual([(r["scope"],r["line"],r["term"]) for r in rows],
                         [("figures:Figure S1",2,"QRT")])

    def test_cli_report_cannot_be_reused_when_journal_or_first_use_rule_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=Path(tmp)
            state=State(project).create("medpaper","1.40.0","S22_polish")
            pipe=registry.load()
            ctx=Ctx(pipe,state,project,pipe.stage("S22_polish"),{})
            path=project/FULL
            path.parent.mkdir(parents=True)
            path.write_text("# Methods\nThe CI was wide.",encoding="utf-8")
            target=project/"08_submission/target_journal.json"
            atomic_json(target,{"journal":"Synthetic"})
            command=[sys.executable,str(ROOT/"tools/text/polish.py"),"lint","--json"]
            def run(*extra):
                return subprocess.run([*command,*extra],capture_output=True,text=True,timeout=30,
                    env={**os.environ,"MEDPAPER_PROJECT":str(project),"PYTHONIOENCODING":"utf-8"})
            result=run()
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertTrue(style_consistent(ctx).ok)
            atomic_json(target,{"journal":"Other","abbreviation_policy":{"body":{"mode":"first_use"}}})
            self.assertIn("rules",style_consistent(ctx).detail)
            focused=run("--file",FULL)
            self.assertEqual(focused.returncode,2,focused.stdout+focused.stderr)
            self.assertEqual(json.loads(focused.stdout)["style"][0]["term"],"CI")
            self.assertIn("rules",style_consistent(ctx).detail)


if __name__=="__main__":
    unittest.main()
