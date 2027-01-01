"""Synthetic contrasts for the assembled scientific manuscript. No study records."""
import json
from pathlib import Path
import tempfile
import unittest

from wfcore import benchmarkmetrics as m
from wfcore.benchmark import SCIENCE
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.state import State


REFS = ('<ref-list><ref id="r1"><label>1</label>First</ref>'
        '<ref id="r2"><label>2</label>Second</ref></ref-list>')
INTRO = '<p>Earlier evidence <xref ref-type="bibr" rid="r1">1</xref>.</p>'
REST = ('<sec sec-type="methods"><p>Methods <xref ref-type="bibr" rid="r2">2</xref>.</p></sec>'
        '<sec sec-type="results"><p>Clinical outcomes.</p></sec>'
        '<sec sec-type="discussion"><p>Further interpretation.</p></sec>')


class Measurements(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.path = self.project/"06_refs/fulltext/paper.xml"
        self.path.parent.mkdir(parents=True)

    def paper(self, refs=REFS, intro=None, extra="", rest=REST):
        if intro is None:
            intro = f'<sec sec-type="intro">{INTRO}</sec>'
        self.path.write_text(f'<article xmlns="urn:test"><body>{intro}{rest}</body><back>{refs}</back>'
                             f'{extra}</article>', encoding="utf-8")
        return m.jats_metrics(self.path)

    def test_bibliography_scope_and_nested_lists(self):
        flat = self.paper()
        for markup in (f"<sec><title>References</title>{REFS}</sec>",
                       f"<sec><sec>{REFS}</sec></sec>",
                       f"<ref-list>{REFS}</ref-list>"):
            other = ('<ref-list><ref id="excluded"><label>3</label></ref></ref-list>')
            self.assertEqual(self.paper(markup + f'<sec><title>Appendix A</title>{other}</sec>'
                                        f'<example>{other}</example><supplementary-material>{other}</supplementary-material>',
                                        extra=f'<sub-article><back>{other}</back></sub-article>'), flat)
        self.assertEqual((flat["main_reference_total"], flat["main_total"]), (2, 2))
        self.assertEqual(self.paper("", rest=REST+f'<sec sec-type="references">{REFS}</sec>'), flat)

    def test_duplicate_and_conflicting_reference_ids(self):
        self.assertEqual(self.paper(REFS+REFS)["main_total"], 2)
        data = self.paper(REFS+REFS.replace("First", "Different article"))
        self.assertEqual(data["conflicting_reference_ids"], ["r1"])
        self.assertIsNone(data["main_total"])
        self.assertIsNone(data["main_reference_total"])
        self.assertIsNone(data["citations"]["introduction"])
        self.assertEqual(data["citations"]["methods"], 1)
        self.assertIsNone(self.paper("")["citations"]["discussion"])

    def test_label_conflict_does_not_become_a_zero_or_an_extra_source(self):
        self.assertIsNone(self.paper(REFS.replace(">2<", ">1<"))["citations"]["introduction"])
        self.assertIsNone(self.paper(intro=f'<sec sec-type="intro">{INTRO.replace(">1<", ">2<")}</sec>')
                          ["citations"]["introduction"])

    def test_unheaded_prose_requires_complete_located_review(self):
        flat = self.paper()
        data = self.paper(intro='<p>Administrative note.</p>'+INTRO)
        self.assertIsNone(data["words"]["introduction"])
        self.assertIsNone(data["main_reference_total"])
        self.assertEqual([r["locator"] for r in data["introduction_candidates"]], ["body/p[1]", "body/p[2]"])
        entry = {"sha256":_sha256(self.path), "intro_review":[
            {"role":"introduction","locator":"body/p[2]","quote":"Earlier evidence","reason":"States prior work"}]}
        self.assertIsNone(m.jats_metrics(self.path,measurement=entry)["words"]["introduction"])
        entry["intro_review"].append({"role":"exclude","locator":"body/p[1]","quote":"Administrative note.",
                                      "reason":"Administrative material"})
        seen = m.jats_metrics(self.path,measurement=entry)
        for key in ("words","citations","main_reference_total","body_word_total"):
            self.assertEqual(seen[key],flat[key])
        entry["intro_review"][1]["quote"] = "Earlier evidence"
        with self.assertRaisesRegex(ValueError, "locator"):
            m.jats_metrics(self.path, measurement=entry)
        entry["sha256"] = "stale"
        with self.assertRaisesRegex(ValueError, "Stale"):
            m.jats_metrics(self.path, measurement=entry)

    def test_unknown_measurement_scope_and_conflicting_counts(self):
        self.paper(intro='<sec sec-type="intro"><p>Earlier evidence [1].</p></sec>')
        row={"value":1,"method":"Manual reference trace","reason":"Unlinked marker",
             "quote":"Earlier evidence","locator":"body/sec[1]/p"}
        fields = {"citations.introduction":row}
        measurement = {"sha256":_sha256(self.path), "fields":fields}
        data = m.jats_metrics(self.path,measurement=measurement)
        self.assertEqual(data["citations"]["introduction"], 1)
        self.assertIsNone(data["main_reference_total"])
        self.assertIsNone(data["reviewed_fields"]["citations.introduction"]["automatic"])
        row["value"] = 3
        with self.assertRaisesRegex(ValueError, "conflicts"):
            m.jats_metrics(self.path,measurement=measurement)
        row.update(value=1,locator="body/sec[2]/p", quote="Methods")
        with self.assertRaisesRegex(ValueError, "contradicts"):
            m.jats_metrics(self.path,measurement=measurement)
        fields["citations.methods"] = fields.pop("citations.introduction")
        with self.assertRaisesRegex(ValueError, "only unknown"):
            m.jats_metrics(self.path,measurement=measurement)

    def test_untitled_section_readback_only_before_methods(self):
        untitled = f"<sec>{INTRO}</sec>"
        data = self.paper(intro=untitled, rest=REST+untitled)
        self.assertEqual([item["locator"] for item in data["introduction_candidates"]], ["body/sec[1]/p[1]"])
        review = {"sha256":_sha256(self.path), "intro_review":[{"locator":"body/sec[1]/p[1]",
                  "role":"introduction","reason":"Prior knowledge", "quote":"Earlier evidence"}]}
        seen = m.jats_metrics(self.path, measurement=review)
        self.assertEqual((seen["citations"]["introduction"],seen["words"]["introduction"]), (1,2))
        self.assertIsNone(seen["main_reference_total"])

    def sample(self, observations, actual):
        entries = [{"citekey":f"x{i}", "observations":{"words":{"introduction":n}}}
                   for i,n in enumerate(observations)]
        comparison, signals = {}, {}
        m.attention({"words":{"introduction":actual}}, {"comparators":entries},
                    comparison=comparison,signals=signals)
        return comparison["introduction"]["words"]

    def test_inclusive_quartile_and_priority(self):
        values = [40,10,20,50,100,36]
        low = self.sample(values,23)
        self.assertEqual((low["n"],low["min"],low["median"],low["q1"],low["trigger"]), (6,10,38,24,"low_q1"))
        self.assertIsNone(self.sample(values,24)["trigger"])
        self.assertEqual(self.sample(values,9)["trigger"],"low_min")
        self.assertEqual(self.sample(values,None)["trigger"],"current_unknown")
        self.assertEqual(self.sample(values+[None]*7,9)["trigger"],"missing_majority")

    def test_sparse_and_unknown_measurements(self):
        result = self.sample([1,5,None,None],1)
        self.assertIsNone(result["trigger"])
        self.assertEqual(result["by_study"],{"x0":1,"x1":5})
        self.assertNotIn("q1",result)
        self.assertEqual(self.sample([5,7],4)["trigger"],"low_min")
        self.assertEqual(self.sample([5],4)["trigger"],"insufficient")
        self.assertEqual(self.sample([],4)["trigger"],"insufficient")
        self.assertEqual(self.sample([None,0,True,5],4)["trigger"],"missing_majority")

    def test_same_figure_count_but_fewer_result_figures(self):
        inventory = [{"kind":"main_figure","id":f"Figure {i}","display_purpose":"result"} for i in (1,2)]
        rows = [{"citekey":str(i),"observations":{"main_figures":2,"display_inventory":inventory,
                 "supplement_access":"unavailable","supp_tables":0}} for i in range(5)]
        stats, signals = {}, {}
        m.attention({"displays":{"main_figures":2, "result_figures":1}}, {"comparators":rows},
                    comparison=stats, signals=signals)
        self.assertNotIn("main_figures",signals["displays"])
        self.assertIn("result_figures",signals["displays"])
        self.assertEqual(stats["supp_tables"]["displays"]["n"],0)
        inventory[0]["display_purpose"] = "unknown"
        m.attention({"displays":{"main_figures":2}}, {"comparators":rows},comparison=stats,signals={})
        self.assertEqual(stats["result_figures"]["displays"]["n"],0)

    def test_one_result_split_over_four_figures_does_not_answer_four_questions(self):
        state = State(self.project).create("medpaper","1.42.0","S17_assemble")
        self.paper()
        row = {"citekey":"near","sha256":_sha256(self.path),"fulltext":"06_refs/fulltext/paper.xml","observations":{}}
        figures = [{"id":f"Figure {i}", "display_purpose":"result","archetype":"same_type"} for i in range(1,5)]
        for suffix in ("pdf","png","svg"):
            path = self.project/f"05_figures/image.{suffix}"
            path.parent.mkdir(exist_ok=True)
            path.write_text("File format count only",encoding="utf-8")
            figures[0][suffix] = path.relative_to(self.project).as_posix()
        atomic_json(self.project/"01_protocol/artifact_plan.json",{"main_figures":figures,
                    "main_tables":[],"supp_tables":[],"supp_figures":[]})
        full = self.project/"07_manuscript/full_manuscript.md"
        full.parent.mkdir(exist_ok=True)
        full.write_text("\n".join(f"# {s.title()}\nText [@near]." for s in m.BODY),encoding="utf-8")
        display_map = {"question_map":{"primary":{"display_ids":[item["id"] for item in figures]}}}
        doc = {"benchmark_version":1,"closest_citekey":"near","comparators":[row],"adaptation":{"displays":display_map}}
        fence = chr(96)*3
        (self.project/SCIENCE).write_text(f"{fence}json\n{json.dumps(doc)}\n{fence}",encoding="utf-8")
        data = m.metrics_report(self.project)
        displays = data["displays"]
        self.assertEqual((displays["files_on_disk"],displays["main_figures"],displays["result_figures"],
                          displays["distinct_result_questions"]), (3,4,4,1))
        self.assertIn("result_formats",data["signals"]["displays"])
        self.assertTrue(data["joint_review"])
        self.assertEqual(data["advisories"]["main_reference_total"]["actual"],1)
        self.assertEqual(data["advisories"]["library"]["actual"],None)
        state.data["engine_pin"]="1.41.0"
        state.save()
        self.assertNotIn("signals",m.metrics_report(self.project))
        self.assertEqual(m.metrics_report(self.project,reassess=True)["signals"],data["signals"])
        self.assertFalse(m.current_rules(self.project))


if __name__ == "__main__":
    unittest.main()
