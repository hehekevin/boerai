#!/usr/bin/env python3
"""termbank_build.py — 专业领域中英术语库建设（纯标准库）。

用法：
  python termbank_build.py --input terms_input.json --out outdir [--existing existing.json]

能力：
  建表：从文献证据积累 zh/en 术语对，字段：term_zh/term_en/domain/type/definition/source/pending
  补证：每条术语必须有文献证据（paper/para/excerpt）；无证据进待补证表（pending）
  维护：与既有词库合并（区分已有/补证/新增），同义合并、缩写展开
  校验：术语一致性（同一英文词多译名→conflict）
"""
import argparse
import json
import os
import re
import sys


def norm_t(s):
    return re.sub(r"\s+", " ", (s or "").strip())


def build(inputs, existing=None):
    bank = {}
    if existing:
        for t in existing.get("terms", existing if isinstance(existing, list) else []):
            key = norm_t(t.get("term_en", "")).lower()
            if key:
                bank[key] = {**t, "status": "existing"}
    new_pending, conflicts = [], []
    for item in inputs.get("terms", inputs if isinstance(inputs, list) else []):
        zh = norm_t(item.get("term_zh", ""))
        en = norm_t(item.get("term_en", ""))
        ev = item.get("evidence") or []
        key = en.lower()
        entry = {"term_zh": zh, "term_en": en, "domain": item.get("domain", ""),
                 "type": item.get("type", "noun"),
                 "definition": item.get("definition", ""),
                 "source": item.get("source", ""),
                 "evidence": ev}
        if not ev:
            entry["status"] = "pending"
            new_pending.append(entry)
        if key in bank:
            prev = bank[key]
            if prev.get("term_zh") and zh and prev["term_zh"] != zh:
                conflicts.append({"term_en": en, "existing_zh": prev["term_zh"], "new_zh": zh,
                                  "action": "同义合并或选一为主译名，另一为别名"})
            else:
                prev["status"] = "updated" if ev else prev.get("status", "existing")
                if ev:
                    prev["evidence"] = (prev.get("evidence") or []) + ev
        elif ev:
            entry["status"] = "new"
            bank[key] = entry
    terms = list(bank.values())
    if new_pending:
        # keep pending too (with status mark) for completeness
        for p in new_pending:
            if p["term_en"].lower() not in bank:
                bank[p["term_en"].lower()] = p
        terms = list(bank.values())
    stats = {"n_total": len(terms),
             "existing": sum(1 for t in terms if t.get("status") == "existing"),
             "new": sum(1 for t in terms if t.get("status") == "new"),
             "updated": sum(1 for t in terms if t.get("status") == "updated"),
             "pending": sum(1 for t in terms if t.get("status") == "pending")}
    return {"terms": sorted(terms, key=lambda t: t.get("term_en", "").lower()),
            "pending_proof": [t for t in terms if t.get("status") == "pending"],
            "conflicts": conflicts, "stats": stats,
            "schema": "termbank/v1 (term_zh,term_en,domain,type,definition,source,evidence,status)"}


def validate(bank):
    """自校验：证据完整性 / 统计一致性 / 冲突可处理。"""
    errs, warns = [], []
    terms = bank.get("terms", [])
    for t in terms:
        st = t.get("status")
        ev = t.get("evidence") or []
        if st != "pending":
            if not ev:
                errs.append(f"{t.get('term_en')}: status={st} 但无 evidence")
            else:
                for e in ev:
                    if not all(k in e for k in ("paper", "para", "excerpt")):
                        errs.append(f"{t.get('term_en')}: evidence 缺 paper/para/excerpt")
                    elif not str(e.get("excerpt", "")).strip():
                        errs.append(f"{t.get('term_en')}: excerpt 为空")
    st = bank.get("stats", {})
    calc_total = len(terms)
    if st.get("n_total") != calc_total:
        errs.append(f"stats.n_total={st.get('n_total')} 与条目数 {calc_total} 不一致")
    for key in ("existing", "new", "updated", "pending"):
        calc = sum(1 for t in terms if t.get("status") == key)
        if st.get(key) != calc:
            errs.append(f"stats.{key}={st.get(key)} 与实际 {calc} 不一致")
    for c in bank.get("conflicts", []):
        if not (c.get("term_en") and c.get("existing_zh") and c.get("new_zh")):
            warns.append(f"conflicts 条目字段不全: {c}")
    return {"ok": not errs, "errors": errs[:20], "warnings": warns[:10],
            "checks": ["evidence_complete", "stats_consistent", "conflicts_actionable"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--existing")
    ap.add_argument("--out", default=".")
    ap.add_argument("--validate", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    inputs = json.load(open(a.input, encoding="utf-8"))
    existing = json.load(open(a.existing, encoding="utf-8")) if a.existing else None
    bank = build(inputs, existing)
    json.dump(bank, open(os.path.join(a.out, "termbank.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    if a.validate:
        v = validate(bank)
        json.dump(v, open(os.path.join(a.out, "validate_report.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(json.dumps({"validate_ok": v["ok"], "errors": len(v["errors"])}, ensure_ascii=False))
    # CSV export (text only, no xlsx)
    import csv
    with open(os.path.join(a.out, "termbank.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["term_zh", "term_en", "domain", "type", "definition",
                                          "source", "status"])
        w.writeheader()
        for t in bank["terms"]:
            w.writerow({k: t.get(k, "") for k in w.fieldnames})
    json.dump({"case_id": "termbank", "status": "success",
               "result": {"termbank": "termbank.json", "csv": "termbank.csv",
                          "stats": bank["stats"], "pending": len(bank["pending_proof"])},
               "evidence": [{"source": a.input, "n_terms": bank["stats"]["n_total"]}],
               "uncertainties": bank["conflicts"]},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(bank["stats"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
