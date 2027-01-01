---
name: medpaper
description: Start or resume the Codex medical research and manuscript workflow, including source-owned revisions, medical figures/tables and journal submission packages. Use the active project's recorded stage and preserve accepted scientific content.
metadata:
  version: "{{VERSION}}"
---

# MedPaper for Codex

This global skill launches one project-local Codex workflow. `/medpaper pipeline` is a
text alias for `$medpaper`, not a separate engine or a promised native slash-menu command.
Later ordinary feedback in the active study remains inside its recorded workflow.

Use the installed skill's `scripts/start_medpaper.py` with `uv run --python 3.13 python`.
Resolve the script relative to this SKILL.md, never from a historical development folder.
Use `--workspace <actual-workspace>` when continuing an identified study. With no override,
the launcher uses the current workspace if it already is a pipeline, otherwise its
`medpaper-study` subdirectory. Do not create a second copy when the current study is known.
The bundled asset supplies the engine. Startup verifies managed files, refreshes an older
engine and preserves project data, author edits, stage history and completed-gate pins.
Changed installed engine files require focused maintenance, not a study-side bypass.

Read the selected workspace's `AGENTS.md` once. Run its `.venv/Scripts/python.exe tools/wf.py status`, then `tools/wf.py card`. After compaction use `wf handoff`. Finish unblocked stages;
checkpoints are quality gates, not turn boundaries. Read only topic guidance needed now. `wf advance` runs its gates; a separate `wf check`

is for diagnosing failures, not a required duplicate before every advance.
For slow operations use `wf timings` to inspect actual recorded execution without rerunning it.

Codex owns execution through its available tools. Invoke a real independent Codex subagent
only when the active workflow calls for one. A role label, fabricated report or successful
command is never evidence of independent review or medical/visual acceptance. If that
capability is unavailable, preserve the pending review and report the exact missing capability.
Use the native browser's documented manual handoff for login/human verification. A file
record of a browser pause cannot itself transfer control of the actual browser.

S12 GO means the science may proceed. Call S17 a working draft. Under v1.42 use
reference/scientific-completeness.md for real argument passages, result displays and
independent decisions on all weak dimensions and author objections. Show the complete
draft only after S19 close. Never self-dismiss sparse evidence as concision.

From v1.38, draft a complete journal-independent paper. Read recent close full
texts for evidence and display tasks. Withhold publication length, citation and display
targets from writers. Trace primary and negative findings before the S12 review. At S17
compare the actual assembled draft, resolve gaps with located evidence, then use S18 and
explicit S19 approval. Trim only the journal copy after selection.

From v1.39, bind each ambiguous number to its fact and field. Map only explicit internal
table keys. Finish reconciliation before S12 delegation. Keep local S17 fixes at S17.
At S19 use the reviewed sources directly or review_round.py present for an author reading
copy. Scientific confirmation alone never authorizes journal research or submission.
At S20 record the actual separate request with journal.py select before searching.

At S03, check source documentation first. Never routinely ask ethics or consent questions
for public anonymous/deidentified secondary data, even in mixed studies. Use only unresolved
source-specific choices from study_policy.py --questions. At S20 check the current journal
and comparable papers. At S21 ask only an explicitly required missing institutional fact
for those public sources. Reuse actual answers and never infer approval or waiver.
Resolve anonymity from the selected journal's current instructions at every transfer.
Route confirmed facts before choosing declaration headings. Check each required location
and independent abbreviation scope in actual uploads, including table notes and images.
Use reference/declaration-locations.md and reference/abbreviations.md when applicable.
Keep supplementary tables in one XLSX, one table per sheet, whenever permitted.
Use journal-specific supplement labels or manuscript lists only with current evidence.
Full data, authentic citations, source-bound numbers, actual medical readback and rendered
visual QA remain required. New medical figures default to R. Revise sources and their real
dependants through a persisted `rework.py` batch, preserving the current review checkpoint.
Do not replace accepted scientific content to fit a journal. User confirmation is exactly
我确认这一版 for the current version. Never fabricate author facts or scientific approval.
Keep private data local. Submission/publication requires the user's explicit instruction.
