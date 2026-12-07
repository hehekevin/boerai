---
name: remove-defensive-forge
description: 去除稿件中的冗余防御性表达：只删/改无信息量的免责空话，保留必要科学限定、阴性结果与忠实翻译；逐段替换稿+核对表。
---

# remove-defensive-forge

## 四问对应
1. **多余防御性表达处理**：defensive_scan 检出 redundant/mixed；只处理冗余部分，mixed 段保留限定只改空话。
2. **必要信息与科学边界**：necessary 项（条件/阴性/不确定性/样本局限/引用）受保护，不得误删。
3. **事实保真**：改后 fidelity_report 数值/条件/否定/强度不得缺失。
4. **交付**：逐段替换稿（段号对应）+ 核对表 + result.json。

## 运行环境（Harbor 契约）
输入：`environment/common/*`、`environment/cases/C0X/input.json`；输出 `/app/output`；Skill 在 `/skills/weekly-skill`。脚本零依赖（.docx 直读）。

## 工作流程
1. `docxkit.extract` + `numbered_units` 定范围。
2. `python scripts/defensive_scan.py --doc case.docx --mode remove --out /app/output`。
3. 按 redundant 清单逐段改写（保留 necessary）；fidelity_report 自检。
4. 输出替换稿+核对表+result.json。

### 交付
`/app/output/result.json`（case_id/result/evidence/status/uncertainties）+ 本题要求的替换稿与核对表。

## 评分对齐（T=0.4R+0.2V+0.4S）
R：任务流程/输出完整、必要信息与边界、表达改善、可核对；V：同输入 A/B 对照改进；S：流程/边界/复用/记录。

## 资源
scripts：defensive_scan.py、docxkit.py；references/rules.md；examples/。

## 预算
64 请求 / 900 秒 / 16384 token。
