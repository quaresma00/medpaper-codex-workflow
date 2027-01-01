"""Read-only checks of scientific reporting, including for earlier pinned projects."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wfcore import benchmark, maturity, draftquality
from wfcore.paths import project_dir

ERRORS = (OSError, TypeError, ValueError, KeyError, IndexError, AttributeError)


def assess(project, *, plan=False, early=False, review=None):
    gaps, pending = [], []
    result = {"scope": "plan" if plan else "results" if early else "assembled_science"}
    try:
        gaps.extend(maturity.reporting_problems(project, plan_only=plan, early=early))
    except ERRORS as exc:
        pending.append(f"Reporting map or input needs review: {exc}")
    if not (plan or early):
        result["recorded"] = draftquality.progress(project)
        result["handoff"] = "working_draft"
        result["current_rules"] = draftquality.current_rules(project)
        if not result["current_rules"]:
            result["handoff"] = "legacy_read_only_diagnosis"
        else:
            from wfcore.reviewrounds import latest
            try:
                draftquality.require_draft(project, latest(project, "manuscript"))
                result["handoff"] = "reviewed_version"
            except ERRORS as exc:
                result["handoff_pending"] = str(exc)
        try:
            gaps.extend(benchmark.coverage(project, enforce=True))
        except ERRORS as exc:
            pending.append(f"Literature coverage needs review: {exc}")
        try:
            data = benchmark.metrics_report(project, reassess=True)
            result["metrics"] = {k: data.get(k) for k in (
                "count_unit", "body_word_total", "main_reference_total", "main_total", "library", "displays")}
            result["signals"] = data.get("signals", {})
            result["joint_review"] = len(result["signals"]) > 1
            result["metrics"]["words"] = data.get("words", {})
            if data.get("comparison_status"):
                pending.append(data["comparison_status"])
            source = review or project/benchmark.acceptance_rel("science")
            report = json.loads(source.read_text(encoding="utf-8")) if review or source.exists() else {}
            pending.extend(maturity.deviation_problems(project, data["attention"], report))
            doc = benchmark.dossier(project)
            pending.extend(maturity.measurement_problems(project, doc, report))
            from wfcore.literaturereview import evidence_counts
            result["evidence"] = evidence_counts(project, doc, data, reassess=True)
            if result["evidence"]["local_proof_keys"] is None:
                pending.append("Local PubMed evidence is incomplete. Library size does not prove verified sources")
        except ERRORS as exc:
            pending.append(f"Comparison needs review: {exc}")
    if (gaps or pending) and result.get("handoff") == "reviewed_version":
        result["handoff"] = "recheck_required"
    result.update(status="needs_revision" if gaps else "review_needed" if pending else "coverage_checked",
                  gaps=len(gaps), unresolved=len(pending), issues=[s[:450] for s in (gaps+pending)[:8]],
                  independent_medical_review="coverage_checked does not authorize handoff, freezing or submission")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--early", action="store_true")
    mode.add_argument("--literature", action="store_true")
    parser.add_argument("--details", action="store_true")
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    project = (args.project or project_dir()).resolve()
    if args.literature:
        from wfcore.literaturereview import discovery_summary
        try:
            print(json.dumps(discovery_summary(project, detailed=args.details), ensure_ascii=False))
        except ERRORS as exc:
            print(json.dumps({"error":str(exc)},ensure_ascii=False))
            sys.exit(1)
        sys.exit(0)
    result = assess(project, plan=args.plan, early=args.early, review=args.review)
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result["status"] == "coverage_checked" else 1)
