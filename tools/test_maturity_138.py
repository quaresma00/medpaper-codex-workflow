"""Regression tests for question-led reporting, independent of article length."""
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook
from wfcore import maturity as m
from wfcore.readiness import atomic_json
from wfcore.state import State
from manuscript.maturity import assess


class Reporting(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.p = Path(work.name)
        State(self.p).create("medpaper", "1.38.0", "S17_assemble")
        self.src = "03_analysis/results/estimates.json"
        self.full = "07_manuscript/full_manuscript.md"
        self.folder = self.p/m.SCIENCE
        self.folder.mkdir()
        self.est = "Symptoms changed by 2.4 points (95% CI 1.1 to 3.7)."
        self.null = "No improvement in function was seen (0.01 points, 95% CI −0.33 to 0.35)."
        self.story = {"numeric_facts": {}, "result_sources": [self.src], "reporting_questions": []}
        self.payload = {"reported": {}}
        self.plan = {}
        self.bind = {"claims": []}
        for ident, role, values, text in (
                ("symptoms", "primary", [2.4, 1.1, 3.7], self.est),
                ("function", "secondary", [.01, -.33, .35], self.null)):
            context = dict(outcome=ident, population="adults", comparison="trial groups", model="unadjusted",
                           timepoint="day 30", unit="points", denominator="participants")
            fields = ["estimate", "ci_low", "ci_high"]
            self.payload["reported"][ident] = dict(context=context, values=dict(zip(fields, values)))
            self.story["numeric_facts"][ident] = dict(source=self.src, pointer="/reported/"+ident, context=context)
            self.story["reporting_questions"].append(dict(id=ident, priority=role, question="Change in "+ident+"?",
                                                          outcomes=[role+":0"], findings={ident:fields}))
            self.bind["claims"].append(dict(path=self.full, text=text, fact_ids=[ident]))
        self.main, self.second = self.story["reporting_questions"]
        atomic_json(self.p/m.IDEA, {"outcomes":{"primary":[{"name":"symptoms"}], "secondary":[{"name":"function"}]}})
        self.write(self.est+" "+self.null)

    def write(self, results):
        atomic_json(self.p/m.STORY, self.story)
        atomic_json(self.p/self.src, self.payload)
        atomic_json(self.p/"01_protocol/artifact_plan.json", self.plan)
        atomic_json(self.folder/"claim_bindings.json", self.bind)
        (self.p/self.full).write_text("# Abstract\n## Results\n"+self.null+
            "\n# Introduction\nPrior trials assessed the symptoms [@trial].\n# Results\n"+results+
            "\n# Discussion\nThe primary endpoint matters.\n",encoding="utf-8")

    def test_short_complete_long_omits_null(self):
        self.assertEqual(m.reporting_problems(self.p), [])
        self.write(self.est + (" More background [@trial]."*2200))
        self.assertIn("function", str(m.reporting_problems(self.p)))
        self.assertNotIn("symptoms", str(m.reporting_problems(self.p)))

    def test_plan_prevents_silent_outcome_and_precision_removal(self):
        self.story["reporting_questions"].pop()
        self.main["findings"]["symptoms"] = ["estimate"]
        self.write(self.est)
        result = str(m.reporting_problems(self.p, plan_only=True))
        self.assertIn("secondary:0", result)
        self.assertIn("ci_low", result)
        self.assertIn("ancillary", result)

    def test_precision_can_be_in_main_table(self):
        self.plan["main_tables"] = [{"id":"Table 1","file":"04_tables/main.xlsx"}]
        book = Workbook()
        book.active["C3"] = "2.4 (1.1 to 3.7)"
        path = self.p/"04_tables/main.xlsx"
        path.parent.mkdir()
        book.save(path)
        self.write(self.null)
        self.assertIn("ci_low", str(m.reporting_problems(self.p)))
        self.bind["claims"].append(dict(path="04_tables/main.xlsx", sheet="Sheet", cell="C3",
                                        fact_ids=["symptoms"], text=book.active["C3"].value))
        self.write(self.null)
        self.assertEqual(m.reporting_problems(self.p), [])
        book.active["C3"] = "2.4"
        book.save(path)
        self.assertIn("ci_high", str(m.reporting_problems(self.p)))
        self.assertTrue(m._missing_fields({"a":.12}, ["a"], ["0"]))
        vals = {"estimate":1.01, "ci_low":.91, "ci_high":1.11}
        self.assertEqual(len(m._missing_fields(vals, vals, ["The ratio was 1."])), 2)
        self.assertFalse(m._missing_fields({"p":.00001}, ["p"], ["P < 0.001"]))
        self.assertTrue(m._missing_fields({"p":.1}, ["p"], ["P < 0.001"]))

    def test_narrative_exception_and_precision_in_supplement(self):
        self.story["numeric_facts"].pop("function")
        self.payload["reported"].pop("function")
        quote = "Outcome data were unavailable for all groups."
        self.payload["reason"] = quote
        self.second.update(findings={}, evidence=dict(source=self.src, pointer="/reason", quote=quote))
        self.bind["result_passages"] = {"function":quote}
        self.write(self.est+" "+quote)
        self.assertEqual(m.reporting_problems(self.p), [])
        self.write(self.est)
        self.assertIn("function", str(m.reporting_problems(self.p)))
        self.payload["reason"] = "Data were available."
        self.write(self.est+" "+quote)
        self.assertIn("non-estimability", str(m.reporting_problems(self.p)))

    def test_descriptive_cannot_be_relabelled_as_comparative_evidence(self):
        self.main.update(comparison="inferential", contrast_fact="symptoms")
        self.write(self.est+" "+self.null)
        self.assertIn("contrast", str(m.reporting_problems(self.p)))
        self.payload["reported"]["symptoms"]["kind"] = "contrast"
        self.write(self.est+" "+self.null)
        self.assertEqual(m.reporting_problems(self.p), [])
        self.main["comparison"] = "descriptive"
        text = "Symptoms were significantly higher. "+self.est
        self.bind["claims"][0]["text"] = text
        self.write(text+" "+self.null)
        self.assertIn("significance", str(m.reporting_problems(self.p)))

    def test_evidence_for_quantity_signal_and_current_reader_quote(self):
        attention = {"results":["short"],"body_word_total":["short"]}
        report = dict(range_deviations={"results":"The paper is focused and avoids repetition."})
        self.assertTrue(m.deviation_problems(self.p, attention, report))
        decision = dict(reason="The symptoms estimate gives both limits in the primary analysis.",
                        section="results", passage=self.est, evidence="symptoms", also=["body_word_total"])
        report["range_deviations"]["results"] = decision
        self.assertFalse(m.deviation_problems(self.p, attention, report))
        task = dict(compare_after_reading=dict(citekey="trial"))
        bodies = {"Reporting completeness":'Against trial, "'+self.est+'" needs clearer denominators.'}
        m.verify_critique(self.p, bodies, task)
        self.write(self.null)
        self.assertTrue(m.deviation_problems(self.p, attention, report))
        with self.assertRaises(ValueError):
            m.verify_critique(self.p, bodies, task)

    def test_adaptation_preserves_only_current_readings(self):
        from wfcore.claims import copy_for_journal
        import hashlib
        preview = "figure.png"
        original = self.p/preview
        original.write_bytes(b"synthetic evidence identity")
        digest = hashlib.sha256(original.read_bytes()).hexdigest()
        self.plan["main_figures"] = [dict(id="Fig1",file=preview,source_results=[self.src])]
        self.bind["figure_readings"] = [dict(id="Fig1", sha256=digest, reading="Symptoms improved in adults.",
                                             findings=self.main["findings"])]
        self.second["priority"] = "interpretation"
        self.bind["result_passages"] = {"function": self.null}
        self.write(self.null)
        copy_for_journal(self.p)
        folder = self.p/m.JOURNAL
        manuscript = folder/"full_manuscript.md"
        manuscript.write_bytes((self.p/self.full).read_bytes())
        self.plan["main_figures"][0].update(file="upload.png", preview=preview)
        (self.p/"upload.png").write_bytes(b"changed")
        atomic_json(folder/"artifact_plan.json", self.plan)
        self.assertEqual(m.reporting_problems(self.p, journal=True), [])
        with self.assertRaisesRegex(ValueError, "current rendered"):
            m.reporting_problems(self.p, journal=True, final=True)
        manuscript.write_text("# Results\nNothing reported.", encoding="utf-8")
        self.assertIn("function", str(m.reporting_problems(self.p, journal=True)))
        self.assertEqual(m.reporting_problems(self.p), [])

    def test_optional_measurements_require_real_source_limits(self):
        doc = {"comparators":[dict(citekey="trial", fulltext="trial.pdf",
                                   evidence=[dict(locator="Methods p. 3")])]}
        self.assertTrue(m.measurement_problems(self.p, doc, {}))
        self.assertFalse(m.measurement_problems(self.p, doc, {"measurement_limitations":{
            "trial":"Methods p. 3 combines results and methods in a scanned table."}}))
        quote = "Outcomes collected at day 30."
        (self.p/"01_protocol/protocol_final.md").write_text(quote, encoding="utf-8")
        main = self.p/self.full
        main.write_text("# Methods\nPatients reported symptoms after one month.\n"+main.read_text(encoding="utf-8"),encoding="utf-8")
        decision = dict(reason="protocol_final specifies the only assessment time.",
                        section="methods", passage="Patients reported symptoms after one month.",
                        evidence="protocol_final", source_quote=quote)
        report = dict(range_deviations={"methods":decision})
        self.assertFalse(m.deviation_problems(self.p, {"methods":["brief"]}, report))
        decision["source_quote"] = "A different outcome period."
        self.assertTrue(m.deviation_problems(self.p, {"methods":["brief"]}, report))

    def test_early_and_legacy_read_only(self):
        early = "07_manuscript/results.md"
        for row in self.bind["claims"]:
            row["path"] = early
        self.write(self.est+" "+self.null)
        (self.p/early).write_text(self.est+" "+self.null,encoding="utf-8")
        self.assertEqual(assess(self.p, early=True)["status"],"coverage_checked")
        state = State(self.p).load()
        state.data["engine_pin"] = "1.37.0"
        state.save()
        self.assertFalse(m.enabled(self.p))
        before = {p:p.read_bytes() for p in self.p.rglob("*") if p.is_file()}
        self.assertEqual(assess(self.p, plan=True)["status"],"coverage_checked")
        self.assertEqual(before, {p:p.read_bytes() for p in self.p.rglob("*") if p.is_file()})

    def test_incomplete_draft_stops_before_delegating_or_recording_go(self):
        from wfcore import cli
        from types import SimpleNamespace
        from unittest.mock import patch
        import contextlib
        import io
        import subprocess
        import sys
        self.story["reporting_questions"].pop()
        self.write(self.est)
        state = State(self.p).load()
        log = io.StringIO()
        args = SimpleNamespace(name="go_nogo_2", value="GO", why="The group definition and all planned outcomes were evaluated.")
        with patch.object(cli, "_load", return_value=(None, state, None)), contextlib.redirect_stderr(log):
            self.assertEqual(cli.cmd_decide(args), 2)
        self.assertIn("secondary:0", log.getvalue())
        self.assertIsNone(State(self.p).load().decision("go_nogo_2"))
        tool = Path(__file__).with_name("early_review.py")
        result = subprocess.run([sys.executable, str(tool), "start", "--project", str(self.p),
                                 "--executor-id", "test"], capture_output=True, text=True, timeout=25)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("secondary:0", result.stdout)
        self.assertFalse((self.p/".wf/early_review.json").exists())


if __name__ == "__main__":
    unittest.main()
