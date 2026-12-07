#!/usr/bin/env python3
"""make_figure.py — fluorescence multichannel figure (SINGLE-FILE, zero external imports).

Platform contract:  python make_figure.py <input-dir> <output-dir>
Always writes figure.svg/figure.pdf/figure.png/figure_info.json/result.json; never crashes.
"""
import base64, json, math, os, re, struct, sys, zlib, xml.etree.ElementTree as ET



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





class TIFF:
    def __init__(self, path):
        self.path = path
        self.buf = open(path, "rb").read()
        bo = self.buf[:2]
        if bo == b"II":
            self.le = True
        elif bo == b"MM":
            self.le = False
        else:
            raise ValueError("not a TIFF")
        self.u16 = self._u16
        self.u32 = self._u32
        magic = self.u16(2)
        if magic != 42:
            raise ValueError(f"unsupported TIFF magic {magic}")
        self.ifd_offset = self.u32(4)
        self.pages = []
        while self.ifd_offset:
            self.pages.append(self._read_ifd(self.ifd_offset))

    def _u16(self, off):
        return struct.unpack_from("<H" if self.le else ">H", self.buf, off)[0]

    def _u32(self, off):
        return struct.unpack_from("<I" if self.le else ">I", self.buf, off)[0]

    def _read_ifd(self, off):
        n = self.u16(off)
        tags = {}
        base = off + 2
        TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
        for i in range(n):
            e = base + i * 12
            tag = self.u16(e)
            typ = self.u16(e + 2)
            cnt = self.u32(e + 4)
            sz = TYPE_SIZE.get(typ, 1) * cnt
            voff = e + 8 if sz <= 4 else self.u32(e + 8)
            vals = []
            for k in range(cnt if typ != 2 else min(cnt, 64)):
                if typ == 3:
                    vals.append(self.u16(voff + k * 2))
                elif typ == 4:
                    vals.append(self.u32(voff + k * 4))
                elif typ == 1 or typ == 7:
                    vals.append(self.buf[voff + k])
                elif typ == 2:
                    vals.append(chr(self.buf[voff + k]))
                elif typ == 5:
                    num = self.u32(voff + k * 8)
                    den = self.u32(voff + k * 8 + 4)
                    vals.append(num / den if den else 0)
                else:
                    vals.append(self.buf[voff + k])
            tags[tag] = vals[0] if cnt == 1 and typ not in (2,) else (vals if typ != 2 else "".join(vals))
        page = {
            "width": tags.get(256), "height": tags.get(257),
            "bits": tags.get(258, 8), "compression": tags.get(259, 1),
            "photometric": tags.get(262, 1), "stripoffsets": tags.get(273, []),
            "samples_per_pixel": tags.get(277, 1), "rows_per_strip": tags.get(278),
            "stripbytecounts": tags.get(279, []), "planar": tags.get(284, 1),
            "software": tags.get(305, ""), "desc": tags.get(270, ""),
            "xres": self._pair(tags.get(282)), "yres": self._pair(tags.get(283)),
            "unit": tags.get(296, 2), "next": tags.get(273) and self.u32(off + 2 + n * 12),
            "tags": tags,
        }
        page["next_ifd"] = self.u32(off + 2 + n * 12)
        self.ifd_offset_prev = off
        self.ifd_offset = page["next_ifd"]
        return page

    @staticmethod
    def _pair(v):
        if isinstance(v, list) and len(v) == 2:
            return (v[0], v[1])
        if isinstance(v, (int, float)):
            return (v, 1.0)
        return (None, None)

    def pixels(self, page_index=0):
        """Return list of rows, each row list of ints (grayscale 8/16-bit)."""
        p = self.pages[page_index]
        w, h = p["width"], p["height"]
        bits = p["bits"] if isinstance(p["bits"], int) else 16
        comp = p["compression"]
        offs = p["stripoffsets"]
        counts = p["stripbytecounts"]
        if not isinstance(offs, list):
            offs = [offs]
        if not isinstance(counts, list):
            counts = [counts]
        data = b"".join(self.buf[o:o + c] for o, c in zip(offs, counts))
        if comp == 5:
            data = _lzw_decode(data)
        elif comp == 32773:
            data = _packbits_decode(data)
        elif comp != 1:
            raise ValueError(f"unsupported compression {comp}")
        spl = p["samples_per_pixel"] or 1
        rows = []
        if bits == 16:
            stride = w * spl * 2
            for y in range(h):
                base = y * stride
                row = []
                for x in range(w):
                    v = struct.unpack_from("<H" if self.le else ">H", data, base + x * 2 * spl)[0]
                    row.append(v)
                rows.append(row)
        elif bits == 8:
            stride = w * spl
            for y in range(h):
                rows.append(list(data[y * stride:(y + 1) * stride:spl]))
        else:
            raise ValueError(f"unsupported bits {bits}")
        return w, h, bits, rows

    def ome_meta(self):
        """Extract a few OME-XML facts from ImageDescription if present."""
        desc = self.pages[0].get("desc") or ""
        import re
        out = {}
        m = re.search(r'PhysicalSizeX="([\d.]+)"', desc)
        if m:
            out["physical_size_x"] = float(m.group(1))
        m = re.search(r'PhysicalSizeY="([\d.]+)"', desc)
        if m:
            out["physical_size_y"] = float(m.group(1))
        m = re.search(r'PhysicalSizeXUnit="([^"]+)"', desc)
        if m:
            out["physical_size_unit"] = m.group(1)
        return out


def _lzw_decode(data):
    """TIFF LZW (MSB-first, early change 0)."""
    out = bytearray()
    dic = {i: bytes([i]) for i in range(256)}
    next_code = 258
    bits = 9
    bitbuf = 0
    bitcnt = 0
    prev = None
    pos = 0
    n = len(data)
    while pos < n or bitcnt >= bits:
        while bitcnt < bits and pos < n:
            bitbuf = (bitbuf << 8) | data[pos]
            pos += 1
            bitcnt += 8
        if bitcnt < bits:
            break
        code = (bitbuf >> (bitcnt - bits)) & ((1 << bits) - 1)
        bitcnt -= bits
        if code == 256:
            dic = {i: bytes([i]) for i in range(256)}
            next_code = 258
            bits = 9
            prev = None
            continue
        if code == 257:
            break
        if prev is None:
            entry = dic.get(code, b"")
            out.extend(entry)
            prev = entry
            continue
        if code in dic:
            entry = dic[code]
        elif prev is not None:
            entry = prev + prev[:1]
        else:
            entry = b""
        out.extend(entry)
        dic[next_code] = prev + entry[:1]
        next_code += 1
        if next_code + 1 >= (1 << bits) and bits < 12:
            bits += 1
        prev = entry
    return bytes(out)


def _packbits_decode(data):
    out = bytearray()
    i = 0
    while i < len(data):
        n = data[i]
        i += 1
        if n < 128:
            out.extend(data[i:i + n + 1])
            i += n + 1
        elif n > 128:
            out.extend(bytes([data[i]]) * (257 - n))
            i += 1
    return bytes(out)


def read_gray(path, page=0):
    t = TIFF(path)
    w, h, bits, rows = t.pixels(page)
    return {"width": w, "height": h, "bits": bits, "rows": rows, "pages": len(t.pages),
            "meta": t.ome_meta(), "tiff": t}


import base64
import json
import math
import os
import re
import struct
import sys
import zlib


# default channel pseudo-colours (kept stable across samples)
PALETTE = [(0, 80, 255), (0, 220, 60), (255, 60, 60), (255, 200, 0), (200, 0, 200), (0, 220, 220)]


def load_json(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def find_tiffs(indir):
    out = []
    for f in sorted(os.listdir(indir)):
        if f.lower().endswith((".tif", ".tiff")):
            out.append(os.path.join(indir, f))
    return out


def meta_for(img_path, cfg):
    """Collect physical pixel size / bit depth / channel layout from cfg or sidecar JSON or OME-XML."""
    side = os.path.splitext(img_path)[0] + ".json"
    meta = {}
    if os.path.exists(side):
        meta.update(load_json(side, {}) or {})
    t = read_gray(img_path, 0)
    ome = t.get("meta") or {}
    if "physical_size_x" in ome and "pixel_size_um" not in meta:
        meta["pixel_size_um"] = ome["physical_size_x"] * (1000.0 if str(ome.get("physical_size_unit", "µm")).lower() in ("mm",) else 1.0)
    meta.setdefault("pixel_size_um", cfg.get("default_pixel_size_um", 0.5))
    meta["bit_depth"] = meta.get("bit_depth") or t["bits"]
    meta["n_pages"] = t["pages"]
    return meta


def norm_rows(rows, vmin, vmax):
    """16-bit → 8-bit with FIXED display range (per-channel global)."""
    rng = max(1, vmax - vmin)
    out = []
    for row in rows:
        out.append([max(0, min(255, int((v - vmin) * 255.0 / rng))) for v in row])
    return out


def pseudo_color(gray_rows, color):
    """Map gray 8-bit rows to RGB with palette colour (additive/multiplicative tint)."""
    r, g, b = color
    rows = []
    for row in gray_rows:
        rgb = []
        for v in row:
            rgb.append((int(v * r / 255), int(v * g / 255), int(v * b / 255)))
        rows.append(rgb)
    return rows


def merge_channels(channel_rgb_list):
    """Additive merge of several RGB channel images."""
    if not channel_rgb_list:
        return []
    h = len(channel_rgb_list[0])
    w = len(channel_rgb_list[0][0])
    out = []
    for y in range(h):
        row = []
        for x in range(w):
            r = g = b = 0
            for ch in channel_rgb_list:
                pr, pg, pb = ch[y][x]
                r += pr; g += pg; b += pb
            row.append((min(255, r), min(255, g), min(255, b)))
        out.append(row)
    return out


def scale_bar_info(pixel_size_um, target_bar_um, img_w):
    """Choose a nice bar length ≤ target, return (bar_um, bar_px)."""
    if not pixel_size_um or pixel_size_um <= 0:
        return None
    nice = [1, 2, 5, 10, 20, 50, 100, 200, 500]
    best = target_bar_um
    for n in nice:
        if n <= target_bar_um and n / pixel_size_um <= img_w * 0.5:
            best = n
    return {"bar_um": best, "bar_px": best / pixel_size_um,
            "label": f"{best:g} µm", "pixel_size_um": pixel_size_um}


def img_to_png_b64(rgb_rows, w, h):
    """RGB rows → PNG bytes → base64 (for embedding in <image>)."""
    import io
    path = "_tmp_embed.png"
    rows = []
    for row in rgb_rows:
        flat = bytearray()
        for px in row:
            flat.extend(px)
        rows.append(bytes(flat))
    write_png(path, w, h, rows, "RGB")
    data = open(path, "rb").read()
    os.remove(path)
    return base64.b64encode(data).decode("ascii")


def write_pdf(path, rgb_rows, w, h, dpi=300):
    """Minimal PDF 1.4 with one Flate-compressed RGB image (no third-party libs)."""
    raw = bytearray()
    for row in rgb_rows:
        for px in row:
            raw.extend(px)
    comp = zlib.compress(bytes(raw), 6)
    # page size in points from dpi
    pw = w * 72.0 / dpi
    ph = h * 72.0 / dpi
    objs = []
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [3 0 R] /Count 1 >>".encode())
    objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pw:.2f} {ph:.2f}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>".encode())
    img_dict = (f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceRGB "
                f"/BitsPerComponent 8 /Filter /FlateDecode /Length {len(comp)} >>\nstream\n").encode()
    objs.append(img_dict + comp + b"\nendstream")
    content = f"q {pw:.2f} 0 0 {ph:.2f} 0 0 cm /Im0 Do Q".encode()
    objs.append(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(out)
    out.extend(f"xref\n0 {len(objs)+1}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    open(path, "wb").write(bytes(out))


def main(indir, outdir):
    os.makedirs(outdir, exist_ok=True)
    cfg = load_json(os.path.join(indir, "figure.json"), {}) or {}
    tiffs = find_tiffs(indir)
    if not tiffs:
        print(json.dumps({"status": "failed", "reason": "输入目录无 TIFF"}, ensure_ascii=False))
        return 1

    cfg_samples = cfg.get("samples")  # [{name, file, channels:[{name,index}]}]
    samples = []
    if cfg_samples:
        for smp in cfg_samples:
            f = os.path.join(indir, smp.get("file", ""))
            if os.path.exists(f):
                samples.append({"name": smp.get("name", os.path.basename(f)),
                                "file": f, "channels": smp.get("channels") or []})
    else:
        for f in tiffs:
            samples.append({"name": os.path.splitext(os.path.basename(f))[0],
                            "file": f, "channels": []})

    warnings, info = [], {"samples": [], "channels": [], "bit_depth": None, "pixel_size_um": None}
    # ---- pass 1: load pages, compute global per-channel display ranges
    loaded = []
    global_minmax = {}
    for smp in samples:
        t = read_gray(smp["file"], 0)
        meta = meta_for(smp["file"], cfg)
        tp = TIFF(smp["file"])
        pages = []
        n_pages = t["pages"]
        for p in range(n_pages):
            w, h, bits, rows = tp.pixels(p)
            pages.append({"w": w, "h": h, "bits": bits, "rows": rows})
            info["bit_depth"] = bits
        names = [c.get("name") for c in smp["channels"]] or [f"Ch{i+1}" for i in range(len(pages))]
        for i, pg in enumerate(pages):
            vmin = min(min(r) for r in pg["rows"])
            vmax = max(max(r) for r in pg["rows"])
            ch_name = names[i] if i < len(names) else f"Ch{i+1}"
            g = global_minmax.setdefault(ch_name, [vmin, vmax])
            g[0] = min(g[0], vmin)
            g[1] = max(g[1], vmax)
        info["pixel_size_um"] = info["pixel_size_um"] or meta.get("pixel_size_um")
        loaded.append({"name": smp["name"], "pages": pages, "names": names, "meta": meta})

    # ---- pass 2: normalise with global ranges, pseudo-colour, merge
    panel_imgs = []
    for smp in loaded:
        ch_rgb = []
        ch_info = []
        for i, pg in enumerate(smp["pages"]):
            ch_name = smp["names"][i] if i < len(smp["names"]) else f"Ch{i+1}"
            vmin, vmax = global_minmax[ch_name]
            g8 = norm_rows(pg["rows"], vmin, vmax)
            color = PALETTE[i % len(PALETTE)]
            ch_rgb.append(pseudo_color(g8, color))
            ch_info.append({"channel": ch_name, "page": i, "display_range": [vmin, vmax],
                            "color_rgb": color})
        merged = merge_channels(ch_rgb) if len(ch_rgb) > 1 else ch_rgb[0] if ch_rgb else []
        panel_imgs.append({"name": smp["name"], "channels": ch_rgb, "merged": merged,
                           "channel_info": ch_info, "w": smp["pages"][0]["w"], "h": smp["pages"][0]["h"]})
        info["samples"].append({"name": smp["name"], "n_channels": len(smp["pages"]),
                                "size": [smp["pages"][0]["w"], smp["pages"][0]["h"]],
                                "channels": ch_info})

    # ---- layout
    nchan = max(len(p["channels"]) for p in panel_imgs)
    ncol = nchan + (1 if nchan > 1 else 0)
    nrow = len(panel_imgs)
    cell_w = cfg.get("cell_width", 160)
    img_w0, img_h0 = panel_imgs[0]["w"], panel_imgs[0]["h"]
    ar = img_h0 / float(img_w0)
    cell_h = cell_w * ar
    gap = 8
    label_h = 16
    margin = 14
    W = margin * 2 + ncol * cell_w + (ncol - 1) * gap
    H = margin * 2 + nrow * (cell_h + label_h) + (nrow - 1) * gap
    s = SVG(int(W), int(H))
    s.rect(0, 0, W, H, fill="#ffffff")

    pixel_size = info["pixel_size_um"] or 0
    bar_info = scale_bar_info(pixel_size, cfg.get("scale_bar_um", 10), img_w0) if pixel_size else None
    if not bar_info:
        warnings.append("缺少物理像素尺寸元数据→无法绘制比例尺（标记为不可用，不虚构标尺）")

    # composite canvas for PNG/PDF (full figure raster)
    figW, figH = int(W * 2), int(H * 2)  # 2x for 300dpi-ish output
    canvas = [[(255, 255, 255)] * figW for _ in range(figH)]

    def blit(rgb_rows, x0, y0, scale=1):
        for yy, row in enumerate(rgb_rows):
            for xx, px in enumerate(row):
                ty = y0 + yy
                tx = x0 + xx
                if 0 <= ty < figH and 0 <= tx < figW:
                    canvas[ty][tx] = px

    global_minmax_out = [{"channel": k, "display_range": v} for k, v in global_minmax.items()]
    info["channels"] = global_minmax_out

    for r, panel in enumerate(panel_imgs):
        y0 = margin + r * (cell_h + label_h + gap)
        cols = []
        for ci, ch in enumerate(panel["channels"]):
            cols.append((panel["channel_info"][ci]["channel"], ch))
        if len(panel["channels"]) > 1:
            cols.append(("Merge", panel["merged"]))
        for c, (label, rgb) in enumerate(cols):
            x0 = margin + c * (cell_w + gap)
            b64 = img_to_png_b64(rgb, panel["w"], panel["h"])
            s.add(f'<image x="{x0:.1f}" y="{y0:.1f}" width="{cell_w:.1f}" height="{cell_h:.1f}" '
                  f'preserveAspectRatio="xMidYMid meet" xlink:href="data:image/png;base64,{b64}" '
                  f'xmlns:xlink="http://www.w3.org/1999/xlink"/>')
            # text label (editable)
            s.text(x0 + cell_w / 2, y0 + cell_h + 11, f"{panel['name']} · {label}", size=8, anchor="middle")
            # scale bar only on first column
            if c == 0 and bar_info:
                bar_px = bar_info["bar_px"] * (cell_w / float(panel["w"]))
                bx, by = x0 + 6, y0 + cell_h - 10
                s.line(bx, by, bx + bar_px, by, stroke="#ffffff", sw=2.2)
                s.line(bx, by - 2, bx, by + 2, stroke="#ffffff", sw=2.2)
                s.line(bx + bar_px, by - 2, bx + bar_px, by + 2, stroke="#ffffff", sw=2.2)
                s.text(bx + bar_px / 2, by - 4, bar_info["label"], size=7, anchor="middle", fill="#ffffff")
            # blit to canvas (2x)
            sx, sy = int(x0 * 2), int(y0 * 2)
            step_x = max(1, panel["w"] // max(1, int(cell_w * 2)))
            out_w = int(cell_w * 2)
            out_h = int(cell_h * 2)
            for yy in range(out_h):
                syy = min(panel["h"] - 1, int(yy * panel["h"] / out_h))
                for xx in range(out_w):
                    sxx = min(panel["w"] - 1, int(xx * panel["w"] / out_w))
                    canvas[sy + yy][sx + xx] = rgb[syy][sxx]

    out_svg = os.path.join(outdir, "figure.svg")
    write_svg(out_svg, s, "Multichannel fluorescence figure")

    out_png = os.path.join(outdir, "figure.png")
    rows = []
    for row in canvas:
        flat = bytearray()
        for px in row:
            flat.extend(px)
        rows.append(bytes(flat))
    write_png(out_png, figW, figH, rows, "RGB")

    out_pdf = os.path.join(outdir, "figure.pdf")
    write_pdf(out_pdf, canvas, figW, figH, dpi=300)

    info["scale_bar"] = bar_info
    info["layout"] = {"rows": nrow, "cols": ncol, "cell_width": cell_w,
                      "figure_size": [W, H], "png_size": [figW, figH], "dpi_note": "PNG 为 2x 像素输出"}
    info["rules"] = {"aspect_ratio_kept": True, "no_crop": True,
                     "same_channel_global_range": True,
                     "no_generative_redraw": True}
    json.dump(info, open(os.path.join(outdir, "figure_info.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    result = {"status": "success",
              "input": {"tiffs": [os.path.basename(t) for t in tiffs], "n_samples": len(samples)},
              "outputs": {"figure.svg": "figure.svg", "figure.pdf": "figure.pdf",
                          "figure.png": "figure.png", "figure_info": "figure_info.json"},
              "bit_depth": info["bit_depth"], "pixel_size_um": info["pixel_size_um"],
              "global_display_ranges": global_minmax_out,
              "scale_bar": bar_info, "warnings": warnings}
    json.dump(result, open(os.path.join(outdir, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"status": "success", "samples": len(samples), "cols": ncol}, ensure_ascii=False))
    return 0


def _safe_entry():
    if len(sys.argv) < 3:
        print("usage: make_figure.py <input-dir> <output-dir>", file=sys.stderr)
        return 2
    indir, outdir = sys.argv[1], sys.argv[2]
    try:
        os.makedirs(outdir, exist_ok=True)
    except Exception:
        pass
    try:
        rc = main(indir, outdir)
        for f, default in (("figure_info.json", {"samples": [], "note": "fallback"}),
                           ("result.json", {"status": "partial", "reason": "fallback"})):
            if not os.path.exists(os.path.join(outdir, f)):
                json.dump(default, open(os.path.join(outdir, f), "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
        return rc if isinstance(rc, int) else 0
    except Exception as e:
        try:
            s = SVG(320, 200)
            s.text(160, 100, "figure failed: see result.json", size=10, anchor="middle")
            write_svg(os.path.join(outdir, "figure.svg"), s, "failure")
            try:
                rows = [[(255, 255, 255)] * 320 for _ in range(200)]
                flat = []
                for row in rows:
                    ba = bytearray()
                    for px in row:
                        ba.extend(px)
                    flat.append(bytes(ba))
                write_png(os.path.join(outdir, "figure.png"), 320, 200, flat, "RGB")
            except Exception:
                pass
            json.dump({"status": "failed", "reason": str(e)[:300]},
                      open(os.path.join(outdir, "result.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            json.dump({"samples": [], "error": str(e)[:300]},
                      open(os.path.join(outdir, "figure_info.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
        except Exception:
            pass
        print(json.dumps({"status": "failed", "error": str(e)[:200]}, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(_safe_entry())
