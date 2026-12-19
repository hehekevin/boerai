# multidb-mergekit（v3.0.0）

多数据库文献检索响应的**确定性合并与审计引擎**：把多个库返回的检索结果快照合并成一份可追溯、可复核、可披露缺口的记录集，并给出字段级 provenance、冲突与仲裁队列、逐库贡献、冻结参考集覆盖率与漏检候选类、增量/导入状态 diff、失败降级与缺口披露。

- 版本：`engine v3.0.0`，`schema multidb-merge/3.0`，`field-map v1.0`，`policy v3.0.0`
- 交付形态：**单一脚本** `scripts/mergekit.py`（约 24 万字节，仅标准库、零第三方依赖、不联网、退出码恒 0）
- 子命令：`run`（合并）、`validate`（20 项不变量）、`selftest`（60 项检查 + 2 个随包示例）

## 1. 安装与调用

```bash
# 评测环境（skill 装在 /skills/weekly-skill）
python /skills/weekly-skill/scripts/mergekit.py run      --case /input/case.json --input /input --out /app/output
python /skills/weekly-skill/scripts/mergekit.py validate --case /input/case.json --result /app/output/result.json --out /app/output/validation.json
python /skills/weekly-skill/scripts/mergekit.py selftest --out /tmp/mk_selftest

# 自带两个合成示例本地试跑（示意数据）
python scripts/mergekit.py run --case examples/mini-case-1.json --input examples --out /tmp/mk_out1
python scripts/mergekit.py run --case examples/mini-case-2.json --input examples --out /tmp/mk_out2
```

可选参数（均可省略）：

| 参数 | 作用 | 不传时 |
|-|-|-|
| `--policy FILE.json` | 覆盖字段优先级/去重阈值/冲突级别/仲裁升级/查询标记/日期范围 | 用内置 `DEFAULT_POLICY`，与 `templates/merge_policy.json` 等价 |
| `--field-map FILE.json` | 在字段词典 v1 之上追加别名 | 用内置 18 字段词典 v1 |

## 2. 输入解释

`run` 的唯一必需输入是 `--case`（默认 `/input/case.json`）；`--input` 目录下其它 `.json/.jsonl` 会被检查是否可作为补充检索快照（`*.expected.json`、评分表、策略/说明文件以及 `case_id` 不同的独立案例会被跳过并记 `notes`）。引擎**自动探测**结构，不要求固定 schema：

| 概念 | 可识别的容器/键（不区分大小写、下划线/连字符/点号） |
|-|-|
| 案例 ID | `case_id / caseId / id / challenge_id` |
| 基准查询 | `base_query / original_query / user_query / query`，退回 `research_question` |
| 库响应块 | `databases / sources / responses / database_responses / search_results / snapshots / providers / indexes …`；块内 `records / results / hits / items / works / docs` |
| 库状态 | `status / raw_status / http_status / error / retry_after / total / returned / has_more / schema_error` |
| 查询 | `queries / search_queries / query_plan / plan / searches` 或库块内 `queries`（支持 `query_id/query/db/adapted`） |
| 记录 | 含 `title`（或 `title`+`doi` 等）的对象即视为记录；`authors/authorString`、`year/pubYear`、`venue/journalTitle` 等自动映射 |
| 参考集 | `references / reference_set / gold_set / reference_graph / expected_records`（条目可用 `usable:false` 排除） |
| 增量状态 | `incremental / previous+current / import_state / snapshots / states` |
| 迭代轮次 | `iterations / rounds` |
| 输出契约 | `output_contract`（对象、键名列表均可） |

## 3. 输出解释

`/app/output/` 下 9 个文件：

| 文件 | 说明 |
|-|-|
| `result.json` | 主交付。顶层含 `case_id, status, overall, schema_version, engine, errors, warnings, incomplete_reasons, summary, databases, queries, merged_records, dedup, conflicts, arbitration_queue, db_contribution, reference_coverage, incremental, iterations, gaps, retractions, encoding_repairs, field_state_summary, conservation, validation, uncertainty, changes, sources, limits, method, output_contract, artifacts, report_markdown` |
| `validation.json` | 20 项不变量（`ok`、`checks[]`、`errors[]`） |
| `merged.json` | `{schema_version, case_id, count, records}`；每条记录含 18 规范字段、`field_states`、`field_sources`、`provenance`、`sources`、`source_dbs`、`query_ids`、`retracted`、`conflicts`、`merge_confidence` |
| `merged.csv` | 同上的一行式表格（`missing_fields` 列出 `missing/unknown` 字段，`conflicts` 列出冲突号） |
| `provenance.json` | `records[record_id].fields[field] = provenance`（`state/value/rule/chosen/priority_order/source_states/candidates`） |
| `merge_audit.json` | `dedup`：`edges`（采纳的合并边+规则码+簇）、`blocked`（因拒绝对而被阻断的传递边）、`rejects`（拒绝对+拒绝码）、`summary` |
| `arbitration_queue.json` | 仲裁队列 `queue_id/type/priority/cluster_ids/record_keys/field/question/evidence/suggested_action` |
| `coverage_by_db.md` | 逐库贡献表、字段三态矩阵（P/U/M/N）、缺口表 |
| `report.md` | 12 节中文报告（与 `result.json.report_markdown` 同源） |

`status/overall` 语义：`status ∈ error/empty/partial/success`；`overall ∈ complete/incomplete`。`complete ↔ success`，且仅当所有库 `ok`、无 `db_partial_page`、无 `encoding_unresolved`、无 `duplicate_doi_conflict`、无 `missing_critical_field`、无 `retraction_conflict`、每条记录 `title` 为 `present`。否则 `overall=incomplete` 且 `incomplete_reasons[]` 逐条说明。

## 4. 关键方法

1. **字段映射词典 v1 + 四态**：18 个规范字段（title/authors/year/venue/doi/pmid/pmcid/arxiv_id/abstract/type/volume/issue/pages/publisher/language/issn/url/keywords），键名 `compact` 后匹配别名（含 EuropePMC 的 `authorString`、`pubYear`、`journalTitle`、Crossref 的 `container-title` 等）；状态严格区分 `present / missing / unknown / not_applicable`，后者按 `NA_RULES`（preprint 的 volume/pages/issn/pmid/pmcid 等）。
2. **字段级 provenance（P1）**：每个 `present` 值都指向原始来源（`db`、`record_id`、可在 `case.json` 中回解的 `path`、`raw_key`、`alias`、`raw_value`），并把全部候选值与状态留在 `provenance[field].candidates`。
3. **去重并查集 + 规则码（P3）**：全对比较 → 7 个合并规则码（DOI/PMID/PMCID/arXiv 精确 → 标题精确 → 作者+年+标题模糊 J≥0.90 → 高模糊 J≥0.97 且长度比≥0.80）与 4 个拒绝码（DOI_CONFLICT / AUTHOR_CONFLICT / YEAR_CONFLICT / AMBIGUOUS_TITLE_MATCH）；候选边按（规则优先级, -score, i, j）排序 union，结果完全确定。**传递阻断**：若一条边会把一对已拒绝合并的记录连进同一簇（典型：A 与 C DOI 冲突、B 无 DOI 且标题与二者相同），该边不采纳并记入 `dedup.blocked`，避免把 DOI 冲突悄悄「洗白」为合并。
4. **策略表与冲突/仲裁（P4）**：逐字段按 `field_priority` 取值（规范化相等记 `UNANIMOUS`，否则 `FIELD_PRIORITY_NORMALIZED` / `FIELD_PRIORITY`）；差异写入 `conflicts[]`（`CF###`，含 `chosen/chosen_from/alternatives/priority_order/severity`）；major 字段（title/authors/year/doi/type）升级进 `arbitration_queue[]`（`ARB###`，title/authors/doi/year 为 P1，其余 P2）；关键字段缺失、DOI 冲突对、撤回冲突、近阈值标题分别以 `MISSING_CRITICAL_FIELD`(P2)、`DOI_CONFLICT`(P1)、`RETRACTION_CONFLICT`(P1)、`AMBIGUOUS_TITLE_MATCH`(P3) 入队。`--policy` 可覆盖任一阈值或优先级，覆盖情况记 `method.policy`（sha1 / applied_keys / ignored_keys）。
5. **查询适配、贡献、覆盖率、增量（P5）**：`queries` 逐条标 `adapted/copied` 并给 `evidence`（声明值、命中的方言标记、与 base_query 的词元 Jaccard）；`db_contribution.per_db` 给每库贡献与唯一收录；`reference_coverage` 只用输入冻结参考集作分母（`coverage = matched / usable_refs`），漏检给 7 类候选类；`incremental.diffs` 逐快照给 `matched/new/removed` 并满足两条平衡等式；`iterations` 只统计显式轮次。
6. **失败降级与缺口披露（P6）**：库状态枚举 `ok/rate_limited/timeout/field_changed/failed`，必需库无响应块记 `failed` + `expected_db_missing`；分页截断记 `db_partial_page`；缺口 12 类均带 `disclosed:true`、`detail`、`impact`；`errors/warnings/uncertainty` 如实记录。编码修复按 `html_unescape → strip_html_tags → mojibake(cp1252/latin-1→utf-8)` 顺序并逐次留痕；撤稿记录保留并标 `retracted=true` + 证据。
7. **单一入口与守恒校验（P7）**：`mergekit.py` 三个子命令；`conservation` 复核输入↔簇↔合并记录守恒、`source_counts` 求和、值溯源、冲突与合并一致、仲裁簇存在、缺口编号唯一；`validate` 20 项独立复核；`_stable_hash` 支持幂等验证。
8. **契约镜像**：`output_contract` 的每个键按关键词路由到对应区块（去重日志、provenance、冲突与仲裁、覆盖率、撤回、字段三态、健康/缺口、查询、增量、不确定性、变更、来源、报告、状态、汇总、合并记录），未识别键返回 `not_produced` 占位并记 `uncertainty`，不编造。

## 5. 与基线 Agent / 旧版 v2 的差异对照

| 维度 | 旧版 v2（`multidb-merge-audit`，10 模块） | 本版 v3（`mergekit`，单脚本） |
|-|-|-|
| 交付形态 | `run.py` + `lskit/` + `hk/` 多模块 | 一个 `scripts/mergekit.py`，`run/validate/selftest` 三子命令 |
| 字段来源 | 记录级来源列表 | **字段级** `provenance[field]`（chosen/candidates/原始路径可回解） |
| 字段状态 | 有无/未知 | 四态 `present/missing/unknown/not_applicable` + NA 规则 |
| 去重 | 三级匹配 | 7 合并规则码 + 4 拒绝码 + 并查集 + **传递阻断** `dedup.blocked` |
| 冲突处理 | 记录冲突 | 逐字段策略表 + `CF###` 冲突 + `ARB###` 仲裁队列（P1/P2/P3） |
| 库失败 | 部分忽略/未披露 | 5 态健康枚举 + 12 类缺口 + `overall=incomplete` + `incomplete_reasons[]` |
| 查询适配 | 未标注 | `adapted/copied` + 证据 + 分库统计 |
| 覆盖率 | 有分母说明 | 冻结参考集分母 + 7 类漏检候选类 + `excluded_refs` |
| 增量 | 基础 diff | 逐快照 `matched/new/removed` 平衡校验，多状态容器自动探测 |
| 编码/撤回 | 基础清理 | 3 步修复留痕 + 未修复标记 + 撤回证据/撤回冲突仲裁 |
| 校验 | 少量检查 | `validate` 20 项 + selftest 60 项 + 2 个随包示例 + 守恒/幂等 |
| 相对「纯提示词让 Agent 直接合并」 | — | 同一输入多次运行结果一致、所有取值可回查原路径、失败不静默、缺口必披露；不依赖模型临场判断 |

## 6. 实测（合成自测，非正式案例结果 / 非官方评分）

`python scripts/mergekit.py selftest`：`selftest_ok=true`，60 项检查全通过，`extended` 2 个随包示例通过，`errors=[]`、`warnings=[]`，耗时约 1.6 秒，退出码 0。其中：

- 合成 Case A：10 条输入 → 8 条合并记录（`DOI_EXACT` 1、`TITLE_EXACT` 1、`DOI_CONFLICT` 1 拒绝）；openalex `rate_limited` → `status=partial, overall=incomplete`；编码修复 3 类（`html_unescape`、`mojibake_latin1_to_utf8`、`strip_html_tags`）；参考集 `usable=3, matched=1, coverage=0.3333`（R2 → `time_window`，R3 → `query_vocab`，R4 排除）；增量 `new=1, removed=1, matched=1`。
- 随包示例 1（光子/催化主题）：8 条输入 → 6 条合并（`DOI_EXACT` 1、`TITLE_EXACT` 1、`DOI_CONFLICT` 1 拒绝、1 条传递边被阻断）；`semantic_scholar` 超时 → `partial/incomplete`；3 次编码修复；参考集覆盖率 `1/2=0.5`；增量 `new=1, removed=1, matched=1`。
- 随包示例 2（微生物/免疫治疗主题）：8 条输入 → 5 条合并（`DOI_EXACT` 2、`AUTHOR_YEAR_TITLE_FUZZY` 1）；`year="in press"`、`doi="not-a-doi"` → `unknown` 并触发 `MISSING_CRITICAL_FIELD`；`not_applicable`（preprint 的 volume/pages）；撤稿记录保留；覆盖率 `1/2=0.5`。
- 两个示例的 `validate` 均为 20/20 通过；同一输入二次运行稳定哈希一致（幂等）。

以上全部为合成数据上的自测结果，**不是正式评测案例的结果，也不代表任何真实数据库的覆盖率或分数**。

## 7. 适用场景与限制

适用：已取回的多库响应快照的合并与审计；需要给出字段级来源、冲突/仲裁、缺口披露、覆盖率、增量变化的交付；需要确定性、可复核、离线可跑的场合。

限制（`result.json.limits` 同步写明）：

1. 只对输入快照做确定性合并，不联网、不代查数据库；覆盖率仅在输入提供冻结参考集时计算，不代表数据库全量覆盖。
2. 字段词典之外的厂商字段不会被识别（保留在原始路径中但不参与合并），可用 `--field-map` 追加。
3. 不补造缺失年份、作者、摘要、撤稿状态或任何数值；`unknown` 不会被静默当作 `missing`。
4. 漏检分类是「基于可观察证据的候选类」，需结合人工/原始查询日志确认。
5. DOI 不同但标题相同不自动合并，进入 P1 仲裁；引擎不判断版本或勘误关系。
6. `merge_confidence` 是确定性启发式（`0.5*(present/18)+0.25*min(1,source_dbs/2)+0.25*(no_major_conflict?1:0.5)`），不是统计置信度。
7. 增量 diff 只做身份匹配（DOI/标题/作者+年），不做列表位置推断；迭代轮次只统计显式声明。

## 8. 失败处理

| 情况 | 行为 |
|-|-|
| 输入文件缺失 / 非法 JSON / 顶层非对象 | `run_from_path` 捕获全部异常，写 `status=error` 的诚实骨架 + `errors[]` + `report.md` + `validation.json`，退出码 0 |
| 空库/空记录 | `status=empty`、`overall=incomplete`、`incomplete_reasons=["empty_result"]` |
| 单库限流/超时/字段变更/失败 | 该库如实标注并产出缺口，其余库照常合并，`overall=incomplete` |
| 策略/词典文件非法 | 记 `warnings` 并回退内置默认，不中断 |
| 契约键未识别 | `not_produced` 占位 + `uncertainty`，不编造 |
| 任意未预期异常 | 由入口捕获并输出 `{"status":"error", ...}` 骨架，退出码 0 |

## 9. 自查方法

```bash
python scripts/mergekit.py selftest --out /tmp/mk_selftest          # 期望 selftest_ok=true, errors=[], warnings=[]
python scripts/mergekit.py validate --case examples/mini-case-1.json --result /tmp/mk_out1/result.json --out /tmp/mk_out1/validation.json
python scripts/mergekit.py selftest   # 重复两次比对 _stable_hash 输出即可复核幂等
```

交付前检查：`selftest_ok=true`、`validate` 20/20、示例 `expected.json` 全过、文件数与体积符合平台限制（≤50 文件、单文件 ≤500KB、总量 ≤2MB、无符号链接）。

## 10. 维护

- 扩展字段别名：新增 `field-map.json`（`{"version":"1.0+custom","aliases":{"title":["custom_title"]}}`），`run --field-map` 传入。
- 调整策略：复制 `templates/merge_policy.json` 修改后 `run --policy`；`method.policy` 记录 sha1 与生效键，便于复现。
- 版本号：引擎 `VERSION`、schema `SCHEMA`、词典 `FIELD_MAP_VERSION`、策略 `POLICY_VERSION` 均在 `mergekit.py` 顶部常量；变更记录见 `CHANGELOG.md`。
