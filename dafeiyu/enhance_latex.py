#!/usr/bin/env python3
"""增强 product-arena-07（LaTeX）：重写 SKILL + 错误目录 + 自测。"""
import json
import os
import subprocess
import sys
import tempfile

D = 'dafeiyu/week5/product-arena-07-865de7e4'

SKILL = '''---
name: latex-writing-forge
description: LaTeX 写作与编译。编译错误定位到文件/行号/根因（undefined command/括号数学模式/缺文件/缺包/未定义引用，逐条给修法）、公式符号编号与表格列宽/交叉引用/参考文献双向闭环/模板必填项核对、两轮编译与可重复构建清单。触发词：LaTeX 编译、tex 报错、bib 引用、模板适配。
---

# latex-writing-forge — LaTeX 写作与编译

一句话：**每个报错指到行，每个引用闭环，两轮编译可复现。**

## 适用与边界
- 适用：.tex 源码 + .bib + 编译日志；模板适配与投稿格式核对。
- 不适用：替代 TeX 引擎编译（本 Skill 做静态审计与日志解析，不内嵌 TeX）；排版美学设计。
- 严禁：跳过错误只报第一条；虚构"已验证编译通过"（未实际编译必须声明 no_log）。

## 运行环境（Harbor 契约）
输入 `/input/case.json`（tex/bib/log/模板要求）；输出 `/app/output`；Skill 在 `/skills/weekly-skill`。

## 工作流程
1. **日志解析（0 请求）**
   ```bash
   python /skills/weekly-skill/scripts/latex_audit.py --tex main.tex --log compile.log --bib refs.bib --out /app/output
   ```
   输出 `latex_report.json`：`compile.errors[]` 每条含 `cause / line / source_line / fix`；`needs_rerun`。
2. **源码审计（0 请求）**
   - `ref` 与 `label` 双向闭环（ref 无 label = must_fix）
   - `cite` 与 bib 条目闭环（cite 无条目 = must_fix；条目未被引 = warning）
   - 表格 `&` 列数与 `tabular` spec 列数一致（multicolumn/multirow 豁免）
   - 模板必填项：documentclass / begin{document} / end{document} / title / author
3. **修源码（1-2 请求）**：按 `must_fix` 修；保持编号与交叉引用语义不变（不得为通过编译删掉公式/表格）。
4. **两轮编译清单**：`latex_report.json.repeatable_build` 给出 `pdflatex -> bibtex -> pdflatex -> pdflatex`，并声明 TeX Live 版本锁定与 bib 随源码交付。
5. **交付**：`result.json` 五字段 + 错误修复记录（每条：原错误 -> 根因 -> 修法 -> 是否已修）。

## 常见错误对照（Top 10）
| 报错 | 根因 | 修法 |
|-|-|-|
| Undefined control sequence | 命令拼写错 / 缺宏包 | 补 usepackage 或改名 |
| Missing $ inserted | 数学符号未在数学模式 | 用 $...$ 或 text{} |
| File 'x.sty' not found | 缺包/路径错 | 安装宏包或改相对路径 |
| Missing } inserted | 花括号不配对 | 定位该行附近配对 |
| Reference 'x' undefined | 未 label 或未二次编译 | 补 label + 两轮编译 |
| Citation 'x' undefined | bib 无该 key | 补 bib 条目 |
| Overfull hbox | 行超宽 | 加 allowbreak 或调列宽 |
| Package xyz Error | 包内约束（字体/字号） | 按包文档调整参数 |
| Illegal unit of measure | 长度缺单位 | 补 pt/cm |
| Extra alignment tab | 表格 & 多于列定义 | 改 tabular spec 或删多余 & |

## 交付清单（自检）
- [ ] 所有 must_fix 为 0
- [ ] 公式/表格数量与修改前一致（未为编译通过而删内容）
- [ ] `repeatable_build` 命令链完整
- [ ] 若未提供日志：`compile.verdict = "no_log"` 并在 uncertainties 声明"未实际编译"

## 资源
- `scripts/latex_audit.py`（日志解析 + 源码审计，零依赖）
- `references/rules.md`、`examples/error-catalog.md`
- `templates/result.schema.json`

## 预算
64 次模型请求 / 900 秒 / 16384 token。
'''

CATALOG = '''# 编译错误→修法样例（error-catalog.md）

## 日志片段
```
! Undefined control sequence.
l.5 \\foo
! LaTeX Error: File nonexist.sty not found.
LaTeX Warning: Reference sec:nonexist on page 1 undefined
Rerun to get cross-references right.
```

## latex_audit 输出（节选）
```json
{"compile":{"verdict":"compile_fail","needs_rerun":true,"errors":[
  {"cause":"undefined_command","line":5,"source_line":"\\\\foo","fix":"补 usepackage 或修正命令名"},
  {"cause":"missing_file","fix":"补文件或修正路径"},
  {"cause":"undefined_ref","key":"sec:nonexist","fix":"补 label 或修正 key；需两轮编译"}]}}
```

## 源码审计（同一次运行）
```json
{"audit_issues":[
  {"type":"ref_without_label","key":"sec:nonexist","action":"补 label"},
  {"type":"cite_without_bibentry","key":"missing","action":"补 bib 条目或修正 key"},
  {"type":"table_column_mismatch","table":1,"row":1,"expected_cols":2,"got":3}],
 "structure":{"n_sections":1,"n_tables":1}}
```

## 修法顺序
1. 先修 undefined command / missing file（否则后续错误是连锁）
2. 再修表格列数 / 括号配对
3. 最后补 label/bib 并跑两轮编译
'''

if __name__ == '__main__':
    open(os.path.join(D, 'SKILL.md'), 'w', encoding='utf-8').write(SKILL)
    os.makedirs(os.path.join(D, 'examples'), exist_ok=True)
    open(os.path.join(D, 'examples', 'error-catalog.md'), 'w', encoding='utf-8').write(CATALOG)

    tmp = tempfile.mkdtemp()
    tex = os.path.join(tmp, 'main.tex')
    with open(tex, 'w', encoding='utf-8') as f:
        f.write('\\documentclass{article}\n\\title{Demo}\n\\begin{document}\n'
                '\\section{Intro}\\label{sec:intro}\n'
                'We cite \\cite{missing} and refer to \\ref{sec:nonexist}.\n'
                '\\begin{tabular}{ll}\na & b & c \\\\\n\\end{tabular}\n'
                '\\end{document}\n')
    log = os.path.join(tmp, 'log.txt')
    with open(log, 'w', encoding='utf-8') as f:
        f.write('! Undefined control sequence.\nl.5 \\\\foo\n'
                'LaTeX Warning: Reference sec:nonexist on page 1 undefined\n'
                'Rerun to get cross-references right.\n')
    r = subprocess.run([sys.executable, f'{D}/scripts/latex_audit.py',
                        '--tex', tex, '--log', log, '--out', tmp],
                       capture_output=True, text=True, encoding='utf-8')
    print('audit:', (r.stdout or '').strip() or (r.stderr or '')[-200:])
    rep = json.load(open(os.path.join(tmp, 'latex_report.json'), encoding='utf-8'))
    print('errors:', [(e.get('cause'), e.get('line')) for e in rep['compile']['errors']])
    print('must_fix:', [(i.get('type'), i.get('key') or i.get('table')) for i in rep['must_fix']])
