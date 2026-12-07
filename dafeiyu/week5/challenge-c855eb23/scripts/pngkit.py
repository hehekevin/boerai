#!/usr/bin/env python3
"""pngkit — pure stdlib PNG encoder + decoder (8-bit RGB/gray, no interlace).

Encoder: write_png(path, width, height, pixels, mode='RGB'|'L')
Decoder: read_png(path) -> (width, height, mode, pixel_rows)
Also: svg_rasterize() minimal renderer for rects/lines/polylines/text-stub so
C-class challenges can produce PNG without third-party libs.
"""
import re
import struct
import zlib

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
    from svgkit import get_attr, local, svg_size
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
    from svgkit import parse_svg
    _, root = parse_svg(svg_path)
    W, H, canvas = rasterize_svg(root, scale=scale, bg=bg)
    rows = []
    for row in canvas:
        flat = bytearray()
        for px in row:
            flat.extend(px)
        rows.append(bytes(flat))
    return write_png(png_path, W, H, rows, "RGB")
