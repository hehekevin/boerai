#!/usr/bin/env python3
"""redraw.py — 按正确关系清单重排节点并精确绘制箭头（矢量+位图混合，纯标准库）。

用法：
  python redraw.py <nodes.json> <relations.json> <outdir> [--portrait] [--canvas WxH]

nodes.json：node_extract.py 产物（节点 bbox/中心/clip 片段）
relations.json：
  {"relations":[{"from":"N00","to":"N02","label":"激活","style":"solid","bidir":false}],
   "fixes":[{"fig_ref":"F1","problem":"箭头方向反了","original":"A->B","fixed":"B->A"}],   # 可选
   "layout":{"portrait":true,"margin":40,"gap":60}}                                        # 可选

产出：
  figure.svg    节点=原图片段（文字/样式100%保留）+ 箭头=矢量精确绘制
  figure.png    栅格化位图
  fixes.json    修正记录（每条箭头：原图状态→修正后→依据）
  result.json
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from svgkit import SVG, write_svg  # noqa: E402
from pngkit import rasterize_to_png  # noqa: E402


def edge_point(cx, cy, tx, ty, half_w, half_h):
    """从节点中心朝目标方向求矩形边界上的出发点。"""
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    if dx == 0:
        return cx, cy + (half_h if dy > 0 else -half_h)
    if dy == 0:
        return cx + (half_w if dx > 0 else -half_h), cy
    scale = min(half_w / abs(dx), half_h / abs(dy))
    return cx + dx * scale, cy + dy * scale


def arrow(svg, x1, y1, x2, y2, color="#333", width=1.6, bidir=False):
    svg.line(x1, y1, x2, y2, stroke=color, sw=width)
    ang = math.atan2(y2 - y1, x2 - x1)
    svg.arrowhead(x2, y2, math.degrees(ang), size=7, color=color)
    if bidir:
        svg.arrowhead(x1, y1, math.degrees(ang + math.pi), size=7, color=color)


def layout(nodes_used, portrait, margin, gap, W, H):
    """简单网格布局：portrait 按列排，否则按行排。返回 id->(cx,cy)。"""
    n = len(nodes_used)
    if portrait:
        cols = max(1, int(math.sqrt(n * 0.75)))
    else:
        cols = max(1, int(math.sqrt(n * 1.5)))
    rows_n = math.ceil(n / cols)
    cell_w = (W - 2 * margin) / cols
    cell_h = (H - 2 * margin) / rows_n
    pos = {}
    for i, nid in enumerate(nodes_used):
        r, c = divmod(i, cols)
        cx = margin + cell_w * (c + 0.5)
        cy = margin + cell_h * (r + 0.5)
        pos[nid] = (cx, cy)
    return pos, cell_w, cell_h


FONT_CANDIDATES = ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
                   "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
                   "/System/Library/Fonts/PingFang.ttc"]


def _load_font(size):
    try:
        from PIL import ImageFont
        for fp in FONT_CANDIDATES:
            if os.path.exists(fp):
                return ImageFont.truetype(fp, size)
        return ImageFont.load_default()
    except Exception:
        return None


def render_with_pillow(out_png, W, H, pos, sizes, used, by_id, clips_dir, relations):
    """Pillow 渲染：白底 + 节点片段(含原文字) + 精确箭头 + 中文标签。失败返回 False。"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font_label = _load_font(13)
    font_node = _load_font(14)
    # 1) 箭头层
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f not in pos or t not in pos:
            continue
        fx, fy = pos[f]
        tx, ty = pos[t]
        hw, hh = sizes.get(f, (60, 30))
        thw, thh = sizes.get(t, (60, 30))
        x1, y1 = edge_point(fx, fy, tx, ty, hw / 2, hh / 2)
        x2, y2 = edge_point(tx, ty, fx, fy, thw / 2, thh / 2)
        color = tuple(int(r.get("color", "#333333")[i:i+2], 16) for i in (1, 3, 5)) \
            if str(r.get("color", "")).startswith("#") else (51, 51, 51)
        draw.line([x1, y1, x2, y2], fill=color, width=max(2, int(r.get("width", 1.6) * 1.5)))
        # 箭头头（三角）
        ang = math.atan2(y2 - y1, x2 - x1)
        ah = 9
        p1 = (x2, y2)
        p2 = (x2 - ah * math.cos(ang - 0.4), y2 - ah * math.sin(ang - 0.4))
        p3 = (x2 - ah * math.cos(ang + 0.4), y2 - ah * math.sin(ang + 0.4))
        draw.polygon([p1, p2, p3], fill=color)
        if r.get("bidir"):
            p2b = (x1 + ah * math.cos(ang - 0.4), y1 + ah * math.sin(ang - 0.4))
            p3b = (x1 + ah * math.cos(ang + 0.4), y1 + ah * math.sin(ang + 0.4))
            draw.polygon([(x1, y1), p2b, p3b], fill=color)
        if r.get("label") and font_label:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            tb = draw.textbbox((0, 0), r["label"], font=font_label)
            tw = tb[2] - tb[0]
            draw.rounded_rectangle([mx - tw / 2 - 4, my - 14, mx + tw / 2 + 4, my + 4],
                                   radius=4, fill=(255, 255, 255), outline=(170, 170, 170))
            draw.text((mx - tw / 2, my - 12), r["label"], fill=(60, 60, 60), font=font_label)
    # 2) 节点片段层（保留原图文字/样式）
    for nid in used:
        n = by_id.get(nid)
        if not n:
            continue
        cx, cy = pos[nid]
        w_n, h_n = sizes.get(nid, (n["w"], n["h"]))
        clip_path = os.path.join(clips_dir, n["clip"])
        if os.path.exists(clip_path):
            try:
                clip_img = Image.open(clip_path).convert("RGB").resize((int(w_n), int(h_n)))
                img.paste(clip_img, (int(cx - w_n / 2), int(cy - h_n / 2)))
            except Exception:
                draw.rectangle([cx - w_n / 2, cy - h_n / 2, cx + w_n / 2, cy + h_n / 2],
                               fill=(238, 241, 245), outline=(102, 102, 102))
                if font_node:
                    draw.text((cx, cy), nid, fill=(60, 60, 60), font=font_node, anchor="mm")
        else:
            draw.rectangle([cx - w_n / 2, cy - h_n / 2, cx + w_n / 2, cy + h_n / 2],
                           fill=(238, 241, 245), outline=(102, 102, 102))
    img.save(out_png, dpi=(150, 150))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("nodes_json")
    ap.add_argument("relations_json")
    ap.add_argument("outdir")
    ap.add_argument("--portrait", action="store_true")
    ap.add_argument("--canvas", default="900x700")
    ap.add_argument("--keep-original-positions", action="store_true",
                    help="不重排，沿用原图节点位置（仅修箭头时用）")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    nodes_doc = json.load(open(a.nodes_json, encoding="utf-8"))
    rel = json.load(open(a.relations_json, encoding="utf-8"))
    nodes = nodes_doc["nodes"]
    by_id = {n["id"]: n for n in nodes}
    W, H = (int(x) for x in a.canvas.lower().split("x"))

    relations = rel.get("relations", [])
    fixes = rel.get("fixes", [])
    lay = rel.get("layout", {})
    portrait = a.portrait or lay.get("portrait", False)
    margin = lay.get("margin", 40)

    used = []
    for r in relations:
        for k in ("from", "to"):
            if r.get(k) and r[k] not in used:
                used.append(r[k])
    if not used:
        used = [n["id"] for n in nodes]

    if a.keep_original_positions:
        pos = {nid: (by_id[nid]["cx"], by_id[nid]["cy"]) for nid in used if nid in by_id}
        sizes = {nid: (by_id[nid]["w"], by_id[nid]["h"]) for nid in used if nid in by_id}
    else:
        pos, cw, ch = layout(used, portrait, margin, lay.get("gap", 60), W, H)
        sizes = {nid: (min(by_id[nid]["w"], cw * 0.9), min(by_id[nid]["h"], ch * 0.9))
                 for nid in used if nid in by_id}

    # 画布自适应：保留原位置时用原图尺寸
    if a.keep_original_positions:
        W, H = nodes_doc["size"]

    s = SVG(W, H)
    s.rect(0, 0, W, H, fill="#ffffff")
    # 先画箭头（在节点下层），端点从节点边缘起
    drawn = []
    for r in relations:
        f, t = r.get("from"), r.get("to")
        if f not in pos or t not in pos:
            continue
        fx, fy = pos[f]
        tx, ty = pos[t]
        hw, hh = sizes.get(f, (60, 30))
        thw, thh = sizes.get(t, (60, 30))
        x1, y1 = edge_point(fx, fy, tx, ty, hw / 2, hh / 2)
        x2, y2 = edge_point(tx, ty, fx, fy, thw / 2, thh / 2)
        color = r.get("color", "#333333")
        arrow(s, x1, y1, x2, y2, color=color, width=r.get("width", 1.6),
              bidir=bool(r.get("bidir")))
        if r.get("label"):
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            s.text(mx, my - 4, r["label"], size=9, anchor="middle", fill="#555")
        drawn.append({"from": f, "to": t, "label": r.get("label", ""),
                      "bidir": bool(r.get("bidir"))})
    # 再画节点片段（覆盖箭头端点杂散）
    for nid in used:
        n = by_id.get(nid)
        if not n:
            continue
        cx, cy = pos[nid]
        w_n, h_n = sizes.get(nid, (n["w"], n["h"]))
        clip_path = os.path.join(os.path.dirname(a.nodes_json), n["clip"])
        b64 = ""
        if os.path.exists(clip_path):
            import base64
            b64 = base64.b64encode(open(clip_path, "rb").read()).decode("ascii")
        if b64:
            s.add(f'<image x="{cx - w_n/2:.1f}" y="{cy - h_n/2:.1f}" width="{w_n:.1f}" '
                  f'height="{h_n:.1f}" preserveAspectRatio="xMidYMid meet" '
                  f'xmlns:xlink="http://www.w3.org/1999/xlink" '
                  f'xlink:href="data:image/png;base64,{b64}"/>')
        else:
            s.rect(cx - w_n / 2, cy - h_n / 2, w_n, h_n, fill="#eef1f5", stroke="#666", sw=1)
            s.text(cx, cy + 4, n["id"], size=10, anchor="middle")

    out_svg = os.path.join(a.outdir, "figure.svg")
    write_svg(out_svg, s, "Corrected relation diagram")
    out_png = os.path.join(a.outdir, "figure.png")
    render_png = render_with_pillow(out_png, W, H, pos, sizes, used, by_id,
                                    os.path.dirname(a.nodes_json), relations)
    if not render_png:
        rasterize_to_png(out_svg, out_png, scale=2.0)

    fixes_out = {
        "n_relations": len(drawn), "drawn": drawn,
        "fixes": fixes or [{"note": "由 Agent 按 relations 清单填写：每条原箭头状态→修正后→依据"}],
        "layout": {"portrait": portrait, "canvas": [W, H],
                   "keep_original_positions": a.keep_original_positions},
    }
    json.dump(fixes_out, open(os.path.join(a.outdir, "fixes.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    result = {"case_id": "relation-arrow", "status": "success",
              "result": {"figure_svg": "figure.svg", "figure_png": "figure.png",
                         "fixes": "fixes.json", "n_relations": len(drawn)},
              "evidence": [{"source": "relations.json", "n_relations": len(drawn)},
                           {"source": "nodes.json", "n_nodes": len(nodes)}],
              "uncertainties": ([] if fixes else
                                [{"item": "fixes 清单由 Agent 按原图与清单差异填写"}])}
    json.dump(result, open(os.path.join(a.outdir, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"status": "success", "relations": len(drawn),
                      "canvas": [W, H], "portrait": portrait}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
