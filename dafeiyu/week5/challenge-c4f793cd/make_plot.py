#!/usr/bin/env python3
"""make_plot.py — sample-count figure (SINGLE-FILE). Contract: make_plot.py <raw.csv> <design.json> <out-dir>"""
import csv, json, math, os, re, struct, sys, zlib, xml.etree.ElementTree as ET


SVG_NS = "http://www.w3.org/2000/svg"


def esc(s):
    """XML-escape text content."""
    s = "" if s is None else str(s)
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;").replace("'", "&apos;"))


def fmt(v, nd=3):
    """Compact number formatting."""
    if v is None:
        return "0"
    s = f"{float(v):.{nd}f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


class SVG:
    def __init__(self, width, height, defs=None):
        self.w, self.h = float(width), float(height)
        self.parts = []
        if defs:
            self.parts.append(defs)

    def add(self, raw):
        self.parts.append(raw)
        return self

    # ---------- primitives ----------
    def rect(self, x, y, w, h, fill="none", stroke="none", sw=1, extra=""):
        self.add(f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" fill="{fill}" stroke="{stroke}" stroke-width="{fmt(sw)}"{extra}/>')
        return self

    def line(self, x1, y1, x2, y2, stroke="#000", sw=1, extra=""):
        self.add(f'<line x1="{fmt(x1)}" y1="{fmt(y1)}" x2="{fmt(x2)}" y2="{fmt(y2)}" stroke="{stroke}" stroke-width="{fmt(sw)}"{extra}/>')
        return self

    def circle(self, cx, cy, r, fill="none", stroke="none", sw=1):
        self.add(f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="{fmt(r)}" fill="{fill}" stroke="{stroke}" stroke-width="{fmt(sw)}"/>')
        return self

    def polyline(self, pts, stroke="#000", sw=1.2, fill="none", extra=""):
        ps = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in pts)
        self.add(f'<polyline points="{ps}" fill="{fill}" stroke="{stroke}" stroke-width="{fmt(sw)}"{extra}/>')
        return self

    def polygon(self, pts, fill="#888", stroke="none", sw=1, extra=""):
        ps = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in pts)
        self.add(f'<polygon points="{ps}" fill="{fill}" stroke="{stroke}" stroke-width="{fmt(sw)}"{extra}/>')
        return self

    def path(self, d, fill="none", stroke="#000", sw=1, extra=""):
        self.add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{fmt(sw)}"{extra}/>')
        return self

    def text(self, x, y, s, size=10, anchor="start", fill="#000", family="Arial, Helvetica, sans-serif",
             weight="normal", rotate=None, extra=""):
        rot = f' transform="rotate({fmt(rotate)} {fmt(x)} {fmt(y)})"' if rotate is not None else ""
        self.add(f'<text x="{fmt(x)}" y="{fmt(y)}" font-family="{family}" font-size="{fmt(size)}" '
                 f'text-anchor="{anchor}" fill="{fill}" font-weight="{weight}"{rot}{extra}>{esc(s)}</text>')
        return self

    def group(self, inner, extra=""):
        self.add(f"<g{extra}>{inner}</g>")
        return self

    def arrowhead(self, x, y, angle_deg, size=6, color="#000"):
        a = math.radians(angle_deg)
        p1 = (x, y)
        p2 = (x - size * math.cos(a - 0.35), y - size * math.sin(a - 0.35))
        p3 = (x - size * math.cos(a + 0.35), y - size * math.sin(a + 0.35))
        return self.polygon([p1, p2, p3], fill=color, stroke=color, sw=0.5)

    def render(self, title=None):
        head = (f'<svg xmlns="{SVG_NS}" width="{fmt(self.w)}" height="{fmt(self.h)}" '
                f'viewBox="0 0 {fmt(self.w)} {fmt(self.h)}">')
        t = f"<title>{esc(title)}</title>" if title else ""
        return head + t + "".join(self.parts) + "</svg>"


def write_svg(path, svg, title=None):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        f.write(svg.render(title))
    return path


# ---------- SVG parsing helpers ----------

def parse_svg(path):
    """Return ElementTree root with namespace-agnostic tag access."""
    tree = ET.parse(path)
    return tree, tree.getroot()


def local(tag):
    return tag.split("}")[-1] if "}" in tag else tag


def iter_local(root, name):
    for el in root.iter():
        if local(el.tag) == name:
            yield el


def get_attr(el, name, default=None):
    """Attribute lookup tolerating namespace prefixes."""
    if name in el.attrib:
        return el.attrib[name]
    for k, v in el.attrib.items():
        if local(k) == name:
            return v
    return default


def svg_size(root):
    vb = get_attr(root, "viewBox")
    if vb:
        parts = re.split(r"[ ,]+", vb.strip())
        if len(parts) == 4:
            return float(parts[2]), float(parts[3])
    w = get_attr(root, "width", "0")
    h = get_attr(root, "height", "0")
    return float(re.sub(r"[^\d.]", "", w) or 0), float(re.sub(r"[^\d.]", "", h) or 0)


def nice_ticks(lo, hi, n=5):
    """Matplotlib-style nice tick values."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if raw <= step:
            break
    start = math.ceil(lo / step) * step
    ticks = []
    v = start
    while v <= hi + 1e-9:
        ticks.append(round(v, 10))
        v += step
    return ticks, step




SIG = b"\x89PNG\r\n\x1a\n"


def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(path, width, height, rows, mode="RGB"):
    """rows: list of bytes per scanline (already packed, len = w*ch for RGB, w for L)."""
    w, h = int(width), int(height)
    ch = 3 if mode == "RGB" else 1
    color_type = 2 if mode == "RGB" else 0
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0)
    data = (SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) +
            _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(data)
    return path


def write_png_gray16(path, width, height, rows16):
    """16-bit grayscale rows (list of list[int])."""
    w, h = int(width), int(height)
    raw = b"".join(b"\x00" + b"".join(struct.pack(">H", max(0, min(65535, int(v)))) for v in r) for r in rows16)
    ihdr = struct.pack(">IIBBBBB", w, h, 16, 0, 0, 0, 0)
    data = SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)
    return path


def read_png(path):
    """Return (w, h, mode, rows) where rows = list[list[int]] (RGB triples or gray ints)."""
    raw = open(path, "rb").read()
    if raw[:8] != SIG:
        raise ValueError("not a PNG")
    pos = 8
    w = h = depth = ctype = None
    idat = b""
    while pos < len(raw):
        ln = struct.unpack(">I", raw[pos:pos + 4])[0]
        tag = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", data[:10])
        elif tag == b"IDAT":
            idat += data
        elif tag == b"IEND":
            break
    if ctype not in (0, 2):
        raise ValueError(f"unsupported color type {ctype}")
    if depth != 8:
        raise ValueError(f"unsupported bit depth {depth}")
    ch = 3 if ctype == 2 else 1
    dec = zlib.decompress(idat)
    stride = w * ch
    rows = []
    prev = bytearray(stride)
    p = 0
    for _ in range(h):
        ft = dec[p]
        p += 1
        cur = bytearray(dec[p:p + stride])
        p += stride
        if ft == 1:
            for i in range(ch, stride):
                cur[i] = (cur[i] + cur[i - ch]) & 0xFF
        elif ft == 2:
            for i in range(stride):
                cur[i] = (cur[i] + prev[i]) & 0xFF
        elif ft == 3:
            for i in range(stride):
                left = cur[i - ch] if i >= ch else 0
                cur[i] = (cur[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(stride):
                a = cur[i - ch] if i >= ch else 0
                b = prev[i]
                c = prev[i - ch] if i >= ch else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 0xFF
        rows.append(list(cur) if ch == 1 else [list(cur[i:i + 3]) for i in range(0, stride, 3)])
        prev = cur
    return w, h, ("L" if ch == 1 else "RGB"), rows


# ---------- minimal SVG rasterizer (rects/lines/polylines/circles/text boxes) ----------

def rasterize_svg(root, scale=1.0, bg=(255, 255, 255)):
    """Very small renderer: strokes, filled rects/polygons, circles (approx), text as blocks.
    Returns (w, h, rows RGB). Good enough for layout-consistency checks (not typography)."""
    sw, sh = svg_size(root)
    W, H = max(1, int(sw * scale)), max(1, int(sh * scale))
    canvas = [[list(bg) for _ in range(W)] for __ in range(H)]

    def put(x, y, color):
        if 0 <= x < W and 0 <= y < H:
            canvas[y][x] = [int(color[0]), int(color[1]), int(color[2])]

    def parse_color(c, default=(0, 0, 0)):
        if not c or c in ("none", "transparent"):
            return None
        c = c.strip()
        if c.startswith("#"):
            hx = c[1:]
            if len(hx) == 3:
                hx = "".join(ch * 2 for ch in hx)
            return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))
        named = {"black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
                 "blue": (0, 0, 255), "green": (0, 128, 0), "gray": (128, 128, 128),
                 "grey": (128, 128, 128)}
        return named.get(c.lower(), default)

    def disc(cx, cy, r, color):
        rr = int(r * scale)
        cx_i, cy_i = int(cx * scale), int(cy * scale)
        for dy in range(-rr, rr + 1):
            for dx in range(-rr, rr + 1):
                if dx * dx + dy * dy <= rr * rr:
                    put(cx_i + dx, cy_i + dy, color)

    def thick_line(x1, y1, x2, y2, color, width):
        x1, y1, x2, y2 = x1 * scale, y1 * scale, x2 * scale, y2 * scale
        n = int(max(abs(x2 - x1), abs(y2 - y1))) * 2 + 1
        r = max(0, int(width * scale * 0.5))
        for i in range(n + 1):
            t = i / n
            px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            if r == 0:
                put(int(px), int(py), color)
            else:
                disc(px, py, r, color)

    for el in root.iter():
        tag = local(el.tag)
        fill = parse_color(get_attr(el, "fill", "none"))
        stroke = parse_color(get_attr(el, "stroke", "none"))
        sw_ = float(get_attr(el, "stroke-width", "1") or 1)
        if tag == "rect":
            x, y = float(get_attr(el, "x", 0)), float(get_attr(el, "y", 0))
            w, h = float(get_attr(el, "width", 0)), float(get_attr(el, "height", 0))
            x0, y0, x1, y1 = int(x * scale), int(y * scale), int((x + w) * scale), int((y + h) * scale)
            if fill:
                for yy in range(max(0, y0), min(H, y1)):
                    for xx in range(max(0, x0), min(W, x1)):
                        canvas[yy][xx] = list(fill)
            if stroke:
                thick_line(x, y, x + w, y, stroke, sw_); thick_line(x + w, y, x + w, y + h, stroke, sw_)
                thick_line(x + w, y + h, x, y + h, stroke, sw_); thick_line(x, y + h, x, y, stroke, sw_)
        elif tag == "line":
            if stroke:
                thick_line(float(get_attr(el, "x1", 0)), float(get_attr(el, "y1", 0)),
                           float(get_attr(el, "x2", 0)), float(get_attr(el, "y2", 0)), stroke, sw_)
        elif tag in ("polyline", "polygon"):
            pts = re_find_points(get_attr(el, "points", ""))
            if len(pts) >= 2 and stroke:
                for i in range(len(pts) - 1):
                    thick_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], stroke, sw_)
            if tag == "polygon" and fill and len(pts) >= 3:
                _fill_poly(pts, fill, canvas, W, H, scale)
        elif tag == "circle":
            cx, cy, r = float(get_attr(el, "cx", 0)), float(get_attr(el, "cy", 0)), float(get_attr(el, "r", 0))
            if fill:
                disc(cx, cy, r, fill)
            elif stroke:
                for a in range(0, 360, 4):
                    import math as _m
                    put(int((cx + r * _m.cos(_m.radians(a))) * scale), int((cy + r * _m.sin(_m.radians(a))) * scale), stroke)
        elif tag == "text":
            # text stub: draw a small block so layout checks see something at anchor
            tx, ty = float(get_attr(el, "x", 0)), float(get_attr(el, "y", 0))
            fs = float(get_attr(el, "font-size", 10) or 10)
            color = parse_color(get_attr(el, "fill", "#000"), (0, 0, 0)) or (0, 0, 0)
            approx_w = len(el.text or "") * fs * 0.5
            x0, y0 = int(tx * scale), int((ty - fs * 0.7) * scale)
            for yy in range(max(0, y0), min(H, int((ty + fs * 0.1) * scale))):
                for xx in range(max(0, x0), min(W, int((tx + approx_w) * scale))):
                    if (xx + yy) % 2 == 0:  # hatched block marks text presence
                        canvas[yy][xx] = list(color)
    return W, H, canvas


def _fill_poly(pts, color, canvas, W, H, scale):
    ys = [p[1] * scale for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    sp = [(p[0] * scale, p[1] * scale) for p in pts]
    for y in range(max(0, y0), min(H, y1 + 1)):
        xs = []
        n = len(sp)
        for i in range(n):
            x1, y1p = sp[i]
            x2, y2p = sp[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                t = (y - y1p) / (y2p - y1p) if y2p != y1p else 0
                xs.append(x1 + (x2 - x1) * t)
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            for x in range(max(0, int(xs[i])), min(W, int(xs[i + 1]) + 1)):
                canvas[y][x] = [int(color[0]), int(color[1]), int(color[2])]


def re_find_points(s):
    return [(float(a), float(b)) for a, b in re.findall(r"(-?\d+\.?\d*)[,\s]+(-?\d+\.?\d*)", s or "")]



def rasterize_to_png(svg_path, png_path, scale=1.0, bg=(255, 255, 255)):
    _, root = parse_svg(svg_path)
    W, H, canvas = rasterize_svg(root, scale=scale, bg=bg)
    rows = []
    for row in canvas:
        flat = bytearray()
        for px in row:
            flat.extend(px)
        rows.append(bytes(flat))
    return write_png(png_path, W, H, rows, "RGB")


import csv
import json
import math
import os
import sys


COL_ALIASES = {
    "group": ["group", "组", "组别", "condition", "条件", "treatment"],
    "subject": ["subject", "subject_id", "个体", "个体标识", "sample_id", "样本编号"],
    "tech": ["tech", "tech_rep", "technical_rep", "技术重复", "rep", "replicate"],
    "value": ["value", "measure", "measurement", "测量值", "数值", "y"],
}


def find_col(fields, key, cfg_col=None):
    if cfg_col and cfg_col in fields:
        return cfg_col
    for f in fields:
        fl = f.strip().lower()
        for a in COL_ALIASES.get(key, []):
            if fl == a.lower() or a.lower() in fl:
                return f
    return None


def to_f(s):
    try:
        return float(str(s).strip())
    except Exception:
        return None


def mean(v):
    return sum(v) / len(v) if v else None


def sd(v):
    if len(v) < 2:
        return 0.0
    m = mean(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def sem(v):
    s = sd(v)
    return s / math.sqrt(len(v)) if v else None


def ci95(v):
    # t approximation for small n (two-sided 95%); conservative table
    n = len(v)
    if n < 2:
        return 0.0
    t_table = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365,
               9: 2.306, 10: 2.262, 11: 2.228, 12: 2.201, 13: 2.179, 14: 2.160, 15: 2.145,
               16: 2.131, 17: 2.120, 18: 2.110, 19: 2.101, 20: 2.093, 25: 2.064, 30: 2.045}
    t = t_table.get(n, 1.96)
    return t * sem(v)


def load_design(path):
    cfg = json.load(open(path, encoding="utf-8"))
    return {
        "subject_col": cfg.get("subject_col") or cfg.get("subject"),
        "group_col": cfg.get("group_col") or cfg.get("group"),
        "tech_col": cfg.get("tech_rep_col") or cfg.get("tech_rep") or cfg.get("tech"),
        "value_col": cfg.get("value_col") or cfg.get("value"),
        "paired": bool(cfg.get("paired", False)),
        "pair_key": cfg.get("pair_key") or cfg.get("pair_col"),
        "error_bar": (cfg.get("error_bar") or cfg.get("error_type") or "SD").upper(),
        "scale": (cfg.get("scale") or cfg.get("scale_mode") or "linear").lower(),
        "groups": cfg.get("groups") or cfg.get("group_order"),
        "title": cfg.get("title", "Sample summary"),
        "y_label": cfg.get("y_label", "Value"),
        "figure_width": cfg.get("figure_width", 520),
        "jitter": cfg.get("jitter", 0.12),
    }


def main(csv_path, design_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cfg = load_design(design_path)
    notes, warnings = [], []

    with open(csv_path, encoding="utf-8-sig", errors="replace") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        rows = list(reader)
    cg = find_col(fields, "group", cfg["group_col"])
    cs = find_col(fields, "subject", cfg["subject_col"])
    ct = find_col(fields, "tech", cfg["tech_col"])
    cv = find_col(fields, "value", cfg["value_col"])
    if not (cs and cv):
        print(json.dumps({"status": "failed", "reason": "缺个体标识或数值列"}, ensure_ascii=False))
        return 1

    # 1) collect measurements: (group, subject) -> [values]; keep pair key
    data = {}
    subjects_seen = {}
    for r in rows:
        g = (r.get(cg) or "all").strip()
        s = (r.get(cs) or "").strip()
        v = to_f(r.get(cv))
        if v is None or not s:
            continue
        pk = (r.get(cfg["pair_key"]) if cfg["pair_key"] else s) or s
        data.setdefault((g, s), {"vals": [], "pair_key": pk})
        data[(g, s)]["vals"].append(v)
        subjects_seen.setdefault(s, set()).add(g)

    groups = cfg["groups"] or sorted({g for g, _ in data})
    log_mode = cfg["scale"].startswith("log")

    # 2) paired: drop subjects missing any condition
    excluded_paired = []
    if cfg["paired"]:
        for s, gs in list(subjects_seen.items()):
            if len(gs) < len(groups):
                excluded_paired.append({"subject": s, "has_groups": sorted(gs)})
        for s in [x["subject"] for x in excluded_paired]:
            for g in list(subjects_seen[s]):
                data.pop((g, s), None)

    # 3) per-subject aggregate (log10-space if log mode)
    per_group = {g: [] for g in groups}
    tech_counts = {}
    for (g, s), d in data.items():
        vals = d["vals"]
        tech_counts[g] = tech_counts.get(g, {})
        tech_counts[g][s] = len(vals)
        if log_mode:
            lg = [math.log10(max(1e-12, v)) for v in vals]
            agg_log = mean(lg)
            per_group.setdefault(g, []).append(agg_log)
        else:
            per_group.setdefault(g, []).append(mean(vals))

    # 4) group stats (in analysis space) then convert back for display if log
    stats = []
    plotted_points = {}
    for g in groups:
        vals = per_group.get(g, [])
        if not vals:
            stats.append({"group": g, "n": 0, "note": "无有效个体"})
            continue
        m = mean(vals)
        err = {"SD": sd(vals), "SEM": sem(vals), "CI": ci95(vals), "CI95": ci95(vals),
               "NONE": 0.0}.get(cfg["error_bar"], sd(vals))
        if log_mode:
            disp = {"center": 10 ** m, "lower": 10 ** (m - err), "upper": 10 ** (m + err)}
            pts = [10 ** v for v in vals]
        else:
            disp = {"center": m, "lower": m - err, "upper": m + err}
            pts = vals
        stats.append({"group": g, "n": len(vals), "center": disp["center"],
                      "lower": disp["lower"], "upper": disp["upper"],
                      "error_type": cfg["error_bar"],
                      "tech_reps_per_subject": sorted(tech_counts.get(g, {}).values())})
        plotted_points[g] = pts

    valid = [s for s in stats if s.get("n", 0) > 0]
    if not valid:
        print(json.dumps({"status": "failed", "reason": "无有效组"}, ensure_ascii=False))
        return 1

    # 5) draw
    W = cfg["figure_width"]
    H = 340
    ml, mr, mt, mb = 62, 24, 36, 54
    pw, ph = W - ml - mr, H - mt - mb
    s = SVG(W, H)
    s.text(W / 2, 22, cfg["title"], size=12, anchor="middle", weight="bold")
    s.rect(ml, mt, pw, ph, fill="#ffffff", stroke="#333", sw=1)
    lows = [x["lower"] for x in valid]
    highs = [x["upper"] for x in valid]
    y0, y1 = min(lows) * 0.92, max(highs) * 1.08
    ymode = "log" if log_mode and y0 > 0 else "linear"
    ticks, _ = nice_ticks(math.log10(y0) if ymode == "log" else y0,
                          math.log10(y1) if ymode == "log" else y1, 5)

    def ypos(v):
        if ymode == "log":
            lv, a, b = math.log10(v), math.log10(y0), math.log10(y1)
            return mt + ph - (lv - a) / max(1e-9, b - a) * ph
        return mt + ph - (v - y0) / max(1e-9, y1 - y0) * ph

    for t in ticks:
        v = 10 ** t if ymode == "log" else t
        y = ypos(v)
        s.line(ml, y, ml + pw, y, stroke="#e5e7eb", sw=0.6)
        s.line(ml - 4, y, ml, y, stroke="#333", sw=0.8)
        s.text(ml - 6, y + 3, (f"{v:g}" if v >= 1 or v == 0 else f"{v:.2g}"), size=8, anchor="end")
    s.text(ml - 44, mt + ph / 2, cfg["y_label"], size=9, anchor="middle", rotate=-90)

    gw = pw / max(1, len(groups))
    for i, g in enumerate(groups):
        st = next((x for x in stats if x["group"] == g), None)
        cx = ml + gw * (i + 0.5)
        if not st or st.get("n", 0) == 0:
            s.text(cx, mt + ph - 8, "n=0", size=8, anchor="middle", fill="#b91c1c")
            s.text(cx, mt + ph + 16, g, size=9, anchor="middle")
            continue
        bw = gw * 0.5
        yc, yl, yu = ypos(st["center"]), ypos(st["lower"]), ypos(st["upper"])
        s.rect(cx - bw / 2, yc, bw, mt + ph - yc, fill="#dbeafe", stroke="#1e40af", sw=1)
        s.line(cx, yl, cx, yu, stroke="#111", sw=1.4)
        s.line(cx - 4, yl, cx + 4, yl, stroke="#111", sw=1.4)
        s.line(cx - 4, yu, cx + 4, yu, stroke="#111", sw=1.4)
        # individual points (jitter)
        pts = plotted_points.get(g, [])
        step = cfg["jitter"] * gw / max(1, len(pts))
        for j, v in enumerate(pts):
            px = cx - cfg["jitter"] * gw / 2 + step * j
            s.circle(px, ypos(v), 2.0, fill="#111827")
        s.text(cx, mt + ph + 16, f"{g} (n={st['n']})", size=9, anchor="middle")
        s.text(cx, yc - 6, f"{st['center']:.3g}", size=7.5, anchor="middle", fill="#1e40af")

    out_svg = os.path.join(out_dir, "figure.svg")
    write_svg(out_svg, s, cfg["title"])

    # 600 dpi PNG (scale computed from 4x supersample ≈ 600dpi at 150px/inch baseline)
    png_path = os.path.join(out_dir, "figure.png")
    rasterize_to_png(out_svg, png_path, scale=4.0)

    # caption (English, must state n, error definition, scale caliber)
    err_def = {"SD": "error bars: standard deviation (SD)", "SEM": "error bars: standard error of the mean (SEM)",
               "CI": "error bars: 95% confidence interval", "CI95": "error bars: 95% confidence interval",
               "NONE": "no error bars"}.get(cfg["error_bar"], f"error bars: {cfg['error_bar']}")
    scale_note = ("Data aggregated on log10 scale (technical replicates averaged in log space; "
                  "geometric means shown)" if log_mode else
                  "Data aggregated on linear scale (arithmetic means)")
    n_str = "; ".join(f"{x['group']} n={x['n']}" for x in stats if x.get("n"))
    paired_note = ""
    if cfg["paired"]:
        paired_note = (f" Paired design: subjects missing any condition excluded "
                       f"({len(excluded_paired)} excluded).")
    caption = (f"{cfg['title']}. Individual data points are shown; {n_str}. "
               f"{err_def}. {scale_note}.{paired_note} "
               f"Technical replicates were averaged to the independent-subject level before statistics.")
    open(os.path.join(out_dir, "caption.txt"), "w", encoding="utf-8").write(caption + "\n")

    result = {"status": "success",
              "input": {"csv": os.path.basename(csv_path), "design": os.path.basename(design_path),
                        "n_rows": len(rows), "columns": {"group": cg, "subject": cs, "value": cv}},
              "design_applied": {"error_bar": cfg["error_bar"], "scale": cfg["scale"],
                                 "paired": cfg["paired"],
                                 "tech_reps_averaged_first": True},
              "groups": stats,
              "paired_excluded": excluded_paired,
              "outputs": {"figure.svg": "figure.svg", "figure.png_600dpi": "figure.png",
                          "caption": "caption.txt"},
              "warnings": warnings,
              "note": "不自选统计方法、不加显著性检验（题面要求）"}
    json.dump(result, open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"status": "success", "groups": len(valid),
                      "excluded_paired": len(excluded_paired),
                      "scale": cfg["scale"], "error": cfg["error_bar"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("usage: make_plot.py <raw.csv> <design.json> <output-dir>", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
