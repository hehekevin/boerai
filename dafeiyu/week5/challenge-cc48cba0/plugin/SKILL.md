---
name: annual-report-ppt
description: 年报→财报PPT。从年度报告PDF提取营收/净利/毛利率/现金流/研发/总资产/EPS（每个数值带页码+原文摘录），逐项回查校验，生成业绩说明会PPT大纲与逐页文字。适用于上市公司年报/半年报→业绩说明会材料；不处理非财务内容推断，不对未披露数据做估算。
---

# annual-report-ppt — 年报转财报PPT

一句话：**每个数字都能翻回年报第几页，PPT 不靠记忆做。**

## 适用与边界
- 适用：上市公司年度报告/半年报 PDF（带文本层）→ 业绩说明会 PPT 大纲与图表数据。
- 不适用：扫描版无文本层 PDF（需先 OCR，本插件只报告失败）；分部数据缺失时的结构推断；对未披露数据的估算。
- 严禁：编造未在年报出现的数值；把"可能""预计"改写为确定事实。

## 标准流程
1. **提取**：`python tools/fin_extract.py extract <年报.pdf> <out/>` → `fin_data.json`（指标/值/单位/期间/页码/excerpt/confidence）。
2. **回查**：`python tools/fin_extract.py verify <fin_data.json> <年报.pdf>` → `verify_report.json`；`unverifiable` 项必须人工确认后才可进入PPT。
3. **成稿**：`python tools/fin_extract.py outline <fin_data.json> <out/>` → `ppt_outline.json` + `slide_text.md`（每页数值带"原文+p.页码"）。
4. **交付**：PPT 大纲 + 图表数据表 + 口径与出处附录；缺指标显式标注"待补"。

## 判定规则
- 数值单位：年报常以"元"披露，展示统一换算为"亿元"（保留原文数值与页码在附录）。
- 同一指标多口径（如"营业收入"vs"营业总收入"）时取年报首页主表口径并记录差异。
- 毛利率/比率类保留原始小数位（如 42.3%），不四舍五入到整数。

## 资源
tools/fin_extract.py、tools/pdfkit.py（纯标准库）；templates/口径表与页面模板；examples/样例。
