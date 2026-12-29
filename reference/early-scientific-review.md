# Independent scientific reading before Abstract

Use at S12, after actual tables/figures and Results, before further manuscript writing. This
adds no stage and creates no external-review ZIP. The review's purpose is to avoid spending
on a complete paper when the design, findings or displays cannot support the intended SCIE
Original article. Legitimate low-impact/Q3/Q4 journals are acceptable; acceptance is uncertain.

## Prepare, actually delegate, preserve the real reply

Complete the real comparison and save 07_manuscript/reconciliation.md before start.
On an interrupted pending review, status separates added, removed and modified review
inputs from other protected files. Restore missing required inputs from actual sources.
Never hide a file to pass a check. Resume unchanged work. For genuine drift or a truncated, invalid pending report run
`tools/early_review.py restart --executor-id <current-id> --why "<what changed>"`.
It retains the stale report and issues a different review ID. Inside a scoped correction
use `tools/rework.py refresh` for the new destination before producing the next report.
Only reuse a focused reading when prior independent evidence and unchanged scope support
it. Attached reports follow the existing correction or reconsideration routes.

```powershell
.\.venv\Scripts\python.exe tools/early_review.py start --executor-id <actual-current-executor-id>
```

Use returned `reviewed_artifacts` paths/hashes and `report_destination`. Exactly one separate
read-only subagent receives the actual protocol, Methods, executed analysis code and result
JSONs, Results, real table/figure files, legends and recent comparator evidence. Do not pass
only the executor's interpretation of those materials. Do not require Abstract/full manuscript
or expose patient records unnecessarily. No input may change while it reads. Its only write
is the designated report under `.wf/review_inbox/`. If it cannot write, persist its complete
returned report verbatim there. A reviewer identity in JSON records real delegation; it cannot
prove a tool call or replace actual independence. Never invent a successful review.

For starts returning `reader_task`, open the main displays first and then the remaining
frozen inputs as described under “One independent reader, two perspectives” in
`reference/medical-reader-presentation.md`. Include the specified `reader_first` and
applicable `plan_challenge` in the same review JSON. Use the existing findings inventory
for misleading labels, hidden denominators or substantive omissions.

New records name their dependency contract in `input_schema`. When approved result sources
and bundled producer receipts declare complete provenance, the handoff follows those results,
their actual producer scripts, declared helpers/configuration and upstream results. Unused
exploratory scripts do not by themselves commission another scientific review. Missing source
declarations conservatively retain the directory-wide contract; existing records keep their
original contract. Do not erase or relabel an existing review to narrow its scope. Patient-level
data are not added to the review reading list: their real acquisition/replay checks still run
under the existing data rules, and result receipts/acquisition evidence remain bound.

Required prose sections are `Methods and validity`, `Results and uncertainty`, `Figures and
tables`, `Original article suitability`, `Further analysis value`, `Required revisions`.
Ask whether the data/model/clinical question support the claims, uncertainty is honest,
necessary comparisons/validation/selection are present, and the actual display story is as
complete as recent close Original articles. Do not manufacture RCT registration, prospective
claims, unavailable analyses or obligatory reporting forms for retrospective database work.
Assess whether extra analysis is likely to change the scientific or publication decision;
explicitly distinguish a correctable issue from an irreparable barrier or a likely research note.

In one fenced JSON object retain `early_review_version:1`, exact `review_id`, exact
`reviewed_artifacts`, `reviewer:{role:independent_subagent,agent_id:<actual-id>}`,
`article_type:original_article`, `verdict:GO|REVISE|NO_GO`, and
`marginal_analysis_value:material|low|none`. Inventory every actionable observation using the
existing `[finding:ID]`, `findings`, `finding_inventory_complete:true` and `section_verdicts`
format (section, actual locator, issue text, category and affects_science). No invented PASS.
Distinguish the scientific verdict from ordinary presentation corrections. A scientifically
supported paper can receive GO with located `objective` findings explicitly marked
`affects_science:false` (for example, an unexplained existing legend label). Those findings
still block further writing until genuinely corrected. Numbers, grouping, conclusion strength
and any finding affecting science cannot accompany GO, even if someone marks them cosmetic.

```powershell
.\.venv\Scripts\python.exe tools/early_review.py attach --report <actual-complete-report.md>
.\.venv\Scripts\python.exe tools/early_review.py check
```

## What happens to its opinion

Show the author the verdict, main reasons and actual report path immediately. A GO with its
ordinary presentation findings resolved supports writing; it does not mean journal acceptance.
REVISE blocks expansion until true-source fixes
and actual necessary independent revalidation. NO_GO, inability to support an Original article,
or a remaining route with negligible decision value calls for a candid author pivot/stop
discussion now. Do not keep adding analyses solely to consume a workflow stage or avoid a stop.

Use one scoped correction batch at S12. Resolve only the identified scientific/method/text/
display sources and their real consumers; do not reset a stage or generate Introduction,
Discussion, Abstract, Word or submission files as part of this repair. After material scientific
changes, `start` prepares the changed inputs and the next designated report. Supply the concise
delta plus unchanged context to a real reviewer; focus revalidation on what actually changed.
If inputs and actual report are unchanged, `start` reuses the existing record rather than
commissioning another agent. Container timestamp changes alone are not a scientific change;
proven presentation amendments can use the existing meaning-preserving dependency path.

For an unchanged scientific GO, close an ordinary label/legend/wording correction through
the usual scoped `rework.py` batch first. Then use the completed round to resolve the reading
inputs without requesting a new independent report:

```powershell
.\.venv\Scripts\python.exe tools/early_review.py resolve --revision-round R001 --resolution <actual-resolution.json>
```

The resolution JSON contains `findings`, keyed by the report's still-pending objective IDs.
Each entry supplies `status:"fixed"`, a concrete `reason`, and actual corrected `files`.
It may also supply the existing `meaning_review` object (or use the one already saved with
the completed rework round): exact `files` and `baseline` hash mappings, verdict
`UNCHANGED_SCIENCE`, and concrete readings of `population_comparison`, `endpoints_time_units`,
`direction_negation_uncertainty`, `methods_claims` and `rendered_displays`. This is a record
of actual executor reading, not a generated waiver. Pure content-equivalent formatting does
not need another semantic description. The tool requires the real closed checks and changed
file receipts, preserves the independent report, and retains each corrected version's lineage.
With no pending objective findings, `--resolution` can be omitted if the closed rework already
contains any necessary meaning review. Subsequent ordinary corrections can use the same path.

Changed scientific dependencies, numbers, negation/design claims or unproven clinical meaning
still require true-source work and independent delta reading. A changed workbook's cell values,
units or formats do not become a proven cosmetic edit merely because the count of digits agrees.
`resolve` never upgrades REVISE/NO_GO, supplies a missing independent review, or weakens a legacy
review contract. If the reviewer intended only presentation work but issued REVISE, obtain its
genuine corrected opinion through reconsideration rather than reinterpret it yourself.

If an actual reviewer misread an already-present definition/result, use
`early_review.py start --reconsider --why "<specific disputed reading or clarification>"`
with the actual executor ID. This explicitly prepares a new independent opinion on the same
scientific inputs; it does not grant GO. The previous complete report/hash remains protected,
the new report is separately attached, and ordinary unchanged calls still reuse the old one.
Changed science uses the normal scoped correction/delta review, not this reconsideration route.

S18 later reads the complete medical argument, prose, citations, limitations and final display
comprehension. It reuses the early scientific opinion and tests whether writing overstates it.
Reopen scientific review only for material new evidence or changed scientific inputs. The S19
author confirmation and S25 journal/reader/editor review keep their own existing purposes.
