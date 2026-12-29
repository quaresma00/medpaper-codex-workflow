"""Synthetic workflow regressions. No project, network or patient record is needed."""
import argparse
import json
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import test_early_benchmark_128 as early_fixture
import test_review_rounds as review_fixture
import test_section_writing_128 as section_fixture
from analysis.results import boundary_probes
from wfcore import earlyreview as er, intervals, journalcontext, literaturereview as lr
from wfcore import reviewrounds as rounds, reviewexport, sourcecomponent as comp
from wfcore.checks import Result
from wfcore.readiness import atomic_json, load
from wfcore.packagefreeze import _sha256
from wfcore.state import State


class Handoff(unittest.TestCase):
    def fixture(self, klass):
        case = klass("runTest")
        case.setUp()
        self.addCleanup(case.doCleanups)
        return case

    @patch("wfcore.earlyreview.current_policy",return_value=True)
    def test_recovery_never_moves_files_or_uses_the_stale_report(self, _):
        f = self.fixture(early_fixture.EarlyScientificReviewTests)
        p = f.project
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            er.start(p,"executor")
        f.text("07_manuscript/reconciliation.md","Synthetic comparison complete.")
        original = er.start(p,"executor")
        old = f.report(original)
        digest = _sha256(old)
        with self.assertRaisesRegex(ValueError, "No drift"):
            er.start(p,"executor",restart=True,why="No change yet")
        extra = "07_manuscript/extra.md"
        f.text(extra,"New unrelated observation")
        f.text("07_manuscript/results.md","Revised study evidence.")
        drift = er.pending_changes(p,original)
        self.assertEqual(drift["protected_only"]["added"],[extra])
        self.assertEqual(drift["review_inputs"]["modified"],["07_manuscript/results.md"])
        with self.assertRaisesRegex(ValueError, "changed"):
            er.attach(p,old)
        recovery = er.start(p,"executor",restart=True,why="Results changed while reading")
        self.assertEqual(recovery["id"],"E002")
        self.assertEqual(recovery["interrupted_readings"][0]["sha256"],digest)
        with self.assertRaises(ValueError):
            er.attach(p,old)
        er.attach(p,f.report(recovery))
        self.assertEqual(er.verify(p),[])
        self.assertEqual(_sha256(old),digest)
        self.assertTrue((p/extra).is_file())
        with self.assertRaises(ValueError):
            er.start(p,"executor",restart=True,why="Already reviewed")

    @patch("wfcore.earlyreview.current_policy",return_value=True)
    def test_truncated_report_has_a_lossless_recovery_path(self, _):
        f=self.fixture(early_fixture.EarlyScientificReviewTests)
        f.text("07_manuscript/reconciliation.md","Reconciled.")
        record=er.start(f.project,"executor")
        old=f.text(record["report_destination"],"Truncated reply")
        other=f.text(".wf/review_inbox/E002.md","Previously occupied")
        current=er.start(f.project,"executor",restart=True,why="The review reply was truncated")
        self.assertEqual(current["id"],"E003")
        self.assertEqual(old.read_text(),"Truncated reply")
        self.assertEqual(other.read_text(),"Previously occupied")
        er.attach(f.project,f.report(current))

    def test_input_failure_is_not_a_clean_snapshot(self):
        f = self.fixture(early_fixture.EarlyScientificReviewTests)
        record = er.start(f.project,"executor")
        with patch.object(er, "inputs", side_effect=ValueError("Bad selection")):
            self.assertIn("input_error", er.pending_changes(f.project,record))
        (f.project/"07_manuscript/results.md").unlink()
        self.assertIn("07_manuscript/results.md",er.pending_changes(f.project,record)["review_inputs"]["removed"])

    def test_edited_before_begin_cannot_launder_numeric_changes(self):
        f = self.fixture(section_fixture.SectionWritingTests)
        f.begin()
        f.accept()
        f.state.data["engine_pin"]="1.39.0"
        f.state.save()
        f.path.write_text(section_fixture.TEXT.replace("120 adults","125 adults"),encoding="utf-8")
        self.assertTrue(f.begin()["restored_accepted_baseline"])
        with self.assertRaisesRegex(ValueError, "protected content"):
            f.accept()

    def test_preapproval_runs_actual_checks_but_no_simulated_answer(self):
        f = self.fixture(review_fixture.ReviewRoundTests)
        with patch("wfcore.gates.run_stage",return_value=[Result(False,"revision_rounds_closed","drift")]) as run:
            with self.assertRaisesRegex(ValueError,"revision_rounds_closed"):
                rounds.preapproval(f.project)
        checks = {s["check"] for s in run.call_args.args[3].gate}
        self.assertTrue({"revision_rounds_closed","writing_ready","numbers_have_provenance","reference_provenance"} <= checks)
        self.assertFalse(checks & {"review_round_approved","scientific_master_frozen"})
        self.assertIsNone(f.state.load().decision("manuscript_human_reviewed"))

    def test_actual_copy_is_bound_and_reusable_before_decision(self):
        f = self.fixture(review_fixture.ReviewRoundTests)
        rel = "07_manuscript/full_manuscript.md"
        f.ready()
        folder = reviewexport.export(f.project,"manuscript","",author=True)
        self.assertEqual(reviewexport.export(f.project,"manuscript","",author=True),folder)
        copy = folder/rel
        copy.chmod(stat.S_IWRITE | stat.S_IREAD)
        copy.write_text("Altered reader document.",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Author copy changed"):
            rounds.decide(f.project,"manuscript","no_further_review","我确认这一版")
        self.assertFalse(rounds.latest(f.project,"manuscript").get("user_decision"))
        fresh = reviewexport.export(f.project,"manuscript","Corrected copy after reconciling source",author=True)
        self.assertNotEqual(folder,fresh)
        rounds.decide(f.project,"manuscript","no_further_review","我确认这一版")
        self.assertIsNone(f.state.load().decision("journal_selection_requested"))
        with self.assertRaises(ValueError):
            rounds.restart(f.project,"manuscript","Cannot discard accepted report")

    def test_frozen_s19_alone_cannot_open_a_journal(self):
        f=self.fixture(review_fixture.ReviewRoundTests)
        f.state.data.update(engine_pin="1.39.0")
        f.state.save()
        target={"issn":"0000-0000","journal":"Synthetic","article_type":"test"}
        with patch("wfcore.scientificfreeze.verify",return_value=(True,[],{"review_round_id":"M001"})):
            with self.assertRaisesRegex(ValueError,"only at S20"):
                journalcontext.begin(f.project,target)
        self.assertFalse((f.project/journalcontext.CONTEXT).exists())

    def test_selection_authority_belongs_to_one_frozen_round(self):
        f = self.fixture(review_fixture.ReviewRoundTests)
        f.state.data.update(engine_pin="1.39.0",current="S20_journal")
        f.state.save()
        freeze = {"review_round_id":"M002"}
        for words in (None,"继续","我确认这一版","暂时不要选刊"):
            with self.assertRaises(ValueError):
                journalcontext.selection_request(f.state,freeze,words=words,action="search")
        receipt = journalcontext.selection_request(f.state,freeze,words="请开始寻找候选期刊",action="search")
        self.assertFalse(receipt["submission_authorized"])
        journalcontext.selection_request(f.state.load(),freeze)
        with self.assertRaises(ValueError):
            journalcontext.selection_request(f.state,{"review_round_id":"M003"})


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.state = State(self.project).create("medpaper","1.39.0","S03_protocol")

    def test_hits_do_not_turn_into_verified_citations(self):
        atomic_json(self.project/lr.searchproof.MANIFEST,{"queries":[]})
        with patch.object(lr.searchproof,"searches",return_value=[
                {"ids":["18","25"],"count":2},{"ids":["25","27"],"count":40}]):
            counts=lr.evidence_counts(self.project,{},{"library":2,"main_total":1})
        self.assertEqual(counts["distinct_search_pmids_returned"],3)
        self.assertEqual(counts["truncated_searches"],1)
        self.assertIsNone(counts["local_proof_keys"])
        self.assertEqual(counts["main_document_cited"],1)

    def test_author_and_migrated_floors_are_distinct(self):
        p=self.project
        self.assertEqual(lr.seal_limits(p,{})["floor_origin"]["kind"],"default_signal")
        refs={"library_floor":53}
        self.assertEqual(lr.seal_limits(p,refs)["floor_origin"]["kind"],"project_plan")
        atomic_json(p/lr.LOCK,{"library_floor":53})
        self.assertEqual(lr.seal_limits(p,refs)["floor_origin"]["kind"],"migrated_lock")
        author=p/"00_input/request.md"
        author.parent.mkdir()
        author.write_text("Minimum 53 articles in this evidence pool.",encoding="utf-8")
        refs["floor_source"]={"path":"00_input/request.md","quote":"Minimum 53 articles"}
        sealed = lr.seal_limits(p,refs)
        self.assertEqual(sealed["floor_origin"]["kind"],"author_request")
        atomic_json(p/lr.LOCK,sealed)
        with self.assertRaisesRegex(ValueError,"lower"):
            lr.seal_limits(p,{"library_floor":51})
        author.write_text("Newer words",encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"source changed"):
            lr.limits(p,refs)

    def test_article_download_never_replaces_a_shared_volume(self):
        from pubmed import fulltext
        p=self.project
        name="06_refs/fulltext/article.pdf"
        atomic_json(p/comp.MANIFEST,{"retrievals":[{"citekey":"other","components":[{"fulltext":name}]}]})
        (p/name).write_bytes(b"Shared volume")
        with patch.object(fulltext.eu,"project_root",return_value=p), patch.object(fulltext,"inspect",return_value={"status":"match"}):
            rel=fulltext._save("article.pdf",b"New standalone paper",{})
        self.assertNotEqual(rel,name)
        self.assertEqual((p/name).read_bytes(),b"Shared volume")
        self.assertEqual((p/rel).read_bytes(),b"New standalone paper")

    def test_chapter_retains_failed_single_lookup_and_requires_original_page(self):
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_pdf import PdfPages
        from test_source_access_120 import SourceAccessTests
        from wfcore import refproof
        f=SourceAccessTests("runTest")
        f.setUp()
        self.addCleanup(f.doCleanups)
        p=f.project
        entry={**f.entry,"cache_file":f.cache}
        key=entry["citekey"]
        quote="Both groups were followed for one year."
        atomic_json(p/comp.MANIFEST,{"retrievals":[{"citekey":key,"pmid":"123","access":"external-needed"}]})
        pdf=p/"06_refs/fulltext/volume.pdf"
        with PdfPages(pdf) as doc:
            for text in ("References\n"+entry["title"], entry["title"], quote):
                fig=Figure()
                fig.text(.1,.4,text)
                doc.savefig(fig)
        args=argparse.Namespace(file=pdf,kind="chapter",pages=(2,3),page=3,locator="Page 3, paragraph 1",
             source_url="https://example.org/volume",source_version="test edition",access="oa",
             excerpt=quote,confirmed_by="test reader",identity_note="Chapter title and version checked",
             authorization_note="Synthetic document created by test")
        with self.assertRaisesRegex(ValueError,"metadata discrepancies"):
            comp.register(p,{**entry,"year":"2000"},args)
        identifier=comp.register(p,entry,args)
        self.assertEqual(refproof.readable_source_errors(p,entry),[])
        self.assertFalse(refproof.validate_local_proof(p)[0])
        args.pages=(1,3)
        with self.assertRaisesRegex(ValueError,"opening page"):
            comp.register(p,entry,args)
        args.pages=(2,3)
        args.page=2
        with self.assertRaisesRegex(ValueError,"excerpt"):
            comp.register(p,entry,args)
        record=load(p,comp.MANIFEST)["retrievals"][0]
        self.assertEqual(record["access"],"external-needed")
        item=comp.component(p,entry,record,identifier)
        item["version"]="changed"
        with self.assertRaisesRegex(ValueError,"evidence changed"):
            comp.component(p,entry,record,identifier)
        pdf.write_bytes(b"changed file")
        with self.assertRaisesRegex(ValueError,"exact digest"):
            comp.component(p,entry,load(p,comp.MANIFEST)["retrievals"][0],identifier)

    def rule(self,step):
        return dict(id="range",lower=1.2,lower_closed=True,upper=2.4,upper_closed=False,
                    step=step,missing=None,outputs=["03_analysis/results/a.json","03_analysis/results/b.json"])

    def test_cross_producer_precision_and_missingness(self):
        p=self.project
        for step in (.1,.01):
            rule=self.rule(step)
            plan={"interval_rules":[rule]}
            atomic_json(p/intervals.CONTRACT,plan)
            good=boundary_probes(rule,lambda x: None if x is None else 1.2<=x<2.4)
            data={"environment":{"inputs":{intervals.CONTRACT:_sha256(p/intervals.CONTRACT)}},
                  "boundary_probes":{"range":good}}
            for path in rule["outputs"]:
                atomic_json(p/path,data)
            intervals.check(p,plan,produced=True)
            good[-1]["inside"]=False
            atomic_json(p/path,data)
            with self.assertRaisesRegex(ValueError,"disagrees at None"):
                intervals.check(p,plan,produced=True)
            data["boundary_probes"]["range"]=boundary_probes(rule,lambda x: None if x is None else 1.2<=x<=2.3)
            atomic_json(p/path,data)
            if step==.01:
                with self.assertRaisesRegex(ValueError,"disagrees at 2.39"):
                    intervals.check(p,plan,produced=True)
            else:
                intervals.check(p,plan,produced=True)

    @unittest.skipUnless(shutil.which("Rscript"),"Rscript unavailable")
    def test_real_r_matches_python(self):
        helper = (Path(__file__).parent/"analysis/results.R").resolve().as_posix()
        script = self.project/"synthetic.R"
        script.write_text(f"""source("{helper}")
if (!requireNamespace("jsonlite",quietly=TRUE)) quit(status=42)
rule <- list(step=.01,lower=1.2,upper=2.4)
rows <- boundary_probes(rule, function(x) x>=1.2 && x<2.4)
cat(jsonlite::toJSON(rows,auto_unbox=TRUE,null="null",digits=I(17)))""",encoding="utf-8")
        r=subprocess.run(["Rscript","--vanilla",str(script)],capture_output=True,timeout=45)
        if r.returncode==42:
            self.skipTest("R jsonlite unavailable")
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout),boundary_probes(self.rule(.01),lambda x: None if x is None else 1.2<=x<2.4))


if __name__=="__main__":
    unittest.main()
