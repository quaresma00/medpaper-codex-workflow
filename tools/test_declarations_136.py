"""Current-source statement discovery through actual rendered uploads, no real study data."""
import argparse
import contextlib
import io
import unittest
from unittest.mock import patch

from docx import Document
import test_journal_135 as previous
import test_submission_structure_127 as f
from wfcore import cli, declarations as dec, guidelinerules as gr, journalcontext as jc, registry
from wfcore import submission as sub, submissionlayout as sl
from wfcore.readiness import load

DISCOVERY = "Report funding on the title page."
ACCESS = "A data availability statement is required in the declarations section."
ETHICS = "Ethics approval and the committee name must be stated in Methods."
PORTAL = "Enter author contributions in the submission portal."
NOTE = "Editorial policy on generative AI applies to all submitted articles."
CLAUSES = [DISCOVERY, ACCESS, ETHICS, PORTAL, NOTE]


class Declarations(unittest.TestCase):
    def setUp(self):
        source = previous.GuideDecisions()
        source.setUp()
        self.addCleanup(source.doCleanups)
        self.case, self.project = source.case, source.project
        with patch.object(f, "GUIDE", f.GUIDE + "\n" + "\n".join(CLAUSES)):
            self.req, blind = source.guide("single_blind")
        state = self.case.state.load()
        state.data.update(engine_pin="1.36.0", pipeline_version="1.36.0")
        state.save()
        self.sid = blind["source_id"]
        self.context = jc.current(self.project)
        self.req["word_count"] = {"source":"Synthetic scope","include_sections":["Introduction","Methods","Results","Discussion"]}
        facts = self.case.authors
        facts.update(funding="Supported by the synthetic demonstration fund.",
                     ethics_approval="The Test Committee approved the study.",
                     committee_name="Test Committee", conflicts="No competing interests.",
                     data_availability="Deidentified test records are available from the synthetic registry.",
                     author_contributions="Synthetic Author designed the study.")
        self.case.data(sub.AUTHOR_FACTS,facts)
        self.statements = ("# Declarations and Statements\n\n## Funding\n\n"+facts["funding"]+
                           "\n\n## Data availability\n\n"+facts["data_availability"]+"\n")
        self.case.text(dec.STATEMENTS, self.statements)
        self.case.text(dec.MAIN, f.PAPER.replace("# Methods\n","# Methods\n"+facts["ethics_approval"]+"\n\n")
                       .replace("# References","# Declarations and Statements\n\n## Data availability\n\n"+
                                facts["data_availability"]+"\n\n# References"))
        settings = self.case.target["submission_layout"]
        settings["title_page_statements"] = {"heading":"Declarations","fields":[{"field":"funding","label":"Funding"}]}
        settings["evidence"]["title_page_statements"] = {"status":"required","quote":DISCOVERY,
                    "source_id":self.sid,"locator":"Title page"}
        self.case.data(jc.TARGET,self.case.target)
        for r in self.req["guide_rules"]:
            if r["topic"]=="layout":
                r["check"]["value"]=settings
        self.req["guide_rules"] = [r for r in self.req["guide_rules"] if r["topic"]!="statements"]
        for quote, (key, at, label) in zip(CLAUSES,[
                ("funding","title_page","Funding"),("data_availability","end_matter","Data availability"),
                ("ethics_approval","methods",""),("author_contributions","portal",""),("ai_use","author","")]):
            self.req["guide_rules"].append({"id":key,"topic":"statements","status":"required","source_id":self.sid,
                    "locator":"Test instructions","quote":quote,
                    "check":{"type":"declaration","field":key,"at":at,"label":label}})
        self.req["guide_rules"][-3]["check"]["details"]=["committee_name"]
        self.save()

    def save(self):
        self.case.data(jc.REQUIREMENTS,self.req)

    def test_one_generic_row_does_not_cover_individual_clauses(self):
        self.req["guide_rules"].pop(-4)
        self.save()
        with self.assertRaisesRegex(ValueError,"data_availability"):
            jc.seal(self.project)
        rows = dec.discover(self.project,self.context,field="data_availability")
        self.assertEqual(rows[0]["source_id"],self.sid)
        self.assertIn("required",rows[0]["examples"][0]["context"])

    def test_wrong_quote_wrong_journal_or_unsupported_acknowledgements(self):
        row=self.req["guide_rules"][-4]
        row["quote"]=ETHICS
        self.save()
        with self.assertRaisesRegex(ValueError,"corresponding clause"):
            jc.seal(self.project)
        row.update(quote=ACCESS,source_id="last-journal")
        self.save()
        with self.assertRaises(ValueError):
            jc.seal(self.project)
        row["source_id"]=self.sid
        self.save()
        self.case.target["main_text_headings"]={dec.BODY:"Acknowledgements"}
        self.case.data(jc.TARGET,self.case.target)
        with self.assertRaisesRegex(ValueError,"Acknowledgements"):
            jc.seal(self.project)

    def test_scope_and_missing_details(self):
        self.req["word_count"]["limit"]=3400
        self.save()
        with self.assertRaisesRegex(ValueError,"scope_status"):
            jc.seal(self.project)
        self.req["word_count"]["scope_status"]="ambiguous"
        self.save()
        jc.seal(self.project)
        self.assertFalse(dec.preflight(self.project,self.req,assembled=True))
        del self.case.authors["committee_name"]
        self.case.data(sub.AUTHOR_FACTS,self.case.authors)
        self.assertIn("committee_name",str(dec.preflight(self.project,self.req)))
        self.case.text(dec.STATEMENTS,self.statements.replace("## Funding","## Empty"))
        self.assertIn("Funding",str(dec.preflight(self.project,self.req)))

    def test_cannot_silently_waive_or_delegate_an_ordinary_rule(self):
        row = self.req["guide_rules"][-4]
        row.update(status="unspecified",reason="The article type and methods were checked and found to be in scope.")
        self.save()
        with self.assertRaisesRegex(ValueError,"applicability"):
            jc.seal(self.project)
        row["status"]="required"
        row["check"]["at"]="author"
        self.save()
        with self.assertRaisesRegex(ValueError,"defer"):
            jc.seal(self.project)

    def test_actual_outputs_portal_and_declarations(self):
        jc.seal(self.project)
        output = self.case.successful()
        self.case.preview(output,"DeclarationSample.docx")
        self.case.data(sub.MANIFEST,{"items":[{"file":output.relative_to(self.project).as_posix(),"role":"manuscript"}]})
        payload = sub.build_portal(self.project)
        self.assertEqual(payload["portal_declarations"],{"author_contributions":self.case.authors["author_contributions"]})
        results={r["rule_id"]:r for r in gr.measure(self.project,{})}
        for name in ("funding","data_availability","ethics_approval"):
            self.assertEqual(results[name]["status"],"PASS",results[name])
        for name in ("ai_use","author_contributions"):
            self.assertEqual(results[name]["status"],"PENDING")
        doc=Document(output)
        self.assertTrue(any(p.text.startswith("Funding: Supported") and p.runs[0].bold for p in doc.paragraphs))
        data=next(p for p in doc.paragraphs if p.text=="Data availability")
        self.assertNotEqual(data.style.name,"SectionHeading")
        para=next(p for p in doc.paragraphs if "Deidentified" in p.text)
        text=para.text
        para.text="Unavailable."
        doc.add_paragraph(text)
        doc.save(output)
        result=next(r for r in gr.measure(self.project,{}) if r["rule_id"]=="data_availability")
        self.assertEqual(result["status"],"FAIL")

    def test_wrong_chapter_or_missing_source_and_duplicates_fail_before_build(self):
        original=(self.project/dec.MAIN).read_text(encoding="utf-8")
        self.case.text(dec.MAIN, original.replace("# Declarations and Statements","# Other"))
        self.assertIn("data_availability",str(dec.preflight(self.project,self.req,assembled=True)))
        self.case.text(dec.MAIN,original)
        self.case.text(dec.STATEMENTS,self.statements+self.statements)
        self.assertIn("data_availability",str(dec.preflight(self.project,self.req)))
        self.assertNotIn("ai_use",str(dec.preflight(self.project,self.req)))

    def test_final_word_enforces_reference_limit_even_without_a_limit_row(self):
        self.req.setdefault("limits",{})["references"] = {"value":1,"status":"required","source":"Synthetic reference limit"}
        self.save()
        jc.seal(self.project)
        output = self.case.successful()
        self.case.data(sub.MANIFEST,{"items":[{"file":output.relative_to(self.project).as_posix(),"role":"manuscript"}]})
        sub.build_portal(self.project)
        doc = Document(output)
        next(p for p in doc.paragraphs if p.text=="References")._p.addnext(doc.add_paragraph("2. Second example.")._p)
        doc.save(output)
        with self.assertRaisesRegex(ValueError,"references: 2 exceeds"):
            sub.build_portal(self.project)

    def test_completion_does_not_repeat_or_claim_submission(self):
        jc.seal(self.project)
        state = self.case.state.load()
        state.data["current"]="S25_submission_audit"
        state.complete(state.current,None)
        state.data["last_check"]={"stage":"S19_human_review","failures":["historical diagnostic"]}
        state.save()
        out=io.StringIO()
        with patch.object(cli,"_load",return_value=(registry.load(),state,self.project)), \
             patch.object(cli.gates,"run_stage",side_effect=AssertionError("unexpected replay")),contextlib.redirect_stdout(out):
            args=argparse.Namespace(json=False)
            cli.cmd_status(args)
            cli.cmd_handoff(args)
            cli.cmd_advance(args)
        self.assertNotIn("historical diagnostic",out.getvalue())
        self.assertNotIn("run advance",out.getvalue())
        self.assertIn("No external submission certified",out.getvalue())
        self.assertIn("author only",out.getvalue())


class Bounds(unittest.TestCase):
    def test_grant_and_approval_ids_are_not_partial_matches(self):
        rule = {"field":"funding", "details":["grant"]}
        facts = {"funding":"Supported by test grants AB-123 and 124.", "grant":["AB-123","124"]}
        self.assertEqual(dec._fact(facts, rule), facts["funding"])
        for bad in ("AB-12", "123", "24", "12"):
            with self.assertRaisesRegex(ValueError,"grant"):
                dec._fact({**facts, "grant":bad}, rule)

    def test_consent_alias_does_not_duplicate_or_lose_confirmed_text(self):
        spec = {"fields":[{"field":"consent_to_participate","label":"Consent to participate"}]}
        facts = {"informed_consent":"Informed consent: Example text."}
        self.assertEqual(sl._statement_blocks(spec, facts), [("Consent to participate: Example text.",False)])
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            sl._statement_blocks(spec, {**facts,"consent_to_participate":"Other text."})
        spec["fields"].append({"field":"informed_consent","label":"Informed consent"})
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            sl._statement_blocks(spec, facts)

    def test_ambiguous_count(self):
        rule={"scope_status":"ambiguous","include_sections":["Results"]}
        caps={"main":{"status":"required","value":10}}
        with self.assertRaisesRegex(ValueError,"straddles"):
            sub.scope_totals(rule,{"Results":8},12,caps)
        rule["broad_exclude_sections"]=["Tables"]
        self.assertEqual(sub.scope_totals(rule,{"Results":8,"Tables":5},15,caps),(8,10))
        rule["broad_exclude_sections"]=["Results"]
        with self.assertRaises(ValueError):
            sub.scope_totals(rule,{"Results":8},12,caps)

    def test_order_and_empty_heading(self):
        doc = Document()
        doc.add_heading("Declarations and Statements", level=1)
        doc.add_heading("References", level=1)
        with self.assertRaisesRegex(ValueError,"Empty declaration"):
            sl.declaration_hierarchy(doc,{}, "manuscript")
        seen={}
        dec._check_order(seen,{"at":"end_matter","order":1},4)
        with self.assertRaisesRegex(ValueError,"order"):
            dec._check_order(seen,{"at":"end_matter","order":2},1)

    def test_only_confirmed_absence_of_conflicts_can_be_rephrased(self):
        label = "Competing interests"
        approved = "The authors declare no competing interests."
        source = "## Competing interests\n\nNone declared."
        self.assertEqual(sl._matched_statement(source, "conflicts", label, approved), "None declared.")
        dec._contains(source, {"field":"conflicts","label":label}, approved)
        for bad in ("None declared except one author.", "The authors report a financial conflict."):
            with self.assertRaises(ValueError):
                dec._contains(source.replace("None declared.", bad), {"field":"conflicts","label":label}, approved)
        with self.assertRaises(ValueError):
            dec._contains(source, {"field":"funding","label":label}, approved)
        doc=Document()
        for level, name in [(1,"Declarations and Statements"),(2,"Acknowledgements"),(2,"Funding")]:
            doc.add_heading(name,level=level)
        doc.add_paragraph("No external funding.")
        with self.assertRaisesRegex(ValueError,"Empty declaration"):
            sl.declaration_hierarchy(doc,{}, "manuscript")


if __name__=="__main__":
    unittest.main(verbosity=2)
