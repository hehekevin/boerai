#!/usr/bin/env python3
"""fig_card.py — 财报图表核对交接单（编写者↔审核者），纯标准库。

用法：
  python fig_card.py create <figures.json> <outdir>      编写者：为每张图建立核对卡（数据+年报出处）
  python fig_card.py review <cards.json> <reviews.csv>  审核者：逐图写核对结论与批注
  python fig_card.py merge <cards.json> <reviews.csv> <outdir>  合并两份记录，列出分歧
  python fig_card.py verify <cards.json> <年报.pdf>     自动回查每个数值能否在年报找到（辅助审核者）

figures.json（编写者提供）:
  [{"fig_id":"F1","title":"营收趋势","slide":4,"data":[{"metric":"revenue","value":12345678900,"unit":"元"}],
    "source":{"page":1,"excerpt":"营业收入 12,345,678,900.00 元"},
    "image":"figs/revenue_trend.png","claims":["营收连续三年增长"]}]
reviews.csv（审核者填写，UTF-8）: fig_id,verdict,comment
  verdict ∈ pass / question / reject
"""
import csv
import json
import os
import sys


def create(figures_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    figs = json.load(open(figures_path, encoding="utf-8"))
    cards = []
    for f in figs:
        cards.append({
            "fig_id": f["fig_id"], "title": f.get("title", ""), "slide": f.get("slide"),
            "data": f.get("data", []), "source": f.get("source", {}),
            "image": f.get("image", ""), "claims": f.get("claims", []),
            "handoff": {"from": "writer", "checklist": [
                "每个数值是否带年报页码", "图注是否写明口径", "claims 是否都能在年报找到依据"]},
            "review": None,
        })
    json.dump({"n": len(cards), "cards": cards,
               "usage": "审核者用 review 子命令逐图填写 verdict(pass/question/reject)+comment"},
              open(os.path.join(out_dir, "cards.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    # 审核者空白表（可直接填）
    with open(os.path.join(out_dir, "reviews_template.csv"), "w", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["fig_id", "verdict", "comment"])
        for c in cards:
            w.writerow([c["fig_id"], "", ""])
    print(json.dumps({"cards": len(cards)}, ensure_ascii=False))
    return 0


def review(cards_path, reviews_path):
    """Attach reviewer verdicts to cards (in place, keeping writer fields intact)."""
    data = json.load(open(cards_path, encoding="utf-8"))
    verdicts = {}
    if os.path.exists(reviews_path):
        with open(reviews_path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if row.get("fig_id"):
                    verdicts[row["fig_id"]] = {"verdict": (row.get("verdict") or "").strip().lower(),
                                               "comment": (row.get("comment") or "").strip()}
    n = 0
    for c in data["cards"]:
        v = verdicts.get(c["fig_id"])
        if v and v["verdict"]:
            c["review"] = {**v, "by": "reviewer"}
            n += 1
    json.dump(data, open(cards_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"reviewed": n, "total": data["n"]}, ensure_ascii=False))
    return 0


def merge(cards_path, reviews_csv, out_dir):
    """Merge writer cards + reviewer csv → conflict list for joint discussion."""
    data = json.load(open(cards_path, encoding="utf-8"))
    verdicts = {}
    if os.path.exists(reviews_csv):
        with open(reviews_csv, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if row.get("fig_id"):
                    verdicts[row["fig_id"]] = {"verdict": (row.get("verdict") or "").strip().lower(),
                                               "comment": (row.get("comment") or "").strip()}
    agree, disagree, pending = [], [], []
    for c in data["cards"]:
        v = verdicts.get(c["fig_id"]) or (c.get("review") or {})
        verdict = (v.get("verdict") or "").strip().lower()
        if verdict == "pass":
            agree.append({"fig_id": c["fig_id"], "title": c["title"]})
        elif verdict in ("question", "reject"):
            disagree.append({"fig_id": c["fig_id"], "title": c["title"], "verdict": verdict,
                             "comment": v.get("comment", ""),
                             "writer_claims": c.get("claims", []),
                             "writer_source": c.get("source", {})})
        else:
            pending.append({"fig_id": c["fig_id"], "title": c["title"]})
    os.makedirs(out_dir, exist_ok=True)
    out = {"n": data["n"], "agree": len(agree), "disagree": len(disagree),
           "pending": len(pending),
           "disagree_items": disagree, "pending_items": pending,
           "rule": "只把 verdict 非 pass 的图列入讨论；讨论后由编写者修订并在 cards.json 记录修订版本"}
    json.dump(out, open(os.path.join(out_dir, "merge_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"agree": out["agree"], "disagree": out["disagree"],
                      "pending": out["pending"]}, ensure_ascii=False))
    return 0


def _load_pages(pdf_path):
    """pypdf 优先（中文年报 CID/ObjStm），回退零依赖 pdfkit。"""
    try:
        import pypdf
        r = pypdf.PdfReader(pdf_path)
        return {i: (pg.extract_text() or "") for i, pg in enumerate(r.pages, start=1)}
    except Exception:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from pdfkit import extract_pdf
        doc = extract_pdf(pdf_path)
        return {pg["no"]: "\n".join(l["text"] for l in pg["lines"]) for pg in doc["pages"]}


def verify(cards_path, pdf_path):
    """Auto-check each card value against the PDF (assists reviewer, does not replace)."""
    data = json.load(open(cards_path, encoding="utf-8"))
    page_texts = _load_pages(pdf_path)
    all_text = "\n".join(page_texts.values())
    compact = all_text.replace(",", "")
    out = []
    for c in data["cards"]:
        for d in c.get("data", []):
            v = d.get("value")
            candidates = {str(v), ("%.2f" % float(v)) if isinstance(v, (int, float)) else str(v),
                          ("%g" % float(v)) if isinstance(v, (int, float)) else str(v)}
            present = any(c in compact or c in all_text for c in candidates)
            hit_page = None
            if present:
                for pno, txt in page_texts.items():
                    ct = txt.replace(",", "")
                    if any(cc in ct for cc in candidates):
                        hit_page = pno
                        break
            out.append({"fig_id": c["fig_id"], "metric": d.get("metric"), "value": v,
                        "found_in_pdf": bool(present), "found_page": hit_page,
                        "claimed_page": (c.get("source") or {}).get("page")})
    res = {"n": len(out), "found": sum(1 for x in out if x["found_in_pdf"]),
           "missing": [x for x in out if not x["found_in_pdf"]],
           "note": "自动回查为辅助证据；审核者仍需核对口径与图注"}
    json.dump(res, open(os.path.join(os.path.dirname(cards_path), "auto_verify.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"found": res["found"], "n": res["n"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: fig_card.py create|review|merge|verify ...", file=sys.stderr)
        sys.exit(2)
    cmd = sys.argv[1]
    if cmd == "create":
        sys.exit(create(sys.argv[2], sys.argv[3]))
    if cmd == "review":
        sys.exit(review(sys.argv[2], sys.argv[3]))
    if cmd == "merge":
        sys.exit(merge(sys.argv[2], sys.argv[3], sys.argv[4]))
    if cmd == "verify":
        sys.exit(verify(sys.argv[2], sys.argv[3]))
    print("unknown command", file=sys.stderr)
    sys.exit(2)
