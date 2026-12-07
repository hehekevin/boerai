#!/usr/bin/env python3
"""nano_build.py — Nanopublication 断言拆分与证据绑定（纯标准库）。

用法：
  python nano_build.py --claim "一段结论" --source source.json --out outdir

能力（对应四问）：
  拆得细：一段结论拆成多条各自可判真假的断言（句子级+要素级：数值/条件/比较/因果/范围）
  对得上：每条断言定位最小证据片段（句子级 excerpt + 位置），无证据标 unsupported
  来源可追溯：每个断言绑定 source（paper_id/段落/页码）
  导出可用：输出 JSON-LD（np 结构：assertion/provenance/pubinfo 三图）+ Turtle-lite 文本
"""
import argparse
import json
import os
import re
import sys


def split_assertions(claim):
    """Split into independently checkable assertions at sentence level + connective level."""
    sents = [s.strip() for s in re.split(r"(?<=[。；;.!?])\s*", claim) if s.strip()]
    out = []
    for s in sents:
        # further split on contrast/causal connectives that make separate checkable claims
        parts = re.split(r"(?<=，)(?:但|然而|而|因此|由于|不过|however|but|therefore|because)\s*", s)
        if len(parts) > 1:
            out.extend(p.strip() for p in parts if p.strip())
        else:
            out.append(s)
    meta = []
    for i, a in enumerate(out, 1):
        kinds = []
        if re.search(r"\d+\.?\d*", a):
            kinds.append("numeric")
        if re.search(r"(?i)(高于|低于|优于|超过|more than|higher|lower)", a):
            kinds.append("comparison")
        if re.search(r"(?i)(导致|由于|因此|because|cause|leads? to)", a):
            kinds.append("causal")
        if re.search(r"(?i)(仅|只在|在.*条件|only|limited to)", a):
            kinds.append("scoped")
        meta.append({"id": f"a{i}", "assertion": a, "kinds": kinds or ["plain"],
                     "falsifiable": bool(kinds) or len(a) > 12})
    return meta


ZH_EN = {"模型": ["model"], "准确率": ["accuracy"], "患者": ["patients", "patient"],
         "基线": ["baseline"], "提升": ["outperform", "improve", "improvement"],
         "实验室": ["lab", "laboratory"], "条件": ["conditions", "condition"],
         "泛化": ["generalize", "generalization"], "样本": ["samples", "sample"],
         "方法": ["method"], "结果": ["results", "result"], "显著": ["significantly"]}


def expand_tokens(toks, raw):
    out = set(toks)
    for zh, ens in ZH_EN.items():
        if zh in raw:
            for e in ens:
                out.add(e)
    return out


def match_evidence(assertions, source_paragraphs):
    """For each assertion find minimal supporting paragraph excerpt (max term overlap)."""
    out = []
    for a in assertions:
        atoks = set(re.findall(r"[A-Za-z]{3,}|[\u4e00-\u9fff]{2}", a["assertion"].lower()))
        atoks = expand_tokens(atoks, a["assertion"])
        best, best_score = None, 0.0
        for para in source_paragraphs:
            text = para.get("text", "")
            ptoks = set(re.findall(r"[A-Za-z]{3,}|[\u4e00-\u9fff]{2}", text.lower()))
            if not ptoks:
                continue
            score = len(atoks & ptoks) / max(1, min(len(atoks), 30))
            if score > best_score:
                best, best_score = {"text": text[:300], "para_no": para.get("no"),
                                    "page": para.get("page", "")}, score
        if best and best_score >= 0.2:
            # minimal excerpt: window around best matching term
            excerpt = best["text"]
            for t in list(atoks)[:6]:
                m = re.search(re.escape(t), excerpt, re.I)
                if m:
                    excerpt = excerpt[max(0, m.start() - 30):m.end() + 60]
                    break
            a2 = dict(a)
            a2["evidence"] = {"excerpt": excerpt.strip()[:200], "para_no": best["para_no"],
                              "page": best["page"], "overlap": round(best_score, 2)}
            a2["support"] = "supported" if best_score >= 0.35 else "partial"
        else:
            a2 = dict(a)
            a2["evidence"] = None
            a2["support"] = "unsupported"
            a2["note"] = "未找到最小充分证据——不得编造，列入待补"
        out.append(a2)
    return out


def export_np(assertions, meta):
    """JSON-LD nanopublication skeleton: assertion + provenance + pubinfo."""
    np = {
        "@context": "https://w3id.org/nanopub/context",
        "np": {"assertion": {"@id": "urn:np:assertion", "@graph": [
            {"@id": f"urn:np:a{i}", "rdf:type": "np:Assertion",
             "np:text": a["assertion"], "np:kinds": a["kinds"],
             "np:support": a.get("support", "unknown")}
            for i, a in enumerate(assertions, 1)]},
            "provenance": {"@id": "urn:np:provenance", "prov:wasGeneratedBy": [
            {"@id": f"urn:np:a{i}", "prov:used": a.get("evidence", {}).get("para_no") if a.get("evidence") else None,
             "prov:atLocation": a.get("evidence", {}).get("page") if a.get("evidence") else None}
            for i, a in enumerate(assertions, 1)]},
            "pubinfo": {"@id": "urn:np:pubinfo", "np:created": meta.get("created", ""),
                        "np:creator": meta.get("creator", "dafeiyu"),
                        "np:source": meta.get("source_title", "")}},
        "summary": {"n_assertions": len(assertions),
                    "n_supported": sum(1 for a in assertions if a.get("support") == "supported"),
                    "n_partial": sum(1 for a in assertions if a.get("support") == "partial"),
                    "n_unsupported": sum(1 for a in assertions if a.get("support") == "unsupported")}
    }
    ttl = []
    for i, a in enumerate(assertions, 1):
        ttl.append(f"@prefix np: <https://w3id.org/nanopub/> .")
        ttl.append(f'<urn:np:a{i}> np:text "{a["assertion"][:100]}" ;')
        ttl.append(f'  np:support "{a.get("support","unknown")}" .')
    return np, "\n".join(ttl)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--claim", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    src = json.load(open(a.source, encoding="utf-8"))
    paras = src.get("paragraphs", src if isinstance(src, list) else [])
    assertions = split_assertions(a.claim)
    assertions = match_evidence(assertions, paras)
    np, ttl = export_np(assertions, {"source_title": src.get("title", ""), "created": "2026-12"})
    json.dump(assertions, open(os.path.join(a.out, "assertions.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump(np, open(os.path.join(a.out, "nanopublication.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(a.out, "nanopublication.ttl"), "w", encoding="utf-8").write(ttl)
    json.dump({"case_id": "nanopub", "status": "success",
               "result": {"assertions": "assertions.json", "np": "nanopublication.json",
                          "ttl": "nanopublication.ttl", "summary": np["summary"]},
               "evidence": [{"source": "source.json", "n_paragraphs": len(paras)}],
               "uncertainties": [{"unsupported": [x["assertion"][:60] for x in assertions
                                                  if x.get("support") == "unsupported"]}]},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(np["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
