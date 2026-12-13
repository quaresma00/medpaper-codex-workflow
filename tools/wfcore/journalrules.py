"""Typed, article-specific requirements; never infer a cap from a number in guide prose."""
from __future__ import annotations

from .readiness import load


def effective_ceilings(requirements):
    """Resolve two compatible mandatory ceilings without losing either cited clause."""
    legacy = {"main": "limit", "abstract": "abstract_limit", "references": "reference_limit"}
    caps = {}
    for row in requirements.get("guide_rules", []):
        if not isinstance(row, dict) or row.get("status") != "required" or row.get("superseded_by"):
            continue
        check = row.get("check")
        if not isinstance(check, dict) or check.get("type") != "limit":
            continue
        field, value = check.get("field"), check.get("value")
        if isinstance(field, str) and type(value) is int and value >= 0:
            caps.setdefault(field, set()).add(value)
    result = {}
    for field, values in caps.items():
        if len(values) < 2:
            continue
        settings = requirements.get("limits" if field in legacy else "display_limits", {}).get(field)
        word = requirements.get("word_count", {})
        if isinstance(settings, dict):
            if settings.get("status") != "required" or settings.get("basis", "explicit") != "explicit" or settings.get("estimated"):
                continue
            configured = settings.get("value")
        else:
            configured = word.get(legacy.get(field))
        # Never invent a cap or silently replace an unrelated configuration.
        if type(configured) is not int or configured not in values:
            continue
        result[field] = min(values)
        if isinstance(settings, dict):
            settings["value"] = result[field]
        if field in legacy and word.get(legacy[field]) in values:
            word[legacy[field]] = result[field]
    return result


def blinded(project, target, *, context=None):
    """Resolve manuscript identity only from the chosen journal's current instructions."""
    from . import journalcontext as jc
    from .state import State, version_tuple
    from .guides import normalize
    from .packagefreeze import _safe_path, _sha256
    mirror = target.get("blinded_main_manuscript")
    if "blinded_main_manuscript" in target and type(mirror) is not bool:
        raise ValueError("The legacy blinding flag must be boolean")
    req = load(project, jc.REQUIREMENTS) if (project / jc.REQUIREMENTS).is_file() else {}
    rows = [r for r in req.get("guide_rules", []) if isinstance(r, dict) and r.get("topic") == "blinding" and not r.get("superseded_by")
            and r.get("status") not in {"unspecified", "not_applicable"}]
    state = State(project)
    record = state.load().data if state.exists() else {}
    modern = version_tuple(str(record.get("engine_pin", record.get("pipeline_version", "0")))) >= (1, 35, 0)
    if not rows and "blinding" not in req and not modern:
        return bool(mirror)  # pre-1.35 unsourced legacy layouts never override a current clause
    if not rows:
        raise ValueError("Blinding unresolved. Check the selected journal's official peer-review policy and cite its manuscript instructions before building.")
    context = context or jc.current(project)
    if (context.get("identity") != jc.identity(target) or req.get("journal_context_id") not in {None, context["context_id"]}
            or req.get("article_type") != target.get("article_type")):
        raise ValueError("Blinding evidence is from another journal, attempt or article type")
    if any(r.get("superseded_by") or r.get("resolves") for r in req.get("guide_rules", []) if isinstance(r, dict)):
        from .journalportal import supersession_problems
        issues = supersession_problems(project, context, req["guide_rules"])
        if issues:
            raise ValueError("; ".join(issues))
    raw = req.get("blinding")
    if isinstance(raw, dict):
        raw = raw.get("mode", raw.get("blinded_main_manuscript"))
    if isinstance(raw, str):
        value = raw.casefold().strip().replace(" ", "_").replace("-", "_")
        if value in {"double_blind", "double_anonymous", "double_anonymized", "double_anonymised", "anonymous", "blinded", "双盲"}:
            raw = True
        elif value in {"single_blind", "single_anonymous", "single_anonymized", "single_anonymised", "non_blind", "nonblinded", "unblinded", "open", "单盲", "开放"}:
            raw = False
    if "blinding" in req and type(raw) is not bool:
        raise ValueError("Resolve blinding explicitly from the current journal's peer-review policy")
    decisions = set()
    for row in rows:
        if row.get("status") != "required":
            continue
        source = context["sources"].get(row.get("source_id"), {})
        check = row.get("check", {})
        if source.get("context_id") != context["context_id"]:
            raise ValueError("Missing or stale current-journal blinding instructions")
        text = _safe_path(project, source["text"])[1]
        quote = normalize(row.get("quote", ""))
        if (not text.is_file() or _sha256(text) != source["text_sha256"] or len(quote) < 15
                or quote.casefold() not in normalize(text.read_text(encoding="utf-8")).casefold()
                or len(str(row.get("locator", "")).strip()) < 3):
            raise ValueError("Cite the actual current blinding clause with its location")
        if "manuscript" not in check.get("roles", []):
            continue
        if check.get("type") == "profile" and check.get("field") == "blinded_main_manuscript":
            choice = check.get("value")
        elif check.get("type") == "manual":
            choice = raw
        else:
            continue
        if type(choice) is not bool:
            raise ValueError("A manuscript blinding rule needs an explicit guide-based decision")
        import re
        for clause in re.split(r"[.!?;。！？；\n]", quote.casefold()):
            if re.search(r"\b(?:optional|choose|either|may opt|can select)\b", clause):
                continue
            if not choice and re.search(r"\b(?:must remove|do not include|must not include|omit)\b.{0,36}\bnames?\b.{0,60}\bmanuscript\b", clause):
                raise ValueError("Blinding decision conflicts with the cited manuscript anonymity requirement")
            for match in re.finditer(r"\b(single|double)[\s‐‑–-]+(?:blind(?:ed)?|anonym\w*)\b|单盲|双盲",clause):
                if re.search(r"\b(?:not|no longer|never)\b.{0,24}$|(?:不采用|非)$",clause[:match.start()]):
                    continue
                if re.match(r".{0,20}\b(?:is not|is no longer)\b",clause[match.end():]):
                    continue
                double = match.group(1)=="double" or match.group()=="双盲"
                if double != choice:
                    raise ValueError("Blinding decision conflicts with the cited journal policy")
        decisions.add(choice)
    if len(decisions) != 1:
        raise ValueError("Missing or conflicting blinding instructions for this manuscript. Resolve the actual journal policy before building.")
    choice = decisions.pop()
    if any(value is not None and value != choice for value in (raw, mirror)):
        raise ValueError("Blinding settings conflict with current journal instructions. Remove stale author-visibility settings.")
    return choice


def limits(project):
    requirements = load(project,"08_submission/submission_requirements.json")
    article = requirements.get("article_type")
    if not isinstance(article,str) or not article.strip():
        raise ValueError("Set the chosen journal's actual article_type")
    word = requirements.get("word_count",{})
    if not word.get("source"):
        raise ValueError("word_count needs the official rule source; a silent guide uses explicit null caps")
    legacy = {"main":word.get("limit"),"abstract":word.get("abstract_limit"),"references":word.get("reference_limit")}
    parsed = {}
    for field, value in legacy.items():
        row = requirements.get("limits",{}).get(field)
        if row is None:
            row = {"status":"required" if value is not None else "unspecified", "value":value,
                   "source":word["source"],"article_type":article}
        if not isinstance(row,dict) or row.get("status") not in {"required","allowed","recommended","unspecified"}:
            raise ValueError(f"{field}: invalid structured requirement status")
        if row.get("article_type",article) != article or not row.get("source"):
            raise ValueError(f"{field}: wrong article type or missing official source")
        value = row.get("value")
        if row["status"] == "unspecified":
            if value is not None:
                raise ValueError(f"{field}: unspecified limit must be null")
        elif isinstance(value,bool) or not isinstance(value,int) or value <= 0:
            raise ValueError(f"{field}: limit must be a positive integer, not an inferred prose number")
        basis = row.get("basis", "estimated" if row.get("estimated") is True else "explicit")
        if basis not in {"explicit", "page_derived", "estimated"}:
            raise ValueError(f"{field}: unknown rule basis")
        if basis != "explicit" and len(str(row.get("derivation", "")).strip()) < 20:
            raise ValueError(f"{field}: estimated/page-derived guidance needs its real derivation; do not relabel an explicit cap")
        if basis == "explicit" and row.get("estimated") is True:
            raise ValueError(f"{field}: an explicit cap cannot also be estimated")
        parsed[field] = {**row, "basis": basis}
    return requirements,parsed


def compare(counts, rules):
    return [f"{field}: {counts[field]} exceeds explicit {row['value']} limit"
            for field,row in rules.items() if row["status"] == "required" and row["value"] is not None
            and row.get("basis", "explicit") == "explicit" and row.get("estimated") is not True
            and counts.get(field) is not None and counts[field] > row["value"]]


def advisories(counts, rules):
    return [f"{field}: {counts[field]} exceeds advisory {row['value']} ({row.get('basis', 'explicit')}); judge against the actual journal rule"
            for field, row in rules.items() if (row["status"] in {"recommended", "allowed"} or row.get("basis", "explicit") != "explicit")
            and row.get("value") is not None and counts.get(field) is not None and counts[field] > row["value"]]


def display_limits(project):
    requirements = load(project, "08_submission/submission_requirements.json")
    article = requirements.get("article_type")
    parsed = {}
    for field, row in requirements.get("display_limits", {}).items():
        if field not in {"main_figures", "main_tables", "main_display_items", "supp_figures", "supp_tables"}:
            raise ValueError(f"Unknown journal display-limit field: {field}")
        if (not isinstance(row, dict) or row.get("status") not in {"required", "allowed", "recommended", "unspecified"}
                or not row.get("source") or not article or row.get("article_type", article) != article):
            raise ValueError(f"{field}: source/status/selected article type required")
        value = row.get("value")
        if row["status"] == "unspecified":
            if value is not None: raise ValueError(f"{field}: unspecified cap must be null")
        elif type(value) is not int or value < 0:
            raise ValueError(f"{field}: explicit nonnegative integer cap required")
        parsed[field] = row
    return parsed
