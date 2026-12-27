"""Synthetic intake, journal switch and author decision regressions."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import test_quality_114 as fixtures
from wfcore import studypolicy as policy, journalcontext as jc, submission
from wfcore.readiness import load


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.QualityTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.project = self.f.project
        self.f.state.data["current"] = "S03_protocol"
        self.f.state.save()
        self.source = self.f.public_context()

    def sources(self, *rows):
        idea = load(self.project, policy.CONTEXT)
        idea["research_context"]["sources"] = list(rows)
        self.f.data(policy.CONTEXT, idea)

    def command(self, *flags):
        proc = subprocess.run([sys.executable, str(Path(__file__).with_name("study_policy.py")),
                               "--project", str(self.project), *flags], timeout=20,
                              capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8":"1"})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def journal(self, *rules):
        self.f.state.data["current"] = "S21_authors"
        self.f.state.save()
        self.f.data(jc.REQUIREMENTS, {"guide_rules": list(rules)})

    @staticmethod
    def rule(field, scope="author_institution", status="required"):
        return {"topic":"statements", "status":status, "evidence_note":"Synthetic author-side requirement.",
                "check":{"type":"declaration", "field":field, "fact_scope":scope, "at":"methods"}}

    def test_public_cli_no_prompts_or_invented_waivers_at_either_gate(self):
        for kind in ("anonymous", "deidentified"):
            self.sources(dict(self.source, identifiability=kind))
            self.assertEqual(self.command("--questions"), [])
            self.assertFalse(self.command()["specific_unresolved"])
            self.assertTrue(self.f.ctx("study_governance").ok)
        self.journal()
        self.command("--apply")
        facts = load(self.project, submission.AUTHOR_FACTS)
        self.assertEqual(set(facts), {"data_availability"})
        self.assertTrue(self.f.ctx("study_governance", "S21_authors").ok)
        keys = next(g["keys"] for g in self.f.pipe.stage("S21_authors").gate if g["check"] == "json_keys")
        self.assertNotIn("ethics_approval", keys)
        facts.update({k:"Synthetic" for k in keys})
        result = submission.administrative_facts(self.project, {}, facts)
        self.assertNotIn("ethics_approval", result)
        consent = self.rule("consent_to_participate", "source_collection")
        with self.assertRaisesRegex(ValueError, "consent"):
            submission.administrative_facts(self.project, {"guide_rules":[consent]}, facts)
        facts["informed_consent"] = "The original survey reports consent."
        self.assertEqual(submission.administrative_facts(self.project, {"guide_rules":[consent]}, facts)
                         ["informed_consent"], facts["informed_consent"])

    def test_public_access_alone_or_lost_evidence_does_not_authorize_proceeding(self):
        for changes in ({"identifiability":"unknown"}, {"policy_evidence":[]}):
            self.sources(dict(self.source, **changes))
            result = policy.assess(self.project)
            self.assertTrue(result["unresolved"])
            self.assertFalse(result["questions"])
        self.sources(dict(self.source, identifiability="identifiable"))
        self.assertEqual(len(policy.assess(self.project)["questions"]), 2)

    def test_mixed_sources_ask_clinical_only_then_one_specific_public_question(self):
        self.sources(self.source, dict(self.source, name="Clinical", type="existing_records", identifiability="coded"))
        questions = self.command("--questions")
        self.assertEqual([(q["source"], q["field"]) for q in questions],
                         [("Clinical", "ethics"), ("Clinical", "consent")])
        policy.save(self.project, {questions[0]["key"]:{"ethics":"approved", "consent":"waived"}})
        self.assertTrue(policy.declarations(self.project)["ethics_approval"].startswith("Clinical:"))
        self.journal(self.rule("ethics_approval"), self.rule("informed_consent", "source_collection"))
        questions = self.command("--questions")
        self.assertEqual([(q["source"],q["field"]) for q in questions], [(self.source["name"],"ethics")])
        policy.save(self.project, {questions[0]["key"]:{"ethics":"not_required"}})
        self.assertEqual(self.command("--questions"), [])
        self.assertIn("Clinical:", policy.declarations(self.project)["ethics_approval"])
        self.assertTrue(self.f.ctx("study_governance").ok)

    def test_journal_switch_scopes_and_reuses_actual_answers(self):
        obsolete = dict(self.rule("ethics_approval"), superseded_by="new")
        self.journal(obsolete, self.rule("ethics_approval","secondary_use"),
                     self.rule("consent_for_publication"), self.rule("informed_consent",status="recommended"))
        self.assertEqual(self.command("--questions"), [])
        self.journal(self.rule("consent_to_participate"))
        question, = self.command("--questions")
        self.assertEqual(question["field"], "consent")
        policy.save(self.project, {question["key"]:{"consent":"not_required"}})
        self.assertIn("informed_consent", policy.declarations(self.project))
        self.journal()
        self.assertNotIn("informed_consent", policy.declarations(self.project))
        self.journal(self.rule("informed_consent"))
        self.assertEqual(self.command("--questions"), [])
        self.sources(dict(self.source, version="new"))
        self.assertEqual(len(self.command("--questions")), 1)

    def test_unsealed_or_changed_guide_cannot_trigger_questions(self):
        self.journal(self.rule("ethics_approval"))
        target = {"journal":"Test", "issn":"1234-1234", "article_type":"Original"}
        self.f.data(jc.TARGET,target)
        self.f.data(jc.CONTEXT,{"identity":jc.identity(target), "seal":{"configs":{jc.REQUIREMENTS:"obsolete"}}})
        with self.assertRaisesRegex(ValueError,"Seal"):
            policy.assess(self.project)

    def test_scoped_author_change_can_save_only_its_decision_and_dependants(self):
        from wfcore import revision
        batch = {"review_stage":"S24_package_human_review", "baseline":{},
                 "items":[{"kind":"title-page-or-statements", "change_type":"administrative",
                           "owning_stage":"S21_authors","affected_sources":[submission.AUTHOR_FACTS]}]}
        revision.plan_scope(self.project, self.f.pipe, batch)
        self.assertIn(policy.REPORT, batch["allowed_files"])
        self.assertNotIn(policy.CONTEXT, batch["allowed_files"])
        self.assertNotIn("S03_protocol", batch["validation_stages"])
        batch["items"][0]["affected_sources"] = ["08_submission/integration/title_page.md"]
        revision.plan_scope(self.project, self.f.pipe, batch)
        self.assertNotIn(policy.REPORT, batch["allowed_files"])


if __name__ == "__main__":
    unittest.main()
