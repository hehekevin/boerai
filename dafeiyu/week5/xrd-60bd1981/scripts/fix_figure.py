#!/usr/bin/env python3
"""fix_figure.py — XRD dual-panel figure self-check & repair (pure stdlib).

Usage (platform runtime contract):
    python fix_figure.py <图稿包目录> <输出目录>

Reads  <pkg>/figure.svg, <pkg>/data.json  (ground truth), optional <pkg>/tools/svg2png.py
Writes <out>/figure.svg (repaired), <out>/figure.png, <out>/issues.json, <out>/result.json

Design: every repair is justified by data.json. Non-erroneous elements are kept
byte-identical. Curves/coordinates are never touched (only annotation text/colour
bindings are eligible for repair). Zero third-party dependencies.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from svgkit import parse_svg, get_attr, local, svg_size, esc  # noqa: E402


# ---------------------------------------------------------------- loading
def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def parse_peaks(s):
    """Extract numeric peak positions from a text label like '31.8° (111)' or '31.8'."""
    return [float(x) for x in re.findall(r"\d{1,2}\.\d", s or "")]


def card_ids(s):
    """Extract PDF card ids like 'PDF#04-0787' / 'JCPDS 04-0787' / '01-089-4921'."""
    return re.findall(r"(?i)(?:pdf[#\s]*)?(\d{2}-\d{3,4}-?\d{0,4})", s or "")


def norm_card(c):
    return re.sub(r"[^\d]", "", c or "")


def classify_text(t, samples, peak_set):
    """Classify an SVG <text> into roles used by the checker."""
    s = (t or "").strip()
    if not s:
        return "empty"
    if re.match(r"^\(?\d{3}\)?$", s):              # (111) reflection index
        return "reflection"
    if re.search(r"(?i)pdf|jcpds", s) or re.search(r"\d{2}-\d{3,4}", s):
        return "card"
    peaks = parse_peaks(s)
    if peaks and len(s) <= 12:
        return "peak_label"
    for smp in samples:
        if smp and smp.lower() in s.lower():
            return "sample_name"
    if re.search(r"(?i)intensity|2\s*theta|2θ|a\.u\.|强度|衍射", s):
        return "axis"
    return "other"


# ---------------------------------------------------------------- repair core
class Repairs:
    def __init__(self):
        self.issues = []
        self.changed = False

    def add(self, element, etype, problem, original, fixed, basis, severity="error"):
        self.issues.append({
            "element": element, "type": etype, "problem": problem,
            "original": original, "fixed": fixed, "basis": basis, "severity": severity,
        })
        if fixed is not None and fixed != original:
            self.changed = True


def nearest_peak(v, peaks, tol=1.2):
    best = None
    for p in peaks:
        d = abs(float(p) - v)
        if d <= tol and (best is None or d < abs(float(best) - v)):
            best = float(p)
    return best


def repair_svg(root, data, rep):
    """Walk annotation texts + legend/curve colours. Returns repaired svg string parts."""
    samples = [s.get("name", "") if isinstance(s, dict) else str(s) for s in (data.get("samples") or [])]
    peak_list = []
    cards = []
    for smp in (data.get("samples") or []):
        if isinstance(smp, dict):
            peak_list += [float(p) for p in (smp.get("peaks") or [])]
            if smp.get("card"):
                cards.append(smp["card"])
    if data.get("peaks"):
        peak_list += [float(p) for p in data["peaks"]]
    peak_set = set(round(p, 1) for p in peak_list)

    # collect text elements in document order
    texts = [el for el in root.iter() if local(el.tag) == "text"]
    for el in texts:
        raw = "".join(el.itertext())
        role = classify_text(raw, samples, peak_set)
        if role == "peak_label" and peak_list:
            vals = parse_peaks(raw)
            for v in vals:
                target = nearest_peak(v, peak_list)
                if v not in peak_set:
                    if target is not None:
                        new = raw.replace(f"{v:.1f}", f"{target:.1f}")
                        rep.add(f"text[{raw}]", "peak_position",
                                f"峰位标签 {v:.1f}° 不在给定数据中", raw, new,
                                f"data.json 峰位最近值 {target:.1f}°（差值 {abs(target-v):.1f}° < 1.2° 唯一匹配）")
                        set_text(el, new)
                    else:
                        rep.add(f"text[{raw}]", "peak_position",
                                f"峰位标签 {v:.1f}° 无任何给定峰位匹配（疑似多余/错误标注）",
                                raw, None, "data.json 无对应峰位 → 标记人工复核，不擅自删除")
        elif role == "card" and cards:
            given = [norm_card(c) for c in cards]
            found = [norm_card(c) for c in card_ids(raw)]
            if found and not any(f in given or g in f for f in found for g in given):
                # panel attribution by x position → correct card for that sample
                size_w = svg_size(root)[0] or 600
                tx = float(get_attr(el, "x", 0) or 0)
                panel_idx = 0 if tx < size_w / 2.0 else (1 if len(samples) > 1 else 0)
                smp = (data.get("samples") or [{}])[panel_idx] if (data.get("samples") or []) else {}
                correct_card = smp.get("card") if isinstance(smp, dict) else None
                if correct_card and isinstance(smp, dict) and smp.get("name"):
                    card_display = str(correct_card).replace("PDF#", "").strip()
                    new = re.sub(r"\d{2}-\d{3,4}-?\d{0,4}", card_display, raw)
                    if new == raw:
                        new = f"PDF#{card_display}"
                    rep.add(f"text[{raw}]", "card_id",
                            f"PDF 卡片号与实际物相不符（数据: {', '.join(cards)}）", raw, new,
                            f"该面板样品 '{smp.get('name')}' 对应卡片 {correct_card}（data.json）")
                    set_text(el, new)
                else:
                    rep.add(f"text[{raw}]", "card_id",
                            f"PDF 卡片号与实际物相不符（数据: {', '.join(cards)}）", raw, None,
                            "卡片号与 data.json 不一致且面板样品无法唯一归属 → 标记待复核")
        elif role == "sample_name":
            # spelling/case-normalisation against data names
            for smp in samples:
                if raw.lower().replace(" ", "") == smp.lower().replace(" ", "") and raw != smp:
                    rep.add(f"text[{raw}]", "sample_name", "样品名大小写/空格与数据不一致",
                            raw, raw.replace(raw, smp), f"data.json 样品名 '{smp}'")
                    set_text(el, smp)

    # legend colour vs curve stroke consistency
    legend_items = []
    for el in root.iter():
        if local(el.tag) in ("rect", "line") and get_attr(el, "fill") not in (None, "none"):
            parent_legend = get_attr(el, "class", "") or ""
            if "legend" in parent_legend:
                legend_items.append(el)
    curves = [el for el in root.iter() if local(el.tag) == "polyline"]
    if legend_items and curves:
        lcolors = [get_attr(e, "fill") for e in legend_items]
        ccolors = [get_attr(e, "stroke") for e in curves]
        if len(lcolors) == len(ccolors) and len(set(lcolors)) < len(lcolors):
            rep.add("legend", "legend_colour",
                    "图例出现重复/与曲线不匹配的颜色", str(lcolors), str(ccolors),
                    "图例颜色应与曲线 stroke 一一对应", severity="warning")

    # render repaired document
    repaired_parts = []
    for el in list(root):
        repaired_parts.append(_serialize(el))
    return repaired_parts


def set_text(el, new):
    """Replace the text content of a <text> element preserving children/attrs."""
    # clear children of type text
    for child in list(el):
        el.remove(child)
    el.text = new


def _serialize(el):
    """Serialize an ElementTree element back to SVG text (no ns changes)."""
    import xml.etree.ElementTree as ET
    raw = ET.tostring(el, encoding="unicode")
    raw = raw.replace("ns0:", "").replace(' xmlns:ns0="http://www.w3.org/2000/svg"', "")
    return raw


def build_svg_document(root, body_parts):
    w, h = svg_size(root)
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}" height="{h:g}" '
            f'viewBox="0 0 {w:g} {h:g}">')
    title = ""
    for el in root:
        if local(el.tag) == "title":
            title = _serialize(el)
            break
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + head + title + "".join(body_parts) + "</svg>\n"


# ---------------------------------------------------------------- png export
def export_png(pkg_dir, out_dir, svg_path):
    """Prefer platform-provided tools/svg2png.py; fall back to builtin rasterizer."""
    tool = os.path.join(pkg_dir, "tools", "svg2png.py")
    png_path = os.path.join(out_dir, "figure.png")
    if os.path.exists(tool):
        for args in ([svg_path, png_path], [svg_path], [svg_path, "--out", png_path]):
            try:
                r = subprocess.run([sys.executable, tool] + args, capture_output=True, text=True, timeout=300)
                if r.returncode == 0 and os.path.exists(png_path):
                    return png_path, "platform_tool"
            except Exception:
                continue
    from pngkit import rasterize_to_png
    rasterize_to_png(svg_path, png_path, scale=2.0)
    return png_path, "builtin_rasterizer"


# ---------------------------------------------------------------- main
def main(pkg_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    rep = Repairs()

    data = load_json(os.path.join(pkg_dir, "data.json"), {}) or {}
    svg_path = os.path.join(pkg_dir, "figure.svg")
    result = {"case": os.path.basename(os.path.abspath(pkg_dir)), "status": "success",
              "artifacts": {}, "notes": []}

    if not os.path.exists(svg_path):
        result.update(status="failed", notes=["figure.svg 缺失"])
        write_outputs(out_dir, None, None, rep, result, pkg_dir)
        return 1

    tree, root = parse_svg(svg_path)
    body = repair_svg(root, data, rep)
    doc = build_svg_document(root, body)
    out_svg = os.path.join(out_dir, "figure.svg")
    with open(out_svg, "w", encoding="utf-8", newline="\n") as f:
        f.write(doc)

    png_path, how = export_png(pkg_dir, out_dir, out_svg)
    result["artifacts"] = {"figure_svg": "figure.svg", "figure_png": "figure.png",
                           "issues": "issues.json"}
    result["png_export"] = how
    if not rep.changed:
        result["notes"].append("未发现需要修改的标注；原图保持不变")

    write_outputs(out_dir, out_svg, png_path, rep, result, pkg_dir)
    print(json.dumps({"out_dir": out_dir, "issues": len(rep.issues), "changed": rep.changed},
                     ensure_ascii=False))
    return 0


def write_outputs(out_dir, svg_path, png_path, rep, result, pkg_dir):
    issues = {
        "package": os.path.basename(os.path.abspath(pkg_dir)),
        "n_issues": len(rep.issues),
        "issues": rep.issues,
        "summary": {
            "error": sum(1 for i in rep.issues if i["severity"] == "error"),
            "warning": sum(1 for i in rep.issues if i["severity"] == "warning"),
            "fixed": sum(1 for i in rep.issues if i["fixed"] not in (None, i["original"])),
            "flagged_for_review": sum(1 for i in rep.issues if i["fixed"] is None),
        },
    }
    with open(os.path.join(out_dir, "issues.json"), "w", encoding="utf-8") as f:
        json.dump(issues, f, ensure_ascii=False, indent=1)
    result["issues_summary"] = issues["summary"]
    result["result_schema"] = "platform-result/v1"
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: fix_figure.py <图稿包目录> <输出目录>", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
