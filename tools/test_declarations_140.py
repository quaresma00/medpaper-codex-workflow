"""Synthetic, current-journal clauses and final Word files. No study files or network."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from docx import Document

import test_declarations_136 as fixtures
from wfcore import declarations as dec, guidelinerules as gr, journalcontext as jc
from wfcore import submission as sub, submissionlayout as sl


class Destinations(unittest.TestCase):
    def setUp(self):
        f = self.f = fixtures.Declarations()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.case, self.project, self.req = f.case, f.project, f.req
        f.context["declaration_schema"] = 2
        self.case.data(jc.CONTEXT, f.context)
        self.funding, self.data, self.ethics, self.contributions, _ = dec.items(f.req)
        for row in dec.items(f.req):
            if row["check"]["at"] != "author":
                row["check"]["placement_basis"] = "guide_required"
        self.ethics["check"]["fact_scope"] = "source_collection"
        self.main = (self.project / dec.MAIN).read_text(encoding="utf-8")
        self.facts = self.case.authors
        self.flat = self.main.replace("# Declarations and Statements\n\n## Data availability", "# Data availability")
        f.save()

    def build(self):
        self.f.save()
        jc.seal(self.project)
        self.assertEqual(dec.preflight(self.project, self.req, assembled=True), [])
        output = self.case.successful()
        self.case.data(sub.MANIFEST, {"items":[{"file":output.relative_to(self.project).as_posix(),"role":"manuscript"}]})
        return output

    def test_real_flat_word_and_author_summary(self):
        self.case.text(dec.MAIN, self.flat)
        output = self.build()
        result = {r["rule_id"]:r for r in gr.measure(self.project,{})}
        self.assertEqual(result["data_availability"]["status"],"PASS",result["data_availability"])
        self.assertNotIn("declaration_inventory", result, result.get("declaration_inventory"))
        table = dec.summary(self.project)
        for token in (output.name, "首页", "方法", "文末", "待系统核实", "指南指定"):
            self.assertIn(token,table)
        doc = Document(output)
        fact = next(p for p in doc.paragraphs if "Deidentified" in p.text)
        extra = doc.add_paragraph("Additional, contradictory account.")
        fact._p.addnext(extra._p)
        doc.save(output)
        with self.assertRaisesRegex(ValueError,"unconfirmed text"):
            dec.final(self.project,self.data,{})
        extra._p.getparent().remove(extra._p)
        fact.text = "Removed."
        doc.save(output)
        self.assertIn("未核实", dec.summary(self.project))

    def test_elected_item_without_source_or_final_fails(self):
        row = deepcopy(self.data)
        row.update(id="extra", status="unspecified", quote=fixtures.DISCOVERY,
                   reason="All applicable current editorial policies were checked. No specific heading was mandated.")
        row["check"].update(field="conflicts", at="end_matter", label="Competing interests",
                            placement_basis="editorial",included=True)
        self.req["guide_rules"].append(row)
        self.assertIn("extra",str(dec.preflight(self.project,self.req)))
        self.case.text(dec.STATEMENTS,self.f.statements+"\n## Competing interests\n\n"+self.facts["conflicts"])
        self.case.text(dec.MAIN,self.flat.replace("# References","# Competing interests\n\n"+self.facts["conflicts"]+"\n\n# References"))
        output = self.build()
        self.assertIn("编辑选择",dec.summary(self.project))
        doc = Document(output)
        next(p for p in doc.paragraphs if p.text == self.facts["conflicts"]).text = "Contradictory statement."
        doc.save(output)
        checked = {r["rule_id"]:r for r in gr.measure(self.project,{})}
        self.assertEqual(checked["extra"]["status"],"FAIL")
        row["check"]["included"] = False
        self.assertIn("unassessed conflicts",str(dec.preflight(self.project,self.req,assembled=True)))

    def test_requirement_evidence_and_fact_scopes(self):
        for row, phrase in ((self.data,"placement_basis"), (self.ethics,"fact_scope")):
            old = row["check"].pop(phrase)
            self.assertIn(phrase,str(dec.validate(self.project,self.f.context,self.req)))
            row["check"][phrase] = old
        self.data["quote"] = "Data availability is required for clinical trial reports."
        self.data["check"]["placement_basis"] = "editorial"
        self.data["reason"] = "The journal gives no compulsory position."
        self.assertIn("trial data sharing",str(dec.validate(self.project,self.f.context,self.req)))
        self.data["evidence_note"] = "Trial clause checked separately for this design."
        self.data["check"].update(placement_basis="guide_required", exact_wording="Unsourced wording")
        self.assertIn("location",str(dec.validate(self.project,self.f.context,self.req)))
        self.data["check"]["placement_basis"] = "editorial"
        self.assertIn("exact_wording",str(dec.validate(self.project,self.f.context,self.req)))
        self.ethics["check"].update(field="informed_consent")
        self.ethics.update(quote="Consent for publication is mandatory in Methods.")
        self.assertIn("Publication permission",str(dec.validate(self.project,self.f.context,self.req)))

    def test_required_parent_and_both_locations_of_same_fact(self):
        self.data["check"].update(group_heading="Declarations",order=2)
        row = deepcopy(self.ethics)
        row.update(id="ethics_again")
        row["check"].update(at="end_matter",label="Ethics approval",order=1)
        self.req["guide_rules"].append(row)
        self.f.save()
        self.case.text(dec.STATEMENTS, self.f.statements+"\n## Ethics approval\n\n"+self.facts["ethics_approval"])
        self.assertIn("required declaration group",str(dec.preflight(self.project,self.req,assembled=True)))
        main = self.main.replace("# Declarations and Statements","# Declarations\n\n## Ethics approval\n\n"+self.facts["ethics_approval"])
        self.case.text(dec.MAIN,main)
        self.assertEqual(dec.preflight(self.project,self.req,assembled=True),[])
        output = self.save_main(main)
        for current in (self.ethics, row, self.data):
            dec.final(self.project,current,{})
        for variant, victim in [(main.replace("# Declarations"," # Other"), row),
                                (main.replace(self.facts["ethics_approval"],"",1), self.ethics),
                                (main.replace("## Ethics approval","## Absent"),row)]:
            self.save_main(variant)
            with self.assertRaises(ValueError):
                dec.final(self.project,victim,{})
        self.save_main(main)
        row["check"]["order"]=3
        cache={}
        dec.final(self.project,self.data,cache)
        with self.assertRaisesRegex(ValueError,"order"):
            dec.final(self.project,row,cache)
        self.assertTrue(output.is_file())

    def test_canonical_source_supports_journal_specific_labels_and_rejects_extra_prose(self):
        self.data["check"]["label"] = "Access to source records"
        self.f.save()
        self.case.text(dec.MAIN,self.flat.replace("# Data availability","# Access to source records"))
        self.assertEqual(dec.preflight(self.project,self.req,assembled=True),[])
        self.case.text(dec.STATEMENTS,self.f.statements+"\nThe records cannot be accessed.\n")
        self.assertIn("conflicting",str(dec.preflight(self.project,self.req)))

    def test_parent_requires_real_clause_and_exact_wording_is_compared(self):
        self.data["check"].update(group_heading="Custom heading")
        with self.assertRaisesRegex(ValueError, "group_heading"):
            dec._evidence(self.data,"data_availability","end_matter")
        check={"field":"conflicts","label":"Competing interests","exact_wording":"None."}
        with self.assertRaisesRegex(ValueError,"actual wording"):
            dec._contains("Competing interests: No competing interests.",check,"No competing interests.")

    def save_main(self,text):
        path="08_submission/bundle/main.docx"
        self.case.data(sub.MANIFEST,{"items":[{"role":"manuscript","file":path}]})
        return self.document(path,text)

    def document(self,path,text):
        doc=Document()
        for line in text.splitlines():
            if line.startswith("# "): doc.add_heading(line[2:],level=1)
            elif line.startswith("## "): doc.add_heading(line[3:],level=2)
            elif line.strip(): doc.add_paragraph(line)
        out=self.project/path
        out.parent.mkdir(exist_ok=True,parents=True)
        doc.save(out)
        return out

    def test_current_separate_title_and_specific_supplement(self):
        paths = {role:"08_submission/bundle/"+role+".docx" for role in ("manuscript","title_page","supp_methods")}
        self.case.data(sub.MANIFEST, {"items":[{"role":r,"file":p} for r,p in paths.items()]})
        self.data["check"].update(at="supplement",upload_role="supp_methods")
        self.f.save()
        self.document(paths["manuscript"],self.flat)
        self.document(paths["title_page"],"Title\n# Funding\n"+self.facts["funding"])
        self.document(paths["supp_methods"],"# Data availability\n"+self.facts["data_availability"])
        with patch.object(sl,"policy",return_value={"separate_title_page":True,"blinded":True}):
            cache={}
            dec.final(self.project,self.funding,cache)
            dec.final(self.project,self.data,cache)
            self.assertIn("unassessed data_availability",str(dec.final_inventory(self.project,cache)))
            self.document(paths["supp_methods"],"Supplement without the required declaration")
            with self.assertRaisesRegex(ValueError,"Data availability"):
                dec.final(self.project,self.data,{})


if __name__ == "__main__":
    unittest.main()
