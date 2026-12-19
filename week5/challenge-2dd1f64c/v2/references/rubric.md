# 筛选与排序量表（rubric）v1.0.0
对应引擎：`scripts/screenrank.py`（常量 `WEIGHTS` / `THRESH` / `LABEL_ZH` 与本文件一一对应）

## 1. 概念与相关性（可复算）
- 概念来源：研究问题 + 纳入标准文本 → 英文词元（去停用词）+ 中英术语表（`ZH_GLOSSARY`）+ 同义词组（`EN_GROUPS`）；排除标准词单独成表，不参与相关性。
- 概念命中：标题命中记 1.0，仅摘要命中记 0.8；`relevance = Σ命中强度 / 概念总数`，四位小数。
- 三档相关性：`direct ≥ 0.50 且命中≥2个概念（或概念数≤1）`；`indirect ≥ 0.22`；其余 `irrelevant`。
- 方法/设计概念（`METHOD_TERMS`）命中即 `method_hit=True`。

## 2. 加权打分（权重写进结果，可手工复算）
| 分量 | 权重 | 取值 |
|-|-|-|
| relevance | 0.55 | 上文 relevance |
| design_fit | 0.15 | 要求 RCT：命中 randomised/rct=1.0 否则 0.35；要求原始研究：原始=1.0、预印本=0.6、综述=0.25、未知=0.5；否则综述=0.8、预印本=0.8、其余=1.0 |
| time_fit | 0.10 | 有范围：范围内=1.0、年份缺失=0.5、超范围=0.0；无范围=1.0 |
| completeness | 0.10 | (摘要有 / 年份有 / 来源有 / DOI或URL有) 四项均值 |
| source_quality | 0.10 | 正式期刊=1.0、正式会议/其他=0.85、正式综述=0.85、预印本=0.45、未知=0.5 |

`score = Σ 权重×分量`（四位小数）。结果中每条记录带 `score_components`（已乘权重），验证器会复算。

## 3. 标签体系与边界约定（判定顺序自上而下，首个命中生效）
| 序 | 标签 | 判定条件 |
|-|-|-|
| 1 | exclude 排除 | 年份超范围；或命中排除条件≥60%且非直接相关；或 `relevance < 0.22`（且概念数>0） |
| 2 | uncertain 待定 | 未能抽取概念（FLAG_NO_CRITERIA）；缺摘要（FLAG_MISSING_ABSTRACT）；重复记录元数据冲突（FLAG_METADATA_CONFLICT）；输入标注意见分歧（FLAG_ANNOTATION_CONFLICT）；相关性落在直接/间接阈值 ±0.03 边界带（FLAG_BOUNDARY_BAND）；命中排除条件但判为直接相关（FLAG_ENGINE_VS_EXCLUSION）；输入标注与引擎相反（FLAG_ENGINE_VS_OPINION） |
| 3 | core_evidence 核心证据 | 直接相关且 `score ≥ 0.62` |
| 4 | method_reference 方法参考 | 直接相关但 `score < 0.62`；或间接相关且命中方法/设计概念 |
| 5 | background 背景资料 | 其余间接相关 |
| — | duplicate | 仅出现在 `decisions`：非规范成员，`duplicate_of` 指向规范记录 |

- 排除不是删除：被排除记录仍完整写入 `decisions` 并带理由码与证据，可追溯。
- 待定区最小化：只有真正信息不足/冲突/边界才进待定，其余走确定性规则。

## 4. 平局处理
排序键：`score 降序 → relevance 降序 → year 降序（缺失视为 -1）→ group_id 升序`。
相同 4 位小数的记录共享 `tie_group`（T001、T002...），报告中写明并列组与规则。

## 5. 去重与版本合并（并查集）
- 合并依据（`basis`）：同 DOI（规范化小写、去 `doi.org` 前缀）、同 arXiv 基础号（去 `vN`）、规范化标题完全相同（小写、去标点与空白）、近重复标题（词集 Jaccard ≥ 0.85 且长度比 ≥ 0.75 且第一作者一致，或双方无作者时年份一致）。
- 规范记录：正式发表版优先 > 预印本 > 未知；同质量取元数据更全者；再按输入顺序。
- 版本规则 `version_rule`：`preprint_superseded_by_published` / `preprint_versions_merged` / `duplicate_export_merged` / `single_record`。
- 元数据冲突只在可比较成员间判定（有正式版时只看正式版）：年份或来源不一致 → `metadata_conflict`，记录转待定并写入 `conflicts`。

## 6. 冲突处置
| 类型 | 识别 | 处置 |
|-|-|-|
| annotation_conflict | 输入记录带 opinions/annotations/labels 等且规范化结论不一致 | 不采用多数票；标 uncertain；升级 P1 人工复核；写入 conflicts |
| opinion_vs_engine | 输入标注唯一但与引擎结论不一致 | 保留两方记录，标 uncertain（引擎相反时）或记录分歧码，升级 P1 |
| metadata_conflict | 重复成员年份/来源不一致 | 规范记录合并元数据，标 uncertain，升级 P1 |
| preprint_version | 预印本与正式版同组 | 正式版为规范记录，预印本标 duplicate_of；不升级 |
| same-study candidate | 第一作者+年份相同、标题相似但未达合并阈值 | 仅在 review_queue 提示（不自动合并，不臆断） |

## 7. 理由码表
`EXCLUDE_OUT_OF_TIME_RANGE` `EXCLUDE_BY_CRITERION` `EXCLUDE_LOW_RELEVANCE` `FLAG_NO_CRITERIA` `FLAG_MISSING_ABSTRACT`
`FLAG_METADATA_CONFLICT` `FLAG_ANNOTATION_CONFLICT` `FLAG_BOUNDARY_BAND` `FLAG_ENGINE_VS_EXCLUSION`
`FLAG_ENGINE_VS_OPINION` `FLAG_OPINION_OVERRIDDEN` `FLAG_YEAR_MISSING` `CORE_THRESHOLD_MET` `SCORE_BELOW_CORE`
`METHOD_REFERENCE` `BACKGROUND` `RELEVANCE_DIRECT` `RELEVANCE_INDIRECT` `RELEVANCE_IRRELEVANT`
`METHOD_CONCEPT_HIT` `VERSION_PREPRINT` `PREPRINT_SUPERSEDED` `DUPLICATE_MERGED`

## 8. 置信度
起始 0.92；缺摘要 −0.45；元数据/标注冲突 −0.30；边界带 −0.12；缺年份 −0.08；缺来源 −0.05；缺 DOI −0.03；合并组 −0.03；截断到 [0.15, 0.95]。

## 9. 异常处置
| 情形 | 处置 |
|-|-|
| 候选集为空 | status=`empty_candidate_set`，排序为空，留原因，不补造 |
| case.json 缺失/非法 | status=`error`，写 honest result.json（含 errors），退出码 0 |
| 无研究问题/无标准 | status 保持 success 但全部转待定并写 FLAG_NO_CRITERIA 与 warnings |
| 无时间范围 | time_fit 恒 1.0，warnings 说明 |
| 无 k | 默认 k=10，warnings 说明 |
| 超长/超多记录 | 候选数 ≤ 500 全量两两比对；超过则按年份+首词分块 |
| 接口/权限异常（上游无候选） | 同“候选集为空”，写明未完成部分 |

## 10. 限制
确定性词表匹配，不做语义推理；同义改写可能低估相关性；不进行全局召回声明；不替代人工终审。
版本：1.0.0（引擎、量表、说明同步维护，改阈值即改版本号）。
