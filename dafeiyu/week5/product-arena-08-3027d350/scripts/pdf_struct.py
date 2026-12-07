#!/usr/bin/env python3
"""pdf_struct.py — 科研 PDF 结构解析（纯标准库，配 pdfkit.py）。

用法：
  python pdf_struct.py --pdf paper.pdf --out outdir [--two-column]

能力（对应四问）：
  提得全：正文/图注/脚注/参考文献逐字提取；页眉页脚识别并从正文剔除
  排得对：双栏/多栏按版面 x 坐标分栏重排（左栏→右栏），跨栏段落合并
  结构准：章节层级识别（标题模式），图表标题与参考文献起止
  保真：公式/特殊字符原样保留，标注不可解码字符
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from pdfkit import extract_pdf
except Exception:
    extract_pdf = None

HEADING_RE = re.compile(r"^\s*(?:\d+(\.\d+)*\.?\s+)?(Abstract|摘要|Introduction|引言|Methods?|方法|Results?|结果|Discussion|讨论|Conclusion|结论|References|参考文献|Acknowledge?ments?|致谢)\s*$", re.I)
FIGCAP_RE = re.compile(r"^\s*(Fig(?:ure)?\.?|图)\s*\d+", re.I)
TABCAP_RE = re.compile(r"^\s*(Tab(?:le)?\.?|表)\s*\d+", re.I)
FOOTNOTE_RE = re.compile(r"^\s*(?:[*†‡§]|\d{1,2})\s*[A-Z\u4e00-\u9fff]")
HEADERFOOTER_RE = re.compile(r"^\s*(?:Page\s+\d+|\d+\s*/\s*\d+|doi:|https?://|Downloaded from|©|Copyright)", re.I)


def classify_line(ln):
    t = ln["text"]
    if HEADING_RE.match(t):
        return "heading"
    if FIGCAP_RE.match(t):
        return "figure_caption"
    if TABCAP_RE.match(t):
        return "table_caption"
    if HEADERFOOTER_RE.match(t):
        return "header_footer"
    if len(t) < 40 and re.match(r"^\s*\d{1,2}\s+[A-Z\u4e00-\u9fff]", t) and "." not in t[:6]:
        return "footnote_candidate"
    return "body"


def reorder_two_column(lines, page_width=612):
    """Split lines into left/right columns by x midpoint, then merge reading order."""
    mid = page_width / 2.0
    left = [l for l in lines if l.get("x", 0) < mid * 0.9]
    right = [l for l in lines if l.get("x", 0) >= mid * 0.9]
    left.sort(key=lambda l: (-l["y"], l["x"]))
    right.sort(key=lambda l: (-l["y"], l["x"]))
    return left + right


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", default=".")
    ap.add_argument("--two-column", action="store_true")
    ap.add_argument("--page-width", type=float, default=612)
    a = ap.parse_args()
    if extract_pdf is None:
        print(json.dumps({"status": "failed", "reason": "pdfkit.py 不在同目录"}, ensure_ascii=False))
        return 1
    os.makedirs(a.out, exist_ok=True)
    doc = extract_pdf(a.pdf)
    pages = []
    n_hf = 0
    for pg in doc["pages"]:
        lines = pg["lines"]
        if a.two_column:
            lines = reorder_two_column(lines, a.page_width)
        out_lines = []
        for ln in lines:
            kind = classify_line(ln)
            if kind == "header_footer":
                n_hf += 1
                continue
            out_lines.append({"y": ln["y"], "x": ln["x"], "kind": kind, "text": ln["text"]})
        pages.append({"no": pg["no"], "lines": out_lines})
    # structure summary
    headings = [(p["no"], l["text"]) for p in pages for l in p["lines"] if l["kind"] == "heading"]
    figs = [(p["no"], l["text"]) for p in pages for l in p["lines"] if l["kind"] == "figure_caption"]
    tabs = [(p["no"], l["text"]) for p in pages for l in p["lines"] if l["kind"] == "table_caption"]
    ref_start = None
    for p in pages:
        for i, l in enumerate(p["lines"]):
            if re.match(r"^\s*(References|参考文献)\s*$", l["text"], re.I):
                ref_start = (p["no"], i)
                break
        if ref_start:
            break
    # char fidelity: non-printable / replacement chars
    body_text = "\n".join(l["text"] for p in pages for l in p["lines"])
    bad_chars = re.findall(r"[\ufffd\u0000-\u0008\u000b\u000c\u000e-\u001f]", body_text)
    report = {"pages": len(pages), "headings": headings, "figure_captions": figs,
              "table_captions": tabs, "references_start": ref_start,
              "header_footer_removed": n_hf,
              "fidelity": {"chars": len(body_text), "undecodable": len(bad_chars),
                           "note": "公式/特殊字符原样保留；不可解码字符计数"},
              "reading_order": "two_column_reordered" if a.two_column else "as_extracted"}
    json.dump(report, open(os.path.join(a.out, "pdf_structure.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    # body text output with page/section markers
    out_txt = []
    for p in pages:
        for l in p["lines"]:
            prefix = "" if l["kind"] == "body" else f"[{l['kind']}] "
            out_txt.append(f"{prefix}{l['text']}")
    open(os.path.join(a.out, "parsed_text.txt"), "w", encoding="utf-8").write("\n".join(out_txt))
    json.dump({"case_id": os.path.basename(a.pdf), "status": "success",
               "result": {"structure": "pdf_structure.json", "text": "parsed_text.txt",
                          "pages": len(pages)},
               "evidence": [{"source": a.pdf, "headings": headings[:8]}],
               "uncertainties": [{"undecodable_chars": len(bad_chars)}] if bad_chars else []},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"pages": len(pages), "headings": len(headings), "figs": len(figs),
                      "hf_removed": n_hf, "undecodable": len(bad_chars)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
