---
name: trend-analysis-forge
description: 研究前沿与趋势分析。时间趋势（年度产出量/CAGR/主题占比，区分离散波动与真实拐点，数据口径影响显式声明）、主题演化（首现/末现年、别名合并、术语漂移、阶段划分依据）、代表性工作（被引45%+时间覆盖30%+首创25% 加权，覆盖各年份，避免只按总被引漏长尾首创）。触发词：研究趋势、前沿分析、主题演化、拐点判定、代表性文献。
---

# trend-analysis-forge — 研究前沿与趋势分析

一句话：**统计带口径、拐点有判据、代表工作覆盖年份。**

## 适用与边界
- 适用：文献集合（年份/主题/被引/类型字段）的趋势、演化、代表作分析。
- 不适用：无年份或主题标注的集合（无法统计）；对单篇论文的质评。
- 严禁：把"离散波动"说成"拐点"；只按总被引排序挑选代表作；混口径（预印本+见刊）不声明。

## 运行环境（Harbor 契约）
执行时原始输入 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`。Skill 安装在 `/skills/weekly-skill`。

## 工作流程（确定性优先）

### 步骤 1 · 盘点（1 次模型请求）
读取 case.json：文献集合字段（year/topics/citations/type/venue）、分析要求、口径约束。

### 步骤 2 · 时间趋势（0 请求）
```bash
python /skills/weekly-skill/scripts/trend_engine.py --timeline papers.json --windows 3 --out /app/output
```
产出：年度计数、CAGR（公式：`(末年/首年)^(1/年数)-1`，并标注"首年基数小时不稳定"）、等分时间窗、各主题占比与 rising/stable/declining 判定（late > early×1.2 = rising）、**口径影响声明**（预印本比见刊早 6-18 个月，混口径会人为提前拐点）。

### 步骤 3 · 拐点判定（0 请求）
```bash
python /skills/weekly-skill/scripts/trend_engine.py --changepoint series.json --out /app/output
```
判据（两条同时满足才判"真实拐点"）：①二分段最小二乘残差改善 ≥ 35%；②前后斜率差 ≥ 1.2×差分标准差 或 斜率比值 ≥ 2。
未达阈值 → 输出"疑似波动，不判为拐点"并写入 uncertainties，**只描述趋势**。

### 步骤 4 · 主题演化（0 请求）
```bash
python /skills/weekly-skill/scripts/trend_engine.py --terms terms.json --out /app/output
```
产出：术语首现/末现年、活跃/衰退判定（末现年 ≥ 全集最大年-2 为活跃）、别名合并映射（保留两者出处）、漂移候选（同名异义需人工确认）、阶段划分（首现年份 5 年窗聚类，依据写入 phase_basis）。

### 步骤 5 · 代表性工作（0 请求）
```bash
python /skills/weekly-skill/scripts/trend_engine.py --representatives papers.json --out /app/output
```
加权：被引标准化 45% + 时间覆盖 30% + 首创标记 25%（标题含 first/首次/提出/introduce/propose）。
输出 coverage.per_year 证明覆盖各年份；未入选不删除。

### 步骤 6 · 成文与交付（1-3 请求）
写 `/app/output/trend-analysis-forge.md`，每节结论必须引用 trend_report.json 中的具体数值与判据。
组装 `/app/output/result.json`：
```json
{"case_id":"<from case.json>","status":"success|partial|failed","status_reason":"",
 "result":{"report":"trend-analysis-forge.md","data":"trend_report.json",
           "headline":{"range":[],"cagr":null,"changepoint":{},"top_n":[]}},
 "evidence":[{"metric":"...","value":"...","source":"step 2/3/4/5, 判据/阈值"}],
 "uncertainties":[{"item":"未识别稳健拐点时只报趋势","basis":"判据未达阈值"}]}
```
自检：`result.json` 含 case_id/status/result/evidence/uncertainties 五字段；trend_report.json 中的每个数字都能在正文找到对应表述。

## 异常处置
| 情形 | 处置 |
|-|-|
| 年份缺失/年份跨度 <4 | 不判拐点，只报趋势并声明 |
| 混口径（预印本+见刊） | 分口径复算 + 结论声明 |
| 术语同名异义 | 别名合并但保留双出处，列 drift_candidates |
| 代表作只靠总被引 | 禁用；必须用加权并给 coverage |

## 资源
- scripts/trend_engine.py（时间趋势/拐点/演化/代表作，零依赖）
- references/rules.md（判据与阈值）
- templates/result.schema.json
- examples/minimal-example.md（含真拐点与噪声序列两组对照）

## 预算
64 次模型请求 / 900 秒 / 16384 token。确定性步骤 0 请求。
