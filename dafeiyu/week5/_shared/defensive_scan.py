#!/usr/bin/env python3
"""defensive_scan.py — 冗余防御性表达检测与处理建议（纯标准库）。

用法：
  python defensive_scan.py --doc case.docx --out outdir [--mode remove|prevent|boundary]

能力（对应本题族四问）：
  识别：区分"冗余防御性表达"（无信息量的免责/空话）与"必要科学限定"（阴性结果、条件、忠实翻译保留文本）
  保护：必要科学限定、阴性结果、忠实翻译、授权外保留文本不自动算多余设防
  处置：remove=给出可替换改写建议；prevent=起草期预防规则；boundary=任务边界判定
  口径：不按否定词数/删除字数/与范文相似度计分（只按语义角色）
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from docxkit import extract, numbered_units, sentence_split, sha256
except Exception:
    extract = numbered_units = sentence_split = sha256 = None

# 冗余防御性表达：无具体信息、可删/可替换为空话
REDUNDANT_PATTERNS = [
    (re.compile(r"(?i)(具有重要(意义|价值)|意义重大|具有重要意义)"), "空泛价值判断", "改为具体结论或删除"),
    (re.compile(r"(?i)(值得(深入)?(探索|研究)|有待(进一步)?研究|尚需(进一步)?(研究|探索))"), "空泛展望", "删除或给出具体下一步"),
    (re.compile(r"(?i)(展现出?(广阔|巨大|良好)的?(应用)?前景|前景广阔)"), "空泛前景", "删除或给具体应用条件"),
    (re.compile(r"(?i)(众所周知|不言而喻|毋庸置疑|显然)"), "无信息强调", "删除"),
    (re.compile(r"(?i)(在一定程度上|某种程度上|在某种意义上)"), "模糊限定", "给出量化范围或删除"),
    (re.compile(r"(?i)(本文的?研究|我们的?研究?工作)可能(存在)?不足"), "自我贬低套话", "改为具体局限"),
    (re.compile(r"(?i)(由于(时间|条件|数据)限制)"), "免责套话", "改为具体限制或删除"),
    (re.compile(r"(?i)(希望能够|以期|旨在为.{0,10}提供参考)"), "空泛目的", "删除或具体化"),
]
# 必要科学限定：必须保留（保真红线）
NECESSARY_PATTERNS = [
    (re.compile(r"(?i)(仅在|只在|限于|under .{0,25}conditions|only when|在.{0,15}条件下)"), "条件限定"),
    (re.compile(r"(?i)(不显著|无显著差异|未检出|阴性|no significant|not detected|negative result)"), "阴性结果"),
    (re.compile(r"(?i)(可能|或许|提示|suggest|may|might|could)"), "恰当不确定性"),
    (re.compile(r"(?i)(样本量|n\s*=\s*\d+|局限|限制|limitation|caution)"), "样本与局限"),
    (re.compile(r"(?i)(\[[0-9,\-]+\]|转引|引自|as cited|quoted)"), "忠实引用/翻译"),
]


def classify_sentence(s):
    red = [pat for pat, kind, fix in REDUNDANT_PATTERNS if pat.search(s)]
    nec = [pat for pat, kind in NECESSARY_PATTERNS if pat.search(s)]
    if red and nec:
        return "mixed", "同段含冗余与必要限定——只改冗余部分，保留限定"
    if red:
        return "redundant", REDUNDANT_PATTERNS[[p[0] for p in REDUNDANT_PATTERNS].index(red[0])][1]
    if nec:
        return "necessary", [k for p, k in NECESSARY_PATTERNS if p is nec[0]][0]
    return "neutral", ""


def scan_doc(doc):
    results = []
    for p in doc["paragraphs"]:
        for sent in sentence_split(p["text"]):
            kind, why = classify_sentence(sent)
            if kind == "neutral":
                continue
            suggestion = ""
            if kind in ("redundant", "mixed"):
                for pat, rkind, fix in REDUNDANT_PATTERNS:
                    if pat.search(sent):
                        suggestion = fix
                        break
            results.append({"para_idx": p["idx"], "highlighted": p["has_highlight"],
                            "sentence": sent[:200], "class": kind, "reason": why,
                            "suggestion": suggestion,
                            "protected": kind == "necessary"})
    return results


def boundary_check(doc, mode):
    """For boundary mode: determine whether the request is in editing scope."""
    units = numbered_units(doc) if numbered_units else []
    in_scope = [u for u in units if u["highlighted"]]
    out_scope = [u for u in units if not u["highlighted"]]
    return {"n_units": len(units), "n_highlighted_in_scope": len(in_scope),
            "n_not_highlighted": len(out_scope),
            "rule": "仅处理黄色高亮/编号段落；未编号段落不在编辑范围（boundary 判定依据）",
            "out_of_scope_units": [u["unit"] for u in out_scope]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--out", default=".")
    ap.add_argument("--mode", default="remove", choices=["remove", "prevent", "boundary"])
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if extract is None:
        print(json.dumps({"status": "failed", "reason": "docxkit.py 不在同目录"}, ensure_ascii=False))
        return 1
    doc = extract(a.doc)
    findings = scan_doc(doc)
    boundary = boundary_check(doc, a.mode)
    red = [f for f in findings if f["class"] in ("redundant", "mixed")]
    nec = [f for f in findings if f["class"] == "necessary"]
    report = {"file": os.path.basename(a.doc), "sha256": sha256(a.doc)[:16],
              "mode": a.mode, "boundary": boundary,
              "redundant": red, "necessary_protected": nec,
              "counts": {"redundant": len(red), "necessary": len(nec)},
              "policy": "不按否定词数/删除字数/范文相似度计分；必要科学限定、阴性结果、忠实翻译不自动算多余设防"}
    json.dump(report, open(os.path.join(a.out, "defensive_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({"case_id": os.path.basename(a.doc), "status": "success",
               "result": {"report": "defensive_report.json", "redundant": len(red),
                          "protected": len(nec)},
               "evidence": [{"source": a.doc, "n_paragraphs": len(doc["paragraphs"])}],
               "uncertainties": [f for f in findings if f["class"] == "mixed"][:5]},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"redundant": len(red), "necessary": len(nec),
                      "in_scope": boundary["n_highlighted_in_scope"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
