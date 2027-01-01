"""Small, evidence-bound writing and display readiness checkpoints."""
from __future__ import annotations

import json
from pathlib import Path

from .packagefreeze import _safe_path, _sha256

CONTRACT = "01_protocol/analysis_contract.json"
FACTS = "01_protocol/study_facts.json"
FREEZE = "01_protocol/writing_readiness.json"
PROTOTYPES = "01_protocol/display_review.json"
CONTRACT_KEYS = (
    "population_and_period", "eligibility", "unit_and_denominators", "outcomes",
    "missing_duplicates_outliers", "validation_and_adjudication", "models_and_sensitivity",
    "exploratory_vs_confirmatory", "evidence_boundaries",
)
STORY_KEYS = ("clinical_question", "main_finding", "clinical_relevance", "cannot_claim")


def load(project: Path, rel: str) -> dict:
    _, path = _safe_path(project, rel)
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{rel} must contain an object")
    return value


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _populated(value) -> bool:
    if value in (None, "", [], {}):
        return False
    if isinstance(value, str):
        return value.strip().lower() not in {"todo", "tbd", "unknown", "pending"}
    return True


def specific_contract_required(project: Path, state=None) -> bool:
    """New/explicitly migrated contracts only; engine refresh never rewrites old science."""
    from .state import State, version_tuple
    if state is None:
        try:
            state = State(project).load()
        except (OSError, ValueError):
            return False
    return version_tuple(str(state.data.get("engine_pin", state.data.get("pipeline_version", "0")))) >= (1, 26, 0)


def contract_problems(project: Path, contract=None, *, strict=None) -> list[str]:
    """Validate concrete design choices, not whether those choices are scientifically right.

    Extend the existing nine-field contract rather than creating a second checklist. Choices
    can be inapplicable with an actual design reason; no model/follow-up/sensitivity is invented.
    """
    if contract is None:
        try:
            contract = load(project, CONTRACT)
        except (OSError, ValueError) as exc:
            return [str(exc)]
    if not isinstance(contract, dict):
        return ["analysis_contract must contain one object"]
    if strict is None:
        strict = specific_contract_required(project) or contract.get("contract_detail_version") == 2
    if not strict:
        return []
    problems = []
    plain = {
        "population_and_period": ("design", "population", "period"),
        "unit_and_denominators": ("analysis_unit", "denominator_basis"),
        "models_and_sensitivity": ("primary_analysis", "target_question_or_quantity"),
    }
    choices = {
        "population_and_period": ("time_origin", "follow_up"),
        "models_and_sensitivity": ("confounding", "sensitivity"),
        "missing_duplicates_outliers": ("missing_data", "duplicates", "outliers"),
    }
    for field in dict.fromkeys([*plain, *choices]):
        section = contract.get(field)
        if not isinstance(section, dict):
            problems.append(f"analysis_contract.{field} must specify its actual design choices, not generic text")
            continue
        for name in plain.get(field, ()):
            value = section.get(name)
            if not isinstance(value, str) or len(value.strip()) < 8 or not _populated(value):
                problems.append(f"analysis_contract.{field}.{name} needs a concrete study-specific description")
        for name in choices.get(field, ()):
            choice = section.get(name)
            if not isinstance(choice, dict) or not isinstance(choice.get("applicable"), bool):
                problems.append(f"analysis_contract.{field}.{name} must state applicable true/false")
                continue
            required = "definition" if choice["applicable"] else "reason"
            value = choice.get(required)
            minimum = 8 if choice["applicable"] else 20
            if not isinstance(value, str) or len(value.strip()) < minimum or not _populated(value) or value.strip().lower() in {"n/a", "na", "not applicable"}:
                problems.append(f"analysis_contract.{field}.{name}.{required} needs the actual rule or design-based N/A reason")
    keys = contract.get("unit_and_denominators", {}).get("key_fields") if isinstance(contract.get("unit_and_denominators"), dict) else None
    if not isinstance(keys, list) or not keys or any(not isinstance(k, str) or not k.strip() for k in keys) or len(set(keys)) != len(keys):
        problems.append("analysis_contract.unit_and_denominators.key_fields must identify the actual analysis unit (including composite keys)")
    return problems


def writing_sources(project: Path, *, validate_analysis: bool = True) -> dict[str, str]:
    from analysis.reproduce import verify
    defects = verify(project) if validate_analysis else []
    if defects:
        raise ValueError("Analysis replay evidence: " + "; ".join(defects[:5]))
    contract, facts = load(project, CONTRACT), load(project, FACTS)
    if "interval_rules" in contract:
        from .intervals import check as check_intervals
        check_intervals(project,contract,produced=True)
    problems = contract_problems(project, contract)
    if problems:
        raise ValueError("; ".join(problems[:8]))
    for rel, doc, keys in ((CONTRACT, contract, CONTRACT_KEYS), (FACTS, facts, STORY_KEYS)):
        missing = [key for key in keys if not _populated(doc.get(key))]
        if missing:
            raise ValueError(f"{rel}: unresolved fields: {', '.join(missing)}")
    support = facts.get("result_sources")
    if not isinstance(support, list) or not support:
        raise ValueError("study_facts.result_sources must identify executed result JSONs")
    for rel in support:
        if not str(rel).startswith("03_analysis/results/") or not str(rel).endswith(".json"):
            raise ValueError(f"not a result source: {rel}")
        json.loads(_safe_path(project, rel)[1].read_text(encoding="utf-8"))
    explicit = [CONTRACT, FACTS, "01_protocol/protocol_final.md",
                "02_data/acquisition_manifest.json"]
    # Protect the originally proposed outcomes even when their display order changes.
    from .maturity import enabled, IDEA
    if enabled(project) and (project / IDEA).is_file():
        explicit.append(IDEA)
    # Old studies keep their real deviation source; new studies use the final
    # protocol's deviations section, without maintaining a second manual copy.
    if (project / "01_protocol/protocol_diff.md").is_file():
        explicit.append("01_protocol/protocol_diff.md")
    files = {rel: _safe_path(project, rel)[1] for rel in explicit}
    files.update({rel: _safe_path(project, rel)[1] for rel in support})
    for pattern in ("03_analysis/code/**/*", "03_analysis/results/*.json"):
        for path in project.glob(pattern):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                files[path.relative_to(project).as_posix()] = path
    if not any(rel.startswith("03_analysis/code/") for rel in files):
        raise ValueError("no executed analysis source code")
    for rel, path in files.items():
        if not path.is_file():
            raise ValueError(f"writing-readiness input missing: {rel}")
    return {rel: _sha256(path) for rel, path in sorted(files.items())}


def freeze_writing(project: Path) -> dict:
    from .state import State,version_tuple

    state = State(project).load()
    from .revision import permits
    if state.current != "S06_protocol_final" and not permits(project, "S06_protocol_final"):
        raise ValueError("writing freeze is created only at S06 after analysis has converged")
    sources=writing_sources(project)
    bound=version_tuple(str(state.data.get("pipeline_version","0"))) >= (1,20,0)
    decisions={}
    for name, value in (("analysis_converged", "YES"), ("go_nogo_2", "GO")):
        if (state.decision(name) or {}).get("value") != value:
            raise ValueError(f"{name}={value} must be recorded before freezing")
        record=state.decision(name)
        if bound and record.get("scientific_inputs") != sources:
            before=record.get("scientific_inputs",{})
            changed=sorted(p for p in set(before)|set(sources) if before.get(p)!=sources.get(p))
            raise ValueError(f"{name} belongs to missing/older scientific evidence; reassess this decision on current results, do not rerun unchanged analyses: {', '.join(changed[:6])}")
        decisions[name]={k:record.get(k) for k in ("value","rationale","scientific_inputs")}
    payload = {"schema_version": 2 if bound else 1, "files": sources}
    if bound: payload["scientific_decisions"]=decisions
    atomic_json(project / FREEZE, payload)
    return payload


def verify_writing(project: Path, *, validate_analysis: bool = True) -> list[str]:
    try:
        frozen = load(project, FREEZE)
        current = writing_sources(project,validate_analysis=validate_analysis)
        if frozen.get("schema_version") not in {1,2} or frozen.get("files") != current:
            return ["analysis, protocol or clinical story changed after S06; return to its owner and refreeze"]
        if frozen.get("schema_version")==2:
            from .state import State
            state=State(project).load()
            for name,value in (("analysis_converged","YES"),("go_nogo_2","GO")):
                record=state.decision(name) or {}
                decision={k:record.get(k) for k in ("value","rationale","scientific_inputs")}
                if (record.get("value")!=value or record.get("scientific_inputs")!=current
                        or frozen.get("scientific_decisions",{}).get(name)!=decision):
                    return [f"{name}: scientific decision/evidence changed after writing freeze; reassess and refreeze at the owner, not a full analysis replay"]
    except (OSError, ValueError, TypeError) as exc:
        return [str(exc)]
    return []


def verify_displays(project: Path) -> list[str]:
    """Require an actual low-cost preview and a substantive reader account per display."""
    try:
        plan = load(project, "01_protocol/artifact_plan.json")
        review = load(project, PROTOTYPES)
        expected = {entry["id"]: entry for group in
                    ("main_figures", "main_tables", "supp_figures", "supp_tables")
                    for entry in plan.get(group, [])}
        rows = review.get("items", [])
        observed = {row["id"]: row for row in rows}
        if len(observed) != len(rows) or set(expected) != set(observed):
            return ["display review must cover each planned display exactly once"]
        problems = []
        benchmarked = (project / "01_protocol/artifact_benchmark.md").is_file()
        reader_accounts = set()
        supplementary = {entry["id"] for group in ("supp_figures", "supp_tables") for entry in plan.get(group, [])}
        for key, entry in expected.items():
            row = observed[key]
            contract = entry.get("reader_contract", {})
            shared = row.get("prototype_of")
            if shared:
                # Only repeated supplemental layouts may share an inspected prototype.
                # Each final display still receives its own production/medical reading.
                representative = expected.get(shared, {})
                template = entry.get("prototype_template", {})
                if (key not in supplementary or shared == key or shared not in observed
                        or observed[shared].get("prototype_of")
                        or key.startswith("Figure") != shared.startswith("Figure")
                        or not isinstance(template, dict) or not template.get("file")
                        or not isinstance(template.get("parameters"), dict) or not template["parameters"]
                        or template != representative.get("prototype_template")):
                    problems.append(f"{key}: only same-kind supplementary displays with the same actual template/parameters may share a direct prototype")
                else:
                    _, template_file = _safe_path(project, template["file"])
                    if (not template_file.is_file() or observed[shared].get("template_sha256") != _sha256(template_file)):
                        problems.append(f"{key}: representative prototype does not bind the current layout template")
                from .benchmark import contract_hash
                if row.get("contract_hash") != contract_hash(entry):
                    problems.append(f"{key}: shared prototype still needs its own current clinical contract")
                for field in ("population", "comparison", "measure", "denominator_and_units", "interpretation_limit"):
                    if not _populated(contract.get(field)):
                        problems.append(f"{key}: missing reader_contract.{field}")
                source_hashes = {r: _sha256(_safe_path(project, r)[1]) for r in entry.get("source_results", [])}
                if row.get("source_hashes") != source_hashes:
                    problems.append(f"{key}: shared prototype's result bindings are stale")
                continue
            if benchmarked:
                from .benchmark import contract_hash
                if row.get("contract_hash") != contract_hash(entry) or row.get("question") != contract.get("question"):
                    problems.append(f"{key}: prototype review must bind this display's current concrete question/contract")
                account = str(row.get("reader_explanation", "")).strip().casefold()
                if account in reader_accounts: problems.append(f"{key}: copied reader explanation is not an item-specific review")
                reader_accounts.add(account)
            for field in ("population", "comparison", "measure", "denominator_and_units", "interpretation_limit"):
                if not _populated(contract.get(field)) or len(str(contract[field]).strip()) < 8:
                    problems.append(f"{key}: explain reader_contract.{field}; give a reason when inapplicable")
            rel, preview = _safe_path(project, row.get("preview", ""))
            allowed = {".png", ".svg", ".pdf"} if key.startswith("Figure") else {".md", ".csv"}
            if not rel.startswith("01_protocol/prototypes/") or preview.suffix.lower() not in allowed:
                problems.append(f"{key}: preview must be a cheap prototype under 01_protocol/prototypes")
            if not preview.is_file() or row.get("preview_sha256") != _sha256(preview):
                problems.append(f"{key}: preview is missing or changed since reader review")
            for field in ("question", "reader_explanation", "denominator_units_missingness",
                          "encoding_overlap", "layout", "reviewer"):
                if not _populated(row.get(field)) or len(str(row[field]).strip()) < 8:
                    problems.append(f"{key}: substantive {field} is required")
            if row.get("verdict") != "PASS":
                problems.append(f"{key}: reader test has not passed")
            sources = entry.get("source_results", [])
            source_hashes = {r: _sha256(_safe_path(project, r)[1]) for r in sources}
            if row.get("source_hashes") != source_hashes:
                problems.append(f"{key}: reader review does not match current result sources")
        return problems
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [str(exc)]


def reader_inputs(project: Path, *, protocol_context: bool = False) -> dict[str, str]:
    """Small read-only handoff inventory; no patient records or extra dossier."""
    plan = load(project, "01_protocol/artifact_plan.json")
    files = {"07_manuscript/full_manuscript.md", "01_protocol/artifact_plan.json",
             "05_figures/legends.md", "04_tables/table_captions.md"}
    for rel in ("01_protocol/study_facts.json", "07_manuscript/claim_bindings.json", "01_protocol/artifact_benchmark.md"):
        if (project / rel).is_file():
            files.add(rel)
    binding_file=project/"07_manuscript/claim_bindings.json"
    if binding_file.is_file():
        for row in json.loads(binding_file.read_text(encoding="utf-8")).get("source_claims",[]):
            rel=row.get("fulltext","")
            if not rel.startswith("06_refs/fulltext/"): raise ValueError("Prior-study numeric evidence must remain a registered full-text source")
            files.add(rel)
    optional = "07_manuscript/supplementary_methods.md"
    if (project / optional).is_file():
        files.add(optional)
    if protocol_context:
        for rel in ("01_protocol/protocol_v1.md", "01_protocol/protocol_final.md",
                    "01_protocol/protocol_diff.md", "01_protocol/analysis_contract.json"):
            if (project / rel).is_file():
                files.add(rel)  # Review context; never manuscript filler or a new report.
    for group in ("main_figures", "supp_figures", "main_tables", "supp_tables"):
        for entry in plan.get(group, []):
            rel = entry.get("file", "")
            if not rel:
                raise ValueError(f"{entry.get('id')}: no rendered display file")
            files.add(rel)
    return {rel: _sha256(_safe_path(project, rel)[1]) for rel in sorted(files)}


def verify_reader_review(project: Path) -> list[str]:
    import re
    try:
        from .reviewrounds import latest, inputs
        round_record = latest(project, "manuscript")
        from .draftquality import current_rules, PUBLISHED
        if current_rules(project):
            from .state import State
            if not round_record or round_record.get("schema_version") != 7 or not round_record.get("report"):
                return ["Attach the actual independent manuscript assessment before continuing"]
            if (_sha256(project/PUBLISHED) != round_record["reports"][0]["sha256"]
                    or _sha256(project/round_record["report"]["path"]) != round_record["report"]["sha256"]
                    or (State(project).load().decision("independent_publishability") or {}).get("value") != round_record["verdict"]):
                return ["The original review, independent verdict and active round must agree"]
        report_path = (project / round_record["report"]["path"]) if round_record and round_record.get("report") else project / "07_manuscript/independent_publishability_review.md"
        report = report_path.read_text(encoding="utf-8")
        metadata = [json.loads(block) for block in re.findall(r"```json\s*\n(.*?)\n```", report, re.S)]
        evidence = [doc for doc in metadata if isinstance(doc, dict) and "reviewed_artifacts" in doc]
        expected = round_record["reviewed_artifacts"] if round_record else reader_inputs(project)
        if round_record and inputs(project, "manuscript") != round_record.get("reviewed_after", round_record["before"]):
            return ["scientific review inputs changed; obtain actual independent delta revalidation before closing scientific revisions"]
        if len(evidence) != 1 or evidence[0]["reviewed_artifacts"] != expected:
            return ["independent reader review must identify the exact current manuscript, supplement, tables AND rendered figures"]
        for heading in ("Reader comprehension", "Medical presentation"):
            match = re.search(r"(?mi)^#{1,3}\s+" + re.escape(heading) + r"\s*$\n(.*?)(?=^#{1,3}\s|\Z)", report, re.S | re.M)
            if not match or len(match.group(1).strip()) < 80:
                return [f"independent review needs substantive {heading} findings, not only a PASS label"]
        return []
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [str(exc)]
