"""Comparable manuscript measurements. Editorial context, never a word quota or a portal count."""
from __future__ import annotations

import re
from statistics import median
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from .checks.refs import citekeys, BRACKET_CITE_RE, KEY_RE
from .manuscript_scope import chapters
from .packagefreeze import _safe_path, _sha256, MANIFEST_REL
from .readiness import load
from .submission import word_count, ALIASES, W

BODY = ("introduction", "methods", "results", "discussion")
SOURCES = ("introduction", "methods", "discussion", "supplementary", "main_total", "library")
BAND = (45, 60)
_NUMBERS = r"\d+(?:\s*[-–—]\s*\d+)?(?:\s*[,;]\s*\d+(?:\s*[-–—]\s*\d+)?)*"


def _numbers(text, labels):
    """Never fill gaps from arbitrary IDs or assume consecutive labels exist."""
    parts = re.split(r"[,;]", text.strip(" []()."))
    result = set()
    for part in parts:
        if not re.fullmatch(r"\s*\d+(?:\s*[-–—]\s*\d+)?\s*", part):
            return None
        ends = list(map(int, re.split(r"[-–—]", part)))
        a, b = ends[0], ends[-1]
        if b < a or b - a >= len(labels) or any(n not in labels for n in range(a, b+1)):
            return None
        result.update(labels[n] for n in range(a, b+1))
    return result


def registered_metrics(project, key):
    records = load(project, "06_refs/fulltext/retrieval_manifest.json").get("retrievals", [])
    selected = [r for r in records if r.get("citekey") == key]
    if len(selected) != 1:
        raise ValueError("Choose exactly one registered full text by citekey")
    record = selected[0]
    rel, path = _safe_path(project, record.get("fulltext", ""))
    if not rel.startswith("06_refs/fulltext/") or record.get("sha256", "").upper() != _sha256(path):
        raise ValueError("Comparator full text is missing, changed or unregistered")
    if path.suffix.casefold() != ".xml":
        raise ValueError("Automatic section counts require JATS. Record observed PDF/HTML sections with locators or mark missing evidence unknown")
    return {"citekey": key, "source": rel, **jats_metrics(path)}


def _article(path):
    try:
        root = ET.fromstring(path.read_bytes())
    except ET.ParseError as exc:
        raise ValueError(f"Unreadable comparator XML: {exc}") from exc
    for node in root.iter():
        node.tag = node.tag.split("}")[-1]
    if root.tag != "article":
        articles = root.findall(".//article")
        if len(articles) != 1:
            raise ValueError("Expected one article, never aggregate neighboring records")
        root = articles[0]
    return root


def jats_metrics(path, root=None):
    """Count narrative body paragraphs only. A reference range needs resolvable labels."""
    if root is None: root = _article(path)
    bibliography = root.findall("./back/ref-list//ref")
    ids = {r.get("id") for r in bibliography if r.get("id")}
    labels = {}
    for ref in bibliography:
        label = ref.findtext("label", "").strip(" .[]()")
        if label.isdecimal() and ref.get("id"):
            n = int(label)
            labels[n] = ref.get("id") if n not in labels else None
    labels = {n: key for n, key in labels.items() if key}
    prose, cited, uncertain = {}, {}, set()
    names = {"intro":"introduction", "background":"introduction", "materials|methods":"methods",
             "materials and methods":"methods", "patients and methods":"methods",
             "materials-methods":"methods", "findings":"results", **{k:k for k in BODY}}
    skip = {"fig", "table-wrap", "table", "caption", "supplementary-material", "fn", "title",
            "label", "boxed-text", "ref-list", "disp-formula", "graphic", "media"}

    def paragraph(p, section):
        markers = []
        def flatten(node):
            if node.tag in skip:
                return ""
            if node.tag == "xref" and node.get("ref-type") == "bibr":
                linked = set(node.get("rid", "").split())
                shown = "".join(node.itertext()).strip(" []().")
                index = len(markers)
                markers.append(shown)
                if not linked.issubset(ids) or not linked:
                    uncertain.add(section)
                cited[section].update(linked & ids)
                if re.fullmatch(_NUMBERS, shown):
                    expanded = _numbers(shown, labels)
                    if expanded is not None and linked.issubset(expanded):
                        cited[section].update(expanded)
                    elif re.search(r"[-–—,;]", shown) or expanded is not None:
                        uncertain.add(section)
                return f"¤{index}¤"
            return (node.text or "") + "".join(flatten(child) + (child.tail or "") for child in node)
        text = flatten(p)
        for a,b in re.findall(r"¤(\d+)¤\s*[-–—]\s*¤(\d+)¤", text):
            expanded = _numbers(markers[int(a)] + "-" + markers[int(b)], labels)
            if expanded is None:
                uncertain.add(section)
            else:
                cited[section].update(expanded)
        return re.sub(r"¤\d+¤", " ", text)

    def collect(node, section):
        if node.tag in skip:
            return
        if node.tag == "p":
            prose[section].append(paragraph(node, section))
        else:
            for child in node:
                collect(child, section)
    for sec in root.findall("./body/sec"):
        title = " ".join(sec.find("title").itertext()) if sec.find("title") is not None else ""
        title = re.sub(r"^[\d.\s]+", "", title.strip().casefold())
        section = names.get(title) or names.get(sec.get("sec-type","").casefold())
        if not section:
            continue
        prose.setdefault(section, [])
        cited.setdefault(section, set())
        collect(sec, section)
    return {"words": {s: word_count(" ".join(prose[s])) if prose.get(s) else None for s in BODY},
            "citations": {s: len(cited[s]) if prose.get(s) and s not in uncertain else None for s in BODY},
            "main_total": len(bibliography) if bibliography else None,
            "uncertain_citations": sorted(uncertain)}


def _headings(project, journal):
    names = {key.casefold():name.casefold() for key,name in ALIASES.items()}
    if journal:
        from .journalspec import load as profile, aliases
        names.update({label.strip().casefold(): key.casefold() for key,label in aliases(profile(project)).items()})
        if (project / "08_submission/submission_requirements.json").is_file():
            requirements = load(project,"08_submission/submission_requirements.json")
            names.update({label.strip().casefold():key.casefold() for label,key in requirements.get("section_aliases",{}).items()})
    return names


def split_md(project, text, journal):
    aliases = _headings(project, journal)
    result = {}
    for name, _, body, end in chapters(text):
        key = aliases.get(name, name)
        if key in BODY and key in result:
            raise ValueError(f"Ambiguous {key} chapter in current manuscript")
        result[key] = text[body:end]
    return result


def _words(text):
    text = re.sub(r"(?ms)^ {0,3}(\x60{3,}|~{3,}).*?^\1\s*$", "", text)
    text = re.sub(r"(?m)^\s*(?:#+\s+|\||!\[).*$", "", text)
    return word_count(KEY_RE.sub(" ", BRACKET_CITE_RE.sub(" ", text)))


def markdown_metrics(project, layer, section=None):
    journal = layer == "journal"
    folder = "08_submission/integration" if journal else "07_manuscript"
    full = f"{folder}/full_manuscript.md"
    supplement = f"{folder}/supplementary_methods.md"
    if section and not journal:
        rel = supplement if section=="supplementary" else f"{folder}/{section}.md"
        text = (project/rel).read_text(encoding="utf-8")
        return {"source": rel, "words": {section: _words(text)}, section: len(set(citekeys(text)))}
    if section=="supplementary":
        text = (project/supplement).read_text(encoding="utf-8")
        return {"source": supplement, "words": {section: _words(text)}, section: len(set(citekeys(text)))}
    if not journal and not (project/full).exists():
        # Before assembly only actual existing chapter inputs are eligible.
        parts = {s:(project/f"{folder}/{s}.md").read_text(encoding="utf-8")
                 for s in (*BODY, "abstract") if (project/f"{folder}/{s}.md").is_file()}
        if not parts:
            raise ValueError("No science chapter is present yet")
        full = [f"{folder}/{key}.md" for key in parts]
        text = "\n".join(parts.values())
    else:
        text = (project/full).read_text(encoding="utf-8")
        parts = split_md(project, text, journal)
    if section:
        if section not in parts:
            raise ValueError(f"Missing current {section} chapter")
        return {"source": full, "words": {section: _words(parts[section])}, section: len(set(citekeys(parts[section])))}
    data = {"source": full, "words": {s:_words(parts[s]) if s in parts else None for s in BODY},
            **{s:len(set(citekeys(parts[s]))) if s in parts else None for s in BODY}}
    if journal:
        from .checks.refs import journal_reference_count
        data["main_total"] = journal_reference_count(project, text)
    else:
        data["main_total"] = len(set(citekeys(text)))
    data["supplementary"] = 0
    if (project/supplement).is_file():
        data.update(supplementary=len(set(citekeys((project/supplement).read_text(encoding="utf-8")))),
                    supplementary_source=supplement)
    return data


def _word_content(path, project):
    """Ignore embedded tables, captions, secondary headings and structured abstract labels."""
    try:
        with ZipFile(path) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
    except (BadZipFile, ET.ParseError, KeyError) as exc:
        raise ValueError(f"{path.name}: invalid final DOCX") from exc
    if any(root.find(f".//{W}{change}") is not None for change in ("ins","del")):
        raise ValueError("Resolve tracked changes in the actual final Word file before measuring")
    from .submission import SECTIONS
    aliases = _headings(project, True)
    names = {key.casefold() for key in SECTIONS}
    explicit = any(mark.get(W+"name","").startswith("medpaper_section_") for mark in root.iter(W+"bookmarkStart"))
    styled = any(n.get(W+"val","") in {"Heading1","SectionHeading"} for n in root.iter(W+"pStyle"))
    content, section = {}, "front"
    for p in root.findall(f"./{W}body/{W}p"):
        text = "".join(node.text or "" for node in p.iter(W+"t")).strip()
        if not text:
            continue
        markers = [n.get(W+"name","") for n in p.iter(W+"bookmarkStart")]
        if any(m.startswith(("medpaper_caption_", "medpaper_table_")) for m in markers):
            continue
        style = p.find(W+"pPr/"+W+"pStyle")
        is_heading = style is not None and style.get(W+"val","") in {"Heading1","SectionHeading"}
        located = any(m.startswith("medpaper_section_") for m in markers) if explicit else is_heading or not styled
        title = re.sub(r"^[\d.\s]+", "", text.rstrip(":")).strip().casefold()
        title = aliases.get(title,title)
        if located and title in names and (explicit or section!="abstract" or title in {"keywords", "introduction"}):
            section = title
            content.setdefault(section, [])
            continue
        if is_heading or (style is not None and style.get(W+"val","").startswith("Heading")):
            continue
        # Mark individual superscript citation clusters; do not interpret clinical
        # thresholds, plain parentheses or superscript units as citation ranges.
        runs = []
        for run in p.iter(W+"r"):
            # A CSL hanging indent can put a real w:tab between the number and author.
            value = "".join("\t" if node.tag == W+"tab" else (node.text or "")
                            for node in run.iter() if node.tag in {W+"t",W+"tab"})
            vert = run.find(W+"rPr/"+W+"vertAlign")
            if vert is not None and vert.get(W+"val")=="superscript" and re.fullmatch(_NUMBERS,value.strip()):
                value = f"¤{value}¤"
            runs.append(value)
        content.setdefault(section, []).append("".join(runs).strip())
    return content


def _word_counts(parts):
    refs = parts.get("references", [])
    labels = {}
    for line in refs:
        match = re.match(r"^\s*(?:\[(\d+)\]|\(?(\d+)[.)]?)\s+",line)
        if not match:
            continue
        number = int(match[1] or match[2])
        if number in labels:
            raise ValueError(f"Duplicate bibliography number {number} in final Word")
        labels[number] = number
    labels = labels if len(labels)==len(refs) else {}
    metrics = {"main_total":len(refs), "words": {}, "citation_scope":"bibliography paragraphs and identifiable numeric markers"}
    for key in BODY:
        if key not in parts:
            metrics[key] = metrics["words"][key] = None
            continue
        seen = set()
        def marker(match):
            numbers = _numbers(match[1] or match[2],labels)
            if numbers is None:
                return match[0]
            seen.update(numbers)
            return " "
        text = "\n".join(parts[key])
        clean = re.sub(rf"\[({_NUMBERS})\]|(?<![A-Za-z0-9])¤({_NUMBERS})¤", marker, text)
        metrics["words"][key] = word_count(clean)
        metrics[key] = len(seen) if seen else None
    return metrics


def final_metrics(project):
    items = [item for item in load(project, MANIFEST_REL)["items"] if item.get("upload",True)]
    main = [item for item in items if item.get("role")=="manuscript"]
    if len(main)!=1:
        raise ValueError("Select exactly one uploaded manuscript Word file")
    rel, path = _safe_path(project,main[0]["file"])
    if not rel.startswith("08_submission/bundle/") or path.suffix.casefold()!=".docx":
        raise ValueError("Final metrics require the actual uploaded manuscript DOCX")
    data = {"source":rel, **_word_counts(_word_content(path,project))}
    data["supplementary"] = 0
    supplements = [item for item in items if item.get("role") in {"supplementary_methods","supplementary"}]
    if supplements:
        data["supplementary_source"] = []
        counts = []
        for item in supplements:
            name, path = _safe_path(project,item["file"])
            data["supplementary_source"].append(name)
            if path.suffix.casefold()==".docx":
                parts = _word_content(path,project)
                if "references" in parts:
                    counts.append(len(parts["references"]))
        data["supplementary"] = counts[0] if len(counts)==len(supplements)==1 else None
    return data


def attention(metrics, doc):
    """One editorial decision per affected section, even when several signals agree."""
    issues = {}
    def note(key, value):
        issues.setdefault(key, []).append(value)
    for key, bounds in doc.get("adaptation",{}).get("references",{}).get("ranges",{}).items():
        actual = metrics.get(key)
        if type(actual) is int and not bounds[0]<=actual<=bounds[1]:
            note(key, f"{actual} vs planned references {bounds[0]}–{bounds[1]}")
    total = metrics.get("main_total")
    if type(total) is int and not BAND[0]<=total<=BAND[1]:
        note("main_total", f"{total} vs advisory {BAND[0]}–{BAND[1]}")
    observations = [r["observations"] for r in doc.get("comparators",[])]
    for key in (*BODY, "main_total"):
        for kind in ("citations","words"):
            if key=="main_total" and kind=="words":
                continue
            actual = (metrics if kind=="citations" else metrics["words"]).get(key)
            if type(actual) is not int:
                continue
            values = [o.get(key) if key=="main_total" else o.get(kind,{}).get(key) for o in observations]
            values = [v for v in values if type(v) is int]
            if len(values)<2:
                continue
            if actual<min(values) or actual>max(values):
                note(key, f"{actual} {kind} vs {len(values)} examples {min(values)}–{max(values)}, median {median(values):g}")
    return issues


def metrics_report(project, layer="science", final=False, section=None):
    from .benchmark import SCIENCE, JOURNAL, dossier
    if layer not in {"science","journal"} or (final and (layer!="journal" or section)):
        raise ValueError("Final metrics require the journal layer and the complete upload")
    data = final_metrics(project) if final else markdown_metrics(project, layer, section)
    data["library"] = (len({row["citekey"] for row in load(project,"06_refs/library.json")["entries"]})
                       if (project/"06_refs/library.json").is_file() else None)
    data["layer"] = "journal_final" if final else layer
    data["basis"] = "Editorial comparison of narrative prose only; official portal counts use submission_fields"
    doc = dossier(project,layer) if (project/(JOURNAL if layer=="journal" else SCIENCE)).is_file() else {}
    data["attention"] = attention(data,doc)
    closest = next((row for row in doc.get("comparators", []) if row.get("citekey")==doc.get("closest_citekey")),None)
    if closest:
        obs = closest["observations"]
        data["closest"] = {"citekey":closest["citekey"],
                           **{key:obs.get(key) for key in ("words","citations","main_total","main_figures","main_tables")}}
    if section:
        data["attention"] = {k:v for k,v in data["attention"].items() if k==section}
    if final:
        source = markdown_metrics(project,"journal")
        data["integration"] = {k:source[k] for k in ("source", *BODY, "main_total", "supplementary")}
        data["differences"] = {k:[source.get(k), data.get(k)] for k in (*BODY,"main_total","supplementary")
                               if source.get(k) is not None and source.get(k)!=data.get(k) and (data.get(k) is not None or source[k])}
    return data
