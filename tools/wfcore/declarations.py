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
PLACES = {"title_page", "end_matter", "methods", "cover_letter", "statements", "portal", "author"}
STATEMENTS = "08_submission/integration/statements.md"
MAIN = "08_submission/integration/full_manuscript.md"
BODY = "Declarations and Statements"


def active(project, req):
    if items(req):
        return True
    if (project/jc.CONTEXT).is_file() and load(project, jc.CONTEXT).get("declaration_schema") == 1:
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
            for r in items(req) if r.get("status") == "required" and r["check"].get("at") in {"author","portal"}]


def portal_fields(req, facts):
    return {c["field"]: _fact(facts,c) for r in items(req) if r["status"] == "required"
            and (c := r["check"]).get("at") == "portal" and c.get("field") != "ai_use"}


def validate(project, context, req, texts=None):
    if not active(project, req):
        return []
    errors, covered, required = [], set(), set()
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
        if row.get("status") != "required":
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
            errors.append(f"{key}: title-page placement lacks a required current declaration clause")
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


def _contains(text, c, value):
    """Require the actual statement immediately under its label, not a mention elsewhere."""
    lines = [re.sub(r"^#{1,6}\s+", "", line.strip()).replace("**","")
             for line in text.splitlines() if line.strip()]
    label = c.get("label", "").strip().rstrip(":")
    if not label:
        if _normal("\n".join(lines)).count(value) != 1:
            raise ValueError("confirmed statement missing or duplicated")
        return
    matches = []
    for i, line in enumerate(lines):
        m = re.fullmatch(re.escape(label) + r"\s*(?:[:.]\s*(.*))?", line, re.I)
        if m:
            body = (m[1] or "").strip()
            for extra in lines[i+1:]:
                if _normal(body) == value or (body and not value.startswith(_normal(body) + " ")):
                    break
                body = (body + " " + extra).strip()
            matches.append(_normal(body))
            position = i
    if len(matches) != 1 or not same_statement(c["field"], matches[0], value):
        raise ValueError(f"{label}: expected one correctly labelled statement matching confirmed text")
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


def _block(project, text, at):
    from .manuscript_scope import chapters, chapter_names
    key = BODY if at == "end_matter" else "Methods"
    names = chapter_names([key, "Declarations", "Statements and Declarations"] if at == "end_matter" else [key, "Materials and methods"], project, MAIN)
    blocks = [text[start:end] for name, _, start, end in chapters(text) if name in names]
    if len(blocks) != 1:
        raise ValueError(f"Expected exactly one {key} section")
    return blocks[0]


def preflight(project, req, *, assembled=False):
    """Check the source now. Title-page text is inserted by the builder from the very same facts."""
    errors, seen = [], {}
    facts = load(project, AUTHOR_FACTS)
    statements = (project / STATEMENTS).read_text(encoding="utf-8")
    for row in items(req):
        c = row["check"]
        if row["status"] != "required" or c["at"] == "author":
            continue
        try:
            value = _fact(facts, c)
            if c["at"] not in {"portal", "methods", "cover_letter"}:
                _contains(statements, c, value)
            if assembled and c["at"] in {"end_matter", "methods"}:
                pos = _contains(_block(project, (project / MAIN).read_text(encoding="utf-8"), c["at"]), c, value)
                _check_order(seen,c,pos)
        except (ValueError, OSError) as exc:
            errors.append(f"{row['id']}: {exc}")
    return errors


def final(project, row, cache):
    """Check the actual upload, including which part of the manuscript contains a declaration."""
    from .journalspec import aliases
    from .submissionlayout import policy
    c = row["check"]
    at = c["at"]
    if at in {"author", "portal"} or row["status"] != "required" and not c.get("included"):
        return
    facts = load(project, AUTHOR_FACTS)
    value = _fact(facts, c)
    if "declaration_layout" not in cache:
        cache["declaration_layout"] = policy(project)
    layout = cache["declaration_layout"]
    role = {"title_page": "title_page" if layout["separate_title_page"] else "manuscript",
            "methods":"manuscript", "end_matter":"manuscript"}.get(at, at)
    if role not in cache.setdefault("declaration_docs", {}):
        files = [x["file"] for x in load(project, MANIFEST)["items"]
                 if x.get("upload", True) is not False and (x["role"] == role or
                    role == "statements" and x["role"] == "declarations")]
        if len(files) != 1:
            raise ValueError(f"Expected one declared {role} upload")
        path = _safe_path(project, files[0])[1]
        if path.suffix.lower() != ".docx":
            raise ValueError(f"{role}: use a source-bound manual rule for a non-DOCX upload")
        mapping = {v.casefold(): k for k, v in aliases(load(project, jc.TARGET)).items()}
        mapping.update(load(project, jc.REQUIREMENTS).get("section_aliases",{}))
        cache["declaration_docs"][role] = docx_sections(path, mapping)
    _, sections, full = cache["declaration_docs"][role]
    part = {"end_matter": BODY, "methods":"Methods","title_page":"front"}.get(at)
    position = _contains(sections.get(part,"") if part else full, c, value)
    _check_order(cache.setdefault("declaration_order",{}), c, position)
