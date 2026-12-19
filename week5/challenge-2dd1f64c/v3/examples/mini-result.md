# 最小调用示例输出（示意，非正式案例结果）

> 输入：`examples/mini-case.json`（合成数据，仅用于演示接口；与平台固定案例无关）
> 命令：`python scripts/screenrank.py run --case examples/mini-case.json --out /tmp/demo`
> 引擎 v2.0.0；相关性 = PICO 维度权重 × 批内 IDF；含题面 keywords 并入概念（示例未提供 keywords 时仅用问题/标准）

---

# 文献筛选与智能排序 — 筛选报告

- 案例: `demo-selftest-001`
- 状态: **success**
- 引擎: screenrank.py v2.0.0（确定性，权重与阈值可复算）
- 研究问题: 随机对照试验中，机器学习辅助的乳腺癌筛查对 40-70 岁女性诊断准确性的影响
- 时间范围: 2018 → 2025；k = 3

## 1. 筛选口径
- 权重: relevance 0.55 / design_fit 0.15 / time_fit 0.10 / completeness 0.10 / source_quality 0.10
- 公式: 0.55*relevance + 0.15*design_fit + 0.10*time_fit + 0.10*completeness + 0.10*source_quality
- 标签阈值: 直接相关≥0.50，间接相关≥0.22，边界带±0.03，核心证据≥0.62
- 平局规则: score desc -> relevance_score desc -> year desc (missing last) -> group_id asc
- 相关性: PICO 维度权重 {'population': 1.0, 'intervention': 1.0, 'design': 0.9, 'outcome': 0.6, 'general': 0.7}；批内 IDF True（floor 0.50 / ceil 1.50）；公式 relevance = sum(hit_strength(1.0 title / 0.8 abstract) * weight_c) / sum(weight_c); weight_c = pico_weight(dim_c) * idf_norm_c

## 2. 概览
- 候选记录 9 条，去重/合并后 7 组（合并重复/版本 2 条）
- 标签分布: 核心证据 3、待定 2、排除 2
- 待定/复核 2 条，冲突 2 条，重复合并组 2 个
- Top-3（用户会先看的位置）:
  1. Machine learning assisted screening mammography: a randomized controlled trial in women aged 50-69
  2. Deep learning mammography screening: a randomized trial of breast cancer detection in women aged 40-70
  3. Machine learning screening mammography for breast cancer in women aged 40-70

## 3. 排序与逐条依据
| 位次 | 记录 | 标签 | 相关性 | 分数 | 置信 | 理由码 |
|-|-|-|-|-|-|-|
| 1 | p1 | 核心证据 | 直接相关 0.97 | 0.98 | 0.89 | CORE_THRESHOLD_MET,RELEVANCE_DIRECT,METHOD_CONCEPT_HIT,DUPLICATE_MERGED |
| 2 | p2 | 待定 | 直接相关 0.89 | 0.94 | 0.62 | FLAG_ANNOTATION_CONFLICT,RELEVANCE_DIRECT,METHOD_CONCEPT_HIT |
| 3 | p7 | 排除 | 直接相关 0.97 | 0.88 | 0.92 | EXCLUDE_OUT_OF_TIME_RANGE,RELEVANCE_DIRECT,METHOD_CONCEPT_HIT |
| 4 | p5 | 核心证据 | 直接相关 0.65 | 0.71 | 0.89 | CORE_THRESHOLD_MET,RELEVANCE_DIRECT,DUPLICATE_MERGED |
| 5 | p3 | 核心证据 | 直接相关 0.63 | 0.70 | 0.92 | CORE_THRESHOLD_MET,RELEVANCE_DIRECT |
| 6 | p8 | 待定 | 直接相关 0.53 | 0.61 | 0.35 | FLAG_MISSING_ABSTRACT,RELEVANCE_DIRECT |
| 7 | p6 | 排除 | 不相关 0.00 | 0.25 | 0.92 | EXCLUDE_OUT_OF_TIME_RANGE,RELEVANCE_IRRELEVANT |

### 逐条解释摘录
- **p1** Machine learning assisted screening mammography: a randomized controlled trial i — 核心证据。命中概念[aged, controlled, learning, machine, mammography, randomized, screening, trial, women, 乳腺癌, 准确, 女性, 机器学习, 诊断, 诊断准确, 随机对照]，相关性 0.97（直接相关）；加权分 0.98（相关性0.97/设计1.00/时效1.00/完整1.00/来源1.00）。直接相关且加权分 0.98 ≥ 0.62；直接相关: 命中 16/16 个问题概念；命中方法/设计类概念
  - 证据(abstract): “We conducted a randomized trial of artificial intelligence based screening mammography in 80000 women aged 50-69.”
- **p2** Deep learning mammography screening: a randomized trial of breast cancer detecti — 待定。命中概念[aged, controlled, learning, machine, mammography, randomized, screening, trial, women, 乳腺癌, 准确, 女性, 诊断, 诊断准确, 随机对照]，相关性 0.89（直接相关）；加权分 0.94（相关性0.89/设计1.00/时效1.00/完整1.00/来源1.00）。输入标注意见分歧: exclude, include；直接相关: 命中 15/16 个问题概念；命中方法/设计类概念；输入标注: r1=include, r2=exclude
  - 证据(abstract): “In this randomized controlled trial, deep learning improved breast cancer detection and reduced false positives in women aged 40-70 undergoing screening mammography.”
- **p7** Machine learning screening mammography in women aged 40-70: a randomized control — 排除。命中概念[aged, controlled, learning, machine, mammography, randomized, screening, trial, women, 乳腺癌, 准确, 女性, 机器学习, 诊断, 诊断准确, 随机对照]，相关性 0.97（直接相关）；加权分 0.88（相关性0.97/设计1.00/时效0.00/完整1.00/来源1.00）。年份 2012 超出限定范围 2018-2025；直接相关: 命中 16/16 个问题概念；命中方法/设计类概念
  - 证据(abstract): “A randomized controlled trial of machine learning screening mammography for breast cancer detection in women aged 40-70 showed improved diagnostic accuracy.”
- **p5** Machine learning screening mammography for breast cancer in women aged 40-70 — 核心证据。命中概念[aged, learning, machine, mammography, screening, women, 乳腺癌, 准确, 女性, 机器学习, 诊断, 诊断准确]，相关性 0.65（直接相关）；加权分 0.71（相关性0.65/设计0.35/时效1.00/完整1.00/来源1.00）。直接相关且加权分 0.71 ≥ 0.62；直接相关: 命中 12/16 个问题概念；合并 2 条重复/版本记录
  - 证据(abstract): “Machine learning screening mammography was compared with standard screening for breast cancer detection in women aged 40-70;”
- **p3** Breast cancer screening with artificial intelligence: a cohort study in women ag — 核心证据。命中概念[aged, learning, machine, mammography, screening, women, 乳腺癌, 准确, 女性, 机器学习, 诊断, 诊断准确]，相关性 0.63（直接相关）；加权分 0.70（相关性0.63/设计0.35/时效1.00/完整1.00/来源1.00）。直接相关且加权分 0.70 ≥ 0.62；直接相关: 命中 12/16 个问题概念
  - 证据(abstract): “We report a retrospective cohort study of machine learning based mammography screening in women aged 40-70.”
- **p8** Machine learning mammography screening for breast cancer in women aged 40-70 — 待定。命中概念[aged, learning, machine, mammography, screening, women, 乳腺癌, 女性, 机器学习]，相关性 0.53（直接相关）；加权分 0.61（相关性0.53/设计0.35/时效1.00/完整0.75/来源0.85）。缺少摘要，仅凭标题无法判定相关性，转人工复核；直接相关: 命中 9/16 个问题概念
  - 证据(title): “Machine learning mammography screening for breast cancer in women aged 40-70”
- **p6** Deep residual networks for image classification — 排除。命中概念[无]，相关性 0.00（不相关）；加权分 0.25（相关性0.00/设计0.35/时效0.00/完整1.00/来源1.00）。年份 2015 超出限定范围 2018-2025；不相关: 命中 0/16 个问题概念
  - 证据(title): “Deep residual networks for image classification”

## 4. 冲突与版本合并
- [preprint_version] p1: {'members': ['p1', 'p1_pre'], 'rule': 'published supersedes preprint; 预印本保留在 decisions 中可追溯'} → merged: 正式发表版为规范记录，预印本标记 duplicate_of
- [annotation_conflict] p2: {'opinions': [{'reviewer': 'r1', 'label': 'include', 'class': 'include'}, {'reviewer': 'r2', 'label': 'exclude', 'class': 'exclude'}], 'engine_label': 'uncertain'} → escalated: 输入标注相互冲突，不采用多数票覆盖，直接转人工复核
- [merge] p1 ← p1, p1_pre（依据: same_normalized_title；规则: preprint_superseded_by_published）
- [merge] p5 ← p5, p4（依据: near_duplicate_title；规则: duplicate_export_merged）

## 5. 待人工复核队列
- [P1] p2 Deep learning mammography screening: a randomized trial of b — FLAG_ANNOTATION_CONFLICT（待核对: 核对分歧标注的判定依据，裁定最终标签）
- [P2] p8 Machine learning mammography screening for breast cancer in  — FLAG_MISSING_ABSTRACT（待核对: 核对原文/摘要，确认研究对象、方法与人群是否匹配）

## 6. 不确定性与局限
- 低置信/待定，需人工复核（见 review_queue）
- 低置信/待定，需人工复核（见 review_queue）
- 2 条记录缺少摘要（见 FLAG_MISSING_ABSTRACT）

## 7. 覆盖性
- 输入 9 条 → decisions 9 条，全部条目可追溯（含重复记录标注 duplicate_of）。
- 复算: 相同 case.json 运行 `screenrank.py run` 必得相同排序与分数。
