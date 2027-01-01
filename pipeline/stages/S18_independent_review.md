# S18 - Independent publication-readiness review

For v1.38 full rounds, under the existing Reporting completeness heading quote a current
Results passage in double quotes and name the closest comparator citekey. Explain the strongest
remaining editorial objection, where that paper explains more or differs, and the most likely
misreading of a denominator, precision, contrast or clinical implication. Check reported null
findings. A real defect remains actionable even if the numbers match. Reuse this one review.

Give the reviewer the registration/reporting boundary from AGENTS.md: no default public
registration or prefilled reporting checklist for ordinary mining/retrospective studies.
Judge actual methodological completeness and validity, not missing nonrequired paperwork;
selected-journal reporting forms are handled later. Never invent a registration or method.

## Purpose
Test the frozen complete manuscript, supplementary Methods, every table and rendered figure before the user
edits them. For new v1.28 studies, the independent S12 scientific review already judged actual
analysis/results/display adequacy for an Original article. After the unaided reading, use its report to reuse unchanged
science; this later review tests the complete medical argument, citation support, interpretation,
reader comprehension and presentation. Do not repeat the entire analysis audit or demand new
analyses without a material changed input/new defect. It is not another writing pass.

## Procedure
Use reference/scientific-completeness.md for the v1.42 record. Start M001 with
tools/review_round.py start --scope manuscript --executor-id <actual-executor>.
Keep assessment_task and reader_task.questions_after_reading out of the unaided reading.
Use its exact `reviewed_artifacts` hashes, including bibliography exports when present.
Use review_round.py ingest --scope manuscript --from-file <actual-reply> or attach
--scope manuscript --report <assigned report_destination> before changing inputs.
The tool checks the guard then publishes the original in 07_manuscript. Never ask the
reviewer to write there during the protected reading.
M001 remains open for safe executor correction at S19; do not ask for user decisions per
finding. Follow S19 for close, one report, one question and the actual user answer.

1. Freeze the inputs for this audit: `07_manuscript/full_manuscript.md`,
   `07_manuscript/supplementary_methods.md` when present, every workbook under
   `04_tables/main/` and `04_tables/supplementary/`, every planned rendered figure, legends,
   table captions, and `01_protocol/artifact_plan.json`.
   Include the source-bound `01_protocol/artifact_benchmark.md`. Evaluate whether the real
   comparator-derived plan adequately covers the clinical argument, not fixed numeric quotas.
   Use the single start result above for the exact paths/hashes. Supply those real files
   in reading order. The reviewer opens figures and
   inspects tables; if its tools cannot read them, mark the review incomplete, not PASS.
   Do not change them while the reviewer is working.
2. Spawn exactly one independent subagent. Give it the frozen paths and ask it to review
   only; it must not edit files or rewrite the paper except writing its designated
   `report_destination`. If that write is unavailable, return the full report for verbatim
   parent persistence; never scrape other sessions or substitute an excerpt. The reviewer must judge whether the
   study could be published in a legitimate current SCIE journal, including a realistic
   low-impact/Q3/Q4 venue, rather than whether it belongs in a top journal.
   Use the reading order and existing report fields in `reference/medical-reader-presentation.md`.
   First supply only `reader_task.displays`, and then the manuscript and supplements. Have
   this same reviewer give a preliminary editorial judgment without plans, verdicts or targets.
   Finally provide the remaining frozen paths and verify the unaided reading. Ask what the
   closest paper explains better and whether the original plan is itself adequate. Include
   specific editorial rejection risks even when automated checks passed.
3. Require the reviewer to check scientific validity, internal consistency, reporting
   completeness, whether the Methods support reproducibility without bloating the main
   text, whether tables/supplement agree with the manuscript, claim strength, fatal versus
   correctable problems, and the likely acceptance ceiling. It must distinguish data or
   design barriers from presentation defects.
   Check legend meaning in context: panel mapping and decoding information must suffice
   without repeating Results, including paraphrased findings that a phrase check cannot catch.
   Verify that centralized abbreviation definitions cover the terms used in the figures and
   tables, including mixed-case medical terms; do not treat every uppercase label as an acronym.
   Read table titles/headers/cells/footnotes and all words inside main and supplementary
   figures without code or analysis notes. Report the actual location of unexplained internal
   variables, model/source labels or ambiguous clinical units; preserve genuine statistical
   terminology and distinguish missing, not estimable and unbounded results.
4. Return the actual report for ingestion
   under these exact headings: `Verdict`, `Critical barriers`, `Scientific validity`,
   `Reporting completeness`, `Tables and supplementary material`, `Journal suitability`,
   `Required revisions`, `Post-revision outlook`, `Reader comprehension`, `Medical presentation`.
   Include the `reviewed_artifacts` JSON from review_round.py in one fenced JSON block inside
   this existing report after verifying the files actually reviewed are unchanged.
   Under Reader comprehension explain the clinical question, population/comparison,
   principal result and what cannot be inferred in plain language; identify ambiguous
   displays by ID. For a full manuscript round quote at least four consecutive words
   from the actual Discussion inside double quotation marks in `Reader comprehension`.
   For v1.36 full readings also quote a distinct passage of at least four consecutive
   words unique to the Introduction there. Judge the argument for a clinical need, the
   evidence supporting it and what remains unanswered compared with the closest paper.
   Explain the inference, agreement or difference with prior studies, alternative
   explanations and likely direction of bias. Address any repetition of Results.
   Under Medical presentation give distinct display-specific evidence and judge whether prose, table labels/footnotes,
   figure encodings and legends work for a medical reader without pipeline knowledge.
   Review numeric identities, not merely whether the same number exists somewhere in JSON.
   Hash coverage proves the input version, not actual understanding or scientific validity.
5. The v1.42 attachment records the independent verdict directly. For earlier pins use
   the original wf decide independent_publishability with the actual reviewer decision.
   `READY` means ready for the user's review and realistic SCIE targeting; `REVISE` means
   potentially publishable after listed corrections; `NOT_READY` means a material validity
   barrier remains. The workflow may still advance so the user can inspect the evidence.
   Do not hand known routine citation/display/writing defects to the user as a finished
   delivery. At the S19 checkpoint, correct safely resolvable QA findings through the same
   scoped owner rules before presenting materials; label their origin as executor/independent
   QA, never invented user feedback. Preserve the original independent verdict and record
   the actual focused revalidation. Reuse unchanged assessments and earlier science. Ask only if author judgment/authority is
   genuinely needed. The user's explicit S19 approval still cannot be inferred.

## Outputs
- `07_manuscript/independent_publishability_review.md`

## Hard rules
- One independent reviewer only; no review committee and no repeated audit of unchanged
  material.
- The reviewer receives the full manuscript, optional supplementary Methods, tables and actual figures,
  not isolated excerpts.
- For scientific revisions, supply the frozen current package plus the concise revision
  delta; focus the renewed audit on changed claims/displays and their consistency with the
  whole paper. Meaning-preserving layout/copyedits reuse the prior independent verdict and
  require local visual/content checks; do not falsely claim that the old reviewer saw new files.
- Do not let the reviewer silently edit the frozen source or manufacture missing evidence.
- A low impact factor is not a defect when the journal is current SCIE and a realistic fit.

## Close
```
.\.venv\Scripts\python.exe tools/wf.py advance --note "independent verdict=<READY|REVISE|NOT_READY>; critical barriers: <none or list>; frozen files unchanged"
```

## Medical-reader presentation

Read `reference/medical-reader-presentation.md`: check actual clinical labels, counting units,
denominators, statistical marks and state distinctions, table footnotes and figure decoding.
Retain necessary methods; do not imply prespecification or change counts by renaming units.
Use the existing acceptance/review, not an additional audit. At S23 verify actual rendered
Word pages and journal-directed legend/figure placement; don't reintroduce forbidden controls.

## Structural quality and bounded rework

Read `reference/structural-quality.md`. Use clinical display names and physical-size assumptions
before production. Percentage claims bind numerator, denominator and source percentage basis.
Every actionable point in every review section needs a stable ID and disposition, not only
the must-fix subset. Review neutral actual artifacts; don't prime with the writer's conclusion.
Use read-only rework preview and actual scoped checks; never infer scientific change from a
publication label number or silently invalidate author approval. Existing privacy, freezes,
centralized abbreviations, Word cleanup and final actual-page inspection remain in force.

## Discussion reading

Read the actual Discussion as a medical argument, then verify it against Results and cited
source passages. Identify Results transcription, excessive supplementary-display walkthrough,
name-checking of literature without an actual comparison/difference explanation, unsupported
mechanistic claims, or implications stronger than the design permits. Check that limitations
and any stated bias direction are study-specific; an honestly unknown direction/mechanism
is acceptable. Record concrete findings in the existing scientific/reader report, not another
agent/report. A six-point working outline or a passed repetition scan does not certify content.


