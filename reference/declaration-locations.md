# 投稿声明怎样分流和复核

作者应能看出每项事实写在哪里、为什么放在那里，以及哪项仍需处理。先核实内容，再决定排版。已发表同刊文章可帮助判断读者习惯，不能代替本刊当前稿型、投稿阶段的明确要求。

## 选刊后

在原有 `08_submission/submission_requirements.json` 的 `guide_rules` 内工作。使用 `tools/journal.py declarations` 查找线索，逐条阅读对应原文和例外条款。每项实际列入的内容都要登记，包括项目自行选用的项目。同一事实若要投递到两个位置，分两行登记，共用一个 `check.field` 对应的 `00_input/author_info.json` 事实。

| 要判断的问题 | 怎样记录 |
|---|---|
| 谁要求、适用什么情况 | 沿用 `topic=statements`、本轮 `source_id`、`locator`、原句 `quote` 和 `status`。区分 `required`、`recommended`、`allowed`、`unspecified`、`not_applicable`。后两类在 `reason` 说明查过的范围或不适用条件。禁止把待核实当作不适用。 |
| 具体写什么 | `check.type=declaration`。按事实键填 `field`。必要的委员会、资助编号等通过 `details` 引用同源事实键。需要区分适用对象、特殊术语或使用条件时，用规则级 `evidence_note` 记明判断及依据。可选、建议或指南未规定但本项目列入的声明加 `check.included=true`。 |
| 放在哪里 | `check.at` 选 `title_page`、`methods`、`end_matter`、`cover_letter`、`statements`、`supplement` 或 `portal`。独立补件另写实际 `upload_role`，同角色有多份时用 `upload_file` 指向清单中的确切路径。首页同时配置 `submission_layout.title_page_statements` 和对应证据。匿名稿依本刊规则另交首页，并检查身份泄漏。 |
| 为什么放这里 | 新期刊上下文用 `check.placement_basis` 区分指南指定 `guide_required`、指南允许且项目选用 `guide_allowed`、编辑选择 `editorial`。指南只要求内容、没有指定位置时，采用最后一种并解释选择。特殊位置措辞可用 `check.location_phrase` 摘录原句中的定位词并在 `evidence_note` 解释。 |
| 有无固定格式 | `check.label` 填实际展示标题，方法段内普通陈述可不填。仅在有依据时用 `order` 记录同一位置的顺序，用 `group_heading` 记录明确要求的文末总标题。若必须逐字一致，用 `exact_wording` 绑定原文，并先确认该措辞符合事实。 |

公开数据先核实原始采集、本次二次使用与本机构要求。伦理审批和参与知情同意分别填 `check.fact_scope`，可取 `source_collection`、`secondary_use` 或 `author_institution`。最后一种必须解释本刊明确要求的本地事实。确认原始来源无法证明本单位另有批准或豁免。可识别材料发表许可与参与同意分开判断。试验数据共享条款需单独判断适用性。可获取数据写清来源、周期或版本、访问途径，受限数据按实际授权说明。只询问无法从现有证据确认且确实必需的事实。

## 分流完成后

1. 首页、独立声明文件和文末所用的每项事实在 `08_submission/integration/statements.md` 只写一次。主稿方法段和文末按各自目标引用同一确认内容。独立文件、补件、信件分别核对实际上传版本。
2. 先确定去向，再用 `tools/journal.py arrange` 检查层级。文末零项不留空标题，单项优先独立标题，多项依本刊选择平铺或分组。`submission_layout.declarations.format` 支持 `auto`、`flat`、`grouped`。强制总标题即使只剩一项也须保留。特殊标题同步写入 `submission_layout.declarations.heading` 或 `main_text_headings`。缩写表按独立规则处理。
3. 对照真实清单和 Word，逐处核对事实、位置、标题、顺序及重复要求。未标注的自然语言、匿名性与语义仍须读稿。非 Word 的签字表单用有文件依据的人工检查。未操作的系统项和作者专属项保持待处理。`ai_use` 仅由作者决定，使用 `at=author`，不代写、不索要措辞。
4. S24 直接在作者审阅摘要展示文件与位置、指南依据或编辑选择及未决事项。转投保留已确认事实，按新刊重新决定位置、匿名与格式。旧上下文不追溯新增字段。
