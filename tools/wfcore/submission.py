"""Derive portal text and counts from final DOCX, never from draft Markdown."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .packagefreeze import _safe_path, _sha256
from .readiness import atomic_json, load

REQUIREMENTS = "08_submission/submission_requirements.json"
PORTAL = "08_submission/portal_fields.json"
MANIFEST = "08_submission/bundle/manifest.json"
AUTHOR_FACTS = "00_input/author_info.json"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SECTIONS = ("Abstract", "Keywords", "Introduction", "Methods", "Results", "Discussion",
            "Conclusion", "Declarations and Statements", "References", "Tables", "Figure legends", "Key Points")
ALIASES = {"materials and methods": "Methods", "patients and methods": "Methods",
           "statistical methods": "Methods", "conclusions": "Conclusion",
           "declarations": "Declarations and Statements", "statements": "Declarations and Statements",
           "statements and declarations": "Declarations and Statements"}


_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3041-\u3096\u30a1-\u30fa\uac00-\ud7a3\U00020000-\U000323af]")
_TOKEN = re.compile(
    r"(?<!\w)(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[Ee][+\-]?\d+)?"
    r"(?:-?[^\W\d_]\w*(?:-\w+)*)?"
    r"|\w+(?:[’'\-]\w+)*")


def count_unit(text: str) -> str:
    return "CJK characters + other tokens" if _CJK.search(text) else "word tokens"


def word_count(text: str, *, legacy=False) -> int:
    """A local prose estimate. Distinguish continuous CJK from English word counts."""
    if legacy:
        return len(re.findall(r"\b\w+(?:[’'\-]\w+)*\b", text, re.UNICODE))
    remaining, characters = _CJK.subn(" ", text)
    return characters + len(_TOKEN.findall(remaining))


def docx_sections(path: Path, aliases: dict | None = None) -> tuple[str, dict[str, str], str]:
    from .submissionlayout import DECLARATIONS, end_matter_titles, marked_end_matter
    end_titles = end_matter_titles({})
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    if root.find(f".//{W}del") is not None or root.find(f".//{W}ins") is not None:
        raise ValueError("final DOCX still contains tracked changes; resolve them before portal extraction")
    headings = {name.casefold(): name for name in SECTIONS}
    headings.update(ALIASES)
    headings.update(aliases or {})
    section, title, collected, all_text = "front", "", {}, []
    explicit = any((n.get(W+"name","").startswith("medpaper_section_") for n in root.iter(W+"bookmarkStart")))
    styled = any(n.get(W+"val","") in {"Heading1","SectionHeading"} for n in root.iter(W+"pStyle"))
    table_paragraphs = {p for table in root.iter(W+"tbl")
                        if any(n.get(W+"val", "").startswith("medpaper-threeline:")
                               for n in table.iter(W+"tblCaption"))
                        for p in table.iter(W+"p")}
    for paragraph in root.iter(W + "p"):
        text = "".join(node.text or "" for node in paragraph.iter(W + "t")).strip()
        if not text:
            continue
        all_text.append(text)
        normalized = re.sub(r"^\d+(?:\.\d+)*[. ]*", "", text).strip().rstrip(":").casefold()
        markers = [n.get(W+"name","") for n in paragraph.iter(W+"bookmarkStart")]
        if any(marker.startswith("medpaper_caption_") for marker in markers):
            collected.setdefault("Figure legends",[]).append(text)
            continue
        if paragraph in table_paragraphs or any(marker.startswith("medpaper_table_") for marker in markers):
            collected.setdefault("Tables",[]).append(text)
            continue
        if "medpaper_supplement_list" in markers:
            section="Supplementary Material"
            collected.setdefault(section,[])
            continue
        if "medpaper_section_tables" in markers:
            section="Tables";collected.setdefault(section,[])
        pstyle = paragraph.find(W+"pPr/"+W+"pStyle")
        style_id = pstyle.get(W+"val","") if pstyle is not None else ""
        structural = (any(n.startswith("medpaper_section_") for n in markers) if explicit else
                      style_id in {"Heading1","SectionHeading"} if styled else True)
        role = marked_end_matter(normalized, markers, end_titles) if structural else None
        if role and (section != "front" or explicit or styled) and (explicit or section != "Abstract"):
            section = "Abbreviations" if role == "abbr" else DECLARATIONS
            collected.setdefault(section, [])
            if role == "item":
                collected[section].append(text)
            continue
        if structural and normalized in headings and (explicit or section!="Abstract" or
                headings[normalized] in ("Keywords","Introduction")):
            section = headings[normalized]
            collected.setdefault(section, [])
            continue
        if not title and section == "front":
            title = text
        if re.match(r"(?i)^key\s*words?\s*:", text):
            collected["Keywords"] = [re.sub(r"(?i)^key\s*words?\s*:\s*", "", text)]
            section = "Keywords"
            continue
        collected.setdefault(section, []).append(text)
    return title, {key: "\n".join(value) for key, value in collected.items()}, "\n".join(all_text)


def scope_totals(rule, counts, all_visible, rules):
    """Bound an unresolved count without silently choosing the smaller interpretation."""
    include = rule["include_sections"]
    if len(set(include)) != len(include):
        raise ValueError("Duplicate word-count sections")
    main = sum(counts[k] for k in include)
    if rule.get("scope_status","explicit") == "explicit":
        return main, None
    if rule.get("scope_status") != "ambiguous":
        raise ValueError("Word-count scope must be explicit or ambiguous")
    exclude = rule.get("broad_exclude_sections", [])
    if (not isinstance(exclude, list) or len(set(exclude)) != len(exclude)
            or set(include) & set(exclude) or not set(exclude) <= set(counts)):
        raise ValueError("Use only actual, distinct, explicitly excluded sections outside the main scope")
    broad = all_visible - sum(counts[k] for k in exclude)
    if broad < main:
        raise ValueError("Inconsistent word-count scopes")
    cap = rules["main"]
    if (cap["status"] == "required" and cap.get("basis","explicit") == "explicit"
            and cap.get("value") is not None and main <= cap["value"] < broad):
        raise ValueError(f"Word count {main}–{broad} straddles the limit {cap['value']}. Resolve the official scope or portal count before claiming compliance.")
    return main, broad


def administrative_facts(project: Path, requirements, facts):
    from .declarations import items, _fact
    from .studypolicy import CONTEXT, public_source, FIELDS
    from .submissionlayout import declaration_key
    keys = ["authors", "affiliations", "corresponding", "funding", "conflicts", "data_availability"]
    rows = (load(project, CONTEXT).get("research_context", {}).get("sources", [])
            if (project / CONTEXT).is_file() else [])
    if not rows or not all(map(public_source, rows)):
        keys.append("ethics_approval")
    if any(facts.get(k) in (None, "", [], {}) for k in keys):
        raise ValueError("administrative facts are incomplete; collect them together at S21")
    result = {k: facts[k] for k in keys}
    for rule in items(requirements):
        check = rule["check"]
        key = declaration_key(check["field"])
        if rule.get("status") == "required" and key in FIELDS.values():
            result[key] = _fact(facts, check)
    return result


def build_portal(project: Path, *, legacy=False) -> dict:
    from .journalcontext import guard
    guard(project)
    from .journalrules import limits,compare
    requirements,rules = limits(project)
    manifest = load(project, MANIFEST)
    manuscripts = [row for row in manifest.get("items", []) if row.get("role") == "manuscript" and row.get("upload", True) is not False]
    if len(manuscripts) != 1:
        raise ValueError("portal extraction needs exactly one final manuscript DOCX")
    rel, manuscript = _safe_path(project, manuscripts[0]["file"])
    if manuscript.suffix.lower() != ".docx":
        raise ValueError("portal source must be the final DOCX")
    from .journalspec import aliases, load as journal_profile
    section_aliases = {label.casefold(): key for key, label in aliases(journal_profile(project)).items()}
    section_aliases.update(requirements.get("section_aliases", {}))
    title, sections, full_text = docx_sections(manuscript, section_aliases)
    if not title or not sections.get("Abstract"):
        raise ValueError("final manuscript needs a title before an explicit Abstract heading")
    rule = requirements.get("word_count", {})
    include = rule.get("include_sections")
    if not isinstance(include, list) or not include or not rule.get("source"):
        raise ValueError("official word-count scope and source must be set at S20")
    missing = [name for name in include if name not in sections]
    if missing:
        raise ValueError("word-count sections missing from final DOCX: " + ", ".join(missing))
    counts = {name: word_count(text, legacy=legacy) for name, text in sections.items()}
    visible_count = word_count(full_text, legacy=legacy)
    main_words, broad = scope_totals(rule, counts, visible_count, rules)
    abstract_words = counts.get("Abstract", 0)
    actual = {"main": main_words, "abstract": abstract_words}
    if rules["references"]["value"] is not None:
        from .declarations import active
        if active(project, requirements):
            from .benchmarkmetrics import _word_content, _word_counts
            actual["references"] = _word_counts(_word_content(manuscript, project))["main_total"]
    errors = compare(actual, rules)
    if errors:
        raise ValueError("final DOCX: "+"; ".join(errors))
    facts = load(project, AUTHOR_FACTS)
    admin = administrative_facts(project, requirements, facts)
    inputs = {rel: _sha256(manuscript), REQUIREMENTS: _sha256(project / REQUIREMENTS),
              AUTHOR_FACTS: _sha256(project / AUTHOR_FACTS), MANIFEST: _sha256(project / MANIFEST)}
    count_basis = {
        "file": rel, "sha256": inputs[rel], "backend": "medpaper_docx_unicode_v2",
        "units": {name: count_unit(text) for name, text in sections.items()},
        "scope": {"main": list(include), "abstract": ["Abstract"], "all_visible": "Word document body text"},
        "heading_policy": "Section headings excluded from section totals; structured abstract labels included. All-visible includes headings.",
        "use": "Local guideline check and portal preparation. Native Word or portal counts may use different tokenization or scope.",
    }
    payload = {
        "schema_version": 1, "source_hashes": inputs,
        "title": title, "abstract": sections["Abstract"],
        "keywords": [part.strip() for part in re.split(r"[,;\n]", sections.get("Keywords", "")) if part.strip()],
        "article_type": requirements.get("article_type"),
        "word_counts": {"method": "Local DOCX estimate. Hyphenated terms, decimal and comma-grouped numbers count once each. CJK characters count individually. Main section headings excluded, structured abstract labels included.",
                        "main": main_words, "abstract": abstract_words, "all_visible": visible_count,
                        "sections": counts, "included_sections": include, "rule_source": rule["source"],
                        "basis": count_basis},
        "administrative_facts": admin,
        "uploads": [{"role": item["role"], "file": item["file"]} for item in manifest["items"]
                    if item.get("upload", True)],
    }
    if broad is not None:
        payload["word_counts"]["broad_upper_bound"] = broad
        count_basis["scope"]["broad_exclude_sections"] = rule.get("broad_exclude_sections", [])
    if legacy:
        payload["word_counts"]["method"] = _LEGACY_METHOD
        count_basis["backend"] = "medpaper_docx_unicode_v1"
        count_basis.pop("units")
    from .declarations import portal_fields
    extra = portal_fields(requirements, facts)
    if extra:
        payload["portal_declarations"] = extra
    from .journalrules import advisories
    warnings = advisories(actual, rules)
    if warnings:
        payload["advisories"] = warnings
    return payload


_LEGACY_METHOD = ("final DOCX visible-text Unicode words; hyphenated words count as one; "
                  "main section headings excluded; structured abstract subheading text included")


def verify_portal(project: Path) -> list[str]:
    try:
        from .maturity import enabled
        saved = load(project, PORTAL)
        # Existing receipts remain valid when their source-bound values and rule
        # definition still match. New writes include the explicit backend/scope.
        old = saved.get("word_counts", {})
        legacy = old.get("method") == _LEGACY_METHOD and not enabled(project)
        current = build_portal(project, legacy=legacy)
        if legacy and "basis" not in old:
            current["word_counts"].pop("basis", None)
        if saved != current:
            return ["portal fields/counts are stale; rerun tools/manuscript/submission_fields.py"]
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        return [str(exc)]
    return []


def write_portal(project: Path) -> dict:
    payload = build_portal(project)
    atomic_json(project / PORTAL, payload)
    return payload
