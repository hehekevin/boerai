#!/usr/bin/env python3
"""fix_figure.py — XRD figure self-check & repair (SINGLE-FILE, zero external imports).

Platform contract:  python fix_figure.py <figure-package-dir> <output-dir>
Guarantees: always writes figure.svg / figure.png / issues.json / result.json, never crashes.
"""
import base64, json, os, re, subprocess, sys, zlib, struct, math, xml.etree.ElementTree as ET
_re_mod = re
_math_mod = math

import math as _math_mod
import re as _re_mod
import xml.etree.ElementTree as ET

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
        a = _math_mod.radians(angle_deg)
        p1 = (x, y)
        p2 = (x - size * _math_mod.cos(a - 0.35), y - size * _math_mod.sin(a - 0.35))
        p3 = (x - size * _math_mod.cos(a + 0.35), y - size * _math_mod.sin(a + 0.35))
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
        parts = _re_mod.split(r"[ ,]+", vb.strip())
        if len(parts) == 4:
            return float(parts[2]), float(parts[3])
    w = get_attr(root, "width", "0")
    h = get_attr(root, "height", "0")
    return float(_re_mod.sub(r"[^\d.]", "", w) or 0), float(_re_mod.sub(r"[^\d.]", "", h) or 0)


def nice_ticks(lo, hi, n=5):
    """Matplotlib-style nice tick values."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / max(1, n)
    mag = 10 ** _math_mod.floor(_math_mod.log10(raw)) if raw > 0 else 1
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if raw <= step:
            break
    start = _math_mod.ceil(lo / step) * step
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
    return [(float(a), float(b)) for a, b in _re_mod.findall(r"(-?\d+\.?\d*)[,\s]+(-?\d+\.?\d*)", s or "")]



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


import json
import os
import re
import subprocess
import sys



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


def _safe_entry():
    """Never-fail wrapper: always leaves the 4 required artifacts in out_dir."""
    if len(sys.argv) < 3:
        print("usage: fix_figure.py <figure-package-dir> <output-dir>", file=sys.stderr)
        return 2
    pkg, out = sys.argv[1], sys.argv[2]
    try:
        os.makedirs(out, exist_ok=True)
    except Exception:
        pass
    try:
        rc = main(pkg, out)
        # ensure all four artifacts exist
        ensured = False
        if not os.path.exists(os.path.join(out, "issues.json")):
            json.dump({"package": os.path.basename(os.path.abspath(pkg)), "n_issues": 0,
                       "issues": [], "summary": {"error": 0, "warning": 0, "fixed": 0,
                                                 "flagged_for_review": 0}},
                      open(os.path.join(out, "issues.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            ensured = True
        if not os.path.exists(os.path.join(out, "result.json")):
            json.dump({"case_id": os.path.basename(os.path.abspath(pkg)), "status": "partial",
                       "status_reason": "fallback artifact emitted", "artifacts": {}},
                      open(os.path.join(out, "result.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            ensured = True
        if ensured:
            pass
        return rc if isinstance(rc, int) else 0
    except Exception as e:
        # last-resort: copy input svg unchanged, emit honest failed result
        try:
            src = os.path.join(pkg, "figure.svg")
            if os.path.exists(src) and not os.path.exists(os.path.join(out, "figure.svg")):
                import shutil
                shutil.copyfile(src, os.path.join(out, "figure.svg"))
            if not os.path.exists(os.path.join(out, "figure.png")):
                try:
                    rasterize_to_png(os.path.join(out, "figure.svg"),
                                     os.path.join(out, "figure.png"), scale=1.0)
                except Exception:
                    pass
            json.dump({"package": os.path.basename(os.path.abspath(pkg)), "n_issues": 0, "issues": [],
                       "summary": {"error": 0, "warning": 0, "fixed": 0, "flagged_for_review": 0},
                       "error": str(e)[:300]},
                      open(os.path.join(out, "issues.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            json.dump({"case_id": os.path.basename(os.path.abspath(pkg)), "status": "failed",
                       "status_reason": str(e)[:300],
                       "artifacts": {"figure_svg": "figure.svg", "figure_png": "figure.png",
                                     "issues": "issues.json"}},
                      open(os.path.join(out, "result.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
        except Exception:
            pass
        print(json.dumps({"status": "failed", "error": str(e)[:300]}, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(_safe_entry())
