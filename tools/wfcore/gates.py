"""Gate runner: turns declarative gate specs into pass/fail results."""
from __future__ import annotations

from pathlib import Path

from . import checks
from .checks import Ctx, Result

PREREQUISITE_CHECKS = {"outputs_exist", "writing_ready", "reporting_completeness", "feedback_batch_sealed", "medical_benchmark",
                      "literature_coverage", "executor_acceptance", "medical_display_story",
                      "medical_display_production", "journal_requirements_current", "discussion_ready",
                      "early_original_article_review", "section_medical_polished"}

def run_stage(pipeline, state, project: Path, stage, *, reuse: bool = False, record: bool = False) -> list[Result]:
    checks.load_all()
    results: list[Result] = []
    from .gatecache import Receipts
    receipts = Receipts(project, pipeline, state) if reuse or record else None
    from .timings import CheckTiming
    timing = CheckTiming(project, "stage") if receipts else None
    if state.data.get("active_revision_round"):
        guard = checks.get("feedback_batch_sealed")
        result = guard(Ctx(pipeline, state, project, stage, {}))
        if not result.ok:
            return [result]
    if not stage.gate:
        results.append(Result(True, "-", "stage declares no gate"))
        return results
    for spec in stage.gate:
        name = spec.get("check")
        if name == "literature_coverage" and spec.get("since") == "1.42.0":
            from .benchmarkmetrics import current_rules
            if not current_rules(project):
                continue
        if name in {"prose_not_lists", "display_numbering_consistent", "journal_profile_valid",
                    "medical_display_story", "medical_display_production", "journal_requirements_current", "discussion_ready", "early_original_article_review", "section_medical_polished"} and state.pin_excludes(stage.id, spec.get("since")):
            results.append(Result(True, name, "new presentation gate not retroactive to this pinned completed stage; wf migrate opts in"))
            continue
        fn = checks.get(name)
        if fn is None:
            results.append(
                Result(False, name or "<missing>", f"unknown check '{name}' - not in the registry",
                       [f"Known checks: {', '.join(checks.known())}"])
            )
            continue
        ctx = Ctx(pipeline=pipeline, state=state, project=project, stage=stage, spec=spec)
        started = timing.start(stage.id, name) if timing else None
        reused = False
        try:
            identity = receipts.identity(stage, spec) if receipts else None
            res = receipts.get(identity) if receipts and reuse else None
            reused = res is not None
            if res is None:
                res = fn(ctx)
                # Pure checks must not change the very inputs they certify.
                if receipts and identity:
                    if identity == receipts.identity(stage, spec):
                        receipts.put(identity, res)
                    else:
                        res = Result(False, name, "check inputs changed during validation; rerun after inputs settle")
        except Exception as exc:  # noqa: BLE001 - a broken check must not brick the pipeline
            res = Result(False, name, f"check raised {type(exc).__name__}: {exc}")
        if "severity" in spec and not res.ok:
            res.severity = spec["severity"]
        results.append(res)
        if timing:
            timing.end(stage.id, name, started, res, reused)
            timing.save()
        if res.blocking and name in PREREQUISITE_CHECKS:
            results.append(Result(False, "dependent_checks_pending", "Required inputs failed; dependent gates were not executed and cannot be forced."))
            break  # Fix missing inputs before costly dependent checks; never mark them passed.
    if receipts:
        receipts.save()
        state.data["check_reuse"] = {"stage": stage.id, "reused": receipts.reused,
                                     "executed": len(results) - receipts.reused}
    return results


def summarize(results: list[Result]) -> tuple[bool, int, int]:
    blocking = sum(1 for r in results if r.blocking)
    warned = sum(1 for r in results if (not r.ok) and r.severity == "warn")
    return blocking == 0, blocking, warned
