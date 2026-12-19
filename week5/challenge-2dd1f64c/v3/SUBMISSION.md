# 提交说明：literature-screen-rank v2.0.0（文献筛选与智能排序 Skill）

作品位置：本目录（`SKILL.md`、`scripts/screenrank.py`、`references/rubric.md`、`references/annotation-guide.md`、`templates/result.schema.json`、`templates/rubric.config.json`、`examples/`、`README.md`、`CHANGELOG.md`）。
公开仓库链接见 `GITHUB_URL.txt`（第一行）。

## 好任务：解决什么真实问题，为什么值得做
科研检索返回的候选清单往往几十到上百条，标题带关键词的论文可能研究对象、设计、人群都不匹配；题面给了检索词（keywords/queries）却没人核对「每条查询到底命中了哪些文献」；综述与原始研究混排，预印本与正式版被当成两篇，同一研究的会议/期刊版本被误当两篇独立证据，真正关键的几篇常落在第 40 位之后。更麻烦的是筛选过程不可解释，用户不知道某篇为何被排除、为何排第一，换一批候选顺序是否还成立，也说不清结果相对朴素排序到底好在哪里。本题要求把「排序」变成可复核的**筛选依据**：逐条三档相关性、分层标签、确定性排序、去重/版本合并、查询命中映射、冲突升级人工、逐条理由与证据。它直接决定科研人员每天初筛的时间，也是系统综述/证据合成的前置步骤，值得做到可复算、可审计、可复用。

## 好作品：方案与 Skill 怎么用
- **形态**：一个 Skill + 一个零依赖确定性引擎 `scripts/screenrank.py`（子命令 `run` / `validate` / `audit` / `selftest`）。Agent 只需运行两条命令（`run` 出全部结果，`validate` 自检），每个案例 0 次模型请求完成打分/排序/去重/冲突/解释，把模型预算留给核验与异常说明。
- **输入**：`/input/case.json`（结构自动探测：研究问题、纳排标准、时间范围、k、查询输入 `keywords/search_terms/queries…`、`output_contract`、候选记录列表；不假设固定键名，找不到时自动在 `/input` 找 JSON/JSONL/CSV 候选）。
- **流程**：
  1. 规范化 → 并查集去重/版本合并（同 DOI、同 arXiv 基础号、规范化标题、近重复标题且首作者/年份相容；正式版优先于预印本，预印本保留 `duplicate_of` 可追溯）；
  2. 研究问题 + 纳入标准 + 题面查询输入 → 概念词（英文词元、中英术语表、同义词组；查询输入概念标 `origin="query_input"` 与 `query_refs`）；按 PICO 维度加权（人群/干预 1.0、设计 0.9、通用 0.7、结局 0.6）× 批内 IDF，标题命中 1.0 / 摘要命中 0.8，`relevance = Σ(命中强度×权重)/Σ权重` → 直接/间接/不相关三档；输出 `query_hits`（查询→命中文献）；
  3. 加权打分 `0.55·相关性 + 0.15·设计契合 + 0.10·时效 + 0.10·元数据完整 + 0.10·来源质量`，分量写入结果可复算；
  4. 分层标签（核心证据/方法参考/背景资料/待定/排除），按固定判定顺序与阈值，含设计约束降级（综述在要求原始研究时 → 背景资料；只要求 RCT 且设计契合 <0.5 → 方法参考）；
  5. 确定性平局规则（分数↓→相关性↓→年份↓→group_id↑）与并列组标注（15 条同分自测保证单一 `tie_group` 且顺序确定）；
  6. 同研究多篇（同作者同年份标题 Jaccard 0.55–0.85）不合并，标 `study_family`、排名相邻成块，top-k 每家族至多 1 篇（`TOP_K_FAMILY_DEDUPED`）；
  7. 冲突处置：标注分歧不采用多数票、元数据冲突、引擎与标注/排除相反 → 标待定并 P1 升级人工；预印本→正式版只合并升级；
  8. 有界语义复核 `--adjudicate`：仅允许改判待定记录，须附原文逐字 `quote`，限额 20%，9 类拒收码逐条留痕，接受项写入 `adjudications` / `changes` / `label_source="adjudicated"`，移出复核队列；
  9. 输出 `result.json`（自动补齐 `output_contract` 全部字段 + `case_id` + `query_hits/adjudications/study_family_index/family_blocks`）、`ranked.csv`、`decisions.json`、`review_queue.json`、`report.md`、`validation.json`；每条决定带理由码、原文证据片段、置信度。
- **异常处置**：候选集为空 → `empty_candidate_set`；输入缺失/非法 → `error` + errors 的诚实结果；缺摘要/缺年份/无标准/无时间范围/无 k/配置非法/改判引文不逐字均明确降级或拒收并记理由码，不补造数据，退出码恒 0。
- **适用条件**：候选快照的筛选、排序、去噪与人工复核辅助；不适用于数据库接入、全文阅读、写作与系统综述正式纳排。

## 好效果：对比与验证
- **对照设计**：同一输入下，基础 Agent 的自由行排序不可复算、无固定阈值与平局规则、难以逐条给证据；朴素排序只用标题词频+原序。本 Skill 用确定性引擎给出可复算的分数分量、固定阈值、显式平局规则与理由码；`validate` 独立校验 14 项不变量（覆盖、排序、字段完整、标签枚举、权重和=1、分数可由分量复算、计数一致、k 约束、契约字段、status 合法、status 与覆盖一致、改判有界且逐字引文、top-k 每家族至多 1、查询命中可追溯）；`audit` 子命令把「相对朴素基线好多少、换一批候选稳不稳、要人工看几条」量化。
- **`audit` 实测（合成自测，三个示例均为合成数据，非正式案例结果、非官方评分）**：

| 合成示例（组数，k=3） | 相对朴素基线：top-k 重合（重合率） | 位次 Spearman（vs 基线） | 基线 top-k 非可执行 → 本 Skill | 20 次 10% 扰动：top-k 重合 均值/最小 | 扰动 Spearman 均值/最小 | 待定占比（人工负担） |
|-|-|-|-|-|-|-|
| mini-case（9→7 组） | 2/3（0.50） | 0.6071 | 1（待定 1）→ 1（待定 1） | 0.8667 / 0.6667 | 1.000 / 1.000 | 2/7 = 28.57%（2 条，0.667/条 top-k） |
| mini-case-medical（6→5 组） | 2/3（0.50） | 0.3000 | 0（—）→ 1（待定 1） | 0.7334 / 0.6667 | 1.000 / 1.000 | 1/5 = 20.00%（1 条，0.333/条 top-k） |
| mini-case-materials（7→6 组） | 2/3（0.50） | 0.4286 | 2（排除 1+待定 1）→ 1（待定 1） | 0.8333 / 0.6667 | 0.985 / 0.900 | 1/6 = 16.67%（1 条，0.333/条 top-k） |

  以上数字由 `python scripts/screenrank.py audit --case examples/<mini-case>.json --out <dir>` 实际运行得到，`audit.json` 可复跑核对。诚实说明：样本量小（3 个合成示例），且 medical 示例中本 Skill 的 top-k 待定数（1）高于基线的非可执行数（0），提示「边界带待定」会牺牲一部分自动化率换取可复核性；materials 示例则显示基线会把被排除记录与待定记录放进 top-k（2 条），本 Skill 为 1 条（待定，不放进排除项）。我们不做「本 Skill 必然优于基线」的宣称。
- **可核验证据（合成自测）**：`python scripts/screenrank.py selftest` 返回 `selftest_ok: true`，基础 + 25 项扩展检查全通过——预印本合并/标注冲突 P1/缺摘要 P2/不相关与超年份排除且保留 `decisions`/Top-k 仅非排除/查询输入收集与查询命中/概念 PICO 维度与权重/改判逐字引文拒收与合法改判并移出复核队列/改判后 `validate.ok=true`/改判写入 `changes`/空集/非法输入/缺字段不崩/15 条同分单一 `tie_group` 且顺序确定/幂等 hash 一致/study_family 关联且 top-k 单篇/配置应用/配置非法拒绝/audit 三指标/audit 文件写出/三示例预期标签一致；`validate.ok=true`（14 项）。
- **效率**：单案例本地运行 < 2 秒、0 次 LLM 请求；待定区只保留信息不足/冲突/边界记录（三示例 7 组中 2 条、5 组中 1 条、6 组中 1 条），并可按需用 `--adjudicate` 以逐字引文把真正确定的待定项人工改判，改判留痕可审计。
- **诚实声明**：本说明不含任何自造的官方分数或隐藏测试结果；所有数字来自随包示例的合成自测（`selftest` / `audit`），正式案例的效果由平台对照基础 Agent 与加载本 Skill 的输出评判。已知局限：基于词表/概念匹配，不做语义推理，同义改写可能低估相关性；IDF 依赖本批候选，跨批次分数不可直接比较；不声称全局召回。

## 自查清单
- `SKILL.md` YAML frontmatter 有效（name/description）；SKILL 目录内全为 UTF-8 文本文件，无符号链接，文件数与体积在 50 个/500KB/2MB 限制内。
- `GITHUB_URL.txt` 第一行为公开仓库链接（v3 目录），第二行为 `SKILL.md`（相对路径存在）；浏览器未登录可打开。
- v3 变更全部落地：查询输入概念+查询命中、PICO×IDF、有界改判（逐字引文+20%+留痕）、study_family（不合并+top-k 单篇）、audit 子命令、`--config`、selftest 扩展与幂等、`references/annotation-guide.md`、`templates/rubric.config.json`、两个新 mini-case、`CHANGELOG.md`、README 基线对照表、SUBMISSION 用 audit 实测。
- 兼容性：既有字段命名与 `output_contract` 自动映射未改；不引入第三方依赖；不覆盖 v2 包（`submission_v2_backup/` 保留）。
- 未写入任何账号凭证或 API Key。
