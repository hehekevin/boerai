#!/usr/bin/env python3
"""chart_parse.py — 科研图表解析与数值提取（纯标准库，配 pdfkit/pngkit 使用）。

用法：
  python chart_parse.py --caption caption.txt --meta chart_meta.json --out outdir
  python chart_parse.py --image chart.png --meta chart_meta.json --out outdir   # 像素级提取

能力（对应四问）：
  读得准：坐标轴类型（lin/log/双轴）、刻度起点/间隔、单位量级核对（mV vs V，对数轴不当线性）
  提得全：曲线/数据点/误差线/峰位清单（像素提取：按颜色分离系列 + 标定映射）
  说得清：图注要素核对（轴标签/单位/图例/误差线定义/n/统计方法）
  回得去：每个数值带像素坐标或图表位置定位
"""
import argparse
import json
import os
import re
import sys


def load_text(p):
    return open(p, encoding="utf-8", errors="replace").read()


def load_json(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def parse_axis(meta):
    """meta: {"x": {"label":..., "scale":"linear|log", "min":.., "max":.., "unit":..},
              "y": {...}, "y2": optional}"""
    out = {}
    for k in ("x", "y", "y2"):
        if k in meta:
            ax = meta[k]
            scale = str(ax.get("scale", "linear")).lower()
            issues = []
            if scale not in ("linear", "log", "log10"):
                issues.append(f"未知轴类型 {scale}——按线性处理并标记")
            if ax.get("min") is None or ax.get("max") is None:
                issues.append("缺刻度起点/终点——需从图或元数据补充")
            unit = ax.get("unit", "")
            out[k] = {"label": ax.get("label", ""), "scale": scale, "min": ax.get("min"),
                      "max": ax.get("max"), "unit": unit, "issues": issues}
    return out


UNIT_TRAPS = [
    (re.compile(r"\bmV\b"), "V", "毫伏 vs 伏特（×1000 差异）"),
    (re.compile(r"(?i)\bμm\b|\bum\b"), "m", "微米 vs 米"),
    (re.compile(r"(?i)\bmg\b"), "g", "毫克 vs 克"),
    (re.compile(r"(?i)\bMPa\b"), "Pa", "兆帕 vs 帕"),
]


def unit_checks(caption, axes):
    """Detect unit magnitude traps between axis units and caption mentions."""
    issues = []
    all_units = " ".join(str(a.get("unit", "")) for a in axes.values())
    for pat, canon, note in UNIT_TRAPS:
        if pat.search(all_units):
            found = pat.search(all_units).group(0)
            if canon not in all_units.replace(found, ""):
                issues.append({"type": "unit_magnitude_check", "unit": found,
                               "note": note, "action": "确认坐标轴单位与正文/图注一致，不把 mV 当 V"})
    for ax_name, ax in axes.items():
        if str(ax.get("scale")).startswith("log") and ax.get("min") is not None and ax.get("max") is not None:
            try:
                if float(ax["min"]) <= 0:
                    issues.append({"type": "log_axis_zero", "axis": ax_name,
                                   "action": "对数轴最小值不能为0——刻度读数需复核"})
            except (TypeError, ValueError):
                pass
    return issues


CAPTION_ELEMENTS = {
    "axis_labels_units": lambda c: bool(re.search(r"(?i)(axis|轴|横|纵|单位|\(.*\))", c)),
    "legend_series": lambda c: bool(re.search(r"(?i)(图例|legend|实线|虚线|方块|三角|circle|square)", c)),
    "error_bars": lambda c: bool(re.search(r"(?i)(误差|error|SD|SEM|95%|CI|标准差)", c)),
    "n_reported": lambda c: bool(re.search(r"n\s*=\s*\d+", c)),
    "stats_method": lambda c: bool(re.search(r"(?i)(检验|test|ANOVA|t-test|回归|regression|显著性|p\s*<)", c)),
}


def caption_audit(caption):
    res = {k: f(caption) for k, f in CAPTION_ELEMENTS.items()}
    missing = [k for k, v in res.items() if not v]
    return res, missing


def pixel_extract(image_path, meta):
    """Extract series points from a PNG chart: colour clustering + axis calibration."""
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from pngkit import read_png
    except Exception:
        return {"error": "pngkit 不可用（需与 pngkit.py 同目录）", "series": []}
    w, h, mode, rows = read_png(image_path)
    plot = meta.get("plot_box")  # {x0,y0,x1,y1} pixel coords of axes box
    axes = meta.get("axes", {})
    if not plot:
        return {"error": "缺 plot_box（轴框像素坐标）", "series": []}
    colours = meta.get("series_colors") or []
    by_colour = {}
    for y in range(plot["y0"], min(plot["y1"], h)):
        for x in range(plot["x0"], min(plot["x1"], w)):
            px = rows[y][x] if mode == "RGB" else [rows[y][x]] * 3
            key = tuple(px)
            by_colour.setdefault(key, []).append((x, y))
    series = []
    for sc in colours:
        rgb = tuple(sc["rgb"])
        pts = by_colour.get(rgb, [])
        if not pts:
            # nearest colour match (tolerance)
            tol = 24
            pts = [xy for px, xy in by_colour.items()
                   if all(abs(px[i] - rgb[i]) <= tol for i in range(3)) for xy in [xy]]
        data = []
        for (x, y) in pts[:4000]:
            vx = to_value(x, plot["x0"], plot["x1"], axes.get("x", {}), horizontal=True)
            vy = to_value(y, plot["y0"], plot["y1"], axes.get("y", {}), horizontal=False)
            data.append({"px": x, "py": y, "x": vx, "y": vy})
        data.sort(key=lambda d: d["x"] if d["x"] is not None else 0)
        series.append({"name": sc.get("name", f"series_{len(series)+1}"), "rgb": rgb,
                       "n_points": len(data), "points": data[:200]})
    return {"image": os.path.basename(image_path), "size": [w, h], "series": series}


def to_value(px, p0, p1, ax, horizontal=True):
    lo, hi = ax.get("min"), ax.get("max")
    if lo is None or hi is None or p1 == p0:
        return None
    frac = (px - p0) / (p1 - p0)
    if str(ax.get("scale", "linear")).startswith("log"):
        import math
        lo = float(lo) if float(lo) > 0 else 1e-12
        v = math.log10(lo) + frac * (math.log10(float(hi)) - math.log10(lo))
        return round(10 ** v, 6)
    return round(float(lo) + frac * (float(hi) - float(lo)), 6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--caption")
    ap.add_argument("--meta", required=True)
    ap.add_argument("--image")
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    meta = load_json(a.meta)
    axes = parse_axis(meta.get("axes", {}))
    issues = unit_checks(meta.get("caption", ""), axes)
    cap_res, cap_missing = caption_audit((load_text(a.caption) if a.caption else meta.get("caption", "")))
    extraction = pixel_extract(a.image, meta) if a.image else None
    report = {"axes": axes, "unit_issues": issues,
              "caption_elements": cap_res, "caption_missing": cap_missing,
              "extraction": extraction,
              "read_accuracy_notes": [x["action"] for x in issues] or ["轴类型/单位未发现量级陷阱"]}
    json.dump(report, open(os.path.join(a.out, "chart_parse.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({"case_id": os.path.basename(a.meta), "status": "success",
               "result": {"report": "chart_parse.json",
                          "n_series": len((extraction or {}).get("series", []))},
               "evidence": [{"source": a.image or "caption", "axes": list(axes.keys())}],
               "uncertainties": issues + [{"missing_caption_element": m} for m in cap_missing]},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"axes": list(axes.keys()), "unit_issues": len(issues),
                      "caption_missing": cap_missing,
                      "n_series": len((extraction or {}).get("series", []))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
