# 按读者实际看到的内容检查缩写

## 从科学稿到投稿稿

- S07 在图表计划中登记预计用到的词和释义。第一次制作时就处理图内标签、图注、表头、单元格和表注。S17 从成稿反查新增项与删改项，计划不能代替成稿。
- 题名、摘要、正文、每张表、每幅图和每个独立补件各自核对。摘要中展开过的术语在正文首用时仍须检查。切勿把参考文献刊名、作者姓名首字母或表号当作医学缩写。不要只看大写字母或名为 Abbreviations 的段落。
- 科学稿默认在图表中实际使用超过 8 个不同缩写，或某处释义清单超过 50 词时集中列示。正文术语不计入此数。保留单位、符号、误差线及独立读图读表所需的解释。只有总表确实可替代局部清单时才删去重复解释。短清单也应避免遮蔽重要信息。
- S20 对照本刊当前文章类型、指南原句及投稿系统，分别确定各处要求。未规定时用 auto。转投重新判断，不能把旧刊的例外当成新刊规则。S21 先核对去向，S22 核对已组装的期刊稿；只改期刊副本。集中表可独立成节，不需要为它增设空声明区。
- S23 的最终文件测量重读实际上传清单，分别检查 Word、工作表、图注与可读图中文字。无法读取的图片、未判定的释义和含义依赖语境的内容须打开成品检查。S24 在原有作者摘要中展示总表去向、实际漏项和例外。S25 对照冻结文件核对，不将运行成功当作目视通过。

## 本刊规则的写法

1.40 起，新期刊任务在 `08_submission/target_journal.json` 的 `abbreviation_policy` 中记录下列七项。以下仅演示不同要求如何并存，各条依据须替换为真实的本刊条款。没有相应规定的范围只写 `{"mode":"auto"}`。

```json
{
  "title": {"mode":"avoid"},
  "abstract": {"mode":"avoid"},
  "body": {"mode":"first_use", "rule_id":"body-terms"},
  "tables": {"mode":"local_required", "at":"footnotes", "rule_id":"table-notes"},
  "figures": {"mode":"local_required", "rule_id":"figure-terms"},
  "supplements": {"mode":"auto"},
  "central": {"mode":"required", "position":"standalone", "heading":"Abbreviations", "coverage":"displays", "rule_id":"glossary"}
}
```

| 设置 | 使用条件 |
|---|---|
| auto、avoid | 前者按可读性检查，后者提示尽量改用全称。两者均不等于禁用。 |
| forbidden、first_use、local_required | 分别表示明确禁止、首次使用即定义、在本阅读范围内必须解释。表格的 at 可取 any 或 footnotes，图片可取 any 或 legend。要求写入图注时，单独在图内解释不能替代图注。 |
| exempt、define | 在相应范围列出有依据的豁免词或需特别识别的术语。标准单位可按惯例处理，常用统计缩写不会因常见而自动豁免。 |
| central | mode 可为 auto、required 或 forbidden。position 可为 auto、standalone 或 declarations。heading 记录实际标题。coverage 用 displays 表示图表术语，all 表示各阅读范围的术语。 |

强制条款或例外的 `rule_id` 必须关联本次 `submission_requirements.json` 中有效的 `guide_rules` 行，写清来源、原句、定位与涉及的上传角色。自动核对用 `check.type=profile`、`field=abbreviation_policy`，`value` 与本次配置一致。需人工判断的条款可用已有的 manual 复核。只记录指南网址不能证明实际文件合规。

明确违反强制要求、同一语境中释义冲突、引用不存在的总表或总表漏掉应列术语，会阻止交付。建议性措辞、可能存在多义的缩写、无法提取的图中文字列入原有核对清单，凭当前成品和原文判断。若修改了来源、图表内容或期刊要求，只重查受影响的范围及其交付文件。
