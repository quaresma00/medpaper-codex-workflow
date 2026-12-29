# Project-specific medical-paper benchmarking and proactive acceptance

Read at S07, S13-S17 and S20-S23; retain findings across turns instead of repeating searches.
The engine can prove source identity, bindings, coverage and drift, not that an AI understood
medicine. Actually read/inspect the sources and outputs. A PASS string is never a substitute.
Keep this evidence backstage, outside manuscript headings and submission uploads.

## Two comparison points, not a fixed paper template

At S07, before Methods, final workbooks or production figures, search the latest 24 months
and read about **5–10 recent close full texts**. Choose by topic, design and analysis relevance,
not the easiest PDF or a remembered old paper. If the field is genuinely sparse, broaden the
search deliberately and explain an article-specific older-paper or count exception with the
actual search evidence. Do not silently relax this because retrieval is difficult or expensive.
Explain mismatches and access limitations. Examine Methods/Discussion and real display content,
not abstracts alone. If necessary figure details or essential comparison PDFs remain unavailable
after the real retrieval routes, give the author the exact DOI/title and ask for those files;
do not pretend the article was read, drop its role silently or substitute its abstract.
Record main/supplement figure/table inventories and the roles those citations and
displays play. Judge whether the examples collectively cover this project's clinical story.
Do not impose an arbitrary fixed count of project references/displays or imitate decoration.
The benchmark decides clinical roles, suitable types, panel structure and main/supplement
placement before choosing a plotting helper. It is not constrained to the engine's named
archetypes or recipes. A specialized R package or a project-specific plot is appropriate when
it communicates the source-supported finding better; keep its rationale in the same plan.
Do not add a new global figure rule merely because one study used that form. Scientific
validity and explicit user constraints remain binding; current journal requirements govern
the later integration copy, while examples inform choices rather than override those requirements.

Use the bundled clients to seed the genuine comparator/method references at S07:
`build_library.py --add-ids <selected PMIDs>`, then `verify.py`, then `fulltext.py fetch --citekey
KEY --no-stub` (or actual identity-verified `register`). Reuse the installed retrieval capability
and preserve its real route/access basis; an externally obtained file is not automatically OA.
S13 completes this same library, not a second one.
Do not include every search hit or stop a coverage query because a library count was reached.
`build_library.py --target` is now only a legacy hint, not a query-stopping rule. Formal citations
still require the normal raw-PubMed/live verification and claim-support checks.

At S20, after journal choice and article-type requirements, add at least two distinct same-journal close full-text
examples to `08_submission/integration/journal_benchmark.md`. Never alter the scientific master
or its frozen bibliography to obtain these style comparators. Use `fulltext.py fetch --pmid
<PMID> --pmid <PMID> --no-stub`, or `register --pmid <PMID> ...`. These comparator-only keys
are `benchmark<PMID>`; fresh hashed PubMed payloads stay in the cache/retrieval manifest.
They are NOT manuscript citekeys or verified formal library entries. A PDF title/bibliography
match is not article identity; existing explicit identity confirmation rules still apply.

## One human-readable benchmark with one machine-readable binding

Keep the existing S07 headings. Explain the comparisons and resulting choices in ordinary
language; include one fenced JSON object with `benchmark_version: 1` in that same document.
Use the same schema for the journal comparison. Do not create a second narrative dossier.

- `closest_citekey` names the most relevant member of this layer's comparators. In
  `adequacy_rationale` explain the match, what this article explains better than the proposed
  study, collective coverage and remaining limitations. Use the same nearest article when
  challenging the clinical argument and how readers can find the primary comparison.
- For science selection, `comparator_selection: {version: 1, searched_at, period_start,
  selection_basis, searches}`. Each search retains its actual `query`, raw ESearch
  `cache_file`, `sha256` and exact response `translation`. Dates are ISO dates. Begin with
  the latest 24 months; seal a current search, then reuse it rather than restarting discovery
  at each writing stage. A justified exception uses `count_exception.reason` and/or
  `older_article_exceptions: {citekey: scientific_reason}`. A boolean claiming that search
  was complete proves nothing. Historical pinned plans keep their original requirements.
- `comparators`: one per distinct read article, with verified `citekey`, registered `fulltext`,
  `sha256`, actual `published_at`, `relevance` (`topic`, `design`, `analysis`), and `observations`.
- In each article's `observations`, describe `introduction_argument` (clinical consequences,
  prior evidence and remaining question), `methods_outline`, `discussion_structure`,
  `reference_roles` and `display_roles`. Record the measurements and inventory below for
  **both** science and journal examples. The v1.36 rules apply to new pins or plans with
  `closest_citekey`. Do not retrofit fictitious observations into a sealed historical plan.
- `evidence` contains short excerpts with `quote`, `locator` and `kind`. Cover all four kinds
  `introduction`, `methods`, `discussion` and `display`.
  Quotes must occur in the registered full text; use minimal excerpts (no more than 25 quoted
  words per comparator across this record). These locate reading, not publishable quotations.
  PDF extraction uses pinned pypdf; scanned/failed extraction needs readable authorized full
  text, never an abstract substituted for an article. Inspect figure images separately.
- When actual supplementary displays are in a separate publisher file, retain each comparator's
  `supplementary_sources` with `file`, `sha256`, `article_xml`, `article_xml_sha256` and the exact
  Europe PMC OA `source_url`. Files belong under `06_refs/fulltext/supplements/<citekey>/`.
  The own-article JATS XML must match the verified PMID/PMCID/DOI and link that exact filename;
  the source endpoint must name the same PMCID. Real supplemental captions may use either
  "Supplementary Figure 1" or "Figure S1". Main displays cannot borrow supplementary captions.
  Actual attachments and their identities remain in the prewriting lock; missing/changed or
  foreign-article files fail rather than being replaced with a claimed count.
- `adaptation.structure`: project-specific `introduction`, `methods`, `discussion`, `main_vs_supplement`,
  `declarations` decisions. Explain which unresolved clinical question motivates this paper.
  Keep validity-critical Methods in main text. Connected Discussion
  paragraphs are the default; headings need actual design/journal justification. Do not invent
  author declarations early; journal order outranks discipline fallback after selection.
- `adaptation.references` in science needs `basis` and project-specific argument `roles`.
  Journal and older plans retain advisory `ranges` as [low, high] for `introduction`, `methods`,
  `discussion`, `supplementary`, `library` and `main_total`. Each role has `id`, `section`,
  `claim`, `source_type`, `required`, selected `citekeys`, and later the exact cited `passage`.
  Populate real method-source selections before S08; complete other source selections at
  S13 and passages when the section is written. Cover key prior, contradictory and method
  evidence when applicable, not only easy agreeing papers. A selected key must support the
  actual argument on reading. Include a required introduction role. Verify each cited passage
  in its assigned section of the current manuscript, including after journal adaptation.
  Omit `library_floor` unless the author explicitly requires one. Preserve existing locks.
  At S13 follow the search and evidence-scarcity procedure in quality-before-writing.md.
  At S17 review usage.json source decisions against the actual assembled paper. The library size, actual main citations and section citations are
  different quantities. Counts do not replace role coverage or permit irrelevant padding;
  an infeasible author requirement is reported for a decision instead of silently weakened.
- `adaptation.displays`: `inventory_rationale`, `essential_questions`, `omissions`, and for
  science `role_mapping` as described below. Complete the required medical reader tasks;
  compactness and nonredundancy do not justify removing necessary evidence. Record null results.
- Journal only: `target_hashes` for `08_submission/target_journal.json` and
  `08_submission/submission_requirements.json`. Same-journal identity comes from PubMed.

### Comparable measurements and display evidence

At S07 identify clinical questions, arguments, source roles, study design and actual displays.
Do not collect section lengths or citation counts as prewriting targets. At S17 after assembly
use [measurement.md](measurement.md) for JATS and equivalent PDF/HTML measurements. Keep
later observations in claim_bindings.json, outside the sealed benchmark. For S20 and legacy
plans use the following measurement fields in the benchmark's `observations`.

- `words` and `citations` each cover `introduction`, `methods`, `results` and `discussion`.
  Count narrative paragraphs excluding headings, tables, captions and citation markers.
  Count distinct cited works within each section. Expand numeric ranges only against the
  article's actual bibliography labels. Repeated links count once. Record `main_total` as the
  main bibliography count. Inspect `uncertain_citations` against the source. For an unresolved
  measurement use null with a precise `measurement_notes` entry keyed by the literal field
  name (e.g. `citations.methods`, `words.results` or `main_total`). Resolve available JATS
  counts or document a located correction under that key. Never substitute a guess.
- `main_figures` and `main_tables` are observed integers. For `supp_figures`, `supp_tables`
  and, only when counting citations, `citations.supplementary`, give `supplement_basis`
  and `supplement_access`. Use `inspected` with measured integers, `none` with zeros only
  for confirmed absence, or `unavailable` with nulls if attachments remain inaccessible. Exclude unknown
  values from comparisons. Request essential missing material before relying on it.
- `display_inventory` is a list matching observed counts, with one distinct `id` (e.g.
  `Figure 1`, `Table S1`), `kind` (`main_figure`, `main_table`, `supp_figure`, `supp_table`),
  `type`, `clinical_role`, `analysis_shown`, `locator` and `view` per display. Locate each
  identifier in that article or its own attachment. Leave unknown supplemental items out.
- Use `view: inspected` only after opening the real display. Describe its presentation and
  reader implications in `visual_reading`. `visual_file` defaults to the registered article.
  Use the actual attachment path for a registered supplement. Supply the one-based `page`
  for PDFs. Native XML or HTML tables must contain actual table content. For an original
  image under `06_refs/fulltext/`, provide `visual_file` and `visual_sha256`. If its name
  differs from the linked JATS graphic, document the publisher's asset in `source_locator`.
  Use `caption_only` or `mention_only` without visual fields when that is all you saw. If
  no available main display of an observed kind was inspected, document the access problem
  and alternative design evidence in `adaptation.displays.visual_limitations` under
  `main_figure` or `main_table`. A caption cannot support a claim about legibility.

Run `tools/manuscript/benchmark.py seal --layer science|journal` at S07/S20. The small internal
lock fixes comparator, evidence and required-role choices before writing or Word builds.
Source selections/passages may be completed without weakening that plan. Do not lower ranges,
remove required arguments or reset the lock to pass. A real replan follows an explicitly scoped
user-feedback round at the owning checkpoint and must explain scientific/comparator evidence;
it does not rewind the completed stage tail. Old projects add genuine missing evidence in
scope; never label historical abstract-only comparisons as completed full-text reading.

## Specific display contracts and executor acceptance

### Decisions must change the actual display plan

In the SAME benchmark's `adaptation.displays.role_mapping`, record one row for each role:
`selection`, `population`, `primary_results`, `comparisons_or_robustness`. Each has
`applicable` (boolean), actual `display_ids`, a substantive `scientific_reason`, and
`comparator_evidence: [{citekey, locator, adopt_or_depart}]` pointing to actual comparator
page/figure/table observations. Merely reporting their figure counts is insufficient. Read
how they analysed the relevant question, what each display shows, and why an approach is or
is not scientifically applicable. Do not add unsupported time-to-event, cross-database or
algorithm comparisons to look like the examples. Do not minimize the display inventory as
an efficiency target. Keep different units, unknowns, null/contradictory results and overlap.

For selection, record `process: none|single_stage|multi_stage`, `steps` (the actual sequence),
and `counting_unit_and_branches` (source rows vs unique patients/reports/studies; true exclusion
losses vs nested/overlapping analysis subsets). A real selection process maps to a MAIN
Figure 1 with archetype `flow_diagram`; supplementary accounting can support but cannot replace
it. Mark inapplicable only when there actually is no selection process (e.g. a single case),
using `process: none`, `steps: []`, no claimed display and the real scientific reason.
Population and primary results need main-text displays when applicable. A flowchart is not
a primary-result figure. Comparisons/robustness may use appropriate supplementary material;
unsupported additional analyses are explicitly inapplicable rather than manufactured.
At every figure count, locate magnitude, precision and central comparisons. Check that
readers can distinguish all relevant denominators. A table can convey precision more
clearly than a new panel. State which comparator tasks do not apply. Record a visible
panel count only after inspecting the actual graphic. Never infer it from a caption.
Revisit layout when material evidence is hidden, even if counts resemble published studies.

For population record `summaries: {categorical, continuous}`: category n (%) with actual
report/patient/available-case denominators, and clinically relevant mean(SD)/median(IQR) plus
availability/missingness. Explain genuinely unavailable/inapplicable summaries or a legitimate
counts-only choice. Absence of an exposed-patient denominator does not prohibit percentages
among eligible reports. Do not calculate any statistic while writing or substitute the count
of available ages for the age distribution. Reuse/export actual analysis facts when present.

The small structural gate checks mapped displays and decisions; it does not prove the reasons
or comparator reading correct. The executor must challenge its own choices against the actual
papers and read the resulting displays before declaring acceptance.

At S10/S11 update `final_reviews` in the EXISTING `01_protocol/display_review.json`, leaving
prototype `items` intact. Key by display ID. Each row needs `reviewed_file` (actual plan file),
`sha256`, `rendered_preview`, `rendered_sha256`, `reader_explanation`, `layout_and_style`, and
`verdict: PASS` only after actual inspection/resolution. Use concise observations; do not pad
text to a character quota. Record the actual `contract_hash`, `source_hashes`, and the
`medical_checks`/`visible_wording` described in medical-reader-presentation.md here once.
The acceptance command can reuse these concrete findings for unchanged displays; it does
not create medical observations. Changed bytes, result sources or contracts require reading
that display again. Original records remain in place; no duplicate report is required. Explain concrete medical understanding
and layout defects/fixes, not a repeat of technical QC. Render each planned table sheet; retain
its actual page PNG/PDF under `.wf/display_previews/` so temp cleanup cannot erase evidence.
A workbook's bytes are not a rendered page. A figure's actual PNG may itself be the preview.
S09 verifies these current production bindings before Results. Use an overview plus details
of changed/critical regions, not repeated full rendering of unchanged files. This adds no
independent agent, human-approval stop or second report. S17/S23 medical acceptance remains.

For multi-panel R figures declare `panels: [A,B,...]` and `panel_layout: {columns: N}`.
Use measured panel rectangles from the current rendering device. A custom layout can provide
actual normalized `bounds: [[left,top,right,bottom],...]` in reading order. If measurements
are unavailable or coordinates transformed, check placement visually and record it under
`layout_and_style`. Never assume equal cells or ignore shared titles and margins.
The gate inspects the real SVG, not only metadata: "A Clinical outcome" as a facet title is
not a panel tag. Managed R stores SVG under `05_figures/qc/<stem>.render.svg`. Use
`medpaper_compose(panels,ncol=N)` to create independent tags; retain panel titles separately.
Inspect actual final physical size, intervals, statistical columns, labels and whitespace.

Alongside the existing five reader-contract fields, each display has `question`,
`placement_reason`, `nonredundancy`, `misinterpretation_risk`. Common population wording is fine;
copied purpose/placement explanations are not. Check the actual panel population, comparison,
measure, denominator, error bars and meaning against these claims. Correct misleading
encodings and missing essential evidence before delivery; no schema can certify those facts.

At S12 use `reference/early-scientific-review.md`: one independent reader evaluates actual
methods, analyses, results and displays for a realistic SCIE Original article before Abstract
or full assembly. GO permits writing; REVISE/NO_GO is reported immediately and blocks further
writing until targeted scientific correction or an author pivot/stop decision. Low-value extra
analyses are not a default response. This is distinct from the later manuscript reading.

Before S18/user delivery at S17, perform the main executor's content/readability review; after
selection at S22 perform journal preproduction review; at S23 inspect the actual final uploads
and complete final acceptance after cleanup/render/baseline. These are not new independent
agents or user stops. Existing S18/S25 independent review and S19/S24 author decisions remain.

Keep concise executor findings in a temporary `.wf/` JSON with `reviewer` (honest role),
`findings` and `display_findings`, `range_deviations`, `unresolved`. `findings` covers
`methods_logic`, `literature_coverage`, `display_completeness`, `discussion_flow`, `declarations`,
`legends_and_crossrefs`, `reader_comprehension`, each with substantive `observation` and
`verdict`. S22 preproduction requires only `declarations`, `legends_and_crossrefs`, and
`reader_comprehension` of the journal adaptation; it retains source/coverage checks. S23 final
acceptance still covers all dimensions and actual document pages. Explain inapplicability rather than fabricate activity. All routine defects must
be resolved (`unresolved: []`) before PASS. Every display has its own concrete observation,
actual `reviewed_file`, and `contract_hash` (SHA-256 of JSON reader_contract, sorted keys).
Omit an unchanged display from new `display_findings` to let `accept` reference a matching
original production/prior acceptance row. If none matches, acceptance fails until it is read.
A reused row stores only `reuse: {path, id, finding_sha256}`. It resolves actual existing
observations and current result/render hashes; chained reuse and changed meaning fail.
Do not copy observations or claim human/independent review when it was an executor simulation.

Check `source` and `layer` in the output of `tools/manuscript/benchmark.py` before deciding
what needs revision. These counts guide editorial comparison. Use the journal's actual
counting scope and final submission fields for enforced limits.

| When | Arguments | What to inspect |
|---|---|---|
| Drafting | Clinical reading | Develop each argument fully. Defer quantity comparison until S17 |
| S17 | `metrics --layer science` | Assembled science manuscript and its supplement |
| S22 | `metrics --layer journal` | Current integration Markdown with journal headings and supplement |
| S23 | `metrics --layer journal --final` | Actual manifest Word uploads, `integration` and `differences` |

Keep the verified library size distinct from references actually cited in the main text,
each section and the supplement. Examine `closest` and every `attention` key. The 45–60
main-reference advisory remains visible even if the project range is wider. When at least
two examples have comparable measurements, section length or citation counts outside their
observed range also prompt review. Repair any missing clinical reasoning or support first.
Resolve each remaining signal with current, located evidence as described in
[scientific-completeness.md](scientific-completeness.md). Fix substantive omissions even
when all measurements are typical. Journal limits apply only to the adaptation.

At S23 reconcile bibliography counts with the current integration sources. A main or measurable
supplement bibliography mismatch requires correction. For a section mismatch or indeterminate
numeric markers (including author–date styles), read the actual Word citations and explain
the correspondence under `citation_reconciliation` keyed by the affected section. Do the
same for unresolved supplemental counting. Unknown counts never certify agreement.

Bind completed findings with `benchmark.py accept --review <findings.json>` at S17,
`--layer journal` at S22, and `--layer journal --final` at S23. Pre/final receipts are separate;
they bind actual inspected sources/displays/uploads and detect later drift. A journal display
not yet produced must have an explicit existing `preview` or `source_file` for preproduction
review; final review requires the actual planned file. Do not guess its scientific predecessor.
Only explicitly sourced `submission_requirements.json.display_limits` impose figure/table
caps (`main_figures`, `main_tables`, `main_display_items`, `supp_figures`, `supp_tables`),
with article-specific status/value/source like other journal rules. Unspecified means null.

Use unchanged evidence and targeted dependency checks; do not reacquire/replay clinical data
for this editorial work. Report file generation, content acceptance, visual acceptance and
actual submission as different states. A routine executable error stops dependent capture/build.

## Execution and medical reader acceptance

Read `reference/quality-before-writing.md` at this checkpoint. Its sequencing, source-based
declarations, no free numeric whitelist, post-assembly measurements and exact current-version confirmation
supersede older conflicting instructions. Do not create external-review materials by default.

Read `reference/medical-reader-presentation.md` before display production and acceptance.
Extend the existing per-display findings with concrete `medical_checks` and set
`medical_style_version: 1`. Run `benchmark.py style` for bounded risk prompts; diagnose, don't
blindly replace statistical terms or change the scientific meaning. Final journal acceptance
also binds existing Word-rendered page observations (`document_layout`) to current upload and
render hashes. The checks cannot certify clinical understanding or replace inspecting images.
No extra agent, review round, dossier or full reconstruction is introduced. Completed pinned
acceptances remain historical; active/new acceptance uses the current criteria.


