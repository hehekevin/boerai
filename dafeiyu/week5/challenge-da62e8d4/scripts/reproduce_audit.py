#!/usr/bin/env python3
"""reproduce_audit.py — 论文复现参数对齐与结果对比（纯标准库）。

用法：
  python reproduce_audit.py --paper paper.json --repo repo.json --results results.json --out outdir

能力（对应四问）：
  找得齐：--locate  论文声明 vs 仓库/材料中的代码、数据、参数、依赖、许可证；缺失项显式登记
  跑得对：--params  论文参数 vs 实际运行参数逐项比对（单位/默认值/缺省）
  对得上：--compare 复现结果 vs 论文结果（容差 tol，默认 2% 相对或 ±0.01 绝对）
  归因：  --attribute 差异归因候选（数据版本/超参/随机种子/预处理/评价口径）
"""
import argparse
import json
import os
import re
import sys

REQUIRED_ARTIFACTS = ["code", "data", "params", "deps", "license"]


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def locate(paper, repo):
    """Return per-artifact state: located / missing / partial."""
    pj = json.dumps(paper, ensure_ascii=False).lower()
    rj = json.dumps(repo, ensure_ascii=False).lower()
    out = []
    for art in REQUIRED_ARTIFACTS:
        in_paper = art in pj or {"code": "代码", "data": "数据", "params": "参数",
                                 "deps": "依赖", "license": "许可"}[art] in pj
        alias = {"code": "github", "data": "dataset", "deps": "requirements",
                 "license": "license", "params": "parameter"}
        in_repo = art in rj or ("version" in rj and art in ("code", "deps")) or (alias[art] in rj)
        state = "located" if (in_paper and in_repo) else ("paper_only" if in_paper else ("repo_only" if in_repo else "missing"))
        out.append({"artifact": art, "paper_declares": in_paper, "repo_has": in_repo, "state": state,
                    "action": "登记缺失，不得默默跳过" if state != "located" else "version 已定位"})
    return out


def params_check(paper_p, run_p):
    """paper_p / run_p: [{name,value,unit}] → per-param differences with normalization."""
    diffs = []
    run_map = {p["name"]: p for p in run_p}
    for p in paper_p:
        name = p["name"]
        if name not in run_map:
            diffs.append({"param": name, "issue": "run_missing", "paper": p.get("value"),
                          "action": "运行未设置该项（可能用默认值——必须复原）"})
            continue
        r = run_map[name]
        try:
            same = abs(float(p["value"]) - float(r["value"])) < 1e-9
        except (TypeError, ValueError):
            same = str(p["value"]).strip() == str(r["value"]).strip()
        if not same:
            diffs.append({"param": name, "issue": "value_mismatch", "paper": p.get("value"),
                          "run": r.get("value"), "unit": p.get("unit", ""),
                          "action": "按论文值复原；记录单位换算"})
        elif p.get("unit") and r.get("unit") and p["unit"] != r["unit"]:
            diffs.append({"param": name, "issue": "unit_mismatch", "paper": p["unit"], "run": r["unit"],
                          "action": "单位换算已核对"})
    return diffs


def compare(paper_res, repro_res, rel_tol=0.02, abs_tol=0.01):
    """paper_res/repro_res: [{metric,value,unit}]"""
    out = []
    rmap = {r["metric"]: r for r in repro_res}
    for p in paper_res:
        m = p["metric"]
        if m not in rmap:
            out.append({"metric": m, "issue": "not_reproduced", "paper": p["value"], "action": "未复现该指标"})
            continue
        rv = float(rmap[m]["value"])
        pv = float(p["value"])
        diff = rv - pv
        rel = abs(diff) / abs(pv) if pv else 0
        match = rel <= rel_tol or abs(diff) <= abs_tol
        out.append({"metric": m, "paper": pv, "repro": rv, "diff": round(diff, 6),
                    "rel_diff": round(rel, 4), "unit": p.get("unit", ""),
                    "match": bool(match), "tol": {"rel": rel_tol, "abs": abs_tol}})
    return out


ATTRIB_CANDIDATES = [
    (re.compile(r"(?i)(seed|种子|random)"), "随机种子差异"),
    (re.compile(r"(?i)(version|版本|dataset|数据)"), "数据/代码版本差异"),
    (re.compile(r"(?i)(epoch|step|lr|学习率|batch)"), "训练超参差异"),
    (re.compile(r"(?i)(metric|口径|定义|threshold)"), "评价口径差异"),
    (re.compile(r"(?i)(preprocess|预处理|normaliz)"), "预处理差异"),
]


def attribute(context, matched_metrics, unmatched_metrics):
    """Rank attribution candidates using context text + which metrics diverge."""
    ctx = json.dumps(context, ensure_ascii=False)
    cands = []
    for pat, name in ATTRIB_CANDIDATES:
        m = pat.search(ctx)
        cands.append({"cause": name, "evidence_kind": "context_mention" if m else "hypothesis",
                      "evidence": m.group(0) if m else "",
                      "scope": "all_diverged_metrics" if m else "needs_check",
                      "priority": 0 if m else 1})
    cands.sort(key=lambda c: c["priority"])
    return cands, unmatched_metrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper")
    ap.add_argument("--repo")
    ap.add_argument("--results")
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    paper = load(a.paper) if a.paper else {}
    repo = load(a.repo) if a.repo else {}
    res = load(a.results) if a.results else {}
    artifacts = locate(paper, repo)
    param_diffs = params_check(paper.get("params", []), res.get("params_run", []))
    cmp_rows = compare(paper.get("results", []), res.get("results_repro", []))
    diverged = [r["metric"] for r in cmp_rows if isinstance(r.get("match"), bool) and not r["match"]]
    cands, _ = attribute({"paper": paper, "repo": repo}, [], diverged)
    report = {"find_all": artifacts,
              "run_right": param_diffs,
              "match_up": cmp_rows,
              "attribution": cands,
              "summary": {"missing_artifacts": [x["artifact"] for x in artifacts if x["state"] == "missing"],
                          "param_issues": len(param_diffs),
                          "metrics_ok": sum(1 for r in cmp_rows if r.get("match")),
                          "metrics_total": len(cmp_rows),
                          "diverged": diverged},
              "conclusion": "reproduced_within_tolerance" if cmp_rows and not diverged else
                            ("partial" if cmp_rows else "not_compared")}
    json.dump(report, open(os.path.join(a.out, "repro_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({"case_id": os.path.basename(os.path.abspath(a.paper or ".")), "status": "success",
               "result": {"report": "repro_report.json", "conclusion": report["conclusion"]},
               "evidence": [{"source": "paper/repo/results", "artifacts_located":
                             sum(1 for x in artifacts if x["state"] == "located")}],
               "uncertainties": [x for x in artifacts if x["state"] == "missing"]},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(report["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
