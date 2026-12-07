---
name: faithful-rewrite-forge
description: 保真改写：把指定句段改得真正更好（重组信息/压缩重复/抽象表态落到具体命题），同时保住原有事实、条件、引文落点、证据关系与论断力度；仅改圈定段落，逐段交付可替换稿+保真核对表。
---

# faithful-rewrite-forge

## 四问对应（保真改写专用）
1. **事实保真**：数值/单位/样本量/对象/条件改写前后逐一核对（docxkit.fidelity_report：numbers/units/conditions/negation 缺失=fail）。
2. **证据保真**：引文落点、证据关系、论断力度不改变（hedges/strength 差异=review）。必要科学限定、阴性结果、忠实翻译原样保留。
3. **表达改善**：冗余防御性表达压缩、抽象表态落到具体命题、句内信息重组（defensive_scan 提供冗余项与替换建议）。
4. **交付**：逐段替换稿（段号对应）+ 保真核对表 + result.json；未编号段落不在范围。

## 运行环境（Harbor 契约）
输入由环境提供：`environment/common/task-instruction.txt`、`environment/common/output-requirements.md`、各固定案例 `environment/cases/C0X/input.json`（含 Word 材料）。输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。脚本零第三方依赖（.docx 用 zipfile+XML 直读）。

## 工作流程
1. 解析 Word：`docxkit.extract` 取段落+高亮；`numbered_units` 取 E01..En 编辑单元。
2. 逐单元分析：`defensive_scan.py --doc case.docx --mode remove` 定位冗余项与建议（必要限定受保护）。
3. 逐段改写（模型）：只在该单元段落内调整；改完用 `docxkit.fidelity_report(原, 改写)` 自检，fail 必改回。
4. 生成保真核对表（每段：原文|改写|数值/条件/引用/强度 对照）+ result.json。

### 交付
- `/app/output/result.json`：case_id、result、evidence、status、uncertainties
- 逐段可替换改写稿 + 保真/核对表（按本题要求）

## 评分对齐（T = 0.4R + 0.2V + 0.4S）
- R：事实与技术含义保真、必要信息与科学边界、表达改善、交付可核对
- V：同输入下与基线 Agent 的对照改进（须留 A/B 运行记录）
- S：流程可复现、边界保护、输入复用、运行记录

## 资源
scripts：defensive_scan.py、docxkit.py；references/rules.md；templates/result.schema.json；examples/。

## 预算
64 请求 / 900 秒 / 16384 token。
