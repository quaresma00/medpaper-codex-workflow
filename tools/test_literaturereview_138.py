"""Synthetic literature decisions with real local discovery/registration paths."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import sys
import unittest
from unittest.mock import patch

from pubmed import build_library, eutils
import test_evidence_135 as fixture
from wfcore import benchmark, literaturereview as review
from wfcore.readiness import atomic_json, load
from wfcore.state import State


class LiteratureTests(unittest.TestCase):
    def setUp(self):
        self.fake = fixture.EvidenceTests()
        self.fake.setUp()
        self.addCleanup(self.fake.doCleanups)
        self.project = self.fake.root
        self.state = State(self.project).create("medpaper", "1.38.0", "S17_assemble")
        self.passage = "The earlier screening study evaluated referral criteria [@prior]."
        self.doc = {
            "benchmark_version":1, "closest_citekey":"prior", "comparators":[{"citekey":"prior"}],
            "adaptation":{"references":{"roles":[
                {"id":"earlier", "required":True, "section":"introduction", "citekeys":["prior"],
                 "claim":"How earlier studies defined referral", "passage":self.passage}]}}}
        self.entries = [{"citekey":"prior", "pmid":"1001", "abstract":"Referral policies were compared among adults."},
                        {"citekey":"opposing", "pmid":"1002", "abstract":"A second cohort found no benefit of referral."}]
        self.usage = {"uncited_reasons":{"opposing":"Other studies already cover the same evidence."}}
        self.fake.write(benchmark.SCIENCE, "```json\n" + json.dumps(self.doc) + "\n```")
        self.fake.write("01_protocol/feasibility.md", "Prior work [@pmid1001; @pmid1002].")
        self.fake.write("07_manuscript/introduction.md", self.passage)
        self.fake.write("07_manuscript/full_manuscript.md", "# Introduction\n\n" + self.passage)

    def write(self):
        atomic_json(self.project/"06_refs/library.json", {"entries":self.entries})
        atomic_json(self.project/review.USAGE, self.usage)

    def broad(self):
        self.entries.extend({"pmid":str(i), "citekey":"extra"+str(i)} for i in range(2001,2044))
        self.write()

    def scarce(self):
        one = self.fake.search(("1001",), query="rare study")
        two = self.fake.search(("1001","1002","1003"), query="alternative synonyms")
        self.usage["scarcity"] = {"searches":[one["cache_file"],two["cache_file"]],
            "expansion":"Alternative names without the setting restriction.",
            "limitations":"Comparative evidence is limited to two cohorts.",
            "excluded":{"1003":"No clinical comparison."}}
        self.write()
        return two

    def decision(self):
        return {"decision":"different_scope", "axis":"outcome", "passage":self.passage,
                "difference":"The prior referral criteria question differs from patient benefit.",
                "implication":"Our design cannot establish a benefit for patients.",
                "excerpt":"A second cohort found no benefit of referral."}

    def test_complete_library_cannot_hide_opposing_evidence(self):
        self.broad()
        self.assertEqual(benchmark.coverage(self.project,library_only=True), [])
        self.assertIn("opposing", " ".join(benchmark.coverage(self.project)))
        self.usage["source_review"] = {"opposing":self.decision()}
        self.write()
        self.assertEqual(benchmark.coverage(self.project), [])
        self.usage["source_review"]["opposing"]["excerpt"] = "This invented passage is absent from the source."
        self.write()
        self.assertIn("abstract", " ".join(benchmark.coverage(self.project)))

    def test_substitute_needs_both_actual_sources_and_an_actual_passage(self):
        self.broad()
        decision = dict(self.decision(),decision="covered",covered_by="prior")
        self.usage["source_review"] = {"opposing":decision}
        self.write()
        self.assertIn("substitute"," ".join(benchmark.coverage(self.project)))
        decision["replacement_excerpt"] = self.entries[0]["abstract"]
        self.write()
        self.assertEqual(benchmark.coverage(self.project), [])
        decision["passage"] = "Old deleted claim about referral thresholds [@prior]."
        self.write()
        self.assertIn("opposing"," ".join(benchmark.coverage(self.project)))

    def test_unplanned_deep_read_and_hidden_or_partial_citations(self):
        self.broad()
        self.fake.write("01_protocol/feasibility.md", "Only the first report [@pmid1001].")
        atomic_json(self.project/"06_refs/deepread/deepread_index.json", {"selected":[{"citekey":"opposing"}]})
        self.assertIn("opposing", " ".join(benchmark.coverage(self.project)))
        passage = "Another cohort saw no referral benefit in adults @opposing"
        self.usage["source_review"] = {"opposing":{"passage":passage}}
        self.write()
        for text in (f"<!-- {passage} -->", passage+"Extra", "```\n"+passage+"\n```"):
            self.fake.write("07_manuscript/full_manuscript.md", "# Introduction\n"+self.passage+"\n\n"+text)
            self.assertIn("opposing", " ".join(benchmark.coverage(self.project)))
        self.fake.write("07_manuscript/full_manuscript.md", "# Introduction\n"+self.passage+"\n\n"+passage+".")
        self.assertEqual(benchmark.coverage(self.project), [])

    def test_full_text_excerpt_cannot_be_reused_after_registration_changes(self):
        record = self.fake.fulltext()
        self.assertTrue(self.fake.read(record).ok)
        self.assertTrue(review._source_excerpt(self.project, record, "Synthetic study. Synthetic study."))
        path = self.project/record["fulltext"]
        path.write_bytes(path.read_bytes()+b"\n")
        self.assertFalse(review._source_excerpt(self.project, record, "Synthetic study. Synthetic study."))

    def test_additional_priority_and_feasibility_hit_outside_library(self):
        self.broad()
        self.fake.search(("3333",), query="adjacent", abstract=self.entries[1]["abstract"])
        self.fake.write("01_protocol/feasibility.md", "Additional work [@pmid3333].")
        self.usage["priority_sources"] = ["opposing"]
        self.write()
        errors = " ".join(benchmark.coverage(self.project))
        self.assertIn("pmid3333", errors)
        self.assertIn("opposing", errors)
        self.usage["source_review"] = {"pmid3333":self.decision(), "opposing":self.decision()}
        self.write()
        self.assertIn("copied", " ".join(benchmark.coverage(self.project)))
        self.usage["source_review"]["pmid3333"]["difference"] = "The external setting used post-discharge referrals."
        self.write()
        self.assertEqual(benchmark.coverage(self.project), [])

    def test_real_extension_allows_sparse_pool_but_not_an_unresolved_gap(self):
        self.scarce()
        self.assertEqual(benchmark.coverage(self.project, library_only=True), [])
        self.assertIn("opposing", " ".join(benchmark.coverage(self.project)))
        self.usage["scarcity"]["excluded"] = {}
        self.write()
        self.assertIn("screened PMID", " ".join(benchmark.coverage(self.project,library_only=True)))
        self.usage["scarcity"]["searches"] = self.usage["scarcity"]["searches"][:1]*2
        self.write()
        self.assertIn("Expand", " ".join(benchmark.coverage(self.project,library_only=True)))

    def test_modified_search_cannot_support_scarcity(self):
        row = self.scarce()
        path = self.project / row["cache_file"]
        path.write_text('{"esearchresult":{}}',encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed discovery response"):
            benchmark.coverage(self.project,library_only=True)

    def test_truncated_or_unbound_search_cannot_support_scarcity(self):
        row = self.scarce()
        path = self.project / row["cache_file"]
        manifest = eutils.load_manifest()
        latest = manifest["queries"][-1]
        data = json.loads(path.read_bytes())
        data["esearchresult"]["count"] = "300"
        atomic_json(path, data)
        latest.update(count=300,cache_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        atomic_json(eutils.manifest_path(), manifest)
        self.assertIn("Truncated", " ".join(benchmark.coverage(self.project, library_only=True)))
        data["esearchresult"]["count"] = "3"
        atomic_json(path, data)
        latest.update(count=3,cache_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        del latest["fetch_files"]
        atomic_json(eutils.manifest_path(), manifest)
        self.assertIn("Missing original", " ".join(benchmark.coverage(self.project, library_only=True)))

    def test_query_builder_binds_discovery_for_nonlibrary_candidates(self):
        query = "adjacent clinical reports"
        row = self.fake.search(("9999",), query=query)
        with patch.object(sys, "argv", ["build_library", "--add-query", query, "--retmax", "50"]), redirect_stdout(StringIO()):
            self.assertEqual(build_library.main(), 0)
        self.assertEqual(eutils.load_manifest()["queries"][-1]["fetch_files"], row["fetch_files"])
        self.broad()
        self.usage["priority_sources"] = ["pmid9999", "unknownSource"]
        self.write()
        self.assertIn("unknownSource", " ".join(benchmark.coverage(self.project,library_only=True)))
        path = self.project / next(iter(row["fetch_files"]))
        path.write_bytes(path.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError, "changed discovery response"):
            benchmark.coverage(self.project, library_only=True)

    def test_doi_aliases_do_not_inflate_the_pool(self):
        self.entries[0].update(doi="10.0000/CaseStudy")
        self.entries[1].update(doi="10.0000/casestudy")
        self.broad()
        self.assertIn("DOI aliases", " ".join(benchmark.coverage(self.project,library_only=True)))
        lib = {"entries":[self.entries[0]]}
        self.assertEqual(build_library.add_records(lib, self.entries[1:2]), (0,0,1))

    def test_explicit_and_old_locked_floors_never_become_waivable(self):
        self.scarce()
        self.assertEqual(review.seal_limits(self.project, {})["pool_policy"], "search_signal")
        atomic_json(self.project / review.LOCK, {"library_floor":45})
        self.assertIn("minimum45", " ".join(benchmark.coverage(self.project, library_only=True)))
        with self.assertRaisesRegex(ValueError,"Do not lower"):
            review.seal_limits(self.project, {})
        self.state.set_config("reflib_min", "65")
        atomic_json(self.project / review.LOCK, review.seal_limits(self.project, {}))
        self.state.set_config("reflib_min", "45")
        self.assertIn("minimum65", " ".join(benchmark.coverage(self.project,library_only=True)))
        with self.assertRaisesRegex(ValueError, "Do not lower"):
            review.seal_limits(self.project, {})

    def test_legacy_is_readable_and_explicit_review_is_read_only(self):
        self.broad()
        self.state.data.update(engine_pin="1.37.0")
        self.state.save()
        before = self.state.file.read_bytes()
        self.assertEqual(benchmark.coverage(self.project), [])
        self.assertIn("opposing", " ".join(benchmark.coverage(self.project, enforce=True)))
        self.assertEqual(before,self.state.file.read_bytes())

    def test_default_number_is_still_binding_if_explicitly_declared(self):
        self.scarce()
        lock = review.seal_limits(self.project, {"library_floor":45})
        self.assertEqual(lock["pool_policy"], "explicit")
        atomic_json(self.project / review.LOCK, lock)
        self.assertIn("minimum45", " ".join(benchmark.coverage(self.project,library_only=True)))
        self.state.data["stages"]["S07_artifacts"] = {"status":"done"}
        self.state.save()
        (self.project / review.LOCK).unlink()
        with self.assertRaisesRegex(ValueError, "Missing S07"):
            benchmark.coverage(self.project,library_only=True)

    def test_usage_cli_preserves_source_and_search_evidence(self):
        self.scarce()
        del self.usage["uncited_reasons"]
        self.write()
        with patch.object(sys, "argv", ["build_library", "--uncited-reason", "opposing",
                                       "A different intervention and target population."]), redirect_stdout(StringIO()):
            self.assertEqual(build_library.main(), 0)
        data = load(self.project,review.USAGE)
        self.assertEqual(data["scarcity"], self.usage["scarcity"])
        self.assertIn("opposing", data["uncited_reasons"])


if __name__ == "__main__":
    unittest.main()
