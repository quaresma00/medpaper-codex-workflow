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
from .submission import word_count, count_unit, ALIASES, W

BODY = ("introduction", "methods", "results", "discussion")
SOURCES = ("introduction", "methods", "discussion", "supplementary", "main_total", "library")
BAND = (45, 60)  # Post-assembly editorial signal only, never a library or draft target.
_METHOD = "medpaper_unicode_v2"
_NUMBERS = r"\d+(?:\s*[-–—]\s*\d+)?(?:\s*[,;]\s*\d+(?:\s*[-–—]\s*\d+)?)*"


def _body_words(record):
    # Sum within one article. Never synthesize a paper by summing section medians.
    values = [record.get("words", {}).get(k) for k in BODY]
    return sum(values) if all(type(v) is int and v > 0 for v in values) else None


def _body_totals(record, prose, cited, *, legacy=False):
    record["body_word_total"] = _body_words(record)
    record["count_unit"] = "legacy Unicode word estimate" if legacy else count_unit(" ".join(prose.values()))
    record["count_method"] = "medpaper_unicode_v1" if legacy else _METHOD
    complete = record["body_word_total"] is not None and all(k in cited for k in BODY)
    record["main_reference_total"] = len(set().union(*(cited[k] for k in BODY))) if complete else None
    return record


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


def current_rules(project):
    from .state import State, version_tuple
    state = State(project)
    if not state.exists():
        return False
    data = state.load().data
    return version_tuple(str(data.get("engine_pin") or data.get("pipeline_version") or "0")) >= (1, 42, 0)


def registered_metrics(project, key, *, reassess=False):
    from .maturity import enabled
    legacy = not reassess and not enabled(project)
    if not legacy and not science_ready(project):
        raise ValueError("Measure comparator lengths after the current full manuscript is assembled at S17")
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
    current = reassess or current_rules(project)
    binding = "07_manuscript/claim_bindings.json"
    records = (load(project, binding).get("comparator_measurements", {})
               if current and (project/binding).is_file() else {})
    return {"citekey": key, "source": rel,
            **jats_metrics(path, legacy=legacy, current=current, measurement=records.get(key))}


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


def _heading(node):
    title = node.find("title")
    text = "".join(title.itertext()) if title is not None else ""
    return re.sub(r"^[\d.\s]+", "", text.strip().casefold()).rstrip(" :."), node.get("sec-type", "").strip().casefold()


_REFERENCES = {"ref", "refs", "ref-list", "reference", "references", "bibliography", "literature cited"}
_EXTRAS = {"supplement", "supplementary", "supplementary material", "supplementary-material",
           "supplementary materials", "supporting information", "appendix", "example", "examples"}
_STATEMENTS = {"abstract", "funding", "conflict-of-interest", "conflict of interest", "declarations",
               "ethics", "acknowledgments", "acknowledgements", "footnote", "disclosure"}


def _excluded(node):
    return any(x in _EXTRAS or re.match(r"^(?:appendix|example|supplement(?:ary)?|supporting information)\b", x)
               for x in _heading(node))


def _bibliography(root):
    """Only descend through article-owned reference containers, never arbitrary descendants."""
    def walk(owner, eligible):
        for child in owner:
            if child.tag == "sec":
                names = set(_heading(child))
                if not _excluded(child) and not names & _STATEMENTS:
                    yield from walk(child, eligible or bool(names & _REFERENCES))
            elif child.tag == "ref-list" and (eligible or owner.tag == "body" or set(_heading(child)) & _REFERENCES):
                if _excluded(child):
                    continue
                yield from child.findall("ref")
                yield from walk(child, True)
    seen, conflicts, entries = {}, set(), []
    for owner in root:
        if owner.tag not in {"body", "back"}:
            continue
        for ref in walk(owner, owner.tag == "back"):
            key = ref.get("id")
            if key:
                content = (" ".join("".join(ref.itertext()).split()),
                           tuple(sorted((a, b) for node in ref.iter() for a,b in node.attrib.items()
                                        if a != "id")))
                if key in seen:
                    if seen[key] != content:
                        conflicts.add(key)
                    continue
                seen[key] = content
            entries.append(ref)
    return entries, conflicts


def _xml_evidence(root, item, *, owner=None):
    """A quotation elsewhere in this article cannot attest to this location."""
    locator = item.get("locator")
    quote = " ".join(str(item.get("quote") or "").split())
    if not isinstance(locator, str) or not re.fullmatch(r"(?:\./)?(?:body|back)(?:/[\w-]+(?:\[[1-9]\d*\])?)*", locator):
        raise ValueError("Use a direct XML locator within body or back")
    parts = locator.removeprefix("./").split("/")
    if any(part.split("[")[0] in {"sub-article","article","supplementary-material","response",
                                  "app","app-group","example","boxed-text"} for part in parts):
        raise ValueError("The measurement must refer to the current article")
    for i in range(2, len(parts)+1):
        if any(_excluded(node) for node in root.findall("/".join(parts[:i]))):
            raise ValueError("Separate supplemental examples from the main article measurement")
    matches = root.findall(locator)
    if (len(matches) != 1 or (owner is not None and owner is not matches[0]) or not quote
            or quote not in " ".join("".join(matches[0].itertext()).split())
            or not str(item.get("reason") or "").strip()):
        raise ValueError("Verify a unique XML locator, matching quotation and scope reason")


def _check_totals(obs, key):
    counts = [obs["citations"].get(s) for s in BODY]
    total, bibliography = obs.get("main_reference_total"), obs.get("main_total")
    if ((total is not None and (any(v is not None and v > total for v in counts)
                                or (None not in counts and sum(counts) < total)))
            or (bibliography is not None and any(v is not None and v > bibliography for v in [*counts, total]))):
        raise ValueError(f"{key}: distinct body reference count conflicts with the sections or bibliography")


def _xml_fields(root, result, measurement, headings):
    """Permit a located reading of an unresolved field. Never overwrite an observed value."""
    fields = measurement.get("fields", {})
    if not isinstance(fields, dict) or any(k in measurement for k in ("words", "citations", "main_total", "main_reference_total")):
        raise ValueError("Keep prior measurements separate. Resolve individual unknown XML fields in fields")
    for field, evidence in fields.items():
        name, _, section = field.partition(".")
        if field in {"main_total", "main_reference_total"}:
            owner, key = result, field
        elif name in {"words", "citations"} and section in BODY:
            if section == "introduction" and result.get("introduction_candidates"):
                if not result.get("confirmed_introduction"):
                    raise ValueError("Use intro_review before measuring unheaded paragraphs")
            owner, key = result[name], section
        else:
            raise ValueError(f"{field}: unrecognized measurement scope")
        if owner[key] is not None or not isinstance(evidence, dict):
            raise ValueError(f"{field}: only unknown XML fields accept a located reading")
        _xml_evidence(root, evidence)
        loc = evidence["locator"].removeprefix("./")
        if field != "main_total" and not loc.startswith("body/"):
            raise ValueError(f"{field}: locate a body passage in the appropriate scope")
        if section and loc.startswith("body/sec"):
            sec = root.find("/".join(loc.split("/")[:2]))
            names = set(_heading(sec))
            identified = {headings[k] for k in names if k in headings}
            if (identified and section not in identified) or names & (_REFERENCES | _STATEMENTS):
                raise ValueError(f"{field}: source locator contradicts section")
        if not str(evidence.get("method") or "").strip():
            raise ValueError(f"{field}: specify how the field was measured")
        if name == "words" and (evidence["method"] != _METHOD or evidence.get("count_unit") != result["count_unit"]):
            raise ValueError(f"{field}: use the same counting method and unit")
        value = evidence.get("value")
        if type(value) is not int or value < int(name == "words"):
            raise ValueError(f"{field}: invalid measured value")
        result.setdefault("reviewed_fields", {})[field] = {
            "automatic": owner[key], "value": value, "locator": evidence["locator"], "method": evidence["method"]}
        owner[key] = value
    result["body_word_total"] = _body_words(result)
    _check_totals(result, "XML")


def jats_metrics(path, root=None, *, legacy=False, current=True, measurement=None):
    """Count narrative body paragraphs only. A reference range needs resolvable labels."""
    if root is None: root = _article(path)
    current = current and not legacy
    if measurement is not None and (not isinstance(measurement, dict) or
                                    str(measurement.get("sha256", "")).upper() != _sha256(path)):
        raise ValueError("Stale comparator measurement. Preserve prior readings and verify article version and scope")
    bibliography, conflicts = _bibliography(root) if current else (root.findall("./back/ref-list//ref"), set())
    ids = {r.get("id") for r in bibliography if r.get("id")} - conflicts
    labels = {}
    for ref in bibliography:
        label = ref.findtext("label", "").strip(" .[]()")
        if label.isdecimal() and ref.get("id"):
            n = int(label)
            labels[n] = ref.get("id") if n not in labels else None
    invalid_labels = {n for n, key in labels.items() if not key or key in conflicts}
    labels = {n: key for n, key in labels.items() if n not in invalid_labels}
    prose, cited, uncertain = {}, {}, set()
    names = {"intro":"introduction", "background":"introduction", "materials|methods":"methods",
             "materials and methods":"methods", "patients and methods":"methods",
             "materials-methods":"methods", "findings":"results", **{k:k for k in BODY}}
    skip = {"fig", "table-wrap", "table", "caption", "supplementary-material", "fn", "title",
            "label", "boxed-text", "ref-list", "disp-formula", "graphic", "media"}
    if current:
        skip.update({"article", "sub-article", "response", "abstract", "fn-group", "ack", "app", "app-group"})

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
                    elif (re.search(r"[-–—,;]", shown) or expanded is not None or
                          (current and shown.isdecimal() and (int(shown) in invalid_labels or linked & set(labels.values())))):
                        uncertain.add(section)
                elif current and re.fullmatch(r"[\d\s,;–—-]+", shown):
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
        if current and node.tag == "sec" and (_excluded(node) or set(_heading(node)) & (_REFERENCES | _STATEMENTS)):
            return
        if node.tag == "p":
            prose[section].append(paragraph(node, section))
        else:
            for child in node:
                collect(child, section)
    unaligned, unheaded = False, set()
    for sec in root.findall("./body/sec"):
        title = " ".join(sec.find("title").itertext()) if sec.find("title") is not None else ""
        title = re.sub(r"^[\d.\s]+", "", title.strip().casefold())
        section = names.get(title) or names.get(sec.get("sec-type","").casefold())
        if current and (_excluded(sec) or set(_heading(sec)) & (_REFERENCES | _STATEMENTS)):
            continue
        if current:
            section = names.get(_heading(sec)[0]) or section
        if not section:
            if current and sec.find(".//p") is not None:
                if _heading(sec) == ("","") and sec.find("p") is not None and sec.find("sec") is None:
                    unheaded.add(sec)
                else:
                    unaligned = True
            continue
        prose.setdefault(section, [])
        cited.setdefault(section, set())
        collect(sec, section)
    candidates, confirmed = {}, []
    if current:
        body = root.find("body")
        leading = "methods" in prose and "introduction" not in prose
        index = sec_index = 0
        for node in body if body is not None else []:
            if node.tag == "sec":
                sec_index += 1
                if "methods" in {names.get(t) for t in _heading(node)}:
                    leading = False
                if node in unheaded:
                    if leading:
                        for i,p in enumerate(node.findall("p"), 1):
                            candidates[f"body/sec[{sec_index}]/p[{i}]"] = p
                    else:
                        unaligned = True
            if node.tag != "p":
                continue
            index += 1
            if node.get("content-type", "").casefold() in _STATEMENTS | _EXTRAS:
                continue
            if leading:
                candidates[f"body/p[{index}]"] = node
            else:
                unaligned = True
        reviews = (measurement or {}).get("intro_review", [])
        if not isinstance(reviews, list):
            raise ValueError("intro_review must list the decisions for unheaded paragraphs")
        reviewed = set()
        for row in reviews:
            locator = row.get("locator") if isinstance(row, dict) else None
            if locator not in candidates or locator in reviewed or row.get("role") not in {"introduction", "exclude"}:
                raise ValueError("Review each introduction candidate once with role introduction or exclude")
            _xml_evidence(root, row, owner=candidates[locator])
            reviewed.add(locator)
            if row["role"] == "introduction":
                confirmed.append(locator)
        if reviewed != candidates.keys():
            unaligned = True
        elif confirmed:
            prose["introduction"], cited["introduction"] = [], set()
            for locator in confirmed:
                collect(candidates[locator], "introduction")
    texts = {s: " ".join(lines) for s, lines in prose.items() if lines}
    if not legacy and bibliography:
        # Unlinked numerical citations cannot establish a zero-reference section.
        uncertain.update(s for s,text in texts.items() if re.search(rf"\[{_NUMBERS}\]", text))
        if not any(cited.values()):
            uncertain.update(texts)
    if current and not bibliography:
        uncertain.update(texts)
    reliable = {s: cited[s] for s in texts if s not in uncertain}
    result = _body_totals({
        "words": {s: word_count(texts[s], legacy=legacy) if s in texts else None for s in BODY},
        "citations": {s: len(reliable[s]) if s in reliable else None for s in BODY},
        "main_total": len(bibliography) if bibliography and not conflicts else None,
        "uncertain_citations": sorted(uncertain)
    }, texts, reliable, legacy=legacy)
    if current:
        # A cited-source union is independent of comparable prose length. Unknown
        # or mixed narrative scopes still invalidate the whole-body union.
        result["main_reference_total"] = (len(set().union(*reliable.values()))
                                          if reliable and not uncertain and not unaligned else None)
        if conflicts:
            result["conflicting_reference_ids"] = sorted(conflicts)
        if candidates:
            result["introduction_candidates"] = [
                {"locator":loc, "id":node.get("id"), "reviewed":loc in reviewed}
                for loc,node in candidates.items()]
        if confirmed and "introduction" in texts:
            result["confirmed_introduction"] = confirmed
        if measurement:
            _xml_fields(root, result, measurement, names)
    return result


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


def _narrative(text):
    text = re.sub(r"(?ms)^ {0,3}(\x60{3,}|~{3,}).*?^\1\s*$", "", text)
    return re.sub(r"(?m)^\s*(?:#+\s+|\||!\[).*$", "", text)


def _prose(text):
    text = _narrative(text)
    return KEY_RE.sub(" ", BRACKET_CITE_RE.sub(" ", text))


def _words(text):
    return word_count(_prose(text))


def _one_section(source, section, text, legacy):
    prose = _prose(text)
    return {"source": source, "words": {section: word_count(prose, legacy=legacy)},
            "count_unit": "legacy Unicode word estimate" if legacy else count_unit(prose),
            "count_method": "medpaper_unicode_v1" if legacy else _METHOD,
            section: len(set(citekeys(text if legacy else _narrative(text))))}


def markdown_metrics(project, layer, section=None, *, legacy=False, current=False):
    journal = layer == "journal"
    folder = "08_submission/integration" if journal else "07_manuscript"
    full = f"{folder}/full_manuscript.md"
    supplement = f"{folder}/supplementary_methods.md"
    if section and not journal:
        rel = supplement if section=="supplementary" else f"{folder}/{section}.md"
        text = (project/rel).read_text(encoding="utf-8")
        return _one_section(rel, section, text, legacy)
    if section=="supplementary":
        text = (project/supplement).read_text(encoding="utf-8")
        return _one_section(supplement, section, text, legacy)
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
        return _one_section(full, section, parts[section], legacy)
    prose = {k: _prose(parts[k]) for k in BODY if k in parts}
    cited = {k: set(citekeys(parts[k] if legacy else _narrative(parts[k]))) for k in prose}
    data = _body_totals({"source": full,
                         "words": {s:word_count(prose[s], legacy=legacy) if s in prose else None for s in BODY},
                         **{s:len(cited[s]) if s in cited else None for s in BODY}}, prose, cited, legacy=legacy)
    body = set().union(*cited.values())
    all_keys = set(citekeys(text))
    legends = set(citekeys(parts.get("figure legends", "")))
    if journal:
        from .checks.refs import journal_reference_count
        data["main_total"] = journal_reference_count(project, text)
    else:
        data["main_total"] = len(all_keys)
    extra = set()
    if (project/supplement).is_file():
        extra = set(citekeys((project/supplement).read_text(encoding="utf-8")))
        data["supplementary_source"] = supplement
    data["supplementary"] = len(extra)
    data["reference_counts"] = {
        "body_union": data["main_reference_total"],
        "shared_across_body_sections": sum(sum(k in v for v in cited.values()) > 1 for k in body),
        "exclusive_by_section": {s:len(keys - set().union(*(cited[t] for t in cited if t != s)))
                                 for s,keys in cited.items()},
        "legends": len(legends), "legend_additions_to_body": len(legends - body),
        "other_main_additions": len(all_keys - body - legends),
        "supplementary_methods": len(extra), "supplementary_methods_additions": len(extra - all_keys),
        "main_document_union": len(all_keys), "main_bibliography": data["main_total"],
        "main_and_supplementary_methods_union": len(all_keys | extra),
    }
    if not legacy:
        tables = set()
        data["displays"] = _displays(project, layer, tables, current=current)
        inventory = data["displays"] or {}
        observable = inventory.get("supp_table_keys_observable")
        data["reference_counts"].update(
            supplementary_table_keys=len(tables) if observable else None,
            supplementary_table_additions=len(tables - all_keys - extra) if observable else None,
            main_and_supplementary_methods_and_tables_union=len(all_keys | extra | tables) if observable else None,
        )
        if not (project/supplement).is_file() and (inventory.get("supp_tables") or inventory.get("supp_figures")):
            data["supplementary"] = None  # No Methods bibliography to compare to an upload.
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
    from .submissionlayout import end_matter_titles, marked_end_matter
    from .journalspec import load as profile
    end_titles = end_matter_titles(profile(project))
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
        if "medpaper_supplement_list" in markers:
            section = "supplementary material"
            continue
        if any(m.startswith(("medpaper_caption_", "medpaper_table_")) for m in markers):
            continue
        style = p.find(W+"pPr/"+W+"pStyle")
        is_heading = style is not None and style.get(W+"val","") in {"Heading1","SectionHeading"}
        located = any(m.startswith("medpaper_section_") for m in markers) if explicit else is_heading or not styled
        title = re.sub(r"^[\d.\s]+", "", text.rstrip(":")).strip().casefold()
        if (located and (explicit or section not in {"abstract","front"})
                and marked_end_matter(title, markers, end_titles)):
            section = "end_matter"
            continue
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


def _word_counts(parts, *, legacy=False):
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
    prose, cited = {}, {}
    for key in BODY:
        if key not in parts:
            metrics[key] = metrics["words"][key] = None
            continue
        seen = set()
        uncertain = False
        def marker(match):
            nonlocal uncertain
            numbers = _numbers(match[1] or match[2],labels)
            if numbers is None:
                uncertain = True
                return match[0]
            seen.update(numbers)
            return " "
        text = "\n".join(parts[key])
        clean = re.sub(rf"\[({_NUMBERS})\]|(?<![A-Za-z0-9])¤({_NUMBERS})¤", marker, text)
        prose[key] = clean
        if not uncertain:
            cited[key] = seen
        metrics["words"][key] = word_count(clean, legacy=legacy)
        metrics[key] = len(seen) if seen and (legacy or not uncertain) else None
    if not any(cited.values()):
        cited.clear()  # A numbered bibliography does not prove readable CSL markers.
    elif not legacy:
        for key, keys in cited.items():
            metrics[key] = len(keys)
    return _body_totals(metrics, prose, cited, legacy=legacy)


def final_metrics(project, *, legacy=False):
    items = [item for item in load(project, MANIFEST_REL)["items"] if item.get("upload",True)]
    main = [item for item in items if item.get("role")=="manuscript"]
    if len(main)!=1:
        raise ValueError("Select exactly one uploaded manuscript Word file")
    rel, path = _safe_path(project,main[0]["file"])
    if not rel.startswith("08_submission/bundle/") or path.suffix.casefold()!=".docx":
        raise ValueError("Final metrics require the actual uploaded manuscript DOCX")
    data = {"source":rel, **_word_counts(_word_content(path,project),legacy=legacy)}
    data["supplementary"] = 0
    supplements = [item for item in items if item.get("role") in {"supplementary_methods","supplementary"}]
    if not legacy and not supplements and any(str(item.get("role", "")).startswith("supplementary_") for item in items):
        data["supplementary"] = None  # table/figure supplements have no measurable Methods bibliography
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


_DISPLAYS = ("main_figures", "result_figures", "main_tables", "supp_figures", "supp_tables")
_DIMENSION = {"words": "prose", "citations": "references", "displays": "displays"}


def _result_figures(figures, expected):
    roles = {entry["id"]: entry.get("display_purpose") for entry in figures}
    if len(roles) != expected or any(v not in ("result", "design", "context") for v in roles.values()):
        return None
    return sum(role == "result" for role in roles.values())


def _trigger(stats, values):
    """Use inclusive quartiles only with five usable observations for that metric."""
    n, actual = stats["n"], stats["actual"]
    stats["trigger"] = None
    if n >= 5:
        ordered = sorted(values)
        i, fraction = divmod(n-1, 4)
        stats["q1"] = ordered[i] + (ordered[i+1] - ordered[i]) * fraction/4
    if stats["unavailable"] > n:
        stats["trigger"] = "missing_majority"
        stats["limitation"] = "Most values are unavailable. Review extraction and selection bias first"
    elif n < 2:
        stats["trigger"] = "insufficient"
    elif "delta_from_median" not in stats:
        stats["trigger"] = "current_unknown"
    elif actual < stats["min"]:
        stats["trigger"] = "low_min"
    elif n >= 5 and actual < stats["q1"]:
        stats["trigger"] = "low_q1"


def _comparison(metrics, doc, legacy=False, *, current=False):
    """Do not combine the minimum of one paper with the maximum of another."""
    observed = doc.get("comparators", [])
    fields = (*BODY, "main_total", "main_reference_total", "body_word_total")
    if current:
        fields += _DISPLAYS
    for key in fields:
        if legacy and key in {"main_reference_total","body_word_total"}:
            continue
        kinds = ("words", "citations") if key in BODY else (("words",) if key=="body_word_total" else ("citations",))
        if key in _DISPLAYS:
            kinds = ("displays",)
        for kind in kinds:
            def value(row, manuscript=False):
                if kind == "displays":
                    if manuscript:
                        return (row.get("displays") or {}).get(key)
                    if key.startswith("supp_") and row.get("supplement_access") == "unavailable":
                        return None
                    if key == "result_figures":
                        inventory = row.get("display_inventory") or []
                        return _result_figures([d for d in inventory if d["kind"] == "main_figure"], row.get("main_figures"))
                    return row.get(key)
                if key == "body_word_total":
                    return _body_words(row)
                if key not in BODY or (kind=="citations" and manuscript):
                    return row.get(key)
                return row.get(kind, {}).get(key)
            actual = value(metrics, True)
            values, excluded, by_study = [], {}, {}
            for i, row in enumerate(observed, 1):
                obs = row["observations"]
                v = value(obs)
                label = row.get("citekey", str(i))
                if type(v) is not int or v < int(kind=="words"):
                    excluded[label] = ("Missing or unaligned body sections" if key=="body_word_total"
                                       else "No reliable measurement for this scope")
                elif kind=="words" and not legacy and (
                        obs.get("count_unit", "word tokens") != metrics.get("count_unit", "word tokens")
                        or obs.get("count_method", _METHOD) != metrics.get("count_method", _METHOD)):
                    excluded[label] = "Different counting unit or method"
                else:
                    values.append(v)
                    by_study[label] = v
            stats = {"actual":actual, "n":len(values), "unavailable":len(observed)-len(values)}
            if excluded:
                stats["excluded"] = excluded
            if values:
                stats.update(min=min(values), max=max(values), median=median(values))
            if type(actual) is not int or actual < int(kind=="words"):
                stats["limitation"] = ("Current manuscript lacks comparable prose in all four body sections"
                                       if key=="body_word_total" else "Current section, scope or distinct citation count unavailable")
            elif len(values)<2:
                stats["limitation"] = "Fewer than two comparable measurements. Check missing sections and counting units"
            else:
                stats["delta_from_median"] = actual - stats["median"]
                if len(values)<5:
                    stats["limitation"] = "Small comparison sample. Descriptive only"
            if current:
                stats["by_study"] = by_study
                _trigger(stats, values)
            yield key, kind, actual, stats


def attention(metrics, doc, *, legacy=False, comparison=None, signals=None):
    """One editorial decision per affected section, even when several signals agree."""
    issues = {}
    def note(key, value):
        issues.setdefault(key, []).append(value)
    for key, bounds in doc.get("adaptation",{}).get("references",{}).get("ranges",{}).items():
        if not legacy and metrics.get("layer")=="science":
            continue  # A retrospective reading must not inherit old prewriting ranges.
        actual = metrics.get(key)
        if type(actual) is int and not bounds[0]<=actual<=bounds[1]:
            note(key, f"{actual} vs planned references {bounds[0]}–{bounds[1]}")
    total_key = "main_total" if legacy or "main_reference_total" not in metrics else "main_reference_total"
    total = metrics.get(total_key)
    if type(total) is int and not BAND[0]<=total<=BAND[1] and (legacy or metrics.get("layer","science")=="science"):
        note(total_key, f"{total} vs advisory {BAND[0]}–{BAND[1]}")
    for key, kind, actual, stats in _comparison(metrics, doc, legacy, current=signals is not None):
        if comparison is not None:
            comparison.setdefault(key, {})[kind] = stats
        if signals is not None and stats["trigger"]:
            field = f"{kind}.{key}" if key in BODY else key
            signals.setdefault(_DIMENSION[kind], []).append(field)
        if kind == "displays":
            continue  # A display issue needs a reader task, not a manuscript quotation.
        if "delta_from_median" in stats and not stats["min"]<=actual<=stats["max"]:
            note(key, f"{actual} {kind} vs {stats['n']} examples {stats['min']}–{stats['max']}, median {stats['median']:g}")
    return issues


def _observations(project, doc, *, current=True):
    """Measure the frozen comparator bodies only after drafting, never edit S07 evidence."""
    from .benchmark import text_of
    binding = "07_manuscript/claim_bindings.json"
    manual = (load(project, binding).get("comparator_measurements", {})
              if (project/binding).is_file() else {})
    if not isinstance(manual, dict):
        raise ValueError("comparator_measurements needs a mapping by comparator citekey")
    measured = []
    for row in doc.get("comparators", []):
        key = row["citekey"]
        # Old PDF/HTML estimates may have used a different scope or tokenizer.
        obs = {k:v for k,v in row["observations"].items()
               if k not in {"words", "citations", "main_total", "main_reference_total", "body_word_total"}}
        rel, path = _safe_path(project, row["fulltext"])
        if not rel.startswith("06_refs/fulltext/") or _sha256(path) != str(row.get("sha256", "")).upper():
            raise ValueError(f"{key}: missing or changed comparator. Recheck the original source")
        if path.suffix.lower()==".xml":
            obs.update(jats_metrics(path, current=current, measurement=manual.get(key) if current else None))
        elif key in manual:
            item = manual[key]
            if not isinstance(item, dict) or str(item.get("sha256", "")).upper() != _sha256(path):
                raise ValueError(f"{key}: comparator measurement has a stale full-text identity")
            excerpt = " ".join(str(item.get("quote") or "").split())
            if (not item.get("locator") or not item.get("method") or not excerpt
                    or excerpt not in " ".join(text_of(path).split())):
                raise ValueError(f"{key}: give a measurement method, locator and matching full-text quote")
            if item.get("count_unit") not in {"word tokens","CJK characters + other tokens"}:
                raise ValueError(f"{key}: specify the comparator counting unit")
            for kind in ("words","citations"):
                values = item.get(kind, {})
                if not isinstance(values, dict) or any(v is not None and (type(v) is not int or v < int(kind=="words"))
                                                       for v in values.values()):
                    raise ValueError(f"{key}: invalid comparator {kind} count")
                obs[kind] = values
            for field in ("main_total", "main_reference_total"):
                actual = item.get(field)
                if actual is not None and (type(actual) is not int or actual < 0):
                    raise ValueError(f"{key}: invalid comparator {field}")
                obs[field] = actual
            if current:
                _check_totals(obs, key)
            else:
                # Do not invalidate historic manual observations on a maintenance refresh.
                counts = [obs["citations"].get(s) for s in BODY]
                total = obs["main_reference_total"]
                if total is not None and (any(v is not None and v > total for v in counts) or
                        (None not in counts and sum(counts) < total) or
                        (obs["main_total"] is not None and total > obs["main_total"])):
                    raise ValueError(f"{key}: distinct body reference count conflicts with the sections or bibliography")
            obs["count_unit"] = item["count_unit"]
            obs["count_method"] = item["method"]
        measured.append({**row, "observations":obs})
    return {**doc, "comparators":measured}


def _displays(project, layer, table_keys=None, *, current=False):
    """Unique planned displays and formats. Read only declared worksheet cells."""
    from .xlsxlite import Workbook
    plan = "01_protocol/artifact_plan.json" if layer=="science" else "08_submission/integration/artifact_plan.json"
    if not (project/plan).is_file():
        return None
    source = load(project, plan)
    groups = ("main_figures", "main_tables", "supp_figures", "supp_tables")
    totals = {group: len({entry["id"] for entry in source[group]}) if group in source else None
              for group in groups}
    if current:
        figures = source.get("main_figures", [])
        totals["result_figures"] = _result_figures(figures, totals["main_figures"])
        for label in ("design", "context"):
            totals[label+"_figures"] = (len({r["id"] for r in figures if r.get("display_purpose")==label})
                                        if totals["result_figures"] is not None else None)
        observed = {r["id"]:str(r.get("archetype") or "").strip().casefold()
                    for r in figures if r.get("display_purpose") == "result"}
        totals["result_formats"] = (sorted(set(observed.values())) if totals["result_figures"] is not None
                                    and all(observed.values()) else None)
        totals["result_display_ids"] = sorted({item["id"] for group in groups for item in source.get(group, [])
                                               if item.get("display_purpose") == "result"})
    files, sheets, panels, books = set(), set(), {}, {}
    known = totals["supp_tables"] is not None
    for group in groups:
        for entry in source.get(group, []):
            for field in ("file", "png", "pdf", "tiff", "svg"):
                if entry.get(field):
                    _, path = _safe_path(project, entry[field])
                    if path.is_file():
                        files.add(path)
            if group.endswith("tables"):
                path = _safe_path(project, entry["file"])[1] if entry.get("file") else None
                name = entry.get("sheet")
                if path and path.is_file() and path.suffix.casefold()==".xlsx" and name:
                    if path not in books:
                        try:
                            books[path] = {s.name:s for s in Workbook(path).sheets}
                        except (BadZipFile, ET.ParseError, KeyError, ValueError):
                            books[path] = {}
                    sheet = books[path].get(name)
                    if sheet is not None:
                        sheets.add((path, name))
                        if group=="supp_tables" and table_keys is not None:
                            for value in sheet.values():
                                table_keys.update(citekeys(value))
                if group=="supp_tables" and (path, name) not in sheets:
                    known = False
            if group.endswith("figures"):
                tags = entry.get("panels")
                panels.setdefault(entry["id"], None)
                if isinstance(tags, list) and tags:
                    panels[entry["id"]] = len(tags)
    return {**totals, "files_on_disk":len(files), "named_worksheets":len(sheets),
            "supp_table_keys_observable":known, "declared_panels":panels, "source":plan}


def science_ready(project):
    from .state import State
    state = State(project)
    full = project/"07_manuscript/full_manuscript.md"
    return (full.is_file() and full.stat().st_size > 0 and
            (not state.exists() or state.load().current[:3] >= "S17" or state.is_done("S17_assemble")))


def metrics_report(project, layer="science", final=False, section=None, *, reassess=False):
    from .benchmark import SCIENCE, JOURNAL, dossier
    from .maturity import enabled
    legacy = not reassess and not enabled(project)
    if layer not in {"science","journal"} or (final and (layer!="journal" or section)):
        raise ValueError("Final metrics require the journal layer and the complete upload")
    if reassess and (section or layer!="science" or not science_ready(project)):
        raise ValueError("Reassess the complete science manuscript after assembly at S17")
    if not legacy and layer=="science" and not science_ready(project):
        return {"layer":layer, "attention":{}, "words":{}, **dict.fromkeys(SOURCES),
                "comparison_status":"Deferred until the complete science manuscript is assembled at S17"}
    current = layer=="science" and not section and (reassess or current_rules(project))
    data = final_metrics(project, legacy=legacy) if final else markdown_metrics(project, layer, section,
                                                                              legacy=legacy, current=current)
    data["library"] = (len({row["citekey"] for row in load(project,"06_refs/library.json")["entries"]})
                       if (project/"06_refs/library.json").is_file() else None)
    data["layer"] = "journal_final" if final else layer
    data["basis"] = ("MedPaper local estimate of Introduction, Methods, Results and Discussion prose. "
                     "Excludes headings, abstract, bibliography, displays and recognized citation markers. "
                     "Supplementary Methods and identifiable table citekeys are separate. "
                     "This estimate does not use Word. Verify the upload scope and counts in the journal portal.")
    if layer=="science" and not legacy and section:
        data.update(attention={}, comparison_status="Use the complete assembled manuscript for comparisons")
        return data
    doc = dossier(project,layer) if (project/(JOURNAL if layer=="journal" else SCIENCE)).is_file() else {}
    if layer=="science" and not legacy:
        doc = _observations(project,doc,current=current)
    if not legacy and not section:
        data["comparison"] = {}
        if final:
            data["displays"] = _displays(project, layer)
    if current:
        data["signals"] = {}
        data["advisories"] = {"library": {"actual": data["library"], "search_signal": 45},
                              "main_reference_total": {"actual": data["main_reference_total"], "range": list(BAND)}}
    data["attention"] = attention(data,doc,legacy=legacy,comparison=data.get("comparison"),signals=data.get("signals"))
    if current:
        displays = data.get("displays") or {}
        question_map = doc.get("adaptation", {}).get("displays", {}).get("question_map")
        results = set(displays.get("result_display_ids", []))
        displays["distinct_result_questions"] = (
            sum(bool(results.intersection(item.get("display_ids", []))) for item in question_map.values())
            if isinstance(question_map, dict) and question_map and "result_display_ids" in displays else None)
        if len(displays.get("result_formats") or []) <= 1:
            data["signals"].setdefault("displays", []).append("result_formats")
        data["joint_review"] = len(data["signals"]) >= 2
    closest = next((row for row in doc.get("comparators", []) if row.get("citekey")==doc.get("closest_citekey")),None)
    if closest:
        obs = closest["observations"]
        data["closest"] = {"citekey":closest["citekey"], "body_word_total":_body_words(obs),
                           "count_unit":obs.get("count_unit"), "count_method":obs.get("count_method"),
                           **{key:obs.get(key) for key in ("words","citations","main_total","main_reference_total",
                                                          "main_figures","main_tables","supp_figures","supp_tables",
                                                          "supplement_access")}}
        data["closest"]["observed_panels"] = {
            item["id"]: item.get("panel_count") if item.get("view")=="inspected" else None
            for item in obs.get("display_inventory") or [] if item.get("kind","").endswith("figure")}
        if current:
            data["closest"]["result_figures"] = data["comparison"]["result_figures"]["displays"]["by_study"].get(closest["citekey"])
            data["closest"].update({k:obs[k] for k in ("conflicting_reference_ids", "uncertain_citations",
                                    "introduction_candidates", "confirmed_introduction", "reviewed_fields") if k in obs})
    if section:
        data["attention"] = {k:v for k,v in data["attention"].items() if k==section}
    if final:
        source = markdown_metrics(project,"journal",legacy=legacy)
        fields = (*BODY, "main_total", "supplementary")
        if not legacy:
            fields += ("main_reference_total",)
        data["integration"] = {k:source[k] for k in ("source", *fields)}
        data["differences"] = {k:[source.get(k), data.get(k)] for k in fields
                               if source.get(k) is not None and source.get(k)!=data.get(k) and (data.get(k) is not None or source[k])}
    return data
