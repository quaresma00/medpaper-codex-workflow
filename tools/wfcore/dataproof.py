"""Machine-verifiable proof that acquisition covered the protocol-defined universe.

The workflow cannot prove what exists in every external database, but it can require the
external total-count receipt, exhaust pagination, recount the received raw payloads, bind
the proof to their hashes, and reject convenience sampling in acquisition code.  That is a
materially stronger contract than treating the presence of one raw file as "data acquired".
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

SCHEMA_VERSION = 1
MANIFEST_REL = "02_data/acquisition_manifest.json"
SUMMARY_REL = "03_analysis/results/dataset_summary.json"
FULL_SCOPE = "full_protocol_defined_universe"
COMPLETE = "complete"
LIMITED = "source_limited_user_authorized"

_SOURCE_TYPES = {
    "api", "database", "file", "instrument", "registry", "repository",
    "user_provided", "other",
}
_METHODS = {"scripted", "manual", "user_provided"}
_TEXT_CODE_SUFFIXES = {".py", ".r", ".sql", ".ps1", ".sh", ".js", ".ts", ".ipynb"}
_PLACEHOLDER = re.compile(r"(?i)(?:^|\b)(?:todo|tbd|unknown|example|placeholder)(?:\b|$)|[<>]")
_CONVENIENCE_REASON = re.compile(
    r"(?i)save time|faster|quick(?:er)?|convenien|token|context window|too (?:large|big)|"
    r"compute budget|avoid downloading|first \d+|random subset|representative subset"
)

# These constructs are not always wrong in isolation, so two explicit annotations exist:
# MEDPAPER_PILOT_ONLY and MEDPAPER_PROTOCOL_SAMPLING.  Both are checked against the manifest.
_CAP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SQL LIMIT", re.compile(r"(?i)\blimit\s+\d+\b")),
    ("SQL TOP", re.compile(r"(?i)\bselect\s+top\s*(?:\(\s*)?\d+")),
    ("SQL TABLESAMPLE", re.compile(r"(?i)\btablesample\b")),
    ("SQL FETCH FIRST", re.compile(r"(?i)\bfetch\s+first\s+\d+")),
    ("head/take", re.compile(r"(?i)(?:\.\s*head|\bhead|\.\s*take|\bslice_head)\s*\(")),
    ("sampling call", re.compile(r"(?i)(?:\.\s*sample|\brandom\.sample|\bsample_n|\bsample_frac)\s*\(")),
    ("reader row cap", re.compile(r"(?i)\bnrows\s*=|\b(?:max|row|record)_(?:rows?|records?|items?|results?|pages?)\s*=")),
    ("fixed leading slice", re.compile(r"\[\s*:\s*\d+\s*\]")),
    ("shell first rows", re.compile(r"(?i)\|\s*head\b|select-object\s+-first\b")),
    ("command result cap", re.compile(r"(?i)--(?:max-records?|row-limit|record-limit)\b")),
)


@dataclass
class Validation:
    ok: bool
    problems: list[str]
    sources: int = 0
    records_received: int = 0
    raw_files: int = 0
    bundle_sha256: str = ""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_rel(value: object, prefix: str) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("\\", "/")
    pure = PurePosixPath(text)
    if pure.is_absolute() or ".." in pure.parts or not text.startswith(prefix.rstrip("/") + "/"):
        return None
    return pure.as_posix()


def inventory(project: Path, base_rel: str) -> list[dict]:
    base = project / base_rel
    found: list[dict] = []
    for path in sorted(p for p in base.rglob("*") if p.is_file() and p.name != ".gitkeep") if base.exists() else []:
        rel = path.relative_to(project).as_posix()
        size = path.stat().st_size
        found.append({"path": rel, "sha256": file_sha256(path), "bytes": size})
    if base_rel=="02_data/raw":
        from .datasources import inventory as referenced
        found.extend(referenced(project))
    return found


def bundle_sha256(entries: list[dict]) -> str:
    digest = hashlib.sha256()
    for item in sorted(entries, key=lambda x: str(x.get("path", ""))):
        digest.update(
            f"{item.get('path', '')}\t{item.get('sha256', '')}\t{item.get('bytes', '')}\n".encode("utf-8")
        )
    return digest.hexdigest()


def _integer(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _aware_timestamp(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _json_pointer(payload: object, pointer: str) -> object:
    if pointer == "":
        return payload
    if not pointer.startswith("/"):
        raise ValueError("JSON pointer must start with /")
    value = payload
    for raw in pointer[1:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            value = value[int(token)]
        elif isinstance(value, dict):
            value = value[token]
        else:
            raise ValueError(f"cannot descend through {type(value).__name__}")
    return value


def evidence_count(project: Path, spec: object, raw_paths: set[str]) -> int:
    if not isinstance(spec, dict):
        raise ValueError("evidence must be an object")
    raw=spec.get("path")
    rel = raw if isinstance(raw,str) and raw.startswith("data:") else _safe_rel(raw, "02_data/raw")
    if not rel or rel not in raw_paths:
        raise ValueError("evidence must name an inventoried 02_data/raw/ file or authorized data: reference")
    from .datasources import input_path
    path = input_path(project,rel)
    kind = spec.get("kind")
    if kind == "delimited_rows":
        delimiter = spec.get("delimiter")
        if delimiter is None:
            delimiter = "\t" if path.suffix.lower() in {".tsv", ".tab"} else ","
        if not isinstance(delimiter, str) or len(delimiter) != 1:
            raise ValueError("delimited_rows delimiter must be one character")
        with path.open("r", encoding=spec.get("encoding", "utf-8-sig"), newline="") as handle:
            count = sum(1 for _ in csv.reader(handle, delimiter=delimiter))
        if spec.get("header", True) and count:
            count -= 1
        return count
    if kind == "jsonl_rows":
        with path.open("r", encoding=spec.get("encoding", "utf-8"), errors="strict") as handle:
            return sum(1 for line in handle if line.strip())
    if kind in {"json_array_length", "json_pointer_integer", "json_pointer_length"}:
        payload = json.loads(path.read_text(encoding="utf-8"))
        value = payload if kind == "json_array_length" else _json_pointer(payload, str(spec.get("pointer", "")))
        if kind in {"json_array_length", "json_pointer_length"}:
            if not isinstance(value, (list, dict)):
                raise ValueError(f"{kind} target is not an array/object")
            return len(value)
        parsed = _integer(value)
        if parsed is None:
            raise ValueError("json_pointer_integer target is not a non-negative integer")
        return parsed
    if kind == "text_integer":
        text = path.read_text(encoding=spec.get("encoding", "utf-8")).strip()
        if not re.fullmatch(r"\d+", text):
            raise ValueError("text_integer file does not contain exactly one non-negative integer")
        return int(text)
    raise ValueError(
        "unsupported evidence kind; use delimited_rows, jsonl_rows, json_array_length, "
        "json_pointer_integer, json_pointer_length, or text_integer"
    )


def _same_inventory(declared: object, actual: list[dict], label: str, problems: list[str]) -> None:
    if not isinstance(declared, list):
        problems.append(f"{label} must be an array generated by tools/data_manifest.py sync")
        return
    normalized = []
    for index, item in enumerate(declared):
        if not isinstance(item, dict):
            problems.append(f"{label}[{index}] is not an object")
            continue
        normalized.append({"path": item.get("path"), "sha256": item.get("sha256"), "bytes": item.get("bytes")})
    if normalized != actual:
        actual_paths = {x["path"] for x in actual}
        declared_paths = {str(x.get("path", "")) for x in normalized}
        missing = sorted(actual_paths - declared_paths)
        stale = sorted(declared_paths - actual_paths)
        detail = []
        if missing:
            detail.append("unregistered=" + ", ".join(missing[:4]))
        if stale:
            detail.append("missing/stale=" + ", ".join(stale[:4]))
        if not detail:
            detail.append("hash or byte count differs")
        problems.append(f"{label} does not match current files ({'; '.join(detail)})")


def _join_dataset(project: Path, spec: dict, cache: dict) -> tuple[dict, set]:
    """Read existing data in place; keep only aggregate counts and ephemeral unit keys."""
    if not isinstance(spec, dict):
        raise ValueError("complex_join dataset must describe an actual file and unit_key")
    rel, keys = spec.get("path"), spec.get("unit_key")
    if not isinstance(keys, list) or not keys or any(not isinstance(k, str) or not k.strip() for k in keys) or len(set(keys)) != len(keys):
        raise ValueError("complex_join unit_key must contain distinct actual column names")
    if not isinstance(rel, str) or not (rel.startswith("data:") or _safe_rel(rel, "02_data") or _safe_rel(rel, "03_analysis/results")):
        raise ValueError("complex_join paths must be authorized data: references or existing project data/results")
    from .datasources import input_path
    path = input_path(project, rel)
    options = (rel, spec.get("sheet"), spec.get("pointer"), spec.get("encoding"), spec.get("delimiter"))
    identity = (options, tuple(keys))
    if identity in cache:
        return cache[identity]
    key_groups = cache.get("requests", {}).get(options, [tuple(keys)])
    required_fields = set(key for group in key_groups for key in group)
    before = path.stat()
    suffix = path.suffix.lower()
    handle = None
    workbook = None
    if suffix in {".csv", ".tsv", ".tab"}:
        handle = path.open("r", encoding=spec.get("encoding", "utf-8-sig"), newline="")
        rows = csv.DictReader(handle, delimiter=spec.get("delimiter", "\t" if suffix in {".tsv", ".tab"} else ","))
        if not required_fields.issubset(rows.fieldnames or []):
            handle.close(); raise ValueError(f"complex_join {rel}: unit key column missing")
    elif suffix in {".jsonl", ".ndjson"}:
        handle = path.open("r", encoding=spec.get("encoding", "utf-8"))
        rows = (json.loads(line) for line in handle if line.strip())
    elif suffix == ".json":
        payload = json.loads(path.read_text(encoding=spec.get("encoding", "utf-8")))
        rows = _json_pointer(payload, str(spec.get("pointer", "")))
        if not isinstance(rows, list):
            raise ValueError(f"complex_join {rel}: JSON data pointer must select actual records")
    elif suffix == ".parquet":
        import pandas as pd
        rows = pd.read_parquet(path, columns=sorted(required_fields)).to_dict("records")
    elif suffix == ".xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        if not isinstance(spec.get("sheet"), str) or spec["sheet"] not in workbook.sheetnames:
            workbook.close(); raise ValueError(f"complex_join {rel}: name the actual worksheet")
        values = workbook[spec["sheet"]].iter_rows(values_only=True)
        header = next(values, ())
        if not required_fields.issubset(header):
            workbook.close(); raise ValueError(f"complex_join {rel}: unit key column missing")
        rows = (dict(zip(header, row)) for row in values)
    else:
        raise ValueError(f"complex_join {rel}: unsupported data format; use a real reader adapter, never a hand-filled count")
    count = 0
    missing_counts = {group: 0 for group in key_groups}
    groups = {group: set() for group in key_groups}
    def missing_key(value):
        if value is None or (isinstance(value, str) and value == ""):
            return True
        try:
            return bool(value != value)
        except (TypeError, ValueError):
            return True  # pandas nullable NA/NaT, not a dropped record
    try:
        for row in rows:
            if not isinstance(row, dict) or not required_fields.issubset(row):
                raise ValueError(f"complex_join {rel}: a record lacks its declared unit key")
            count += 1
            for group in key_groups:
                values = [row[key] for key in group]
                if any(missing_key(v) for v in values):
                    missing_counts[group] += 1
                else:
                    if any(isinstance(v, (dict, list, tuple, set)) for v in values):
                        raise ValueError(f"complex_join {rel}: unit keys must be scalar source fields")
                    # Preserve identifiers/leading zeros. Integral spreadsheet numbers
                    # compare with ordinary CSV string representations.
                    groups[group].add(tuple(str(int(v)) if isinstance(v, float) and v.is_integer() else str(v) for v in values))
    finally:
        if handle is not None: handle.close()
        if workbook is not None: workbook.close()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError(f"complex_join input changed while counting: {rel}")
    digest = file_sha256(path)
    for group in key_groups:
        observed = {"path": rel, "unit_key": list(group), "rows": count, "unique_units": len(groups[group]),
                    "missing_unit_rows": missing_counts[group], "sha256": digest}
        cache[(options, group)] = (observed, groups[group])
    return cache[identity]


def observe_join_steps(project: Path, analysis: dict) -> list[dict]:
    """Recount material complex-join checkpoints; never execute the join/model itself."""
    steps = analysis.get("join_steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("complex_join needs actual join_steps; use data_manifest.py audit-joins")
    # Gather every actual key/projection first: count a file once, even when several
    # unit/merge keys are needed. No source copies or repeated join/model execution.
    requests = {}
    def request(spec, keys=None):
        if not isinstance(spec, dict): return
        keys = spec.get("unit_key") if keys is None else keys
        if not isinstance(keys, list) or not keys or any(not isinstance(k, str) or not k for k in keys): return
        options = (spec.get("path"), spec.get("sheet"), spec.get("pointer"), spec.get("encoding"), spec.get("delimiter"))
        group = tuple(keys)
        if group not in requests.setdefault(options, []): requests[options].append(group)
    for step in steps:
        if not isinstance(step, dict): continue
        output = step.get("output")
        request(output)
        for spec in step.get("inputs", []) if isinstance(step.get("inputs"), list) else []:
            request(spec)
            if isinstance(spec, dict):
                request(spec, spec.get("join_key"))
                request(output, spec.get("output_key", spec.get("unit_key")))
    cache, seen, observed = {"requests": requests}, set(), []
    previous_output = None
    for step in steps:
        sid = step.get("id") if isinstance(step, dict) else None
        if not isinstance(sid, str) or not sid.strip() or sid in seen:
            raise ValueError("complex_join steps need distinct nonempty ids")
        seen.add(sid)
        if len(str(step.get("explanation", "")).strip()) < 30:
            raise ValueError(f"complex_join {sid}: explain actual join/exclusion/unit transformation")
        inputs, output = step.get("inputs"), step.get("output")
        if not isinstance(inputs, list) or not inputs or not isinstance(output, dict):
            raise ValueError(f"complex_join {sid}: actual input and output datasets required")
        operation = step.get("operation")
        if operation not in {"join", "filter", "aggregate", "reshape"}:
            raise ValueError(f"complex_join {sid}: specify the actual join/filter/aggregate/reshape operation")
        if operation == "join" and (len(inputs) != 2 or step.get("relationship") not in {"one_to_one", "one_to_many", "many_to_one", "many_to_many"}):
            raise ValueError(f"complex_join {sid}: a join checkpoint needs two inputs and its actual key relationship")
        if previous_output is not None and previous_output not in {x.get("path") for x in inputs if isinstance(x, dict)}:
            raise ValueError(f"complex_join {sid}: steps must continue from the preceding material output")
        if not isinstance(output.get("unit"), str) or len(output["unit"].strip()) < 3:
            raise ValueError(f"complex_join {sid}: name the actual output analysis unit")
        out, _ = _join_dataset(project, output, cache)
        if out["missing_unit_rows"]:
            raise ValueError(f"complex_join {sid}: final checkpoint has missing analysis-unit keys")
        incoming = []
        for index, spec in enumerate(inputs):
            if not isinstance(spec, dict) or not isinstance(spec.get("unit"), str) or len(spec["unit"].strip()) < 3:
                raise ValueError(f"complex_join {sid}: name each input counting unit")
            summary, units = _join_dataset(project, spec, cache)
            if operation == "join":
                key_summary, _ = _join_dataset(project, {**spec, "unit_key": spec.get("join_key")}, cache)
                summary = {**summary, "join_key": spec["join_key"], "unique_join_keys": key_summary["unique_units"],
                           "missing_join_key_rows": key_summary["missing_unit_rows"]}
                one_side = ((index == 0 and step["relationship"] in {"one_to_one", "one_to_many"}) or
                            (index == 1 and step["relationship"] in {"one_to_one", "many_to_one"}))
                if one_side and key_summary["unique_units"] != key_summary["rows"] - key_summary["missing_unit_rows"]:
                    raise ValueError(f"complex_join {sid}: duplicate keys contradict declared {step['relationship']} relationship")
            output_keys = spec.get("output_key", spec.get("unit_key"))
            projected = {**output, "unit_key": output_keys}
            _, kept = _join_dataset(project, projected, cache)
            incoming.append({**summary, "unit": spec["unit"], "output_key": output_keys,
                             "input_units_not_in_output": len(units - kept)})
        observed.append({"id": sid, "inputs": incoming, "output": {**out, "unit": output["unit"]}})
        previous_output = output["path"]
    final = observed[-1]["output"]
    if final["rows"] != analysis.get("n_rows"):
        raise ValueError("complex_join final observed row count differs from analysis_dataset.n_rows")
    planned = analysis.get("planned_analysis_unit")
    if not isinstance(planned, str) or len(planned.strip()) < 3:
        raise ValueError("complex_join planned_analysis_unit must state the intended scientific counting unit")
    contract_path = project / "01_protocol/analysis_contract.json"
    if contract_path.is_file():
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        unit_section = contract.get("unit_and_denominators")
        contract_unit = unit_section.get("analysis_unit") if isinstance(unit_section, dict) else None
        if contract_unit and contract_unit != planned:
            raise ValueError("complex_join planned_analysis_unit differs from the analysis contract; reconcile at its scientific owner")
    if final["unit"] != planned and len(str(analysis.get("unit_change_reason", "")).strip()) < 30:
        raise ValueError("complex_join planned and final units differ; explain and reconcile the scientific change")
    return observed


def join_step_problems(project: Path, analysis: dict, *, required=False) -> list[str]:
    if not required and "join_steps" not in analysis:
        return []
    try:
        observed = observe_join_steps(project, analysis)
        recorded = [step.get("observed") for step in analysis["join_steps"]]
        if recorded != observed:
            return ["complex_join observed counts/units/source hashes are missing or stale; run audit-joins on actual datasets"]
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, ImportError) as exc:
        return [str(exc)]
    return []


def _scan_caps(project: Path, files: list[dict], manifest: dict, state: object | None,
               problems: list[str]) -> None:
    pilot = manifest.get("pilot")
    pilot_ok = (
        isinstance(pilot, dict) and pilot.get("used") is True and
        pilot.get("excluded_from_analysis") is True and
        pilot.get("full_acquisition_completed_after_pilot") is True and
        manifest.get("status") == COMPLETE
    )
    sampling = manifest.get("protocol_sampling")
    sampling_decision = state.decision("protocol_sampling_authorized") if state is not None else None
    sampling_ok = (
        isinstance(sampling, dict) and sampling.get("pre_specified") is True and
        isinstance(sampling.get("protocol_path"), str) and
        len(str(sampling.get("explanation", "")).strip()) >= 40 and
        isinstance(sampling_decision, dict) and
        sampling_decision.get("value") == "YES" and
        len(str(sampling_decision.get("rationale", "")).strip()) >= 40
    )
    for item in files:
        path = project / str(item["path"])
        if path.suffix.lower() not in _TEXT_CODE_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_no, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", "//", "--")):
                continue
            for label, pattern in _CAP_PATTERNS:
                if not pattern.search(line):
                    continue
                if "MEDPAPER_PILOT_ONLY" in line and pilot_ok:
                    continue
                if "MEDPAPER_PROTOCOL_SAMPLING" in line and sampling_ok:
                    continue
                problems.append(
                    f"unapproved acquisition cap in {item['path']}:{line_no} ({label}); "
                    "remove it or use a validated pilot/protocol-sampling annotation"
                )


class _CountEvidence:
    """Reuse computations on current content, never source access or author decisions.

    Every validation still hashes the complete acquired universe. Only expensive row
    parsing/key-set comparisons are reused; changed bytes/options/rules invalidate them.
    """
    def __init__(self, project, raw_files):
        self.project = project
        self.path = project / ".wf/data_count_evidence.json"
        self.hashes = {row["path"]: row["sha256"].lower() for row in raw_files}
        from . import datasources
        self.rules = [file_sha256(Path(__file__)), file_sha256(Path(datasources.__file__))]
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            self.old = value.get("entries", {}) if value.get("schema_version") == 1 else {}
            if not isinstance(self.old, dict): self.old = {}
        except (OSError, ValueError, TypeError, AttributeError):
            self.old = {}
        self.new = {}

    def key(self, kind, spec, sources):
        from .datasources import input_path
        hashes = {}
        for rel in sorted(set(sources)):
            if rel not in self.hashes:
                self.hashes[rel] = file_sha256(input_path(self.project, rel))
            hashes[rel] = self.hashes[rel]
        return hashlib.sha256(json.dumps([kind, spec, hashes, self.rules], sort_keys=True).encode()).hexdigest()

    def count(self, spec, raw_paths):
        # Invalid/unregistered evidence always reaches the original validator.
        if not isinstance(spec, dict) or spec.get("path") not in raw_paths:
            return evidence_count(self.project, spec, raw_paths)
        key = self.key("count", spec, [spec["path"]])
        value = self.new.get(key, self.old.get(key))
        if type(value) is not int or value < 0:
            value = evidence_count(self.project, spec, raw_paths)
        self.new[key] = value
        return value

    def joins(self, analysis, required):
        if not required and "join_steps" not in analysis: return []
        try:
            sources = set()
            for step in analysis.get("join_steps", []):
                for spec in [*step.get("inputs", []), step.get("output", {})]:
                    sources.add(spec["path"])
            contract = "01_protocol/analysis_contract.json"
            if (self.project / contract).is_file(): sources.add(contract)
            key = self.key("joins", analysis, sources)
            observed = self.new.get(key, self.old.get(key))
            if not isinstance(observed, list) or not observed:
                observed = observe_join_steps(self.project, analysis)
            self.new[key] = observed
            if [step.get("observed") for step in analysis["join_steps"]] != observed:
                return ["complex_join observed counts/units/source hashes are missing or stale; run audit-joins on actual datasets"]
            return []
        except (OSError, UnicodeError, ValueError, TypeError, KeyError, ImportError) as exc:
            return [str(exc)]

    def save(self):
        from .readiness import atomic_json
        atomic_json(self.path, {"schema_version": 1, "entries": self.new})


def validate(project: Path, state: object | None = None) -> Validation:
    problems: list[str] = []
    manifest_path = project / MANIFEST_REL
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Validation(False, [f"{MANIFEST_REL} missing"])
    except json.JSONDecodeError as exc:
        return Validation(False, [f"{MANIFEST_REL} is invalid JSON: {exc}"])
    if not isinstance(manifest, dict):
        return Validation(False, [f"{MANIFEST_REL} must contain one JSON object"])

    if manifest.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"schema_version must be {SCHEMA_VERSION}")
    if manifest.get("requested_scope") != FULL_SCOPE:
        problems.append(f"requested_scope must be {FULL_SCOPE}; convenience subsets are not eligible")
    population = str(manifest.get("protocol_population", "")).strip()
    if len(population) < 20 or _PLACEHOLDER.search(population):
        problems.append("protocol_population must define the complete acquisition universe, not a placeholder")
    method = manifest.get("acquisition_method")
    if method not in _METHODS:
        problems.append(f"acquisition_method must be one of {sorted(_METHODS)}")

    raw_actual = inventory(project, "02_data/raw")
    code_actual = inventory(project, "02_data/acquisition")
    counts = _CountEvidence(project, raw_actual)
    if not raw_actual:
        problems.append("02_data/raw contains no acquired payload or source receipt")
    if any(item["bytes"] == 0 for item in raw_actual):
        problems.append("raw inventory contains an empty file")
    if method == "scripted" and not code_actual:
        problems.append("scripted acquisition requires code under 02_data/acquisition/")
    _same_inventory(manifest.get("raw_files"), raw_actual, "raw_files", problems)
    _same_inventory(manifest.get("acquisition_files"), code_actual, "acquisition_files", problems)
    computed_bundle = bundle_sha256(raw_actual)
    if manifest.get("raw_bundle_sha256") != computed_bundle:
        problems.append("raw_bundle_sha256 does not match the current immutable raw inventory")

    raw_paths = {item["path"] for item in raw_actual}
    sources = manifest.get("sources")
    if not isinstance(sources, list) or not sources:
        problems.append("sources must contain at least one independently counted source")
        sources = []
    source_ids: set[str] = set()
    received_total = 0
    incomplete = 0
    source_counts: dict[str, int] = {}
    for index, source in enumerate(sources):
        label = f"sources[{index}]"
        if not isinstance(source, dict):
            problems.append(f"{label} is not an object")
            continue
        sid = str(source.get("id", "")).strip()
        if not sid or _PLACEHOLDER.search(sid) or sid in source_ids:
            problems.append(f"{label}.id is missing, placeholder, or duplicated")
        else:
            source_ids.add(sid)
        if source.get("type") not in _SOURCE_TYPES:
            problems.append(f"{label}.type must be one of {sorted(_SOURCE_TYPES)}")
        locator = str(source.get("locator", "")).strip()
        if len(locator) < 5 or _PLACEHOLDER.search(locator):
            problems.append(f"{label}.locator must identify the exact file, query, release, or endpoint")
        if not _aware_timestamp(source.get("retrieved_at")):
            problems.append(f"{label}.retrieved_at must be an ISO-8601 timestamp with timezone")
        expected = _integer(source.get("source_total_expected"))
        requested = _integer(source.get("records_requested"))
        received = _integer(source.get("records_received"))
        if expected is None or requested is None or received is None:
            problems.append(f"{label} count fields must be non-negative integers")
            continue
        try:
            proved_expected = counts.count(source.get("source_total_evidence"), raw_paths)
            if proved_expected != expected:
                problems.append(f"{label}.source_total_expected={expected}, evidence proves {proved_expected}")
        except (OSError, UnicodeError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
            problems.append(f"{label}.source_total_evidence cannot be verified: {exc}")
        received_specs = source.get("received_count_evidence")
        if isinstance(received_specs, dict):
            received_specs = [received_specs]
        if not isinstance(received_specs, list) or not received_specs:
            problems.append(f"{label}.received_count_evidence must contain raw payload count proof")
        else:
            try:
                proved_received = sum(counts.count(item, raw_paths) for item in received_specs)
                if proved_received != received:
                    problems.append(f"{label}.records_received={received}, evidence proves {proved_received}")
            except (OSError, UnicodeError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
                problems.append(f"{label}.received_count_evidence cannot be verified: {exc}")
        if source.get("truncation_applied") is not False:
            problems.append(f"{label}.truncation_applied must be false")
        complete = source.get("complete") is True
        if complete:
            if not (requested == received == expected):
                problems.append(
                    f"{label} claims complete but expected/requested/received are "
                    f"{expected}/{requested}/{received}"
                )
        else:
            incomplete += 1
            limit = source.get("source_limit")
            if not isinstance(limit, dict):
                problems.append(f"{label} is incomplete without a source_limit object")
            else:
                accessible = _integer(limit.get("accessible_total_expected"))
                reason = str(limit.get("reason", "")).strip()
                evidence = limit.get("evidence")
                evrel = _safe_rel(evidence, "02_data/raw")
                if accessible is None or requested != accessible or received != accessible:
                    problems.append(f"{label} must request and receive the entire source-accessible subset")
                if limit.get("source_imposed") is not True or len(reason) < 40:
                    problems.append(f"{label}.source_limit must document an external source-imposed restriction")
                if _CONVENIENCE_REASON.search(reason):
                    problems.append(f"{label}.source_limit is a convenience rationale, not an external restriction")
                if not evrel or evrel not in raw_paths:
                    problems.append(f"{label}.source_limit.evidence must be an inventoried raw receipt")
        pagination = source.get("pagination")
        if not isinstance(pagination, dict) or not isinstance(pagination.get("applicable"), bool):
            problems.append(f"{label}.pagination must explicitly state applicable true/false")
        elif pagination["applicable"]:
            pages_received = _integer(pagination.get("pages_received"))
            pages_expected = pagination.get("pages_expected")
            if pages_received is None or pages_received < 1:
                problems.append(f"{label}.pagination.pages_received must be positive")
            if pages_expected is not None:
                parsed_pages = _integer(pages_expected)
                if parsed_pages is None or parsed_pages != pages_received:
                    problems.append(f"{label} did not receive every expected page")
            if pagination.get("terminal_reached") is not True:
                problems.append(f"{label} pagination did not reach the terminal page/cursor")
            terminal_cursor = pagination.get("next_cursor_at_end")
            if not (terminal_cursor is None or terminal_cursor == "" or terminal_cursor is False):
                problems.append(f"{label} still has a next cursor after the claimed final page")
        received_total += received
        source_counts[sid] = received

    status = manifest.get("status")
    if status == COMPLETE:
        if incomplete:
            problems.append("status=complete but one or more sources are incomplete")
    elif status == LIMITED:
        if not incomplete:
            problems.append("source_limited_user_authorized requires at least one incomplete source")
        decision = state.decision("partial_data_authorized") if state is not None else None
        if not decision or decision.get("value") != "YES" or len(str(decision.get("rationale", "")).strip()) < 40:
            problems.append(
                "source-limited acquisition requires the user's explicit partial_data_authorized=YES decision"
            )
    else:
        problems.append(f"status must be {COMPLETE} or {LIMITED}")

    protocol_sampling = manifest.get("protocol_sampling")
    if protocol_sampling is not None:
        sampling_decision = state.decision("protocol_sampling_authorized") if state is not None else None
        if not isinstance(protocol_sampling, dict) or protocol_sampling.get("pre_specified") is not True:
            problems.append("protocol_sampling must be null or a pre-specified sampling-design object")
        if (not sampling_decision or sampling_decision.get("value") != "YES" or
                len(str(sampling_decision.get("rationale", "")).strip()) < 40):
            problems.append(
                "a sampled acquisition universe requires the user's explicit "
                "protocol_sampling_authorized=YES decision"
            )

    try:
        summary = json.loads((project / SUMMARY_REL).read_text(encoding="utf-8"))
    except FileNotFoundError:
        summary = None
        problems.append(f"{SUMMARY_REL} missing")
    except json.JSONDecodeError as exc:
        summary = None
        problems.append(f"{SUMMARY_REL} is invalid JSON: {exc}")
    analysis = manifest.get("analysis_dataset")
    if not isinstance(analysis, dict):
        problems.append("analysis_dataset reconciliation object is missing")
    elif isinstance(summary, dict):
        n_rows = _integer(summary.get("n_rows"))
        declared_rows = _integer(analysis.get("n_rows"))
        if n_rows is None or declared_rows != n_rows:
            problems.append("analysis_dataset.n_rows must equal dataset_summary.json n_rows")
        if summary.get("source_hash") != computed_bundle:
            problems.append("dataset_summary.json source_hash must equal raw_bundle_sha256")
        if summary.get("acquisition_scope") != FULL_SCOPE:
            problems.append(f"dataset_summary.json acquisition_scope must be {FULL_SCOPE}")
        if summary.get("acquisition_status") != status:
            problems.append("dataset_summary.json acquisition_status must equal the manifest status")
        primary = str(analysis.get("primary_source_id", "")).strip()
        if primary not in source_counts:
            problems.append("analysis_dataset.primary_source_id does not name a source")
        relationship = analysis.get("relationship")
        excluded = _integer(analysis.get("excluded_after_acquisition"))
        if relationship == "one_record_per_analysis_row":
            if excluded is None or n_rows is None or source_counts.get(primary) != n_rows + excluded:
                problems.append("primary received records must equal analysis rows plus post-acquisition exclusions")
        elif relationship == "complex_join":
            if len(str(analysis.get("explanation", "")).strip()) < 40:
                problems.append("complex_join requires a substantive count-reconciliation explanation")
            from .readiness import specific_contract_required
            problems.extend(counts.joins(analysis, required=specific_contract_required(project, state)))
        else:
            problems.append("analysis_dataset.relationship must be one_record_per_analysis_row or complex_join")

    _scan_caps(project, code_actual, manifest, state, problems)
    if not problems:
        counts.save()
    return Validation(
        not problems, problems, sources=len(sources), records_received=received_total,
        raw_files=len(raw_actual), bundle_sha256=computed_bundle,
    )
