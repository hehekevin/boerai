---
name: literature-screen-rank
description: 文献筛选与智能排序。对给定候选文献做可复核的相关性三档判断与 PICO×IDF 加权、分层标签（核心证据/方法参考/背景资料/待定/排除）、确定性加权排序与平局处理，自动并入题面查询输入（keywords/queries）并输出查询命中映射，合并预印本/重复导出、以 study_family 关联同研究多篇，逐条给出理由码、证据片段与置信度，支持有界语义复核（--adjudicate）与增益审计（audit）。触发词：文献筛选、智能排序、候选文献、筛排、去重、相关性判断、优先级、检索词命中、改判、审计、screening、ranking、triage、audit。
---

# 文献筛选与智能排序（literature-screen-rank v2.0.0）

**一句话：把一批候选文献变成「谁先看、为什么、谁去留、哪条要人工」的可复核清单。**
引擎 `scripts/screenrank.py` 确定性执行打分/排序/去重/冲突/解释（子命令 `run` / `validate` / `audit` / `selftest`）；模型不做逐条手判，只负责运行与核验，因此 3 个案例、每案例 0–2 次模型请求即可完成。

## 何时使用
- 输入给出研究问题（或纳入/排除标准、时间范围、k、检索词 `keywords/queries`）与一批候选文献记录，要求判断相关性、筛选、排序并说明依据。
- 判对的三件事：判断与可复核标准一致；关键文献排在用户会先看到的位置；每条保留/待定/排除都能被他人复算。

**不适用**：底层数据库接入、全文阅读与写作、系统综述正式纳排流程；不做全局召回声明。

## 输入（每次调用处理一个案例）
- `/input/case.json`（主输入，结构自动探测，不假设固定键名）；`/input/` 下其他材料只读登记。
- 运行契约：`/app/work` 放中间产物，`/app/output` 放最终结果。

## 一条命令产出全部结果
```bash
SKILL="${SKILL_DIR:-/skills/weekly-skill}"
PY="$(command -v python3 || command -v python)"
mkdir -p /app/work /app/output
CFG=""
[ -f "$SKILL/templates/rubric.config.json" ] && CFG="--config $SKILL/templates/rubric.config.json"
"$PY" "$SKILL/scripts/screenrank.py" run \
  --case /input/case.json --input /input --out /app/output $CFG 2>&1 | tee /app/work/run.log
"$PY" "$SKILL/scripts/screenrank.py" validate \
  --case /input/case.json --result /app/output/result.json \
  --out /app/output/validation.json 2>&1 | tee /app/work/validate.log
```
- 退出码恒 0；失败也会写出诚实 `result.json`（`status=error/partial` + `errors`），不补造数据。
- 若 `/input/case.json` 不存在，脚本会自动在 `/input` 中寻找 JSON/CSV 候选文件；也可显式 `--case <路径>`。
- 可选覆盖：`--k N`、`--terms "term1,term2"`（仅当题面明确给出额外检索词/同义表述时使用）、`--config <json>`（自定义权重/阈值/PICO 权重/IDF/改判/扰动参数，非法项记 warnings 并忽略，合法项记入 `method.config.sha1`）。
- 可选有界语义复核：`--adjudicate /app/work/adjudicate.json` —— 只能对 `label=="uncertain"` 的记录改判，须附 `quote`（原文逐字子串），条数 ≤ `floor(待定组数×0.2)`；拒收条目逐条写明拒收码，不影响其余流程。**不确定时不要传**，保持 v2 行为。
- 可选增益审计（独立子命令，不写 result.json）：
```bash
"$PY" "$SKILL/scripts/screenrank.py" audit --case /input/case.json --input /input --out /app/work/audit $CFG
```

## 输出（/app/output，全部文本）
| 文件 | 内容 |
|-|-|
| `result.json` | 主结果。含 `case_id`、`status`、`ranking`（排序+标签+分数+理由码+证据+置信度+`study_family`/`label_source`）、`decisions`（逐条输入记录，全覆盖）、`review_queue`、`conflicts`、`merge_log`、`duplicates`、`coverage`、`uncertainty`、`sources`、`changes`、`method`、`query_plan`、`top_k`、`report_markdown`；v3 新增 `query_hits`、`adjudications`、`study_family_index`、`family_blocks`；并自动写出 case.json 的 `output_contract` 中每个字段名 |
| `ranked.csv` | 位次、记录、标签、相关性、分数、置信度、年份、来源、理由码、是否 top-k |
| `decisions.json` | 全部输入记录的逐条决定（含 duplicate_of） |
| `review_queue.json` | 待人工复核队列（优先级、待核对问题；已改判项自动移出） |
| `report.md` | 人类可读报告（口径、概览、Top-k、逐条依据、查询命中 §5b、研究家族 §5c、改判 §5d、冲突、待定、局限） |
| `validation.json` | 自查结果（14 项不变量，含改判有界与逐字引文、top-k 每家族至多 1、查询命中可追溯、覆盖、排序、枚举、权重和、分数复算、k、契约字段） |
| `audit/audit.json`、`audit/audit.md` | 增益审计（仅 `audit` 子命令）：朴素基线对比、20 次 10% 扰动稳定性、待定区与人工复核负担 |

## 判定口径（详见 `references/rubric.md`，与脚本常量一致）
1. **概念命中**：研究问题 + 纳入标准 + 题面查询输入（`keywords/search_terms/queries…` → `origin="query_input"`、`query_refs`）+ 可选 `--terms`；标题命中 1.0、摘要命中 0.8；概念按 PICO 维度加权（人群/干预 1.0、设计 0.9、通用 0.7、结局 0.6）× 本批 IDF（`ln((N+1)/(df+1))+1`，归一后 clamp 到 [0.5,1.5]）；`relevance=Σ(命中强度×weight)/Σweight`，`method.relevance_rule` 记录公式与各概念权重。
2. **三档相关性**：直接相关 ≥0.50（且≥2概念）、间接相关 ≥0.22、其余不相关。
3. **加权分**：0.55·相关性 + 0.15·设计契合 + 0.10·时效 + 0.10·元数据完整 + 0.10·来源质量；分量写入结果可复算。
4. **标签**（顺序判定）：排除 →（硬性：超年份/排除条件/低相关）；待定 →（缺摘要、元数据冲突、标注冲突、阈值±0.03 边界带、引擎与排除/标注相反）；设计约束降级（综述在要求原始研究时 → 背景资料 `REVIEW_NOT_ORIGINAL`；只要求 RCT 且设计契合<0.5 → 方法参考 `DESIGN_NOT_RCT`）；核心证据（直接相关且分≥0.62）；方法参考（直接相关但分不足，或间接相关且命中方法概念）；背景资料（其余间接相关）。
5. **平局**：分数↓ → 相关性↓ → 年份↓（缺失最后）→ group_id↑；同分记录标 `tie_group`（15 条同分自测保证单一 tie_group 且顺序确定）。
6. **去重/版本**：同 DOI、同 arXiv 基础号、规范化标题相同、近重复标题（Jaccard≥0.85 且首作者/年份相容）；正式版优先于预印本，预印本标 `duplicate_of` 仍在 `decisions` 中可追溯；成员年份/来源不一致 → 元数据冲突转待定。
7. **研究家族**：同作者同年份标题相近（Jaccard 0.55–0.85）**不合并**，标 `study_family`（F001…）并在排名中相邻成块（`family_blocks`），top-k 每家族至多 1 篇，其余标 `family_suppressed_in_topk` + `TOP_K_FAMILY_DEDUPED`。
8. **冲突**：输入标注意见分歧（fixture）→ 不采用多数票，标待定并 P1 升级人工；标注与引擎相反 → 两方记录保留并 P1。
9. **有界语义复核**：`--adjudicate` 仅能改判待定记录，逐字引文校验 + 20% 上限 + 全量留痕（`adjudications`、`changes`、`label_source="adjudicated"`、`AGENT_ADJUDICATED`）。
10. **待定区最小化**：只有信息不足/冲突/边界才待定；其余按确定性规则落位。

## 新增能力 → 方法 → 证据
| 新增能力 | 方法 | 证据 |
|-|-|-|
| 题面查询输入并入相关性 | `collect_query_inputs()` 递归读取 `keywords/search_terms/queries` 等字段生成 Q01… 概念（`origin="query_input"`），输出 `query_hits` | `selftest` 检查 `query_inputs_collected / query_concepts_tagged / query_hits_present`；`examples/mini-case-medical.json` 的 `keywords` 实测命中 |
| 概念权重可复算 | PICO 维度权重 × 批内 IDF，`weight=pico_weight×idf`，逐概念写入 `criteria_matched` 与 `method.relevance_rule` | `selftest` 检查 `concept_dims_and_weights`；`references/rubric.md` §1 给出公式 |
| 有界语义复核 | `--adjudicate` 仅改判待定项，逐字引文 + 20% 限额 + 9 类拒收码 + 全量留痕 | `selftest` 检查 `adjudication_verbatim_rejected / adjudication_applied / adjudication_validate_ok / adjudication_changes_logged`；validate 第 12 项 `adjudications_bounded_and_verbatim` |
| 同研究多篇关联 | 并查集 `study_family` + 排名相邻块 + top-k 每家族至多 1 | `selftest` 检查 `study_family_linked / study_family_topk_single`；validate 第 13 项 |
| 增益可验证 | `audit` 子命令：朴素基线对比 + 20 次 10% 扰动稳定性 + 待定区人工负担 | `selftest` 检查 `audit_baseline_present / audit_perturbation_metric / audit_uncertainty_burden / audit_files_written`；`SUBMISSION.md` 好效果为三示例实测数字（合成自测） |
| 可靠体验 | 15 条同分 tie_group、幂等 hash、配置非法拒绝、空/缺字段/不可读输入诚实降级 | `selftest` 检查 `tie15_* / idempotent_hash_equal / config_applied / config_invalid_rejected / empty_case_status / invalid_input_honest_error / missing_fields_no_crash` |

## 运行后必做核验（约 0–2 次模型请求）
1. 读 `/app/output/validation.json`：`ok` 应为 `true`（14 项不变量）；若为 `false`，看 `errors` 是否源于输入缺失，按第 2 步处置并在报告中说明，不要手改分数。
2. 读 `result.json` 的 `status` 与 `coverage.all_input_records_accounted`：`false` 时把缺失记录写入 `uncertainty`（说明未完成部分），`status` 改 `partial`。
3. 抽查 Top-k 前 3 条与所有 `uncertain`/`conflicts`：确认 `evidence` 引文来自原文、没有编造文献；`adjudications` 中每条 `quote_verified=true`。
4. 若 `case.json` 的 `output_contract` 有 `report`/`markdown` 等字段，引擎已自动映射；若题面另点名额外交付物，把 `/app/output/report.md` 复制为对应文件名并在 `result.json.changes` 记一条。

## 异常处置速查
| 情形 | 表现 | 处置 |
|-|-|-|
| 候选集为空 | `status=empty_candidate_set` | 直接交付，说明未找到候选记录，不补造 |
| case.json 缺失/非法 | `status=error` + `errors` | 在 `/input` 找候选文件重跑；仍无则如实交付 error 结果 |
| 缺摘要 | 该条 `uncertain` + `FLAG_MISSING_ABSTRACT` | 已在 `review_queue`，报告中说明 |
| 年份缺失 | `FLAG_YEAR_MISSING`，时效项 0.5 | 不臆测年份 |
| 标注冲突/多版本 | `conflicts` + `FLAG_*` | 保持待定并升级，不自动裁定 |
| 无研究问题/标准 | 全部待定 + `FLAG_NO_CRITERIA` | 提示补充问题或标准 |
| 排除标准与相关性相反 | `FLAG_ENGINE_VS_EXCLUSION`，待定 | 人工裁定 |
| `--config` 非法 | warnings 记录非法项并忽略，`method.config.applied=false` | 用 `templates/rubric.config.json` 或修正后重跑 |
| `--adjudicate` 非法/超限/引文不逐字 | 对应 `REJECT_*` 码记入 `adjudications`，该项不改判 | 修正引文（须原文逐字子串）或去掉该条；不传即 v2 行为 |
| 接口/权限异常 | 上游无输入文件 | 按「候选集为空/缺失」处理并写明 |

## 资源清单
- `scripts/screenrank.py`：唯一引擎（run / validate / audit / selftest；仅标准库；无网络、无依赖随机数，扰动用固定种子 LCG）。
- `references/rubric.md`：量表、权重、PICO×IDF、阈值、理由码表、study_family、改判规则、异常处置、14 项不变量、audit 说明。
- `references/annotation-guide.md`：五标签边界例（每标签 3 类）+ 5 条合成示例逐条判定 + 改判操作步骤与常见误判。
- `templates/result.schema.json`：result.json 结构说明（`screening-rank/1.1`）。
- `templates/rubric.config.json`：完整默认配置（`--config` 可加载）。
- `examples/mini-case.json`、`examples/mini-case-medical.json`、`examples/mini-case-materials.json` 与 `examples/mini-result.md`：三个合成示例（**示意输出，非正式案例结果**）。
- `README.md`：使用与方法说明、与基线对照、限制、维护；`SUBMISSION.md`：作品说明；`CHANGELOG.md`：版本变更。

## 预算
每案例本地脚本运行 < 2 秒、0 次模型请求；加上运行后核验共用 1–3 次模型请求，远低于 64 次 / 900 秒预算。
