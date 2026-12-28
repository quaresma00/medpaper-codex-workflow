# Measuring the assembled manuscript

For projects pinned to 1.38 or later, draft against the clinical question and its evidence.
At S17 assemble the current science manuscript, then run
`tools/manuscript/benchmark.py metrics`. Before assembly this command defers measurements.
Keep the scientific benchmark sealed. `metrics --comparator KEY` reads a registered JATS
article. For an older assembled project use `metrics --reassess` for a read-only comparison
under current counting rules. This command changes neither decisions nor the engine pin.

## Reading the report

- `words` counts narrative prose with the local MedPaper Unicode estimator.
  `body_word_total` sums Introduction, Methods, Results and Discussion **within one paper**
  before computing the sample median. Missing or unaligned sections leave this total unknown.
  Headings, abstract, tables, legends, bibliography and recognized citation markers are
  excluded. Decimal and comma-grouped numbers each count once. Numerical intervals have
  two endpoints. CJK characters count individually alongside other tokens.
- The four section citation fields count distinct sources. `main_reference_total` is their
  union. `main_total` measures the main bibliography, using distinct citekeys for the
  Markdown source and bibliography paragraphs for the final Word file. `reference_counts`
  separates shared and section-exclusive citations, legends, other main additions,
  Supplementary Methods and detectable citekeys in planned supplementary worksheet cells.
  An unreadable worksheet leaves its contribution unknown. Check images, rendered numeric
  references and attachments without citation keys directly.
- `displays` separates unique planned IDs, existing format files, verified worksheet names
  and declared panel labels. Only inspected comparator figures can have observed panel
  counts. Keep unavailable attachments unknown. Enter zero only for verified absence.
- Read `comparison` for the available sample, excluded measurements, range and median.
  Only comparable pairs or larger samples yield differences. Fewer than five examples
  warrant particular caution. Review each `attention` signal against the real comparator,
  relevant findings and current passages. A signal cannot establish an omission or justify
  padding. Give the evidence for retaining or revising the text in the existing S17 review.

## Where automatic counts stop

The report measures JATS body paragraphs and follows bibliography links. Check unresolved
markers and nonstandard structures in the original. For PDF or HTML, comparable measurements
belong in `07_manuscript/claim_bindings.json` under `comparator_measurements[citekey]`.
Record the registered `sha256`, `locator`, exact `quote`, `method`, `count_unit`, and observed
`words` and `citations` by lowercase body section. Include `main_total` and
`main_reference_total` only when verifiable. Use `null` for unknowns. Only use
`medpaper_unicode_v2` when counting equivalent extracted prose with
`wfcore.submission.word_count` and its `count_unit` function. Other counting methods or
units remain outside the word comparison. If no equivalent measure is reliable, explain why
in the existing executor report under `measurement_limitations[citekey]`, including a verbatim
locator from that comparator's evidence. The reader verifies extraction and scope.

For journal adaptation run `metrics --layer journal` at S22 and add `--final` at S23.
Check `differences` against actual uploads. For submission fields use
`tools/manuscript/submission_fields.py` with the journal's required section scope. These
are local estimates. Verify the actual journal portal or native Word result separately
when required by the guide.
