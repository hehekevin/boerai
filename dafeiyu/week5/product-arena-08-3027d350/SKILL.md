---
name: pdf-structure-forge
description: 科研 PDF 结构解析：正文/图注/脚注/参考文献逐字提取，双栏按版面重排，章节层级识别，页眉页脚剔除，公式特殊字符保真并计数不可解码字符。
---

# pdf-structure-forge

## 四问对应
1. **提得全**：pdfkit 逐行提取（Tj/TJ/位置）；页眉页脚/页码/版权行识别后从正文剔除并计数。
2. **排得对**：`--two-column` 按 x 中线分栏重排（左栏完整→右栏），输出保持阅读顺序。
3. **结构准**：标题模式识别（Abstract/引言/Methods…/References），图注/表注分类，参考文献起点定位。
4. **保真**：公式与特殊字符原样保留；不可解码字符计数并列入 uncertainties。

## 运行环境（Harbor 契约）
原始输入 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。

## 工作流程
1. 读 `/input/case.json`（PDF 路径、栏数）。
2. `python scripts/pdf_struct.py --pdf paper.pdf --two-column --out /app/output`
3. 核对 pdf_structure.json（headings/captions/references_start/fidelity）；parsed_text.txt 逐字对照原文抽查。
4. result.json：页数/标题数/图注数/剔除页眉页脚数。

### 交付
`/app/output/result.json`：case_id、result、evidence、status、uncertainties。

## 资源
scripts：pdf_struct.py, pdfkit.py（零第三方依赖）；references/rules.md；templates/result.schema.json；examples/。

## 预算
64 请求 / 900 秒 / 16384 token；确定性步骤 0 请求。
