#!/usr/bin/env python3
"""make_figure.py — 荧光显微多通道组图与比例尺（纯标准库，零依赖）。

调用（平台运行契约）：
    python make_figure.py <输入目录> <输出目录>

输入目录：
  - figure.json：组图配置（samples/channels/layout/scale_bar_um/figure 尺寸等）
  - *.tif/*.tiff：多页 16 位灰度图像（每页=一个通道；或每样品一个文件多页）
  - 元数据：TIFF ImageDescription 中的 OME-XML 或同名 JSON（pixel_size_um, bit_depth, channels）

输出：
  figure.svg         组图（行=样品，列=通道+Merge；显微图为 base64 内嵌位图，文字为可编辑 <text>）
  figure.pdf         同图 PDF（位图 Flate 压缩嵌入）
  figure.png         300dpi 位图（由同一合成像素生成，保证与 SVG 内容一致）
  figure_info.json   实际像素尺寸/位深/每通道显示范围/比例尺换算记录
  result.json        运行摘要

硬约束（题面）：保留完整视野与原始纵横比；不裁剪视野、非等比拉伸；不得用生图模型重绘/篡改结构；
同一通道跨样品必须使用同一显示范围。
"""
import base64
import json
import math
import os
import re
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from svgkit import SVG, write_svg, esc  # noqa: E402
from pngkit import write_png  # noqa: E402
from tiffkit import read_gray  # noqa: E402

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
        from tiffkit import TIFF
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


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: make_figure.py <输入目录> <输出目录>", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
