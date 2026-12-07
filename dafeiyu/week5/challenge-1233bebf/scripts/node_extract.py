#!/usr/bin/env python3
"""node_extract.py — 从关系图位图提取节点（连通域），供矢量重绘（纯标准库）。

用法：
  python node_extract.py <image.png|jpg> <outdir> [--bg 240] [--min-area 400] [--max-ratio 0.5]

原理：
  1. 解码 PNG/JPG → RGB 像素
  2. 背景判定：四角像素的众数颜色为背景
  3. 非背景像素做 4-邻接连通域（迭代 flood fill，避免递归深度）
  4. 过滤：面积 >= min_area，宽高都 < 图尺寸×max-ratio（排除整图边框/背景残留）
  5. 每个连通域输出：bbox、中心、面积、主色、以及裁剪片段文件（PNG）

输出：
  outdir/nodes.json   [{"id","bbox":[x0,y0,x1,y1],"cx","cy","area","color_rgb","clip":"clip_00.png"}]
  outdir/clip_00.png  节点片段（含原文字/样式）
"""
import argparse
import json
import os
import sys
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def load_image(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".png":
        from pngkit import read_png
        return read_png(path)
    if ext in (".jpg", ".jpeg"):
        try:
            import jpegkit
            return jpegkit.decode(path)
        except ImportError:
            raise RuntimeError("JPEG 需要 jpegkit.py 同目录")
    raise RuntimeError(f"unsupported image type {ext}")


def background_color(rows, w, h):
    """四角采样中位色（避免把浅色节点当背景）。"""
    samples = []
    for (x0, y0) in [(0, 0), (w - 6, 0), (0, h - 6), (w - 6, h - 6)]:
        for y in range(max(0, y0), min(h, y0 + 6)):
            for x in range(max(0, x0), min(w, x0 + 6)):
                px = rows[y][x]
                px = px if isinstance(px, list) else [px] * 3
                samples.append(px)
    samples.sort(key=lambda c: sum(c))
    return samples[len(samples) // 2]


def is_bg(px, bg, tol=12):
    px = px if isinstance(px, list) else [px] * 3
    return all(abs(px[i] - bg[i]) <= tol for i in range(3))


def erode_foreground(rows, w, h, bg, k=9):
    """两步：1) 建前景二值图；2) k×k 多数票腐蚀 —— 3px 细线被去除，色块节点保留。"""
    fg0 = [[0] * w for _ in range(h)]
    for y in range(h):
        row = rows[y]
        for x in range(w):
            if not is_bg(row[x], bg):
                fg0[y][x] = 1
    half = k // 2
    need = (k * k) * 2 // 3 + 1   # 2/3 多数票：稳去除 3px 细线与箭头头
    fg = [[0] * w for _ in range(h)]
    # 积分图加速窗口计数
    I = [[0] * (w + 1) for _ in range(h + 1)]
    for y in range(h):
        rowI = I[y + 1]
        prevI = I[y]
        fgrow = fg0[y]
        for x in range(w):
            rowI[x + 1] = rowI[x] + prevI[x + 1] - prevI[x] + fgrow[x]
    for y in range(h):
        y0, y1 = max(0, y - half), min(h, y + half + 1)
        for x in range(w):
            x0, x1 = max(0, x - half), min(w, x + half + 1)
            cnt = I[y1][x1] - I[y0][x1] - I[y1][x0] + I[y0][x0]
            if cnt >= need:
                fg[y][x] = 1
    return fg


def connected_components_mask(fg, w, h, min_area):
    """4-邻接连通域，返回 [(area, x0,y0,x1,y1, color_rgb, pixels_sample)]"""
    visited = bytearray(w * h)
    comps = []
    for sy in range(h):
        base = sy * w
        for sx in range(w):
            if visited[base + sx] or not fg[sy][sx]:
                visited[base + sx] = 1
                continue
            q = deque([(sx, sy)])
            visited[base + sx] = 1
            area = 0
            x0 = x1 = sx
            y0 = y1 = sy
            while q:
                x, y = q.popleft()
                area += 1
                x0, x1 = min(x0, x), max(x1, x)
                y0, y1 = min(y0, y), max(y1, y)
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        idx = ny * w + nx
                        if not visited[idx] and fg[ny][nx]:
                            visited[idx] = 1
                            q.append((nx, ny))
            if area < min_area:
                continue
            bw, bh = x1 - x0 + 1, y1 - y0 + 1
            if bw > w * 0.9 and bh > h * 0.9:
                continue
            comps.append({"area": area, "bbox": [x0, y0, x1, y1]})
    comps.sort(key=lambda c: -c["area"])
    return comps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("outdir")
    ap.add_argument("--bg", type=int, default=None, help="背景灰度阈值（缺省自动检测四角众数）")
    ap.add_argument("--min-area", type=int, default=300)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    w, h, mode, rows = load_image(a.image)
    bg = (a.bg, a.bg, a.bg) if a.bg else background_color(rows, w, h)
    fg = erode_foreground(rows, w, h, bg)
    comps = connected_components_mask(fg, w, h, a.min_area)

    from pngkit import write_png
    nodes = []
    for i, c in enumerate(comps):
        x0, y0, x1, y1 = c["bbox"]
        pad = 2
        cx0, cy0 = max(0, x0 - pad), max(0, y0 - pad)
        cx1, cy1 = min(w - 1, x1 + pad), min(h - 1, y1 + pad)
        clip = []
        for y in range(cy0, cy1 + 1):
            flat = bytearray()
            for x in range(cx0, cx1 + 1):
                px = rows[y][x]
                px = px if isinstance(px, list) else [px] * 3
                flat.extend(px)
            clip.append(bytes(flat))
        x0, y0, x1, y1 = c["bbox"]
        color_sum = [0, 0, 0]
        cn = 0
        for yy in range(y0, min(h, y1 + 1)):
            for xx in range(x0, min(w, x1 + 1)):
                px = rows[yy][xx]
                px = px if isinstance(px, list) else [px] * 3
                if not is_bg(px, bg):
                    for ci in range(3):
                        color_sum[ci] += px[ci]
                    cn += 1
        c["color"] = tuple(int(c_ / max(1, cn)) for c_ in color_sum)
        clip_name = f"clip_{i:02d}.png"
        write_png(os.path.join(a.outdir, clip_name), cx1 - cx0 + 1, cy1 - cy0 + 1, clip, "RGB")
        nodes.append({
            "id": f"N{i:02d}",
            "bbox": [x0, y0, x1, y1],
            "cx": round((x0 + x1) / 2, 1),
            "cy": round((y0 + y1) / 2, 1),
            "area": c["area"],
            "w": cx1 - cx0 + 1, "h": cy1 - cy0 + 1,
            "color_rgb": list(c["color"]),
            "clip": clip_name,
        })
    meta = {"image": os.path.basename(a.image), "size": [w, h],
            "background_rgb": list(bg), "n_nodes": len(nodes),
            "nodes": nodes,
            "usage": "节点片段 clip_*.png 保留原图文字与样式；由 Agent 读取片段识别标签文字后，"
                     "用 redraw.py 按 relations 清单重排并精确绘制箭头"}
    json.dump(meta, open(os.path.join(a.outdir, "nodes.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"nodes": len(nodes), "size": [w, h], "bg": list(bg)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
