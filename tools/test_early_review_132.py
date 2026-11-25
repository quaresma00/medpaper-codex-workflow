"""Synthetic dependencies and scoped presentation repair, never publication evidence."""
import json
import contextlib
import copy
import io
import sys
import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch

import test_early_benchmark_128 as early_fixture
from wfcore import earlyreview as er
from wfcore.determinism import receipt
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json,load


class EarlyReview132Tests(unittest.TestCase):
    def setUp(self):
        self.base=early_fixture.EarlyScientificReviewTests("runTest");self.base.setUp();self.addCleanup(self.base.doCleanups)
        self.project=self.base.project
        self.base.text("05_figures/legends.md","Synthetic display of the existing clinical comparison with technical labels.")

    def declared(self):
        self.base.text("03_analysis/code/helpers.R","synthetic helper")
        self.base.text("01_protocol/model_settings.json",'{"covariates":["synthetic"]}')
        self.base.text("02_data/raw/private.txt","Synthetic private input; never a reviewer reading assignment.")
        atomic_json(self.project/"01_protocol/study_facts.json",{"result_sources":["03_analysis/results/main.json"]})
        atomic_json(self.project/"03_analysis/results/main.json",{"synthetic_estimate":2.5,"environment":{
            "writer":"medpaper-results-v1","script":"03_analysis/code/analyse.R",
            "script_sha256":_sha256(self.project/"03_analysis/code/analyse.R"),
            "inputs":{rel:_sha256(self.project/rel) for rel in ("03_analysis/code/helpers.R","01_protocol/model_settings.json","02_data/raw/private.txt")}}})

    def reviewed(self,objective=False):
        record=er.start(self.project,"/root");path=self.base.report(record)
        if objective:
            text=path.read_text(encoding="utf-8")
            metadata=er.report_evidence(text,record)
            finding={"id":"P1","section":"Figures and tables","text":"The legend uses a technical label that needs its existing clinical meaning explained.",
                     "locator":"Figure 1 legend","category":"objective","affects_science":False}
            metadata["findings"]=[finding];metadata["section_verdicts"]["Figures and tables"]="findings_listed"
            text=text[:text.index("```json")].replace("## Figures and tables\n\n","## Figures and tables\n\n[finding:P1] Explain this clinical label. ")
            path.write_text(text+"```json\n"+json.dumps(metadata)+"\n```\n",encoding="utf-8")
        er.attach(self.project,path)
        return load(self.project,er.RECORD)

    def correction(self,record,round_id="R001",new_text=None):
        rel="05_figures/legends.md";before=er.inputs(self.project)
        self.base.text(rel,new_text or "Clinical display description of the same synthetic comparison, with concise understandable labels.")
        current=er.inputs(self.project)
        review={"files":{rel:current[rel]},"baseline":{rel:before[rel]},"verdict":"UNCHANGED_SCIENCE"}
        for key in ("population_comparison","endpoints_time_units","direction_negation_uncertainty","methods_claims","rendered_displays"):
            review[key]="Synthetic actual-reading fixture: the existing clinical population, contrast, uncertainty and units were preserved."
        proof={"round_id":round_id,"status":"complete","completed_at":datetime.now(timezone.utc).isoformat(),"baseline":before,
               "items":[{"change_type":"wording","changed_files":[receipt(self.project/rel,rel)]}],
               "validation":{"ok":True,"results":[{"check":"synthetic_scoped_check","ok":True}],"artifact_hashes":current},"meaning_review":review}
        atomic_json(self.project/f".wf/revisions/{round_id}.json",proof)
        return {"P1":{"status":"fixed","reason":"Replaced the technical legend wording with the same clinically accurate explanation.","files":[rel]}}

    def test_declared_producers_helpers_and_configs_exclude_unrelated_experiments(self):
        self.declared();self.base.text("03_analysis/code/scratch.R","unrelated exploratory code")
        self.base.text("03_analysis/results/unused.json",'{"unused":true}')
        record=self.reviewed()
        self.assertEqual(record["input_schema"],"declared-results-v2")
        for rel in ("03_analysis/code/analyse.R","03_analysis/code/helpers.R","01_protocol/model_settings.json"):
            self.assertIn(rel,record["reviewed_artifacts"])
        for rel in ("03_analysis/code/scratch.R","03_analysis/results/unused.json","02_data/raw/private.txt"):
            self.assertNotIn(rel,record["reviewed_artifacts"])
        self.base.text("03_analysis/code/scratch.R","changed unrelated exploration")
        self.assertEqual(er.verify(self.project),[])

    def test_actual_helper_or_setting_changes_stale_review(self):
        for rel in ("03_analysis/code/helpers.R","01_protocol/model_settings.json","03_analysis/code/analyse.R"):
            with self.subTest(rel=rel):
                if (self.project/er.RECORD).exists(): (self.project/er.RECORD).unlink()
                self.declared();self.reviewed();self.base.text(rel,"changed actual dependency")
                self.assertIn(rel," ".join(er.verify(self.project)))

    def test_incomplete_and_historical_provenance_remain_directory_bound(self):
        record=self.reviewed();self.assertEqual(record["input_schema"],"legacy-directory-v1")
        record.pop("input_schema");atomic_json(self.project/er.RECORD,record)
        self.base.text("03_analysis/code/unmapped_helper.R","an undeclared helper cannot be assumed irrelevant")
        self.assertIn("unmapped_helper.R"," ".join(er.verify(self.project)))

    def test_declared_provenance_cannot_disappear_after_review(self):
        self.declared();self.reviewed()
        atomic_json(self.project/"01_protocol/study_facts.json",{})
        self.assertIn("provenance is incomplete"," ".join(er.verify(self.project)))

    def test_scientific_go_can_have_pending_ordinary_presentation_finding(self):
        record=self.reviewed(objective=True)
        self.assertIn("presentation findings"," ".join(er.verify(self.project)))
        resolutions=self.correction(record)
        result=er.resolve(self.project,"R001",resolutions=resolutions)
        self.assertEqual(result["id"],record["id"])
        self.assertEqual(result["report"],record["report"])
        self.assertEqual(er.verify(self.project),[])
        self.assertEqual(er.start(self.project,"/root")["id"],record["id"])

    def test_repeated_presentation_fixes_keep_original_independent_report(self):
        record=self.reviewed(objective=True);resolutions=self.correction(record)
        er.resolve(self.project,"R001",resolutions=resolutions)
        self.correction(record,"R002","An understandable clinical legend for this same synthetic comparison and its uncertainty.")
        current=er.resolve(self.project,"R002")
        self.assertEqual(len(current["presentation_corrections"]),2)
        self.assertEqual(current["report"],record["report"])
        self.assertEqual(er.verify(self.project),[])

    def test_boolean_without_actual_scoped_receipts_cannot_close(self):
        record=self.reviewed(objective=True);resolutions=self.correction(record)
        proof=load(self.project,".wf/revisions/R001.json");proof["items"][0]["changed_files"]=[]
        atomic_json(self.project/".wf/revisions/R001.json",proof)
        with self.assertRaisesRegex(ValueError,"receipts"): er.resolve(self.project,"R001",resolutions=resolutions)

    def test_semantic_legend_edit_requires_actual_meaning_reading(self):
        record=self.reviewed(objective=True);resolutions=self.correction(record)
        proof=load(self.project,".wf/revisions/R001.json");proof.pop("meaning_review")
        atomic_json(self.project/".wf/revisions/R001.json",proof)
        with self.assertRaisesRegex(ValueError,"meaning review"): er.resolve(self.project,"R001",resolutions=resolutions)

    def test_scientific_number_change_cannot_use_presentation_closure(self):
        record=self.reviewed(objective=True);resolutions=self.correction(record,new_text="The synthetic estimate is now 3.5 rather than the existing value.")
        with self.assertRaisesRegex(ValueError,"Scientific/uncertain"): er.resolve(self.project,"R001",resolutions=resolutions)

    def test_completed_proof_and_final_files_cannot_drift(self):
        record=self.reviewed(objective=True);resolutions=self.correction(record)
        er.resolve(self.project,"R001",resolutions=resolutions)
        path=self.project/".wf/revisions/R001.json";path.write_text(path.read_text()+"\n",encoding="utf-8")
        self.assertIn("proof is missing/changed"," ".join(er.verify(self.project)))

    def test_numeric_category_cannot_claim_non_scientific_go(self):
        record=er.start(self.project,"/root");path=self.base.report(record,"REVISE")
        text=path.read_text(encoding="utf-8").replace('"verdict": "REVISE"','"verdict": "GO"').replace('"category": "objective"','"category": "numbers"').replace('"affects_science": true','"affects_science": false')
        with self.assertRaisesRegex(ValueError,"GO cannot conceal"): er.report_evidence(text,record)

    def test_unbound_resolution_flag_cannot_replace_completed_correction(self):
        record=self.reviewed(objective=True)
        record["resolved_findings"]={"P1":{"status":"fixed"}}
        atomic_json(self.project/er.RECORD,record)
        self.assertIn("not a typed PASS"," ".join(er.verify(self.project)))

    def test_second_precision_completed_round_does_not_predate_same_second_review(self):
        record=self.reviewed(objective=True);resolutions=self.correction(record)
        record["prepared_at"]=datetime.fromisoformat(record["prepared_at"]).replace(microsecond=999999).isoformat()
        atomic_json(self.project/er.RECORD,record)
        proof=load(self.project,".wf/revisions/R001.json")
        second=datetime.fromisoformat(record["prepared_at"]).replace(microsecond=0)
        proof["completed_at"]=second.isoformat()
        atomic_json(self.project/".wf/revisions/R001.json",proof)
        er.resolve(self.project,"R001",resolutions=resolutions)
        self.assertEqual(er.verify(self.project),[])

    def test_correction_in_previous_second_still_rejected(self):
        record=self.reviewed(objective=True);resolutions=self.correction(record)
        proof=load(self.project,".wf/revisions/R001.json")
        proof["completed_at"]=(datetime.fromisoformat(record["prepared_at"]).replace(microsecond=0)-timedelta(seconds=1)).isoformat()
        atomic_json(self.project/".wf/revisions/R001.json",proof)
        with self.assertRaisesRegex(ValueError,"predates"): er.resolve(self.project,"R001",resolutions=resolutions)

    def test_actual_rework_lifecycle_closes_before_early_presentation_resolution(self):
        """Exercise real CLI handlers/validators/receipts, not hand-written proof fields."""
        import rework
        from wfcore import registry,revision
        from wfcore.state import State
        rel="05_figures/legends.md"
        self.base.text(rel,"# Figure 1\n\nSynthetic display of the existing clinical comparison with technical labels.")
        atomic_json(self.project/"07_manuscript/claim_bindings.json",{"schema_version":1,"claims":[]})
        record=self.reviewed(objective=True)
        original_hash=record["reviewed_artifacts"][rel]
        pipe=copy.deepcopy(registry.load())
        # Synthetic publication inputs cannot satisfy a real study's content gates.
        # Use the real Markdown validator for this isolated owner contract; keep
        # actual dependency/stage planning and the S12 early-review gate untouched.
        for sid in ("S07_artifacts","S11_figures"):
            pipe.stage(sid).gate=[{"check":"md_sections","path":rel,"headings":["Figure 1"]}]
        self.assertIn("early_original_article_review",[g["check"] for g in pipe.stage(er.OWNER).gate])
        plan=self.project/"temp/correction.json"
        atomic_json(plan,{"feedback_verbatim":"Apply the specified clinical label explanation while keeping the approved scientific comparison unchanged.",
            "interpretation":"Improve the reader-facing legend wording in place; retain the actual population, comparison, uncertainty and all analyses.",
            "items":[{"kind":"artifact-plan-or-legend","change_type":"wording","request":"Explain the existing clinical comparison in its figure legend.",
                "affected_sources":[rel],"acceptance_criteria":["The Figure 1 heading remains present","Only the legend explanation changes"]}]})

        def command(*args):
            stdout,stderr=io.StringIO(),io.StringIO()
            with patch.object(sys,"argv",["rework.py",*args,"--project",str(self.project)]), \
                 patch.object(registry,"load",return_value=pipe),contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
                code=rework.main()
            return code,stdout.getvalue()+stderr.getvalue()

        self.assertEqual(command("batch","--plan",str(plan))[0],0)
        self.assertEqual(revision.active(self.project)["status"],"collecting")
        code,output=command("seal","--why","Apply this complete and specific legend wording correction now.")
        self.assertEqual(code,0,output)
        opened=revision.active(self.project)
        self.assertEqual(State(self.project).load().current,er.OWNER)
        self.assertEqual(set(opened["validation_stages"]),{"S07_artifacts","S11_figures"})
        self.assertNotIn("07_manuscript/claim_bindings.json",opened["rebuild_files"])
        self.assertFalse(any(row["spec"]["check"]=="early_original_article_review" for row in opened["checks"]))

        self.base.text(rel,"Clinical display explanation without its required figure heading.")
        code,output=command("check")
        self.assertEqual(code,2,output)
        self.assertIn("lacks heading",output)
        code,output=command("close","--summary","This deliberately incomplete fixture must not close before its actual required structural check passes.")
        self.assertEqual(code,2,output)

        final="# Figure 1\n\nClinical display description of the same synthetic comparison, with concise understandable labels."
        self.base.text(rel,final)
        meaning={"files":{rel:_sha256(self.project/rel)},"baseline":{rel:original_hash},"verdict":"UNCHANGED_SCIENCE"}
        for key in ("population_comparison","endpoints_time_units","direction_negation_uncertainty","methods_claims","rendered_displays"):
            meaning[key]="Read both synthetic legend versions: the clinical comparison and display identity are unchanged; only the label explanation was clarified."
        meaning_path=self.project/"temp/meaning.json";atomic_json(meaning_path,meaning)
        code,output=command("check","--meaning-review",str(meaning_path))
        self.assertEqual(code,0,output)
        code,output=command("mark","--item",opened["items"][0]["id"],"--changed-file",rel,
            "--validated-by","Read the exact old/new synthetic legend; its heading and clinical comparison are preserved.",
            "--summary","Clarified the existing legend explanation and read its final clinical wording against the original source.")
        self.assertEqual(code,0,output)
        code,output=command("close","--summary","Completed the requested legend clarification with real scoped structure checks and actual before/after source reading.")
        self.assertEqual(code,0,output)
        self.assertIsNone(revision.active(self.project))
        proof=load(self.project,f".wf/revisions/{opened['round_id']}.json")
        self.assertEqual(proof["status"],"complete")
        self.assertTrue(proof["validation"]["ok"])
        self.assertTrue(any(row["check"]=="md_sections" and row["ok"] for row in proof["validation"]["results"]))
        self.assertEqual(proof["items"][0]["changed_files"][0]["sha256"],_sha256(self.project/rel))
        resolved=er.resolve(self.project,opened["round_id"],resolutions={"P1":{"status":"fixed",
            "reason":"Replaced the technical label explanation with the same clinically accurate meaning.","files":[rel]}})
        self.assertEqual(resolved["report"],record["report"])
        self.assertEqual(er.verify(self.project),[])
        self.assertEqual(State(self.project).load().current,er.OWNER)

    def test_materialized_early_revisions_keep_real_result_and_display_owners(self):
        from wfcore import registry,revision
        pipe=registry.load()
        atomic_json(self.project/"07_manuscript/claim_bindings.json",{"schema_version":1,"claims":[]})
        self.base.text("04_tables/Table1.xlsx","Synthetic table source placeholder, never an actual workbook.")
        self.base.text("04_tables/code/build_tables.py","# Synthetic declared table producer")
        self.base.text("05_figures/code/Figure1.R","# Synthetic declared figure producer")
        atomic_json(self.project/"04_tables/manifest.json",{"tables":[{"file":"04_tables/Table1.xlsx","script":"04_tables/code/build_tables.py"}]})
        plan=load(self.project,"01_protocol/artifact_plan.json")
        plan["main_figures"][0]["script"]="05_figures/code/Figure1.R"
        atomic_json(self.project/"01_protocol/artifact_plan.json",plan)
        cases=[("results-wording","S09_results","07_manuscript/results.md","07_manuscript/claim_bindings.json"),
               ("tables","S10_tables","04_tables/code/build_tables.py","04_tables/Table1.xlsx"),
               ("figures","S11_figures","05_figures/code/Figure1.R","05_figures/out/Figure1.svg")]
        for kind,owner,source,consumer in cases:
            with self.subTest(source=source):
                row={"schema_version":2,"round_id":"R001","status":"active","review_stage":er.OWNER,
                     "baseline":revision.snapshot(self.project),"items":[{"kind":kind,"change_type":"wording",
                         "owning_stage":owner,"affected_sources":[source]}]}
                revision.plan_scope(self.project,pipe,row)
                self.assertIn(owner,row["validation_stages"])
                self.assertIn(source,row["rebuild_files"])
                self.assertIn(consumer,row["rebuild_files"])
                self.assertNotIn("S17_assemble",row["validation_stages"])
                self.assertNotIn("07_manuscript/abstract.md",row["rebuild_files"])


if __name__=="__main__": unittest.main()
