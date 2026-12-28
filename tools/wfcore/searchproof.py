"""Verify actual discovery responses. These never stand in for formal live verification."""
import hashlib
import json
import re

from . import refproof
from .packagefreeze import _safe_path
from .readiness import load

MANIFEST = "06_refs/cache/scan_manifest.json"


def _payload(project, rel, expected):
    _, path = _safe_path(project, rel)
    blob = path.read_bytes()
    if expected is not None and hashlib.sha256(blob).hexdigest() != str(expected).lower():
        raise ValueError(f"{rel}: changed discovery response")
    return blob


def searches(project, manifest=MANIFEST):
    from pubmed.eutils import _digest
    rows = load(project, manifest).get("queries")
    if not isinstance(rows, list) or not rows:
        raise ValueError("No actual PubMed searches recorded")
    # A real repeat of the same search replaces a failed attempt, not other strategies.
    latest = {}
    for row in rows:
        if not isinstance(row, dict) or not str(row.get("query") or "").strip() or row.get("db") != "pubmed":
            raise ValueError("Missing actual PubMed strategy")
        latest[row["query"], row.get("retmax"), row.get("years"), row.get("sort", "relevance")] = row
    for (query, retmax, years, sort), row in latest.items():
        if type(retmax) is not int or retmax < 1:
            raise ValueError("PubMed strategy needs a positive retrieval size")
        # Older clients did not persist sort or digest. Reconstruct their deterministic
        # request filename and reparse the actual response, never accept the manifest alone.
        sorts = [sort] if "sort" in row else ("relevance", "pub_date", "Author", "JournalName")
        names = {f"06_refs/cache/esearch_pubmed_{_digest(query, str(retmax), str(years), s)}.json" for s in sorts}
        rel = row.get("cache_file")
        if rel not in names or ("sort" in row and not row.get("cache_sha256")):
            raise ValueError("Missing or mismatched cached PubMed search response")
        data = json.loads(_payload(project, rel, row.get("cache_sha256")))
        result = data.get("esearchresult") if isinstance(data, dict) else None
        if not isinstance(result, dict) or data.get("error") or result.get("ERROR") or result.get("errorlist"):
            raise ValueError(f"{rel}: invalid, failed or incomplete ESearch response")
        ids = result.get("idlist")
        if (not isinstance(ids, list) or any(not re.fullmatch(r"[1-9]\d*", str(i)) for i in ids)
                or len(set(ids)) != len(ids) or row.get("ids") != ids or len(ids) > retmax
                or int(result["count"]) != row.get("count") or int(result["count"]) < len(ids)
                or (int(result["count"]) > 0 and not ids)
                or row.get("translation", "") != result.get("querytranslation", "")):
            raise ValueError(f"{rel}: search count, identifiers or translated query differ from the actual response")
        yield row


def discovery_records(project, pmids, *, rows=None, require_hash=False):
    """Read original search and fetch records for selected PMIDs, without promoting them to citations."""
    from pubmed.eutils import _digest
    wanted = set(pmids)
    checked, records, hits = set(), {}, set()
    for row in searches(project) if rows is None else rows:
        if require_hash and not row.get("cache_sha256"):
            continue
        fetches = row.get("fetch_files", {})
        if not isinstance(fetches, dict):
            raise ValueError("Invalid PubMed discovery batch hashes")
        ids = row["ids"]
        hits.update(ids)
        for start in range(0, len(ids), 200):
            batch = ids[start:start + 200]
            unresolved = wanted.intersection(batch) - records.keys()
            if not unresolved:
                continue
            rel = f"06_refs/cache/efetch_pubmed_{_digest(','.join(batch))}.xml"
            if rel in checked:
                continue
            if (require_hash or "fetch_files" in row) and not fetches.get(rel):
                continue
            if not (project / rel).is_file():
                continue
            blob = _payload(project, rel, fetches.get(rel))
            checked.add(rel)
            parsed = refproof.parse_pubmed_payload(blob)
            records.update({pmid: parsed[pmid] for pmid in unresolved if pmid in parsed})
    return hits, records


def citation_errors(project, keys):
    wanted = {}
    for key in keys:
        match = re.fullmatch(r"pmid([1-9]\d*)", key, re.I)
        if not match:
            return [f"Use retrieved [@pmidNNN] discovery keys at feasibility, not {key}"]
        wanted[match[1]] = key
    hits, records = discovery_records(project, wanted)
    errors = []
    for pmid, key in wanted.items():
        record = records.get(pmid, {})
        if pmid not in hits:
            errors.append(f"{key}: not in any actual PubMed search response")
        elif not record.get("title"):
            errors.append(f"{key}: corresponding fetched PubMed XML record missing")
        elif not record["abstract"].strip():
            # For records lacking an abstract, require an actual readable, registered article.
            entries = load(project, "06_refs/library.json").get("entries", []) if (project / "06_refs/library.json").is_file() else []
            entry = next((e for e in entries if str(e.get("pmid")) == pmid), {})
            source = {**record, "citekey": entry.get("citekey", key)}
            errors.extend(f"{key}: {error}" for error in refproof.registered_fulltext_errors(project, source))
    return errors
