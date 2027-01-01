# Medical writing at the point of drafting

For an accepted section, begin the next medical edit before changing the source.
If the text already differs, v1.39 compares against the previous accepted facts and
paragraphs. Missing legacy baselines require restoration. Route real scientific changes
through the owning revision. A new begin cannot silently accept different numbers.

Draft a full scientific argument without inheriting lengths or citation budgets from
publication formats. Use close studies for substance and clinical presentation. Explain
unfavorable findings, uncertainty and the limits of translation with the same care as positive
results. Follow reference/scientific-completeness.md for the later evidence review.

Read this short guide once at S08/S09/S14/S16/S17 and reuse the relevant section.
At actual read-back, resolve vague referents into the real eligible unit/population,
selection criterion and comparison where needed. A sentence must be medically intelligible
without an analysis script. Do not globally replace ordinary terms or invent patients,
clinical implications or methodological detail merely to make wording sound more medical.
Start from the actual close-paper observations, approved study definitions, accepted tables
and figures, and the source facts for the paragraph. Operational records stay outside the
paper. Read tool/schema documentation only when executing that operation or resolving a defect;
do not reload all quality references before each paragraph. Existing source/approval checks
still run. Examples below teach expression, not study design, factual content or mandatory form.

## Finish the medical edit within each section

After drafting each Methods, supplementary Methods, Results, Introduction, Discussion and
Abstract Markdown file, edit and read that section **before its stage closes**. Do not defer
medical language to full-manuscript assembly or S22. This is the section writer's own work,
not a new reviewer, a detector score or an extra report. First bind the actual draft and only
the scientific sources used to read it back:

```powershell
.\.venv\Scripts\python.exe tools/manuscript/section_writing.py begin --section methods --source 01_protocol/protocol_final.md
```

Read the whole current section and its sources. Replace internal processing vocabulary with
the actual medical unit, definition and clinical purpose. A physician should understand who
was studied, how exposure and outcomes were defined, what was compared and what the finding
means without opening code or a workflow record. Keep genuine technical methods, software
versions, limitations, null/adverse results and appropriately cautious inference. Remove
chatbot preambles, promotional claims, artificial contrasts, stock transitions, repeated
take-home lines and experiment diaries when they add no medical information. Rewrite the
argument where needed; do not replace a list of banned words with synonyms or invent more
"human" examples, patients, anecdotes, citations or numerical detail.

Then accept the actual edited file using a small UTF-8 JSON in the existing project/temp
area via `section_writing.py accept --section methods --review-file <actual-reading.json>`.
For v1.42 Methods, Results, Introduction and Discussion include the current argument
passages and tasks defined in [scientific-completeness.md](scientific-completeness.md).
One passage can serve multiple purposes. Keep this annotation outside the paper.

The JSON contains `quote` (an exact current passage), `clinical_reading` (its actual medical
meaning) and `fact_readback` (the specific population/design/comparison, uncertainty and
source checks performed). If the existing contextual scanner flags retained wording, its
`resolutions` maps the reported issue ID to the source-supported medical reason; the section
`check` command shows current issue IDs and actual locations. Do not enter a generic PASS. The receipt is
stored in existing build_receipts.json; there is no duplicate pre-edit manuscript or report
for every section. Check with `section_writing.py check --section methods`.
Give distinct, substantive observations for the reader's interpretation and the source
check. A polished sentence can still omit a premise a clinician needs. Resolve such gaps
before acceptance even when the draft is within its project range. At S14 use the exact
gap sentence as `quote`. In `clinical_reading` explain the medical consequence of the
unanswered question. Include the closest comparator's citekey in `fact_readback` and
explain what its design actually leaves unresolved. These fields remain backstage.

The wording pass protects reported numbers, P-value operators, citations, display references
and basic design/direction/negation signals. It cannot prove medical meaning or catch every reversal
of scope. Read back that meaning, including who each number describes. A changed value or
actual scientific correction uses the existing source-owned revision rather than resetting
the wording baseline to pass. An unfinished pass keeps its original baseline on resume;
`--scientific-reset` is available only within an actual scientific revision affecting it.
Keep only the necessary scientific `--source` dependencies, so unrelated changes do not
invalidate every section.

A negative-word count is a warning about meaning, not meaning itself. For example, “No
participants had missing age data” may be rewritten as “Age data were complete for every
participant” **only if the real sources support that same claim**. Keep the current section
pass and its original baseline; do not create a scientific revision solely to clear this
wording warning. For this narrow case, add `wording_equivalence` to the same review JSON:

- `baseline_sha256` and `current_sha256`: the actual versions shown by the section `check`.
- `verdict: UNCHANGED_SCIENCE`: the executor's actual conclusion after reading, never generated
  from matching numbers or a tool exit code.
- `passages`: every changed paragraph block, in document order. Each contains exact `before`
  and `after` text, `medical_meaning`, `direction_negation_uncertainty`, and `source_readback`.
  The last field contains `path` (one declared scientific source), its exact supporting `quote`
  and the executor's `interpretation`. Adjacent edited paragraphs form one block separated
  by blank lines. Explain the population/scope and any uncertainty, not just “equivalent”.

The original paragraphs are fingerprinted at `begin`, so invented pre-edit quotations,
omitted changes and stale assessments cannot substitute for the real draft. Only the local
assessed passages are retained in the existing receipt; no duplicate manuscript is created.
Numbers, P-value operators, citations, display references, core design and explicit
opposing direction changes still cannot change under this route. A recognized directional
word becoming a valid synonym, such as “higher risk” to “greater risk”, is not itself proof
of a scientific change; the actual medical read-back must still confirm its meaning.
Merely adding/removing negation from an
otherwise identical proposition is rejected. A real reversal or uncertainty about equivalence
requires source-owned correction, not an `UNCHANGED_SCIENCE` assertion. These checks validate
bindings and obvious contradictions; medical equivalence remains the executor's reading,
not a semantic theorem. This local pre-acceptance route does not override post-freeze
scientific approval or its separate checks. Old unfinished passes without paragraph
fingerprints keep their existing protection; restore their actual baseline before beginning
a new local pass instead of reconstructing evidence retrospectively.

At S17, check **cohesion** across accepted sections: objective-to-method-to-result alignment,
terminology, abbreviations, duplicate sentences, transitions and consistent certainty. Edit
only the affected passages/sections and renew their reading. Do not perform a second whole
paper rewrite. S22 implements the selected journal's actual language/length/style needs in
its own copy, reusing the accepted scientific prose; it does not repeat a generic polishing
cycle on all sections.

### External writing principles adapted for medical research

Sources inspected 2026-11-14: [anti-defensive-writing](https://github.com/Adkid-Zephyr/anti-defensive-writing-Skill),
[Humanizer](https://github.com/blader/humanizer) and
[Academic Humanizer](https://github.com/AIScientists-Dev/academic-humanizer).
These are references for this single writing route, not additional orchestrators. The
following are original medical adaptations rather than copied prompt packs:

- Retain anti-defensive writing's clear question, useful main contribution, source-supported
  argument and removal of work-log narration. **Reject** hiding unfavourable or null findings,
  suppressing necessary limitations, selecting endpoints after seeing results or reframing
  comparisons to manufacture an advantage. A medical article reports the actual study.
- Retain Humanizer's removal of inflated framing, redundant closing lines, unneeded contrasts
  and chatbot leftovers, with a complete fact read-back. Do not import casual voice, humour,
  invented personality, blanket punctuation bans or claims of detector avoidance.
- Retain Academic Humanizer's evidence-matched verbs, justified hedging and stable technical
  definitions. Use medical comparators for positive wording; do not copy its computer-science
  examples, grant-proposal modes or fixed paragraph/word-count rules.

All three source repositories carry MIT license text (the Academic Humanizer GitHub metadata
currently reports NOASSERTION, so its actual LICENSE was read). No upstream code or substantial
prompt text is bundled or installed by this adaptation. Popularity does not establish medical
validity, and no language heuristic proves authorship or an acceptable AI-detector score.

## Methods

Tell readers how the design answers the question: design/setting and period; participants
or source records and selection; exposure/procedure/measurements; outcomes; statistical
analysis. Merge or rearrange these for the real design. Quantitative Methods usually ends
with Statistical analysis, including the actual missing-data, subgroup and sensitivity work.
Retain eligibility, main measurement and analysis in the main text. Put lengthy code lists,
implementation details or secondary specifications in supplementary Methods; tabular content
belongs in supplementary tables. Consult methods-structure.md only if this boundary is unclear.

An original, number-free illustration (use only methods actually performed):

> We conducted a retrospective cohort study of adults receiving maintenance haemodialysis.
> Eligible patients were identified from treatment records, and follow-up began at the first
> qualifying visit. The primary outcome was hospital admission for heart failure. We used a
> Cox proportional hazards model to estimate the association between baseline serum phosphate
> and the outcome, adjusting for the prespecified clinical covariates. The handling of missing
> covariates and assessment of the proportional hazards assumption are described below.

This illustration does not license claiming prespecification, an assessment or a model that
the actual study lacks. Software names/versions and necessary statistical terminology are normal.

## Results

Read the finished tables/figures first. Open with the eligible population or records and
the final analysed units, then the principal outcome and comparison. Carry the main result
with its effect measure and interval where appropriate; give units, denominator/time horizon
and adjustment when needed. Use descriptive summaries for descriptive questions, not an
invented effect estimate. Report important null/adverse findings. Supplementary details may
be concise, but no prespecified outcome disappears. Cite displays without transcribing rows.

Useful sentence shapes, filled only from the corresponding source facts:

- Population: “Of [eligible units], [analysed units] met the inclusion criteria (Figure 1).”
- Ratio: “[Exposure] was associated with [outcome] compared with [reference] (adjusted
  [measure], [estimate]; [interval level] CI, [lower] to [upper]; Table 2).”
- Difference: “The [outcome] difference between [groups] was [estimate] [unit] ([interval
  level] CI, [lower] to [upper]) at [time].”
- Imprecision: “The estimate was [estimate] ([interval]); the interval included [null].”

Original synthetic example; **all numbers are invented teaching values, never project facts**:

> Of 920 adults assessed for eligibility, 800 were included in the analysis (Figure 1).
> During follow-up, 62 patients were admitted for heart failure. Higher baseline serum
> phosphate was associated with admission after adjustment for the specified covariates
> (hazard ratio per 1-mg/dL increase, 1.34; 95% CI, 1.02 to 1.76; Table 2).

Real prose must use the actual exposure scale, events, follow-up and adjustment. Never copy
the example's values, clinical story, causal implication or significance classification.

## Introduction

Move from the concrete medical problem and established evidence to the specific unresolved
question and the study objective. Paragraph count follows that argument and the comparators.
Each citation supports its actual claim. A source title or a stock “growing body” sentence
does not establish a gap. Explain why the question matters without asserting novelty unchecked.

## Discussion

First prepare the display-free Discussion packet and a short six-point outline through
the S16 procedure. The writer receives narrative principal findings, actual literature
comparisons, plausible explanations, clinical implications and limitations. It does not
receive this study's Results file, result tables, figure/table identifiers or internal
analysis/revision logs. Keep those for the executor's separate factual check after drafting.
Use a clean writing context; a single scoped writer may use the packet, outline and necessary
published-source passages without inheriting the full analysis conversation.

The outline covers the principal finding; comparison and reasons for differences; possible
mechanisms; clinical meaning; limitations and bias direction; conclusion. These are short
working points, **not six compulsory subheadings in the paper**. A supported explanation
that a mechanism cannot be tested or a net bias direction cannot be determined is appropriate.
Resolve missing source-based notes rather than generating a generic biological story.

Use connected paragraphs: principal finding and uncertainty; comparison with genuinely read
studies; plausible interpretation distinguished from evidence; limitations and implications.
Subheadings are optional when the design/target examples justify them. Prior-study numbers
need exact source passages; own-study numbers must remain the accepted findings. Bias direction
is stated only when defensible. An observational association alone does not establish utility.

Original illustration continuing the synthetic example:

> Higher serum phosphate was associated with heart-failure admission in this cohort.
> This finding should be interpreted in the context of the observational design: phosphate
> concentration may also reflect nutritional status and disease severity. Residual confounding
> and changes in phosphate during follow-up could not be excluded. The association therefore
> does not establish that lowering phosphate would prevent admission.

Replace this argument with the study's real evidence and cite actual prior work where used.
Do not add generic limitations absent from the design or pretend an unmeasured bias was tested.
Do not turn the Discussion into a walk through supplementary figures/tables. A few necessary
references can clarify interpretation; repeated long Results sentences and numerical
recapitulation need to become a source-supported argument. The S16 diagnostic checks clear
copying and display-reference concentration, not whether the discussion is medically adequate.

## Abstract and title

At S17 select the strongest accurate title automatically, then distil the accepted manuscript.
For quantitative original research, Background/Objectives, Methods, Results and Conclusions
are a useful starting structure. Diagnostic/prediction research must identify validation
setting and relevant performance, not imply clinical effectiveness; descriptive/case-series
abstracts use their actual design; evidence syntheses identify included studies and synthesis;
qualitative work reports sampling, analysis and principal themes. These are alternatives,
not a reporting-checklist catalogue or a forced universal template. After selection the
current journal's actual headings/word cap take precedence in its integration copy.
The abstract contains the actual population, design and principal magnitude/uncertainty,
including material null results; it introduces no new analysis. Keywords follow the abstract.

## Read once as a medical reader, then check the sources

For the completed section ask: Who/what was studied? Compared with what? Which outcome,
scale, denominator and time? What magnitude and uncertainty? What can reasonably be inferred?
Keep patients, specimens, reports and events distinct, including different source populations.
Methods/Results generally describe completed work in the past; established knowledge and
interpretation can use the present. Mixed tense or different subject labels are not automatic
errors. “Significant” alone is not a result, and a CI containing the null is not proof of no
association. A scanner can prompt these questions; it cannot answer them or fabricate an interval.
Use the existing section check and executor acceptance; create no extra report or audit round.
At display production and final review, consult medical-reader-presentation.md for whole-table,
whole-figure, legend and actual-page reading. Source bindings remain in their existing records.
