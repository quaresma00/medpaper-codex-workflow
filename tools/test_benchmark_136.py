"""Synthetic v1.36 benchmark regression tests, no study data, networking or approvals."""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

from docx import Document
from PIL import Image

import test_benchmark_acceptance as fixtures
from wfcore import benchmark as b
from wfcore import benchmarkmetrics as m
from wfcore.packagefreeze import _sha256


class Metrics(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.BenchmarkTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.p, self.doc = self.f.project, self.f.doc
        self.base = "08_submission/integration/"
        self.path = self.base + "full_manuscript.md"
        self.f.data("08_submission/target_journal.json", {"main_text_headings":{"Introduction":"Background"}})
        self.main = ("# Abstract\n## Results\nDo not count this.\n# Background\n" +
                     self.doc["adaptation"]["references"]["roles"][0]["passage"] +
                     " Later clinical evidence [@test2].\n# Methods\n## Setting\nAt two sites.\n"
                     "# Results\nThree words here.\n# Discussion\nFurther study.\n# References\n")
        self.f.text(self.path,self.main)
        self.f.text(self.base+"supplementary_methods.md","One cited source [@test1].")
        self.f.write_doc("journal")

    def test_journal_does_not_count_science_or_synthetic_abstract(self):
        self.assertEqual(b.citation_metrics(self.p)["main_total"],1)
        data = m.metrics_report(self.p, "journal")
        self.assertEqual((data["main_total"],data["introduction"],data["supplementary"]),(2,2,1))
        self.assertEqual(data["words"],{"methods":3,"results":3,"introduction":8,"discussion":2})
        self.assertEqual(data["source"],self.path)
        self.assertEqual(b.citation_metrics(self.p)["main_total"],1)

    def test_cli_honors_layer_and_missing_journal_does_not_fallback(self):
        cmd=[sys.executable,str(Path(__file__).parent/"manuscript/benchmark.py"),"metrics","--project",str(self.p),"--layer","journal"]
        run=subprocess.run(cmd,capture_output=True,encoding="utf-8",check=True)
        self.assertEqual(json.loads(run.stdout)["main_total"],2)
        (self.p/self.path).unlink()
        self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)

    def test_live_draft_avoids_obsolete_assembly(self):
        self.f.text("07_manuscript/introduction.md","More data [@test1; @test2].")
        live=b.metrics_report(self.p,section="introduction")
        self.assertEqual((live["introduction"],live["words"]["introduction"]),(2,2))
        self.assertEqual(b.citation_metrics(self.p)["introduction"],1)

    def test_matching_quotation_only_in_discussion_fails_introduction(self):
        self.assertEqual(b.coverage(self.p,layer="journal"),[])
        passage = self.doc["adaptation"]["references"]["roles"][0]["passage"]
        self.f.text(self.path,self.main.replace(passage,"Other words.").replace("Further study.",passage))
        self.assertTrue(any("prior" in e for e in b.coverage(self.p,layer="journal")))

    def test_numeric_ranges_require_real_bibliographic_labels(self):
        article = self.p/"06_refs/fulltext/test1.xml"
        ranges = ('<xref ref-type="bibr" rid="q8">8</xref>–<xref ref-type="bibr" rid="q10">10</xref>, '
                  '<xref ref-type="bibr" rid="q12 q20">12–20</xref> and <xref ref-type="bibr" rid="q9">9</xref>')
        refs = "".join(f'<ref id="q{i}"><label>{i}.</label></ref>' for i in range(1,21))
        text = (f'<article><body><sec sec-type="methods"><title>Methods</title><p>Test {ranges} cases.</p>'
                '<fig><caption><p>Ignore me.</p></caption></fig><table-wrap><p>Ignore too.</p></table-wrap>'
                f'</sec></body><back><ref-list>{refs}</ref-list></back></article>')
        article.write_text(text,encoding="utf-8")
        data = m.jats_metrics(article)
        self.assertEqual(data["citations"]["methods"],12)
        self.assertEqual(data["words"]["methods"],3)  # Test ... and ... cases.
        self.assertIsNone(data["words"]["results"])
        article.write_text(text.replace("<label>9.</label>",""),encoding="utf-8")
        self.assertIsNone(m.jats_metrics(article)["citations"]["methods"])
        with self.assertRaisesRegex(ValueError,"changed"):
            m.registered_metrics(self.p,"test1")

    def test_low_project_ranges_do_not_suppress_real_comparison_or_advisory(self):
        for row in self.doc["comparators"]:
            row["observations"].update(words={"introduction":350},citations={"introduction":7},main_total=25)
        self.doc["adaptation"]["references"]["ranges"]={"introduction":[6,16],"main_total":[20,40]}
        flags=m.attention({"words":{"introduction":242},"introduction":6,"main_total":21},self.doc)
        self.assertEqual(set(flags),{"introduction","main_total"})
        self.assertEqual(len(flags["introduction"]),2)
        self.assertIn("45",str(flags["main_total"]))

    def test_short_manuscript_requires_a_reason_but_no_padding(self):
        report=self.f.report()
        report["acceptance_version"]=4
        self.assertTrue(any("range_deviations.main_total" in e for e in b.verify_acceptance(self.p,report=report)))
        report["range_deviations"]["main_total"]="The only cited study directly addresses the comparison. More distant populations use a different outcome."
        self.assertEqual(b.verify_acceptance(self.p,report=report),[])

    def _upload(self, omit_last=False):
        doc=Document()
        doc.add_paragraph("A synthetic trial")
        doc.add_heading("Abstract",1)
        doc.add_heading("Results",2)
        doc.add_paragraph("A synthetic abstract.")
        doc.add_heading("Background",1)
        doc.add_paragraph("This is a test [1–2].")
        doc.add_heading("Methods",1)
        doc.add_heading("Cohorts",2)
        doc.add_paragraph("Two study periods.")
        doc.add_table(1,1).cell(0,0).text="Excluded table text"
        doc.add_heading("Results",1)
        doc.add_paragraph("Three words here.")
        doc.add_heading("Discussion",1)
        doc.add_paragraph("Further study.")
        doc.add_heading("References",1)
        doc.add_paragraph("1.\tFirst synthetic reference")
        if not omit_last: doc.add_paragraph("2. Other synthetic reference")
        doc.add_heading("Figure legends",1)
        doc.add_paragraph("Do not count as a reference.")
        rel="08_submission/bundle/main.docx"
        self.f.data("08_submission/bundle/manifest.json",{"items":[{"file":rel,"role":"manuscript"},
                  {"file":"08_submission/bundle/unused.docx","role":"manuscript","upload":False}]})
        doc.save(self.p/rel)

    def test_final_uses_actual_docx_and_reconciles_with_integration(self):
        self._upload()
        report=b.metrics_report(self.p,"journal",True)
        self.assertEqual(report["words"]["introduction"],4)
        self.assertEqual(report["words"]["methods"],3)
        self.assertEqual((report["main_total"],report["introduction"]),(2,2))
        self.assertEqual(report["differences"],{"supplementary":[1,0]})
        self._upload(omit_last=True)
        report=b.metrics_report(self.p,"journal",True)
        self.assertEqual(report["differences"]["main_total"],[2,1])
        self.assertIsNone(report["introduction"])
        with self.assertRaisesRegex(ValueError,"journal"):
            b.metrics_report(self.p,final=True)

    def test_new_inventory_needs_actual_evidence_and_unknown_is_not_zero(self):
        row=copy.deepcopy(self.doc["comparators"][0])
        path=self.p/row["fulltext"]
        obs=row["observations"]
        obs.update(words=dict.fromkeys(m.BODY,120),citations={**dict.fromkeys(m.BODY,2),"supplementary":None},
                   main_total=8, introduction_argument="The introduction identifies a missing direct clinical comparison.",
                   supplement_access="unavailable",supplement_basis="The published appendix was not available.",supp_tables=None,supp_figures=None)
        display={"kind":"main_figure","id":"Figure 1","view":"caption_only"}
        obs["display_inventory"]=[display]
        self.assertEqual(b.observation_problems(self.p,row,path),[])
        obs["supp_tables"]=0
        self.assertIn("null"," ".join(b.observation_problems(self.p,row,path)))
        obs["supp_tables"]=None
        display.update(view="inspected",visual_reading="The scale distinguishes the two clinical comparisons.")
        self.assertTrue(b.observation_problems(self.p,row,path))
        rel="06_refs/fulltext/illustrations/test1/figure.png"
        f=self.p/rel
        f.parent.mkdir(parents=True)
        Image.new("RGB",(30,40)).save(f)
        display.update(visual_file=rel,visual_sha256=_sha256(f))
        self.assertEqual(b.observation_problems(self.p,row,path),[])
        self.assertIn(rel,list(b.observed_inputs({"comparators":[row]})))
        Image.new("RGB",(31,40)).save(f)
        self.assertIn("changed"," ".join(b.observation_problems(self.p,row,path)))
        display.update(view="caption_only")
        self.assertIn("caption"," ".join(b.observation_problems(self.p,row,path)))

    def test_new_journal_benchmark_checks_closest_source_and_actual_inventory(self):
        self.doc["closest_citekey"]="missing"
        self.f.data("08_submission/target_journal.json",{"journal":"Synthetic Medical Journal"})
        self.f.data("08_submission/submission_requirements.json",{})
        self.f.write_doc("journal")
        issues=" ".join(b.verify_benchmark(self.p,"journal",require_lock=False))
        self.assertIn("closest_citekey",issues)
        self.assertIn("figure/table inventory",issues)
        self.assertIn("introduction argument",issues)


class VariantBenchmark(unittest.TestCase):
    def test_new_science_and_journal_plans_seal_with_current_distinct_evidence(self):
        p, doc, f = self.science_fixture()
        self.assertEqual(m.registered_metrics(p,"test1")["words"]["introduction"],7)
        self.check_journal(p, doc, f)

    def test_science_plan_without_preselected_lengths_or_reference_budgets(self):
        p, doc, f = self.science_fixture("1.38.0")
        self.assertEqual(m.metrics_report(p)["attention"], {})
        self.assertNotIn("ranges", doc["adaptation"]["references"])
        self.assertEqual(b.load(p, ".wf/benchmark_science_lock.json")["pool_policy"], "search_signal")

    def science_fixture(self, version="1.36.0"):
        import test_early_benchmark_128 as early
        import test_medical_displays_122 as displays
        recent, display = early.RecentBenchmarkTests(), displays.MedicalDisplaysTests()
        for case in (recent, display):
            case.setUp()
            self.addCleanup(case.doCleanups)
        p, doc, f = recent.project, recent.doc, recent.base
        # Build a synthetic plan for the selected engine pin.
        (p/".wf/benchmark_science_lock.json").unlink()
        st = f.state.load()
        st.data.update(pipeline_version=version, engine_pin=version)
        st.save()
        f.data("01_protocol/artifact_plan.json", display.plan)
        roles = display.benchmark["adaptation"]["displays"]["role_mapping"]
        for role in roles:
            role["comparator_evidence"][0]["citekey"] = "test1"
        doc["adaptation"]["displays"]["role_mapping"] = roles
        doc["adaptation"]["structure"]["introduction"] = "Position our objective against the unresolved comparator question."
        doc["closest_citekey"] = "test1"
        manifest = b.load(p,"06_refs/fulltext/retrieval_manifest.json")
        for row, record in zip(doc["comparators"],manifest["retrievals"]):
            article = p / row["fulltext"]
            passage = "The comparator describes a remaining clinical question."
            raw = article.read_text(encoding="utf-8").replace("</body>",
                f'<sec sec-type="intro"><p>{passage}</p></sec><table-wrap><label>Table 1</label>'
                '<table><tbody><tr><td>Example</td></tr></tbody></table></table-wrap></body>')
            article.write_text(raw, encoding="utf-8")
            row["sha256"] = record["sha256"] = _sha256(article)
            row["evidence"].append({"kind":"introduction","quote":passage,"locator":"Introduction paragraph 1"})
            obs = row["observations"]
            obs.update(introduction_argument=passage, words={**dict.fromkeys(m.BODY,120),"introduction":7},
                       citations={**dict.fromkeys(m.BODY,2),"introduction":0,"supplementary":0},
                       main_total=7, supplement_access="none", supplement_basis="Confirmed absence in the controlled fixture.")
            for item in obs["display_inventory"]:
                if item["kind"]=="main_table":
                    item.update(view="inspected",visual_reading="The native table contains a single controlled cell.")
                else:
                    rel = "06_refs/fulltext/illustrations/"+row["citekey"]+"/"+item["id"]+".png"
                    (p/rel).parent.mkdir(parents=True,exist_ok=True)
                    Image.new("RGB",(40,60)).save(p/rel)
                    item.update(view="inspected",visual_file=rel,visual_sha256=_sha256(p/rel),
                                visual_reading="The isolated test raster contains a plain rectangle.")
        f.data("06_refs/fulltext/retrieval_manifest.json",manifest)
        if version == "1.38.0":
            for key in ("ranges", "library_floor"):
                doc["adaptation"]["references"].pop(key, None)
            doc["adaptation"]["displays"].pop("count_comparison", None)
            for row in doc["comparators"]:
                for key in ("words", "citations", "main_total"):
                    row["observations"].pop(key, None)
        f.write_doc()
        b.seal(p)
        self.assertEqual(b.verify_benchmark(p),[])
        return p, doc, f

    def check_journal(self, p, doc, f):
        st = f.state.load()
        self.assertEqual(m.metrics_report(p)["closest"]["citekey"],"test1")
        st.data.update(current="S20_journal")
        st.save()
        doc["comparators"] = doc["comparators"][:2]
        doc["closest_citekey"] = "test2"
        doc.pop("comparator_selection")
        doc["target_hashes"] = {}
        for name in ("target_journal","submission_requirements"):
            rel = "08_submission/"+name+".json"
            f.data(rel,{"journal":"Synthetic Medical Journal"})
            doc["target_hashes"][rel]=_sha256(p/rel)
        f.write_doc("journal")
        b.seal(p, "journal")
        self.assertEqual(b.verify_benchmark(p, "journal"),[])
        self.assertEqual(b.verify_benchmark(p),[])
        table = doc["comparators"][0]["observations"]["display_inventory"].pop()
        doc["comparators"][0]["observations"]["main_tables"]=0
        f.write_doc("journal")
        self.assertIn("missing main_table 1"," ".join(b.verify_benchmark(p,"journal",require_lock=False)))
        table.update(id="Table 2")
        row = doc["comparators"][0]
        self.assertTrue(b._visual_problem(p, row, table, p/row["fulltext"],m._article(p/row["fulltext"])))


if __name__=="__main__":
    unittest.main(verbosity=2)
