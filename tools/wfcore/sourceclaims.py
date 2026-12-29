"""Cited prior-study numbers require a real, registered, identity-checked full text."""
import json
import re
from .packagefreeze import _safe_path
from .readiness import load


def _external_attribution(sentence):
    """Explicit prior-study language needs source proof even with a later citation.

    This is a conservative pending-source signal, not semantic approval. A nearby
    literature citation alone does not turn our own clearly separate finding into
    an external one; explicit attribution inside the numeric sentence does.
    """
    return bool(re.search(
        r"\b(?:previous|prior|earlier|another|other|published|external|independent)\s+"
        r"(?:[A-Za-z-]+\s+){0,2}(?:stud(?:y|ies)|cohorts?|trials?|reports?|analys(?:is|es)|estimates?)\b",
        sentence, re.I) or re.search(r"\b[A-Z][A-Za-z'’\-]+\s+et\s+al\.", sentence))


def mask(project, rel, text):
    from .benchmark import text_of
    from .checks.refs import citekeys
    from .checks.numbers import _scrub, NUM_RE
    from .refproof import registered_fulltext_errors, validate_local_proof
    folder="08_submission/integration" if rel.startswith("08_submission/") else "07_manuscript"
    file=project/folder/"claim_bindings.json"
    rows=json.loads(file.read_text(encoding="utf-8")).get("source_claims",[]) if file.is_file() else []
    selected=[r for r in rows if r.get("path")==rel]; problems=[]; result=text
    if selected:
        library={r["citekey"]:r for r in load(project,"06_refs/library.json")["entries"]}
        retrievals=load(project,"06_refs/fulltext/retrieval_manifest.json")["retrievals"]
        records={r["citekey"]:r for r in retrievals}
        ok, defects, _=validate_local_proof(project,required_keys={r.get("citekey") for r in selected})
        if not ok: return text,["Cited numeric source identity: "+"; ".join(defects[:3])]
        # S15 and numeric citations must agree on access, identity and readable
        # article content. Reuse one verified text per source within this check.
        articles = {}
        norm=lambda s:re.sub(r"\s+"," ",s).strip()
        for row in selected:
            key=row.get("citekey"); passage=row.get("text",""); excerpt=row.get("excerpt","")
            record=records.get(key,{})
            try:
                component_id = row.get("component_id")
                cache_key = (key, component_id)
                if component_id:
                    from .sourcecomponent import component
                    record = component(project,library[key],record,component_id)
                    if row.get("locator") != record["locator"]:
                        raise ValueError("Cite the actual chapter page and locator")
                    articles[cache_key] = norm(record["excerpt"])
                fullrel,path=_safe_path(project,row.get("fulltext",""))
                if (not passage or passage not in text or key not in citekeys(passage)
                        or not row.get("locator") or len(str(row.get("support","")))<20
                        or not fullrel.startswith("06_refs/fulltext/") or record.get("fulltext")!=fullrel
                        or str(row.get("sha256","")).casefold()!=str(record.get("sha256","")).casefold()):
                    raise ValueError("exact cited passage/full-text location/access/hash/support required")
                if cache_key not in articles:
                    issues = registered_fulltext_errors(project, library[key], retrievals=retrievals)
                    if issues: raise ValueError("; ".join(issues))
                    articles[cache_key] = norm(text_of(path))
                if len(excerpt)<12 or norm(excerpt) not in articles[cache_key]: raise ValueError("excerpt absent from actual original source")
                source_numbers={m[1].replace("−","-") for m in NUM_RE.finditer(_scrub(excerpt))}
                claim_numbers={m[1].replace("−","-") for m in NUM_RE.finditer(_scrub(passage))}
                if not claim_numbers or not claim_numbers.issubset(source_numbers): raise ValueError("cited numbers absent from located original excerpt; no free numeric whitelist")
                # Keep source line numbers stable after removing a verified comparison.
                result=result.replace(passage,re.sub(r"[^\n]"," ",passage))
            except (OSError,ValueError,KeyError) as exc: problems.append(f"{key}: {exc}")
    # Numeric comparisons attributed to others cannot pass because their numbers happen
    # to occur in our own analysis. Author/year-only prose is not a numeric comparison.
    if rel.endswith(("discussion.md","introduction.md","full_manuscript.md")):
        from .manuscript_scope import chapter_names, chapters, prose_sentences
        scan = result
        if rel.endswith("full_manuscript.md"):
            accepted = chapter_names({"Introduction", "Background", "Discussion"}, project, rel)
            sections = chapters(result)
            # Malformed unsectioned prose is still checked rather than silently discarded.
            if sections:
                scan = "\n\n".join(result[content:end] for title, _, content, end in sections
                                   if title in accepted)
        for sentence in prose_sentences(scan):
            if (citekeys(sentence) or _external_attribution(sentence)) and NUM_RE.search(_scrub(sentence)):
                problems.append("Numeric cited comparison needs its exact source_claims binding: "+sentence[:100])
    return result,problems
