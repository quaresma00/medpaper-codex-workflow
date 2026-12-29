# Source-bound reported findings

For v1.38 see [scientific-completeness.md](scientific-completeness.md) before S05 export and both S06 decisions. Export real between-group comparisons with `kind: "contrast"` next to `context` and `values`.

Use at S05/S06 when exporting results, S09/S10/S17 when reporting them, and for affected
revisions. This is backstage provenance, not a table or paragraph for the submitted paper.
Never fabricate data or manually edit result JSON to make a claim pass. Correct and execute
the analysis producer. Do not add analyses solely to populate metadata.

## One fact, one scientific context

Executed analysis JSON exports a small object for each reportable finding. Its `context`
contains `outcome`, `population`, `comparison`, `model`, `timepoint`, `unit`, `denominator`.
Use exact reader-facing outcome wording and explicit reasons where a dimension does not apply.
Its `values` contains named numerical results (for example `estimate`, `ci_low`, `ci_high`,
`p_value`, `n`). P values use `p`, `p_value`, `pvalue`, `adjusted_p` or `q_value` as keys.
Do not put unrelated cohorts/outcomes into one fact to borrow each other's values.

Before the S06 writing freeze, extend the existing `01_protocol/study_facts.json`:

```json
{
  "numeric_facts": {
    "mortality_primary": {
      "source": "03_analysis/results/primary.json",
      "pointer": "/reported/mortality_primary",
      "context": {
        "outcome": "all-cause mortality",
        "population": "protocol-defined eligible cohort",
        "comparison": "exposed versus unexposed",
        "model": "prespecified adjusted model",
        "timepoint": "protocol-defined follow-up",
        "unit": "hazard ratio",
        "denominator": "eligible participants with observed follow-up"
      }
    }
  }
}
```

This is a schema example, not study evidence. Preserve the existing clinical-story fields.
The context must exactly match the actual result object's context. `readiness.py facts`
resolves JSON pointers and prints only these small facts, not the full dataset/result library.
The result object's values, not a duplicated hand-entered value in this catalog, are authoritative.

## Bind the reported text/cells

At S09 create `07_manuscript/claim_bindings.json` with `schema_version: 1` and `claims: []`.
Each reported numeric finding in Results and Abstract needs an entry with:

- `path`: project-relative manuscript path.
- `text`: the exact short finding sentence/clause, including its actual outcome label.
- `fact_ids`: only the relevant identifiers in `numeric_facts`.

### Current prose context, not merely matching digits

For new projects pinned to 1.26+ (or an older binding explicitly opting in), add
`context_evidence` keyed by the claim's own fact IDs. `readiness.py facts` now returns
each resolved finding's `fingerprint`; `wfcore.claims.fingerprint(exact_claim_text)` computes
the clause fingerprint. These identities bind the actual source/pointer/context/values and
exact current sentence. Do not derive them from guessed manuscript values or edit a source
result to match the prose. Unrelated findings or export whitespace do not expire this proof.

Each fact entry contains `fact_fingerprint`, `claim_fingerprint` and `observations` for
applicable `population`, `comparison`, `model`, `timepoint`. Source-explained N/A is allowed;
an unknown or an unsupported waiver is not N/A. This is backstage attribution: the paper
does not repeat all context dimensions or expose these metadata fields.

- A common observation is simply an exact phrase in the finding sentence. It must align
  with the actual source context value or the existing clinical display dictionary's label.
  Word boundaries distinguish `adjusted model` from `unadjusted model`.
- Inherited context uses `{mode: "literal", scope: "section", quote: "<actual short passage>"}`.
  The source-aligned passage must occur before/in the claim in that same Abstract or Results
  section. An abstract's population cannot silently certify a different main Results cohort.
- Nonliteral wording uses `{mode: "read_back", reviewer: "executor", scope: "claim" or
  "section", quote, interpretation, reason}`. Record what the actual words mean and why the
  selected executed finding supports that interpretation (at least 30/60 characters respectively).
  This is a real executor observation, not an independent verdict, copied source value or
  `judgement: pass`. State `mode: "pending"`/`"needs_review"` when unresolved; it blocks until
  the existing executor/author judgement is completed, without adding another reviewer/stage.

Mechanically distinct alternative contexts already present in the result catalog are flagged
when attributed to the wrong finding. Broad/shorthand terms still need appropriate read-back;
neither a lexical match nor a metadata object proves clinical meaning. S18/S25 continue to
read the actual populations, contrasts, models and time windows against the sources.
Update only affected observations after a real sentence/finding change. Assembly and initial
journal copying preserve valid evidence; current-section anchors must still match after
reorganisation. Older pinned projects remain historical until explicit migration or opt-in;
this addition does not rewind completed stages or rerun analysis.

Write the natural medical paragraph first. Never insert every metadata dimension into each
sentence merely to satisfy literal matching. Generate the binding JSON and fingerprints in
the deterministic source/build code using the existing `readiness.py facts` output; do not
hand-copy large metadata objects through chat. Reuse genuine applicable context and record
only unresolved nonliteral meaning as an actual executor observation. This does not license
automatic refresh of an old read-back after its sentence or finding has changed.

Repeated text needs per-occurrence binding: use `section: ["Results", "<actual subsection>"]`
and, only if still ambiguous inside that scope, a 1-based `occurrence`. Missing/ambiguous
locations fail instead of letting one entry cover every identical sentence. Assembly keeps
separate Abstract/Results bindings. Inherited context comes from the current subsection and
its ancestor introductions, never a sibling subgroup's paragraph; a later Validation section
cannot borrow Discovery context. If changed headings make a locator stale, repair only that
binding and its actual context observations. No new scientific analysis is implied.

### Which number belongs to which finding

From engine pin 1.39 each printed value in Results, Abstract and quantitative table cells
must resolve to one executed fact and field. The same resolution determines which findings
are actually visible to a reader. Use precise names in the source, such as `n`, `estimate`,
`ci_low`, `ci_high`, `p_value`, `median`, `q1` and `q3`. The checker reads the local
group, comparison, time, outcome, model, unit and denominator, including an ordered
“respectively” list and the immediately preceding sentence in the same scope. In a
worksheet it follows the physical row, column and merged headings. A refreshed text
fingerprint cannot correct a number assigned to the wrong group or interval endpoint.

Unambiguous values need no extra entry. Read any unresolved occurrences against the
source fields and the actual reader-facing clause. Prefer a natural short clarification
where the reader would also have to guess. For a genuinely clear but mechanically
ambiguous occurrence, add `value_bindings` **inside that claim**. For example, in
“Admissions in the two groups numbered 43 and 21.” the first value could be located as
`{"occurrence":1,"fact_id":"first_group","field":"n","quote":"numbered 43"}`.
Use the diagnostic's 1-based numeric occurrence in the clause or cell, counting the point,
each bound and a P threshold separately. Exclude confidence levels, display numbers and
literal source time labels. Each quote must occur once, enclose the selected number and
stay within its own finding. Bind all unresolved occurrences. A local binding cannot
reverse a visible ordering, override an incompatible field or substitute for checking
meaning. Recheck the affected clause after editing. An older pin opts into this check for
an individual claim only by supplying `value_bindings`.

Do not bind a whole section or use all facts as a global whitelist. The guard verifies signed
numbers, rounded values and P thresholds against the claim's own facts. Common CI confidence
levels and figure/table labels are not findings; small numbers and P values are not exempt.
For Methods design constants recorded during analysis, use the typed entry in
`quality-before-writing.md`. Never add a finding to an allowance or hand-edit results.

**Late documentation of an already executed formula.** During a scoped manuscript
revision, leave analysis outputs and their permissions untouched. Add one entry per
constant to the top-level `method_constants` array of `07_manuscript/claim_bindings.json`.
Preserve the other bindings. Each entry contains the following fields.

- `path` identifies `07_manuscript/methods.md` or `07_manuscript/supplementary_methods.md`.
  `text` is the exact, unique complete paragraph. `value` is the exact numeric string
  occurring once there. Bind each coefficient separately.
- `source_path` points to the original document under `00_input/`, `01_protocol/` or
  `06_refs/`. Record its `source_sha256`, a page, table or section in `locator`, and
  a verbatim `excerpt` including the value. Use the actual published source. A
  transcription created to satisfy the check is invalid.
- `script` is the executed producer or a declared code dependency. `code` quotes the
  actual formula including the coefficient. `result` and `result_sha256` identify the
  existing result with a matching retained replay. Never backfill a missing execution.

Only unchanged Methods paragraphs inherit this evidence in a combined or journal
manuscript. The check verifies text, numbers and file identities. The scientific reader
must compare the equation, variables, conversion direction and units against the original
document and executed code. A genuine rule, input or calculation change requires
scientific revision and replay of the affected producers, results and dependent displays
and prose. Rebinding the old evidence cannot approve that change.

At S10 the table builder appends cell bindings to the same file: `path`, `sheet`, `cell`,
`text` (exact string value returned by the workbook reader), `fact_ids`, and `label_cells`
(actual worksheet cells identifying the outcome). Keep the statistical result and the cell
binding in the same deterministic build path. Never alter a table to match a guessed result.

For v1.26-pinned tables, a reported count percentage must carry `proportions` evidence,
not merely a value present somewhere in its fact. Each entry identifies `fact_id`, the actual
`numerator_key`, `denominator_key`, and exact displayed `reported` percentage. The executed
fact supplies `percentage_basis` (population/available-case rule, unit and time). The check
recomputes the displayed proportion with its actual precision. Both `64.2%` and the ordinary
`n (%)` column's `102 (64.2)` are covered; no percentage sign in the cell is needed for the
latter. Update this binding alongside the existing deterministic table build, not a second file.
Missing/invalid denominators block; counts, N/A and a CI confidence level do not require a
fictitious ratio. Existing pinned tables are preserved; an explicit proportion entry is always
validated, including in older projects. New/changed percentage cells should use this evidence.

For a weighted percentage alongside an observed count, export `unweighted_n` and the
actual weighted numerator, weighted denominator and percentage separately. Bind the
percentage to those weighted fields. An explicit printed fraction must match its own
source numerator and denominator. Repeated equal percentages in different groups still
need their respective bases. Percentage confidence limits bind to their lower and upper
fields and do not require additional fictitious count ratios.

A percentage-valued continuous measurement or percentage-point difference is not a patient
count proportion. Its executed context may identify `percentage_kind: "measurement"` or
`"percentage_point_difference"`, the actual percentage unit, and a substantive `percentage_basis`.
That source-supported distinction avoids inventing numerator/denominator counts; ordinary
source/value and medical interpretation checks still apply. A claim-side exemption cannot
replace the source type. Weighted, relative-change and probability results retain their real
basis and statistical method; this check does not establish that the analysis is valid.

At S17 bind Abstract claims. `assemble.py` carries matching Abstract/Results bindings into
the assembled manuscript without inserting markers, identifiers or internal prose into it.
Initial journal-workspace creation derives `integration/claim_bindings.json`; journal edits
update only affected text bindings there. Bindings are not submission uploads or S19 ZIP items.

The guard checks source identity, exact context, outcome labels and numerical correspondence.
It cannot prove clinical interpretation, automatically understand every synonym, or establish
that the original analysis is scientifically valid. S18/S25 still check outcome, comparison,
model, timepoint, denominator, units, uncertainty and interpretation against the resolved facts.
Prefer natural medical wording; use the same accurate outcome name consistently rather than
adding technical IDs to prose to satisfy the checker.

## Existing projects

Missing bindings fail with an actionable message; they are not silently bypassed. Reconstruct
them from actual executed results, never from manuscript numbers. Keep the review checkpoint
and use scoped source updates. If an already-frozen scientific source must change, obtain the
normal renewed S19 approval; do not silently rewrite a frozen master or restart the stage tail.

For source-scoped labels, early physical production assumptions, all-observation review
closure, percentage denominator-basis checks and safe trial routing, also use
`reference/structural-quality.md`. Existing completed stages/evidence remain historical;
new scoped work does not imply a complete analysis or manuscript rebuild.


