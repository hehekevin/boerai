#!/usr/bin/env python3
"""fin_extract.py — 年报财务数据提取与核对（纯标准库，财报PPT流水线核心）。

用法（插件内工具，由 Agent 或命令行调用）：
  python fin_extract.py extract <年报.pdf> <outdir>      提取财务指标+出处定位
  python fin_extract.py verify <data.json> <年报.pdf>     校验每个数值的回查出处
  python fin_extract.py outline <data.json> <outdir>      生成业绩说明会PPT大纲+页面内容

输出：
  fin_data.json     指标: {metric, value, unit, period, source:{page, line_excerpt}, confidence}
  verify_report.json 每个指标的回查结果（found/mismatch/unverifiable）
  ppt_outline.json + slide_text.md  （页面结构：封面/核心财务/分部/趋势/风险/展望）
"""
import json
import os
import re
import sys


# ---------- metric dictionary: 中文年报常见表述 ----------
METRICS = {
    "revenue": {"names": ["营业收入", "营业总收入", "主营业务收入", "Revenue"],
                "unit": "元", "priority": 1},
    "net_profit": {"names": ["归属于上市公司股东的净利润", "净利润", "归母净利润", "Net profit"],
                   "unit": "元", "priority": 1},
    "gross_margin": {"names": ["毛利率", "Gross margin"], "unit": "%", "priority": 2},
    "operating_cashflow": {"names": ["经营活动产生的现金流量净额", "经营性现金流", "Operating cash flow"],
                           "unit": "元", "priority": 2},
    "rd_expense": {"names": ["研发投入", "研发费用", "R&D"], "unit": "元", "priority": 3},
    "total_assets": {"names": ["总资产", "资产总额"], "unit": "元", "priority": 3},
    "eps": {"names": ["基本每股收益", "每股收益", "EPS"], "unit": "元/股", "priority": 3},
}

NUMBER_RE = re.compile(r"(-?\d[\d,]*\.?\d*)\s*(亿元|万元|元|%|个百分点)?")


def parse_number(s):
    """'1,234.56' -> 1234.56; returns None on failure."""
    try:
        return float(str(s).replace(",", ""))
    except Exception:
        return None


def to_yuan(value, unit):
    if value is None:
        return None
    if unit == "亿元":
        return value * 1e8
    if unit == "万元":
        return value * 1e4
    return value


def scan_text_for_metrics(pages):
    """pages: [{no, lines:[{text}]}] -> dict metric -> candidate {value, unit, period, page, excerpt}"""
    found = {}
    for pg in pages:
        for ln in pg["lines"]:
            text = ln["text"]
            for key, spec in METRICS.items():
                if key in found:
                    continue
                for name in spec["names"]:
                    if name in text:
                        # find numbers near the name
                        idx = text.find(name)
                        seg = text[idx:idx + 120]
                        nums = NUMBER_RE.findall(seg)
                        for raw, unit in nums:
                            v = parse_number(raw)
                            if v is None or abs(v) < 1e-9:
                                continue
                            # skip year-like numbers (2019-2030)
                            if 2000 <= v <= 2100 and not unit:
                                continue
                            found[key] = {"metric": key, "name": name,
                                          "value": v if spec["unit"] != "%" else v,
                                          "unit": unit or spec["unit"],
                                          "period": guess_period(text),
                                          "source": {"page": pg["no"], "line": ln.get("y"),
                                                     "excerpt": text[:160]},
                                          "confidence": "high" if unit else "medium"}
                            break
                    if key in found:
                        break
    return found


def guess_period(text):
    m = re.search(r"(20\d{2})\s*(年度|年|H1|上半年|Q[1-4])?", text)
    return m.group(0) if m else ""


def extract(pdf_path, out_dir):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from pdfkit import extract_pdf
    os.makedirs(out_dir, exist_ok=True)
    doc = extract_pdf(pdf_path)
    pages = []
    for pg in doc["pages"]:
        pages.append({"no": pg["no"], "lines": [{"text": l["text"], "y": l["y"]} for l in pg["lines"]]})
    found = scan_text_for_metrics(pages)
    data = {"file": os.path.basename(pdf_path), "n_pages": len(pages),
            "metrics": list(found.values()),
            "missing": [k for k in METRICS if k not in found],
            "note": "数值来自 PDF 文本层逐行扫描；每个指标带页码与原文摘录，可回查"}
    json.dump(data, open(os.path.join(out_dir, "fin_data.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"metrics": len(found), "missing": data["missing"]}, ensure_ascii=False))
    return 0


def verify(data_path, pdf_path):
    """Re-locate each extracted value in the PDF text (page + excerpt match)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from pdfkit import extract_pdf
    data = json.load(open(data_path, encoding="utf-8"))
    doc = extract_pdf(pdf_path)
    page_texts = {pg["no"]: "\n".join(l["text"] for l in pg["lines"]) for pg in doc["pages"]}
    report = []
    for m in data.get("metrics", []):
        v = m.get("value")
        needle = f"{v:,.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)
        page = (m.get("source") or {}).get("page")
        found_page = None
        for pno, txt in page_texts.items():
            compact = txt.replace(",", "")
            if str(v) in compact or str(v).replace(".0", "") in compact or needle in txt:
                found_page = pno
                break
        status = ("found" if found_page else "unverifiable")
        if found_page and page and abs(found_page - page) > 2:
            status = "mismatch"
        report.append({"metric": m["metric"], "value": v, "claimed_page": page,
                       "found_page": found_page, "status": status})
    out = {"n": len(report),
           "found": sum(1 for r in report if r["status"] == "found"),
           "mismatch": sum(1 for r in report if r["status"] == "mismatch"),
           "unverifiable": sum(1 for r in report if r["status"] == "unverifiable"),
           "items": report}
    json.dump(out, open(os.path.join(os.path.dirname(data_path), "verify_report.json"),
                        "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"found": out["found"], "mismatch": out["mismatch"],
                      "unverifiable": out["unverifiable"]}, ensure_ascii=False))
    return 0


OUTLINE = [
    {"slide": 1, "role": "封面", "content": "公司名 + {period}业绩说明会 + 日期"},
    {"slide": 2, "role": "核心财务概览", "content": "营收 {revenue} / 归母净利 {net_profit} / 毛利率 {gross_margin}",
     "data": ["revenue", "net_profit", "gross_margin"]},
    {"slide": 3, "role": "收入结构", "content": "分部营收与占比（需年报分部数据）", "data": []},
    {"slide": 4, "role": "盈利能力", "content": "毛利率/净利率变化与驱动因素", "data": ["gross_margin"]},
    {"slide": 5, "role": "现金流与资产质量", "content": "经营现金流 {operating_cashflow} / 总资产 {total_assets}",
     "data": ["operating_cashflow", "total_assets"]},
    {"slide": 6, "role": "研发与投入", "content": "研发投入 {rd_expense}", "data": ["rd_expense"]},
    {"slide": 7, "role": "风险与展望", "content": "年报风险提示要点 + 管理层展望（须引原文）", "data": []},
    {"slide": 8, "role": "附录/口径", "content": "数据口径与出处（页码可回查）", "data": []},
]


def outline(data_path, out_dir):
    data = json.load(open(data_path, encoding="utf-8"))
    vals = {m["metric"]: m for m in data.get("metrics", [])}

    def fmt(key):
        m = vals.get(key)
        if not m:
            return "【待补：年报未提取到该指标】"
        v = m["value"]
        unit = m.get("unit", "")
        if unit == "元":
            yi = v / 1e8
            return f"{yi:,.2f} 亿元（原文 {v:,.2f} 元，p.{m['source']['page']}）"
        return f"{v:g}{unit}（p.{m['source']['page']}）"

    slides = []
    for s in OUTLINE:
        content = s["content"].format(revenue=fmt("revenue"), net_profit=fmt("net_profit"),
                                      gross_margin=fmt("gross_margin"),
                                      operating_cashflow=fmt("operating_cashflow"),
                                      total_assets=fmt("total_assets"),
                                      rd_expense=fmt("rd_expense"),
                                      period=(vals.get("revenue", {}).get("period") or ""))
        slides.append({**s, "content_filled": content,
                       "data_sources": [m["source"] for k, m in vals.items() if k in s.get("data", [])]})
    os.makedirs(out_dir, exist_ok=True)
    json.dump({"slides": slides, "note": "每页数据均带年报页码；缺指标显式标注待补"},
              open(os.path.join(out_dir, "ppt_outline.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    md = ["# 业绩说明会 PPT 大纲（自动生成）\n"]
    for s in slides:
        md.append(f"## {s['slide']}. {s['role']}\n{s['content_filled']}\n")
        for src in s.get("data_sources", []):
            md.append(f"> 出处：p.{src['page']} — {src['excerpt'][:80]}\n")
    open(os.path.join(out_dir, "slide_text.md"), "w", encoding="utf-8").write("\n".join(md))
    print(json.dumps({"slides": len(slides)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: fin_extract.py extract|verify|outline ...", file=sys.stderr)
        sys.exit(2)
    cmd = sys.argv[1]
    if cmd == "extract":
        sys.exit(extract(sys.argv[2], sys.argv[3]))
    if cmd == "verify":
        sys.exit(verify(sys.argv[2], sys.argv[3]))
    if cmd == "outline":
        sys.exit(outline(sys.argv[2], sys.argv[3]))
    print("unknown command", file=sys.stderr)
    sys.exit(2)
