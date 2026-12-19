# 最小调用示例输出（示意，非正式案例结果）

> 输入：`examples/mini-case.json`（合成数据，仅用于演示接口；与平台固定案例无关）
> 命令：`python scripts/screenrank.py run --case examples/mini-case.json --out /tmp/demo`

- case_id: `demo-selftest-001`；status: `success`；候选 9 条 → 去重后 7 组；待定/复核 3 条；k=3

| 位次 | 记录 | 标签 | 相关性 | 分数 | 置信度 | 理由码 |
|-|-|-|-|-|-|-|
| 1 | p1 | 核心证据 | 直接相关 0.77 | 0.87 | 0.89 | CORE_THRESHOLD_MET, RELEVANCE_DIRECT, METHOD_CONCEPT_HIT |
| 2 | p2 | 待定 | 直接相关 0.70 | 0.83 | 0.62 | FLAG_ANNOTATION_CONFLICT, RELEVANCE_DIRECT, METHOD_CONCEPT_HIT |
| 3 | p7 | 排除 | 直接相关 0.77 | 0.77 | 0.92 | EXCLUDE_OUT_OF_TIME_RANGE, RELEVANCE_DIRECT, METHOD_CONCEPT_HIT |
| 4 | p5 | 核心证据 | 直接相关 0.54 | 0.65 | 0.89 | CORE_THRESHOLD_MET, RELEVANCE_DIRECT, DUPLICATE_MERGED |
| 5 | p3 | 待定 | 直接相关 0.52 | 0.64 | 0.80 | FLAG_BOUNDARY_BAND, RELEVANCE_DIRECT |
| 6 | p8 | 待定 | 直接相关 0.50 | 0.59 | 0.35 | FLAG_MISSING_ABSTRACT, RELEVANCE_DIRECT |
| 7 | p6 | 排除 | 不相关 0.00 | 0.25 | 0.92 | EXCLUDE_OUT_OF_TIME_RANGE, RELEVANCE_IRRELEVANT |

## 逐条解释（摘录）
- **p1** Machine learning assisted screening mammography: a randomized controlled trial in women aged 50-69 — 核心证据。命中概念[aged, controlled, learning, machine, mammography, randomized, screening, trial, women, 乳腺癌, 女性, 机器学习, 诊断准确, 随机对照]，相关性 0.77（直接相关）；加权分 0.87（相关性0.77/设计1.00/时效1.00/完整1.00/来源1.00）。直接相关且加权分 0.87 ≥ 0.62；直接相关: 命中 14/18 个问题概念；命中方法/设计类概念
  - 证据(abstract): “We conducted a randomized trial of artificial intelligence based screening mammography in 80000 women aged 50-69.”
- **p2** Deep learning mammography screening: a randomized trial of breast cancer detection in women aged 40-70 — 待定。命中概念[aged, controlled, learning, machine, mammography, randomized, screening, trial, women, 乳腺癌, 女性, 诊断准确, 随机对照]，相关性 0.70（直接相关）；加权分 0.83（相关性0.70/设计1.00/时效1.00/完整1.00/来源1.00）。输入标注意见分歧: exclude, include；直接相关: 命中 13/18 个问题概念；命中方法/设计类概念；输入标注: r1=include, r2=exclude
  - 证据(abstract): “In this randomized controlled trial, deep learning improved breast cancer detection and reduced false positives in women aged 40-70 undergoing screening mammography.”
- **p7** Machine learning screening mammography in women aged 40-70: a randomized controlled trial — 排除。命中概念[aged, controlled, learning, machine, mammography, randomized, screening, trial, women, 乳腺癌, 女性, 机器学习, 诊断准确, 随机对照]，相关性 0.77（直接相关）；加权分 0.77（相关性0.77/设计1.00/时效0.00/完整1.00/来源1.00）。年份 2012 超出限定范围 2018-2025；直接相关: 命中 14/18 个问题概念；命中方法/设计类概念
  - 证据(abstract): “A randomized controlled trial of machine learning screening mammography for breast cancer detection in women aged 40-70 showed improved diagnostic accuracy.”
- **p5** Machine learning screening mammography for breast cancer in women aged 40-70 — 核心证据。命中概念[aged, learning, machine, mammography, screening, women, 乳腺癌, 女性, 机器学习, 诊断准确]，相关性 0.54（直接相关）；加权分 0.65（相关性0.54/设计0.35/时效1.00/完整1.00/来源1.00）。直接相关且加权分 0.65 ≥ 0.62；直接相关: 命中 10/18 个问题概念；合并 2 条重复/版本记录
  - 证据(abstract): “Machine learning screening mammography was compared with standard screening for breast cancer detection in women aged 40-70;”

## 合并/冲突（摘录）
- merge: p1 ← p1, p1_pre（依据 same_normalized_title；规则 preprint_superseded_by_published）
- merge: p5 ← p5, p4（依据 near_duplicate_title；规则 duplicate_export_merged）
- conflict: [preprint_version] p1 → merged: 正式发表版为规范记录，预印本标记 duplicate_of
- conflict: [annotation_conflict] p2 → escalated: 输入标注相互冲突，不采用多数票覆盖，直接转人工复核
- conflict: [None] None → None
- conflict: [None] None → None

## 待定队列（摘录）
- [P1] p2 FLAG_ANNOTATION_CONFLICT — 核对分歧标注的判定依据，裁定最终标签
- [P3] p3 FLAG_BOUNDARY_BAND — 复核相关性边界判定（命中概念与阈值）
- [P2] p8 FLAG_MISSING_ABSTRACT — 核对原文/摘要，确认研究对象、方法与人群是否匹配

（完整字段见运行生成的 `result.json` / `ranked.csv` / `report.md`；本文件为示例输出，已标明示意。）
