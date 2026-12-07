---
name: paper2ppt-forge
description: 论文转学术PPT。叙事骨架（问题/方法/证据/结论，主结论与支撑性细节分离）、信息分层（每页唯一主张+要点≤3+可讲述短语+密度控制）、证据保留（图表槽与论文图号一一映射，编号/单位/图注不丢，防张冠李戴）、讲解备注（过渡/强调/追问补充，不重复页面文字）。触发词：论文转PPT、学术汇报、slide spec、讲解备注。
---

# paper2ppt-forge — 论文转学术 PPT

一句话：**一页一个主张，每个图都指得回论文。**

## 适用与边界
- 适用：期刊论文/预印本（含图、表、公式）→ 学术汇报 PPT 的页面规格与讲稿。
- 不适用：从零虚构研究内容；制成品的视觉设计（本 Skill 输出页面规格与文字，落版可用平台 slidep 或 PPT 工具）。
- 严禁：图号/单位/图注张冠李戴；把支撑性细节当主结论；备注抄页面文字。

## 运行环境（Harbor 契约）
输入 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 在 `/skills/weekly-skill`。

## 工作流程

### 步骤 1 · 读论文（1 请求）
提取段落（section/text）、图表清单（figures/tables：id/caption/units/data_available）、公式。

### 步骤 2 · 叙事骨架（0 请求）
```bash
python /skills/weekly-skill/scripts/ppt_engine.py --outline paper.json > /app/output/outline.json
```
按 problem→method→result→conclusion 归并段落；主结论标记 `is_main_conclusion`，支撑细节 `detail_demoted`（降为备注或备用页）。

### 步骤 3 · 页面规格（0 请求，核心产物）
```bash
python /skills/weekly-skill/scripts/ppt_engine.py --slidespec /input/paper.json /app/output/outline.json --out /app/output
```
产出两个文件：
- `slide_spec.json`：每页 `slide_no / role / title / unique_claim / points(≤3) / density_ok / figure_slot / word_budget / notes{transition,emphasis,backup_evidence}`
- `evidence_map.json`：每页图表槽 ↔ 论文图号，`caption_kept` / `units_kept`，未映射页显式列出

### 步骤 4 · 图表槽与重绘判定（0 请求）
```bash
python /skills/weekly-skill/scripts/ppt_engine.py --figures paper.json
```
规则：`data_available=true` → 可重绘；仅位图 → 只引用原图（`redraw_allowed=false`）。编号/单位/图注必须保留。

### 步骤 5 · 备注与讲稿（1-2 请求）
备注三类，且**不得复述页面文字**：过渡（承接上一页）、强调（本页唯一主张的落点）、追问补充（被问到时可给的证据）。长度 ≤ 2 句/类。

### 步骤 6 · 交付自检（0 请求）
- `slide_spec.json` 中 `density_ok=false` 的页数必须为 0（否则拆页或下移要点）
- `evidence_map.json` 的图表引用必须全部能在 paper.json 的 figures 中找到
- 页数与时长匹配（默认 1 页 ≈ 1 分钟；超时优先砍支撑页）
- 组装 `/app/output/result.json`：`{"case_id","status","result":{"slide_spec","evidence_map","outline"},"evidence":[{"slide":n,"figure_ref":"Fig2","source":"paper §Results"}],"uncertainties":[{"page":"缺图注","note":"已标记 missing 未编造"}]}`

## 分层与密度规则
| 层级 | 内容 | 字数预算 |
|-|-|-|
| 页标题 | 该页唯一主张（一句话结论，非"方法介绍"式标签） | ≤20 字 |
| 要点 | ≤3 条，每条可讲述短语 | ≤36 字/条 |
| 图注 | 保留论文原图注关键要素（编号/单位/n/误差线含义） | ≤30 字 |
| 备注 | 过渡/强调/追问补充 | ≤2 句/类 |

超限处置：要点 >3 → 下移备注或拆页；标题 >20 字 → 压缩为结论句。

## 异常处置
| 情形 | 处置 |
|-|-|
| 无图表数据 | 只引用原图（redraw_allowed=false），在 evidence_map 标 reference_only |
| 图注缺失 | 标 missing，不编造 |
| 页数超限 | 主结论优先，支撑页降为备用页（appendix） |
| 段落无法归入四阶段 | 归入 problem 并标注待人工确认 |

## 资源
- scripts/ppt_engine.py（outline / slidespec / figures / density / notes / edit / fit-template，零依赖）
- references/rules.md（分层与密度阈值）
- examples/minimal-example.md（含 4 页 spec 与 evidence_map 样例）

## 预算
64 次模型请求 / 900 秒 / 16384 token。确定性步骤 0 请求。
