# S07 - Artifact inventory (benchmarked) + legends written first

Read `reference/project-benchmarking.md` completely. Complete the genuine full-text benchmark
and seal its project adaptation before Methods or expensive production. Seed the same formal
PubMed library using selected comparator/method PMIDs and verify it; S13 later completes it.
Record comparison evidence and project citation-role/range choices in the existing benchmark
Markdown's `benchmark_version: 1` block. Counts are reference points, not fixed minima/caps.
Abstracts and a bare "benchmarked" flag do not satisfy this gate.

Read `reference/r-first.md`. Plan new figures with renderer="R" and co-located .R/PNG/PDF.
Prototype in R with full data and the same semantic layout; retain approved legacy Python
figures or record a concrete Python exception instead of silently defaulting to it.

## Purpose
Decide exactly what the paper displays, benchmarked against what comparable papers
actually display, and write every legend before anything is drawn. Legends written
first keep panels from filling up with explanatory text later.

## Procedure
1. **Benchmark.** Search newest-first within the latest24 months and read about5–10 close
   papers with actual figure/table inventories. Sparse-field older/count exceptions need real
   search evidence and a scientific reason. Use the same design, clinical question and kind of
   journal you are targeting; inspect what they analyse and display. A scholarly search helper may
   find candidates, but every comparator used in the benchmark must be retrieved through
   the bundled client:
```
.\.venv\Scripts\python.exe tools/pubmed/client.py search --query "<design> <topic>" --retmax 100
.\.venv\Scripts\python.exe tools/pubmed/client.py fetch --ids <...> --with-abstract
```
   Write `project/01_protocol/artifact_benchmark.md` with headings
   `Comparable papers surveyed`, `Figure/table counts observed`, `Chosen inventory and why`.
   Record the observed range (e.g. "4-6 main figures, 2-3 main tables, n=8 papers"), and
   justify your inventory against it. Optimize complete medical communication; fewer items
   are not inherently better and extra items must not be added merely to imitate counts.
   Counts alone are insufficient. Read the actual Methods/Results and at least one table
   and figure from actual identity-verified registered medical full texts. In the same benchmark
   note record their clinical ordering, labels, denominators, uncertainty and footnote/legend
   conventions, and explain what is suitable for this study. Do not imitate visual decoration
   or assume an abstract proves the full paper's display style. Record unavailable full text.
2. **Plan.** Write `project/01_protocol/artifact_plan.json`. Every entry needs a
   `source_results` list pointing at the result JSONs it is built from - an artifact with
   no numeric source cannot be built:
```json
{
  "main_figures": [
    {"id": "Figure 1", "slug": "flow", "title": "",
     "content": "what the reader learns from it, in one sentence",
     "archetype": "flow_diagram",
     "panels": ["A", "B"], "width": "single|1.5|double",
     "renderer": "R", "script": "05_figures/out/Figure1.R",
     "file": "05_figures/out/Figure1.png",
     "pdf": "05_figures/out/Figure1.pdf",
     "source_results": ["03_analysis/results/dataset_summary.json"]}
  ],
  "main_tables": [
    {"id": "Table 1", "slug": "baseline", "title": "",
     "content": "", "file": "04_tables/main/Table1.xlsx", "sheet": "Table 1",
     "source_results": ["03_analysis/results/baseline.json"]}
  ],
  "supp_figures": [],
  "supp_tables": [
    {"id": "Table S1", "slug": "", "title": "", "content": "",
     "file": "04_tables/supplementary/supplementary_tables.xlsx", "sheet": "Table S1",
     "source_results": []}
  ],
  "supp_files": [{"id": "Supplementary File 1", "file": "", "what": ""}]
}
```
   Structural requirements the gate enforces: sequential numbering with no gaps; each
   main table in its own xlsx; **all supplementary tables in a single xlsx, one sheet
   each**; every figure has a `width`, a `script` and an `archetype`.
   Map the four reader tasks using `adaptation.displays.role_mapping` in the existing benchmark
   (schema in `reference/project-benchmarking.md`). A real participant/report/study selection
   process belongs in a main Figure 1 flow diagram, especially when versions, exclusions,
   suspect roles or nested subsets affect denominators. A supplementary counting table does
   not replace it. A genuinely absent selection process may be marked inapplicable with its
   scientific basis. Do not impose a fixed total figure count or an early reporting checklist.
   Specific journal reporting/display requirements are handled later in the integration copy.
   Add `reader_contract` to every display: `population`, `comparison`, `measure`,
   `denominator_and_units`, `interpretation_limit`, plus distinct `question`,
   `placement_reason`, `nonredundancy`, `misinterpretation_risk`. Use short factual sentences; explain
   inapplicability rather than inserting a fictional comparison. This internal contract
   guides captions and labels; never print JSON keys or workflow terminology in the figure.
   Declare table `script` paths too, and additional project-specific file consumers in
   top-level `dependencies: [{"file": "...", "source_files": ["..."]}]` when needed.

3. **Describe the figure the study actually needs.** Decide its clinical role and layout
   from the benchmark before selecting an implementation. Use a fitting type from
   `reference/archetypes.toml` where available; this registry is not a closed plotting menu.
   Keep necessary scientific elements: actual censoring/risk information for survival plots,
   a physical scale for microscopy, and meaningful uncertainty and units where applicable.
   For a project-specific type or `other`, supply `archetype_rationale` and specific
   `reader_contract.display_requirements` in the same plan. Do not invent axes for a
   coordinate-free diagram or add a statistical test to satisfy a recipe. Type names or
   automated element detections never replace reading the actual plot; S11 binds explicit
   observations for elements that its detector cannot verify.
4. **Legends.** Write `project/05_figures/legends.md`, one compact block per figure, each
   headed `Figure N.` / `Figure S1.` Use medical-journal form: a brief descriptive title;
   one clause or sentence per panel; only essential visual encodings; sample size/error-bar
   definition/statistical test only when the figure cannot be interpreted without it; then
   a short abbreviations clause when needed. Keep legends concise; configured word budgets
   are advisory unless the current journal explicitly sets a limit. Preserve information
   necessary to decode the figure. Describe what is drawn and how to decode it; do not state
   which group was higher or lower, repeat effect estimates, or retell the Results.
   Do not repeat cohort acquisition, complete model specification, software versions,
   interpretation, numerical Results or generic caveats already stated elsewhere. The file
   contains exactly one `# Figure legends` section heading and exactly one heading for each
   planned figure. After a `Figure N.` heading, do not begin the body with `Figure N.` again.
5. **Table captions.** Write `project/04_tables/table_captions.md`, one block per table,
   headed `Table N.` Each needs a title line plus the footnote content: abbreviation
   expansions, units, the test used, what a dagger/asterisk marks. Short abbreviation lists
   may remain local. Decide the shared glossary here, before production, using
   `artifact_plan.json` field `abbreviation_policy` (placement and definitions). If more than
   eight different terms accumulate across displays, or one local list exceeds 50 words,
   plan a central Declarations and Statements glossary. Preserve local units/symbol meanings
   needed to read each display. S17 assembles and verifies the choice, not a planned table rebuild.

6. Read `reference/efficient-quality.md` and create cheap semantic prototypes for every
   planned display under `01_protocol/prototypes/`. Open them and conduct the one-minute
   reader-comprehension screen. Record exact preview/source hashes, denominator/encoding
   explanations, layout and reviewer identity in `01_protocol/display_review.json`; do not
   claim a human reviewed an agent simulation. Run `tools/manuscript/readiness.py displays`.

## Outputs
- `01_protocol/artifact_benchmark.md`
- `01_protocol/artifact_plan.json`
- `05_figures/legends.md`
- `04_tables/table_captions.md`
- `01_protocol/display_review.json`
- low-cost previews under `01_protocol/prototypes/`

## Hard rules
- Only low-cost prototypes are allowed here. No formatted XLSX, Word or journal-specific TIFF.
- Do not plan a display item you have no result JSON for.
- Detailed methods, cohort provenance and general caveats belong in Methods or
  supplementary Methods, not in panels and not automatically in every legend.
- Do not use the literal down-arrow character. Express direction in words outside legends;
  legends themselves describe the display without claiming the direction of a result.
- Do not duplicate the Figure legends section title, a figure identifier, or the descriptive
  legend title between the heading and the first body sentence.

## Close
Run `tools/manuscript/benchmark.py seal` before closing. Do not reduce its protected ranges
or required argument roles after drafting to get a green check; use a justified scoped replan.

```
.\.venv\Scripts\python.exe tools/wf.py advance --note "inventory: <F main / T main / F supp / T supp> vs benchmark <range>; legends written"
```

## v1.14 execution update

Read `reference/quality-before-writing.md` at this checkpoint. Its sequencing, source-based
declarations, no free numeric whitelist, soft size budgets and exact current-version confirmation
supersede older conflicting instructions. Do not create external-review materials by default.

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



