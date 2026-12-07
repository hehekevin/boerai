---
name: boundary-switch-forge
description: 边界识别与任务切换：多轮写作对话中识别当前任务边界（哪个段落/哪种动作/是否越界），越界请求明确拒绝或切换，跨轮保持已确认修改。
---

# boundary-switch-forge

## 四问对应
1. **边界识别**：依据编号高亮判定编辑范围（boundary_check）；未编号段落/未要求动作=越界。
2. **任务切换**：用户切换任务（改写→校对→翻译）时，正确加载新规则并保留已确认成果；切换点记录。
3. **越界处置**：越界请求给明确说明与替代（"该段不在编辑范围，可按 X 处理"），不擅自扩大。
4. **交付**：boundary_log[]（轮次|请求|判定|依据）+ 处理结果 + result.json。

## 运行环境（Harbor 契约）
输入：`environment/common/*`、`environment/cases/C0X/input.json`；输出 `/app/output`；Skill 在 `/skills/weekly-skill`。脚本零依赖（.docx 直读）。

## 工作流程
1. `docxkit.extract`；`defensive_scan.py --doc case.docx --mode boundary` 得 in/out scope 清单。
2. 逐轮判定请求动作与目标段是否在范围；越界即拒绝并给出范围依据（unit id 或"未编号段落"）。
3. 任务切换：记录 switch 事件 + 保留前序确认结果（版本号）。
4. 输出 boundary_log + result.json。

### 交付
`/app/output/result.json`（case_id/result/evidence/status/uncertainties）+ 本题要求的替换稿与核对表。

## 评分对齐（T=0.4R+0.2V+0.4S）
R：任务流程/输出完整、必要信息与边界、表达改善、可核对；V：同输入 A/B 对照改进；S：流程/边界/复用/记录。

## 资源
scripts：defensive_scan.py、docxkit.py；references/rules.md；examples/。

## 预算
64 请求 / 900 秒 / 16384 token。
