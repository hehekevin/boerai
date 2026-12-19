# CHANGELOG — literature-screen-rank

## 2.0.0（v3，2026-12）

新增能力（全部在 `scripts/screenrank.py` 内，零依赖、确定性、退出码恒 0）：

- **题面查询输入并入概念**：`collect_query_inputs()` 递归读取 `case.json` 中 `keywords / search_terms / queries / query_strings / boolean_query / mesh_terms…` 等字段，生成 `query_inputs`（Q01…）与 `query_concepts`（`origin="query_input"`、`query_refs`），并输出 `query_hits`（每条查询命中的文献）与报告 §5b。
- **概念 PICO 维度加权 × 批内 IDF**：每个概念按人群/干预 1.0、设计 0.9、通用 0.7、结局 0.6 赋予 `pico_weight`，在本批候选上计算 `idf = clamp(ln((N+1)/(df+1))+1)` 归一化到 `[0.5,1.5]`，`weight = pico_weight × idf`；`relevance = Σ(命中强度×weight)/Σweight`。依据写入 `method.relevance_rule` 并可手工复算。
- **有界语义复核 `--adjudicate file.json`**：仅允许对「待定」记录改判为 `core_evidence / method_reference / background / exclude`；引擎逐条校验 `quote` 为原文逐字子串、长度 ≥8、限额 `floor(待定组数 × 0.2)`（至少 1 条）；失败拒收码：`REJECT_FILE_UNREADABLE / REJECT_MALFORMED / REJECT_UNKNOWN_RECORD / REJECT_BAD_LABEL / REJECT_NOT_BOUNDARY / REJECT_ALREADY_DECIDED / REJECT_QUOTE_TOO_SHORT / REJECT_QUOTE_NOT_VERBATIM / REJECT_QUOTA_EXCEEDED`。接受项写 `label_source="adjudicated"`、`adjudication{reviewer,reason,quote,quote_field,label_from,label_to}`、理由码 `AGENT_ADJUDICATED`，全部记入 `adjudications` 与 `changes`。不传时行为与 v2 相同。
- **研究家族 `study_family`**：同作者同年份标题 Jaccard 0.55–0.85 不再合并，改为并查集标 `study_family`（F001…）并输出 `study_family_index` / `family_blocks`；top-k 每个家族至多 1 篇，其余标 `family_suppressed_in_topk=true` 与 `TOP_K_FAMILY_DEDUPED`。
- **设计约束降级**：要求原始研究/RCT 的题面下，综述降为 `background`（`REVIEW_NOT_ORIGINAL`）；仅要求 RCT 且设计契合 <0.5 时降为 `method_reference`（`DESIGN_NOT_RCT`）。
- **增益审计 `audit` 子命令**：与「朴素基线（标题词频+原序）」对比 top-k 重合/重合率与非可执行条数；固定种子（20261202）随机丢弃 10% 候选重复 20 次的扰动稳定性（top-k 重合均值/最小、Spearman 均值/最小）；待定区占比与人工复核负担；输出 `audit.json` / `audit.md`。
- **配置化 `--config templates/rubric.config.json`**：可覆盖权重、阈值、k、PICO 权重、IDF、查询输入、改判、扰动参数；非法项记 warnings 并忽略，合法项写入 `method.config{source,path,sha1,applied,applied_keys}`。
- **验证器扩展至 14 项不变量**：新增 `adjudications_bounded_and_verbatim`、`top_k_one_per_study_family`、`query_hits_point_to_ranking`。
- **扩展 selftest**：空集/非法输入/缺字段/标注与标准冲突/15 条大量同分（单一 `tie_group`、顺序确定）/幂等（同输入两次运行除时间戳外 hash 一致）/改判拒收码序列/配置应用与非法拒绝/audit 三指标/三个示例预期标签一致。
- **新增资源**：`references/annotation-guide.md`（每标签 3 类边界例 + 5 条合成示例逐条判定 + 改判操作）、`templates/rubric.config.json`、`templates/result.schema.json` 升至 `screening-rank/1.1`、`examples/mini-case-medical.json`、`examples/mini-case-materials.json`、`examples/mini-result.md` 重新生成。

不变（兼容性）：

- `result.json` 既有字段命名与 `output_contract` 自动映射不改；v2 输出字段全部保留，仅**增补**字段（`query_hits`、`adjudications`、`study_family_index`、`family_blocks`、每条的 `label_source` / `adjudication` / `study_family` 等）。
- 不引入第三方依赖；不联网；标签枚举不变；`run / validate / selftest` 原有调用方式不变。
- `submission_v2_backup/` 保留作对照，不覆盖。

## 1.0.0（v1，2026-12）

- 首个版本：`scripts/screenrank.py`（run / validate / selftest）、`references/rubric.md`、`templates/result.schema.json`、`examples/mini-case.json` + `mini-result.md`、`SKILL.md`、`README.md`、`SUBMISSION.md`。
- 能力：结构自动探测；并查集去重与预印本/正式版合并；概念抽取与三档相关性；五分量加权；分层标签；确定性平局；冲突升级；待定/复核队列；`output_contract` 自动映射；`validate` 11 项不变量。
