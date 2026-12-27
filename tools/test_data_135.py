"""Synthetic-only checks for source pagination and actual record read-back."""
import json
from pathlib import Path
import tempfile
import unittest

from wfcore import dataproof as dp, recordaudit as audit
from wfcore.readiness import atomic_json


class RecordChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.pages = [{"page":1,"pages":2,"next_cursor":"b","records":[{"id":f"p{i}","v":i%2} for i in range(6)]},
                      {"page":2,"pages":2,"cursor":"b","next_cursor":None,"records":[{"id":f"p{i}","v":i%2} for i in range(6,12)]}]
        self.specs = [{"path":f"02_data/raw/page{i}.json","kind":"json_pointer_length","pointer":"/records"} for i in (1,2)]
        self.source = {"id":"records","type":"api","locator":"fixture://complete-page-test","retrieved_at":"2026-12-10T12:00:00+00:00",
                       "record_key":["id"],"records_received":12,"records_requested":12,"source_total_expected":12,
                       "source_total_evidence":{"path":"02_data/raw/total.json","kind":"json_pointer_integer","pointer":"/total"},
                       "received_count_evidence":self.specs,"complete":True,"truncation_applied":False,
                       "pagination":{"applicable":True,"pages_received":2,"pages_expected":2,"terminal_reached":True,"next_cursor_at_end":None}}
        self.derived={"path":"02_data/derived/cohort.csv"}
        self.derpath=self.project/self.derived["path"]
        self.derpath.parent.mkdir(parents=True)
        self.derpath.write_text("key,event\n"+"".join(f"p{i},{i%2}\n" for i in reversed(range(12))))
        self.man = {"schema_version":1,"requested_scope":dp.FULL_SCOPE,"status":dp.COMPLETE,"acquisition_method":"manual",
                    "protocol_population":"All records in this controlled synthetic test dataset","acquisition_files":[],
                    "sources":[self.source],"analysis_dataset":{"output":self.derived,"n_rows":12,"primary_source_id":"records",
                        "relationship":"one_record_per_analysis_row","excluded_after_acquisition":0}}
        self.mapping={"variable":"event","source_field":"v","source_id":"records","derived_key":["key"]}
        self.check={"plan":{"derived":self.derived,"comparisons":[self.mapping],"stratify_by":["event"]},
                    "reviewer":"synthetic test","checked_at":"2026-12-12","selection_basis":"Cover both outcome states among the synthetic rows."}
        self.summary={"n_rows":12,"acquisition_scope":dp.FULL_SCOPE,"acquisition_status":dp.COMPLETE,"source_record_check":self.check}
        self.sync()

    def sync(self):
        for i,page in enumerate(self.pages,1):
            atomic_json(self.project/f"02_data/raw/page{i}.json",page)
        atomic_json(self.project/"02_data/raw/total.json",{"total":12})
        self.man["raw_files"]=dp.inventory(self.project,"02_data/raw")
        self.man["raw_bundle_sha256"]=self.summary["source_hash"]=dp.bundle_sha256(self.man["raw_files"])
        atomic_json(self.project/dp.MANIFEST_REL,self.man)
        atomic_json(self.project/dp.SUMMARY_REL,self.summary)

    def test_complete_and_duplicate_page(self):
        self.assertTrue(dp.validate(self.project).ok)
        self.specs[1]=dict(self.specs[0])
        self.sync()
        self.assertFalse(dp.validate(self.project).ok)

    def test_unfinished_page_and_disguised_pagination(self):
        self.pages[1]["next_cursor"]="still-more"
        self.sync()
        self.assertFalse(dp.validate(self.project).ok)
        self.source["pagination"]={"applicable":False}
        self.sync()
        self.assertFalse(dp.validate(self.project).ok)

    def test_no_false_nonpaged_declaration_with_raw_paging_metadata(self):
        self.source["pagination"]={"applicable":False}
        for page in self.pages:
            del page["next_cursor"]
        self.sync()
        self.assertIn("pagination.applicable=false"," ".join(dp.validate(self.project).problems))

    def test_nonpaged_csv_still_checks_bound_transport_receipt(self):
        path="02_data/raw/rows.csv"
        (self.project/path).write_text("id,value\n"+"".join(f"{i},{i}\n" for i in range(12)))
        receipt="02_data/raw/paging.json"
        self.source["pagination"]={"applicable":False}
        self.source.pop("record_key")
        self.source["received_count_evidence"]={"kind":"delimited_rows","path":path,"page_receipt":receipt}
        for more in (False,True):
            atomic_json(self.project/receipt,{"payload_sha256":dp.file_sha256(self.project/path),"has_more":more})
            self.sync()
            self.assertEqual(dp.validate(self.project).ok,not more)

    def test_api_does_not_prove_total_by_recounting_download(self):
        self.source["pagination"]={"applicable":False}
        self.pages=[{"records":[{"id":str(i)} for i in range(12)],"total":12}]
        self.source["received_count_evidence"]=self.specs[0]
        self.source["source_total_evidence"]=self.specs[0]
        self.sync()
        self.assertIn("source-reported total"," ".join(dp.validate(self.project).problems))
        self.source["source_total_evidence"]={**self.specs[0],"kind":"json_pointer_integer","pointer":"/total"}
        self.sync()
        self.assertTrue(dp.validate(self.project).ok)
        self.source.update(type="file",source_total_evidence=self.specs[0])
        self.sync()
        self.assertTrue(dp.validate(self.project).ok)

    def test_missing_or_repeated_pages(self):
        for field,value in [("cursor","wrong-link"),("page",1),("pages",3),("has_more",True)]:
            with self.subTest(field=field):
                saved=self.pages[1].copy()
                self.pages[1][field]=value
                self.sync()
                self.assertFalse(dp.validate(self.project).ok)
                self.pages[1]=saved

    def test_duplicate_records_even_when_metadata_differs(self):
        self.pages[1]["records"][0]["id"]="p1"
        self.sync()
        self.assertFalse(dp.validate(self.project).ok)
        self.source["record_key"]=["id","v"]
        self.sync()
        self.assertTrue(dp.validate(self.project).ok)

    def test_count_only_receipt_is_not_data(self):
        self.source["pagination"]={"applicable":False}
        self.source["received_count_evidence"]=self.source["source_total_evidence"]
        self.sync()
        self.assertFalse(dp.validate(self.project).ok)

    def test_real_reordered_ten_case_trace_and_drift(self):
        report=audit.trace(self.project)
        self.assertEqual(report["cases_checked"],10)
        self.assertFalse(report["differences"])
        self.assertEqual(report,audit.trace(self.project))
        self.assertNotIn("p10",json.dumps(report))
        self.check["observed_sha256"]=report["observed_sha256"]
        self.sync()
        audit.verify(self.project)
        self.derpath.write_text(self.derpath.read_text().replace(",1\n",",2\n"))
        with self.assertRaisesRegex(ValueError,"read the actual observations"):
            audit.verify(self.project)
        actual=audit.trace(self.project)
        self.assertEqual(actual["differences"],["event"])
        self.check["observed_sha256"]=actual["observed_sha256"]
        self.sync()
        with self.assertRaisesRegex(ValueError,"transformation"):
            audit.verify(self.project)

    def test_no_freehand_population_field_or_pair(self):
        self.check["eligible_records"]=1
        self.sync()
        with self.assertRaisesRegex(ValueError,"Eligible-record count"):
            audit.trace(self.project)
        del self.check["eligible_records"]
        self.mapping["source_field"]="not_here"
        self.sync()
        with self.assertRaisesRegex(ValueError,"Mapped field"):
            audit.trace(self.project)
        self.mapping["source_field"]="v"
        self.sync()
        self.derpath.write_text("key,event\n"+"".join(f"unknown{i},0\n" for i in range(12)))
        with self.assertRaisesRegex(ValueError,"lacks a real matched"):
            audit.trace(self.project)

    def test_all_small_cohort_and_only_triggering_data(self):
        self.derpath.write_text("key,event\np3,1\np7,1\np4,0\n")
        self.summary["n_rows"]=self.man["analysis_dataset"]["n_rows"]=3
        self.man["analysis_dataset"]["excluded_after_acquisition"]=9
        self.sync()
        self.assertEqual(audit.trace(self.project)["cases_checked"],3)
        self.pages[0]["records"][2]["v"]=999
        atomic_json(self.project/"02_data/raw/page1.json",self.pages[0])
        with self.assertRaisesRegex(ValueError,"changed"):
            audit.trace(self.project)


if __name__ == "__main__":
    unittest.main(verbosity=2)
