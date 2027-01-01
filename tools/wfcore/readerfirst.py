"""Keep the unprompted display reading separate from the subsequent evidence check.

These checks establish scope and source identity. They cannot certify a person's
interpretation, actual independence or the order in which the reviewer opened files.
"""
from __future__ import annotations

from .packagefreeze import _safe_path, _sha256
from .readiness import load
from .state import State, version_tuple


def enabled(project):
    state = State(project)
    return state.exists() and version_tuple(str(state.load().data.get("engine_pin", "0"))) >= (1, 36, 0)


def closest(project):
    from .benchmark import dossier
    doc = dossier(project)
    key = doc.get("closest_citekey")
    matches = [row for row in doc["comparators"] if row.get("citekey") == key]
    if not key or len(matches) != 1:
        raise ValueError("Identify the closest actual scientific comparator in the S07 benchmark")
    row = matches[0]
    rel, path = _safe_path(project, row["fulltext"])
    if not rel.startswith("06_refs/fulltext/") or _sha256(path) != str(row.get("sha256", "")).upper():
        raise ValueError("The closest registered full text changed. Check its source before review")
    return row


def assignment(project, inputs, changed=None):
    """Expose only image/table and legend paths in the first reading packet."""
    plan = load(project, "01_protocol/artifact_plan.json")
    first = {}
    for group, captions in (("main_figures", "05_figures/legends.md"),
                            ("main_tables", "04_tables/table_captions.md")):
        for row in plan.get(group, []):
            key, rel = row["id"], row["file"]
            if changed is not None and rel not in changed and captions not in changed:
                continue
            if key in first or rel not in inputs or captions not in inputs:
                raise ValueError(f"{key}: reader needs a unique ID, actual file and its caption source")
            first[key] = {"file": rel, "captions": captions}
    result = {"displays": first}
    from .benchmarkmetrics import current_rules
    if current_rules(project):
        from .benchmark import dossier
        mapping = dossier(project)["adaptation"]["displays"]["question_map"]
        result["questions_after_reading"] = {
            key: [i for i in spec.get("display_ids", []) if i in first]
            for key, spec in mapping.items() if set(spec.get("display_ids", [])) & first.keys()}
    if changed is None or "01_protocol/artifact_benchmark.md" in changed:
        row = closest(project)
        if inputs.get(row["fulltext"]) != str(row["sha256"]).upper():
            raise ValueError("The closest comparator must be part of the frozen review inputs")
        result["compare_after_reading"] = {"citekey": row["citekey"], "fulltext": row["fulltext"]}
    return result


def _normal(value):
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def verify(task, evidence, project=None):
    """Check one concise read-back per actual main display, within the existing report."""
    if not task:
        return
    requested = task["displays"]
    readings = evidence.get("reader_first", {})
    if not isinstance(readings, dict) or set(readings) != set(requested):
        raise ValueError("reader_first must cover the assigned main displays exactly")
    seen = set()
    for key, item in readings.items():
        if not isinstance(item, dict):
            raise ValueError(f"{key}: give the first reading and the later source check")
        before, after = (_normal(item.get(field)) for field in ("reading", "source_check"))
        if any(len(value) < 12 or not any(c.isalpha() for c in value) for value in (before, after)):
            raise ValueError(f"{key}: explain what is legible unaided, then compare with its actual source")
        if before == after or before in seen:
            raise ValueError(f"{key}: copied display reading or duplicated source check")
        seen.add(before)
    questions = task.get("questions_after_reading", {})
    if questions:
        checks = evidence.get("question_readings", {})
        if not isinstance(checks, dict) or checks.keys() != questions.keys():
            raise ValueError("Read back each assigned clinical comparison after the unaided reading")
        for key, displays in questions.items():
            row = checks[key]
            if (row.get("display_id") not in displays or len(_normal(row.get("comparison"))) < 12
                    or not all(_normal(row.get(k)) for k in ("unit", "time", "uncertainty"))
                    or row.get("decision") not in {"legible","revise"}):
                raise ValueError(f"{key}: record the real comparison, unit, time and uncertainty in the mapped display")
            if row["decision"] == "revise" and (evidence.get("verdict") in {"GO", "READY"} or
                    not any(f.get("id")==row.get("finding_id") and f.get("category")!="preference"
                            for f in evidence.get("findings", []))):
                raise ValueError(f"{key}: the core display task is unresolved. Require a linked correction")
    target = task.get("compare_after_reading")
    if not target:
        return
    challenge = evidence.get("plan_challenge")
    if not isinstance(challenge, dict) or challenge.get("citekey") != target["citekey"]:
        raise ValueError("Challenge the plan against the actual closest comparator after the unaided read")
    quote, decision = (_normal(challenge.get(k)) for k in ("quote", "comparison"))
    if not _normal(challenge.get("locator")) or len(quote) < 20 or len(decision) < 20 or quote == decision:
        raise ValueError("Give a located comparator passage and judge what it explains better or why a difference is justified")
    if project is not None:
        from .benchmark import text_of
        row = closest(project)
        if row["citekey"] != target["citekey"] or row["fulltext"] != target["fulltext"]:
            raise ValueError("The closest comparator changed during reading")
        # Reuse already verified S07 excerpts. Open the same full text for a new quotation.
        if not any(quote in _normal(r.get("quote")) for r in row.get("evidence", [])):
            if quote not in _normal(text_of(_safe_path(project, target["fulltext"])[1])):
                raise ValueError("The comparison quote is absent from the registered closest full text")
