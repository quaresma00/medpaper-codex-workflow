# Codex capability integration

The pipeline is the only orchestrator. Skills, plugins, browser tools, and local applications
are capability providers inside the active stage; they never replace its state, paths, or
gate. This rule avoids maintaining a brittle blacklist of product names.

The user-level `$medpaper` Skill is the global launcher. Once a workspace exists, this
repository's `medpaper-codex-pipeline` Skill and `AGENTS.md` carry the same stage loop. The
repository Skill disables implicit invocation so it does not compete with the global launcher;
it remains available for explicit use and as the workspace-local operating contract.

## Native execution contract

The installed `medpaper` launcher resolves the exact workspace; `wfcore.state.State` stores
its state, `pipeline.toml` owns the 25 stages, and `wfcore.gates` runs their registered checks.
There is no second model provider, external IDE scheduler or hidden global active-study pointer.
Keep these decisions inside Codex and this project. Use available host tools by their actual
schemas rather than inventing CLI commands for subagents or browser interaction.

Independent review requires a real separate Codex agent and source-bound report. If the host
cannot supply one, leave that review pending. Browser authentication/human verification uses
the host's actual takeover mechanism before asking the user to operate the window. The local
handoff record only remembers the pause; it does not operate the browser.

`tools/install_codex_skill.py` installs the release and its matching launcher/instructions at
`$CODEX_HOME/skills/medpaper` (default `~/.codex/skills/medpaper`). The launcher never downgrades
a newer study engine, never resets a study to start again and never replaces user helper
folders. Obsolete engine files are retired only if the previous release owns their exact bytes.
Existing stage IDs and gate pins preserve Codex study compatibility; they are not external IDE
adapters. Installation runs real smoke checks. Full regression tests remain a release duty.

## Literature and full text

For processing/statistics/graphics, read `r-first.md`: Python may process data, mature R
methods should be evaluated deliberately, and new publication graphs default to R. R
graphics use the managed runner plus measured/visual QA. Approved Matplotlib figures and
justified exceptions use their actual Python source, deterministic export and the same
medical/visual reading; no external editor or desktop handoff is required. Reuse approved numerical results;
do not run a second model merely because another plotting language is used.

PubMed records produced by `tools/pubmed/` are the authoritative metadata trail.
Scholarly-search skills, deep-research tools, SciSpace, Consensus, or similar services may
surface candidates, but their titles, identifiers, abstracts, and claims are discovery input
only. Re-fetch every selected record with the pipeline client, cache the raw response, add it
to `library.json`, and run `tools/pubmed/verify.py` before citing it.

Verification is evidence-based and fail-closed. The verifier performs a fresh PubMed EFetch,
stores the raw XML, records its SHA-256 and the parsed record fingerprint, binds the receipt to
the exact current `library.json`, and compares PMID, DOI, PMCID, title, journal, year, the full
ordered author list, actual abstract text and PubMed status. A genuine no-abstract record
stays a candidate until readable, identity-confirmed, hash-valid full text is registered;
register it after adding its metadata and before formal verification. Leave absent abstracts
empty and do not treat a summary or link as source text. The S13 `reference_provenance` gate makes a
second live EFetch and repeats those comparisons independently; the same live gate recurs at
later manuscript, human-review, package and final-audit checkpoints so post-S13 tampering is
also caught. `verified: true` is not
trusted by itself; ad-hoc scripts must never write the library, receipt, BibTeX or RIS files.
The four reference-integrity gates are not waivable with `wf advance --force`. If NCBI is
unavailable, S13 stays blocked instead of accepting a local substitute.

### Repairing previously mis-extracted identifiers

Only the primary article's `PubmedData/ArticleIdList` supplies PMCID and fallback DOI;
`ELocationID` is read from its own `MedlineCitation/Article`. Identifiers inside a
`ReferenceList`, including nested lists, belong to cited papers. An absent primary
PMCID stays empty. Acquisition and independent verification enforce this separately.
For a book record, only its direct `BookDocument/ArticleIdList` and
`PubmedBookData/ArticleIdList` supply identifiers; its cited books are excluded too.

Updating the engine does not rewrite an existing library. If an older engine already
stored a cited paper's identifier, use the managed refresh for the affected existing
PMIDs, from the active project's configured workflow environment:

```powershell
.\.venv\Scripts\python.exe tools\pubmed\build_library.py --refresh-identifiers <PMID1,PMID2>
if ($LASTEXITCODE -ne 0) { throw "Identifier refresh failed; stop before verification." }
.\.venv\Scripts\python.exe tools\pubmed\verify.py
```

The refresh makes a new EFetch request, preserves its XML, checks the exact requested
PMIDs and source identity, and changes only DOI/PMCID plus their retrieval location/time.
It preserves citekeys, bibliographic content, user notes and unrelated entries, regenerates
BibTeX/RIS, and removes stale `verified.json`; it never grants verification itself. A
non-identifier metadata change or retraction aborts the batch for reviewed correction.
An ordinary `--add-ids` skips existing PMIDs and therefore cannot perform this repair.

At a review checkpoint, open a scoped references revision owned by `S13_reflib` using
the existing `rework.py` route before touching a frozen scientific master. Include
`library.json`, `refs.bib`, `refs.ris`, and `verified.json` in its actual output scope.
The repair does not rewrite the scientific freeze or retain old approval for changed
sources; revalidate the affected references and dependants through that revision.
Never hand-edit identifiers, weaken the identity check, or set `verified` to true.

For full text, prefer verified public/author-repository and configured authorized routes;
do not stop at the first failed OA lookup. Use available scansci-pdf sources, including this
user's explicitly selected Sci-Hub route, with actual source/identity checks. This does not
authorize installing Tor/proxies, bypassing account authentication or capturing credentials.
Use the bounded exposed download API rather than auto-setup/smart tools that silently change
networking. Browser login/cookies need actual consent and never enter project files or logs.
If all relevant attempts fail, request the specific necessary PDF from the user; a link or
abstract does not count as deep reading. See S15 for truthful external access categories and
recording actual failed attempts. Register an acquired local file with:

```powershell
.\.venv\Scripts\python.exe tools\pubmed\fulltext.py register `
  --citekey <verified-citekey> --file <local-pdf> --access oa `
  --source-url <source-url> --route scansci-pdf
```

Use `--access authorized --authorization-note "..."` for an institutionally obtained file.
Registration copies the file into `06_refs/fulltext/` and writes a hash and retrieval record.
Only registered local full texts with substantive notes count toward S15.

## Data acquisition helpers

Data APIs, database clients, repository downloaders and browser tools may transport data at
S04, but they may not choose a smaller analytical dataset for convenience. The S03 plan fixes
the complete protocol-defined universe and the query/filter scope first. S04 then preserves
the source-total response, every payload/page needed to recount received records, and the
terminal pagination response under `02_data/raw/`; retrieval code belongs in
`02_data/acquisition/`.

Run `tools/data_manifest.py init`, fill the source and count-evidence entries, then run `sync`
and `verify`. The gate recomputes raw and acquisition-code hashes, independently counts the
declared raw evidence, reconciles expected/requested/received counts, checks the last cursor,
and detects common acquisition caps such as `LIMIT`, `head()`, `sample()` and first-N slices.
Chunk or page size is allowed only when all chunks/pages are retrieved. A schema pilot is
non-analytic and must be followed by the full fetch. A protocol sampling design needs the
user's explicit recorded authorization. If the source—not the agent's time,
tokens, context or compute—blocks full access, stop for the user's explicit authorization and
document the resulting population/bias. See `reference/data-acquisition-integrity.md`.

## Tables, figures, documents, and PDFs

- S10: generate XLSX files with `tools/tables/threeline.py`. Then use the standalone
  spreadsheet workflow to render and inspect every sheet. Fix the source data or writer,
  regenerate, and record `tables_visually_confirmed=YES`; do not hand-format around a defect.
  Supplementary tables also belong in this separate three-line workbook, never embedded in
  supplementary Methods.
- S11: generate figures with `tools/figures/`, pass deterministic QC, and open every PNG for
  visual inspection. ImageGen may act as a second critic for legibility, clutter, hierarchy,
  contrast, clipping, text density, and journal-native appearance. Its output is advisory:
  it must not redraw, regenerate, inpaint, or directly edit a statistical plot. Apply accepted
  fixes in plotting code, re-render, and inspect the actual new PNG. Image-generation tools
  are never substitutes for statistical plotting or the required human-visible review.
- S18: spawn exactly one independent subagent to audit the frozen `full_manuscript.md`,
  optional supplementary Methods, every table and the actual rendered figures. It is a read-only publication-readiness
  reviewer, not a second orchestrator or writer. Preserve its verdict for the user's S19
  review.
- S19 and later revisions: use S19 as the repeatable scientific-content review loop and S24
  as the repeatable journal-package review loop. Read `reference/rework-routing.md`, persist
  the verbatim feedback and one interpretation with `tools/rework.py batch`, and resume from
  `tools/rework.py status` after context compaction. Call owner rules in place at the review checkpoint,
  rebuild only its actual dependants, and preserve unaffected hash-matched evidence. Token
  efficiency comes from scoped reads and dependency-aware rebuilds, never from dropping an
  affected request, gate, validation or review. The assembled manuscript must match its
  component Markdown at S19; do not patch it as a detached final file.
  Run `rework.py check` before marking/closing. Do not reset the stage tail or rely on typed
  validation labels. Read S07's reader contracts and S18's exact input-hash/comprehension rules.
- S19 and explicitly requested S24 independent pre-reviews follow `reference/review-rounds-and-word-tables.md`: independent read-only subagent
  rounds, safe main-agent scoped corrections, one report of changes/unadopted reasons and
  one another-round question. No review ZIP. Present exact artifact/report paths; wait for
  explicit no-further-review approval bound to the current closed round. Scientific freeze
  hashes the accepted sources, scientific artifacts, references and actual approved round/report.
- S20-S22: verify the scientific freeze and run
  `tools/manuscript/journal_workspace.py init` after the journal is chosen. The derived
  `08_submission/integration/` files are the only editable source for journal-specific
  wording, abstract organization, title page and declarations. Switching journals starts a
  new derived integration copy and may archive the previous generated attempt. A true
  scientific correction must invalidate the old S19 approval, return to its earliest source,
  and repeat S19 review and freeze.
- S23: build each journal-required narrative upload with
  `tools/manuscript/build_docx.py`, including the cover letter and supplementary Methods.
  The builder wraps Pandoc/citeproc, applies the sourced journal style (Times New Roman
  fallback), forces black text, removes hyperlinks, and maps every Markdown heading to the
  Normal-based `SectionHeading` style. Its XML pass removes `keepNext`, `keepLines`,
  `pageBreakBefore`, `outlineLvl`, and paragraph borders from every Word part, eliminating
  the black-square pagination controls and foldable outline. It rejects duplicate Figure
  legends titles, table-bearing supplementary Methods, and Markdown thematic-rule residue.
  Use the document workflow and Microsoft Word to render
  and inspect every DOCX. If the journal requires a PDF, use the PDF workflow for rendering
  and QA. Record defects and resolutions in `08_submission/submission_qc.md`; do not change
  facts during layout repair.
- S24: present the complete upload bundle and guideline extract to the user. Preserve manual
  edits, reconcile scientific-content changes to their canonical sources, rerun affected QA,
  ask for an explicit request to run the final independent reader/editor review, then use
  `tools/package_review.py freeze` to hash the exact package and evidence accepted for review.
  Verify `package_content_baseline.json`: Word-only layout changes are allowed when visible
  text is unchanged; any visible-text drift must return to its source and be rebuilt at S23.
- S25: verify the freeze and spawn exactly one independent read-only subagent. It must inspect
  the actual files first as a new scientific reader for unclear content, then as an editor for
  low-level errors, and finally against the cached official journal guide for omissions and
  cross-file mismatches. It writes the declared audit report without editing the freeze. A
  changed freeze or non-`PASS` verdict returns to S24; do not repeatedly audit an unchanged
  package.

## Analytical and review helpers

Study-design, sample-size, de-identification, codebook, statistical, and
peer-review skills may provide advice or code during the matching stage. Their work is valid
only when it is reproducible, stored under the stage's declared paths, and accepted by the
pipeline gate. A helper must not start a separate project, write several manuscript sections
at once, or create a second reference library or submission manifest.
Reporting-form helpers are used only after S20 when the selected journal explicitly requests
that form; do not invoke them during intake, research planning or scientific writing.

## Plugins

Plugin output follows the same rule as local-skill output. A plugin may help discover sources
or inspect an artifact, but external content is not evidence until it passes the pipeline's
provenance checks. Never send patient-level or private data to a plugin without explicit user
authorization and a documented de-identification decision.
