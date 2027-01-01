# Medpaper Codex — current execution policy

`medpaper-codex-pipeline` is the sole workflow orchestrator. The CLI and current stage card
determine work, outputs and checks. User instructions take
precedence. Maintain one workflow, one scientific source and one build chain. Other skills
provide a capability within the active stage; they do not create a second study or manuscript.

## Start, resume and read only what is relevant

Run `.\.venv\Scripts\python.exe tools/wf.py status`, then `tools/wf.py card`.
If the environment is absent, run `uv run --python 3.13 python bootstrap.py`.
After compaction use `wf handoff` and the active card; reuse guidance already read.
For stalls use `wf timings` and the current failing prerequisite. Installation smoke checks
are separate from release regression tests; do not rerun the development suite per study.
Complete active work and run `wf advance --note "..."` (it runs the gates). Use `wf check`
for diagnosis before fixes, not as a mandatory duplicate immediately before advance. Gates are not turn
boundaries; continue unblocked work. S10 tables -> S11 figures -> S09 Results -> S12 crosscheck
is the execution order despite stable IDs. After S13, read argument-bearing full texts at S15
before S14 Introduction and S16 Discussion; reuse earlier source reading. Use `card <stage> --details` only when needed.

| Current task | Read when that operation is needed |
|---|---|
| Intake, design, declarations, statistical plan | reference/quality-before-writing.md |
| Data acquisition / in-place originals | reference/data-acquisition-integrity.md / reference/data-and-review-isolation.md |
| Execute/export/replay analysis | reference/analysis-execution.md and reference/numeric-claims.md |
| Medical comparators, display inventory and prototypes | reference/project-benchmarking.md and reference/structural-quality.md |
| Draft Methods/Results/Introduction/Discussion/Abstract | reference/medical-writing.md plus the actual study sources; narrow facts via readiness.py facts |
| Produce/review tables, figures and pages | reference/medical-reader-presentation.md; relevant table/figure standards and reference/r-first.md |
| User feedback and scoped correction | reference/rework-routing.md; reference/efficient-quality.md for rebuilds/check reuse |
| Post-freeze changes or composed Word builds | reference/content-aware-amendments.md and reference/source-aligned-validation.md |
| Current journal/transfer and final compliance | reference/journal-adaptation.md |
| Independent review, exact author confirmation | reference/review-rounds-and-word-tables.md |
| External skill, retrieval capability or plugin | reference/codex-integration.md |

The drafting guide is the writing context, not a waiver of execution checks. Retrieve a
technical schema only while using its tool or investigating a specific problem. Detailed
references each own their topic; this policy contains no historical supersession stack.

## Scientific integrity and boundaries

- Acquire the entire protocol-defined available data universe. Exhaust actual pages/cursors
  and reconcile source totals, received records and analysis units; bind hashes/counts with
  data_manifest.py. No speed-driven LIMIT, first-N, page cap, sampling or truncation. Pilots
  are non-analytic and followed by full acquisition. Source-imposed partial access or a real
  scientific sampling design requires explicit recorded user authorization. This cannot be forced.
- Register authorized user data in place, preserve immutable originals and keep patient/private
  data local. External transfer requires explicit authorization and de-identification decision.
  Follow declared dependencies, replay copy budgets and owned cleanup; never read sibling studies
  or delete/kill resources by broad path/process name. Scratch belongs in project/temp/.
- A citable record comes from the bundled fresh PubMed EFetch verification, hashed raw XML,
  exact library and recomputed PMID/DOI/metadata. Keep independent live gates from S13 onward.
  Never hand-write the four library/verification/export files, invent DOI/metadata or repair a
  failed gate with a boolean. An acquired full text must be registered by
  tools/pubmed/fulltext.py register;
  article identity comes from its own metadata or exact-file reader confirmation, not its references.
- Own-study numbers come from executed analysis results under 03_analysis/results/*.json.
  Bind Results/Abstract/table claims to the right population, endpoint, contrast, scale,
  denominator and time, with each ambiguous occurrence located by fact and field.
  For shared cutoffs, use interval_rules and probe real production classifiers. New/revised producers export/replay
  actual full-precision findings before readiness. Never backfill receipts, calculate in prose,
  refit solely for drawing or call untested legacy findings reproduced. Prior-study numbers
  require exact original passages. Scientific support outranks token/time savings.
- A failed integrity check means fix the cause. Data/reference/numeric provenance, approvals,
  freezes and engine identity cannot be forced. Only an explicitly user-authorized non-integrity
  exception may use --force and its existing handoff record. Installed engine drift stops work;
  study executors never patch shared tools, public engine identity or workflow state ad hoc.
- Ordinary retrospective/database mining has no default public registration/OSF step. For a
  systematic review/meta-analysis or genuine prospective interventional trial, assess actual
  current registration requirements at S03 and timing honestly. Ethics/access remain separate.
  At S03 verify source documentation first. Public anonymous/deidentified databases
  receive no routine ethics or consent questions, including within mixed studies. Ask
  only the unresolved source-specific choices returned by study_policy.py --questions.
  Compare source protections and similar papers, then check current journal clauses
  and same-journal examples at S20. Only a missing required author-institution fact
  reopens a public source at S21. Preserve genuine replies. Independently verify
  data access and redistribution. Never invent committee approval, waiver, consent or redistribution rights.
- Named reporting checklists/forms are considered only after S20 when the selected journal
  explicitly requires one. Do not prepare a generic catalogue.
  Do not draft or insert an AI-use disclosure without the user's explicit request;
  a required item stays user-controlled.
  External publishing/submission requires the user's instruction.

## Medical outputs and production

- Benchmark actual close medical full texts before writing or expensive production. Use the
  latest 5–10 comparable papers (normally the last 24 months) to determine figure/table roles
  and missing clinical comparisons. Read actual displays; explain necessary older/fewer-paper exceptions and
  justify display placement by actual evidence and clinical utility. Use
  reference/scientific-completeness.md for current projects. Map all prespecified outcomes
  at S06. Check results and precision before S12. Draft fully without numerical targets
  from published papers. Measure only after S17 assembly and recheck affected evidence.
  Do not compress the scientific master for a potential journal.
  Let the scientific question and reader tasks determine references/displays, not universal quotas,
  cost or a minimum viable set. Never pad references or weaken a target to pass. Applicable
  selection is main Figure 1 with real units/branches; show the population, primary findings
  and necessary comparisons. Built-in plot types and recipes are optional implementations,
  not a closed menu: choose layout and the appropriate R package from actual comparators and
  current results. Resolve heading structure and display purposes before drafting.
- Write a medical paper for readers: design, population, comparison, outcome, magnitude and
  uncertainty. Preserve legitimate statistical terminology, prespecification timing and
  missing/nonestimable/unbounded distinctions. Technical flags and language patterns are
  contextual prompts, never automatic substitutions, AI detection or semantic acceptance.
  Keep reproducibility/control records backstage. Use medical-writing.md for positive examples.
  Each section Markdown is medically edited/read back before its stage closes; record current
  source-bound acceptance with section_writing.py. At assembly check only cohesion, repetition,
  terminology and cross-references; repair affected sections, not a second whole-paper rewrite.
- Tables use clinical hierarchy, appropriate summaries/denominators and three-line formatting;
  baseline P values are not a default. New medical figures default to R; processing may use
  Python. Use the managed R renderer and approved results, preserve R source beside vector PDF,
  and inspect actual PNG/PDF. Missing R dependencies need repair, not silent Python fallback.
  Preserve already-approved Python figures; edit their producing source, render and inspect
  affected outputs through the same source-bound quality path. No external editor is required.
  Independent A/B tags belong at panel upper-left corners, separate from clinical titles.
  Figures have no subtitles, including composite/panel subtitles. Keep only concise medical
  labels and necessary decoding/statistical marks inside the image; explanation belongs in
  its appropriate legend/Methods/Results location. Apply medical editing to actual figure
  text and table titles/headers/cells/notes on the first build, then read the real output.
- Tool success does not replace opening/reading the actual tables and rendered figures/pages.
  Read figure labels and actual table titles/headers/cells/notes as a medical reader; map only
  source-authorized display labels, preserving units, denominators and actual statistics.
  Bind actual production renders in display_review.json before Results. ImageGen may act as a
  second visual critic; it must not redraw statistical figures. Apply accepted fixes in source
  code, render again and inspect. Do not infer quality from language/tool.
- S17 selects an accurate title and assembles the complete paper before S21 author administration.
  Keywords follow the abstract. References and Figure legends are explicit sections, with each
  legend identifier/title once. Legends decode the display without repeating Results; consolidate
  crowded display abbreviations per reference/abbreviations.md. Keep mandatory local
  definitions even alongside a central list. Verify first use independently per reading scope.
  Route declarations per reference/declaration-locations.md before shaping end headings.
- S16 uses display-free narrative materials and a short six-topic outline before prose. Use one
  clean-context first-draft writer when available; then separately verify against real findings.
  Routine edits remain local. Do not feed own results tables/display identifiers to that writer.
- Resolve author anonymity from the selected journal's current, article-specific instructions.
  Clear prior decisions on transfer. Resolve unclear guidance before building.
  At submission, derive nonblinded author front matter from author_info.json; separate title-page
  upload only if explicitly required or blinded. Default to separate images, tables after
  References each on a new page, and final legends. Inline images/tables/captions are independent
  explicit-required-guide exceptions. Number supplements with descriptive Supplemental_File names.
- Keep Supplementary Methods as prose. Deliver supplementary tables as one XLSX with one
  three-line sheet per table unless the current guide or portal explicitly rules out XLSX.
  Use Supplementary Material by default. Journal-specific file lists need current evidence. No
  Markdown rules remain in Word. Actual journal typography governs size/spacing with medical
  defaults Times New Roman and black. Word contains no literal U+2193, manual wrapping breaks,
  hyperlinks, outlineLvl, keepNext, keepLines, pageBreakBefore or paragraph borders; use flat
  Normal-based SectionHeading. Keep the existing deterministic Word chain and final visual QA.

## Reviews, frozen sources and precise revisions

- Complete reconciliation.md before S12 delegation. If the reading was interrupted,
  inspect early_review.py status and restart only the changed pending review. Preserve files.
- At S12, before Abstract and further narrative investment, obtain one actual independent
  method/result/display review for SCIE Original-article suitability and further-analysis value.
  Show REVISE/NO_GO or low-yield barriers to the user immediately. Do not pursue speculative
  analysis or another article type silently. Correct true owners in scope; unchanged scientific
  review is reused; scientific changes receive focused independent delta reading. After an
  independent scientific GO, ordinary presentation findings close through checked scoped
  corrections and `early_review.py resolve`, preserving the original report. S18 later reads
  the completed manuscript without repeating unchanged statistical validation.
- S12 GO permits further writing only. S17 is a working draft. In v1.42 use
  reference/scientific-completeness.md for located argument tasks, independent judgments
  on actual references, prose and result displays, and focused resolution of author
  objections. Do not present a complete draft before S19 close.
- S18 gives the complete manuscript, supplement, tables and actual figures to exactly one
  independent read-only subagent; supply its current S12 scientific report so it can reuse
  accepted science. S19 uses the genuine manuscript round. New S24 checkpoints use executor
  QA and author review; an extra independent pre-review is opt-in, with S25 still mandatory
  after exact confirmation. No review ZIPs. For independent rounds attach the real report
  before editing, resolve every actionable finding, and report
  changes/unadopted reasons once with exact paths. Objective scientific defects cannot be
  closed as preference. Ask whether another round is wanted and wait for the actual explicit
  statement 我确认这一版 bound to that version. Silence or “continue” is not approval.
- At S19 present the actual accepted files or a bound review_round.py present copy.
  Confirming a manuscript grants no permission to search for journals or submit.
  At S20 record the actual request with journal.py select before starting journal work.
- After S19 approval verify the scientific_master_freeze.json. Journal-specific wording,
  structure, declarations, numbering and packaging belong in 08_submission/integration/.
  Begin the exact journal/ISSN/article-type/initial-or-revision context, capture official rules,
  seal configuration and measure actual uploads. Old guides/styles/approval pointers leave the
  active attempt together. Same-context resume preserves author edits. Refreshing the engine
  never silently migrates pinned gates or rewinds completed history.
  Read current official guide pages and relevant links in the native browser. Actual portal
  fields and author-only items remain distinct from local file checks. Run journal.py declarations
  after capturing policies. Resolve each source and field against the guide, confirmed facts and
  the actual final location. Do not turn all end matter into Acknowledgements or invent recipients.
  Portal requirements are separate observed sources; resolve conflicts explicitly for the same current
  journal/article/stage, never reuse old rules. Use journal.py deliver for the editable
  journal-name/Shanghai-preparation-date author working copy. Working attachment formats have
  a separate inventory. Return author changes through the managed source/layout revision.
- At S17/S22/S23 complete the executor's own medical/content/visual acceptance before delivery.
  Read all actual main/supplement materials without backstage context, then verify their meaning
  against sources. Quantity ranges are advisory; source identity/support and explicit journal
  limits are mandatory. Style comparators use the public cache, not changes to accepted science.
- S24 presents actual uploads for author edits and explicit final-review request. Freeze those
  files; S25 uses exactly one independent read-only reader/editor/compliance reviewer with the
  current official instructions. Missing review stays pending. An unchanged freeze is not
  repeatedly audited. Immutable releases contain actual uploads only, not caches/evidence.
- User revisions remain inside a persisted tools/rework.py batch with verbatim requests and
  acceptance criteria. Collect feedback before sealing; a complete apply-now request may seal.
  Stay at the current S12/S17/S19/S24 checkpoint, call affected owner rules in place, update the earliest real source, and
  rebuild only true dependants. Never reset stages or use wf loop for local revisions. Extend
  newly discovered dependencies within the batch and distinguish inspected unchanged sources.
  Close only after actual scoped checks on final files; reuse only hash/rule/config-matched
  evidence and genuine unchanged optional author adjudications. New evidence/errors stay open.
  Use `rework.py preflight` for the bounded read-only impact/current-evidence view and
  `finish --completion <JSON>` to run needed checks, explicitly resolve items and close in
  fail-fast order. Actual medical/visual judgments remain executor work, never generated PASS.
  Fresh equivalent reference proof is renewable evidence; changed identity/content is not.
  Author-edited DOCX uses `manuscript/author_revision.py inspect` before any import;
  only proven source-equivalent layout can be adopted, then actual journal/page QA remains.
- Proven meaning-preserving presentation amendments preserve approval lineage without another
  confirmation/audit. Equal digits alone do not prove equal science. A real scientific correction
  needs affected owner work, renewed S19 review, explicit approval and freeze, then scoped S24
  consumer updates instead of replaying S20-S23. Preserve unrelated author edits and prior releases.
  Word-only layout repair requires the visible-text baseline. Never detach-patch final narrative.
- Freeze the S06 analysis/story and test cheap S07 prototypes before production. Repeated
  supplemental layouts may share a source-bound template prototype; each actual final display
  still receives medical and visual reading. Reuse the original concrete display findings
  across acceptance checkpoints when bytes, result sources and clinical meaning match. At S23 derive
  portal fields/counts from final Word and unified author facts. Use actual source/build
  dependencies, bounded handoffs, exact UTF-8 author-text files and isolated figure jobs.
  IO pending is not PASS. After two full builds diagnose cascades and correct incrementally;
  do not omit necessary evidence, outputs or visual QA to save tokens.

Ask one concise question only when a missing choice, source or authorization materially
changes the science, target, private-data handling or external action. Otherwise finish the
authorized unblocked work. Distinguish generated, content-accepted, visually-accepted and submitted.
Read the actual completion/revision/audit status before handoff. Keep study-specific names,
definitions, paths and scientific choices in the project; do not add them to global defaults.
