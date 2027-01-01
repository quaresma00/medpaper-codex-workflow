"""Short-lived reuse of pure checks with explicit content-hashed dependencies.

Unknown, live-source, acquisition, approval and freeze checks always execute.
This is an execution optimization, not a trust boundary against a hostile local user.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import date
from dataclasses import asdict

from . import paths
from .packagefreeze import _sha256, _safe_path
from .readiness import atomic_json

INPUTS = {
    "medical_benchmark": ("01_protocol/artifact_benchmark.md", "01_protocol/artifact_plan.json",
                          "08_submission/integration/journal_benchmark.md", "08_submission/integration/artifact_plan.json",
                          "08_submission/target_journal.json", "08_submission/submission_requirements.json",
                          ".wf/benchmark_*_lock.json", "06_refs/library.json", "06_refs/verified.json",
                          "06_refs/fulltext/*", "06_refs/cache/*.xml"),
    "literature_coverage": ("01_protocol/artifact_benchmark.md", "06_refs/library.json", "07_manuscript/*.md"),
    "executor_acceptance": (),  # Actual acceptance sources are discovered below.
    "md_sections": (), "md_wordcount": (), "no_ai_boilerplate": (),
    "supplementary_methods_clean": ("07_manuscript/supplementary_methods.md",),
    "numbers_have_provenance": ("06_refs/library.json", "06_refs/verified.json", "06_refs/fulltext/retrieval_manifest.json", "06_refs/cache/*.xml", "01_protocol/protocol*.md", "03_analysis/results/*",
                                "01_protocol/study_facts.json", "07_manuscript/claim_bindings.json",
                                "08_submission/integration/claim_bindings.json", "00_input/author_info.json", "07_manuscript/methods.md"),
    "manuscript_structure": ("01_protocol/artifact_plan.json", "07_manuscript/title.md",
                             "07_manuscript/full_manuscript.md", "08_submission/target_journal.json"),
    "docx_bundle_ready": ("08_submission/bundle/**/*", "08_submission/docx_style.json",
                          "08_submission/target_journal.json", "08_submission/submission_requirements.json",
                          "08_submission/integration/supplementary_methods.md", "01_protocol/artifact_plan.json",
                          "00_input/author_info.json"),
}
TTL_SECONDS = 24 * 60 * 60


def descriptor(stage, spec):
    """Stable check slot; the associated identity separately binds all current inputs."""
    return hashlib.sha256(json.dumps([stage.id, spec], sort_keys=True).encode()).hexdigest()


def _usable(row):
    from .checks import Result
    try:
        if not isinstance(row, dict) or not 0 <= time.time() - row.get("at", 0) < TTL_SECONDS:
            return None
        result = Result(**row["result"])
        return result if result.ok else None
    except (KeyError, TypeError, ValueError):
        return None


class Receipts:
    def __init__(self, project, pipeline, state):
        self.project, self.pipeline, self.state = project, pipeline, state
        self.path = state.dir / "check_receipts.json"
        try:
            self.old = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self.old, dict):
                self.old = {}
        except (OSError, ValueError):
            self.old = {}
        self.new = {}
        self.reused = 0
        self._engine = None

    @property
    def engine(self):
        # Missing-output/live-only stages need no cache identity or engine rescan.
        # Once actually used, every implementation byte still binds the receipt.
        if self._engine is None:
            self._engine = self._read_engine()
        return self._engine

    @engine.setter
    def engine(self, value):
        self._engine = value

    def _read_engine(self):
        self.engine = {p.relative_to(paths.repo_root()).as_posix(): _sha256(p)
                       for folder in ("tools", "pipeline", "reference")
                       for p in (paths.repo_root() / folder).rglob("*")
                       if p.is_file() and p.suffix.lower() in {".py", ".r", ".toml", ".md"}}
        return self._engine

    def identity(self, stage, spec):
        if spec.get("check") not in INPUTS or spec.get("live", False):
            return None
        patterns = list(INPUTS[spec["check"]])
        if spec["check"] in {"medical_benchmark", "literature_coverage", "executor_acceptance"}:
            from .maturity import enabled
            if enabled(self.project) and spec.get("layer", "science") == "science":
                lock_path = self.project / ".wf/benchmark_science_lock.json"
                if lock_path.is_file():
                    origin = json.loads(lock_path.read_text(encoding="utf-8")).get("floor_origin", {})
                    if origin.get("kind") == "author_request":
                        patterns.append(origin["path"])
                manifest = self.project / "06_refs/fulltext/retrieval_manifest.json"
                if manifest.is_file():
                    parsed = json.loads(manifest.read_text(encoding="utf-8"))
                    patterns.extend(r["fulltext"] for r in parsed.get("retrievals", []) if r.get("fulltext"))
                    patterns.extend(item["fulltext"] for r in parsed.get("retrievals", [])
                                    for item in r.get("components", []))
                patterns.extend(("06_refs/usage.json", "06_refs/deepread/deepread_index.json", "01_protocol/feasibility.md", ".wf/benchmark_science_lock.json",
                                 "06_refs/cache/scan_manifest.json", "06_refs/cache/esearch*.json",
                                 "06_refs/cache/efetch*.xml", "06_refs/fulltext/*"))
        if spec["check"] in {"medical_benchmark","literature_coverage"}:
            from .benchmark import SCIENCE, JOURNAL, dossier, observed_inputs
            layer = spec.get("layer","science")
            if layer=="journal":
                patterns.extend((JOURNAL, "08_submission/integration/*.md","08_submission/target_journal.json",
                                 "08_submission/submission_requirements.json"))
            if spec["check"]=="medical_benchmark" and (self.project/(JOURNAL if layer=="journal" else SCIENCE)).is_file():
                doc = dossier(self.project,layer)
                patterns.extend(observed_inputs(doc))
                patterns.extend(s["cache_file"] for s in doc.get("comparator_selection",{}).get("searches",[]))
        # All path overrides are included, not only their default locations.
        patterns.extend(v for k, v in spec.items() if isinstance(v, str) and
                        (k == "path" or k.endswith("_path") or k in {"manifest", "style"}))
        if spec["check"]=="numbers_have_provenance":
            patterns.append("01_protocol/artifact_plan.json")
            if spec.get("source") == "tables":
                patterns.extend(("04_tables/main/*.xlsx", "04_tables/supplementary/*.xlsx"))
            for location in ("07_manuscript/claim_bindings.json","08_submission/integration/claim_bindings.json"):
                path=self.project/location
                if path.is_file():
                    bindings = json.loads(path.read_text(encoding="utf-8"))
                    patterns.extend(row["source_path"] for row in bindings.get("claims",[]) if row.get("kind")=="unit_scale" and row.get("source_path"))
                    patterns.extend(row["fulltext"] for row in bindings.get("source_claims",[]) if row.get("fulltext"))
                    if location.startswith("07_") and bindings.get("method_constants"):
                        from analysis.reproduce import PROOFS
                        patterns.append(PROOFS)
                        proof = self.project / PROOFS
                        proofs = json.loads(proof.read_text(encoding="utf-8")) if proof.is_file() else {}
                        if not isinstance(bindings["method_constants"], list) or not isinstance(proofs, dict):
                            return None
                        for row in bindings["method_constants"]:
                            if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in
                                                                   ("source_path","script","path","result")):
                                return None
                            patterns.extend(row[k] for k in ("source_path","script","path"))
                            result = _safe_path(self.project, row["result"])[1]
                            if result.is_file():
                                data = json.loads(result.read_text(encoding="utf-8"))
                                main = data.get("environment", {}).get("script")
                                if main:
                                    patterns.append(main)
                            replay = proofs.get(row["result"], {}).get("replayed")
                            if replay:
                                patterns.append(replay)
            allowlist = self.project / "03_analysis/results/number_allowlist.tsv"
            if allowlist.is_file():
                for line in allowlist.read_text(encoding="utf-8").splitlines():
                    columns = line.strip().split("\t")
                    if len(columns) == 4 and columns[1] == "constant" and len(columns[3].strip()) >= 20:
                        # Match the real gate's accepted project-local constant sources.
                        try:
                            rel, _ = _safe_path(self.project, columns[2])
                        except ValueError:
                            continue
                        patterns.append(rel)
        if spec["check"] == "docx_bundle_ready":
            manifest = self.project / "08_submission/bundle/manifest.json"
            if manifest.is_file():
                patterns.extend(row["file"] for row in json.loads(manifest.read_text(encoding="utf-8")).get("items", []))
        if spec["check"] == "executor_acceptance":
            from .benchmark import acceptance_files, acceptance_rel
            layer, final = spec.get("layer", "science"), spec.get("final", False)
            report_rel = acceptance_rel(layer, final)
            if layer == "science":
                from .buildproof import RECEIPTS
                from .benchmarkmetrics import current_rules
                if current_rules(self.project):
                    patterns.append(RECEIPTS)
                    from .buildproof import load as receipts_for, project_inputs
                    from .benchmarkmetrics import BODY
                    receipts = receipts_for(self.project)
                    for name in BODY:
                        row = receipts.get(f"07_manuscript/{name}.md")
                        if row:
                            patterns.extend(project_inputs(self.project,row))
            patterns.extend((report_rel, f".wf/benchmark_{layer}_lock.json", "06_refs/verified.json",
                             "06_refs/fulltext/retrieval_manifest.json", "07_manuscript/claim_bindings.json",
                             "08_submission/integration/claim_bindings.json"))
            patterns.extend(acceptance_files(self.project, layer, final=final))
            report = self.project / report_rel
            if report.is_file():
                row = json.loads(report.read_text(encoding="utf-8"))
                patterns.extend(row.get("inputs", {}))
                from .benchmark import display_reference_inputs
                patterns.extend(display_reference_inputs(self.project, row.get("display_findings", {})))
                from .medicalstyle import display_language_inputs
                patterns.extend(display_language_inputs(self.project, layer, final, row))
        # Ctx redirects these scientific defaults to the current journal's derived layer.
        # Keep the default path too, so removal of the override also invalidates the check.
        from .checks import Ctx
        context = Ctx(self.pipeline, self.state, self.project, stage, spec)
        patterns.extend(context.p(pattern).relative_to(self.project).as_posix()
                        for pattern in list(patterns) if context.p(pattern) != self.project / pattern)
        files = {}
        # Overlapping source patterns often name the same result/PDF/workbook.
        # Hash it once inside THIS identity, while keeping all pattern membership.
        # A later identity always rereads bytes, even if size/mtime were restored.
        digests = {}
        for pattern in sorted(set(patterns)):
            _safe_path(self.project, pattern)  # Reject traversal before globbing.
            found = [p for p in self.project.glob(pattern) if p.is_file() and not (
                p.name.startswith("~$") and p.suffix.lower() in {".xlsx",".docx",".pptx"})]
            files[pattern] = {}
            for path in sorted(found):
                rel=path.relative_to(self.project).as_posix()
                if rel not in digests:
                    digests[rel]=_sha256(path)
                files[pattern][rel]=digests[rel]
        payload = {"stage": stage.id, "spec": spec, "files": files, "engine": self.engine,
                   "validation_date": date.today().isoformat(),
                   "targets": self.pipeline.targets, "config": self.state.config(),
                   "pipeline_version": self.state.data.get("pipeline_version"),
                   "engine_pin": self.state.data.get("engine_pin"),
                   "decisions": self.state.data.get("decisions", {})}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def get(self, identity):
        row = self.new.get(identity, self.old.get(identity, {})) if identity else {}
        result = _usable(row)
        if result is None:
            return None
        self.new[identity] = row  # Do not extend the freshness window on a cache hit.
        self.reused += 1
        return result

    def put(self, identity, result):
        if identity and result.ok:
            self.new[identity] = {"at": time.time(), "result": asdict(result)}

    def save(self):
        # A local check must not evict valid evidence for unrelated unchanged artifacts.
        # Identity is still recomputed before reuse; retain original timestamps, not TTLs.
        retained = {key: row for key, row in {**self.old, **self.new}.items() if _usable(row) is not None}
        atomic_json(self.path, retained)
