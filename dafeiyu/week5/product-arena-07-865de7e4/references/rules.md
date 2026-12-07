# 规则

## 四问对应
1. **编译得通**：`latex_audit.py --log` 逐条解析错误：undefined_command / 括号数学模式 / 缺文件 / package_error / undefined_ref，每条带 line 与 source_line；needs_rerun 检测（两轮编译语义）。
2. **改得对**：`--bib` 核对 cite↔bibentry 双向闭环；`--tex` 检查 ref↔label 闭环、表格 & 列数与 tabular spec 一致、模板必填项（documentclass/begin/end document/title/author）。
3. **交得可用**：结构清单（章节/图/表/公式/引用数）+ 可重复构建命令（两轮 pdflatex + bibtex + 锁定发行版）。
4. 所有 must_fix 逐条修正后重跑至 0。

## 异常处置
一切缺失/冲突显式登记。

## 维护
v1.0（2026-12）· dafeiyu
