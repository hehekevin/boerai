# literature-screen-rank —— 文献筛选与智能排序 Skill（使用与方法说明）

版本 **1.0.0**（2026-12）。Python ≥ 3.8，仅标准库，无第三方依赖、无网络请求。
唯一引擎：`scripts/screenrank.py`；量表：`references/rubric.md`；结构说明：`templates/result.schema.json`。

## 1. 它解决什么
给定研究问题（+ 纳入/排除标准、时间范围、k）与一批候选文献记录，输出一份**可复算、可追溯**的筛选结果：
- 逐条三档相关性（直接相关 / 间接相关 / 不相关）与分层标签（核心证据 / 方法参考 / 背景资料 / 待定 / 排除）；
- 显式权重排序（权重写进结果，可手工复算）、确定性平局规则、并列组标注；
- 自动合并重复导出与预印本/正式版，冲突（元数据冲突、标注意见分歧）不掩盖、升级人工；
- 每条决定带理由码、原文证据片段、置信度，并给出待定/复核队列与覆盖率统计。

## 2. 安装与调用
技能目录被挂载/安装到 `/skills/weekly-skill`（或任意目录，用 `SKILL_DIR` 指定）。每次处理一个案例：

```bash
SKILL="${SKILL_DIR:-/skills/weekly-skill}"
PY="$(command -v python3 || command -v python)"
mkdir -p /app/work /app/output
"$PY" "$SKILL/scripts/screenrank.py" run --case /input/case.json --input /input --out /app/output
"$PY" "$SKILL/scripts/screenrank.py" validate --case /input/case.json \
    --result /app/output/result.json --out /app/output/validation.json
```

- 输入自动探测：`case.json` 不需要固定键名——脚本递归寻找「记录列表」（含 title/题名 键的对象数组，或 id→记录 映射），识别研究问题、纳入/排除标准、时间范围、k、`output_contract`。若 `/input/case.json` 不存在或其中没有候选，会自动在 `/input` 下找其他 JSON/JSONL/CSV 候选文件。
- 可选参数：`--k N`（覆盖 k）；`--terms "term1,term2"`（追加领域概念词）。
- 退出码恒 0。真实失败（输入缺失/非法 JSON/意外异常）也会写出 `status=error` 的诚实 `result.json`，不补造数据。

## 3. 输出（/app/output，全部为 UTF-8 文本）
| 文件 | 说明 |
|-|-|
| `result.json` | 主结果（见 `templates/result.schema.json`）。顶层包含 `case_id`、`status`、`ranking`、`decisions`、`review_queue`、`conflicts`、`merge_log`、`duplicates`、`coverage`、`evidence_record`、`uncertainty`、`sources`、`changes`、`method`、`query_plan`、`top_k`、`report_markdown`；并**自动写出 `case.json` 里 `output_contract` 的每个字段名**（按别名表映射到对应章节） |
| `ranked.csv` | 扁平排序表（位次/记录/标签/相关性/分数/置信度/年份/来源/理由码/是否 top-k） |
| `decisions.json` | 全部输入记录的逐条决定（重复成员带 `duplicate_of`） |
| `review_queue.json` | 待人工复核队列（P1 冲突 > P2 缺摘要 > P3 边界/同研究提示） |
| `report.md` | 人类可读报告：口径、分布、Top-k、逐条解释、冲突与合并、待定队列、不确定性、覆盖性 |
| `validation.json` | 自查：覆盖、排序、字段完整、标签枚举、权重和=1、分数可由分量复算、计数一致、k 约束、契约字段 |

## 4. 关键方法（与 `references/rubric.md` 一致）
1. **规范化**：标题/摘要/年份/来源/DOI/作者/类型；arXiv 号去版本后缀；DOI 去前缀。
2. **去重与版本（并查集）**：同 DOI、同 arXiv 基础号、规范化标题相同、近重复标题（Jaccard≥0.85、长度比≥0.75、首作者一致或双方无作者时年份一致）。规范记录取正式版 > 预印本 > 未知；同质量取元数据更全者；再按输入顺序。
3. **概念与相关性**：研究问题 + 纳入标准 → 英文词元（去停用词）+ 中英术语表 + 同义词组；标题命中 1.0、摘要命中 0.8；`relevance = 命中强度/概念数`；`direct ≥0.50 且 ≥2 概念`、`indirect ≥0.22`、其余 `irrelevant`。排除标准词单独成表。
4. **加权分**：`0.55·relevance + 0.15·design_fit + 0.10·time_fit + 0.10·completeness + 0.10·source_quality`（四位小数，分量随结果输出）。
5. **标签判定顺序**：排除 → 待定 → 核心证据 → 方法参考 → 背景资料（条件见 rubric 第 3 节）。
6. **平局**：分数↓ → 相关性↓ → 年份↓（缺失最后）→ group_id↑；相同 4 位小数标同一 `tie_group`。
7. **冲突**：标注分歧不采用多数票，标待定并 P1；引擎与标注/排除条件相反，两方保留并 P1；元数据冲突 P1；预印本→正式版只合并升级；同作者同年份标题相近（Jaccard 0.55–0.85）只提示不合并（P3）。
8. **置信度与证据**：每类异常扣分规则固定；证据为原标题/摘要中含命中概念的句子（最多 2 条，≤180 字截断），无摘要时以标题为证据并标缺摘要。
9. **覆盖性**：输入每条记录都在 `decisions` 中（含被排除与重复成员），`coverage.all_input_records_accounted` 必须为 true 才允许 `status=success`。

## 5. 最小调用示例（示意，非正式案例结果）
输入 `examples/mini-case.json`（9 条合成文献：核心 RCT、其预印本版本、标注冲突记录、缺摘要记录、重复导出、不相关论文、超年份论文等）。
```bash
python scripts/screenrank.py run --case examples/mini-case.json --out /tmp/demo
```
示意输出见 `examples/mini-result.md`（已标明「示意输出」）：预印本被合并到正式版、标注冲突记录进 P1 待定、缺摘要记录进 P2 待定、不相关与超年份记录被排除但仍保留在 `decisions`、Top-k 只含非排除记录。
自检（合成数据回归）：`python scripts/screenrank.py selftest`，返回 `selftest_ok: true` 及各项检查。

## 6. 适用场景与限制
- 适用：候选文献快照的筛选/排序/去噪/人工复核辅助；主题不限（术语表覆盖常见医学、生命科学、AI、能源材料等，可扩展 `ZH_GLOSSARY`/`EN_GROUPS`）。
- 限制：基于词表/概念匹配的确定性相关性，不做语义推理，改写表述多或术语表未覆盖时可能低估相关性；不声称全局召回；不做数据库接入/全文阅读；缺摘要与冲突一律留待人工，不自动裁定；不改写任何原始元数据。
- 失败处理：任何异常都产出 honest result（status=partial/error，附 errors 与 uncertainty），绝不编造文献、年份或数据。

## 7. 维护
- 版本语义：`1.0.0` 注入式标签/权重/阈值均与 `references/rubric.md` 同步；改阈值、权重、标签条件或合并规则必须升版本号并在 `changes` 留记录。
- 扩展概念词：编辑 `scripts/screenrank.py` 中 `ZH_GLOSSARY`（中文术语→英文检索词）与 `EN_GROUPS`（同义词组），改完跑 `selftest`。
- 自测：`selftest` 覆盖合并/冲突/缺摘要/排除/时间范围/契约字段；`validate` 覆盖 11 项结构不变量。
- 维护者：dafeiyu（2026-12）。
