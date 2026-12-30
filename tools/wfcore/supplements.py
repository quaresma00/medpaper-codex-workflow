"""Journal-specific supplement terminology, actual upload list and table delivery."""
from __future__ import annotations

import re
from pathlib import Path

from . import journalcontext as jc
from .packagefreeze import MANIFEST_REL, _safe_path
from .submissionlayout import TARGET, _load, _supplement, _guide_passage, main_plan


TABLES = "supplementary_tables"
DEFAULT_HEADING = "Supplementary Material"
DEFAULT_LABEL = "Supplementary File"


def resolve(project, target=None):
    """An allowed format is not evidence that Excel is disallowed."""
    target = _load(project, TARGET, {}) if target is None else target
    layout = target.get("submission_layout", {})
    listing = layout.get("supplement_list", {})
    if not isinstance(listing, dict) or set(listing)-{"heading","label","in_manuscript"}:
        raise ValueError("Use supplement_list.heading, label and in_manuscript")
    heading = listing.get("heading",DEFAULT_HEADING)
    label = listing.get("label",DEFAULT_LABEL)
    embed = listing.get("in_manuscript",False)
    if type(embed) is not bool or any(not isinstance(x,str) or not x.strip() or
                                      x.strip()!=x or len(x.splitlines())!=1 for x in (heading,label)):
        raise ValueError("Use single-line supplement labels and a boolean in_manuscript")
    if embed or heading!=DEFAULT_HEADING or label!=DEFAULT_LABEL:
        proof = layout.get("evidence",{}).get("supplement_list",{})
        _guide_passage(project,jc.current(project),proof,"supplement_list",minimum=15)
        if proof.get("status") not in {"allowed","required"} or embed and proof["status"]!="required":
            raise ValueError("Include a manuscript file list only when the current guide requires it")
        quote=" ".join(proof["quote"].casefold().split())
        for name,default in ((heading,DEFAULT_HEADING),(label,DEFAULT_LABEL)):
            if name!=default and name.casefold() not in quote:
                raise ValueError(f"{name}: use the supplement terminology in the current captured clause")
        if embed and not re.search(r"(?i)\b(list(?:ing)?|index|inventory|appendix|enumerate)\b",quote):
            raise ValueError("Cite the actual file-list instruction, not a general supplement mention")
    req=_load(project,jc.REQUIREMENTS,{})
    formats=req.get("upload_formats",{}).get(TABLES,[])
    if not isinstance(formats,list) or any(not isinstance(x,str) for x in formats):
        raise ValueError("upload_formats.supplementary_tables must list accepted extensions")
    formats={x.lower().lstrip(".") for x in formats}
    fmt=layout.get("supplement_tables_format","xlsx")
    if not isinstance(fmt,str) or not re.fullmatch("[a-z0-9]{2,8}",fmt):
        raise ValueError("Use a lowercase extension in supplement_tables_format")
    if fmt!="xlsx":
        proof=layout.get("evidence",{}).get("supplement_tables_format",{})
        _guide_passage(project,jc.current(project),proof,"supplement_tables_format",minimum=15)
        if proof.get("status")!="required" or "xlsx" in formats or fmt not in formats:
            raise ValueError("Keep one XLSX when allowed. Record a mandatory alternative in upload_formats and current evidence")
        quote=proof["quote"]
        if not re.search(r"(?i)\b(?:tables?|supplement\w*|supporting|appendi\w*)\b",quote) or not re.search(
                r"(?i)\b(?:"+("word|docx?" if fmt=="docx" else re.escape(fmt))+r")\b",quote):
            raise ValueError("The current clause must identify the supplementary file requirement and format")
        if (re.search(r"(?i)\b(?:excel|xlsx)\b",quote) and not re.search(
                r"(?i)\b(?:not|no|only|exclude\w*|prohibit\w*|cannot|unsupported|instead)\b",quote)):
            raise ValueError("Excel appears in the current clause. Resolve accepted formats before overriding XLSX")
        if fmt!="docx" and not any(
                row.get("status")=="required" and not row.get("superseded_by") and
                row.get("check",{}).get("type")=="manual" and TABLES in row["check"].get("roles",[])
                for row in req.get("guide_rules",[])):
            raise ValueError("Add actual-file manual inspection for this required non-Excel supplementary table format")
    elif formats and "xlsx" not in formats:
        raise ValueError("Reconcile the required supplement format with current guide evidence before building")
    return {"heading":heading,"label":label,"in_manuscript":embed,"tables_format":fmt}


def _range(ids, kind):
    if not ids:
        return "Supplementary "+kind.lower()+"s"
    if len(ids)==1:
        return ids[0]
    nums=[re.fullmatch(kind+r" S(\d+)",i) for i in ids]
    if all(nums):
        values=[int(m[1]) for m in nums]
        if values==list(range(values[0],values[-1]+1)):
            return f"{kind}s S{values[0]}–S{values[-1]}"
    return ", ".join(ids)


def directory(project, manifest=None):
    """Preview the upload inventory. No extra document and no edits to the scientific master."""
    plan=main_plan(project)
    config=resolve(project)
    if manifest is None:
        manifest=_load(project, MANIFEST_REL)
    if not isinstance(manifest,dict) or not isinstance(manifest.get("items"),list):
        raise ValueError("Prepare the current upload manifest before listing supplements")
    if manifest.get("journal_context_id") and manifest["journal_context_id"]!=jc.current(project)["context_id"]:
        raise ValueError("Stale supplement list from another journal attempt")
    items=[i for i in manifest["items"] if i.get("upload",True) and _supplement(i)]
    def number(item):
        m=re.match(r"Supplemental_File_(\d+)_",Path(item["file"]).name)
        return int(m[1]) if m else None
    if all(number(i) for i in items):
        items.sort(key=number)
    entries=[]
    for index,item in enumerate(items,1):
        role=item.get("role")
        filename=Path(item["file"])
        ext=filename.suffix.lower()
        if role in {"supplementary","supplementary_methods"}:
            text="Supplementary Methods"
        elif role==TABLES:
            text=_range([e["id"] for e in plan.get("supp_tables",[])],"Table")
        elif role=="supplementary_figures" and ext==".docx":
            ids=[e["id"] for e in plan.get("supp_figures",[])]
            text=_range(ids,"Figure")+(" and legend" if len(ids)==1 else " and legends")
        else:
            text=item.get("description") or item.get("id") or item.get("artifact_id") or re.sub(
                r"^Supplemental_File_\d+_","",filename.stem).replace("_"," ")
        if not ext or not isinstance(text,str) or not text.strip() or len(text.splitlines())!=1:
            raise ValueError("Supply a concise medical description and the actual upload extension")
        entries.append(f"{config['label']} {index}. {text} ({ext})")
    return {**config,"entries":entries}


def append_directory(doc,project):
    listing=directory(project)
    if not listing["entries"]:
        return
    if any(p.text.strip().casefold()==listing["heading"].casefold() for p in doc.paragraphs):
        raise ValueError("Remove the hand-written supplement list from the journal copy. It is generated from uploads")
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    heading=doc.add_heading(listing["heading"],level=1)
    start=OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"),"59100")
    start.set(qn("w:name"),"medpaper_supplement_list")
    end=OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"),"59100")
    heading._p.insert(1,start)
    heading._p.append(end)
    for entry in listing["entries"]:
        doc.add_paragraph(entry)


def before_list(root):
    """The publisher's upload list cannot lengthen the final figure legend."""
    from .submission import W
    for p in root.iter(W+"p"):
        if any(b.get(W+"name")=="medpaper_supplement_list" for b in p.iter(W+"bookmarkStart")):
            break
        yield p


def _list_problems(project,manifest,items,config):
    from docx import Document
    from .displayrefs import SUPPLEMENT_HEADINGS
    errors=[]
    for item in items:
        if item.get("role")!="manuscript":
            continue
        _,path=_safe_path(project,item["file"])
        if not path.is_file() or path.suffix.lower()!=".docx":
            continue
        lines=[p.text.strip() for p in Document(path).paragraphs if p.text.strip()]
        if (not re.search("supplemental digital content",config["heading"]+" "+config["label"],re.I)
                and any(re.match(r"(?i)^(?:list of )?supplemental digital content(?:\s+\d+\b|$)",line) for line in lines)):
            errors.append("Supplemental Digital Content needs current journal terminology evidence")
        if config["in_manuscript"]:
            listing=directory(project,manifest)
            expected=[listing["heading"],*listing["entries"]]
            if listing["entries"] and (lines[-len(expected):]!=expected or lines.count(expected[0])!=1):
                errors.append("Actual manuscript supplement list differs from current upload numbers, descriptions or extensions")
            elif not listing["entries"] and expected[0] in lines:
                errors.append("Empty supplement list in manuscript")
        elif any(x.casefold() in SUPPLEMENT_HEADINGS and i+1<len(lines) and
                 re.match(r"(?i)^(?:supplement\w* (?:file|digital content)|supporting information) \d+",lines[i+1])
                 for i,x in enumerate(lines)):
            errors.append("Do not insert an upload inventory into the article without a required current clause")
    return errors


def problems(project,manifest,*,sources=None,config=None):
    """Science plan and manuscript text alone cannot establish final upload coverage."""
    config=config or resolve(project)
    items=[i for i in manifest.get("items",[]) if i.get("upload",True)]
    plan=main_plan(project)
    planned=plan.get("supp_tables",[])
    uploads=[i for i in items if i.get("role")==TABLES]
    errors=[]
    if planned or uploads:
        if not planned:
            errors.append("Supplementary tables upload has no current journal table plan")
        elif len(uploads)!=1:
            errors.append("Use one supplementary_tables upload for the current supplementary tables")
        else:
            item=uploads[0]
            rel,path=_safe_path(project,item["file"])
            fmt=config["tables_format"]
            if not path.is_file() or path.suffix.lower()!="."+fmt:
                errors.append(f"{rel}: expected the actual supplementary_tables .{fmt} upload")
            elif fmt=="xlsx":
                from . import suppworkbook
                errors.extend(suppworkbook.problems(project,item,sources=sources))
            elif fmt=="docx":
                from docx import Document
                from docx.oxml.ns import qn
                actual=[]
                for table in Document(path).tables:
                    name=table._tbl.tblPr.find(qn("w:tblCaption"))
                    actual.append(name.get(qn("w:val"),"").removeprefix("medpaper-threeline:") if name is not None else "")
                if actual!=[e["id"] for e in planned]:
                    errors.append("Required Word tables differ from the planned supplementary tables or their order")
    if config["in_manuscript"] or _load(project,jc.CONTEXT,{}).get("supplement_schema"):
        errors.extend(_list_problems(project,manifest,items,config))
    return errors
