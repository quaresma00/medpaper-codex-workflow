"""Read rendered locators in the journal manuscript. Formatting never proves article identity."""
from __future__ import annotations

from collections import Counter
import re
from xml.etree import ElementTree as ET
import zipfile

from .checks.refs import LIB, VER, citekeys
from .packagefreeze import MANIFEST_REL, _safe_path, _sha256
from .readiness import load

MAIN = "08_submission/integration/full_manuscript.md"
RULES = "08_submission/submission_requirements.json"
SUPPL = re.compile(r"\bsuppl(?:ement)?\.?\s*([a-z]?\d+[a-z]?)?\b", re.I)
FIELDS = {"volume", "supplement", "issue_only", "elocation"}
DOI = re.compile(r"\b10\.\d{4,9}/[^\s]+", re.I)


def _keys(project, item):
    text = _safe_path(project, MAIN)[1].read_text(encoding="utf-8")
    if re.search(r"(?mi)^#{2,6}[ \t]+(?:Figure|Fig\.)[ \t]+S\d+\b", text):
        from .figureuploads import select_markdown
        style = "08_submission/docx_style.json"
        default = load(project, style).get("figure_legend_scope", "all") if (project / style).is_file() else "all"
        if item.get("legend_scope", default) == "main":
            text = select_markdown(text, "main")
    return set(citekeys(text))


def _metadata(project, keys):
    from . import refproof, registry
    # The identity gate owns evidence freshness and live retrieval. Reuse its exact
    # local proof reader and read only selected PubMed articles, never a boolean flag.
    age = int(registry.load().target("reference_verification_age_days_max", 90))
    ok, issues, _ = refproof.validate_local_proof(project, keys, max_age_days=age)
    if not ok:
        raise ValueError("Reference evidence unavailable: " + "; ".join(issues[:3]))
    records = load(project, VER)["records"]
    payloads = {}
    for entry in load(project, LIB)["entries"]:
        key = entry["citekey"]
        if key not in keys:
            continue
        evidence = records[key]["evidence"]
        path = _safe_path(project, evidence["cache_file"])[1]
        if path not in payloads:
            payloads[path] = {a.findtext("MedlineCitation/PMID"): a.find("MedlineCitation/Article")
                              for a in ET.parse(path).iter("PubmedArticle")}
        article = payloads[path].get(str(entry["pmid"]))
        if article is None:
            raise ValueError(f"{key}: no exact PubMed article for the bibliography")
        # The identity proof does not include every formatting field. Resolve those
        # from the same PMID, not from another article or a citation in its XML.
        volume = article.findtext("Journal/JournalIssue/Volume", "").strip()
        issue = article.findtext("Journal/JournalIssue/Issue", "").strip()
        pages = (article.findtext("Pagination/MedlinePgn") or article.findtext("Pagination/StartPage") or "").strip()
        yield entry, volume, issue, pages


def _locators(volume, issue, pages):
    result = {}
    match = SUPPL.search(issue) or SUPPL.search(volume)
    if volume:
        base = SUPPL.sub("", volume).strip(" ()")
        if base:
            result["volume"] = base
    if match:
        result["supplement"] = match[1] or ""
    elif issue and not volume:
        result["issue_only"] = issue
    if re.fullmatch(r"(?:e[a-z]{0,5}\d+[a-z]?|\d{5,})", pages, re.I):
        result["elocation"] = pages
    return result


def _words(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def _entry(lines, source):
    doi = str(source.get("doi") or "").casefold().strip()
    title = _words(source.get("title", ""))
    matches = []
    for i, line in enumerate(lines):
        if ((doi and re.search(r"(?<![\w.])" + re.escape(doi) + r"(?=[\s.,;)]|$)", line.casefold()))
                or (len(title) >= 12 and f" {title} " in f" {_words(line)} ")):
            matches.append(i)
    return matches[0] if len(matches) == 1 else None


def _missing(line, entry, locators):
    # A locator must not be borrowed from the title, DOI or numbered prefix.
    text = DOI.sub("", line)
    text = re.sub(r"^\s*(?:\[\d+\]|\(?\d+[.)]?)\s+", "", text)
    text = re.sub(r"\W+".join(map(re.escape, re.findall(r"\w+", entry["title"]))), "", text, flags=re.I)
    found = SUPPL.search(text)
    body = SUPPL.sub("", text)
    for field, value in locators.items():
        if field == "supplement":
            if not found or value and (found[1] or "").casefold() != value.casefold():
                yield field
        elif not re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", body, re.I):
            yield field


def _requirements(project):
    required = set()
    if not (project / RULES).is_file():
        return required
    for row in load(project, RULES).get("guide_rules", []):
        check = row.get("check", {})
        if (row.get("topic") == "references" and row.get("status") == "required"
                and not row.get("superseded_by") and "manuscript" in check.get("roles", [])
                and check.get("type") in {"csl", "manual"}):
            fields = check.get("reference_fields", [])
            if not isinstance(fields, list) or any(f not in FIELDS for f in fields):
                raise ValueError("Unsupported explicit guide reference_fields")
            required.update(fields)
    return required


def measure(project, files, sources=None):
    """Use only this manuscript's actual cited keys, never the entire candidate pool."""
    from .benchmarkmetrics import _word_content
    rel = MAIN
    errors, warnings, counts = [], [], Counter()
    try:
        uploads = [item for item in load(project, MANIFEST_REL)["items"]
                   if item.get("role") == "manuscript" and item.get("upload", True) is not False]
        if len(uploads) != 1 or uploads[0]["file"] not in files:
            raise ValueError("Select the one actual manuscript DOCX upload")
        rel = uploads[0]["file"]
        keys = _keys(project, uploads[0])
        if not keys:
            return []
        if sources is not None:
            for source in (MAIN, LIB):
                sources[source] = _sha256(_safe_path(project, source)[1])
        required = _requirements(project)
        lines = _word_content(files[rel], project).get("references", [])
        if not lines:
            raise ValueError("Cited references have no final Word bibliography")
        mapped = {}
        for entry, volume, issue, pages in _metadata(project, keys):
            locators = _locators(volume, issue, pages)
            if not locators:
                continue
            key = entry["citekey"]
            counts.update(locators.keys())
            i = _entry(lines, entry)
            if i is None or i in mapped:
                warnings.append(f"{key}: inspect actual reference, no unique title or DOI match")
                continue
            mapped[i] = key
            for name in _missing(lines[i], entry, locators):
                target = errors if name in required else warnings
                target.append(f"{key} (reference paragraph {i+1}): check {name} {locators[name]} against journal style")
    except (ValueError, KeyError, TypeError, OSError, ET.ParseError, zipfile.BadZipFile) as exc:
        errors.append(str(exc))
    summary = ", ".join(f"{name}={count}" for name, count in sorted(counts.items()))
    return [{"file": rel, "status": "FAIL" if errors else "WARN" if warnings else "PASS",
             "checks": "Rendered reference locators against cited PubMed records" + (" (" + summary + ")" if summary else ""),
             "defects": errors + warnings}]
