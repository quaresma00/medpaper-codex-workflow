"""Located alternative PDF evidence. Never promotes a failed article retrieval to full access."""
import hashlib
import json
import re
from .packagefreeze import _safe_path, _sha256
from .readiness import load, atomic_json

MANIFEST = "06_refs/fulltext/retrieval_manifest.json"


def normalize(value):
    return " ".join(value.split())


def pages(project, entry, item):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    rel, path = _safe_path(project, item["fulltext"])
    if (not rel.startswith("06_refs/fulltext/") or path.suffix.lower() != ".pdf"
            or _sha256(path) != item["sha256"]):
        raise ValueError("Use the current original PDF in 06_refs/fulltext with its exact digest")
    if (item.get("citekey") != entry["citekey"] or item.get("pmid") != str(entry["pmid"])
            or item.get("title") != entry["title"] or item.get("doi","") != (entry.get("doi") or "")):
        raise ValueError("Alternative source identity differs from the library")
    if (item.get("kind") not in {"chapter","appendix","author_manuscript"}
            or item.get("access") not in {"oa","authorized"}
            or not all(str(item.get(k) or "").strip() for k in
                       ("source_url","version","locator","confirmed_by","identity_note","authorization_note"))):
        raise ValueError("Document the specific PDF version, access basis, locator and actual reader identity check")
    first,last,located = (item[k] for k in ("first","last","page"))
    if not all(type(n) is int for n in (first,last,located)) or not 1 <= first <= located <= last:
        raise ValueError("PDF page must lie within the confirmed 1-based range")
    try:
        reader = PdfReader(path)
        if last > len(reader.pages):
            raise ValueError("PDF range exceeds actual pages")
        heading = normalize(reader.pages[first-1].extract_text() or "")
        body = normalize(reader.pages[located-1].extract_text() or "")
    except (PyPdfError, RuntimeError) as exc:
        raise ValueError("Cannot verify the original PDF pages") from exc
    # Verify a parent title on the opening page, never a DOI in the bibliography.
    compact = lambda s: re.sub(r"[\W_]+", "", s.casefold())
    title = compact(entry["title"])
    if not title or title not in compact(re.split(r"(?i)\b(?:references|bibliography)\b", heading, maxsplit=1)[0][:2800]):
        raise ValueError("The opening page does not establish the registered title. Verify the correct edition or narrow the claim")
    if not isinstance(item.get("excerpt"), str) or len(normalize(item["excerpt"])) < 12 or normalize(item["excerpt"]) not in body:
        raise ValueError("The cited excerpt is missing from the exact PDF page")
    return body


def _identifier(item):
    evidence = {key: value for key, value in item.items() if key != "id"}
    return hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()[:20]


def component(project, entry, record, identifier):
    if record.get("citekey") != entry["citekey"] or str(record.get("pmid")) != str(entry["pmid"]):
        raise ValueError("Component does not belong to this retrieval")
    matches = [d for d in record.get("components", []) if d["id"] == identifier]
    if len(matches) != 1:
        raise ValueError("Identify one actual registered chapter, appendix or author manuscript")
    item = matches[0]
    if identifier != _identifier(item):
        raise ValueError("Registered component evidence changed. Recheck the original version and page")
    pages(project, entry, item)
    return item


def register(project, entry, args):
    """Keep the same library key and provenance. Accept only an already acquired local file."""
    from .refproof import validate_local_proof
    key = entry["citekey"]
    ok, problems, _ = validate_local_proof(project, required_keys={key})
    if not ok:
        # An article without a PubMed abstract needs its own full text BEFORE verification.
        # This permits source intake only. It cannot issue, edit or replace citation proof.
        from .refproof import compare_entry_to_source, parse_pubmed_payload
        if entry.get("abstract") or args.kind not in {"chapter","author_manuscript"}:
            raise ValueError("Verify the library first: " + "; ".join(problems[:3]))
        rel, cached = _safe_path(project,entry.get("cache_file",""))
        if not rel.startswith("06_refs/cache/") or cached.suffix != ".xml":
            raise ValueError("Fetch authentic PubMed metadata before registering an article without an abstract")
        source = parse_pubmed_payload(cached.read_bytes()).get(str(entry["pmid"]))
        if not source or compare_entry_to_source(entry,source) or source.get("flags"):
            raise ValueError("Resolve PubMed metadata discrepancies before source intake")
    path = args.file.resolve()
    rel = path.relative_to(project.resolve()).as_posix()
    if not rel.startswith("06_refs/fulltext/"):
        raise ValueError("Select the authorized local PDF inside this project's 06_refs/fulltext")
    item = dict(citekey=key, pmid=str(entry["pmid"]), doi=entry.get("doi") or "", title=entry["title"],
                kind=args.kind, first=args.pages[0], last=args.pages[1], page=args.page, locator=args.locator,
                source_url=args.source_url, version=args.source_version, access=args.access, fulltext=rel,
                sha256=_sha256(path), excerpt=args.excerpt, confirmed_by=args.confirmed_by,
                identity_note=args.identity_note, authorization_note=args.authorization_note)
    pages(project, entry, item)
    item["id"] = _identifier(item)
    doc = load(project, MANIFEST)
    rows = [row for row in doc["retrievals"] if row["citekey"] == key]
    if len(rows) != 1:
        raise ValueError("Record the actual original article lookup first")
    if str(rows[0].get("pmid")) != str(entry["pmid"]):
        raise ValueError("Original retrieval and component must refer to the same PMID")
    existing = rows[0].setdefault("components", [])
    if item not in existing:
        from .revision import guard_outputs
        guard_outputs(project, [project/MANIFEST])
        existing.append(item)
        atomic_json(project/MANIFEST, doc)
    return item["id"]
