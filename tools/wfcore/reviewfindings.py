"""Every actionable review observation has one disposition, regardless of priority list."""
from datetime import datetime
import re


MANUSCRIPT_HEADINGS = (
    "Verdict", "Critical barriers", "Scientific validity", "Reporting completeness",
    "Tables and supplementary material", "Journal suitability", "Required revisions",
    "Post-revision outlook", "Reader comprehension", "Medical presentation",
)
_REQUIRED = {"Critical barriers", "Required revisions"}
_MARKER = re.compile(r"\[finding:([A-Za-z][A-Za-z0-9_-]*)\]")
_IDENTITY = ("section", "file", "locator", "text", "category", "affects_science")


def sections(text):
    """Read actual review prose, never JSON/code or a heading mentioned in a sentence."""
    prose=re.sub(r"(?ms)^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[ \t]*$", "", text)
    marks=list(re.finditer(r"(?m)^#{1,3}[ \t]+([^\n]+?)[ \t]*#*[ \t]*$",prose))
    result={}
    for index,mark in enumerate(marks):
        heading=mark[1].strip()
        if heading in result: raise ValueError(f"Duplicate review section: {heading}")
        result[heading]=prose[mark.end():marks[index+1].start() if index+1<len(marks) else len(prose)].strip()
    return result

def _required_items(heading, body, rows):
    """No untracked prose between mandatory items. One actual reviewer item per ID."""
    if not rows and re.fullmatch(r"(?:none|无)[.。]?", body, re.I):
        return
    pending = {r["id"]: r for r in rows}
    normalize = lambda text: " ".join(text.split())
    for line in body.splitlines():
        if not line.strip():
            continue
        entry = re.sub(r"^(?:[-+*]|\d+[.)])\s+", "", line.strip())
        marker = _MARKER.match(entry)
        row = pending.pop(marker[1], None) if marker else None
        if (not row or row.get("category") == "preference" or not isinstance(row.get("text"), str)
                or normalize(entry[marker.end():]) != normalize(row["text"])):
            raise ValueError(f"{heading}: return to the reviewer for one [finding:ID] and exact text "
                             "per mandatory item, or None. Do not invent missing IDs or downgrade a required fix")
    if pending or not body:
        raise ValueError(f"{heading}: missing mandatory finding or explicit None")


def catalogue(text, evidence, headings, *, strict=None, previous=(), reviewed=None):
    bodies=sections(text)
    rows=evidence.get("findings")
    if evidence.get("finding_inventory_complete") is not True or not isinstance(rows,list):
        raise ValueError("Reviewer must inventory all actionable findings, including comprehension/presentation prose, not only mandatory revisions")
    if not all(isinstance(r, dict) and isinstance(r.get("section"), str) for r in rows):
        raise ValueError("Every finding needs a real review section")
    ids=[r.get("id") for r in rows]
    if any(not isinstance(key,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*",key) for key in ids) or len(set(ids))!=len(ids): raise ValueError("Findings need unique stable IDs")
    markers = _MARKER.findall("\n".join(bodies.values()))
    if set(markers)!=set(ids) or (strict and len(markers)!=len(ids)):
        raise ValueError("Every [finding:ID] in review prose must match the complete JSON inventory exactly once")
    section_states=evidence.get("section_verdicts",{})
    # Scientific validity and other actual report sections must not be misfiled under
    # Reader comprehension just to fit two formerly hard-coded section names.
    declared={row.get("section") for row in rows}
    if not isinstance(section_states,dict): raise ValueError("Section verdicts must be an object")
    checked=set(headings)|declared|set(section_states)
    # Direct callers must not hide a mandatory section by passing only two headings.
    # S12 has a distinct, older evidence contract. Pinned rounds explicitly pass strict=False.
    mandatory = _REQUIRED.intersection(bodies) if strict is None and "early_review_version" not in evidence else set()
    if strict:
        checked.update(MANUSCRIPT_HEADINGS)
        mandatory = _REQUIRED
    checked.update(mandatory)
    for heading in checked:
        if heading not in bodies: raise ValueError(f"Finding/verdict section is absent from actual review prose: {heading}")
        if strict and not bodies[heading]:
            raise ValueError(f"Missing actual review prose in {heading}")
        state=section_states.get(heading)
        selected=[row for row in rows if row.get("section")==heading]
        if state!=("findings_listed" if selected else "no_actionable_findings"): raise ValueError(f"Account for all actionable observations in {heading}")
        if heading in mandatory:
            _required_items(heading, bodies[heading], selected)
    old = {r["id"]: r for r in previous}
    for row in rows:
        if (row.get("section") not in bodies or not isinstance(row.get("text"), str) or len(row["text"].strip())<12 or not row.get("locator")
                or row.get("category") not in {"numbers","grouping","conclusion_strength","objective","preference"}
                or type(row.get("affects_science")) is not bool): raise ValueError("Finding needs section, location, actual issue text, category and scientific-impact flag")
        if f"[finding:{row['id']}]" not in bodies[row['section']]:
            raise ValueError(f"{row['id']}: marker must occur in its declared prose section, not only JSON or another section")
        if strict and row["category"] == "preference" and row["affects_science"]:
            raise ValueError(f"{row['id']}: a scientific issue cannot be classified as preference")
        if strict and (not isinstance(row.get("file"), str) or row["file"] not in (reviewed or {})
                       or not isinstance(row["locator"], str) or len(row["locator"].strip()) < 2
                       or row["locator"].strip().casefold() in {"none", "n/a", "unknown", "tbd", row["file"].casefold()}):
            raise ValueError(f"{row['id']}: give the exact reviewed file and a concrete within-file locator")
        if row["id"] in old and any(row.get(k) != old[row["id"]].get(k) for k in (_IDENTITY if strict else ("text",))):
            raise ValueError(f"{row['id']}: revalidation cannot repurpose a finding ID or downgrade its original issue")
    return rows


def _verify_fix(project, record, finding, row, current, changed, proof, receipts):
    """Tie one correction to its reviewed output and real scoped validation."""
    from .dependencies import closure
    key, target = finding["id"], finding["file"]
    origin = record.get("finding_origins", {}).get(key, {})
    validation = proof["validation"]
    if (proof.get("round_id") != row["revision_round"] or proof.get("review_stage") != "S19_human_review"
            or row.get("locator") != finding["locator"] or not origin.get("sha256")):
        raise ValueError(f"{key}: bind the original review locator and the actual S19 correction")
    try:
        if datetime.fromisoformat(validation["checked_at"]) < datetime.fromisoformat(origin["attached_at"]):
            raise ValueError(f"{key}: the correction check predates this finding")
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{key}: a timestamped validation after the review is required") from exc
    check = row.get("check")
    if (not isinstance(check, str) or not check.strip()
            or check in {"outputs_exist", "md_sections", "decision_recorded", "feedback_batch_sealed"}
            or not any(result.get("check") == check and result.get("ok") is True
                       for result in validation["results"])):
        raise ValueError(f"{key}: identify the relevant substantive check that actually passed")
    if (current.get(target) == origin["sha256"] or target not in changed
            or proof.get("baseline", {}).get(target) == current.get(target)
            or (target in current and validation.get("artifact_hashes", {}).get(target) != current[target])
            or (target not in current and target not in validation.get("deleted_files", []))):
        raise ValueError(f"{key}: the reviewed file {target} needs a changed, validated version")
    # A generated article may be rebuilt from an edited section, without repeating
    # the article as a changed source. A different, unrelated file never qualifies.
    files = row.get("files")
    if (not isinstance(files, list) or not files or any(not isinstance(f, str) for f in files)
            or not set(files) <= receipts | {target}):
        raise ValueError(f"{key}: identify only real changed files from this correction")
    if target not in files and target not in closure(project, files, extra_edges=proof.get("dependency_edges")):
        raise ValueError(f"{key}: the changed source must feed the reviewed file {target}")


def close(record,current,changes,kept,resolutions,project=None):
    findings={r["id"]:r for r in record.get("findings",[])}
    resolutions=resolutions or {}; kept_ids={row[0] for row in kept}
    if (not isinstance(resolutions, dict) or len(kept_ids) != len(kept) or set(resolutions)&kept_ids
            or set(resolutions)|kept_ids!=set(findings)):
        raise ValueError("Every finding in all review sections must be fixed or explicitly kept; no omitted, duplicated or unknown IDs")
    strict = record.get("schema_version", 1) >= 7
    if strict and any(findings[k]["category"] != "preference" or findings[k]["affects_science"] for k in kept_ids):
        raise ValueError("Only a real non-scientific preference may be kept. Resolve mandatory problems before handoff")
    edited={rel for rel in set(record["before"])|set(current) if record["before"].get(rel)!=current.get(rel)}
    changed={row[0] for row in changes}
    proofs = {}
    for key,row in resolutions.items():
        if not isinstance(row, dict) or (strict and (not row.get("revision_round") or project is None)):
            raise ValueError(f"{key}: identify the actual completed correction round")
        verified=edited&changed
        if row.get("revision_round") and project is not None:
            from .readiness import load
            from .determinism import holds
            round_id = row["revision_round"]
            if not isinstance(round_id, str) or not re.fullmatch(r"R\d+",round_id):
                raise ValueError("Invalid scoped correction round ID")
            if round_id not in proofs:
                proof=load(project,f".wf/revisions/{round_id}.json")
                receipts={r["path"] for item in proof.get("items", []) if not strict or item.get("status") == "done"
                          for r in item.get("changed_files", []) if r.get("path") and holds(project, r)}
                proofs[round_id] = proof, receipts
            proof, receipts = proofs[round_id]
            if proof.get("status")!="complete" or not proof.get("validation",{}).get("ok") or not proof.get("validation",{}).get("results"):
                raise ValueError("Finding correction needs a real completed scoped validation, not a planned edit")
            try:
                # Completion uses whole seconds. The actual validation below uses microseconds.
                if datetime.fromisoformat(proof["completed_at"]) < datetime.fromisoformat(record["started_at"]).replace(microsecond=0):
                    raise ValueError("Scoped correction predates this review; old passing evidence cannot resolve a new finding")
            except (KeyError,TypeError) as exc:
                raise ValueError("Scoped correction needs completion time bound to the current review") from exc
            verified |= receipts
            if strict:
                _verify_fix(project, record, findings[key], row, current, changed, proof, receipts)
        if (row.get("status")!="fixed" or not isinstance(row.get("reason"), str) or len(row["reason"].strip())<20 or not row.get("files")
                or not set(row["files"])<=verified): raise ValueError(f"{key}: fixed needs changed review inputs or actual closed scoped producer correction; no typed PASS")
    return resolutions
