"""Reference-integrity checks.

Every formal citation must resolve to metadata independently reconstructed from
fresh PubMed EFetch evidence.  The authored ``verified`` boolean is only a status
field; the gates reparse the raw XML, recompute its hashes and metadata, bind the
receipt to the current library, and perform a separate live source check at S13.
"""
from __future__ import annotations

import json
import re
import zipfile
from datetime import date, datetime
from xml.etree import ElementTree as ET

from . import Ctx, Result, check
from .. import refproof

BIB = "06_refs/refs.bib"
RIS = "06_refs/refs.ris"
LIB = "06_refs/library.json"
VER = "06_refs/verified.json"
RETRIEVALS = "06_refs/fulltext/retrieval_manifest.json"

FENCE_RE = re.compile(r"```.*?```", re.S)
BRACKET_CITE_RE = re.compile(r"\[([^\]]*@[^\]]*)\]")
# Email addresses (including author title pages) are never citation keys. Pandoc
# internal punctuation can occur within a bare key but does not end one.
KEY_RE = re.compile(r"(?<![\w\\])@([A-Za-z](?:[\w:.#$%&+?<>~/-]*\w)?)")
BIB_ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s}]+)\s*,", re.M)
TITLE_REFERENCE_COUNT_RE = re.compile(
    r"(?im)^\s*(?:[-+*]\s+)?(?:\*\*)?"
    r"(?:number\s+of\s+references|reference\s+count|references)"
    r"\s*:\s*(?:\*\*)?\s*(\d+)\b"
)
TITLE_REFERENCE_COUNT_SUB_RE = re.compile(
    r"(?im)^(\s*(?:[-+*]\s+)?(?:\*\*)?"
    r"(?:number\s+of\s+references|reference\s+count|references)"
    r"\s*:\s*(?:\*\*)?\s*)\d+\b"
)



def _looks_like_date(value: object) -> bool:
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}(?:T.*)?$", str(value or "").strip()))


def _verification_age_days(value: object) -> int | None:
    try:
        stamp = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00")).date()
    except (TypeError, ValueError):
        return None
    return (date.today() - stamp).days


def citekeys(text: str) -> list[str]:
    text = FENCE_RE.sub(" ", text)
    keys: list[str] = []
    for group in BRACKET_CITE_RE.findall(text):
        keys.extend(KEY_RE.findall(group))
    # bare in-text citations: "as @smith2020 showed"
    stripped = BRACKET_CITE_RE.sub(" ", text)
    keys.extend(KEY_RE.findall(stripped))
    return keys


def actual_reference_count(text: str) -> int:
    """Count distinct Pandoc citekeys actually used by the canonical manuscript."""
    return len(set(citekeys(text)))


def journal_reference_count(project, text):
    """Count what will enter the article bibliography, keeping all-source verification separate."""
    if not re.search(r"(?mi)^#{2,6}[ \t]+(?:Figure|Fig\.)[ \t]+S\d+\b", text):
        return actual_reference_count(text)
    from ..figureuploads import select_markdown
    from ..packagefreeze import MANIFEST_REL
    path = project / MANIFEST_REL
    manifest = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    main = [i for i in manifest.get("items", []) if i.get("role") == "manuscript" and i.get("upload", True) is not False]
    if len(main) > 1:
        raise ValueError("Select one actual manuscript upload before counting its references")
    config = project / "08_submission/docx_style.json"
    style = json.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
    scope = (main[0] if main else {}).get("legend_scope", style.get("figure_legend_scope", "all"))
    return actual_reference_count(select_markdown(text, "main") if scope == "main" else text)


def declared_reference_counts(text: str) -> list[int]:
    """Return explicit reference-count fields, without treating a References heading as one."""
    return [int(value) for value in TITLE_REFERENCE_COUNT_RE.findall(text)]


def synchronize_reference_count(text: str, actual: int, *, add: bool = False) -> tuple[str, bool]:
    """Update an existing title-page count; add one only when explicitly requested."""
    fields = declared_reference_counts(text)
    if len(fields) > 1:
        raise ValueError("title page contains more than one reference-count field")
    if fields:
        updated = TITLE_REFERENCE_COUNT_SUB_RE.sub(rf"\g<1>{actual}", text, count=1)
        return updated, updated != text
    if not add:
        return text, False
    separator = "\n" if text.endswith("\n") else "\n\n"
    return text + separator + f"Number of references: {actual}\n", True


def _docx_text(path) -> str:
    """Read visible title-page text from the main Word document part."""
    w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    ns = {"w": w_ns}
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    return "\n".join(
        "".join(node.text or "" for node in paragraph.findall(".//w:t", ns))
        for paragraph in root.findall(".//w:p", ns)
    )


@check("title_page_reference_count")
def title_page_reference_count(ctx: Ctx) -> Result:
    """If a title page declares a count, bind it to citations actually used in the paper."""
    manuscript_rel = ctx.spec.get("manuscript", "07_manuscript/full_manuscript.md")
    title_rel = ctx.spec.get("title_page", "07_manuscript/title_page.md")
    if not ctx.p(manuscript_rel).is_file():
        return Result(False, "title_page_reference_count", f"{manuscript_rel} missing")
    if not ctx.p(title_rel).is_file():
        return Result(False, "title_page_reference_count", f"{title_rel} missing")

    try:
        actual = (journal_reference_count(ctx.project, ctx.read(manuscript_rel)) if manuscript_rel.startswith("08_submission/")
                  else actual_reference_count(ctx.read(manuscript_rel)))
    except (OSError, ValueError) as exc:
        return Result(False, "title_page_reference_count", str(exc))
    problems: list[str] = []
    declared_any = False
    source_values = declared_reference_counts(ctx.read(title_rel))
    if len(source_values) > 1:
        problems.append(f"{title_rel}: more than one reference-count field")
    elif source_values:
        declared_any = True
        if source_values[0] != actual:
            problems.append(
                f"{title_rel}: declares {source_values[0]} references but the manuscript uses {actual} distinct citekeys"
            )

    manifest_path = ctx.p("08_submission/bundle/manifest.json")
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            problems.append(f"08_submission/bundle/manifest.json cannot be read: {exc}")
            manifest = {}
        for item in manifest.get("items", []):
            if item.get("upload", True) is False or str(item.get("role", "")).casefold() != "title_page":
                continue
            rel = str(item.get("file", "")).strip()
            path = ctx.p(rel) if rel else None
            if path is None or path.suffix.casefold() != ".docx" or not path.is_file():
                continue
            try:
                values = declared_reference_counts(_docx_text(path))
            except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
                problems.append(f"{rel}: cannot inspect reference count ({exc})")
                continue
            if len(values) > 1:
                problems.append(f"{rel}: more than one reference-count field")
            elif values:
                declared_any = True
                if values[0] != actual:
                    problems.append(
                        f"{rel}: declares {values[0]} references but the manuscript uses {actual} distinct citekeys"
                    )
            elif source_values:
                problems.append(f"{rel}: lost the reference-count field present in {title_rel}")

    if problems:
        return Result(
            False,
            "title_page_reference_count",
            "; ".join(problems[:6]),
            ["Run tools/manuscript/reference_count.py sync; use --add only when the journal requires the field."],
        )
    if declared_any:
        return Result(True, "title_page_reference_count",
                      f"title-page count matches {actual} distinct citekey(s) actually used")
    return Result(True, "title_page_reference_count",
                  f"manuscript uses {actual} distinct citekey(s); title page does not declare a count")


def bib_keys(text: str) -> set[str]:
    return {k for _, k in BIB_ENTRY_RE.findall(text)}


def _verified_map(ctx: Ctx) -> dict:
    if not ctx.p(VER).exists():
        return {}
    try:
        data = ctx.read_json(VER)
    except Exception:  # noqa: BLE001
        return {}
    return data.get("records", data if isinstance(data, dict) else {})


@check("citekeys_resolve")
def citekeys_resolve(ctx: Ctx) -> Result:
    paths = ctx.spec.get("paths", [])
    allow_unverified = bool(ctx.spec.get("allow_unverified", False))
    present = [p for p in paths if ctx.p(p).exists()]
    if not present:
        return Result(False, "citekeys_resolve", "none of the target files exist: " + ", ".join(paths))

    used: dict[str, list[str]] = {}
    for rel in present:
        for k in citekeys(ctx.read(rel)):
            used.setdefault(k, []).append(rel)
    if not used:
        return Result(
            False,
            "citekeys_resolve",
            "no pandoc citations found in " + ", ".join(present),
            ["Cite with pandoc markers: [@author2023] or [@a2023; @b2021]."],
        )

    if allow_unverified:
        from ..searchproof import citation_errors
        if ctx.stage.id != "S02_feasibility":
            return Result(False, "citekeys_resolve", "Discovery-only citations are restricted to feasibility")
        try:
            errors = citation_errors(ctx.project, used)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            errors = [str(exc)]
        if errors:
            return Result(False, "citekeys_resolve", "; ".join(errors[:6]),
                          ["Retrieve and read the actual PubMed results or register the article if no abstract exists."])
        return Result(True, "citekeys_resolve",
                      f"{len(used)} discovery citation(s) matched actual search and readable PubMed records")

    exported = ctx.read(BIB) if ctx.p(BIB).is_file() else ""
    known = bib_keys(exported)
    ver = _verified_map(ctx)
    unknown = sorted(k for k in used if k not in known)
    unverified = sorted(
        k for k in used
        if k in known and not (ver.get(k, {}) or {}).get("verified") is True
    )
    problems = []
    if unknown:
        problems.append(f"{len(unknown)} citekey(s) absent from refs.bib: " + ", ".join(unknown[:8]))
    if unverified and not allow_unverified:
        problems.append(f"{len(unverified)} citekey(s) not verified: " + ", ".join(unverified[:8]))
    if not allow_unverified:
        proof_ok, proof_problems, _ = refproof.validate_local_proof(
            ctx.project,
            required_keys=set(used),
            max_age_days=int(ctx.target("reference_verification_age_days_max", 90)),
        )
        if not proof_ok:
            problems.append("reference proof invalid: " + "; ".join(proof_problems[:4]))
        elif exported:
            # The renderer reads BibTeX. A real key with a substituted title or
            # DOI is still a false citation even after a successful S13 check.
            from pubmed.build_library import to_bibtex
            entries = sorted(ctx.read_json(LIB)["entries"], key=lambda row: row["citekey"])
            if exported.strip() != to_bibtex(entries).strip():
                problems.append("refs.bib differs from the verified library; regenerate with build_library.py --export")
    if problems:
        return Result(
            False,
            "citekeys_resolve",
            "; ".join(problems),
            [
                "Never invent a citekey. Add references with: .venv/Scripts/python.exe tools/pubmed/build_library.py",
                "Then verify with: .venv/Scripts/python.exe tools/pubmed/verify.py",
            ],
        )
    return Result(
        True,
        "citekeys_resolve",
        f"{len(used)} distinct citekey(s), all bound to hashed fresh-PubMed evidence",
    )


@check("citation_count")
def citation_count(ctx: Ctx) -> Result:
    rel = ctx.spec["path"]
    if not ctx.p(rel).exists():
        return Result(False, "citation_count", f"{rel} missing")
    n = len(set(citekeys(ctx.read(rel))))
    lo, hi = ctx.spec_bound("min"), ctx.spec_bound("max")
    if lo is not None and n < lo:
        return Result(False, "citation_count", f"{rel}: {n} distinct references, advisory >= {lo}; judge coverage, never pad",severity="warn")
    if hi is not None and n > hi:
        return Result(False, "citation_count", f"{rel}: {n} distinct references, advisory <= {hi}; only official journal caps are mandatory",severity="warn")
    return Result(True, "citation_count", f"{rel}: {n} distinct references (target {lo}-{hi})")


@check("refs_library")
def refs_library(ctx: Ctx) -> Result:
    if not ctx.p(LIB).exists():
        return Result(False, "refs_library", f"{LIB} missing")
    try:
        lib = ctx.read_json(LIB)
    except json.JSONDecodeError as exc:
        return Result(False, "refs_library", f"{LIB} invalid JSON: {exc}")
    entries = lib.get("entries", [])
    # Legacy project numeric targets no longer stand in for evidence coverage.
    lo = ctx.spec.get("min_entries", 1)
    hi = ctx.spec.get("max_entries")

    problems = []
    if len(entries) < lo:
        problems.append(f"{len(entries)} entries, need >= {lo}")
    if hi and len(entries) > hi:
        problems.append(f"{len(entries)} entries, allowed <= {hi}")

    if "require_abstract" in ctx.spec and "require_readable_source" in ctx.spec:
        return Result(False,"refs_library","require_abstract and require_readable_source cannot both be specified; adopt one explicit source-access policy")
    if ctx.spec.get("require_abstract", False):
        no_abs = [e.get("citekey", "?") for e in entries if not (e.get("abstract") or "").strip()]
        if no_abs:
            problems.append(
                f"{len(no_abs)} entry/entries without an abstract under the explicit legacy abstract-only policy: " + ", ".join(no_abs[:6])
            )
    elif ctx.spec.get("require_readable_source", True):
        for entry in entries:
            problems.extend(f"{entry.get('citekey','?')}: {issue}" for issue in refproof.readable_source_errors(ctx.project,entry))
    missing_id = [e.get("citekey", "?") for e in entries if not (e.get("pmid") or e.get("doi"))]
    if missing_id:
        problems.append(f"{len(missing_id)} entry/entries with neither PMID nor DOI: " + ", ".join(missing_id[:6]))

    if ctx.spec.get("require_verified", True):
        proof_ok, proof_problems, _ = refproof.validate_local_proof(
            ctx.project,
            max_age_days=int(ctx.target("reference_verification_age_days_max", 90)),
        )
        if not proof_ok:
            problems.append("reference proof invalid: " + "; ".join(proof_problems[:5]))

    dupes = _dupes([e.get("citekey") for e in entries])
    if dupes:
        problems.append("duplicate citekeys: " + ", ".join(dupes[:6]))

    if problems:
        return Result(
            False,
            "refs_library",
            "; ".join(problems),
            [
                "Add genuinely needed verified sources with tools/pubmed/build_library.py --add-ids <PMIDs>; inspect benchmark argument coverage.",
                "Keep a missing abstract empty; register an identity-checked actual full text before citation, or leave the source pending.",
            ],
        )
    return Result(
        True,
        "refs_library",
        f"{len(entries)} PubMed-proven entries with actual abstract/full-text evidence and an ID",
    )


@check("reference_provenance")
def reference_provenance(ctx: Ctx) -> Result:
    """Fresh independent critical checkpoints, with bounded same-checkpoint reuse."""
    max_age = int(ctx.target("reference_verification_age_days_max", 90))
    ok, problems, count = refproof.validate_local_proof(
        ctx.project, max_age_days=max_age)
    if not ok:
        return Result(
            False,
            "reference_provenance",
            "; ".join(problems[:8]),
            ["Delete the forged/stale verification output and run tools/pubmed/verify.py; never patch verified.json."],
        )
    if not ctx.spec.get("live", False):
        return Result(True, "reference_provenance",
                      f"{count} record(s) bound to reparsed hashed PubMed XML")
    try:
        library = ctx.read_json(LIB)
        entries = library.get("entries", [])
        from ..liverefs import cached_sources, checkpoint_sources, store_sources
        critical=ctx.stage.id in {"S13_reflib", "S25_submission_audit"}
        cached = (checkpoint_sources(ctx.project,entries,ctx.stage.id,
                                    float(ctx.target("live_reference_age_hours_max",24))) if critical else
                  cached_sources(ctx.project, entries,
                                 float(ctx.target("live_reference_age_hours_max", 24))))
        if cached is not None:
            return Result(True, "reference_provenance",
                          f"{len(entries)} unchanged records match hashed independent live XML " +
                          ("from this same checkpoint within 120 seconds; original freshness preserved" if critical else "within the freshness window"))
        pmids = [str(item.get("pmid", "")) for item in entries]
        if not pmids or any(not re.fullmatch(r"\d+", pmid) for pmid in pmids):
            raise ValueError("every entry must have a numeric PMID")
        from pubmed import eutils as eu

        live_records = eu.efetch(pmids, fresh=True, purpose="gate")
        live = {str(item.get("pmid", "")): item for item in live_records}
    except Exception as exc:  # noqa: BLE001 - network failure must close the gate
        return Result(
            False,
            "reference_provenance",
            f"independent live PubMed re-fetch failed closed: {exc}",
            ["Restore NCBI access and rerun the gate; do not replace it with a local boolean."],
        )
    live_problems = []
    if len(live_records) != len(live):
        live_problems.append("duplicate PMID in the independent PubMed response")
    for entry in entries:
        key, pmid = str(entry.get("citekey", "?")), str(entry.get("pmid", ""))
        source = live.get(pmid)
        if source is None:
            live_problems.append(f"{key}: PMID {pmid} was not returned by PubMed")
            continue
        live_problems.extend(
            f"{key}: {problem}" for problem in
            refproof.compare_entry_to_source(entry, source)
        )
    if set(live) != set(pmids):
        live_problems.append("the independent PubMed response PMID set differs from the library")
    if live_problems:
        return Result(False, "reference_provenance", "; ".join(live_problems[:8]),
                      ["Rebuild the affected entry from the returned PubMed record; never edit the proof to match."])
    store_sources(ctx.project, live_records,stage=ctx.stage.id)
    return Result(True, "reference_provenance",
                  f"{len(entries)} record(s) independently re-fetched and matched against live PubMed")


@check("bib_ris_match_library")
def bib_ris_match_library(ctx: Ctx) -> Result:
    for rel in (LIB, BIB, RIS):
        if not ctx.p(rel).exists():
            return Result(False, "bib_ris_match_library", f"{rel} missing")
    lib = ctx.read_json(LIB)
    lib_keys = {e.get("citekey") for e in lib.get("entries", []) if e.get("citekey")}
    bkeys = bib_keys(ctx.read(BIB))
    n_ris = len(re.findall(r"^TY\s+-\s+", ctx.read(RIS), re.M))
    problems = []
    if lib_keys != bkeys:
        only_lib = sorted(lib_keys - bkeys)[:5]
        only_bib = sorted(bkeys - lib_keys)[:5]
        problems.append(f"library/bib mismatch (library-only: {only_lib}, bib-only: {only_bib})")
    from pubmed.build_library import to_bibtex, to_ris
    entries = sorted(lib.get("entries", []), key=lambda entry: entry["citekey"])
    if ctx.read(BIB).strip() != to_bibtex(entries).strip():
        problems.append("BibTeX content/author rendering differs from verified library export")
    if ctx.read(RIS).strip() != to_ris(entries).strip():
        problems.append("RIS content/author rendering differs from verified library export")
    if n_ris != len(lib_keys):
        problems.append(f"RIS has {n_ris} records vs {len(lib_keys)} library entries")
    if problems:
        return Result(
            False,
            "bib_ris_match_library",
            "; ".join(problems),
            ["Regenerate both formats from library.json rather than editing them by hand."],
        )
    return Result(True, "bib_ris_match_library", f"library / bib / ris agree on {len(lib_keys)} records")


@check("pubmed_cache_fresh")
def pubmed_cache_fresh(ctx: Ctx) -> Result:
    """Proof-of-retrieval: a real search happened and its payload is on disk."""
    rel = ctx.spec.get("manifest", "06_refs/cache/scan_manifest.json")
    if not ctx.p(rel).exists():
        return Result(
            False,
            "pubmed_cache_fresh",
            f"{rel} missing - no evidence any literature search was actually run",
            ["Search via: .venv/Scripts/python.exe tools/pubmed/client.py search --query \"...\" (writes the manifest and caches raw payloads)"],
        )
    from ..searchproof import searches
    try:
        queries = list(searches(ctx.project, rel))
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        return Result(False, "pubmed_cache_fresh", f"{rel}: {exc}")
    min_q = ctx.spec.get("min_queries", 3)
    min_hits = ctx.spec.get("min_hits", 20)
    uniq_q = {q["query"].strip().lower() for q in queries}
    pmids = {pmid for q in queries for pmid in q["ids"]}
    problems = []
    if len(uniq_q) < min_q:
        problems.append(f"{len(uniq_q)} distinct queries, need >= {min_q}")
    if len(pmids) < min_hits:
        problems.append(f"{len(pmids)} unique records retrieved, need >= {min_hits}")
    if problems:
        return Result(False, "pubmed_cache_fresh", "; ".join(problems))
    return Result(
        True,
        "pubmed_cache_fresh",
        f"{len(uniq_q)} queries, {len(pmids)} unique records, payloads cached",
    )


def _deepread_sections(item):
    """Older selections served Discussion; new selections declare their real uses."""
    sections = item.get("sections", ["discussion"])
    if (not isinstance(sections, list) or not sections
            or any(section not in {"introduction", "discussion"} for section in sections)
            or len(sections) != len(set(sections))):
        raise ValueError("deep-read sections must name introduction and/or discussion")
    return sections


@check("deepread_complete")
def deepread_complete(ctx: Ctx) -> Result:
    rel = "06_refs/deepread/deepread_index.json"
    if not ctx.p(rel).exists():
        return Result(False, "deepread_complete", f"{rel} missing")
    try:
        idx = ctx.read_json(rel)
    except json.JSONDecodeError as exc:
        return Result(False, "deepread_complete", f"{rel} invalid JSON: {exc}")
    sel = idx.get("selected", [])
    problems = []
    if not sel:
        problems.append("no argument-bearing full text selected; quantity is not a substitute for coverage")

    from ..packagefreeze import _safe_path
    try:
        entries = ctx.read_json(LIB)["entries"]
        retrievals = ctx.read_json(RETRIEVALS)["retrievals"]
        if not isinstance(entries, list) or not isinstance(retrievals, list):
            raise ValueError("expected library entries and registered retrievals")
        library = {e["citekey"]: e for e in entries}
        records = {r["citekey"]: r for r in retrievals}
        if len(library) != len(entries) or len(records) != len(retrievals):
            raise ValueError("duplicate library or retrieval key")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        return Result(False, "deepread_complete", f"Cannot verify library/full-text registration: {exc}")

    seen = set()
    for item in sel:
        ck = item.get("citekey", "?")
        if ck in seen:
            problems.append(f"{ck}: select each source once and record all supported sections")
            continue
        seen.add(ck)
        try:
            _deepread_sections(item)
        except ValueError as exc:
            problems.append(f"{ck}: {exc}")
        if not item.get("reason"):
            problems.append(f"{ck}: no selection reason recorded")
        entry, record = library.get(ck), records.get(ck)
        if not entry or not entry.get("pmid"):
            problems.append(f"{ck}: missing library record and PMID")
        elif not record:
            problems.append(f"{ck}: no retrieval-manifest record")
        elif item.get("component_id"):
            from ..sourcecomponent import component
            try:
                selected = component(ctx.project, entry, record, item["component_id"])
                if (selected["kind"] == "appendix" or item.get("fulltext") != selected["fulltext"]
                        or item.get("access") != selected["access"]
                        or str(item.get("pmid", entry["pmid"])) != str(entry["pmid"])
                        or item.get("locator") != selected["locator"]):
                    raise ValueError("Check the whole chapter or author version and exact locator. An appendix alone is insufficient")
            except (OSError, KeyError, TypeError, ValueError) as exc:
                problems.append(f"{ck}: {exc}")
        elif (not item.get("fulltext") or record.get("fulltext") != item["fulltext"]
              or str(item.get("pmid", entry["pmid"])) != str(entry["pmid"])
              or item.get("access", record.get("access")) != record.get("access")):
            problems.append(f"{ck}: index and registered article identity, access or file disagree")
        else:
            problems.extend(f"{ck}: {error}" for error in refproof.registered_fulltext_errors(
                ctx.project, entry, retrievals=[record]))
        try:
            notes, path = _safe_path(ctx.project, item.get("notes", ""))
            if not notes.startswith("06_refs/deepread/") or path.suffix.lower() != ".md" or not path.is_file():
                raise ValueError("missing registered reading notes under 06_refs/deepread/")
            if len(path.read_text(encoding="utf-8").strip()) < 400:
                problems.append(f"{ck}: notes too thin to have been a real read")
        except (OSError, ValueError) as exc:
            problems.append(f"{ck}: {exc}")
    if problems:
        return Result(
            False,
            "deepread_complete",
            "; ".join(problems[:8]),
            ["Fetch/register actual full text; exhaust available selected routes, then request the exact missing PDF: .\\.venv\\Scripts\\python.exe "
             "tools\\pubmed\\fulltext.py fetch --citekey KEY"],
        )
    return Result(True, "deepread_complete", f"{len(sel)} paper(s) fetched and read with notes on disk")


@check("deepread_cited")
def deepread_cited(ctx: Ctx) -> Result:
    rel = ctx.spec["path"]
    idx_rel = "06_refs/deepread/deepread_index.json"
    if not ctx.p(rel).exists() or not ctx.p(idx_rel).exists():
        return Result(False, "deepread_cited", "target section or deepread index missing")
    section = ctx.spec.get("section", "discussion")
    if section not in {"introduction", "discussion"}:
        return Result(False, "deepread_cited", "unknown deep-read target section")
    try:
        sel = [i.get("citekey") for i in ctx.read_json(idx_rel).get("selected", [])
               if i.get("citekey") and section in _deepread_sections(i)]
    except ValueError as exc:
        return Result(False, "deepread_cited", str(exc))
    used = set(citekeys(ctx.read(rel)))
    absent = [k for k in sel if k not in used]
    if absent:
        return Result(
            False,
            "deepread_cited",
            f"deep-read paper(s) assigned to {section} but never cited there: " + ", ".join(absent),
            ["Engage the actual evidence or record a changed argument role; do not add irrelevant citations to pass."],
        )
    return Result(True, "deepread_cited", f"all {len(sel)} deep-read paper(s) assigned to {section} engaged there")


@check("guidelines_sourced")
def guidelines_sourced(ctx: Ctx) -> Result:
    tj, gx = "08_submission/target_journal.json", "08_submission/guidelines_extract.md"
    for rel in (tj, gx):
        if not ctx.p(rel).exists():
            return Result(False, "guidelines_sourced", f"{rel} missing")
    meta = ctx.read_json(tj)
    url = (meta.get("guidelines_url") or "").strip()
    text = ctx.read(gx)
    problems = []
    if not url.startswith("http"):
        problems.append("target_journal.json has no usable guidelines_url")
    elif url not in text:
        problems.append("guidelines_extract.md does not cite the exact guidelines_url it came from")
    freshness = int(ctx.target("journal_source_age_days_max", 90))
    for key in ("guidelines_fetched_at", "scie_verified_at", "jcr_verified_at",
                "integrity_checked_at"):
        value = meta.get(key)
        if not _looks_like_date(value):
            problems.append(f"{key} must be an ISO date")
            continue
        age = _verification_age_days(value)
        if age is None or age < 0 or age > freshness:
            problems.append(f"{key} must be verified within {freshness} days")
    if meta.get("scie_indexed") is not True:
        problems.append("target journal is not verified as currently SCIE-indexed")
    scie_url = str(meta.get("scie_source_url") or "").strip()
    if not scie_url.startswith("http"):
        problems.append("no authoritative scie_source_url recorded")
    quartile = str(meta.get("jcr_quartile") or "").strip().upper()
    if quartile not in {"Q1", "Q2", "Q3", "Q4"}:
        problems.append("jcr_quartile must be a current Q1-Q4 value")
    if not str(meta.get("jcr_source") or "").strip():
        problems.append("jcr_source not recorded")
    if str(meta.get("integrity_status") or "").strip().lower() != "clear":
        problems.append("integrity_status is not clear")
    integrity_sources = meta.get("integrity_sources")
    if not isinstance(integrity_sources, list) or len({str(x).strip() for x in integrity_sources
                                                       if str(x).startswith("http")}) < 2:
        problems.append("integrity_sources must contain at least two source URLs")
    abbreviation_placement = str(meta.get("abbreviation_placement", "")).strip().lower()
    abbreviation_source = str(meta.get("abbreviation_rule_source", "")).strip()
    if "abbreviation_policy" not in meta:
        if abbreviation_placement not in {"central", "local_required"}:
            problems.append("Set the scoped abbreviation_policy, or a supported legacy placement")
        if not abbreviation_source or (url and url not in abbreviation_source):
            problems.append("abbreviation_rule_source must cite the exact guidelines_url")
    snapshots = ctx.glob("08_submission/cache/*")
    if not snapshots:
        problems.append("no raw snapshot under 08_submission/cache/ - guidelines were not actually fetched")
    for need in ("Word limits", "Reference style", "Figure", "Table", "Required statements", "Submission items"):
        if need.lower() not in text.lower():
            problems.append(f"guidelines_extract.md does not cover: {need}")
    if problems:
        return Result(
            False,
            "guidelines_sourced",
            "; ".join(problems[:12]),
            ["Verify current SCIE/JCR status and integrity, then fetch and snapshot the live "
             "author instructions; do not recall them from memory."],
        )
    return Result(True, "guidelines_sourced",
                  f"{quartile} SCIE journal cleared; guidelines fetched, snapshotted and extracted")


def _dupes(items) -> list[str]:
    seen, out = set(), []
    for x in items:
        if x in seen and x not in out:
            out.append(x)
        seen.add(x)
    return out
