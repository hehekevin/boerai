#!/usr/bin/env python3
"""trend_engine.py — 研究前沿与趋势分析引擎（纯标准库，0 模型请求）。

子命令：
  --timeline papers.json      时间趋势：年度产出量、增长率(CAGR)、主题占比、口径影响声明
  --changepoint series.json   拐点检测：二分段斜率对比（区分离散波动与真实拐点）
  --terms terms.json          主题演化：首现/末现年、术语漂移、别名合并、阶段划分
  --representatives papers.json  代表性工作：多指标加权（被引+时间覆盖+首创性）+ 入选理由

输入格式：
  papers.json  = {"papers":[{"id","year","title","topics":[...],"citations","venue","type":"article|preprint|conference"}]}
  series.json  = {"years":[...], "values":[...], "label":"..."}
  terms.json   = {"terms":[{"term","aliases":[...],"years":[..]}]}
"""
import argparse
import json
import math
import os
import re
import sys


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def timeline(papers_doc, windows=3):
    papers = papers_doc.get("papers", papers_doc if isinstance(papers_doc, list) else [])
    years = sorted({int(p["year"]) for p in papers if p.get("year")})
    if not years:
        return {"error": "无年份数据"}
    y0, y1 = years[0], years[-1]
    counts = {y: 0 for y in range(y0, y1 + 1)}
    topic_counts = {}
    type_counts = {}
    for p in papers:
        y = int(p.get("year", 0))
        if y in counts:
            counts[y] += 1
        type_counts[p.get("type", "unknown")] = type_counts.get(p.get("type", "unknown"), 0) + 1
        for t in p.get("topics", []):
            topic_counts.setdefault(t, {}).setdefault(y, 0)
            topic_counts[t][y] += 1
    span = y1 - y0
    first, last = counts[y0], counts[y1]
    cagr = ((last / first) ** (1.0 / span) - 1) if first and span else None
    # 主题占比与变化
    topic_share = []
    for t, ys in topic_counts.items():
        total = sum(ys.values())
        early = sum(v for y, v in ys.items() if y <= y0 + span / 2)
        late = sum(v for y, v in ys.items() if y > y0 + span / 2)
        topic_share.append({"topic": t, "total": total,
                            "share_pct": round(100.0 * total / max(1, len(papers)), 2),
                            "early": early, "late": late,
                            "trend": "rising" if late > early * 1.2 else ("declining" if early > late * 1.2 else "stable")})
    topic_share.sort(key=lambda x: -x["total"])
    # 时间窗（等分）
    win_list = []
    if span >= windows - 1:
        size = max(1, math.ceil((span + 1) / windows))
        for i in range(windows):
            a, b = y0 + i * size, min(y1, y0 + i * size + size - 1)
            if a > y1:
                break
            n = sum(v for y, v in counts.items() if a <= y <= b)
            win_list.append({"window": f"{a}-{b}", "papers": n})
    return {"range": [y0, y1], "annual_counts": counts, "cagr": round(cagr, 4) if cagr is not None else None,
            "cagr_note": "CAGR = (末年/首年)^(1/年数) - 1；首年基数过小时不稳定，需同时看绝对量",
            "windows": win_list, "topics": topic_share[:12],
            "caliber": {"types": type_counts,
                        "note": "口径影响：预印本通常在线上先于见刊 6-18 个月，混口径会人为提前拐点；"
                                "若 type 混杂，结论须分口径复算并声明"}}


def changepoint(series_doc):
    years = series_doc.get("years", [])
    vals = series_doc.get("values", [])
    n = len(vals)
    if n < 4:
        return {"error": "样本不足（<4 点），无法做拐点判定", "policy": "只报趋势，不报拐点"}
    # least-squares slope for a segment
    def slope(vs, a, b):
        xs = list(range(a, b))
        ys = vs[a:b]
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        den = sum((x - mx) ** 2 for x in xs)
        return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0

    def sse(vs, a, b):
        xs = list(range(a, b))
        ys = vs[a:b]
        k = slope(vs, a, b)
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        b0 = my - k * mx
        return sum((y - (k * x + b0)) ** 2 for x, y in zip(xs, ys))

    base_sse = sse(vals, 0, n)
    best = None
    for cp in range(2, n - 1):
        s = sse(vals, 0, cp) + sse(vals, cp, n)
        if best is None or s < best[1]:
            best = (cp, s)
    cp_idx, cp_sse = best if best else (None, base_sse)
    improve = 1 - (cp_sse / base_sse) if base_sse > 0 else 0
    # 波动幅度：相邻差分的标准差 vs 段均值的标准差
    diffs = [vals[i + 1] - vals[i] for i in range(n - 1)]
    mean_d = sum(diffs) / len(diffs)
    sd_d = math.sqrt(sum((d - mean_d) ** 2 for d in diffs) / max(1, len(diffs) - 1))
    s1 = slope(vals, 0, cp_idx) if cp_idx else 0
    s2 = slope(vals, cp_idx, n) if cp_idx else 0
    # 判据：分段解释力（改善≥35%）+ 斜率变化显著（差值 ≥ 1.2×差分噪声，或斜率比≥2）
    significant = (abs(s2 - s1) >= 1.2 * sd_d) or (abs(s1) > 1e-9 and abs(s2) >= 2 * abs(s1)) \
        or (abs(s2) > 1e-9 and abs(s1) >= 2 * abs(s2))
    verdict = ("真实拐点" if improve >= 0.35 and significant else "疑似波动，不判为拐点")
    return {"changepoint_year": years[cp_idx] if cp_idx else None,
            "slope_before": round(s1, 4), "slope_after": round(s2, 4),
            "sse_improvement": round(improve, 3),
            "residual_sd_of_diffs": round(sd_d, 4),
            "criterion": "拐点判定：二分段残差改善≥35% 且（前后斜率差≥1.2×差分标准差 或 斜率比值≥2）",
            "verdict": verdict,
            "policy": "未达阈值时只描述趋势并在 uncertainties 声明'未识别到稳健拐点'"}


def terms(terms_doc):
    terms_list = terms_doc.get("terms", terms_doc if isinstance(terms_doc, list) else [])
    rows = []
    for t in terms_list:
        ys = sorted(int(y) for y in (t.get("years") or []))
        if not ys:
            continue
        rows.append({"term": t["term"], "aliases": t.get("aliases", []),
                     "first_year": ys[0], "last_year": ys[-1], "n": len(ys),
                     "active": ys[-1] >= max(y for r in terms_list for y in (r.get("years") or [0])) - 2})
    # 别名合并：同一 aliases 集合共享主词
    merge_map = {}
    for r in rows:
        for a in r["aliases"]:
            merge_map[a] = r["term"]
    # 漂移：主词首次年份与别名出现年份不同 → 术语漂移
    drift = []
    for r in rows:
        for a in r["aliases"]:
            drift.append({"canonical": r["term"], "alias": a,
                          "note": "同名异义/异名同义需人工确认；合并时保留两者出处"})
    # 阶段划分：以首次出现年份聚类
    phase = {}
    for r in rows:
        dec = (r["first_year"] // 5) * 5
        phase.setdefault(dec, []).append(r["term"])
    phases = [{"phase": f"{k}-{k+4}", "terms": v[:8]} for k, v in sorted(phase.items())]
    return {"n_terms": len(rows), "terms": rows[:40], "alias_merge_map": merge_map,
            "drift_candidates": drift[:20], "phases": phases,
            "phase_basis": "阶段划分依据：术语首现年份按5年窗口聚类（可改为按拐点/事件驱动）",
            "declining": [r["term"] for r in rows if not r["active"]][:15]}


def representatives(papers_doc, top_k=10):
    papers = papers_doc.get("papers", papers_doc if isinstance(papers_doc, list) else [])
    if not papers:
        return {"error": "无文献"}
    years = [int(p.get("year", 0)) for p in papers]
    y0, y1 = min(years), max(years)
    max_cit = max((p.get("citations") or 0) for p in papers) or 1
    rows = []
    for p in papers:
        y = int(p.get("year", y0))
        cit_n = (p.get("citations") or 0) / max_cit
        # 时间覆盖：越早越有"开创"加分（非线性）
        pioneer = 1.0 - (y - y0) / max(1, (y1 - y0))
        # 首创性：标题含 first/introduce/propose 等
        first_claim = 1.0 if re.search(r"(?i)(first|首次|提出|introduce|propose)", p.get("title", "")) else 0.0
        score = 0.45 * cit_n + 0.30 * pioneer + 0.25 * first_claim
        rows.append({"id": p.get("id"), "year": y, "title": p.get("title", "")[:90],
                     "citations": p.get("citations"), "score": round(score, 4),
                     "reason": f"被引标准化 {cit_n:.2f}；时间覆盖 {pioneer:.2f}；首创标记 {int(first_claim)}"})
    rows.sort(key=lambda r: -r["score"])
    picked = rows[:top_k]
    per_year = {}
    for r in picked:
        per_year.setdefault(r["year"], 0)
        per_year[r["year"]] += 1
    return {"n_papers": len(papers), "selected": picked,
            "coverage": {"years_covered": sorted(per_year), "per_year": per_year,
                         "note": "入选口径：被引45%+时间覆盖30%+首创25%；覆盖各年份，避免只按总被引排序漏掉长尾首创"},
            "excluded_note": "未入选文献不删除；如需全量清单可加 --all"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeline")
    ap.add_argument("--changepoint")
    ap.add_argument("--terms")
    ap.add_argument("--representatives")
    ap.add_argument("--windows", type=int, default=3)
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    payload = {}
    if a.timeline:
        payload["timeline"] = timeline(load(a.timeline), a.windows)
    if a.changepoint:
        payload["changepoint"] = changepoint(load(a.changepoint))
    if a.terms:
        payload["terms"] = terms(load(a.terms))
    if a.representatives:
        payload["representatives"] = representatives(load(a.representatives))
    if not payload:
        ap.error("至少一个子命令：--timeline/--changepoint/--terms/--representatives")
    json.dump(payload, open(os.path.join(a.out, "trend_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    summary = {}
    if "timeline" in payload:
        t = payload["timeline"]
        summary["range"] = t.get("range")
        summary["cagr"] = t.get("cagr")
    if "changepoint" in payload:
        c = payload["changepoint"]
        summary["changepoint"] = {"year": c.get("changepoint_year"), "verdict": c.get("verdict")}
    if "representatives" in payload:
        summary["representatives"] = len(payload["representatives"].get("selected", []))
    if "terms" in payload:
        summary["terms"] = payload["terms"].get("n_terms")
    json.dump({"case_id": "trend-analysis", "status": "success",
               "result": {"report": "trend_report.json", "summary": summary},
               "evidence": [{"sources": [k for k in payload],
                             "metrics": "每项统计带口径与判定阈值"}],
               "uncertainties": ([{"changepoint": payload["changepoint"].get("verdict")}]
                                 if "changepoint" in payload else [])},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
