# Install and operate medpaper-codex

## Requirements

- Windows PowerShell
- `uv`
- Python 3.13 (installed or provisionable by `uv`); the pinned science dependencies require at least 3.12
- Network access for current literature, indexing, journal, and open-access checks
- Pandoc and Microsoft Word for final DOCX rendering/visual QA; R is the default for new medical figures, with a recorded reason for an applicable Python exception

## Bootstrap

From the extracted repository root:

```powershell
uv run --python 3.13 python bootstrap.py
```

Bootstrap creates `.venv`, installs the pinned packages, initializes `project/`, runs
`wf doctor`, and runs isolated installation smoke checks for state/gates and Office I/O.
It fails immediately if a required step fails. The full development suite runs before
release, not at every study startup. Maintainers may explicitly use `bootstrap.py --full-selftest`.

Set credentials in the process or user environment, never in repository files:

```powershell
$env:NCBI_API_KEY = "<your NCBI API key>"
$env:NCBI_API_EMAIL = "you@example.org"
```

`NCBI_API_KEY` is optional. On Windows, persist it with
`[Environment]::SetEnvironmentVariable('NCBI_API_KEY','<your key>','User')` outside the
repository. The bundled PubMed client reads that current-user setting even when the desktop
app still has an old process environment. No key belongs in a Skill, ZIP, GitHub or study file.
`NCBI_API_EMAIL` is needed for Unpaywall requests. Other tools may require restarting their
process to observe a changed environment; this workflow never prints the credential.

## Codex discovery

Codex discovers the repository-local Skill at
`.agents/skills/medpaper-codex-pipeline/SKILL.md` and the repository instructions in `AGENTS.md`.
Open the repository root as the Codex project and invoke `$medpaper-codex-pipeline` explicitly.

For machine-wide use, install the companion user Skill as
`%USERPROFILE%\.codex\skills\medpaper` (or `$CODEX_HOME/skills/medpaper`). Run
`tools/install_codex_skill.py` with the repository interpreter after building the release.
It carries this clean ZIP as a versioned asset and
can initialize a new `medpaper-study` workspace under any current Codex project without
depending on this source checkout. Restart Codex after installing or updating a user Skill.

## Start or resume

Place the idea Markdown file in `project/00_input/`, then ask Codex:

```text
$medpaper-codex-pipeline
Start or resume this project. Run status first and follow only the active stage card.
The research idea is in project/00_input/idea.md.
```

From any other project or task, use the global starter:

```text
$medpaper Start a new pipeline for: <research idea>
```

The literal text `/medpaper pipeline <research idea>` is also routed to `$medpaper` by the
global Codex instructions on this machine. It is a text alias, not a native slash-menu entry;
the supported explicit invocation remains `$medpaper` (or selecting it from `/skills`).

The command loop is:

```powershell
.\.venv\Scripts\python.exe tools\wf.py status
.\.venv\Scripts\python.exe tools\wf.py card
.\.venv\Scripts\python.exe tools\wf.py check
.\.venv\Scripts\python.exe tools\wf.py advance --note "specific handoff note"
```

User feedback uses a scoped `tools/rework.py` batch at S19/S24, not a `loop` or reset of
completed stages. Run owner rules in place and rebuild actual dependants. Use `clean` to
report undeclared files; inspect the report before using `clean --apply`.

At S04, a raw file is not enough to prove complete acquisition. The stage creates and checks
`02_data/acquisition_manifest.json`:

```powershell
.\.venv\Scripts\python.exe tools\data_manifest.py init
.\.venv\Scripts\python.exe tools\data_manifest.py sync
.\.venv\Scripts\python.exe tools\data_manifest.py verify
```

Every source must reconcile a machine-readable source total with the received raw payloads
and show terminal pagination. The workflow rejects convenience sampling, first-N retrieval,
fixed page caps and silently narrowed queries. This evidence gate cannot be waived with
`--force`; changing a census to a scientific sample and accepting a genuine external access
limit each require a separate explicit user authorization.

## Capability conflicts

The pipeline owns sequencing, paths, and gates. Other Skills or plugins may assist inside
the active stage only. Follow `reference/codex-integration.md`:

- scholarly-search or research tools discover candidates; pipeline retrieval and
  verification make them citable;
- actual external PDFs use the selected retrieval route (including a user-selected Sci-Hub
  route), truthful acquisition category and local registration; they are not automatically
  labeled OA or institutional access. No unrequested credential/network changes;
- spreadsheet, document, and PDF workflows render and visually inspect artifacts without
  starting a second manuscript workflow;
- ImageGen may offer a second visual critique of rendered scientific figures, but it must
  not redraw them; accepted fixes are made in plotting code and re-rendered;
- one independent subagent reviews the frozen full manuscript, optional supplementary
  Methods, tables and actual rendered figures at S18; it reviews only and does not rewrite the source;
- after S23 builds the journal package, S24 lets the user edit its content and formatting,
  obtains an explicit request for the final review, and freezes the exact reviewed revision;
  S25 then uses one separate read-only subagent to read the package as a first-time scientific
  reader, screen low-level errors as an editor, and audit the freeze against the official
  journal guide for omissions, noncompliance and cross-file mismatches;
- patient-level/private data stay local unless the user explicitly authorizes transfer.

Formal references are fail-closed. Candidate-search tools may suggest papers, but only
`tools/pubmed/verify.py` may create the verification receipt. It performs a fresh PubMed
EFetch and records the raw-XML hash, parsed-record fingerprint, and exact `library.json`
hash. S13 and S25 always separately re-fetch the PMIDs live; intermediate gates can reuse
hash-bound independent live XML for at most 24 hours while all identities still match.
Expired or changed evidence requires another live request and fails closed if unavailable.
A handwritten `verified: true`, a locally
fabricated DOI, or a green Pandoc build cannot satisfy these gates, and `wf advance --force`
cannot waive them.

The workflow chooses one title automatically, assembles `full_manuscript.md`, and presents
that file together with supplementary Methods, tables, rendered figures, verified BibTeX/RIS
exports and the independent verdict at S19. Genuine read-only subagent review rounds and
reports are bound to the current files; no routine review ZIP is generated. Codex shows exact
artifact/report paths, applies safe scoped corrections and remains at S19 until the user
explicitly says “我确认这一版” for the current version. Delivery, silence, thanks or a generic
“continue” is not approval. An external read-only review copy is produced only if requested.
Author and affiliation details are intentionally deferred until S21. S23 converts every
narrative upload—including the cover letter and supplementary Methods—to DOCX. The chosen
journal's explicit typography rules win; where it is silent the recorded fallback is Times
New Roman 12 pt, double spaced, black, with no hyperlinks or collapsible heading hierarchy.
All Word XML parts are stripped of `keepNext`, `keepLines`, `pageBreakBefore`, `outlineLvl`,
and paragraph borders; headings use the Normal-based `SectionHeading` style. Figure legends
have one section title and one title per figure. Supplementary Methods is prose-only: its
tables are delivered in the separate three-line supplementary workbook and Markdown thematic
rules are rejected before conversion.
Initial S24 review requires current-version author confirmation and an explicit final-review
request. S25 requires the genuine independent reader/editor/compliance verdict on that frozen
package. Defects use scoped corrections at the same checkpoint. Proven meaning-preserving
presentation amendments retain approval lineage; new science needs its affected scientific
review and approval. A change is not an instruction to repeat the entire stage tail.

User-requested revisions do not bypass the pipeline. `tools/rework.py` calls the source owner's
rules described in `reference/rework-routing.md` without rewinding the stage tail. Repeated feedback
is persisted as a batch at S19 for scientific content or S24 for the journal package. Run
`tools/rework.py status` after context compaction; it restores the exact feedback,
interpretation, atomic items, affected files and acceptance criteria without rereading the
entire conversation. Rebuild only the true dependency closure and reuse unchanged verified
evidence, but do not drop an affected gate or requested item for token efficiency. S19
requires the assembled manuscript to match its component Markdown. S23 captures DOCX
visible-text hashes with `tools/package_content.py`; S24 accepts a Word-only change as
formatting only when those hashes still match.
New rounds require `rework.py check` before closure. Source-based scoped S23 builds may renew
that baseline at S24 only with matching real builder receipts, never to bless manually changed
Word text. A renewed scientific approval resumes the journal-package dependency closure at
S24, preserving completed-stage history and unrelated integration edits.

## Verify or rebuild the package

```powershell
.\.venv\Scripts\python.exe tools\package.py
if ($LASTEXITCODE -ne 0) { throw "Release verification failed" }
.\.venv\Scripts\python.exe tools\install_codex_skill.py
```

Packaging refuses non-placeholder credentials and personal email addresses, runs the doctor
and offline tests, and excludes `.venv`, run state, caches, and user project data.

Release output stays in `dist/medpaper-codex-ready.zip`. The packager prunes environments,
studies and historical archives before enumeration and refuses linked release sources.
`wf timings --limit 10` reads actual gate and managed-process durations without rerunning
checks. Engine updates retire only unchanged files owned by the previous release.
