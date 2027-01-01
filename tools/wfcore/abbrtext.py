"""Offsets and candidate expansions within ONE reader's scope, without journal policy."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

from .manuscript_scope import blank_spans, chapters


@dataclass
class Scan:
    uses: dict[str, list[int]] = field(default_factory=dict)
    definitions: dict[str, list[tuple[int, str]]] = field(default_factory=dict)
    undefined: set[str] = field(default_factory=set)
    conflicts: set[str] = field(default_factory=set)
    ambiguous_at: dict[str, list[int]] = field(default_factory=dict)

    @property
    def uncertain(self):
        return set(self.ambiguous_at)


# Deliberately case-sensitive. A common clinical or statistical term is not a unit.
_UNITS = {"mmHg", "kPa", "Pa", "mL", "dL", "µL", "μL", "mIU", "IU", "mEq",
          "kDa", "Hz", "MHz", "kHz", "GHz", "mV", "mA", "kV", "kJ", "mGy", "Gy",
          "mSv", "MBq", "Bq", "µmol", "μmol", "mmol", "cmH2O", "m2", "cm2", "mm2",
          "m3", "cm3", "mm3", "kg", "mg", "ng", "kg/m2", "kg/m²"}
_DASH = str.maketrans("‐‑–−（）％", "----()%")
_WORD = r"[A-Za-z][A-Za-z0-9]*(?:-(?:\d+[A-Za-z0-9]*|[A-Z][A-Z0-9]*|[α-ω]))*"
_TOKEN = re.compile(r"(?<!\w)" + _WORD + r"(?!\w)")
_INITIALS = r"(?-i:\b[A-Z]{2,4}(?:,?\s+(?:and\s+)?[A-Z]{2,4}){0,5})"
_AUTHOR_ACTION = (r"(?:independently\s+)?(?:reviewed|extracted|assessed|adjudicated|drafted"
                  r"|wrote|screened|examined|interpreted|abstracted|coded)\b")
_EXCLUDE = re.compile(
    r"(?is)\x60{3}.*?\x60{3}|<!--.*?-->|\[([^\]\n]*@[^\]\n]*)\]|https?://[^\s)>]+"
    r"|\b[\w.+-]+@[\w.-]+\.\w+\b|\b(?:doi\s*:\s*)?10\.\d{4,9}/\S+"
    r"|(?m:^[ \t]*(?:\*\*)?key\s*words?\b[ \t]*[:：][^\n]*)"
    r"|\b(?:fig(?:ure)?s?\.?|tables?|appendi(?:x|ces)|panels?)\s+[SA]?\d+[A-Za-z]?\b"
    r"|\b(?:[A-Z]\.){2,}(?!\w)"
    r"|\b(?:authors?|reviewers?|investigators?|assessors?|readers?)\s*\(" + _INITIALS + r"\)"
    r"|" + _INITIALS + r"(?=\s+" + _AUTHOR_ACTION + r")")
_LABEL = re.compile(r"(?i)\b(?:abbreviations?|acronyms?|abbreviations and symbols)\s*[:：.]?\s*$")
_DENOTES = re.compile(r"(?i)^[ \t]+(?:denotes?|means?|stands? for|refers? to|represents?|is short for)\s+")
_SEPARATOR = re.compile(r"^[ \t]*(?:[,=:：—]|[ \t]+-[ \t]+|\||\t)[ \t]*")
_PAREN = re.compile(r"^[ \t]*\(([^()\n;]{3,150})\)")
_AUTHOR_NAMES = re.compile(r"(?:\b[A-Z][a-z'-]*\.?\s+){2,4}\(\s*$")


def term_key(value: str) -> str:
    """Match the same abbreviation despite typographic dashes and regular plurals."""
    value = value.translate(_DASH)
    return value[:-1] if re.fullmatch(r"[A-Z][A-Z0-9-]+s",value) else value


def equivalent(a: str, b: str) -> bool:
    """Conservative typography/number normalization, never arbitrary synonym substitution."""
    def canonical(value):
        words = re.findall(r"\w+",value.casefold().replace("haemoglobin","hemoglobin"))
        if words and re.fullmatch(r"[a-z]{3,}[^siu]s", words[-1]):
            words[-1] = words[-1][:-1]
        return words
    return bool(a and b) and canonical(a) == canonical(b)


def _candidate(term):
    if not 2 <= len(term) <= 25 or re.fullmatch(r"[IVX]{2,5}",term):
        return False
    upper = sum(c.isupper() for c in term)
    return upper >= 2 or bool(re.match(r"^[A-Z][a-z]?-?\d",term))


def _before(text, term):
    """Align backwards over the closest phrase, with the first letter at a word start."""
    prior = re.split(r"[.!?;,:()\[\]|\r]|\n\s*\n", text)[-1].strip(" \n\t*")
    words = list(re.finditer(r"[\w'-]+", prior))
    if not words:
        return ""
    prior = prior[words[-min(2 * len(term)+4, len(term)+6, len(words))].start():]
    letters = "".join(c for c in term.casefold() if c.isalnum())
    source = prior.casefold()
    index = len(source)
    for i in range(len(letters)-1, -1,-1):
        index = source.rfind(letters[i],0,index)
        if not i:
            while index > 0 and source[index-1].isalnum():
                index = source.rfind(letters[i],0,index)
        if index < 0:
            # A chemical name may not repeat an assay code's numeric suffix.
            # Require an actual matching abbreviated root, never just any short phrase.
            root = re.match(r"([A-Za-z][a-z]+)[A-Z]\d",term)
            if root:
                name = _before(prior,root[1])
                if name and name==prior.split()[-1] and len(prior.split())>=2 and prior.split()[-2].endswith("ed"):
                    return " ".join(prior.split()[-2:])
            return ""
    phrase = prior[index:].strip()
    if (len(phrase) <= len(term) or re.search(rf"(?<!\w){re.escape(term)}(?!\w)",phrase)
            or re.search(r"[%=<>]",phrase)):
        return ""
    return phrase


def _after(text):
    # A definition stops at the next list item or sentence, never at a decimal point.
    value = re.split(r"[;\n|\t!?]|\.(?=\s|$)|,(?=\s*[a-z]?[A-Z][A-Za-z0-9-]*\s*[,=:])",
                     text, maxsplit=1)[0]
    value = " ".join(value.strip(" \t*.,").split())
    if not re.search(r"[a-z]{2,}|[\u4e00-\u9fff]",value) or re.match(r"[\d%<>]",value):
        return ""
    return value


def _definition(before, after, term, glossary):
    opening = re.search(r"[(\[]\s*(?:\d{1,3}(?:\.\d+)?\s*%\s*)?$",before)
    if opening and re.match(r"^\s*(?:[)\]]|[,;][^()\[\]\n]{1,90}[)\]])",after):
        name = _before(before[:opening.start()],term)
        # A confidence level qualifies a statistic, not the preceding outcome.
        # Still recognize an explicit full term such as confidence intervals (95% CIs).
        if "%" in opening[0]:
            if not re.fullmatch(r"(?:confidence|credible|prediction|uncertainty|reference) (?:interval|limit)s?", name, re.I):
                return "", False
        if name or re.match(r"^\s*[)\]]", after):
            return name, True
    marker = _DENOTES.match(after)
    if marker:
        return _after(after[marker.end():]), True
    parens = _PAREN.match(after)
    if parens:
        name = parens[1].strip()
        # Parentheses after a short form may instead contain data or another code.
        if re.search(r"[a-z]{3}",name) and not re.search(r"[=%<>]|\b(?:and|or)\b.*\d",name):
            matched = _before(name,term)
            if matched and equivalent(matched,name):
                return name, True
            return "", True
    marker = _SEPARATOR.match(after)
    if marker:
        if not glossary and marker[0].strip() in {"","|"} and not _before(_after(after[marker.end():]),term):
            return "", False  # a neighbouring cell is not by itself a definition
        leading = re.split(r"[;\n|\t]|\.(?=\s)",before)[-1].strip(" \t#*-")
        chained = leading.endswith(",") and re.search(r"(?i)\b(?:abbreviations?|acronyms?)\s*:",leading)
        if glossary or _LABEL.search(before.rstrip(" \t*")) or not leading or chained:
            value = _after(after[marker.end():])
            if not value:
                return "", False
            if (not glossary and not _LABEL.search(before.rstrip(" \t*"))
                    and not before.rstrip().endswith((";","|")) and not _before(value,term)
                    and not re.search(r"[;\t|]",marker[0]+after)):
                return "", True
            return value, True
    return "", False


def scan(text: str, known=(), exempt=(), *, glossary=False) -> Scan:
    """Analyze one title, abstract, body, table, figure or independent supplement.

    Offsets point to the original term, even at a definition. Definitions and uses
    are collected independently, so a missing definition never suppresses the term.
    """
    result = Scan()
    known = {term_key(t) for t in known if t}
    exempt = {term_key(t) for t in exempt if t}
    raw = text.translate(_DASH)
    visible = blank_spans(raw,(m.span() for m in _EXCLUDE.finditer(raw)))
    # Preserve offsets through Markdown emphasis. Leading stars on list items are harmless.
    visible = visible.replace("*"," ")
    unusual = [re.escape(k) for k in known if not _TOKEN.fullmatch(k)]
    tokens = (re.compile(r"(?<!\w)(?:" + "|".join(sorted(unusual,key=len,reverse=True))
                         + "|" + _WORD + r")(?!\w)") if unusual else _TOKEN)
    for m in tokens.finditer(visible):
        term = term_key(m[0])
        if term in exempt or (term not in known and (term in _UNITS or not _candidate(term))):
            continue
        pos = m.start()
        before = visible[max(0,pos-280):pos]
        after = visible[m.end():m.end()+1600]
        if term not in known and re.match(r"^[A-Z]\d[a-z]$",term) and re.search(r"(?i)\bha?emoglobin\s+$",before):
            continue
        # Personal initials in study procedures are not the first use of a medical term.
        if term not in known and after.startswith(")") and (people := _AUTHOR_NAMES.search(before)):
            initials = "".join(re.findall("[A-Z]",people[0]))
            if initials.endswith(term) and re.search(_AUTHOR_ACTION,after[:100],re.I):
                continue
        result.uses.setdefault(term,[]).append(pos)
        expansion, candidate = _definition(before,after,term,glossary)
        if expansion:
            result.definitions.setdefault(term,[]).append((pos,expansion))
        elif candidate:
            result.ambiguous_at.setdefault(term,[]).append(pos)
    for term, uses in result.uses.items():
        definitions = result.definitions.get(term,[])
        if not definitions or definitions[0][0] > uses[0]:
            result.undefined.add(term)
        if any(not equivalent(full, definitions[0][1]) for _,full in definitions[1:]):
            result.conflicts.add(term)
    return result


_PARTS = {
    "abstract": "abstract", "introduction": "body", "background": "body",
    "methods": "body", "materials and methods": "body", "patients and methods": "body",
    "subjects and methods": "body", "results": "body", "discussion": "body",
    "conclusion": "body", "conclusions": "body", "references": "skip",
    "bibliography": "skip", "title": "title", "title page": "title",
    "figure legends": "figures", "figure legend": "figures", "figure captions": "figures",
    "supplementary figure legends": "figures", "table captions": "tables", "tables": "tables",
}
_DISPLAY = re.compile(
    r"(?im)^[ \t]{0,3}(?:#{1,6}[ \t]+)?\**[ \t]*(?:(supplement(?:al|ary)?)[ \t]+)?"
    r"(figure|fig\.?|table)[ \t]*(S?\d+)\b[.:)]?\**")


def reading_scopes(docs, target=None):
    """Map visible reading scopes to lists of (source, first line, exact text).

    The assembled main text owns its chapters. A separately passed matching
    legend is one occurrence. Other attachments and other figures stand alone.
    """
    sections = dict(_PARTS)
    for name,alias in (target or {}).get("main_text_headings",{}).items():
        if name.casefold() in _PARTS:
            sections[alias.casefold().strip()] = _PARTS[name.casefold()]
    scopes = {}
    part_sources = set()
    displayed = set()

    def add(scope, start, end):
        segment = text[start:end]
        if segment.strip():
            scopes.setdefault(scope,[]).append((rel,text.count("\n",0,start)+1,segment))

    def display_blocks(scope,start,end):
        marks = list(_DISPLAY.finditer(text,start,end))
        if not marks:
            if text[start:end].strip():
                add(f"{scope}:{name}",start,end)
            return
        for i, mark in enumerate(marks):
            next_start = marks[i+1].start() if i+1 < len(marks) else end
            kind = "Table" if mark[2].casefold()=="table" else "Figure"
            number = mark[3].upper()
            if (mark[1] or name.startswith("supplement")) and not number.startswith("S"):
                number = "S"+number
            label = f"{scope}:{kind} {number}"
            signature = (label," ".join(text[mark.end():next_start].strip(" *").split()))
            if signature in displayed:
                continue
            displayed.add(signature)
            # A document with divergent wording cannot borrow its counterpart's definition.
            if label in scopes:
                label += f" ({rel})"
            add(label,mark.start(),next_start)

    for rel,text in sorted(docs,key=lambda pair: Path(pair[0]).stem != "full_manuscript"):
        name = Path(rel).name.casefold()
        stem = Path(name).stem
        if stem == "full_manuscript":
            headings = chapters(text)
            if not headings:
                add("body",0,len(text))
            for i,(heading,start,content,end) in enumerate(headings):
                label = heading.strip("* :")
                scope = sections.get(label)
                if scope in {"figures","tables"}:
                    display_blocks(scope,content,end)
                elif _DISPLAY.match(text,start,end):
                    kind = _DISPLAY.match(text,start,end)[2].casefold()
                    display_blocks("tables" if kind=="table" else "figures",start,end)
                elif scope in {"body","abstract"}:
                    add(scope,content,end)
                    part_sources.add(scope)
                elif i==0 and scope in (None,"title"):
                    if scope=="title":
                        first = re.search(r"\S[^\n]*",text[content:end])
                        if first:
                            add("title",content+first.start(),content+first.end())
                    elif not label.startswith(("references","author","declarations","statements","abbreviations")):
                        add("title",start,content)
            continue
        if stem in {"statements","references","declarations","author_info","authors","keywords"}:
            continue
        if "legend" in stem or stem=="table_captions":
            display_blocks("figures" if "legend" in stem else "tables",0,len(text))
        elif stem in {"title","title_page"}:
            if "title" not in scopes:
                first = re.search(r"(?im)^(?!\s*#*\s*title(?: page)?\s*$)[^\n]*\S[^\n]*$",text)
                if first:
                    add("title",first.start(),first.end())
        elif "supplement" in stem or stem.startswith("supp_"):
            ref = next((start for heading,start,_,_ in chapters(text)
                        if sections.get(heading)=="skip"),len(text))
            add("supplements:"+name,0,ref)
        else:
            scope = sections.get(stem,"body")
            if scope not in part_sources:
                add(scope,0,len(text))
    return scopes
