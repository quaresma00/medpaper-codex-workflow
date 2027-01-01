# 从检索命中追到论文里的论点

适用于锁定在 1.42 或更新版本的科学稿。复用 `06_refs/usage.json`，不建第二套文献库。

## 在动笔前找出漏掉的证据

S02 和 S12 可用 `tools/manuscript/maturity.py --literature` 只读查看检索范围。
加入 `--details` 可定位每个 PMID 来自哪些检索，以及命中的主题、关联记录和未处理的候选。
尚未填写主题时，候选数为零不表示没有相关研究。摘要仅统计检索线索，不能代表全文回溯或引文核验已经完成。

S13 先检查临床后果、最接近的研究、相反结果、方法原始依据和解释边界。
把这些问题放在前面，再决定是否需要扩检。保留早期文献和反例，即使它们不适合用作篇幅样文。
S15 精读后，用同一份记录补查新线索。S14、S16 核对各自论点，S17 核对组稿后的实际段落。

| usage.json 字段 | 如何填写 |
|---|---|
| `screening.concepts` | 按研究问题提供关键词组。每组列出可替换的同义词和缩写，组间需要同时命中。例如 `[["referral","referrals"],["adult","adults"]]`。程序检查标题、摘要和可识别的参考文献。实际阅读还要覆盖用语不同的近邻研究。 |
| `screening.other_topics` | 按主题概括普通无关命中的排除依据、仍有疑问的主题和下一步检索方向。 |
| `screening.truncated[cache_file]` | `cache_file` 为检索清单中的实际相对路径。若检索截断，优先扩大检索量取全，否则分组补查。在 `searches` 列出完整补查的缓存路径，在 `direction` 说明覆盖的剩余问题。旧检索仍记为截断。同一检索完整重跑且覆盖旧命中时可自动识别。 |
| `screening.bibliographies[citekey]` | 对每篇样文和精读来源，保留所读全文的 `sha256`、参考文献位置 `locator`、读后判断 `finding` 和线索数组 `leads`。确无相关线索可写空数组。章节或作者稿使用已经登记的同一版本与页段。 |
| `priority_sources` | 额外高相关线索数组。使用库内真实 citekey 或已从 PubMed 检索和读取记录的 `pmid数字`。程序提示不能代替人工筛读，只有一篇直接反证也要加入。 |

先用 `tools/pubmed/client.py search` 补查，需引用时用 `tools/pubmed/build_library.py` 入库，
再运行 `tools/pubmed/verify.py`。入库后按正式 citekey 引用和登记。核清更正、撤稿、重复发表、
同一队列的不同随访。保留影响结论的差异，同一论文的不同标识不能重复计数。
文献库少于默认提示量时仍须按 [S13](../pipeline/stages/S13_reflib.md) 做有依据的扩检，
已明确约定的文献数量独立验收。

## 逐篇判断何处需要补写

每个主题命中、优先线索和追溯新增的重要研究在 `source_review[key]` 中记录一次。
用 `signal` 标明直接先例 `direct`、相反结果 `contrary`、方法依据 `method`、
重复出现的相关来源 `repeated` 或其他近邻研究 `related`。写明受影响的
`section`（introduction、methods 或 discussion）、具体论点 `claim` 及对该论点的影响
`implication`。遇到关联更正或更新，在 `version_note` 写明所核对的关联 PMID 及影响。
正文写成后补入当前段落的原文 `passage`，包括实际引文标记。最接近的样文须在引言或讨论中完成对照。

| decision | 所需依据 |
|---|---|
| `cite` | `excerpt` 为来源摘要或已登记全文中有意义的短段原文。将该文实际引在这个论点上。详细数值和方法必须核读全文。 |
| `different_scope` | 提供原文 `excerpt`、比较维度 `axis` 与具体差异 `difference`。可用维度为 population、decision、comparator、outcome、time、method、design、setting。 |
| `covered` | 除差异依据外，给出替代文献的 `covered_by` 和 `replacement_excerpt`，并在对应段落实际引用替代来源。相反证据不能这样处理。 |
| `unavailable` | 可验证题录但证据无法获得时，说明 `uncertainty` 与 `next_search`，将 `action` 记为 `qualify` 或 `withdraw`。相应限缩或撤回主张，定位修订后的段落。没有原文不能声称已经排除该研究。 |

参考文献中只有 DOI 时，以该 DOI 单独在 PubMed 查询。确有零命中时，按
`doi:小写DOI` 保留线索，只能用来说明尚未解决的不确定性。若仍需要该文判断核心结论，
继续寻找能合法使用的全文，必要时向作者索取，暂停相关结论。不得用“未获取”推断“首次发现”。
独立审阅者须判断补入或删改的内容是否足以解决问题。数量异常本身不产生合格结论。
