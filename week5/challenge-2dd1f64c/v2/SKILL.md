---
name: literature-screen-rank
description: 文献筛选与智能排序。对给定候选文献做可复核的相关性三档判断、分层标签（核心证据/方法参考/背景资料/待定/排除）、确定性加权排序与平局处理，自动合并预印本/重复导出并升级标注冲突，逐条给出理由码、证据片段与置信度。触发词：文献筛选、智能排序、候选文献、筛排、去重、相关性判断、优先级、screening、ranking、triage。
---

# 文献筛选与智能排序（literature-screen-rank v1.0.0）

**一句话：把一批候选文献变成「谁先看、为什么、谁去留、哪条要人工」的可复核清单。**
引擎 `scripts/screenrank.py` 确定性执行打分/排序/去重/冲突/解释；模型不做逐条手判，只负责运行与核验，因此 3 个案例、每案例 0–2 次模型请求即可完成。

## 何时使用
- 输入给出研究问题（或纳入/排除标准、时间范围、k）与一批候选文献记录，要求判断相关性、筛选、排序并说明依据。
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
"$PY" "$SKILL/scripts/screenrank.py" run \
  --case /input/case.json --input /input --out /app/output 2>&1 | tee /app/work/run.log
"$PY" "$SKILL/scripts/screenrank.py" validate \
  --case /input/case.json --result /app/output/result.json \
  --out /app/output/validation.json 2>&1 | tee /app/work/validate.log
```
- 退出码恒 0；失败也会写出诚实 `result.json`（`status=error/partial` + `errors`），不补造数据。
- 若 `/input/case.json` 不存在，脚本会自动在 `/input` 中寻找 JSON/CSV 候选文件；也可显式 `--case <路径>`。
- 可选覆盖：`--k N`、`--terms "term1,term2"` 追加概念词（仅当题面明确给出额外检索词/同义表述时使用）。

## 输出（/app/output，全部文本）
| 文件 | 内容 |
|-|-|
| `result.json` | 主结果。含 `case_id`、`status`、`ranking`（排序+标签+分数+理由码+证据+置信度）、`decisions`（逐条输入记录，全覆盖）、`review_queue`、`conflicts`、`merge_log`、`duplicates`、`coverage`、`uncertainty`、`sources`、`changes`、`method`、`query_plan`、`top_k`、`report_markdown`；并自动写出 case.json 的 `output_contract` 中每个字段名 |
| `ranked.csv` | 位次、记录、标签、相关性、分数、置信度、年份、来源、理由码、是否 top-k |
| `decisions.json` | 全部输入记录的逐条决定（含 duplicate_of） |
| `review_queue.json` | 待人工复核队列（优先级、待核对问题） |
| `report.md` | 人类可读报告（口径、概览、Top-k、逐条依据、冲突、待定、局限） |
| `validation.json` | 自查结果（覆盖、排序、枚举、权重和、分数复算、k、契约字段） |

## 判定口径（详见 `references/rubric.md`，与脚本常量一致）
1. **概念命中**：研究问题+纳入标准 → 概念词/同义词/中英术语；标题命中 1.0、摘要命中 0.8；`relevance=命中/概念数`。
2. **三档相关性**：直接相关 ≥0.50（且≥2概念）、间接相关 ≥0.22、其余不相关。
3. **加权分**：0.55·相关性 + 0.15·设计契合 + 0.10·时效 + 0.10·元数据完整 + 0.10·来源质量；分量写入结果可复算。
4. **标签**（顺序判定）：排除 →（硬性：超年份/排除条件/低相关）；待定 →（缺摘要、元数据冲突、标注冲突、阈值±0.03 边界带、引擎与排除/标注相反）；核心证据（直接相关且分≥0.62）；方法参考（直接相关但分不足，或间接相关且命中方法概念）；背景资料（其余间接相关）。
5. **平局**：分数↓ → 相关性↓ → 年份↓（缺失最后）→ group_id↑；同分记录标 `tie_group`。
6. **去重/版本**：同 DOI、同 arXiv 基础号、规范化标题相同、近重复标题（Jaccard≥0.85 且首作者/年份相容）；正式版优先于预印本，预印本标 `duplicate_of` 仍在 `decisions` 中可追溯；成员年份/来源不一致 → 元数据冲突转待定。
7. **冲突**：输入标注意见分歧（fixture）→ 不采用多数票，标待定并 P1 升级人工；标注与引擎相反 → 两方记录保留并 P1；同作者同年份标题相近（Jaccard 0.55–0.85）→ 只提示不自动合并（P3）。
8. **待定区最小化**：只有信息不足/冲突/边界才待定；其余按确定性规则落位。

## 运行后必做核验（约 0–2 次模型请求）
1. 读 `/app/output/validation.json`：`ok` 应为 `true`；若为 `false`，看 `errors` 是否源于输入缺失，按第 2 步处置并在报告中说明，不要手改分数。
2. 读 `result.json` 的 `status` 与 `coverage.all_input_records_accounted`：`false` 时把缺失记录写入 `uncertainty`（说明未完成部分），`status` 改 `partial`。
3. 抽查 Top-k 前 3 条与所有 `uncertain`/`conflicts`：确认 `evidence` 引文来自原文、没有编造文献。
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
| 接口/权限异常 | 上游无输入文件 | 按「候选集为空/缺失」处理并写明 |

## 资源清单
- `scripts/screenrank.py`：唯一引擎（run / validate / selftest；仅标准库；无网络、无随机数）。
- `references/rubric.md`：量表、权重、阈值、理由码表、冲突与异常处置。
- `templates/result.schema.json`：result.json 结构说明。
- `examples/mini-case.json`、`examples/mini-result.md`：最小合成示例（**示意输出，非正式案例结果**）。
- `README.md`：使用与方法说明、限制、维护；`SUBMISSION.md`：作品说明。

## 预算
每案例本地脚本运行 < 2 秒、0 次模型请求；加上运行后核验共用 1–3 次模型请求，远低于 64 次 / 900 秒预算。
