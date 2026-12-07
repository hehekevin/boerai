---
name: latex-writing-forge
description: LaTeX 写作与编译：编译错误定位到文件/行号/根因（不只停在第一条），公式符号编号与表格列宽/交叉引用/模板必填项核对，交付可重复构建清单。
---

# latex-writing-forge

## 四问对应
1. **编译得通**：`latex_audit.py --log` 逐条解析错误：undefined_command / 括号数学模式 / 缺文件 / package_error / undefined_ref，每条带 line 与 source_line；needs_rerun 检测（两轮编译语义）。
2. **改得对**：`--bib` 核对 cite↔bibentry 双向闭环；`--tex` 检查 ref↔label 闭环、表格 & 列数与 tabular spec 一致、模板必填项（documentclass/begin/end document/title/author）。
3. **交得可用**：结构清单（章节/图/表/公式/引用数）+ 可重复构建命令（两轮 pdflatex + bibtex + 锁定发行版）。
4. 所有 must_fix 逐条修正后重跑至 0。

## 运行环境（Harbor 契约）
原始输入 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。

## 工作流程
1. 读 `/input/case.json`（tex 源码/日志/模板要求）。
2. `python scripts/latex_audit.py --tex main.tex --log compile.log --bib refs.bib --out /app/output`
3. 按 compile.errors 修源码（保持编号/交叉引用语义）；按 must_fix 修表格/引用/模板项。
4. 交付：latex_report.json + result.json（重复构建清单）。

### 交付
`/app/output/result.json`：case_id、result、evidence、status、uncertainties。

## 资源
scripts：latex_audit.py（零第三方依赖）；references/rules.md；templates/result.schema.json；examples/。

## 预算
64 请求 / 900 秒 / 16384 token；确定性步骤 0 请求。
