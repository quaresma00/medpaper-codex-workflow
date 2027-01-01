"""Scientific reporting completeness. Never infer reader acceptance from quantity."""
import re
from .readiness import load
from .packagefreeze import _safe_path, _sha256
from .state import State, version_tuple

STORY = "01_protocol/study_facts.json"
IDEA = "01_protocol/idea.json"
SCIENCE = "07_manuscript"
JOURNAL = "08_submission/integration"


def enabled(project):
    state = State(project)
    if not state.exists():
        return False
    data = state.load().data
    return version_tuple(str(data.get("engine_pin") or data.get("pipeline_version") or "0")) >= (1, 38, 0)


def _text(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def _specific(value):
    return len(re.findall(r"[a-zA-Z0-9\u3400-\u9fff]", _text(value))) >= 8


def _plan(project):
    """Map intake endpoints and designated publishable outputs to clinical questions."""
    from .claims import facts, pointer
    story = load(project, STORY)
    tasks = story.get("reporting_questions")
    if not isinstance(tasks, list) or not tasks or any(not isinstance(t, dict) for t in tasks):
        raise ValueError("study_facts.reporting_questions missing. Map primary, key secondary and interpretation-changing findings before writing")
    catalog = facts(project) if story.get("numeric_facts") else {}
    intake = load(project, IDEA).get("outcomes")
    if not isinstance(intake, dict) or any(not isinstance(intake.get(k, []), list)
                                           for k in ("primary", "secondary")):
        raise ValueError("Map the intake outcomes explicitly before assessing coverage")
    expected = {f"{role}:{i}" for role in ("primary", "secondary")
                for i, _ in enumerate(intake.get(role) or [])}
    covered, assigned, seen, errors = set(), set(), set(), []
    sources = {rel: load(project, rel) for rel in story["result_sources"]}
    if not sources or any(not k.startswith("03_analysis/results/") or not k.endswith(".json") for k in sources):
        raise ValueError("Use executed result JSON as evidence")
    if not isinstance(story.get("ancillary_facts", {}), dict):
        raise ValueError("ancillary_facts must map unused fact IDs to specific purposes")
    from .draftquality import current_rules, question_issues
    modern = current_rules(project)
    for task in tasks:
        key, priority = task.get("id"), task.get("priority")
        if not _text(key) or key in seen or not _text(task.get("question")):
            raise ValueError("Give each reporting question a distinct id and actual medical question")
        seen.add(key)
        if priority not in ("primary", "secondary", "interpretation"):
            errors.append(f"{key}: specify primary, secondary or interpretation")
        if not isinstance(task.get("outcomes", []), list):
            raise ValueError(f"{key}: outcomes must be a list of intake IDs")
        for endpoint in task.get("outcomes", []):
            if endpoint not in expected or (endpoint.startswith("primary:") and priority != "primary"):
                errors.append(f"{key}: unknown or demoted intake outcome {endpoint}")
            covered.add(endpoint)
        findings = task.get("findings", {})
        if not isinstance(findings, dict):
            raise ValueError(f"{key}: findings maps fact IDs to the fields the reader needs")
        if not findings:
            # Narrative findings or documented inability to estimate an endpoint.
            ref = task.get("evidence", {})
            if not isinstance(ref, dict):
                raise ValueError(f"{key}: missing evidence locator")
            if ref.get("source") == "01_protocol/protocol_final.md":
                original = (project/ref["source"]).read_text(encoding="utf-8")
            elif ref.get("source") in sources:
                original = pointer(sources[ref["source"]], ref.get("pointer"))
            else:
                original = ""
            if not _specific(ref.get("quote")) or _text(ref["quote"]) not in _text(original):
                errors.append(f"{key}: locate the actual narrative finding or documented non-estimability")
        for ident, fields in findings.items():
            assigned.add(ident)
            if ident not in catalog or not isinstance(fields, list) or not fields:
                errors.append(f"{key}: select fields from the actual finding {ident}")
                continue
            values = catalog[ident]["values"]
            if catalog[ident]["source"] not in sources or not set(fields) <= values.keys():
                errors.append(f"{key}: missing executed field for {ident}")
            # The ordinary estimate with its precision cannot be reduced to n or P.
            needed = {"estimate","ci_low","ci_high"} & {k for k,v in values.items() if v is not None}
            if needed - set(fields):
                errors.append(f"{key}: include {ident} effect/precision {sorted(needed-set(fields))}")
        if modern:
            errors.extend(question_issues(task, catalog, sources))
        if task.get("comparison") not in (None, "descriptive", "inferential"):
            errors.append(f"{key}: specify descriptive or inferential comparison when applicable")
        if task.get("comparison") == "inferential":
            contrast = task.get("contrast_fact")
            # Only a contrast identified as such by the producing analysis qualifies.
            fact = catalog.get(contrast)
            if (contrast not in findings or not fact or fact["source"] not in sources or
                    pointer(sources[fact["source"]], fact["pointer"]).get("kind") != "contrast"):
                errors.append(f"{key}: group estimates alone cannot establish a between-group contrast")
    if not any(t.get("priority") == "primary" for t in tasks):
        errors.append("Identify the primary research question")
    if expected - covered:
        errors.append("Unaccounted intake outcomes: " + ", ".join(sorted(expected-covered)))
    # Only the producer's explicitly reportable result objects, never all scalars
    # in a data export. Ancillary diagnostics stay outside the published story.
    mapped = {(row["source"], row["pointer"]): ident for ident,row in catalog.items()}
    for rel, data in sources.items():
        reported = data.get("reported")
        if not isinstance(reported, dict):
            continue
        for name, value in reported.items():
            if not isinstance(value, dict) or not {"context","values"} <= value.keys():
                continue
            ptr = "/reported/" + name.replace("~","~0").replace("/","~1")
            if (rel, ptr) not in mapped:
                errors.append(f"Reportable output missing from numeric_facts: {rel}#{ptr}")
    for ident in catalog.keys() - assigned:
        if not _specific(story.get("ancillary_facts", {}).get(ident)):
            errors.append(f"{ident}: map this finding to a question or identify its ancillary purpose")
    return tasks, catalog, errors


def _visible(project, root, early, final, catalog):
    from functools import cache
    from .attribution import resolve, table_context_checker, table_labels
    from .claims import _locate_claim, _outline
    from .clinicalpresentation import label as clinical_label
    from .benchmark import display_source
    from .manuscript_scope import chapters, chapter_names
    from .xlsxlite import numeric_cell_values
    layer = "science" if root == SCIENCE else "journal"
    plan = load(project, ("01_protocol" if layer == "science" else root) + "/artifact_plan.json")
    rel = root + ("/results.md" if early else "/full_manuscript.md")
    text = (project/rel).read_text(encoding="utf-8")
    names = chapter_names(["Results", "Findings", "Results and Discussion"], project, rel)
    if layer == "journal" and (project/"08_submission/submission_requirements.json").is_file():
        aliases = load(project, "08_submission/submission_requirements.json").get("section_aliases", {})
        names.update(v.casefold().strip() for k,v in aliases.items() if k.casefold() == "results")
    results = text if early else "\n".join(text[start:end] for title,start,_,end in chapters(text) if title in names)
    inputs = load(project, root+"/claim_bindings.json")
    rows = list(inputs["claims"])
    if any(not isinstance(r, dict) for r in rows):
        raise ValueError("Invalid claim binding")
    if layer == "journal":
        rows += [r for r in load(project, SCIENCE+"/claim_bindings.json")["claims"] if r.get("cell")]
    locations, problems = {}, []
    state = State(project).load().data
    localized = version_tuple(str(state.get("engine_pin") or state["pipeline_version"])) >= (1, 39, 0)
    label = cache(lambda value: clinical_label(value, project))
    outline = _outline(results)
    check_axis = None

    def record(row, location, sheet=None, display=None):
        nonlocal check_axis
        if row.get("kind") == "unit_scale":
            return
        matches = None
        if localized or "value_bindings" in row:
            try:
                if sheet is None:
                    _, _, scope = _locate_claim(results, row["text"], row, outline)
                    matches = resolve(row, catalog, label_lookup=label, scope=scope)
                else:
                    stub, header = table_labels(sheet, row)
                    if check_axis is None:
                        check_axis = table_context_checker(catalog, label)
                    check_axis(row, stub, header)
                    matches = resolve(row, catalog, label_lookup=label, header=header)
            except ValueError as exc:
                at = f"{row['sheet']}!{row['cell']}" if sheet is not None else row["text"][:70]
                problems.append(f"{row['path']} {at}: {exc}")
                return
        for ident in row.get("fact_ids", []):
            fields = None if matches is None else {f for key, f in matches if key == ident}
            locations.setdefault(ident, []).append((location, row["text"], fields, display))

    for row in rows:
        if (row.get("path") == rel and _text(row.get("text")) and row["text"] in results
                and not (row.get("section") and row["section"][0].casefold() == "abstract")):
            record(row, "results")
    books = {}
    for group in ("main_tables", "supp_tables"):
        for table in plan.get(group, []):
            path = table.get("source_file") if layer == "journal" else None
            if not path or not path.casefold().endswith(".xlsx"):
                path = display_source(project, table, layer, False)
            if not path.casefold().endswith(".xlsx"):
                continue
            if path not in books:
                source = _safe_path(project,path)[1]
                current = {(s,c):str(v) for s,c,v in numeric_cell_values(source)}
                book = None
                if localized or any("value_bindings" in r and r.get("path") == path for r in rows):
                    from openpyxl import load_workbook
                    book = load_workbook(source, data_only=True)
                    book.close()
                books[path] = current, book
            for row in rows:
                if row.get("path") != path or not row.get("cell") or not row.get("sheet"):
                    continue
                if table.get("sheet") and table["sheet"] != row["sheet"]:
                    continue
                cells, book = books[path]
                current = cells.get((row["sheet"],row["cell"]))
                if current is not None and current == row.get("text"):
                    record(row, group, book[row["sheet"]] if book else None, table["id"])
    figures = {e["id"]:(group,e) for group in ("main_figures","supp_figures") for e in plan.get(group,[])}
    readings = {}
    for row in inputs.get("figure_readings", []):
        if not isinstance(row, dict) or row.get("id") not in figures:
            raise ValueError("Figure readings must refer to actual IDs in the current display plan")
        group, entry = figures[row["id"]]
        path = display_source(project, entry, layer, final)
        if (row.get("sha256","").upper() != _sha256(_safe_path(project,path)[1]).upper()
                or not _specific(row.get("reading")) or not isinstance(row.get("findings"), dict)):
            raise ValueError(f"{row['id']}: inspect the current rendered figure and record its actual result and precision")
        for ident, fields in row["findings"].items():
            if not isinstance(fields, list) or not fields:
                raise ValueError(f"{row['id']}: identify the visible fields for {ident}")
            readings.setdefault(ident, []).append((group,entry["source_results"],fields,row["id"]))
    return inputs, results, locations, readings, problems


def _missing_fields(values, fields, passages, *, legacy=False):
    """Match distinct printed locations, including valid P thresholds and rounded intervals."""
    from .attribution import field_role, matches, numbers
    tokens = [slot for text in passages for slot in numbers(text)]
    roles = {field_role(name) for name in values}

    # One rounded estimate cannot also serve as both ends of a confidence interval.
    options = {f: [i for i,t in enumerate(tokens) if matches(t, f, values[f], roles=roles, legacy=legacy)]
               for f in fields}
    occupied = {}

    def place(field, seen):
        for index in options[field]:
            if index not in seen:
                seen.add(index)
                if index not in occupied or place(occupied[index], seen):
                    occupied[index] = field
                    return True
        return False

    return [f for f in options if not place(f, set())]


def reporting_problems(project, *, plan_only=False, early=False, journal=False, final=False):
    """Reverse check against actual own-study claims, worksheets and reviewed figures."""
    tasks, catalog, issues = _plan(project)
    if issues or plan_only:
        return issues
    inputs, results, locations, readings, errors = _visible(
        project, JOURNAL if journal else SCIENCE, early, final, catalog)
    issues.extend(errors)
    if not isinstance(inputs.get("result_passages", {}), dict):
        raise ValueError("result_passages must map reporting question IDs to current Results quotations")
    from .draftquality import current_rules
    modern = not journal and current_rules(project)
    if modern:
        from .benchmark import dossier
        from .displayquality import story_problems
        doc = dossier(project)
        issues.extend(story_problems(load(project, "01_protocol/artifact_plan.json"), doc, project=project))
        mapping = doc["adaptation"]["displays"].get("question_map", {})
    for task in tasks:
        key = task["id"]
        displays = mapping.get(key,{}).get("display_ids",[]) if modern else []
        main = task["priority"] == "primary"
        quote = _text(inputs.get("result_passages", {}).get(key))
        if not task.get("findings") or task["priority"] == "interpretation":
            if not _specific(quote) or quote not in _text(results):
                issues.append(f"{key}: explain the actual finding, limitation or changed interpretation in Results")
        for ident, fields in task.get("findings", {}).items():
            fact = catalog[ident]
            visible = [(text, seen) for location, text, seen, _ in locations.get(ident, [])
                       if not main or not location.startswith("supp_")]
            passages = [text for text, _ in visible]
            printed = {field for _, seen in visible for field in (seen or [])}
            visual = {field for group,sources,seen,_ in readings.get(ident,[]) if fact["source"] in sources
                      and (not main or group=="main_figures") for field in seen}
            if modern and (main or task["priority"] == "interpretation") and displays:
                # Keep precision and its estimate together in at least one designated display.
                shown = {}
                for _, _, seen, display in locations.get(ident, []):
                    if display in displays:
                        shown.setdefault(display,set()).update(seen or [])
                for _, sources, seen, display in readings.get(ident, []):
                    if display in displays and fact["source"] in sources:
                        shown.setdefault(display,set()).update(seen)
                if not any(set(fields) <= values for values in shown.values()):
                    issues.append(f"{key}: show {ident} and its required fields together in a mapped display. "
                                  "The reader should not reconstruct a contrast or precision from scattered values")
            # New and opted-in rows contributed their exact fields above. Only historical
            # rows without occurrence-level attribution retain the old magnitude check.
            missing = _missing_fields(fact["values"], [name for name in fields if name not in visual | printed],
                                      [text for text, seen in visible if seen is None], legacy=True)
            if missing:
                where = "main Results or main displays" if main else "Results or displays"
                issues.append(f"{key}: {ident} {', '.join(missing)} not directly available in {where}")
            if task.get("comparison") == "descriptive" and any(re.search(
                    r"\b(?:statistically significant(?:ly)?|significantly (?:higher|lower|greater|different))\b", t, re.I)
                    for t in passages):
                issues.append(f"{key}: descriptive group estimates cannot support significance. Verify a real contrast")
    return issues

def deviation_problems(project, attention, report):
    """One located clinical explanation can address related signals in the same reading."""
    if not attention:
        return []
    from .benchmarkmetrics import split_md, BODY
    from .checks.refs import citekeys
    path = SCIENCE + "/full_manuscript.md"
    parts = split_md(project, (project/path).read_text(encoding="utf-8"), False)
    supp = project/SCIENCE/"supplementary_methods.md"
    if supp.is_file():
        parts["supplementary"] = supp.read_text(encoding="utf-8")
    decisions = report.get("range_deviations", {})
    if not isinstance(decisions, dict):
        return ["Provide evidence for the active quantity signals in range_deviations"]
    bindings = load(project, SCIENCE+"/claim_bindings.json")
    tasks = {q["id"] for q in load(project, STORY).get("reporting_questions", [])}
    problems, checked, reasons = [], set(), set()
    for key, row in decisions.items():
        if not isinstance(row, dict):
            continue
        affected = {key, *row.get("also", [])} & attention.keys()
        if not affected:
            continue
        reason = _text(row.get("reason")).casefold()
        section = row.get("section")
        passage = _text(row.get("passage"))
        evidence = _text(row.get("evidence"))
        sections = affected & {*BODY, "supplementary"}
        if (section not in parts or section not in {*BODY, "supplementary"} or sections - {section}
                or not _specific(passage) or passage not in _text(parts[section])):
            problems.append(f"{key}: give a current passage in the affected section")
            continue
        if reason in reasons or not _specific(reason) or not evidence or evidence.casefold() not in reason:
            problems.append(f"{key}: give a distinct clinical reason naming the cited paper or finding")
            continue
        located = (evidence in citekeys(passage) or any(
            evidence in c.get("fact_ids", []) and c.get("path") == path and
            _text(c.get("text")) and _text(c["text"]) in passage for c in bindings["claims"])
            or any(k == evidence and k in tasks and _specific(q) and _text(q) in passage
                   for k,q in bindings.get("result_passages", {}).items()))
        if evidence == "protocol_final" and section in {"methods", "introduction", "discussion", "supplementary"}:
            quote = _text(row.get("source_quote"))
            protocol = (project/"01_protocol/protocol_final.md").read_text(encoding="utf-8")
            located = _specific(quote) and quote in _text(protocol)
        if not located:
            problems.append(f"{key}: anchor the passage to a cited source, bound finding, or applicable protocol text")
            continue
        reasons.add(reason)
        checked.update(affected)
    for key in sorted(attention.keys() - checked):
        problems.append(f"{key}: {', '.join(attention[key])}. Recheck coverage in range_deviations, never pad")
    return problems


def verify_critique(project, bodies, task):
    """Locate the existing reader's challenge, without pretending to assess its substance."""
    from .benchmarkmetrics import split_md
    text = (project/SCIENCE/"full_manuscript.md").read_text(encoding="utf-8")
    sections = split_md(project, text, False)
    results = _text(sections.get("results") or sections.get("findings") or sections.get("results and discussion"))
    critique = bodies.get("Reporting completeness", "")
    quotes = re.findall(r'["“「]([^"”」\n]+)["”」]', critique)
    target = task["compare_after_reading"]["citekey"]
    if (not any(_specific(q) and _text(q) in results for q in quotes) or
            not re.search(r"(?<![\w-])" + re.escape(target) + r"(?![\w-])", critique)):
        raise ValueError("Reporting completeness needs a current Results quote and the closest citekey. "
                         "Explain the main rejection risk, comparator advantage and likely clinical misreading.")


def measurement_problems(project, doc, report):
    """Do not silently drop every PDF/HTML comparator from an otherwise reassuring report."""
    records = load(project, SCIENCE+"/claim_bindings.json").get("comparator_measurements", {})
    limited = report.get("measurement_limitations", {})
    problems = []
    for row in doc["comparators"]:
        if row["fulltext"].casefold().endswith(".xml"):
            continue  # JATS is measured directly. Partial coverage is shown in comparison.
        key = row["citekey"]
        item = records.get(key, {})
        measured = any(type(n) is int for name in ("words", "citations")
                       for n in item.get(name, {}).values())
        if measured:
            continue
        reason = _text(limited.get(key))
        if not _specific(reason) or not any(
                _text(e.get("locator")) and _text(e["locator"]) in reason for e in row.get("evidence", [])):
            problems.append(f"{key}: measure comparable body sections after assembly, or identify the "
                            "source limitation with a current evidence locator in measurement_limitations")
    return problems
