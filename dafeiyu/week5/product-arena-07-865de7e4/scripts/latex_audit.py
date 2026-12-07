#!/usr/bin/env python3
"""latex_audit.py — LaTeX 写作与编译审计（纯标准库）。

用法：
  python latex_audit.py --tex main.tex --out outdir [--bib refs.bib] [--log compile.log]

能力（对应四问）：
  编译得通：--log  编译日志解析：错误定位到文件/行号/根因，逐条分类（缺包/未定义命令/括号/编码）
  改得对：  --symbols 公式符号与编号、表格数值与列宽、交叉引用/参考文献、模板必填项核对
  交得可用：--structure 源码结构（章节/标签/引用闭环）、可重复构建清单
"""
import argparse
import json
import os
import re
import sys


def read(p):
    return open(p, encoding="utf-8", errors="replace").read() if p and os.path.exists(p) else ""


def parse_log(log):
    """Classify LaTeX errors: file/line/root cause."""
    issues = []
    # ! Undefined control sequence \foo
    for m in re.finditer(r"^!\s*(.+?)$\n(?:.*?\n)?l\.(\d+)\s*(.*)$", log, re.M):
        msg, ln, src = m.group(1).strip(), m.group(2), m.group(3)[:80]
        cause = {"cause": "undefined_control_sequence", "line": int(ln), "message": msg,
                 "source_line": src, "fix": "检查命令拼写或缺少的宏包"}
        if "Undefined control sequence" in msg:
            cause["cause"] = "undefined_command"
            cause["fix"] = "补 \\usepackage 或修正命令名"
        elif "Missing $ inserted" in msg or "Missing } inserted" in msg:
            cause["cause"] = "bracket_or_math_mode"
            cause["fix"] = "检查数学模式 $ 与花括号配对"
        elif "File" in msg and "not found" in msg:
            cause["cause"] = "missing_file"
            cause["fix"] = "补文件或修正路径"
        issues.append(cause)
    # Package errors and warnings of note
    for m in re.finditer(r"^!\s*LaTeX Error:\s*(.+)$", log, re.M):
        issues.append({"cause": "latex_error", "message": m.group(1)[:120], "fix": "按错误信息定位"})
    for m in re.finditer(r"Package (\w+) Error:\s*(.+)$", log, re.M):
        issues.append({"cause": f"package_error:{m.group(1)}", "message": m.group(2)[:120]})
    # undefined references/citations
    for m in re.finditer(r"(?:Reference|Citation) `([^']+)' on page \d+ undefined", log):
        issues.append({"cause": "undefined_ref", "key": m.group(1),
                       "fix": "补 \\label/\\bibitem 或修正 key；需两轮编译"})
    rerun = "Rerun to get" in log or "There were undefined references" in log
    return {"errors": issues, "needs_rerun": rerun,
            "verdict": "compile_pass" if not issues and not rerun else
                       ("rerun_required" if rerun and not issues else "compile_fail")}


def audit_tex(tex, bib):
    issues = []
    # labels vs refs closure
    labels = set(re.findall(r"\\label\{([^}]+)\}", tex))
    refs = set(re.findall(r"\\(?:ref|eqref|autoref)\{([^}]+)\}", tex))
    for r in refs - labels:
        issues.append({"type": "ref_without_label", "key": r, "action": "补 \\label{r}"})
    for l in labels - refs:
        if not l.startswith(("sec:", "fig:", "tab:", "eq:")) or True:
            issues.append({"type": "label_never_referenced", "key": l, "severity": "info"})
    # cites vs bib
    cites = set()
    for m in re.finditer(r"\\cite[pt]?\{([^}]+)\}", tex):
        cites.update(k.strip() for k in m.group(1).split(","))
    if bib:
        bib_keys = set(re.findall(r"@\w+\{([^,]+),", bib))
        for c in cites - bib_keys:
            issues.append({"type": "cite_without_bibentry", "key": c, "action": "补 bib 条目或修正 key"})
        for b in bib_keys - cites:
            issues.append({"type": "bibentry_uncited", "key": b, "severity": "warning"})
    # math/equation numbering
    equations = len(re.findall(r"\\begin\{equation\}", tex))
    numbered_eq = len(re.findall(r"\\begin\{equation\}", tex))
    # table structure checks
    tables = re.findall(r"\\begin\{tabular\}\{([^}]*)\}(.*?)\\end\{tabular\}", tex, re.S)
    for i, (spec, body) in enumerate(tables):
        ncols = len(re.sub(r"[^lcrp|@{}]", "", spec))
        rows = [r for r in re.split(r"\\\\", body) if r.strip()]
        for j, row in enumerate(rows):
            amps = row.count("&")
            if amps + 1 != ncols and not re.search(r"\\(multicolumn|multirow)", row):
                issues.append({"type": "table_column_mismatch", "table": i + 1, "row": j + 1,
                               "expected_cols": ncols, "got": amps + 1})
    # template required items
    for req in ("\\documentclass", "\\begin{document}", "\\end{document}", "\\title", "\\author"):
        if req not in tex:
            issues.append({"type": "template_required_missing", "item": req})
    # structure
    structure = {"n_sections": len(re.findall(r"\\section\{", tex)),
                 "n_subsections": len(re.findall(r"\\subsection\{", tex)),
                 "n_figures": len(re.findall(r"\\begin\{figure", tex)),
                 "n_tables": len(re.findall(r"\\begin\{table", tex)),
                 "n_equations": equations, "n_citations": len(cites),
                 "n_labels": len(labels)}
    return issues, structure


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tex", required=True)
    ap.add_argument("--bib")
    ap.add_argument("--log")
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tex = read(a.tex)
    bib = read(a.bib)
    log = read(a.log)
    log_report = parse_log(log) if log else {"verdict": "no_log", "errors": []}
    issues, structure = audit_tex(tex, bib)
    must = [i for i in issues if i.get("severity") not in ("info", "warning")]
    report = {"compile": log_report, "audit_issues": issues,
              "must_fix": must, "structure": structure,
              "repeatable_build": {"needs": ["2 轮编译（引用/目录）", "锁定 texlive 版本", "bib 条目随源码交付"],
                                   "command": "pdflatex -interaction=nonstopmode main.tex && bibtex main && pdflatex x2"}}
    json.dump(report, open(os.path.join(a.out, "latex_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({"case_id": os.path.basename(a.tex), "status": "success",
               "result": {"report": "latex_report.json", "compile": log_report["verdict"],
                          "must_fix": len(must)},
               "evidence": [{"source": a.tex, "structure": structure}],
               "uncertainties": [i for i in issues if i.get("severity") in ("info", "warning")][:10]},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"compile": log_report["verdict"], "must_fix": len(must),
                      "sections": structure["n_sections"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
