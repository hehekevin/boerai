# 筛选与排序量表（rubric）v2.0.0
对应引擎：`scripts/screenrank.py`（常量 `WEIGHTS` / `THRESH` / `PICO_WEIGHTS` / `IDF_CFG` / `ADJ_CFG` / `AUDIT_CFG` 与本文件一一对应；可用 `--config templates/rubric.config.json` 覆盖，非法配置会被拒绝并写入 `warnings`，生效配置的 `source/path/sha1` 记入 `result.method.config`）。
配套文档：`references/annotation-guide.md`（标签边界例与有界改判指南）。

## 1. 概念与相关性（可复算，v2.0.0 扩展）
- 概念来源（按优先级与去重合并）：
  1. 研究问题 + 纳入标准文本 → 英文词元（去停用词与 PICO 元词）+ 中英术语表（`ZH_GLOSSARY`）+ 同义词组（`EN_GROUPS`）；
  2. **题面查询输入**：`case.json` 中 `keywords / keyword / search_terms / search_queries / queries / boolean_query / topic_terms / synonyms / mesh_terms` 等字段的文本（题面 "actual query inputs"），每个概念带 `origin="query_input"` 与 `query_refs=["Q01", ...]`，写入 `query_plan.query_inputs` 与 `result.query_hits`（查询 → 命中记录映射）；
  3. `--terms` 追加词。
  - 排除标准词单独成表，不参与相关性；PICO 元词（population/intervention/design/outcome/exclude/review…）与停用词不作为概念；纳入标准的「维度: 内容」前缀会被剥离，维度写入该概念的 `dim`。
- **PICO 维度与权重**（`PICO_WEIGHTS`）：`population 1.0 / intervention 1.0 / design 0.9 / outcome 0.6 / general 0.7`。维度来源：纳入标准显式维度（population/intervention/comparison/outcome/design/time）> 术语启发式（设计词表 → design、人群/疾病词表 → population、结局词表 → outcome、干预/技术词表 → intervention、其余 general）。
- **批内 IDF**（`IDF_CFG`）：`idf_raw = ln((N+1)/(df+1)) + 1`（N=去重组数，df=命中该概念（标题或摘要）的组数）；`idf_norm = clamp(idf_raw / max(idf_raw), floor=0.5, ceil=1.5)`；`weight_c = pico_weight(dim_c) × idf_norm_c`。`enabled=false` 时 `idf_norm=1`。
- 概念命中：标题命中记 1.0，仅摘要命中记 0.8；`relevance = Σ(命中强度 × weight_c) / Σ(weight_c)`，四位小数（`result.query_plan.concepts[*].weight/idf/df/dim` 可复算）。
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
| 3a | background（设计约束降级） | 筛选条件要求原始研究或 RCT，而记录是综述/荟萃分析 → 背景资料（`REVIEW_NOT_ORIGINAL`），不作为核心/方法证据 |
| 3b | method_reference（设计约束降级） | **仅要求 RCT**（未同时写 original research）且直接相关、分数过线，但记录未命中 randomized/rct → 方法参考（`DESIGN_NOT_RCT`） |
| 3c | core_evidence 核心证据 | 直接相关且 `score ≥ 0.62`（且无上述设计降级） |
| 4 | method_reference 方法参考 | 直接相关但 `score < 0.62`；或间接相关且命中方法/设计概念 |
| 5 | background 背景资料 | 其余间接相关 |
| — | duplicate | 仅出现在 `decisions`：非规范成员，`duplicate_of` 指向规范记录 |

- 排除不是删除：被排除记录仍完整写入 `decisions` 并带理由码与证据，可追溯。
- 待定区最小化：只有真正信息不足/冲突/边界才进待定，其余走确定性规则。
- **有界语义改判**（可选，`--adjudicate`）：只允许改判当前 `uncertain` 的记录；目标标签仅限 `core_evidence/method_reference/background/exclude`；必须给出该记录标题/摘要的**逐字子串**引文（≥8 字符）；接受条数 ≤ `max(1, floor(max_ratio × 组数))`，默认 `max_ratio=0.2`；不合规请求逐条拒收并写原因码；通过者写 `label_source="adjudicated"`、`adjudication`、理由码 `AGENT_ADJUDICATED`，并从 `review_queue` 移除；全部记录写入 `result.adjudications` 与 `changes`。不传 `--adjudicate` 时行为与 v1 相同（除相关性口径升级）。

## 4. 平局处理
排序键：`score 降序 → relevance 降序 → year 降序（缺失视为 -1）→ group_id 升序`。
相同 4 位小数的记录共享 `tie_group`（T001、T002...），报告中写明并列组与规则。selftest 用 15 条精确同分记录验证 tie_group 唯一与顺序确定性。

## 5. 去重与版本合并（并查集）
- 合并依据（`basis`）：同 DOI（规范化小写、去 `doi.org` 前缀）、同 arXiv 基础号（去 `vN`）、规范化标题完全相同（小写、去标点与空白）、近重复标题（词集 Jaccard ≥ 0.85 且长度比 ≥ 0.75 且第一作者一致，或双方无作者时年份一致）。
- 规范记录：正式发表版优先 > 预印本 > 未知；同质量取元数据更全者；再按输入顺序。
- 版本规则 `version_rule`：`preprint_superseded_by_published` / `preprint_versions_merged` / `duplicate_export_merged` / `single_record`。
- 元数据冲突只在可比较成员间判定（有正式版时只看正式版）：年份或来源不一致 → `metadata_conflict`，记录转待定并写入 `conflicts`。
- **study_family（v2.0.0）**：首作者相同 + 年份相同 + 标题 Jaccard ∈ [0.55, 0.85) 的两组**不合并**，而是归入同一 `study_family`（F001…）：排名保持分数顺序，`family_blocks` 给出家族成员的相邻展示块与位次；top-k 选择时每个家族最多取 1 篇（其余成员保留在排名中，标 `TOP_K_FAMILY_DEDUPED` 且 `family_suppressed_in_topk=true`）。

## 6. 冲突处置
| 类型 | 识别 | 处置 |
|-|-|-|
| annotation_conflict | 输入记录带 opinions/annotations/labels 等且规范化结论不一致 | 不采用多数票；标 uncertain；升级 P1 人工复核；写入 conflicts |
| opinion_vs_engine | 输入标注唯一但与引擎结论不一致 | 保留两方记录，标 uncertain（引擎相反时）或记录分歧码，升级 P1 |
| metadata_conflict | 重复成员年份/来源不一致 | 规范记录合并元数据，标 uncertain，升级 P1 |
| preprint_version | 预印本与正式版同组 | 正式版为规范记录，预印本标 duplicate_of；不升级 |
| same-study candidate | 第一作者+年份相同、标题相似但未达合并阈值 | 标为同一 `study_family`，在 review_queue 提示（P3），不自动合并；top-k 取 1 篇 |

## 7. 理由码表
`EXCLUDE_OUT_OF_TIME_RANGE` `EXCLUDE_BY_CRITERION` `EXCLUDE_LOW_RELEVANCE` `FLAG_NO_CRITERIA` `FLAG_MISSING_ABSTRACT`
`FLAG_METADATA_CONFLICT` `FLAG_ANNOTATION_CONFLICT` `FLAG_BOUNDARY_BAND` `FLAG_ENGINE_VS_EXCLUSION`
`FLAG_ENGINE_VS_OPINION` `FLAG_OPINION_OVERRIDDEN` `FLAG_YEAR_MISSING` `FLAG_SAME_STUDY_CANDIDATE`
`FLAG_SAME_STUDY_FAMILY` `TOP_K_FAMILY_DEDUPED` `CORE_THRESHOLD_MET` `SCORE_BELOW_CORE`
`REVIEW_NOT_ORIGINAL` `DESIGN_NOT_RCT` `AGENT_ADJUDICATED` `METHOD_REFERENCE` `BACKGROUND`
`RELEVANCE_DIRECT` `RELEVANCE_INDIRECT` `RELEVANCE_IRRELEVANT` `METHOD_CONCEPT_HIT`
`VERSION_PREPRINT` `PREPRINT_SUPERSEDED` `DUPLICATE_MERGED`

## 8. 置信度
起始 0.92；缺摘要 −0.45；元数据/标注冲突 −0.30；边界带 −0.12；缺年份 −0.08；缺来源 −0.05；缺 DOI −0.03；合并组 −0.03；截断到 [0.15, 0.95]。有界改判不改置信度（改判来源单列 `label_source`）。

## 9. 异常处置
| 情形 | 处置 |
|-|-|
| 候选集为空 | status=`empty_candidate_set`，排序为空，留原因，不补造 |
| case.json 缺失/非法 | status=`error`，写 honest result.json（含 errors），退出码 0 |
| 无研究问题/无标准 | status 保持 success 但全部转待定并写 FLAG_NO_CRITERIA 与 warnings |
| 无时间范围 | time_fit 恒 1.0，warnings 说明 |
| 无 k | 默认 k=10，warnings 说明 |
| 超长/超多记录 | 候选数 ≤ 500 全量两两比对；超过则按年份+首词分块 |
| 接口/权限异常（上游无候选） | 同「候选集为空」，写明未完成部分 |
| 配置文件非法 | 忽略非法项并写 warnings；生效项记入 `method.config` |
| adjudicate 文件非法/不合规请求 | 逐条拒收（`REJECT_*` 原因码）并写入 `adjudications`，不影响其余结果 |
| Agent 改判超限 | 超出 `max(1, floor(ratio×组数))` 的请求拒收 `REJECT_QUOTA_EXCEEDED` |

## 10. 限制
确定性词表/概念匹配，不含语义推理；同义改写可能低估相关性；不进行全局召回声明；不替代人工终审；IDF/权重变化会影响分数，但所有分量与权重随结果输出可复算。

## 11. 验证器不变量（`validate`，14 项）
1 覆盖全部输入（decisions 数 = 输入数，无重复 id）；2 排序符合平局规则；3 排名条目必需字段完整；4 标签枚举合法且带理由码/证据；5 权重和为 1；6 分数可由分量复算；7 标签计数与覆盖统计一致；8 top_k 不超过 k 且不含排除；9 output_contract 字段齐全；10 status 合法；11 status 与覆盖诚实一致；12 改判有界且引文逐字（≤上限、来自 uncertain、已一致落到 ranking）；13 top_k 每个 study_family 至多 1 篇；14 `query_hits` 只指向排名中存在的记录。

## 12. 增益审计（`audit`，本地确定性）
- **朴素基线**：标题字面词频命中数（同分按输入原序），无去重/标签/阈值；输出与 v3 的 top-k 重合、Jaccard、位次 Spearman、基线 top-k 中被 v3 标为排除/待定的条目数。
- **扰动稳定性**：固定种子 LCG，随机丢弃 10% 组，重算批内 IDF 与分数，重复 20 次；报告 top-k 重合率（均值/最小）与位次 Spearman（均值/最小）。
- **人工负担**：待定占比、review_queue 规模及每个 top-k 条目对应的人工复核条数。
- 产物：`audit.json`、`audit.md`（`audit` 子命令 `--out` 目录，同时在其中 `run/` 下输出一次完整 `result.json`）。基线是本引擎实现的朴素对照，不冒充组织方白板或官方分数。

版本：2.0.0（引擎、量表、说明、配置模板同步维护，改阈值/权重/规则即改版本号并在 `CHANGELOG.md` 记录）。
