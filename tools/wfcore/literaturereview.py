"""Look from selected studies back to the argument and distinguish a search signal from a binding minimum."""
from __future__ import annotations

import re
from . import refproof, searchproof
from .checks.refs import citekeys, BRACKET_CITE_RE, KEY_RE
from .packagefreeze import _safe_path
from .readiness import load

USAGE = "06_refs/usage.json"
LOCK = ".wf/benchmark_science_lock.json"
DEFAULT_POOL = 45


def _text(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def _map(obj, key):
    value = obj.get(key, {})
    if not isinstance(value, dict):
        raise ValueError(f"{USAGE}: {key} must be an object")
    return value


def _limit(values, key):
    if key not in values:
        return 0
    n = values[key]
    if type(n) is not int or n < 1:
        raise ValueError(f"{key} must be a positive integer when declared")
    return n


def limits(project, refs):
    """Never reinterpret a previously locked minimum as an optional search signal."""
    from .state import State
    from .maturity import enabled
    state = State(project).load()
    config = state.config().get("targets", {})
    lock = load(project, LOCK) if (project / LOCK).is_file() else {}
    stated = max(_limit(config, "reflib_min"), _limit(refs, "library_floor"))
    locked = _limit(lock, "library_floor")
    origin = lock.get("floor_origin", {})
    if origin.get("kind") == "author_request":
        from .packagefreeze import _sha256
        if _sha256(_safe_path(project,origin["path"])[1]) != origin["sha256"]:
            raise ValueError("The recorded author minimum source changed. Reconcile the exact original requirement")
    if not locked and (lock.get("pool_policy") or (state.is_done("S07_artifacts") and enabled(project))):
        raise ValueError("Missing S07 literature policy. Restore the actual sealed benchmark before proceeding")
    if lock.get("pool_policy") == "search_signal":
        if locked != DEFAULT_POOL:
            raise ValueError("A search signal cannot replace or lower the locked library minimum")
        locked = 0
    return stated, locked


def seal_limits(project, refs):
    current, previous = limits(project, refs)
    if current < previous:
        raise ValueError("Do not lower the sealed literature minimum on replan")
    from .packagefreeze import _sha256
    lock = load(project, LOCK) if (project/LOCK).is_file() else {}
    source = refs.get("floor_source")
    reason = {"kind":"project_plan" if current else "default_signal"}
    if current and previous == current:
        reason = lock.get("floor_origin", {"kind":"migrated_lock"})
    if source is not None:
        if not current or not isinstance(source,dict):
            raise ValueError("Declare an author minimum only with the actual request")
        rel, path = _safe_path(project,source.get("path",""))
        quote = _text(source.get("quote"))
        if (not rel.startswith("00_input/") or path.suffix.lower() not in {".md",".txt"}
                or not re.search(rf"(?<!\d){current}(?!\d)",quote) or not _text(quote.replace(str(current),""))
                or quote not in _text(path.read_text(encoding="utf-8"))):
            raise ValueError("Locate the actual author request and the declared minimum in 00_input")
        reason = {"kind":"author_request","path":rel,"quote":quote,"sha256":_sha256(path)}
    return {"library_floor": current or DEFAULT_POOL, "floor_origin":reason,
            "pool_policy": "explicit" if current else "search_signal"}


def _scarcity(project, usage, accepted):
    """Check a documented search expansion, not an unverified claim of rarity."""
    evidence = _map(usage, "scarcity")
    request = evidence.get("searches", [])
    if (not isinstance(request, list) or not all(isinstance(r, str) for r in request)
            or not request or not _text(evidence.get("expansion")) or not _text(evidence.get("limitations"))):
        return ["Below the default pool: broaden the search or document distinct searches, expansion and limitations in usage.json scarcity. Never pad."]
    actual = {row["cache_file"]: row for row in searchproof.searches(project)}
    if set(request) - actual.keys():
        return ["Scarcity claims must cite the actual recorded PubMed search responses"]
    rows = [actual[rel] for rel in set(request)]
    strategies = {_text(row.get("translation")).casefold() for row in rows}
    if len(strategies - {""}) < 2 or len({_text(r["query"]).casefold() for r in rows}) < 2:
        return ["Expand the search beyond the original strategy; a repeated query is not evidence of scarcity"]
    if any(not row.get("cache_sha256") for row in rows):
        return ["Use hash-bound PubMed searches for the scarcity assessment"]
    if any(row["count"] != len(row["ids"]) for row in rows):
        return ["Truncated searches cannot establish scarcity. Check the complete relevant strategies and selection."]
    hits = {str(p) for row in rows for p in row["ids"]}
    if not hits.intersection(accepted):
        return ["The scarcity search must include an actual relevant study in the verified pool"]
    excluded = _map(evidence, "excluded")
    if set(excluded) != hits - accepted or not all(_text(v) for v in excluded.values()):
        return ["Account for each screened PMID outside the library in scarcity.excluded and reconcile the current pool"]
    _, records = searchproof.discovery_records(project, excluded, rows=rows, require_hash=True)
    if any(not records.get(p, {}).get("title") for p in excluded):
        return ["Missing original fetched records for screened-out search results"]
    return []


def pool_problems(project, refs, entries, usage):
    stated, locked = limits(project, refs)
    minimum = max(stated, locked)
    pmids = {str(e.get("pmid", "")) for e in entries.values()}
    dois = [_text(e.get("doi")).casefold() for e in entries.values() if _text(e.get("doi"))]
    if (len(pmids) != len(entries) or any(not re.fullmatch(r"[1-9]\d*", p) for p in pmids)
            or len(dois) != len(set(dois))):
        return ["Count distinct verified PubMed articles only. Resolve duplicate PMIDs or DOI aliases."]
    if len(pmids) < minimum:
        return [f"Verified pool {len(pmids)} is below the explicit or locked minimum{minimum}. Report infeasibility to the author; do not lower it."]
    if len(pmids) < DEFAULT_POOL:
        return _scarcity(project, usage, pmids)
    return []


def evidence_counts(project, doc, metrics):
    """Read-only S17 summary. Never sum overlapping searches or promote a library to evidence."""
    counts = {"distinct_search_pmids_returned": None, "truncated_searches": None,
              "library_keys": metrics.get("library"), "local_proof_keys": None,
              "deep_read_keys_with_notes": None, "keys_in_located_argument_passages": None,
              "main_document_cited": metrics.get("main_total")}
    lock = load(project, LOCK) if (project/LOCK).is_file() else {}
    counts["pool_basis"] = lock.get("floor_origin", {}).get("kind") or (
        "default_signal" if lock.get("pool_policy") == "search_signal" else
        "migrated_lock" if lock.get("library_floor") else None)
    if (project/searchproof.MANIFEST).is_file():
        searches = list(searchproof.searches(project))
        counts["distinct_search_pmids_returned"] = len({str(i) for r in searches for i in r["ids"]})
        counts["truncated_searches"] = sum(len(r["ids"]) < r["count"] for r in searches)
    valid, _, verified = refproof.validate_local_proof(project)
    if valid:
        counts["local_proof_keys"] = verified
        from .checks import Ctx
        from .checks.refs import deepread_complete
        from .registry import load as pipeline
        from .state import State
        state = State(project).load()
        pipe = pipeline(state.config())
        if deepread_complete(Ctx(pipe,state,project,pipe.stage("S15_deepread"),{})).ok:
            selected = load(project,"06_refs/deepread/deepread_index.json")["selected"]
            counts["deep_read_keys_with_notes"] = len({row["citekey"] for row in selected})
        from .benchmark import split_md
        full = project/"07_manuscript/full_manuscript.md"
        body = split_md(project, full.read_text(encoding="utf-8"), False)
        supp = project/"07_manuscript/supplementary_methods.md"
        if supp.is_file():
            body["supplementary"] = supp.read_text(encoding="utf-8")
        roles = doc.get("adaptation",{}).get("references",{}).get("roles",[])
        counts["keys_in_located_argument_passages"] = len({
            key for role in roles if role.get("passage") and role["passage"] in body.get(role["section"],"")
            for key in role.get("citekeys",[]) if key in citekeys(role["passage"])})
    return counts


def _source_excerpt(project, entry, excerpt):
    """Accept an exact informative abstract phrase or verify the registered article."""
    from .benchmark import text_of, substantive
    quote = _text(excerpt)
    if not substantive(quote):
        return False
    if quote in _text(entry.get("abstract")):
        return True
    path = "06_refs/fulltext/retrieval_manifest.json"
    if not (project / path).is_file():
        return False
    rows = load(project, path)["retrievals"]
    for row in rows:
        if row.get("citekey") != entry["citekey"]:
            continue
        for item in row.get("components", []):
            if quote in _text(item.get("excerpt")):
                from .sourcecomponent import component
                component(project, entry, row, item["id"])
                return True
    if refproof.registered_fulltext_errors(project, entry, retrievals=rows):
        return False
    row = next(r for r in rows if r.get("citekey") == entry["citekey"])
    return quote in _text(text_of(_safe_path(project, row["fulltext"])[1]))


def _visible(text):
    text = re.sub(r"<!--.*?(?:-->|\Z)", " ", text, flags=re.S)
    return re.sub(r"(?ms)^ {0,3}(\x60{3,}|~{3,}).*?^\1\s*$", " ", text)


def _located(passage, sections):
    from .benchmark import substantive
    if not isinstance(passage, str):
        return False
    prose = KEY_RE.sub(" ", BRACKET_CITE_RE.sub(" ", passage))
    return substantive(prose) and any(passage in text and set(citekeys(passage)) <= set(citekeys(text))
                                      for text in sections)


def _candidate_sources(project, doc, entries, usage):
    """Use discovery, comparators and reading selections independently of planned roles."""
    from .state import State
    state = State(project).load()
    by_pmid = {str(e["pmid"]): key for key, e in entries.items()}
    priority = usage.get("priority_sources", [])
    if not isinstance(priority, list) or not all(isinstance(k, str) for k in priority):
        raise ValueError("usage.priority_sources must list actual candidate keys")
    candidates = {r["citekey"] for r in doc["comparators"]}
    closest = doc.get("closest_citekey")
    if closest:
        candidates.add(closest)
    feasibility = _safe_path(project, "01_protocol/feasibility.md")[1]
    discovery = (citekeys(feasibility.read_text(encoding="utf-8"))
                 if feasibility.is_file() or state.is_done("S02_feasibility") else [])
    deepread = "06_refs/deepread/deepread_index.json"
    if (project / deepread).is_file() or state.is_done("S15_deepread"):
        candidates.update(item["citekey"] for item in load(project, deepread)["selected"])
    candidates.update(_map(usage, "source_review"))
    for key in [*discovery, *priority]:
        match = re.fullmatch(r"pmid([1-9]\d*)", key, re.I)
        candidates.add(by_pmid.get(match[1], "pmid"+match[1]) if match else key)
    missing = candidates - entries.keys()
    outsiders = {k[4:]: k for k in missing if re.fullmatch(r"pmid[1-9]\d*", k)}
    sources = dict(entries)
    if outsiders:
        _, retrieved = searchproof.discovery_records(project, outsiders, require_hash=True)
        sources.update({outsiders[p]: dict(record, citekey=outsiders[p]) for p, record in retrieved.items()
                        if record.get("title")})
    return candidates, sources


def reverse_problems(project, doc, entries, body, usage):
    """Resolve source identities at S13. Require current prose only at assembly."""
    from .benchmark import substantive
    candidates, sources = _candidate_sources(project, doc, entries, usage)
    problems = [f"{key}: locate the actual prior study in discovery or the verified library"
                for key in sorted(candidates - sources.keys())]
    if body is None:
        return problems
    closest = doc.get("closest_citekey")
    decisions = _map(usage, "source_review")
    reasons = _map(usage, "uncited_reasons")
    narrative = [_visible(body.get(k, "")) for k in ("introduction", "discussion")]
    argument = [*narrative, _visible(body.get("methods", ""))]
    roles = doc["adaptation"]["references"]["roles"]
    exclusions = {}
    for key in sorted(candidates & sources.keys()):
        sections = narrative if key == closest else argument
        # A planned claim counts only where the cited text is actually present.
        if key in entries and any(key in r.get("citekeys", []) and _located(r.get("passage"), sections)
                                  and key in citekeys(r["passage"]) for r in roles):
            continue
        check = _map(decisions, key)
        passage = check.get("passage")
        if not _located(passage, sections):
            problems.append(f"{key}: revisit this prior study. Map its argument to current prose or locate the affected claim in usage.json source_review")
            continue
        cited = set(citekeys(passage))
        if key in cited and key in entries:
            continue
        difference = _text(check.get("difference")) or _text(reasons.get(key))
        impact = _text(check.get("implication"))
        if (not substantive(difference) or not substantive(impact) or difference.casefold() == impact.casefold()
                or check.get("axis") not in {"population","decision","comparator","outcome","time","method","design","setting"}):
            problems.append(f"{key}: compare the relevant populations, decision, comparator or outcome and explain the impact on the claim")
            continue
        signature = (difference.casefold(), impact.casefold())
        if signature in exclusions:
            problems.append(f"{key}: copied exclusion rationale from {exclusions[signature]}; review each material contrast")
        exclusions[signature] = key
        if not _source_excerpt(project, sources[key], check.get("excerpt")):
            problems.append(f"{key}: non-use must be grounded in its actual abstract or registered full text")
        if check.get("decision") == "different_scope" and not check.get("covered_by"):
            continue
        replacement = check.get("covered_by")
        if (check.get("decision") != "covered" or not isinstance(replacement, str) or replacement == key
                or replacement not in entries or replacement not in cited
                or not _source_excerpt(project, entries[replacement], check.get("replacement_excerpt"))):
            problems.append(f"{key}: verify the substitute study in the affected passage with its own evidence, or document a genuine scope difference")
    return problems
