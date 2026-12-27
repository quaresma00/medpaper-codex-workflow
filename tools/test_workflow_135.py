"""End-to-end regression probes with local synthetic sources and isolated workflow state."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from docx import Document

from wfcore import (authorhandoff, finalcopy, packagefreeze, presentationdelta as pd,
                    rebuild, registry, revision, reviewrounds as rr, studypolicy)
from wfcore.readiness import atomic_json
from wfcore.state import State
import test_author_delivery_12915 as delivery
import test_quality_114 as governance
import test_review_rounds as reviews
import test_figure_uploads_134 as supplement


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.project = Path(work.name).resolve()
        self.state = State(self.project).create("medpaper","1.35.0","S03_protocol")

    def fixture(self, cls):
        case = cls()
        case.setUp()
        self.addCleanup(case.doCleanups)
        return case

    def test_numeric_identity_protects_clinical_symbols_and_doses(self):
        k = "07_manuscript/discussion.md"
        path = self.project/k
        path.parent.mkdir()
        for old, new in (("0.5 mg","5 mg"),("HR 0.8","HR 8"),("0.1%","1%"),
                         ("12 ± 5","12 × 5"),("P = 0.04","P < 0.04"),("1.2 mg","1.2 Mg"),
                         ("−0.3","+0.3"),("0.50 mL","0.50 L"),("1 mg/kg","1 mg/kg/day")):
            with self.subTest(old=old):
                path.write_text(old,encoding="utf-8")
                base=revision.snapshot(self.project)
                batch={"baseline":base, "presentation_baseline":pd.snapshot(self.project,base)}
                path.write_text(new,encoding="utf-8")
                self.assertEqual(pd.classify(self.project,batch)["class"],"scientific")
        self.assertEqual(pd.canonical("P < .05",self.project),pd.canonical("P < 0.05",self.project))

    def test_emphasis_and_unit_spacing_do_not_reopen_science(self):
        p=self.project/"07_manuscript/results.md"
        p.parent.mkdir()
        for original,updated,expected in (
                ("Risk: P < .05", "**Risk**: *P* < 0.05", "presentation"),
                ("The dose was 500mg.", "The dose was 500 mg.", "presentation"),
                ("Long-term risk.", "Long term risk.", "needs_executor_meaning_review"),
                ("*P* < .05", "P > .05", "scientific"),
                ("**0.5 mg**", "5mg", "scientific"),
                ("The dose was 500mg.", "The dose was 500 Mg.", "scientific"),
                ("2**3", "2 3", "scientific")):
            with self.subTest(original=original,updated=updated):
                p.write_text(original,encoding="utf-8")
                base=revision.snapshot(self.project)
                batch={"baseline":base, "presentation_baseline":pd.snapshot(self.project,base)}
                p.write_text(updated,encoding="utf-8")
                self.assertEqual(pd.classify(self.project,batch)["class"],expected)

    def test_change_config_keeps_support_files_tables_and_unicode(self):
        p=self.state.config_file
        p.write_text('[targets]\nspelling="american"\n[[support_outputs]]\nfile="01_protocol/details.md"\n'
                     'owning_stage="S03_protocol"\npurpose="Methods for clinical exposure definition"\n'
                     '[extra]\nlanguage="中文"\n',encoding="utf-8")
        before=self.state.config()
        self.state.set_config("figure_dpi_min","600")
        self.state.set_config("spelling","british")
        after=self.state.config()
        self.assertEqual(after["support_outputs"],before["support_outputs"])
        self.assertEqual(after["extra"],before["extra"])
        self.assertEqual(after["targets"],{"spelling":"british","figure_dpi_min":600})
        self.assertIn("01_protocol/details.md",registry.load(after).all_declared_outputs())

    def test_separate_user_answers_and_design_binding(self):
        f=governance.QualityTests()
        f.project=self.project
        source = f.public_context()
        idea = json.loads((self.project/studypolicy.CONTEXT).read_text())
        # Exercise the two author decisions on actual clinical records.
        idea["research_context"]["sources"] = [dict(source, name="Local cohort",
            type="existing_records", identifiability="coded")]
        atomic_json(self.project/studypolicy.CONTEXT, idea)
        (self.project/studypolicy.REPORT).unlink()
        pending=studypolicy.assess(self.project)["questions"]
        self.assertEqual([r["field"] for r in pending],["ethics","consent"])
        key=pending[0]["key"]
        studypolicy.save(self.project,{key:{"ethics":"approved","consent":"unsure"}})
        self.assertEqual([r["field"] for r in studypolicy.assess(self.project)["questions"]],["consent"])
        with self.assertRaises(ValueError):
            studypolicy.declarations(self.project)
        studypolicy.save(self.project,{key:{"consent":"waived"}})
        facts=studypolicy.declarations(self.project)
        self.assertIn("approval",facts["ethics_approval"])
        self.assertNotIn("approval",facts["informed_consent"])
        self.assertIn("waived",facts["informed_consent"])
        self.assertNotIn("None",str(facts))
        details={"ethics_approval":"Approval by the study centre (synthetic approval no. 12)."}
        merged=studypolicy.author_declarations(self.project,details)
        self.assertEqual(merged["ethics_approval"],details["ethics_approval"])
        self.assertEqual(merged["informed_consent"],facts["informed_consent"])
        with self.assertRaisesRegex(ValueError,"informed_consent"):
            studypolicy.author_declarations(self.project,{"informed_consent":studypolicy.STATEMENTS["consent"]["obtained"]})
        idea=json.loads((self.project/studypolicy.CONTEXT).read_text())
        idea["design"]="updated design"
        atomic_json(self.project/studypolicy.CONTEXT,idea)
        self.assertEqual(len(studypolicy.assess(self.project)["questions"]),2)
        with self.assertRaises(ValueError):
            studypolicy.save(self.project,{key:{"consent":"obtained"}})

    def test_author_answer_recovery_same_version_only(self):
        case=self.fixture(reviews.ReviewRoundTests)
        case.ready()
        def answer(): return rr.decide(case.project,"manuscript","no_further_review","我确认这一版")
        with patch.object(rr,"summary",side_effect=PermissionError("occupied")),self.assertRaises(PermissionError):
            answer()
        self.assertIsNone(rr.latest(case.project,"manuscript")["user_decision"])
        with patch.object(State,"record_decision",side_effect=PermissionError("locked")),self.assertRaises(PermissionError):
            answer()
        first=answer()
        events=State(case.project).load().data["events"]
        self.assertEqual(answer(),first)
        self.assertEqual(State(case.project).load().data["events"],events)
        with self.assertRaises(ValueError):
            rr.decide(case.project,"manuscript","another_round","再看一轮")
        case.text("07_manuscript/full_manuscript.md","Subsequently edited")
        with self.assertRaises(ValueError):
            answer()

    def test_author_working_copy_blocks_old_uploads_and_freeze(self):
        c=self.fixture(delivery.AuthorDeliveryTests)
        _,folder=c.copy()
        author=folder/c.manuscript.name
        doc=Document(author)
        doc.add_paragraph("The author clarified the endpoint definition.")
        doc.save(author)
        for fn in (authorhandoff.require_current,packagefreeze.write_freeze):
            with self.assertRaisesRegex(ValueError,"Author delivery"): fn(c.project)
        self.assertFalse((c.project/packagefreeze.FREEZE_REL).exists())
        c.manuscript.write_bytes(author.read_bytes())
        c.copy()
        authorhandoff.require_current(c.project)
        lock=folder/"~$test.docx"
        lock.write_text("Busy")
        with self.assertRaisesRegex(ValueError,"close"):authorhandoff.require_current(c.project)

    def test_author_edits_after_freeze_block_final_review(self):
        c=self.fixture(delivery.AuthorDeliveryTests)
        _,folder=c.copy()
        packagefreeze.write_freeze(c.project)
        ok,errors,_=packagefreeze.verify_freeze(c.project)
        self.assertTrue(ok,errors)
        author=folder/c.manuscript.name
        doc=Document(author)
        doc.add_paragraph("The author changed the interpretation after confirmation.")
        doc.save(author)
        ok,errors,_=packagefreeze.verify_freeze(c.project)
        self.assertFalse(ok)
        self.assertIn("Author delivery",str(errors))

    def test_missing_delivery_cannot_be_confirmed_in_new_project(self):
        c=self.fixture(delivery.AuthorDeliveryTests)
        State(c.project).create("medpaper","1.35.0","S24_package_human_review")
        with self.assertRaisesRegex(ValueError,"deliver"):
            authorhandoff.require_current(c.project)

    def test_s25_rebuild_only_for_sealed_scoped_amendments(self):
        self.state.data["current"]="S25_submission_audit"
        self.state.save()
        with self.assertRaisesRegex(ValueError,"sealed"): rebuild.run(self.project,dry=True)
        self.state.data["active_revision_round"]="R001"
        self.state.save()
        path=self.project/".wf/revisions/R001.json"
        record={"schema_version":2,"status":"active","review_stage":self.state.current,
                "validation_stages":["S23_package"],"presentation_candidate":True}
        atomic_json(path,record)
        with patch.object(revision,"scope_problems",return_value=[]),patch.object(pd,"classify",return_value={"class":"presentation"}),patch.object(rebuild,"plan",return_value=[]):
            self.assertEqual(rebuild.run(self.project,dry=True),0)
            record.update(status="collecting")
            atomic_json(path,record)
            with self.assertRaises(ValueError):rebuild.run(self.project,dry=True)

    def test_split_legends_are_valid_in_author_final_copy(self):
        case=self.fixture(supplement.FigureUploads)
        main=case.build(True)
        supp=case.build()
        root=case.project
        audit=root/"08_submission/independent_submission_audit.md"
        audit.write_text("PASS\nSynthetic fixture only.")
        atomic_json(root/packagefreeze.FREEZE_REL,{"freeze_id":"example"})
        with patch.object(finalcopy,"source",return_value=({"freeze_id":"example"},{main.name:main,supp.name:supp})):
            finalcopy.prepare(root)
            finalcopy.record(root,["Page layout revised"],"请检查这个版本")
            self.assertEqual(finalcopy.check(root),[])
            doc=Document(root/finalcopy.DIR/main.name)
            doc.add_paragraph("New scientific content.")
            doc.save(root/finalcopy.DIR/main.name)
            self.assertTrue(finalcopy.check(root))

    def test_clinical_critique_anchors_in_discussion_only(self):
        p=self.project/"07_manuscript/full_manuscript.md"
        p.parent.mkdir()
        p.write_text("# Results\nThe difference was observed.\n# Discussion\nResidual confounding may inflate the association.")
        report={"Reader comprehension":'“The difference was observed.”',"Medical presentation":"Relevant table finding"}
        with self.assertRaises(ValueError): rr.verify_clinical_reading(self.project,report)
        report["Reader comprehension"]='“Residual confounding may inflate the association.” Explain why the bias matters.'
        rr.verify_clinical_reading(self.project,report)

    def test_no_repeat_snapshot_on_unchanged_evidence(self):
        current=revision.snapshot(self.project)
        with patch.object(revision,"snapshot",side_effect=AssertionError("Repeated walk")):
            revision.refresh_evidence(self.project,registry.load(),self.state,{"validation":{"renewable_evidence":{}}},observed=current)


if __name__=="__main__": unittest.main(verbosity=2)
