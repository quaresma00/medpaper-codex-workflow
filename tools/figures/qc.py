#!/usr/bin/env python3
"""Deterministic figure QC. Run this before spending a look at the figure.

    .venv/Scripts/python.exe tools/figures/qc.py --all
    .venv/Scripts/python.exe tools/figures/qc.py --figure "Figure 1"
    .venv/Scripts/python.exe tools/figures/qc.py --crop "Figure 1" --cols 2 --rows 1 --cell B

Reads PNGs with matplotlib.image (no Pillow needed) and merges the artist-level
sidecars that style.save() writes. Results go to 05_figures/qc/qc_report.json, which
the S11 gate reads.

What this cannot do: judge whether the figure is readable. That still needs a human or
a model looking at the image. Passing QC is necessary, not sufficient.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.image as mpimg  # noqa: E402
import numpy as np  # noqa: E402

MM_PER_IN = 25.4
WIDTHS_MM = {"single": 90.0, "1.5": 140.0, "double": 180.0}


def repo_root() -> Path:
    return Path(os.environ.get("MEDPAPER_ROOT") or Path(__file__).resolve().parents[2])


def project_root() -> Path:
    return Path(os.environ.get("MEDPAPER_PROJECT") or repo_root() / "project")


def targets() -> dict:
    """Read [targets] from pipeline.toml, with project overrides."""
    import tomllib
    out = {}
    for p in (repo_root() / "pipeline" / "pipeline.toml",
              project_root() / ".wf" / "config.toml"):
        if p.exists():
            try:
                out.update(tomllib.loads(p.read_text(encoding="utf-8")).get("targets", {}))
            except tomllib.TOMLDecodeError:
                pass
    return out


def load_plan() -> dict:
    p = project_root() / "01_protocol" / "artifact_plan.json"
    if not p.exists():
        raise SystemExit("01_protocol/artifact_plan.json missing - QC needs the plan for target widths")
    return json.loads(p.read_text(encoding="utf-8"))


def load_archetypes() -> dict:
    import tomllib
    p = repo_root() / "reference" / "archetypes.toml"
    if not p.exists():
        return {}
    return tomllib.loads(p.read_text(encoding="utf-8"))


def plan_figures(plan: dict) -> list[dict]:
    return list(plan.get("main_figures", [])) + list(plan.get("supp_figures", []))


# ---------------------------------------------------------------------------
# pixel analysis
# ---------------------------------------------------------------------------
def read_png(path: Path) -> np.ndarray:
    arr = mpimg.imread(str(path))          # float 0..1 or uint8
    if arr.dtype != np.uint8:
        arr = (np.clip(arr, 0, 1) * 255).astype(np.uint8)
    if arr.ndim == 2:
        arr = np.dstack([arr] * 3)
    if arr.shape[2] == 4:                  # composite over white
        a = arr[:, :, 3:4].astype(np.float32) / 255.0
        arr = (arr[:, :, :3].astype(np.float32) * a + 255.0 * (1 - a)).astype(np.uint8)
    return arr[:, :, :3]


def content_bbox(rgb: np.ndarray, white: int = 250) -> tuple[int, int, int, int] | None:
    ink = np.any(rgb < white, axis=2)
    rows = np.where(ink.any(axis=1))[0]
    cols = np.where(ink.any(axis=0))[0]
    if rows.size == 0 or cols.size == 0:
        return None
    return int(cols[0]), int(rows[0]), int(cols[-1]), int(rows[-1])


def grey_regions(rgb: np.ndarray, lo: int = 100, hi: int = 200,
                 min_area: int = 40) -> list[dict]:
    """Connected mid-grey regions - candidate leftover grey footnotes.

    Only meaningful for vector-style statistical plots. Photographic, blot, IHC and
    heat-map panels put large amounts of legitimate pixel data in this band, so the
    result is reported as a hint, never as a failure.
    """
    r, g, b = rgb[:, :, 0].astype(np.int16), rgb[:, :, 1].astype(np.int16), rgb[:, :, 2].astype(np.int16)
    neutral = (np.abs(r - g) < 12) & (np.abs(g - b) < 12) & (np.abs(r - b) < 12)
    mask = neutral & (r >= lo) & (r <= hi)
    if not mask.any():
        return []
    try:
        from scipy import ndimage
        lab, n = ndimage.label(mask)
        out = []
        for sl in ndimage.find_objects(lab):
            h = sl[0].stop - sl[0].start
            w = sl[1].stop - sl[1].start
            area = int(mask[sl].sum())
            if area < min_area:
                continue
            aspect = w / max(h, 1)
            out.append({"x": int(sl[1].start), "y": int(sl[0].start), "w": int(w), "h": int(h),
                        "area": area, "aspect": round(aspect, 2),
                        "text_like": bool(1.5 < aspect < 60 and 4 <= h <= 40)})
        out.sort(key=lambda d: -d["area"])
        _ = n
        return out[:25]
    except ImportError:
        return [{"note": "scipy not installed; only the total mid-grey pixel count is available",
                 "grey_pixels": int(mask.sum())}]


# ---------------------------------------------------------------------------
def qc_figure(entry: dict, tgt: dict, arch_reg: dict | None = None, project: Path | None = None) -> dict:
    from wfcore.figurejobs import job,FigureBusy
    project=project or project_root()
    try:
        with job(project,str(entry.get("id","?")),"QC"):
            return _qc_figure(entry,tgt,arch_reg,project)
    except FigureBusy as exc:
        return {"id":str(entry.get("id","?")),"pending":True,"ok":False,"visual_reviewed":False,
                "checks":[{"name":"figure_job_pending","ok":False,"severity":"fail","detail":str(exc)}]}


def _qc_figure(entry: dict, tgt: dict, arch_reg: dict | None = None, project: Path | None = None) -> dict:
    project = project or project_root()
    from wfcore.clinicalpresentation import profile
    journal=str(entry.get("file","")).startswith("08_submission/")
    production=profile(project,journal)
    tgt={**tgt,**{k:v for k,v in production.items() if k not in {"basis","number_format"}}}
    fid = str(entry.get("id", "?"))
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str, severity: str = "fail") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail, "severity": severity})

    png_rel = entry.get("file", "")
    png = project / png_rel if png_rel else None
    if not png or not png.exists():
        add("png_exists", False, f"{png_rel or '(no file in plan)'} not rendered")
        return {"id": fid, "png": png_rel, "checks": checks, "ok": False, "visual_reviewed": False}
    add("png_exists", True, png_rel)

    rgb = read_png(png)
    h_px, w_px = rgb.shape[:2]

    width_class = entry.get("width", "single")
    target_mm = float(tgt.get("column_width_mm_"+width_class,WIDTHS_MM.get(width_class,90.0)))
    eff_dpi = w_px / (target_mm / MM_PER_IN)
    dpi_min = float(tgt.get("figure_dpi_min", 300))
    add("effective_dpi", eff_dpi >= dpi_min,
        f"{w_px}x{h_px} px at {width_class} width ({target_mm:.0f} mm) = {eff_dpi:.0f} dpi "
        f"(floor {dpi_min:.0f})")

    bbox = content_bbox(rgb)
    if bbox is None:
        add("has_content", False, "the image is blank")
    else:
        x0, y0, x1, y1 = bbox
        m = {"left": x0, "top": y0, "right": w_px - 1 - x1, "bottom": h_px - 1 - y1}
        pct = {k: 100.0 * v / (w_px if k in ("left", "right") else h_px) for k, v in m.items()}
        add("has_content", True,
            "margins px " + ", ".join(f"{k}={v}" for k, v in m.items())
            + " | % " + ", ".join(f"{k}={v:.1f}" for k, v in pct.items()))
        add("not_clipped", all(v >= 1 for v in m.values()),
            "content touches the canvas edge on: "
            + ", ".join(k for k, v in m.items() if v < 1) if any(v < 1 for v in m.values())
            else "content clear of all four edges")
        worst = max(pct.values())
        add("no_excess_whitespace", worst <= 8.0,
            f"largest margin {worst:.1f}% of the canvas"
            + ("" if worst <= 8.0 else " - constrained layout is probably not doing its job"))
        pairs = [("left", "right"), ("top", "bottom")]
        asym = []
        for a, b in pairs:
            lo, hi = sorted((m[a], m[b]))
            if hi > 6 and lo > 0 and hi / lo > 2.0:
                asym.append(f"{a}/{b} = {m[a]}/{m[b]} px")
            elif hi > 6 and lo == 0:
                asym.append(f"{a}/{b} = {m[a]}/{m[b]} px")
        add("margins_symmetric", not asym,
            "asymmetric: " + "; ".join(asym) if asym else "opposing margins within 2x")

    greys = grey_regions(rgb)
    textish = [g for g in greys if g.get("text_like")]
    add("no_grey_footnote_text", not textish,
        f"{len(textish)} text-shaped mid-grey region(s), largest at "
        f"({textish[0]['x']},{textish[0]['y']}) {textish[0]['w']}x{textish[0]['h']} px"
        if textish else "no text-shaped mid-grey regions",
        severity="warn")

    tiff_rel = entry.get("pdf") or entry.get("tiff", "")
    tiff = project / tiff_rel if tiff_rel else None
    add("publication_master", bool(tiff and tiff.exists()),
        f"{tiff_rel} ({tiff.stat().st_size // 1024} KB)" if tiff and tiff.exists()
        else f"{tiff_rel or '(none declared)'} missing - retain a vector PDF or existing TIFF master")

    archetype = entry.get("archetype")
    from wfcore.checks.artifacts import legacy_other_reading
    custom_required = archetype == "other" and not legacy_other_reading(project, entry)
    elements_found: dict = {}
    sidecar = project / "05_figures" / "qc" / f"{Path(png_rel).stem}.artist.json"
    if sidecar.exists():
        art = json.loads(sidecar.read_text(encoding="utf-8"))
        if "text_roles" in art:
            roles = art["text_roles"]
            malformed = not isinstance(roles, list) or any(not isinstance(row, dict) for row in roles)
            subtitles = [] if malformed else [row for row in roles if row.get("role") == "subtitle" and str(row.get("text", "")).strip()]
            add("no_figure_subtitle", not malformed and not subtitles,
                "Malformed observed text roles" if malformed else
                "Recognized subtitle text must be removed from plotting source: " + str(subtitles[:3]) if subtitles else
                "No recognized subtitle slot; untagged text still requires actual medical/visual review")
        if art.get("engine") == "R":
            from wfcore.packagefreeze import _sha256, _safe_path
            problems = []
            for rel, expected in art.get("render_hashes", {}).items():
                _, path = _safe_path(project, rel)
                if not path.is_file() or _sha256(path) != expected:
                    problems.append(f"render changed: {rel}")
            if not art.get("render_hashes") or png_rel not in art["render_hashes"]:
                problems.append("no bound PNG render receipt")
            script = art.get("script", "")
            if script != entry.get("script"):
                problems.append("R plotting script differs from plan")
            if script:
                _, source = _safe_path(project, script)
                if not source.is_file() or _sha256(source) != art.get("script_sha256"):
                    problems.append("R script changed after render")
            source_hashes = art.get("source_hashes", {})
            if set(source_hashes) != set(entry.get("source_results", [])):
                problems.append("R source-result identities differ from plan")
            for rel, expected in source_hashes.items():
                _, source = _safe_path(project, rel)
                if not source.is_file() or _sha256(source) != expected:
                    problems.append(f"result changed: {rel}")
            if "renv" in art:
                from analysis.reproduce import renv_context
                try:
                    if art["renv"] != renv_context(project):
                        problems.append("R environment activation/lockfile changed after rendering")
                except (OSError, ValueError) as exc:
                    problems.append(str(exc))
            add("r_render_provenance", not problems, "; ".join(problems) or "R script, result inputs and rendered outputs match")
            mf, ml = art.get("min_font_pt"), art.get("min_line_pt")
            def measurement(name, value, passed, detail, reading_key):
                add(name, value is not None and passed, detail, severity="warn" if value is None else "fail")
                if value is None:
                    checks[-1].update(status="not_verifiable", reading_key=reading_key,
                                      detail=detail + "; inspect actual rendering and record inapplicability only when there is genuinely no relevant text/stroke")
            measurement("min_font_size", mf, mf is not None and mf >= float(tgt.get("figure_font_pt_min", 6)),
                        f"SVG measured minimum font {mf} pt", "font_readability")
            if tgt.get("figure_font_pt_max") is not None:
                maximum=art.get("max_font_pt")
                measurement("max_font_size", maximum, maximum is not None and maximum<=float(tgt["figure_font_pt_max"]),
                            f"Measured maximum font {maximum} pt", "font_readability")
            measurement("min_line_width", ml, ml is not None and ml >= float(tgt.get("figure_line_pt_min", .5)),
                        f"SVG measured minimum stroke {ml} pt", "stroke_readability")
            add("r_text_canvas_bounds", not art.get("text_clipped_at_edge"),
                f"{len(art.get('text_clipped_at_edge', []))} text boxes exceed canvas (conservative height estimate)")
            add("r_text_box_collisions", not art.get("r_text_box_collisions"),
                str(art.get("r_text_box_collisions", [])[:3]) or "no estimated text-box collisions")
            add("r_visual_measurement_limits", False, "; ".join(art.get("measurement_limits", [])), severity="warn")
            elements_found = art.get("elements", {})
            if archetype and arch_reg:
                not_applicable = {}
                try:
                    not_applicable = _km_censoring_exception(project, entry, art)
                except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                    add("km_censoring_context", False, str(exc))
                checks.extend(_archetype_checks(archetype, elements_found, arch_reg, not_applicable, entry=entry, custom_required=custom_required))
            blocking = [c for c in checks if not c["ok"] and c["severity"] == "fail"]
            return {"id": fid, "png": png_rel, "engine": "R", "archetype": archetype,
                    "element_reading_version": 1,
                    "width_class": width_class, "pixels": [w_px, h_px], "effective_dpi": round(eff_dpi, 1),
                    "checks": checks, "ok": not blocking, "visual_reviewed": False,
                    "png_sha256": _sha256(png)}
        font_min = float(tgt.get("figure_font_pt_min", 6.0))
        line_min = float(tgt.get("figure_line_pt_min", 0.5))
        mf, ml = art.get("min_font_pt"), art.get("min_line_pt")
        add("min_font_size", mf is None or mf >= font_min,
            f"smallest text {mf} pt (floor {font_min} pt)")
        if tgt.get("figure_font_pt_max") is not None:
            maximum=art.get("max_font_pt")
            add("max_font_size",maximum is not None and maximum<=float(tgt["figure_font_pt_max"]),f"Measured maximum font {maximum} pt")
        add("min_line_width", ml is None or ml >= line_min,
            f"thinnest line {ml} pt (floor {line_min} pt)")
        ov = art.get("axes_tightbbox_overlaps", [])
        add("no_panel_overlap", not ov,
            f"{len(ov)} panel bounding-box overlap(s): {ov[:3]}" if ov
            else f"{art.get('n_axes', 0)} axes, no tightbbox overlap")
        cl = art.get("text_clipped_at_edge", [])
        add("no_text_clipped", not cl,
            f"{len(cl)} clipped text element(s): {[c['text'] for c in cl[:3]]}" if cl
            else "no text clipped at the canvas edge")

        gw = art.get("glyph_warnings", [])
        add("no_missing_glyphs", not gw,
            f"{len(gw)} character(s) have no glyph in this font and will print as boxes: "
            f"{[g[:60] for g in gw[:2]]}" if gw
            else "every character has a glyph in the embedded font")
        tc = art.get("tick_label_collisions", [])
        add("no_tick_label_collision", not tc,
            f"{len(tc)} collision(s): "
            + "; ".join(f"axes {c['axes']} {c['axis']}-axis {c['labels']} overlap by "
                        f"{c['overlap_px']} px" for c in tc[:3]) if tc
            else "adjacent tick labels are clear of each other")
        iv = art.get("interior_voids", [])
        add("no_interior_void", not iv,
            f"{len(iv)} dead band(s) between panels: "
            + "; ".join(f"axes {v['axes']} {v['direction']} gap {v['gap_pct']}%"
                        for v in iv[:3])
            + ". Reduce gridspec hspace/wspace, or the panel ratios." if iv
            else "no wasted space between panels")

        elements_found = art.get("elements", {})
        base = elements_found.get("baseline_zero", {})
        if base:
            add("bar_baseline_zero", bool(base.get("found")), base.get("evidence", ""))

        if archetype and arch_reg:
            checks.extend(_archetype_checks(archetype, elements_found, arch_reg, entry=entry, custom_required=custom_required))
    else:
        add("artist_audit_present", False,
            f"no sidecar at 05_figures/qc/{Path(png_rel).stem}.artist.json - "
            "render R through render_r.py/medpaper_save(), or Matplotlib through figures.style.save(), so fonts, line widths, glyphs, tick "
            "collisions and archetype elements can be measured")

    blocking = [c for c in checks if not c["ok"] and c["severity"] == "fail"]
    return {
        "id": fid,
        "element_reading_version": 1,
        "png": png_rel,
        "archetype": archetype,
        "width_class": width_class,
        "pixels": [w_px, h_px],
        "effective_dpi": round(eff_dpi, 1),
        "grey_regions": greys[:5],
        "checks": checks,
        "ok": not blocking,
        "visual_reviewed": False,
    }


def _km_censoring_exception(project, entry, art):
    """Only a source-bound, genuinely uncensored KM population can omit censor ticks.

    This is not a general element waiver and does not certify the estimator or population
    interpretation. Existing result provenance and medical display review remain required.
    """
    ref = entry.get("censoring_not_applicable")
    if ref is None:
        return {}
    if entry.get("archetype") != "km_survival" or not isinstance(ref, dict):
        raise ValueError("Censoring N/A is a KM-only result reference, not a boolean waiver")
    from wfcore.packagefreeze import _safe_path, _sha256
    from wfcore.claims import pointer
    rel, source = _safe_path(project, ref["file"])
    if rel not in entry.get("source_results", []) or art.get("source_hashes", {}).get(rel) != _sha256(source):
        raise ValueError("KM censoring N/A must refer to a current declared, rendered result source")
    counts = pointer(json.loads(source.read_text(encoding="utf-8")), ref["pointer"])
    if not isinstance(counts, dict) or not isinstance(counts.get("counting_unit"), str) or not counts["counting_unit"].strip():
        raise ValueError("KM censoring summary needs its actual counting unit")
    values = [counts.get(k) for k in ("observations", "events", "censored")]
    def count(x):
        return (type(x) is int and x >= 0) or (type(x) is float and x >= 0 and x.is_integer())
    if any(not count(x) for x in values) or values[0] <= 0 or values[1] != values[0] or values[2] != 0:
        raise ValueError("KM censoring N/A requires positive observations, all observed events and exactly zero censored units")
    if art.get("elements", {}).get("censoring_marks", {}).get("found"):
        raise ValueError("Rendered censoring marks contradict the proposed zero-censoring exception")
    return {"censoring_marks": f"N/A: {values[0]} {counts['counting_unit']}, all events and zero censored; current source {rel}{ref['pointer']}"}


def _archetype_checks(archetype: str, found: dict, reg: dict, not_applicable=None, *, entry=None, custom_required=False) -> list[dict]:
    """Mandatory-element checks for the declared chart type."""
    spec = (reg.get("archetype") or {}).get(archetype)
    from wfcore.checks.artifacts import figure_requirements
    try:
        requirements = figure_requirements(entry or {}, custom_required=spec is None or (archetype == "other" and custom_required))
    except (ValueError, TypeError, AttributeError) as exc:
        return [{"name": "project_display_requirements", "ok": False, "severity": "fail", "detail": str(exc)}]
    if spec is None:
        spec = {"label": "Project-defined display", "universal_exempt": (reg.get("meta") or {}).get("universal_requires", [])}
    out = [{"name": "archetype_known", "ok": True, "severity": "fail",
            "detail": f"{archetype}: {spec.get('label', '')}"}]

    universal = (reg.get("meta") or {}).get("universal_requires", [])
    universal=[key for key in universal if key not in spec.get("universal_exempt",[])]
    for key in list(dict.fromkeys(list(universal) + list(spec.get("requires", [])))):
        if key in (not_applicable or {}):
            out.append({"name": f"element:{key}", "ok": True, "severity": "fail",
                        "detail": not_applicable[key], "not_applicable": True})
            continue
        rec = found.get(key)
        if rec is None or rec.get("status") == "not_verifiable" or rec.get("found") is None:
            out.append({"name": f"element:{key}", "ok": False, "severity": "warn",
                        "status": "not_verifiable", "reading_key": key,
                        "detail": f"'{key}' requires source-bound reading of the actual render; " + (rec or {}).get("evidence", "no reliable detector")})
            continue
        out.append({"name": f"element:{key}", "ok": bool(rec.get("found")),
                    "severity": "fail",
                    "detail": (rec.get("evidence", "") if rec.get("found")
                               else f"MISSING for a {archetype} figure. {rec.get('evidence', '')}")})
    for key in spec.get("forbids", []):
        rec = found.get(key)
        if rec is None or rec.get("status") == "not_verifiable" or rec.get("found") is None:
            out.append({"name": f"forbidden:{key}", "ok": False, "severity": "warn",
                        "status": "not_verifiable", "reading_key": "absent_" + key,
                        "detail": f"Inspect the actual render to establish absence of {key}"})
            continue
        out.append({"name": f"forbidden:{key}", "ok": not rec.get("found"),
                    "severity": "fail",
                    "detail": rec.get("evidence", "") or "absent, as required"})
    # Advisory items split by whether a detector exists. Reporting an undetectable item as
    # "missing" would train the reader to ignore the whole line.
    advisory = list(spec.get("advisory", []))
    undetectable = [k for k in advisory if k not in found]
    detected_absent = [k for k in advisory if k in found and not found[k].get("found")]
    if undetectable or detected_absent:
        bits = []
        if undetectable:
            bits.append("no detector, confirm by eye: " + ", ".join(undetectable))
        if detected_absent:
            bits.append("detected as absent: " + ", ".join(detected_absent))
        note = (spec.get("notes") or "").strip().splitlines()
        out.append({"name": "archetype_advisory", "ok": False, "severity": "warn",
                    "detail": f"{archetype} - " + "; ".join(bits)
                              + (f" | {note[0]}" if note else "")})
    for key, description in requirements.items():
        out.append({"name": f"project_requirement:{key}", "ok": False, "severity": "warn",
                    "status": "not_verifiable", "reading_key": key,
                    "detail": "Inspect the benchmarked project requirement: " + description})
    return out


def crop(fid: str, rows: int, cols: int, cell: str) -> int:
    plan = load_plan()
    entry = next((e for e in plan_figures(plan) if str(e.get("id")) == fid), None)
    if entry is None:
        raise SystemExit(f"{fid} is not in the artifact plan")
    png = project_root() / entry["file"]
    rgb = read_png(png)
    h, w = rgb.shape[:2]
    idx = ord(cell.upper()) - ord("A")
    if not 0 <= idx < rows * cols:
        raise SystemExit(f"cell {cell} is outside a {rows}x{cols} grid")
    r, c = divmod(idx, cols)
    y0, y1 = int(h * r / rows), int(h * (r + 1) / rows)
    x0, x1 = int(w * c / cols), int(w * (c + 1) / cols)
    out = project_root() / "05_figures" / "qc" / "crops" / f"{Path(entry['file']).stem}_{cell.upper()}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    mpimg.imsave(str(out), rgb[y0:y1, x0:x1])
    rel = out.relative_to(project_root()).as_posix()
    print(f"cropped {fid} cell {cell.upper()} ({x1 - x0}x{y1 - y0} px) -> project/{rel}")
    print(f"now look at it:  read_file {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="deterministic figure QC")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--figure", help="one figure id, e.g. \"Figure 1\"")
    ap.add_argument("--crop", help="figure id to crop")
    ap.add_argument("--rows", type=int, default=1)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--cell", default="A")
    args = ap.parse_args()

    if args.crop:
        return crop(args.crop, args.rows, args.cols, args.cell)
    if not (args.all or args.figure):
        ap.error("pass --all, --figure ID, or --crop ID")

    plan = load_plan()
    tgt = targets()
    entries = plan_figures(plan)
    if args.figure:
        entries = [e for e in entries if str(e.get("id")) == args.figure]
        if not entries:
            raise SystemExit(f"{args.figure} is not in the artifact plan")

    qc_path = project_root() / "05_figures" / "qc" / "qc_report.json"
    previous = {}
    if qc_path.exists():
        try:
            previous = {f["id"]: f for f in json.loads(qc_path.read_text(encoding="utf-8")).get("figures", [])}
        except json.JSONDecodeError:
            pass

    arch_reg = load_archetypes()
    results = []
    for e in entries:
        res = qc_figure(e, tgt, arch_reg)
        if res.get("pending"):
            print("PENDING: "+res["checks"][0]["detail"])
            print("Previous QC report preserved; no new validation or visual acceptance recorded.")
            return 3
        # a re-render invalidates a previous visual review
        old = previous.get(res["id"])
        same_render = (old and old.get("png_sha256") == res.get("png_sha256")) if res.get("engine") == "R" else (
            old and old.get("png_mtime") == _mtime(e.get("file", "")))
        if same_render:
            res["visual_reviewed"] = old.get("visual_reviewed", False)
            res["review_rounds"] = old.get("review_rounds", 0)
        res["png_mtime"] = _mtime(e.get("file", ""))
        results.append(res)

    if args.figure:
        merged = [previous[k] for k in previous if k != args.figure] + results
    else:
        merged = results

    qc_path.parent.mkdir(parents=True, exist_ok=True)
    qc_path.write_text(json.dumps(
        {"generated_at": _now(), "figures": merged}, indent=2, ensure_ascii=False), encoding="utf-8")

    fails = 0
    for res in results:
        print(f"\n{res['id']}  {res.get('png', '')}")
        for c in res["checks"]:
            tag = "PASS" if c["ok"] else ("FAIL" if c["severity"] == "fail" else "WARN")
            print(f"  [{tag}] {c['name']:<24} {c['detail']}")
        if not res["ok"]:
            fails += 1
    print(f"\n{len(results) - fails}/{len(results)} figure(s) pass deterministic QC")
    print(f"report: project/05_figures/qc/qc_report.json")
    print("\nQC is not verification. Now open each PNG and look at it, then set")
    print('  "visual_reviewed": true  in qc_report.json for the figures you inspected.')
    return 0 if fails == 0 else 2


def _mtime(rel: str) -> float | None:
    if not rel:
        return None
    p = project_root() / rel
    return round(p.stat().st_mtime, 3) if p.exists() else None


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    sys.exit(main())
