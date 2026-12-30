# S23 - Build and visually verify the submission package

Read `reference/source-aligned-validation.md`. Declare each real composed `build_entrypoint`
and all `source_files`; managed builders supply actual receipts. Freeze sources, build,
repair necessary layout, run `build_docx.py finalize`, render the resulting final bytes, then
bind the content baseline/portal fields. Never capture a new baseline after a failed build.
For separate main/supplementary legend uploads declare `legend_scope` and use that scope
in both builder and manifest audit. Office lock files, previews and evidence are not uploads.

## Purpose
Produce the exact files required by the chosen journal. All uploadable prose is delivered
as Word, with deterministic typography and no residual Pandoc/Word theme defects. This stage
builds the package; S24 is the user's final content/format review and S25 is the independent
journal-guideline audit.

## Procedure
Read `reference/content-aware-amendments.md`. Prefer deterministic staged builds. A local
`integration/csl_patch.json` changes only the derived CSL; test SAME real official-example
records with `csl_check.py`, never alter verified reference metadata to get a style match.
If the journal actually requires a Word reporting checklist, `checklist_docx.py` renders
its real item/location rows with fixed widths and no internal paths. Do not create one otherwise.
Use `preview.py` for a complete overview of Word-exported PDF pages; retain real detailed QA.
Check double-blind supplements and document metadata, not only the main manuscript.

1. Freeze the journal-required item list from `guidelines_extract.md`; do not add generic
   extras. Write the journal-specific cover letter source outside the bundle at
   `project/08_submission/cover_letter.md`.
2. Before building the title page, synchronize any existing reference-count field with the
   distinct citekeys actually used in `08_submission/integration/full_manuscript.md`:
```
.\.venv\Scripts\python.exe tools/manuscript/reference_count.py sync
```
   Use `sync --add` only when the official title-page instructions require that field. Do not
   derive it from the candidate literature-library size.
3. Build every prose upload with `tools/manuscript/build_docx.py`. For each journal-required narrative role (do not add roles absent from the guide):
```
.\.venv\Scripts\python.exe tools/manuscript/build_docx.py build --kind manuscript --input project/08_submission/integration/full_manuscript.md --output project/08_submission/bundle/manuscript.docx --style-config project/08_submission/docx_style.json --bibliography project/06_refs/refs.bib --csl <journal.csl>
.\.venv\Scripts\python.exe tools/manuscript/build_docx.py build --kind title_page --input project/08_submission/integration/title_page.md --output project/08_submission/bundle/title_page.docx --style-config project/08_submission/docx_style.json
.\.venv\Scripts\python.exe tools/manuscript/build_docx.py build --kind cover_letter --input project/08_submission/cover_letter.md --output project/08_submission/bundle/cover_letter.docx --style-config project/08_submission/docx_style.json
```
   If supplementary Methods exists, build it (or the journal-mandated combined supplement)
   as `.docx`. Convert every other narrative upload to `.docx`; do not leave cover letters,
   methods supplements or declarations as Markdown in the bundle. A journal-supplied fixed
   form may remain in the exact PDF/XLSX/DOCX format the journal requires.
4. The builder applies journal-specified size and spacing, with the recorded fallback only
   where the guide is silent. It forces all text black, removes hyperlinks, uses one
   font family throughout, and maps Markdown section headings to the Normal-based
   `SectionHeading` paragraph style. Across every Word XML part it removes `outlineLvl`,
   `keepNext`, `keepLines` and `pageBreakBefore`; visible headings therefore have neither a
   collapsible hierarchy marker nor the left-side black-square control indicator.
   It also converts Shift+Enter/text-wrapping controls to ordinary paragraphs and rejects the
   literal down-arrow character. Use blank lines for paragraph boundaries in Markdown and
   natural wrapping within paragraphs; never pad layout with manual line breaks.
5. Confirm manuscript order: author front matter unless double-blind; Abstract then Keywords;
   explicit References heading before the bibliography, then main tables each on a new page,
   then concise Figure legends as the final section. There must be exactly one
   `Figure legends` section title, exactly one heading per figure, and the legend body must
   not repeat `Figure N` immediately after its heading. Build separate figure
   legend Word files only when the journal explicitly asks. The main legends remain in the
   manuscript. A required inline-caption clause changes their position, independently of
   separate image uploads. Resolve any explicit inline table/image rule with exact current
   evidence through `submission_layout`, never the executor's preference.
6. Add figures and tables in the exact editable/separate forms required by the journal.
   Reconcile `journal.py supplements` against the actual manifest. When required, the Word
   builder appends this file list from the frozen upload plan. Do not type it into a legend.
   For `supplementary_tables`, use `journal.py supplement-tables --output <project-relative XLSX> --apply`.
   Inspect each real sheet and its print preview. Follow `reference/journal-adaptation.md`.
   Never omit the supplementary file. Supplementary Methods must contain prose only and no
   Markdown horizontal rules. Put every supplementary table in the separate three-line
   workbook under `04_tables/supplementary/` and deliver it in the selected journal's required
   table format (native three-line Word when required, otherwise XLSX); the
   supplementary-Methods DOCX audit rejects embedded Word tables. Write
   `08_submission/evidence/SUBMISSION_CHECKLIST.md` and `bundle/manifest.json`;
   every bundle upload is listed with its role, exact guideline rule and `source_files`
   dependency list. Keep renders and backstage QA outside the upload folder.
   Main author front matter and any required title-page upload derive from author_info.json;
   the title_page command above is conditional on blinding or an explicit separate-upload
   requirement. Use Supplemental_File_<n>_<description> names for supplements unless explicitly
   mandated otherwise. Do not create an extra title page or embed images for convenience.
   **Combined supplementary figures, only when appropriate to the current upload list.**
   Keep the reviewed complete legend chapter in the integration source. For split delivery
   add `--legend-scope main` to the manuscript build and set its manifest item to
   `"legend_scope":"main"`. Leave all prose references intact. Build the supplement from
   the same approved legends in `integration/figure_legends.md` (one Figure legends H1,
   numbered Figure S1, Figure S2 subheadings), in journal plan order. Confirm the source
   agrees with the S captions in the integration manuscript. Use the current journal's
   bibliography/CSL if those captions cite literature. Example for an uncited supplement:

```powershell
.\.venv\Scripts\python.exe tools/manuscript/build_docx.py build --kind supplementary_figures --input project/08_submission/integration/figure_legends.md --output project/08_submission/bundle/Supplemental_File_1_Supplementary_Figures.docx --style-config project/08_submission/docx_style.json
```

   Use the next correct supplement number and manifest role `supplementary_figures`. The
   builder places each actual planned raster above its own legend and records the real
   sources. Read the rendered pages for scale, legibility and page breaks. For a required
   PDF, export the checked Word through Word or use the journal's required production path,
   then review the actual PDF pages. Only the required format goes in the upload list.
   If the journal wants separate images, use those slots and retain the required caption
   destination. Never create an extra combined document just to satisfy a default.

7. After all affected DOCX files are final, derive portal text/counts from them:
```
.\.venv\Scripts\python.exe tools/manuscript/submission_fields.py
```
   This reads the final DOCX and unified administrative facts; it does not use Markdown word
   counts. Check any journal-specific Word/portal counting convention before confirmation.
   Run the structural Word audit:
```
.\.venv\Scripts\python.exe tools/manuscript/build_docx.py audit --manifest project/08_submission/bundle/manifest.json --style-config project/08_submission/docx_style.json
```
8. Read `reference/efficient-quality.md`. For a feedback batch, record the build scope with
   `tools/rework.py build`; default to at most two full build cycles, then targeted correction.
   Render every new/changed final DOCX with Microsoft Word or the Codex document workflow and inspect
   the title/abstract, heading transitions, first/last pages, references, figure legends,
   tables, symbols, page breaks and missing glyphs. Fix the source or builder and rebuild
   only affected files.
9. After visual corrections are complete and the manifest and all DOCX files are final, bind
   their visible text to this legitimate S23 build:
```
.\.venv\Scripts\python.exe tools/package_content.py capture --project project
```
   When S23 is being rerun after a source-routed correction, use `--replace`. Capture is refused
   outside S23. This baseline permits later Word layout edits while detecting any direct text
   edit or an upstream source change that was not rebuilt.
10. Write `submission_qc.md` with `Rendered files inspected`, `Citation and cross-reference
   checks`, `Typography and hyperlinks`, `Tables and figures`, `Defects resolved`. Record
   `submission_files_visually_confirmed YES`, then clean temporary/orphaned files.
11. Run `tools/submission_qc.py measure` on final files. It updates only its marked measured
    block in the internal evidence checklist, preserving manual visual findings. Run the same
    receipt verification at S24/S25; unchanged file/rule hashes reuse real measurements.
    Read `reference/review-rounds-and-word-tables.md` for native Word table sheets/ranges,
    per-table orientation, continuous page numbers and truthful reading-copy handoffs.

## Outputs
At handoff list portal-only tasks separately: actual upload slots/article type, coauthor
approvals, unresolved user-owned compliance items and final Submit. Never mark these done
merely because local files exist; never draft an AI-use disclosure without the exact request.

- A journal-requested reporting checklist only if explicitly required in the sourced upload
  list; complete that specific current form from actual integration content, with truthful
  locations/inapplicability. Otherwise create no reporting checklist. This is separate from
  the small internal SUBMISSION_CHECKLIST.md used to hand off the actual upload files.
- `08_submission/cover_letter.md`
- `08_submission/evidence/SUBMISSION_CHECKLIST.md`
- `08_submission/portal_fields.json`
- `08_submission/bundle/manifest.json`
- `08_submission/package_content_baseline.json`
- `08_submission/submission_qc.md`
- the journal-required Word, figure, table and supplementary upload files

## Hard rules
- Pipeline-authored bundle-facing narrative files are DOCX, never Markdown; journal-supplied
  fixed forms retain their mandated non-Markdown format.
- All text is black; no external hyperlinks; no Aptos/theme-font leakage when the selected
  font is Times New Roman; no outline numbering, `outlineLvl`, `keepNext`, `keepLines`,
  `pageBreakBefore`, paragraph-border residue or collapsible heading level in any Word XML.
- `References` and actual figure captions must be visible in the manuscript. `Figure legends`
  is a single final heading by default; an explicitly required inline-caption policy removes
  that empty end heading and places the actual captions at their planned first-citation anchors.
- Any title-page reference count must equal the distinct citations actually used in the
  journal integration manuscript; both the Markdown source and generated Word title page are checked.
- Figure legends identify and decode the display without retelling the results. Under
  `reference/abbreviations.md`, read each display with its own notes and each separate
  supplement independently. Inspect labels inside the actual images. Verify required
  local definitions and the glossary independently, including any links to that glossary.
  No extracted text means that visual inspection is needed.
- Use `reference/declaration-locations.md` to check each required or elected statement
  in the actual files, including repeated destinations and visible headings. Check for
  missing text, contradictory duplicates, empty groups and identity leaks. Retain actual
  destinations and any pending portal tasks for the existing S24 review summary.
- Never invent reviewer contact information or an AI-use disclosure.
- Do not infer final user approval from this build/QA stage. Present the complete package at
  S24 and preserve any user edits made there.
- Never recapture the visible-text baseline merely to accept a content edit made directly in
  Word. Route content changes to their source; use the baseline only to permit format-only edits.
- Every journal-adapted narrative upload is built from `08_submission/integration/`. Never
  rebuild from or modify the frozen `07_manuscript` master for this journal's package.

## Close
After final cleanup, rendering and cross-file QA, complete actual-upload executor acceptance:
`tools/manuscript/benchmark.py accept --layer journal --final --review <findings.json>`.
Inspect actual references/numbering, each main/supp legend, declarations and upload association.
Do not present routine defects to the user as a finished package or call generation submission.

```
.\.venv\Scripts\python.exe tools/wf.py advance --note "submission package built and visually verified; Word typography/link/heading audit passed; ready for user package review"
```

## Medical-reader presentation

Read `reference/medical-reader-presentation.md`: check actual clinical labels, counting units,
denominators, statistical marks and state distinctions, table footnotes and figure decoding.
Retain necessary methods; do not imply prespecification or change counts by renaming units.
Use the existing acceptance/review, not an additional audit. At S23 verify actual rendered
Word pages and journal-directed legend/figure placement; don't reintroduce forbidden controls.

