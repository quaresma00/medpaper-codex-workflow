"""Synthetic delivery regressions. Never open an existing research workspace."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from docx import Document
from openpyxl import Workbook

from wfcore import abbreviations as ab, abbrtext, journalcontext as jc, reviewrounds, submissionqc
from wfcore.checks import Ctx
from wfcore.checks.artifacts import abbreviations_centralized, central_abbreviations
from wfcore.readiness import atomic_json


class ActualAbbreviations(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.files={}
        self.manifest={"items":[]}
        self.policy={key:{"mode":"auto"} for key in ab.SCOPES}
        self.target={"abbreviation_policy":self.policy}

    def add(self,role,name):
        rel="08_submission/bundle/"+name
        path=self.root/rel
        path.parent.mkdir(parents=True,exist_ok=True)
        self.manifest["items"].append({"role":role,"file":rel})
        self.files[rel]=path
        return path

    def check(self):
        atomic_json(self.root/ab.TARGET,self.target)
        return ab.final_check(self.root,self.manifest,self.files)

    def simple(self,text,full="",plan=None):
        docs=[("legends.md","## Figure 1. "+text),("full_manuscript.md",full)]
        return ab.evaluate(abbrtext.reading_scopes(docs),full,self.target,plan or {})

    def article(self):
        d=Document()
        d.add_heading("Clinical outcome",1)
        d.add_paragraph("JK Brown, XX Wu")
        d.add_heading("Abstract",1)
        d.add_heading("Results",2)
        d.add_paragraph("The estimate had a wide 95% CI.")
        d.add_heading("Methods",1)
        d.add_paragraph("We estimated confidence intervals (CIs).")
        d.add_heading("References",1)
        d.add_paragraph("ZZ YY. J ABC Med.")
        return d

    def test_aliases_and_independent_list(self):
        for title in ("# Declarations\n## ","# Statements and Declarations\n## ",
                      "# Declarations and Statements\n## ","# "):
            full=title+"Abbreviations\nFIB-4, fibrosis index."
            self.assertIn("FIB-4",central_abbreviations(full),title)
        self.policy["central"]={"mode":"required","position":"standalone","heading":"Short forms"}
        full="# Declarations\n## Abbreviations\nQRT, quality rating tool."
        self.assertGreaterEqual(len(self.simple("QRT",full)["defects"]),2)
        self.assertFalse(self.simple("QRT","# Short forms\nQRT, quality rating tool.")["defects"])

    def test_boundaries_and_syntax(self):
        for n in (8,9):
            items=[f"Q{i}, quality metric {i}" for i in range(1,n+1)]
            for text in ("Abbreviations: "+"; ".join(items),"\n".join(t.replace(","," denotes") + "." for t in items)):
                report=self.simple(text)
                self.assertEqual(len(report["display_terms"]),n,report)
                self.assertEqual(bool(report["defects"]),n>8,report)
        for n in (50,51):
            report=self.simple("Abbreviations: QRT, "+"quality "*(n-1))
            self.assertEqual(report["longest_list"],n)
            self.assertEqual(bool(report["defects"]),n>50,report)
        full="# Methods\n"+" ".join(f"Q{i}" for i in range(12))
        self.assertFalse(self.simple("Clinical profiles.",full)["crowded"])

    def test_reference_and_conflicts(self):
        text="QRT. Abbreviations are listed in Declarations and Statements."
        self.assertTrue(self.simple(text)["defects"])
        full="# Abbreviations\n"+"; ".join(f"Q{i}, quality metric {i}" for i in range(1,10))
        self.assertIn("QRT",str(self.simple(text,full)["defects"]))
        self.assertIn("冲突",str(self.simple("Q1",full+"; Q1, another measure.")["defects"]))
        self.assertIn("冲突",str(self.simple("QRT denotes quality rating tool.",
                                          "# Abbreviations\nQRT, quarterly risk test.")["defects"]))
        self.assertFalse(self.simple("See Declarations for access.")["defects"])

    def test_local_url_alone_insufficient(self):
        self.target={"guidelines_url":"https://example.org/guide","abbreviation_placement":"local_required",
                     "abbreviation_rule_source":"https://example.org/guide"}
        self.assertIn("QRT",str(self.simple("QRT.")["defects"]))
        self.assertFalse(self.simple("QRT denotes quality rating tool.")["defects"])

    def test_science_ignores_old_target_and_wrong_list(self):
        self.policy["figures"]={"mode":"forbidden"}
        atomic_json(self.root/ab.TARGET,self.target)
        for rel,text in (("07_manuscript/full_manuscript.md","# Methods\nMethods."),
                         ("05_figures/legends.md","## Figure 1. QRT denotes quality rating tool.")):
            path=self.root/rel
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(text,encoding="utf-8")
        ctx=Ctx(SimpleNamespace(targets={}),None,self.root,SimpleNamespace(id="S17_assemble"),{})
        self.assertTrue(abbreviations_centralized(ctx).ok)
        path.write_text("## Figure 1. QRT. See Abbreviations.",encoding="utf-8")
        self.assertTrue(abbreviations_centralized(ctx).blocking)

    def test_real_word_scope_supplement_and_author_handoff(self):
        self.article().save(self.add("manuscript","article.docx"))
        d=Document()
        d.add_heading("Supplementary methods",1)
        d.add_paragraph("We estimated CIs.")
        d.save(self.add("supplementary_methods","methods.docx"))
        self.policy["abstract"]={"mode":"avoid"}
        self.policy["body"]=self.policy["supplements"]={"mode":"first_use"}
        report=self.check()
        self.assertEqual(len(report["defects"]),1,report)
        self.assertIn("methods.docx",report["defects"][0])
        self.assertEqual(len(report["review"]),1,report)
        self.assertRegex(report["review"][0],"摘要.*article.docx.*CI")
        atomic_json(self.root/submissionqc.RECEIPT,{"rows":[{"abbreviations":report}]})
        reviewrounds.summary(self.root,{"scope":"package","id":"P001","review_kind":"author_package",
                                        "after":self.files,"changes":[]})
        summary=(self.root/reviewrounds.SCOPES["package"][3]).read_text(encoding="utf-8")
        self.assertIn("集中缩写表",summary)
        self.assertIn("摘要",summary)
        self.assertNotIn("ZZ",summary)

    def test_each_table_and_list_checked_independently(self):
        d=self.article()
        d.add_heading("Abbreviations",1)
        d.add_paragraph("QRT, quality rating tool.")
        for i in (1,2):
            d.add_paragraph(f"Table {i}. Clinical profile")
            table=d.add_table(rows=2,cols=2)
            table.cell(0,0).text="QRT"
            if i==1:
                d.add_paragraph("Abbreviations: QRT, quality rating tool.")
        dest=self.add("manuscript","article.docx")
        d.save(dest)
        self.policy["tables"]={"mode":"local_required","at":"footnotes"}
        self.policy["central"]={"mode":"required","position":"standalone"}
        report=self.check()
        self.assertEqual(len(report["defects"]),1,report)
        self.assertIn("Table 2",report["defects"][0])
        d.add_paragraph("Abbreviations: QRT, quality rating tool.")
        d.save(dest)
        self.assertFalse(self.check()["defects"])
        next(p for p in d.paragraphs if p.text.startswith("QRT,")).text="ABC, another body classification."
        d.save(dest)
        self.assertIn("集中缩写表缺少 QRT",self.check()["defects"])

    def test_workbook_and_rendered_text(self):
        self.article().save(self.add("manuscript","article.docx"))
        book=Workbook()
        first=book.active
        first.title="Table S1"
        first.append(["QRT"])
        first.append(["Abbreviations: QRT, quality rating tool."])
        book.create_sheet("Table S2").append(["QRT"])
        book.save(self.add("supplementary_tables","tables.xlsx"))
        book.close()
        svg=self.add("figure","figure.svg")
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text x="1" y="5">FIB-4</text></svg>',encoding="utf-8")
        self.manifest["items"][-1]["id"]="Figure 1"
        self.add("figure","raster.png").write_bytes(b"No text layer")
        self.policy["tables"]={"mode":"local_required","at":"footnotes"}
        self.policy["figures"]={"mode":"local_required"}
        report=self.check()
        self.assertIn("Table S2",str(report["defects"]))
        self.assertNotIn("Table S1",str(report["defects"]))
        self.assertIn("FIB-4",str(report["defects"]))
        self.assertIn("raster.png",str(report["review"]))

    def test_current_rule_and_exception(self):
        self.policy["tables"]={"mode":"local_required","exempt":["QRT"],"rule_id":"current"}
        atomic_json(self.root/ab.TARGET,self.target)
        row={"id":"current","status":"required","check":{"type":"manual"},"locator":"Table rules",
             "quote":"Expand table headings except QRT.","source_id":"guide"}
        context={"sources":{"guide":{}},"abbreviation_schema":1}
        req={"guide_rules":[row]}
        self.assertFalse(ab.validate_policy(self.root,context,req))
        row["source_id"]="previous"
        self.assertTrue(ab.validate_policy(self.root,context,req))
        scopes=abbrtext.reading_scopes([("table_captions.md","Table 1. QRT")])
        report=ab.evaluate(scopes,"",self.target,{})
        self.assertIn("current",str(report["exceptions"]))
        self.assertFalse(report["defects"])

    def test_main_figure_definition_cannot_replace_required_legend(self):
        d=self.article()
        d.add_heading("Figure legends",1)
        d.add_paragraph("Figure 1. Clinical profile.")
        path=self.add("manuscript","article.docx")
        d.save(path)
        svg=self.add("main_figure","one.svg")
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text x="1" y="5">QRT denotes quality rating tool.</text></svg>',encoding="utf-8")
        self.manifest["items"][-1]["artifact_id"]="Figure 1"
        self.policy["figures"]={"mode":"local_required","at":"legend"}
        self.assertIn("（图注）",str(self.check()["defects"]))
        d.paragraphs[-1].text+=" QRT denotes quality rating tool."
        d.save(path)
        self.assertFalse(self.check()["defects"])

    def test_supplementary_legends_are_distinct(self):
        self.article().save(self.add("manuscript","article.docx"))
        d=Document()
        d.add_paragraph("Figure S1. QRT denotes quality rating tool.")
        d.add_paragraph("Figure S2. QRT.")
        d.save(self.add("supplementary_figures","Supplemental_File_2_Figures.docx"))
        self.policy["figures"]={"mode":"local_required"}
        issues=self.check()["defects"]
        self.assertEqual(len(issues),1,issues)
        self.assertIn("Figure S2",issues[0])

    def test_journal_start_preserves_only_current_selection(self):
        import test_journal_context_124 as fixtures
        fixture=fixtures.JournalContextTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        state=fixture.state.load()
        state.data.update(pipeline_version="1.40.0",engine_pin="1.40.0")
        state.save()
        freeze={"review_round_id":"M001","freeze_id":"approved"}
        jc.selection_request(state,freeze,words="请开始选刊",action="search")
        with patch("wfcore.scientificfreeze.verify",return_value=(True,[],freeze)):
            fresh=fixture.begin({**fixture.target,"journal":"Synthetic Journal B","issn":"9876-5432"})
        self.assertEqual(fresh["declaration_schema"],2)
        self.assertTrue(fresh["abbreviation_schema"])
        self.assertTrue(jc.selection_request(state.load(),freeze)["selection_requested"])
        with self.assertRaises(ValueError):
            jc.selection_request(state,{"review_round_id":"M002"})


if __name__=="__main__":
    unittest.main()
