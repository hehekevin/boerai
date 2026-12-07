#!/usr/bin/env python3
"""make_plot.py — 生物实验样本计数与误差线作图（纯标准库）。

调用：python make_plot.py <raw.csv> <design.json> <输出目录>

规则（严格按 design.json，不自选统计方法、不加 p 值）：
  1. 技术重复先聚合到独立个体（subject）级：mean（对数口径在 log10 尺度上聚合）
  2. 样本数 n = 独立个体数；配对设计缺任一条件数据的个体整体剔除
  3. 线性口径：算术均值 ± SD/SEM/CI；对数口径：log10 → 聚合/统计 → 换回原单位显示（10^x）
  4. 产物：figure.svg、figure.png(600dpi)、caption.txt、result.json
"""
import csv
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from svgkit import SVG, write_svg, nice_ticks  # noqa: E402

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
    from pngkit import rasterize_to_png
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
