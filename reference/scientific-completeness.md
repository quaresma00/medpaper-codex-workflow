# 科学稿验收与定点修订

## 1.42 版怎样使用这些检查

S12 通过只说明研究值得继续。S17 组装成工作稿后，先看正文和实际图表，再用 [计量说明](measurement.md) 和 [文献追查](literature-tracing.md) 定位缺口。S19 关闭成功才能把当前文件作为完整初稿交给作者。作者确认、科学稿冻结、选刊授权和投稿各自独立。

### 写作前确定读者需要看到什么

1. S06 在每个主要问题和改变解释的问题下填写 reader_task。unit 是比较单位与分母，groups 是比较对象，time 是时间起点或观察窗，uncertainty 是适用的精度或不可估计原因，misreading 是读者可能产生的误解，relationship 是实际需要展示的关系。没有时间变化等情形直接写明原因。需要个体转移或校准时分别用 paired_transition 或 calibration，执行结果中应当有对应 kind。只有边际汇总时，收窄研究问题，不能把不同时间点的比例写成个体变化。其他关系按研究需要描述。
2. S07 每篇结构样文在 study_match 内提供 study_id、article_type、design、question、scope。study_id 标识原研究，article_type 为 original_research。用完整原著比较写法，短报等依然可提供论据。比较对象及选择依据跟随既有计划锁定。对样文 display_inventory 的图与本项目 artifact_plan 的各图表填写 display_purpose，选择 design、context 或 result。样文图无法核实可用 unknown。结果图即使画成流程样式也必须展示实际结局，并有相应的读图证据。
3. 在既有对标记录的 adaptation.displays.question_map 中按问题 ID 存放 display_ids 和可选的 panels。示意写法为 {"q1":{"display_ids":["Figure 2","Table 2"],"panels":{"Figure 2":["A","B"]}}}。与 primary_results 的 display_ids 对应。主结果估计和精度要能在主文指定图表中一起读出。无法估计的结局或仅需文字说明的解释性发现可用空数组及具体 prose_reason，保留执行证据和 Results 原话。不能把核心估计改称不适用。先改已有图的布局、分图或交叉表，仍缺独立问题再增加图。不可为了图数拆图。
4. S12 与 S18 先给独立读者实际图表、标题与说明，再提供目标任务。原有报告 JSON 增加 question_readings，键与 reader_task.questions_after_reading 相同。逐项给出 display_id、comparison、unit、time、uncertainty 和 decision。能直接读出为 legible，有缺口为 revise 并提供对应 finding_id。缺口未解不能判 GO 或 READY。

### 分节完成时就检查论证

section_writing.py accept 的既有核读 JSON 添加 argument 数组。每项用 quote 摘取本节同一段内的当前原句，tasks 列举承担的任务，interpretation 简述其医学含义或具体局限。一个段落可承担多项任务。既往证据与本研究贡献分别给出原句，前者保留实际引文。任务只用于后台检查，不生成小标题，也不规定字数和段落数。

| 章节 | tasks 与阅读要点 |
|---|---|
| 引言 | consequence 临床或科学后果、prior_evidence 前人回答了什么、gap 剩余差距为什么重要、objective 本设计能补哪部分 |
| 方法 | entry 入组、measurement 测量、comparison 对照、time 时间、missing_bias 缺失与偏倚、analysis 可复现的关键计算 |
| 结果 | population 对象与分母、comparison 实际对比、precision 适用精度、limitations 结果可估计范围。可指向同一段的观察范围或精度，避免虚构局限或在结果里写讨论 |
| 讨论 | interpretation 主要解释、prior_evidence 与支持或矛盾证据比较、alternatives 其他解释、bias_direction 偏倚方向、generalizability 外推边界、implications 实践含义。无法判定方向须诚实说明 |

### 独立读者怎样处理偏差和修订

S17 先解决可修复的问题。用 tools/manuscript/maturity.py 看 signals 和对应原句，详细数值由 tools/manuscript/benchmark.py metrics 给出。当引言、引用和图表同时偏少，先查是否漏掉了一类先例或一项关键比较。不要用期刊限字提前压缩母稿。明确缺失时先补证、重算并更新直接依赖。保留的差异必须交给独立读者。

S18 先完成无提示判读，再看 assessment_task。按 [独立审阅轮次](review-rounds-and-word-tables.md) 使用同一份报告，在原有 JSON 中填写以下内容。

- review_id 对应本轮 ID。reviewer 中 role 为 independent_subagent，agent_id 为实际独立读者，delegation_id 为本次真实委派标识。正文 Verdict 第一词与 verdict 同为 READY、REVISE 或 NOT_READY。程序核对记录及文件版本，真实委派必须由执行者完成。
- assessment 中分别给出 prose、references、displays 三项。每项提供 signals 数组，完整照录该维度当前信号，没有则为空。写出具体 reason，涉及信号时用 comparator_locator 引用最近邻样文 evidence 中的真实 locator。decision 为 sufficient 或 revise，后者用 finding_ids 关联全部具体必修项。信号跨多个维度时，另写顶层 joint_review，指出共同原因、修订位置和仍有的差距。
- prose 和 references 各提供 passages 对象，以小写章节名定位现稿原句。覆盖触发信号的各节，至少各一处，文献部分保留实际 citekey。displays 提供 question_id 和 readback，说明从实际图表能否直接读出主要对比、分母和不确定性。只有一种图型或仅一张主表时，明确说明其他临床问题是否仍缺展示。
- 作者质疑篇幅、文献或图表时，在同一 rework 批次保留原话，feedback_origin 用 author，quality_domains 选 prose、references、displays 中适用项。报告在 author_objections 下逐项回应 assessment_task.objections 的键和 sha256，写明 file、locator、outcome，以及 decision 为 resolved 或 revise。仍有缺口时给 finding_id。不得用旧版解释代替本次回应。
- S19 保留原始报告。在工作流内完成修改并重新检查后，用 prepare-revalidation 准备本轮变化，原独立读者仅复查受影响内容，使用 --revalidation 接收真报告。未变化的部分沿用已核实结论。修订不消除原问题，close 时提交真实修改与对应验证。S19 成功关闭后展示完整初稿，收到“我确认这一版”后方可冻结。

## 文献数量和证据层次

S07 在既有对标记录的 `adaptation.references` 中保存项目明确采用的 `library_floor`。
只有作者确实规定下限时才写 `floor_source`，其中 `path` 指向 00_input 下实际的
Markdown 或 TXT 原话文件，`quote` 引用含该数字的原文。沿用的旧下限与项目计划
各保留其来源。默认检索提示不构成作者要求。无法达到已锁定下限时说明缺口，禁止自行降低。

S17 的 `tools/manuscript/maturity.py` 将返回的不同 PMID、未取完的检索、库内条目、
本地核验通过的文献、附有精读记录的来源、可定位到论证段落的引文和全文实际引用分开报告。
未知显示为 null。对照原文才能判断论据是否支持句子。保留原有 PubMed 独立核验。

若单篇没有取到，先保留该次查找结果。有权使用的整卷 PDF、附录或作者版本可放在
`06_refs/fulltext/`，实际核读后用以下命令登记。页码以 PDF 第一页为 1，locator
另记印刷页、章节或段落。原文必须能从指定页提取，扫描件不能用猜测的页码过关。

```text
tools/pubmed/fulltext.py component --citekey KEY --file PATH --kind chapter --pages FIRST LAST --page PAGE --locator LOCATION --source-version VERSION --excerpt QUOTE --confirmed-by READER --identity-note EVIDENCE --source-url URL --access oa --authorization-note BASIS
```

可选类型为 chapter、appendix、author_manuscript。有授权的非开放来源采用 authorized。
精读索引和数字引用注明返回的 `component_id`、同一 `locator` 和实际文件。仅附录能
支持其具体内容，不能代替整篇精读。无摘要条目可先依据原始 PubMed XML 登记章节或作者稿，
随后仍必须运行真实文献核验。不能把登记来源当成通过核验，也不因曾获其他项目授权而登录。

适用于锁定在 1.38 及以上的项目。早期版本可用本文末尾的只读检查。继续使用原有的 25 个阶段，不增加审稿轮次或单独的验收档案。

## 先问读者需要知道什么

| 阶段 | 需要回答的问题 | 处理方式 |
|---|---|---|
| S05–S06 | 原先准备回答什么，分析实际得到什么，哪些问题仍不能回答？ | 核对最初方案与有记录的变更，保留重要阴性和不确定结果。在两次决定之前登记下方的对应关系。 |
| S07 | 同类论文让读者看到了哪些比较，哪些对本研究有用？ | 精读近期相近全文，核实图表原件和附件。按研究问题规划图表，比较对象、分母或时间不同要让人一眼分清。起草时不转交样文的篇幅、引文数和图数预算。 |
| S08–S12 | 读者能否据此理解研究设计、重复关键步骤、找到主要效应和精度？ | 关键设计留正文，次要技术细节可放补充方法。先表、再图、再写结果。现有 S12 独立审阅先读表图和说明，再核对原始结果与正文。 |
| S13–S16 | 是否遗漏会改变研究定位、解释或临床决策的既往证据？ | 按 [S13](../pipeline/stages/S13_reflib.md) 反查来源。引言展开临床后果、已知事实、证据缺口和目的。讨论解释异同、机制、替代解释、偏倚方向、适用范围和临床意义。各节写完随即医学润色。 |
| S17–S19 | 全稿真的回答了问题吗？ | 先组稿，再按[计量口径](measurement.md)复核。摘要应包含研究对象、做法、主要发现和必要的不确定性，结论强度受证据约束。独立读者要指出最可能导致拒稿的缺口、近邻论文的优势和读者最可能误解的地方。作者明确确认当前版后才冻结。 |
| S20–S25 | 适配期刊后，关键信息还读得到吗？ | 只在期刊副本落实实际限额。对照修改后的正文、表图、补充材料和上传文件，核对事实与交叉引用。 |

数量异常只触发回看。写得充分意味着读者能理解证据与边界，无需为了篇幅补背景、凑引文、重复数值或人为拆图。预定阴性结果、主要比较的精度或关键反证遗漏，即使篇幅很长也必须修订。设计不适用的模型、敏感性分析、统计图和补图无需制造。

## S05–S06 记录真实问题和结果

在现有 01_protocol/study_facts.json 中加入 reporting_questions。以下是一个示意条目，实际项目使用自己的问题、来源和已执行结果，不能复制示例充当科学证据。

~~~json
{
  "reporting_questions": [
    {
      "id": "symptom_change",
      "question": "随访时，两组症状变化的差异多大，估计有多精确？",
      "priority": "primary",
      "outcomes": ["primary:0"],
      "comparison": "inferential",
      "contrast_fact": "adjusted_difference",
      "findings": {"adjusted_difference": ["estimate", "ci_low", "ci_high"]}
    }
  ]
}
~~~

- outcomes 指向 idea.json 的 primary 和 secondary 数组，从 0 开始。每个预定结局都要能追踪。计划变更在最终方案中写清，不能把原始主要结局降为次要结局。新发现或解释性问题可用空数组。
- findings 复用 [numeric_facts](numeric-claims.md) 的标识符和真实字段。原始结果有估计值和区间时均应覆盖。按实际设计补充绝对量、事件数、分母、模型性能等。reported 下的结果对象要能追到目录，其他不影响临床结论的诊断性事实在 ancillary_facts 中按标识符说明用途。
- 直接推断组间差异时用 inferential，contrast_fact 指向由生产代码实际估计的对比，其结果对象与 context、values 同层有 kind 为 contrast。只有分组结果时用 descriptive，限定在描述层面。绝不能只给已有分组估计改标签。无比较任务时省略这两项。
- 定性发现或确实无法估计的结局可用空 findings 和 evidence 对象。source 指向 result_sources 中的真实结果文件，pointer 是原句所在的 JSON Pointer，quote 是原句。已记录的方案偏离可引用 01_protocol/protocol_final.md 及原文。已有数值不得借此隐去。
- 问题不预先绑定图表编号。分析边界随 S06 固定。后续图表布局变化走已授权的局部修改，不能重置原始科学判断。

## S09–S12 核实读者看到的内容

正文和表格沿用 claim_bindings.json 的 claims，按事实标识符、真实段落或工作表单元格核实。主结局要在正文 Results 或主表、主图直接读到。次要细节可在补充图表中。改变中心解释的结果以 priority 为 interpretation 登记，即使详细数值在附件，正文也要说明影响。叙述性和解释性问题在 result_passages 中以问题 id 对应 Results 原句。

仅靠图形承载数值或区间时，在同一个文件的 figure_readings 数组中记录实际图号 id、已读文件的 sha256、具体临床读法 reading，以及图内可读的 findings 字段。图表的 source_results 必须包含对应数值来源。不能把源数据中存在但图上看不到的区间列入。图注只解释读法。正文或表格已充分展示时无需重复登记图形读数。

独立审阅要复述比较对象、单位、时间、分母、加权方式和推断范围。分母混淆、条件比例与总体绝对率混淆、由分组区间直接推断差异，都要回到具体段落或图表处理。机器检查能核对位置和来源，不能判断医学相关性或证明某幅图真的清晰。

## S17–S19 复核后再决定是否交付

- 执行 benchmark.py metrics。看当前全文、逐篇总量、分节、引文并集、已核验文献库、附件及可比性。多个部分偏短时，同时回读最相近论文和未展示的结果。库内未引用的研究依 S13 的 usage.json 逐项处理。多篇同源报告不能当作独立验证。
- 优先补足真实缺口。保留异常时，在现有执行者验收的 range_deviations 下按信号名记录 section、passage、evidence、reason。section 使用小写章节名，passage 是该节当前原话，evidence 是原话中的 citekey、已绑定的事实标识符或 result_passages 的问题标识符。reason 写明该标识符、为什么此证据够用、剩余局限和保留理由。方法仅依据自身方案时也可使用 protocol_final，并在 source_quote 中写对应方案原句。
- 同一段能够解释同一章节和相关总量提示时，用 also 数组列出其余信号。不同章节使用各自原文。不能批量复制相同理由。若无法可靠测量 PDF 或 HTML，见 [measurement.md](measurement.md)。
- S18 在已有 Reporting completeness 中给出真实 Results 引句、最近邻 citekey、编辑风险、比较依据和误解风险。S19 分开汇报原始意见、修了哪里、实际复核范围、仍存疑点和当前文件。仅要求检查或说“继续”均不构成确认，必须等到“我确认这一版”。
- 标题或排版调整只更新消费者。补录已执行的方法常数来源要绑定原文和实际代码。公式、方向、单位或研究对象发生实质变化时，重新验证真实分析及受影响的结果和陈述。S17 已有独立 GO 且仅局部方法或结果需要补审时，沿用 early_review.py 的差异审阅，保留原报告。
- 期刊派生时继承原句和读图依据，改变编号、图件、文字或表格后只更新受影响的对应位置。若期刊图预览与正式文件不同，S23 需要读正式图并更新读数依据。科学母稿保持不变。

## 只读诊断

从本版工作流根目录运行以下命令。参数指向包含 01_protocol 和 07_manuscript 的项目目录。默认使用当前项目。

~~~powershell
.\.venv\Scripts\python.exe tools/manuscript/maturity.py --plan
.\.venv\Scripts\python.exe tools/manuscript/maturity.py --early
.\.venv\Scripts\python.exe tools/manuscript/maturity.py --project "研究目录\project"
~~~

三行分别用于方案、摘要前和组稿后，选择当前需要的一行。可用 --review 指向本轮执行者记录。needs_revision 表示发现具体缺口，review_needed 表示证据不足或需要医学复核，coverage_checked 只说明本次覆盖检查未发现缺口。该命令不写阶段状态、不代替在线文献核验、独立审阅或作者确认。旧项目没有对应关系时先复核，不能仅由记录缺失推断已发表结果错误。
