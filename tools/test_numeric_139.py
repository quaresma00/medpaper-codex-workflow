"""Synthetic, local regression cases for per-number claim attribution."""
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook
from wfcore import claims, maturity
from wfcore.attribution import resolve
from wfcore.checks.numbers import _offenders
from wfcore.readiness import atomic_json
from wfcore.state import State


class Attribution(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        self.state = State(self.p).create("medpaper", "1.39.0", "S09_results")
        self.rel = "07_manuscript/results.md"
        self.source = "03_analysis/results/findings.json"
        self.bindings = self.p/"07_manuscript/claim_bindings.json"
        self.context = dict(outcome="admissions", population="adults", comparison="trial arms",
                            model="Crude", timepoint="baseline", unit="cases", denominator="eligible")
        self.setup_facts("population", "North", "South")

    def setup_facts(self, field, one, two, first=None, second=None):
        self.data = {key: dict(context={**self.context, field: label}, values=values)
                     for key, label, values in [("one", one, first or dict(n=3142)),
                                               ("two", two, second or dict(n=2271))]}
        self.story = {"numeric_facts": {
            k: dict(source=self.source, pointer="/reported/"+k, context=f["context"]) for k,f in self.data.items()},
            "result_sources": [self.source],
            "reporting_questions": [dict(id="counts", priority="primary", question="Admissions by group?",
                                         outcomes=["primary:0"], findings={k: list(f["values"]) for k,f in self.data.items()})]}
        atomic_json(self.p/maturity.STORY, self.story)
        atomic_json(self.p/self.source, {"reported": self.data})
        self.facts = claims.facts(self.p)

    def row(self, text, ids=("one", "two")):
        evidence = {}
        for key in ids:
            fact = self.facts[key]
            evidence[key] = dict(fact_fingerprint=fact["fingerprint"], claim_fingerprint=claims.fingerprint(text),
                                 observations={dim:fact["context"][dim] for dim in claims.PROSE_CONTEXT_KEYS})
        return dict(path=self.rel, fact_ids=list(ids), text=text, context_evidence=evidence)

    def validate(self, row, body=None):
        atomic_json(self.bindings, dict(schema_version=1, claims=[row]))
        return claims.validate_prose(self.p, self.rel, body or row["text"])

    def test_correct_reorder_swap_stale_invention_and_unrelated_fact(self):
        prefix = "Crude baseline admissions in trial arms were "
        right = prefix+"3,142 in North and 2,271 in South."
        wrong = prefix+"2,271 in North and 3,142 in South."
        self.assertEqual(self.validate(self.row(right)), [])
        self.assertEqual(self.validate(self.row(prefix+"2,271 in South and 3,142 in North.")), [])
        self.assertTrue(self.validate(self.row(right), wrong))
        self.assertIn("fingerprint", str(self.validate({**self.row(right), "text":wrong})))
        for ids in (["one", "two"], ["two", "one"]):
            failure = str(self.validate(self.row(wrong, ids)))
            self.assertIn("one", failure)
            self.assertIn("two", failure)
        self.assertTrue(self.validate(self.row(right.replace("2,271", "2,273"))))
        self.assertTrue(self.validate(self.row(prefix+"3,142 in North and South.")))
        # A fresh binding cannot certify a readily detectable swap either.
        row = self.row(wrong)
        row["value_bindings"] = [dict(occurrence=1, fact_id="two", field="n", quote="2,271 in North")]
        self.assertIn("contradicts", str(self.validate(row)))

    def test_respectively_and_precise_dimensions(self):
        for field, left, right in [("comparison","treatment","control"), ("timepoint","day 30","day 90"),
                                   ("model","adjusted","unadjusted"), ("outcome","sensitivity","specificity"),
                                   ("denominator","all patients","complete cases"), ("unit","mg","g"),
                                   ("population","development","validation")]:
            with self.subTest(field=field):
                self.setup_facts(field,left,right)
                def row(text):
                    return dict(text=text, fact_ids=["two","one"])
                text = f"{left} and {right} were 3,142 and 2,271, respectively."
                self.assertEqual(resolve(row(text), self.facts), [("one","n"),("two","n")])
                with self.assertRaises(ValueError):
                    resolve(row(f"{left} = 2,271 and {right} = 3,142"), self.facts)
                with self.assertRaises(ValueError):
                    resolve(row(f"2,271 and 3,142 for {left} and {right}, respectively."), self.facts)

    def test_previous_sentence_carries_only_local_order(self):
        intro = "The trial arms at baseline enrolled North and South."
        def run(x, y):
            row = self.row(f"Crude admissions were {x} and {y}, respectively.")
            for item in row["context_evidence"].values():
                for dim in ["population","comparison","timepoint"]:
                    item["observations"][dim] = dict(mode="literal", scope="section", quote=intro)
            return self.validate(row, intro+" "+row["text"])
        self.assertEqual(run("3,142","2,271"), [])
        self.assertTrue(run("2,271","3,142"))

    def test_ambiguity_requires_verifiable_occurrence_not_explanation(self):
        text = "Crude admissions at baseline for North and South trial arms were 3,142 and 2,271."
        row = self.row(text)
        row["reason"] = "The numbers are correctly ordered."
        self.assertIn("value_bindings", str(self.validate(row)))
        row["value_bindings"] = [
            dict(occurrence=1, fact_id="one", field="n", quote="were 3,142"),
            dict(occurrence=2, fact_id="two", field="n", quote="and 2,271")]
        self.assertEqual(self.validate(row), [])
        swapped = self.row(text.replace("3,142 and 2,271", "2,271 and 3,142"))
        swapped["value_bindings"] = [
            dict(occurrence=1, fact_id="two", field="n", quote="were 2,271"),
            dict(occurrence=2, fact_id="one", field="n", quote="and 3,142")]
        self.assertIn("reverses", str(self.validate(swapped)))
        row["value_bindings"][1]["quote"] = "were 3,142"
        self.assertTrue(self.validate(row))
        row["value_bindings"][1].update(quote="and 2,271", occurrence=1)
        self.assertTrue(self.validate(row))

    def test_repeated_values_are_distinct_and_rounded_fields_cannot_be_reused(self):
        self.setup_facts("population","North","South",dict(n=23),dict(n=23))
        text = "Crude baseline admissions in trial arms were 23 in North and 23 in South."
        self.assertEqual(self.validate(self.row(text)), [])
        self.assertTrue(self.validate(self.row(text.replace("and 23 in", "and in"))))
        self.setup_facts("population","North","South",dict(estimate=1.01, ci_low=.95, ci_high=1.05))
        row = self.row("Crude baseline admissions in North trial arms were 1 (95% CI 1 to 1).", ["one"])
        self.assertEqual(self.validate(row), [])
        self.assertEqual(resolve(row,self.facts),[("one","estimate"),("one","ci_low"),("one","ci_high")])

    def test_estimate_interval_and_threshold_have_distinct_roles(self):
        values = dict(estimate=1.42, ci_low=1.12, ci_high=1.74, p=.00032)
        self.setup_facts("population","North","South",values)
        prefix = "Crude baseline admissions in North trial arms were "
        for expr,ok in [("1.42 (95% CI 1.12–1.74), P<0.001",True),
                        ("1.42 (1.12 to 1.74), P<0.001",True),
                        ("1.12 (95% CI 1.42–1.74), P<0.001",False),
                        ("1.42 (95% CI 1.74–1.12), P<0.001",False),
                        ("1.12 (1.42 to 1.74), P<0.001",False)]:
            text = prefix+expr
            self.assertEqual(not self.validate(self.row(text, ["one"])), ok, text)
            self.assertEqual(not maturity._missing_fields(values,values,[text]),ok,text)

    def test_actual_percentage_denominator_and_weighted_count(self):
        self.context["percentage_basis"] = "Complete responses among eligible adults in the trial."
        values = dict(events=12, available=60, total=80, percentage=20, ci_low=11.1, ci_high=32.3)
        self.setup_facts("population", "North", "South", values)
        prefix = "Crude baseline admissions in North trial arms were "
        def ratio(expr, numerator="events", denominator="available", reported="20"):
            row = self.row(prefix + expr, ["one"])
            row["proportions"] = [dict(fact_id="one", numerator_key=numerator,
                                       denominator_key=denominator, reported=reported)]
            return self.validate(row)
        self.assertFalse(ratio("12 of 60 (20%; 95% CI, 11.1% to 32.3%)."))
        self.assertFalse(ratio("12 (20%)."))
        self.assertFalse(ratio("20% (11.1% to 32.3%)."))
        self.assertTrue(ratio("60 (20%)."))
        self.assertTrue(ratio("12 of 80 (20%)."))
        self.assertTrue(ratio("12/60 (20%).", denominator="total"))
        self.assertTrue(ratio("20% (95% CI, 32.3% to 11.1%)."))
        self.setup_facts("population", "North", "South", dict(unweighted_n=9, weighted_n=16,
                                                            weighted_total=80, weighted_percentage=20))
        self.assertFalse(ratio("9 (20%).", "weighted_n", "weighted_total"))
        self.assertTrue(ratio("16 (20%).", "weighted_n", "weighted_total"))
        self.assertTrue(ratio("9/80 (20%).", "weighted_n", "weighted_total"))

    def test_literal_wrong_unit_or_denominator_in_single_fact(self):
        prefix = "Crude baseline admissions in adults in trial arms were "
        for field, first, second, cue in (("unit", "mg", "g", " "),
                                          ("denominator", "all patients", "complete cases", " among ")):
            self.setup_facts(field, first, second)
            self.assertFalse(self.validate(self.row(prefix + "3,142" + cue + first, ["one"])))
            self.assertIn(field, str(self.validate(self.row(prefix + "3,142" + cue + second, ["one"]))))

    def test_same_shown_percentages_require_two_distinct_bases(self):
        self.context["percentage_basis"] = "Complete responses among eligible adults in the trial."
        self.setup_facts("population", "North", "South", dict(events=12, n=60, pct=20),
                         dict(events=21, n=105, pct=20))
        row = self.row("Crude baseline admissions in trial arms were 20% in North and 20% in South.")
        row["proportions"] = [dict(fact_id=key, numerator_key="events", denominator_key="n",
                                   reported="20") for key in ("one","two")]
        self.assertFalse(self.validate(row))
        row["proportions"][1]["fact_id"] = "one"
        self.assertTrue(self.validate(row))

    def test_clinical_quartiles_and_noninterval_comparative_terms(self):
        self.setup_facts("population", "North", "South", dict(median=7, q1=5, q3=10))
        prefix = "Crude baseline admissions in North trial arms "
        self.assertFalse(self.validate(self.row(prefix+"were 7 (5–10).", ["one"])))
        self.assertTrue(self.validate(self.row(prefix+"were 7 (10–5).", ["one"])))
        self.assertFalse(self.validate(self.row(prefix+"were lower at 7.", ["one"])))
        self.assertFalse(maturity._missing_fields(dict(median=7, old_lower=5, old_upper=10),
                         ["median", "old_lower", "old_upper"], ["7 (5–10)"], legacy=True))

    def test_maturity_rechecks_actual_attribution_and_assembly(self):
        atomic_json(self.p/maturity.IDEA, dict(outcomes={"primary":["Admissions"]}))
        atomic_json(self.p/"01_protocol/artifact_plan.json", {})
        for a, b, ok in [(3142, 2271, True), (2271,3142, False)]:
            text = f"Crude baseline admissions in trial arms were {a} in North and {b} in South."
            row = self.row(text)
            self.validate(row)
            (self.p/self.rel).write_text(text, encoding="utf-8")
            self.assertEqual(not maturity.reporting_problems(self.p, early=True),ok)
            full = "# Results\n\n"+text
            (self.p/"07_manuscript/full_manuscript.md").write_text(full,encoding="utf-8")
            atomic_json(self.bindings, claims.assembled_bindings(self.p,full))
            self.assertEqual(not maturity.reporting_problems(self.p),ok)

    def test_merged_table_header_and_interval_columns(self):
        self.setup_facts("population", "North", "South",
                         dict(estimate=1.42, ci_low=1.12), dict(estimate=1.70, ci_low=1.33))
        path = "04_tables/main/trial.xlsx"
        (self.p/path).parent.mkdir(parents=True)
        book = Workbook()
        s = book.active
        s.merge_cells("B2:C2")
        s.merge_cells("D2:E2")
        s["B2"],s["D2"] = "North","South"
        s["B3"],s["D3"] = "Estimate","Estimate"
        s["C3"],s["E3"] = "Lower CI","Lower CI"
        s["A4"] = "Admissions"
        rows = []
        for addr, key, val in [("B4","one",1.42),("C4","one",1.12),("D4","two",1.70),("E4","two",1.33)]:
            s[addr] = val
            rows.append(dict(path=path, sheet=s.title, cell=addr, label_cells=["A4"],
                             fact_ids=[key], text=str(val)))
        def check():
            book.save(self.p/path)
            atomic_json(self.bindings,dict(schema_version=1,claims=rows))
            return claims.validate_tables(self.p,[self.p/path])
        self.assertEqual(check(), [])
        s["B2"],s["D2"] = "South","North"
        self.assertIn("population", str(check()))
        s["B2"],s["D2"] = "North","South"
        s["B3"],s["C3"] = "Lower CI","Estimate"
        self.assertTrue(check())

    def test_old_pin_unchanged_and_explicit_opt_in(self):
        self.state.data["engine_pin"] = "1.38.0"
        self.state.save()
        row = self.row("Crude baseline admissions in trial arms were 2,271 in North and 3,142 in South.")
        self.assertEqual(self.validate(row), [])
        row["value_bindings"] = []
        self.assertTrue(self.validate(row))
        self.assertEqual(self.state.load().data["engine_pin"], "1.38.0")


class Scrub(unittest.TestCase):
    def test_conventions_keep_real_measurements(self):
        for text, tokens in [
            ("95% CI, 95% CIs, 95% confidence interval, 95% confidence intervals", []),
            ("95% CIs 1.2 to 2.7", ["1.2","2.7"]),
            ("95% credible intervals, 95% CrIs and 95% prediction intervals", []),
            ("Type 2 diabetes in 12 people, stage 2, 2 mg", ["12","2","2"]),
            ("grade-2, stage-3 and phase-4", ["2","3","4"]),
            ("Type 1 diabetes, T2D", []),
            ("N=1,999–2,010", ["1999","2010"]), ("n = 1999–2010", ["1999","2010"]),
            ("1999–2010 patients", ["1999","2010"]), ("1999–2010 mg", ["1999","2010"]),
            ("95% CI, 1999–2010", ["1999","2010"]), ("during 1999–2010", [])]:
            self.assertEqual([tok for _,tok in _offenders(text,set(),set(),set())],tokens,text)


if __name__ == "__main__":
    unittest.main()
