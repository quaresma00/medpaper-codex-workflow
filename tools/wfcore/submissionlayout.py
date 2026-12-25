"""Current journal upload organization, derived from one administrative source.

Defaults reflect the user's submission convention, not a claim that every journal uses it.
Only current captured guide evidence may override them. No scientific source is edited.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .packagefreeze import _safe_path, _sha256

AUTHOR_FACTS = "00_input/author_info.json"
TARGET = "08_submission/target_journal.json"
PLAN = "08_submission/integration/artifact_plan.json"


def enabled(project: Path, target=None) -> bool:
    from .state import State, version_tuple
    target = target if target is not None else _load(project, TARGET, {})
    if "submission_layout" in target:
        return True
    state = State(project)
    return bool(target and state.exists() and version_tuple(str(state.load().data.get("engine_pin", "0"))) >= (1, 27, 0))


def _load(project, rel, default=None):
    path = project / rel
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def _evidence(project, settings, key):
    from .journalcontext import current
    from .guides import normalize
    proof = settings.get("evidence", {}).get(key)
    if not isinstance(proof, dict) or proof.get("status") != "required":
        raise ValueError(f"submission_layout.{key}: a nondefault arrangement needs an explicit required guide clause")
    context = current(project)
    try:
        source = context["sources"][proof["source_id"]]
        text = _safe_path(project, source["text"])[1]
        quote = normalize(proof["quote"])
        if (source.get("context_id") != context["context_id"] or _sha256(text) != source["text_sha256"] or
                len(quote) < 20 or quote.casefold() not in normalize(text.read_text(encoding="utf-8")).casefold() or
                len(str(proof.get("locator", "")).strip()) < 3):
            raise ValueError("missing/stale exact guide passage")
    except (KeyError, TypeError) as exc:
        raise ValueError(f"submission_layout.{key}: cite the current captured official guide") from exc
    return proof


def policy(project: Path, target=None) -> dict:
    target = target if target is not None else _load(project, TARGET, {})
    settings = target.get("submission_layout", {})
    if not isinstance(settings, dict):
        raise ValueError("submission_layout must be an object")
    figures = settings.get("figures", "separate")
    figure_legends = settings.get("figure_legends", "end")
    tables = settings.get("tables", "after_references")
    separate = settings.get("separate_title_page", False)
    if figures not in {"separate", "inline"} or figure_legends not in {"end","inline"} or tables not in {"after_references", "inline"} or type(separate) is not bool:
        raise ValueError("Use figures separate/inline, tables after_references/inline and boolean separate_title_page")
    if figures == "inline": _evidence(project, settings, "figures")
    if figure_legends == "inline": _evidence(project, settings, "figure_legends")
    if tables == "inline": _evidence(project, settings, "tables")
    if separate: _evidence(project, settings, "separate_title_page")
    if "title_page_statements" in settings:
        _evidence(project, settings, "title_page_statements")
        _statement_blocks(settings["title_page_statements"])  # validate placement before authors are collected
    filenames = settings.get("supplement_filenames", {})
    if not isinstance(filenames, dict) or any(not isinstance(k, str) or not isinstance(v, str) or Path(v).name != v for k, v in filenames.items()):
        raise ValueError("supplement_filenames must map actual item IDs/roles to safe exact filenames")
    if filenames: _evidence(project, settings, "supplement_filenames")
    from .journalrules import blinded
    anonymous = blinded(project, target)
    return {"figures": figures, "figure_legends":figure_legends, "tables": tables,
            "separate_title_page": anonymous or separate,
            "title_page_statements": settings.get("title_page_statements"),
            "blinded": anonymous, "supplement_filenames": filenames}


_STATEMENT_FIELDS = {
    "funding", "conflicts", "ethics_approval", "consent_to_participate", "consent_for_publication",
    "informed_consent", "data_availability", "code_availability", "author_contributions",
    "acknowledgements", "trial_registration", "prior_presentation", "guarantor", "final_approval",
}


def statements_source(project, role, settings):
    if (settings and settings.get("title_page_statements") and
            (role == "title_page" or (role == "manuscript" and not settings["separate_title_page"]))):
        return project / "08_submission/integration/statements.md"
    return None


def declaration_key(key):
    return "informed_consent" if key == "consent_to_participate" else key


def _declaration_labels(key, label):
    aliases = {"conflicts": ["Conflicts of interest", "Conflict of interest", "Competing interests"],
               "informed_consent": ["Consent to participate", "Informed consent"],
               "ethics_approval": ["Ethical approval", "Ethics statement", "Ethics"],
               "funding": ["Funding sources", "Funding statement", "Financial support"],
               "acknowledgements": ["Acknowledgments"], "data_availability": ["Data availability statement"]}
    return {name.strip().rstrip(":").strip().casefold() for name in [key.replace("_", " "), label, *aliases.get(declaration_key(key), [])]}


def same_statement(key, actual, value):
    if " ".join(actual.split()) == " ".join(value.split()):
        return True
    from .presentationevidence import _absent
    return key == "conflicts" and _absent(actual) and _absent(value)


def _matched_statement(text, key, label, value):
    """Only reuse an unambiguous section with the actual approved wording."""
    labels = _declaration_labels(key, label)
    matches = []
    sections = list(re.finditer(r"(?m)^#{1,6}[ \t]+(.+?)[ \t]*$", text))
    for index, heading in enumerate(sections):
        if heading[1].strip().rstrip(":").casefold() in labels:
            end = sections[index+1].start() if index+1 < len(sections) else len(text)
            matches.append(text[heading.end():end].strip())
    for row in re.finditer(r"(?m)^[ \t]*(?:\*\*)?([^:\n*]+?)(?:\*\*)?:(?:\*\*)?[ \t]*(.+)$", text):
        if row[1].strip().casefold() in labels: matches.append(row[2].strip())
    if not matches: return value
    if len(matches) != 1 or not same_statement(key, matches[0], value):
        raise ValueError(f"{key}: duplicate or conflicting declarations in statements.md and author_info.json")
    return matches[0]


def _statement_blocks(spec, facts=None, statements="", *, inline=False):
    """The journal selects and orders fields. Only confirmed S21 facts supply their text."""
    if not isinstance(spec, dict) or set(spec) - {"heading", "fields"}:
        raise ValueError("title_page_statements needs fields and an optional section heading")
    heading, fields = spec.get("heading", ""), spec.get("fields")
    if not isinstance(heading, str) or not isinstance(fields, list) or not fields:
        raise ValueError("title_page_statements needs an ordered nonempty field list")
    heading = heading.strip()
    blocks = [(heading, True)] if heading else []
    seen, labels = set(), set()
    for item in fields:
        if not isinstance(item, dict) or set(item) != {"field", "label"}:
            raise ValueError("Use only a field key and its journal label, never a second declaration value")
        key, label = item["field"], item["label"]
        if not isinstance(key, str) or key not in _STATEMENT_FIELDS or declaration_key(key) in seen:
            raise ValueError("Duplicate or unknown title-page declaration field")
        if not isinstance(label, str) or not (label := label.strip().rstrip(":").strip()) or label.casefold() in labels:
            raise ValueError("Title-page declarations require distinct nonempty labels")
        seen.add(declaration_key(key))
        labels.add(label.casefold())
        if facts is None:
            continue
        from .declarations import _fact
        try:
            value = _fact(facts, item)
        except ValueError as exc:
            raise ValueError(f"Missing confirmed title-page text for author_info.json field {key}: {exc}") from exc
        if statements: value = _matched_statement(statements, key, label, value)
        if heading and not inline:
            blocks.extend([(label, True), (value, False)])
        else:
            blocks.append((f"{label}: {value}", False))
    return blocks


def _admin_blocks(project: Path, role, settings):
    facts = _load(project, AUTHOR_FACTS)
    if not isinstance(facts, dict): raise ValueError("Actual author_info.json is required before submission builds")
    authors, affiliations, corresponding = facts.get("authors"), facts.get("affiliations"), facts.get("corresponding")
    if not isinstance(authors, list) or not authors or not affiliations or not isinstance(corresponding, dict):
        raise ValueError("Complete ordered authors, affiliations and corresponding-author facts at S21")
    names, orcids, author_names = [], [], set()
    for author in authors:
        if not isinstance(author, dict): raise ValueError("Each author needs actual name and affiliation links in author_info.json")
        name = str(author.get("name") or author.get("full_name") or "").strip()
        if not name: raise ValueError("Author name missing")
        links = author.get("affiliations", author.get("affiliation_ids", []))
        if isinstance(links, (str, int)): links = [links]
        if not isinstance(links, list) or not links: raise ValueError(f"{name}: actual affiliation links required")
        author_names.add(" ".join(name.casefold().split()))
        degrees = author.get("degrees") or author.get("degree") or []
        if isinstance(degrees, str): degrees = [degrees]
        if not isinstance(degrees, list) or any(not isinstance(d, str) or not d.strip() for d in degrees):
            raise ValueError("Author degrees must be supplied text or an ordered list of qualifications")
        names.append(", ".join([name, *(d.strip() for d in degrees)]) + " (" + ", ".join(map(str, links)) + ")")
        orcid = str(author.get("orcid") or author.get("ORCID") or "").strip()
        if orcid:
            orcid = re.sub(r"^https?://orcid\.org/", "", orcid)
            if not re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", orcid): raise ValueError(f"{name}: invalid ORCID format")
            orcids.append(f"{name}: {orcid}")
    lines = [", ".join(names)]
    if isinstance(affiliations, dict):
        rows = [(key, value) for key, value in affiliations.items()]
    elif isinstance(affiliations, list):
        rows = [(row.get("id", str(i + 1)), row) if isinstance(row, dict) else (str(i + 1), row)
                for i, row in enumerate(affiliations)]
    else: raise ValueError("affiliations must be an ordered list or ID mapping")
    ids = set()
    for key, row in rows:
        if str(key) in ids: raise ValueError("Duplicate author affiliation ID")
        ids.add(str(key))
        if isinstance(row, dict):
            value = row.get("name") or row.get("text") or row.get("affiliation")
            if not value: value = ", ".join(str(row[k]) for k in ("department", "institution", "city", "country") if row.get(k))
        else: value = str(row)
        if not str(value).strip(): raise ValueError("Empty author affiliation")
        lines.append(str(key) + ". " + str(value))
    for author in authors:
        links = author.get("affiliations", author.get("affiliation_ids", []))
        if isinstance(links, (str, int)): links = [links]
        if any(str(link) not in ids for link in links): raise ValueError("Author links to an unknown affiliation ID")
    name = str(corresponding.get("name") or corresponding.get("full_name") or "").strip()
    email = str(corresponding.get("email") or "").strip()
    if not name or not email or "@" not in email: raise ValueError("Actual corresponding-author name and email required")
    if " ".join(name.casefold().split()) not in author_names:
        raise ValueError("Corresponding author does not match the ordered author list")
    contact = [name, *dict.fromkeys(str(corresponding[k]).strip() for k in ("address", "phone", "telephone", "tel")
                                     if corresponding.get(k)), email]
    lines.append("Correspondence: " + "; ".join(contact))
    if orcids: lines.append("ORCID: " + "; ".join(orcids))
    extra=facts.get("title_page_fields",{})
    if not isinstance(extra,dict): raise ValueError("title_page_fields must be a map of actual required administrative fields")
    reference_labels = []
    for label,value in extra.items():
        if not isinstance(label,str) or not label.rstrip(":").strip() or type(value) not in (str,int,float) or not str(value).strip():
            raise ValueError("Title-page extra fields need actual labels/values")
        if re.fullmatch(r"(?:number\s+of\s+references|reference\s+count|references)", label.rstrip(":").strip(), re.I):
            reference_labels.append(label.rstrip(":").strip())
            continue
        lines.append(label.rstrip(":")+": "+str(value))
    # Retain the already-supported optional reference-count field, deriving it from
    # actual citations rather than the candidate library or a second hand-entered count.
    title_source=project/"08_submission/integration/title_page.md"
    from .checks.refs import declared_reference_counts, journal_reference_count
    declared = declared_reference_counts(title_source.read_text(encoding="utf-8")) if title_source.is_file() else []
    if len(declared) > 1 or len(reference_labels) > 1: raise ValueError("Duplicate title-page reference count")
    if declared or reference_labels:
        manuscript = (project/"08_submission/integration/full_manuscript.md").read_text(encoding="utf-8")
        lines.append((reference_labels or ["Number of references"])[0] + ": " + str(journal_reference_count(project, manuscript)))
    blocks = [(line, False) for line in lines]
    source = statements_source(project, role, settings)
    if source:
        spec = settings["title_page_statements"]
        reserved = {label for item in spec["fields"] for label in _declaration_labels(item["field"], item["label"])}
        if any(label.strip().rstrip(":").strip().casefold() in reserved for label in extra):
            raise ValueError("Do not duplicate a selected declaration in title_page_fields")
        from .declarations import active
        inline = active(project, _load(project, "08_submission/submission_requirements.json", {}))
        blocks.extend(_statement_blocks(spec, facts, source.read_text(encoding="utf-8") if source.is_file() else "",
                                        inline=inline))
    return [(re.sub(r"\s+", " ", line).strip(), heading) for line, heading in blocks]


def admin_lines(project: Path, role="manuscript") -> list[str]:
    settings = policy(project)
    if role == "manuscript" and settings["blinded"]: return []
    return [line for line, _ in _admin_blocks(project, role, settings)]


def manuscript_title(project):
    path = project/"08_submission/integration/full_manuscript.md"
    if not path.is_file(): raise ValueError("Current integration manuscript is required as the single title source")
    match=re.search(r"^#\s+(.+?)\s*$",path.read_text(encoding="utf-8"),re.M)
    if not match: raise ValueError("Current integration manuscript has no selected title")
    return match[1].strip()


def main_plan(project):
    plan = _load(project, PLAN)
    return plan if isinstance(plan, dict) else _load(project, "01_protocol/artifact_plan.json", {})


def table_entries(project):
    from openpyxl import load_workbook
    result, inputs = [], []
    plan_path = project / (PLAN if (project / PLAN).is_file() else "01_protocol/artifact_plan.json")
    if plan_path.is_file(): inputs.append(plan_path)
    for item in main_plan(project).get("main_tables", []):
        rel, path = _safe_path(project, item.get("file", ""))
        if path.suffix.lower() != ".xlsx" or not path.is_file(): raise ValueError("Each main table needs its actual XLSX source")
        sheet = item.get("sheet")
        if not sheet:
            book = load_workbook(path, read_only=True)
            try:
                if len(book.sheetnames) != 1: raise ValueError("Main table has multiple sheets; declare the actual sheet/range in --tables-json")
                sheet = book.sheetnames[0]
            finally: book.close()
        result.append({**{k: item[k] for k in ("id", "orientation", "header_start", "header_end", "body_end", "columns", "caption", "anchor") if k in item},
                       "file": rel, "sheet": sheet})
        inputs.append(path)
    return result, inputs


def _insert_before(parent, elements, anchor):
    for element in elements:
        parent.remove(element)
        anchor.addprevious(element)


def apply_front(doc, project, role, settings):
    if role not in {"manuscript", "title_page"}: return
    if role == "title_page" and not settings["separate_title_page"]:
        raise ValueError("No separate title-page upload is requested; author details belong at the start of the nonblinded manuscript")
    if role == "manuscript" and settings["blinded"]: return
    paragraphs = [p for p in doc.paragraphs if p.text.strip()]
    if not paragraphs: raise ValueError("Submission source has no title")
    title = paragraphs[0]
    if role == "title_page":
        title.text=manuscript_title(project)
        # Derived title-page prose is never another source of author identities.
        body = doc.element.body
        for node in list(body):
            if node is not title._p and node.tag.rsplit("}", 1)[-1] != "sectPr": body.remove(node)
    after = title._p
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    labels = {x["label"].strip().rstrip(":") for x in (settings.get("title_page_statements") or {}).get("fields", [])}
    for index, (line, heading) in enumerate(_admin_blocks(project, role, settings)):
        if not heading and line.partition(":")[0] in labels and ": " in line:
            label, _, detail = line.partition(": ")
            p = doc.add_paragraph()
            p.add_run(label + ": ").bold = True
            p.add_run(detail)
        else:
            p = doc.add_paragraph(line, style="Heading 2" if heading else None)
        marker=OxmlElement("w:bookmarkStart");marker.set(qn("w:id"),str(50000+index));marker.set(qn("w:name"),f"medpaper_admin_{index}")
        p._p.insert(0,marker)
        end=OxmlElement("w:bookmarkEnd");end.set(qn("w:id"),str(50000+index));p._p.append(end)
        after.addnext(p._p); after = p._p
    if role == "manuscript":
        # A real page break (not Shift+Enter or paragraph pageBreakBefore) keeps the
        # complete author information before the abstract without tiny fonts/truncation.
        p = doc.add_paragraph(); p.add_run().add_break(__import__("docx.enum.text", fromlist=["WD_BREAK"]).WD_BREAK.PAGE)
        after.addnext(p._p)


def declaration_hierarchy(doc, target, role):
    """Preserve a flat Word outline, but distinguish declaration subheads from the parent."""
    if role not in {"manuscript", "statements", "declarations"}:
        return
    from .journalspec import aliases
    parent = "Declarations and Statements"
    labels = {n.casefold() for n in (parent, "Declarations", "Statements and Declarations",
                                     "Acknowledgments", "Acknowledgements", aliases(target).get(parent, parent))}
    inside = False
    pending, parent_pending = "", False
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = paragraph.style.name if paragraph.style else ""
        if style == "Heading 1":
            if pending:
                raise ValueError(f"Empty declaration heading: {pending}")
            inside = text.casefold() in labels
            pending = text if inside else ""
            parent_pending = inside
        elif inside and re.fullmatch(r"Heading [2-9]", style):
            if pending and not parent_pending:
                raise ValueError(f"Empty declaration subheading: {pending}")
            if pending and text.casefold() == pending.casefold():
                raise ValueError(f"Repeated declaration heading: {text}")
            pending = text
            parent_pending = False
            paragraph.style = "Normal"
            for run in paragraph.runs:
                run.bold = True
                run.italic = True
        elif inside:
            pending = ""
    if pending:
        raise ValueError(f"Empty declaration heading: {pending}")


def section_heading(doc, label):
    """Locate a real body heading before or after the hierarchy is flattened."""
    from docx.oxml.ns import qn
    for p in doc.paragraphs:
        if p.text.strip().casefold() != label.casefold():
            continue
        if (p.style is not None and p.style.style_id == "Heading1") or any(
            node.get(qn("w:name"), "").startswith("medpaper_section_")
            for node in p._p.iter(qn("w:bookmarkStart"))
        ):
            return p._p
    return None


def _section_layout(heading):
    # In OOXML the *following* section's type determines how it begins.
    from docx.oxml.ns import qn
    node = heading
    while node is not None:
        if node.tag == qn("w:sectPr"):
            return node
        props = node.find(qn("w:pPr") + "/" + qn("w:sectPr"))
        if props is not None:
            return props
        node = node.getnext()
    return None


def starts_new_page(heading):
    """Inspect only the gap after the last visible content, never an earlier page."""
    from docx.oxml.ns import qn
    visible = {qn("w:drawing"), qn("w:pict"), qn("w:object")}
    def content(node):
        return node.tag in visible or (node.tag == qn("w:t") and (node.text or "").strip())
    def page(node):
        return node.tag == qn("w:br") and node.get(qn("w:type")) == "page"
    for node in heading.iter():
        if content(node): break
        if page(node): return True
    for block in heading.itersiblings(preceding=True):
        if block.tag in {qn("w:bookmarkStart"), qn("w:bookmarkEnd"), qn("w:proofErr")}:
            continue
        if block.tag != qn("w:p"): return False
        if block.find(qn("w:pPr") + "/" + qn("w:sectPr")) is not None:
            layout = _section_layout(heading)
            kind = layout.find(qn("w:type")) if layout is not None else None
            if layout is not None and (kind is None or kind.get(qn("w:val")) in {"nextPage", "oddPage", "evenPage"}):
                return True
        for node in reversed(list(block.iter())):
            if content(node): return False
            if page(node): return True
    return True


def ensure_legend_page(doc, labels):
    """One break for end legends, including a manuscript with no main tables."""
    from docx.enum.text import WD_BREAK
    heading = section_heading(doc, labels.get("Figure legends", "Figure legends"))
    if heading is not None and not starts_new_page(heading):
        boundary = doc.add_paragraph()
        boundary.add_run().add_break(WD_BREAK.PAGE)
        heading.addprevious(boundary._p)


def place_tables(doc, project, entries, style, settings):
    from .wordtables import append_tables
    from docx.oxml.ns import qn
    body = doc.element.body
    if settings["tables"] == "after_references":
        legend = section_heading(doc, "Figure legends")
        if legend is None: raise ValueError("Main tables need the final Figure legends boundary")
        before = set(body)
        append_tables(doc, project, entries, style)
        from docx.enum.section import WD_SECTION_START
        from .wordtables import _geometry
        if settings["figure_legends"]=="end":
            final=doc.add_section(WD_SECTION_START.NEW_PAGE)
            _geometry(final,"portrait",style)
        added = [node for node in body if node not in before and node.tag != qn("w:sectPr")]
        _insert_before(body, added, legend)
        # Invisible section identity stops reference/word counts before table captions.
        # A visible generic "Tables" heading is unnecessary to read these medical tables.
        caption = next((node for node in added if node.tag == qn("w:p") and any(
            mark.get(qn("w:name"), "").startswith("medpaper_table_")
            for mark in node.iter(qn("w:bookmarkStart"))
        )), None)
        if caption is None: raise ValueError("Actual main-table caption boundary missing")
        marker=__import__("docx.oxml",fromlist=["OxmlElement"]).OxmlElement("w:bookmarkStart")
        marker.set(qn("w:id"),"59000");marker.set(qn("w:name"),"medpaper_section_tables")
        caption.insert(0,marker)
        end=__import__("docx.oxml",fromlist=["OxmlElement"]).OxmlElement("w:bookmarkEnd");end.set(qn("w:id"),"59000");caption.append(end)
    else:
        tails={}
        for entry in entries:
            anchor_text = entry.get("anchor")
            matches = [p for p in doc.paragraphs if anchor_text and p.text.strip() == anchor_text]
            if len(matches) != 1: raise ValueError("Inline tables need one exact prose anchor per table in --tables-json")
            anchor = matches[0]._p
            before = set(body); count=len(doc.sections)
            append_tables(doc, project, [entry], style,inline=True)
            from docx.enum.section import WD_SECTION_START
            from .wordtables import _geometry
            if len(doc.sections)>count:
                final=doc.add_section(WD_SECTION_START.CONTINUOUS);_geometry(final,"portrait",style)
            added = [node for node in body if node not in before and node.tag != qn("w:sectPr")]
            # A required orientation change may still paginate in Word, but a
            # journal's inline table rule must not force empty next-page sections.
            for node in added:
                for props in node.iter(qn("w:sectPr")):
                    from docx.oxml import OxmlElement
                    kind=props.find(qn("w:type"))
                    if kind is None:kind=OxmlElement("w:type");props.append(kind)
                    kind.set(qn("w:val"),"continuous")
            after = tails.get(anchor,anchor)
            for node in added:
                body.remove(node); after.addnext(node); after = node
            tails[anchor]=after


def place_figures(doc, project, settings,style):
    if settings["figures"] != "inline": return []
    from docx.shared import Inches
    inputs, tails = [], {}
    for entry in main_plan(project).get("main_figures", []):
        rel, path = _safe_path(project, entry.get("file", ""))
        anchor_text = entry.get("anchor")
        matches = [p for p in doc.paragraphs if anchor_text and p.text.strip() == anchor_text]
        if len(matches) != 1: raise ValueError("Inline figures need one exact prose anchor per figure in the journal artifact plan")
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}: raise ValueError("Inline Word figure needs the actual raster preview; retain its separate publication master")
        width = (8.5 if str(style["paper_size"]).upper()=="LETTER" else 8.2677)-2*float(style["margins_in"])
        p = doc.add_paragraph(); p.add_run().add_picture(str(path), width=Inches(width))
        anchor = matches[0]._p
        tails.get(anchor, anchor).addnext(p._p)
        tails[anchor] = p._p
        inputs.append(path)
    return inputs


def _inline_images(doc, project, plan):
    """Read actual ordered image relationships, including a Word file returned by its author."""
    import hashlib
    from docx.oxml.ns import qn
    drawings = [(p, blip) for p in doc.paragraphs for blip in p._p.iter(qn("a:blip"))]
    expected = plan.get("main_figures", [])
    if len(drawings) != len(expected):
        raise ValueError("Inline image count differs from the current journal plan")
    placed = {}
    for entry, (paragraph, blip) in zip(expected, drawings):
        part = doc.part.related_parts.get(blip.get(qn("r:embed")))
        source = _safe_path(project, entry["file"])[1]
        if (part is None or not part.content_type.startswith("image/") or not source.is_file()
                or hashlib.sha256(part.blob).hexdigest().upper() != _sha256(source)):
            raise ValueError(f"{entry['id']}: wrong, missing or reordered inline image")
        placed[entry["id"].casefold()] = paragraph._p
    return placed


def place_legends(doc,project,settings):
    """Move captions, not image files; explicit caption instructions are independent."""
    if settings["figure_legends"]!="inline": return
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    paragraphs=list(doc.paragraphs)
    heading=section_heading(doc, "Figure legends")
    start=next((i for i,p in enumerate(paragraphs) if p._p is heading),None)
    if start is None: raise ValueError("Canonical Figure legends source is missing")
    blocks=[];current=None
    for p in paragraphs[start+1:]:
        match=re.match(r"^(Figure\s+S?\d+)\.?\s*(.*)$",p.text.strip(),re.I)
        if match:
            current={"id":re.sub(r"\s+"," ",match[1]),"paragraphs":[]};blocks.append(current)
        if current: current["paragraphs"].append(p)
        elif p.text.strip(): raise ValueError("Cannot identify actual figure caption boundary")
    if not blocks: raise ValueError("No actual figure captions to place")
    plan=main_plan(project)
    entries={e["id"].casefold():e for group in ("main_figures","supp_figures") for e in plan.get(group,[])}
    images = _inline_images(doc, project, plan) if settings["figures"] == "inline" else {}
    tails={}
    for index,block in enumerate(blocks):
        entry=entries.get(block["id"].casefold())
        if entry is None: raise ValueError("Inline caption has no corresponding actual planned figure")
        anchor=entry.get("legend_anchor")
        candidates=[p for p in paragraphs[:start] if anchor and p.text.strip()==anchor]
        if len(candidates)!=1: raise ValueError("Inline captions need one exact first-citation paragraph as legend_anchor in the journal artifact plan")
        # Each caption paragraph is tagged structurally; no hidden/white text or
        # machine tokens are inserted into the actual manuscript's visible content.
        anchor_node=candidates[0]._p
        if block["id"].casefold() in images:
            if entry.get("anchor") != anchor:
                raise ValueError(f"{block['id']}: use the same first-citation anchor for an inline image and its caption")
            anchor_node = images[block["id"].casefold()]
        after=tails.get(anchor_node,anchor_node)
        for j,p in enumerate(block["paragraphs"]):
            marker=OxmlElement("w:bookmarkStart");marker.set(qn("w:id"),str(60000+index*100+j))
            marker.set(qn("w:name"),f"medpaper_caption_{index}_{j}")
            p._p.insert(0,marker)
            end=OxmlElement("w:bookmarkEnd");end.set(qn("w:id"),str(60000+index*100+j));p._p.append(end)
            after.addnext(p._p);after=p._p
        tails[anchor_node]=after
    paragraphs[start]._p.getparent().remove(paragraphs[start]._p)


def inline_legends(project):
    return enabled(project) and policy(project)["figure_legends"]=="inline"


def caption_problems(doc,expected,cap=None):
    from docx.oxml.ns import qn
    blocks=[];current=[];problems=[]
    paired = bool(len(doc.inline_shapes))
    for p in doc.paragraphs:
        markers=[n.get(qn("w:name"),"") for n in p._p.iter(qn("w:bookmarkStart"))]
        marker=next((m for m in markers if m.startswith("medpaper_caption_")),None)
        if not marker: continue
        if marker.endswith("_0"):
            if current: blocks.append(current)
            current=[]
            if paired and re.match(r"^(?:Figure|Fig\.)\s+\d+\b", p.text.strip(), re.I):
                previous = p._p.getprevious()
                if previous is None or len(list(previous.iter(qn("a:blip")))) != 1:
                    problems.append("Each inline main caption must immediately follow its own figure")
        current.append(p.text.strip())
    if current: blocks.append(current)
    ids=[]
    for block in blocks:
        match=re.match(r"^(?:Figure|Fig\.)\s+(S?\d+)\b",block[0],re.I)
        if not match: problems.append("Inline caption lacks a figure identifier");continue
        ids.append("figure " + match[1].casefold())
        content=" ".join(block)
        if len(content)<40: problems.append("Inline figure caption lacks sufficient decoding text")
        if cap is not None and len(re.findall(r"\b[A-Za-z][A-Za-z0-9'-]*\b",content))>cap:
            problems.append("Inline figure caption exceeds the actual journal word limit")
    wanted=[re.sub(r"\s+"," ",x).casefold() for x in expected]
    def by_series(values):
        return ([x for x in values if not x.startswith("figure s")],
                [x for x in values if x.startswith("figure s")])
    if by_series(ids) != by_series(wanted):
        problems.append("Inline caption inventory or reading order differs from planned figure identifiers")
    return problems


def docx_problems(path, project, role):
    if not enabled(project): return []
    from docx import Document
    from docx.oxml.ns import qn
    doc = Document(path); settings = policy(project); problems = []
    if role in {"manuscript", "title_page"}:
        texts = [p.text.strip() for p in doc.paragraphs]
        from .journalspec import aliases, load as journal_profile
        labels=aliases(journal_profile(project))
        if role == "title_page" and not settings["separate_title_page"]: problems.append("unexpected separate title-page upload")
        if role == "title_page" or not settings["blinded"]:
            try:
                expected = [line for line, _ in _admin_blocks(project, role, settings)]
                front = [t for t in texts if t]
                if role == "manuscript":
                    front = front[:next((i for i, t in enumerate(front) if t.casefold() == labels.get("Abstract","Abstract").casefold()),len(front))]
                if (front[1:1+len(expected)] != expected or
                        (role == "title_page" and len(front) != 1+len(expected)) or
                        any(t in expected for t in front[1+len(expected):])):
                    problems.append("author information or required title-page statements differ from the ordered author_info.json source")
            except (OSError, ValueError) as exc: problems.append(str(exc))
        if role == "manuscript":
            if settings["figures"] == "separate" and doc.inline_shapes: problems.append("figures are embedded although the current guide does not require inline figures")
            if settings["figures"] == "inline":
                try:
                    _inline_images(doc, project, main_plan(project))
                except (OSError, ValueError, KeyError) as exc:
                    problems.append(str(exc))
            body = list(doc.element.body)
            refs_p = section_heading(doc, labels.get("References","References"))
            legend_p = section_heading(doc, labels.get("Figure legends","Figure legends"))
            references=body.index(refs_p) if refs_p is not None else None
            legends=body.index(legend_p) if legend_p is not None else None
            if settings["tables"] == "after_references":
                tables=[i for i,n in enumerate(body) if n.tag==qn("w:tbl")]
                end=legends if settings["figure_legends"]=="end" else len(body)
                if tables and (references is None or end is None or any(not references<i<end for i in tables)):
                    problems.append("main tables must follow References and precede final Figure legends")
            expected_ids = [str(e.get("id")) for e in main_plan(project).get("main_tables", [])]
            actual_ids = []
            for table in doc.tables:
                label = table._tbl.tblPr.find(qn("w:tblCaption"))
                if label is None or not label.get(qn("w:val"), "").startswith("medpaper-threeline:"):
                    continue
                table_id = label.get(qn("w:val")).removeprefix("medpaper-threeline:")
                actual_ids.append(table_id)
                if settings["tables"] == "after_references":
                    caption = next((node for node in table._tbl.itersiblings(preceding=True)
                                    if node.tag in {qn("w:p"), qn("w:tbl")}), None)
                    if caption is None or caption.tag != qn("w:p") or not starts_new_page(caption):
                        problems.append(f"{table_id}: each main table and its caption must start on a fresh page")
            if sorted(expected_ids) != sorted(actual_ids):
                problems.append("main table inventory differs from the current journal artifact plan")
    return problems


def supplemental_name(sequence, description, suffix):
    if type(sequence) is not int or sequence < 1: raise ValueError("Positive supplemental sequence required")
    description = re.sub(r"[^A-Za-z0-9]+", "_", description).strip("_")
    if not description or not re.search(r"[A-Za-z]", description): raise ValueError("A meaningful supplemental description is required")
    return f"Supplemental_File_{sequence}_{description}.{suffix.lstrip('.')}"


def _supplement(item):
    return bool(str(item.get("role", "")).startswith(("supplement", "supp_")) or item.get("supplemental") is True or
                re.search(r"\b(?:Figure|Table)\s+S\d+", str(item.get("id", item.get("artifact_id",""))), re.I) or
                any(str(p).startswith("04_tables/supplementary/") for p in item.get("source_files",[])) or
                Path(str(item.get("file",""))).name.startswith("Supplemental_File_"))


def manifest_problems(project, manifest):
    if not enabled(project): return []
    settings=policy(project); items=[i for i in manifest.get("items",[]) if i.get("upload",True) is not False]
    problems=[]
    manuscripts=[i for i in items if i.get("role")=="manuscript"]
    if manuscripts:
        from .figureuploads import check_destinations
        problems.extend(check_destinations(project, items, manuscripts[0]))
        titlepages=[i for i in items if i.get("role")=="title_page"]
        if len(titlepages)!=(1 if settings["separate_title_page"] else 0): problems.append("title-page upload count differs from current blinding/explicit guide requirement")
        if len(manuscripts)==1 and len(titlepages)==1:
            from docx import Document
            main_path=_safe_path(project,manuscripts[0]["file"])[1]
            page_path=_safe_path(project,titlepages[0]["file"])[1]
            if main_path.is_file() and page_path.is_file():
                main_title=next((p.text.strip() for p in Document(main_path).paragraphs if p.text.strip()),"")
                page_title=next((p.text.strip() for p in Document(page_path).paragraphs if p.text.strip()),"")
                if main_title!=page_title: problems.append("main manuscript and separate title page have different titles")
        expected_figures={str(i.get("id")) for i in main_plan(project).get("main_figures",[])}
        uploaded={str(i.get("id",i.get("artifact_id"))) for i in items if i.get("role") in {"figure","main_figure"}}
        if settings["figures"]=="separate" and not expected_figures<=uploaded:
            problems.append("separate main figure upload missing; declare each actual planned figure ID in manifest")
    numbers=[]
    for item in items:
        if not _supplement(item): continue
        name=Path(item.get("file","")).name; key=item.get("id") or item.get("role")
        mandated=settings["supplement_filenames"].get(key)
        if mandated:
            if name!=mandated: problems.append(f"{name}: filename differs from explicit guide requirement")
            continue
        match=re.fullmatch(r"Supplemental_File_([1-9]\d*)_([A-Za-z][A-Za-z0-9_]+)\.[A-Za-z0-9]+",name)
        if not match: problems.append(f"{name}: use numbered descriptive Supplemental_File_<n>_<description> naming")
        else: numbers.append(int(match[1]))
    if len(numbers)!=len(set(numbers)) or (numbers and sorted(numbers)!=list(range(1,len(numbers)+1))):
        problems.append("supplemental file sequence must be unique and consecutive")
    return problems


def required_roles(project):
    requirements=_load(project,"08_submission/submission_requirements.json",{})
    if not enabled(project): return requirements.get("required_upload_roles",["manuscript","title_page","cover_letter"])
    settings=policy(project)
    roles=requirements.get("required_upload_roles",["manuscript","cover_letter"])
    if "title_page" in roles and not settings["separate_title_page"]:
        raise ValueError("A separate title-page upload needs actual blinding or an explicit current-guide layout requirement")
    return list(dict.fromkeys([*roles,*(["title_page"] if settings["separate_title_page"] else [])]))
