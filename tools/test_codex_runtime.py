"""Codex lifecycle, bounded traversal and quality-preserving execution regressions."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bootstrap
import medpaper_launcher as launcher
import package
from wfcore import checks, gatecache, gates, registry, revision, timings
from wfcore.state import State


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="medpaper-codex-runtime-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def put(self, relative, text="Synthetic fixture"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_package_never_enters_research_archives_environments_or_unrelated_skills(self):
        keep = {"README.md", "tools/wf.py", "reference/example.md", "project/.gitkeep",
                ".agents/skills/medpaper-codex-pipeline/SKILL.md"}
        for rel in keep:
            self.put(rel)
        omitted = {"project/private.csv", "dist/archive/file.py", ".venv/Lib/file.py",
                   ".git/objects/object", "tools/__pycache__/compiled.pyc", ".env",
                   ".agents/skills/medpaper-codex-pipeline-other/SKILL.md"}
        for rel in omitted:
            self.put(rel)
        actual_scandir = os.scandir
        visited = []

        def scan(path):
            visited.append(Path(path).relative_to(self.root).as_posix())
            return actual_scandir(path)

        with patch.object(package, "ROOT", self.root), patch.object(package.os, "scandir", side_effect=scan):
            found = package.included_files(self.root / "dist/release.zip")
        self.assertEqual({p.relative_to(self.root).as_posix() for p in found}, keep)
        self.assertFalse(set(visited) & {"project", "dist", ".venv", ".git", "tools/__pycache__"})

    def test_source_junction_is_rejected_without_following_it(self):
        if os.name != "nt":
            self.skipTest("Windows junction")
        outside = self.put("outside/private.txt").parent
        source = self.root / "reference"
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(source), str(outside)],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.addCleanup(os.rmdir, source)
        with patch.object(package, "ROOT", self.root), self.assertRaisesRegex(ValueError, "junction"):
            package.included_files(self.root / "release.zip")
        self.assertEqual((outside / "private.txt").read_text(), "Synthetic fixture")

    def make_release(self, installed="1.0.0"):
        old = self.put("workspace/tools/retired_helper.py", "old managed file")
        self.put("workspace/pipeline/pipeline.toml", f'[meta]\nname="medpaper"\nversion="{installed}"\n')
        self.put("workspace/.agents/skills/medpaper-codex-pipeline/SKILL.md", '---\nname: medpaper-codex-pipeline\n---\n')
        self.put("workspace/tools/wf.py", "old entry")
        baseline = {"schema_version": 1, "files": {str(p.relative_to(self.root / "workspace")).replace("\\", "/"):
                     hashlib.sha256(p.read_bytes()).hexdigest() for p in (old, self.root / "workspace/tools/wf.py",
                                                                         self.root / "workspace/pipeline/pipeline.toml")}}
        self.put("workspace/.medpaper-engine.json", json.dumps(baseline))
        archive = self.root / "release.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            cfg = '[meta]\nname="medpaper"\nversion="2.0.0"\n'
            zf.writestr("medpaper-codex/pipeline/pipeline.toml", cfg)
            zf.writestr("medpaper-codex/tools/wf.py", "new entry")
            zf.writestr("medpaper-codex/.medpaper-engine.json", json.dumps({"schema_version": 1, "files": {
                "tools/wf.py": hashlib.sha256(b"new entry").hexdigest(),
                "pipeline/pipeline.toml": hashlib.sha256(cfg.encode()).hexdigest()}}))
        return archive, old

    def test_refresh_retires_only_verified_owned_files_and_preserves_study_and_helpers(self):
        archive, old = self.make_release()
        sentinels = [self.put("workspace/project/.wf/state.json", '{"engine_pin":"old","current":"S19"}'),
                     self.put("workspace/project/raw.csv", "Private study sentinel"),
                     self.put("workspace/tools/user_helper.py", "User code")]
        before = {p: p.read_bytes() for p in sentinels}
        with patch.object(launcher, "ARCHIVE", archive):
            self.assertTrue(launcher.refresh_existing(self.root / "workspace"))
            self.assertFalse(launcher.refresh_existing(self.root / "workspace"))
        self.assertFalse(old.exists())
        self.assertEqual({p: p.read_bytes() for p in sentinels}, before)

    def test_modified_managed_file_blocks_refresh_before_any_replacement(self):
        archive, old = self.make_release()
        old.write_text("Unreviewed maintenance changes")
        with patch.object(launcher, "ARCHIVE", archive), self.assertRaisesRegex(RuntimeError, "modified"):
            launcher.refresh_existing(self.root / "workspace")
        self.assertEqual((self.root / "workspace/tools/wf.py").read_text(), "old entry")
        self.assertTrue(old.exists())

    def test_inventory_gap_and_duplicate_release_paths_rejected(self):
        archive, _ = self.make_release()
        with zipfile.ZipFile(archive, "a") as zf:
            zf.writestr("medpaper-codex/tools/extra.py", "unbound file")
        with zipfile.ZipFile(archive) as zf, self.assertRaisesRegex(RuntimeError, "inventory"):
            launcher.verified_members(zf)
        with zipfile.ZipFile(archive, "a") as zf:
            zf.writestr("medpaper-codex/tools/EXTRA.py", "case collision")
        with zipfile.ZipFile(archive) as zf, self.assertRaisesRegex(RuntimeError, "duplicate"):
            launcher.verified_members(zf)

    def test_failed_install_restores_earlier_files(self):
        old = self.put("skill/asset", "previous")
        new = self.put("staged/asset", "replacement")
        with self.assertRaises(OSError):
            launcher.replace_group([(new, old), (self.root / "missing", self.root / "skill/script")])
        self.assertEqual(old.read_text(), "previous")

    def test_older_global_release_never_downgrades_current_project(self):
        archive, old = self.make_release(installed="3.0.0")
        with patch.object(launcher, "ARCHIVE", archive):
            self.assertFalse(launcher.refresh_existing(self.root / "workspace"))
        self.assertTrue(old.exists())
        self.assertEqual(launcher.pipeline_version(self.root / "workspace"), "3.0.0")

    def test_similar_filenames_do_not_authorize_upgrading_an_unrelated_engine(self):
        self.put("workspace/pipeline/pipeline.toml", '[meta]\nname="medpaper"\nversion="1.0.0"\n')
        self.put("workspace/tools/wf.py", "An unrelated user's engine")
        workspace = self.root / "workspace"
        self.assertFalse(launcher.is_pipeline(workspace))
        with self.assertRaisesRegex(RuntimeError, "not a recognized Codex"):
            launcher.refresh_existing(workspace)
        self.assertEqual((workspace / "tools/wf.py").read_text(), "An unrelated user's engine")
        self.put("workspace/.agents/skills/medpaper-codex-pipeline/SKILL.md", '---\nname: medpaper-codex-pipeline\n---\n')
        self.assertTrue(launcher.is_pipeline(workspace))
        self.put("workspace/pipeline/pipeline.toml", '[meta]\nname="medpaper"\nruntime="another-host"\nversion="1.0.0"\n')
        self.assertFalse(launcher.is_pipeline(workspace))

    def test_archive_paths_cannot_escape_or_use_windows_drive_syntax(self):
        for entry in ("medpaper-codex/../escape.py", "medpaper-codex/C:/escape.py", "medpaper-codex/..\\escape.py"):
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as zf:
                zf.writestr(entry, "Synthetic unsafe member")
            stream.seek(0)
            with zipfile.ZipFile(stream) as zf, self.assertRaises(RuntimeError):
                launcher.safe_members(zf)

    def test_bootstrap_default_smoke_full_suite_is_explicit_and_failure_stops(self):
        for args, full in (([], False), (["--skip-selftest"], False), (["--full-selftest"], True)):
            calls = []
            with patch.object(sys, "argv", ["bootstrap.py", *args]), \
                 patch.object(bootstrap, "create_venv", return_value=True), \
                 patch.object(bootstrap, "install_dependencies", return_value=True), \
                 patch.object(bootstrap, "run", side_effect=lambda cmd, label: calls.append(cmd) or True), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(bootstrap.main(), 0)
            self.assertTrue(any("tools/smoke.py" in cmd for cmd in calls))
            self.assertEqual(any("tools/selftest.py" in cmd for cmd in calls), full)
        calls = []
        with patch.object(sys, "argv", ["bootstrap.py", "--full-selftest"]), \
             patch.object(bootstrap, "create_venv", return_value=True), \
             patch.object(bootstrap, "install_dependencies", return_value=True), \
             patch.object(bootstrap, "run", side_effect=lambda cmd, label: calls.append(cmd) or False), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(bootstrap.main(), 1)
        self.assertEqual(len(calls), 1)

    def revision_fixture(self):
        pipe = registry.load()
        state = State(self.root).create("medpaper", pipe.meta["version"], "S19_human_review")
        rel = "07_manuscript/methods.md"
        source = self.put(rel, "# Methods\n\nSynthetic source.")
        rec = {"schema_version": 2, "status": "active", "round_id": "R001", "review_stage": state.current,
               "items": [], "allowed_files": [rel], "baseline": revision.snapshot(self.root),
               "checks": [{"stage": "S08_methods", "spec": {"check": "md_sections", "path": rel, "headings": ["Methods"]}}]}
        path = self.put(".wf/revisions/R001.json", json.dumps(rec))
        return pipe, state, rec, path, source

    def test_revision_shares_initial_snapshot_and_still_checks_final_drift(self):
        pipe, state, rec, path, source = self.revision_fixture()
        with patch.object(revision, "snapshot", wraps=revision.snapshot) as scan, \
             patch.object(gatecache, "_sha256", wraps=gatecache._sha256) as hashed, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(revision.check_round(self.root, pipe, state, path, rec), 0)
        self.assertEqual(scan.call_count, 2)
        self.assertEqual(sum(call.args[0] == source for call in hashed.call_args_list), 3)
        with patch.object(revision, "snapshot", wraps=revision.snapshot) as scan, \
             patch.object(revision, "validate", side_effect=AssertionError("unchanged round reran")), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(revision.check_round(self.root, pipe, state, path, rec), 0)
        self.assertEqual(scan.call_count, 1)
        stat = source.stat()
        source.write_text("# Changed\n\nSynthetic source.")
        os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(revision.check_round(self.root, pipe, state, path, rec), 2)

    def test_failure_of_required_inputs_does_not_execute_costly_dependants(self):
        pipe, state, rec, _, _ = self.revision_fixture()
        rec["checks"] = [{"stage": "S08_methods", "spec": {"check": "outputs_exist"}},
                         {"stage": "S08_methods", "spec": {"check": "reference_provenance"}}]
        with patch.object(gatecache.Receipts, "_read_engine", side_effect=AssertionError("unused cache scanned engine")):
            results, _, _ = revision.validate(self.root, pipe, state, rec)
        self.assertEqual([r.check for r in results], ["revision_scope_unchanged", "outputs_exist", "dependent_checks_pending"])
        self.assertTrue(any(r.blocking for r in results))

    def test_later_check_cannot_change_previously_checked_source(self):
        pipe, state, rec, _, source = self.revision_fixture()
        rec["checks"].append({"stage": "S08_methods", "spec": {"check": "synthetic_mutator"}})
        checks.load_all()

        def mutate(ctx):
            source.write_text("Missing required heading after a later check")
            return checks.Result(True, "synthetic_mutator")

        with patch.dict(checks.REGISTRY, {"synthetic_mutator": mutate}):
            results, _, _ = revision.validate(self.root, pipe, state, rec)
        self.assertTrue(any(r.check == "md_sections" and r.blocking for r in results))
        self.assertTrue(any(r.check == "validation_source_drift" and r.blocking for r in results))

    def test_measurements_read_only_and_no_claim_of_tokens_or_approval(self):
        pipe, state, rec, path, _ = self.revision_fixture()
        with contextlib.redirect_stdout(io.StringIO()):
            revision.check_round(self.root, pipe, state, path, rec)
        before = state.file.read_bytes()
        measured = timings.report(self.root, 1)
        self.assertEqual(len(measured["slow_checks"]), 1)
        self.assertGreaterEqual(measured["slow_checks"][0]["seconds"], 0)
        self.assertEqual(state.file.read_bytes(), before)
        self.assertNotIn("tokens", measured)

    def test_review_snapshot_and_file_inventory_prune_excluded_subtrees(self):
        from wfcore import reviewguard
        from wfcore.checks.fsx import no_orphans
        pipe, state, rec, path, source = self.revision_fixture()
        excluded = ("06_refs/cache", "08_submission/journal_archives", "08_submission/releases")
        for prefix in excluded:
            self.put(f"{prefix}/nested/item.txt")
        self.put("02_data/raw/data.csv")
        real_scandir = os.scandir
        visited = []

        def scan(path):
            visited.append(Path(path).relative_to(self.root).as_posix())
            return real_scandir(path)

        with patch.object(revision.os, "scandir", side_effect=scan):
            frozen = reviewguard.snapshot(self.root)
        self.assertIn(source.relative_to(self.root).as_posix(), frozen)
        self.assertFalse(set(visited) & {*excluded, "02_data/raw"})
        visited.clear()
        context = checks.Ctx(pipe, state, self.root, pipe.stage("S08_methods"), {})
        with patch.object(revision.os, "scandir", side_effect=scan):
            self.assertTrue(no_orphans(context).ok)
        self.assertFalse(set(visited) & {*excluded, "02_data/raw", ".wf"})
        self.put("unexpected/private.txt")
        self.assertFalse(no_orphans(context).ok)
        source.write_text("Changed medical source")
        with self.assertRaisesRegex(ValueError, "changed during independent"):
            reviewguard.verify(self.root, frozen)


if __name__ == "__main__":
    unittest.main(verbosity=2)
