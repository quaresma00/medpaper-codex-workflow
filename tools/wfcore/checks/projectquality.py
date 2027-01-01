"""Concrete early contracts and assembly diagnostics, not extra review reports."""
import csv
import json
import re
from . import Ctx,Result,check
from ..readiness import load

@check("journal_requirements_current")
def journal_requirements_current(ctx):
    from .. import journalcontext as jc
    if not jc.enabled(ctx.project) and ctx.state.pin_excludes("S20_journal","1.24.0"):
        return Result(True,"journal_requirements_current","Completed legacy journal attempt remains historical; begin a new context at the next journal switch")
    problems=jc.problems(ctx.project)
    if not problems and ctx.stage.id in {"S21_authors","S22_polish"} and jc.enabled(ctx.project):
        from ..declarations import active, preflight
        try:
            req = load(ctx.project, jc.REQUIREMENTS)
            if active(ctx.project, req):
                problems += preflight(ctx.project, req, assembled=ctx.stage.id == "S22_polish")
        except (OSError, KeyError, TypeError, ValueError) as exc:
            problems.append(f"Journal declarations: {exc}")
    if not problems and ctx.spec.get("final"):
        from ..submissionqc import verify
        problems=verify(ctx.project)
    return Result(not problems,"journal_requirements_current","; ".join(problems[:8]) or "Current journal/article/stage, actual official sources and configured/final-file rule checks agree")

@check("medical_display_story")
def medical_display_story(ctx):
    from ..displayquality import story_problems
    from ..benchmark import dossier
    try:
        problems=story_problems(load(ctx.project,"01_protocol/artifact_plan.json"),dossier(ctx.project), project=ctx.project)
    except (OSError,ValueError,KeyError,TypeError) as exc: problems=[str(exc)]
    return Result(not problems,"medical_display_story","; ".join(problems[:8]) or "Core medical reader tasks mapped to actual main/supplement displays and comparator decisions")

@check("medical_display_production")
def medical_display_production(ctx):
    from ..displayquality import production_problems
    try:
        problems=production_problems(ctx.project,ctx.spec["kind"])
    except (OSError,ValueError,KeyError,TypeError) as exc: problems=[str(exc)]
    return Result(not problems,"medical_display_production","; ".join(problems[:8]) or "Actual production renders bound to medical reading; structural checks do not certify scientific understanding")

@check("research_context_known")
def research_context_known(ctx):
    try:
        idea=load(ctx.project,"01_protocol/idea.json"); sources=idea.get("research_context",{}).get("sources",[])
        if not idea.get("design") or not sources or any(not row.get("name") or not row.get("type") for row in sources):
            raise ValueError("At intake establish the actual design and every data-source type; ask only these missing facts")
    except (OSError,ValueError,TypeError) as exc: return Result(False,"research_context_known",str(exc))
    return Result(True,"research_context_known","Actual study design and source types established at intake")

@check("study_governance")
def study_governance(ctx):
    from ..studypolicy import assess,REPORT
    try:
        actual=assess(ctx.project, authors=ctx.stage.id=="S21_authors"); saved=load(ctx.project,REPORT)
        problems=actual["unresolved"]+([] if actual==saved else ["Governance assessment stale; run tools/study_policy.py"])
        if not problems and ctx.stage.id=="S21_authors":
            from ..studypolicy import author_declarations
            facts=load(ctx.project,"00_input/author_info.json")
            merged=author_declarations(ctx.project,facts,authors=True)
            if merged!=facts:
                problems.append("Missing author declarations. Run tools/study_policy.py --apply and verify the wording")
    except (OSError,ValueError,KeyError) as exc: problems=[str(exc)]
    return Result(not problems,"study_governance","; ".join(problems) or "Source access verified and applicable author decisions resolved")

@check("variable_definitions")
def variable_definitions(ctx):
    try:
        plan=load(ctx.project,"01_protocol/analysis_contract.json")
        from ..readiness import contract_problems
        if "interval_rules" in plan:
            from ..intervals import check as check_intervals
            check_intervals(ctx.project, plan, produced=ctx.stage.id.startswith("S05"))
        problems=contract_problems(ctx.project,plan)
        if problems: raise ValueError("; ".join(problems[:6]))
        rows=plan.get("variable_definitions",[]); needed={"role","source_field","definition","unit","coding","time_window","missing_rule","source_locator"}
        if not rows: raise ValueError("Before analysis, record the variable-definition crosswalk in analysis_contract.json")
        if any(any(not str(r.get(k,"")).strip() for k in needed) for r in rows): raise ValueError("Each crosswalk row needs role, field, definition, units, coding, time, missing rule and actual source locator")
        if not {"eligibility","outcome"}.issubset({r["role"] for r in rows}): raise ValueError("Crosswalk must include eligibility and outcome definitions; explicitly address exposure/comparator applicability")
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc: return Result(False,"variable_definitions",str(exc))
    return Result(True,"variable_definitions",f"{len(rows)} explicit variable definitions; executor must compare each against source documentation")

@check("statistical_reporting_plan")
def statistical_reporting_plan(ctx):
    try:
        row=load(ctx.project,"01_protocol/analysis_contract.json").get("statistical_reporting",{})
        if type(row.get("primary_comparisons")) is not int or row["primary_comparisons"]<0: raise ValueError("Specify how many primary comparisons before analysis (zero needs a justified descriptive-only plan)")
        for field in ("multiplicity","effect_measures","intervals","exploratory_labeling"):
            if len(str(row.get(field,"")))<12: raise ValueError(f"Specify {field}, with rationale when adjustment is not appropriate")
        if row["primary_comparisons"]==0 and len(str(row.get("descriptive_only_reason","")))<20: raise ValueError("Explain why the study is descriptive-only without primary comparisons")
    except (OSError,ValueError,TypeError) as exc: return Result(False,"statistical_reporting_plan",str(exc))
    return Result(True,"statistical_reporting_plan","Primary comparison family, multiplicity and effect/interval reporting explicit")

@check("source_record_spotcheck")
def source_record_spotcheck(ctx):
    from ..recordaudit import verify
    try:
        verify(ctx.project)
    except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error, ImportError) as exc:
        return Result(False, "source_record_spotcheck", str(exc))
    return Result(True, "source_record_spotcheck", "Selected records re-read from original and analysis files with actual field comparisons")

@check("reference_usage")
def reference_usage(ctx):
    from .refs import citekeys
    try:
        library=load(ctx.project,"06_refs/library.json"); entries={r["citekey"]:r for r in library["entries"]}
        cited=set()
        from ..maturity import enabled
        if enabled(ctx.project):
            from ..benchmarkmetrics import _displays
            cited.update(citekeys((ctx.project/"07_manuscript/full_manuscript.md").read_text(encoding="utf-8")))
            _displays(ctx.project, "science", cited)
            names = ("supplementary_methods",)
        else:
            names = ("introduction","methods","results","discussion","abstract","supplementary_methods")
        for name in names:
            path=ctx.project/f"07_manuscript/{name}.md"
            if path.is_file(): cited.update(citekeys(path.read_text(encoding="utf-8")))
        usage=ctx.project/"06_refs/usage.json"
        reasons=json.loads(usage.read_text(encoding="utf-8")).get("uncited_reasons",{}) if usage.is_file() else {}
        absent=[key for key in entries.keys()-cited if len(str(reasons.get(key,"")))<20]
        if absent: return Result(False,"reference_usage","Each unused library entry needs a concrete non-use reason: "+", ".join(sorted(absent)))
    except (OSError,ValueError,KeyError) as exc: return Result(False,"reference_usage",str(exc))
    return Result(True,"reference_usage",f"library={len(entries)}, actually cited={len(cited)}, unused explained={len(entries.keys()-cited)}; never pad citations")

@check("manuscript_size_health")
def manuscript_size_health(ctx):
    from ..benchmarkmetrics import metrics_report
    try:
        data=metrics_report(ctx.project)
        words=", ".join(f"{key}={n if n is not None else 'unknown'}" for key,n in data["words"].items())
        issues=" | ".join(f"{key}: {', '.join(notes)}" for key,notes in data["attention"].items())
        signals = data.get("signals", {})
        if signals:
            issues += " Independent assessment pending: " + " | ".join(
                f"{domain}={','.join(keys)}" for domain,keys in signals.items())
        return Result(not issues,"manuscript_size_health",
                      f"{data.get('count_unit', 'Comparable prose')} {words}. Body total {data.get('body_word_total', 'unknown')}, "
                      f"distinct body citations {data.get('main_reference_total', 'unknown')}, main bibliography {data['main_total']}. " +
                      (issues + ". Investigate coverage. Independent adjudication of active gaps is required before handoff. Never pad." if issues else "No quantity signal."),
                      severity="warn")
    except (OSError,ValueError,TypeError,KeyError) as exc: return Result(False,"manuscript_size_health",str(exc))

@check("journal_display_fit")
def journal_display_fit(ctx):
    from ..journalrules import display_limits,compare
    try:
        plan=load(ctx.project,"08_submission/integration/artifact_plan.json")
        counts={k:len(plan.get(k,[])) for k in ("main_figures","main_tables","supp_figures","supp_tables")}
        counts["main_display_items"]=counts["main_figures"]+counts["main_tables"]
        problems=compare(counts,display_limits(ctx.project))
        reason=plan.get("journal_adaptation_reason","")
        # S20 keeps the first derived scientific copy pristine. Its presentation
        # decision therefore belongs in the already sealed target profile until
        # S21/S22 actually apply that decision to the journal-specific plan.
        if not reason and ctx.stage.id=="S20_journal":
            reason=load(ctx.project,"08_submission/target_journal.json").get("journal_adaptation_reason","")
        if not isinstance(reason,str) or len(reason.strip())<30: problems.append("At journal choice, justify actual retain/combine/move decisions before adapting text; keep scientific inventory unchanged")
    except (OSError,ValueError,TypeError) as exc: problems=[str(exc)]
    return Result(not problems,"journal_display_fit","; ".join(problems) or "Journal display inventory checked before production")


@check("legend_length_advice")
def legend_length_advice(ctx):
    from ..qualitylimits import check_limit
    from .artifacts import _split_blocks
    rel=ctx.spec.get("path","05_figures/legends.md")
    if not ctx.p(rel).is_file(): return Result(False,"legend_length_advice",f"missing {rel}")
    cap=check_limit(ctx)
    advisory=int(ctx.target("figure_legend_words_max",180)); long=[]
    for key,value in _split_blocks(ctx.read(rel)).items():
        count=len(re.findall(r"\b[A-Za-z][A-Za-z'-]*\b",value))
        if count>(cap or advisory): long.append(f"{key}: {count} words")
    return Result(not long,"legend_length_advice","; ".join(long) or "Legend length checked without discarding necessary decoding",
                  severity="fail" if cap is not None else "warn")
