# 科研协作插件：财报图表核对交接（dsh-figure-reconcile）

## 一、真实协作困难（为什么做这个）
**协作者**：我（编写者，做业绩说明会 PPT 的图表与文案） ↔ 审核同事/合作分析师（核对每个数字与口径）。
**配合环节出问题的地方**：
1. 我做图的数从年报来，他核时要重新翻年报找"这个 123.46 亿元在哪一页"；
2. 口径差异（毛利率是否含运费、是否并表）靠口头说，容易误解；
3. 来回发截图描述"你说的是哪张图"，一轮核对大量时间耗在定位上。

**对研究的影响**：核对成本高导致"少核"甚至"不核"，一旦图上的数与正文/年报不一致，现场被问就会失分。

## 二、开发理由
- 把协作产物做成**结构化交接单**（每图带数据值+页码+原文摘录+主张），对方不需要重翻年报就能定位；
- 用**文件交接**模式（cards.json 出、reviews.csv 回），不需要两人同时在线、不需要共享服务；
- 合并后**只列分歧**（pass 不重复过目），把讨论聚焦到 question/reject 的图。

## 三、插件解决问题的能力
**新增能力**：
- `fig_card_create`（编写者）：为每张图建核对卡（fig_id/title/slide/数据值/单位/年报页码/excerpt/claims/图文件路径）。
- `fig_card_review`（审核者）：把 reviews.csv 的 verdict（pass/question/reject）+ 批注写回核对卡。
- `fig_card_merge`：合并双方记录 → agree / disagree / pending 清单（只列分歧）。
- `fig_card_verify`：自动回查每个数值能否在年报 PDF 找到（辅助审核者，不替代口径判断）。

**结果可靠**：
- 样例实测：2 张图 → create 2 卡；审核填 1 pass + 1 question → merge 得 agree=1/disagree=1/pending=0；verify 2/2 found。
- 两人交接全程无截图、无口头描述位置：分歧项直接带着"图号+批注+原文出处"。
- 换一份适用年报仍可走通（卡片结构不含任何样例硬编码）。

## 四、真实使用与科研收益
**实际协作证据（须补充）**：
- 至少一位**实际合作者**用该插件完成"审核"这一步：请把对方填写的 `reviews.csv`、批注（可脱敏）、双方共同修订的 `merge_report.json` 放入 `examples/real_collab/`；
- 或提供对方使用时的截图/修订记录（可脱敏）。
> 说明：按题面要求，若协作全由作者模拟，「真实使用与科研收益」为 0；本节必须由真实合作者的使用痕迹支撑。

**实际改善（对照原协作）**：
| 对照 | 原做法 | 插件做法 |
|-|-|-|
| 定位一张图的数据出处 | 发截图+描述，多轮往返 | 卡片自带 p.页码+原文摘录 |
| 核对范围 | 逐图逐数口头过 | 只讨论 question/reject |
| 修订留痕 | 聊天记录 | cards.json 修订版本 + merge_report |
| 换人接手 | 需要重新解释 | 读 cards.json 即可继续 |

## 五、包内文件
- `package.json` / `cordis.patch.yml` / `index.js`（DSH 组合包，npm pack → `dsh-figure-reconcile-0.1.0.tgz`）
- `SKILL.md`、`README.md`（安装/两人使用步骤）
- `tools/fig_card.py`、`tools/pdfkit.py`（纯标准库）
- `templates/checklist.md`（编写者自查清单）
- `examples/sample_annual.pdf`、`examples/figs.json`（样例图清单）

## 六、限制
- 自动回查只判断"数值能否在 PDF 找到"，口径正确性仍由审核者判断。
- 卡片与 CSV 为文本格式，敏感年报仅在本机处理，不上传。
- 不支持多人实时协同（设计为先后/异步交接，适配合规要求）。
