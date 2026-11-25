"""Synthetic regressions for reused computation and real, non-duplicated readings."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from wfcore import benchmark as b, dataproof, registry
from wfcore.checks import Ctx, Result
from wfcore.checks.fsx import no_future_artifacts, single_section_written
from wfcore.gatecache import Receipts
from wfcore.packagefreeze import _sha256
from wfcore.readiness import atomic_json, verify_displays
from wfcore.state import State


class LowOverheadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="medpaper-efficiency-131-")
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name)
        self.pipe = registry.load()
        self.state = State(self.project).create("medpaper", self.pipe.meta["version"], "S07_artifacts")

    def text(self, rel, text):
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def data(self, rel, data):
        atomic_json(self.project / rel, data)

    def test_shared_analysis_input_hashed_once_per_verify_but_fresh_next_call(self):
        from analysis import reproduce as r
        source = self.text("02_data/raw/input.csv", "value\n101\n")
        script = self.text("03_analysis/code/main.py", "# synthetic fixture\n")
        env = {"writer": "medpaper-results-v1", "script": "03_analysis/code/main.py",
               "script_sha256": _sha256(script), "inputs": {"02_data/raw/input.csv": _sha256(source)}}
        for key in ("a", "b", "c"):
            self.data(f"03_analysis/results/{key}.json", {"environment": env, "n": 1})
        with patch.object(r, "_sha256", wraps=_sha256) as digest:
            r.verify(self.project)
            self.assertEqual(sum(Path(c.args[0]) == source for c in digest.call_args_list), 1)
        before = source.stat()
        source.write_text("value\n102\n", encoding="utf-8")
        os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertTrue(any("input changed" in p for p in r.verify(self.project)))

    def test_count_reuses_current_content_and_recounts_same_size_mtime_drift(self):
        source = self.text("02_data/raw/a.csv", "id\na\nb\n")
        spec = {"path": "02_data/raw/a.csv", "kind": "delimited_rows"}
        def cache():
            return dataproof._CountEvidence(self.project, dataproof.inventory(self.project, "02_data/raw"))
        with patch.object(dataproof, "evidence_count", wraps=dataproof.evidence_count) as count:
            first = cache()
            self.assertEqual(first.count(spec, {spec["path"]}), 2)
            self.assertEqual(first.count(spec, {spec["path"]}), 2)
            self.text("07_manuscript/title.md", "Unrelated title correction")
            second = cache()
            self.assertEqual(second.count(spec, {spec["path"]}), 2)
            self.assertEqual(count.call_count, 2)
            stat = source.stat()
            source.write_text("id\na\nc\n", encoding="utf-8")
            os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            self.assertEqual(cache().count(spec, {spec["path"]}), 2)
            self.assertEqual(count.call_count, 3)
            self.assertEqual(cache().count({**spec, "header": False}, {spec["path"]}), 3)
            self.assertEqual(count.call_count, 4)

    def test_unregistered_count_is_not_accepted_from_cache(self):
        source = self.text("02_data/raw/a.csv", "id\na\n")
        cache = dataproof._CountEvidence(self.project, dataproof.inventory(self.project, "02_data/raw"))
        with self.assertRaises(ValueError):
            cache.count({"path": "02_data/raw/a.csv", "kind": "delimited_rows"}, set())

    def test_complex_join_reuse_requires_every_input_and_contract(self):
        source = self.text("02_data/raw/a.csv", "id\na\n")
        output = self.text("02_data/derived/b.csv", "id\na\n")
        analysis = {"join_steps": [{"inputs": [{"path": "02_data/raw/a.csv"}],
                    "output": {"path": "02_data/derived/b.csv"}, "observed": {"rows": 1}}]}
        def cache():
            return dataproof._CountEvidence(self.project, dataproof.inventory(self.project, "02_data/raw"))
        with patch.object(dataproof, "observe_join_steps", return_value=[{"rows": 1}]) as observe:
            first = cache(); self.assertEqual(first.joins(analysis, True), [])
            self.assertEqual(first.joins(analysis, True), []); self.assertEqual(observe.call_count, 1)
            self.assertEqual(cache().joins(analysis, True), []); self.assertEqual(observe.call_count, 2)
            output.write_text("id\nb\n", encoding="utf-8")
            self.assertEqual(cache().joins(analysis, True), []); self.assertEqual(observe.call_count, 3)
            self.data("01_protocol/analysis_contract.json", {"analysis_unit": "events"})
            self.assertEqual(cache().joins(analysis, True), []); self.assertEqual(observe.call_count, 4)

    def prototype_fixture(self):
        template = self.text("04_tables/code/template.py", "# synthetic fixed table layout")
        preview = self.text("01_protocol/prototypes/Table1.md", "| Population | Count |\n| Adults | 10 |")
        result = self.text("03_analysis/results/table.json", '{"n":10}')
        contract = {"question": "Which adults were included in the population?", "population": "Eligible adults",
                    "comparison": "Descriptive population", "measure": "Patient count", "denominator_and_units": "10 eligible adults",
                    "interpretation_limit": "Descriptive characteristics cannot establish causal effects"}
        entry = {"id": "Table 1", "file": "04_tables/main/Table1.xlsx", "reader_contract": contract,
                 "source_results": ["03_analysis/results/table.json"],
                 "prototype_template": {"file": "04_tables/code/template.py", "parameters": {"columns": 2, "orientation": "portrait"}}}
        supplement = copy.deepcopy(entry); supplement["id"] = "Table S1"; supplement["file"] = "04_tables/supplementary/TableS1.xlsx"
        self.plan = {"main_tables": [entry], "supp_tables": [supplement]}
        row = {"id": "Table 1", "preview": "01_protocol/prototypes/Table1.md", "preview_sha256": _sha256(preview),
               "source_hashes": {"03_analysis/results/table.json": _sha256(result)}, "contract_hash": b.contract_hash(entry),
               "template_sha256": _sha256(template), "question": contract["question"], "reader_explanation": "Adults and their counts are clearly described.",
               "denominator_units_missingness": "The denominator is eligible adults.", "encoding_overlap": "No overlapping groups in this table.",
               "layout": "Portrait table with two columns.", "reviewer": "Synthetic executor", "verdict": "PASS"}
        member = {"id": "Table S1", "prototype_of": "Table 1", "contract_hash": b.contract_hash(supplement), "source_hashes": row["source_hashes"]}
        self.review = {"items": [row, member]}
        self.data("01_protocol/artifact_plan.json", self.plan)
        self.data("01_protocol/display_review.json", self.review)

    def test_repeated_supplement_template_can_share_prototype(self):
        self.prototype_fixture()
        self.assertEqual(verify_displays(self.project), [])
        self.text("04_tables/code/template.py", "# changed column layout")
        self.assertTrue(any("template" in p for p in verify_displays(self.project)))

    def test_sharing_cannot_hide_different_layout_or_main_display(self):
        self.prototype_fixture()
        self.plan["supp_tables"][0]["prototype_template"]["parameters"]["columns"] = 3
        self.data("01_protocol/artifact_plan.json", self.plan)
        self.assertTrue(verify_displays(self.project))
        self.prototype_fixture()
        self.plan["main_tables"].append(self.plan["supp_tables"].pop())
        self.data("01_protocol/artifact_plan.json", self.plan)
        self.assertTrue(verify_displays(self.project))

    def display_fixture(self):
        self.prototype_fixture()
        self.plan["supp_tables"] = []
        entry = self.plan["main_tables"][0]
        entry["file"] = "04_tables/main/Table1.csv"
        file = self.text(entry["file"], "Population,Count\nAdults,10\n")
        rendered = self.text(".wf/display_previews/Table1.svg", '<svg><text>Adults</text></svg>')
        row = {"reviewed_file": entry["file"], "sha256": _sha256(file), "rendered_preview": ".wf/display_previews/Table1.svg",
               "rendered_sha256": _sha256(rendered), "contract_hash": b.contract_hash(entry),
               "source_hashes": self.review["items"][0]["source_hashes"], "reader_explanation": "The table describes the eligible adult population.",
               "layout_and_style": "Readable clinical hierarchy", "verdict": "PASS",
               "medical_checks": {"title_and_labels": "Actual eligible adult clinical label",
                                  "denominators_and_summaries": "Counts refer to the eligible adult population.",
                                  "footnotes_and_model_states": "The descriptive count has no fitted model."},
               "visible_wording": {"quote": "Adults", "locator": "row 2", "clinical_reading": "Eligible adult population"}}
        self.data("01_protocol/artifact_plan.json", self.plan)
        self.data("01_protocol/display_review.json", {"final_reviews": {entry["id"]: row}})
        return entry, row

    def test_real_display_reading_referenced_without_new_observations(self):
        entry, old = self.display_fixture()
        report = b.bind_display_findings(self.project, {"reviewer": "Executor"})
        self.assertEqual(set(report["display_findings"]["Table 1"]), {"reuse"})
        resolved = b.resolve_display_findings(self.project, report)
        self.assertEqual(resolved["display_findings"]["Table 1"]["observation"], old["reader_explanation"])
        self.text(entry["file"], "Population,Count\nAdults,11\n")
        with self.assertRaisesRegex(ValueError, "bytes/clinical contract"):
            b.resolve_display_findings(self.project, report)

    def test_result_or_original_observation_drift_blocks_display_reuse(self):
        entry, old = self.display_fixture()
        report = b.bind_display_findings(self.project, {})
        self.text("03_analysis/results/table.json", '{"n":11}')
        with self.assertRaisesRegex(ValueError, "result sources|Result|sources changed"):
            b.resolve_display_findings(self.project, report)
        entry, old = self.display_fixture(); report = b.bind_display_findings(self.project, {})
        old["reader_explanation"] = "Changed original interpretation"
        self.data("01_protocol/display_review.json", {"final_reviews": {"Table 1": old}})
        with self.assertRaisesRegex(ValueError, "changed|Changed"):
            b.resolve_display_findings(self.project, report)

    def test_absent_or_incomplete_reading_does_not_generate_a_pass(self):
        entry, old = self.display_fixture()
        del old["visible_wording"]
        self.data("01_protocol/display_review.json", {"final_reviews": {"Table 1": old}})
        self.assertEqual(b.bind_display_findings(self.project, {})["display_findings"], {})

    def test_internal_polish_log_not_bound_but_real_composed_source_is(self):
        entry, _ = self.display_fixture()
        self.data("08_submission/integration/artifact_plan.json", self.plan)
        for rel in (b.JOURNAL, "06_refs/refs.bib", "08_submission/integration/full_manuscript.md"):
            self.text(rel, "Synthetic reader source")
        for rel in ("06_refs/library.json", "08_submission/target_journal.json", "08_submission/submission_requirements.json"):
            self.data(rel, {})
        with patch.object(b, "dossier", return_value={"comparators": []}):
            before = b.acceptance_inputs(self.project, "journal")
            cache = Receipts(self.project, self.pipe, self.state)
            stage = self.pipe.stage("S22_polish")
            spec = {"check": "executor_acceptance", "layer": "journal"}
            identity = cache.identity(stage, spec)
            self.text("08_submission/integration/polish_log.md", "Internal note changed")
            self.assertEqual(before, b.acceptance_inputs(self.project, "journal"))
            self.assertEqual(identity, cache.identity(stage, spec))
            self.text("08_submission/integration/combined_custom.md", "Actual composed article input")
            self.data("08_submission/bundle/manifest.json", {"items": [{"file": "08_submission/bundle/main.docx", "source_files": ["08_submission/integration/combined_custom.md"]}]})
            self.assertIn("08_submission/integration/combined_custom.md", b.acceptance_inputs(self.project, "journal"))

    def test_pinned_historical_reading_keeps_its_real_old_dependencies(self):
        from test_benchmark_acceptance import BenchmarkTests
        fixture = BenchmarkTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        report = fixture.report()
        report["inputs"] = b.acceptance_inputs(fixture.project, legacy=True, report=report)
        self.assertNotIn("07_manuscript/introduction.md", report["inputs"])
        self.assertFalse(any("missing/stale" in p for p in b.verify_acceptance(fixture.project, report=report)))
        fixture.text("07_manuscript/full_manuscript.md", "Changed scientific manuscript")
        self.assertTrue(any("missing/stale" in p for p in b.verify_acceptance(fixture.project, report=report)))

    def test_new_protocol_needs_one_deviation_source_and_old_diff_stays_bound(self):
        from test_optimization import OptimizationTests
        from wfcore.readiness import writing_sources
        fixture = OptimizationTests(); fixture.setUp(); self.addCleanup(fixture.tearDown)
        fixture.writing_fixture()
        self.assertIn("01_protocol/protocol_diff.md", writing_sources(fixture.project))
        (fixture.project / "01_protocol/protocol_diff.md").unlink()
        sources = writing_sources(fixture.project)
        self.assertIn("01_protocol/protocol_final.md", sources)
        self.assertNotIn("01_protocol/protocol_diff.md", sources)

    def test_preexisting_drafts_are_not_blocking_or_deleted(self):
        file = self.text("07_manuscript/results.md", "An existing author draft")
        stage = self.pipe.stage("S01_intake")
        result = no_future_artifacts(Ctx(self.pipe, self.state, self.project, stage, {}))
        self.assertFalse(result.blocking); self.assertEqual(result.severity, "warn")
        self.state.data["current"] = "S08_methods"
        result = single_section_written(Ctx(self.pipe, self.state, self.project, self.pipe.stage("S08_methods"), {}))
        self.assertFalse(result.blocking); self.assertEqual(file.read_text(), "An existing author draft")

    def test_pure_check_survives_two_minutes_but_changed_bytes_do_not(self):
        source = self.text("07_manuscript/note.md", "# Note\nActual text")
        cache = Receipts(self.project, self.pipe, self.state)
        stage = self.pipe.stage("S17_assemble"); spec = {"check": "md_sections", "path": "07_manuscript/note.md"}
        identity = cache.identity(stage, spec)
        cache.put(identity, Result(True, "md_sections"))
        cache.new[identity]["at"] = time.time() - 600
        self.assertIsNotNone(cache.get(identity))
        source.write_text("# Note\nChanged text", encoding="utf-8")
        self.assertIsNone(cache.get(cache.identity(stage, spec)))

    def test_new_stage_outputs_no_duplicate_logs(self):
        outputs = self.pipe.all_declared_outputs()
        for rel in ("01_protocol/protocol_diff.md", "05_figures/moved_to_legend.md", "08_submission/integration/polish_log.md"):
            self.assertNotIn(rel, outputs)


if __name__ == "__main__": unittest.main(verbosity=2)
