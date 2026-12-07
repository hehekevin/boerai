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


def load_pages(pdf_path):
    """双引擎：pypdf（中文年报 CID/ObjStm 可靠）优先，回退内置 pdfkit（零依赖）。"""
    try:
        import pypdf
        r = pypdf.PdfReader(pdf_path)
        pages = []
        for i, pg in enumerate(r.pages, start=1):
            txt = pg.extract_text() or ""
            lines = [{"text": l.strip(), "y": 0} for l in txt.split("\n") if l.strip()]
            pages.append({"no": i, "lines": lines})
        return pages, "pypdf"
    except Exception:
        pass
    import sys as _s, os as _o
    _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
    from pdfkit import extract_pdf
    doc = extract_pdf(pdf_path)
    pages = [{"no": pg["no"], "lines": [{"text": l["text"], "y": l["y"]} for l in pg["lines"]]}
             for pg in doc["pages"]]
    return pages, "stdlib_pdfkit"


# ---------- metric dictionary: 中文年报常见表述 ----------
METRICS = {
    "revenue": {"names": ["营业收入", "营业总收入", "主营业务收入", "Revenue"],
                "unit": "元", "priority": 1},
    "net_profit": {"names": ["归属于上市公司股东的净利润", "净利润", "归母净利润", "Net profit"],
                   "unit": "元", "priority": 1},
    "gross_margin": {"names": ["综合毛利率", "毛利率（%）", "毛利率(%)", "销售毛利率", "毛利率", "Gross margin"], "unit": "%", "priority": 2},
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


NEGATIVE_CTX = re.compile(r"(同比|增长|下降|减少|增加|百分点|比上|变动|幅度)")
MONEY_LIKE = 1e5


def candidate_quality(key, value, unit, text, page, name=""):
    """Score a candidate. Money: prefer 元 in main table; percentages prefer %;
    per-share metrics keep small values; penalise YoY-sentence matches."""
    spec = METRICS[key]
    score = 0.0
    if spec["unit"] == "%":
        if unit == "%":
            score += 60
        elif "百分点" in text:
            score += 20
        if unit and unit != "%":
            score -= 30
    elif "每股" in key or "每股" in name:
        # per-share: small legitimate values
        if abs(value) < 1e4:
            score += 55
        if unit:
            score += 5
    else:  # money amount
        if unit == "元":
            score += 60
        elif unit in ("万元", "亿元"):
            score += 45
        elif value >= MONEY_LIKE:
            score += 30            # table cell without inline unit
        if unit == "%":
            score -= 45            # "同比增长59.65%" is NOT the amount
    # main-table signal: name immediately followed by "（元）" / "(元)"
    if re.search(re.escape(name) + r"\s*[（(]\s*元\s*[）)]", text) and name:
        score += 25
    if NEGATIVE_CTX.search(text):
        score -= 30
    score += max(0, 20 - page * 0.1)
    return score


def scan_text_for_metrics(pages):
    """Collect ALL candidates per metric, keep best-scoring. Records alternatives for audit."""
    cands = {}
    for pg in pages:
        for ln in pg["lines"]:
            text = ln["text"]
            for key, spec in METRICS.items():
                for name in spec["names"]:
                    if name not in text:
                        continue
                    idx = text.find(name)
                    seg = text[idx:idx + 120]
                    for raw, unit in NUMBER_RE.findall(seg):
                        v = parse_number(raw)
                        if v is None or abs(v) < 1e-9:
                            continue
                        if 2000 <= v <= 2100 and not unit:
                            continue
                        q = candidate_quality(key, v, unit, text, pg["no"], name)
                        c = {"metric": key, "name": name, "value": v,
                             "unit": unit or spec["unit"],
                             "period": guess_period(text),
                             "source": {"page": pg["no"], "line": ln.get("y"),
                                        "excerpt": text[:180]},
                             "confidence": "high" if q >= 45 else ("medium" if q >= 20 else "low"),
                             "_q": q}
                        cands.setdefault(key, []).append(c)
    found = {}
    for key, lst in cands.items():
        lst.sort(key=lambda c: -c["_q"])
        best = lst[0]
        best["alternatives"] = [{"value": c["value"], "unit": c["unit"], "page": c["source"]["page"],
                                 "q": round(c["_q"], 1)} for c in lst[1:4]]
        found[key] = best
    # drop low-confidence picks to "missing" rather than reporting a bad number
    for key in list(found.keys()):
        if found[key]["_q"] < 10:
            found.pop(key)
    return found


def table_candidates(pages, metric_key):
    """For table-style metrics (e.g. 毛利率): locate header line, list following numeric rows
    as candidates for human confirmation — never auto-assign a value from a mis-aligned column."""
    names = METRICS[metric_key]["names"]
    out = []
    for pg in pages:
        for i, ln in enumerate(pg["lines"]):
            if any(n in ln["text"] for n in names) and re.search(r"(营业|收入|成本)", ln["text"]):
                header = ln["text"]
                for j in range(i + 1, min(i + 12, len(pg["lines"]))):
                    row = pg["lines"][j]["text"]
                    m_pct = re.findall(r"(\d{1,2}(?:\.\d+)?)\s*%", row)
                    m_num = re.findall(r"\b(\d{1,2}\.\d{1,2})\b", row)
                    if m_pct:
                        out.append({"page": pg["no"], "header": header[:80], "row": row[:120],
                                    "candidates": m_pct[:3], "kind": "percent"})
                    elif m_num and not out:
                        out.append({"page": pg["no"], "header": header[:80], "row": row[:120],
                                    "candidates": m_num[:3], "kind": "bare_number"})
                if out:
                    break
        if out:
            break
    return out[:3]


def guess_period(text):
    m = re.search(r"(20\d{2})\s*(年度|年|H1|上半年|Q[1-4])?", text)
    return m.group(0) if m else ""


def extract(pdf_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    pages, engine = load_pages(pdf_path)
    found = scan_text_for_metrics(pages)
    clean = []
    for m in found.values():
        m2 = {k: v for k, v in m.items() if k != "_q"}
        clean.append(m2)
    table_review = {}
    for key in ["gross_margin"]:
        if key not in found:
            tc = table_candidates(pages, key)
            if tc:
                table_review[key] = tc
    data = {"file": os.path.basename(pdf_path), "n_pages": len(pages), "engine": engine,
            "metrics": clean,
            "table_needs_review": table_review,
            "missing": [k for k in METRICS if k not in found],
            "note": "数值来自 PDF 文本层逐行扫描；每个指标带页码与原文摘录，可回查"}
    json.dump(data, open(os.path.join(out_dir, "fin_data.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"metrics": len(found), "missing": data["missing"]}, ensure_ascii=False))
    return 0


def verify(data_path, pdf_path):
    """Re-locate each extracted value in the PDF text (page + excerpt match)."""
    data = json.load(open(data_path, encoding="utf-8"))
    pages, _engine = load_pages(pdf_path)
    page_texts = {pg["no"]: "\n".join(l["text"] for l in pg["lines"]) for pg in pages}
    report = []
    for m in data.get("metrics", []):
        v = m.get("value")
        needle = f"{v:,.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)
        page = (m.get("source") or {}).get("page")
        # exact numeric presence per page (tolerant of thousands separators / .0)
        def present(pno):
            txt = page_texts.get(pno, "")
            compact = txt.replace(",", "")
            return (str(v) in compact) or (needle in txt) or (f"{float(v):.2f}" in compact)
        if page and present(page):
            report.append({"metric": m["metric"], "value": v, "claimed_page": page,
                           "found_page": page, "status": "found"})
            continue
        other = next((pno for pno in page_texts if present(pno)), None)
        if other:
            # value exists elsewhere (e.g. also listed in main table) — page label may be refined
            report.append({"metric": m["metric"], "value": v, "claimed_page": page,
                           "found_page": other, "status": "found_elsewhere",
                           "note": "该值在年报其他页也出现（主表/明细重复列示）；建议核对后统一页码"})
        else:
            report.append({"metric": m["metric"], "value": v, "claimed_page": page,
                           "found_page": None, "status": "unverifiable"})
    out = {"n": len(report),
           "found": sum(1 for r in report if r["status"] == "found"),
           "found_elsewhere": sum(1 for r in report if r["status"] == "found_elsewhere"),
           "unverifiable": sum(1 for r in report if r["status"] == "unverifiable"),
           "items": report}
    json.dump(out, open(os.path.join(os.path.dirname(data_path), "verify_report.json"),
                        "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"found": out["found"], "found_elsewhere": out["found_elsewhere"],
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

    tbl = data.get("table_needs_review") or {}

    def fmt(key):
        m = vals.get(key)
        if not m:
            tc = tbl.get(key)
            if tc and tc[0].get("candidates"):
                c = tc[0]
                return (f"候选 {c['candidates'][0]}%（p.{c['page']}，表格列对齐需人工确认）"
                        f"【待补】")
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
