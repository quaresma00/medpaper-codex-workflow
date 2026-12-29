"""Read-only checks of scientific reporting, including for earlier pinned projects."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wfcore import benchmark, maturity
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
        try:
            gaps.extend(benchmark.coverage(project, enforce=True))
        except ERRORS as exc:
            pending.append(f"Literature coverage needs review: {exc}")
        try:
            data = benchmark.metrics_report(project, reassess=True)
            result["metrics"] = {k: data.get(k) for k in (
                "count_unit", "body_word_total", "main_reference_total", "main_total", "library", "displays")}
            if data.get("comparison_status"):
                pending.append(data["comparison_status"])
            source = review or project/benchmark.acceptance_rel("science")
            report = json.loads(source.read_text(encoding="utf-8")) if review or source.exists() else {}
            pending.extend(maturity.deviation_problems(project, data["attention"], report))
            doc = benchmark.dossier(project)
            pending.extend(maturity.measurement_problems(project, doc, report))
            from wfcore.literaturereview import evidence_counts
            result["evidence"] = evidence_counts(project, doc, data)
            if result["evidence"]["local_proof_keys"] is None:
                pending.append("Local PubMed evidence is incomplete. Library size does not prove verified sources")
        except ERRORS as exc:
            pending.append(f"Comparison needs review: {exc}")
    result.update(status="needs_revision" if gaps else "review_needed" if pending else "coverage_checked",
                  gaps=len(gaps), unresolved=len(pending), issues=[s[:450] for s in (gaps+pending)[:8]],
                  independent_medical_review="not assessed by this command")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--early", action="store_true")
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    result = assess((args.project or project_dir()).resolve(), plan=args.plan, early=args.early, review=args.review)
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(0 if result["status"] == "coverage_checked" else 1)
