# S21 - Collect authors and administrative statements

Read the actual current statement rules, including placements outside end matter. Check
each author fact and applicable required detail against its evidence. Distinguish ethics
approval, consent to participate and publication consent. Verify funding roles, conflicts,
contributions, permissions and access terms when applicable. Do not turn missing facts into
negative statements or generate a blank Acknowledgements section. Use the journal-adaptation
guide for details, locations and author-controlled tasks.

Declaration names/order follow the chosen journal's explicit requirements; where silent,
use the relevant medical convention and already-read comparator papers, not a universal
engineering template. Do not invent administrative facts or unrequested disclosures.

## Purpose
Collect user-owned authorship and compliance facts only after the scientific manuscript has
been assembled, independently reviewed, user-reviewed and matched to a journal.

## This stage needs the user
Reuse already supplied facts and ask once for only journal-required missing items. Keep
`00_input/author_info.json` as the single administrative source for every consuming file.
Ask for the exact author order and names, affiliations, ORCIDs, corresponding-author
details, funding/grants and conflicts only when missing. Reuse actual S03 ethics and consent choices.
For public anonymous/deidentified data use source evidence first. A required statement
does not by itself require an author decision. For mixed studies attribute each fact to its
own source. Run `tools/study_policy.py --questions` and ask only missing decisions returned
for the current guide. Save genuine responses, then `tools/study_policy.py --apply` fills
supported gaps. Check required statements against the actual evidence and wording. Resolve
missing details before building, preserving confirmed committee names, dates and numbers.
Collect journal-required missing
acknowledgements, CRediT roles, preprint and prior presentation. Never invent author-owned facts or institutional decisions.

Write the response faithfully to `project/00_input/author_info.json`, then create:
- `project/08_submission/integration/title_page.md` using the already selected title without offering
  new title options;
- `project/08_submission/integration/statements.md` headed `Declarations and Statements`, containing
  user-supplied facts, the exact sections required by the selected journal, and the verified
  master abbreviation list when consolidation is triggered.

For nonblinded journals the final manuscript starts with title, ordered authors, affiliations,
correspondence/contact and supplied actual ORCIDs, derived by the builder from author_info.json.
Generate a separate uploaded title page only when the current guide explicitly requires it.
For double-blind journals keep the main manuscript anonymous and upload the separate title
page. Both use the same selected integration title and administrative facts; never maintain
independent author lists. The working title_page.md is not an unconditional upload requirement.

Use the confirmed byline name without credentials in `name`. Optional `degrees` is text or
an ordered list such as `["MD", "PhD"]`. The corresponding name must match an author. Retain
the supplied address and telephone together. Never infer credentials or carry a previous
journal's extra fields into the new attempt.

If the current guide requires declarations on the title page, cite its exact required clause
at `submission_layout.evidence.title_page_statements` before sealing the journal profile.
Under `submission_layout.title_page_statements` select fields in guide order, for example
`{"heading":"Declarations","fields":[{"field":"funding","label":"Funding"},{"field":"conflicts","label":"Competing interests"}]}`.
Labels are inline. Include a parent `heading` only when the guide requires one. Use confirmed plain text in `author_info.json` and the
same text under the corresponding heading in `integration/statements.md`. Resolve missing,
duplicated or conflicting declarations at S21. Never retype selected fields in
`title_page_fields`. The builder places them only on the separate page when one is required,
otherwise on the nonblinded title page in the manuscript. Blinding alone does not authorize
copying every declaration. Check that other required placements are covered and the anonymous
manuscript, supplements, comments and metadata do not reveal author identities.

Route each statement to the required location. Merge end matter into the existing section
between Discussion and References. Upload a separate file only when the guide requires one. Keep the centralized Abbreviations subsection
in the manuscript, and respect author blinding for administrative content. Do not move Keywords,
References or Figure legends, or duplicate the Declarations and Statements heading.

Read the official title-page instructions or journal template to determine whether a reference
count must appear. Inspect and synchronize the count with the distinct Pandoc citekeys actually
used in the journal integration manuscript:
```
.\.venv\Scripts\python.exe tools/manuscript/reference_count.py show
.\.venv\Scripts\python.exe tools/manuscript/reference_count.py sync
```
Normal `sync` updates an existing field but does not invent an optional field. Use `sync --add`
only when the official guide requires a title-page reference count. The 45--60-paper literature
library is a research resource, not the number to report on the title page.

Preserve the verified abbreviation list prepared at S17. Reconcile any later additions
across figure legends, table captions and finished workbooks. When there are more than eight
unique defined terms or a local list exceeds 50 words, keep `## Abbreviations` under
`# Declarations and Statements`, define every term once, remove all repeated
`Abbreviations:` blocks from integration legends/captions and the journal-specific table-building copy, regenerate and
visually check affected workbooks, and insert the Declarations and Statements section
between Discussion and References in `08_submission/integration/full_manuscript.md`. If the journal explicitly
requires local definitions, retain them only when `target_journal.json` records
`abbreviation_placement=local_required` and the official rule URL.

## Outputs
- `00_input/author_info.json`
- `08_submission/integration/title_page.md`
- `08_submission/integration/statements.md`

## Hard rules
- Never invent an author, affiliation, ORCID, email, ethics number, funding source or
  contribution.
- Do not alter the selected scientific title merely to accommodate the title page.
- Do not write author or journal-administrative material into the frozen `07_manuscript`
  sources; this stage owns only the derived integration copy.
- Do not draft or insert an AI-use disclosure unless the user explicitly requested that
  exact content.
- If the title page reports a reference count, it must equal the number of distinct citekeys
  actually used in `08_submission/integration/full_manuscript.md`, never the size of
  `library.json` or `refs.bib`.
- Do not use the literal down-arrow character or manual line breaks as visible layout marks.

## Close
```
.\.venv\Scripts\python.exe tools/wf.py advance --note "author/admin facts supplied; title page and required statements assembled; missing user-owned fields=<none or list>"
```

