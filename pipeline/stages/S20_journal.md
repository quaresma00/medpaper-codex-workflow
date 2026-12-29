# S20 - Choose a legitimate current SCIE journal and isolate its adaptation

Before searching, record the author's explicit journal request with
`tools/journal.py select --action search|target --words "<actual request>"` on v1.39. Reuse prior explicit
instructions. Manuscript approval alone grants neither selection nor submission.

Run `tools/journal.py declarations`. Map every policy, location and count scope.
Check public source policy and same-journal papers. Use `check.fact_scope` to separate
collection, reuse and local decisions. Repeat on transfer.

Use `reference/journal-adaptation.md`. After target choice, start a fresh journal,
article-type and submission-stage context. Capture official sources, map clauses,
seal and initialize integration. Never carry old rules into a transfer.
Read the complete official guide and relevant linked rules in the native browser first.
For observed login/CAPTCHA use a visible `journal.py browser-handoff`, then capture real
content. Check accessible current portal fields/upload slots too; explicit guide/portal
conflicts use source-bound `portal-conflict`, never inherited rules or guessed exceptions.

Verify current official author instructions, article type, indexing and realistic fit. Q3/Q4
are acceptable; do not claim a current JCR quartile from an inaccessible primary source.
Use the existing dated source cache when valid; unresolved indexing or integrity concerns
remain explicit. Do not create a reporting checklist unless this journal requires one.

Verify the scientific master freeze. Journal-only edits go to 08_submission/integration/;
never rewrite accepted science for headings, figure numbers, length or upload slots.
Structure explicit rules by article type and field: mandatory/optional/recommended/unstated;
use null for an unstated cap, and retain the current official source. Recheck main versus
supplementary display allocation before expensive Word/figure production.

Record actual font/width/resolution/heading/keyword/legend rules in the existing journal
configuration. The optional boolean line_numbers applies continuous numbering to the main
manuscript only; do not add line numbers by default. Early production assumptions are
reversible and are not an author-approved journal selection.
Resolve `submission_layout` before builds: separate images, post-reference tables on separate
pages and final legends by default. Inline image/caption/table placement and an additional
nonblinded title-page upload each need their own explicit required guide evidence. See the
policy in `reference/journal-adaptation.md`; do not infer placement from permission.

## Full procedure, read once when needed
`reference/stage_details/S20_journal.md` (`tools/wf.py card S20_journal --details`).
Read once. Resume with `wf handoff` and reuse guidance for scoped changes.

## Outputs
Before closing, read `reference/project-benchmarking.md`, read same-journal close full texts
and record the resulting structure/display/reference adaptations in
`08_submission/integration/journal_benchmark.md`; bind it to this journal/article type and
seal with `benchmark.py seal --layer journal`. Comparator-only `fulltext.py --pmid` acquisition
must not modify the frozen scientific bibliography. Reuse already read suitable papers.
Store explicit display caps in `submission_requirements.json.display_limits`; null means
unstated. Apply those caps to the derived plan at S22 before Word production, not to the master.

- `08_submission/journal_shortlist.md`
- `08_submission/target_journal.json`
- `08_submission/guidelines_extract.md`
- `08_submission/docx_style.json`
- `08_submission/submission_requirements.json`
- `08_submission/integration/journal_workspace.json`

## Close
Run `tools/wf.py advance --note "<actual work>"` for gates. Diagnose with `wf check`.
Continue until explicit author input is required.
