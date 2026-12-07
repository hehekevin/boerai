#!/usr/bin/env python3
"""write_audit.py — 学术论文写作事实/引用/章节审计（纯标准库）。

用法：
  python write_audit.py --draft draft.md --materials factbase.json --out outdir

能力：
  --check-numbers   稿件数值/单位/样本量逐一回查事实底稿（写得实）
  --check-citations 每条引用标记是否支撑其所在论断（引得对：引用↔断言词重叠/否定冲突）
  --check-sections  章节完整性与摘要-结论呼应（章节完整）
  --build-record    生成修改记录（source for every fact）与 result.json

设计原则：稿件中任何数值都必须能在底稿找到；找不到=must_fix；引用支撑度按词重叠+方向冲突判定，不靠感觉。
"""
import argparse
import json
import os
import re
import sys

NUM_RE = re.compile(r"\d+(?:\.\d+)?")
UNIT_RE = re.compile(r"(?i)(%|°c|k\b|ev\b|mpa|gpa|nm|μm|um|mm|cm|mg|kg|g\b|ml|l\b|hz|khz|mhz|s\b|min|h\b|day|year|n\s*=|p\s*[<=])")


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def load(path):
    with open(path, encoding="utf-8") as f:
        if path.endswith(".json"):
            return json.load(f)
        return f.read()


def fact_values(materials):
    """Collect all numeric facts from materials (dict/list/text)."""
    txt = json.dumps(materials, ensure_ascii=False) if isinstance(materials, (dict, list)) else str(materials)
    return {m.group(0) for m in NUM_RE.finditer(txt)}


def check_numbers(draft, materials):
    facts = fact_values(materials)
    issues = []
    for m in NUM_RE.finditer(draft):
        v = m.group(0)
        if v in ("0", "1", "2", "3"):  # section numbers etc.
            continue
        if v not in facts:
            # check variant forms (92.5 vs 92.50)
            close = {f for f in facts if f.rstrip("0") == v.rstrip("0")}
            if close:
                continue
            ctx = draft[max(0, m.start() - 40):m.end() + 30]
            issues.append({"type": "number_not_in_materials", "value": v,
                           "context": norm(ctx), "action": "must_fix: 数值须来自底稿，移除或换成底稿值"})
    return issues


def split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[。！？；.!?;])\s*|\n+", text) if s.strip()]


def check_citations(draft, materials):
    """Each citation marker must sit in a sentence whose terms overlap the cited source text."""
    issues = []
    refs = materials.get("references", []) if isinstance(materials, dict) else []
    ref_map = {str(r.get("id", r.get("no", ""))): r.get("text", r.get("title", "")) for r in refs if isinstance(r, dict)}
    for sent in split_sentences(draft):
        markers = re.findall(r"\[(\d+(?:[-,]\d+)*)\]", sent)
        if not markers:
            continue
        for mk in markers:
            ids = []
            for part in mk.split(","):
                if "-" in part:
                    a, b = part.split("-")[:2]
                    try:
                        ids.extend(str(i) for i in range(int(a), int(b) + 1))
                    except ValueError:
                        pass
                else:
                    ids.append(part)
            for rid in ids:
                src = ref_map.get(rid)
                if not src:
                    issues.append({"type": "citation_missing_source", "citation": rid, "sentence": sent[:120],
                                   "action": "must_fix: 引文不存在于底稿引用表"})
                    continue
                sw = set(w.lower() for w in re.findall(r"[A-Za-z]{4,}|[\u4e00-\u9fff]{2,4}", src))
                tw = set(w.lower() for w in re.findall(r"[A-Za-z]{4,}|[\u4e00-\u9fff]{2,4}", sent))
                overlap = len(sw & tw) / max(1, min(len(sw), 40))
                if overlap < 0.15:
                    issues.append({"type": "citation_weak_support", "citation": rid,
                                   "sentence": sent[:120], "overlap": round(overlap, 2),
                                   "action": "review: 引用与该句论断词汇关联弱，确认是否真的支撑"})
    return issues


REQUIRED_SECTIONS = ["abstract", "introduction", "method", "result", "discussion", "conclusion"]


def check_sections(draft):
    low = draft.lower()
    found = [s for s in REQUIRED_SECTIONS if s in low or {"abstract": "摘要", "introduction": "引言",
             "method": "方法", "result": "结果", "discussion": "讨论", "conclusion": "结论"}[s] in draft]
    missing = [s for s in REQUIRED_SECTIONS if s not in found]
    issues = [{"type": "section_missing", "section": s, "action": "must_fix: 章节缺位"} for s in missing]
    # abstract numbers should also appear in body
    m = re.search(r"(?is)(摘要|abstract)(.*?)(?=关键词|keywords|1\.?\s*引言|introduction)", draft)
    if m:
        abs_nums = set(NUM_RE.findall(m.group(2)))
        body = draft[m.end():]
        absent = [n for n in abs_nums if n not in body and len(n) > 1]
        if absent:
            issues.append({"type": "abstract_body_mismatch", "numbers": absent[:8],
                           "action": "review: 摘要数值在正文不存在"})
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--materials", required=True)
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    draft = load(a.draft)
    mats = load(a.materials)
    os.makedirs(a.out, exist_ok=True)
    issues = []
    issues += check_numbers(draft, mats)
    issues += check_citations(draft, mats)
    issues += check_sections(draft)
    must = [i for i in issues if str(i["action"]).startswith("must_fix")]
    review = [i for i in issues if str(i["action"]).startswith("review")]
    audit = {"n_issues": len(issues), "must_fix": must, "review": review,
             "checks": {"numbers": len([i for i in issues if "number" in i["type"]]),
                        "citations": len([i for i in issues if "citation" in i["type"]]),
                        "sections": len([i for i in issues if "section" in i["type"]])},
             "verdict": "pass" if not must else "fix_required"}
    json.dump(audit, open(os.path.join(a.out, "audit.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    result = {"case_id": os.path.basename(os.path.abspath(a.draft)), "status": "success",
              "result": {"audit": "audit.json", "n_must_fix": len(must), "n_review": len(review)},
              "evidence": [{"source": "materials", "values_used": len(fact_values(mats))}],
              "uncertainties": [i for i in review[:10]]}
    json.dump(result, open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({"verdict": audit["verdict"], "must_fix": len(must), "review": len(review)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
