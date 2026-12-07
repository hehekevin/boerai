---
name: context-judge-forge
description: 语境判别：判断指定 AI 式特征在当前语境是否构成编辑问题（二元判断），给出语境功能与依据，守住编辑边界；不是见词就删。
---

# context-judge-forge

## 四问对应（语境判别专用）
1. **二元判断正确性**：每个标记段落判"是/否构成编辑问题"，依据该词在语境中的功能（信息性 vs 空转）。
2. **语境功能与依据**：引用具体上下文说明判断理由（不是套用词表）；必要科学限定出现时不判为问题。
3. **编辑边界与保护**：只处理高亮/编号段；非目标段落不碰；保护阴性结果与忠实翻译。
4. **结构化交付**：judgments[]（unit|verdict|function|evidence）+ result.json。

## 运行环境（Harbor 契约）
输入由环境提供：`environment/common/task-instruction.txt`、`environment/common/output-requirements.md`、各固定案例 `environment/cases/C0X/input.json`（含 Word 材料）。输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。脚本零第三方依赖（.docx 用 zipfile+XML 直读）。

## 工作流程
1. `docxkit.extract` 解析；`defensive_scan.py --doc case.docx --mode boundary` 得范围与候选。
2. 对每个候选段：读上下文 → 判 verdict（is_problem / not_problem）→ 写 function（信息功能）与 evidence（引原文）。
3. 输出 judgments 表 + result.json（unable_to_judge 明确列出）。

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
