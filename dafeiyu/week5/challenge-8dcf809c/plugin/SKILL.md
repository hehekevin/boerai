---
name: figure-reconcile
description: 财报图表核对交接。编写者为每张图建立核对卡（数据值+年报页码+原文摘录+主张），审核者逐图给出 pass/question/reject 与批注，合并后只列分歧供讨论；支持自动回查数值是否在年报可找到。适用于两人（或多人）分头做财报PPT与审核的交接场景。
---

# figure-reconcile — 财报图表核对

一句话：**每张图都带着"数据从年报哪一页来"的凭据交给对方，讨论只看分歧。**

## 协作模型（文件交接，无需同时在线）
| 角色 | 做什么 | 产物 |
|-|-|-|
| 编写者（做PPT） | 逐图建核对卡：数据值/单位/年报页码/excerpt/图上的主张 | `cards.json` + `reviews_template.csv` |
| 审核者（核对） | 逐图填 verdict：pass / question / reject + 批注 | `reviews.csv` |
| 双方 | 合并 → 只看 question/reject 的图讨论 | `merge_report.json` |

## 流程
1. 编写者：`python tools/fig_card.py create figures.json out/`
2. 审核者：在 `reviews_template.csv` 填 verdict/comment → `python tools/fig_card.py review out/cards.json reviews.csv`
3. 自动辅助：`python tools/fig_card.py verify out/cards.json 年报.pdf`（数值能否回查到）
4. 合并讨论：`python tools/fig_card.py merge out/cards.json reviews.csv out/` → `merge_report.json`
5. 修订：编写者按 disagree 项改图并更新 cards.json（记录修订版本）

## 判定规则
- verdict 三档：pass（数据与出处一致）/ question（口径或图注存疑）/ reject（数值或出处错误）
- 只讨论 question/reject；pass 不重复过目
- 自动回查仅作辅助证据，口径仍由审核者判断（如毛利率是否含运费）

## 资源
tools/fig_card.py、tools/pdfkit.py；templates/核对卡模板；examples/两人交接样例。
