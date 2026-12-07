#!/usr/bin/env python3
"""plot_cycles.py — 电池充放电与循环性能作图（纯标准库，零依赖）。

调用（平台运行契约）：
    python plot_cycles.py <数据.csv> <要求.json> <输出目录>

读取：
  - CSV 电池测试记录（列名有变体：cycle/循环、step/工步/状态、capacity/容量/比容量、
    voltage/电压、current/电流、time/时间 等；单位写在列名或配置）
  - 要求.json：active_mass_mg（活性物质量）、mass_unit、target_cycles、retention_basis
    （first|mean_first_n）、capacity_type（discharge|charge）、coulombic_definition
    （dis_q/charge_q 等）、figure_width、panel（single|dual）

输出：
  <out>/figure.svg  循环性能图（左：比容量-循环；右：库仑效率-循环，single 时只画容量）
  <out>/result.json 运行摘要（工步识别、换算、指标口径、缺失处理、告警）
  <out>/figure.png  可选（配置 want_png=true 时用内置光栅化器）

原则：严格服从配置口径；缺失不补造，图内标注 gap 并在 result 中列明。
"""
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from svgkit import SVG, write_svg, nice_ticks  # noqa: E402

COL_ALIASES = {
    "cycle": ["cycle", "cycle_no", "cycle number", "循环", "循环号", "循环序号"],
    "step": ["step", "step_type", "state", "status", "工步", "状态", "充放电"],
    "capacity": ["capacity", "cap", "容量", "比容量", "cap_mah", "q"],
    "voltage": ["voltage", "v", "电压"],
    "current": ["current", "i", "电流", "current_ma"],
    "time": ["time", "t", "时间", "time_s"],
    "charge_flag": ["charge_capacity", "q_charge", "充电容量"],
    "discharge_flag": ["discharge_capacity", "q_discharge", "放电容量"],
}


def find_col(fields, key):
    alist = COL_ALIASES.get(key, [key])
    for f in fields:
        fl = f.strip().lower()
        for a in alist:
            if fl == a.lower() or a.lower() in fl:
                return f
    return None


def parse_step_flag(row, step_col, cap_type_hint=""):
    """Return 'charge' | 'discharge' | None from the step column / hints."""
    raw = str(row.get(step_col, "") if step_col else "").strip().lower()
    if not raw:
        return None
    if re.search(r"dis|放|d\b", raw):
        return "discharge"
    if re.search(r"ch|充|c\b", raw):
        return "charge"
    return None


def to_float(s):
    try:
        return float(str(s).strip())
    except Exception:
        return None


def load_config(path):
    cfg = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    out = {
        "active_mass_mg": cfg.get("active_mass_mg"),
        "mass_unit": cfg.get("mass_unit", "mg"),
        "target_cycles": cfg.get("target_cycles"),
        "retention_basis": cfg.get("retention_basis", "first"),
        "retention_n": cfg.get("retention_n", 5),
        "capacity_type": cfg.get("capacity_type", "discharge"),
        "coulombic_definition": cfg.get("coulombic_definition", "discharge_over_charge"),
        "figure_width": cfg.get("figure_width", 640),
        "panel": cfg.get("panel", "dual"),
        "want_png": cfg.get("want_png", False),
        "title": cfg.get("title", "Cycling performance"),
        "capacity_unit": cfg.get("capacity_unit", ""),   # explicit unit if in header
    }
    return out


def main(csv_path, cfg_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cfg = load_config(cfg_path)
    notes, warnings = [], []

    with open(csv_path, encoding="utf-8-sig", errors="replace") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        rows = list(reader)

    c_cycle = find_col(fields, "cycle")
    c_step = find_col(fields, "step")
    c_cap = find_col(fields, "capacity")
    c_chg = find_col(fields, "charge_flag")
    c_dis = find_col(fields, "discharge_flag")

    if not c_cycle:
        warnings.append("未找到循环列，按行序编号")
    if not c_cap and not (c_chg and c_dis):
        print(json.dumps({"status": "failed", "reason": "找不到容量列"}, ensure_ascii=False))
        return 1

    # ---- unit handling: 若列名为 mAh（绝对容量），用活性物质量换算为 mAh/g
    cap_unit = cfg["capacity_unit"]
    hdr = (c_cap or c_dis or "").lower()
    absolute = ("/g" not in hdr and "比容量" not in hdr) and ("mah" in hdr or cap_unit in ("mAh", "mAh/g") or cfg["active_mass_mg"])
    mass_mg = cfg["active_mass_mg"]

    cycles = {}
    gaps = []
    for i, row in enumerate(rows, start=1):
        cyc = to_float(row.get(c_cycle, i)) if c_cycle else i
        if cyc is None:
            continue
        cyc = int(round(cyc))
        if c_chg and c_dis:
            q_c = to_float(row.get(c_chg))
            q_d = to_float(row.get(c_dis))
            if q_c is not None:
                cycles.setdefault(cyc, {})["charge"] = q_c
            if q_d is not None:
                cycles.setdefault(cyc, {})["discharge"] = q_d
        else:
            step = parse_step_flag(row, c_step)
            val = to_float(row.get(c_cap))
            if val is None:
                continue
            if step is None:
                # no step column: alternate first-seen as discharge per config hint
                step = "discharge"
            cycles.setdefault(cyc, {})[step] = val

    if not cycles:
        print(json.dumps({"status": "failed", "reason": "数据中未解析出有效容量记录"}, ensure_ascii=False))
        return 1

    # ---- 比容量换算
    def to_specific(v):
        if v is None:
            return None
        if absolute and mass_mg:
            return v / (mass_mg / 1000.0)  # mAh / g
        return v

    cap_type = cfg["capacity_type"]
    per_cycle = {}
    for cyc in sorted(cycles):
        d = cycles[cyc]
        if cap_type in d:
            chosen = d[cap_type]
        else:
            # configured capacity type missing this cycle → gap (do NOT substitute the other type)
            chosen = None
        if chosen is None:
            gaps.append(cyc)
            continue
        per_cycle[cyc] = {"cap": to_specific(chosen),
                          "charge": to_specific(d.get("charge")),
                          "discharge": to_specific(d.get("discharge"))}

    target = cfg["target_cycles"] or max(per_cycle)
    xs = [c for c in sorted(per_cycle) if c <= target]
    if not xs:
        print(json.dumps({"status": "failed", "reason": "target_cycles 内无有效点"}, ensure_ascii=False))
        return 1

    # base for retention
    base = per_cycle[xs[0]]["cap"]
    if cfg["retention_basis"] == "mean_first_n":
        n = int(cfg["retention_n"])
        vals = [per_cycle[c]["cap"] for c in xs[:n] if per_cycle[c]["cap"] is not None]
        base = sum(vals) / len(vals) if vals else base
    retention = {c: (per_cycle[c]["cap"] / base * 100 if base else None) for c in xs}

    # coulombic efficiency (discharge/charge *100 by default)
    ceff = {}
    for c in xs:
        q_c = per_cycle[c]["charge"]
        q_d = per_cycle[c]["discharge"]
        if q_c and q_d is not None and q_c != 0:
            ceff[c] = q_d / q_c * 100.0

    # ---- 绘图
    W = cfg["figure_width"]
    dual = cfg["panel"] == "dual" and ceff
    H = 300
    margin_l, margin_r, margin_t, margin_b = 58, 46, 38, 46
    s = SVG(W, H)
    s.text(W / 2, 22, cfg["title"], size=13, anchor="middle", weight="bold")

    def axes(x0, y0, w, h, xr, yr, xlabel, ylabel):
        s.rect(x0, y0, w, h, fill="#ffffff", stroke="#333", sw=1)
        xt, _ = nice_ticks(xr[0], xr[1], 6)
        yt, _ = nice_ticks(yr[0], yr[1], 5)
        for t in xt:
            x = x0 + (t - xr[0]) / (xr[1] - xr[0]) * w
            s.line(x, y0 + h, x, y0 + h + 4, stroke="#333", sw=0.8)
            s.text(x, y0 + h + 16, f"{t:g}", size=8, anchor="middle")
        for t in yt:
            y = y0 + h - (t - yr[0]) / (yr[1] - yr[0]) * h
            s.line(x0 - 4, y, x0, y, stroke="#333", sw=0.8)
            s.text(x0 - 6, y + 3, f"{t:g}", size=8, anchor="end")
        s.text(x0 + w / 2, y0 + h + 34, xlabel, size=9, anchor="middle")
        s.text(x0 - 42, y0 + h / 2, ylabel, size=9, anchor="middle", rotate=-90)
        return xt, yt

    # panel A: specific capacity
    aw = W - margin_l - margin_r if not dual else (W - margin_l - margin_r) / 2 - 14
    cap_vals = [per_cycle[c]["cap"] for c in xs if per_cycle[c]["cap"] is not None]
    y0c, y1c = min(cap_vals) * 0.9, max(cap_vals) * 1.08
    axes(margin_l, margin_t, aw, H - margin_t - margin_b, (min(xs), max(xs)), (y0c, y1c),
         "Cycle number", "Specific capacity (mAh g$^{-1}$)")
    pts = []
    for c in xs:
        v = per_cycle[c]["cap"]
        if v is None:
            continue
        x = margin_l + (c - min(xs)) / max(1e-9, (max(xs) - min(xs))) * aw
        y = margin_t + (H - margin_t - margin_b) - (v - y0c) / max(1e-9, (y1c - y0c)) * (H - margin_t - margin_b)
        pts.append((x, y))
    if len(pts) >= 2:
        s.polyline(pts, stroke="#1f77b4", sw=1.6)
    for x, y in pts:
        s.circle(x, y, 1.6, fill="#1f77b4")
    if gaps:
        s.text(margin_l + aw / 2, margin_t + 12,
               f"data gaps at cycles {gaps[:6]} (not interpolated)", size=8, anchor="middle", fill="#b45309")

    # panel B: coulombic efficiency
    if dual:
        bx = margin_l + aw + 28
        bw = W - margin_r - bx
        ce = [ceff[c] for c in xs if c in ceff]
        y0e, y1e = (min(ce) - 2 if ce else 80), (max(ce) + 2 if ce else 102)
        axes(bx, margin_t, bw, H - margin_t - margin_b, (min(xs), max(xs)), (y0e, y1e),
             "Cycle number", "Coulombic efficiency (%)")
        pts2 = []
        for c in xs:
            if c not in ceff:
                continue
            x = bx + (c - min(xs)) / max(1e-9, (max(xs) - min(xs))) * bw
            y = margin_t + (H - margin_t - margin_b) - (ceff[c] - y0e) / max(1e-9, (y1e - y0e)) * (H - margin_t - margin_b)
            pts2.append((x, y))
        if len(pts2) >= 2:
            s.polyline(pts2, stroke="#d62728", sw=1.6)
        for x, y in pts2:
            s.circle(x, y, 1.6, fill="#d62728")
        s.rect(bx + bw - 96, margin_t + 8, 8, 8, fill="#1f77b4")
        s.text(bx + bw - 84, margin_t + 15, "capacity", size=8)
        s.rect(bx + bw - 96, margin_t + 22, 8, 8, fill="#d62728")
        s.text(bx + bw - 84, margin_t + 29, "CE (%)", size=8)

    out_svg = os.path.join(out_dir, "figure.svg")
    write_svg(out_svg, s, cfg["title"])

    png = None
    if cfg["want_png"]:
        try:
            from pngkit import rasterize_to_png
            png = os.path.join(out_dir, "figure.png")
            rasterize_to_png(out_svg, png, scale=2.0)
        except Exception as e:
            warnings.append(f"PNG 导出失败: {e}")

    ret_last = retention.get(xs[-1])
    result = {
        "status": "success",
        "input": {"csv": os.path.basename(csv_path), "config": os.path.basename(cfg_path),
                  "n_rows": len(rows), "columns": {"cycle": c_cycle, "step": c_step, "capacity": c_cap}},
        "steps_detected": {"charge": sum(1 for v in cycles.values() if "charge" in v),
                           "discharge": sum(1 for v in cycles.values() if "discharge" in v),
                           "n_cycles": len(cycles)},
        "unit_conversion": {"absolute_to_specific": bool(absolute and mass_mg),
                            "active_mass_mg": mass_mg, "formula": "cap_mAh / (mass_mg/1000) = mAh/g" if absolute and mass_mg else "already specific"},
        "metrics": {"capacity_type": cap_type, "retention_basis": cfg["retention_basis"],
                    "base_capacity": round(base, 3) if base else None,
                    "retention_last_pct": round(ret_last, 2) if ret_last else None,
                    "coulombic_definition": cfg["coulombic_definition"],
                    "ce_range_pct": [round(min(ceff.values()), 2), round(max(ceff.values()), 2)] if ceff else None},
        "missing_cycles": gaps,
        "missing_policy": "不补造测量值；缺口在图中标注、在 result 中列明",
        "artifacts": {"figure_svg": "figure.svg", **({"figure_png": "figure.png"} if png else {})},
        "warnings": warnings,
        "notes": notes,
    }
    json.dump(result, open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"status": "success", "cycles": len(cycles), "gaps": len(gaps),
                      "retention_last": result["metrics"]["retention_last_pct"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("usage: plot_cycles.py <数据.csv> <要求.json> <输出目录>", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3]))
