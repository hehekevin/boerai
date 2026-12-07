#!/usr/bin/env python3
"""image_edit_audit.py — 生图修改的对比校验（纯标准库，配 pngkit）。

用法：
  python image_edit_audit.py --before a.png --after b.png --out outdir
      [--target-regions "x0,y0,x1,y1;x0,y0,x1,y1"] [--protect-regions "..."]

能力（对应生图类题四问）：
  指定部分是否改好：目标区域差异幅度（changed ratio）——太低=没改到，太高=过度修改
  不该改的地方是否保持：保护区域差异必须≈0（超过阈值=误改）
  融合与交付：整图差异热区图（区域网格）+ 差异报告
  版本：--chain 记录多轮修改的基线选择
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from pngkit import read_png, write_png
except Exception:
    read_png = write_png = None


def parse_regions(s):
    if not s:
        return []
    out = []
    for part in s.split(";"):
        nums = [int(float(x)) for x in part.split(",") if x.strip()]
        if len(nums) == 4:
            out.append({"x0": nums[0], "y0": nums[1], "x1": nums[2], "y1": nums[3]})
    return out


def diff_stats(rowsA, rowsB, w, h, region=None, thresh=8):
    x0, y0, x1, y1 = (region["x0"], region["y0"], region["x1"], region["y1"]) if region else (0, 0, w, h)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    n = 0
    changed = 0
    max_d = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            a = rowsA[y][x]
            b = rowsB[y][x]
            a = a if isinstance(a, list) else [a] * 3
            b = b if isinstance(b, list) else [b] * 3
            d = max(abs(a[i] - b[i]) for i in range(3))
            max_d = max(max_d, d)
            n += 1
            if d > thresh:
                changed += 1
    return {"pixels": n, "changed": changed,
            "changed_ratio": round(changed / n, 4) if n else 0.0, "max_delta": max_d}


def heat_grid(rowsA, rowsB, w, h, gx=10, gy=10):
    grid = []
    for gyi in range(gy):
        row = []
        for gxi in range(gx):
            x0, x1 = int(w * gxi / gx), int(w * (gxi + 1) / gx)
            y0, y1 = int(h * gyi / gy), int(h * (gyi + 1) / gy)
            st = diff_stats(rowsA, rowsB, w, h, {"x0": x0, "y0": y0, "x1": x1, "y1": y1})
            row.append(st["changed_ratio"])
        grid.append(row)
    return grid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--target-regions", default="")
    ap.add_argument("--protect-regions", default="")
    ap.add_argument("--out", default=".")
    ap.add_argument("--chain", default="")
    a = ap.parse_args()
    if read_png is None:
        print(json.dumps({"status": "failed", "reason": "pngkit.py 不在同目录"}, ensure_ascii=False))
        return 1
    os.makedirs(a.out, exist_ok=True)
    wA, hA, modeA, rowsA = read_png(a.before)
    wB, hB, modeB, rowsB = read_png(a.after)
    size_match = (wA == wB and hA == hB)
    if not size_match:
        # pad/crop compare on min area
        w, h = min(wA, wB), min(hA, hB)
    else:
        w, h = wA, hA
    targets = parse_regions(a.target_regions)
    protects = parse_regions(a.protect_regions)
    target_report = [{"region": t, **diff_stats(rowsA, rowsB, w, h, t)} for t in targets]
    protect_report = [{"region": p, **diff_stats(rowsA, rowsB, w, h, p)} for p in protects]
    overall = diff_stats(rowsA, rowsB, w, h)
    verdict = {"targets_changed": all(t["changed_ratio"] >= 0.02 for t in target_report) if target_report else None,
               "protects_intact": all(p["changed_ratio"] <= 0.01 for p in protect_report) if protect_report else None}
    report = {"size_before": [wA, hA], "size_after": [wB, hB], "size_match": size_match,
              "overall": overall, "targets": target_report, "protects": protect_report,
              "verdict": verdict, "heat_grid": heat_grid(rowsA, rowsB, w, h)}
    if a.chain:
        report["chain"] = {"baseline_used": a.chain,
                           "rule": "每轮修改必须基于指定版本基线，继承上一轮已确认结果"}
    json.dump(report, open(os.path.join(a.out, "edit_audit.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({"case_id": os.path.basename(a.before), "status": "success",
               "result": {"audit": "edit_audit.json", "targets_ok": verdict["targets_changed"],
                          "protect_ok": verdict["protects_intact"]},
               "evidence": [{"before": a.before, "after": a.after,
                             "changed_ratio": overall["changed_ratio"]}],
               "uncertainties": [] if size_match else [{"size_mismatch": [wA, hA, wB, hB]}]},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"targets_ok": verdict["targets_changed"],
                      "protect_ok": verdict["protects_intact"],
                      "changed_ratio": overall["changed_ratio"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
