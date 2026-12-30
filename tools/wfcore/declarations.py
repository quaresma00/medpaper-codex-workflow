"""Journal declarations: discover candidate clauses, reconcile facts and check actual destinations."""
from __future__ import annotations

import re
from . import journalcontext as jc
from .packagefreeze import _safe_path
from .readiness import load
from .submission import AUTHOR_FACTS, MANIFEST, docx_sections
from .submissionlayout import _declaration_labels, declaration_key, same_statement

# These are retrieval hints, not universal manuscript sections or determinations of applicability.
TERMS = {
    "funding": r"\bfunding\b|financial support|sources? of (?:support|finance)|sponsor.s role|role of (?:the )?(?:sponsor|funder)|经费|资助",
    "conflicts": r"competing interests?|conflicts? of interests?|financial disclosures?|declarations? of interests?|利益冲突",
    "ethics_approval": r"ethic(?:s|al) (?:committee|review|approval|statement|clearance)|research ethics|institutional review board|\birb\b|伦理",
    "informed_consent": r"informed consent|consent (?:to|for) participat|知情同意",
    "consent_for_publication": r"consent (?:for publication|to publish)|publication consent|发表同意",
    "data_availability": r"data (?:availability|accessibility|sharing|access)|availability of data|数据可用|数据共享",
    "code_availability": r"code (?:sharing|availability)|availability of code|代码可用",
    "author_contributions": r"authors?[’']? contributions?|contributorship|CRediT (?:roles?|taxonomy)|作者贡献",
    "acknowledgements": r"\backnowledg[e]?ments?\b|致谢",
    "trial_registration": r"(?:trial|study|protocol) registration|注册号",
    "ai_use": r"generative (?:ai|artificial intelligence)|ai[- ]assisted|use of (?:ai|artificial intelligence)\b|生成式人工智能",
}
PLACES = {"title_page", "end_matter", "methods", "cover_letter", "statements", "supplement", "portal", "author"}
STATEMENTS = "08_submission/integration/statements.md"
MAIN = "08_submission/integration/full_manuscript.md"
BODY = "Declarations and Statements"
_PLACES = {
    "title_page": r"title[ -]page|first page|题名页|首页",
    "methods": r"\bmethods?\b|方法",
    "end_matter": (r"end (?:of|matter)|declarations? (?:section|heading)|(?:in|under) (?:the )?"
                   r"(?:statements and )?declarations?|before (?:the )?references|after (?:the )?"
                   r"(?:discussion|conclusions?)|文末|声明(?:部分|章节|标题)"),
    "cover_letter": r"cover(?:ing)? letter|投稿信",
    "statements": r"separate|standalone|independent file|单独",
    "supplement": r"supplement|appendi[xc]|additional file|支持材料|补充",
    "portal": r"portal|submission (?:system|site|form)|online|editorial manager|系统",
}


def _strict(project):
    return (project/jc.CONTEXT).is_file() and load(project,jc.CONTEXT).get("declaration_schema") == 2


def selected(row):
    """An elected statement is a real deliverable, including where a guideline is silent."""
    return bool(not row.get("superseded_by") and row.get("status") != "not_applicable"
                and (row.get("status") == "required" or row.get("check",{}).get("included") is True))


def active(project, req):
    if items(req):
        return True
    if (project/jc.CONTEXT).is_file() and load(project, jc.CONTEXT).get("declaration_schema") in (1,2):
        return True
    from .state import State, version_tuple
    st = State(project)
    record = st.load().data if st.exists() else {}
    return version_tuple(str(record.get("engine_pin") or record.get("pipeline_version") or "0")) >= (1, 36, 0)


def discover(project, context, *, field=None, full=False, texts=None):
    """Show where to read, never assign an obligation by regex."""
    found = []
    if field and field not in TERMS:
        raise ValueError("Unknown search field. Use journal.py show --find for free text.")
    for sid, source in context.get("sources", {}).items():
        text = texts.get(sid) if texts is not None else None
        if text is None:
            text = _safe_path(project, source["text"])[1].read_text(encoding="utf-8")
        for name, pattern in TERMS.items():
            if field and field != name:
                continue
            if context.get("declaration_schema")==2 and name=="consent_for_publication":
                pattern += r"|subject consent"
            if texts is not None:
                if re.search(pattern, text, re.I):
                    found.append({"field": name, "source_id": sid})
                continue
            matches = list(re.finditer(pattern, text, re.I))
            if not matches:
                continue
            found.append({"field": name, "source_id": sid, "kind": source.get("source_kind", "guide"),
                          "count": len(matches), "examples": [
                              {"line": text.count("\n", 0, m.start()) + 1,
                               "context": " ".join(text[max(0, m.start()-64):m.end()+110].split())}
                              for m in (matches if full else matches[:1])]})
    return found


def items(req):
    return [r for r in req.get("guide_rules", []) if isinstance(r, dict) and not r.get("superseded_by")
            and isinstance(r.get("check"), dict) and r["check"].get("type") == "declaration"]


def pending(req):
    return [{"id": r["id"], "field": r["check"]["field"], "at": r["check"]["at"],
             "action": "author only" if r["check"]["at"] == "author" else "verify in submission portal"}
            for r in items(req) if selected(r) and r["check"].get("at") in {"author","portal"}]


def portal_fields(req, facts):
    return {c["field"]: _fact(facts,c) for r in items(req) if selected(r)
            and (c := r["check"]).get("at") == "portal" and c.get("field") != "ai_use"}


def _evidence(row, key, at):
    """Content required by a guide can have a location chosen by the project."""
    c, quote = row["check"], _normal(row.get("quote",""))
    if "included" in c and type(c["included"]) is not bool:
        raise ValueError("included must be a boolean")
    if row["status"] == "not_applicable" and c.get("included"):
        raise ValueError("An inapplicable clause cannot approve a selected statement")
    if row["status"] == "required" and c.get("included") is False:
        raise ValueError("Do not exclude an applicable mandatory statement")
    if not selected(row) or at == "author":
        return
    basis = c.get("placement_basis")
    if basis not in {"guide_required","guide_allowed","editorial"}:
        raise ValueError("Record placement_basis independently of the content obligation")
    if row["status"] == "unspecified" and basis != "editorial":
        raise ValueError("An unspecified clause cannot establish a journal location")
    if basis == "editorial":
        if not (row.get("evidence_note") or row.get("reason") or "").strip():
            raise ValueError("Explain the editorial location choice")
    elif at in _PLACES:
        phrase = _normal(c.get("location_phrase",""))
        if phrase and phrase.casefold() not in quote.casefold():
            raise ValueError("location_phrase is absent from the quoted clause")
        if not re.search(_PLACES[at],quote,re.I) and not (len(phrase)>=4 and row.get("evidence_note")):
            raise ValueError("Cite the actual location or use editorial placement")
        if basis == "guide_required" and re.search(r"\b(?:may|optional|recommended)\b",quote,re.I) and not row.get("evidence_note"):
            raise ValueError("Explain why this location is mandatory despite permissive wording")
    if key in {"ethics_approval","informed_consent"} and not c.get("fact_scope"):
        raise ValueError("Distinguish source_collection, secondary_use and author_institution using fact_scope")
    if (key == "informed_consent" and re.search(TERMS["consent_for_publication"]+r"|subject consent",quote,re.I)
            and not re.search(r"participat|enrol|inclusion|recruit|参与|入组",quote,re.I)
            and row["status"] == "required"):
        raise ValueError("Publication permission alone cannot establish a participation consent requirement")
    if (key == "data_availability" and re.search(r"clinical trial|trial registr|临床试验",quote,re.I)
            and not (row.get("evidence_note") or "").strip()):
        raise ValueError("Explain applicability to this study design separately from trial data sharing")
    if at == "supplement" and not re.fullmatch(r"supp(?:lement)?[a-z0-9_]*", c.get("upload_role","")):
        raise ValueError("Select the specific supplemental submission upload_role")
    if "group_heading" in c:
        heading = _normal(c["group_heading"])
        if at != "end_matter" or not heading or heading.casefold() not in quote.casefold():
            raise ValueError("Bind a required group_heading to its actual end-matter clause")
    if "exact_wording" in c:
        wording = _normal(c["exact_wording"])
        if not wording or wording not in quote:
            raise ValueError("Bind exact_wording to a verbatim clause, not an invented requirement")


def validate(project, context, req, texts=None):
    if not active(project, req):
        return []
    errors, covered, required = [], set(), set()
    strict = context.get("declaration_schema") == 2
    word = req.get("word_count", {})
    main = req.get("limits",{}).get("main",{})
    if (main.get("value",word.get("limit")) is not None and main.get("status","required") == "required"
            and word.get("scope_status") not in {"explicit","ambiguous"}):
        errors.append("Record word_count.scope_status and what this journal includes before applying its main limit")
    candidates = {(hit["source_id"],hit["field"]) for hit in discover(project, context, texts=texts)}
    target = load(project, jc.TARGET)
    title = target.get("submission_layout", {}).get("title_page_statements") or {}
    configured = {declaration_key(x["field"]): x["label"] for x in title.get("fields", [])}
    for row in req["guide_rules"]:
        if not isinstance(row, dict) or row.get("topic") != "statements":
            continue
        check = row.get("check", {})
        if not isinstance(check, dict):
            continue
        if check.get("type") == "manual" and check.get("field") and check["field"] != "ai_use":
            if not check.get("roles") or not check.get("reason"):
                errors.append(f"{row['id']}: explain which actual form or non-text artifact needs a manual review")
            else:
                covered.add((row["source_id"],declaration_key(check["field"])))
        if row.get("superseded_by") and check.get("type") == "declaration":
            covered.add((row["source_id"],declaration_key(check["field"])))
    for row in items(req):
        c = row["check"]
        key, at = c.get("field"), c.get("at")
        label = c.get("label", "")
        if row.get("topic") != "statements" or not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", key):
            errors.append(f"{row.get('id')}: use a statements rule with one declaration field")
            continue
        key = declaration_key(key)
        if strict:
            try:
                _evidence(row,key,at)
            except (TypeError,ValueError,AttributeError) as exc:
                errors.append(f"{row['id']}: {exc}")
        if "fact_scope" in c and (key not in {"ethics_approval", "informed_consent"} or
                c["fact_scope"] not in ("source_collection", "secondary_use", "author_institution")):
            errors.append(f"{key}: invalid ethics/participation fact_scope")
        if c.get("fact_scope") == "author_institution" and not str(row.get("evidence_note") or "").strip():
            errors.append(f"{key}: explain which local institutional fact the quoted clause explicitly requires")
        pair = (row.get("source_id"), key)
        if pair in candidates and not re.search(TERMS[key], row.get("quote",""), re.I) and not row.get("evidence_note"):
            errors.append(f"{key}: quote the corresponding clause or explain its specific wording in evidence_note")
        covered.add(pair)
        if row.get("status") in {"unspecified", "not_applicable"}:
            if (row["status"] == "unspecified" and key in TERMS
                    and re.search(TERMS[key], row.get("quote",""), re.I)
                    and re.search(r"\b(?:must|required|mandatory|shall)\b",row["quote"],re.I)):
                errors.append(f"{key}: the quoted clause contains a requirement. Resolve applicability before sealing")
            if not selected(row):
                continue
        if at not in PLACES or not isinstance(label, str):
            errors.append(f"{key}: identify the actual journal destination")
            continue
        if key == "ai_use" and at != "author":
            errors.append("Leave AI-use decisions exclusively to the author")
        if at == "author" and key != "ai_use":
            errors.append(f"{key}: map the output, portal field or signed form, do not defer ordinary statements")
        if at in {"end_matter", "statements", "title_page"} and not label.strip():
            errors.append(f"{key}: specify the journal label")
        if not isinstance(c.get("details", []), list) or any(not isinstance(x,str) or not x.strip() for x in c.get("details", [])):
            errors.append(f"{key}: details must list actual fact keys, never example values")
        if "order" in c and (type(c["order"]) is not int or c["order"] < 1 or not label.strip()):
            errors.append(f"{key}: explicit declaration order needs a positive position and label")
        if not selected(row):
            continue
        required.add((key, at))
        if at == "title_page" and configured.get(key) != label:
            errors.append(f"{key}: required title-page field/label missing from submission_layout.title_page_statements")
    for sid, key in sorted(candidates - covered):
        errors.append(f"{sid}: assess {key} in guide_rules, including applicability. Read journal.py declarations --field {key}")
    parent = target.get("main_text_headings",{}).get(BODY,"").strip().casefold()
    if (parent in {"acknowledgements","acknowledgments"}
            and not any(r.get("status") == "required" and r.get("topic") == "statements"
                        and not r.get("superseded_by") and parent in r.get("quote","").casefold()
                        and r.get("check",{}).get("group_heading","").casefold() == parent
                        for r in req["guide_rules"])):
        errors.append("Do not map all declarations to Acknowledgements without an applicable required grouping clause")
    for key in configured:
        if (key, "title_page") not in required:
            errors.append(f"{key}: title-page placement lacks a current selected declaration clause")
    if strict:
        from .submissionlayout import declaration_settings, declaration_headings
        declaration_settings(project,target,req)
        declaration_headings(target,req)
    return errors


def _normal(text):
    return " ".join(text.split()).strip()


def _has_detail(value, part):
    if not isinstance(part, str) or not part.strip():
        return False
    # A numeric fragment of a longer approval or grant ID is not the confirmed ID.
    part = _normal(part)
    if re.search(r"\d", part):
        return bool(re.search(r"(?<![\w/-])(?<!\d\.)" + re.escape(part) + r"(?![\w/-]|\.\d)", value))
    return part in value


def _fact(facts, c):
    key = c["field"]
    keys = ("informed_consent","consent_to_participate") if declaration_key(key) == "informed_consent" else (key,)
    values = []
    for k in keys:
        if not isinstance(facts.get(k), str) or not facts[k].strip():
            continue
        text = _normal(facts[k])
        before, delim, after = text.partition(":")
        values.append(after.strip() if delim and before.strip().casefold() in _declaration_labels(key, c.get("label","")) else text)
    if len(set(values)) > 1:
        raise ValueError("Conflicting participation consent facts")
    value = values[0] if values else ""
    if value.casefold().strip(" .[]") in {"", "pending", "unknown", "tbc", "tbd", "todo", "placeholder"}:
        raise ValueError(f"{key}: missing confirmed author fact")
    for detail in c.get("details", []):
        parts = facts.get(detail)
        if not isinstance(parts, list):
            parts = [parts]
        if not parts or any(not _has_detail(value, x) for x in parts):
            raise ValueError(f"{key}: missing or inconsistent guide-required detail {detail}")
    return value


def _contains(text, c, value, *, boundaries=None):
    """Require the actual statement immediately under its label, not a mention elsewhere."""
    lines = [re.sub(r"^#{1,6}\s+", "", line.strip()).replace("**","")
             for line in text.splitlines() if line.strip()]
    label = c.get("label", "").strip().rstrip(":")
    wording = _normal(c.get("exact_wording",""))
    if wording and not same_statement(c["field"],wording,value):
        raise ValueError("Guide wording conflicts with the confirmed fact")
    if not label:
        if len(re.findall(r"(?<!\w)" + re.escape(wording or value) + r"(?!\w)", _normal("\n".join(lines)))) != 1:
            raise ValueError("confirmed statement missing or duplicated")
        return
    matches = []
    for i, line in enumerate(lines):
        m = re.fullmatch(re.escape(label) + r"\s*(?:[:.]\s*(.*))?", line, re.I)
        if m:
            body = (m[1] or "").strip()
            for extra in lines[i+1:]:
                if same_statement(c["field"],_normal(body),value):
                    if boundaries is not None and _item_label(extra) not in boundaries:
                        raise ValueError(f"{label}: additional unconfirmed text under this heading")
                    break
                if body and not value.startswith(_normal(body) + " "):
                    break
                body = (body + " " + extra).strip()
            matches.append(_normal(body))
            position = i
    if len(matches) != 1 or not same_statement(c["field"], matches[0], value):
        raise ValueError(f"{label}: expected one correctly labelled statement matching confirmed text")
    if wording and matches[0] != wording:
        raise ValueError(f"{label}: the actual wording differs from the required exact wording")
    return position


def _check_order(seen, c, position):
    if "order" not in c:
        return
    group = seen.setdefault(c["at"], {})
    order = c["order"]
    if any((order - n) * (position - p) <= 0 and (order,position) != (n,p)
           for n,p in group.items()):
        raise ValueError("declaration order differs from the current guide")
    group[order] = position


def _block(project, text, at, req=None):
    from .manuscript_scope import chapters, chapter_names
    if at == "methods":
        names = chapter_names(["Methods","Materials and methods"],project,MAIN)
        blocks = [text[start:end] for name,_,start,end in chapters(text) if name in names]
        if len(blocks) != 1:
            raise ValueError("Expected exactly one Methods section")
        return blocks[0]
    from .journalspec import load as profile
    from .submissionlayout import declaration_headings, declaration_parents, declaration_settings
    if req is None:
        req = load(project,jc.REQUIREMENTS) if (project/jc.REQUIREMENTS).is_file() else {}
    target = profile(project)
    parents = declaration_parents(target)
    labels = declaration_headings(target,req)
    config = declaration_settings(project,target,req)
    groups, flat = [], []
    for name,start,body,end in chapters(text):
        if name in parents:
            groups.append((name,text[body:end]))
        elif name in labels:
            flat.append(text[start:end])
    if len(groups)>1 or (groups and flat):
        raise ValueError("Repeated declaration group or mixed grouped and flat items")
    if groups:
        title, block = groups[0]
        if not block.strip() or config["format"] == "flat":
            raise ValueError("Empty or disallowed declaration group")
        if config["format"] == "grouped" and title != config["heading"].casefold():
            raise ValueError("Wrong required declaration group heading")
        return block
    if config["format"]=="grouped" or not flat:
        raise ValueError("Missing declaration group or field heading")
    return "\n".join(flat)


def _item_label(line):
    return re.sub(r"^#{1,6}\s+","",line.strip().replace("**","")).partition(":")[0].strip().rstrip(".").casefold()


def _boundaries(project, c, target, req):
    if c["at"]=="end_matter" and _strict(project):
        from .submissionlayout import end_matter_titles
        return end_matter_titles(target,req)


def _source_match(statements, c, req, value):
    """One canonical source heading can feed distinct journal labels at several locations."""
    from .submissionlayout import _matched_statement
    key = declaration_key(c["field"])
    names = _declaration_labels(key,c.get("label","")) - {""}
    names.update(r["check"]["label"].strip().rstrip(":").casefold() for r in items(req)
                 if selected(r) and r["check"].get("label") and declaration_key(r["check"]["field"])==key)
    actual = [name for line in statements.splitlines() if (name := _item_label(line)) in names]
    if len(actual)!=1:
        raise ValueError(f"{c['label']}: expected one labelled source in statements.md")
    _contains(statements, {**c,"label":actual[0],"exact_wording":""}, value)
    _matched_statement(statements, key, actual[0], value)


def _inventory(text, target, req, where):
    """Read labelled items in the actual source/destination, independently of expected fields."""
    from .submissionlayout import declaration_headings, declaration_parents
    labels = declaration_headings(target,req)
    parents = declaration_parents(target)
    central = target.get("abbreviation_policy",{}).get("central",{})
    excluded = {"abbreviations","list of abbreviations",central.get("heading","Abbreviations").strip().casefold()}
    applicable = [r["check"] for r in items(req) if selected(r)]
    for check in applicable:
        if check.get("label") and (where == "source" or where == check["at"]):
            labels[check["label"].strip().rstrip(":").casefold()] = declaration_key(check["field"])
    expected = {declaration_key(c["field"]) for c in applicable
                if c["at"] == where or where == "source" and c["at"] not in {"author","portal"}}
    errors = []
    seen = set()
    for line in text.splitlines():
        line = line.strip().replace("**","")
        if not line:
            continue
        label = _item_label(line)
        if label in excluded or label in parents:
            continue
        key = labels.get(label)
        if key is None:
            if where in {"source","end_matter"} and re.match(r"^#{1,6}\s+",line):
                errors.append(f"{where}: map the actual heading {label} to its statement rule")
            continue
        if key in seen:
            errors.append(f"{where}: duplicate label for {key}")
        seen.add(key)
        if key not in expected:
            errors.append(f"{where}: unassessed {key}. Register the actual location and whether this is an editorial choice")
    return errors


def preflight(project, req, *, assembled=False):
    """Check the source now. Title-page text is inserted by the builder from the very same facts."""
    errors, seen = [], {}
    facts = load(project, AUTHOR_FACTS)
    statements = (project / STATEMENTS).read_text(encoding="utf-8")
    strict = _strict(project)
    if strict:
        target = load(project,jc.TARGET)
        errors.extend(_inventory(statements,target,req,"source"))
    if assembled:
        main = (project / MAIN).read_text(encoding="utf-8")
        if strict:
            from .submissionlayout import declaration_headings, declaration_parents
            from .manuscript_scope import chapters
            labels = set(declaration_headings(target,req)) | declaration_parents(target)
            if any(name in labels for name,*_ in chapters(main)):
                try:
                    errors.extend(_inventory(_block(project,main,"end_matter",req),target,req,"end_matter"))
                except ValueError as exc:
                    errors.append(str(exc))
    for row in items(req):
        c = row["check"]
        if not selected(row) or c["at"] == "author":
            continue
        try:
            value = _fact(facts, c)
            if c["at"] in {"title_page", "end_matter", "statements"}:
                if strict:
                    _source_match(statements,c,req,value)
                else:
                    _contains(statements, {**c,"exact_wording":""}, value)
            if assembled and c["at"] in {"end_matter", "methods"}:
                pos = _contains(_block(project, main, c["at"],req), c, value,
                                boundaries=_boundaries(project,c,target,req) if strict else None)
                _check_order(seen,c,pos)
        except (ValueError, OSError) as exc:
            errors.append(f"{row['id']}: {exc}")
    return errors



def _inputs(project, cache):
    if "declaration_inputs" not in cache:
        from .submissionlayout import policy
        cache["declaration_inputs"] = (load(project,jc.TARGET),load(project,jc.REQUIREMENTS),
            [x for x in load(project,MANIFEST)["items"] if x.get("upload",True) is not False],
            policy(project),load(project,AUTHOR_FACTS))
    return cache["declaration_inputs"]


def _file(check, manifest, layout):
    at = check["at"]
    role = {"title_page":"title_page" if layout["separate_title_page"] else "manuscript",
            "methods":"manuscript","end_matter":"manuscript","supplement":check.get("upload_role")}.get(at,at)
    files = [x["file"] for x in manifest if (x["role"] == role or
             role=="statements" and x["role"]=="declarations")
             and ("upload_file" not in check or x["file"]==check["upload_file"])]
    if len(files) != 1:
        raise ValueError(f"Expected one declared {role} upload. Specify upload_file when several share this role")
    return files[0]


def _read(project, rel, cache):
    docs = cache.setdefault("declaration_docs",{})
    if rel not in docs:
        from .journalspec import aliases
        from .submissionlayout import declaration_headings, declaration_parents
        target,req,*_ = _inputs(project,cache)
        path = _safe_path(project,rel)[1]
        if path.suffix.lower() != ".docx":
            raise ValueError(f"{rel}: use a source-bound manual rule for a non-DOCX upload")
        mapping = {v.casefold():k for k,v in aliases(target).items()}
        mapping.update(req.get("section_aliases",{}))
        mapping.update({name:BODY for name in declaration_headings(target,req)})
        mapping.update({name:BODY for name in declaration_parents(target)})
        docs[rel] = docx_sections(path,mapping)
    return docs[rel]


def _check_headings(project, rel, cache):
    """Read actual H1 paragraphs. Never count the title-page banner as the end group."""
    if "end_structure" in cache:
        return
    from docx import Document
    from docx.oxml.ns import qn
    from .submissionlayout import declaration_settings, declaration_headings, declaration_parents
    target,req,*_ = _inputs(project,cache)
    settings = declaration_settings(project,target,req)
    parents = declaration_parents(target)
    labels = declaration_headings(target,req)
    doc = Document(_safe_path(project,rel)[1])
    rows = [(p.text.strip().rstrip(":").casefold(),p.style.style_id if p.style else "",
             [n.get(qn("w:name"),"") for n in p._p.iter(qn("w:bookmarkStart"))])
            for p in doc.paragraphs if p.text.strip()]
    explicit = any(marker.startswith("medpaper_section_") for _,_,markers in rows for marker in markers)
    grouped, flat = [], []
    for title,style,markers in rows:
        if any(m.startswith("medpaper_admin_") for m in markers):
            continue
        if not (any(m.startswith("medpaper_section_") for m in markers) if explicit else
                style in {"Heading1","SectionHeading"}):
            continue
        if title in parents:
            grouped.append(title)
        elif title in labels:
            flat.append(title)
    if len(grouped)>1 or len(flat)!=len(set(flat)) or (flat and grouped):
        raise ValueError("Actual Word contains repeated or mixed declaration groups")
    expected = [r for r in items(req) if selected(r) and r["check"]["at"]=="end_matter"]
    if settings["format"]=="grouped" and expected and grouped != [settings["heading"].casefold()]:
        raise ValueError("Actual Word is missing the required declaration group heading")
    if grouped and settings["format"]=="flat":
        raise ValueError("Unexpected parent heading in a flat declaration layout")
    if _strict(project):
        _,sections,_ = _read(project,rel,cache)
        if grouped and not sections.get(BODY,"").strip():
            raise ValueError("Empty declaration group in Word")
        if expected and not (grouped or flat):
            raise ValueError("Expected a structural declaration heading in Word")
    cache["end_structure"] = (grouped,flat)


def final(project, row, cache):
    """Check the actual upload, including its real structural location and wording."""
    c = row["check"]
    if not selected(row) or c["at"] in {"author","portal"}:
        return
    at = c["at"]
    target,req,manifest,layout,facts = _inputs(project,cache)
    rel = _file(c,manifest,layout)
    _,sections,full = _read(project,rel,cache)
    if at=="end_matter":
        _check_headings(project,rel,cache)
    part = {"end_matter":BODY,"methods":"Methods",
            "title_page":None if layout["separate_title_page"] else "front"}.get(at)
    position = _contains(sections.get(part,"") if part else full,c,_fact(facts,c),
                         boundaries=_boundaries(project,c,target,req))
    _check_order(cache.setdefault("declaration_order",{}),c,position)
    cache.setdefault("statement_locations",{})[row["id"]] = rel


def final_inventory(project, cache):
    """Catch a visible statement without a matching rule, even when every listed rule passed."""
    if not _strict(project):
        return []
    errors = []
    target,req,manifest,layout,facts = _inputs(project,cache)
    for row in manifest:
        role,rel = row["role"],row["file"]
        if not rel.lower().endswith(".docx"):
            continue
        scopes = {"manuscript":[("title_page","front"),("methods","Methods"),("end_matter",BODY)],
                  "title_page":[("title_page",None)],"cover_letter":[("cover_letter",None)],
                  "statements":[("statements",None)],"declarations":[("statements",None)]}.get(role,[])
        if role.startswith(("supplement","supp_")) or row.get("supplemental") is True:
            scopes = [("supplement",None)]
        if not scopes:
            continue
        _,sections,full = _read(project,rel,cache)
        if role=="manuscript":
            _check_headings(project,rel,cache)
        for at,part in scopes:
            view = sections.get(part,"") if part else full
            scoped = {"guide_rules":[r for r in items(req) if selected(r) and r["check"]["at"]==at
                                      and _file(r["check"],manifest,layout)==rel]}
            errors.extend(f"{rel}: {e}" for e in _inventory(view,target,scoped,at))
    return errors


_TITLES = {"funding":"资助","conflicts":"利益冲突","ethics_approval":"伦理审批","informed_consent":"参与知情同意",
           "consent_for_publication":"可识别材料发表许可","data_availability":"数据可用性","code_availability":"代码可用性",
           "author_contributions":"作者贡献","acknowledgements":"致谢","trial_registration":"试验注册","ai_use":"作者控制事项"}
_AT = {"methods":"方法","title_page":"首页","end_matter":"文末","cover_letter":"投稿信",
       "statements":"独立声明文件","supplement":"补充文件","portal":"投稿系统","author":"作者决定"}
_BASIS = {"editorial":"编辑选择","guide_required":"指南指定","guide_allowed":"指南允许，项目选用"}


def summary(project):
    """A compact current-file explanation in the existing author handoff, never in an upload."""
    if not (project/jc.REQUIREMENTS).is_file():
        return ""
    req = load(project,jc.REQUIREMENTS)
    rows = items(req)
    if not rows and not _strict(project):
        return ""
    lines = ["| 项目 | 实际文件与位置 | 内容及位置依据 | 未解决事项 |","|---|---|---|---|"]
    cache = {}
    for row in rows:
        c = row["check"]
        at = c.get("at")
        field = declaration_key(c["field"])
        title = _TITLES.get(field,c.get("label") or field.replace("_"," "))
        if not selected(row):
            if at in _AT and row["status"] in {"allowed","recommended","unspecified"}:
                choice = {"allowed":"期刊允许，未选用","recommended":"期刊建议，未选用",
                          "unspecified":"指南未规定，未另列"}[row["status"]]
                lines.append(f"| {title} | {_AT[at]} | {choice} | — |")
            continue
        note = "—"
        position = _AT[at]
        source = {"required":"内容必需","recommended":"建议列明","allowed":"可选","unspecified":"未规定，项目列入"}[row["status"]]
        if at in {"portal","author"}:
            note = "待系统核实" if at=="portal" else "由作者处理"
        else:
            try:
                final(project,row,cache)
                name = cache["statement_locations"][row["id"]].rsplit("/",1)[-1]
                position = f"{name} · {position}" + (f" · {c['label']}" if c.get("label") else "")
            except (OSError,ValueError,TypeError,KeyError) as exc:
                position = "未核实"
                note = str(exc)
            source += "，" + _BASIS.get(c.get("placement_basis"),"旧规则未区分位置依据")
        source += "（" + row.get("locator",row["id"]) + "）"
        lines.append("| " + " | ".join(_normal(x).replace("|","／") for x in (title,position,source,note)) + " |")
    try:
        issues = final_inventory(project, cache)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        issues = [str(exc)]
    for issue in dict.fromkeys(issues):
        message = _normal(issue).replace("|","／")
        lines.append(f"| 声明清点 | 待核对 | 核对实际交付件 | {message} |")
    return "\n".join(lines) if len(lines)>2 else ""
