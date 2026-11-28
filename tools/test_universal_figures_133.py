"""Synthetic clinical displays: optional types, actual unknowns and real review bindings."""
import copy
import json
import os
from pathlib import Path
import shutil
import unittest

import test_r_figures as fixture
from figures.qc import _archetype_checks, load_archetypes, qc_figure
from figures.render_r import render
from figures.r_audit import audit_svg
from wfcore.benchmark import contract_hash
from wfcore.checks.artifacts import artifact_plan_sane, figures_qc_pass, _element_reading_problems, legacy_other_reading
from wfcore.packagefreeze import _sha256


class UniversalFigureTests(unittest.TestCase):
    def setUp(self):
        self.base = fixture.RFigureTests(); self.base.setUp(); self.addCleanup(self.base.doCleanups)
        self.project = self.base.project
        self.registry = load_archetypes()

    def checks(self, kind, **values):
        found = {key: {"found": value, "evidence": "Synthetic actual element"} for key, value in values.items()}
        return _archetype_checks(kind, found, self.registry)

    @staticmethod
    def blocking(checks):
        return [row["name"] for row in checks if row["severity"] == "fail" and not row["ok"]]

    def test_pr_has_its_own_scientific_requirements_not_a_roc_diagonal(self):
        checks = self.checks("precision_recall", axis_labels=True, curve_line=True, reference_diagonal=False)
        self.assertEqual(self.blocking(checks), [])
        self.assertNotIn("element:reference_diagonal", [row["name"] for row in checks])
        self.assertIn("element:reference_diagonal", self.blocking(self.checks("roc_curve", axis_labels=True,
                      reference_diagonal=False, legend_present=True, figure_statistics=True, equal_axes_limits=True)))

    def test_nomogram_is_not_calibration_and_legacy_calibration_stays_checked(self):
        checks = self.checks("nomogram", axis_labels=False, reference_diagonal=False)
        self.assertEqual(self.blocking(checks), [])
        self.assertTrue(any(row.get("reading_key") == "nomogram_scales" for row in checks))
        for kind in ("calibration_curve", "nomogram_calibration"):
            self.assertIn("element:reference_diagonal", self.blocking(self.checks(kind, axis_labels=True, reference_diagonal=False)))

    def test_noncoordinate_display_and_biomedical_images_have_no_forced_axes(self):
        for kind in ("other", "histopathology", "western_blot"):
            checks = self.checks(kind, axis_labels=False, bitmap_panel=True, scale_bar=True)
            self.assertNotIn("element:axis_labels", [row["name"] for row in checks])

    def custom(self):
        entry = self.base.entry
        entry.update(archetype="clinical_network", archetype_rationale="A network in the compared medical articles shows relationships that a coordinate plot cannot describe.",
                     reader_contract={"question": "How do the observed clinical events relate?", "display_requirements": {
                         "edge_meaning": "Edges encode the existing event relationship and not a causal direction.",
                         "node_identity": "Nodes identify the clinical events with readable medical names."}})
        self.base.data("01_protocol/artifact_plan.json", {"main_figures": [entry]})
        return entry

    def test_new_project_type_uses_local_benchmarked_contract_not_registry_patch(self):
        entry = self.custom()
        self.assertTrue(artifact_plan_sane(self.base.context("artifact_plan_sane")).ok)
        checks = _archetype_checks(entry["archetype"], {"axis_labels": {"found": False}}, self.registry, entry=entry)
        self.assertEqual(self.blocking(checks), [])
        self.assertEqual({row["reading_key"] for row in checks if row.get("reading_key")}, {"edge_meaning", "node_identity"})
        del entry["reader_contract"]["display_requirements"]
        self.base.data("01_protocol/artifact_plan.json", {"main_figures": [entry]})
        self.assertFalse(artifact_plan_sane(self.base.context("artifact_plan_sane")).ok)

    def test_unknown_structure_is_not_a_false_missing_element(self):
        svg = self.base.text("temp/grid.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><text x="10" y="20" textLength="45" style="font-size:8px">Clinical event</text><path d="M10 35 L80 35" style="stroke:#000;stroke-width:1"/></svg>')
        art = audit_svg(svg, {"panels": [], "structure_coverage": {"complete": False}})
        self.assertEqual(art["min_font_pt"], 8)
        self.assertIn("Clinical event", art["figure_text"])
        self.assertEqual(art["elements"]["error_bars"]["status"], "not_verifiable")
        checks = _archetype_checks("forest_plot", art["elements"], self.registry)
        self.assertEqual(self.blocking(checks), [])
        self.assertTrue(any(row.get("reading_key") == "error_bars" for row in checks))
        # A recognized ordinary ggplot lacking an interval is a real negative detection.
        known = audit_svg(svg, {"panels": [{"layers": [], "x_label": "Effect", "y_label": "Population"}]})
        self.assertIn("element:error_bars", self.blocking(_archetype_checks("forest_plot", known["elements"], self.registry)))
        custom = audit_svg(svg, {"panels": [{"layers": [{"geom": "GeomSegment", "rows": 3}], "x_label": "Effect", "y_label": "Population"}]})
        self.assertEqual(custom["elements"]["error_bars"]["status"], "not_verifiable")

    def test_other_plan_requirement_is_shared_by_independent_qc(self):
        self.assertIn("project_display_requirements", self.blocking(
            _archetype_checks("other", {}, self.registry, entry={"archetype": "other"}, custom_required=True)))
        self.assertEqual(self.blocking(_archetype_checks("other", {}, self.registry, entry={"archetype": "other"}, custom_required=False)), [])

    def test_other_without_run_state_has_no_historical_exemption(self):
        self.base.state.file.unlink()
        self.assertFalse(legacy_other_reading(self.project, {"archetype": "other"}))

    def test_old_project_only_preserves_actual_unchanged_old_other_reading(self):
        entry = self.base.entry
        entry.update(archetype="other", archetype_rationale="Existing medically reviewed composite with genuinely different measures.")
        self.base.data("01_protocol/artifact_plan.json", {"main_figures": [entry]})
        self.base.state.data["engine_pin"] = "1.32.0"
        self.base.state.data["stages"]["S11_figures"]["status"] = "done"; self.base.state.save()
        self.assertFalse(artifact_plan_sane(self.base.context("artifact_plan_sane")).ok)
        self.reading(entry, set())
        self.base.data("05_figures/qc/qc_report.json", {"figures": [{"id": entry["id"], "archetype": "other", "visual_reviewed": True, "checks": []}]})
        self.assertTrue(legacy_other_reading(self.project, entry))
        self.assertTrue(artifact_plan_sane(self.base.context("artifact_plan_sane")).ok)
        new = {**entry, "id": "Figure 2", "file": "05_figures/out/Figure2.png"}
        self.base.data("01_protocol/artifact_plan.json", {"main_figures": [entry, new]})
        self.assertFalse(legacy_other_reading(self.project, new))
        self.assertFalse(artifact_plan_sane(self.base.context("artifact_plan_sane")).ok)
        self.base.text(entry["file"], "Newly drawn figure, not the historically accepted version")
        self.assertFalse(legacy_other_reading(self.project, entry))

    def test_real_wrapped_grid_and_mixed_patchwork_have_incomplete_structure(self):
        self.base.require_r()
        implicit_output = fixture.ROOT / "Rplots.pdf"
        before = implicit_output.read_bytes() if implicit_output.exists() else None
        original = self.base.script.read_text(encoding="utf-8")
        save = 'medpaper_save(p, "05_figures/out/Figure1", width="double", height_mm=75)'
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                composition = 'patchwork::wrap_plots(p,w,ncol=2)' if mixed else 'w'
                panels = 'list(p,w)' if mixed else 'list(w)'
                self.base.script.write_text(original.replace(save, f'''
p <- p + ggplot2::theme(text=ggplot2::element_text(family="sans"))
w <- patchwork::wrap_elements(full=ggplot2::ggplotGrob(p))
stopifnot(inherits(w,"ggplot"), !medpaper_structure_known(w))
combined <- {composition}
medpaper_save(combined,"05_figures/out/Figure1",width="double",height_mm=75,panels={panels})
'''), encoding="utf-8")
                render(self.project, "Figure 1")
                self.assertEqual(implicit_output.read_bytes() if implicit_output.exists() else None, before)
                art = json.loads((self.project / "05_figures/qc/Figure1.artist.json").read_text())
                self.assertFalse(art["runtime"]["structure_coverage"]["complete"])
                self.assertIsNone(art["elements"]["axis_labels"]["found"])
                checks = _archetype_checks("forest_plot", art["elements"], self.registry)
                self.assertNotIn("element:axis_labels", self.blocking(checks))
                self.assertTrue(any(row.get("reading_key") == "axis_labels" for row in checks))

    def reading(self, entry, pending):
        self.base.text(entry["file"], "Synthetic render identity")
        preview = self.base.text("05_figures/qc/preview.svg", '<svg><text>Actual clinical interpretation</text></svg>')
        row = {"reviewed_file": entry["file"], "sha256": _sha256(self.project / entry["file"]),
               "rendered_preview": "05_figures/qc/preview.svg", "rendered_sha256": _sha256(preview),
               "contract_hash": contract_hash(entry), "source_hashes": {rel: _sha256(self.project / rel) for rel in entry["source_results"]},
               "verdict": "PASS", "element_reading": {name: {"locator": "At the clinical event row", "observation": "The clinical event names and relationships can be decoded from the rendered labels."} for name in pending}}
        self.base.data("01_protocol/display_review.json", {"final_reviews": {entry["id"]: row}})
        return row

    def test_unmeasured_content_needs_real_current_reading_not_boolean(self):
        entry = self.custom(); pending = {"edge_meaning", "node_identity"}
        self.assertTrue(_element_reading_problems(self.project, entry, pending))
        row = self.reading(entry, pending)
        self.assertEqual(_element_reading_problems(self.project, entry, pending), [])
        row["element_reading"]["edge_meaning"] = True
        self.base.data("01_protocol/display_review.json", {"final_reviews": {entry["id"]: row}})
        self.assertTrue(_element_reading_problems(self.project, entry, pending))

    def test_reading_binds_render_sources_and_project_requirements(self):
        entry = self.custom(); pending = {"edge_meaning", "node_identity"}
        for target in ("figure", "preview", "sources", "requirements"):
            with self.subTest(target=target):
                self.reading(entry, pending)
                if target == "figure": self.base.text(entry["file"], "Changed actual figure")
                if target == "preview": self.base.text("05_figures/qc/preview.svg", "Changed inspected preview")
                if target == "sources": self.base.data(entry["source_results"][0], {"estimate": 999})
                if target == "requirements": entry["reader_contract"]["display_requirements"]["edge_meaning"] += " Changed interpretation."
                self.assertTrue(_element_reading_problems(self.project, entry, pending))

    def test_actual_grid_output_is_measured_but_not_auto_certified(self):
        self.base.require_r()
        self.base.script.write_text('''
source(file.path(Sys.getenv("MEDPAPER_ROOT"), "tools/figures/r_style.R"))
r <- medpaper_result("03_analysis/results/primary.json")
pos <- c(.8,.5,.2)
scale <- function(x) .3+(x-.5)/1.5*.4
txt <- function(value,x,y,just="centre") grid::textGrob(value,x=x,y=y,just=just,gp=grid::gpar(fontsize=10,fontfamily="sans"))
g <- grid::grobTree(
 grid::segmentsGrob(x0=scale(unlist(r$lower)),x1=scale(unlist(r$upper)),y0=pos,y1=pos,gp=grid::gpar(lwd=1)),
 grid::segmentsGrob(x0=scale(1),x1=scale(1),y0=.12,y1=.88,gp=grid::gpar(lwd=1,lty=2)),
 grid::pointsGrob(x=grid::unit(scale(unlist(r$estimate)),"npc"),y=grid::unit(pos,"npc"),pch=16,size=grid::unit(2,"mm")),
 txt(unlist(r$groups),.05,pos,"left"),
 txt(sprintf("OR %.2f (%.2f to %.2f)",unlist(r$estimate),unlist(r$lower),unlist(r$upper)),.95,pos,"right"),
 txt("Patient group",.05,.96,"left"),txt("Odds ratio (95% CI)",.95,.96,"right"),
 txt(c("0.5","1","2"),scale(c(.5,1,2)),.05))
medpaper_save(g,"05_figures/out/Figure1",width="double",height_mm=75)
''', encoding="utf-8")
        render(self.project, "Figure 1")
        art = json.loads((self.project / "05_figures/qc/Figure1.artist.json").read_text())
        self.assertFalse(art["runtime"]["structure_coverage"]["complete"])
        self.assertGreater(art["min_font_pt"], 6)
        self.assertEqual(art["elements"]["error_bars"]["status"], "not_verifiable")
        qc = qc_figure(self.base.entry, self.base.pipe.targets, self.registry, self.project)
        self.assertTrue(qc["ok"], str(qc["checks"]))
        qc["visual_reviewed"] = True
        self.base.data("05_figures/qc/qc_report.json", {"figures": [qc]})
        gate = figures_qc_pass(self.base.context("figures_qc_pass"))
        self.assertFalse(gate.ok)
        self.assertIn("non-mechanical", gate.detail)
        pending = {row["reading_key"] for row in qc["checks"] if row.get("status") == "not_verifiable"}
        entry = self.base.entry; png = self.project / entry["file"]
        observations = {
            "axis_labels": {"locator": "Group rows and lower effect scale", "observation": "Group A, B and C identify the populations; the lower 0.5, 1 and 2 scale identifies the odds-ratio positions."},
            "null_line": {"locator": "Vertical dashed line at odds ratio 1", "observation": "The dashed reference runs across all three rows at the labeled null odds ratio of one."},
            "error_bars": {"locator": "Horizontal intervals in each group row", "observation": "Three intervals match the approved lower and upper limits printed beside the plotted point estimates."},
        }
        self.assertEqual(pending, set(observations))
        self.base.data("01_protocol/display_review.json", {"final_reviews": {entry["id"]: {
            "reviewed_file": entry["file"], "sha256": _sha256(png), "rendered_preview": entry["file"],
            "rendered_sha256": _sha256(png), "contract_hash": contract_hash(entry),
            "source_hashes": {rel: _sha256(self.project / rel) for rel in entry["source_results"]},
            "verdict": "PASS", "element_reading": observations}}})
        self.assertTrue(figures_qc_pass(self.base.context("figures_qc_pass")).ok)
        # New receipts in an old study still need their explicit unknown-element reading.
        self.base.state.data["engine_pin"] = "1.32.0"
        self.base.state.data["stages"]["S11_figures"]["status"] = "done"; self.base.state.save()
        (self.project / "01_protocol/display_review.json").unlink()
        self.assertFalse(figures_qc_pass(self.base.context("figures_qc_pass")).ok)
        # An unchanged historic receipt had no three-state schema and no new reading.
        historic = copy.deepcopy(qc); historic.pop("element_reading_version")
        for row in historic["checks"]:
            row.pop("status", None); row.pop("reading_key", None)
        self.base.data("05_figures/qc/qc_report.json", {"figures": [historic]})
        self.assertTrue(figures_qc_pass(self.base.context("figures_qc_pass")).ok)
        # Returning to a newly generated receipt is a real new reading obligation.
        self.base.data("05_figures/qc/qc_report.json", {"figures": [qc]})
        self.assertFalse(figures_qc_pass(self.base.context("figures_qc_pass")).ok)
        target = os.environ.get("MEDPAPER_TEST_PREVIEW_DIR")
        if target:
            destination = Path(target); destination.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(png, destination / "grid-133-preview.png")


if __name__ == "__main__": unittest.main(verbosity=2)
