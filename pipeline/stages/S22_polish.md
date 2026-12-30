# S22 - Journal adaptation of accepted medical prose

Apply only current sourced limits to this derived copy. Check reporting_questions against
adapted Results and actual main/supplement displays. Renew changed passage/cell/figure bindings
in integration/claim_bindings.json. Essential comparisons and consequential caveats must survive
renumbering or compression. Never edit the approved scientific source to fit these limits.

Run `tools/manuscript/benchmark.py metrics --layer journal` against this adaptation.
Check statement labels, meaning, order and destinations in the assembled journal text.
Provisional word estimates guide editing. Measure the actual upload before certifying limits.

After wording changes update only affected `08_submission/integration/claim_bindings.json`
entries under `reference/numeric-claims.md`; never alter frozen scientific facts to match prose.

## Purpose
Adapt only the journal-specific integration fields that actually differ: required headings,
abstract form, spelling, limits, display placement and required statements. Reuse accepted
section-level medical writing. Do not give every paragraph another language pass. A genuine
local wording defect is corrected only in its affected paragraph and true consumers, with
the existing fact-preservation checks. The scientific master remains unchanged.

## Procedure
1. Snapshot before editing:
```
.\.venv\Scripts\python.exe tools/text/polish.py snapshot
```
   The tool snapshots `08_submission/integration/full_manuscript.md` plus its supplementary
   Methods and administrative files. It never snapshots or edits the frozen S19 sources.
2. Check the routed content against `reference/declaration-locations.md` and the actual
   guide. In the journal copy only, run `tools/journal.py arrange` to preview the heading
   order. When a change is needed, use `tools/journal.py arrange --apply` before lint.
   This adjusts headings and order after routing. It cannot supply missing facts or
   choose their destinations. Omit an empty group, prefer a direct heading for a lone
   statement, and allow flat or grouped headings for several. Preserve an explicitly
   required group even for one item. Verify glossary position, first uses and local
   definitions independently under `reference/abbreviations.md`.
3. Run `tools/text/polish.py lint`, resolve actual structural/house-style defects, assess
   wording prompts in their medical context, and align
   abstract structure, spelling, word/reference limits and permitted headings with the
   chosen journal. Preserve medical-journal prose: continuous narrative, calibrated claims,
   concise Methods in the main paper, and detailed implementation only in the supplement.
4. Keep Keywords immediately after the Abstract. Use the actual selected journal's keyword
   count and final-output separator, already recorded in the target profile. The scientific
   source's 3-6 comma-delimited convention does not override that journal. Preserve the
   explicit References heading and concise Figure legends at the end.
5. Run `tools/text/polish.py diff` and `tools/text/polish.py lint` again. Restore and redo
   any wording edit that loses or adds a number, citation or artifact reference.
6. Record substantive changes and retained contextual wording once in the existing revision
   item or polish report. No separate `polish_log.md` is required.
   New lint reports bind current sources, linter and exceptions; rerun only this cheap check
   when those inputs change, never analysis or an unrelated Word build.
7. Read the actual changed passages, neighbouring transitions and journal-required sections.
   Reuse accepted unchanged medical wording; record `polish_reviewed YES` with the actual
   adaptation scope. This is not another whole-paper polish/read. S23 retains the final
   complete medical/content reading and visual QA of the actual uploads.

## Outputs
- `08_submission/integration/polish_report.json`

## Hard rules
- Limit changes to journal wording, order and presentation. Preserve every number,
  citekey, artifact reference and conclusion strength.
- Never edit `07_manuscript/full_manuscript.md` or any other frozen scientific-master file to
  meet one journal's requirements. All such presentation changes stay inside
  `08_submission/integration/` and the resulting bundle.
- Do not re-take the snapshot to hide a failed fact-preservation diff.
- Do not add content or an AI-use disclosure during polishing.

## Close
Complete scoped journal preproduction acceptance (declarations, legends/cross-references,
and medical meaning of the changed passages) from the same-journal benchmark and actual
integration sources: `benchmark.py accept --layer journal --review <findings.json>`.
Resolve Methods/Discussion organization, declaration order, main/supp legends and sourced
limits before expensive Word. Use explicit prototype/source_file paths for unbuilt journal
displays, never pretend a future output was inspected. Final-upload acceptance remains S23.

```
.\.venv\Scripts\python.exe tools/wf.py advance --note "journal polish complete; facts preserved; abstract/main/reference limits pass; read by eye"
```
