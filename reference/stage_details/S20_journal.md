# S20 - Select the most realistic current SCIE journal

For public data, read source protections and same-journal secondary analyses. Distinguish
collection from reuse and required local decisions using reference/journal-adaptation.md.

Before detailed guide extraction or expensive formatting, screen actual official candidate
eligibility: accepted article type, uninvited-submission availability and any mandatory study
design/data conditions. Resolve a true hard mismatch before production. Accepting a design
does not promise editorial review or acceptance; keep realistic journal expectations.

Keep article-specific rules in submission_requirements.json. `word_count.limit` and
`abstract_limit` are nullable; do not scrape caps with a broad regex across guide prose.
Optional `limits` rows for `main`, `abstract`, `references` have `status` (required, allowed,
recommended, unspecified), `value`, `source` and article_type. Unspecified means null;
recommendations are not hard limits. Do not borrow another article type's numeric caps.
Main/supplementary legend inventories and an explicitly required reference-number separator
are presentation rules, stored in the journal plan/manifest/style, not edits to the master.

## Purpose
Choose a legitimate current SCIE venue that maximises realistic acceptance probability,
then freeze its actual author instructions and Word-format rules.

## Procedure
Follow `reference/journal-adaptation.md`: `journal.py begin` archives the prior guide/config/
package together; fetch/register actual current sources, bind their atomic `guide_rules`,
and seal before integration initialization. Existing bibliography/scientific freeze remains.
Read `reference/content-aware-amendments.md`. Freeze sourced article-specific presentation
fields (`main_text_headings`, `keywords.min/max/separator`, `blinded_main_manuscript`,
`spelling`, `number_format`) before expensive construction. Builders must apply them to the
actual Word/table/R output; canonical source Markdown need not be rewritten for display labels.
Use null limits for a silent guide; do not add a hidden 97% ceiling. `journal-format` differs
from a `journal-switch`, which still preserves the same accepted science.

1. Read the user-reviewed full manuscript and the independent review. Search for journals
   that recently published studies of the same design, scale and topic; this is stronger
   scope evidence than a generic aims-and-scope match.
2. Build a current eligibility screen. A candidate is eligible only if it is currently
   SCIE-indexed, has a current JCR quartile Q1-Q4, and has no active warning, delisting
   concern or material integrity signal. Verify title and ISSN from current sources. The
   chosen journal's SCIE, JCR, integrity and author-guide checks must be no more than 90
   days old when this gate closes; future-dated evidence also fails.
3. Write `project/08_submission/journal_shortlist.md` with `Eligibility screen`, `Ranking
   basis`, `Shortlist`, `Reject-fallback cascade`. Include 5-8 candidates with fit evidence,
   realistic acceptance reasoning, APC and turnaround when currently verifiable, and the
   main rejection risk. Rank by acceptance probability and study fit. Q3/Q4 and low-impact
   journals are fully acceptable and should outrank prestige targets with poor odds.
   At S20 put the substantive retain/combine/move rationale in the sealed target profile's
   `journal_adaptation_reason` while the initial integration copy remains pristine. When
   applying the adaptation at S21/S22, copy that rationale to the actual journal plan;
   later checks require the plan's own rationale. Display limits and science freezes remain.
4. Present the shortlist and wait for the user's choice. Do not default to the highest
   impact factor.
5. Write the actual next target to a task-local JSON, with ISSN, article_type,
   submission_stage and existing SCIE/JCR/integrity/guide fields. Run `journal.py begin`
   before fetching its official pages/PDFs. Use browser/registration fallback when needed;
   original snapshots remain under `project/08_submission/cache/`.
6. Write `guidelines_extract.md` with sourced sections for word limits, abstract, keywords,
   references, figures and legends, tables, supplements, statements, cover letter, required
   upload items and formatting.
   Check whether this selected journal explicitly requires a reporting checklist. Only if
   it does, record the current official form/link, relevant article type and exact upload
   requirement here and in submission_requirements.json. Do not attach a generic catalogue,
   generate every possible checklist, or turn a recommendation into a mandatory upload.
   Do not add an OSF registration requirement to an ordinary mining/retrospective study.
   Check supplement terminology, file inventory, and whether Excel is accepted for
   supplementary tables. Use the supplement rules in `reference/journal-adaptation.md`.
   Separate portal category names from instructions to add a list to the manuscript.
   Follow `reference/abbreviations.md` to capture separate rules for the title, abstract,
   main text, tables, figures, supplements and glossary in `target_journal.json`.
   Preserve the source text, applicability and strength of a restriction. A glossary and
   local definitions may both be required. Reassess the policy on each transfer.
7. Write `project/08_submission/docx_style.json`. Use the journal's explicit requirements
   for font size, spacing, margins and paper size. All text is always black and external
   hyperlinks are always removed. If the journal is silent, use these medical-manuscript
   fallbacks and record them under `fallbacks`: Times New Roman, 12 pt body, 12 pt bold
   section headings, 12 pt bold subsection headings, double spacing, 0 pt paragraph-after,
   1-inch margins, A4 paper. If a journal explicitly mandates a different font, its
   instruction overrides the fallback and `source` must quote it.
```
{
  "font_family": "Times New Roman",
  "body_font_pt": 12,
  "title_font_pt": 14,
  "section_heading_font_pt": 12,
  "subsection_heading_font_pt": 12,
  "line_spacing": 2.0,
  "paragraph_spacing_after_pt": 0,
  "margins_in": 1.0,
  "paper_size": "A4",
  "all_text_black": true,
  "external_hyperlinks": false,
  "source": "<official guideline URL and quoted rule, or journal silent>",
  "fallbacks": ["font_family", "body_font_pt", "title_font_pt", "section_heading_font_pt", "subsection_heading_font_pt", "line_spacing", "paragraph_spacing_after_pt", "margins_in", "paper_size"]
}
```
8. Read linked publication policies and run `tools/journal.py declarations`. Resolve each source
   and field under `reference/declaration-locations.md`. Distinguish mandatory content from
   prescribed placement, exact wording, visibility, required repetition and order. Record
   elective items and reasons explicitly. Check the word-count scope under
   `reference/journal-adaptation.md`. Complete source-bound `guide_rules` in submission_requirements.json, run `journal.py seal`
   and `journal.py check`, then derive a pristine journal-specific integration workspace from the accepted scientific
   freeze after the target journal, guideline snapshot and style file are final:
```
.\.venv\Scripts\python.exe tools/manuscript/journal_workspace.py init
.\.venv\Scripts\python.exe tools/manuscript/journal_workspace.py verify --require-pristine
```
   This copies the accepted manuscript, optional supplementary Methods, legends, captions and
   abbreviation statements into `project/08_submission/integration/`. All journal-specific
   content changes now occur there, never in `project/07_manuscript/`.

Before leaving S20, write `08_submission/submission_requirements.json` as described in
`reference/efficient-quality.md`: exact required upload roles, article type, blinding rules,
and sourced main/abstract word-count scopes and limits. Do not produce submission files
until the user has confirmed the journal and administrative facts are available.
An explicitly required reporting form is prepared at S23 using integration sources. If it
exposes a real scientific omission, use the existing scoped correction/reapproval route;
never invent a performed method or silently change the frozen scientific master.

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

## Hard rules
- Never state indexing, quartile, fees, turnaround or format rules from memory.
- Current SCIE status and a current JCR quartile are eligibility requirements; impact
  factor is not the ranking objective.
- The user chooses the journal.
- Formatting defaults are used only where the chosen journal is silent and are documented.
- `fallbacks` lists only the canonical JSON keys whose rules are silent; every other style
  value must be supported by the official `guidelines_url`, which is included in `source`.
- The S19 scientific freeze must verify unchanged before journal selection closes.
- For a later journal/article type/submission stage, run `journal.py begin --target-file`
  with its actual fresh target, then acquire/bind/seal its own guide. `init --replace` alone
  cannot carry a previous guide/style forward. Reuse author facts and scoped scientific sources.

## Close
```
.\.venv\Scripts\python.exe tools/wf.py decide journal_chosen "<journal>" --why "<user choice and acceptance-fit rationale>"
.\.venv\Scripts\python.exe tools/wf.py advance --note "target=<journal>; current SCIE/JCR verified; Word rules frozen; journal deltas=<...>"
```

## v1.14 execution update

Read `reference/quality-before-writing.md` at this checkpoint. Its sequencing, source-based
declarations, no free numeric whitelist, soft size budgets and exact current-version confirmation
supersede older conflicting instructions. Do not create external-review materials by default.

## Structural quality and bounded rework

Read `reference/structural-quality.md`. Use clinical display names and physical-size assumptions
before production. Percentage claims bind numerator, denominator and source percentage basis.
Every actionable point in every review section needs a stable ID and disposition, not only
the must-fix subset. Review neutral actual artifacts; don't prime with the writer's conclusion.
Use read-only rework preview and actual scoped checks; never infer scientific change from a
publication label number or silently invalidate author approval. Existing privacy, freezes,
scope-specific abbreviation checks, Word cleanup and final actual-page inspection remain in force.


