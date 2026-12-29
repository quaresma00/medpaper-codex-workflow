# S17 - Select the title and assemble the complete manuscript

Follow reference/scientific-completeness.md. Draft fully before measuring. Use the actual
assembled paper, not stale chapter files. Revisit S13 usage.json and the closest and opposing
research, then trace reporting_questions back from Results and real displays. Use
tools/manuscript/maturity.py --review <findings.json> for focused diagnosis before acceptance.
A prior scientific GO permits a draft, not automatic delivery.

Before drafting the Abstract, run `early_review.py check`: the current S12 independent
Original-article review must be GO. A missing/stale/REVISE/NO_GO report is not permission
to keep writing. Correct only affected owners and obtain actual independent delta reading.
After each section draft, including Abstract, use `section_writing.py begin/accept` as in
`reference/medical-writing.md`. The assembler refuses missing current section acceptance.
At assembly read continuity, terminology, repetitions and cross-references; do not perform
a second wholesale rewrite of already polished sections.

For a defect in an accepted source, stay at S17. Follow `reference/rework-routing.md`.
Run `tools/rework.py preview --plan <plan.json>` then `batch --plan <plan.json> --sealed`
for an authorized correction. Record your own finding as `feedback_origin=executor`.
For `first_assembly`, fix the actual component (e.g. Discussion and its evidence), renew
its medical reading and reassemble. For `reviewed_science`, also run the affected S12
checks and obtain a focused independent reading if the reviewed science changed. Never
edit the assembled file directly or assume an old GO covers new scientific content.
Close the checked batch before advance. An approved frozen draft stays on its review route.
Measure the assembled text with `tools/manuscript/benchmark.py metrics`. Read the
closest comparator against the current paper before accepting the original plan.
For each `attention` key, resolve a real gap or carry forward one evidence-specific
`range_deviations` decision in executor acceptance. A count alone cannot justify padding
or an incomplete argument. Reuse existing relevant section readings.

Bind numeric Abstract findings under `reference/numeric-claims.md`. The assembler carries
matching Abstract/Results bindings to full-manuscript mappings without printing them in prose.

Read the Abstract/title section of `reference/medical-writing.md` before distilling the
accepted paper. Reuse the existing close-paper observations.

## Purpose
Create the first complete paper before asking for author or affiliation details. The paper
must be readable as one medical-journal manuscript and becomes the canonical scientific
source for review, user editing, polishing and packaging.

## Procedure
1. Read the protocol, final results, finished sections, artifact plan, table captions and
   figure legends. Generate several title candidates internally and select the single best
   one without asking the user. Score for design accuracy, population/exposure/outcome
   specificity, searchability, brevity and freedom from causal or novelty overclaim. Write
   only the selected title to `project/07_manuscript/title.md` as one level-1 heading.
2. Write `project/07_manuscript/abstract.md` after all scientific sections are final. Use
   the structure most appropriate to the design. Every number must already occur in a
   results JSON and every conclusion must agree with the Discussion.
3. Write `project/07_manuscript/keywords.md` as one line:
   `Keywords: term 1, term 2, term 3`. Use 3-6 specific, MeSH-aligned terms where suitable.
   Commas are the only separators: no slash, semicolon, ampersand or conjunction padding.
4. Assemble the exact order with the deterministic tool:
   First, verify S07's abbreviation policy was followed. When lists exceed eight unique terms,
   any local list exceeds 50 words, or the lists visibly dominate captions, define the terms
   once in optional `07_manuscript/statements.md` under `# Declarations and Statements`
   and `## Abbreviations`. These thresholds are workflow defaults, not journal standards.
   Use one `term, full expansion` entry per line or semicolon-separated entries, preserving
   mixed-case names such as eGFR. Remove the corresponding `Abbreviations:` blocks from
   legends/captions and the table-building source. Add a short pointer to the central list
   where needed; keep units, symbol meanings and error-bar definitions local. This should
   already be reflected in the first table build; regenerate and visually recheck only an
   actually defective table, not every table as a scheduled second pass. No author/admin details or blank declaration
   sections are needed here. Then run:
```
.\.venv\Scripts\python.exe tools/manuscript/assemble.py
```
   It writes `project/07_manuscript/full_manuscript.md` in this order: selected title,
   Abstract, Keywords, Introduction, Methods, Results, Discussion, References, Figure
   legends, with the optional Declarations and Statements section between Discussion and
   References. Supplementary Methods remains a separate file. The References heading must be
   present even though Pandoc later expands the bibliography beneath it. The assembler and
   gate require exactly one `Figure legends` section title and one identifier per figure;
   never repeat `Figure N.` at the start of the corresponding legend body.
5. Read the assembled file from beginning to end. Fix the source section, abstract,
   keywords or legend file and re-run the assembler; do not hand-splice the first build.
   The S17 gate runs `assemble.py --check`, so omissions or manual divergence fail even
   when the visible heading structure still looks valid.

## Outputs
- `07_manuscript/title.md`
- `07_manuscript/abstract.md`
- `07_manuscript/keywords.md`
- `07_manuscript/full_manuscript.md`
- `07_manuscript/statements.md` (optional abbreviation list only; administrative facts wait)

## Hard rules
- Do not ask for or invent authors, affiliations, ORCIDs, grants or correspondence details.
- Do not present title choices. Select the strongest accurate title automatically.
- Keywords appear immediately after the Abstract and nowhere before it.
- `References` and `Figure legends` are explicit level-1 sections; figure legends are the
  final manuscript section.
- `full_manuscript.md` is the canonical assembled view after this stage. Later scientific or
  human edits return through `tools/rework.py` to the owning component source, then rebuild
  this file; never patch it as a detached manuscript.

## Close
Before S18/user delivery, read `reference/project-benchmarking.md`, read the complete actual
paper and inspect rendered tables/figures. Resolve routine evidence, Methods/Discussion,
abbreviation, legend and cross-reference defects; bind actual executor findings with
`tools/manuscript/benchmark.py accept --review <findings.json>`. This does not replace S18.
Out-of-range quantities need a coverage-based reason, not padded citations or lowered ranges.

```
.\.venv\Scripts\python.exe tools/wf.py advance --note "full manuscript assembled; selected title: <title>; keywords=<n>; figure legends=<n>"
```


## Medical-reader presentation

Read `reference/medical-reader-presentation.md`: check actual clinical labels, counting units,
denominators, statistical marks and state distinctions, table footnotes and figure decoding.
Retain necessary methods; do not imply prespecification or change counts by renaming units.
Use the existing acceptance/review, not an additional audit. At S23 verify actual rendered
Word pages and journal-directed legend/figure placement; don't reintroduce forbidden controls.


