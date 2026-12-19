---
name: multidb-mergekit
description: 多数据库文献检索结果的确定性合并与审计引擎。当任务给出多个数据库（Crossref / PubMed / EuropePMC / OpenAlex / Semantic Scholar / publisher 等）的检索响应快照，要求去重合并、字段级溯源（provenance）、冲突记录与仲裁队列、逐库贡献矩阵、冻结参考集覆盖率与漏检分类、增量/导入状态 diff、失败降级与缺口披露、撤回识别、编码修复，并产出 result.json 或特定 output_contract 时使用。触发词：多库合并、联合检索、去重、字段冲突、字段来源、仲裁、覆盖率、漏检、增量导入、导入状态 diff、数据库限流/超时/字段变更、撤稿、多数据库检索合并。
---

# multidb-mergekit（mergekit v3.0.0）

单一 Python 文件 `scripts/mergekit.py`，仅用标准库、零第三方依赖、不联网、**退出码恒为 0**；任何异常都会写出诚实的 `result.json`（`status=error/empty` + `errors[]` + `uncertainty[]`），不补造文献、年份、摘要、撤稿状态、覆盖率或分数。

下文的 `$SKILL` 指本文件所在目录（评测环境通常为 `/skills/weekly-skill`）。

## 何时使用 / 何时不用

- 用于：输入是**已经取回的多库响应快照**（`/input/case.json`，结构由引擎自动探测），任务是合并、去重、溯源、披露冲突与缺口、按契约产出结果。
- 不用于：需要实时联网检索/打分、需要改写检索式并代查数据库、或输入里没有任何库响应（那会得到 `status=empty` 的诚实结果）。

## 快速开始

```bash
# 1) 主命令：读 /input/case.json → 写 /app/output/
python "$SKILL/scripts/mergekit.py" run --case /input/case.json --input /input --out /app/output

# 2) 独立校验（20 项不变量，写 validation.json；ok=false 也不改退出码）
python "$SKILL/scripts/mergekit.py" validate --case /input/case.json --result /app/output/result.json --out /app/output/validation.json

# 3) 回归自测（60 项检查 + 2 个随包示例；约 1.6 秒）
python "$SKILL/scripts/mergekit.py" selftest --out /tmp/mk_selftest
```

可选参数：`--policy templates/merge_policy.json`（覆盖字段优先级/阈值/仲裁升级，非法值降级为告警并继续）、`--field-map custom.json`（在字段词典 v1 之上追加别名）。两者不传则用引擎内置默认，行为与传 `templates/merge_policy.json` 一致。

## 输入（自动探测，不要求固定字段名）

`case.json` 可含：`case_id`、`base_query`（或 `original_query/user_query/query/research_question`）、`databases_required`、`date_range`、`output_contract`；库响应可在 `databases` / `sources` / `responses` / `search_results` / 顶层 `records` 或查询对象内嵌结果中，键名大小写与下划线不敏感；参考集可在 `references` / `reference_set` / `gold_set` / `reference_graph`；增量状态可在 `incremental` / `previous|current` / `import_state` / `snapshots` / `states`；迭代轮次在 `iterations` / `rounds`。`/input` 下其它 `.json/.jsonl` 补充快照会被自动并入（`*.expected.json`、评分表、策略、说明及不同 `case_id` 的独立案例会被跳过）。所有原始路径记入 `sources[].path`，`provenance.*.chosen.path` 可在 `case.json` 中回解。

## 输出（`/app/output/`）

| 文件 | 内容 |
|-|-|
| `result.json` | 主交付：`case_id/status/overall/summary/databases/queries/merged_records/dedup/conflicts/arbitration_queue/db_contribution/reference_coverage/incremental/iterations/gaps/retractions/encoding_repairs/field_state_summary/conservation/validation/uncertainty/changes/sources/limits/method/output_contract/report_markdown` |
| `validation.json` | 20 项不变量逐项结果 |
| `merged.json` / `merged.csv` | 合并记录（CSV 含 `conflicts`、`missing_fields`、`merge_confidence`） |
| `provenance.json` | 每条合并记录 × 18 字段的候选/选择/原始路径 |
| `merge_audit.json` | 去重日志：入边、规则码、被阻断边、拒绝对、汇总 |
| `arbitration_queue.json` | 待人工确认的问题队列（P1/P2/P3） |
| `coverage_by_db.md` | 逐库贡献表 + 字段三态矩阵（P/U/M/N）+ 缺口表 |
| `report.md` | 12 节中文报告（与 `result.json.report_markdown` 同源） |

`output_contract` 中每个键都会镜像到 `result.json.output_contract[key]` 与顶层同名键，按关键词路由到结构化区块；无法识别的键返回 `{"status":"not_produced","reason":...}` 并写入 `uncertainty`。

## 判定口径（可用 `--policy` 覆盖）

1. **字段映射三态（四态）**：`present`（有可用值）/ `missing`（来源无此字段或占位符）/ `unknown`（有值但解析失败或不合法）/ `not_applicable`（按文献类型不适用，如 preprint 的 volume/pages/issn/pmid/pmcid）。见 `references/field-map.md`。
2. **去重**：全对比较 + 并查集；规则码按优先级 `DOI_EXACT` `PMID_EXACT` `PMCID_EXACT` `ARXIV_EXACT` `TITLE_EXACT` `AUTHOR_YEAR_TITLE_FUZZY`(Jaccard≥0.90+作者相容+年份≤1) `TITLE_FUZZY_HIGH`(Jaccard≥0.97+长度比≥0.80)；拒绝码 `DOI_CONFLICT` `AUTHOR_CONFLICT` `YEAR_CONFLICT` `AMBIGUOUS_TITLE_MATCH`。**传递阻断**：会连起一对被拒绝记录的候选边不采纳，记 `dedup.blocked`。
3. **字段合并**：逐字段按 `field_priority`（标题/作者/年/来源/DOI：crossref→pubmed→europepmc→publisher→openalex→`*`；pmid 优先 pubmed；pmcid 优先 europepmc 等）；来源规范化相等记 `UNANIMOUS`，否则 `FIELD_PRIORITY_NORMALIZED` / `FIELD_PRIORITY` 并生成冲突条目（`CF###`）。
4. **冲突与仲裁**：major 字段（title/authors/year/doi/type）进仲裁（title/authors/doi/year 为 P1，其余 P2）；minor 字段（venue/volume/issue/pages/…）只记冲突；关键字段（title/authors/year）缺失 → `MISSING_CRITICAL_FIELD`(P2) + 缺口 `missing_critical_field`；DOI 冲突对 → `DOI_CONFLICT`(P1) + 缺口 `duplicate_doi_conflict`；撤回与未撤回来源同簇 → `RETRACTION_CONFLICT`(P1) + 缺口 `retraction_conflict`。引擎只提问、给证据，不擅自裁决。
5. **查询适配**：`queries.queries[]` 标 `copied`（与 `base_query` 词元一致且无方言标记）或 `adapted`（命中 `[mesh]`/`[tiab]`/`TITLE-ABS-KEY`/`titles.abs`/`ts=`/`field:` 等标记或词元不同或显式声明），附 `evidence`；`per_db` 统计各库 adapted/copied。
6. **逐库贡献**：`db_contribution.per_db[db]` 给 `records_raw / clusters_contributed / clusters_unique_to_db / clusters_shared / fields_won / fields_provided_present / single_db_only_record_ids / status`。
7. **参考集覆盖率**：`coverage = matched / usable_refs`，分母只用输入冻结参考集（`usable:false` 列 `excluded_refs` 不进分母），不用结果集反推；无参考集时 `null`。漏检给候选类：`query_vocab` `field_restriction` `time_window` `source_not_indexed` `record_anomaly` `not_retrievable` `pending_review`（候选性质，需人工确认）。
8. **增量/迭代**：`incremental.diffs[]` 逐快照给 `matched/new/removed` 且满足 `previous_n=matched+removed`、`current_n=matched+new`；`iterations` 只统计显式声明的轮次。
9. **健康与缺口**：库状态枚举 `ok / rate_limited / timeout / field_changed / failed`（必需库无响应块记 `failed`+`expected_db_missing`；`has_more` 或 `total>returned` 记 `db_partial_page`）；缺口 12 类均带 `disclosed:true`。`overall=complete` 仅当所有库 `ok`、无分页截断、无未修复编码、无未合并 DOI 冲突、无关键字段缺失、无撤稿冲突、每条记录 title 可解析；否则 `overall=incomplete` 并在 `incomplete_reasons[]` 列出原因。`status`：`error/empty/partial/success`。
10. **编码修复与撤回**：`html_unescape` → `strip_html_tags` → `mojibake_latin1_to_utf8`（cp1252/latin-1 回退）；残留 `U+FFFD` 记 `encoding_unresolved` 并使 `overall=incomplete`。撤稿记录保留并标注 `retracted=true` + `retraction.evidence[]` + 缺口 `retracted`。
11. **守恒**：输入记录数 = `clusters` = `merged_records`（每条输入恰好属于一个簇）；`source_counts` 之和 = 簇内来源数；每个 `present` 值可在来源中找到同名原值；`conflict_id/queue_id/gap_id` 唯一。
12. **确定性**：无随机数、无时间依赖排序；同一输入两次运行除 `generated_at/started_at/artifacts` 外哈希一致。

## 新增能力 → 方法 → 证据

| 能力 | 方法 | 证据 |
|-|-|-|
| 字段级 provenance | 每字段记 `chosen.path/raw_key/alias/raw_value` + 全部候选 | selftest `provenance_every_present_has_chosen`、`provenance_paths_resolvable_in_case`；validate `provenance_points_to_sources` |
| 字段三态/四态 | `FIELD_INDEX` 词典 v1 + 校验 + `NA_RULES` | selftest `preprint_volume_not_applicable`、`unknown_state_for_unparseable`、`missing_state_for_absent_field` |
| 并查集去重 + 传递阻断 | 规则码排序、拒绝对阻断、`dedup.blocked` | selftest `dedup_doi_exact`、`dedup_doi_conflict_rejected`、`doi_conflict_arbitration`；validate `dedup_rule_codes_valid`（含「被拒绝不得同簇」） |
| 合并策略表 + 冲突/仲裁 | 字段优先级 + `CF###`/`ARB###` | selftest `authors_conflict_major_logged`、`authors_chosen_by_priority`、`abstract_conflict_minor`、`policy_override_applied`、`policy_invalid_rejected_with_warning` |
| 查询适配/贡献/覆盖率/增量 | `classify_queries`、`build_contribution`、`reference_coverage`、`build_incremental` | selftest `queries_*`、`contribution_*`、`reference_*`、`incremental_diff_counts` |
| 失败降级/缺口/overall | 状态分类 + 缺口披露 + 阻断清单 | selftest `status_partial_due_to_rate_limit`、`health_*`、`gap_*`、`ten_dbs_*`；validate `overall_consistent_with_health`、`overall_incomplete_reason_disclosed` |
| 编码修复/撤回 | `repair_text`、`detect_retraction` | selftest `encoding_*`、`retracted_flagged_and_kept`、`retraction_conflict_flagged` |
| 单一脚本 + 契约镜像 + 幂等 | `run/validate/selftest` 三子命令、关键词路由、稳定哈希 | selftest `idempotent_hash_equal`、`contract_mirrored`、`output_files_written`；随包示例 `examples_mini-case-1/2` |

## 异常速查

| 现象 | 引擎行为 |
|-|-|
| `/input/case.json` 不存在 / 非法 JSON | `status=error`、`errors[]` 说明原因，仍写 `result.json`/`report.md`/`validation.json`，退出码 0 |
| 无任何库/记录 | `status=empty`、`overall=incomplete`、`incomplete_reasons=["empty_result"]` |
| 某库限流/超时/字段变更/无响应 | 该库状态如实标注，产出对应缺口，`overall=incomplete`，其余库照常合并 |
| 记录缺 title/authors/year | 不补造；缺口 `missing_critical_field` + 仲裁 `MISSING_CRITICAL_FIELD` |
| 两库 DOI 不同但标题相同 | 不合并；`DOI_CONFLICT` 仲裁 + 缺口 `duplicate_doi_conflict`；不把冲突对经传递合并并入同簇 |
| 撤回记录 | 保留 + 标注 + 证据 + 缺口 `retracted`（与未撤回来源冲突时再加 `retraction_conflict`） |
| `--policy`/`--field-map` 非法 | 告警（`policy_invalid`/`policy_key_ignored`/`field_map_*`）并回退内置默认，不中断 |
| 契约里有未识别键 | 返回 `not_produced` 占位并写入 `uncertainty`，不编造 |

## 资源清单

- `scripts/mergekit.py`：单文件引擎（~240KB，标准库）。
- `references/field-map.md`：字段词典 v1、四态语义、NA 规则、规范化与扩展方式。
- `references/merge-policy.md`：去重规则/阈值、冲突与仲裁、健康/缺口/overall、覆盖率、漏检类、置信度公式。
- `templates/merge_policy.json`：默认策略完整副本（可复制后改）。
- `examples/mini-case-1.json` + `.expected.json`、`examples/mini-case-2.json` + `.expected.json`：合成示例（示意），覆盖 DOI/标题/模糊合并、DOI 冲突阻断、限流超时、编码修复、撤回、not_applicable/unknown、增量 diff、参考集覆盖率。
- `README.md`、`SUBMISSION.md`、`CHANGELOG.md`：使用说明、任务书、版本变更。

## 预算

单次 `run` 只读本地文件、做确定性计算（合成案例毫秒级；`selftest` 约 1.6 秒、60+2 项检查），不发起任何网络/模型请求，远低于 64 请求 / 900 秒 / 16384 tokens 预算。
