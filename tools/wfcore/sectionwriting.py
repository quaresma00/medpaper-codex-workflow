"""Section-local medical editing, bound to actual prose and its read-back sources.

This records an executor's reading, not an AI detector or a semantic proof. It reuses
the existing build receipts and never stores a duplicate draft or a report per section.
"""
from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher
from pathlib import Path

from . import buildproof
from .packagefreeze import _safe_path, _sha256
from .readiness import atomic_json
from .state import State, version_tuple

TOOL = "section_medical_polish"
NEGATION = re.compile(r"\b(?:not|no|never|neither|without|cannot|unable)\b", re.I)
SECTIONS = {"methods": "S08_methods", "supplementary_methods": "S08_methods",
            "results": "S09_results", "introduction": "S14_introduction",
            "discussion": "S16_discussion", "abstract": "S17_assemble"}


def section_path(value):
    rel = f"07_manuscript/{value}.md" if value in SECTIONS else str(value).replace("\\", "/")
    if rel not in {f"07_manuscript/{name}.md" for name in SECTIONS}:
        raise ValueError("Use one scientific section, not full_manuscript.md or an upload")
    return rel


def _modern(project):
    state = State(project)
    return state.exists() and version_tuple(str(state.load().data.get("engine_pin", "0"))) >= (1, 28, 0)


def enabled(project):
    return _modern(project) or any(row.get("tool") == TOOL for row in buildproof.load(project).values())


def facts(text):
    # Keep values/operators, negation and core design signals. This is deliberately
    # stricter than publication-house-style normalization: section editing is wording.
    from text.polish import CITE_RE, KEY_RE, ART_RE, _normalize_for_facts
    citations = sorted({k for group in CITE_RE.findall(text) for k in KEY_RE.findall(group)})
    artifacts = sorted({re.sub(r"\s+", " ", a).casefold().replace("fig.", "figure").replace("fig ", "figure ")
                        for a in ART_RE.findall(text)})
    body = CITE_RE.sub(" ", ART_RE.sub(" ", text))
    body = re.sub(r"^\s{0,3}#{1,6}\s+.*$", " ", body, flags=re.M)
    number_text = _normalize_for_facts(body)
    numbers = sorted(re.findall(r"(?<![\w.])[-+−]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?", number_text))
    pvalues = sorted(re.sub(r"\s+", "", p).casefold().replace("≤", "<=").replace("≥", ">=")
                     for p in re.findall(r"\b[Pp]\s*[<>=≤≥]\s*(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?", body))
    negative = NEGATION.findall(body.casefold().replace("can't", "cannot"))
    negation = {"markers":len(negative)}
    design = sorted({token.replace("randomised","randomized") for token in re.findall(
        r"\b(?:retrospective|prospective|observational|non-randomi[sz]ed|randomi[sz]ed|cross-sectional|case-control|post-hoc|exploratory|prespecified)\b", body.casefold())})
    direction_map = {"higher":"up", "increased":"up", "elevated":"up",
                     "lower":"down", "decreased":"down", "reduced":"down"}
    direction = sorted(direction_map[word] for word in re.findall(
        r"\b(?:higher|increased|elevated|lower|decreased|reduced)\b", body.casefold()))
    return {"numbers": numbers, "pvalues": pvalues, "citekeys": citations, "artifacts": artifacts,
            "negation": negation, "design": design, "direction": direction}


def _paragraphs(text):
    return [part.strip() for part in re.split(r"\n\s*\n", text.replace("\r\n", "\n")) if part.strip()]


def _fingerprints(text):
    return [hashlib.sha256(part.encode("utf-8")).hexdigest().upper() for part in _paragraphs(text)]


def _protected_changes(before, after):
    # The lexicon can detect opposing substitutions, not define every valid synonym.
    # Losing a recognized word (e.g. higher -> greater) is not proof of reversed science.
    old_direction = before.get("direction", [])
    new_direction = after.get("direction", [])
    up_delta = new_direction.count("up") - old_direction.count("up")
    down_delta = new_direction.count("down") - old_direction.count("down")
    return [name for name, value in after.items() if value != before.get(name)
            and (name != "direction" or up_delta * down_delta < 0)]


def _changes(text, params):
    # Historic unfinished receipts keep their original checks, not a reconstructed baseline.
    return _protected_changes(params.get("facts_before", {}), facts(text))


def comparison(project, section):
    project = Path(project).resolve(); rel = section_path(section); path = _safe_path(project, rel)[1]
    row = buildproof.load(project).get(rel, {}); params = row.get("parameters", {})
    if row.get("tool") != TOOL or not path.is_file(): return None
    return {"baseline_sha256": params.get("original_sha256"), "current_sha256": _sha256(path),
            "protected_changes": _changes(path.read_text(encoding="utf-8"), params),
            "local_equivalence_available": bool(params.get("paragraph_sha256"))}


def _source_paths(project, sources):
    paths=[]
    for source in sources:
        rel,path=_safe_path(project,str(source).replace("\\", "/"))
        if not path.is_file(): raise ValueError(f"Actual reading source missing: {rel}")
        if rel.startswith((".wf/", "08_submission/")):
            raise ValueError("Use scientific facts/literature as reading sources, not workflow receipts or journal uploads")
        paths.append(path)
    if not paths: raise ValueError("Declare at least one actual source used to read back this section (--source)")
    return paths


def begin(project, section, sources, *, scientific_reset=False):
    project=Path(project).resolve();rel=section_path(section);path=_safe_path(project,rel)[1]
    if Path(rel).stem=="abstract" and State(project).exists():
        from . import earlyreview
        errors=earlyreview.verify(project)
        if errors: raise ValueError("; ".join(errors))
    text=path.read_text(encoding="utf-8");rows=buildproof.load(project);old=rows.get(rel,{})
    if old.get("tool")==TOOL and old.get("parameters",{}).get("status")=="editing":
        if not scientific_reset:
            return {"section":rel,"status":"editing","preserved_baseline":True}
        from .revision import active
        revision=active(project)
        items=(revision or {}).get("items",[])
        if not any(item.get("change_type")=="scientific" and
                   (rel in item.get("affected_sources",[]) or rel in (revision or {}).get("rebuild_files",[])) for item in items):
            raise ValueError("Reset an unfinished baseline only inside the section's actual scientific revision")
    prior = old.get("parameters", {})
    restore = None
    if old.get("tool")==TOOL and prior.get("status")=="accepted" and old.get("sha256") != _sha256(path):
        from .earlyreview import current_policy
        if State(project).exists() and current_policy(project):
            from .revision import active
            revision = active(project) or {}
            scope = any(item.get("change_type")=="scientific" and
                        (rel in item.get("affected_sources",[]) or rel in revision.get("rebuild_files",[]))
                        for item in revision.get("items",[]))
            from .rebuildhistory import revisiting
            if revisiting(State(project).load(), SECTIONS[Path(rel).stem]):
                pass  # Authorized stage rebuild, prior accepted digest retained below.
            elif scientific_reset:
                if not (scope and revision.get("baseline",{}).get(rel) == old.get("sha256")):
                    raise ValueError("Scientific correction requires a scoped batch started on the accepted section")
            else:
                restore = prior.get("accepted_baseline")
                if not restore or restore.get("original_sha256") != old.get("sha256"):
                    raise ValueError("Restore the last accepted section before beginning a new edit")
    source_paths=_source_paths(project,sources)
    if path in source_paths: raise ValueError("The section is the output; declare its actual factual reading sources")
    if rel==section_path("introduction"):
        from . import readerfirst
        if readerfirst.enabled(project):
            closest = readerfirst.closest(project)
            comparator = _safe_path(project, closest["fulltext"])[1]
            if comparator not in source_paths:
                source_paths.append(comparator)
    parameters={"schema":2,"status":"editing","original_sha256":_sha256(path),"facts_before":facts(text),
                "paragraph_sha256":_fingerprints(text)}
    if restore:
        parameters.update(restore)
        parameters["prior_edit_detected"] = True
    if prior.get("status")=="accepted":
        parameters["prior_accepted_sha256"] = old.get("sha256")
    buildproof.record(project,path,[*source_paths,Path(__file__)],entrypoints=source_paths,tool=TOOL,parameters=parameters)
    return {"section":rel,"status":"editing","restored_accepted_baseline": bool(restore)}


def _specific(value):
    if not isinstance(value, str): return False
    value=str(value or "").strip()
    return bool(re.search(r"[A-Za-z\u4e00-\u9fff]",value)) and not re.fullmatch(r"(?:ok|pass|todo|pending|checked|reviewed|passed|no changes|all correct)[.! ]*",value,re.I)


def _clinical_scope(project, rel, text, review):
    """Reject empty or interchangeable readings, leaving adequacy to real readers."""
    from . import readerfirst
    if not readerfirst.enabled(project):
        return
    clean = lambda s: " ".join(s.casefold().split()) if isinstance(s,str) else ""
    readings = [clean(review.get(key)) for key in ("clinical_reading", "fact_readback")]
    if any(len(value)<12 for value in readings) or readings[0]==readings[1]:
        raise ValueError("Distinguish what readers learn from this section and what you verified against its sources")
    from .draftquality import argument, current_rules
    if current_rules(project):
        argument(Path(rel).stem, text, review)
    if rel != section_path("introduction"):
        return
    quote = clean(review.get("quote"))
    body = re.sub(r"^ {0,3}#{1,6}\s+.*$", "", text, flags=re.M)
    if not quote or quote not in clean(body):
        raise ValueError("Quote the gap in the Introduction prose, not a heading")
    key = readerfirst.closest(project)["citekey"]
    if not key or not re.search(r"(?<![\w.-])"+re.escape(key)+r"(?![\w-])", review["fact_readback"],re.ASCII):
        raise ValueError("In fact_readback name the closest benchmark citekey and assess the actual remaining gap. Do not force a citation into the manuscript")


def introduction_handoff(project):
    """Carry measured values and the exact accepted gap forward without manual recounts."""
    from . import readerfirst
    if not readerfirst.enabled(project):
        return ""
    rel = section_path("introduction")
    row = buildproof.load(project).get(rel,{})
    params = row.get("parameters",{})
    if row.get("tool") != TOOL or params.get("status")!="accepted" or row.get("sha256")!=_sha256(project/rel):
        raise ValueError("Use the accepted current Introduction before handoff")
    review = params["review"]
    _clinical_scope(project,rel,(project/rel).read_text(encoding="utf-8"),review)
    from .maturity import enabled
    if enabled(project):
        return f"Clinical gap — {' '.join(review['quote'].split())}. Check the evidence for this claim, not length."
    from .benchmarkmetrics import metrics_report
    metrics = metrics_report(project,section="introduction")
    return (f"Introduction — {metrics['words']['introduction']} comparable words, "
            f"{metrics['introduction']} distinct cited sources. Gap — {' '.join(review['quote'].split())}")


def _equivalent_wording(project, path, row, review, text):
    """Bind an executor's local equivalence judgment; never infer semantic acceptance."""
    params = row["parameters"]; assessment = review.get("wording_equivalence")
    if not isinstance(assessment, dict) or not params.get("paragraph_sha256"):
        raise ValueError("Medical wording changed protected content: negation. Supply actual source-bound "
                         "wording_equivalence for an equivalent rephrasing; otherwise restore the passage "
                         "or route a scientific correction. Historic baselines cannot be reconstructed.")
    if (assessment.get("baseline_sha256") != params["original_sha256"]
            or assessment.get("current_sha256") != _sha256(path)):
        raise ValueError("Wording equivalence is stale or is not bound to the actual before/after section")
    if assessment.get("verdict") != "UNCHANGED_SCIENCE":
        raise ValueError("Changed scientific meaning requires its source-owned scientific correction")
    before_hashes = params["paragraph_sha256"]; after_hashes = _fingerprints(text)
    blocks = [op for op in SequenceMatcher(None, before_hashes, after_hashes, autojunk=False).get_opcodes()
              if op[0] != "equal"]
    passages = assessment.get("passages")
    if not isinstance(passages, list) or len(passages) != len(blocks):
        raise ValueError("Assess every changed paragraph block in order, without unrelated or omitted passages")
    sources = set(buildproof.project_inputs(project, row))
    for passage, (_, a, b, c, d) in zip(passages, blocks):
        if not isinstance(passage, dict): raise ValueError("Use actual before/after passages, not a pass flag")
        before = str(passage.get("before", "")); after = str(passage.get("after", ""))
        if (not before.strip() or not after.strip() or _fingerprints(before) != before_hashes[a:b]
                or _fingerprints(after) != after_hashes[c:d]):
            raise ValueError("Before/after passages do not match the original baseline and current changed blocks")
        old_facts, new_facts = facts(before), facts(after)
        changed = [key for key in _protected_changes(old_facts, new_facts) if key != "negation"]
        if changed:
            raise ValueError("Local wording changed protected content: " + ", ".join(changed))
        # Bare addition/removal of a negative reverses an otherwise identical proposition.
        # A broader paraphrase still requires the actual medical/source judgment below.
        def positive_tokens(value):
            value = NEGATION.sub(" ", value.casefold().replace("can't", "cannot"))
            return re.findall(r"\w+|[<>=≤≥%]", value)
        if old_facts["negation"] != new_facts["negation"] and positive_tokens(before) == positive_tokens(after):
            raise ValueError("A bare negation reversal is protected content, not equivalent medical wording")
        if not all(_specific(passage.get(key)) for key in ("medical_meaning", "direction_negation_uncertainty")):
            raise ValueError("Explain the same medical proposition, scope, polarity and uncertainty before and after")
        source = passage.get("source_readback", {})
        if not isinstance(source, dict) or source.get("path") not in sources:
            raise ValueError("Bind equivalence to an actual declared scientific reading source")
        source_text = _safe_path(project, source["path"])[1].read_text(encoding="utf-8")
        quote = str(source.get("quote", "")).strip()
        if not _specific(quote) or quote not in source_text or not _specific(source.get("interpretation")):
            raise ValueError("Provide the actual supporting source passage and its specific medical interpretation")
    return assessment


def accept(project,section,review):
    project=Path(project).resolve();rel=section_path(section);path=_safe_path(project,rel)[1]
    rows=buildproof.load(project);row=rows.get(rel,{})
    params=row.get("parameters",{})
    if row.get("tool")!=TOOL or params.get("status")!="editing":
        raise ValueError("Begin this section's medical reading before editing it")
    if not buildproof.inputs_current(row): raise ValueError("A factual reading source changed; resolve its scientific revision before accepting wording")
    text=path.read_text(encoding="utf-8")
    changes=_changes(text,params)
    if changes and changes!=["negation"]:
        raise ValueError("Medical wording changed protected content: "+", ".join(changes)+
                         ". Restore meaning or route a real scientific correction; do not reset to make the gate green.")
    if not isinstance(review,dict): raise ValueError("Use the executor's actual medical reading, not a boolean pass")
    equivalence=_equivalent_wording(project,path,row,review,text) if changes else None
    quote=str(review.get("quote","")).strip()
    normal=lambda s: re.sub(r"\s+"," ",s).strip()
    if len(quote)<20 or normal(quote) not in normal(text): raise ValueError("Quote a real current section passage being medically interpreted")
    if not _specific(review.get("clinical_reading")) or not _specific(review.get("fact_readback")):
        raise ValueError("Explain the actual medical meaning and scientific read-back, including applicable design, uncertainty and limitations")
    _clinical_scope(project,rel,text,review)
    from .medicalstyle import diagnose
    findings=diagnose(text,rel);resolutions=review.get("resolutions",{})
    if not isinstance(resolutions,dict): raise ValueError("Retained wording needs source-specific reasons")
    unresolved=[f for f in findings if not _specific(resolutions.get(f["id"]))]
    if unresolved:
        raise ValueError("Read/fix actual medical-language findings or explain legitimate retained use: "+
                         "; ".join(f["kind"]+" at "+f["locator"] for f in unresolved[:5]))
    row.update(sha256=_sha256(path),content_sha256=buildproof.content_digest(path))
    row["parameters"]={**params,"status":"accepted","review":{key:review[key] for key in ("quote","clinical_reading","fact_readback")},
                       "retained_wording":{f["id"]:resolutions[f["id"]] for f in findings}}
    if "argument" in review:
        row["parameters"]["review"]["argument"] = review["argument"]
    # Preserve the actual accepted facts and paragraph positions, never a second prose copy.
    row["parameters"]["accepted_baseline"] = {"original_sha256":row["sha256"],
        "facts_before":facts(text),"paragraph_sha256":_fingerprints(text)}
    if equivalence: row["parameters"]["wording_equivalence"]=equivalence
    rows[rel]=row;atomic_json(project/buildproof.RECEIPTS,rows)
    return {"section":rel,"status":"accepted","actual_source_files":len(buildproof.project_inputs(project,row))}


def problems(project,sections,optional=()):
    if not enabled(project): return []
    rows=buildproof.load(project);out=[]
    optional={section_path(x) for x in optional}
    for section in sections:
        rel=section_path(section);path=_safe_path(project,rel)[1];row=rows.get(rel,{})
        if not _modern(project) and row.get("tool")!=TOOL:
            continue  # One scoped edit in an old project never backfills all old sections.
        if not path.is_file() and rel in optional: continue
        if (not path.is_file() or row.get("tool")!=TOOL or row.get("parameters",{}).get("status")!="accepted"
                or row.get("sha256")!=_sha256(path) or not buildproof.inputs_current(row)):
            out.append(f"{rel}: current section-level medical edit/read-back is missing, changed or stale")
        else:
            from .draftquality import argument, current_rules
            if current_rules(project):
                try:
                    argument(path.stem, path.read_text(encoding="utf-8"), row["parameters"].get("review", {}))
                except (ValueError, TypeError, KeyError, AttributeError) as exc:
                    out.append(f"{rel}: {exc}")
    return out
