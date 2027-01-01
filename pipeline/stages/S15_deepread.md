# S15 - Read argument-bearing full texts before Introduction and Discussion

Verify the registered article's own identity, file hash and readable body before
taking notes. An abstract alone cannot stand in for the selected full text.

Registration also checks the acquired article's own identity. Do not accept a DOI found
in a bibliography as proof. For PDF/title-only cases, inspect the actual first page and
get explicit reader confirmation; `fulltext.py confirm --citekey KEY --confirmed-by NAME
--identity-note "concrete title/authors/identifier evidence"` records that confirmation,
not an automatic AI verdict. Wrong identities block; never invent user confirmation.

## Purpose
After S13, read the sources needed for the Introduction's clinical premise and evidence gap,
then for real method/result comparisons and competing explanations in Discussion.
Reuse the S07 full texts already read; obtain further sources only for unresolved arguments.
There is no fixed deep-read quantity; substantive coverage, source identity and notes matter.

For 1.42+ apply [literature tracing](../../reference/literature-tracing.md) to each new
selected paper's bibliography before drafting. Reuse unchanged comparator readings.
Check any direct precedent, contrary evidence, original method or repeated relevant report
against its own source. Add new articles through the managed library and fresh verification.
Preserve previous searches. Revisit only the affected argument unless its scientific
meaning changes. S15 reruns coverage on the expanded evidence without requiring draft prose.

## Procedure
1. Select papers that those arguments genuinely depend on. Record `sections` as
   `["introduction"]`, `["discussion"]` or both in the existing index, according to actual
   use. An older selection with no field retains its Discussion role. Typically include:
   - the closest prior study on the same question (whatever the direction of its result),
   - the study that most disagrees with your finding,
   - the methodological reference your approach stands on,
   - the largest or most authoritative study in the area,
   - the paper a reviewer will ask "why does your result differ from this one".
   Selection is by argumentative need, not by impact factor.
2. Fetch actual full text, reusing valid prior files. For visual/full-PDF reading use `--require-pdf`:
```
.\.venv\Scripts\python.exe tools/pubmed/fulltext.py fetch --citekey smith2023 --citekey lee2021
```
   It tries Europe PMC / PMC, Unpaywall and OpenAlex, saves the PDF or XML to
   `06_refs/fulltext/`, and records the route, access basis and file hash in
   `06_refs/fulltext/retrieval_manifest.json`.
3. If built-in routes fail, continue through available scansci-pdf sources, publisher/author
   repositories and currently authorized institutional access. Verify the actual access basis
   per project. A template, search request or previous user's choice grants no permission.
   Obtain explicit consent before login or cookie handling. Never change network settings. A failed unchanged route is not
   retried blindly. Inspect the actual tool outcome; never invent download/reading success.
   Register the acquired local copy before reading it:
```
.\.venv\Scripts\python.exe tools/pubmed/fulltext.py register --citekey smith2023 --file "C:\path\paper.pdf" --access oa --source-url "https://publisher.example/article" --route scansci-pdf
```
   For institutional access, use `--access authorized --authorization-note "<basis>"`.
   For an external copy whose OA/institutional basis is unestablished, use `--access external`
   with `--authorization-note` recording the real user-selected route; that is not a claim
   about its license. All article identity/hash/body checks remain. Browser login or cookie
   access still needs actual authorization. Record an actual failed external attempt with
   `fulltext.py attempt --citekey KEY --route <actual-route> --outcome <actual-outcome> --note
   "<concrete outcome>"`. If the needed PDF remains missing, ask for its exact title/DOI and
   the argument/display it supports. Pause only dependent writing; do not silently omit a
   key comparison or replace it merely to pass. HTML/XML can support genuine text reading,
   but cannot satisfy a requested PDF or inspection of inaccessible figures.
4. Read each registered local full text and write structured notes to
   `06_refs/deepread/<citekey>.md`:
```markdown
# <citekey> - <short title>
## Design and population
## What they did differently from us
## Their key numbers
## How this supports or contradicts our finding
## What a reviewer would take from this
```
   Notes must be substantive; the gate rejects notes under 400 characters as evidence that
   no real read happened.
5. Index them in `project/06_refs/deepread/deepread_index.json`:
```json
{"selected": [{"citekey": "", "pmid": "", "reason": "which actual argument this paper supports",
  "sections": ["introduction", "discussion"],
  "access": "oa|authorized|external", "fulltext": "06_refs/fulltext/<file>.pdf",
  "notes": "06_refs/deepread/<citekey>.md"}]}
```
6. Update the relevant `Introduction points` / `Discussion points` in `03_analysis/notes.md`
   with what the deep reads changed.
   If a deep read overturned an assumption, that is the most valuable output of this stage.

For a chapter in a volume, appendix or author version, use `fulltext.py component`
as described in reference/scientific-completeness.md. Preserve the original retrieval
outcome. Bind component_id and locator in notes/index and in any numeric source claim.
An appendix alone cannot replace reading the selected article.

## Outputs
- `06_refs/deepread/deepread_index.json`
- (plus per-paper notes and fetched full texts)

## Hard rules
- Every selected citekey must already be in `library.json`.
- Every selected file must have a matching retrieval-manifest record and unchanged hash.
- Every selection needs a recorded reason. "Highly cited" is not a reason.
- Engage selected sources in the sections they actually support; do not repeat a background
  citation in Discussion solely because it was read for Introduction. Change a role only when
  the argument changes, with its actual reason; do not drop necessary contrary evidence.

## Close
```
.\.venv\Scripts\python.exe tools/wf.py advance --note "<n> deep reads: <citekeys>; changed my view on: <...>"
```
