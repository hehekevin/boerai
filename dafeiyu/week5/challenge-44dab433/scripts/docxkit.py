#!/usr/bin/env python3
"""docxkit — pure stdlib .docx reader (zipfile + XML) for week5 writing tasks.

Extracts paragraphs with style, run-level highlight (yellow etc.), numbering text,
and full body text. Also supports .docx SHA-256 verification.
No third-party deps. .docx is a ZIP containing word/document.xml.
"""
import hashlib
import re
import zipfile
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _text_of(p):
    return "".join(t.text or "" for t in p.iter() if t.tag == W + "t")


def _highlight_of(p):
    """Return set of highlight values present in runs ('yellow', 'green'...)."""
    vals = []
    for r in p.iter(W + "r"):
        for hl in r.iter(W + "highlight"):
            v = hl.get(W + "val")
            if v:
                vals.append(v)
    return vals


def _style_of(p):
    ps = p.find(W + "pPr")
    if ps is None:
        return ""
    st = ps.find(W + "pStyle")
    return st.get(W + "val") if st is not None else ""


def extract(path, with_highlight=True):
    """Return {"paragraphs":[{idx, style, text, highlights:[...], has_highlight}], "full_text": str}."""
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    body = root.find(W + "body")
    paras = []
    idx = 0
    for p in (body.iter(W + "p") if body is not None else []):
        text = _text_of(p)
        if not text.strip() and not _highlight_of(p):
            continue
        hl = _highlight_of(p) if with_highlight else []
        paras.append({"idx": idx, "style": _style_of(p), "text": text,
                      "highlights": hl, "has_highlight": bool(hl)})
        idx += 1
    return {"paragraphs": paras, "full_text": "\n".join(x["text"] for x in paras)}


def numbered_units(doc):
    """Extract editing units like E01 / [E01] / E1 embedded in highlighted paragraphs."""
    units = []
    for p in doc["paragraphs"]:
        m = re.findall(r"\bE\s*0?(\d{1,2})\b", p["text"])
        if m:
            units.append({"unit": "E" + str(int(m[0])).zfill(2), "para_idx": p["idx"],
                          "text": p["text"], "highlighted": p["has_highlight"]})
    # keep first occurrence per unit id, ordered
    seen, ordered = set(), []
    for u in units:
        if u["unit"] not in seen:
            seen.add(u["unit"])
            ordered.append(u)
    return ordered


def sentence_split(text):
    """Split into sentences keeping CJK/English terminators."""
    parts = re.split(r"(?<=[。！？；!?;])\s*", text)
    return [p for p in parts if p.strip()]


FIDELITY_PATTERNS = {
    "numbers": r"\d+\.?\d*",
    "units": r"(?i)(%|μm|um|nm|mm|cm|m|kg|g|mg|μg|ml|l|s|min|h|day|year|°c|k|mpa|gpa|ev|hz|khz|mhz)",
    "conditions": r"(?i)(在.{0,12}条件下|仅在|except|only if|当.{0,10}时|under .{0,20}conditions)",
    "negation": r"(?i)(不|未|没有|无|not|no |never|cannot|neither|nor)",
    "hedges": r"(?i)(可能|或许|提示|表明|suggest|may|might|could|indicate)",
    "strength": r"(?i)(显著|明显|大幅|轻微|slightly|significantly|substantially|marginally)",
    "citations": r"\[\d+(?:[-,]\d+)*\]|\(\d{4}\)",
}


def fidelity_report(original, rewritten):
    """Compare original vs rewritten for fact/evidence preservation."""
    import collections
    out = {"preserved": {}, "missing": {}, "added": {}, "verdict": "pass", "notes": []}
    for key, pat in FIDELITY_PATTERNS.items():
        a = collections.Counter(re.findall(pat, original or ""))
        b = collections.Counter(re.findall(pat, rewritten or ""))
        missing = {k: a[k] - b[k] for k in a if a[k] > b.get(k, 0)}
        added = {k: b[k] - a.get(k, 0) for k in b if b[k] > a.get(k, 0)}
        out["preserved"][key] = {k: v for k, v in a.items() if b.get(k, 0) >= v}
        if missing:
            out["missing"][key] = missing
        if added:
            out["added"][key] = added
    critical_missing = out["missing"].get("numbers") or out["missing"].get("conditions") or out["missing"].get("citations")
    if critical_missing:
        out["verdict"] = "fail"
        out["notes"].append("数值/条件/引文缺失——改写破坏了保真")
    elif out["missing"].get("negation") or out["missing"].get("hedges") or out["missing"].get("strength"):
        out["verdict"] = "review"
        out["notes"].append("否定/语气/强度词有差异——需人工确认是否改变论断力度")
    return out


def word_count(text):
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text or ""))
    latin = len(re.findall(r"[A-Za-z]+", text or ""))
    return {"cjk_chars": cjk, "latin_words": latin}
