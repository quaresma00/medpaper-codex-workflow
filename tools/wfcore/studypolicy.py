"""Source-specific author choices for ethics and consent, independent access evidence."""
import hashlib
import json
from pathlib import Path
from .readiness import load, atomic_json
from .packagefreeze import _safe_path, _sha256

CONTEXT = "01_protocol/idea.json"
REPORT = "01_protocol/governance.json"


OPTIONS = {
    "ethics": {"approved":"已获伦理审批", "exempt":"已由机构正式认定豁免",
               "not_required":"本次使用无需另行伦理审查", "pending":"尚未获批或正在申请", "unsure":"尚不确定"},
    "consent": {"obtained":"已取得研究参与知情同意", "waived":"已获正式知情同意豁免",
                "not_required":"本次使用无需另行取得知情同意", "pending":"需要但尚未取得", "unsure":"尚不确定"},
}
STATEMENTS = {
    "ethics": {"approved":"The study received ethics approval.",
               "exempt":"The responsible institution determined that the study was exempt from ethics review.",
               "not_required":"No additional ethics review was required for this use of the data."},
    "consent": {"obtained":"Informed consent to participate was obtained.",
                "waived":"The requirement for informed consent to participate was formally waived.",
                "not_required":"No additional informed consent was required for this use of the data."},
}


def _key(idea, row):
    ctx = idea["research_context"]
    basis = [idea.get("design"), ctx.get("jurisdiction"), ctx.get("vulnerable_groups"),
             {k:row.get(k) for k in ("name","type","identifiability","access","third_party","version","population")}]
    return hashlib.sha256(json.dumps(basis,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


FIELDS = {"ethics": "ethics_approval", "consent": "informed_consent"}


def public_source(row):
    return (row.get("type") == "public_database"
            and row.get("identifiability") in ("anonymous", "deidentified"))


def institutional_fields(project):
    """A required statement alone does not imply a missing local committee decision."""
    from . import journalcontext as jc
    from .declarations import items
    from .submissionlayout import declaration_key
    if jc.enabled(project):
        seal = jc.current(project).get("seal", {})
        if seal.get("configs", {}).get(jc.REQUIREMENTS) != jc.projection(project, jc.REQUIREMENTS):
            raise ValueError("Seal the current journal requirements before asking for author decisions")
    req = load(project, jc.REQUIREMENTS)
    return {declaration_key(r["check"]["field"]) for r in items(req)
            if r.get("status") == "required" and r.get("topic") == "statements"
            and r["check"].get("fact_scope") == "author_institution"}


def at_authors(project):
    from .state import State
    from .revision import permits
    state = State(project)
    return ((state.exists() and state.load().current == "S21_authors")
            or permits(project, "S21_authors"))


def assess(project: Path, answers=None, *, authors=None) -> dict:
    idea = load(project, CONTEXT); context = idea.get("research_context", {})
    rows = context.get("sources", [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("research_context.sources must list each actual data source")
    author_stage = at_authors(project) if authors is None else authors
    local_fields = institutional_fields(project) if author_stage and any(map(public_source, rows)) else set()
    questions, sources, availability, prompts = [], [], [], []
    old = load(project,REPORT) if (project/REPORT).is_file() else {}
    known = {r.get("key"):r.get("confirmed",{}) for r in old.get("sources",[]) if r.get("key")}
    updates = {} if answers is None else answers
    if not isinstance(updates,dict): raise ValueError("Use the source keys returned by --questions")
    seen = set()
    if not idea.get("design"): questions.append("design: state the actual study design")
    if not context.get("jurisdiction"): questions.append("jurisdiction: identify the applicable location/institution policy, not a default US rule")
    if type(context.get("vulnerable_groups")) is not bool: questions.append("vulnerable_groups: establish whether vulnerable participants are involved")
    if not context.get("sources"): questions.append("sources: identify every source, including any local clinical validation cohort")
    for row in rows:
        name = row.get("name", "unnamed source"); problems = []
        if not str(row.get("name") or "").strip():
            problems.append("Name each actual data source")
        public = public_source(row)
        uncertain = (row.get("type") in (None, "", "unknown") or
                     (row.get("type") == "public_database" and
                      row.get("identifiability") not in ("anonymous", "deidentified", "coded", "identifiable")))
        if uncertain:
            problems.append(f"{name}: check official documentation for source type and identifiability first")
        for field in ("type", "identifiability", "access", "redistribution"):
            if not row.get(field): problems.append(f"{name}.{field}: establish from the actual source")
        if type(row.get("third_party")) is not bool: problems.append(f"{name}.third_party: establish source ownership")
        evidence = row.get("policy_evidence", [])
        if not isinstance(evidence, list) or any(not isinstance(r, dict) for r in evidence):
            raise ValueError(f"{name}: policy_evidence must be a list of source records")
        valid = []
        for record in evidence:
            try:
                rel, file = _safe_path(project, record.get("file", ""))
                quote = str(record.get("excerpt", ""))
                if (not record.get("source") or not record.get("retrieved_at") or not file.is_file()
                        or _sha256(file).casefold() != str(record.get("sha256", "")).casefold()
                        or len(quote) < 12 or quote not in file.read_text(encoding="utf-8")):
                    raise ValueError("source/excerpt/hash/date missing or changed")
                valid.append(record)
            except (OSError, ValueError) as exc: problems.append(f"{name}: policy evidence {exc}")
        if not valid:
            problems.append(f"{name}: verify the actual access and redistribution conditions")
        key = _key(idea,row)
        if key in seen or any(r["name"]==name for r in sources):
            problems.append(f"{name}: give distinct data sources distinct names")
        seen.add(key)
        patch = updates.get(key,{})
        if not isinstance(patch,dict) or set(patch)-OPTIONS.keys():
            raise ValueError(f"{name}: keep ethics and consent decisions separate")
        confirmed = dict(known.get(key,{}))
        for field, options in OPTIONS.items():
            if field in patch:
                choice=patch[field]
                if not isinstance(choice,str) or choice not in options:
                    raise ValueError(f"{name}: choose an actual {field} option")
                confirmed[field]=choice
            if uncertain or (public and (FIELDS[field] not in local_fields or not valid)):
                continue
            if confirmed.get(field) not in STATEMENTS[field]:
                question = "伦理审查的实际情况是？" if field=="ethics" else "研究参与知情同意的实际情况是？"
                prompts.append({"source":name,"key":key,"field":field,"title":f"{name} · {question}",
                                "options":options,"previous":confirmed.get(field)})
                problems.append(f"{name}: {field} requires an explicit resolved author choice")
        redistribution = row.get("redistribution")
        if redistribution == "permitted" and row.get("identifiability") == "anonymous" and valid:
            statement = f"{name}: available from {row.get('access')}; redistribution only within the documented licence."
        elif redistribution == "restricted" and valid:
            statement = f"{name}: access is through {row.get('access')} and redistribution is subject to the data provider's restrictions."
        elif redistribution == "prohibited":
            statement = f"{name}: obtained via {row.get('access')}; underlying records cannot be redistributed by the authors."
        elif redistribution == "permitted" and valid and row.get("access"):
            statement = f"{name}: access is through {row['access']}, subject to the applicable terms."
        else:
            problems.append(f"{name}: resolve access and redistribution rights before declaring availability")
            statement = ""
        if statement and row.get("access"): availability.append(statement)
        questions.extend(problems)
        sources.append({"name":name,"key":key,"confirmed":confirmed,"basis":valid})
    if updates.keys()-seen: raise ValueError("Source or design changed; request the current choices")
    return {"context_sha256":_sha256(project/CONTEXT),"sources":sources,"questions":prompts,
            "data_availability":" ".join(availability),"unresolved":questions,
            "meaning":"User-confirmed study facts, not independent institutional verification"}


def save(project: Path, answers=None):
    result=assess(project,answers)
    if not (project/REPORT).is_file() or load(project,REPORT)!=result:
        from .revision import guard_outputs
        guard_outputs(project, [project/REPORT])
        atomic_json(project/REPORT,result)
    return result


def declarations(project: Path, *, authors=None) -> dict:
    result=assess(project, authors=authors)
    if result["unresolved"]: raise ValueError("; ".join(result["unresolved"]))
    rows = load(project, CONTEXT)["research_context"]["sources"]
    author_stage = at_authors(project) if authors is None else authors
    local_fields = institutional_fields(project) if author_stage and any(map(public_source, rows)) else set()
    derived = {"data_availability": result["data_availability"]}
    for field, key in FIELDS.items():
        parts = [(r["name"], STATEMENTS[field][r["confirmed"][field]])
                 for row, r in zip(rows, result["sources"], strict=True)
                 if not public_source(row) or key in local_fields]
        if not parts:
            continue
        # A local cohort's decision must not appear to cover a second source.
        derived[key] = (parts[0][1] if len(rows) == 1 else
                        " ".join(f"{name}: {text}" for name, text in parts))
    return derived


def author_declarations(project, facts, *, authors=None):
    """Preserve author details and reject recognizable stale decisions before S21."""
    derived = declarations(project, authors=authors)
    merged = dict(facts)
    for key, statement in derived.items():
        choice = {"ethics_approval":"ethics", "informed_consent":"consent"}.get(key)
        names = (key, "consent_to_participate") if key == "informed_consent" else (key,)
        values = [str(facts[k]).strip() for k in names if facts.get(k) and str(facts[k]).strip()]
        if not values:
            merged[key] = statement
        elif choice:
            for value in values:
                if value != statement and value in STATEMENTS[choice].values():
                    raise ValueError(f"Reconcile existing {key} with the author's current decision")
        # Committee names, dates and approval numbers belong to the author. Review
        # free text against the actual choices, never overwrite it with stock wording.
    return merged
