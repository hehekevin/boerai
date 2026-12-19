# CHANGELOG

## 3.0.0（multidb-mergekit，取代 v2 `multidb-merge-audit`）

相对旧版 v2（`run.py` + `lskit/` 10 模块 + `hk/` 4 模块 + `selftest.py`，共 21 文件）是一次重构式升级：把「多库记录级合并」升级为「字段级可追溯 + 策略化冲突/仲裁 + 缺口必披露 + 覆盖率/增量可复核」的单脚本引擎。

### 新增 / 重写

- **单一入口 `scripts/mergekit.py`**：`run`（`--case/--input/--out/--policy/--field-map`）、`validate`（20 项不变量）、`selftest`（60 项检查 + 2 个随包示例）；仅标准库、零依赖、不联网、退出码恒 0；任何异常写出诚实 `result.json` 骨架（`status=error/empty`）。
- **P1 字段级 provenance**：`merged_records[].provenance[field]` 给 `chosen{db,record_id,path,raw_key,alias,raw_value}`、`priority_order`、`source_states`、`candidates[]`；`path` 可在 `case.json` 回解（selftest `provenance_paths_resolvable_in_case`）。
- **P2 字段映射词典 v1 + 四态**：18 规范字段、别名表（含 EuropePMC `authorString/pubYear/journalTitle`、Crossref `container-title`、中文别名）、`compact` 键匹配、四态 `present/missing/unknown/not_applicable`、`NA_RULES`（preprint/dataset/software/thesis/report 的 volume/issue/pages/issn/pmid/pmcid；研究论文的 isbn）、DOI/PMID/PMCID/ISSN/URL/年份校验；`--field-map` 可追加别名；`references/field-map.md` 为可读版本。
- **P3 去重并查集 + 规则码**：`DOI_EXACT/PMID_EXACT/PMCID_EXACT/ARXIV_EXACT/TITLE_EXACT/AUTHOR_YEAR_TITLE_FUZZY/TITLE_FUZZY_HIGH` 与拒绝码 `DOI_CONFLICT/AUTHOR_CONFLICT/YEAR_CONFLICT/TITLE_BELOW_THRESHOLD`（另 `AMBIGUOUS_TITLE_MATCH` 入仲裁）；候选边按（规则优先级, -score, i, j）确定性 union；**新增传递阻断**：会连起一对被拒绝记录的候选边不采纳，记 `dedup.blocked`，并在 `validate.dedup_rule_codes_valid` 中强制「被拒绝不得同簇」。
- **P4 策略表与冲突/仲裁**：默认策略 `field_priority`（逐字段库优先级）、`db_priority`、`dedup` 阈值、`conflict` major/minor 字段、`arbitration.escalate`、`query.adaptation_markers`；`templates/merge_policy.json` 为完整副本；`--policy` 非法值降级为 `policy_invalid` 告警并继续，未知键 `policy_key_ignored`；逐字段合并规则 `UNANIMOUS/FIELD_PRIORITY_NORMALIZED/FIELD_PRIORITY`；冲突 `CF###` 逐条记录（含 alternatives、chosen_from、severity）；仲裁 `ARB###`（`MAJOR_FIELD_CONFLICT` P1/P2、`DOI_CONFLICT` P1、`AUTHOR_CONFLICT/YEAR_CONFLICT/MISSING_CRITICAL_FIELD` P2、`AMBIGUOUS_TITLE_MATCH` P3、`RETRACTION_CONFLICT` P1）。
- **P5 查询适配 / 贡献 / 覆盖率 / 增量 / 迭代**：`queries` 标 `adapted/copied` + `evidence`（声明、方言标记、与 base_query 词元 Jaccard）+ `per_db`；`db_contribution.per_db`（records_raw、clusters_contributed、unique_to_db、shared、fields_provided_present、fields_won、single_db_only_record_ids）；`reference_coverage`（冻结参考集分母、4 位小数、excluded_refs、7 类漏检候选类 `query_vocab/field_restriction/time_window/source_not_indexed/record_anomaly/not_retrievable/pending_review`）；`incremental.diffs` 逐快照 `matched/new/removed` 且满足 `previous_n=matched+removed`、`current_n=matched+new`；`iterations` 仅统计显式轮次。
- **P6 失败降级与缺口披露**：库状态 5 态枚举 `ok/rate_limited/timeout/field_changed/failed`；缺口 12 类（`db_unavailable/db_rate_limited/db_timeout/db_field_changed/db_partial_page/db_empty/expected_db_missing/retracted/retraction_conflict/encoding_unresolved/missing_critical_field/duplicate_doi_conflict`），均带 `gap_id(GAP###)/detail/impact/disclosed:true`；`overall=complete` 的阻断条件扩展为「非 ok 库、分页截断、未修复编码、未合并 DOI 冲突、关键字段缺失、撤稿冲突、title 不可解析」，并在 `incomplete_reasons[]` 逐条列出；编码修复 `html_unescape → strip_html_tags → mojibake_latin1_to_utf8`（cp1252/latin-1 回退），残留 U+FFFD 记 `encoding_unresolved`；撤回识别保留记录并给 `evidence[]`，与显式未撤回来源同簇时记 `retraction_conflict` + 仲裁。
- **P7 契约与校验**：`result.json` 顶层铺全字段并镜像 `output_contract`（对象/列表/键名列表；关键词路由；未识别键 `not_produced` + `uncertainty`）；`validation.json` 20 项（sections/status/overall/case_id/conservation/merged shape/field states/present values/provenance/去重日志含拒绝不对同簇/冲突一致/仲裁有效/查询标注/健康与缺口一致/incomplete 原因披露/覆盖率算术/增量平衡/撤回证据/契约镜像/汇总计数一致）；守恒对象 `conservation` 复核 12 项；`_stable_hash` 幂等检查。
- **P8 生态文档与示例**：`references/field-map.md`、`references/merge-policy.md`、`templates/merge_policy.json`、`examples/mini-case-1(.expected).json`（光催化主题）、`examples/mini-case-2(.expected).json`（微生物/免疫治疗主题）、本 `CHANGELOG.md`、`README.md`、`SUBMISSION.md`；随包示例标注「合成示例（示意）」。
- **额外输入鲁棒性**：`--input` 目录下其它 `.json/.jsonl` 可作为补充快照并入（`discover_extra_files`）；`*.expected.json`、`gold/rubric/policy/manifest/schema/task/readme` 及 `case_id` 不同的独立案例会被跳过并记 `notes`；说明见 `examples` 目录。
- **selftest**：合成 Case A 端到端 46 项 + 边界 14 项（空集、缺失 case、非法 JSON、缺字段、缺关键字段入队、10 库同标题同作者同年 → 1 簇且确定性、策略覆盖、策略非法降级、撤回冲突、健康 5 态、缺口披露、词典扩展、额外文件并入）+ 2 个随包示例校验。

### 行为变化（相对 v2）

- 去重不再「能合就合」：DOI 冲突不合并，且拒绝对的传递合并被阻断并披露。
- 字段优先级可配置；未显式提供的字段一律 `missing/unknown/not_applicable`，不再用「空字符串」糊过去。
- 任一分页截断/限流/超时/关键字段缺失/DOI 冲突/撤稿冲突都会让 `overall=incomplete` 并在 `incomplete_reasons[]` 写明；`status=error/empty` 也照常写出完整骨架而不是退出非 0。
- 覆盖率分母只来自输入冻结参考集；没有参考集时 `coverage=null`（不估计）。
- 旧版 v2 的 `screen/qplan/graph/crosslang/patents/iterloop` 等与题面「合并与审计」无关的模块未迁移；v2 包保留在仓库历史目录中不覆盖。

### 不变

- 不联网、不访问远程数据库；不补造文献、年份、摘要、覆盖率或评分；不写任何凭证；输出契约字段名以 `case.json.output_contract` 为准、不重命名。
- 只依赖 Python 3 标准库；跨平台路径处理；UTF-8 读写。
