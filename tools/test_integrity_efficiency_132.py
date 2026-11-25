"""Real-file regression cases for trustworthy counts and bounded display reuse."""
import copy
import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import test_low_overhead_131 as fixtures
from wfcore import benchmark as b, dataproof, datasources
from wfcore.gatecache import Receipts
from wfcore.packagefreeze import _sha256


class IntegrityEfficiencyTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.LowOverheadTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.project = self.f.project

    def test_forged_disk_counts_cannot_turn_two_rows_into_two_hundred(self):
        f = self.f
        f.text("02_data/raw/input.csv", "id\na\nb\n")
        f.data("02_data/raw/count.json", {"total": 2})
        inventory = dataproof.inventory(self.project, "02_data/raw")
        digest = dataproof.bundle_sha256(inventory)
        received = {"path": "02_data/raw/input.csv", "kind": "delimited_rows"}
        expected = {"path": "02_data/raw/count.json", "kind": "json_pointer_integer", "pointer": "/total"}
        source = {"id": "all", "type": "user_provided", "locator": "Authorized synthetic complete dataset",
                  "retrieved_at": "2026-11-25T00:00:00+00:00", "source_total_expected": 2,
                  "records_requested": 2, "records_received": 2, "source_total_evidence": expected,
                  "received_count_evidence": [received], "complete": True, "truncation_applied": False,
                  "pagination": {"applicable": False}}
        manifest = {"schema_version": 1, "requested_scope": dataproof.FULL_SCOPE, "status": "complete",
                    "protocol_population": "Every available row of the authorized synthetic study dataset.",
                    "acquisition_method": "user_provided", "pilot": {"used": False}, "sources": [source],
                    "raw_files": inventory, "acquisition_files": [], "raw_bundle_sha256": digest,
                    "analysis_dataset": {"primary_source_id": "all", "n_rows": 2,
                                         "excluded_after_acquisition": 0, "relationship": "one_record_per_analysis_row"}}
        summary = {"n_rows": 2, "source_hash": digest, "acquisition_scope": dataproof.FULL_SCOPE, "acquisition_status": "complete"}
        f.data(dataproof.MANIFEST_REL, manifest); f.data(dataproof.SUMMARY_REL, summary)
        result = dataproof.validate(self.project, f.state)
        self.assertTrue(result.ok, result.problems)
        # Construct an otherwise valid v1.31 on-disk cache identity, then lie in its values.
        rules = [_sha256(Path(dataproof.__file__)).lower(), _sha256(Path(datasources.__file__)).lower()]
        hashes = {row["path"]: row["sha256"].lower() for row in inventory}
        entries = {}
        for spec in (expected, received):
            key = hashlib.sha256(json.dumps(["count", spec, {spec["path"]: hashes[spec["path"]]}, rules], sort_keys=True).encode()).hexdigest()
            entries[key] = 200
        f.data(".wf/data_count_evidence.json", {"schema_version": 1, "entries": entries})
        cache_bytes = (self.project / ".wf/data_count_evidence.json").read_bytes()
        for name in ("source_total_expected", "records_requested", "records_received"): source[name] = 200
        manifest["analysis_dataset"]["n_rows"] = summary["n_rows"] = 200
        f.data(dataproof.MANIFEST_REL, manifest); f.data(dataproof.SUMMARY_REL, summary)
        with patch.object(dataproof, "evidence_count", wraps=dataproof.evidence_count) as recount:
            result = dataproof.validate(self.project, f.state)
            self.assertFalse(result.ok)
            self.assertEqual(recount.call_count, 2)
        self.assertEqual(cache_bytes, (self.project / ".wf/data_count_evidence.json").read_bytes())

    def test_display_index_reads_each_product_once(self):
        f = self.f; entry, old = f.display_fixture()
        plan, rows, actual_paths = {"main_tables": []}, {}, set()
        for i in range(20):
            item = copy.deepcopy(entry); item.update(id=f"Table {i+1}", file=f"04_tables/main/Table{i+1}.csv")
            path = f.text(item["file"], f"Population,Count\nAdults,{i+10}\n")
            actual_paths.add(path)
            row = copy.deepcopy(old); row.update(reviewed_file=item["file"], sha256=_sha256(path))
            plan["main_tables"].append(item); rows[item["id"]] = row
        f.data("01_protocol/artifact_plan.json", plan)
        f.data("01_protocol/display_review.json", {"final_reviews": rows})
        with patch.object(b, "_sha256", wraps=_sha256) as digests, patch.object(b, "load", wraps=b.load) as loads:
            report = b.bind_display_findings(self.project, {})
        self.assertEqual(len(report["display_findings"]), 20)
        self.assertEqual(sum(Path(c.args[0]) in actual_paths for c in digests.call_args_list), 20)
        self.assertEqual(sum(c.args[1] == "01_protocol/artifact_plan.json" for c in loads.call_args_list), 1)
        self.assertEqual(sum(c.args[1] == "01_protocol/display_review.json" for c in loads.call_args_list), 1)
        self.assertEqual(len(b.resolve_display_findings(self.project, report)["display_findings"]), 20)

    def test_default_reuse_id_binds_original_preview_in_gate_identity(self):
        entry, old = self.f.display_fixture()
        report = b.bind_display_findings(self.project, {})
        del report["display_findings"][entry["id"]]["reuse"]["id"]
        self.f.data(b.acceptance_rel("science"), report)
        cache = Receipts(self.project, self.f.pipe, self.f.state)
        spec = {"check": "executor_acceptance"}
        with patch.object(b, "acceptance_files", return_value=set()):
            before = cache.identity(self.f.pipe.stage("S17_assemble"), spec)
            self.f.text(old["rendered_preview"], '<svg><text>Changed clinical labels</text></svg>')
            self.assertNotEqual(before, cache.identity(self.f.pipe.stage("S17_assemble"), spec))
        with self.assertRaisesRegex(ValueError, "stale"):
            b.resolve_display_findings(self.project, report)

    def test_unsafe_reference_is_rejected_before_any_read(self):
        with patch.object(b, "load", side_effect=AssertionError("Do not read an unapproved reference")):
            with self.assertRaises(ValueError):
                b.display_reference_inputs(self.project, {"Table 1": {"reuse": {"path": "../secret.json"}}})

    def test_complete_new_reading_never_loads_unused_corrupt_old_report(self):
        entry, old = self.f.display_fixture()
        self.f.text("01_protocol/display_review.json", "Interrupted optional old report")
        fresh = {"display_findings": {entry["id"]: old}}
        with patch.object(b, "load", wraps=b.load) as reads:
            report = b.bind_display_findings(self.project, fresh)
        self.assertEqual(report["display_findings"][entry["id"]], old)
        self.assertFalse(any(c.args[1] == "01_protocol/display_review.json" for c in reads.call_args_list))
        self.assertEqual(b.bind_display_findings(self.project, {})["display_findings"], {})

    def test_forged_join_cache_cannot_replace_actual_observation(self):
        import test_design_data_126 as design
        fixture = design.DesignDataTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        analysis = fixture.csvs()
        observed = dataproof.observe_join_steps(fixture.project, analysis)
        analysis["join_steps"][0]["observed"] = copy.deepcopy(observed[0])
        analysis["join_steps"][0]["observed"]["output"]["unique_units"] = 999
        inventory = dataproof.inventory(fixture.project, "02_data/raw")
        cache = dataproof._CountEvidence(fixture.project, inventory)
        sources = {spec["path"] for step in analysis["join_steps"] for spec in [*step["inputs"], step["output"]]}
        key = cache.key("joins", analysis, sources)
        from wfcore.readiness import atomic_json
        atomic_json(fixture.project / ".wf/data_count_evidence.json", {"schema_version": 1,
                    "entries": {key: [analysis["join_steps"][0]["observed"]]}})
        with patch.object(dataproof, "observe_join_steps", wraps=dataproof.observe_join_steps) as actual:
            problems = dataproof._CountEvidence(fixture.project, inventory).joins(analysis, True)
            self.assertTrue(problems)
            self.assertEqual(actual.call_count, 1)

    def journal_fixture(self):
        f = self.f
        f.data("08_submission/integration/artifact_plan.json", {})
        for rel in (b.JOURNAL, "06_refs/refs.bib", "08_submission/bundle/main.docx", "08_submission/bundle/helper.txt"):
            f.text(rel, "Synthetic source for dependency checks only")
        for rel in ("06_refs/library.json", "08_submission/target_journal.json", "08_submission/submission_requirements.json"):
            f.data(rel, {})
        self.manifest = {"items": [{"file": "08_submission/bundle/main.docx", "role": "manuscript"},
                                   {"file": "08_submission/bundle/helper.txt", "role": "internal", "upload": False}]}
        f.data("08_submission/bundle/manifest.json", self.manifest)

    def test_only_uploads_and_actual_dependencies_in_new_acceptance(self):
        self.journal_fixture()
        inputs = lambda: b.acceptance_inputs(self.project, "journal", final=True, report={"acceptance_version": 3})
        with patch.object(b, "dossier", return_value={"comparators": []}):
            first = inputs()
            self.f.text("08_submission/bundle/helper.txt", "Unrelated helper updated")
            self.assertEqual(first, inputs())
            self.manifest["items"][0]["source_files"] = ["08_submission/bundle/helper.txt"]
            self.f.data("08_submission/bundle/manifest.json", self.manifest)
            bound = inputs()
            self.f.text("08_submission/bundle/helper.txt", "Actual source updated")
            self.assertNotEqual(bound, inputs())
            first = inputs()
            self.f.text("08_submission/bundle/main.docx", "Actual upload updated")
            self.assertNotEqual(first, inputs())
            first = inputs(); self.manifest["items"][1]["upload"] = True
            self.f.data("08_submission/bundle/manifest.json", self.manifest)
            self.assertNotEqual(first, inputs())

    def test_historical_acceptance_keeps_original_helper_binding(self):
        self.journal_fixture()
        with patch.object(b, "dossier", return_value={"comparators": []}):
            inputs = lambda: b.acceptance_inputs(self.project, "journal", final=True, report={"acceptance_version": 2})
            before = inputs()
            self.f.text("08_submission/bundle/helper.txt", "Old report really did bind this file")
            self.assertNotEqual(before, inputs())

    def test_true_build_receipt_dependency_outside_integration_stays_bound(self):
        self.journal_fixture()
        helper = self.f.text("08_submission/custom/actual_source.md", "Real composed custom manuscript")
        self.f.data(".wf/build_receipts.json", {"08_submission/bundle/main.docx": {"sources": {str(helper): _sha256(helper)}}})
        with patch.object(b, "dossier", return_value={"comparators": []}):
            inputs = lambda: b.acceptance_inputs(self.project, "journal", final=True, report={"acceptance_version": 3})
            before = inputs()
            helper.write_text("Changed actual source", encoding="utf-8")
            self.assertNotEqual(before, inputs())


if __name__ == "__main__": unittest.main(verbosity=2)
