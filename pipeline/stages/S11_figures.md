# S11 - Render figures, then actually look at them

## Production boundary
Read `reference/r-first.md`, `reference/efficient-quality.md` and `reference/figure-standards.md`.
New medical statistical figures default to R. Reuse the approved S07 data, semantics and
prototype expression. Keep a literal .R script beside vector PDF/PNG in 05_figures/out.
Use mature clinical R packages and ggplot/grid/patchwork outputs as appropriate, with one
statistical source per result. Do not refit or rerun imputation to adjust a graph.
Retain an approved legacy Python graph or a concrete documented Python exception.
Missing R packages require repair, not an unannounced Python fallback.

Read every word inside the actual main/supplement image, not only the legend: group keys,
axes, panel titles, annotations, statistics-column headers and flow boxes must decode the
medical finding without code or analysis notes. Apply the existing clinical display
dictionary to genuine internal codes, preserve necessary method names and state distinctions,
and read the legend with the actual image to check population, comparison and outcome.
At first production reading record `visible_wording` in the existing
`display_review.json.final_reviews[ID]`. Include `quote`, exact `locator` from the bound text
layer, readable `reader_location` and `clinical_reading`. If there is no text layer, describe
the actual visual location in `locator`. See `reference/medical-reader-presentation.md`.
No figure, composite or panel subtitles. Before the first render, edit the actual label
sources into concise medical wording; keep explanatory paragraphs and interpretation out
of the image. Use `figure-standards.md`'s text policy, including the necessary-label exceptions.

At print width read each main image with only its legend. Record what can actually
be concluded in its own `reader_explanation`. Check each filter label against the executed
condition, including which subgroup changes. When the main message is a contrast, readers
should not have to subtract bars or retrieve a second denominator elsewhere to find it.
Distinguish primary and supporting analyses by emphasis. If essential estimates and intervals
would crowd a panel, simplify its task or move supporting details to a table or supplement.

## Procedure
Follow the project-specific S07 display plan based on actual recent comparable papers.
The clinical question, endpoint, measure and uncertainty determine the graph and layout;
select the appropriate R package or script afterward. `reference/r-first.md`'s recipes are
optional examples, not a closed set of allowed figures. A theme cannot supply missing
clinical content, and an available helper is not a reason to add an analysis or change a plot.

1. Confirm Rscript and the actual required packages/environment. Put renderer="R" in each
   new figure entry, plus its .R script, PNG/PDF paths, width, source_results and archetype.
   A Python exception declares renderer="Python" and a substantive renderer_reason.
   No additional routine user approval stop is introduced.
2. Write one source per figure. Source tools/figures/r_style.R and read declared executed
   results with medpaper_result(). Centralize theme, font, physical size, palette and panel
   layout. Use medpaper_theme() and medpaper_save(); native patchwork components are collected
   automatically. Custom/grid compositions may supply their actual components through
   panels=list(p1,p2,...). Use patchwork/grid instead of repeated pixel nudges.
   The plot expression is the source of truth; labels and uncertainty come from real results.
3. Run only the requested figure:
```powershell
.\.venv\Scripts\python.exe tools/figures/render_r.py --figure "Figure 1"
.\.venv\Scripts\python.exe tools/figures/qc.py --figure "Figure 1"
```
   Python in the runner does not draw the plot. R uses explicit objects/physical sizes and
   generates PNG+vector PDF; TIFF is opt-in. Render warnings fail instead of silently
   dropping observations. Staging preserves existing outputs on failed R builds.
4. Read actual QC findings. R QC inspects SVG font/stroke/text positions and built ggplot
   layers, PNG resolution/content and bound script/results/render identities.
   Text-height/collision estimates are conservative; glyph coverage, PDF font fallback,
   clipping paths and complex layouts remain visual-review items, not fabricated PASS.
   Distinguish confirmed missing elements from elements the detector cannot assess in a
   specialized base/grid output. Keep the scientifically appropriate R tool and record actual
   rendered-element reading in the existing display review for unmeasurable structure;
   do not relabel a chart or fabricate elements to evade checks.
5. Open the actual rendered PNG and inspect font/glyphs, overlap/clipping, clinical labels,
   reference groups, units, denominator/time window, uncertainty, axes, risk tables,
   panel alignment, colour/greyscale readability, margins and resolution. For complex
   layouts also open the vector PDF. Use one <=1280px, <=500KB preview per tool round.
   Warnings must be resolved or substantively addressed in the existing review.
   In the existing `title_and_labels` observation, cover absence of subtitles and unnecessary
   explanation, plus medical readability of all visible wording. A single quoted label
   does not certify the remaining text. A detected subtitle must be fixed, not retained
   with a style justification; untagged hand-drawn subtitles still need visual detection.
6. Correct only the affected producing script/config, rerender that figure and rerun its
   QC. Do not redo cleaning/models or unchanged figures for a visual-only correction.
   A substantive statistical correction follows the existing scientific revision route.
7. Keep explanatory prose backstage or in its proper Methods destination. Figure legends
   only decode the display, panels, symbols and necessary test/error-bar definitions.
   They do not repeat Results directions/effect estimates. Preserve journal-mandated risk
   tables, flow counts, units and essential source-bound statistics. Use the existing
   legend length as advisory unless the journal explicitly limits it; record actual moved
   material in the existing figure review or active revision item, only when text actually moves.
   No separate moved_to_legend.md is required.
8. Write 05_figures/manifest.json with actual renderer, script, source_results, png/pdf,
   width/size_mm/dpi, R/package versions or the Python exception, and review_rounds.
   SVG/rmeta/artist sidecars are backstage QC, not submission uploads.
9. Mark visual_reviewed in qc_report.json and record the figures_visually_confirmed decision
   only after genuine image inspection. Automated QC never supplies this approval.
10. Clear task scratch. Journal-specific adaptations after S19 use integration copies and
    preserve the accepted scientific script/output.

## Python exceptions
For an existing approved Matplotlib figure or concrete exception, retain its source and
applicable `tools/figures/style.py` export/QC path. Optional recipes may be used only when
they preserve the already-approved analysis; do not use a helper that refits or calculates
new tests. Edit the actual source, render the affected image and inspect the result. No
external editor, application launch or second override chain is part of this workflow.
ImageGen may critique readability but never redraw or edit statistical content; fix source
code and inspect the deterministic new render.

## Outputs
- 05_figures/manifest.json
- 05_figures/qc/qc_report.json
- Co-located producing scripts and PDF/PNG; legacy separated scripts remain supported.

## Hard rules
No invented results, fabricated inspection or skipped source checks. Keep all data.
Do not fix a layout defect by shrinking below the font floor. Correct the layout structure.
No gratuitous 3-D/gridlines or unplanned figures. Missing inspection is pending, not PASS.

## Close
```powershell
.\.venv\Scripts\python.exe tools/wf.py advance --note "Declared R/Python outputs rendered; measured QC and actual visual review completed; unresolved items stated."
```


## Medical-reader presentation

Read `reference/medical-reader-presentation.md`: check actual clinical labels, counting units,
denominators, statistical marks and state distinctions, table footnotes and figure decoding.
Retain necessary methods; do not imply prespecification or change counts by renaming units.
Use the existing acceptance/review, not an additional audit. At S23 verify actual rendered
Word pages and journal-directed legend/figure placement; don't reintroduce forbidden controls.

## Structural quality and bounded rework

Read `reference/structural-quality.md`. Use clinical display names and physical-size assumptions
before production. Percentage claims bind numerator, denominator and source percentage basis.
Every actionable point in every review section needs a stable ID and disposition, not only
the must-fix subset. Review neutral actual artifacts; don't prime with the writer's conclusion.
Use read-only rework preview and actual scoped checks; never infer scientific change from a
publication label number or silently invalidate author approval. Existing privacy, freezes,
centralized abbreviations, Word cleanup and final actual-page inspection remain in force.



# v1.22 independent panel tags and production reading

R rendering is mandatory for new statistical figures unless an actual approved exception
applies; R alone does not certify medical layout. Multi-panel letters are independent A/B/C
at each component's outer upper-left corner, separate from clinical titles/facet strips.
For ggplot components, `medpaper_compose(panels,ncol=N)` with the actual `panels` list is
an optional route. Specialized grid/grob compositions can keep their suitable implementation;
inspect independent tag placement in the actual render without rebuilding every panel as ggplot.
Declare `panel_layout.columns`. Use measured rendering bounds when available. When layout
cannot be measured, record the visual tag check in `layout_and_style`. Never estimate equal
panel heights or widths from the column count. Inspect
the actual PNG/PDF at planned physical size: unit, denominator, interval/statistical columns,
clinical group labels and whitespace together. Use existing `display_review.json.final_reviews`
to bind the actual production render, following `reference/project-benchmarking.md`.
The SVG tag gate and typography checks support, and do not replace, this medical reading.

