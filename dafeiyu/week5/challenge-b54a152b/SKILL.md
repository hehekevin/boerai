---
name: drafting-prevent-forge
description: 讨论起草中的冗余防御性表达预防：从研究记录起草讨论段时，避免生成无信息量的免责/空话，同时保留必要科学限定与阴性结果。
---

# drafting-prevent-forge

## 四问对应（起草预防专用）
1. **预防而非事后删**：起草时即按规则生成（禁止"具有重要意义/值得深入探索/前景广阔"类空转句），而非写完再删。
2. **必要信息与科学边界**：阴性结果、条件限定、样本局限必须写且写具体（不写成套话）。
3. **事实保真**：数值/条件来自研究记录；起草后用 fidelity_report 自检。
4. **交付**：讨论稿 + 预防规则执行记录 + result.json。

## 运行环境（Harbor 契约）
输入由环境提供：`environment/common/task-instruction.txt`、`environment/common/output-requirements.md`、各固定案例 `environment/cases/C0X/input.json`（含 Word 材料）。输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。脚本零第三方依赖（.docx 用 zipfile+XML 直读）。

## 工作流程
1. 读研究记录（/input/case.json 的 materials）。
2. 起草规则：每段承担明确主张；空转表达黑名单（defensive_scan 的 REDUNDANT_PATTERNS）不入稿；必要限定强写具体。
3. 起草后 `defensive_scan.py --mode prevent` 复核：redundant=0 且 necessary 项齐备。
4. 交付讨论稿 + 规则执行记录 + result.json。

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
