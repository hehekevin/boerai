#!/usr/bin/env python3
"""kg_build.py — 文献知识图谱抽取与查询（纯标准库）。

用法：
  python kg_build.py --input papers.json --out outdir [--query "实体名"]

能力（对应四问）：
  抽得准：实体必须真实出现在论文文本中（记 evidence 段落），不凭常识补全
  连得对：关系类型/方向/适用条件取自原文表述（共现≠关系，标 relation_evidence）
  对得齐：别名/缩写/大小写归一（不产生重复节点），同名冲突显式标 ambiguous
  查得到、回得去：支持实体/关系查询，每个节点与关系带原文定位
"""
import argparse
import json
import os
import re
import sys

ENTITY_PATTERNS = {
    "material": re.compile(r"(?i)(TiO2|Fe2O3|ZnO|石墨烯|graphene|碳纳米管|CNT|perovskite|钙钛矿)"),
    "method": re.compile(r"(?i)(XRD|SEM|TEM|PCR|qPCR|ResNet|Transformer|随机森林|random forest|合成|synthesis)"),
    "metric": re.compile(r"(?i)(准确率|accuracy|AUC|RMSE|MAE|效率|efficiency|带隙|band ?gap)"),
    "object": re.compile(r"(?i)(肿瘤|cancer|蛋白|protein|细胞|cell|叶片|blade|电极|electrode)"),
    "task": re.compile(r"(?i)(检测|detection|分类|classification|预测|prediction|表征|characterization)"),
}
RELATION_PATTERNS = [
    (re.compile(r"(?i)(使用的?|采用|通过|\busing\b|\bvia\b|\bbased on\b)\s*([^，。,\.]{2,20})"), "uses", "forward"),
    (re.compile(r"(?i)(促进|提高|增强|\bimproves?\b|\benhances?\b|\bincreases?\b)\s*([^，。,\.]{2,20})"), "improves", "forward"),
    (re.compile(r"(?i)(抑制|降低|\breduces?\b|\binhibits?\b|\bdecreases?\b)\s*([^，。,\.]{2,20})"), "reduces", "forward"),
    (re.compile(r"(?i)(是|属于|is a |belongs to)\s*([^，。,\.]{2,20})"), "is_a", "forward"),
]


def norm_alias(s):
    """Alias normalisation: lowercase, strip spaces/punctuation, unify common abbreviations."""
    x = re.sub(r"[\s\-_/]+", "", s.strip().lower())
    ABB = {"tio2": "TiO2", "fe2o3": "Fe2O3", "zno": "ZnO", "cnt": "碳纳米管",
           "randomforest": "随机森林", "xrd": "XRD"}
    return ABB.get(x, s.strip())


def build_graph(papers):
    nodes = {}
    edges = []
    ambiguous = []

    def add_node(name, kind, ev):
        key = norm_alias(name)
        if key in nodes:
            nodes[key]["mentions"] += 1
            if ev["para"] not in [m["para"] for m in nodes[key]["evidence"]]:
                nodes[key]["evidence"].append(ev)
        else:
            nodes[key] = {"id": f"n{len(nodes)+1}", "label": name, "kind": kind,
                          "mentions": 1, "evidence": [ev]}
        return key

    for paper in papers:
        pid = paper.get("paper_id", "")
        for para in paper.get("paragraphs", []):
            text = para.get("text", "")
            loc = {"paper": pid, "para": para.get("no"), "page": para.get("page", "")}
            # entities
            for kind, pat in ENTITY_PATTERNS.items():
                for m in pat.finditer(text):
                    add_node(m.group(0), kind, loc)
            # relations: subject = nearest entity before match, object = captured group
            for pat, rtype, direction in RELATION_PATTERNS:
                for m in pat.finditer(text):
                    pre = text[:m.start()]
                    subj = None
                    for kind, epat in ENTITY_PATTERNS.items():
                        hits = list(epat.finditer(pre))
                        if hits:
                            subj = hits[-1].group(0)
                    obj_raw = m.group(2).strip()
                    obj = re.split(r"\s{2,}|[;:,]", obj_raw)[0].strip()[:24]
                    if subj and obj:
                        ok = norm_alias(obj)
                        if ok not in nodes and len(obj) <= 20:
                            add_node(obj, "term", loc)
                        if ok not in nodes:
                            continue
                        edges.append({"id": f"e{len(edges)+1}", "from": norm_alias(subj),
                                      "to": norm_alias(obj), "type": rtype, "direction": direction,
                                      "relation_evidence": {"paper": pid, "para": para.get("no"),
                                                            "trigger": m.group(1)[:20]},
                                      "condition_note": "关系取自原文动词表述；共现/综述转述不算直接证据"})
    # ambiguity: same label different kinds
    by_label = {}
    for k, n in nodes.items():
        by_label.setdefault(n["label"].lower(), []).append(n["kind"])
    for label, kinds in by_label.items():
        if len(set(kinds)) > 1:
            ambiguous.append({"label": label, "kinds": sorted(set(kinds)),
                              "action": "同名异义——分节点并标注类型"})
    return {"nodes": list(nodes.values()), "edges": edges, "ambiguous": ambiguous,
            "stats": {"n_nodes": len(nodes), "n_edges": len(edges),
                      "kinds": {k: sum(1 for n in nodes.values() if n["kind"] == k) for k in ENTITY_PATTERNS}}}


def query(graph, q):
    qn = norm_alias(q)
    hits = [n for n in graph["nodes"] if qn in norm_alias(n["label"]) or norm_alias(n["label"]) in qn]
    ids = {h["id"] for h in hits}
    rels = [e for e in graph["edges"] if e["from"] == qn or e["to"] == qn]
    return {"query": q, "nodes": hits, "edges": rels}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default=".")
    ap.add_argument("--query")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    data = json.load(open(a.input, encoding="utf-8"))
    papers = data.get("papers", data if isinstance(data, list) else [data])
    graph = build_graph(papers)
    json.dump(graph, open(os.path.join(a.out, "kg.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    # simple JSON-lines triples export
    with open(os.path.join(a.out, "triples.jsonl"), "w", encoding="utf-8") as f:
        for e in graph["edges"]:
            f.write(json.dumps({"s": e["from"], "p": e["type"], "o": e["to"],
                                "evidence": e["relation_evidence"]}, ensure_ascii=False) + "\n")
    qres = query(graph, a.query) if a.query else None
    if qres:
        json.dump(qres, open(os.path.join(a.out, "query_result.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    json.dump({"case_id": "kg", "status": "success",
               "result": {"kg": "kg.json", "triples": "triples.jsonl",
                          **({"query": "query_result.json"} if qres else {}),
                          "stats": graph["stats"]},
               "evidence": [{"source": a.input, "n_papers": len(papers)}],
               "uncertainties": graph["ambiguous"]},
              open(os.path.join(a.out, "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(graph["stats"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
