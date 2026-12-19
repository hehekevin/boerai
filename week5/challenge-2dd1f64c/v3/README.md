# literature-screen-rank —— 文献筛选与智能排序 Skill（使用与方法说明）

版本 **2.0.0**（2026-12）。Python ≥ 3.8，仅标准库，无第三方依赖、无网络请求。
唯一引擎：`scripts/screenrank.py`；量表：`references/rubric.md`；标注边界：`references/annotation-guide.md`；结构说明：`templates/result.schema.json`；默认配置：`templates/rubric.config.json`；变更记录：`CHANGELOG.md`。

## 1. 它解决什么
给定研究问题（+ 纳入/排除标准、时间范围、k、题面检索词）与一批候选文献记录，输出一份**可复算、可追溯**的筛选结果：
- 逐条三档相关性（直接相关 / 间接相关 / 不相关，PICO 维度权重 × 批内 IDF 加权）与分层标签（核心证据 / 方法参考 / 背景资料 / 待定 / 排除）；
- 显式权重排序（权重写进结果，可手工复算）、确定性平局规则、并列组标注；
- 自动并入题面查询输入（`keywords / search_terms / queries…`）并输出「查询 → 命中文献」映射 `query_hits`；
- 自动合并重复导出与预印本/正式版；同研究多篇（Jaccard 0.55–0.85）不合并、标 `study_family` 并在 top-k 每家族至多保留 1 篇；
- 冲突（元数据冲突、标注意见分歧、引擎与标注相反）不掩盖、升级人工；有界语义复核 `--adjudicate` 仅改判待定项并强制逐字引文；每条决定带理由码、原文证据片段、置信度，并给出待定/复核队列与覆盖率统计。

## 2. 安装与调用
技能目录被挂载/安装到 `/skills/weekly-skill`（或任意目录，用 `SKILL_DIR` 指定）。每次处理一个案例：

```bash
SKILL="${SKILL_DIR:-/skills/weekly-skill}"
PY="$(command -v python3 || command -v python)"
mkdir -p /app/work /app/output
"$PY" "$SKILL/scripts/screenrank.py" run --case /input/case.json --input /input --out /app/output \
    --config "$SKILL/templates/rubric.config.json"
"$PY" "$SKILL/scripts/screenrank.py" validate --case /input/case.json \
    --result /app/output/result.json --out /app/output/validation.json
```

- 输入自动探测：`case.json` 不需要固定键名——脚本递归寻找「记录列表」（含 title/题名 键的对象数组，或 id→记录 映射），识别研究问题、纳入/排除标准、时间范围、k、查询输入（`keywords/search_terms/queries/query_strings/boolean_query/mesh_terms…`）、`output_contract`。若 `/input/case.json` 不存在或其中没有候选，会自动在 `/input` 下找其他 JSON/JSONL/CSV 候选文件。
- 可选参数：
  - `--k N` 覆盖 k；`--terms "term1,term2"` 追加领域概念词；
  - `--config <json>` 加载配置（权重/阈值/k/PICO 权重/IDF/查询输入/改判/扰动）；非法项写入 warnings 并忽略，合法项写入 `method.config{source,path,sha1,applied,applied_keys}`；
  - `--adjudicate <json>` 有界语义复核，仅可改判 `label=="uncertain"` 的记录（见 §4.9）；
  - `audit --case … --input … --out <dir> [--k N] [--terms …] [--config …]` 增益审计，输出 `audit.json` / `audit.md`。
- 退出码恒 0。真实失败（输入缺失/非法 JSON/意外异常）也会写出 `status=error` 的诚实 `result.json`，不补造数据。

## 3. 输出（/app/output，全部为 UTF-8 文本）
| 文件 | 说明 |
|-|-|
| `result.json` | 主结果（见 `templates/result.schema.json`，`screening-rank/1.1`）。顶层包含 `case_id`、`status`、`ranking`、`decisions`、`review_queue`、`conflicts`、`merge_log`、`duplicates`、`coverage`、`evidence_record`、`uncertainty`、`sources`、`changes`、`method`、`query_plan`、`top_k`、`report_markdown`，v3 新增 `query_hits`、`adjudications`、`study_family_index`、`family_blocks`；并**自动写出 `case.json` 里 `output_contract` 的每个字段名**（按别名表映射到对应章节） |
| `ranked.csv` | 扁平排序表（位次/记录/标签/相关性/分数/置信度/年份/来源/理由码/是否 top-k） |
| `decisions.json` | 全部输入记录的逐条决定（重复成员带 `duplicate_of`） |
| `review_queue.json` | 待人工复核队列（P1 冲突 > P2 缺摘要 > P3 边界/同研究提示；已改判项移出） |
| `report.md` | 人类可读报告：口径、分布、Top-k、逐条解释、§5b 查询命中、§5c 研究家族、§5d 改判、冲突与合并、待定队列、不确定性、覆盖性 |
| `validation.json` | 自查 14 项不变量：覆盖、排序、字段完整、标签枚举、权重和=1、分数可由分量复算、计数一致、k 约束、契约字段、status 合法、status 与覆盖一致、改判有界且逐字引文、top-k 每家族至多 1、查询命中指向 ranking |
| `audit/audit.json`、`audit/audit.md` | 仅 `audit` 子命令：朴素基线对比、20 次 10% 扰动稳定性、待定区与人工复核负担、诚实声明 |

## 4. 关键方法（与 `references/rubric.md` 一致）
1. **规范化**：标题/摘要/年份/来源/DOI/作者/类型；arXiv 号去版本后缀；DOI 去前缀。
2. **去重与版本（并查集）**：同 DOI、同 arXiv 基础号、规范化标题相同、近重复标题（Jaccard≥0.85、长度比≥0.75、首作者一致或双方无作者时年份一致）。规范记录取正式版 > 预印本 > 未知；同质量取元数据更全者；再按输入顺序。
3. **概念与相关性**：来源三类——研究问题/纳入标准（英文词元去停用词 + 中英术语表 + 同义词组）、题面查询输入（`origin="query_input"`，带 `query_refs`）、`--terms` 追加；排除元词（population/intervention/design/exclude…）与维度前缀。每个概念按 PICO 维度给 `pico_weight`（人群/干预 1.0、设计 0.9、通用 0.7、结局 0.6），在本批候选上计算 `idf = clamp(ln((N+1)/(df+1))+1 归一, 0.5, 1.5)`，`weight = pico_weight × idf`。标题命中 1.0、摘要命中 0.8；`relevance = Σ(命中强度×weight)/Σweight`；`direct ≥0.50 且 ≥2 概念`、`indirect ≥0.22`、其余 `irrelevant`。排除标准词单独成表。
4. **加权分**：`0.55·relevance + 0.15·design_fit + 0.10·time_fit + 0.10·completeness + 0.10·source_quality`（四位小数，分量随结果输出）。
5. **标签判定顺序**：排除 → 待定 → 设计约束降级（`REVIEW_NOT_ORIGINAL` / `DESIGN_NOT_RCT`）→ 核心证据 → 方法参考 → 背景资料（条件见 rubric 第 3 节）。
6. **平局**：分数↓ → 相关性↓ → 年份↓（缺失最后）→ group_id↑；相同 4 位小数标同一 `tie_group`。
7. **冲突**：标注分歧不采用多数票，标待定并 P1；引擎与标注/排除条件相反，两方保留并 P1；元数据冲突 P1；预印本→正式版只合并升级。
8. **研究家族**：同作者同年份标题相近（Jaccard 0.55–0.85）只标 `study_family` 不合并（`family_blocks` 相邻成块，top-k 每家族至多 1 篇，其余 `TOP_K_FAMILY_DEDUPED`）。
9. **有界语义复核**：`--adjudicate file.json` 形如 `{"items":[{"record_id":"p2","label":"background","quote":"摘要原文逐字子串","reviewer":"...","reason":"..."}]}`；仅 `uncertain` 可改；`quote` 必须为该记录标题/摘要的逐字子串（空白折叠容忍，≥8 字符）；上限 `max(1, floor(待定组数×0.2))`；拒收码 9 类逐条记入 `adjudications`。接受后更新 `label/label_zh/label_source="adjudicated"/adjudication/AGENT_ADJUDICATED`，移出 `review_queue`，并写入 `changes`。
10. **置信度与证据**：每类异常扣分规则固定；证据为原标题/摘要中含命中概念的句子（最多 2 条，≤180 字截断），无摘要时以标题为证据并标缺摘要。
11. **覆盖性**：输入每条记录都在 `decisions` 中（含被排除与重复成员），`coverage.all_input_records_accounted` 必须为 true 才允许 `status=success`。
12. **幂等**：同输入两次运行，除时间戳外结果 hash 一致（`selftest` 校验 `idempotent_hash_equal`）。

## 5. 与基线 Agent / 朴素排序的差异对照
| 维度 | 基线 Agent（自由判断排序） | 朴素排序（标题词频+原序） | 本 Skill v2.0.0 |
|-|-|-|-|
| 相关性口径 | 隐式、不可复算 | 标题字面命中词频，不看摘要 | 概念+PICO 权重×批内 IDF，标题 1.0/摘要 0.8，公式与每概念权重写入结果 |
| 题面查询输入 | 可能忽略或口头引用 | 不使用 | 自动并入 `origin="query_input"` 概念，输出 `query_hits` 映射 |
| 分层标签 | 自由文本，边界不稳 | 无 | 五标签固定判定顺序 + 设计约束降级 + 理由码 |
| 排序稳定性 | 不可控 | 同分按原序，可被输入顺序左右 | 分数↓→相关性↓→年份↓→group_id↑，`tie_group` 标注，15 条同分自测确定性 |
| 预印本/重复 | 常当作两篇 | 常当作两篇 | 并查集合并，正式版优先，`duplicate_of` 可追溯 |
| 同研究多篇 | 不识别或误合并 | 不识别 | `study_family` 关联、相邻展示、top-k 每家族至多 1 篇 |
| 冲突与改判 | 自由裁量，无留痕 | 不处理 | 冲突升级人工；`--adjudicate` 仅待定项、逐字引文、20% 上限、全量留痕 |
| 可验证性 | 抽查为主 | 不可复算 | `validate` 14 项不变量；`audit` 对比基线与 20 次扰动稳定性 |
| 成本 | 每案例多次模型推理 | 一行脚本无质量保障 | 单案例 0 次模型请求、<2 秒，运行后核验 1–3 次 |
| 异常处理 | 易编造或崩溃 | 不处理 | 空集/缺字段/非法/配置错/改判拒收均诚实降级，退出码 0 |

## 6. 最小调用示例（示意，非正式案例结果）
三个合成示例：
- `examples/mini-case.json`（9 条：核心 RCT、其预印本、标注冲突记录、缺摘要记录、重复导出、不相关论文、超年份论文等）→ `examples/mini-result.md`；
- `examples/mini-case-medical.json`（6 条，脓毒症液体复苏；含 `keywords`）→ 预期 `{core_evidence:1, uncertain:1, background:1, method_reference:1, exclude:1}`，top-k `[s1,s5,s3]`；
- `examples/mini-case-materials.json`（7 条，g-C3N4 光催化产氢；含 `design: original research (exclude review)` 约束）→ 预期 `{background:1, core_evidence:2, exclude:2, uncertain:1}`，top-k `[m2,m3,m6]`。

```bash
python scripts/screenrank.py run --case examples/mini-case-medical.json --out /tmp/demo-med
python scripts/screenrank.py audit --case examples/mini-case-medical.json --out /tmp/audit-med
python scripts/screenrank.py selftest --out /tmp/selftest
```
`selftest` 为合成数据回归：`selftest_ok: true`，含基础检查、25 项扩展检查与三示例预期标签一致校验。

## 7. 适用场景与限制
- 适用：候选文献快照的筛选/排序/去噪/人工复核辅助；主题不限（术语表覆盖常见医学、生命科学、AI、能源材料、催化等，可扩展 `ZH_GLOSSARY`/`EN_GROUPS`）。
- 限制：基于词表/概念匹配的确定性相关性，不做语义推理，改写表述多或术语表未覆盖时可能低估相关性；**IDF 依赖本批候选**，换一批候选分数会变（这是有意设计，公式公开可复算，但不同批次分数不可直接比较）；不声称全局召回；不做数据库接入/全文阅读；缺摘要与冲突一律留待人工，不自动裁定；不改写任何原始元数据；`audit` 的基线为内置朴素排序，不代表官方评分。
- 失败处理：任何异常都产出 honest result（status=partial/error，附 errors 与 uncertainty），绝不编造文献、年份或数据。

## 8. 维护
- 版本语义：`2.0.0` 注入式标签/权重/阈值/PICO 权重/IDF/改判/扰动参数均与 `references/rubric.md`、`templates/rubric.config.json` 同步；改阈值、权重、标签条件或合并规则必须升版本号并在 `CHANGELOG.md` 与 `changes` 留记录。
- 扩展概念词：编辑 `scripts/screenrank.py` 中 `ZH_GLOSSARY`（中文术语→英文检索词）、`EN_GROUPS`（同义词组）、`PICO_DIM_ALIASES`/`INTERVENTION_TERMS`/`POP_TERMS`/`OUTCOME_TERMS`，改完跑 `selftest`。
- 自测：`selftest` 覆盖合并/冲突/缺摘要/排除/时间范围/契约字段/查询输入/改判/研究家族/配置/15 条同分/幂等/audit/三示例；`validate` 覆盖 14 项结构不变量。
- 维护者：dafeiyu（2026-12）。
