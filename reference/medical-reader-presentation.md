# Medical meaning before surface polish

Use at S07 before production, S08 prose, S10 tables, S11 figures, S17 acceptance and
S22/S23 journal adaptation; S18/S25 independent readers apply the same questions.
These are general principles, not a template for one database or one published paper.
Unverified external feedback identifies risks; it does not establish that its diagnosis,
arithmetic or proposed substitute is true. Read actual artifacts in the executing project.

## Read the paper as medicine, without the execution record

Use the existing benchmark and acceptance once; do not commission an extra writer or audit.
Before production, decide what a medical reader must learn about the population, clinical
question, comparison, outcome and uncertainty. Keep these decisions in the existing clinical
story/display plan. Write from those verified facts, not by narrating the sequence of scripts.
For basic/omics work the scientific unit may be tissue, a sample or a public dataset: do not
invent a clinical cohort or treatment implication to make the prose sound more medical.

At S17/S22, any requested S24 pre-review and the S18/S25 independent readings, first
inspect the main displays with just their legends, then the submitted narrative and
supplements without the backstage files. Explain the actual question, eligible unit/comparison,
principal finding and limits in the existing Reader comprehension section. If understanding
requires a script, result-key dictionary or workflow history, locate and fix the missing
explanation at its earliest source. Then consult evidence to verify that interpretation.

- Introduction motivates the clinical/scientific gap and the study objective; Methods
  describes the study rather than a job log; Results follows the agreed table/figure story;
  Discussion interprets magnitude, uncertainty, prior evidence and limitations in connected
  prose. Do not default to contribution lists, algorithm architecture, bullet conclusions,
  a subheading per paragraph or repeated generic claims of robustness/novelty.
- Retain a technical method, algorithm diagram or unusual structure when it is genuinely
  needed and supported by the close medical comparators/current journal. Explain its
  scientific purpose, assumptions and limitations. Word replacement must never hide a
  design weakness or promote an association into causality or clinical utility.
- A table must be intelligible from its title, body and notes; a figure from its labels,
  marks and concise legend. Inspect every planned main/supplement display at its publication
  size. Ask what population/comparison it shows, what the numbers/marks mean and what a reader
  could wrongly conclude. Use real clinical labels and essential local definitions while
  keeping long abbreviation lists centralized. Do not copy the same generic finding per item.
- Supplements are also medical writing, not a bin for debug logs, raw variable names or
  opaque procedural labels. Keep only reproducibility details that a researcher needs;
  internal receipts, paths, code keys and execution status stay outside the upload package.

These are content/reader acceptance criteria, not an AI-authorship detector or a forbidden-
word score. Automated diagnostics locate risks; substantive reading and actual figure/page
inspection remain necessary. No numeric quality score or stock rewrite certifies a manuscript.

### One independent reader, two perspectives

For new v1.36 S12 and S18 reviews, use a clean context and the existing review start result.
First share only `reader_task.displays`, the ID-to-file and caption paths. Do not supply
the executor's expected answers, study notes, acceptance records or proposed comparator.
View the actual main images at intended width with their legends, and the main tables
with their titles and notes. Record the reader's first understanding, including uncertainty
or an inability to tell. State who or what was counted, which groups and times are compared,
the key contrast and denominators as applicable. For a flow diagram check what is nested,
mutually exclusive or reused. For a continuous estimate identify the relevant sample,
scale and reference instead of inventing a denominator. Do not force an interval or
numeric annotation onto every panel.

At S18 read the manuscript and supplements next and identify possible editorial concerns.
Then supply the remaining frozen inputs to that same reviewer, keeping the first account.
If the host provides all paths at once, instruct the reviewer to open the files in that
order. Do not claim an unaided reading if prior access disclosed the intended answers.
Check labels against the evidence, including the scope of exclusions, whether a percentage
uses the same base as its neighbours, and whether the primary comparison can be found
without external arithmetic. Use approved results for values and uncertainty. Reject
subtraction of rounded values or mixing unlike denominators in a common stack.

Keep this in the existing single fenced review JSON block. When `reader_task` is present
add `reader_first`, an object keyed exactly by the assigned display IDs. Each value has
`reading` (a concise unaided account) and `source_check` (the later evidence comparison,
including any discrepancy). When `reader_task.compare_after_reading` is present include
`plan_challenge` with that `citekey`, a real `locator`, one short exact `quote` from the
registered full text and the reviewer's `comparison`. Use a passage of at least 20 characters.
S12 challenges whether the scientific comparison and displays address the question.
S18 examines how well the closest study explains the need, unresolved question and reader
implications. Justify meaningful departures. Identify concrete deficiencies in the review
prose with the usual finding IDs and dispositions. The JSON does not resolve a finding.
For a focused update only address assigned changes and newly exposed risks. No extra report,
reviewer or duplicate independent round is needed.

General basis checked 2026-10-30: [ICMJE manuscript preparation](https://www.icmje.org/recommendations/browse/manuscript-preparation/preparing-for-submission.html)
supports research-appropriate organization and interpreting tables/figures with their legends;
[PLOS Medicine author guidance](https://journals.plos.org/plosmedicine/s/submission-guidelines)
asks for concise, accessible prose. These support reader-oriented judgment, not a universal
template, journal choice, extra reporting checklist or fixed length/count requirement.

## Drafting and subsequent medical reading

For S08/S09/S14/S16/S17 use the concise, maintained routes and original examples in
`medical-writing.md`, the already-read comparators and actual study sources. This reference
owns display/whole-paper acceptance, not an additional bundle to reload before every section.
Read the finished section without execution notes, resolve actual omissions at their source,
and use the existing acceptance; neither a linter nor a new routine report replaces judgement.

Density counts and wording patterns are advisory. Healthcare utilization, drug utilisation,
regression leverage and justified uncertainty retain their scientific meaning; no synonym
substitution is mandatory merely to eliminate a match. Real source, statistical, placeholder
and explicitly sourced journal defects remain subject to their existing hard checks.

## Main Methods and labels

Write for a medically trained reader, not a processing engine. Keep the scientific study
population, eligibility, outcome definitions, exposure ascertainment, deduplication unit,
missingness and statistical methods explicit in main Methods. Implementation-only parsing,
character normalization and string-matching lengths can move to Supplementary Methods when
not central to validity, with a clear main-text pointer. Do not conceal a flawed matching
procedure behind polished wording. If the algorithm is the scientific contribution, explain
it adequately rather than automatically hiding it.

Database names, missingness, common support, penalized regression, confidence intervals,
deduplication, and actual Python/R/package versions are legitimate when relevant. There is
no blanket blacklist for technical words. Define unfamiliar concepts by their clinical role.
Keep execution logs, parser repair messages, hashes and internal branch codes backstage.
Avoid context-dependent labels such as "same", code letters and processing-step numbers.
Prefer clinical endpoint/comparison names, or explain shorthand at the point of use.

Never change "data-derived" or "post hoc" to "predefined/prespecified" to improve style.
Never rename records/reports/visits/specimens as patients without a valid counting identity.
Retain limitations caused by approximate linkage, residual duplicates or sparse data.

## Tables: title, body and footnotes are one statistical statement

Read the title, every header/row label, body cell and footnote together, including
supplementary tables. A verified value beneath `n_cases` or an unexplained source/model
code is still an unfinished medical display. Use the existing source-scoped display
dictionary for real internal identifiers; choose clinical wording from the actual source,
not an automatic synonym. Keep a precise short definition where readers need it. A normal
`Unknown`, `Not estimable`, gene name or statistical symbol is not an engineering error.

- Title accurately describes the actual population, unit, comparison and outcome scope.
  A broad phenotype label must not silently convert clinical manifestations into diagnoses.
- Header and row labels use clinical names. Define source-specific model covariates and
  aggregation rules separately; the same step code need not mean the same model across sources.
  Move implementation-step columns to a supplementary table if they add no medical meaning.
- Describe actual mixed summaries: n (%), mean (SD), median (IQR), estimates and intervals.
  A blanket "numbers of reports" footnote must not describe an age median. Explain whether
  percentages are column/row/available-case and which denominator each stratum uses.
- State available-case calculation and missingness where interpretation needs it. Reconcile
  category totals only for mutually exclusive exhaustive groups; explain overlap otherwise.
- Distinguish observed zero, missing, not applicable, not fitted, nonconvergence, not estimable,
  unbounded interval and display truncation. A point estimate can be nonfinite while an
  interval bound is informative. Do not recompute, round away uncertainty or substitute a
  corrected estimator merely for appearance. A dash is permitted only with an unambiguous
  definition that preserves relevant distinctions.
- Apply journal-specific grouping/precision to actual numerical values, not IDs or dates.
  Tiny nonzero percentages must not become apparent zero; a rounding note must include the
  percent unit and correctly describe its treatment of zero. Don't require thousands commas
  when the journal specifies otherwise.
- Footnotes decode units, denominators, model adjustments and symbols; they are not an
  implementation manual. Put detailed algorithms/derivations in Methods or supplement.

## Figures: actual graphical marks must match the claimed statistic

Medical editing applies to display text on the first build, not only to manuscript prose
or after assembly. Read actual table titles, headers, category/text cells and notes, and
every visible figure label/annotation/key. Replace assistant narration, templated promotional
claims and unexplained processing codes with concise source-accurate medical wording; this
is reader editing, not an AI detector. Keep valid clinical/statistical terms, uncertainty,
negative results and different missing/nonestimable states.

Figures have no subtitles, including panel/composite subtitles. Use the text policy in
`figure-standards.md`: keep essential labels and decoding, move explanation to its real
destination, and inspect actual words at publication size. In the existing `title_and_labels`
medical check, describe unnecessary-text/subtitle removal and medical readability; do not
create another report, quota or review round. Numerical/provenance checks and one example
label cannot accept the rest of a text-heavy figure by themselves.

Inspect words inside the actual image as well as its legend: axes, group keys, facet/panel
titles, annotations, numerical-column headers and flow boxes. Decode the clinical population,
comparison, outcome, scale and counting unit without access to a script or an analysis report.
Necessary `log(OR)`, FDR and established medical/biological terms may remain with appropriate
definitions. Replace/define source-internal codes; do not hide a different model, an unbounded
interval or a missing result by making its label sound simpler.

For each plot identify the unit/person/report distinction, group comparison, endpoint,
measure, denominator (including each sensitivity/subgroup population), and uncertainty.
Axes, markers, numerical side-columns, captions and analysis JSON must agree about whether
a mark is a point estimate, a lower/upper confidence bound, a prediction or a count.
If only a bound is shown, don't label it as the estimated effect. Distinguish a confidence
interval extending beyond the plotted range from an actually unbounded interval, and both
from a large finite estimate. Define arrows and other nonstandard marks explicitly.

Selection flowcharts communicate clinically relevant inclusion/exclusion units and periods,
not how many file lines a parser read. Explain changes in counting unit/version and overlapping
exclusions; arithmetic closure alone cannot prove equivalent units or populations.

Define composite endpoints, source-specific comparison labels and every panel mapping where
the reader uses them. Make each sensitivity label explicit; preserve the actual post-hoc
status. Don't use a code letter, unexplained "source", or an ambiguous "same" as a clinical label.
If a figure carries event counts, label them as such; do not imply group sample sizes.

## Legends, abbreviations and real-page layout

Image + its concise legend should be interpretable without repeatedly opening Methods.
Legends explain panels, populations, units, uncertainty, symbols and nonstandard encodings,
not retell the Results. Sentence-like legends need ordinary punctuation; panel labels and
formulae need not become forced sentences. Default length remains advisory, not a reason
to remove necessary decoding.

Keep the user's centralized Abbreviations policy when lists are crowded. This is not a
reason to leave an endpoint or a bound undefined: expand its essential clinical wording or
provide a precise existing definition pointer without duplicating long abbreviation lists.
Use local abbreviation lists only when short/useful or explicitly required by the journal.

At S23 inspect the actual Word-rendered pages: repeated headers, continuation labeling,
last table rows and footnotes, legend/figure placement, panel correspondence, blank areas,
and first/last and changed pages. Check main and supplementary items actually delivered.
The journal may require separate legend pages and image uploads: do not force adjacency.
Avoid accidental interleaving/split legends or orphan notes. A long table may legitimately
span pages. Shorten only unnecessary notes, adjust allowed geometry/section/page breaks or
use continuation layout; do not shrink away legibility, drop content, or reintroduce
outlineLvl/keepNext/keepLines/pageBreakBefore controls forbidden by the user's Word policy.

## Existing acceptance, not another audit dossier

`benchmark.py style --layer science|journal [--final]` returns bounded risk diagnostics from
current manuscript/captions and actual readable table/figure text. It does not rewrite files,
perform OCR on raster figures or certify semantic/visual correctness. Inspect actual images.
Words alone are not errors. Fix the source; if flagged text is genuinely appropriate, record
`style_resolutions[issue_id]` with `action: retained`, a concrete medical `reason`, and actual
`evidence_location`. An old issue cannot be marked edited while still present unchanged.

Extend the EXISTING executor report, not a new document:

- `medical_style_version: 1`.
- Per `display_findings[ID].medical_checks`: tables use `title_and_labels`,
  `denominators_and_summaries`, `footnotes_and_model_states`; figures use `title_and_labels`,
  `statistic_and_encodings`, `population_and_denominators`. Write concrete observations about
  actual inspected rows/marks/notes. Explain inapplicability; generic copied PASS is not review.
- For v1.27-pinned or explicitly opted-in acceptance, add one short
  `display_findings[ID].visible_wording: {quote, locator, clinical_reading}`. Quote actual
  display wording and explain what a medical reader understands there; use a real location
  such as `Characteristics!A3` or `SVG text 7`. The existing `display_surfaces()` helper exposes
  those actual cell/text locations without creating another file. Quotes are checked against
  readable current evidence. A raster without a text layer still needs actual image reading;
  no filename, plotting variable or fabricated OCR stands in for it. This one observation
  supplements all three medical checks, not a semantic certificate for the whole display.
  Older pinned projects opt in through `display_language_version: 1` on that existing
  executor report; do not silently migrate state or backfill an old observation.
- From v1.39 record that same `visible_wording` at S10/S11 in
  `01_protocol/display_review.json` under `final_reviews[ID]`. For a readable layer use
  the exact `locator` from `wfcore.medicalstyle.display_surfaces(project, entry)` and
  add a separate `reader_location`, e.g. “Treatment column heading” for `Main!B2`.
  Use the actual planned worksheet. For a picture without extractable text, describe
  the visible location directly in `locator` and leave the machine index out. Check the
  entire display and its legend. Verify labels align with the right marks, including
  stacked segments. The shared observation carries forward when the evidence is unchanged.
  Resolve wording flags by role. A header and a row with identical wording can have
  different meanings. Repeated instances of the same role appear under `also_at`.
- Current managed R PNGs are scanned through their exact hash-bound rendered SVG, producer
  and result sources. An unbound neighbouring SVG, hidden/definition text or a changed script
  cannot certify image wording. These small inputs join the existing acceptance identity;
  a label correction only rebuilds that figure, not its analysis or unrelated displays.
- S23 only, `document_layout` has one row per actual manuscript, table, legend or supplement
  DOCX/PDF upload, including specific roles such as `supplementary_methods`,
  `supplementary_tables`, `supplementary_figures` and `supplementary_figure_legends`.
  Rows contain `upload`, `source_sha256`, `render`, `render_sha256`, and substantive page
  `locator` and `observation`. DOCX uses its existing rendered PNG/PDF under evidence/;
  an actual PDF upload may itself be the inspected `render`, with both hashes binding that
  same file. A PDF's extracted text is not proof of visual reading. Do not create a redundant
  PDF copy, invent inspection or claim absent supplements were checked. `upload: false`
  working files are excluded. This coverage does not authorize a format the journal rejects.
  Reuse existing renders and the existing executor acceptance; no additional review round.

Clinical naming, statistic meaning and counting-unit corrections are not automatically cosmetic.
Use scoped source/dependency revisions and existing meaning/freeze checks. A wording-only
change does not refit models or recreate all figures; a misleading measure requires actual
scientific resolution. Finished pinned stages/old reports aren't silently rewritten at upgrade.

For source-scoped labels, early physical production assumptions, all-observation review
closure, percentage denominator-basis checks and safe trial routing, also use
`reference/structural-quality.md`. Existing completed stages/evidence remain historical;
new scoped work does not imply a complete analysis or manuscript rebuild.

