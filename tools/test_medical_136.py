"""Synthetic reader-first reviews and section handoffs. No real project data."""
import copy
import json
import unittest

import test_early_benchmark_128 as fixtures
from wfcore import earlyreview, readerfirst, reviewrounds, sectionwriting
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json


class MedicalTests(unittest.TestCase):
    def setUp(self):
        base = fixtures.EarlyScientificReviewTests("runTest")
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.base, self.project = base, base.project
        base.state.data.update(pipeline_version="1.36.0",engine_pin="1.36.0")
        base.state.save()
        self.quote = "Each participant contributed only one admission."
        self.relative = "06_refs/fulltext/nearest.xml"
        path = base.text(self.relative, "<body><p>"+self.quote+"</p></body>")
        comparator = {"citekey":"nearest","fulltext":self.relative,"sha256":_sha256(path),"observations":{}}
        self.doc = {"benchmark_version":1,"closest_citekey":"nearest","comparators":[comparator]}
        base.text("01_protocol/artifact_benchmark.md","# Benchmark\n```json\n"+json.dumps(self.doc)+"\n```\n")
        atomic_json(self.project/"06_refs/library.json", {"entries":[{"citekey":"nearest"}]})
        self.reading = {"reader_first":{"Figure 1":{"reading":"Admissions appear to be counted once per person.",
                             "source_check":"The analysis retained the first admission of each participant."}},
                        "plan_challenge":{"citekey":"nearest","locator":"Methods, eligibility",
                            "quote":self.quote,"comparison":"Counting first admissions answers the comparison without giving more weight to frequent attendees."}}
        self.gap = "It remains unclear which admissions count towards mortality."
        self.discussion = "Repeat visits could account for the difference."
        self.prose = "# Introduction\n\n"+self.gap+" [@nearest]\n"
        self.review = {"quote":self.gap,"clinical_reading":"Readmission may mask differences in individual risk.",
                       "fact_readback":"nearest counts only first admissions. It leaves later mortality unresolved."}

    def early(self):
        record = earlyreview.start(self.project,"/root")
        path = self.base.report(record)
        body, json_block = path.read_text(encoding="utf-8").split("```json\n")
        meta = json.loads(json_block.split("```")[0])
        meta.update(self.reading)
        path.write_text(body+"```json\n"+json.dumps(meta)+"\n```\n",encoding="utf-8")
        return record, path

    def test_first_read_is_separate_and_attached_once(self):
        record,path = self.early()
        self.assertEqual(record["reader_task"]["displays"],{"Figure 1":{
            "file":"05_figures/out/Figure1.svg","captions":"05_figures/legends.md"}})
        earlyreview.attach(self.project,path)
        self.assertEqual(earlyreview.verify(self.project),[])
        self.assertEqual(earlyreview.start(self.project,"/root")["id"],record["id"])

    def test_typed_pass_missing_or_duplicated_reading_is_rejected(self):
        task = earlyreview.start(self.project,"/root")["reader_task"]
        for value in ({}, {"Figure 1":True}, {"Figure 1":{"reading":"PASS","source_check":"OK"}}):
            with self.assertRaises(ValueError):
                readerfirst.verify(task,{**self.reading,"reader_first":value})
        task["displays"]["Figure 2"] = {}
        self.reading["reader_first"]["Figure 2"] = self.reading["reader_first"]["Figure 1"]
        with self.assertRaisesRegex(ValueError,"copied"):
            readerfirst.verify(task,self.reading)

    def test_unrelated_or_invented_comparator_evidence_rejected_before_attachment(self):
        task = earlyreview.start(self.project,"/root")["reader_task"]
        for change in ({"citekey":"unrelated"},{"quote":"All admissions were double counted."}):
            item = copy.deepcopy(self.reading)
            item["plan_challenge"].update(change)
            with self.assertRaises(ValueError):
                readerfirst.verify(task,item,self.project)

    def test_scoped_recheck_does_not_repeat_unchanged_reading(self):
        record,path = self.early()
        earlyreview.attach(self.project,path)
        self.base.text("07_manuscript/methods.md","Corrected follow-up definition for unique admissions.")
        changed = earlyreview.start(self.project,"/root")
        self.assertNotEqual(record["id"],changed["id"])
        self.assertEqual(changed["reader_task"],{"displays":{}})
        self.assertIn("Figure 1",readerfirst.assignment(self.project,changed["reviewed_artifacts"],
                      {"05_figures/legends.md"})["displays"])

    def test_full_review_uses_current_prose_and_selected_source(self):
        _,path = self.early()
        earlyreview.attach(self.project,path)
        self.base.text("07_manuscript/full_manuscript.md",self.prose+"\n# Discussion\n\n"+self.discussion)
        record = reviewrounds.start(self.project,"manuscript")
        self.assertEqual(record["reader_task"]["compare_after_reading"]["fulltext"],self.relative)
        self.assertIn(self.relative,record["reviewed_artifacts"])
        bodies = {"Reader comprehension":f'The discussion reads “{self.discussion}” and limits inference from this comparison.',
                  "Medical presentation":"First admissions are distinguished from repeat visits in the legend. Eligibility refers to people."}
        with self.assertRaisesRegex(ValueError,"Introduction"):
            reviewrounds.verify_clinical_reading(self.project,bodies,True)
        bodies["Reader comprehension"] += f' The gap “{self.gap}” defines an unresolved outcome.'
        meta = {**self.reading,"reviewed_artifacts":record["reviewed_artifacts"],"findings":[],
                "finding_inventory_complete":True,"section_verdicts":{h:"no_actionable_findings" for h in bodies}}
        text = "\n\n".join("## "+h+"\n\n"+v for h,v in bodies.items())
        report = self.base.text(record["report_destination"],text+"\n```json\n"+json.dumps(meta)+"\n```\n")
        self.assertTrue(reviewrounds.attach(self.project,"manuscript",report)["report"])

    def test_intro_handoff_uses_accepted_current_section(self):
        path = self.base.text("07_manuscript/introduction.md",self.prose)
        self.base.text("07_manuscript/full_manuscript.md","# Introduction\n\nOld draft [@wrong; @other].")
        sectionwriting.begin(self.project,"introduction",[self.relative])
        with self.assertRaisesRegex(ValueError,"closest"):
            sectionwriting.accept(self.project,"introduction",{**self.review,"fact_readback":"No comparison was undertaken."})
        sectionwriting.accept(self.project,"introduction",self.review)
        handoff = sectionwriting.introduction_handoff(self.project)
        self.assertIn("1 distinct cited",handoff)
        self.assertIn(self.gap,handoff)
        path.write_text("New unreviewed Introduction",encoding="utf-8")
        with self.assertRaises(ValueError):
            sectionwriting.introduction_handoff(self.project)

    def test_historical_study_needs_no_new_observations(self):
        self.base.state.data["engine_pin"]="1.35.0"
        self.base.state.save()
        self.assertEqual(sectionwriting.introduction_handoff(self.project),"")
        record = earlyreview.start(self.project,"/root")
        self.assertNotIn("reader_task",record)
        earlyreview.attach(self.project,self.base.report(record))
        self.assertEqual(earlyreview.verify(self.project),[])


if __name__=="__main__":
    unittest.main()
