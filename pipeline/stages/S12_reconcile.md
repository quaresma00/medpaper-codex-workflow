# S12 - Reconcile artifacts and review Original-article viability before Abstract

GO permits further writing only. Use question_readings from reference/scientific-completeness.md after unaided reading. Review tools/manuscript/maturity.py --literature for unresolved evidence before narrative investment.

Before delegation, check reporting_completeness (tools/manuscript/maturity.py --early).
Have the same independent reviewer reconstruct each key comparison, population, denominator,
weighting, precision and inference from the actual displays and text. Identify hidden null results
and conflicting evidence. Repair only affected sources before the Abstract.

Tables and figures are already final enough to support Results: S10 tables -> S11 figures ->
S09 Results. This checkpoint reconciles actual outputs and obtains the early independent
scientific judgment, before Introduction/Discussion/Abstract and expensive full assembly.
Use `reference/early-scientific-review.md`; no new workflow stage or review ZIP is created.

## Reconcile the real sources

1. Read actual Methods, Results, each workbook and real main/supplement figure previews.
   Verify populations, denominators, groups, effect measures, interval meaning, panel mapping,
   labels and captions against executed analysis. Mechanical value checks do not prove meaning.
2. Correct the earliest source. Invoke affected S05/S08/S09/S10/S11 rules in a scoped correction
   at S12; rebuild only real consumers. Do not use `wf loop`, reset stages, generate future
   sections early or independently alter several surface numbers. Never delete an otherwise
   necessary sentence just to hide a mismatch.
3. Write `07_manuscript/reconciliation.md` with checked display locations and actual
   discrepancies/corrections. Generation or QC receipts do not replace looking at the files.

## Independent science review before further writing

Finish reconciliation.md first. If sources changed or the pending reply is truncated, inspect
`tools/early_review.py status`. Preserve all files. Use `restart --executor-id <actual-id>
--why "<reason>"` only after fixing input problems and obtain a fresh independent report.

Run `tools/early_review.py start --executor-id <actual-id>`. Delegate exactly one separate
read-only subagent using the returned actual files and report destination. It reads protocol/
Methods, executed code/results, tables, rendered figures and recent full-text comparators;
neither Abstract nor a complete paper is needed. Do not substitute a simulated self-review.
Give the reviewer only `reader_task.displays` for the unaided reading first. Then provide
the remaining frozen sources to the same reviewer. Use the first-reading procedure in
`reference/medical-reader-presentation.md` to verify every main display against real
eligibility, denominators, uncertainty and estimates and challenge the planned display
coverage against the closest paper. Keep this within the same S12 report.

Attach its complete report with `tools/early_review.py attach --report <actual-report>`.
It judges `original_article` with GO/REVISE/NO_GO and the marginal value of more analysis.
Show its practical opinion and exact report path to the author promptly.

- GO permits writing after any located ordinary presentation findings are resolved; it means
  plausible publication, not promised acceptance. A genuine scientific GO can include a label
  explanation/wording fix marked non-scientific by the independent reviewer. Close the actual
  scoped correction and use `early_review.py resolve --revision-round Rxxx` with its finding
  resolutions and any necessary hash-bound meaning review; preserve the original report.
- REVISE: report exact barriers, fix true sources in scope and obtain actual focused
  scientific revalidation where material inputs changed.
- NO_GO or no useful analytical route: tell the author now. Explain whether validity,
  Original-article scope or publication fit is the barrier, stop unproductive expansion,
  and wait for a pivot/stop decision. Do not hide this until a full paper is drafted.

Unchanged versions reuse the real review. Complete declared result provenance narrows new
review dependencies to approved results, actual producers and their declared helpers/inputs;
missing declarations and historical records retain their conservative original scope. Unrelated
experiments are not an automatic repeat audit. Scientific changes still require a real focused
independent reading. S18 later reads the complete medical argument and expression; it does not
repeat this science audit without new evidence.

## Outputs and close

- `07_manuscript/reconciliation.md`
- `.wf/early_review.json` and the designated independent report (backstage controls)

Use `tools/wf.py check` to diagnose a failure; `wf advance` runs the gates when ready.
Source/provenance failures, a non-GO verdict and unresolved objective presentation findings
stay blocking. Advance after the current sources support GO and scoped corrections are closed,
without replaying the completed stage tail or repeating a just-passed check unconditionally.
