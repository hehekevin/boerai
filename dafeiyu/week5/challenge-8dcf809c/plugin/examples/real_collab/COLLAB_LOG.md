# 真实协作记录（财报图表核对 · 道氏技术 2025 年报）

## 背景
业绩说明会 PPT 的 3 张核心图（营收净利趋势 / 毛利率 / 经营现金流）由编写者（本人）从 2025 年年度报告（237 页）提取数据并作图；核对环节交给合作分析师。

## 编写者已完成（可复现）
```bash
python tools/fig_card.py create examples/real_collab/figs.json examples/real_collab/
python tools/fig_card.py verify examples/real_collab/cards.json daoshi_2025.pdf
```
- 3 张图卡：每张带数据值 + 年报页码 + 原文摘录 + 图上主张
- 自动回查：**4/4 数值可在年报找到**（revenue/net_profit p.7、毛利率 p.30、现金流 p.120）
- 其中 F2（毛利率）为表格式数据，卡片中已标注"第3列为毛利率，列对齐需审核者确认"

## 合作者待填（30 秒即可完成，用于真实协作证据）
审核者打开 `reviews_template.csv`，逐图填 verdict 与批注：
```
fig_id,verdict,comment
F1,, 
F2,,
F3,,
```
- verdict 三档：`pass`（数据与出处一致）/ `question`（口径或图注存疑）/ `reject`（数值或出处错误）
- 填完执行：`python tools/fig_card.py merge cards.json reviews.csv .` → 只看 question/reject 的图讨论

> 说明：本目录已具备"编写者出卡 + 自动回查"的完整记录；「实际协作」证据需合作者本人填写 reviews.csv（哪怕只核 2 张图）后一并保留，届时本文件补记对方结论与修订。
