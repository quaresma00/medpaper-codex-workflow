# Quality-preserving execution

Read only the part needed now. Use `wf timings --limit 10` for measured slow operations;
process durations are not total wall-clock time and unavailable token usage stays unknown.
`wf advance` runs gates; use `wf check` for diagnosis, not a mandatory duplicate. Failures
leave dependants pending. Continue unblocked work through stage boundaries.

| Operation | Authoritative detail |
|---|---|
| S06 scientific convergence and S07 prototype schema | Sections below |
| Actual medical text/table/figure acceptance | medical-reader-presentation.md and project-benchmarking.md |
| R production or a justified Matplotlib/Tavotto exception | r-first.md |
| Feedback batch, affected owners and closure | rework-routing.md |
| Approved content or author-edited Word | content-aware-amendments.md |
| Real build sources, migration and incremental checks | source-aligned-validation.md |
| Selected journal and actual upload files | journal-adaptation.md |
| Independent reviews and exact author confirmation | review-rounds-and-word-tables.md |
| Authentic literature and external capabilities | codex-integration.md |

Reuse source-bound findings rather than rewrite proof of unchanged work. Pure checks may
reuse exact content/rule/configuration/decision identities for 24 hours; hits never extend
freshness. Live-source, approval and freeze checks remain separate. Acquisition still hashes
the complete accessible raw universe and recounts actual rows/joins on every invocation.
Only within that invocation are duplicate observations reused; editable disk count caches
are never evidence. Analysis verification hashes shared producer inputs once per invocation.
Never substitute timestamps alone for content identity or skip needed scientific checks.

Freeze content before expensive output. After two full builds identify cascading changes and
switch to affected-source corrections. Use one complete rendered overview plus detailed
inspection of first/last, changed and structurally critical pages. Read every final display;
do not repeatedly render unchanged pages or produce extra acceptance dossiers.

## Before writing: S06

At S05, transient diagnostic plots may be used to evaluate fit, bias or data quality via
`temp/diagnostics/`; keep durable numerical diagnostics in result JSONs and conclusions in
the analysis log. This does not authorize manuscript/production graphics before GO.

`01_protocol/analysis_contract.json` holds the final scientific rules in nine fields:
`population_and_period`, `eligibility`, `unit_and_denominators`, `outcomes`,
`missing_duplicates_outliers`, `validation_and_adjudication`, `models_and_sensitivity`,
`exploratory_vs_confirmatory`, `evidence_boundaries`. Use substantive text or structured values;
for inapplicable items give a reason. Do not invent a validation exercise or label post-hoc
choices as prespecified. Protocol v1 and its deviations remain the historical record.

For new/explicitly migrated 1.26 contracts, make the following existing fields concrete at
S03 and reconcile them at S06 (other existing fields remain in the same file):

- `population_and_period`: `design`, `population`, `period`, `time_origin`, `follow_up`.
- `unit_and_denominators`: `analysis_unit`, actual `key_fields` (including composite keys),
  and `denominator_basis`. Distinguish rows, people, events, reports, specimens or studies.
- `models_and_sensitivity`: `primary_analysis`, `target_question_or_quantity`, `confounding`,
  `sensitivity`. A descriptive/qualitative synthesis is an analysis, not a reason to invent a model.
- `missing_duplicates_outliers`: `missing_data`, `duplicates`, `outliers`.

The first three ordinary descriptions in population, unit/denominator descriptions and the
primary analysis/target are specific text. Time origin, follow-up, confounding, sensitivity
and missing/duplicate/outlier choices use `{"applicable":true,"definition":"actual rule"}`
or `{"applicable":false,"reason":"actual design-based reason"}`. Bare `N/A` is not an
explanation. This checks specificity, not design or model correctness; existing scientific
judgment/review remains. No universal causal estimand, survival clock, confounder model or
new sensitivity analysis is prescribed. The old nine-field text form remains historical
for an older engine pin; `contract_detail_version: 2` explicitly opts into this shape.
Ordinary engine refresh does not rewrite/refreeze approved science. Reassess changed choices
at their real owner and preserve unrelated work.

`01_protocol/study_facts.json` holds four short statements: `clinical_question`, `main_finding`,
`clinical_relevance`, `cannot_claim`, plus `result_sources` pointing to executed result JSONs.
These are concise internal facts, not a prematurely drafted abstract. The clinical story must
be intelligible in three or four sentences. A passive report count is not an incidence rate;
an association is not a causal effect. Missing clinical adjudication cannot be supplied by AI.

For quantitative findings, also read `numeric-claims.md`: the same facts file holds precise
source pointers and contexts before freeze. S09/S10/S17 bind reported prose/cells to those
facts. `readiness.py facts` prints the resolved small catalog; do not reload entire result
libraries for every wording edit. Numeric matching is not proof of clinical interpretation.

Prepare these scientific sources before recording convergence/GO. In v1.20 the two decisions
bind the actual source hashes at the time they are made. A later change to the results,
protocol, model code or clinical interpretation requires reassessing those decisions on the
new evidence; merely running `freeze` again cannot transfer an old GO to new science. This
reassessment is not an instruction to refit unchanged models or ask for a new user approval.
Existing schema-1 freezes remain historical; a new freeze uses the current decision contract.

After the existing convergence and GO decisions, run `tools/manuscript/readiness.py freeze`.
Its hashes bind the contract, story, protocol, acquisition manifest, analysis code and results.
`writing_ready` fails on later drift. Return to the scientific owner and refreeze after a real
change. An existing project's new fields must be reconstructed from actual evidence, never
backfilled with invented facts or discarded old artifacts.

## Analysis stopping and reporting completeness

Use the existing protocol and analysis log, not another planning report. Before a new model,
subgroup or sensitivity analysis, state the specific scientific uncertainty and which choice
or claim its outcomes could change. Complete primary/secondary analyses and essential validity
work. Optional variants without a decision consequence do not delay writing; a real unresolved
validity threat cannot be relabelled optional to save resources. Reviewers' suggestions use the
same test and any required author/journal decision; do not execute every suggestion reflexively.

At S06 compare what Methods promises with executed results, including null, contradictory and
nonestimable findings. Explain omitted or infeasible analyses and their impact; do not claim an
unrun analysis. Convergence means no identified material unresolved task, not certainty that
every possible future analysis supports the same conclusion. Judge effect size, uncertainty,
design validity and practical contribution. A nonsignificant result is neither automatic STOP
nor proof of equivalence; significance is not automatic GO. Do not add post-hoc power merely
to defend an observed p value or continue variants until significance appears.

Keep valid results even when not selected for the main narrative. Only genuinely superseded or
invalid task-created versions leave the active result directory, retaining their original bytes
under `.wf/retired_analysis/` and their reason in the existing log. These historical files are
outside the current number pool and cannot be claim sources. Reconcile actual consumers first.
This prevents both stale-number reuse and loss of inconvenient evidence without adding a
default archive of every run or rewriting raw/user-supplied data.

Basis checked 2026-10-30: [ICMJE statistics and Results guidance](https://www.icmje.org/recommendations/browse/manuscript-preparation/preparing-for-submission.html)
emphasizes effect size/uncertainty, distinguishing planned from exploratory analyses and
reporting the primary/secondary outcomes described in Methods. The stopping rule above is
this workflow's implementation choice, not a claim of a universal publication threshold.

## Display prototypes: S07

Create low-cost previews under `01_protocol/prototypes/`: Markdown/CSV tables and low-resolution
figures. Retain full underlying data; low rendering resolution never means sampling the data.
Use `artifact_plan.json` as the one display inventory. Every planned main/supplementary display
has one primary clinical question. Reuse the prototype's script and semantic layout at S10/S11.
Do not build Word, formatted workbooks or journal-specific TIFF files at this checkpoint.

Record `01_protocol/display_review.json` with `items`, one per planned display:

```json
{
  "id": "Table 1",
  "preview": "01_protocol/prototypes/Table1.md",
  "preview_sha256": "<computed SHA-256>",
  "source_hashes": {"03_analysis/results/baseline.json": "<computed SHA-256>"},
  "question": "The single clinical question this display answers",
  "contract_hash": "<SHA-256 of sorted-key JSON for this entry's reader_contract>",
  "reader_explanation": "What the reviewer understood from the display and its caption alone",
  "denominator_units_missingness": "Actual population, denominator, units and missing-data labels checked",
  "encoding_overlap": "Meaning of colours/symbols or non-exclusive categories; applicability explained",
  "layout": "Row/column hierarchy, expected physical width and orientation",
  "reviewer": "Actual reviewer identity/role; label an AI reader simulation honestly",
  "verdict": "PASS"
}
```

Open each preview. A target-specialty reader should be able to explain it in roughly one minute
without reading Methods. A documented agent simulation may screen readability; it is not a
human clinician's validation. Ask for clinical judgment only when it is necessary to resolve
meaning. Do not add a mandatory user-approval stop for routine layout choices. Record defects,
fix the preview, then record its actual hash. `tools/manuscript/readiness.py displays` checks
coverage, source binding and substantive reader accounts; it cannot prove comprehension itself.

Use natural-language labels, explicit denominators/units/missingness, restrained precision,
non-exclusive-category footnotes and readable physical sizing. Engineering metadata belongs
backstage. Full regular expressions or implementation specifics belong in a supplement only
when scientifically needed, not merely because they exist in code.


Repeated supplementary layouts may use `prototype_of` referencing one directly inspected
representative in `display_review.json.items`. Both plan entries declare the identical
`prototype_template: {file: <actual script/template>, parameters: <nonempty layout settings>}`;
the representative review binds `template_sha256`. The member keeps its own `id`,
`contract_hash` and `source_hashes`. Main displays, new layouts and chained reuse still need
actual prototypes. Each final supplement retains individual medical/visual production review.

Prototype sharing saves duplicate layout development, never data acquisition, results,
clinical rationale or final inspection. Changed template/parameters invalidate reuse.
