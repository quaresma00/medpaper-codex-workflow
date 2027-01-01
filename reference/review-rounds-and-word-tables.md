# Independent review rounds and native Word tables

v1.13: first review and changed science use these rounds. Proven post-approval presentation
changes follow `content-aware-amendments.md`: no new review round or re-confirmation, but
actual scoped checks/visual QA and an explicit presentation delta.

Codex uses the available native subagent tool, explicit project paths, scoped revisions
and build receipts. A reviewer is an actual separate invocation with a frozen input set.
A role name in prose or a configuration file never counts as an independent review.

## One round, one report to the user, one question

New v1.19 package rounds also require substantive `Medical presentation` in the existing
independent report. Read actual main/supplement files, not only compliance fields or sources.
Each finding may stay in its real headed section (for example `Scientific validity`) with
its matching prose marker and section verdict; do not misclassify it as readability to make
the tool accept it. A JSON/code block cannot substitute for actual reviewer prose. The final
audit's actual `Verdict` must be PASS; a state decision cannot turn REVISE into PASS.

S18 starts manuscript M001, delegates once and attaches the genuine report before edits.
S19 applies safe findings at their source, validates true dependants, records corrections
and unadopted reasons, closes, reports once and asks whether another round is needed.
For new v1.29 projects S24 instead uses executor QA plus an author package checkpoint; no
independent pre-review is mandatory there. The author-only record cannot attach/claim an
independent report, must pass current medical/visual/measurement/content checks, and cannot
waive objective defects. S25 independently reads the exact freeze after author confirmation.
An explicitly requested extra P pre-review uses `start --scope package --independent` and
the genuine report mechanics below. Existing pinned independent P rounds keep those rules.
Only the explicit user no-further-review
answer records approval for the current round; new acceptance requires exactly 我确认这一版.
No review ZIP is generated or required. Installation/distribution ZIPs are unrelated.

Use `review_round.py start|attach|close|decide|status --scope manuscript|package`.
Use `--delta` on a requested later round. Added/deleted inputs and dependency closure are
tracked; uncertain dependency parsing widens to full reading, not silently skipped checks.
The complete current paper remains available to the reviewer. For material scientific fixes,
obtain actual independent revalidation of current inputs and attach with `--revalidation`;
preserve the original report. Cosmetic changes need current local QA, not invented re-review.
If sources drift during reading, recover the actual unchanged version or explicitly restart
the failed review with `review_round.py restart --scope <scope> --why <specific-reason>`;
the abandoned round/report remains as history. Never relabel old evidence with new hashes.

The main executor may reject a preference with a concrete scientific/journal rationale.
It cannot waive objective errors, fabricate evidence, guess author facts or approve itself.
Codex read-only instructions are not an OS sandbox: verify input versions before and after
review and protect scientific freezes/releases separately. All user feedback stays in
`rework.py` scoped revisions; review rounds do not rewind stage history.

Existing legacy review archives/freezes remain verifiable. New freezes bind the actual
approved round and its immutable report, not a shared history file that later package rounds
would change. Do not delete user archives or require analysis replay solely for an upgrade.

## Manuscript handoff from v1.42

Run `review_round.py start --scope manuscript --executor-id <actual-executor> --json`
at S18. The same identity option applies to a justified restart. Hand the independent
reader the actual displays and captions first. Release the comparison and assessment
tasks after the initial reading. Use the returned `round`, `reviewed_artifacts` and
`report_destination` for the current request. Keep protected manuscript inputs unchanged.
The reviewer may write the actual report to the designated inbox or supply the Markdown
response for ingestion. Only the tool publishes the accepted report in the manuscript folder.

With `--json`, every command returns one UTF-8 JSON object on standard output. Read
`ok` and the process exit code. Successful `status` returns `round` and `record`.
Errors return `ok=false`, `error.code` and `error.message` with a nonzero exit.
Human status text is separate on stderr. If a caller loses a response, run
`review_round.py status --scope manuscript --json` before retrying a state-changing action.

For new manuscript rounds, account for all ten S18 headings in `section_verdicts`.
Set each to `findings_listed` or `no_actionable_findings` according to the actual inventory.
In `Critical barriers` and `Required revisions`, place each mandatory item on its own line
with a unique `[finding:ID]` followed by the exact issue text. Write `None.` when empty.
Every other actionable observation also needs its own marker, once in its actual section.
Match each marker to one entry in `findings` with `id`, `section`, `text`, `category`,
`affects_science`, the reviewed project-relative `file` and an exact within-file `locator`.
Keep the original identities during revalidation. A new problem gets a new ID.

At S19 close the real correction batch before supplying `--resolutions <file>`.
Map each corrected ID to `status=fixed`, its original `locator`, a concrete `reason` explaining
the change, verification and remaining limitation, the `revision_round` identifier, the
actual substantive passed `check` name and `files` that changed. A corrected source section
can be listed when it feeds the rebuilt reviewed file. The reviewed output must have
changed since that finding and match the validated version. Record all changed review
inputs with `--change`. Only genuine non-scientific preferences may be kept with a reason.
If an issue recurs, a check predating its reappearance cannot close it. The executor still
reads the corrected passage, figure or table at the recorded location before handoff.

## Native Word tables only when required for the selected journal

Scientific XLSX remains the source; do not paste screenshots or convert pipe tables via
Pandoc. Supply a project-local JSON, usually in `08_submission/integration/`:

```json
{"tables": [{"id": "Table 1", "file": "04_tables/main/Table1.xlsx",
             "sheet": "Table1", "header_start": 2, "header_end": 2,
             "body_end": 20, "orientation": "auto"}]}
```

Use actual sheet names/ranges, not these example row numbers. `body_end` can be omitted only
when one unambiguous fully ruled last-body row exists. Captions default to cell A1; optional
`caption` overrides in the journal layer. Titles and notes remain outside the Word grid.
Merged headers are preserved, repeat across pages, and cannot cross header/body boundaries.
No numeric cells or extra sheets are silently ignored: each intended sheet is declared;
ambiguous data/footnote boundaries fail for explicit resolution. Formula sources require
real calculated values; never publish an unexecuted formula as a clinical result. For numeric
XLSX display formats such as percentages, decimals and dates, provide explicit approved
display text (as the standard medical table writer does). Conversion refuses ambiguous raw
storage values rather than silently turning 12% into 0.12 or changing decimal precision.

Pass `--tables-json <path>` to `build_docx.py build` with the actual journal Markdown entry
and appropriate `--kind manuscript|tables`. All sheet sources/specs and conversion code are
recorded as real build dependencies. Declare the same `source_files` in upload manifest.
Submit supplementary tables as one Excel workbook with one sheet per table. Only a
current requirement excluding Excel warrants a conversion. Keep Methods as prose.

Explicit cell-level top/bottom borders produce 1.5/0.75/1.5 pt rules, no verticals or internal
grid. Each table starts its own next-page section. `auto` uses column count/estimated width;
`portrait` or `landscape` overrides follow actual journal requirements. No auto-shrinking
font to force a wide table onto a portrait page. Native table audits check the actual OOXML,
and final Word rendering checks wrapping, split headers, note placement and legibility.
Mixed orientations survive final cleanup; shared PAGE footers do not restart numbering.
The final table ends in its own orientation without an added blank portrait page; if adding
subsequent narrative, start a portrait section first. Journal-sourced page-number rules
override the default continuous footer via `docx_style.json.page_numbers`.
Numeric bibliography leads default to one ordinary space, not TAB or hanging indentation;
an actual journal rule may set `reference_separator: "tab"`. Punctuation/citation identity
is preserved. This is separate from `reference_number_separator`, which controls label
punctuation such as a period or bracket. Verify the actual final reference text, not config alone.

## Actual-file checks and reviewer reading copies

After final cleanup/render/portal fields, run `tools/submission_qc.py measure`. It checks
actual listed uploads, native-table XML, fonts/controls/legends, continuous PAGE fields and
actual final-DOCX portal/typed limits. The marked checklist block stays under `evidence/`,
never becomes an automatic journal upload. Visual acceptance remains a real separate task,
not an automatic PASS from file generation. Missing/empty manifests fail closed.
`verify` reuses unchanged measurements bound to current source and converter rules; it does
not reread raw clinical data or redo analyses. Changes invalidate only this relevant evidence.

Extra DOCX/XLSX reading copies are optional, never generated by default. `reader-copies --scope package` refreshes them before S25. Workbook copies name every
sheet. Keep copies local/backstage, do not print whole extracts to the conversation. Actual
rendered pages/figures are mandatory for layout/visual review. A text extraction cannot prove
that a table fits a page or a figure is understandable.

## v1.14 execution update

Read `reference/quality-before-writing.md` at this checkpoint. Its sequencing, source-based
declarations, no free numeric whitelist, soft size budgets and exact current-version confirmation
supersede older conflicting instructions. Do not create external-review materials by default.

For source-scoped labels, early physical production assumptions, all-observation review
closure, percentage denominator-basis checks and safe trial routing, also use
`reference/structural-quality.md`. Existing completed stages/evidence remain historical;
new scoped work does not imply a complete analysis or manuscript rebuild.


# Review input changes after actual corrections (v1.21)

New independent rounds snapshot scientific and delivery sources at the start and reject
creation, deletion or content changes before the report is attached. Apply fixes AFTER attach.
For a real post-correction independent revalidation within the open round, prepare the current
inputs with `review_round.py prepare-revalidation --scope manuscript|package` before asking
the reviewer; attach the actual new report using `--revalidation`. If the host cannot write,
save the complete response and use `ingest --from-file`; never paraphrase or mine host state.
Old sealed reviews are not upgraded or invalidated by adding protocol context to new rounds.

