# S13 - Build the verified reference library

## Purpose
Complete the S07-seeded library according to the project's genuine argument needs, verified
against source APIs. No universal total or chapter minimum substitutes for coverage.
Everything the Introduction and Discussion say about the literature comes from here.

## Procedure
1. Plan the coverage before searching. The library needs to support: the clinical problem
   and its burden, what is already known, the prior work this study extends, the
   methodological citations already used in Methods, the papers your findings agree with,
   the papers they disagree with, and the guideline/definition sources.
2. Build it. Discovery tools may suggest titles, DOI values or queries, but they do not
   populate the formal library. The script searches, fetches full records, generates
   citekeys and caches every raw payload. It retains genuine no-abstract records as
   candidates; inclusion in this file does not itself authorize citation:
```
.\.venv\Scripts\python.exe tools/pubmed/build_library.py --add-query "<uncovered argument area>"
.\.venv\Scripts\python.exe tools/pubmed/build_library.py --add-ids 12345678,23456789
```
   Review any cited keys reported missing. Resolve each to the actual article and add
   its PMID, or correct the source citation. A citekey alone cannot identify an article.
   For a no-abstract record, obtain and register its legal full text before verification:
```
.\.venv\Scripts\python.exe tools/pubmed/fulltext.py fetch --citekey <generated-key>
```
   Use the existing `register`/identity-confirmation route in `reference/codex-integration.md`
   for an acquired local file. Registration needs the candidate library identity, not prior
   verification. A missing full text is an explicit evidence gap; do not invent an abstract
   or silently substitute a less relevant citation just to pass.
3. Verify every entry against the source of record. This is what makes a citekey usable:
```
.\.venv\Scripts\python.exe tools/pubmed/verify.py
```
   This command always performs a fresh PubMed EFetch, compares PMID, DOI, PMCID, title,
   journal, year, volume, issue, pages, the complete ordered author list and actual abstract text, and writes
   `06_refs/verified.json` together with
   the exact `library.json` hash and hashes/fingerprints of the cached raw PubMed XML.
   Confirm the stored proof by running:
```
.\.venv\Scripts\python.exe tools/pubmed/verify.py --check
```
   `verified: true` by itself has no authority. The S13 gate independently contacts PubMed
   a second time and recomputes the comparisons. If NCBI cannot be reached, the gate fails
   closed; it must never be replaced with a handwritten boolean, fabricated DOI, copied
   metadata, or an alternate script. Failed entries remain unusable. Resolve missing
   evidence or use `verify.py --quarantine` to isolate failed entries, then verify the
   remaining library. Never hand-patch bibliographic fields.
   Read PMCID/fallback DOI only from the primary article's own identifier list, never
   from its ReferenceList. If an old engine stored cited-paper identifiers, use the
   managed `build_library.py --refresh-identifiers <existing-PMIDs>` repair described in
   `reference/codex-integration.md`, then run fresh verification again. Preserve citekeys;
   other bibliographic changes require reviewed correction. A frozen project needs the
   existing scoped references revision, not a reset or overwritten scientific freeze.
   S25 also always performs a new independent live check. Intermediate gates may reuse
   hash-bound independent live XML for at most 24 hours only while all identities match.
4. Acquisition already exports both formats. If an export needs regeneration, this command
   preserves the verified library and its receipt. Never hand-edit the exports:
```
.\.venv\Scripts\python.exe tools/pubmed/build_library.py --export
```
5. Read the source abstracts, or the registered full text when no abstract exists. Update
   `03_analysis/notes.md` (`Introduction points`,
   `Discussion points`) with what the literature actually says, tagging each point with the
   citekey that supports it. The Introduction is written from these notes plus the
   source content, so vague notes here become vague prose later. Detailed method or numerical
   claims require the relevant full text regardless of abstract availability.

## Outputs
- `06_refs/library.json`
- `06_refs/verified.json`
- `06_refs/refs.bib`
- `06_refs/refs.ris`

## Hard rules
- **Real identity and readable evidence.** A record without a PubMed abstract may be cited
  only with registered, identity-matched, hash-valid full text. A link, notes stub or AI summary
  is insufficient. Leave its abstract empty; never supply synthetic content in a source field.
  Both abstract text and bibliographic metadata must match independently fetched PubMed records.
- Never invent, guess or "reconstruct" a citekey, PMID, DOI, title, journal or year.
- Never write or modify `library.json`, `verified.json`, `refs.bib` or `refs.ris` with an
  ad-hoc script. Only `tools/pubmed/build_library.py` and `tools/pubmed/verify.py` may produce
  them. A green Pandoc build is not evidence that a citation exists.
- A plugin result becomes citable only after the bundled tools independently fetch and
  verify it into `library.json` and `verified.json`.
- Never pad or lower configuration to pass. Complete the sealed benchmark's required
  argument-source mappings with real selected references; record genuine coverage gaps.
  Library size, main citations, chapter citations and supplement citations are different.
- Retracted or expression-of-concern records must be flagged in `library.json` and not
  cited as evidence.

## Close
```
.\.venv\Scripts\python.exe tools/wf.py advance --note "library: <n> fresh-PubMed-proven entries with readable source evidence; independent live gate passed; coverage gaps: <...>"
```

