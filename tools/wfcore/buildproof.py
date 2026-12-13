"""Observed managed-builder inputs/outputs shared by dependency planning and delivery QA."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .packagefreeze import _safe_path, _sha256
from .readiness import atomic_json

RECEIPTS = ".wf/build_receipts.json"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def is_page_counter(instruction):
    return bool(re.match(r"\s*(PAGE|NUMPAGES|SECTIONPAGES)\b",instruction or "",re.I))


def paragraph_text(paragraph):
    """Word text with only known pagination-field values excluded."""
    text,fields=[],[]
    def visit(node):
        if node.tag==W+"fldSimple" and is_page_counter(node.get(W+"instr","")):
            return
        if node.tag==W+"fldChar":
            flag=node.get(W+"fldCharType")
            if flag=="begin": fields.append({"instruction":"","page":False})
            elif flag=="separate" and fields: fields[-1]["page"]=is_page_counter(fields[-1]["instruction"])
            elif flag=="end" and fields: fields.pop()
        elif node.tag==W+"instrText" and fields: fields[-1]["instruction"]+=node.text or ""
        elif node.tag==W+"t" and not any(f["page"] for f in fields): text.append(node.text or "")
        for child in node: visit(child)
    visit(paragraph)
    return "".join(text)


def content_parts(path: Path) -> list[str]:
    """Content, not ZIP bytes: includes text and embedded media; ignores layout whitespace."""
    import hashlib
    if path.suffix.lower() != ".docx":
        return [_sha256(path)]
    parts = []
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if name.startswith("word/media/") and not name.endswith("/"):
                parts.append(name+"\n"+hashlib.sha256(archive.read(name)).hexdigest())
                continue
            if not re.fullmatch(r"word/(document|footnotes|endnotes|header\d+|footer\d+)\.xml", name):
                continue
            root = ET.fromstring(archive.read(name))
            paragraphs=[paragraph_text(p) for p in root.iter(W+"p")]
            text=" ".join(paragraphs)
            text = re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()
            if text:
                parts.append(name+"\n"+text)
    return parts


def content_digest(path: Path) -> str:
    import hashlib
    if path.suffix.lower() != ".docx": return _sha256(path)
    return hashlib.sha256("\n".join(content_parts(path)).encode("utf-8")).hexdigest().upper()


def load(project: Path) -> dict:
    path = project / RECEIPTS
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def persistent_inputs(project: Path, sources) -> None:
    """A recorded producer must survive cleanup of project scratch."""
    scratch = project.resolve() / "temp"
    for source in sources:
        path = Path(source)
        if path.absolute().is_relative_to(scratch) or path.resolve().is_relative_to(scratch.resolve()):
            raise ValueError(f"Build input is in project scratch: {source}. Regenerate it from current sources into a managed input location before building.")


def replacement_baseline(project: Path, output: Path) -> str | None:
    """Check recorded author output before a managed regeneration can replace it."""
    rel = output.resolve().relative_to(project.resolve()).as_posix()
    before = _sha256(output) if output.is_file() else None
    prior = load(project).get(rel)
    if before is not None and prior and before != str(prior.get("sha256", "")).upper():
        raise ValueError(f"{rel}: changed outside its recorded build. Preserve author edits and reconcile the actual source before replacing it.")
    return before


def record(project: Path, output: Path, sources: list[Path], *, entrypoints=None, tool=None, parameters=None) -> dict:
    project = project.resolve()
    rel, output = _safe_path(project, output.resolve().relative_to(project).as_posix())
    if rel.startswith("08_submission/"):
        persistent_inputs(project, [p for p in sources if p is not None])
    inputs = {str(p.resolve()): _sha256(p) for p in sources if p is not None}
    direct = [p.resolve().relative_to(project).as_posix() for p in entrypoints or []]
    row = {"sha256": _sha256(output), "content_sha256": content_digest(output), "sources": inputs,
           "entrypoints": direct, "tool": tool, "parameters": parameters or {}}
    if output.suffix.lower() == ".docx" and any(row["parameters"].get(k) for k in ("csl","reference_doc")):
        from .authorrevision import inspect_docx
        row["asset_structure_sha256"] = inspect_docx(output)["semantic_sha256"]
    if rel.startswith("08_submission/"):
        from .journalcontext import enabled, build_identity, projection, TARGET
        if enabled(project):
            row.update(build_identity(project))
            target=str((project/TARGET).resolve())
            if target in inputs: row["source_projections"]={target:projection(project,TARGET)}
    from .paths import repo_root
    row["engine_inputs"]=[name for name in inputs if any(Path(name).is_relative_to(repo_root()/folder)
                                                       for folder in ("tools","pipeline","reference"))]
    receipts = load(project); receipts[rel] = row
    atomic_json(project / RECEIPTS, receipts)
    return row


def inputs_current(receipt: dict) -> bool:
    # A historic builder version is provenance, not a reason to redo an unchanged manuscript.
    for p,h in receipt.get("sources",{}).items():
        if p in receipt.get("engine_inputs",[]): continue
        path=Path(p)
        if not path.is_file(): return False
        if (receipt.get("tool") == "discussion_materials" and path.name == "deepread_index.json"
                and receipt.get("parameters", {}).get("selection_sha256")):
            from .discussion import discussion_selection, selection_digest
            try:
                selected = discussion_selection(json.loads(path.read_text(encoding="utf-8")))
                if selection_digest(selected) != receipt["parameters"]["selection_sha256"]: return False
            except (ValueError, TypeError, AttributeError, OSError):
                return False
        elif p in receipt.get("source_projections",{}):
            from .journalcontext import projection,TARGET
            if projection(path.parents[1],TARGET)!=receipt["source_projections"][p]: return False
        elif _sha256(path)!=h: return False
    return bool(receipt.get("sources"))


def project_inputs(project: Path, receipt: dict) -> list[str]:
    out = []
    for name in receipt.get("sources", {}):
        try:
            rel = Path(name).resolve().relative_to(project.resolve()).as_posix()
            _safe_path(project, rel); out.append(rel)
        except ValueError:
            continue  # Engine inputs are hash-bound, never project edit targets.
    return sorted(out)
