# Study design, display order and author acceptance

Use the relevant section at intake/design, assembly or review; do not preload all execution
references into section drafting. The current policy lives in AGENTS.md.

## Early design, provenance and statistics

At S01 write actual `design` and `research_context` in `01_protocol/idea.json`:
`jurisdiction`, boolean `vulnerable_groups`, and `sources`. Each source names its `name`,
`type` (prospective_collection, existing_records, public_database, biospecimens, etc.),
`identifiability` (anonymous, deidentified, coded, identifiable), `access` route, boolean `third_party`,
and `redistribution` (permitted, restricted, prohibited). Unknown is a question, not a guess.
Include ALL sources: public discovery plus local clinical validation is not public-only.

Before analysis at S03 extend `analysis_contract.json` with `variable_definitions` rows:
`role` (include eligibility/outcome; address exposure/comparator), `source_field`, `definition`,
`unit`, `coding`, `time_window`, `missing_rule`, `source_locator`. Actually compare each with
source codebooks/records. Resolve competing outcome definitions before producing results.
Also record `statistical_reporting`: integer `primary_comparisons`, substantive `multiplicity`,
`effect_measures`, `intervals`, `exploratory_labeling`. Explain no adjustment when justified;
do not choose significance rules after seeing results. S06 retains these in the final contract.

After results, use `tools/data_manifest.py trace` with the source-to-analysis mapping in
`dataset_summary.json.source_record_check` (see `data-acquisition-integrity.md`). It selects
ten actual rows, or all if fewer, and follows their keys into the original payloads.
Review the selected groups, outcomes and real discrepancies locally before recording the
observation digest and the review. Handwritten matching values do not verify records.
This QC sample NEVER replaces full acquisition or full-cohort analysis. Keep identifiers local.
If only aggregates exist, explain the unavailable row-level trace and establish a scientifically
valid source-to-aggregate check with the author; do not invent patient records to meet ten.

## Governance and actual author decisions

At S03 use official documentation to establish identifiability, access rules and source
protections. Read comparable recent articles for presentation. A public_database with
anonymous or deidentified records needs no routine author questions. Do not use those
labels for identifiable records or treat a public link as proof of deidentification.
Unknown public status is a source check for the executor. Keep each clinical, prospective
or otherwise identifiable component separate. No blanket inference across sources.

Run `tools/study_policy.py --questions` and show only the returned missing choices to
the user in Chinese. Use the question tool or numbered choices. No default answers.
Run the command without flags to save governance.json even when the list is empty.
Check unresolved evidence before advancing. At S20 compare same-journal articles and
current clauses. At S21 only a required local decision can reopen the corresponding
public-source question. Reuse genuine source-matched answers.

- 伦理审查可选已获审批、正式认定豁免、此次使用无需另审、尚未获批或正在申请、尚不确定。
- 参与研究的知情同意可选已取得、已获正式豁免、此次使用无需另取、需要但尚未取得、尚不确定。

Store actual selections using `tools/study_policy.py --answers-file project/temp/choices.json`.
The UTF-8 JSON maps the exact returned source key to an object with `ethics` and/or
`consent` using the returned option codes. Never choose for the user. Partial responses
persist in the existing governance record. Pending/unsure cannot support declarations.
Follow up only on the outstanding fact when needed. Reuse choices for unchanged sources,
including at S21. A material design/source change reopens only relevant decisions.
An author answer records what the user reported. Never turn it into a claim that an
approval document was inspected or that a waiver was granted for another source.

Independently derive data availability from real access and redistribution conditions.
For each source record `policy_evidence` with source, retrieved_at, local UTF-8 text file,
sha256 and exact excerpt. Access rules do not decide ethics or consent. Never request extra
approval documents by default. At S21 use `tools/study_policy.py --apply` to fill missing
supported fields only. Keep committee names, numbers and dates exactly as supplied if
needed. If author wording already exists, compare the two choices to it, preserve richer
confirmed details and resolve conflicts before using it. Consent for publication of
identifiable material is distinct from consent to participate.

This is applicability evaluation, not legal advice or an ethics committee's decision. Primary
basis checked 2026-10-24: [ICMJE participant protection](https://www.icmje.org/recommendations/browse/roles-and-responsibilities/protection-of-research-participants.html),
[Helsinki Declaration](https://www.wma.net/policies-post/wma-declaration-of-helsinki/),
[OHRP coded-information guidance](https://www.hhs.gov/ohrp/regulations-and-policy/guidance/research-involving-coded-private-information/index.html).
OHRP is a jurisdiction-specific example, not the default rule for all studies.

## Tables -> figures -> Results -> crosscheck

Execution order is S08 -> S10 tables -> S11 figures -> S09 Results -> S12 crosscheck.
Stable stage IDs preserve historical ownership; ordinal position follows pipeline.toml.
S09 uses finished actual tables and rendered figures plus executed facts. S12 checks rather
than intentionally rewriting all three. Rebuild only a genuinely inconsistent affected source.
New table bindings belong at S10; S09 extends, never discards them. Upgrades skip completed
stages instead of redoing completed Results merely because its position moved.

S07 verifies method-source identities and reads actual support before Methods. Fail immediately
on an invalid source: retrieve a real replacement/rewrite unsupported wording, never forge metadata.
At S20, before adapting prose or expensive exports, recheck journal article-specific figure/table
caps and the inventory. Record `journal_adaptation_reason` in the integration artifact plan:
which displays stay, combine or move and why. Keep frozen science intact; transfer content into
the journal layer with explicit source/destination mapping. Do not delete key evidence to fit.

## Numerical support and literature coverage

Own results trace to executed, context-bound facts. Prior-study values are allowed, but each
exact cited clause uses `claim_bindings.json.source_claims`: `path`, `text`, verified `citekey`,
registered `fulltext`, `sha256`, concrete `locator`, exact short `excerpt`, and substantive `support`
describing outcome/population/comparator/time/units and why comparison is defensible. Read original
results/table, not another paper's citation. Bind assembly and journal copies automatically;
update only changed clauses. An unchanged number is not proof of equal clinical meaning.

The old free-number allowlist is closed. Only Methods constants may use
`value<TAB>constant<TAB>local evidence path<TAB>concrete rationale` in the existing TSV;
never use this for findings, prior-study results, tables or arbitrary Discussion values.

Search for unanswered questions and evidence that could change the argument. Work back from
closest studies, contrary findings, current guidance, original methods and direct validation
in the relevant population. Reconsider novelty and clinical scope even when all planned
claims have citations. Keep abstracts within what they establish. Verify disputed details,
algorithms and precise thresholds in the full source or authoritative technical document.
If unavailable, narrow the claim and retain the uncertainty.

In new 1.38 science plans, omit `adaptation.references.library_floor` unless the author
specified a minimum. The default library size is a search signal. A sparse field needs a
documented expansion, screened records and remaining limits as specified in the
[S13 card](../pipeline/stages/S13_reflib.md). Explicit floors, including `targets.reflib_min`
and historical locks, still bind. Report genuine infeasibility. Never lower a floor, pad
the pool or stop searching solely because the library is large.

Use `06_refs/usage.json` for the S13–S17 source review. Record each unused library entry
with `build_library.py --uncited-reason KEY "reason"`. For material candidates, locate
the current claim, the original evidence, any proposed substitute and the specific effect
on interpretation. Judge relevance by reading both sources. Keep search hits, distinct
reports, studies, verified articles, full texts actually read, abstract-only evidence and
actual citations separate. Multiple reports of one study do not establish replication.
At assembly, compare the completed body and sections with comparable articles, separating
supplement-only and legend-only citations. Avoid assigning drafts word or citation budgets.
Apply official limits to the journal copy while preserving the full scientific master.

Legend length is advisory by default. The official typed
`submission_requirements.json.figure_legend_words` rule uses status/value/source/article_type;
only `required` blocks. Jointly plan necessary within-figure labels and captions: population,
units, symbols, uncertainty and panel decoding must remain understandable. Do not repeat Results.

## Review and approval

Keep genuine read-only independent review and immutable version freezes. Reviewers read current
originals and actual rendered displays; don't automatically create extra extracts, reading ZIPs,
third-party copies or change dossiers. `reader-copies --why` is opt-in if actually requested.
Only an explicit external-review request permits `review_round.py export --scope ... --words
"actual request"`, producing one local read-only copy and one short change page, no ZIP.
Never transfer private data externally without separate explicit authorization.

Reviewer JSON includes `findings` with stable `id`, category (`numbers`, `grouping`,
`conclusion_strength`, `objective`, `preference`), `affects_science` and precise location.
The executor may keep only true non-scientific preferences with a concrete rationale.
Numerical/grouping/conclusion-strength and untyped findings need correction or real author
adjudication. `close --author-decisions <local.json>` binds each adjudication by finding ID to
`report_sha256`, exact current `inputs`, actual `author_words`, substantive `rationale`.
Author judgment cannot fabricate a number or waive provenance/integrity gates.

Present round/file locations and ask: “如确认当前这一版，请回复：我确认这一版；否则请提出修改或要求再审。”
`decide --answer no_further_review --words "我确认这一版"` binds this exact answer to current
files. No interpreting “continue/OK/no further review” as acceptance. Existing historical
approvals stay historical; new confirmations use the explicit token. Proven post-approval
presentation amendments retain the existing no-reconfirmation path.
