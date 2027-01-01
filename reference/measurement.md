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

## Reading the comparison in 1.42 and later

Read the complete science manuscript once at S17. Use the same measurements at S19
unless an input changed. The two entries in `advisories` distinguish the 45-source library
search prompt from the 45–60 distinct body-citation prompt. Compare current prose,
citations and displays with the sealed full-length original studies. A quantity alone
cannot establish the adequacy of a draft.

- For each metric, `comparison` shows the actual value, contributing studies in
  `by_study`, valid count, exclusions and available range. Five or more comparable values
  support an inclusive interpolated lower quartile. Examine a value below Q1 and give
  priority to one below the observed minimum. With two to four, inspect each paper and
  investigate values below their minimum. With fewer, determine whether the evidence is
  sparse or the extraction was incomplete. If over half are missing, investigate missing
  values and possible bias first. Blank or unmeasurable items stay unknown.
- `signals` groups these checks under `prose`, `references` and `displays`. For
  `joint_review`, check for a shared clinical omission across the affected dimensions.
  Repair missing evidence first. Give the independent reader the outstanding comparisons
  after their initial unaided reading. Retaining a difference requires their assessment.
- Separate design and context figures from main result figures using each item's
  `display_purpose` in the plan and the comparator inventory. An unknown purpose leaves
  the comparator's result count unknown. `result_formats` summarizes the main result
  figures' declared archetypes. When none, one or unknown, check that readers can
  actually make all important comparisons. The S07 `adaptation.displays.question_map`
  determines how many different questions have at least one assigned result display.
  A single finding split across four figures remains one question. Verify that the
  resulting displays actually communicate it. A simple, informative table may suffice.

## Where automatic counts stop

The report measures JATS body paragraphs and follows bibliography links. In 1.42,
article-owned nested reference lists are counted once per reference ID. Conflicting
identities, unresolved links and unaligned sections stay visible for review. Keep
supplements, examples and nested articles out of the comparison.

For an unheaded lead before Methods, read the source at every
`introduction_candidates` locator. Add the registered article's `sha256` and
`intro_review` to `07_manuscript/claim_bindings.json` under
`comparator_measurements[citekey]`. Each entry needs the reported locator
(such as `body/p[1]`), an exact `quote`, `reason` and `role` of `introduction` or
`exclude`. Only confirmed introduction paragraphs enter the count after all candidates
have been read. For other unresolved readings, use `fields` keyed by the individual
metric (for example `citations.methods`). Supply `value`, `locator` as a unique
XML path inside this article, `quote`, `reason`, `method` and, for prose, the same
`count_unit` and `medpaper_unicode_v2` estimator. An observed value cannot be overwritten.
Check the actual source for scope and meaning. Distinct body citations require their
own evidence when a section has unresolved links. Adding section counts overstates
the union if a source appears more than once.

For PDF or HTML, comparable measurements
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
