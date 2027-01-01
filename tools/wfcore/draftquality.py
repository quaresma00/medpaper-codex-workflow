"""Bind scientific draft readiness to evidence, real outputs and an independent judgment."""
import json
import re
from .readiness import load
from .packagefreeze import _safe_path, _sha256
from .benchmarkmetrics import current_rules

MASTER = "07_manuscript/full_manuscript.md"
PUBLISHED = "07_manuscript/independent_publishability_review.md"
DOMAINS = ("prose", "references", "displays")
TASKS = {
    "introduction": {"consequence", "prior_evidence", "gap", "objective"},
    "methods": {"entry", "measurement", "comparison", "time", "missing_bias", "analysis"},
    "results": {"population", "comparison", "precision", "limitations"},
    "discussion": {"interpretation", "prior_evidence", "alternatives", "bias_direction",
                   "generalizability", "implications"},
}


def normal(s):
    return " ".join(s.split()) if isinstance(s, str) else ""


def concrete(s):
    return len(re.findall(r"[a-zA-Z0-9\u3400-\u9fff]", normal(s))) >= 10


def comparator_issues(rows):
    errors, seen = [], set()
    for row in rows:
        match = row.get("study_match", {})
        key = row.get("citekey")
        study = normal(match.get("study_id")).casefold()
        if (not study or study in seen or match.get("article_type") != "original_research"
                or any(not normal(match.get(k)) for k in ("design", "question", "scope"))):
            errors.append(f"{key}: use distinct full original studies matched on design/question/scope. "
                          "Keep short reports and repeat versions in the evidence pool only")
        seen.add(study)
        for item in row.get("observations", {}).get("display_inventory", []):
            if item.get("kind") in {"main_figure", "supp_figure"} and item.get("display_purpose") not in {
                    "design", "context", "result", "unknown"}:
                errors.append(f"{key}: distinguish result figures from design and context, mark unknown if unavailable")
    return errors


def argument(section, text, review):
    """One or more reasoning functions per actual passage, never a heading or word quota."""
    from .checks.refs import citekeys
    if section not in TASKS:
        return
    body = re.sub(r"^ {0,3}#{1,6}\s+.*$", "", text, flags=re.M)
    paragraphs = [normal(p) for p in re.split(r"\n\s*\n", body)]
    rows = review.get("argument", [])
    if not isinstance(rows, list):
        raise ValueError(f"{section}: argument must locate the reasoning in actual paragraphs")
    covered, anchors = set(), set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{section}: an argument entry must identify a passage and its functions")
        quote = normal(row.get("quote"))
        acts = row.get("tasks")
        if (not isinstance(acts, list) or not acts or not set(acts) <= TASKS[section]
                or not concrete(quote) or quote in anchors or not any(quote in p for p in paragraphs)):
            raise ValueError(f"{section}: map the actual argument to current prose. Combine tasks sharing a passage")
        if "prior_evidence" in acts and not citekeys(quote):
            raise ValueError(f"{section}: locate the actual comparison with cited previous evidence")
        if not concrete(row.get("interpretation")):
            raise ValueError(f"{section}: explain what the passage establishes or why an element is inapplicable")
        anchors.add(quote)
        covered.update(acts)
    if covered != TASKS[section]:
        raise ValueError(f"{section}: missing argument or clinical limitation: {sorted(TASKS[section]-covered)}")
    if section in {"introduction", "discussion"} and len(anchors) == 1:
        raise ValueError(f"{section}: locate the prior evidence separately from the contribution of this study")


def display_plan(plan, doc, questions):
    """A reader task must be carried by the right clinical result, not a file count."""
    from .displayquality import GROUPS
    items = {row["id"]: (group, row) for group in GROUPS for row in plan.get(group, [])}
    errors = []
    roles = doc["adaptation"]["displays"]["role_mapping"]
    primary = next(row for row in roles if row["role"] == "primary_results")
    identified = set(primary.get("display_ids", []))
    for key, (group, row) in items.items():
        if row.get("display_purpose") not in {"result", "design", "context"}:
            errors.append(f"{key}: specify display_purpose result, design or context")
    if not primary.get("applicable"):
        errors.append("primary_results: a primary question cannot be declared inapplicable")
    question_map = doc["adaptation"]["displays"].get("question_map", {})
    known = {task["id"] for task in questions}
    if not isinstance(question_map, dict) or set(question_map) - known:
        return errors + ["Map existing reporting question IDs in adaptation.displays.question_map"]
    for task in questions:
        if task["priority"] not in {"primary", "interpretation"}:
            continue
        key = task["id"]
        target = question_map.get(key, {})
        ids = target.get("display_ids", [])
        if not isinstance(ids, list) or any(i not in items for i in ids):
            errors.append(f"{key}: identify actual displays in question_map.display_ids")
            continue
        if not ids:
            if ((task["priority"] == "primary" and task.get("findings"))
                    or not concrete(target.get("prose_reason"))):
                errors.append(f"{key}: map the actual primary estimate or explain a genuine prose-only finding")
            continue
        for i in ids:
            group, item = items[i]
            if (item.get("display_purpose") != "result" or
                    (task["priority"] == "primary" and (i not in identified or not group.startswith("main_")))):
                errors.append(f"{key}: {i} must actually show the result at the required level, not baseline/selection alone")
            panel = target.get("panels", {}).get(i, [])
            if (item.get("panels") and (not isinstance(panel,list) or not panel or not set(panel) <= set(item["panels"]))):
                errors.append(f"{key}: locate the actual comparison panels in {i}")

    return errors


def question_issues(task, catalog, sources):
    from .claims import pointer
    if task.get("priority") not in {"primary", "interpretation"}:
        return []
    spec = task.get("reader_task", {})
    key = task["id"]
    if not isinstance(spec, dict) or any(not normal(spec.get(k)) for k in
            ("unit", "groups", "time", "uncertainty", "misreading", "relationship")):
        return [f"{key}: define the reader comparison, unit, groups, time, uncertainty and risk of misreading"]
    # Relationship is open vocabulary. Where a specific relationship is promised,
    # the producer must actually report it. Marginal estimates cannot establish pairing.
    kind = spec["relationship"]
    if kind in ("paired_transition", "calibration") and task.get("findings"):
        for ident in task["findings"]:
            fact = catalog.get(ident)
            if fact and pointer(sources[fact["source"]], fact["pointer"]).get("kind") == kind:
                return []
        return [f"{key}: missing executed {kind} finding. Do not infer transitions from margins or calibration from discrimination"]
    return []


def objections(project):
    """A completed edit does not erase a quality objection or the author's original words."""
    import hashlib
    result = {}
    for path in sorted((project/".wf/revisions").glob("R*.json")):
        if not path.stem[1:].isdigit():
            continue
        batch = load(project, path.relative_to(project).as_posix())
        if batch.get("review_stage", "")[:3] not in {"S12", "S17", "S19"}:
            continue
        for i, row in enumerate(batch.get("feedback_updates", [])):
            if row.get("feedback_origin") != "author":
                continue
            words = row.get("feedback_verbatim", "")
            if not normal(words):
                raise ValueError("Missing actual author words in " + path.stem)
            if not (row.get("quality_domains") or re.search(
                    r"简[单陋]|单薄|过短|太短|篇幅|字数|引言|讨论|参考文献|引用|文献|图[型形数表]|作图|主图|补图|图.{0,9}[少简]"
                    r"|introduction|discussion|references?|citations?|figures?|too short|too few|too simple", words, re.I)):
                continue
            result[f"{path.stem}.{i}"] = {
                "source": f".wf/revisions/{path.name}#feedback_updates/{i}",
                "sha256": hashlib.sha256(words.encode("utf-8")).hexdigest(),
                "status": batch.get("status"), "items": row.get("item_ids", [])}
    return result


def assignment(project):
    from .benchmarkmetrics import metrics_report
    from .readerfirst import closest
    data = metrics_report(project)
    if "signals" not in data:
        raise ValueError("Assemble the scientific working draft and measure it before S18")
    return {"signals": data["signals"], "objections": objections(project),
            "comparator": closest(project)["citekey"]}


def verify_assessment(project, record, task, evidence, bodies, selection):
    """Validate the independent reading of each open concern against actual passages."""
    from .benchmarkmetrics import split_md
    from .checks.refs import citekeys
    reviewer = evidence.get("reviewer", {})
    who = normal(reviewer.get("agent_id")).casefold()
    if (reviewer.get("role") != "independent_subagent" or not who
            or who in {normal(record.get("executor_id")).casefold(), "executor", "main", "primary", "self", "simulation"}
            or not normal(reviewer.get("delegation_id")) or evidence.get("review_id") != record["id"]):
        raise ValueError("Bind the real delegated review to this round, executor and distinct independent reader")
    original = record.get("reviewer")
    if original and who != normal(original["agent_id"]).casefold():
        raise ValueError("Use the original reviewer for the focused correction or explicitly restart a lost reading")
    verdict = evidence.get("verdict")
    if verdict not in {"READY", "REVISE", "NOT_READY"} or not re.match(
            r"^\s*(?:\*\*)?" + verdict + r"\b", bodies.get("Verdict", "")):
        raise ValueError("The report Verdict must start with its actual READY / REVISE / NOT_READY decision")
    blocking = {f["id"] for f in evidence["findings"] if f["category"] != "preference" or f["affects_science"]}
    if bool(blocking) != (verdict != "READY"):
        raise ValueError("Independent verdict disagrees with actual mandatory findings")
    rows = evidence.get("assessment", {})
    if not isinstance(rows, dict) or set(rows) != set(DOMAINS):
        raise ValueError("Independently assess prose, references and displays in this manuscript")
    text = (project/MASTER).read_text(encoding="utf-8")
    parts = split_md(project, text, False)
    from .readerfirst import closest
    example = closest(project)
    if task["comparator"] != example["citekey"]:
        raise ValueError("The closest comparator changed")
    from .benchmark import dossier
    questions = dossier(project)["adaptation"]["displays"]["question_map"]
    linked, seen = set(), set()
    for domain, row in rows.items():
        signals = task["signals"].get(domain, [])
        reason = normal(row.get("reason"))
        ids = set(row.get("finding_ids", []))
        if (not concrete(reason) or reason in seen or not ids <= blocking
                or row.get("decision") != ("revise" if ids else "sufficient")
                or sorted(row.get("signals", [])) != sorted(signals)):
            raise ValueError(f"{domain}: give the actual independent decision on each signal and link real defects")
        seen.add(reason)
        linked.update(ids)
        if signals:
            locator = normal(row.get("comparator_locator"))
            if not locator or not any(locator == normal(e.get("locator")) for e in example["evidence"]):
                raise ValueError(f"{domain}: identify the corresponding closest full-text evidence locator")
        if domain == "displays":
            if not row.get("question_id") or row.get("question_id") not in questions or not concrete(row.get("readback")):
                raise ValueError("Show how a reader recovers the actual comparison and uncertainty, or why it is missing")
            continue
        quotes = row.get("passages", {})
        affected = {key.split(".")[1] for key in signals if "." in key}
        if not quotes or not isinstance(quotes, dict) or affected - quotes.keys():
            raise ValueError(f"{domain}: locate all affected sections in the current manuscript")
        for section, quote in quotes.items():
            if not concrete(quote) or normal(quote) not in normal(parts.get(section)):
                raise ValueError(f"{domain}: missing actual {section} passage")
        if domain == "references" and not ids and not any(citekeys(q) for q in quotes.values()):
            raise ValueError("Review the actual cited support for a manuscript claim")
    if linked != blocking:
        raise ValueError("Associate all mandatory findings with their affected draft dimensions")
    if len(task["signals"]) > 1 and not concrete(evidence.get("joint_review")):
        raise ValueError("Multiple dimensions flagged. Check the common cause and resulting changes together")
    replies = evidence.get("author_objections", {})
    if not isinstance(replies, dict) or replies.keys() != task["objections"].keys():
        raise ValueError("Review each actual author objection independently for this version")
    for key, objection in task["objections"].items():
        reply = replies[key]
        if (reply.get("sha256") != objection["sha256"] or reply.get("file") not in selection
                or not normal(reply.get("locator")) or not concrete(reply.get("outcome"))
                or reply.get("decision") not in {"resolved","revise"}
                or (reply.get("decision") == "revise" and reply.get("finding_id") not in blocking)
                or (reply.get("decision") == "resolved" and reply.get("finding_id"))):
            raise ValueError(f"{key}: bind the objection to the actual revised file, location and remaining issue")
    return verdict


def require_draft(project, record, *, closing=False, current=None):
    """One author-facing readiness check. Earlier pins retain the terms of their own approval."""
    from .state import State
    if not current_rules(project):
        return
    state = State(project).load()
    if not record or record.get("schema_version") != 7 or not record.get("report"):
        raise ValueError("Working draft. Current independent assessment missing")
    approved = (record.get("user_decision") or {}).get("value") == "no_further_review"
    if (state.data.get("active_revision_round") and not approved) or record.get("revalidation_request"):
        raise ValueError("Working draft. A correction or focused reading is open")
    if not closing and (not record.get("closed_at") or record.get("unresolved")):
        raise ValueError("Working draft. Close actual corrections before author review")
    if (record["report"].get("verdict") != "READY" or record.get("verdict") != "READY"
            or (state.decision("independent_publishability") or {}).get("value") != "READY"):
        raise ValueError("Working draft. Independent verdict requires correction and focused revalidation")
    if record["assessment_task"]["objections"] != objections(project):
        raise ValueError("Working draft. Changed author objection needs independent revalidation")
    if any(v["status"] != "complete" for v in record["assessment_task"]["objections"].values()):
        raise ValueError("Unresolved author quality objection")
    history = record.get("reports", [])
    if not history or record["report"] != history[-1] or _sha256(project/PUBLISHED) != history[0]["sha256"]:
        raise ValueError("Independent assessment is missing or the published original changed")
    for report in history:
        if _sha256(_safe_path(project, report["path"])[1]) != report["sha256"]:
            raise ValueError("Independent assessment history changed")
    from .reviewrounds import inputs, input_drift
    if current is None:
        current = inputs(project, "manuscript")
    if input_drift(project, record.get("reviewed_after", record["before"]), current, record.get("container_inputs")):
        raise ValueError("Working draft. Revalidate only the changed evidence and affected passages or displays")
    if closing and assignment(project) != record["assessment_task"]:
        raise ValueError("Changed scientific signals require focused revalidation")
    if not closing:
        mandatory = {f["id"] for f in record["findings"] if f["category"] != "preference" or f["affects_science"]}
        if mandatory - record.get("finding_resolutions", {}).keys():
            raise ValueError("Independent mandatory findings remain unresolved")


def progress(project):
    """Bounded status, never an approval decision or an estimate of acceptance."""
    from .earlyreview import RECORD
    from .reviewrounds import latest
    early = load(project, RECORD) if (project/RECORD).is_file() else {}
    record = latest(project, "manuscript") or {}
    return {"scientific_feasibility_only": early.get("verdict", "pending"),
            "assembly": "working_draft" if (project/MASTER).is_file() else "pending",
            "independent_verdict_recorded": record.get("verdict", "pending"),
            "signals_at_reading": record.get("assessment_task", {}).get("signals"),
            "author_answer_recorded": (record.get("user_decision") or {}).get("value", "pending")}
