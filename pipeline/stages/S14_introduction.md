# S14 - Introduction

## Purpose
Write the Introduction from the verified library, read full-text comparators and `notes.md`. One file,
this stage only.

## Inputs
- `06_refs/library.json` (read real abstracts; for no-abstract sources read their verified registered full text)
- `06_refs/deepread/deepread_index.json` and the real S15 notes/full texts assigned to Introduction; reuse S07 comparators
- `03_analysis/notes.md` -> `Introduction points`
- `01_protocol/feasibility.md` -> the gap argument, already reasoned once
- `01_protocol/protocol_final.md` -> the objective, stated exactly

## Procedure
Use the Introduction route in `reference/medical-writing.md`; settle the actual
gap-to-objective argument before writing, then read it without the literature notes.

1. Use this common clinical route, adapting it to the actual problem rather than imposing a template:
   1. The clinical problem and why it matters (burden, consequence).
   2. What is established. Cite the strongest evidence, not the most convenient.
   3. What is not established - the specific gap, narrow enough to be closable by this
      study. This is the sentence the reviewer tests the whole paper against.
   4. The objective. One sentence, matching `protocol_final.md` word for word in substance.
   Compare the closest study's actual question, population and result with the proposed gap.
   Spell out the consequence of the unanswered question. Check that its evidence supports
   that consequence, since service volume alone need not establish burden or harm.
   The project range can be met even when this explanation is missing. Repair the argument
   using verified sources, retrieving only genuinely missing support. Keep justified brevity.
2. Write `project/07_manuscript/introduction.md`. Cite with pandoc markers `[@key]`, keys
   from `refs.bib` only.
3. Bind the benchmark's Introduction argument roles to exact cited passages, assess evidence
   coverage and inspect the range diagnostically. Never pad or reduce a gate target:
```
.\.venv\Scripts\python.exe tools/manuscript/benchmark.py metrics --section introduction
```
   Later journal-specific limits apply only to the integration copy, not this scientific master.

## Outputs
- `07_manuscript/introduction.md`

## Hard rules
- ONE section file this stage. No Discussion, no Abstract.
- Every citation verified. Read the source to the depth needed to support the actual claim;
  an abstract alone is not enough for nuanced method/result comparisons.
- Existing-study numbers need their exact original passage and source-claim binding before this
  section closes. A later bibliography check does not establish support for the assertion.
- No results in the Introduction. No hypothesis stated as if already confirmed.
- Prefer a concrete clinical problem to stock openers. Wording flags prompt judgement,
  not automatic replacement of legitimate medical terminology.
- Do not restate the whole field. Paragraph count follows the argument and close comparators,
  not a fixed quota.

## Close
Complete the section-local medical edit before closing: `section_writing.py begin`, then read
and edit the actual Introduction against its objective and verified literature, then `accept`.
In the existing reading use `quote` for the exact gap sentence, `clinical_reading` for
the medical consequence and `fact_readback` for the closest comparator's citekey and
why the gap remains. This backstage attribution does not mandate citing an unrelated
paper in prose. Address unusual measures here and reuse the reason at S17.
For v1.36 studies, advance appends the measured word and reference counts and gap automatically.
Do not defer generic language cleanup or claim-evidence repair to the assembled manuscript.

```
.\.venv\Scripts\python.exe tools/wf.py advance --note "<actual editorial decision and remaining limitations>"
```
