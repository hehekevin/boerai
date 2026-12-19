# 提交说明：multidb-mergekit v3.0.0（多数据库联合检索引擎 Skill）

作品位置：本目录（`SKILL.md`、`scripts/mergekit.py`、`references/field-map.md`、`references/merge-policy.md`、`templates/merge_policy.json`、`examples/`、`README.md`、`CHANGELOG.md`）。
公开仓库链接见 `GITHUB_URL.txt`（第一行，v3 目录；第二行 `SKILL.md`）。

## 好任务：这道题解决什么真实问题，为什么值得做

同一科研问题往往要查 Crossref、PubMed、EuropePMC、OpenAlex、出版商页面等多个来源。各库字段命名（Crossref 的 `container-title` vs EuropePMC 的 `journalTitle`、`authorString`、`pubYear`）、身份标识（DOI、PMID、PMCID、arXiv 号）与返回结构都不同，同一篇文献会以不同标识多次出现，作者名与刊名写法不一致，年份/卷期/摘要并不等价；某个库限流、超时、字段变更或顺序错乱时，交付的清单还常常「看起来查全了」。

基础 Agent 的典型做法是把同一查询原样复制到各库然后把响应拼在一起：说不清一共几篇不同论文、某字段取自哪个库的哪条原始响应、哪些库/字段没覆盖到、哪些重复判定是可疑的。这道题要求把「多库联合检索」做成可被 Agent 调用、可被逐条复核的 Skill：在组织方提供的 3 个固定案例（各含 9 篇实际科学文献的实际 Crossref/EuropePMC/出版商响应、真实保留的参考关系图、查询/参考/迭代/质量工作流、组织方本地的增量导入状态）上，交付**不重复、字段可用、逐字段可追溯来源、缺口明确披露**的联合结果集，并且不编造任何实时覆盖、全文/引用/状态或分数结论。它直接对应科研人员每天的多库检索与合并成本，也是系统综述/证据合成的前置环节，值得做成确定性、可复算、可审计的公共资源。

## 好作品：方案与 Skill 怎么用

- **形态**：一个 Skill + 一个零依赖单脚本引擎 `scripts/mergekit.py`（子命令 `run` / `validate` / `selftest`；仅 Python 标准库；不联网；退出码恒 0）。Agent 只需一条命令产出全部结果，一条命令独立校验；每个案例 0 次模型/网络请求，把预算留给核验与异常说明。
- **输入**（结构自动探测，不要求固定键名）：`/input/case.json` 里的基准查询、各库响应块（`databases/sources/responses/search_results/...`，记录容器 `records/results/hits/works/...`）、库状态（`status/http_status/error/total/returned/has_more`）、查询列表、冻结参考集（`references/reference_set/gold_set/...`）、增量导入状态（`incremental/previous+current/import_state/snapshots/...`）、迭代轮次（`iterations/rounds`）、日期范围与 `output_contract`；`--input` 下其它 `.json/.jsonl` 可作为补充快照并入（`*.expected.json`、策略/评分表/说明文件与 `case_id` 不同的独立案例自动跳过）。
- **流程**：
  1. **发现**：按库块、查询对象内嵌结果、顶层记录、全局遍历四路收取记录，记下每条记录的 `db`、`record_id`、原始路径、所属查询、归属方式（直接归属 / 库级唯一查询 / 库级多查询推断）。
  2. **映射与四态**：字段词典 v1（18 规范字段 + 别名 + 中文别名 + `compact` 键匹配）→ 规范化与校验（年份、DOI、PMID、PMCID、ISSN、URL、作者、类型），状态严格区分 `present / missing / unknown / not_applicable`（后者按 `NA_RULES`，如 preprint 的 volume/pages/issn/pmid/pmcid）；编码修复 `html_unescape → strip_html_tags → mojibake(cp1252/latin-1→utf-8)` 并逐步留痕。
  3. **去重**：全对比较 → 7 个合并规则码（`DOI_EXACT` `PMID_EXACT` `PMCID_EXACT` `ARXIV_EXACT` `TITLE_EXACT` `AUTHOR_YEAR_TITLE_FUZZY` `TITLE_FUZZY_HIGH`）与 4 个拒绝码（`DOI_CONFLICT` `AUTHOR_CONFLICT` `YEAR_CONFLICT` `AMBIGUOUS_TITLE_MATCH`）→ 候选边按（规则优先级, -score, i, j）确定性并查集；**传递阻断**：会把一对被拒绝记录连进同一簇的边不采纳并记 `dedup.blocked`。
  4. **合并与冲突**：逐字段按策略表 `field_priority` 取值，规则 `UNANIMOUS / FIELD_PRIORITY_NORMALIZED / FIELD_PRIORITY`；差异生成 `CF###` 冲突（chosen、chosen_from、alternatives、priority_order、severity）；major 字段（title/authors/year/doi/type）升级 `ARB###` 仲裁（title/authors/doi/year 为 P1），关键字段缺失 → `MISSING_CRITICAL_FIELD`(P2)，DOI 冲突对 → `DOI_CONFLICT`(P1)，撤回与未撤回来源同簇 → `RETRACTION_CONFLICT`(P1)。引擎只提问、给证据，不擅自裁决。
  5. **字段级 provenance**：每个 `present` 值都可沿 `chosen{db, record_id, path, raw_key, alias, raw_value}` 回到原始响应，`path` 可在 `case.json` 回解；全部候选值与状态留在 `candidates[]`。
  6. **查询、贡献、覆盖、增量**：`queries` 逐条标 `adapted/copied` 并给证据；`db_contribution.per_db` 给每库贡献与唯一收录；`reference_coverage` 只用输入冻结参考集作分母（`coverage = matched / usable_refs`，`usable:false` 列入 `excluded_refs`），漏检给 7 类候选类；`incremental.diffs` 逐快照给 `matched/new/removed` 并校验两条平衡等式；`iterations` 只统计显式轮次。
  7. **失败降级与缺口披露**：库状态 5 态 `ok/rate_limited/timeout/field_changed/failed`；缺口 12 类均带 `gap_id/detail/impact/disclosed:true`；`overall=complete` 仅当所有库 ok、无分页截断、无未修复编码、无未合并 DOI 冲突、无关键字段缺失、无撤稿冲突、每条记录 title 可解析，否则 `overall=incomplete` 并在 `incomplete_reasons[]` 逐条列出。撤回记录保留并标 `retracted=true` + 证据。
  8. **输出**：`/app/output/result.json`（顶层铺全字段 + `output_contract` 逐键镜像 + `status/overall/sources/uncertainty/changes/limits/method/report_markdown`）以及 `validation.json`、`merged.json`、`merged.csv`、`provenance.json`、`merge_audit.json`、`arbitration_queue.json`、`coverage_by_db.md`、`report.md`（12 节中文报告）。
- **异常处置**：case 缺失/非法 JSON/顶层非对象 → `status=error` 的诚实骨架；无库/无记录 → `status=empty`；某库限流/超时/字段变更/无响应 → 如实标注 + 缺口 + `overall=incomplete`，其余库照常合并；`--policy`/`--field-map` 非法 → 告警并回退内置默认；契约键未识别 → `not_produced` 占位 + `uncertainty`。任何情况下不补造文献、字段、覆盖率或分数，退出码恒 0。
- **适用条件**：已取回的多库响应快照的合并、溯源与审计；不适用于绕过服务限制、实时联网检索、单库全文阅读、写作或系统综述正式纳排。

## 好效果：对比与验证

- **对照设计**：同一输入下，「基础 Agent 直接拼接」没有确定性的身份判定与字段优先级，说不清每条记录来自哪个库的哪条原始响应，遇到 DOI 冲突/字段冲突往往静默覆盖，某库限流或分页截断时交付的清单看不出缺口；本 Skill 用单脚本引擎给出可复算的规则码、逐字段 provenance、冲突与仲裁队列、逐库贡献、冻结参考集覆盖率、缺口披露与 20 项独立校验，同一输入重复运行结果一致（幂等哈希）。与旧版 v2（10 模块、记录级来源、无传递阻断/四态/缺口枚举）相比，v3 把「记录级合并」升级为「字段级可追溯 + 策略化冲突/仲裁 + 缺口必披露」。
- **可核验证据（合成自测）**：`python scripts/mergekit.py selftest --out <dir>` 返回 `selftest_ok: true`，`errors: []`、`warnings: []`，**60 项检查全通过**（合成 Case A 端到端 46 项 + 边界 14 项：空集、缺失 case、非法 JSON、缺字段、缺关键字段入队、10 库同标题同作者同年 → 单一簇且顺序确定、策略覆盖生效、策略非法降级告警、撤回冲突、健康 5 态与缺口、字段词典扩展、额外材料文件并入）+ **2 个随包示例**（`examples_mini-case-1`、`examples_mini-case-2`）全部符合预期；`validate` 20 项在 Case A 与两个示例上均 `ok=true`；耗时约 1.6 秒，退出码 0。
- **随包示例实测（合成数据，示意，非正式案例结果、非官方评分）**：

| 项目 | 示例 1（光催化主题） | 示例 2（微生物/免疫治疗主题） |
|-|-|-|
| 输入 → 合并记录 | 8 → 6 | 8 → 5 |
| 合并规则码计数 | `DOI_EXACT` 1、`TITLE_EXACT` 1 | `DOI_EXACT` 2、`AUTHOR_YEAR_TITLE_FUZZY` 1 |
| 拒绝 / 阻断 | `DOI_CONFLICT` 1；传递边阻断 1 | 无 |
| 共享簇（≥2 库） | 2 | 2 |
| 库健康 | `semantic_scholar` timeout → `status=partial, overall=incomplete` | 全 ok；关键字段缺失 → `partial/incomplete` |
| 缺口 | `retracted`、`duplicate_doi_conflict`、`db_timeout` | `missing_critical_field`、`retracted` |
| 冲突 / 仲裁 | major 1、minor 1；仲裁 2（`MAJOR_FIELD_CONFLICT`、`DOI_CONFLICT`） | 仲裁 2（`MAJOR_FIELD_CONFLICT`、`MISSING_CRITICAL_FIELD`） |
| 查询适配 | adapted 1、copied 1 | adapted 1、copied 1 |
| 参考集覆盖率（冻结分母） | 1/2 = 0.5（另 1 条 `time_window`，1 条排除） | 1/2 = 0.5（另 1 条 `query_vocab`，1 条排除） |
| 增量 diff | new 1、removed 1、matched 1 | 输入无增量状态 → `null`（不推断） |
| 编码修复 | 3 次（html 反转义、mojibake 修复、去 HTML 标签） | 0 |
| `validate` 20 项 | 全通过 | 全通过 |

  以上数字由 `mergekit.py run --case examples/mini-case-N.json --input examples --out <dir>` 实际运行得到，可用 `expected.json` 与 `validation.json` 复核。诚实说明：样本仅为随包合成示例（2 个）与 selftest 合成 Case A，不代表正式案例上的效果；正式案例的效果由平台以固定案例对照基础 Agent 与加载本 Skill 的输出评判。
- **效率**：单案例本地运行毫秒级、0 次 LLM/网络请求、0 第三方依赖；`selftest` 约 1.6 秒；待复核项集中在 `arbitration_queue`（只有 major 冲突/关键缺失/DOI 冲突/撤回冲突/近阈值标题），不需要人工重读全部记录。
- **诚实声明**：本说明不含任何自造的官方分数、隐藏测试结果或真实数据库覆盖率；不宣称「实时覆盖」「全文/引用状态」或「全局最新」；所有数字来自随包合成数据自测。已知局限见 `README.md` §7 与 `result.json.limits`（不联网；词典外字段不参与合并；不补造缺失；漏检为候选类；DOI 冲突不自动合并；置信度为启发式；增量只做身份匹配）。

## 自查清单

- `SKILL.md` YAML frontmatter 有效（name/description）；`submission_v3` 全为 UTF-8 文本文件，无符号链接，文件数与体积在 50 个/500KB/2MB 限制内，脚本仅 1 个。
- `GITHUB_URL.txt` 第一行为公开仓库链接（v3 目录），第二行为 `SKILL.md`；未登录可打开。
- v3 变更全部落地：P1 字段级 provenance；P2 词典 v1 + 四态；P3 并查集规则码 + 传递阻断；P4 策略表 + 冲突逐条 + 仲裁队列；P5 查询 adapted/copied + 贡献矩阵 + 冻结参考集覆盖率/漏检类 + 增量 diff/迭代；P6 健康 5 态 + 缺口 12 类 + `overall=incomplete` 披露 + 编码修复 + 撤回识别；P7 单一 `mergekit.py`（run/validate/selftest，零依赖、退出码 0）+ `result.json` 铺全字段 + 守恒校验 + selftest 边界；P8 README、`references/field-map.md`、`references/merge-policy.md`、`templates/merge_policy.json`、2 个合成示例（标「示意」）、`CHANGELOG.md`、本文件。
- 兼容性：不覆盖旧包（v2 保留在仓库历史目录）；不改 `output_contract` 字段命名；不引入第三方依赖；不联网。
- 未写入任何账号凭证或 API Key。
