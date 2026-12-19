# 合并策略表与判定口径（merge-policy）

本文件说明 `mergekit.py` 的确定性判定口径，与 `templates/merge_policy.json`（引擎默认策略的完整副本）一一对应。可用 `--policy 自定义.json` 覆盖其中任意片段，覆盖情况写入 `result.json.method.policy`（`source`、`path`、`sha1`、`applied`、`applied_keys`、`ignored_keys`）。

## 1. 去重：全对比较 + 并查集 + 规则码

对输入记录两两比较（`match_records`），先看强标识，再看标题：

| 优先级 | 规则码 | 判定 | 说明 |
|-|-|-|-|
| 1 | `DOI_EXACT` | 合并 | 规范化 DOI 相同（去 `https://doi.org/` 前缀、casefold） |
| 2 | `PMID_EXACT` | 合并 | 纯数字 PMID 相同 |
| 3 | `PMCID_EXACT` | 合并 | `PMC\d+` 相同 |
| 4 | `ARXIV_EXACT` | 合并 | arXiv 号（去版本后缀）相同 |
| 5 | `TITLE_EXACT` | 合并 | 标题规范化后完全相同且长度 ≥ `title_exact_min_chars`(12)；若首作者冲突 → 拒绝 `AUTHOR_CONFLICT`，年份超容差 → 拒绝 `YEAR_CONFLICT` |
| 6 | `AUTHOR_YEAR_TITLE_FUZZY` | 合并 | 标题 token Jaccard ≥ `author_year_title_jaccard`(0.90)、首作者兼容（`require_author_match_for_fuzzy`=true）、年份差 ≤ `year_tolerance`(1) |
| 7 | `TITLE_FUZZY_HIGH` | 合并 | 标题 token Jaccard ≥ `title_fuzzy_high_jaccard`(0.97) 且长度比 ≥ `title_fuzzy_length_ratio`(0.80)，且作者不冲突 |

拒绝码（不合并，进入 `dedup.rejects`）：

| 拒绝码 | 触发 | 去向 |
|-|-|-|
| `DOI_CONFLICT` | 双方都有 DOI 且不同，但标题相同或 Jaccard ≥ 0.85 | 仲裁队列 `DOI_CONFLICT`（P1）+ 缺口 `duplicate_doi_conflict` |
| `AUTHOR_CONFLICT` | 标题完全相同但首作者 token 不兼容 | 仲裁队列（P2） |
| `YEAR_CONFLICT` | 标题相同/高度相近（J ≥ 0.6）但年份超出容差 | 仲裁队列（P2） |
| `AMBIGUOUS_TITLE_MATCH` | 标题 Jaccard 落入 0.78–合并阈值之间的近阈值带 | 仲裁队列（P3） |

**并查集与传递阻断**：候选合并边按（规则优先级, -score, i, j）确定性排序后依次 union。已被拒绝的记录对（如 DOI 冲突）不会被「传递合并」间接并入同一簇：若一条候选边会连起一对已拒绝记录，则该边不采纳并记入 `dedup.blocked`（`blocked_reject_pair`、`blocked_reject_code`、`reason`），每簇至多保留可证实的身份关系，其余交人工。`dedup.summary` 给出 `input_records / clusters / edges_accepted / edges_blocked / rules{各规则码计数} / rejections{各拒绝码计数}`。守恒：每条输入记录恰好属于一个簇，`clusters == merged_records`。

## 2. 字段合并：逐字段优先级 + 规范化相等

对簇内每个规范字段独立合并：

1. 统计各来源状态（`present/missing/unknown/not_applicable`），`source_counts` 之和恒等于簇内来源数。
2. 若所有 `present` 来源的规范化取值相同 → `rule = UNANIMOUS`，取字段优先级表中最靠前的来源（展示值可带原始标点）。
3. 规范化取值不同 → 按 `field_priority[field]` 顺序选第一个提供 `present` 值的库；选中的库与未规范化比较相等时，规则记 `FIELD_PRIORITY_NORMALIZED`，否则 `FIELD_PRIORITY`，并写入冲突记录。
4. 字段优先级缺省：`title/authors/year/venue/doi`：crossref → pubmed → europepmc → publisher → openalex → `*`；`pmid`：pubmed → europepmc → crossref；`pmcid`：europepmc → pubmed → crossref；`arxiv_id`：arxiv → crossref → openalex；`abstract`：publisher → pubmed → europepmc → crossref → openalex；其他见 `templates/merge_policy.json`。未列出的库排在 `*` 之后（rank 1000）。

### 冲突级别与仲裁升级

| 级别 | 字段（默认） | 去向 |
|-|-|-|
| major | `title`, `authors`, `year`, `doi`, `type` | `conflicts`（`severity=major`）+ 仲裁队列 `MAJOR_FIELD_CONFLICT`（`title/authors/doi/year` P1，其余 P2） |
| minor | `venue`, `volume`, `issue`, `pages`, `publisher`, `language`, `issn`, `url`, `keywords` | 仅记 `conflicts`（`severity=minor`） |
| 摘要 | `abstract` | 仅长度差异超阈值时记 minor 冲突（`abstract_conflict: "length_only"`） |

每条冲突记 `conflict_id(CF###)`、`cluster_id`、`record_id`、`field`、`chosen`、`chosen_from{db,record_id,path}`、`alternatives[{db,record_id,path,value}]`、`rule`、`policy`、`priority_order`、`severity`。仲裁项记 `queue_id(ARB###)`、`type`、`priority(P1/P2/P3)`、`cluster_ids`、`record_keys`、`field`、`question`、`evidence`、`suggested_action`。仲裁队列只提出问题与证据，**不擅自裁决**。

### 字段级 provenance（P1）

`merged_records[i].provenance[field]` 对每个字段给出：

- `state`、`value`（最终采用值，与 `merged_records[i][field]` 严格一致）、`rule`；
- `chosen{db, record_id, path, raw_key, alias, raw_value}`：`path` 是可在 `case.json` 中用点/下标语法回解的原始路径（如 `databases.europepmc.records[0].authorString`）；
- `priority_order`（该字段的库优先级序列）、`source_states`（各来源状态）、`candidates[]`（各来源的候选值与状态）。

非 `present` 字段值为 `null` 且 `chosen` 为空；引擎从不补造缺失值。

## 3. 文献类型与撤回

- 撤回识别（`detect_retraction`）：`retracted/is_retracted/withdrawn` 为真、`update_to/update_type/notice_type/relation/comment` 含撤稿词、标题命中撤稿前缀（`Retracted:`、`Retraction:`、`This article has been retracted`、`撤稿`、`已撤回` 等）、`type` 为 `retraction`。记录**保留**并标 `retracted=true`、`retraction.evidence[]`，同时记缺口 `retracted`。
- 若簇内同时出现「撤回来源」与「显式未撤回来源」（`retracted: false`）→ `retracted=true` 并记 `retraction_conflict` 缺口 + 仲裁 `RETRACTION_CONFLICT`（P1）。
- 关键字段缺失（`title/authors/year` 最终为 `missing`/`unknown`）→ 缺口 `missing_critical_field` + 仲裁 `MISSING_CRITICAL_FIELD`（P2）。

## 4. 数据库健康、失败降级与缺口披露（P6）

`databases[db].status` 取值固定为 `ok / rate_limited / timeout / field_changed / failed`：

| 状态 | 识别依据（按序） |
|-|-|
| `rate_limited` | 原始状态含 rate/limit，或 HTTP 429，或错误信息含 too many requests / quota / throttle |
| `timeout` | 原始状态含 timeout，或 HTTP 408/504，或错误信息含 timed out / timeout / deadline exceeded |
| `field_changed` | 声明了 schema/parse 错误，或错误信息含 schema / field missing / unexpected / parse / decode / key not found |
| `failed` | HTTP ≥ 400，或状态/错误含 fail / error / unavailable / 5xx，或该库为任务声明必需但输入中完全没有响应块 |
| `ok` | 其余（若 `has_more=true` 或 `total > returned`，另记缺口 `db_partial_page`；`returned=0` 记 `db_empty`） |

缺口类型（`gaps[].type`，共 12 类，各带 `gap_id(GAP###)`、`detail`、`impact`、`disclosed: true`）：`db_unavailable`、`db_rate_limited`、`db_timeout`、`db_field_changed`、`db_partial_page`、`db_empty`、`expected_db_missing`、`retracted`、`retraction_conflict`、`encoding_unresolved`、`missing_critical_field`、`duplicate_doi_conflict`。编码修复本身（已修复成功）不记为缺口，而是记入 `encoding_repairs[]` 与 `changes[]`。

### status 与 overall 规则

- `status`：`error`（输入非法/致命错误，写诚实骨架）｜`empty`（解析成功但 0 条记录）｜`partial`｜`success`。
- `overall = complete` 仅当：所有出现或声明的库状态都是 `ok`、无 `db_partial_page`、无 `encoding_unresolved`、无 `duplicate_doi_conflict`、无 `missing_critical_field`、无 `retraction_conflict`、每条合并记录的 `title` 均为 `present`；否则 `overall = incomplete`，并在 `incomplete_reasons[]` 逐条给出原因（如 `db:openalex:rate_limited`、`duplicate_doi_conflict`、`missing_title:M003`、`empty_result`）。
- `overall` 与 `status` 的对应：`complete ↔ success`；`incomplete ↔ partial/empty/error`。任何失败都不抛异常、不退出非 0，而是写出带 `errors[]`/`uncertainty[]` 的 `result.json`。

## 5. 查询适配与逐库贡献（P5）

- 查询适配（`queries.queries[]`）：`adaptation ∈ adapted / copied / unknown`。`copied` 指查询文本与 `base_query` 词元一致且无检索方言标记；`adapted` 指命中 `query.adaptation_markers`（`[mesh]`、`[tiab]`、`TITLE-ABS-KEY`、`ts=`、`au=`、`ti=`、`mesh:`、`filter=`、`in:title`、`in:abstract`、`titles.abs`、`abstract:`、`title:`、`field:`、`query.bibliographic`、`&page=`、`&per-page=`、`&filter=`、` and `、` or ` 等）或词元与 `base_query` 不同，或输入显式声明 `adapted: true`。`evidence` 记 `declared`、`markers_found`、`tokens_differ_from_base`、`token_jaccard_vs_base`。每个库给出 `per_db[db]{queries, adapted, copied, unknown}`；结果汇总 `count / adapted / copied`。
- 逐库贡献（`db_contribution.per_db[db]`）：`records_raw`、`clusters_contributed`、`clusters_unique_to_db`、`clusters_shared`、`fields_provided_present`、`fields_won{}`（按字段胜出次数）、`single_db_only_count`、`single_db_only_record_ids[]`、`status`。贡献只用于复核「哪个库不可替代」，不据此删减输入。直接复制 `base_query` 的查询以 `adaptation=copied` 显式标出，不计为错误。

## 6. 冻结参考集覆盖率与漏检候选类（P5）

- 分母 = 输入给出的冻结参考集里 `usable` 的条目数（`usable:false` 或 `excluded:true` 的条目列入 `excluded_refs`，不进分母），绝不用结果集反推覆盖率。
- `coverage = matched / usable_refs`（4 位小数；`usable_refs=0` 时为 `null`）。匹配按去重同一套规则码与排序（强标识优先、Jaccard 高者优先），每个参考条目附 `matched_by_rule`、`matched_record_id`、`matched_by_dbs`。
- 漏检（`matched=false`）给出 `candidate_class`（**候选类，需人工/原始查询日志确认**）：

| 候选类 | 判定线索（按序） |
|-|-|
| `record_anomaly` | 参考条目无标题且无 DOI，无法比较 |
| `time_window` | 参考年份超出任务/策略 `date_range` |
| `source_not_indexed` | 涉事库均为非 `ok` 状态 |
| `query_vocab` | 参考标题与所有查询词元的 Jaccard < 0.34（词表差异）或 ≥ 0.34 但无 DOI/PMID 可供强标识匹配 |
| `field_restriction` | 有库为 `field_changed`（字段受限可能导致漏检） |
| `not_retrievable` | 有库 `rate_limited/timeout/failed`（结果不可完整获得） |
| `pending_review` | 其余（证据不足，不武断归因） |

## 7. 增量/导入状态 diff 与迭代轮次（P5）

- 输入含 `previous`/`current`（或 `incremental`、`import_state`、`snapshots`、`states` 等容器）时，按冻结快照逐条身份比对：`matched`（附规则码）、`new`（当前有而上游无匹配）、`removed`（上游有而当前无）。每条 diff 满足 `previous_n = matched_n + removed_n`、`current_n = matched_n + new_n`；`summary` 给 `n_states / total_new / total_removed / total_matched`。没有增量状态时 `incremental=null`，不推断。
- 迭代轮次（`iterations`）：只统计输入中显式声明的 `iterations/rounds` 容器，给出每轮的 `round`、`name`、`queries_declared`、`n_queries_declared`、`n_record_mentions`，不推断未声明的轮次。

## 8. 置信度与不确定性

- `merge_confidence = 0.5*(present_fields/18) + 0.25*min(1, source_dbs/2) + 0.25*(no_major_conflict?1:0.5)`，四舍五入到 3 位小数；仅用于排序复核，是确定性启发式，**不是**统计置信度。
- `uncertainty[]` 逐条编号（`U01…`）：`empty_result`、`input_error`、`db_degraded`、`partial_page`、`unknown_fields`、`missing_fields`、`not_applicable_fields`、`missing_title`、`pending_arbitration`、`query_text_missing`、`query_attribution_inferred`、`reference_misses`、`coverage_scope`、`encoding_unresolved`、`offline_snapshots`、`no_reference_set`。

## 9. 输出契约镜像

`case.json` 的 `output_contract`（对象、列表或键名列表均支持）会被逐键镜像到 `result.json.output_contract` 与顶层；按关键词路由到对应结构化区块（去重日志、provenance、冲突与仲裁、覆盖率/贡献、撤回、字段三态、健康/缺口、查询、增量/迭代、不确定性、变更、来源、报告、状态、汇总、合并记录）。未识别的契约键返回 `{"status":"not_produced","reason":...}` 并记入 `uncertainty`，不编造内容。`result.json` 顶层另含 `report_markdown`（与 `report.md` 同源）。
