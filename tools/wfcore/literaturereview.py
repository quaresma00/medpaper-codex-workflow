"""Look from selected studies back to the argument and distinguish a search signal from a binding minimum."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from . import refproof, searchproof
from .benchmarkmetrics import current_rules
from .checks.refs import citekeys, BRACKET_CITE_RE, KEY_RE
from .packagefreeze import _safe_path
from .readiness import load

USAGE = "06_refs/usage.json"
LOCK = ".wf/benchmark_science_lock.json"
DEFAULT_POOL = 45
RETRIEVALS = "06_refs/fulltext/retrieval_manifest.json"
INDEX = "06_refs/deepread/deepread_index.json"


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
    if current_rules(project):
        # The complete inventory below independently checks the fetched records,
        # grouped screening and every topic-matched or manually flagged candidate.
        if not set(excluded) <= hits - accepted:
            return ["Reconcile scarcity.excluded with the complete searches and current library"]
        return []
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


def evidence_counts(project, doc, metrics, *, reassess=False):
    """Read-only S17 summary. Never sum overlapping searches or promote a library to evidence."""
    counts = {"distinct_search_pmids_returned": None, "truncated_searches": None,
              "library_keys": metrics.get("library"), "local_proof_keys": None,
              "deep_read_keys_with_notes": None, "keys_in_located_argument_passages": None,
              "main_document_cited": metrics.get("main_total")}
    lock = load(project, LOCK) if (project/LOCK).is_file() else {}
    counts["pool_basis"] = lock.get("floor_origin", {}).get("kind") or (
        "default_signal" if lock.get("pool_policy") == "search_signal" else
        "migrated_lock" if lock.get("library_floor") else None)
    tracing = reassess or current_rules(project)
    if not tracing and (project/searchproof.MANIFEST).is_file():
        searches = list(searchproof.searches(project))
        counts["distinct_search_pmids_returned"] = len({str(i) for r in searches for i in r["ids"]})
        counts["truncated_searches"] = sum(len(r["ids"]) < r["count"] for r in searches)
    valid, _, verified = refproof.validate_local_proof(project)
    if tracing:
        counts.update(discovery_summary(project))
        scope = metrics.get("reference_counts", {})
        union = scope.get("main_and_supplementary_methods_and_tables_union")
        main = scope.get("main_document_union")
        counts.update(body_cited=scope.get("body_union"),
                      supplementary_only=union-main if None not in (union, main) else None,
                      registered_fulltexts=None)
    if valid:
        counts["local_proof_keys"] = verified
        if tracing:
            rows = load(project, RETRIEVALS)["retrievals"] if (project/RETRIEVALS).is_file() else []
            available = {r.get("citekey") for r in rows if r.get("fulltext")}
            counts["registered_fulltexts"] = sum(
                e["citekey"] in available and not refproof.registered_fulltext_errors(project, e, retrievals=rows)
                for e in load(project, "06_refs/library.json")["entries"])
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
    article = _safe_path(project, row["fulltext"])[1]
    if current_rules(project):
        # A title in the bibliography is not the finding of this study.
        if article.suffix.lower() == ".xml":
            from .benchmarkmetrics import _article
            root = _article(article)
            for owner in root.iter():
                for child in list(owner):
                    if child.tag in {"ref-list", "sub-article", "response", "article"}:
                        owner.remove(child)
            return any(quote in _text(" ".join(node.itertext())) for node in
                       root.findall("front/article-meta/abstract")+root.findall("body")+root.findall("floats-group"))
        prose = re.split(r"(?im)^\s*(?:references|bibliography)\s*$", text_of(article), maxsplit=1)[0]
        return quote in _text(prose)
    return quote in _text(text_of(article))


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


def _discovery(project):
    """Rebuild the union of returned results, retaining origins and version links."""
    from pubmed.eutils import _digest
    rows = list(searchproof.searches(project)) if (project/searchproof.MANIFEST).is_file() else []
    origins, links = defaultdict(list), defaultdict(list)
    records, seen = {}, {}
    for row in rows:
        if not row.get("cache_sha256") or not isinstance(row.get("fetch_files", {}), dict):
            raise ValueError("Refresh unbound discovery searches with tools/pubmed/client.py search")
        ids = [str(i) for i in row["ids"]]
        for pmid in ids:
            origins[pmid].append(row["cache_file"])
        for start in range(0, len(ids), 200):
            batch = ids[start:start+200]
            rel = f"06_refs/cache/efetch_pubmed_{_digest(','.join(batch))}.xml"
            digest = row.get("fetch_files", {}).get(rel)
            if not digest or not (project/rel).is_file():
                continue
            if rel in seen:
                if seen[rel] != digest:
                    raise ValueError(f"{rel}: conflicting discovery digests")
                continue
            seen[rel] = digest
            try:
                root = ET.fromstring(searchproof._payload(project, rel, digest))
            except ET.ParseError as exc:
                raise ValueError(f"{rel}: invalid discovery XML") from exc
            parsed = set()
            for article in root:
                if article.tag not in {"PubmedArticle", "PubmedBookArticle"}:
                    continue
                entry = refproof._source_record(article)
                if article.tag == "PubmedBookArticle":
                    # A discovery-only book result is never promoted to a verified citation.
                    entry["pmid"] = article.findtext("BookDocument/PMID", "").strip()
                pmid = entry["pmid"]
                if pmid not in batch or pmid in parsed:
                    raise ValueError(f"{rel}: unexpected or duplicate discovery PMID {pmid}")
                parsed.add(pmid)
                if entry["title"]:
                    records[pmid] = entry
                for link in article.findall("MedlineCitation/CommentsCorrectionsList/CommentsCorrections"):
                    pair = (link.get("RefType", ""), link.findtext("PMID", ""))
                    if pair[1] and pair not in links[pmid]:
                        links[pmid].append(pair)
    return rows, origins, records, links


def _aliases(records, entries, links):
    """Only identical articles collapse. Shared cohorts and corrections stay visible."""
    canonical, by_doi = {}, {}

    def resolve(p):
        while canonical[p] != p:
            p = canonical[p]
        return p

    for row in [*records.values(), *entries.values()]:
        pmid = str(row["pmid"])
        canonical.setdefault(pmid, pmid)
        doi = _text(row.get("doi")).casefold()
        if doi:
            canonical[resolve(pmid)] = resolve(by_doi.setdefault(doi, pmid))
    for source, pairs in links.items():
        for relation, target in pairs:
            if relation in {"RepublishedIn", "RepublishedFrom", "ReprintIn", "ReprintOf"} and target in canonical and source in canonical:
                canonical[resolve(source)] = resolve(target)
    library = {resolve(str(e["pmid"])): k for k, e in entries.items()}
    return {p: library.get(resolve(p), "pmid"+resolve(p)) for p in canonical}


def _matches(concepts, text):
    """A topic match prompts reading. It never decides eligibility or direction."""
    norm = _text(text).casefold()
    return bool(concepts) and all(any(re.search(r"(?<!\w)" + re.escape(_text(term).casefold()) + r"(?!\w)", norm)
                                      for term in group) for group in concepts)


def _screen(project, usage, entries):
    rows, origins, records, links = _discovery(project)
    aliases = _aliases(records, entries, links)
    spec = _map(usage, "screening")
    terms = spec.get("concepts", [])
    if not isinstance(terms, list) or any(not isinstance(g, list) or not g or
            any(not _text(t) for t in g) for g in terms):
        raise ValueError("screening.concepts needs lists of actual topic terms and synonyms")
    priority = usage.get("priority_sources", [])
    if not isinstance(priority, list) or any(not isinstance(k, str) for k in priority):
        raise ValueError("priority_sources must list actual candidate keys")
    keys = {aliases.get(k[4:], k) if k.lower().startswith("pmid") else k for k in priority}
    hits = {p for p, e in records.items() if _matches(terms, e["title"]+" "+e["abstract"])}
    keys.update(aliases[p] for p in hits)
    # The library may also contain individually added PMIDs outside the ESearch union.
    keys.update(key for key, e in entries.items() if _matches(
        terms, _text(e.get("title"))+" "+_text(e.get("abstract"))))
    return rows, origins, records, links, aliases, hits, keys


def discovery_summary(project, *, detailed=False):
    """A read-only S02/S12 inventory. No claims of coverage from these numbers."""
    usage = load(project, USAGE) if (project/USAGE).is_file() else {}
    lib = "06_refs/library.json"
    entries = {e["citekey"]:e for e in load(project, lib)["entries"]} if (project/lib).is_file() else {}
    rows, origins, records, links, aliases, hits, keys = _screen(project, usage, entries)
    reviews = _map(usage, "source_review")
    unresolved = {k for k in keys if _map(reviews, k).get("decision") not in
                  {"cite", "different_scope", "covered", "unavailable"}}
    result = dict(searches=len(rows), truncated_searches=sum(r["count"]>len(r["ids"]) for r in rows),
                  distinct_search_pmids_returned=len(origins), distinct_articles=len({aliases[p] for p in records}),
                  missing_records=len(origins.keys()-records.keys()), priority_candidates=len(keys),
                  unresolved_candidates=len(unresolved), topic_screen_configured=bool(_map(usage,"screening").get("concepts")))
    if detailed:
        result["strategies"] = {r["cache_file"]: {"query":r["query"], "total":r["count"],
                                "returned":len(r["ids"])} for r in rows}
        result["records"] = {p: {"origins": refs, "key":aliases.get(p), "topic_match":p in hits,
                                "title":records.get(p, {}).get("title"), "links":links.get(p, []),
                                "flags":records.get(p, {}).get("flags", [])} for p, refs in origins.items()}
        result["pending_search_keys"] = sorted(unresolved)
    return result


def _references(path, component=None):
    """Accept only this article's references, or the pages of the registered chapter."""
    if path.suffix.lower() == ".xml":
        from .benchmarkmetrics import _article, _bibliography
        root = _article(path)
        # XML ids map citation markers during measurement. For back-tracing, two
        # different entries with the same id must both be screened by PMID/DOI.
        for ref in root.iter("ref"):
            ref.attrib.pop("id", None)
        refs, _ = _bibliography(root)
        for ref in refs:
            ids = {n.get("pub-id-type"): _text(n.text) for n in ref.iter() if n.get("pub-id-type")}
            yield " ".join(ref.itertext()), ids.get("pmid"), ids.get("doi")
        return
    if component:
        from pypdf import PdfReader
        pages = PdfReader(path).pages
        text = "\n".join(pages[i].extract_text() or "" for i in range(component["first"]-1, component["last"]))
    else:
        from .benchmark import text_of
        text = text_of(path)
    parts = re.split(r"(?i)\b(?:references|bibliography)\b", text)
    if len(parts) > 1:
        for item in re.split(r"\s+(?:\[\d+\]|\d+[.)])\s+", parts[-1]):
            if 15 < len(item) < 1300:
                yield item, None, None


def _unindexed(doi, searches):
    return any(r["count"] == 0 and r["query"].casefold().strip() in
               {doi, doi+"[aid]", doi+"[doi]"} for r in searches)


def _backtrace(project, doc, entries, usage, records, aliases, problems, searches):
    """Check named seeds against registered bibliographies, never article identity."""
    from .benchmark import substantive
    seeds = {row["citekey"] for row in doc.get("comparators", [])}
    selected = {}
    if (project/INDEX).is_file():
        selected = {r["citekey"]:r for r in load(project, INDEX)["selected"]}
        seeds.update(selected)
    screen = _map(usage, "screening")
    readings = _map(screen, "bibliographies")
    seeds.update(readings)
    retrievals = load(project, RETRIEVALS)["retrievals"] if (project/RETRIEVALS).is_file() else []
    doi_keys = {_text(e.get("doi")).casefold():aliases[str(e["pmid"])]
                for e in [*records.values(), *entries.values()] if _text(e.get("doi"))}
    terms, extra = screen.get("concepts", []), set()
    for key in sorted(seeds):
        reading = _map(readings, key)
        rows = [r for r in retrievals if r.get("citekey") == key]
        if key not in entries or len(rows) != 1:
            problems.append(f"{key}: trace the actual registered full-text bibliography")
            continue
        row = rows[0]
        part = selected.get(key, {}).get("component_id")
        if part:
            from .sourcecomponent import component
            row = component(project, entries[key], row, part)
            if row["kind"] == "appendix":
                problems.append(f"{key}: an appendix cannot replace the selected work")
                continue
        elif refproof.registered_fulltext_errors(project, entries[key], retrievals=retrievals):
            problems.append(f"{key}: trace the actual registered full-text bibliography")
            continue
        leads = reading.get("leads")
        if (reading.get("sha256") != row["sha256"] or not substantive(reading.get("finding"))
                or not _text(reading.get("locator")) or not isinstance(leads, list)
                or any(not _text(k) for k in leads)):
            problems.append(f"{key}: read its reference list and record current screening.bibliographies locator, finding, sha256 and leads")
        else:
            extra.update(aliases.get(k[4:], k) if k.lower().startswith("pmid") else k for k in leads)
        path = _safe_path(project, row["fulltext"])[1]
        # Supplement the reader's leads with explicit IDs in structured lists and
        # unambiguous numbered bibliography entries. Silence is not a negative search.
        for text, pmid, doi in _references(path, row if part else None):
            if not _matches(terms, text):
                continue
            match = re.search(r"\bPMID\s*:?\s*([1-9]\d*)\b", text, re.I)
            pmid = pmid or (match[1] if match else "")
            match = re.search(r"\b10\.\d{4,9}/[^\s<>]+", text, re.I)
            doi = (doi or (match[0] if match else "")).casefold().rstrip(".,;")
            if re.fullmatch(r"[1-9]\d*", pmid):
                extra.add(aliases.get(pmid, "pmid"+pmid))
            elif doi and doi in doi_keys:
                extra.add(doi_keys[doi])
            elif doi:
                # A real negative identifier search cannot be made positive by hand.
                # Retain the lead only for an explicitly limited/withdrawn claim.
                if _unindexed(doi, searches):
                    extra.add("doi:"+doi)
                else:
                    problems.append(f"{key}: trace topic-matched reference {doi} in PubMed; unresolved access cannot establish absence")
    return extra


def _trace(project, doc, entries, usage, candidates, sources, problems):
    from .benchmark import substantive
    rows, origins, records, links, aliases, hits, keys = _screen(project, usage, entries)
    spec = _map(usage, "screening")
    terms = spec.get("concepts", [])
    if not rows or not terms or not substantive(spec.get("other_topics")):
        problems.append("Screen all recorded queries: supply screening.concepts and grouped other_topics, including gaps and next search direction")
    elif not hits and not any(_matches(terms, _text(e.get("title"))+" "+_text(e.get("abstract"))) for e in entries.values()):
        problems.append("The screening concepts match no retrieved study; check actual terms, synonyms and missing clinical evidence")
    missing = origins.keys()-records.keys()
    if missing:
        problems.append(f"Recover fetched records before screening ({len(missing)} missing; first PMIDs {', '.join(sorted(missing)[:5])})")
    complete = {r["cache_file"]: r for r in rows if len(r["ids"])==r["count"]}
    for row in rows:
        if row["cache_file"] in complete:
            continue
        if any(r["query"] == row["query"] and r.get("years") == row.get("years")
               and set(row["ids"]) <= set(r["ids"]) for r in complete.values()):
            continue
        follow = _map(_map(spec, "truncated"), row["cache_file"])
        checks = follow.get("searches")
        if (not isinstance(checks, list) or not checks or any(not _text(c) for c in checks)
                or not set(checks) <= complete.keys()
                or not substantive(follow.get("direction"))):
            problems.append(f"{row['cache_file']}: truncated query; revisit the relevant uncertainty with complete searches and document direction")
    leads = _backtrace(project, doc, entries, usage, records, aliases, problems, rows)
    keys.update(leads)
    keys.update(_map(usage, "source_review"))
    candidates.update(keys)
    for key in list(candidates):
        if re.fullmatch(r"pmid[1-9]\d*", key) and key not in entries and key[4:] in aliases:
            candidates.remove(key)
            candidates.add(aliases[key[4:]])
    by_source = defaultdict(set)
    for pmid, pairs in links.items():
        for relation, target in pairs:
            if relation in {"ErratumIn","ErratumFor","RetractionIn","RetractionOf","UpdateIn","UpdateOf",
                            "ExpressionOfConcernIn","ExpressionOfConcernFor","CorrectedandRepublishedIn",
                            "CorrectedandRepublishedFrom"}:
                by_source[aliases.get(pmid)].add(target)
    entries_by_work = defaultdict(list)
    for key, entry in entries.items():
        entries_by_work[aliases[str(entry["pmid"])]].append(key)
    for versions in entries_by_work.values():
        if len(versions) > 1:
            problems.append(f"{', '.join(versions)}: reconcile duplicate editions of the same article before counting the pool")
    for key in sorted(keys):
        if key in by_source:
            note = _text(_map(_map(usage, "source_review"),key).get("version_note"))
            if not substantive(note) or not by_source[key] <= set(re.findall(r"\d+", note)):
                problems.append(f"{key}: read linked updates or corrections {sorted(by_source[key])} and locate each PMID in version_note")
        if key.startswith("doi:") and key in leads and _unindexed(key[4:], rows):
            sources[key] = {"citekey":key}
    for pmid, record in records.items():
        key = aliases[pmid]
        if key == "pmid"+pmid:
            sources[key] = dict(record, citekey=key)
    return keys


def _material(project, entries, sources, keys, usage, body, section=None):
    from .benchmark import substantive
    problems = []
    reviews = _map(usage, "source_review")
    reasons = _map(usage, "uncited_reasons")
    for key in sorted(keys):
        row = _map(reviews, key)
        name, decision = row.get("section"), row.get("decision")
        if section and name != section:
            continue
        if (name not in {"introduction", "discussion", "methods"}
                or row.get("signal") not in {"direct", "contrary", "method", "repeated", "related"}
                or not substantive(row.get("claim")) or not substantive(row.get("implication"))
                or decision not in {"cite", "covered", "different_scope", "unavailable"}):
            problems.append(f"{key}: unresolved material candidate; record source_review signal, affected section/claim, decision and implication")
            continue
        if key not in sources:
            problems.append(f"{key}: retrieve the prior study and resolve its identity; do not infer absence from failed access")
            continue
        if key.startswith("doi:") and decision != "unavailable":
            problems.append(f"{key}: unindexed bibliography leads cannot support a factual claim")
        elif decision == "unavailable":
            if (row.get("action") not in {"withdraw", "qualify"} or not substantive(row.get("uncertainty"))
                    or not substantive(row.get("next_search")) or (key in entries and not substantive(reasons.get(key)))):
                problems.append(f"{key}: unresolved evidence; document remaining uncertainty, next_search and a narrowed/withdrawn claim. Never cite unread material")
        elif not _source_excerpt(project, sources[key], row.get("excerpt")):
            problems.append(f"{key}: locate the material evidence in the actual abstract or registered article; inaccessible is not out of scope")
        if decision == "cite" and (key not in entries or sources[key].get("flags")):
            problems.append(f"{key}: verify this source in the library before citing it")
        if row["signal"] == "contrary" and decision == "covered":
            problems.append(f"{key}: confront contrary evidence directly; a substitute is insufficient")
        if decision in {"covered", "different_scope"} and not substantive(row.get("difference") or reasons.get(key)):
            problems.append(f"{key}: supply a source-specific reason for non-use")
        if body is None:
            continue
        passage = row.get("passage")
        if not _located(passage, [_visible(body.get(name, ""))]):
            problems.append(f"{key}: locate the affected claim in current {name} prose")
        elif decision == "cite" and key not in citekeys(passage):
            problems.append(f"{key}: cite this evidence at the affected {name} passage")
        elif decision != "cite" and any(key in citekeys(_visible(t)) for t in body.values()):
            problems.append(f"{key}: non-use decision contradicts actual manuscript citations")
    return problems


def section_problems(project, doc, entries, section):
    """Read only evidence for this section. Rebuild the full discovery union at assembly."""
    if not current_rules(project):
        return []
    usage = load(project, USAGE)
    reviews = _map(usage, "source_review")
    keys = {k for k in reviews if _map(reviews, k).get("section")==section}
    sources = dict(entries)
    outsiders = {k[4:]:k for k in keys-entries.keys() if re.fullmatch(r"pmid[1-9]\d*", k)}
    if outsiders:
        _, articles = searchproof.discovery_records(project, outsiders, require_hash=True)
        sources.update({outsiders[p]:dict(r, citekey=outsiders[p]) for p, r in articles.items()})
    for key in keys:
        if key.startswith("doi:") and _unindexed(key[4:], searchproof.searches(project)):
            sources[key] = {"citekey":key}
    body = {section:(project/f"07_manuscript/{section}.md").read_text(encoding="utf-8")}
    return _material(project, entries, sources, keys, usage, body, section)


def _candidate_sources(project, doc, entries, usage, *, tracing=False):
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
    if outsiders and not tracing:
        _, retrieved = searchproof.discovery_records(project, outsiders, require_hash=True)
        sources.update({outsiders[p]: dict(record, citekey=outsiders[p]) for p, record in retrieved.items()
                        if record.get("title")})
    return candidates, sources


def reverse_problems(project, doc, entries, body, usage, *, reassess=False):
    """Resolve source identities at S13. Require current prose only at assembly."""
    from .benchmark import substantive
    tracing = reassess or current_rules(project)
    candidates, sources = _candidate_sources(project, doc, entries, usage, tracing=tracing)
    problems = []
    if tracing:
        keys = _trace(project, doc, entries, usage, candidates, sources, problems)
        problems.extend(_material(project, entries, sources, keys, usage, body))
    problems.extend(f"{key}: locate the actual prior study in discovery or the verified library"
                    for key in sorted(candidates - sources.keys()))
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
        if tracing and _map(decisions, key).get("decision") == "unavailable":
            continue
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
