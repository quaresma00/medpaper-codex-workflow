"""Route journal legends and bind each combined Word supplement to its actual images."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from .manuscript_scope import chapters
from .packagefreeze import _safe_path, _sha256
from .submissionlayout import PLAN, main_plan

_ENTRY = re.compile(r"^#{2,6}[ \t]+(?:Figure|Fig\.)[ \t]+(S?\d+)\b", re.M | re.I)
_LABEL = re.compile(r"^(?:Figure|Fig\.)\s+(S?\d+)\b", re.I)


def select_markdown(text, scope, *, supplement=False):
    """Project only the final legend chapter, never prose mentions or the scientific source."""
    sections = chapters(text)
    legends = [s for s in sections if s[0] in {"figure legends", "supplementary figure legends"}]
    if len(legends) != 1 or legends[0] != sections[-1]:
        raise ValueError("Expected one final Figure legends chapter with numbered subheadings")
    _, start, content, end = legends[0]
    body = text[content:end]
    entries = list(_ENTRY.finditer(body))
    if not entries or body[:entries[0].start()].strip():
        raise ValueError("Identify each legend by its own Figure N or Figure SN subheading")
    blocks = []
    seen = set()
    for i, match in enumerate(entries):
        label = match[1].upper()
        if label in seen:
            raise ValueError(f"Duplicate figure legend: Figure {label}")
        seen.add(label)
        block = body[match.start():entries[i+1].start() if i+1 < len(entries) else len(body)]
        if re.search(r"(?m)^#{1,6}[ \t]", block.split("\n", 1)[-1] if "\n" in block else ""):
            raise ValueError(f"Unrecognized heading inside Figure {label} legend")
        if label.startswith("S") == (scope == "supp"):
            blocks.append(block.strip())
    if not blocks:
        raise ValueError(f"No {scope} legends in this source; check the actual journal inventory")
    prefix = "# Supplementary Figures\n\n" if supplement else text[:start] + "# Figure legends\n\n"
    return prefix + "\n\n".join(blocks) + "\n"


def images(project: Path):
    """Use only the current journal ordering and the actual registered display files."""
    plan = project / PLAN
    if not plan.is_file():
        raise ValueError("Combined supplementary figures require the journal integration plan")
    result = {}
    for entry in main_plan(project).get("supp_figures", []):
        label = str(entry.get("id", "")).strip()
        match = _LABEL.fullmatch(label)
        if not match or not match[1].upper().startswith("S") or match[1].upper() in result:
            raise ValueError(f"Invalid or duplicate planned supplementary figure: {label}")
        _, path = _safe_path(project, entry.get("file", ""))
        if not path.is_file() or path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}:
            raise ValueError(f"{label}: missing the planned raster image for Word")
        result[match[1].upper()] = path
    if not result:
        raise ValueError("No supplementary figures in the selected journal plan")
    return result


def embed(doc, sources, style):
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.shared import Inches
    from PIL import Image

    width, height = (8.5, 11) if str(style["paper_size"]).upper() == "LETTER" else (8.2677, 11.6929)
    margin = float(style["margins_in"])
    labels = []
    for paragraph in list(doc.paragraphs):
        match = _LABEL.match(paragraph.text.strip())
        if not match or not re.fullmatch(r"Heading [2-6]", paragraph.style.name):
            continue
        label = match[1].upper()
        if label not in sources or label in labels:
            raise ValueError(f"Unplanned or duplicate supplementary legend: Figure {label}")
        path = sources[label]
        with Image.open(path) as image:
            w, h = image.size
        image_line = paragraph.insert_paragraph_before()
        if labels:
            image_line.add_run().add_break(WD_BREAK.PAGE)
        image_line.alignment = WD_ALIGN_PARAGRAPH.CENTER
        available = min(width - 2*margin, (height - 2*margin)*0.63*w/h)
        image_line.add_run().add_picture(str(path), width=Inches(available))
        labels.append(label)
    if labels != list(sources):
        raise ValueError("Supplementary figure order or coverage differs from the journal plan")


def check_pairs(path, project, cap=None):
    """Inspect drawing relationships in reading order. Counting media misses swapped pictures."""
    from docx import Document
    from docx.oxml.ns import qn
    from .qualitylimits import legend_limit

    sources = images(project)
    document = Document(path)
    problems, found, pending = [], [], []
    captions = {}
    current = None
    for paragraph in document.paragraphs:
        for blip in paragraph._p.iter(qn("a:blip")):
            rid = blip.get(qn("r:embed"))
            part = document.part.related_parts.get(rid)
            if not part or not part.content_type.startswith("image/"):
                return ["Supplementary figure has a missing or external image"]
            pending.append(hashlib.sha256(part.blob).hexdigest().upper())
        text = paragraph.text.strip()
        if not text:
            continue
        match = _LABEL.match(text) if paragraph.style.style_id == "SectionHeading" else None
        if match:
            current = match[1].upper()
            found.append(current)
            if current not in sources or pending != [_sha256(sources[current])]:
                problems.append(f"Figure {current}: embedded image does not match its planned source and legend")
            captions[current] = [text[match.end():].lstrip(" .:")]
            pending = []
        elif current:
            captions[current].append(text)
    if pending or found != list(sources) or len(document.inline_shapes) != len(sources):
        problems.append("Supplementary image/legend inventory or order differs from the journal plan")
    cap = cap if cap is not None else legend_limit(project)
    for label, lines in captions.items():
        body = " ".join(lines).strip()
        if len(body) < 40 or _LABEL.match(body):
            problems.append(f"Figure {label}: missing, repeated or incomplete supplementary legend")
        if cap is not None and len(re.findall(r"\b[A-Za-z][A-Za-z0-9'-]*\b", body)) > cap:
            problems.append(f"Figure {label}: legend exceeds this journal's explicit limit")
    return problems


ARTICLE = "08_submission/integration/full_manuscript.md"


def verify_legend_source(project, selected):
    article = project / ARTICLE
    if article.is_file():
        reviewed = select_markdown(article.read_text(encoding="utf-8"), "supp", supplement=True)
        if " ".join(selected.split()) != " ".join(reviewed.split()):
            raise ValueError("Supplementary legends differ from the reviewed journal manuscript")


def _pdf_parts(path):
    """Check for caption labels and painted artwork. Placement still needs rendered review."""
    from pypdf import PdfReader
    labels, drawings = set(), set()
    for page in PdfReader(path).pages:
        found = {key.upper() for key in re.findall(
            r"(?im)^[ \t]*(?:Figure|Fig\.)[ \t]+(S\d+)\b", page.extract_text() or "")}
        labels.update(found)
        stream = page.get_contents()
        if stream is not None and any(op in {b"Do", b"INLINE IMAGE", b"S", b"s", b"B", b"b", b"B*", b"b*", b"f", b"f*", b"sh"}
                          for _, op in stream.operations):
            drawings.update(found)
    return labels, drawings


def check_destinations(project, items, manuscript):
    """Check image files independently of the journal's chosen caption location."""
    from . import buildproof
    plan = main_plan(project)
    if not plan.get("supp_figures"):
        return []
    expected = set()
    for entry in plan["supp_figures"]:
        match = _LABEL.fullmatch(str(entry.get("id", "")).strip())
        if not match or not match[1].upper().startswith("S") or match[1].upper() in expected:
            return ["Invalid or duplicate supplementary figure ID in the journal plan"]
        expected.add(match[1].upper())
    style = project / "08_submission/docx_style.json"
    default = json.loads(style.read_text(encoding="utf-8")).get("figure_legend_scope", "all") if style.is_file() else "all"
    scope = manuscript.get("legend_scope", default)
    if scope == "supp" and plan.get("main_figures"):
        return ["Main manuscript is missing planned main legends"]
    captions = expected.copy() if scope in {"supp", "all"} else set()
    artwork, problems = set(), []
    for item in items:
        if not item.get("upload", True) or not item.get("file"):
            continue
        role = item.get("role")
        rel, path = _safe_path(project, item["file"])
        if not path.is_file() or not path.stat().st_size:
            continue
        suffix = path.suffix.lower()
        label = _LABEL.fullmatch(str(item.get("id") or item.get("artifact_id") or "").strip())
        if (label and label[1].upper() in expected and role not in {"figure_legends", "supplementary_figure_legends"}
                and suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg", ".pdf", ".eps"}):
            artwork.add(label[1].upper())
            continue
        if role == "supplementary_figures" and suffix == ".docx":
            # The DOCX audit checks the actual image-to-caption relationships.
            receipt = buildproof.load(project).get(rel, {})
            entries = receipt.get("entrypoints", [])
            if not entries or not buildproof.inputs_current(receipt):
                problems.append(f"{rel}: missing or stale supplementary figure sources")
                continue
            try:
                source = "\n\n".join(_safe_path(project, p)[1].read_text(encoding="utf-8") for p in entries)
                verify_legend_source(project, select_markdown(source, "supp", supplement=True))
            except (ValueError, OSError) as exc:
                problems.append(f"{rel}: {exc}")
                continue
            artwork.update(expected)
            captions.update(expected)
        elif role == "figure_legends" and suffix == ".docx" and item.get("legend_scope", default) in {"supp", "all"}:
            captions.update(expected)  # Actual headings and bodies are checked in the legend audit.
        elif (role in {"supplementary_figures", "supplementary", "supplementary_figure_legends", "figure_legends"}
              and suffix == ".pdf"):
            from pypdf.errors import PdfReadError
            try:
                labels, drawings = _pdf_parts(path)
            except (PdfReadError, OSError, ValueError) as exc:
                problems.append(f"Unreadable supplementary PDF: {exc}")
                continue
            captions.update(labels)
            if role in {"supplementary_figures", "supplementary"}:
                artwork.update(drawings)
    for kind, found in (("image", artwork), ("legend", captions)):
        if missing := expected - found:
            problems.append(f"Missing supplementary {kind} upload for " + ", ".join(sorted(missing)))
    return problems
