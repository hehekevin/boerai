#!/usr/bin/env python3
"""digitize.py — 曲线图片数据恢复与可编辑矢量化重绘（纯标准库）。

调用：python digitize.py <图片> <meta.json> <输出目录>

产物：
  data.csv     表头固定 series,x,y —— 从图中恢复的可辨认数据
  figure.svg   真矢量重绘（折线/竖棒为 SVG 图元，文字为可编辑 <text>）——绝不嵌入原位图
  result.json  运行摘要（标定/系列/限制）

meta.json 字段：
  plot_box      可选 {x0,y0,x1,y1} 像素坐标（轴框）；缺省时自动检测深色轴框
  axes          {"x":{min,max,scale,label}, "y":{min,max,scale:"linear|log|proportional",label}}
  series        [{"name","rgb"|"color","type":"line|bar"}]
  title         可选
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from svgkit import SVG, write_svg, nice_ticks  # noqa: E402
from pngkit import read_png  # noqa: E402


def load_image(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".png":
        return read_png(path)
    if ext in (".jpg", ".jpeg"):
        try:
            import jpegkit
            return jpegkit.decode(path)
        except ImportError:
            raise RuntimeError("JPEG 需要 jpegkit.py 同目录")
    raise RuntimeError(f"unsupported image type {ext}")


def detect_plot_box(rows, w, h):
    """Collect long dark horizontal & vertical lines; box = (min/max of them)."""
    def dark(px):
        px = px if isinstance(px, list) else [px] * 3
        return sum(px) / 3 < 120

    hs = [y for y in range(h) if sum(1 for x in range(0, w, 2) if dark(rows[y][x])) > w * 0.3]
    vs = [x for x in range(w) if sum(1 for y in range(0, h, 2) if dark(rows[y][x])) > h * 0.3]
    if len(hs) < 1 or len(vs) < 1:
        return None
    return {"x0": min(vs), "y0": min(hs), "x1": max(vs), "y1": max(hs)}


COLOUR_NAMES = {"red": (255, 0, 0), "blue": (0, 0, 255), "green": (0, 128, 0),
                "black": (0, 0, 0), "orange": (255, 165, 0), "purple": (128, 0, 128),
                "magenta": (255, 0, 255), "cyan": (0, 255, 255), "brown": (139, 69, 19),
                "gray": (128, 128, 128), "grey": (128, 128, 128)}


def resolve_rgb(series):
    rgb = series.get("rgb")
    if rgb:
        return tuple(rgb)
    c = str(series.get("color", "")).lower()
    if c.startswith("#"):
        hx = c[1:]
        if len(hx) == 3:
            hx = "".join(ch * 2 for ch in hx)
        return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))
    return COLOUR_NAMES.get(c, (255, 0, 0))


def extract_series(rows, w, h, box, series_list, tol=60):
    """For each series colour, collect matching pixels inside plot box."""
    out = []
    for s in series_list:
        rgb = resolve_rgb(s)
        pts = []
        for y in range(max(0, box["y0"] + 1), min(h, box["y1"])):
            for x in range(max(0, box["x0"] + 1), min(w, box["x1"])):
                px = rows[y][x]
                px = px if isinstance(px, list) else [px] * 3
                if all(abs(px[i] - rgb[i]) <= tol for i in range(3)):
                    pts.append((x, y))
        out.append({"name": s.get("name", f"series{len(out)+1}"), "type": s.get("type", "line"),
                    "rgb": rgb, "pixels": pts})
    return out


def to_value(px, py, box, axes):
    ax, ay = axes.get("x", {}), axes.get("y", {})
    fx = (px - box["x0"]) / max(1e-9, (box["x1"] - box["x0"]))
    fy = (box["y1"] - py) / max(1e-9, (box["y1"] - box["y0"]))

    def cv(v, ax_, frac):
        lo, hi = ax_.get("min"), ax_.get("max")
        scale = str(ax_.get("scale", "linear")).lower()
        if scale == "proportional" or lo is None or hi is None:
            return round(frac, 4)  # proportional: 0..1 of frame height
        if scale.startswith("log"):
            lo = max(float(lo), 1e-12)
            return round(10 ** (math.log10(lo) + frac * (math.log10(float(hi)) - math.log10(lo))), 6)
        return round(float(lo) + frac * (float(hi) - float(lo)), 6)

    return cv(px, ax, fx), cv(py, ay, fy)


def main(img_path, meta_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    meta = json.load(open(meta_path, encoding="utf-8"))
    w, h, mode, rows = load_image(img_path)
    box = meta.get("plot_box") or detect_plot_box(rows, w, h)
    notes = []
    if not box:
        box = {"x0": int(w * 0.1), "y0": int(h * 0.1), "x1": int(w * 0.95), "y1": int(h * 0.9)}
        notes.append("未自动检测到轴框，使用缺省边界（建议在 meta.plot_box 明确给出）")
    axes = meta.get("axes", {})
    series_list = meta.get("series") or [{"name": "s1", "rgb": [255, 0, 0]}]
    extracted = extract_series(rows, w, h, box, series_list)

    csv_lines = ["series,x,y"]
    series_out = []
    for s in extracted:
        pts = s["pixels"]
        if s["type"] == "bar":
            # bar: group x pixels into columns, take top-most matched pixel per column
            cols = {}
            for x, y in pts:
                if x not in cols or y < cols[x]:
                    cols[x] = y
            data = []
            xs = sorted(cols)
            # collapse adjacent columns into bars
            cur = []
            for x in xs:
                if cur and x - cur[-1] > 2:
                    xm = sum(cur) / len(cur)
                    ym = min(cols[c] for c in cur)
                    data.append((xm, ym))
                    cur = []
                cur.append(x)
            if cur:
                data.append((sum(cur) / len(cur), min(cols[c] for c in cur)))
        else:
            # line: per column, take median y of matches
            cols = {}
            for x, y in pts:
                cols.setdefault(x, []).append(y)
            data = [(x, sorted(ys)[len(ys) // 2]) for x, ys in sorted(cols.items())]
        # subsample for CSV readability
        step = max(1, len(data) // 400)
        data = data[::step] if len(data) > 400 else data
        pts_out = []
        for (px, py) in data:
            vx, vy = to_value(px, py, box, axes)
            pts_out.append({"px": px, "py": py, "x": vx, "y": vy})
            csv_lines.append(f"{s['name']},{vx},{vy}")
        series_out.append({"name": s["name"], "type": s["type"], "n_points": len(pts_out),
                           "points": pts_out[:200]})

    open(os.path.join(out_dir, "data.csv"), "w", encoding="utf-8").write("\n".join(csv_lines) + "\n")

    # ---- vector redraw（真矢量，绝不嵌入位图）
    W, H = 560, 380
    ml, mr, mt, mb = 62, 26, 40, 56
    pw, ph = W - ml - mr, H - mt - mb
    sv = SVG(W, H)
    title = meta.get("title", "Digitized chart")
    sv.text(W / 2, 22, title, size=12, anchor="middle", weight="bold")
    sv.rect(ml, mt, pw, ph, fill="#ffffff", stroke="#333", sw=1)
    axdef, aydef = axes.get("x", {}), axes.get("y", {})
    xr = (axdef.get("min", 0), axdef.get("max", 1))
    xy_vals = [p["y"] for s in series_out for p in s["points"]]
    if aydef.get("scale", "linear").startswith("log") and xy_vals:
        lo = math.log10(max(min(xy_vals), 1e-12))
        hi = math.log10(max(xy_vals))
    else:
        lo, hi = (min(xy_vals), max(xy_vals)) if xy_vals else (0, 1)
    pad = (hi - lo) * 0.06 or 0.1
    ylo, yhi = lo - pad, hi + pad
    xt, _ = nice_ticks(float(xr[0]), float(xr[1]), 6)
    yt, _ = nice_ticks(ylo, yhi, 5)

    def X(v):
        return ml + (float(v) - float(xr[0])) / max(1e-9, float(xr[1]) - float(xr[0])) * pw

    def Y(v):
        vv = math.log10(v) if aydef.get("scale", "").startswith("log") and v and v > 0 else v
        return mt + ph - (vv - ylo) / max(1e-9, yhi - ylo) * ph

    for t in xt:
        x = X(t)
        sv.line(x, mt + ph, x, mt + ph + 4, stroke="#333", sw=0.8)
        sv.text(x, mt + ph + 16, f"{t:g}", size=8, anchor="middle")
    for t in yt:
        y = mt + ph - (t - ylo) / max(1e-9, yhi - ylo) * ph
        sv.line(ml - 4, y, ml, y, stroke="#333", sw=0.8)
        val = 10 ** t if aydef.get("scale", "").startswith("log") else t
        sv.text(ml - 6, y + 3, f"{val:g}", size=8, anchor="end")
    sv.text(ml + pw / 2, mt + ph + 38, axdef.get("label", "x"), size=9, anchor="middle")
    sv.text(ml - 46, mt + ph / 2, aydef.get("label", "y"), size=9, anchor="middle", rotate=-90)

    for s in series_out:
        pts = s["points"]
        rgb = "#%02x%02x%02x" % tuple(extract_colour(s, series_list))
        if s["type"] == "bar" and pts:
            bw = pw / max(1, len(pts)) * 0.6
            for p in pts:
                y = Y(p["y"])
                sv.rect(X(p["x"]) - bw / 2, y, bw, mt + ph - y, fill=rgb, stroke="none")
        elif len(pts) >= 2:
            sv.polyline([(X(p["x"]), Y(p["y"])) for p in pts], stroke=rgb, sw=1.6)
        # legend (editable text)
        idx = series_out.index(s)
        ly = mt + 12 + idx * 14
        sv.line(ml + pw - 96, ly, ml + pw - 76, ly, stroke=rgb, sw=2)
        sv.text(ml + pw - 72, ly + 3, s["name"], size=8)

    svg_path = os.path.join(out_dir, "figure.svg")
    write_svg(svg_path, sv, title)

    result = {"status": "success",
              "input": {"image": os.path.basename(img_path), "size": [w, h],
                        "meta": os.path.basename(meta_path)},
              "calibration": {"plot_box": box, "axes": axes,
                              "box_source": "meta" if meta.get("plot_box") else "auto_detected"},
              "series": [{"name": s["name"], "type": s["type"], "n_points": s["n_points"]}
                         for s in series_out],
              "outputs": {"data": "data.csv (header: series,x,y)", "figure": "figure.svg"},
              "disclaimer": "恢复值为图片上可辨认数据的估读，不等于找回原始测量记录；SVG 为重绘矢量，未嵌入原位图",
              "notes": notes}
    json.dump(result, open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"status": "success", "series": len(series_out),
                      "points": sum(s["n_points"] for s in series_out),
                      "box_source": result["calibration"]["box_source"]}, ensure_ascii=False))
    return 0


def extract_colour(s, series_list):
    for sl in series_list:
        if sl.get("name") == s["name"]:
            return resolve_rgb(sl)
    return (255, 0, 0)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("usage: digitize.py <image> <meta.json> <output-dir>", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
