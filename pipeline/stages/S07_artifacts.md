# S07 - Artifact inventory and reader-ready display plan

For v1.42 use study_match, display_purpose and question_map in reference/scientific-completeness.md. Lock the selection before production.

Before writing or expensive production, search recent literature (initially the latest 24 months)
and inspect about 5–10 close published full texts, including actual figures, tables and captions.
Record their real dates, display counts/types/purposes and analysis choices in the existing
benchmark. Sparse-field/older-paper exceptions need actual search evidence and scientific
reasons; difficulty obtaining a necessary PDF means exhaust real retrieval then ask the author.
Seal project-specific coverage/display choices with that benchmark. Abstract-only
comparisons and fixed numerical quotas are insufficient. Use the source-scoped clinical
labels and reversible physical presentation profile already in artifact_plan.json.

Choose `closest_citekey` by fit of question, design and analysis. Use
`reference/project-benchmarking.md` for evidence roles, alternative explanations and medical
arguments. Defer numerical comparisons until S17. Do not give writers publication budgets.
Keep a caption-only reading distinct from seeing the actual image. An inaccessible appendix
has unknown content. Record zero only with evidence. Study how a reader obtains the main
contrast, uncertainty and denominator from the best examples before choosing a layout.

For EACH table/figure state its clinical question, population/comparison, measure/unit and
denominator, placement, overlap with other displays and likely reader misunderstanding.
Required scientific reader tasks determine displays. Do not treat "focused", "compact" or
"nonredundant" as grounds to omit an applicable main selection flow or primary-result view.
Map actual comparator figure/table pages to adopted/modified/omitted roles in the existing
benchmark. Prototype with real complete data, without refitting approved results to draw.
Same-template supplementary displays may share one source-bound representative prototype
under efficient-quality.md; final displays are each medically and visually checked.
For each S06 question decide where readers will see magnitude, precision, denominators
and important negative findings. At any figure count, check whether adjacent groups are
directly comparable and whether any missing view could change the interpretation.
New statistical graphics default to managed R; record a real exception for Python.
Choose types, panel structure and implementation from those real reader tasks and comparators.
Built-in recipes are optional starting points, not the permitted scope of medical graphics.
When no registered type fits, describe the actual display and its required scientific elements
in the existing plan; never change data or add analyses to fit an available template.

Write substantive legends/captions that decode the actual display without repeating Results.
No magic word such as "footnote" certifies notes: S10 inspects every real workbook's notes.
Keep crowded abbreviations centralized, with necessary clinical definitions at point of use.
Do not infer units, endpoint components or confidence level from an internal variable name.

For schema, benchmark commands and prototype acceptance, use the full procedure below.

## Full procedure, read once when needed
`reference/stage_details/S07_artifacts.md` (`tools/wf.py card S07_artifacts --details`).
Read once. Resume with `wf handoff` and reuse guidance for scoped changes.

## Outputs
- `01_protocol/artifact_benchmark.md`
- `01_protocol/artifact_plan.json`
- `05_figures/legends.md`
- `04_tables/table_captions.md`
- `01_protocol/display_review.json`
- low-cost previews under `01_protocol/prototypes/`

## Close
Run `tools/wf.py advance --note "<actual work>"` for gates. Diagnose with `wf check`.
Continue until explicit author input is required.
