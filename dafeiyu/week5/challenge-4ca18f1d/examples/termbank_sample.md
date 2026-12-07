# 术语库实物样例（20 条，含证据与状态分布）

来源：材料/电化学领域年报与技术文献（示例摘录，正式案例由平台提供）

| term_zh | term_en | domain | type | 证据 | status |
|-|-|-|-|-|-|
| 营业收入 | operating revenue | finance | noun | 年报 p.7「营业收入（元） 8,156,205,302.76」 | new |
| 归母净利润 | net profit attributable to shareholders | finance | noun | 年报 p.7「归属于上市公司股东的净利润 506,848,028.78」 | new |
| 毛利率 | gross margin | finance | noun | 年报 p.30「制造业 … 22.61%」 | new |
| 经营活动现金流净额 | net cash flow from operating activities | finance | noun | 年报 p.120 | new |
| 研发投入 | R&D investment | finance | noun | 年报 p.35「研发费用 218,788,883.25」 | new |
| 三元前驱体 | ternary precursor | materials | noun | 年报 p.13 | new |
| 正极材料 | cathode material | materials | noun | 年报 p.13 | new |
| 钴 | cobalt | materials | noun | 年报 p.13 | existing（沿用既有词库） |
| 陶瓷材料 | ceramic material | materials | noun | 年报 p.30 | new |
| 锂电 | lithium battery | electrochemistry | abbr | 年报 p.13 | new（补证：缩写展开） |
| 循环性能 | cycling performance | electrochemistry | noun | 技术文献 §3 | new |
| 库仑效率 | coulombic efficiency | electrochemistry | noun | 技术文献 §3 | new |
| 比容量 | specific capacity | electrochemistry | noun | 技术文献 §2 | new |
| 充放电工步 | charge–discharge step | electrochemistry | noun | 技术文献 §2 | new |
| 晶格 | crystal lattice | materials | noun | 待补（未在材料中找到） | **pending** |
| 钝化层 | passivation layer | materials | noun | 待补 | **pending** |
| 带隙 | band gap | materials | noun | 文献「band gap of 3.2 eV」 | updated（既有+补证） |
| 钙钛矿 | perovskite | materials | noun | 待补 | **pending** |
| 干法电极 | dry-process electrode | electrochemistry | noun | 技术文献 §4 | new |
| 单晶 | single crystal | materials | noun | 年报 p.13 | new |

## 统计
n_total=20 / existing=1 / new=16 / updated=1 / pending=3

## conflicts 示例
```json
[{"term_en":"specific capacity","existing_zh":"比容量","new_zh":"比电容","action":"同义合并或选一为主译名，另一为别名"}]
```

## 校验输出（--validate）
```json
{"ok":true,"errors":[],"warnings":[],"checks":["evidence_complete","stats_consistent","conflicts_actionable"]}
```
