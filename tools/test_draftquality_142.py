"""Synthetic draft regressions. No real manuscripts, credentials or external queries."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from wfcore import abbrtext, benchmark, draftquality as dq, readerfirst, reviewrounds as rr, scientificfreeze
from wfcore.readiness import atomic_json, verify_reader_review
from wfcore.packagefreeze import _sha256
from wfcore.reviewfindings import MANUSCRIPT_HEADINGS
from wfcore.state import State


class Quality(unittest.TestCase):
    def test_early_go_identifies_its_limits(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from early_review import display
        out = StringIO()
        with redirect_stdout(out):
            display({"verdict":"GO"})
        data = json.loads(out.getvalue())
        self.assertEqual(data["scope"],"scientific_feasibility_only")
        self.assertIn("S19",data["interpretation"])

    def test_statistical_headers_are_uses(self):
        for label in ("(95% CI)", "（90％ CI）", "(99.5% CIs)", "[95 % CI]"):
            result = abbrtext.scan("Proportion with complete retrieval "+label+"\nCI, confidence interval.")
            self.assertIn("CI", result.uses)
            self.assertNotIn("CI", result.conflicts | result.uncertain)
            self.assertEqual([v for _,v in result.definitions["CI"]], ["confidence interval"])
        self.assertFalse(abbrtext.scan("The 95% confidence intervals (95% CIs) were wide.").undefined)
        self.assertIn("CI", abbrtext.scan("Cardiac index (CI) and confidence interval (CI).").conflicts)
        self.assertIn("CI", abbrtext.scan("Proportion with complete retrieval (95% CI)").undefined)

    def test_comparators_cannot_be_replaced_with_short_reports(self):
        match = dict(article_type="original_research", study_id="one", design="parallel",
                     question="patient outcome",scope="primary analysis")
        item = {"citekey":"near","study_match":match}
        self.assertFalse(dq.comparator_issues([item]))
        self.assertTrue(dq.comparator_issues([item, {**item, "citekey":"version"}]))
        before = benchmark.plan_hash({"comparators":[item]})
        match["article_type"] = "short_report"
        self.assertTrue(dq.comparator_issues([item]))
        self.assertNotEqual(before, benchmark.plan_hash({"comparators":[item]}))

    def test_introduction_needs_located_inference_and_source(self):
        evidence = "Previous studies addressed late outcomes [@near]."
        gap = "Early symptom trajectories remain unknown."
        review = {"argument":[dict(quote=evidence,tasks=["prior_evidence","consequence"],
                                   interpretation="Patients need guidance before follow-up."),
                              dict(quote=gap,tasks=["gap","objective"],
                                   interpretation="This cohort contributes early observations.")]}
        text = evidence+" "+gap
        dq.argument("introduction",text,review)
        with self.assertRaises(ValueError):
            dq.argument("introduction",text.replace(gap,"This is concise."),review)
        review["argument"][0]["quote"] = "Previous studies addressed late outcomes"
        with self.assertRaises(ValueError):
            dq.argument("introduction",text,review)

    def test_no_unobserved_relationships(self):
        data = {"source":{"x":{"kind":"margins"}}}
        task = dict(id="outcome", priority="primary",findings={"trial":["estimate"]},
                    reader_task=dict(unit="person", time="day 1", uncertainty="interval",
                                     groups="arms", misreading="risk vs rate"))
        catalog = {"trial":{"source":"source","pointer":"/x"}}
        for relationship, incorrect in (("paired_transition","margins"),("calibration","discrimination")):
            task["reader_task"]["relationship"] = relationship
            data["source"]["x"]["kind"] = incorrect
            self.assertTrue(dq.question_issues(task,catalog,data))
            data["source"]["x"]["kind"] = relationship
            self.assertFalse(dq.question_issues(task,catalog,data))

    def test_primary_cannot_hide_in_baseline_or_supplements(self):
        questions = [dict(id="q",priority="primary",findings={"p":["estimate","ci_low","ci_high"]})]
        role = dict(role="primary_results",applicable=False,display_ids=[])
        table = dict(id="Table 1",display_purpose="context")
        plan = dict(main_tables=[table])
        mapping = {"q":{"display_ids":[]}}
        doc = dict(adaptation=dict(displays=dict(role_mapping=[role],question_map=mapping)))
        self.assertTrue(dq.display_plan(plan, doc, questions))
        mapping["q"]["display_ids"] = role["display_ids"] = ["Table 1"]
        role["applicable"] = True
        self.assertTrue(dq.display_plan(plan,doc,questions))
        table["display_purpose"]="result"
        self.assertEqual(dq.display_plan(plan,doc,questions),[])
        self.assertTrue(dq.display_plan(dict(supp_tables=[table]),doc,questions))

    def test_reporting_cannot_substitute_prose_or_another_figure(self):
        import test_medical_displays_122 as displays
        import test_maturity_138 as reporting
        from wfcore import maturity
        f = reporting.Reporting("runTest")
        d = displays.MedicalDisplaysTests("runTest")
        for fixture in (f,d):
            fixture.setUp()
            self.addCleanup(fixture.doCleanups)
        state = State(f.p).load()
        state.migrate_pin("1.42.0")
        state.save()
        f.main["reader_task"] = dict(unit="participants",groups="study arms",time="day 30",
                                    uncertainty="interval",misreading="change versus level",relationship="change")
        f.plan = d.plan
        for group in f.plan.values():
            for item in group:
                item.update(file="05_figures/"+item["id"]+".txt",source_results=[f.src],
                            display_purpose="result" if item["id"]=="Figure 2" else "context")
        doc = d.benchmark
        doc["benchmark_version"] = 1
        doc["adaptation"]["displays"]["question_map"] = {"symptoms":{"display_ids":["Figure 2"]}}
        fence = chr(96)*3
        (f.p/benchmark.SCIENCE).write_text(fence+"json\n"+json.dumps(doc)+"\n"+fence,encoding="utf-8")
        path=f.p/"05_figures/Figure 2.txt"
        path.parent.mkdir()
        for group in f.plan.values():
            for item in group:
                (f.p/item["file"]).write_text("Synthetic display binding only.")
        f.write(f.est+" "+f.null)
        self.assertIn("together",str(maturity.reporting_problems(f.p)))
        shown = ["estimate", "ci_low"]
        f.bind["figure_readings"] = [{"id":"Figure 2","sha256":_sha256(path),
           "reading":"The primary outcome and interval at follow-up.","findings":{"symptoms":shown}}]
        f.write(f.est+" "+f.null)
        self.assertIn("together",str(maturity.reporting_problems(f.p)))
        shown.append("ci_high")
        f.write(f.est+" "+f.null)
        self.assertEqual(maturity.reporting_problems(f.p),[])
        path.write_text("Changed display")
        with self.assertRaisesRegex(ValueError,"current rendered figure"):
            maturity.reporting_problems(f.p)

    def test_critical_readback_cannot_be_self_excused(self):
        task = {"displays":{},"questions_after_reading":{"q":["Table 2"]}}
        row = dict(display_id="Table 2",comparison="The main comparison cannot be reconstructed.",
                   time="day 1", unit="participants",uncertainty="unclear",decision="revise",finding_id="a")
        evidence = dict(question_readings={"q":row},verdict="GO",findings=[dict(id="a",category="objective")])
        with self.assertRaises(ValueError):
            readerfirst.verify(task,evidence)
        evidence["verdict"]="REVISE"
        readerfirst.verify(task,evidence)


class Handoff(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Path(temp.name)
        State(self.p).create("medpaper","1.42.0","S18_independent_review")
        self.intro = "The early clinical course remains unclear [@near]."
        self.result = "The single estimate remained imprecise."
        self.discussion = "This uncertainty limits generalization to other settings."
        self.text(dq.MASTER, f"# Introduction\n{self.intro}\n# Methods\nA synthetic cohort was followed.\n# Results\n{self.result}\n# Discussion\n{self.discussion}")
        self.text("05_figures/legends.md","No figures in the synthetic small study.")
        self.text("04_tables/table_captions.md","Table 1. Clinical outcome at follow-up.")
        self.text("04_tables/main/table.txt","Synthetic test only. Clinical estimate and interval.")
        self.text("06_refs/refs.bib","Synthetic fixture")
        self.data("06_refs/library.json",{"entries":[]})
        self.data("01_protocol/artifact_plan.json",dict(main_figures=[],supp_tables=[],supp_figures=[],
             main_tables=[dict(id="Table 1",file="04_tables/main/table.txt",display_purpose="result")]))
        self.text(".wf/assessment-early.md","Scientific review fixture")
        self.data(".wf/early_review.json",{"report":{"path":".wf/assessment-early.md"},"verdict":"GO"})
        self.data(".wf/benchmark_science_lock.json",{})
        self.data(benchmark.acceptance_rel("science"),{})
        rel = "06_refs/fulltext/near.html"
        self.quote = "The earlier study assessed clinical outcomes after longer follow-up."
        self.text(rel,self.quote)
        nearest = dict(citekey="near",fulltext=rel,sha256=_sha256(self.p/rel),observations={},
                       evidence=[dict(quote=self.quote,locator="p. 4")])
        doc = dict(benchmark_version=1,closest_citekey="near",comparators=[nearest],
                   adaptation=dict(displays=dict(question_map={"q":{"display_ids":["Table 1"]}})))
        self.fence = chr(96)*3
        self.text(benchmark.SCIENCE,self.fence+"json\n"+json.dumps(doc)+"\n"+self.fence)
        # These isolate S18–19 from live PubMed, scientific review and manuscript production.
        # The real gate runner and early review have independent suites.
        for name, output in (("wfcore.earlyreview.verify",[]),("wfcore.gates.run_stage",[])):
            mock = patch(name,return_value=output)
            mock.start()
            self.addCleanup(mock.stop)
        self.r = rr.start(self.p,"manuscript",executor_id="writer")
        self.e = self.metadata()
        self.path = self.p/self.r["report_destination"]

    def text(self, rel, text):
        path = self.p/rel
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(text,encoding="utf-8")

    def data(self, rel, obj):
        atomic_json(self.p/rel,obj)

    def metadata(self):
        signals = self.r["assessment_task"]["signals"]
        domains = {k:dict(signals=v, decision="sufficient",reason="Evaluated the applicable "+k+" in this small clinical study.",
                    comparator_locator="p. 4",passages={"introduction":self.intro,"methods":"A synthetic cohort was followed.",
                    "results":self.result,"discussion":self.discussion}) for k,v in signals.items()}
        domains["displays"].update(question_id="q",readback="A single estimate and its precision are both visible.")
        return dict(review_id=self.r["id"],reviewed_artifacts=self.r["reviewed_artifacts"],verdict="READY",
                    reviewer=dict(role="independent_subagent",agent_id="reader",delegation_id="synthetic"),
                    assessment=domains,joint_review="The early endpoint explains the restricted comparison with late follow-up.",
                    section_verdicts={h:"no_actionable_findings" for h in MANUSCRIPT_HEADINGS},
                    finding_inventory_complete=True,findings=[],
                    reader_first={"Table 1":dict(reading="Symptoms were assessed at one visit.",source_check="The table agrees with the planned outcome.")},
                    question_readings={"q":dict(display_id="Table 1",comparison="The estimate is measured against baseline.",
                        unit="person",time="day 30",uncertainty="interval",decision="legible")},
                    plan_challenge=dict(citekey="near",quote=self.quote,locator="p. 4",comparison="Longer observation addressed a different decision."))

    def advance(self):
        state = State(self.p).load()
        state.data["current"] = "S19_human_review"
        state.save()

    def attach(self, verdict="READY", *, revalidation=False):
        body = {h:"This synthetic report examines the single comparison in relation to its uncertainty and the earlier evidence." for h in MANUSCRIPT_HEADINGS}
        body.update({"Verdict":verdict, "Critical barriers":"None.","Required revisions":"None.",
            "Reporting completeness":f'Compared with near, "{self.result}" is suitably qualified.',
            "Reader comprehension":f'The gap "{self.intro}" and the limit "{self.discussion}" are clear.'})
        if self.e["findings"]:
            body["Required revisions"] = "[finding:Q1] "+self.e["findings"][0]["text"]
        raw = "\n\n".join("## "+h+"\n"+body[h] for h in MANUSCRIPT_HEADINGS)
        self.text(self.path,raw+"\n"+self.fence+"json\n"+json.dumps(self.e)+"\n"+self.fence+"\n")
        result = rr.attach(self.p,"manuscript",self.path,revalidation=revalidation)
        self.advance()
        return result

    def test_scientific_go_and_assembly_do_not_release(self):
        self.assertEqual(dq.progress(self.p)["scientific_feasibility_only"],"GO")
        with self.assertRaises(ValueError): dq.require_draft(self.p,self.r)
        with self.assertRaises(ValueError): scientificfreeze.build_payload(self.p,"1.42.0")
        self.e["reviewer"]["agent_id"] = "writer"
        with self.assertRaisesRegex(ValueError,"independent reader"): self.attach()

    def test_all_signals_independent_and_combined(self):
        self.e["joint_review"] = "简洁"
        with self.assertRaisesRegex(ValueError,"common cause"): self.attach()
        self.e = self.metadata()
        self.e["assessment"]["references"]["signals"] = []
        with self.assertRaisesRegex(ValueError,"references"): self.attach()
        self.e = self.metadata()
        self.e["assessment"]["prose"]["passages"]["introduction"] = "A different draft."
        with self.assertRaisesRegex(ValueError,"introduction"): self.attach()

    def test_small_study_can_be_ready_only_after_real_sequence(self):
        self.attach()
        self.assertEqual(verify_reader_review(self.p),[])
        record = rr.close(self.p,"manuscript",[],[])
        dq.require_draft(self.p,record)
        with self.assertRaises(ValueError): rr.decide(self.p,"manuscript","no_further_review","继续")
        with self.assertRaises(ValueError): scientificfreeze.build_payload(self.p,"1.42.0")
        rr.decide(self.p,"manuscript","no_further_review","我确认这一版")
        self.assertEqual(scientificfreeze.build_payload(self.p,"1.42.0")["review_round_id"],self.r["id"])
        state = State(self.p).load()
        self.data(".wf/revisions/R100.json", {"round_id":"R100", "status":"active",
              "review_stage":"S24_package_human_review", "items":[]})
        state.data.update(current="S24_package_human_review", active_revision_round="R100")
        state.save()
        self.assertEqual(rr.approved(self.p,"manuscript")["id"],self.r["id"])
        self.text(dq.MASTER,"An unreviewed manuscript.")
        with self.assertRaises(ValueError): scientificfreeze.build_payload(self.p,"1.42.0")

    def test_new_author_objection_invalidates_old_reading(self):
        self.attach()
        record = rr.close(self.p,"manuscript",[],[])
        self.data(".wf/revisions/R001.json",{"review_stage":"S19_human_review","status":"complete",
                  "feedback_updates":[{"feedback_origin":"author","feedback_verbatim":"引言太短，作图太少"}]})
        with self.assertRaisesRegex(ValueError,"objection"): dq.require_draft(self.p,record)
        with self.assertRaises(ValueError): rr.decide(self.p,"manuscript","no_further_review","我确认这一版")

    def test_revalidation_is_focused_and_original_is_immutable(self):
        first = self.attach()
        original = (self.p/dq.PUBLISHED).read_bytes()
        self.text(dq.MASTER,(self.p/dq.MASTER).read_text(encoding="utf-8")+"\nAdditional interpretation.")
        with self.assertRaisesRegex(ValueError,"Revalidate"):
            rr.close(self.p,"manuscript",[[dq.MASTER,"Clinical interpretation clarified"]],[])
        pending = rr.prepare_revalidation(self.p,"manuscript")["revalidation_request"]
        self.assertEqual(pending["changed"],[dq.MASTER])
        self.path = self.p/pending["report_destination"]
        self.e.update(reviewed_artifacts=pending["inputs"],reader_first={},question_readings={})
        self.e["reviewer"]["agent_id"] = "another"
        with self.assertRaisesRegex(ValueError,"original reviewer"):
            self.attach(revalidation=True)
        self.e["reviewer"]["agent_id"]="reader"
        result = self.attach(revalidation=True)
        self.assertEqual(result["reports"][0],first["report"])
        self.assertEqual(len(result["reports"]),2)
        self.assertEqual((self.p/dq.PUBLISHED).read_bytes(),original)
        self.assertTrue(rr.close(self.p,"manuscript",[[dq.MASTER,"Clinical interpretation clarified"]],[])["closed_at"])

    def test_not_ready_cannot_be_relabelled(self):
        self.e["verdict"]="NOT_READY"
        self.e["findings"]=[dict(id="Q1",section="Required revisions",file=dq.MASTER,locator="Introduction, paragraph 1",
                            text="A direct counterexample changes the clinical argument.",category="objective",affects_science=True)]
        self.e["section_verdicts"]["Required revisions"]="findings_listed"
        self.e["assessment"]["references"].update(decision="revise",finding_ids=["Q1"])
        record = self.attach("NOT_READY")
        with self.assertRaisesRegex(ValueError,"verdict"): dq.require_draft(self.p,record,closing=True)
        with self.assertRaises(ValueError): rr.close(self.p,"manuscript",[],[],unresolved=0)
        State(self.p).load().record_decision("independent_publishability","READY","A contrary executive judgment")
        self.assertTrue(verify_reader_review(self.p))


if __name__ == "__main__":
    unittest.main()
