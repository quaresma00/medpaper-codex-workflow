"""Real synthetic submissions for the author-facing supplement contract."""
from pathlib import Path
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from docx import Document

import test_suppworkbook_141 as books
import test_submission_structure_127 as articles
from wfcore import buildproof, guides, guidelinerules, journalcontext as jc, rebuild
from wfcore import submission, submissionlayout as layout, supplements as sup, submissionqc
from wfcore.packagefreeze import MANIFEST_REL
from wfcore.readiness import atomic_json


class SupplementDelivery(unittest.TestCase):
    def setUp(self):
        self.book=books.SupplementaryWorkbookTests()
        self.addCleanup(self.book.doCleanups)
        self.book.setUp()
        self.root=self.book.root
        self.target={"submission_layout":{}, "journal":"Trial journal","issn":"1234-5678",
                     "article_type":"Original research","guidelines_url":"https://example.org/guide"}
        self.data(jc.TARGET,self.target)
        self.tables={"role":sup.TABLES,"file":self.book.out,"source_files":[self.book.rel,layout.PLAN]}
        self.methods={"role":"supplementary_methods","file":"08_submission/bundle/Supplemental_File_1_Supplementary_Methods.docx"}
        self.figure={"role":"supplementary_figures","file":"08_submission/bundle/Supplemental_File_2_Supplementary_Figures.docx"}
        self.manifest={"items":[self.tables,self.methods,self.figure,{"role":"supplementary","file":"old.docx","upload":False}]}
        self.data(MANIFEST_REL,self.manifest)

    def data(self,rel,value):
        atomic_json(self.root/rel,value)

    def cli(self,*args):
        proc=subprocess.run([sys.executable,str(Path(__file__).with_name("journal.py")),"--project",str(self.root),*args],
                            capture_output=True,encoding="utf-8",timeout=30)
        self.assertEqual(proc.returncode,0,proc.stderr)
        return json.loads(proc.stdout)

    def test_listing_comes_from_uploads_and_current_plan(self):
        self.data(layout.PLAN,{"supp_tables":self.book.rows,"supp_figures":[{"id":"Figure S1"}]})
        result=self.cli("supplements")
        self.assertFalse(result["in_manuscript"])
        self.assertEqual(result["heading"],"Supplementary Material")
        self.assertEqual(result["entries"],["Supplementary File 1. Supplementary Methods (.docx)",
            "Supplementary File 2. Figure S1 and legend (.docx)","Supplementary File 3. Tables S1–S3 (.xlsx)"])
        self.assertFalse(self.book.upload.exists())

    def test_build_audit_and_incremental_route(self):
        result=self.cli("supplement-tables","--output",self.book.out,"--apply")
        self.assertEqual(result["sheets"],["Table S1","Table S2","Table S3"])
        sources={}
        self.assertFalse(layout.manifest_problems(self.root,self.manifest,sources=sources))
        self.assertIn(self.book.rel,sources)
        self.assertIn(sup.TABLES, layout.required_roles(self.root))
        receipt=buildproof.load(self.root)[self.book.out]
        job=rebuild.command(self.root,self.book.out,receipt)
        self.assertEqual(job[-4:],["supplement-tables","--output",self.book.out,"--apply"])
        self.book.edit(self.book.source,lambda b: b["Table S2"].cell(3,2,"Revised"))
        self.assertIn("Table S2",str(layout.manifest_problems(self.root,self.manifest)))
        run=subprocess.run(job,capture_output=True,encoding="utf-8",timeout=30)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertFalse(layout.manifest_problems(self.root,self.manifest))

    def test_s23_measurements_bind_real_workbook_sources(self):
        self.book.out="08_submission/bundle/Supplemental_File_1_Supplementary_Tables.xlsx"
        for e in self.book.rows:
            e["file"]=self.book.out
        self.book.plan(self.book.rows)
        self.book.build()
        self.tables["file"]=self.book.out
        self.data(MANIFEST_REL,{"items":[self.tables]})
        self.data("08_submission/docx_style.json",articles.DEFAULT_STYLE)
        with patch("wfcore.submission.verify_portal",return_value=[]):
            result=submissionqc.write(self.root)
        self.assertTrue(result["ok"],result["rows"])
        self.assertIn(self.book.rel,result["sources"])
        self.assertFalse(result["coverage"]["identity_only_uploads"])
        self.assertFalse(submissionqc.verify(self.root))
        self.book.edit(self.book.source,lambda b:b["Table S2"].cell(4,2,"Revised"))
        self.assertIn(self.book.rel,str(submissionqc.verify(self.root)))

    def test_no_missing_split_or_unsourced_word_workaround(self):
        self.assertTrue(sup.problems(self.root,{"items":[]}))
        self.assertTrue(sup.problems(self.root,{"items":[self.tables,self.tables]}))
        self.tables["file"]=self.book.out.replace(".xlsx",".docx")
        Document().save(self.root/self.tables["file"])
        self.assertIn(".xlsx",str(sup.problems(self.root,self.manifest)))
        self.data(jc.REQUIREMENTS,{"upload_formats":{sup.TABLES:["docx","xlsx"]}})
        self.assertEqual(sup.resolve(self.root)["tables_format"],"xlsx")
        self.data(jc.REQUIREMENTS,{"upload_formats":{sup.TABLES:["docx"]}})
        with self.assertRaises(ValueError):
            sup.resolve(self.root)

    def test_current_guide_alternative_and_stale_source(self):
        from wfcore.packagefreeze import _sha256
        clause="Supplementary tables must be supplied as a single Word document."
        path=self.root/"08_submission/guide.txt"
        path.write_text(clause,encoding="utf-8")
        self.data(jc.CONTEXT,{"identity":jc.identity(self.target),"context_id":"present","sources":{
            "guide":{"context_id":"present","text":path.relative_to(self.root).as_posix(),"text_sha256":_sha256(path)}}})
        self.target["submission_layout"]={"supplement_tables_format":"docx","evidence":{
            "supplement_tables_format":{"status":"required","source_id":"guide","quote":clause,"locator":"Supplement section"}}}
        self.data(jc.TARGET,self.target)
        self.data(jc.REQUIREMENTS,{"upload_formats":{sup.TABLES:["docx"]}})
        self.assertEqual(sup.resolve(self.root)["tables_format"],"docx")
        self.data(jc.REQUIREMENTS,{"upload_formats":{sup.TABLES:["xlsx","docx"]}})
        with self.assertRaises(ValueError):
            sup.resolve(self.root)
        self.data(jc.REQUIREMENTS,{"upload_formats":{sup.TABLES:["docx"]}})
        path.write_text("Different guide after transfer",encoding="utf-8")
        with self.assertRaises(ValueError):
            sup.resolve(self.root)

    def test_real_word_end_list_uses_current_clause_and_real_extensions(self):
        f=articles.SubmissionStructureTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        clause="Include a List of Supplemental Digital Content at the end of the manuscript."
        guide=articles.GUIDE+"\n"+clause+"\n"
        settings={"supplement_list":{"heading":"List of Supplemental Digital Content",
                   "label":"Supplemental Digital Content","in_manuscript":True}}
        f.target["submission_layout"]=settings
        f.data(jc.TARGET,f.target)
        f.data(jc.CONTEXT,{"context_id":jc.digest(jc.identity(f.target)),"identity":jc.identity(f.target),
                           "sources":{},"assets":{},"supplement_schema":1})
        with patch("wfcore.guides.download",return_value=(guide.encode(),f.target["guidelines_url"],"text/plain")):
            source=guides.capture(f.project,f.target["guidelines_url"],mode="http")
        settings["evidence"]={"supplement_list":{"source_id":source["id"],"quote":clause,"status":"required","locator":"Section 6"}}
        f.data(jc.TARGET,f.target)
        rows=[]
        for topic in sorted(guidelinerules.TOPICS):
            rule={"id":topic,"topic":topic,"status":"unspecified","source_id":source["id"],
                  "quote":"Synthetic current author instructions for Original research.","locator":"Synthetic instructions",
                  "reason":"The synthetic guide has no additional constraint for this section."}
            if topic=="supplements":
                rule.update(status="required",quote=clause,check={"type":"profile","field":"submission_layout",
                            "value":settings,"roles":["manuscript"]})
            rows.append(rule)
        f.data(jc.REQUIREMENTS,{"article_type":"Original research","guide_rules":rows,"required_upload_roles":["manuscript"]})
        f.text("08_submission/guidelines_extract.md",guide)
        jc.seal(f.project)
        items=[self.methods,{"role":"manuscript","file":"08_submission/bundle/manuscript.docx"}]
        manifest={"items":items}
        f.data(MANIFEST_REL,manifest)
        path=f.successful()
        _,sections,_=submission.docx_sections(path)
        self.assertNotIn(".docx",sections["Figure legends"])
        self.assertEqual(sections["Supplementary Material"],"Supplemental Digital Content 1. Supplementary Methods (.docx)")
        self.assertFalse(sup.problems(f.project,manifest))
        d=Document(path)
        d.paragraphs[-1].text=d.paragraphs[-1].text.replace(".docx",".pdf")
        d.save(path)
        self.assertIn("extensions",str(sup.problems(f.project,manifest)))


if __name__=="__main__":
    unittest.main()
