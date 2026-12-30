"""Actual-file submission measurements, separate from human visual acceptance."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .packagefreeze import expected_files, _sha256
from .readiness import atomic_json

RECEIPT = ".wf/submission_measurements.json"
CHECKLIST = "08_submission/evidence/SUBMISSION_CHECKLIST.md"
BEGIN, END = "<!-- medpaper measured begin -->", "<!-- medpaper measured end -->"
RULE_FILES = [Path(__file__), *(Path(__file__).parent / (name + ".py") for name in
    ("wordtables", "suppworkbook", "supplements", "displayrefs", "submission", "journalrules", "journalspec", "determinism", "buildproof", "cslpatch", "qualitylimits",
     "journalcontext", "guides", "guidelinerules", "declarations", "referenceformat", "benchmarkmetrics",
     "manuscript_scope", "submissionlayout", "journalportal", "figureuploads",
     "authorrevision", "checks/refs", "checks/polish", "abbrtext", "abbreviations", "medicalstyle")),
    Path(__file__).parents[1]/"manuscript/build_docx.py"]


def measure(project: Path) -> dict:
    from . import journalcontext as jc
    jc.guard(project)
    from manuscript.build_docx import load_style, audit_docx, planned_figure_ids, figure_legend_cap
    from .submission import verify_portal
    files = expected_files(project)  # Empty/missing manifest must fail, never PASS zero files.
    manifest_path = project / "08_submission/bundle/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    style_path = project / "08_submission/docx_style.json"
    style = load_style(style_path)
    rows = []
    from .submissionlayout import manifest_problems
    sources = {rel: _sha256(path) for rel, path in files.items()}
    supplement_findings=[]
    layout_defects=manifest_problems(project,manifest,sources=sources,supplement_findings=supplement_findings)
    rows.append({"file":"08_submission/bundle/manifest.json","status":"FAIL" if layout_defects else "PASS",
                 "checks":"current title-page/figure/supplement upload organization","defects":layout_defects})
    for entry in manifest.get("items", []):
        rel = entry.get("file")
        if rel not in files:
            continue
        path = files[rel]
        defects = []
        if path.suffix.lower() == ".docx":
            kind = entry.get("role", "")
            scope = entry.get("legend_scope", style.get("figure_legend_scope", "all"))
            figures = planned_figure_ids(project, scope) if kind in {"manuscript", "figure_legends"} else None
            defects = audit_docx(path, style, kind, figures, figure_legend_cap())
            from docx import Document
            from docx.oxml.ns import qn
            doc = Document(path)
            if style.get("page_numbers", True):
                for index, section in enumerate(doc.sections):
                    footer = section.footer._element
                    fields = [node.text or "" for node in footer.iter(qn("w:instrText"))] + [
                        node.get(qn("w:instr"), "") for node in footer.iter(qn("w:fldSimple"))]
                    if not any("PAGE" in value.split() for value in fields):
                        defects.append(f"section {index + 1}: missing actual PAGE footer field")
                    numbering = section._sectPr.find(qn("w:pgNumType"))
                    if numbering is not None and numbering.get(qn("w:start")) is not None:
                        defects.append(f"section {index + 1}: numbering restarts")
        if entry.get("role")=="supplementary_tables" and path.suffix.lower()==".xlsx":
            from .submissionlayout import enabled
            if enabled(project):
                rows.append({"file":rel,"sha256":sources[rel],"status":"FAIL" if supplement_findings else "PASS",
                             "checks":"Supplementary workbook, actual sheets and source comparison (see upload organization)",
                             "coverage":"worksheet_content","defects":supplement_findings})
                continue
        rows.append({"file": rel, "sha256": sources[rel], "status": "FAIL" if defects else "PASS",
                     "checks": "DOCX structure/typography/native tables/page fields" if path.suffix.lower() == ".docx" else "manifest existence and identity only",
                     "coverage": "automatic_document_checks" if path.suffix.lower() == ".docx" else "file_identity_only",
                     "defects": defects})
    portal_defects = verify_portal(project)
    rows.append({"file": "08_submission/portal_fields.json", "status": "FAIL" if portal_defects else "PASS",
                 "checks": "actual final-DOCX fields, typed journal limits and administrative binding", "defects": portal_defects})
    from .submissionlayout import PLAN, main_plan
    from .figureuploads import ARTICLE
    from .packagefreeze import _safe_path
    plan_file = PLAN if (project / PLAN).is_file() else "01_protocol/artifact_plan.json"
    if (project / plan_file).is_file():
        sources[plan_file] = _sha256(project / plan_file)
    if main_plan(project).get("supp_figures"):
        from .buildproof import load as load_builds
        builds = load_builds(project)
        dependencies = {ARTICLE}
        for item in manifest.get("items", []):
            if item.get("file") in files and item.get("role") == "supplementary_figures":
                dependencies.update(builds.get(item["file"], {}).get("entrypoints", []))
                dependencies.update(row["file"] for row in main_plan(project)["supp_figures"] if row.get("file"))
        for name in dependencies:
            rel, path = _safe_path(project, name)
            if path.is_file():
                sources[rel] = _sha256(path)
    for rel in ("08_submission/bundle/manifest.json", "08_submission/docx_style.json",
                "08_submission/submission_requirements.json", "08_submission/target_journal.json",
                "08_submission/portal_fields.json", "00_input/author_info.json"):
        if (project / rel).is_file():
            sources[rel] = _sha256(project / rel)
    report=None
    if any(item.get("role")=="manuscript" and item.get("file") in files for item in manifest["items"]):
        from .abbreviations import final_check
        report=final_check(project,manifest,files,sources)
        rows.append({"file":"08_submission/bundle/manifest.json","rule_id":"abbreviations",
                     "status":"FAIL" if report["defects"] else "PENDING" if report["review"] else "PASS",
                     "checks":"Actual manuscript, displays and independent supplements — abbreviation scopes",
                     "defects":report["defects"],"abbreviations":report})
    reviews={}
    if jc.enabled(project):
        from .guidelinerules import measure as measure_rules
        old=project/RECEIPT
        reviews=json.loads(old.read_text(encoding="utf-8")).get("guide_rule_reviews",{}) if old.is_file() else {}
        rows+=measure_rules(project,reviews,abbreviation_report=report,supplement_findings=supplement_findings)
        from .declarations import active, preflight, MAIN, STATEMENTS
        req = jc.load(project, jc.REQUIREMENTS)
        if active(project, req):
            from .referenceformat import measure as measure_references
            rows += measure_references(project, files, sources)
            for rel in (MAIN, STATEMENTS):
                sources[rel] = _sha256(project/rel)
            defects = preflight(project, req, assembled=True)
            rows.append({"file": STATEMENTS, "status": "FAIL" if defects else "PASS",
                         "checks":"Current statement sources, author facts and journal text", "defects":defects})
        context=jc.current(project)
        for rel in [jc.CONTEXT,*(v[field] for v in context["sources"].values() for field in ("raw","text")),
                    *(v["render"] for v in reviews.values() if v.get("context_id")==context["context_id"])]:
            sources[rel]=_sha256(project/rel)
        identity=jc.build_identity(project)
        from .buildproof import load as builds
        receipts=builds(project)
        for rel,path in files.items():
            if path.suffix.lower()==".docx":
                receipt=receipts.get(rel,{})
                if any(receipt.get(k)!=v for k,v in identity.items()):
                    rows.append({"file":rel,"status":"FAIL","checks":"current journal build identity","defects":["DOCX has no matching current-context build receipt"]})
    engine = {str(path.resolve()): _sha256(path) for path in RULE_FILES}
    signature = hashlib.sha256(json.dumps({"sources": sources, "engine": engine}, sort_keys=True).encode()).hexdigest()
    coverage = {"automatic_rows_passed":sum(row["status"] == "PASS" for row in rows),
                "pending_actions":[row["rule_id"] for row in rows if row["status"] == "PENDING"],
                "identity_only_uploads":[row["file"] for row in rows if row.get("coverage") == "file_identity_only"],
                "visual_review":"Separate review of actual rendered files",
                "author_confirmation":"Separate version-bound decision",
                "final_independent_audit":"Separate S25 decision", "external_submission":"Outside automatic measurements"}
    return {"schema_version": 1, "input_signature": signature, "sources": sources, "engine": engine, "rows": rows, "coverage":coverage,
            "rows_signature":jc.digest(rows),"guide_rule_reviews":reviews,"guide_reviews_signature":jc.digest(reviews),
            "ok": all(row["status"] != "FAIL" for row in rows),
            "visual_acceptance": "Not certified by these measurements; actual final rendered pages must be inspected."}


def write(project: Path) -> dict:
    payload = measure(project)
    atomic_json(project / RECEIPT, payload)
    path = project / CHECKLIST
    previous = path.read_text(encoding="utf-8") if path.is_file() else "# Submission files\n\n"
    if BEGIN in previous:
        if END not in previous:
            raise ValueError("incomplete measured checklist block; preserve and repair it explicitly")
        left, rest = previous.split(BEGIN, 1)
        _, right = rest.split(END, 1)
        previous = left.rstrip() + "\n\n" + right.lstrip()
    lines = [BEGIN, "## Measured final-file checks", "", payload["visual_acceptance"], ""]
    identity_only = payload["coverage"]["identity_only_uploads"]
    if identity_only:
        lines.extend(["Identity-only uploads: " + ", ".join(f"`{file}`" for file in identity_only) + ".",
                      "Their actual content and rendering require separate evidence.", ""])
    for row in payload["rows"]:
        lines.append(f"- {row['status']} `{row['file']}`: {row['checks']}")
        lines.extend(f"  - {defect}" for defect in row["defects"])
        for key in ("review","exceptions"):
            lines.extend("  - "+item for item in row.get("abbreviations",{}).get(key,[]))
    lines += ["", END, ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(previous.rstrip() + "\n\n" + "\n".join(lines), encoding="utf-8")
    return payload


def verify(project: Path) -> list[str]:
    try:
        from .journalcontext import guard
        guard(project)
        receipt = json.loads((project / RECEIPT).read_text(encoding="utf-8"))
        if "input_signature" not in receipt: return ["Manual guide inspection updated; run final-file measurements once"]
        from .journalcontext import enabled,digest
        if enabled(project) and receipt.get("guide_reviews_signature")!=digest(receipt.get("guide_rule_reviews",{})):
            return ["Manual guide inspection changed after measurements; remeasure the affected final-file rules"]
        if receipt.get("rows_signature") != digest(receipt.get("rows",[])):
            return ["Final-file measurements missing or altered; measure actual files again"]
        # Hash current sources/rules first. Do not repeat passed measurements on unchanged files.
        for rel, digest in receipt["sources"].items():
            if not (project / rel).is_file() or _sha256(project / rel) != digest:
                return [f"submission measurement stale: {rel}; measure final files again"]
        current_files = expected_files(project)
        if any(rel not in receipt["sources"] for rel in current_files):
            return ["submission upload inventory changed"]
        # The receipt signature includes code identity, preventing stale-rule reuse.
        for path in RULE_FILES:
            if receipt.get("engine", {}).get(str(path.resolve())) != _sha256(path):
                return ["measurement rules changed; remeasure final files"]
        return [] if receipt.get("ok") and all(r.get("status")!="FAIL" for r in receipt["rows"]) else ["actual-file measurements contain failed rows"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [str(exc)]
