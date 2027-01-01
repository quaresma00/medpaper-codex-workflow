# S19 - Scientific subagent review and scoped correction rounds

Present the initial independent verdict separately from changes, affected evidence rechecked,
remaining risks, exact current files and approval status. A request to inspect or continue
cannot confirm this version, start journal selection or authorize edits to frozen science.

## Purpose
Deliver a professional medical paper through independent reading and executor correction,
not by asking the user to discover routine defects. No review ZIP is created. Preserve old
archives and legacy freezes; never delete them during an engine update.

## Procedure
Already approved/frozen and only presentation requested? Follow
`reference/content-aware-amendments.md` for a proved scoped amendment, not a fresh review
round/question. The procedure below covers first review, user-requested extra reading or
changed science. Unknown equivalence is not automatically presentation.

1. Continue manuscript round M001 started at S18. Its genuine read-only subagent report must
   already be attached. Later rounds start only after the user's another-round answer:
```
.\.venv\Scripts\python.exe tools/review_round.py start --scope manuscript --delta --executor-id <actual-executor>
```
   An upgraded project already at S19 without a round starts one here; preserve its old
   reports/archives and do not replay data or analyses just to upgrade the engine.
   Give exactly one independent subagent the printed hashes, current complete manuscript,
   optional supplementary Methods, bibliography, workbooks, actual rendered figures and
   legends. Delta mode focuses changed files and true dependants; make the complete current
   context and previous report available. Explicitly examine removed/moved artifacts too.
   Read-only is a task restriction, not a claimed tool sandbox. If delegation is unavailable,
   mark the independent review pending; never substitute the main agent as independent.
2. Save the actual returned report. Include the exact `reviewed_artifacts` JSON selection,
   substantive `Reader comprehension` and `Medical presentation` sections, severity,
   precise locations and correctable versus validity/author-owned barriers. Before editing:
```
.\.venv\Scripts\python.exe tools/review_round.py attach --scope manuscript --report <assigned-report_destination>
```
   Attaching verifies that inputs did not change during the review. Never manufacture a
   report, input hash claim or independent identity to make a gate pass.
3. The main agent evaluates findings and autonomously fixes safe, evidence-supported defects.
   Follow `reference/rework-routing.md`: one sealed scoped batch, label its origin as actual
   independent/executor QA, update the earliest owning sources, and rebuild/recheck only true
   dependants. Do not navigate backwards or replay completed stages. Do not invent data,
   references, author/ethics facts or scientific decisions. Ask only for a genuinely blocking
   author choice. Record unadopted preferences with a specific reason; an objective defect is
   not a preference. Preserve the original independent report.
4. Run affected owner checks, `assemble.py --check`, and the actual scoped `rework.py check`,
   mark and close commands. Do not close the review round while a source-revision batch is
   still active. Record every changed/removed review artifact and explain unadopted findings:
```
.\.venv\Scripts\python.exe tools/review_round.py close --scope manuscript --change <project-relative-file> "<actual correction>" --kept <finding-ID> "<specific reason>" --unresolved 0
```
   Repeat `--change`/`--kept` as needed; omit when none. Set the actual count of unresolved
   objective defects or missing author facts, not an optimistic zero. They block approval.
   For v1.42 use reference/scientific-completeness.md. After changing reviewed sources or
   addressing a quality objection, use prepare-revalidation and the same reader for the
   affected evidence only. Attach the response with --revalidation before review close.
   Pass --resolutions for the original actionable findings. REVISE or NOT_READY remains
   a working draft until corrected and independently revalidated.
5. On v1.39 close runs the S19 checks that do not require an author decision. Resolve
   blockers before asking. Show the actual files, or use `tools/review_round.py present
   --scope manuscript` to produce an author reading copy from this closed round. No
   detached edits or untracked copies. At confirmation the copy and attachments must
   still match. After drift reconcile the sources, then reissue with a specific `--why`.
   Report ONCE: independent outcome, corrections, affected files with clickable locations,
   remaining/unadopted items and reasons. Offer manuscript, supplement, tables, figures and
   review report directly. Do not ask for author administration here. Ask one question:

   > 本轮审阅与修改已完成。是否再进行一轮子代理审阅？若无需继续审阅，请回复“我确认这一版”。

6. Preserve the actual user answer; generic “继续”, silence or file delivery is not approval:
```
.\.venv\Scripts\python.exe tools/review_round.py decide --scope manuscript --answer another_round --words "<actual user answer>"
```
   Or, ONLY after an explicit no-further-review answer, use `--answer no_further_review`.
   The tool binds `manuscript_human_reviewed=NO_FURTHER_REVIEW` to this closed round and its
   current files. It does not interpret user intent for you. Post-closure drift must be
   classified and validated through scoped rework; new science needs renewed confirmation,
   while a proved presentation amendment preserves approval. Never overwrite a saved snapshot.
7. After approval and all applicable gates, freeze the exact scientific master:
```
.\.venv\Scripts\python.exe tools/manuscript/scientific_freeze.py freeze
.\.venv\Scripts\python.exe tools/manuscript/scientific_freeze.py verify
.\.venv\Scripts\python.exe tools/wf.py advance --note "current review round explicitly approved; scientific master frozen"
```

## Outputs and boundaries
- `07_manuscript/human_review.md`: concise current handoff; history remains in `.wf/review_rounds/`.
- `07_manuscript/scientific_master_freeze.json`: binds science, report and approved round, not a ZIP.
- Journal adaptation writes only `08_submission/integration/`, never the scientific master.
  Late scientific corrections require a new scoped round/approval and freeze; resume only
  affected S24 package consumers afterwards.
- Additional user-requested review rounds are unlimited. Do not launch extra unchanged
  reviews without such a request or a material defect. Save tokens by delta reading and
  dependency-based work, never by reducing analysis, sources, medical judgment or QA.


## Structural quality and bounded rework

Read `reference/structural-quality.md`. Use clinical display names and physical-size assumptions
before production. Percentage claims bind numerator, denominator and source percentage basis.
Every actionable point in every review section needs a stable ID and disposition, not only
the must-fix subset. Review neutral actual artifacts; don't prime with the writer's conclusion.
Use read-only rework preview and actual scoped checks; never infer scientific change from a
publication label number or silently invalidate author approval. Existing privacy, freezes,
centralized abbreviations, Word cleanup and final actual-page inspection remain in force.


