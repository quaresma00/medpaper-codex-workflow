"""Synthetic display regressions. No study inputs or real review receipts."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import load_workbook
from PIL import Image

from tables.threeline import preview_table, write_workbook
from wfcore import displayquality as quality, medicalstyle as style
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json
from wfcore.state import State


def term(key,internal,label,**fields):
    return dict(key=key,internal=internal,label=label,definition="Synthetic definition for tests.",
                **{"scope":"all",**fields})


class DisplayTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="synthetic-displays-")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=State(self.root).create("medpaper","1.39.0","S10_tables")
        self.table=self.root/"results.xlsx"
        self.spec=dict(sheet="Main",title="Table 1. Clinical groups.",header=["Characteristic","Intervention","Code"],
                       rows=[["A","12345","001234"]],footnotes=["Intervention"],identifier_columns=["Code"])
        self.entries=[term("arm.a","A","Usual care",scope="trial",role="row_label"),
                      term("other.a","A","Different endpoint",scope="registry",role="header"),
                      term("outcome","Intervention","Procedure performed"),
                      term("number","12345","Invalid number replacement"),
                      term("id","001234","Invalid identifier replacement")]
        self.plan={"display_dictionary":self.entries,"presentation_profile":{"number_format":{"thousands":","},
                   "basis":"Synthetic tests of table typography."},
                   "main_tables":[dict(id="Table 1",file=self.table.name,sheet="Main")]}
        self.save_plan()
        manuscript=self.root/"07_manuscript/full_manuscript.md"
        manuscript.parent.mkdir()
        manuscript.write_text("Synthetic example.",encoding="utf-8")

    def save_plan(self):
        atomic_json(self.root/"01_protocol/artifact_plan.json",self.plan)

    def test_only_declared_cells_change_and_preview_matches_serialized_text(self):
        self.spec["internal_cells"]={"A3":{"key":"arm.a","scope":"trial","expected":"Usual care"}}
        view=preview_table(self.spec,self.root)
        self.assertEqual(self.spec["rows"][0][0],"A")
        self.assertEqual(view["header"],self.spec["header"])
        self.assertEqual(view["footnotes"],["Intervention"])
        self.assertEqual(view["rows"],[["Usual care","12,345","001234"]])
        write_workbook(self.table,[self.spec])
        book=load_workbook(self.table)
        self.addCleanup(book.close)
        self.assertEqual(list(book.active.values)[1:],[tuple(view["header"]),tuple(view["rows"][0]),("Intervention",None,None)])

    def test_wrong_scope_role_intent_or_cell_cannot_silently_succeed(self):
        for cell,key,scope,expected in [("A3","arm.a",None,"Usual care"),("A3","other.a","registry","Different endpoint"),
                ("A3","arm.a","trial","Wrong clinical meaning"),("B3","number","all","Invalid number replacement"),
                ("C3","id","all","Invalid identifier replacement"),("A2","arm.a","trial","Usual care"),
                ("A9","arm.a","trial","Usual care")]:
            marker={"key":key,"expected":expected}
            if scope: marker["scope"]=scope
            with self.subTest(cell=cell,key=key,scope=scope),self.assertRaisesRegex(ValueError,cell):
                preview_table(dict(self.spec,internal_cells={cell:marker}),self.root)

    def test_configuration_read_once_and_identifier_retains_its_role(self):
        from wfcore import clinicalpresentation
        self.spec["rows"]=[["A","12345","A"],["A","12345","B"]]
        self.spec["internal_cells"]={coord:{"key":"arm.a","scope":"trial","expected":"Usual care"}
                                     for coord in ("A3","A4")}
        with patch.object(clinicalpresentation,"profile",wraps=clinicalpresentation.profile) as config, \
                patch.object(clinicalpresentation,"vocabulary",wraps=clinicalpresentation.vocabulary) as dictionary:
            write_workbook(self.table,[self.spec])
        self.assertEqual((config.call_count,dictionary.call_count),(1,1))
        _,cells=style.display_surfaces(self.root,self.plan["main_tables"][0])
        self.assertEqual(cells.roles["Main!C3"],"identifier")
        self.assertEqual(dict(cells)["Main!C3"],"A")

    def test_formula_cannot_masquerade_as_rendered_text(self):
        self.spec["header"][1]="=1+2"
        with self.assertRaisesRegex(ValueError,"Main!B2"):
            write_workbook(self.table,[self.spec])
        self.assertFalse(self.table.exists())

    def test_changed_export_does_not_replace_existing_workbook(self):
        self.table.write_bytes(b"previous output")
        def change(path):
            book=load_workbook(path)
            book.active["B2"]="Unapproved wording"
            book.save(path)
            book.close()
        with patch("wfcore.determinism.normalize",side_effect=change),self.assertRaisesRegex(ValueError,"Main!B2"):
            write_workbook(self.table,[self.spec])
        self.assertEqual(self.table.read_bytes(),b"previous output")

    def test_article_tags_and_lexically_identical_clinical_group_are_distinct(self):
        rows=[term("arm.a","A","Usual care")]
        for text in ("A","a clinical observation","A clinical observation"):
            self.assertEqual(style.diagnose_display(text,"panel.svg","SVG text 1",rows),[])
        for text in ("A","Group A"):
            self.assertTrue(style.diagnose_display(text,"example.xlsx","Main!A3",rows))
        self.spec["rows"]=[["Intervention","12345","001234"]]*2
        write_workbook(self.table,[self.spec])
        issues=[f for f in style.scan(self.root) if f["excerpt"]=="Intervention"]
        self.assertEqual({f["role"] for f in issues},{"header","row_label","footnote"})
        self.assertEqual(len({f["id"] for f in issues}),3)
        self.assertEqual(next(f for f in issues if f["role"]=="row_label")["also_at"],["Main!A4"])

    def review(self,wording):
        preview=self.root/"preview.png"
        Image.new("RGB",(100,100),"white").save(preview)
        row={"reviewed_file":self.table.name,"sha256":_sha256(self.table),"rendered_preview":preview.name,
             "rendered_sha256":_sha256(preview),"reader_explanation":"Synthetic treatment group comparison.",
             "layout_and_style":"Synthetic labelled headers and notes.","verdict":"PASS","visible_wording":wording}
        atomic_json(self.root/"01_protocol/display_review.json",{"final_reviews":{"Table 1":row}})
        return quality.production_problems(self.root,"table")

    def test_production_uses_same_locator_and_sheet_as_acceptance(self):
        write_workbook(self.table,[self.spec,dict(self.spec,sheet="Other")])
        wording={"quote":"Intervention","locator":"Main!B2","reader_location":"Treatment column heading",
                 "clinical_reading":"The header denotes allocation to the intervention arm."}
        self.assertEqual(self.review(wording),[])
        self.assertTrue(self.review(dict(wording,reader_location="")))
        for locator in ("Other!B2","Main!A2","Treatment column heading"):
            self.assertTrue(any("quote/location" in p for p in self.review(dict(wording,locator=locator))))
        self.assertTrue(self.review({}))
        self.state.data["engine_pin"]="1.38.0"
        self.state.save()
        self.assertEqual(self.review({}),[])

    def test_raster_requires_visual_location_without_fabricated_machine_locator(self):
        Image.new("RGB",(40,40),"white").save(self.root/"plot.png")
        entry={"id":"Figure 1","file":"plot.png"}
        wording={"quote":"Usual care","locator":"Second legend key","clinical_reading":"The control arm received usual care."}
        self.assertEqual(style.wording_problems(self.root,entry,wording,production=True),[])
        self.assertTrue(style.wording_problems(self.root,entry,dict(wording,locator="SVG text 2"),production=True))

    def test_no_grid_guess_and_measured_tag_separate_from_group_letter(self):
        path=self.root/"panel.svg"
        path.write_text('<svg viewBox="0 0 100 100"><text x="2" y="20">A</text><text x="2" y="75">B</text>'
                        '<text x="50" y="40">A</text><text x="55" y="40">a clinical observation</text></svg>')
        entry={"id":"Figure 1","file":path.name,"panels":["A","B"],"panel_layout":{"columns":1}}
        with self.assertWarnsRegex(UserWarning,"bounds unavailable"):
            self.assertEqual(quality.panel_problems(path,entry),[])
        entry["panel_layout"]["bounds"]=[[0,.15,1,.73],[0,.73,1,1]]
        self.assertEqual(quality.panel_problems(path,entry),[])
        self.plan={"main_figures":[entry],"display_dictionary":[term("group.a","A","Usual care")]}
        self.save_plan()
        self.assertEqual([f["locator"] for f in style.scan(self.root)],["SVG text 3"])
        entry["panel_layout"]["bounds"]=[[0,0,1,.5],[0,.5,1,1]]
        self.assertTrue(quality.panel_problems(path,entry))

    def test_unmeasurable_transforms_need_visual_inspection_hidden_tags_do_not_count(self):
        path=self.root/"panel.svg"
        entry={"panels":["A","B"],"panel_layout":{"columns":1,"bounds":[[0,0,1,.5],[0,.5,1,1]]}}
        for attr in ('transform="translate(0 -20)"','display="none"'):
            path.write_text(f'<svg viewBox="0 0 100 100"><g {attr}><text x="2" y="25">A</text></g>'
                            '<text x="2" y="52">B</text></svg>')
            if attr.startswith("transform"):
                with self.assertWarnsRegex(UserWarning,"transformed"):
                    self.assertEqual(quality.panel_problems(path,entry),[])
            else:
                self.assertTrue(quality.panel_problems(path,entry))
        path.write_text('<svg width="100" height="100"><text>A</text><text>B</text></svg>')
        with self.assertWarnsRegex(UserWarning,"No SVG viewBox"):
            self.assertEqual(quality.panel_problems(path,entry),[])
        path.write_text('<svg viewBox="0,0,100,100"><svg x="40"><text x="50" y="30">A</text></svg>'
                        '<text x="50" y="80"><tspan x="2" y="52">B</tspan></text></svg>')
        with self.assertWarnsRegex(UserWarning,"transformed"):
            self.assertEqual(quality.panel_problems(path,entry),[])

    @unittest.skipUnless(shutil.which("Rscript"),"Real R device unavailable")
    def test_real_unequal_panels_use_bound_device_measurements(self):
        import test_r_figures
        from figures.render_r import render
        case=test_r_figures.RFigureTests(methodName="runTest")
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.entry.update(panels=["A","B"],panel_layout={"columns":1})
        dictionary=[term("a.key","Alpha","Beta",role="figure_label"),
                    term("b.key","Beta","Gamma",role="figure_label"),
                    term("c.key","Gamma","Incorrect table-only mapping",role="header"),
                    term("axis.key","Patient group","Incorrect axis replacement"),
                    term("first.key","Shared","First source",scope="first"),
                    term("second.key","Shared","Second source",scope="second")]
        case.data("01_protocol/artifact_plan.json",{"main_figures":[case.entry],"display_dictionary":dictionary})
        case.script.write_text(case.script.read_text().split("medpaper_save(")[0]+"""
library(patchwork)
stopifnot(identical(medpaper_label(c("Alpha","Beta","Gamma",NA)),c("Beta","Gamma","Gamma",NA)))
stopifnot(inherits(try(medpaper_label("Shared"),silent=TRUE),"try-error"))
stopifnot(identical(medpaper_label("first.key"),"First source"))
panels <- list(p,p)
both <- medpaper_compose(panels,1)+plot_layout(heights=c(1,2))+plot_annotation(title="Outcome by group")
medpaper_save(both,"05_figures/out/Figure1",width="double",height_mm=200,panels=panels)
""",encoding="utf-8")
        render(case.project,"Figure 1")
        svg=case.project/"05_figures/qc/Figure1.render.svg"
        measured=quality._rendered_entry(case.project,case.entry,svg)
        bounds=measured["panel_layout"]["bounds"]
        self.assertGreater(bounds[0][1],0)
        self.assertLess(bounds[1][1],.45)
        self.assertEqual(quality.panel_problems(svg,measured),[])
        source,text=style.display_surfaces(case.project,case.entry)
        loc,quote=next((loc,value) for loc,value in text if "Patient group" in value)
        wording=dict(quote=quote,locator=loc,reader_location="Group axis",
                     clinical_reading="The axis names the clinical groups.")
        self.assertEqual(style.wording_problems(case.project,case.entry,wording,production=True),[])
        self.assertTrue(style.wording_problems(case.project,case.entry,dict(wording,locator="Group axis"),production=True))
        meta=case.project/"05_figures/qc/Figure1.rmeta.json"
        meta.write_bytes(meta.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"not bound"):
            quality._rendered_entry(case.project,case.entry,svg)


if __name__=="__main__":
    unittest.main(verbosity=2)
