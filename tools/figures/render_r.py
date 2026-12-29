#!/usr/bin/env python3
"""Run one declared R figure in staging, inspect real output, then publish atomically."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from figures.r_audit import audit_svg
from wfcore.packagefreeze import _safe_path, _sha256
from wfcore.readiness import atomic_json
from wfcore.revision import guard_outputs, record_build, permits
from wfcore.dependencies import guard_build
from wfcore.state import State


def render(project, figure_id, timeout=180):
    from wfcore.figurejobs import job
    with job(project.resolve(),figure_id,"R render"):
        return _render(project,figure_id,timeout)


def _render(project, figure_id, timeout=180):
    project = project.resolve()
    guard_build(project)
    state = State(project).load()
    journal_mode=state.current in {"S23_package","S24_package_human_review"} or permits(project,"S23_package")
    if journal_mode:
        from wfcore.journalcontext import guard
        guard(project)
    if state.current != "S11_figures" and not permits(project, "S11_figures") and not journal_mode:
        raise ValueError("Publication R figures run at S11 or an explicitly scoped S11 revision")
    plan_path = project / ("08_submission/integration/artifact_plan.json" if journal_mode else "01_protocol/artifact_plan.json")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    matches = [e for g in ("main_figures", "supp_figures") for e in plan.get(g, []) if e.get("id") == figure_id]
    if len(matches) != 1:
        raise ValueError("Figure must occur exactly once in the artifact plan")
    entry = matches[0]
    script_rel, script = _safe_path(project, entry["script"])
    if journal_mode and not script_rel.startswith("08_submission/integration/"):
        raise ValueError("Journal rendering needs a derived R script; never redraw the frozen scientific original")
    if script.suffix.casefold() != ".r" or not script.is_file():
        raise ValueError("The declared R plotting script is missing or has no .R extension")
    sources = {r: _safe_path(project, r)[1] for r in entry.get("source_results", [])}
    if not sources or any(not r.startswith("03_analysis/results/") or not p.is_file() for r, p in sources.items()):
        raise ValueError("Declare every actual executed result JSON input")
    rscript = shutil.which("Rscript")
    if not rscript:
        raise ValueError("Rscript is unavailable; restore R, do not silently substitute Python")
    png_rel, png = _safe_path(project, entry["file"])
    pdf_rel, pdf = _safe_path(project, entry.get("pdf", ""))
    if png.suffix.lower() != ".png" or pdf.suffix.lower() != ".pdf":
        raise ValueError("R publication entries must declare PNG and vector PDF")
    qc = project / ("08_submission/integration/figure_qc" if journal_mode else "05_figures/qc")
    extra = {".svg": qc / (png.stem + ".render.svg"), ".rmeta.json": qc / (png.stem + ".rmeta.json")}
    sidecar = qc / (png.stem + ".artist.json")
    destinations = {".png": png, ".pdf": pdf, **extra}
    if entry.get("tiff"):
        destinations[".tiff"] = _safe_path(project, entry["tiff"])[1]
    if journal_mode and any(not p.relative_to(project).as_posix().startswith("08_submission/") for p in destinations.values()):
        raise ValueError("Journal rendering may not overwrite frozen scientific figures")
    guard_outputs(project, list(destinations.values()) + [sidecar])
    helper = ROOT / "tools/figures/r_style.R"
    recipes = ROOT / "tools/figures/r_recipes.R"
    from wfcore.journalspec import load
    profile = load(project)
    from wfcore.clinicalpresentation import profile as production_profile,vocabulary
    production=production_profile(project,journal_mode)
    choices={}
    for row in vocabulary(project,journal_mode):
        if row.get("role","all") not in {"all","figure_label"}: continue
        for key in {row["key"],row["internal"]}:
            choices.setdefault(key,set()).add(row["label"])
    labels={key:next(iter(values)) for key,values in sorted(choices.items()) if len(values)==1}
    ambiguous=sorted(key for key,values in choices.items() if len(values)>1)
    policy = {**production,"labels":labels,"ambiguous_labels":ambiguous,"spelling": profile.get("spelling") or State(project).config().get("targets", {}).get("spelling", ""), "number_format": profile.get("number_format") or production.get("number_format", {})}
    policy_files = [path for path in (project/"08_submission/target_journal.json", project/".wf/config.toml") if path.is_file()]
    from analysis.reproduce import renv_context
    context = renv_context(project)
    environment_files = [Path(context[key]) for key in ("activation", "lockfile") if context.get(key)]
    before = {str(p): _sha256(p) for p in [script, helper, recipes, plan_path, *sources.values(), *policy_files, *environment_files]}
    (project / "temp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="r-figure-", dir=project / "temp") as temporary:
        stem = Path(temporary) / png.stem
        env = {**os.environ, "MEDPAPER_ROOT": str(ROOT), "MEDPAPER_PROJECT": str(project),
               "MEDPAPER_RENDER_STEM": str(stem), "MEDPAPER_FIGURE_SCRIPT": str(script),
               "MEDPAPER_SOURCE_RESULTS": json.dumps(list(sources)), "MEDPAPER_LABEL_POLICY": json.dumps(policy),
               "MEDPAPER_RENV_CONTEXT": json.dumps(context), "MEDPAPER_RENV_ACTIVATE": context.get("activation", "")}
        if context["active"]:
            env["RENV_PROJECT"] = context["project"]
        else:
            env.pop("RENV_PROJECT", None)
        if os.name == "nt":
            # English diagnostics must not force medical labels/paths into an
            # ASCII locale. R 4.2+ on Windows supports native UTF-8.
            env["LANGUAGE"] = "en"
            for key in ("LC_ALL", "LC_CTYPE", "LANG"):
                if env.get(key, "").strip().upper() in {"C", "POSIX", "C.UTF-8", "C.UTF8"}:
                    # run_logged merges the parent environment; an empty child
                    # override prevents it from restoring this incompatible locale.
                    env[key] = ""
        expression = ("local({ if (.Platform$OS.type == 'windows') "
                      "try(suppressWarnings(Sys.setlocale('LC_CTYPE', '.UTF-8')), silent=TRUE); "
                      "a <- Sys.getenv('MEDPAPER_RENV_ACTIVATE'); "
                      "if(nzchar(a)) source(a, local=.GlobalEnv, encoding='UTF-8'); "
                      "options(warn=2, device=function(...) ragg::agg_capture(...)); "
                      "eval(parse(file=Sys.getenv('MEDPAPER_FIGURE_SCRIPT'), encoding='UTF-8'), envir=.GlobalEnv) })")
        from wfcore.execution import run_logged
        process = run_logged([rscript,"--vanilla","--encoding=UTF-8","-e",expression],
                             project=project,cwd=ROOT,env=env,timeout=timeout)
        if process.returncode:
            raise ValueError("R render failed; prior output preserved: " + (process.stderr or process.stdout)[-2400:])
        if any(not Path(str(stem) + suffix).is_file() for suffix in destinations):
            raise ValueError("R helper did not produce every declared output; prior output preserved")
        metadata = json.loads(Path(str(stem) + ".rmeta.json").read_text(encoding="utf-8"))
        if metadata.get("width_class") != entry.get("width"):
            raise ValueError("R physical width differs from the artifact plan")
        report = audit_svg(Path(str(stem) + ".svg"), metadata)
        if context != renv_context(project) or any(not Path(p).is_file() or _sha256(Path(p)) != h for p, h in before.items()):
            raise ValueError("Source changed during rendering; prior output preserved")
        for suffix, destination in destinations.items():
            from wfcore.determinism import normalize
            if suffix in {".pdf", ".tiff"}: normalize(Path(str(stem) + suffix))
            destination.parent.mkdir(parents=True, exist_ok=True)
            Path(str(stem) + suffix).replace(destination)
        report["source_hashes"] = {r: before[str(p)] for r, p in sources.items()}
        report["script"] = script_rel
        report["script_sha256"] = before[str(script)]
        report["renv"] = context
        report["render_hashes"] = {p.relative_to(project).as_posix(): _sha256(p) for p in destinations.values()}
        atomic_json(sidecar, report)
        for output in [*destinations.values(), sidecar]:
            record_build(project, output, [script, helper, recipes, plan_path, *sources.values(), *policy_files, *environment_files,
                                          ROOT/"tools/wfcore/clinicalpresentation.py", ROOT/"tools/wfcore/determinism.py"], parameters={"label_policy":policy,"renv":context})
    return {"figure": figure_id, "engine": "R", "png": str(png), "pdf": str(pdf), "audit": str(sidecar)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure", required=True)
    parser.add_argument("--project", type=Path, default=ROOT / "project")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    try:
        print(json.dumps(render(args.project, args.figure, args.timeout), ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        print(f"R figure: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
