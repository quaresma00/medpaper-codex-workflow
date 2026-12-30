"""Synthetic release tests for the journal's actual supplementary upload."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Border

from tables.threeline import write_workbook
from wfcore import buildproof, suppworkbook as wb
from wfcore.readiness import atomic_json


class SupplementaryWorkbookTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rel = "04_tables/supplementary/supplementary_tables.xlsx"
        self.source = self.root/self.rel
        self.out = "08_submission/bundle/Supplemental_File_3_Supplementary_Tables.xlsx"
        self.upload = self.root/self.out
        self.rows = [{"id":f"Table S{i}", "file":self.out, "source_file":self.rel, "sheet":f"Table S{i}"}
                     for i in (1,2,3)]
        self.plan(self.rows)
        write_workbook(self.source, [
            {"sheet":f"Table S{i}", "title":f"Table S{i}. Participants by age",
             "header":["Age, years","Patients, n (%)"],"rows":[["18–39",f"{i} ({i}%)"],["40–59","200"]],
             "footnotes":["Data are n (%).","SD, standard deviation."]} for i in (3,2,1)])

    def plan(self, rows):
        atomic_json(self.root/wb.PLAN, {"supp_tables":rows})

    @staticmethod
    def edit(path, update):
        book=load_workbook(path)
        try:
            update(book)
            book.save(path)
        finally:
            book.close()

    def build(self):
        return wb.build(self.root,self.out,apply=True)

    def test_preview_and_ordered_clean_release(self):
        def extra(book):
            book.properties.creator="Private metadata"
            book.create_sheet("Excluded").cell(1,1,"Not for distribution")
            book["Excluded"].sheet_state="hidden"
            book["Table S1"]["B3"].comment=Comment("Private note","Reviewer")
            book["Table S2"]["B3"].hyperlink="https://example.org/private"
            book["Table S3"]["B4"]=.25
            book["Table S3"]["B4"].number_format="0.0%"
        self.edit(self.source,extra)
        original=self.source.read_bytes()
        preview=wb.build(self.root,self.upload)
        self.assertFalse(preview["applied"])
        self.assertFalse(self.upload.exists())
        item=self.build()
        self.assertTrue(item["changed"])
        self.assertEqual(original,self.source.read_bytes())
        self.assertEqual(item["sheets"],["Table S1","Table S2","Table S3"])
        self.assertEqual(item["source_files"],[wb.PLAN,self.rel])
        with ZipFile(self.upload) as archive:
            text=b"".join(archive.read(name) for name in archive.namelist())
            for private in (b"Not for distribution", b"Private note", b"Private metadata", b"example.org"):
                self.assertNotIn(private,text)
        actual=load_workbook(self.upload)
        self.addCleanup(actual.close)
        self.assertEqual(actual.sheetnames,item["sheets"])
        self.assertEqual(actual["Table S3"]["B4"].number_format,"0.0%")
        self.assertEqual(actual["Table S1"]["A5"].value,"Data are n (%).")
        self.assertTrue(actual["Table S2"]["B2"].border.bottom.style)
        observed={}
        self.assertEqual(wb.problems(self.root,item,observed),[])
        self.assertEqual(set(observed),{wb.PLAN,self.rel})
        rec=buildproof.load(self.root)[self.out]
        self.assertEqual(rec["tool"],"tools/journal.py")
        self.assertEqual(rec["parameters"]["operation"],"supplement-tables")
        self.assertEqual(rec["entrypoints"],[self.rel])
        self.assertTrue(buildproof.inputs_current(rec))
        with patch.object(wb,"_copy",side_effect=AssertionError("unchanged output must not be regenerated")):
            self.assertFalse(self.build()["changed"])

    def test_only_current_plan_and_approved_sources(self):
        atomic_json(self.root/wb.SCIENCE,{"supp_tables":[{"id":"Table S1","file":self.rel}]})
        self.plan([])
        with self.assertRaisesRegex(ValueError,"no supplementary"):
            self.build()
        other="08_submission/integration/revised.xlsx"
        (self.root/other).write_bytes(self.source.read_bytes())
        self.edit(self.root/other,lambda b:b["Table S1"].__setitem__("B3","200 (5%)"))
        self.plan([{"id":"Table S1","file":other},self.rows[1]])
        item=self.build()
        self.assertEqual(item["sheets"],["Table S1","Table S2"])
        self.assertEqual(wb.problems(self.root,item),[])
        self.assertIn("source_files",str(wb.problems(self.root,{**item,"source_files":[self.rel]})))
        (self.root/wb.PLAN).unlink()
        self.assertEqual(len(wb.entries(self.root)),1)
        self.assertIn("worksheets",str(wb.problems(self.root,item)))

    def test_no_guessing_or_bundle_as_source(self):
        for entry in ({"id":"Table S1"},{"id":"Table S1","file":self.out},
                      {"id":"Table S1","file":self.rel,"sheet":"Wrong sheet"},
                      {"id":"Table S2","file":self.rel},{"id":"Table S1","file":"../other.xlsx"}):
            self.plan([entry])
            with self.subTest(entry=entry),self.assertRaises(ValueError):
                self.build()
        self.plan(self.rows)
        for path in (self.source, "08_submission/bundle/sub.docx","08_submission/bundle/../private.xlsx"):
            with self.assertRaises(ValueError):
                wb.build(self.root,path,apply=True)
        self.assertFalse(self.upload.exists())

    def test_prevent_formula_hidden_rows_and_source_errors(self):
        original=self.source.read_bytes()
        for mutate in (lambda b:b["Table S2"].__setitem__("B4","=SUM(B2:B3)"),
                       lambda b:setattr(b["Table S2"].row_dimensions[3],"hidden",True),
                       lambda b:setattr(b["Table S1"].column_dimensions["A"],"hidden",True),
                       lambda b:b["Table S1"].__setitem__("A1","Table S3. Different title"),
                       lambda b:b["Table S1"].__setitem__("C8","Extra content"),
                       lambda b:setattr(b["Table S3"],"sheet_state","hidden")):
            self.source.write_bytes(original)
            self.edit(self.source,mutate)
            with self.assertRaises(ValueError):
                self.build()
            self.assertFalse(self.upload.exists())

    def test_actual_cell_drift_and_author_protection(self):
        item=self.build()
        self.edit(self.source,lambda b:b["Table S3"].__setitem__("B3","42 (42%)"))
        self.assertIn("Table S3!B3",str(wb.problems(self.root,item)))
        self.assertTrue(self.build()["changed"])
        self.edit(self.upload,lambda b:b["Table S1"].__setitem__("A6","Edited note."))
        edited=self.upload.read_bytes()
        self.assertIn("Table S1!A6",str(wb.problems(self.root,item)))
        with self.assertRaisesRegex(ValueError,"author-edited"):
            self.build()
        self.assertEqual(edited,self.upload.read_bytes())

    def test_actual_format_and_extra_payload_rejected(self):
        item=self.build()
        original=self.upload.read_bytes()
        def unrule(b):
            for cell in b["Table S2"][2]:
                cell.border=Border()
        for mutate in (unrule,lambda b:b.create_sheet("Table S4"),
                       lambda b:setattr(b["Table S2"]["B4"],"number_format","0%"),
                       lambda b:setattr(b.properties,"creator","Private metadata"),
                       lambda b:setattr(b["Table S1"]["A2"],"hyperlink","https://example.org")):
            self.upload.write_bytes(original)
            self.edit(self.upload,mutate)
            self.assertTrue(wb.problems(self.root,item))
        self.upload.write_bytes(b"Not an Excel file")
        self.assertTrue(wb.problems(self.root,item))

    def test_locked_or_unmanaged_workbook_and_revision_scope(self):
        self.upload.parent.mkdir(parents=True)
        self.upload.write_bytes(b"unregistered")
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(self.upload.read_bytes(),b"unregistered")
        self.upload.unlink()
        self.upload.with_name("~$"+self.upload.name).touch()
        with self.assertRaisesRegex(ValueError,"Office lock"):
            self.build()
        with patch("wfcore.revision.active", return_value={"schema_version":2,"status":"active","allowed_files":[]}):
            with self.assertRaisesRegex(ValueError,"out-of-scope"):
                self.build()

    def test_registration_failure_preserves_previous_verified_artifact(self):
        def interrupted(project,path,sources,**kwargs):
            buildproof.record(project,path,sources,**kwargs)
            raise OSError("Interrupted registration")
        with patch("wfcore.revision.record_build",side_effect=interrupted):
            with self.assertRaisesRegex(OSError,"Interrupted"):
                self.build()
        self.assertFalse(self.upload.exists())
        self.assertFalse(buildproof.load(self.root))
        self.build()
        original=self.upload.read_bytes()
        rec=buildproof.load(self.root)
        self.edit(self.source,lambda b:b["Table S3"].__setitem__("B3","42 (42%)"))
        with patch("wfcore.revision.record_build",side_effect=interrupted):
            with self.assertRaisesRegex(OSError,"Interrupted"):
                self.build()
        self.assertEqual(self.upload.read_bytes(),original)
        self.assertEqual(buildproof.load(self.root),rec)

    def test_stage_and_target_requirements(self):
        from wfcore.state import State
        state=State(self.root)
        state.create("medpaper","1.41.0","S22_polish")
        with self.assertRaisesRegex(ValueError,"S23"):
            self.build()
        state.data["current"]="S23_package"
        state.save()
        atomic_json(self.root/wb.TARGET,{"submission_layout":{}})
        with patch("wfcore.supplements.resolve",return_value={"tables_format":"docx"}):
            with self.assertRaisesRegex(ValueError,"different supplementary"):
                self.build()
        self.assertFalse(self.upload.exists())
        self.assertTrue(self.build()["applied"])


if __name__ == "__main__":
    unittest.main()
