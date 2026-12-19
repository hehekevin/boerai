# 标注与边界处理指南（annotation-guide）

本指南配合 `scripts/screenrank.py` v2.0.0 与 `references/rubric.md` 使用：说明每个标签的判定口径、边界例，以及如何用 `--adjudicate` 做**有界**人工/Agent 改判。所有例子均为**合成示意**（非正式案例数据）。

## 1. 五个标签一句话定义

| 标签 | 含义 | 进入条件（引擎判定顺序见 rubric §3） |
|-|-|-|
| `core_evidence` 核心证据 | 直接回答研究问题、设计达标、时效与来源合格 | 直接相关 且 `score ≥ 0.62` 且设计约束不冲突 |
| `method_reference` 方法参考 | 主题相关但设计/分数不足，或间接相关且命中方法概念 | 直接相关但分不足；要求 RCT 却非 RCT；间接相关且命中方法/设计概念 |
| `background` 背景资料 | 只提供背景、综述（在要求原始研究时）、或一般间接相关 | 要求原始研究/RCT 时的综述；其余间接相关 |
| `uncertain` 待定 | 信息不足、冲突、或落在阈值边界，必须由人决定 | 缺摘要 / 标注冲突 / 元数据冲突 / 边界带 / 无可用标准 / 引擎与标注或排除相反 |
| `exclude` 排除 | 超出范围或与问题无关 | 超时间范围 / 命中排除条件≥60% / 相关性低于间接阈值 |

`duplicate` 不是独立标签，只出现在 `decisions` 中（非规范成员，`duplicate_of` 指向规范记录）。

## 2. 每个标签的边界例（各 3 类）

### 2.1 core_evidence
1. **明确 RCT 且主题完全匹配**：问题=「RCT 中机器学习筛查对诊断准确性的影响」，记录标题含 randomized controlled trial + 筛查 + 目标人群，摘要报告准确率 → 直接相关、设计 1.0、分数过线 → 核心证据。
2. **预印本+正式版并存**：同一研究的 medRxiv 预印本与期刊正式版 → 合并为 1 组，正式版为规范记录；若规范记录满足条件 → 核心证据（预印本在 `decisions` 中保留 `duplicate_of`）。
3. **边界：直接相关但分数差一点（0.60–0.62）**：例如缺 venue 或年份偏旧 → 不升核心，落 `method_reference`（`SCORE_BELOW_CORE`）；若恰好落在阈值 ±0.03 内则走边界带 → `uncertain`。

### 2.2 method_reference
1. **设计不符**：问题要求 RCT，记录是前瞻性队列或回顾性研究 → 直接相关但 `design_fit=0.35`，且带有 RCT 硬约束时显式降为方法参考（`DESIGN_NOT_RCT`）。
2. **分数不足**：直接相关、设计正确，但期刊来源缺失、元数据不全导致 `score < 0.62` → 方法参考。
3. **间接相关 + 方法命中**：主题略偏但摘要用了 randomized / cohort / simulation 等方法词 → 方法参考（`METHOD_REFERENCE`）。

### 2.3 background
1. **综述**：筛选条件要求原始研究/RCT，记录类型为 review/meta-analysis → 降为背景资料（`REVIEW_NOT_ORIGINAL`），即使分数很高也不列核心。
2. **一般间接相关**：只命中 1–2 个通用概念（如「screening」「women」），未命中方法概念 → 背景资料。
3. **边界：综述但要求里没写原始研究**：不触发降级，按分数与相关性正常判 `core_evidence` 或 `method_reference`；若用户把综述视为证据，应补充排除条件或在 `--config` 调整。

### 2.4 uncertain
1. **缺摘要**：只有标题（`FLAG_MISSING_ABSTRACT`，置信度 −0.45）→ 待定；可由 `--adjudicate` 用标题逐字引文改判。
2. **冲突**：输入 `opinions` 中 r1=include、r2=exclude（`FLAG_ANNOTATION_CONFLICT`）→ 不采用多数票，待定并 P1 升级。
3. **边界带**：相关性 0.49 或 0.51（阈值 0.50 ± 0.03）→ 待定（`FLAG_BOUNDARY_BAND`）；元数据冲突、引擎与排除条件相反同理。

### 2.5 exclude
1. **超时间范围**：限定 2018–2025，记录年份 2012 → 排除（`EXCLUDE_OUT_OF_TIME_RANGE`）。
2. **不相关**：相关性 < 0.22 且概念数 > 0（如深度学习图像分类论文用于医学筛查问题）→ 排除（`EXCLUDE_LOW_RELEVANCE`）。
3. **命中排除条件**：排除标准如「animal-only studies」，记录命中 ≥60% 且非直接相关 → 排除（`EXCLUDE_BY_CRITERION`）；若同时直接相关 → 不排除而转待定（`FLAG_ENGINE_VS_EXCLUSION`）。

## 3. 五个合成示例的逐条判定说明

以下 5 条来自 `examples/mini-case.json`（合成自测数据），展示同一案例内的不同走向：

| 记录 | 关键事实 | 判定 | 理由 |
|-|-|-|-|
| `p1` | 正式版 RCT，标题+摘要命中 16/16 概念，2023 年，Lancet Oncology，有 DOI | `core_evidence` | 直接相关、设计 1.0、score 0.98 ≥ 0.62；同组 `p1_pre` 预印本被合并（`preprint_superseded_by_published`） |
| `p2` | RCT 主题契合，但 `opinions=[r1:include, r2:exclude]` | `uncertain` | 标注冲突不采用多数票（`FLAG_ANNOTATION_CONFLICT`），P1 人工复核；分数 0.94 也不能直接判核心 |
| `p3` | AI 乳腺癌筛查队列研究，无 randomized/rct 字样 | `core_evidence` | 纳入标准写明「randomized controlled trial **or original research**」，原始研究可接受 → 直接相关、score 0.70 ≥ 0.62 |
| `p5` | 与 `p4`（缺摘要）标题近重复，保留有摘要的 `p5` 为规范记录 | `core_evidence` | 近重复合并（`near_duplicate_title`）；`p4` 在 `decisions` 中 `duplicate_of=p5`；合并后摘要完整可判 |
| `p8` | 只有标题、无摘要 | `uncertain` | `FLAG_MISSING_ABSTRACT`，置信度降到 0.35；可用 `--adjudicate` 引标题原文改判（≤20% 组） |

另外：`p7`（2012 年，超 2018–2025）→ `exclude`（`EXCLUDE_OUT_OF_TIME_RANGE`）；`p6`（ResNet 图像分类）→ `exclude`（超年份 + `EXCLUDE_LOW_RELEVANCE`）。

## 4. 有界改判（`--adjudicate`）怎么做

仅当输入给出「待定」记录且你能引用**原文逐字片段**时使用；引擎会逐条校验并拒收不合规请求。

1. 先运行 `run`（不带 `--adjudicate`），读 `result.json` 的 `review_queue`。
2. 写 `adjudicate.json`：
```json
{
  "adjudications": [
    {"record_id": "p8", "label": "core_evidence",
     "quote": "mammography screening for breast cancer in women",
     "reviewer": "agent", "reason": "标题明确为筛查主题，补判为直接相关"}
  ]
}
```
3. `run --adjudicate adjudicate.json`。引擎校验：
   - **只能改判当前为 `uncertain` 的记录**（改已决记录 → `REJECT_NOT_BOUNDARY`）；
   - `label` 必须是 `core_evidence / method_reference / background / exclude`（不能改成 uncertain → `REJECT_BAD_LABEL`）；
   - `quote` 长度 ≥ 8 且必须是该记录**标题或摘要的逐字子串**（不逐字 → `REJECT_QUOTE_NOT_VERBATIM`）；
   - 接受条数 ≤ `max(1, floor(0.2 × 组数))`（超出 → `REJECT_QUOTA_EXCEEDED`）。
4. 通过的改判写入排名条目 `adjudication`、`label_source="adjudicated"`、理由码 `AGENT_ADJUDICATED`，并从 `review_queue` 移除；`result.json.adjudications` 与 `changes` 全程留痕；未通过的请求只记录不计入改判数。
5. 改判不改变分数与位次，只改标签与 top-k 资格（改判为 `exclude` 者退出 top-k）。

## 5. 常见误判与纠正

| 误判 | 纠正 |
|-|-|
| 把「直接相关」直接当核心证据 | 核心证据还要求 `score ≥ 0.62` 且设计约束不冲突；否则方法参考 |
| 把预印本当两篇分别排序 | 同 DOI/arXiv/规范化标题/近重复标题合并为一组，正式版优先 |
| 把同作者同年份两篇近标题论文强行合并 | 仅当标题 Jaccard ≥ 0.85 且首作者/年份相容才合并；0.55–0.85 标 `study_family`、不合并、top-k 只取一篇 |
| 把综述当原始证据 | 筛选条件要求原始研究/RCT 时综述降为 `background`（`REVIEW_NOT_ORIGINAL`） |
| 用多数票或「看起来更合理」直接覆盖冲突 | 冲突不自动覆盖，待定 + P1；仅允许合规 `--adjudicate` 有界改判 |
| 容忍静默失败 | 任何异常都输出 `status=partial/error` 的诚实结果并写明 `errors/uncertainty` |
