# S23 - Build and verify only actual journal uploads

Compare the title page, Methods, declarations, letter and forms with current clauses.
Inspect labels and pagination visually. Verify bibliography locators against real sources.
Run `tools/manuscript/benchmark.py metrics --layer journal --final`. Resolve ambiguous
counts and required fields. Report pending author and portal tasks separately.

Use `reference/journal-adaptation.md` to verify the sealed guide and selected CSL/template.
Resolve medical prose, display meaning and citations. Freeze content, author/blinding facts,
official rules and exact uploads before building once from the actual entrypoint. Keep one
dependency path and rebuild only affected outputs. Measure uploads once and inspect manual
guide clauses on the final rendered pages.

In `bundle/manifest.json` record the active `journal_context_id`, project-relative paths
with forward slashes and boolean upload flags. Keep Office lock files out of the list.

Follow `submission_layout`. Use author_info for nonblinded front matter. Upload a separate
title page only if required or blinded. Default to separate images, one table per page after
References, then legends. Only explicit guide requirements override placement or supplement
names (`Supplemental_File_<n>_<description>.<ext>`). Handle images and captions separately.
For a combined supplement use the Word builder with `--kind supplementary_figures`. When it
carries S legends, select main legends for the article. Verify each image against its legend.
Keep required individual images or PDF. See S23 details for split delivery.

Use managed R rendering then matching figure QC sequentially. Pending jobs/IO locks remain
incomplete. Keep process logs in .wf/processes or .wf/logs, outside disposable scratch.

Apply necessary layout repair -> final XML cleanup -> final rendering -> visible-content
baseline and measured portal fields. Inspect a complete overview plus changed/critical
pages. Preserve the user's full XML-control cleanup, black text, journal fonts/sizes, no
manual soft breaks/hyperlinks, three-line tables, concise legends and separate supplementary
tables. Sourced journal line_numbers is audited in actual main-manuscript XML.

Only manifest-listed uploads enter the bundle/release. No directory-wide ZIP, previews,
Office locks or internal evidence. S24 requires author review. Never recapture a failed
baseline or fabricate independent/visual checks. Use scoped revisions for changes.

Run `journal.py deliver` for the journal/date-named editable author working copy
and the managed editing-source path. Recheck accessible current portal constraints; required
conflicts need actual same-attempt sources, scoped correction and resealing. No Submit is implied.

## Full procedure, read once when needed
`reference/stage_details/S23_package.md` (`tools/wf.py card S23_package --details`).
Read once. Resume with `wf handoff` and reuse guidance for scoped changes.

## Outputs
At handoff list portal-only tasks separately: actual upload slots/article type, coauthor
approvals, unresolved user-owned compliance items and final Submit. Never mark these done
merely because local files exist; never draft an AI-use disclosure without the exact request.

- A reporting checklist only when explicitly required: complete its actual current form,
  truthful locations and applicability. Internal SUBMISSION_CHECKLIST.md is handoff evidence.
- `08_submission/cover_letter.md`
- `08_submission/evidence/SUBMISSION_CHECKLIST.md`
- `08_submission/portal_fields.json`
- `08_submission/bundle/manifest.json`
- `08_submission/package_content_baseline.json`
- `08_submission/submission_qc.md`
- the journal-required Word, figure, table and supplementary upload files

## Close
Run `tools/wf.py advance --note "<actual work>"` for gates. Diagnose with `wf check`.
Continue until explicit author input is required.
