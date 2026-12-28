"""Isolated v1.38 measurements on synthetic prose, JATS and worksheets."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from openpyxl import Workbook

from wfcore import benchmarkmetrics as m
from wfcore.benchmark import SCIENCE
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.state import State
from wfcore.submission import count_unit, word_count


class Measurements(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="medpaper-metrics-")
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.state = State(self.project).create("medpaper", "1.38.0", "S17_assemble")
        self.main = "07_manuscript/full_manuscript.md"
        self.text(self.main, "# Introduction\nPrior work [@a; @b].\n# Methods\nTrial [@b].\n"
                  "# Results\n## Outcome\n37.87 per 10,000.\n# Discussion\nCheck [@c].\n"
                  "# Declarations and Statements\nOther [@x].\n# References\n"
                  "# Figure legends\n## Figure 1\nDetails [@a; @legend].\n")

    def text(self, rel, content):
        path = self.project/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def article(self, key, words):
        rel = f"06_refs/fulltext/{key}.xml"
        sections = "".join(f'<sec sec-type="{s}"><p>{"case " * n}'
                           '<xref ref-type="bibr" rid="r">1</xref></p></sec>'
                           for s,n in zip(m.BODY, words))
        path = self.text(rel, f'<article><body>{sections}</body><back><ref-list>'
                         '<ref id="r"><label>1</label></ref><ref id="q"><label>2</label></ref>'
                         '</ref-list></back></article>')
        return {"citekey":key, "fulltext":rel, "sha256":_sha256(path), "observations":{}}

    def benchmark(self, *rows):
        data = {"benchmark_version":1, "closest_citekey":rows[0]["citekey"], "comparators":rows}
        fence = chr(96)*3
        self.text(SCIENCE, f"{fence}json\n{json.dumps(data)}\n{fence}\n")
        atomic_json(self.project/"06_refs/fulltext/retrieval_manifest.json", {"retrievals":rows})

    def test_t01_short_and_long_neighbors_cannot_set_a_drafting_target(self):
        self.state.data.update(current="S14_introduction")
        self.state.save()
        # An older manuscript left on disk must not expose the benchmark to a drafter.
        outcomes = []
        for n in (1, 1500):
            self.benchmark(self.article("neighbor", [n]*4))
            for section in ("introduction", None):
                report = m.metrics_report(self.project, section=section)
                self.assertEqual((report["words"], report["attention"]), ({}, {}))
                self.assertNotIn("closest", report)
                outcomes.append(report)
            with self.assertRaisesRegex(ValueError, "S17"):
                m.registered_metrics(self.project, "neighbor")
            with self.assertRaisesRegex(ValueError, "S17"):
                m.metrics_report(self.project, reassess=True)
        self.assertTrue(all(r == outcomes[0] for r in outcomes))
        self.state.data.update(current="S17_assemble")
        self.state.save()
        (self.project/self.main).unlink()
        self.assertIn("Deferred", m.metrics_report(self.project)["comparison_status"])

    def test_t02_total_signal_when_every_section_is_inside_its_range(self):
        citations = dict(zip(m.BODY, (16,14,0,24)))
        rows = [{"observations":{"words":dict(zip(m.BODY, counts)), "citations":citations,
                                "main_total":46, "main_reference_total":46}}
                for counts in ((400,1300,900,1000),(600,900,1300,800))]
        paper = {"words":dict(zip(m.BODY,(400,900,900,800))), **citations,
                 "main_total":46, "main_reference_total":46}
        stats = {}
        flags = m.attention(paper, {"comparators":rows}, comparison=stats)
        self.assertEqual(set(flags), {"body_word_total"})
        total = stats["body_word_total"]["words"]
        self.assertEqual((total["actual"],total["median"],total["delta_from_median"]), (3000,3600,-600))
        self.assertIn("Small",total["limitation"])
        for key in m.BODY:
            self.assertEqual(stats[key]["citations"]["n"],2)
            self.assertEqual(stats[key]["words"]["n"],2)

    def test_incomplete_articles_and_different_units_do_not_enter_total(self):
        self.benchmark(self.article("complete", [5]*4), self.article("partial", [6]*3))
        report = m.metrics_report(self.project)
        stats = report["comparison"]["body_word_total"]["words"]
        self.assertEqual((stats["n"], stats["unavailable"], stats["median"]), (1,1,20))
        self.assertIn("partial",stats["excluded"])
        self.assertNotIn("delta_from_median",stats)
        self.text(self.main,"# Introduction\n中文\n# Methods\n例\n# Results\n例\n# Discussion\n例\n")
        report = m.metrics_report(self.project)
        self.assertIn("CJK",report["count_unit"])
        self.assertEqual(report["body_word_total"],5)
        self.assertEqual(report["comparison"]["body_word_total"]["words"]["n"],0)
        self.text(self.main,"# Introduction\nText.\n# Results and Discussion\nTogether.\n")
        report = m.metrics_report(self.project)
        self.assertIsNone(report["body_word_total"])
        self.assertIsNone(report["main_reference_total"])
        self.assertIn("limitation",report["comparison"]["body_word_total"]["words"])

    def test_jats_total_distinguishes_link_union_from_bibliography(self):
        row = self.article("test", [3]*4)
        path = self.project/row["fulltext"]
        parsed = m._article(path)
        data = m.jats_metrics(path, parsed, legacy=False)
        self.assertEqual((data["body_word_total"],data["main_reference_total"],data["main_total"]),(12,1,2))
        parsed.find("./body/sec/p").text = "Earlier reports [2] "
        self.assertIsNone(m.jats_metrics(path, parsed)["main_reference_total"])
        self.assertEqual(m.jats_metrics(path, parsed, legacy=True)["citations"]["introduction"],1)

    def test_html_measurement_needs_matching_source_and_method(self):
        rel = "06_refs/fulltext/prior.html"
        path = self.text(rel,"<article><p>Earlier synthetic study.</p></article>")
        row = {"citekey":"prior", "fulltext":rel, "sha256":_sha256(path),
               "observations":{"words":dict.fromkeys(m.BODY,100)}}
        self.benchmark(row)
        self.assertIsNone(m.metrics_report(self.project)["closest"]["body_word_total"])
        binding = self.project/"07_manuscript/claim_bindings.json"
        item = {"sha256":row["sha256"], "locator":"Introduction paragraph", "quote":"Earlier synthetic study.",
                "method":"different estimator", "count_unit":"word tokens", "words":{"introduction":3}}
        evidence = {"comparator_measurements":{"prior":item}}
        atomic_json(binding,evidence)
        report = m.metrics_report(self.project)
        self.assertEqual(report["comparison"]["introduction"]["words"]["n"],0)
        item["method"] = "medpaper_unicode_v2"
        atomic_json(binding,evidence)
        self.assertEqual(m.metrics_report(self.project)["comparison"]["introduction"]["words"]["n"],1)
        item["main_reference_total"], item["main_total"] = 2,1
        atomic_json(binding,evidence)
        with self.assertRaisesRegex(ValueError,"conflicts"):
            m.metrics_report(self.project)
        path.write_text("<article>Changed text</article>",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"changed"):
            m.metrics_report(self.project)

    def test_t07_files_are_distinct_from_displays_and_missing_is_not_zero(self):
        row = self.article("example", [2]*4)
        row["observations"].update(supplement_access="unavailable", supp_figures=None, supp_tables=None,
            display_inventory=[{"id":"Figure 1","view":"caption_only","kind":"main_figure"},
                               {"id":"Figure 2","view":"inspected","kind":"main_figure","panel_count":3}])
        self.benchmark(row)
        png, pdf, book = "05_figures/a.png", "05_figures/a.pdf", "04_tables/extra.xlsx"
        for rel in (png, pdf):
            self.text(rel, "File inventory fixture only")
        wb = Workbook()
        wb.active.title = "First"
        wb.active["A1"] = "Source [@b; @extra]"
        wb.create_sheet("Second")["A1"] = "See also [@extra]"
        (self.project/book).parent.mkdir(parents=True)
        wb.save(self.project/book)
        wb.close()
        plan = {"main_figures":[{"file":png,"pdf":pdf,"id":"Figure 1","panels":["A","B"]}],
                "supp_figures":[], "main_tables":[],
                "supp_tables":[{"id":"Table S1","file":book,"sheet":"First"},
                               {"id":"Table S2","file":book,"sheet":"Second"}]}
        atomic_json(self.project/"01_protocol/artifact_plan.json", plan)
        report = m.metrics_report(self.project)
        displays = report["displays"]
        self.assertEqual((displays["files_on_disk"], displays["named_worksheets"]), (3,2))
        self.assertEqual((displays["main_figures"], displays["supp_figures"], displays["supp_tables"]), (1,0,2))
        self.assertEqual(displays["declared_panels"], {"Figure 1":2})
        self.assertIsNone(report["closest"]["supp_figures"])
        self.assertEqual(report["closest"]["observed_panels"], {"Figure 1":None, "Figure 2":3})
        self.assertIsNone(report["supplementary"])
        self.assertEqual(report["reference_counts"]["supplementary_table_keys"],2)
        self.assertEqual(report["reference_counts"]["supplementary_table_additions"],1)
        (self.project/book).unlink()
        self.assertIsNone(m.metrics_report(self.project)["reference_counts"]["supplementary_table_keys"])

    def test_t11_tokenizer_and_markdown_scopes(self):
        for text, count in (("37.87",1),("10,000",1),("95% CI 29.13–48.32",4),
                            ("95% CI 29.13-48.32",4),("10,000.36",1),("24-hour",1),
                            ("第一个结果符合预期",9), ("人群37.87%",3)):
            self.assertEqual(word_count(text),count,text)
        self.assertIn("CJK",count_unit("中文"))
        self.assertEqual(word_count("37.87",legacy=True),2)
        self.text("07_manuscript/supplementary_methods.md","Sources [@c; @extra].")
        report = m.metrics_report(self.project)
        self.assertEqual(report["count_method"],"medpaper_unicode_v2")
        self.assertIn("Excludes",report["basis"])
        self.assertEqual(report["words"]["results"],3)
        self.assertEqual((report["main_reference_total"],report["main_total"]),(3,5))
        counts = report["reference_counts"]
        self.assertEqual(counts["exclusive_by_section"]["methods"],0)
        self.assertEqual(counts["shared_across_body_sections"],1)
        self.assertEqual((counts["legends"],counts["legend_additions_to_body"],counts["other_main_additions"]),(2,1,1))
        self.assertEqual((counts["supplementary_methods_additions"],counts["main_and_supplementary_methods_union"]),(1,6))
        self.assertEqual(set(report["attention"]), {"main_reference_total"})
        text = (self.project/self.main).read_text(encoding="utf-8")
        self.text(self.main,text.replace("## Outcome", "## Outcome [@title]\n| Finding [@table] |"))
        report = m.metrics_report(self.project)
        self.assertEqual((report["results"],report["main_reference_total"],report["main_total"]),(0,3,7))

    def test_document_estimator_names_its_unit_and_preserves_old_receipts(self):
        from docx import Document
        from test_optimization import OptimizationTests
        from wfcore import submission
        fixture = OptimizationTests()
        fixture.project = self.project
        path = fixture.portal_fixture()
        doc = Document(path)
        next(p for p in doc.paragraphs if p.text=="One hundred patients.").text = "中文 10,000 37.87"
        doc.save(path)
        old = submission.build_portal(self.project, legacy=True)
        atomic_json(self.project/submission.PORTAL, old)
        self.assertTrue(submission.verify_portal(self.project))
        self.state.data.update(engine_pin="1.37.0")
        self.state.save()
        self.assertEqual(submission.verify_portal(self.project),[])
        new = submission.write_portal(self.project)["word_counts"]
        self.assertEqual(new["basis"]["backend"],"medpaper_docx_unicode_v2")
        self.assertIn("CJK",new["basis"]["units"]["Results"])
        self.assertEqual(new["sections"]["Results"],4)
        self.assertEqual(submission.verify_portal(self.project),[])
        saved = json.loads((self.project/submission.PORTAL).read_text(encoding="utf-8"))
        del saved["word_counts"]["basis"]
        atomic_json(self.project/submission.PORTAL,saved)
        self.assertTrue(submission.verify_portal(self.project))

    def test_final_union_detects_repeated_citations_with_unchanged_section_counts(self):
        from docx import Document
        from wfcore.submission import MANIFEST
        self.text("08_submission/integration/full_manuscript.md",
                  "# Introduction\nText [@a].\n# Methods\nText [@a].\n"
                  "# Results\nText.\n# Discussion\nText.\n# Figure legends\nLegend [@b].")
        atomic_json(self.project/"08_submission/target_journal.json", {})
        path = "08_submission/bundle/manuscript.docx"
        atomic_json(self.project/MANIFEST,{"items":[{"role":"manuscript","file":path}]})
        doc = Document()
        for name, body in zip(m.BODY, ("Text [1].","Text [2].","Text.","Text.")):
            doc.add_heading(name.title(),1)
            doc.add_paragraph(body)
        doc.add_heading("References",1)
        doc.add_paragraph("1. Source one.")
        doc.add_paragraph("2. Source two.")
        doc.save(self.project/path)
        result = m.metrics_report(self.project,"journal",final=True)
        self.assertEqual(result["differences"],{"main_reference_total":[1,2]})

    def test_legacy_reassessment_reads_without_changing_the_pin_or_any_file(self):
        self.state.data.update(engine_pin="1.37.0", current="S19_human_review")
        self.state.save()
        self.benchmark(self.article("neighbor", [10]*4))
        before = {p:p.read_bytes() for p in self.project.rglob("*") if p.is_file()}
        legacy = m.metrics_report(self.project)
        self.assertEqual(legacy["words"]["results"],5)
        cli = Path(__file__).parent/"manuscript/benchmark.py"
        run = subprocess.run([sys.executable,str(cli),"metrics","--project",str(self.project),"--reassess"],
                             check=True, capture_output=True, encoding="utf-8")
        report = json.loads(run.stdout)
        self.assertEqual(report["words"]["results"],3)
        self.assertEqual(report["closest"]["body_word_total"],40)
        self.assertEqual(before,{p:p.read_bytes() for p in self.project.rglob("*") if p.is_file()})


if __name__ == "__main__":
    unittest.main()
