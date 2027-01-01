# S13 - Build the verified reference library

## Purpose
Complete the S07-seeded library according to the project's genuine argument needs, verified
against source APIs. No universal total or chapter minimum substitutes for coverage.
Everything the Introduction and Discussion say about the literature comes from here.

Report actual distinct search PMIDs, verified articles, reading notes, located arguments
and citations separately. Check the S07 lock's floor_origin before describing a minimum.
Only author_request with the original words is an author requirement.

For projects pinned at 1.42 or later, use [literature tracing](../../reference/literature-tracing.md).
Inspect the full returned PubMed union with `tools/manuscript/maturity.py --literature`.
Screen all strategies, including truncated results. Complete relevant follow-up searches
and trace the bibliographies of the close comparators before closing S13. A full library
still fails if a material counterexample is unresolved. Retain the actual topic terms,
version links, limitations and source decisions in the existing usage.json.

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
6. Check the search in reverse. Read the nearest papers, counterexamples, guideline
   updates, original method reports and direct clinical validation where relevant. Look
   for a source that changes novelty, the comparator, the outcome or the limits of the
   inference, even if its claim was absent from the plan. Search further while a material
   gap remains. Distinguish duplicate identifiers for one article from multiple reports
   of a single study.

## Evidence decisions for new 1.38 scientific manuscripts

Keep these decisions in the existing `06_refs/usage.json`. Preserve its other fields.
The S13 gate checks pool evidence and source identities. It does not require unwritten
prose. S17 checks the corresponding passages in the assembled manuscript.

- **Material studies.** The review automatically includes S02 cited discovery records,
  S07 comparators including the closest paper, and S15 selections once read. Add further
  material studies to `priority_sources` as a list of citekeys or discovery keys
  (`pmid` followed by the PMID). A discovery-only hit needs the recorded search and
  original EFetch XML. To cite it, add and verify it, then use the library citekey.
- **Sparse evidence.** Below the default search signal, first broaden the strategy.
  Use `tools/pubmed/client.py search --query "<strategy>" --retmax <sufficient size>`
  to screen without adding irrelevant entries. In `scarcity.searches`, list the
  `cache_file` paths from the scan manifest for the original and expanded strategies.
  Use distinct actual queries with distinct translations and complete result sets,
  including a relevant study in the library. Recover missing batches or partition
  truncated searches into complete searches. In `scarcity.expansion` describe how the
  scope changed. On 1.42+ group unrelated topics in screening.other_topics and
  resolve each material lead in source_review. Earlier projects retain per-PMID
  scarcity.excluded. Explain unresolved uncertainty in
  `scarcity.limitations`. Check search relevance and selection by reading the records.
  This route cannot waive an explicit `targets.reflib_min`, a declared
  `adaptation.references.library_floor` or a previously locked minimum.
- **At assembly.** Use a planned role's exact cited passage when available. Otherwise
  set `source_review[key].passage` to the exact current claim in Introduction, Discussion
  or Methods. The closest paper needs an Introduction or Discussion anchor. Use the
  library key where available. For an uncited candidate, supply an exact short
  `excerpt` from its abstract or registered full text, a relevant `axis` (population,
  decision, comparator, outcome, time, method, design or setting), the concrete
  `difference` and the `implication` for originality or interpretation. A specific
  `uncited_reasons[key]` can also supply the difference. Set `decision` to
  `different_scope` for a genuine mismatch. For `covered`, name the substitute in
  `covered_by`, cite it in that passage and supply its own `replacement_excerpt`.
  Read both sources to determine whether the substitute actually supports the same
  comparison and outcome. Revise the claim or cite the missing study if it does not.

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

