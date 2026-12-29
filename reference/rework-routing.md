# Scoped user revisions

## Current local-revision fast path

Run `tools/rework.py verify` to inspect existing revisions and any scientific freeze.
It reports the total and every affected path, exits nonzero on blockers and writes
nothing. It does not replace owner checks, a review or a freeze. Do not open a dummy
correction just to reconcile history. A completed batch with only checked files and no
actual output changes is recorded as verification.

At S17, a defect in an already accepted component can be fixed in place. Name the
component and its actual owner (for example `discussion` at S16), never the assembled
manuscript, a future review or a submission file. Use `tools/rework.py preview --plan
<plan.json>` before `batch --plan <plan.json>`. Both use the same checkpoint and scope
rules. Record one origin per plan update using `feedback_origin` (`author`,
`independent_review` or `executor`). Keep the original words in `feedback_verbatim`,
the executor's interpretation separately and submit distinct updates for mixed origins.
An executor may seal an in-scope first-delivery correction under the existing task,
without attributing it to the author or assuming permission for a new study question.

- `first_assembly` covers e.g. Discussion literature support. Correct the component
  evidence, renew that section's acceptance, reassemble and validate the affected outputs.
  Shared numerical bindings are checked without granting unrelated table edits.
- `reviewed_science` adds the actual affected owners and S12. Recheck the early-review
  inputs and obtain independent delta reading for changed science. The subsequent S18
  review of the complete paper still applies. Run `refresh` before producing an additional
  early-review report when the previous attempt became stale inside the same batch.
- After approval, use the proper review checkpoint and the frozen-source route below.
  A new S17 plan cannot open a frozen manuscript for editing.

Study-specific support filenames do not belong in the shared pipeline. When an existing
generic namespace does not fit, declare exact required outputs in the PROJECT's existing
`.wf/config.toml`, for example:

```toml
[[support_outputs]]
file = "01_protocol/custom_source_audit.json"
owning_stage = "S07_artifacts"
purpose = "Source definition audit required by this study's actual analysis."
```

Use the real owner and purpose. Paths are exact, project-relative and unique; wildcards,
escaping paths and reassignment of existing outputs fail. The owning stage must still
produce/check its declared files, pre-existing future-stage files remain unaccepted drafts until their owner checks pass, and scientific source,
scope and freeze protections remain. This accounts for a local file; it is not acceptance
of its scientific contents. Do not add these example files when the study does not need them.

Keep the existing batch and review checkpoint. After sealing, run
`tools/rework.py preflight` for a read-only, bounded view of actual changes, scope barriers,
pending items and current/reusable validation. It does not build files or claim acceptance.
Preflight prunes scratch, old release copies and filesystem links before descending and reuses
one snapshot. Progress goes to stderr, so stdout remains machine-readable JSON. If an old round
included junction descendants, inspect `linked_baseline_paths` before reconciling the old scope.
Keep protected source drift visible and do not reset a baseline simply because a path disappeared.
Fix the real owner, build only its actual consumers, and complete the necessary medical,
source and changed-page checks. Use `depend` for newly discovered consumers; do not rewrite
the author's feedback or reset stages.

The final closure can use one explicit executor completion JSON, normally in `project/temp/`:

```json
{
  "summary": "<actual round completion, at least 40 characters>",
  "items": [{
    "id": "<existing pending item ID>",
    "summary": "<what was actually corrected, at least 30 characters>",
    "validated_by": ["<actual completed check and medical/visual reading>"],
    "files": ["<optional additional affected project-relative output>"]
  }]
}
```

Include every pending item once. Omit `files` if its declared affected sources suffice;
use actual paths, never the angle-bracket example. `finish --completion <JSON>` first
preflights, runs only required scoped checks or reuses their current valid receipt, then
calls the existing mark and close operations in fail-fast order. It distinguishes changed,
checked-but-unchanged and deleted files from real bytes. It never manufactures a user
approval, actual render, visual inspection, clinical-meaning assessment or independent review.
Use `--meaning-review <JSON>` only for an actual comparison required by the existing route.
If a check or closure fails, the round remains unresolved; report the exact next action.

Equivalent new PubMed verification events can renew evidence without changing science.
Existing XML alteration/deletion, identity/content differences and invalid provenance do
not qualify. Do not delete evidence, reset a baseline or alter verification flags to close.
Before delivering, read `wf status --json`: completed stages, active revision, recorded
confirmation and final audit are separate states. A usable file can be delivered while
explicitly reporting the remaining round/audit work; preparation is not actual submission.

When transferring journals, attach administrative work to the actual target attempt. Use
`journal.py begin --revision-item <item>` if several pending switch items need disambiguation.
Use `rework.py supersede-journal --item <old-id> --successor <current-id> --why <reason>` to
retire an obsolete journal-only item with archival evidence. Legacy entries without a recorded
attempt require explicit, supported archive attribution. The old status remains in history.
Resolve any outstanding scientific or shared author-source issues through their real owners.

v1.13 post-freeze rule: read `content-aware-amendments.md`. Proven presentation-only
corrections retain approval, run scoped checks and report once; no new S19 review,
subagent round or confirmation. Initial/real scientific review still follows below.
Use `journal-format` for same-journal presentation, `journal-switch` for a new journal
(legacy `journal` remains accepted). S25 may open a presentation batch in place.
Only the sealed batch's affected submission outputs can be produced by S23 builders
during that correction. Repeat page and upload checks for changed consumers. Keep the
S25 checkpoint for proven presentation-only edits. Reconcile the named author copy
with `journal.py deliver` before closure. When renewed package confirmation is needed,
return to S24 with S25 pending. A scientific change needs renewed S19 approval.

For discovered dependencies, package-level presentation migration and the final Word chain,
read `source-aligned-validation.md`. `rework.py depend` adds a real consumer without rewriting
feedback. `mark --checked-file` records an unchanged inspected source separately; never touch
a correct file to manufacture a change. A repeated unchanged check reuses its exact evidence.

All revisions remain inside the medpaper state machine. Reading or editing files directly is
an implementation step, not permission to bypass the owning stage, source of truth or gates.
An owning stage supplies rules, not a navigation target. New revision rounds keep their
review checkpoint and all completed-stage history. Never use `wf loop` for a local edit.

## Where repeated feedback belongs

- **S12 handles early method/result/display review before Abstract.** Use the same scoped
  batch for actual findings, stay at S12 and repair only existing sources/consumers. Do not
  create the not-yet-written Introduction, Discussion, Abstract or full manuscript to close
  this batch. After correction, unchanged early review is reused; material changes need
  independent delta reading. `reference/early-scientific-review.md` owns this handoff.
- **S19 is the repeated scientific-review loop.** Use it for the assembled manuscript,
  supplementary Methods, results, references, tables, figures, legends and scientific
  interpretation. The user may request as many rounds as needed. Do not advance to journal
  selection until the user approves the scientific version.
- **S24 is the repeated journal-package loop.** Use it after journal selection for DOCX/PDF
  appearance, title page, declarations, cover letter, filenames, upload composition and any
  late correction. Journal-specific, meaning-preserving content changes route to the
  `08_submission/integration/` source owned by S21-S23; format-only changes may remain at S24.
  A genuine scientific change still routes back to its pre-S19 source and requires renewed
  S19 review. Do not freeze or start S25 until the user approves the actual package.

Feedback before either review checkpoint is handled inside the current stage and its owning
sources. Do not manufacture an S19/S24 approval or silently invalidate a prior science freeze.

## Multi-item revision rounds

For actual user feedback, prefer one batch round over repeatedly invoking the single-kind
command. Interpret the feedback once and write `project/temp/revision_plan.json`:

```json
{
  "feedback_origin": "author",
  "feedback_verbatim": "The user's complete feedback, preserved without paraphrased loss.",
  "interpretation": "A concise explanation of the intended outcome, constraints, and what must remain unchanged.",
  "ambiguous_or_requires_user_decision": [],
  "items": [
    {
      "kind": "methods-wording",
      "change_type": "wording",
      "request": "Shorten the main Methods while retaining the reproducible detail in supplementary Methods.",
      "affected_sources": ["07_manuscript/methods.md", "07_manuscript/supplementary_methods.md"],
      "acceptance_criteria": ["Main Methods retains every design-critical fact", "Supplement contains no tables"]
    },
    {
      "kind": "figure-layout",
      "change_type": "layout",
      "request": "Increase label legibility in Figure 2 without changing data geometry.",
      "affected_sources": ["05_figures/out/Figure2.py"],
      "acceptance_criteria": ["Deterministic figure QC passes", "Fresh render is visually inspected"]
    }
  ]
}
```

If `ambiguous_or_requires_user_decision` is non-empty, ask one concise question and do not
guess. Otherwise start or extend the current round. The four change types are `layout`,
meaning-preserving `wording`, `administrative`, and `scientific`. Changed data, denominator,
outcome, model, comparison, interpretation or claim is scientific even if only one line.
Do not downgrade it to avoid checks. Declare every edited source, including supplementary
Methods when moving text there:

```powershell
.\.venv\Scripts\python.exe tools\rework.py batch --plan project\temp\revision_plan.json
.\.venv\Scripts\python.exe tools\rework.py status
```

The batch command stores the verbatim feedback, its SHA-256, the interpretation, atomic
items, acceptance criteria and earliest owning stage under `.wf/revisions/RNNN.json`. It
initially remains `collecting`, without invalidation or expensive construction. When the
user finishes the batch, run `tools/rework.py seal --why "<user end/apply instruction>"`.
An explicit request to implement a complete set of feedback permits `batch --sealed` directly.
Sealing invalidates only decisions whose evidence can change and preserves unrelated approvals. If
new feedback arrives before the round finishes, create another small plan containing only the
new items and run `batch` again; it extends the scope without resetting stage completion.
Identical feedback is deduplicated. `rebuild_files` identifies affected sources and candidate dependants;
`validation_stages` identifies rules to recheck in place; `reuse_files` identifies files to
preserve. Owner rules do not authorize rerunning every subsequent stage. Read `reference/efficient-quality.md` for
build scope, risk-proportionate QA and backstage control maintenance.

The candidate closure does not mean every file must be rewritten. After changing only entries
in `artifact_plan.json`, run `rework.py refresh` before rendering: observed entry differences
can narrow the display outputs while preserving unchanged displays. Shared edits and missing
baseline evidence remain conservative. This invalidates prior validation, not stage history.
Do not manually trim check lists or assert independent fields without machine-bound evidence.
`status` omits completed feedback items; `status --full` shows the complete saved round.

After affected sources and true dependants have been rebuilt, still at the active checkpoint, run
the actual scoped checks and record final files and visual inspections for each item:

```powershell
.\.venv\Scripts\python.exe tools\rework.py check
.\.venv\Scripts\python.exe tools\rework.py mark --item R001-01 `
  --changed-file 07_manuscript/methods.md `
  --changed-file 07_manuscript/supplementary_methods.md `
  --validated-by "S08 gates" --validated-by "assembly and citation checks" `
  --summary "Implemented the requested Methods restructuring and preserved all design-critical facts."

.\.venv\Scripts\python.exe tools\rework.py close `
  --summary "All requested items were rebuilt from their owning sources and passed the applicable gates."
```

`revision_rounds_closed` blocks S19/S24 approval and S25 audit when an item is pending, a
changed source is missing, or its final hash drifted after the round was closed.
Typed `validated-by` labels alone cannot close a round. The actual check is bound to current
authored files, decisions, engine rules and project configuration. Drift or an age of 24 hours requires
another check. `wf check` dispatches to it while the round is active; `wf advance` and `wf loop`
cannot escape an active round. Builders reject outputs outside its scope; the final check
also detects unrelated file changes by other scripts. This is an accidental-drift guard, not
a security sandbox against a same-privilege agent. Large raw/cache files use file metadata
for scope drift; independent data/reference provenance gates remain unchanged.
Known renewable reference/guideline evidence is not permanently frozen by a closed round.
If it changes before closure, rerun its applicable real evidence gates; do not force a whole
manuscript revalidation solely because a fresh receipt has a different timestamp.

Before changing an artifact after it has been presented for review, run:

```powershell
.\.venv\Scripts\python.exe tools/rework.py plan --kind <kind> --why "<requested change>"
.\.venv\Scripts\python.exe tools/rework.py start --plan project/temp/revision_plan.json
```

`start` is now a sealed-batch alias and requires a plan. Use the owning stage's rules:

| Revision kind | Owning stage |
|---|---|
| study question, population or design | `study-design` -> S03 |
| raw/derived data | `data` -> S04 |
| model, estimate, numerical result or analysis meaning | `analysis` -> S05 |
| final protocol decision | `final-protocol` -> S06 |
| display inventory or substantive legend plan | `artifact-plan-or-legend` -> S07 |
| Methods or supplementary Methods content | `methods` -> S08 |
| Results wording with unchanged analysis | `results-wording` -> S09 |
| table content | `tables` -> S10 |
| figure content or rendering | `figures` -> S11 |
| meaning-preserving Methods wording | `methods-wording` -> S08 |
| figure/table layout with unchanged data and meaning | `figure-layout` / `table-layout` -> S11 / S10 |
| reference selection, citation or verified metadata | `references` -> S13 |
| Introduction | `introduction` -> S14 |
| Discussion | `discussion` -> S16 |
| title, abstract, keywords or initial assembly | `title-abstract-keywords` -> S17 |
| meaning-preserving copyedit | `manuscript-copyedit` -> S19 before freeze; at S24, S22 integration copy only |
| target journal or its rules | `journal` -> S20 |
| new journal identity | `journal-switch` -> S20; derived journal layer only |
| same-journal display/CSL/heading/spelling | `journal-format` -> S23; integration only |
| title page or declarations | `title-page-or-statements` -> S21 |
| cover letter, filename, upload list or package composition | `cover-letter-or-package-structure` -> S23 |
| journal-only figure/table layout | `journal-figure-layout` / `journal-table-layout` -> S23 integration only |
| Word layout with absolutely no visible-text change | `word-format-only` -> S23/S24 |

For S19 copyedits, update the owning component Markdown and rerun
`tools/manuscript/assemble.py`; `full_manuscript.md` must still match its components. A change
to a claim, interpretation, method, number, table or figure is not a copyedit and must use its
earlier route.

After S19 approval, `07_manuscript/scientific_master_freeze.json` is the boundary. S20-S25
must verify it unchanged. The active target journal works only on files derived under
`08_submission/integration/`, and the resulting differences stay in that journal's package.
Changing target journals creates a new integration copy from the same freeze; it does not
rewrite the accepted master. If a user requests a real scientific correction from S24, do
not retain the old `manuscript_human_reviewed` decision: route to the scientific owner,
rebuild, complete a new S19 subagent review round, obtain explicit approval again and replace the freeze.
Package-only items in a mixed batch are retained for later. After the new approval/freeze,
`wf advance` resumes a scoped package round at S24, without replaying S20-S23. Merge only
the changed science into existing journal copies, preserving unrelated user edits, then use
`tools/manuscript/journal_workspace.py rebase --why "<what was merged and preserved>"`.
It rebinds origin hashes but never copies over the journal text. Changed scientific text with
an unchanged journal copy is refused. Review semantic correctness and journal fit separately.
Removed supplements or a different journal require explicit inventory reconciliation;
do not delete user material or silently bless the old package.

At S23, capture `package_content_baseline.json` after all DOCX files and `manifest.json` are
final. S24 may preserve manual Word formatting only while the visible-text hash is unchanged.
If Word text changes, reconcile the requested wording to its Markdown/data/table/figure source,
run the owning scoped task and rebuild the true dependants. A source-based S23 build task
may capture the baseline in-place at S24 only with matching real builder input/output
receipts. Manual Word text edits and layout-only rounds cannot be blessed by recapture.

Existing schema-1 rounds finish through their recorded legacy gates; do not discard their
evidence. All newly opened rounds use scoped revision. Scientific changes require the scoped
S18 review. Cosmetic work reuses the old independent verdict plus current local content/visual
checks, without claiming that the old reviewer saw the new version.
After corrections, report the changed artifacts once. First approval, a new target journal
or changed science follows its required review/confirmation path. An already approved,
proven presentation amendment preserves its approval lineage and needs only actual scoped
checks and changed-page inspection; do not demand another independent audit or author answer.
Unchanged artifacts may be reused; rebuild only the changed artifact and its actual dependants.

A closed correction records the files as they were accepted at that checkpoint. After the
checkpoint has genuinely passed, normal later writing is checked by its current owners and
scientific/package freezes, not by forcing those working files back to every earlier round's
bytes. Historical incomplete rounds and archived journal files remain checked. A validated
in-scope deletion supersedes an old receipt; do not erase its history or reset a snapshot to
hide a missing file. Review closure publishes the actual author handoff before committing
closed state, so an I/O failure can be corrected and retried without fabricated completion.

## Rebuild and resume

Ordinary changes stay in the scoped batch. Only when the author explicitly requests
a deliberate rebuild, use `tools/wf.py loop --to <owner> --why "<actual authorization and reason>"`.
Resolve active corrections and unexplained drift **before** starting it. The command keeps
the old round records and records the prior version, reopening point and scope. A version
refresh alone never reopens files. Only successful owner advancement on stable inputs,
or a subsequent checked correction to that owner, can replace the old file evidence.
Diagnostics and failed or partial checks do not replace it. Do not delete a prior freeze,
rewrite old revisions, or enter an empty batch to make a new draft appear current.
Recheck the new draft before asking the author for a new confirmation.

The batch above is the single feedback record. Read the active item and real consumers;
after compaction use `rework.py status`/`preflight`. Before expensive output classify the
actual edit and rebuild only its dependency closure. Never change an unrelated file merely
to record activity. Use `source-aligned-validation.md` for producer/consumer mechanics and
`content-aware-amendments.md` for preserved approvals; read those only when applicable.
Two cascading full builds require stabilizing the changing input and targeted repair.
Token/runtime pressure cannot justify omitted science, actual rendering or acceptance.
