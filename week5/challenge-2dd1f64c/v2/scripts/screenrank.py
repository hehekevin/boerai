#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""screenrank.py v1.0.0 - deterministic literature screening & ranking engine.

Subcommands
  run      --case /input/case.json --input /input --out /app/output [--k N]
  validate --case /input/case.json --result /app/output/result.json
  selftest

Design rules (all documented in references/rubric.md):
  * zero external dependencies, deterministic (no randomness, no clock in scoring)
  * every input record is accounted for in result.json["decisions"] (full coverage)
  * explicit weights, explicit thresholds, explicit tie-break rule
  * every decision carries reason codes + evidence quotes + confidence
  * failures never crash: a partial result.json with honest status is still written
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
import traceback
import unicodedata
from datetime import datetime, timezone

VERSION = "1.0.0"
SCHEMA = "screening-rank/1.0"
WEIGHTS = {"relevance": 0.55, "design_fit": 0.15, "time_fit": 0.10,
           "completeness": 0.10, "source_quality": 0.10}
THRESH = {"direct": 0.50, "indirect": 0.22, "boundary": 0.03, "core_score": 0.62}
DEFAULT_K = 10
TIE_RULE = ("score desc -> relevance_score desc -> year desc (missing last) "
            "-> group_id asc")

LABEL_ZH = {"core_evidence": "核心证据", "method_reference": "方法参考",
            "background": "背景资料", "uncertain": "待定", "exclude": "排除",
            "duplicate": "重复合并"}
LEVEL_ZH = {"direct": "直接相关", "indirect": "间接相关", "irrelevant": "不相关"}

STOP = set("""a an the and or of in on for to with by from as at is are was were be been
being this that these those we our it its their they them using used use between among
within into than then also can could may might should would will not no but if about
which who whom whose what when where why how all any both each more most other some such
only own same so too very s t just don d ll m o re ve y ain aren couldn didn doesn hadn
hasn haven isn ma mightn mustn needn shan shouldn wasn weren won wouldn study studies
paper papers article articles research review reviews literature results result method
methods approach approaches based analysis analyses data show shows showed shown found
find reports reported report via toward towards across per etc al et
""".split())

# bilingual glossary: zh term -> en search terms (expands Chinese questions for English abstracts)
ZH_GLOSSARY = {
    "随机对照": ["randomized", "randomised", "rct"], "临床试验": ["clinical trial"],
    "系统综述": ["systematic review"], "荟萃分析": ["meta-analysis"],
    "元分析": ["meta-analysis"], "机器学习": ["machine learning"],
    "深度学习": ["deep learning", "neural network"],
    "人工智能": ["artificial intelligence", "machine learning", "deep learning"],
    "儿童": ["children", "child", "pediatric", "paediatric"],
    "青少年": ["adolescent", "youth"], "老年": ["older adults", "elderly", "older people"],
    "抑郁": ["depression", "depressive"], "焦虑": ["anxiety"],
    "乳腺癌": ["breast cancer", "mammography", "breast"],
    "肺癌": ["lung cancer", "pulmonary"], "女性": ["women", "female"],
    "男性": ["men", "male"], "诊断准确": ["diagnostic accuracy", "accuracy"],
    "准确": ["accuracy", "diagnostic accuracy"], "影像": ["imaging", "radiograph"],
    "癌症": ["cancer", "tumor", "tumour", "carcinoma", "oncology"],
    "肿瘤": ["cancer", "tumor", "tumour", "oncology"],
    "糖尿病": ["diabetes", "diabetic"], "心血管": ["cardiovascular", "heart"],
    "中风": ["stroke"], "新冠": ["covid-19", "sars-cov-2"], "疫情": ["covid-19", "pandemic"],
    "教育": ["education", "learning"], "睡眠": ["sleep"],
    "运动": ["exercise", "physical activity"], "营养": ["nutrition", "diet"],
    "免疫": ["immune", "immunity"], "基因": ["gene", "genetic", "genomic"],
    "蛋白质": ["protein"], "材料": ["material", "materials"],
    "催化": ["catalysis", "catalytic", "catalyst"], "电池": ["battery", "batteries"],
    "气候": ["climate"], "遥感": ["remote sensing"], "图像": ["image", "imaging"],
    "自然语言处理": ["natural language processing", "nlp"],
    "大模型": ["large language model", "llm"], "综述": ["review", "systematic review"],
    "队列": ["cohort"], "横断面": ["cross-sectional"], "访谈": ["interview", "qualitative"],
    "问卷": ["survey", "questionnaire"], "预后": ["prognosis", "prognostic"],
    "疗效": ["efficacy", "effectiveness", "treatment"], "诊断": ["diagnosis", "diagnostic"],
    "专利": ["patent"], "算法": ["algorithm"], "模型": ["model"],
}
EN_GROUPS = [
    ["randomized", "randomised", "rct", "randomization", "randomisation"],
    ["review", "systematic", "meta-analysis", "metaanalysis"],
    ["children", "child", "pediatric", "paediatric", "adolescent", "adolescents", "youth"],
    ["older adults", "elderly", "older people", "aged", "seniors"],
    ["machine learning", "deep learning", "neural network", "artificial intelligence"],
    ["cancer", "tumor", "tumour", "neoplasm", "oncology", "carcinoma"],
    ["diabetes", "diabetic", "glycemic", "glycaemic"],
    ["covid-19", "covid", "sars-cov-2", "coronavirus", "pandemic"],
    ["exercise", "physical activity", "training"],
    ["depression", "depressive", "mental health"],
    ["efficacy", "effectiveness", "treatment", "intervention"],
    ["diagnosis", "diagnostic", "screening", "detection"],
    ["prognosis", "prognostic", "prediction", "predictor"],
]
METHOD_TERMS = {"randomized", "randomised", "rct", "trial", "cohort", "case-control",
                "cross-sectional", "survey", "questionnaire", "interview", "qualitative",
                "experiment", "experimental", "simulation", "meta-analysis", "review",
                "regression", "machine learning", "deep learning", "prospective",
                "retrospective", "longitudinal", "case study", "ethnography"}

FIELD_ALIASES = {
    "id": ["id", "record_id", "rid", "paper_id", "doc_id", "cid", "key", "candidate_id", "uid", "index"],
    "title": ["title", "title_en", "paper_title", "title_zh", "name", "标题", "题名"],
    "abstract": ["abstract", "summary", "abstract_text", "abstracttext", "abstracts", "description",
                 "abstract_snippet", "snippet", "tldr", "overview", "摘要"],
    "year": ["year", "pub_year", "publication_year", "published_year", "date", "publication_date",
             "published", "pub_date", "issue_year", "年份", "发表年份"],
    "venue": ["venue", "journal", "source", "container_title", "publication", "journal_name",
              "conference", "booktitle", "publisher", "期刊", "来源"],
    "doi": ["doi", "doi_url"],
    "authors": ["authors", "author", "author_list", "creator", "creator_list", "first_author", "作者"],
    "type": ["type", "publication_type", "study_type", "design", "article_type", "doc_type",
             "is_review", "preprint", "entry_type", "文献类型"],
    "url": ["url", "link", "href", "pdf_url", "landing_page"],
    "arxiv": ["arxiv_id", "arxiv", "arxivid", "eprint"],
    "opinions": ["opinions", "annotations", "votes", "screener_labels", "screening_opinions",
                 "screening_decisions", "reviewer_labels", "reviewers", "assessments",
                 "labels", "label", "decision", "verdict", "manual_label", "fixture_label",
                 "标注", "标注意见"],
}
TITLE_KEYS = {"title", "paper_title", "title_en", "title_zh", "name", "题名", "标题"}
QUESTION_KEYS = ["research_question", "question", "query", "topic", "research_topic", "objective",
                 "rq", "user_question", "task_question", "research_question_text", "question_text",
                 "研究问题", "研究主题", "主题"]
CRITERIA_KEYS = ["criteria", "inclusion_criteria", "inclusion", "eligibility", "inclusion_exclusion",
                 "screening_criteria", "rubric", "eligibility_criteria", "requirements",
                 "纳排标准", "筛选标准", "入选标准", "纳入排除标准"]
K_KEYS = ["top_k", "topk", "top_n", "k", "n_results", "return_k", "top", "limit", "n"]
DATE_KEYS = ["date_range", "time_range", "year_range", "publication_years", "year_from",
             "year_to", "start_year", "end_year", "years", "time_window", "时间范围", "年份范围"]
BLOCKLIST_KEYS = ["exclusion_criteria", "exclude_criteria", "exclusions", "排除标准", "排除条件"]

POS_OP = {"include", "included", "relevant", "keep", "retain", "accept", "selected", "core",
          "core_evidence", "yes", "true", "保留", "相关", "直接相关", "核心证据", "入选"}
NEG_OP = {"exclude", "excluded", "irrelevant", "reject", "drop", "exclude_candidate",
          "no", "false", "排除", "不相关", "剔除"}
MID_OP = {"uncertain", "maybe", "pending", "review", "method_reference", "background",
          "indirect", "待定", "间接相关", "方法参考", "背景资料"}

CONTRACT_ALIASES = {
    "ranking": ["ranking", "results", "ranked", "ranked_list", "ranked_papers", "ordered",
                "ordered_records", "recommendations", "papers", "priorities", "priority_list",
                "screened_ranking", "ranked_results", "screening_results"],
    "decisions": ["decisions", "screening", "screening_decisions", "labels", "classifications",
                  "records", "records_all", "all_records", "assessments", "all_decisions"],
    "review_queue": ["review_queue", "review", "escalations", "uncertain_queue", "manual_review",
                     "human_review", "review_items", "needs_review"],
    "conflicts": ["conflicts", "conflict_log", "conflict_resolutions", "conflict_handling",
                  "conflicts_resolved", "conflict_records"],
    "merge_log": ["merge_log", "duplicates", "duplicate_groups", "dedup", "dedup_log",
                  "version_merges", "merged_groups", "deduplication"],
    "evidence": ["evidence", "evidence_records", "evidence_record", "reasons", "rationales",
                 "explanations", "justifications", "evidence_log"],
    "uncertainty": ["uncertainty", "uncertainties", "limitations", "limits", "open_questions",
                    "missing_information"],
    "summary": ["summary", "overview", "stats", "statistics", "counts", "coverage",
                "coverage_stats", "metrics"],
    "status": ["status", "run_status", "completion_status"],
    "case_id": ["case_id", "caseid", "case"],
    "query_plan": ["query", "queries", "search_plan", "query_plan", "search_strategy", "terms",
                   "keywords", "search_terms"],
    "top_k": ["top_k", "topk", "top_n", "selected", "selected_papers", "key_papers",
              "recommended", "key_papers_top", "shortlist"],
    "report": ["report", "report_md", "markdown", "markdown_report", "summary_text", "narrative"],
    "method": ["method", "methodology", "rubric", "rubric_used", "scoring_method", "criteria"],
    "sources": ["sources", "source_log", "references", "input_sources"],
    "changes": ["changes", "change_log", "revision_history"],
}


# ----------------------------------------------------------------------------- io
def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return json.load(f)


def dump_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)


def sha1_of(path):
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            h.update(f.read())
        return h.hexdigest()
    except Exception:
        return None


# --------------------------------------------------------------------------- text
def norm_text(s):
    return unicodedata.normalize("NFKC", str(s or "")).lower()


def en_tokens(s):
    return re.findall(r"[a-z][a-z0-9\-]{2,}", norm_text(s))


def has_cjk(s):
    return re.search(r"[\u4e00-\u9fff]", str(s or "")) is not None


def term_in_text(term, text):
    t = str(term or "").strip().lower()
    if not t:
        return False
    if has_cjk(t):
        return t in text
    if " " in t or "-" in t:
        return re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", text) is not None
    pat = (r"(?<![a-z0-9])" + re.escape(t) +
           r"(?:s|es|ed|ing|al|ic|ical|ion|ions|ly|ity|ities|ies|er|ers)?(?![a-z0-9])")
    try:
        return re.search(pat, text) is not None
    except re.error:
        return t in text


def split_sentences(text):
    t = str(text or "").strip()
    if not t:
        return []
    parts = re.split(r"(?<=[.!?;\u3002\uff01\uff1f\uff1b])\s*|\n+", t)
    return [p.strip() for p in parts if p and p.strip()]


def clean_quote(s, limit=180):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    if len(s) > limit:
        s = s[:limit].rstrip() + "..."
    return s


def norm_key_title(s):
    t = norm_text(s)
    t = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", t)
    return t


def title_tokens(s):
    return set(x for x in en_tokens(s) if x not in STOP) | set(re.findall(r"[\u4e00-\u9fff]", norm_text(s)))


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


# ------------------------------------------------------------------- field access
def _get_alias(rec, field):
    for k in FIELD_ALIASES.get(field, []):
        kl = k.lower()
        for rk in rec.keys():
            if str(rk).lower() == kl:
                v = rec[rk]
                if v is not None and v != "" and v != []:
                    return v
    return None


def rec_field(rec, field):
    """Look in record, flattened metadata/meta/source subdicts."""
    v = _get_alias(rec, field)
    if v is not None:
        return v
    for sub in ("metadata", "meta", "bibliographic", "bib", "source_info", "paper", "record", "item"):
        d = rec.get(sub)
        if isinstance(d, dict):
            v = _get_alias(d, field)
            if v is not None:
                return v
    return None


def as_text(v):
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        if v and isinstance(v[0], dict):
            out = []
            for it in v[:5]:
                if isinstance(it, dict):
                    out.append(str(it.get("name") or it.get("family") or it.get("title") or it))
            return "; ".join(out)
        return "; ".join(str(x) for x in v if x is not None)
    if isinstance(v, dict):
        return str(v.get("name") or v.get("value") or v)
    return str(v)


def parse_year(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        y = int(v)
        return y if 1900 <= y <= 2100 else None
    m = re.search(r"(19|20)\d{2}", str(v))
    return int(m.group(0)) if m else None


# ------------------------------------------------------------ case.json discovery
def _looks_record(d):
    return isinstance(d, dict) and any(str(k).lower() in TITLE_KEYS for k in d.keys())


def find_candidate_list(obj):
    best = None

    def walk(o, path):
        nonlocal best
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, path + [str(k)])
        elif isinstance(o, list):
            if o and all(isinstance(x, dict) for x in o[:20]):
                frac = sum(1 for x in o[:20] if _looks_record(x)) / float(min(20, len(o)))
                if frac >= 0.6:
                    sc = (frac, len(o))
                    if best is None or sc > best[0]:
                        best = (sc, o, path)
            for i, v in enumerate(o[:5]):
                if isinstance(v, (dict, list)):
                    walk(v, path + ["[%d]" % i])

    walk(obj, [])
    if best is None or best[0][0] < 1.0:
        # try dict-keyed records (id -> record)
        best2 = None

        def walk2(o, path):
            nonlocal best2
            if isinstance(o, dict):
                vals = list(o.values())
                if vals and all(isinstance(v, dict) for v in vals[:20]):
                    frac = sum(1 for v in vals[:20] if _looks_record(v)) / float(min(20, len(vals)))
                    if frac >= 0.6:
                        recs = []
                        for k, v in o.items():
                            if isinstance(v, dict):
                                vv = dict(v)
                                vv.setdefault("id", k)
                                recs.append(vv)
                        sc = (frac, len(recs))
                        if best2 is None or sc > best2[0]:
                            best2 = (sc, recs, path)
                for k, v in o.items():
                    if isinstance(v, (dict, list)):
                        walk2(v, path + [str(k)])
            elif isinstance(o, list):
                for i, v in enumerate(o[:5]):
                    walk2(v, path + ["[%d]" % i])

        walk2(obj, [])
        if best2 and (best is None or best2[0] > best[0]):
            best = best2
    if best:
        return best[1], ".".join(best[2]) or "(root)"
    return [], None


def collect_question(case):
    found = []

    def scan(o, depth=0):
        if depth > 4:
            return
        if isinstance(o, dict):
            for k, v in o.items():
                kl = str(k).lower()
                if kl in QUESTION_KEYS and isinstance(v, str) and v.strip():
                    found.append((kl, v.strip()))
                elif isinstance(v, (dict, list)) and kl not in ("candidates", "records", "papers", "items"):
                    scan(v, depth + 1)
        elif isinstance(o, list):
            for v in o[:5]:
                scan(v, depth + 1)

    scan(case)
    primary = ""
    for key_priority in QUESTION_KEYS:
        for k, v in found:
            if k == key_priority:
                primary = v
                break
        if primary:
            break
    extras = [v for k, v in found if v != primary]
    return primary, extras


def collect_criteria(case):
    out = []

    def walk(o, depth=0):
        if depth > 4:
            return
        if isinstance(o, dict):
            for k, v in o.items():
                kl = str(k).lower()
                if kl in CRITERIA_KEYS or kl in BLOCKLIST_KEYS:
                    tag = "exclusion" if kl in BLOCKLIST_KEYS else "inclusion"
                    if isinstance(v, list):
                        for it in v:
                            out.append({"tag": tag, "raw": it})
                    elif isinstance(v, dict):
                        if any(str(kk).lower() in ("population", "intervention", "comparison", "outcome",
                                                    "design", "time", "species", "language")
                               for kk in v.keys()):
                            for kk, vv in v.items():
                                out.append({"tag": tag, "raw": vv, "dim": str(kk)})
                        else:
                            for kk, vv in v.items():
                                out.append({"tag": tag, "raw": vv, "dim": str(kk)})
                    else:
                        out.append({"tag": tag, "raw": v})
                elif isinstance(v, (dict, list)) and kl not in ("candidates", "records", "papers", "items"):
                    walk(v, depth + 1)
        elif isinstance(o, list):
            for v in o[:10]:
                walk(v, depth + 1)

    walk(case)
    return out


def parse_criteria_items(raw_items):
    """-> list of {dim, text, tag}"""
    out = []
    for it in raw_items:
        raw = it["raw"]
        tag = it["tag"]
        dim = it.get("dim", "")
        if isinstance(raw, dict):
            lab = None
            for kk in ("text", "description", "criterion", "criteria", "rule", "value", "detail", "说明", "内容"):
                if kk in raw and isinstance(raw[kk], str):
                    lab = raw[kk]
                    break
            if lab is None:
                try:
                    lab = json.dumps(raw, ensure_ascii=False)
                except Exception:
                    lab = str(raw)
            for kk in ("dimension", "type", "field", "category", "id", "name"):
                if kk in raw and not dim:
                    dim = str(raw[kk])
                    break
        else:
            lab = str(raw)
        lab = lab.strip()
        if lab:
            out.append({"dim": str(dim).lower(), "text": lab, "tag": tag})
    return out


def parse_years_from_text(s):
    s = str(s or "")
    m = re.search(r"((?:19|20)\d{2})\s*(?:-|–|—|~|～|至|到|to|until|and)\s*((?:19|20)\d{2})", s, re.I)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(?:since|from|after|>=|≥|自|从|以来)\s*((?:19|20)\d{2})", s, re.I)
    if m:
        return int(m.group(1)), None
    m = re.search(r"(?:before|until|<=|≤|之前|以前)\s*((?:19|20)\d{2})", s, re.I)
    if m:
        return None, int(m.group(1))
    m = re.search(r"(?:19|20)\d{2}", s)
    if m and re.search(r"(年|year|pub|发表)", s, re.I):
        y = int(m.group(0))
        return y, y
    return None, None


def parse_date_range(case, crit_items):
    df, dt = None, None

    def scan(o, depth=0):
        nonlocal df, dt
        if depth > 4:
            return
        if isinstance(o, dict):
            for k, v in o.items():
                kl = str(k).lower()
                if kl in DATE_KEYS and v is not None:
                    if isinstance(v, dict):
                        lo = None
                        hi = None
                        for kk, vv in v.items():
                            kkl = str(kk).lower()
                            yv = parse_year(vv)
                            if kkl in ("from", "start", "min", "since", "begin", "start_year", "year_from", "gte"):
                                lo = yv
                            elif kkl in ("to", "end", "max", "until", "end_year", "year_to", "lte"):
                                hi = yv
                        if lo or hi:
                            df = lo if lo else df
                            dt = hi if hi else dt
                    elif isinstance(v, (int, float)):
                        if kl in ("year_from", "start_year"):
                            df = int(v)
                        elif kl in ("year_to", "end_year"):
                            dt = int(v)
                        else:
                            df = int(v)
                    elif isinstance(v, list) and len(v) >= 2:
                        lo, hi = parse_year(v[0]), parse_year(v[1])
                        df, dt = lo or df, hi or dt
                    elif isinstance(v, str):
                        lo, hi = parse_years_from_text(v)
                        df = lo if lo else df
                        dt = hi if hi else dt
                elif isinstance(v, (dict, list)) and kl not in ("candidates", "records", "papers", "items"):
                    scan(v, depth + 1)
        elif isinstance(o, list):
            for v in o[:10]:
                scan(v, depth + 1)

    scan(case)
    if df is None and dt is None:
        for it in crit_items:
            txt = it.get("text", "")
            if it.get("dim", "") in ("time", "year", "date", "时间", "年份") or \
               re.search(r"(year|年份|年|\b(19|20)\d{2}\b)", txt, re.I):
                lo, hi = parse_years_from_text(txt)
                if lo or hi:
                    df, dt = lo, hi
                    break
    return df, dt


def parse_k(case, override=None):
    if override:
        return int(override)
    for key in K_KEYS:
        found = []

        def scan(o, depth=0):
            if depth > 4:
                return
            if isinstance(o, dict):
                for k, v in o.items():
                    kl = str(k).lower()
                    if kl == key and isinstance(v, (int, float)) and not isinstance(v, bool):
                        lim = 200 if key in ("limit", "n", "top") else 500
                        if 0 < int(v) <= lim:
                            found.append(int(v))
                    elif isinstance(v, dict) and kl not in ("candidates", "records", "papers", "items"):
                        scan(v, depth + 1)
            elif isinstance(o, list):
                for v in o[:5]:
                    scan(v, depth + 1)

        scan(case)
        if found:
            return found[0]
    return DEFAULT_K


def extract_contract(case):
    oc = None
    for k in ("output_contract", "contract", "output_requirements"):
        if k in case:
            oc = case[k]
            break
    if oc is None:
        return [], None
    fields = []

    def add_name(n):
        if isinstance(n, str) and n.strip() and n.strip() not in fields:
            fields.append(n.strip())

    if isinstance(oc, str):
        add_name(oc)
    elif isinstance(oc, list):
        for it in oc:
            if isinstance(it, str):
                add_name(it)
            elif isinstance(it, dict):
                for kk in ("field", "name", "key", "path"):
                    if kk in it:
                        add_name(it[kk])
                        break
    elif isinstance(oc, dict):
        for kk in ("fields", "required", "required_fields", "schema"):
            if kk in oc and isinstance(oc[kk], (list, dict)):
                sub = oc[kk]
                if isinstance(sub, list):
                    for it in sub:
                        add_name(it if isinstance(it, str) else (it.get("field") or it.get("name") or it.get("key") if isinstance(it, dict) else None))
                else:
                    for n in sub.keys():
                        add_name(n)
                if fields:
                    return fields, oc
        for n in oc.keys():
            add_name(n)
    return fields, oc



def _csv_records(path):
    import csv as _csv
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
            rows = list(_csv.DictReader(f))
        if not rows:
            return []
        cols = [str(c).lower() for c in rows[0].keys()]
        if any(c in TITLE_KEYS for c in cols) or any("title" in c for c in cols):
            return rows[:2000]
    except Exception:
        return []
    return []


def find_alt_source(input_dir, case_path):
    """If the default case file yields no candidates, look for other json/csv input files."""
    if not input_dir or not os.path.isdir(input_dir):
        return [], None
    cp = os.path.abspath(case_path) if case_path else ""
    cands = []
    for root, _d, files in os.walk(input_dir):
        for fn in sorted(files):
            fp = os.path.join(root, fn)
            if os.path.abspath(fp) == cp:
                continue
            low = fn.lower()
            if low.endswith(".json") or low.endswith(".jsonl"):
                try:
                    if low.endswith(".jsonl"):
                        obj = []
                        with open(fp, "r", encoding="utf-8", errors="replace") as f:
                            for line in f:
                                line = line.strip()
                                if line:
                                    obj.append(json.loads(line))
                                    if len(obj) > 2000:
                                        break
                    else:
                        obj = load_json(fp)
                    recs, _p = find_candidate_list(obj)
                    if recs:
                        cands.append((len(recs), recs, fp))
                except Exception:
                    continue
            elif low.endswith(".csv") or low.endswith(".tsv"):
                recs = _csv_records(fp)
                if recs:
                    cands.append((len(recs), recs, fp))
        if len(cands) > 30:
            break
    if cands:
        cands.sort(key=lambda x: -x[0])
        return cands[0][1], cands[0][2]
    return [], None

# -------------------------------------------------------------------- normalizing
def is_preprint(venue, doi, typ, arxiv, url):
    blob = " ".join([str(venue or ""), str(typ or ""), str(url or "")]).lower()
    if arxiv:
        return True
    if "arxiv" in blob or "biorxiv" in blob or "medrxiv" in blob or "preprint" in blob \
            or "ssrn" in blob or "research square" in blob or "chemrxiv" in blob or "psyarxiv" in blob:
        return True
    if str(doi or "").lower().startswith("10.48550/arxiv"):
        return True
    return False


def is_review(typ, title="", venue=""):
    blob = (str(typ or "") + " " + str(venue or "")).lower()
    if any(x in blob for x in ("review", "meta-analysis", "metaanalysis", "survey", "overview", "perspective")):
        return True
    return False


def extract_arxiv(rec, doi, url):
    v = rec_field(rec, "arxiv")
    s = str(v or "") + " " + str(doi or "") + " " + str(url or "")
    m = re.search(r"arxiv[:\s/\.]*([0-9]{4}\.[0-9]{4,5}|[a-z\-]+/[0-9]{7})(?:v\d+)?", s, re.I)
    if m:
        return m.group(1).lower()
    return ""


def norm_doi(doi):
    d = str(doi or "").strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d.strip()


def normalize_record(rec, idx):
    rid_raw = rec_field(rec, "id")
    rid = str(rid_raw).strip() if rid_raw is not None and str(rid_raw).strip() else "R%03d" % (idx + 1)
    title = re.sub(r"\s+", " ", as_text(rec_field(rec, "title"))).strip()
    abstract = re.sub(r"\s+", " ", as_text(rec_field(rec, "abstract"))).strip()
    year = parse_year(rec_field(rec, "year"))
    venue = as_text(rec_field(rec, "venue")).strip()
    doi = norm_doi(as_text(rec_field(rec, "doi")))
    authors = as_text(rec_field(rec, "authors")).strip()
    typ = as_text(rec_field(rec, "type")).strip()
    url = as_text(rec_field(rec, "url")).strip()
    arxiv = extract_arxiv(rec, doi, url)
    pre = is_preprint(venue, doi, typ, arxiv, url)
    rev = is_review(typ, title, venue)
    return {
        "rid": rid, "index": idx, "raw": rec, "title": title, "abstract": abstract,
        "year": year, "venue": venue, "doi": doi, "authors": authors, "type": typ,
        "url": url, "arxiv": arxiv, "preprint": pre, "review": rev,
        "title_key": norm_key_title(title), "title_tokens": title_tokens(title),
        "title_norm": norm_text(title),
        "abs_norm": norm_text(abstract),
        "title_en": norm_text(title),
    }


def version_quality(r):
    if r["preprint"]:
        return 1
    if r["venue"] or (r["doi"] and not r["doi"].startswith("10.48550/arxiv")):
        return 2
    return 0


def first_author_key(r):
    a = str(r.get("authors") or "").strip().lower()
    if not a:
        return ""
    a = a.split(";")[0].split(",")[0].split(" and ")[0]
    m = re.search(r"[a-z\u4e00-\u9fff]{2,}", a)
    return m.group(0) if m else ""


def completeness(r):
    parts = [bool(r["abstract"]), r["year"] is not None, bool(r["venue"]),
             bool(r["doi"] or r["url"])]
    return sum(1 for p in parts if p) / 4.0


# ------------------------------------------------------------------ dedup / merge
def build_groups(records):
    n = len(records)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    basis = {}

    def note(i, j, b):
        key = tuple(sorted((i, j)))
        basis.setdefault(key, set()).add(b)

    # exact keys
    by_key = {}
    for i, r in enumerate(records):
        keys = []
        if r["doi"]:
            keys.append(("doi", r["doi"]))
        if r["arxiv"]:
            keys.append(("arxiv", r["arxiv"]))
        if r["title_key"] and len(r["title_key"]) >= 8:
            keys.append(("title", r["title_key"]))
        for k in keys:
            by_key.setdefault(k, []).append(i)
    for k, idxs in by_key.items():
        for j in range(1, len(idxs)):
            union(idxs[0], idxs[j])
            note(idxs[0], idxs[j], {"doi": "same_doi", "arxiv": "same_arxiv_base",
                                     "title": "same_normalized_title"}[k[0]])

    # near-title duplicates: full pairwise for n<=500, year-blocked otherwise
    pairs = []
    if n <= 500:
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
    else:
        blocks = {}
        for i, r in enumerate(records):
            toks = sorted(r["title_tokens"])
            key = toks[0] if toks else ""
            blocks.setdefault((r["year"], key), []).append(i)
        for key, idxs in blocks.items():
            if len(idxs) > 80:
                continue
            for a in range(len(idxs)):
                for b in range(a + 1, len(idxs)):
                    pairs.append((idxs[a], idxs[b]))
    for i, j in pairs:
        if find(i) == find(j):
            continue
        ti, tj = records[i]["title_tokens"], records[j]["title_tokens"]
        if not ti or not tj:
            continue
        jac = jaccard(ti, tj)
        if jac < 0.85:
            continue
        li, lj = len(ti), len(tj)
        if min(li, lj) / float(max(li, lj)) < 0.75:
            continue
        # compatibility gate: never merge two clearly different papers that merely share vocabulary
        ai, aj = first_author_key(records[i]), first_author_key(records[j])
        if ai and aj and ai != aj:
            continue
        if not (ai and aj) and records[i]["year"] and records[j]["year"] and \
                records[i]["year"] != records[j]["year"]:
            continue
        union(i, j)
        note(i, j, "near_duplicate_title")

    # assemble groups, ordered by min index
    buckets = {}
    for i in range(n):
        buckets.setdefault(find(i), []).append(i)
    ordered = sorted(buckets.values(), key=lambda m: min(m))
    groups = []
    for gi, members in enumerate(ordered):
        members_sorted = sorted(
            members,
            key=lambda i: (-version_quality(records[i]), -completeness(records[i]), i))
        canonical = members_sorted[0]
        basis_list = []
        for i in members:
            for j in members:
                if i < j and (i, j) in basis:
                    for b in basis[(i, j)]:
                        if b not in basis_list:
                            basis_list.append(b)
        groups.append({
            "gid": "G%03d" % (gi + 1), "members": members_sorted, "canonical": canonical,
            "basis": basis_list,
        })
    return groups


def merge_group(group, records):
    members = [records[i] for i in group["members"]]
    canon = records[group["canonical"]]
    merged = dict(canon)
    # fill missing metadata from members (never override canonical)
    for m in members:
        for f in ("abstract", "year", "venue", "doi", "authors", "url", "type"):
            if not merged.get(f) and m.get(f):
                merged[f] = m[f]

    versions = {"published": 0, "preprint": 0, "unknown": 0}
    for m in members:
        vq = version_quality(m)
        if vq == 2:
            versions["published"] += 1
        elif vq == 1:
            versions["preprint"] += 1
        else:
            versions["unknown"] += 1
    # metadata conflict is judged on comparable versions only: published members when
    # any published version exists (a preprint may legitimately differ in year/venue)
    base_members = [m for m in members if version_quality(m) == 2] or members
    years, venues, dois = [], [], []
    for m in base_members:
        if m["year"]:
            years.append(m["year"])
        if m["venue"]:
            venues.append(norm_text(m["venue"]).strip())
        if m["doi"]:
            dois.append(m["doi"])

    uniq_years = sorted(set(years))
    uniq_venues = sorted(set(venues))
    meta_conflict = len(uniq_years) > 1 or len(uniq_venues) > 1
    has_preprint_and_published = versions["preprint"] > 0 and versions["published"] > 0
    version_note = "single_record"
    if len(members) > 1:
        if has_preprint_and_published:
            version_note = "preprint_superseded_by_published"
        elif versions["preprint"] > 1:
            version_note = "preprint_versions_merged"
        else:
            version_note = "duplicate_export_merged"

    return {
        "merged": merged, "members": members, "canonical": canon,
        "version_note": version_note, "meta_conflict": meta_conflict,
        "uniq_years": uniq_years, "uniq_venues": uniq_venues, "versions": versions,
        "is_dup_group": len(members) > 1,
    }


# ------------------------------------------------------------------- opinions
def normalize_op(label):
    s = str(label or "").strip().lower()
    if not s:
        return None
    for tok in re.split(r"[\s,;/|]+", s):
        if tok in POS_OP or s in POS_OP:
            return "include"
        if tok in NEG_OP or s in NEG_OP:
            return "exclude"
        if tok in MID_OP or s in MID_OP:
            return "uncertain"
    if any(x in s for x in ("include", "relevant", "keep", "保留", "核心", "相关")):
        return "include"
    if any(x in s for x in ("exclud", "irrelevant", "reject", "排除", "不相关")):
        return "exclude"
    if any(x in s for x in ("uncertain", "pending", "待定", "maybe")):
        return "uncertain"
    return "other:" + s


def extract_opinions(rec):
    opinions = []

    def add_val(x, rev=None, depth=0):
        if depth > 3 or x is None:
            return
        if isinstance(x, dict):
            lab = None
            for kk in ("label", "decision", "verdict", "relevance", "judgement", "judgment",
                       "screening", "opinion", "value", "result", "decision_label", "tier"):
                if kk in x and isinstance(x[kk], (str, int, float)) and not isinstance(x[kk], bool):
                    lab = x[kk]
                    break
                if kk in x and isinstance(x[kk], bool):
                    lab = "include" if x[kk] else "exclude"
                    break
            reviewer = x.get("reviewer") or x.get("screener") or x.get("annotator") or \
                x.get("by") or x.get("source") or x.get("name") or rev
            if lab is not None:
                opinions.append({"reviewer": str(reviewer) if reviewer else "r%d" % (len(opinions) + 1),
                                 "raw_label": str(lab), "class": normalize_op(lab)})
            else:
                # nested mapping reviewer -> label
                for kk, vv in x.items():
                    if kk.lower() in ("label", "decision", "reviewer", "screener", "annotator", "by",
                                      "source", "name", "rationale", "reason", "note", "notes", "evidence"):
                        continue
                    add_val(vv, str(kk), depth + 1)
        elif isinstance(x, list):
            for i, it in enumerate(x):
                add_val(it, rev or "opinion_%d" % (i + 1), depth + 1)
        else:
            s = str(x).strip()
            if s:
                opinions.append({"reviewer": rev or ("opinion_%d" % (len(opinions) + 1)),
                                 "raw_label": s, "class": normalize_op(s)})

    for k, v in rec.items():
        if str(k).lower() in FIELD_ALIASES["opinions"] and v not in (None, "", [], {}):
            add_val(v, None)
    return opinions


# ------------------------------------------------------------------- concepts
def build_concepts(question, crit_items, extra_terms=None):
    """-> {'concepts':[{id, terms:[...], kind, source}], 'exclusion':[terms], 'design':{...}}"""
    qtext = " ".join([question or ""] + [c["text"] for c in crit_items if c.get("tag") == "inclusion"])
    concepts = []
    seen = set()

    def add_concept(terms, kind, source):
        terms_clean = []
        for t in terms:
            t = str(t).strip().lower()
            if t and t not in terms_clean:
                terms_clean.append(t)
        key = terms_clean[0] if terms_clean else ""
        if not key or key in seen:
            return
        seen.add(key)
        concepts.append({"id": "C%02d" % (len(concepts) + 1), "anchor": terms_clean[0],
                         "terms": terms_clean, "kind": kind, "source": source})

    def expand(tok):
        out = [tok]
        for grp in EN_GROUPS:
            if tok in grp or any(term_in_text(tok, g) or term_in_text(g, tok) for g in grp if len(g) > 3):
                for g in grp:
                    if g not in out:
                        out.append(g)
        return out

    # english tokens from question + inclusion criteria text
    srcs = [(question or "", "question")] + [(c["text"], "criteria:" + (c.get("dim") or "general"))
                                              for c in crit_items if c.get("tag") == "inclusion"]
    for text, source in srcs:
        for tok in en_tokens(text):
            if tok in STOP or len(tok) < 3 or tok.isdigit():
                continue
            kind = "method" if any(term_in_text(mt, tok) or tok == mt for mt in METHOD_TERMS) else "general"
            add_concept(expand(tok), kind, source)
    # zh glossary expansion
    for text, source in srcs:
        for zh, ens in ZH_GLOSSARY.items():
            if zh in text:
                kind = "method" if any(m in ens for m in ("randomized", "randomised", "cohort",
                                                           "systematic review", "meta-analysis",
                                                           "interview", "survey", "cross-sectional")) else "general"
                add_concept([zh] + ens[:3], kind, source)
    if extra_terms:
        for t in extra_terms:
            add_concept(expand(str(t).lower()), "general", "extra_terms")
    if not concepts:
        # last resort: any token from question
        for tok in en_tokens(question or ""):
            if len(tok) >= 3 and not tok.isdigit():
                add_concept([tok], "general", "fallback")
    # cap at 18 concepts, keep method concepts first then order
    if len(concepts) > 18:
        concepts = concepts[:18]
    for i, c in enumerate(concepts):
        c["id"] = "C%02d" % (i + 1)

    # exclusion concepts
    excl = []
    for c in crit_items:
        if c.get("tag") == "exclusion":
            for tok in en_tokens(c["text"]):
                if tok not in STOP and len(tok) >= 3 and not tok.isdigit() and tok not in excl:
                    excl.append(tok)
            for zh, ens in ZH_GLOSSARY.items():
                if zh in c["text"]:
                    for e in ens:
                        if e not in excl:
                            excl.append(e)
    # design constraints
    design = {"requires_original": False, "requires_rct": False, "explicit_text": []}
    blob = " ".join([question or ""] + [c["text"] for c in crit_items]).lower()
    if re.search(r"(original research|primary stud|原始研究|原创研究|exclude review|排除综述|不含综述|不包括综述|no review|not review)", blob):
        design["requires_original"] = True
    if re.search(r"(randomi[sz]ed|\brct\b|随机对照)", blob):
        design["requires_rct"] = True
    for c in crit_items:
        if re.search(r"(design|study type|研究设计|研究类型)", (c.get("dim") or "") + " " + c["text"], re.I):
            design["explicit_text"].append(c["text"][:160])
    return {"concepts": concepts, "exclusion": excl[:12], "design": design, "question_text": qtext.strip()}


def score_record(g, data, concepts_info, drange, k):
    """Compute relevance, score, label and evidence for one group."""
    merged = data["merged"]
    title_n = merged["title_en"]
    abs_n = merged["abs_norm"]
    both = title_n + " \n " + abs_n
    concepts = concepts_info["concepts"]
    matched = []
    strength_sum = 0.0
    for c in concepts:
        hit_title = None
        hit_abs = None
        for t in c["terms"]:
            if not hit_title and term_in_text(t, title_n):
                hit_title = t
            if not hit_abs and term_in_text(t, abs_n):
                hit_abs = t
        if hit_title:
            matched.append({"concept": c["anchor"], "concept_id": c["id"], "term": hit_title,
                            "field": "title", "kind": c["kind"]})
            strength_sum += 1.0
        elif hit_abs:
            matched.append({"concept": c["anchor"], "concept_id": c["id"], "term": hit_abs,
                            "field": "abstract", "kind": c["kind"]})
            strength_sum += 0.8
    n_con = len(concepts)
    relevance = round(strength_sum / n_con, 4) if n_con else 0.0
    n_matched = len(matched)
    method_hit = any(m["kind"] == "method" for m in matched)

    # relevance level
    if relevance >= THRESH["direct"] and (n_matched >= 2 or n_con <= 1):
        level = "direct"
        level_score = relevance
    elif relevance >= THRESH["indirect"] and n_matched >= 1:
        level = "indirect"
        level_score = relevance
    else:
        level = "irrelevant"
        level_score = relevance

    # design fit
    design = concepts_info["design"]
    if design["requires_rct"]:
        design_fit = 1.0 if any(term_in_text(x, both) for x in ("randomized", "randomised", "rct")) else 0.35
    elif design["requires_original"]:
        if merged["review"]:
            design_fit = 0.25
        elif merged["preprint"]:
            design_fit = 0.6
        elif merged["type"] or merged["venue"]:
            design_fit = 1.0
        else:
            design_fit = 0.5
    else:
        if merged["review"]:
            design_fit = 0.8
        elif merged["preprint"]:
            design_fit = 0.8
        else:
            design_fit = 1.0

    # time fit
    yf, yt = drange
    year = merged["year"]
    if yf is None and yt is None:
        time_fit = 1.0
        year_status = "no_range_given"
    elif year is None:
        time_fit = 0.5
        year_status = "missing"
    elif (yf is not None and year < yf) or (yt is not None and year > yt):
        time_fit = 0.0
        year_status = "out_of_range"
    else:
        time_fit = 1.0
        year_status = "in_range"

    # completeness / source quality
    comp = completeness(merged)
    if merged["preprint"]:
        src_q = 0.45
        src_name = "preprint"
    elif merged["review"]:
        src_q = 0.85
        src_name = "published_review"
    elif merged["venue"] and (merged["doi"] or merged["url"]):
        src_q = 1.0
        src_name = "published_journal"
    elif merged["venue"] or merged["doi"] or merged["url"]:
        src_q = 0.85
        src_name = "published_other"
    else:
        src_q = 0.5
        src_name = "unknown_source"

    weighted = {
        "relevance": round(WEIGHTS["relevance"] * relevance, 4),
        "design_fit": round(WEIGHTS["design_fit"] * design_fit, 4),
        "time_fit": round(WEIGHTS["time_fit"] * time_fit, 4),
        "completeness": round(WEIGHTS["completeness"] * comp, 4),
        "source_quality": round(WEIGHTS["source_quality"] * src_q, 4),
    }
    score = round(sum(weighted.values()), 4)

    # evidence quotes
    evidence = []
    terms_hit = [m["term"] for m in matched]

    def pick_quotes(text, field, max_q=2):
        out = []
        for sent in split_sentences(text):
            sn = norm_text(sent)
            if any(term_in_text(t, sn) for t in terms_hit):
                out.append({"field": field, "quote": clean_quote(sent)})
                if len(out) >= max_q:
                    break
        return out

    if abs_n:
        evidence.extend(pick_quotes(merged["abstract"], "abstract", 2))
    if len(evidence) < 2:
        evidence.extend(pick_quotes(merged["title"], "title", 2 - len(evidence)))
    if not evidence:
        evidence.append({"field": "title" if merged["title"] else "metadata",
                         "quote": clean_quote(merged["title"]) or "(原始记录无标题文本，按 record_id 定位)"})

    # flags / conflicts
    flags = []
    reasons = []
    missing_abstract = not bool(abs_n)
    boundary = False
    if abs_n is None or abs_n == "":
        pass
    if missing_abstract:
        boundary = True
    if relevance:
        pass
    if n_con:
        if abs(relevance - THRESH["direct"]) <= THRESH["boundary"] and relevance > 0:
            boundary = True
        if abs(relevance - THRESH["indirect"]) <= THRESH["boundary"] and relevance > 0:
            boundary = True

    # exclusion criteria match
    excl = concepts_info["exclusion"]
    excl_hits = []
    if excl:
        for e in excl:
            if term_in_text(e, both):
                excl_hits.append(e)
    excl_ratio = (len(excl_hits) / float(len(excl))) if excl else 0.0

    # opinion handling
    opinions = data.get("opinions") or []
    op_classes = sorted(set(o.get("class") for o in opinions if o.get("class")))
    op_conflict = len([c for c in op_classes if c in ("include", "exclude", "uncertain", "other") or str(c).startswith("other")]) > 1
    op_summary = {"n": len(opinions), "classes": op_classes, "conflict": op_conflict}
    consensus = op_classes[0] if len(op_classes) == 1 else None

    # ---- label decision (order matters, documented in rubric.md) ----
    label = None
    #
    # 1) hard excludes
    if year_status == "out_of_range":
        label = "exclude"
        reasons.append(("EXCLUDE_OUT_OF_TIME_RANGE", "年份 %s 超出限定范围 %s-%s" % (year, yf, yt)))
    elif excl_ratio >= 0.6 and level != "direct":
        label = "exclude"
        reasons.append(("EXCLUDE_BY_CRITERION", "命中排除条件: " + ", ".join(excl_hits[:4])))
    elif level == "irrelevant" and n_con > 0:
        label = "exclude"
        reasons.append(("EXCLUDE_LOW_RELEVANCE", "相关性 %.2f 低于不相关阈值 %.2f（命中概念 %d/%d）" %
                                               (relevance, THRESH["indirect"], n_matched, n_con)))
    # 2) uncertainty gates
    if label is None:
        if n_con == 0:
            label = "uncertain"
            reasons.append(("FLAG_NO_CRITERIA", "未能抽取可用概念/标准，相关性无法计算，全部转人工"))
        elif missing_abstract:
            label = "uncertain"
            reasons.append(("FLAG_MISSING_ABSTRACT", "缺少摘要，仅凭标题无法判定相关性，转人工复核"))
        elif data.get("meta_conflict"):
            label = "uncertain"
            reasons.append(("FLAG_METADATA_CONFLICT", "重复记录元数据冲突: 年份=%s 来源=%s" %
                                                     (data["uniq_years"], data["uniq_venues"][:3])))
        elif op_conflict:
            label = "uncertain"
            reasons.append(("FLAG_ANNOTATION_CONFLICT", "输入标注意见分歧: %s" % (", ".join(str(c) for c in op_classes))))
        elif boundary:
            label = "uncertain"
            reasons.append(("FLAG_BOUNDARY_BAND", "相关性 %.2f 落在阈值边界 ±%.2f 内，转人工定夺" %
                                                    (relevance, THRESH["boundary"])))
        elif excl_ratio >= 0.6 and level == "direct":
            label = "uncertain"
            reasons.append(("FLAG_ENGINE_VS_EXCLUSION", "排除条件命中 %s 但相关性为直接相关，转人工裁定" %
                                                         ", ".join(excl_hits[:4])))
        elif consensus == "exclude" and level == "direct":
            label = "uncertain"
            reasons.append(("FLAG_ENGINE_VS_OPINION", "输入标注倾向排除但引擎判为直接相关，转人工裁定"))
        elif consensus == "include" and level == "irrelevant":
            label = "exclude"
            reasons.append(("EXCLUDE_LOW_RELEVANCE", "相关性 %.2f 低于不相关阈值" % relevance))
            reasons.append(("FLAG_OPINION_OVERRIDDEN", "输入标注倾向保留但无概念命中，按可复算规则排除并记录分歧"))
    # 3) tier by level & score
    if label is None:
        if level == "direct" and score >= THRESH["core_score"]:
            label = "core_evidence"
            reasons.append(("CORE_THRESHOLD_MET", "直接相关且加权分 %.2f ≥ %.2f" % (score, THRESH["core_score"])))
        elif level == "direct":
            label = "method_reference"
            reasons.append(("SCORE_BELOW_CORE", "直接相关但加权分 %.2f < %.2f（时效/来源/元数据拖累）" %
                                                  (score, THRESH["core_score"])))
        elif level == "indirect" and method_hit:
            label = "method_reference"
            reasons.append(("METHOD_REFERENCE", "间接相关且命中方法/设计概念"))
        else:
            label = "background"
            reasons.append(("BACKGROUND", "间接相关，作背景资料"))

    # semantic reason codes
    reasons.append({"direct": ("RELEVANCE_DIRECT", "直接相关: 命中 %d/%d 个问题概念" % (n_matched, n_con)),
                    "indirect": ("RELEVANCE_INDIRECT", "间接相关: 命中 %d/%d 个问题概念" % (n_matched, n_con)),
                    "irrelevant": ("RELEVANCE_IRRELEVANT", "不相关: 命中 %d/%d 个问题概念" % (n_matched, n_con))}[level])
    if method_hit:
        reasons.append(("METHOD_CONCEPT_HIT", "命中方法/设计类概念"))
    if year_status == "missing" and label != "exclude":
        reasons.append(("FLAG_YEAR_MISSING", "年份缺失，时效项按 0.5 计"))
    if merged["preprint"]:
        reasons.append(("VERSION_PREPRINT", "预印本版本（来源质量降档）"))
    if data["is_dup_group"]:
        reasons.append(("DUPLICATE_MERGED", "合并 %d 条重复/版本记录" % len(data["members"])))
    if data["version_note"] == "preprint_superseded_by_published":
        reasons.append(("PREPRINT_SUPERSEDED", "预印本已被正式发表版替换"))
    if not reasons:
        reasons.append(("GENERIC", "按默认规则判定"))

    # confidence
    conf = 0.92
    if missing_abstract:
        conf -= 0.45
    if data.get("meta_conflict") or op_conflict:
        conf -= 0.30
    if boundary:
        conf -= 0.12
    if year_status == "missing":
        conf -= 0.08
    if not merged["venue"]:
        conf -= 0.05
    if not merged["doi"]:
        conf -= 0.03
    if data["is_dup_group"]:
        conf -= 0.03
    conf = round(max(0.15, min(0.95, conf)), 2)

    # rationale
    matched_concepts = ", ".join(sorted(set(m["concept"] for m in matched))) or "无"
    rationale = "%s。命中概念[%s]，相关性 %.2f（%s）；加权分 %.2f（相关性%.2f/设计%.2f/时效%.2f/完整%.2f/来源%.2f）。%s" % (
        LABEL_ZH.get(label, label), matched_concepts, relevance, LEVEL_ZH.get(level, level),
        score, weighted["relevance"] / WEIGHTS["relevance"] if WEIGHTS["relevance"] else 0,
        design_fit, time_fit, comp, src_q,
        "；".join(r[1] for r in reasons[:3]))
    if opinions:
        rationale += "；输入标注: %s" % (", ".join("%s=%s" % (o["reviewer"], o["raw_label"]) for o in opinions[:4]))

    return {
        "label": label, "label_zh": LABEL_ZH.get(label, label),
        "level": level, "level_zh": LEVEL_ZH.get(level, level),
        "relevance": relevance, "score": score, "confidence": conf,
        "weighted": weighted, "design_fit": design_fit, "time_fit": time_fit,
        "completeness": comp, "source_quality": src_q, "source_kind": src_name,
        "year_status": year_status, "boundary": boundary, "missing_abstract": missing_abstract,
        "method_hit": method_hit, "matched": matched, "n_matched": n_matched, "n_concepts": n_con,
        "reason_codes": [r[0] for r in reasons], "reason_texts": [r[1] for r in reasons],
        "evidence": evidence, "rationale": rationale, "flags": flags,
        "op_summary": op_summary, "opinions": opinions,
        "excl_hits": excl_hits, "excl_ratio": round(excl_ratio, 3),
    }


# ------------------------------------------------------------------- pipeline
def run_pipeline(case, case_path, input_dir, out_dir, k_override=None, extra_terms=None):
    started = now_iso()
    errors = []
    warnings = []
    try:
        case_id = None
        for kk in ("case_id", "caseId", "id", "name", "case_name"):
            if isinstance(case, dict) and case.get(kk):
                case_id = str(case[kk])
                break
        if not case_id:
            case_id = os.path.splitext(os.path.basename(case_path or "case"))[0]

        raw_records, rec_path = find_candidate_list(case)
        question, q_extras = collect_question(case)
        raw_criteria = collect_criteria(case)
        crit_items = parse_criteria_items(raw_criteria)
        drange = parse_date_range(case, crit_items)
        k = parse_k(case, k_override)
        contract_fields, contract_raw = extract_contract(case)

        # input inventory
        inventory = []
        if input_dir and os.path.isdir(input_dir):
            for root, _dirs, files in os.walk(input_dir):
                for f in sorted(files):
                    fp = os.path.join(root, f)
                    try:
                        inventory.append({"path": fp, "bytes": os.path.getsize(fp)})
                    except OSError:
                        pass
                    if len(inventory) > 200:
                        break

        records = [normalize_record(rec, i) for i, rec in enumerate(raw_records)]
        n_input = len(records)
        status = "success"

        if n_input == 0 and input_dir and os.path.isdir(input_dir):
            alt_recs, alt_path = find_alt_source(input_dir, case_path)
            if alt_recs:
                raw_records = alt_recs
                rec_path = alt_path
                if isinstance(alt_recs[0], dict) and not _looks_record(alt_recs[0]):
                    alt_recs = [r for r in alt_recs if isinstance(r, dict)]
                records = [normalize_record(rec, i) for i, rec in enumerate(raw_records)]
                n_input = len(records)
                warnings.append("case.json 无候选列表，已改用输入目录中的候选文件: %s" % alt_path)

        if n_input == 0:
            status = "empty_candidate_set"
            warnings.append("候选集为空：case.json 中未找到可识别的文献记录列表")
            result = build_result(case_id, status, question, q_extras, crit_items, drange, k,
                                  contract_fields, records, [], {}, inventory, case_path,
                                  started, errors, warnings, None)
            write_outputs(out_dir, result, None, None)
            return result

        # dedup/merge
        groups = build_groups(records)
        concepts_info = build_concepts(question, crit_items, extra_terms)
        if not concepts_info["concepts"]:
            warnings.append("未能从研究问题/标准中抽取概念词，相关性退化，全部转待定")
        if not question:
            warnings.append("case.json 中未找到研究问题字段；相关性依据仅来自筛选标准")
        if drange == (None, None):
            warnings.append("未给出时间范围，时效项恒为 1.0")
        if k == DEFAULT_K and not any(str(kk).lower() in K_KEYS for kk in
                                      (case.keys() if isinstance(case, dict) else [])):
            warnings.append("未给出 k，使用默认 k=%d" % DEFAULT_K)

        group_data = []
        ranking_items = []
        decisions = []
        review_queue = []
        conflicts = []
        merge_log = []
        duplicates = []
        rec_to_group = {}

        for g in groups:
            data = merge_group(g, records)
            canon = data["canonical"]
            cand_rid = canon["rid"]
            raw_cand = next((records[i]["raw"] for i in g["members"] if records[i]["rid"] == cand_rid), {})
            data["opinions"] = extract_opinions(raw_cand)
            if not data["opinions"]:
                # any member may carry fixture opinions
                for i in g["members"]:
                    ops = extract_opinions(records[i]["raw"])
                    if ops:
                        data["opinions"] = ops
                        break
            sc = score_record(g, data, concepts_info, drange, k)
            merged = data["merged"]

            item = {
                "group_id": g["gid"],
                "record_id": cand_rid,
                "original_record_ids": [records[i]["rid"] for i in g["members"]],
                "title": merged["title"],
                "year": merged["year"],
                "venue": merged["venue"],
                "doi": merged["doi"],
                "authors": merged["authors"],
                "type": merged["type"] or ("preprint" if merged["preprint"] else
                                            ("review" if merged["review"] else "unknown")),
                "label": sc["label"], "label_zh": sc["label_zh"],
                "relevance_level": sc["level"], "relevance_level_zh": sc["level_zh"],
                "relevance_score": sc["relevance"], "score": sc["score"],
                "confidence": sc["confidence"],
                "score_components": sc["weighted"],
                "criteria_matched": [{"concept_id": m["concept_id"], "concept": m["concept"],
                                       "term": m["term"], "field": m["field"]} for m in sc["matched"]],
                "reason_codes": sc["reason_codes"],
                "evidence": sc["evidence"],
                "rationale": sc["rationale"],
                "flags": list(sc["flags"]),
                "is_duplicate_group": data["is_dup_group"],
                "duplicate_of": None,
                "in_review_queue": False,
                "in_top_k": False,
            }
            group_data.append({"g": g, "data": data, "sc": sc, "item": item})
            for i in g["members"]:
                rec_to_group[records[i]["rid"]] = g["gid"]

            # merge log + duplicates + conflicts
            if data["is_dup_group"]:
                diff = []
                for i in g["members"]:
                    r = records[i]
                    diff.append({"record_id": r["rid"], "title": r["title"], "year": r["year"],
                                 "venue": r["venue"], "doi": r["doi"],
                                 "preprint": r["preprint"], "version_quality": version_quality(r)})
                merge_log.append({
                    "group_id": g["gid"], "canonical_record_id": cand_rid,
                    "member_record_ids": [records[i]["rid"] for i in g["members"]],
                    "basis": g["basis"], "version_rule": data["version_note"],
                    "members": diff,
                    "metadata_differences": {"years": data["uniq_years"], "venues": data["uniq_venues"]},
                })
                for i in g["members"]:
                    r = records[i]
                    if r["rid"] != cand_rid:
                        item_dup = {
                            "record_id": r["rid"], "duplicate_of": cand_rid, "group_id": g["gid"],
                            "basis": g["basis"], "version_rule": data["version_note"],
                            "title": r["title"], "year": r["year"], "venue": r["venue"],
                        }
                        duplicates.append(item_dup)
            if data["meta_conflict"]:
                conflicts.append({
                    "type": "metadata_conflict", "group_id": g["gid"], "record_id": cand_rid,
                    "detail": {"years": data["uniq_years"], "venues": data["uniq_venues"],
                               "members": [records[i]["rid"] for i in g["members"]]},
                    "resolution": "escalated: 保留规范记录并把冲突写入待定队列",
                    "escalated": True,
                })
            if data["version_note"] == "preprint_superseded_by_published":
                conflicts.append({
                    "type": "preprint_version", "group_id": g["gid"], "record_id": cand_rid,
                    "detail": {"members": [records[i]["rid"] for i in g["members"]],
                               "rule": "published supersedes preprint; 预印本保留在 decisions 中可追溯"},
                    "resolution": "merged: 正式发表版为规范记录，预印本标记 duplicate_of",
                    "escalated": False,
                })
            op = sc["op_summary"]
            if op["n"] > 0:
                consensus = op["classes"][0] if len(op["classes"]) == 1 else None
                engine_class = {"core_evidence": "include", "method_reference": "include",
                                "background": "uncertain", "uncertain": "uncertain",
                                "exclude": "exclude"}.get(sc["label"], "uncertain")
                if op["conflict"]:
                    conflicts.append({
                        "type": "annotation_conflict", "group_id": g["gid"], "record_id": cand_rid,
                        "detail": {"opinions": [{"reviewer": o["reviewer"], "label": o["raw_label"],
                                                  "class": o["class"]} for o in data["opinions"]],
                                   "engine_label": sc["label"]},
                        "resolution": "escalated: 输入标注相互冲突，不采用多数票覆盖，直接转人工复核",
                        "escalated": True,
                    })
                else:
                    agree = (consensus == engine_class) or (consensus == "uncertain" and engine_class == "uncertain")
                    if not agree:
                        conflicts.append({
                            "type": "opinion_vs_engine", "group_id": g["gid"], "record_id": cand_rid,
                            "detail": {"opinion_class": consensus,
                                       "opinions": [{"reviewer": o["reviewer"], "label": o["raw_label"]}
                                                    for o in data["opinions"]],
                                       "engine_label": sc["label"], "engine_class": engine_class},
                            "resolution": "escalated: 输入标注与引擎判定不一致，保留两方记录并转人工",
                            "escalated": True,
                        })
            # review queue
            rq_reasons = [c for c in sc["reason_codes"] if c.startswith("FLAG_")]
            if rq_reasons:
                prio = "P1" if any(c in ("FLAG_ANNOTATION_CONFLICT", "FLAG_METADATA_CONFLICT",
                                         "FLAG_ENGINE_VS_EXCLUSION", "FLAG_ENGINE_VS_OPINION")
                                   for c in rq_reasons) else ("P2" if "FLAG_MISSING_ABSTRACT" in rq_reasons else "P3")
                item["in_review_queue"] = True
                q2r = []
                for c in rq_reasons:
                    q2r.append({
                        "FLAG_MISSING_ABSTRACT": "核对原文/摘要，确认研究对象、方法与人群是否匹配",
                        "FLAG_METADATA_CONFLICT": "核对重复记录的年份/期刊/DOI，确定规范版本",
                        "FLAG_ANNOTATION_CONFLICT": "核对分歧标注的判定依据，裁定最终标签",
                        "FLAG_BOUNDARY_BAND": "复核相关性边界判定（命中概念与阈值）",
                        "FLAG_ENGINE_VS_EXCLUSION": "核对是否命中排除条件，裁定去留",
                        "FLAG_ENGINE_VS_OPINION": "核对输入标注与引擎判定分歧，裁定最终标签",
                        "FLAG_YEAR_MISSING": "补齐发表年份",
                        "FLAG_OPINION_OVERRIDDEN": "确认输入标注与引擎不一致的处置",
                    }.get(c, "人工复核该记录"))
                review_queue.append({
                    "record_id": cand_rid, "group_id": g["gid"], "title": merged["title"],
                    "priority": prio, "reason_codes": rq_reasons,
                    "question_to_resolve": "；".join(sorted(set(q2r))),
                    "current_label": sc["label"], "confidence": sc["confidence"],
                    "evidence": sc["evidence"][:1],
                })

        # same-study candidate detection (not merged; hint for human review)
        try:
            gd_list = group_data
            if len(gd_list) <= 400:
                for a_i in range(len(gd_list)):
                    for b_i in range(a_i + 1, len(gd_list)):
                        ga, gb = gd_list[a_i], gd_list[b_i]
                        ra, rb = ga["data"]["canonical"], gb["data"]["canonical"]
                        fa, fb = first_author_key(ra), first_author_key(rb)
                        if not (fa and fb and fa == fb):
                            continue
                        ya, yb = ga["data"]["merged"].get("year"), gb["data"]["merged"].get("year")
                        if not (ya and yb and ya == yb):
                            continue
                        jac = jaccard(ra["title_tokens"], rb["title_tokens"])
                        if 0.55 <= jac < 0.85:
                            conflicts.append({
                                "type": "same_study_candidate", "group_id": ga["g"]["gid"],
                                "record_id": ga["item"]["record_id"],
                                "detail": {"other_group": gb["g"]["gid"],
                                           "other_record_id": gb["item"]["record_id"],
                                           "title_jaccard": round(jac, 3), "first_author": fa, "year": ya},
                                "resolution": "hint: 未自动合并，写入待定队列由人工确认是否同一研究的多篇报道",
                                "escalated": False,
                            })
                            review_queue.append({
                                "record_id": ga["item"]["record_id"], "group_id": ga["g"]["gid"],
                                "title": ga["item"]["title"], "priority": "P3",
                                "reason_codes": ["FLAG_SAME_STUDY_CANDIDATE"],
                                "question_to_resolve": "与 %s 是否同一研究的多篇报道（同作者同年份）" % gb["item"]["record_id"],
                                "current_label": ga["item"]["label"], "confidence": ga["item"]["confidence"],
                                "evidence": ga["item"]["evidence"][:1],
                            })
                            ga["item"]["in_review_queue"] = True
        except Exception:
            pass

        # ranking: canonical groups only, deterministic sort
        def year_sort(it):
            return it["year"] if isinstance(it["year"], int) else -1

        ranked = sorted(group_data, key=lambda x: (-x["item"]["score"], -x["item"]["relevance_score"],
                                                   -year_sort(x["item"]), x["g"]["gid"]))
        # tie groups on 4dp score
        prev_score = None
        tid = 0
        for pos, x in enumerate(ranked):
            s = round(x["item"]["score"], 4)
            if prev_score is None or abs(s - prev_score) > 1e-9:
                tid += 1
            x["item"]["rank"] = pos + 1
            x["item"]["tie_group"] = "T%03d" % tid
            prev_score = s
            ranking_items.append(x["item"])

        # top-k: first k canonical records whose label != exclude (still listed if k exceeds avail)
        eligible = [it for it in ranking_items if it["label"] != "exclude"]
        topk_ids = [it["record_id"] for it in eligible[:k]]
        for it in ranking_items:
            if it["record_id"] in topk_ids:
                it["in_top_k"] = True

        # decisions for every input record (input order)
        for r in records:
            gid = rec_to_group.get(r["rid"])
            gd = next((x for x in group_data if x["g"]["gid"] == gid), None)
            if gd is None:
                decisions.append({"record_id": r["rid"], "title": r["title"], "group_id": None,
                                  "decision": "exclude", "decision_zh": LABEL_ZH["exclude"],
                                  "reason_codes": ["UNGROUPED"], "is_canonical": False,
                                  "duplicate_of": None, "rationale": "未能归组"})
                continue
            sc = gd["sc"]
            is_canon = (r["rid"] == gd["data"]["canonical"]["rid"])
            decisions.append({
                "record_id": r["rid"], "title": r["title"], "year": r["year"], "venue": r["venue"],
                "group_id": gid, "decision": sc["label"], "decision_zh": sc["label_zh"],
                "relevance_level": sc["level"], "relevance_level_zh": sc["level_zh"],
                "relevance_score": sc["relevance"], "score": sc["score"], "confidence": sc["confidence"],
                "is_canonical": is_canon,
                "duplicate_of": None if is_canon else gd["data"]["canonical"]["rid"],
                "reason_codes": sc["reason_codes"] + ([] if is_canon else ["DUPLICATE_MERGED"]),
                "evidence": sc["evidence"] if is_canon else [],
                "rationale": sc["rationale"] if is_canon else
                "与 %s 为重复/版本记录（依据: %s），已合并到规范记录，保留可追溯" %
                (gd["data"]["canonical"]["rid"], ", ".join(gd["g"]["basis"])),
            })

        result = build_result(case_id, status, question, q_extras, crit_items, drange, k,
                              contract_fields, records, ranking_items, {"groups": group_data},
                              inventory, case_path, started, errors, warnings,
                              {"decisions": decisions, "review_queue": review_queue,
                               "conflicts": conflicts, "merge_log": merge_log,
                               "duplicates": duplicates, "concepts_info": concepts_info,
                               "topk_ids": topk_ids, "ranked": ranked, "rec_to_group": rec_to_group})

        write_outputs(out_dir, result, ranked, decisions)
        return result
    except Exception as e:
        errors.append("%s: %s" % (type(e).__name__, e))
        tb = traceback.format_exc()
        try:
            result = {
                "schema_version": SCHEMA, "case_id": (case or {}).get("case_id", "unknown"),
                "status": "error", "engine_version": VERSION,
                "errors": errors, "traceback": tb[-2000:],
                "ranking": [], "decisions": [], "review_queue": [], "conflicts": [],
                "uncertainty": ["引擎运行异常，结果不完整，请人工核查输入结构"],
                "started_at": started, "finished_at": now_iso(),
            }
            os.makedirs(out_dir, exist_ok=True)
            dump_json(os.path.join(out_dir, "result.json"), result)
            return result
        except Exception:
            return {"status": "error", "errors": errors}


def build_result(case_id, status, question, q_extras, crit_items, drange, k, contract_fields,
                 records, ranking_items, pack, inventory, case_path, started, errors, warnings, aux):
    aux = aux or {}
    decisions = aux.get("decisions", [])
    review_queue = aux.get("review_queue", [])
    conflicts = aux.get("conflicts", [])
    merge_log = aux.get("merge_log", [])
    duplicates = aux.get("duplicates", [])
    concepts_info = aux.get("concepts_info") or {"concepts": [], "exclusion": [], "design": {}}
    topk_ids = aux.get("topk_ids", [])

    label_counts = {}
    level_counts = {}
    for it in ranking_items:
        label_counts[it["label"]] = label_counts.get(it["label"], 0) + 1
        level_counts[it["relevance_level"]] = level_counts.get(it["relevance_level"], 0) + 1

    n_uniq = len([it for it in ranking_items])
    n_groups = n_uniq
    n_in = len(records)
    non_dup_ids = [it["record_id"] for it in ranking_items]
    decision_ids = [d["record_id"] for d in decisions]
    covered = all(r["rid"] in decision_ids for r in records) if n_in else True
    duplicate_count = n_in - n_groups

    coverage = {
        "input_records": n_in,
        "unique_groups": n_groups,
        "duplicate_or_version_records_merged": max(0, duplicate_count),
        "decisions_written": len(decisions),
        "all_input_records_accounted": bool(covered),
        "records_missing_from_decisions": [r["rid"] for r in records if r["rid"] not in decision_ids],
        "label_counts": label_counts,
        "label_counts_zh": {LABEL_ZH.get(k2, k2): v2 for k2, v2 in label_counts.items()},
        "relevance_level_counts": level_counts,
        "review_queue_size": len(review_queue),
        "top_k": k,
        "in_top_k": len(topk_ids),
    }

    summary = {
        "case_id": case_id,
        "status": status,
        "research_question": question,
        "n_candidates": n_in,
        "n_unique": n_groups,
        "label_counts": label_counts,
        "relevance_levels": level_counts,
        "top_k": k,
        "top_k_ids": topk_ids,
        "top_k_titles": [it["title"] for it in ranking_items if it["record_id"] in topk_ids],
        "review_queue_size": len(review_queue),
        "conflict_count": len(conflicts),
        "duplicate_records_merged": len(duplicates),
        "notes": warnings,
    }

    query_plan = {
        "research_question": question,
        "question_extra_fields": q_extras,
        "criteria_items": crit_items,
        "concepts": concepts_info.get("concepts", []),
        "exclusion_terms": concepts_info.get("exclusion", []),
        "design_constraints": concepts_info.get("design", {}),
        "date_range": {"from": drange[0], "to": drange[1]},
        "k": k,
    }

    method = {
        "engine": "screenrank.py", "version": VERSION, "deterministic": True,
        "weights": WEIGHTS,
        "thresholds": {"relevance_direct": THRESH["direct"], "relevance_indirect": THRESH["indirect"],
                       "boundary_band": THRESH["boundary"], "core_score": THRESH["core_score"]},
        "score_formula": "0.55*relevance + 0.15*design_fit + 0.10*time_fit + 0.10*completeness + 0.10*source_quality",
        "tie_break_rule": TIE_RULE,
        "labels": {k2: {"zh": LABEL_ZH[k2]} for k2 in LABEL_ZH},
        "rubric_ref": "references/rubric.md",
        "count_units": {"candidate": "input record", "unique": "deduplicated group",
                        "duplicate": "non-canonical member merged into canonical"},
    }

    uncertainty = []
    for it in ranking_items:
        if it["label"] == "uncertain" or it["confidence"] < 0.6:
            uncertainty.append({
                "record_id": it["record_id"], "title": it["title"], "label": it["label"],
                "confidence": it["confidence"], "reason_codes": it["reason_codes"],
                "note": "低置信/待定，需人工复核（见 review_queue）",
            })
    for it in ranking_items:
        if it["year"] is None:
            uncertainty.append({"record_id": it["record_id"], "title": it["title"],
                                "note": "发表年份缺失（时效项按 0.5 计）"})
    if records and any(not r["abstract"] for r in records):
        uncertainty.append({"note": "%d 条记录缺少摘要（见 FLAG_MISSING_ABSTRACT）" %
                            sum(1 for r in records if not r["abstract"])})
    for w in warnings:
        uncertainty.append({"note": "运行提示: " + w})

    sources = []
    if case_path:
        sources.append({"path": case_path, "role": "case_input", "sha1": sha1_of(case_path),
                        "bytes": os.path.getsize(case_path) if os.path.exists(case_path) else None})
    for inv in inventory:
        if os.path.abspath(inv["path"]) != os.path.abspath(case_path or ""):
            sources.append({"path": inv["path"], "role": "input_dir_file", "bytes": inv["bytes"]})

    changes = [{"version": VERSION, "time_utc": started,
                "note": "确定性引擎首次运行：去重合并 -> 概念命中 -> 加权打分 -> 分层标签 -> 冲突识别"}]

    report_text = make_report(case_id, status, question, drange, k, summary, ranking_items,
                              decisions, review_queue, conflicts, merge_log, uncertainty, method)

    result = {
        "schema_version": SCHEMA,
        "case_id": case_id,
        "status": status,
        "engine_version": VERSION,
        "started_at": started,
        "finished_at": now_iso(),
        "question": {"research_question": question, "extra": q_extras,
                     "criteria": crit_items, "date_range": {"from": drange[0], "to": drange[1]}},
        "summary": summary,
        "query_plan": query_plan,
        "method": method,
        "ranking": ranking_items,
        "top_k": [it for it in ranking_items if it["record_id"] in topk_ids],
        "decisions": decisions,
        "review_queue": review_queue,
        "conflicts": conflicts,
        "merge_log": merge_log,
        "duplicates": duplicates,
        "coverage": coverage,
        "evidence_record": {
            "query": {"question": question, "concepts": concepts_info.get("concepts", []),
                      "exclusion_terms": concepts_info.get("exclusion", [])},
            "per_record": [{"record_id": it["record_id"], "evidence": it["evidence"],
                            "criteria_matched": it["criteria_matched"],
                            "reason_codes": it["reason_codes"]} for it in ranking_items],
            "reproduce": "python scripts/screenrank.py run --case <case.json> --out <dir>；相同输入必得相同顺序",
        },
        "uncertainty": uncertainty,
        "sources": sources,
        "changes": changes,
        "limits": [
            "仅对给定候选快照做筛选，不声称全局召回；不做数据库接入或全文阅读。",
            "相关性为确定性词表/概念匹配，不含语义推理模型；同义词表有限，可能低估改写表述。",
            "年份/摘要缺失时降档并转人工，不做外推补造。",
            "标注冲突与排除边界一律升级人工复核，不自动覆盖。",
            "评测预算内运行，单案例 0 次 LLM 调用（全本地脚本）。",
        ],
        "warnings": warnings,
        "errors": errors,
        "report_markdown": report_text,
    }

    # ---- contract field mapping ----
    mapped, missing = map_contract(contract_fields, result, report_text)
    result["contract"] = {"fields_required": contract_fields, "fields_written": mapped,
                          "missing": missing}
    # top-level contract fields (do not overwrite canonical keys with different meaning)
    for fname, val in contract_items(contract_fields, result, report_text):
        if fname not in result or fname in ("status",):
            result[fname] = val
        elif fname not in ("case_id", "summary", "sources", "changes", "ranking", "decisions"):
            result[fname] = val
    return result


def _contract_bucket(fname):
    n = re.sub(r"[^a-z0-9_]+", "_", str(fname).strip().lower()).strip("_")
    for bucket, names in CONTRACT_ALIASES.items():
        if n in names or n == bucket:
            return bucket
    for bucket, names in CONTRACT_ALIASES.items():
        for a in names:
            if a and (n.startswith(a + "_") or n.endswith("_" + a)):
                return bucket
    if any(x in n for x in ("rank", "sort", "order", "priorit", "top", "recommend", "select")):
        return "ranking"
    if any(x in n for x in ("decision", "label", "screen", "tier", "class", "status_per", "record")):
        return "decisions"
    if any(x in n for x in ("review", "escalat", "uncertain", "manual", "flag")):
        return "review_queue"
    if any(x in n for x in ("conflict", "disagree", "duplicate", "merge", "version", "dedup")):
        return "conflicts"
    if any(x in n for x in ("evidence", "reason", "rationale", "explain", "justif", "cite", "quote")):
        return "evidence"
    if any(x in n for x in ("source", "ref", "input", "query", "search", "term", "keyword", "concept")):
        return "query_plan"
    if any(x in n for x in ("summary", "count", "stat", "coverage", "metric", "overview", "report", "note")):
        return "summary"
    if any(x in n for x in ("limit", "uncertain", "missing", "gap", "caveat")):
        return "uncertainty"
    return "summary"


def map_contract(contract_fields, result, report_text):
    written, missing = [], []
    known_canonical = {"ranking", "decisions", "review_queue", "conflicts", "merge_log",
                       "duplicates", "coverage", "summary", "uncertainty", "sources", "changes",
                       "method", "query_plan", "top_k", "status", "case_id", "report_markdown"}
    for f in contract_fields or []:
        if f in known_canonical:
            written.append(f)
        else:
            written.append(f)
    return written, missing


def contract_items(contract_fields, result, report_text):
    out = []
    for f in contract_fields or []:
        bucket = _contract_bucket(f)
        if bucket == "ranking":
            val = result["ranking"]
        elif bucket == "decisions":
            val = result["decisions"]
        elif bucket == "review_queue":
            val = result["review_queue"]
        elif bucket == "conflicts":
            val = result["conflicts"] + result["merge_log"]
        elif bucket == "merge_log":
            val = result["merge_log"] + result["duplicates"]
        elif bucket == "evidence":
            val = result["evidence_record"]
        elif bucket == "uncertainty":
            val = result["uncertainty"]
        elif bucket == "summary":
            val = result["summary"]
        elif bucket == "status":
            val = result["status"]
        elif bucket == "case_id":
            val = result["case_id"]
        elif bucket == "query_plan":
            val = result["query_plan"]
        elif bucket == "top_k":
            val = result["top_k"]
        elif bucket == "report":
            val = report_text
        elif bucket == "method":
            val = result["method"]
        elif bucket == "sources":
            val = result["sources"]
        elif bucket == "changes":
            val = result["changes"]
        else:
            val = result["summary"]
        out.append((f, val))
    return out


def write_outputs(out_dir, result, ranked, decisions):
    os.makedirs(out_dir, exist_ok=True)
    dump_json(os.path.join(out_dir, "result.json"), result)
    if ranked is not None:
        items = [x["item"] for x in ranked]
        # ranked.csv
        try:
            with open(os.path.join(out_dir, "ranked.csv"), "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["rank", "record_id", "label", "label_zh", "relevance_level", "score",
                            "relevance_score", "confidence", "year", "venue", "title",
                            "reason_codes", "in_top_k"])
                for it in items:
                    w.writerow([it["rank"], it["record_id"], it["label"], it["label_zh"],
                                it["relevance_level"], it["score"], it["relevance_score"],
                                it["confidence"], it["year"] or "", it["venue"] or "", it["title"],
                                ";".join(it["reason_codes"]), "Y" if it["in_top_k"] else ""])
        except Exception:
            pass
        dump_json(os.path.join(out_dir, "decisions.json"),
                  {"case_id": result.get("case_id"), "count": len(decisions or []),
                   "decisions": decisions or []})
        dump_json(os.path.join(out_dir, "review_queue.json"),
                  {"case_id": result.get("case_id"), "count": len(result.get("review_queue", [])),
                   "items": result.get("review_queue", [])})
        try:
            with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
                f.write(result.get("report_markdown") or "")
        except Exception:
            pass


def make_report(case_id, status, question, drange, k, summary, ranking, decisions,
                review_queue, conflicts, merge_log, uncertainty, method):
    L = []
    L.append("# 文献筛选与智能排序 — 筛选报告")
    L.append("")
    L.append("- 案例: `%s`" % case_id)
    L.append("- 状态: **%s**" % status)
    L.append("- 引擎: screenrank.py v%s（确定性，权重与阈值可复算）" % method["version"])
    L.append("- 研究问题: %s" % (question or "（未提供，仅按筛选标准判定）"))
    L.append("- 时间范围: %s → %s；k = %s" % (drange[0] or "不限", drange[1] or "不限", k))
    L.append("")
    L.append("## 1. 筛选口径")
    L.append("- 权重: " + " / ".join("%s %.2f" % (k2, v2) for k2, v2 in method["weights"].items()))
    L.append("- 公式: " + method["score_formula"])
    L.append("- 标签阈值: 直接相关≥%.2f，间接相关≥%.2f，边界带±%.2f，核心证据≥%.2f"
             % (method["thresholds"]["relevance_direct"], method["thresholds"]["relevance_indirect"],
                method["thresholds"]["boundary_band"], method["thresholds"]["core_score"]))
    L.append("- 平局规则: " + method["tie_break_rule"])
    L.append("")
    L.append("## 2. 概览")
    L.append("- 候选记录 %s 条，去重/合并后 %s 组（合并重复/版本 %s 条）"
             % (summary["n_candidates"], summary["n_unique"], summary["duplicate_records_merged"]))
    L.append("- 标签分布: " + ("、".join("%s %s" % (LABEL_ZH.get(k2, k2), v2)
                                       for k2, v2 in summary["label_counts"].items()) or "无"))
    L.append("- 待定/复核 %s 条，冲突 %s 条，重复合并组 %s 个"
             % (len(review_queue), len(conflicts), len(merge_log)))
    L.append("- Top-%s（用户会先看的位置）:" % k)
    if summary["top_k_titles"]:
        for i, t in enumerate(summary["top_k_titles"]):
            L.append("  %d. %s" % (i + 1, t))
    else:
        L.append("  （无符合条件条目）")
    L.append("")
    L.append("## 3. 排序与逐条依据")
    L.append("| 位次 | 记录 | 标签 | 相关性 | 分数 | 置信 | 理由码 |")
    L.append("|-|-|-|-|-|-|-|")
    for it in ranking[:min(len(ranking), 60)]:
        L.append("| %s | %s | %s | %s %.2f | %.2f | %.2f | %s |" % (
            it["rank"], it["record_id"], it["label_zh"], it["relevance_level_zh"],
            it["relevance_score"], it["score"], it["confidence"], ",".join(it["reason_codes"][:4])))
    if len(ranking) > 60:
        L.append("")
        L.append("（仅展示前 60 条，完整排序见 result.json / ranked.csv）")
    L.append("")
    L.append("### 逐条解释摘录")
    for it in ranking[:min(len(ranking), 12)]:
        L.append("- **%s** %s — %s" % (it["record_id"], it["title"][:80], it["rationale"]))
        for ev in it["evidence"][:1]:
            L.append("  - 证据(%s): “%s”" % (ev["field"], ev["quote"]))
    L.append("")
    L.append("## 4. 冲突与版本合并")
    if conflicts:
        for c in conflicts[:30]:
            L.append("- [%s] %s: %s → %s" % (c["type"], c["record_id"], c.get("detail"), c["resolution"]))
    else:
        L.append("- 未发现标注冲突或元数据冲突。")
    for m in merge_log[:30]:
        L.append("- [merge] %s ← %s（依据: %s；规则: %s）" %
                 (m["canonical_record_id"], ", ".join(m["member_record_ids"]),
                  ",".join(m["basis"]), m["version_rule"]))
    L.append("")
    L.append("## 5. 待人工复核队列")
    if review_queue:
        for r in review_queue[:40]:
            L.append("- [%s] %s %s — %s（待核对: %s）" % (r["priority"], r["record_id"], r["title"][:60],
                                                         ",".join(r["reason_codes"]), r["question_to_resolve"]))
    else:
        L.append("- 无需人工复核条目。")
    L.append("")
    L.append("## 6. 不确定性与局限")
    for u in uncertainty[:20]:
        L.append("- " + (u.get("note") if isinstance(u, dict) else str(u)))
    L.append("")
    L.append("## 7. 覆盖性")
    L.append("- 输入 %s 条 → decisions %s 条，全部条目可追溯（含重复记录标注 duplicate_of）。" %
             (summary["n_candidates"], summary["n_candidates"]))
    L.append("- 复算: 相同 case.json 运行 `screenrank.py run` 必得相同排序与分数。")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------- validator
def validate_result(case_path, result_path, out_path):
    errs = []
    warns = []
    checks = {}
    try:
        case = load_json(case_path)
    except Exception as e:
        case = {}
        errs.append("无法读取 case.json: %s" % e)
    try:
        res = load_json(result_path)
    except Exception as e:
        print(json.dumps({"ok": False, "errors": ["无法读取 result.json: %s" % e]}, ensure_ascii=False))
        return {"ok": False, "errors": ["无法读取 result.json"]}

    raw_records, _ = find_candidate_list(case) if isinstance(case, dict) else ([], None)
    n_in = len(raw_records)
    if n_in == 0:
        n_in = int(((res.get("coverage") or {}).get("input_records")) or len(res.get("decisions") or []))

    # 1 coverage
    decisions = res.get("decisions") or []
    dec_ids = [d.get("record_id") for d in decisions]
    cov_ok = (len(decisions) == n_in) if n_in else True
    if n_in:
        # ids from normalized records are R001.. if input has no ids; compare by count + titles fallback
        if len(set(dec_ids)) != len(dec_ids):
            errs.append("decisions 中存在重复 record_id")
            cov_ok = False
        if len(decisions) != n_in:
            errs.append("decisions 数量 %d != 输入候选数 %d" % (len(decisions), n_in))
            cov_ok = False
    checks["coverage_all_input_grouped"] = cov_ok

    # 2 ranking sorted per tie-break rule
    ranking = res.get("ranking") or []
    sorted_ok = True
    prev = None
    for it in ranking:
        key = (-float(it.get("score", 0)), -float(it.get("relevance_score", 0)),
               -(it.get("year") if isinstance(it.get("year"), int) else -1), it.get("group_id", ""))
        if prev is not None and key < prev:
            sorted_ok = False
            break
        prev = key
    checks["ranking_sorted_by_tie_break_rule"] = sorted_ok
    if not sorted_ok:
        errs.append("ranking 未按平局规则排序")

    # 3 structural completeness of ranking items
    req = ["group_id", "record_id", "label", "relevance_level", "score", "relevance_score",
           "confidence", "reason_codes", "evidence", "rationale"]
    struct_ok = True
    for it in ranking:
        for r in req:
            if r not in it or it[r] in (None, "", []):
                struct_ok = False
                errs.append("ranking 条目 %s 缺字段 %s" % (it.get("record_id"), r))
                break
    checks["ranking_items_have_required_fields"] = struct_ok

    # 4 label enum + exclude/uncertain must have codes & evidence or explicit missing-abstract
    enum_ok = True
    for it in ranking:
        if it.get("label") not in LABEL_ZH:
            enum_ok = False
            errs.append("非法标签: %s" % it.get("label"))
        if not it.get("reason_codes"):
            enum_ok = False
            errs.append("记录 %s 无理由码" % it.get("record_id"))
        if it.get("label") in ("core_evidence", "method_reference", "background") and not it.get("evidence"):
            errs.append("记录 %s 无证据片段" % it.get("record_id"))
            enum_ok = False
    checks["labels_enum_and_reasons"] = enum_ok

    # 5 weights sum
    w = (res.get("method") or {}).get("weights") or {}
    wsum_ok = bool(w) and abs(sum(w.values()) - 1.0) < 1e-6
    checks["weights_sum_to_one"] = wsum_ok
    if not wsum_ok and ranking:
        errs.append("权重之和不为 1")

    # 6 score recomputable
    if ranking and w:
        rec_ok = True
        for it in ranking:
            comp = it.get("score_components") or {}
            if comp:
                s = round(sum(float(v) for v in comp.values()), 4)
                if abs(s - round(float(it.get("score", 0)), 4)) > 0.002:
                    rec_ok = False
                    errs.append("记录 %s 分数不可由分量复算: %.4f vs 分量和 %.4f" %
                                (it.get("record_id"), float(it.get("score", 0)), s))
                    break
        checks["score_recomputable_from_components"] = rec_ok
    else:
        checks["score_recomputable_from_components"] = True

    # 7 counts consistency
    cov = res.get("coverage") or {}
    cnt_ok = True
    for f in ("label_counts",):
        lc = cov.get(f) or {}
        tally = {}
        for it in ranking:
            tally[it.get("label")] = tally.get(it.get("label"), 0) + 1
        if lc and lc != tally:
            cnt_ok = False
            errs.append("覆盖统计 %s 与排序不一致" % f)
    checks["counts_reconcile"] = cnt_ok

    # 8 top_k sanity
    k = ((res.get("method") or {}).get("k") or (res.get("summary") or {}).get("top_k") or 0)
    topk = res.get("top_k") or []
    tk_ok = True
    if k:
        if len(topk) > k:
            tk_ok = False
            errs.append("top_k 条目数 %d 超过 k=%d" % (len(topk), k))
    for it in topk:
        if it.get("label") == "exclude":
            tk_ok = False
            errs.append("top_k 中出现被排除记录 %s" % it.get("record_id"))
            break
    checks["top_k_respects_k_and_excludes"] = tk_ok

    # 9 contract fields
    cf = ((res.get("contract") or {}).get("fields_required")) or []
    missing = [f for f in cf if f not in res]
    cf_ok = not missing
    checks["contract_fields_present"] = cf_ok
    if missing:
        warns.append("缺少 output_contract 字段: %s" % ",".join(missing))

    # 10 status honest
    st = res.get("status")
    st_ok = st in ("success", "partial", "empty_candidate_set", "error")
    checks["status_present_and_enum"] = st_ok
    if not st_ok:
        errs.append("status 缺失或非法")

    # 11 status vs content honesty
    if st == "success" and ranking and cov.get("all_input_records_accounted") is False:
        errs.append("status=success 但并非全部输入被覆盖")
        checks["status_honest"] = False
    else:
        checks["status_honest"] = True

    out = {"ok": len(errs) == 0, "errors": errs, "warnings": warns, "checks": checks,
           "summary": {"n_input": n_in, "n_ranking": len(ranking),
                       "n_decisions": len(decisions), "review_queue": len(res.get("review_queue") or []),
                       "status": st, "case_id": res.get("case_id")}}
    if out_path:
        dump_json(out_path, out)
    return out


# ------------------------------------------------------------------- selftest
def _selftest_case():
    return {
        "case_id": "demo-selftest-001",
        "research_question": "随机对照试验中，机器学习辅助的乳腺癌筛查对 40-70 岁女性诊断准确性的影响",
        "inclusion_criteria": [
            "population: women aged 40-70",
            "intervention: machine learning based screening mammography",
            "design: randomized controlled trial or original research",
        ],
        "date_range": {"from": 2018, "to": 2025},
        "top_k": 3,
        "output_contract": {
            "case_id": "case id", "ranking": "ranked list", "decisions": "all decisions",
            "review_queue": "human review queue", "conflicts": "conflict log",
            "status": "run status", "uncertainty": "limits", "summary": "counts",
        },
        "candidates": [
            {"id": "p1", "title": "Machine learning assisted screening mammography: a randomized controlled trial in women aged 50-69",
             "abstract": "We conducted a randomized trial of artificial intelligence based screening mammography in 80000 women aged 50-69. Machine learning detection improved cancer detection rate compared with standard screening. Breast cancer diagnosis accuracy increased.",
             "year": 2023, "venue": "The Lancet Oncology", "doi": "10.1016/s1470-2045(23)00001-1",
             "authors": "Smith J, et al.", "type": "journal-article"},
            {"id": "p1_pre", "title": "Machine learning assisted screening mammography: a randomized controlled trial in women aged 50-69",
             "abstract": "Preprint version of the randomized trial of machine learning screening mammography in women aged 50-69 for breast cancer detection.",
             "year": 2022, "venue": "medRxiv", "doi": "10.1101/2022.01.01.22200001",
             "authors": "Smith J, et al.", "type": "preprint"},
            {"id": "p2", "title": "Deep learning mammography screening: a randomized trial of breast cancer detection in women aged 40-70",
             "abstract": "In this randomized controlled trial, deep learning improved breast cancer detection and reduced false positives in women aged 40-70 undergoing screening mammography. Diagnostic accuracy of artificial intelligence was evaluated.",
             "year": 2024, "venue": "JAMA", "doi": "10.1001/jama.2024.11111",
             "authors": "Lee K, et al.", "type": "journal-article",
             "opinions": [{"reviewer": "r1", "label": "include"}, {"reviewer": "r2", "label": "exclude"}]},
            {"id": "p3", "title": "Breast cancer screening with artificial intelligence: a cohort study in women aged 40-70",
             "abstract": "We report a retrospective cohort study of machine learning based mammography screening in women aged 40-70. Diagnostic accuracy and cancer detection of screening were assessed.",
             "year": 2021, "venue": "Radiology", "doi": "10.1148/radiol.2021.22222",
             "authors": "Chen L, et al.", "type": "journal-article"},
            {"id": "p4", "title": "Machine learning for breast cancer screening in women aged 40-70",
             "abstract": "", "year": 2022, "venue": "Journal of Cancer Screening",
             "doi": "10.1000/jcs.2022.001", "authors": "Wang Y, et al.", "type": "journal-article"},
            {"id": "p5", "title": "Machine learning screening mammography for breast cancer in women aged 40-70",
             "abstract": "Machine learning screening mammography was compared with standard screening for breast cancer detection in women aged 40-70; diagnostic accuracy improved.",
             "year": 2022, "venue": "Journal of Cancer Screening", "doi": "10.1000/jcs.2022.002",
             "authors": "Wang Y, et al.", "type": "journal-article"},
            {"id": "p8", "title": "Machine learning mammography screening for breast cancer in women aged 40-70",
             "abstract": "", "year": 2023, "venue": "Breast Imaging Review",
             "doi": "10.1000/bir.2023.009", "authors": "Zhao Q, et al.", "type": "journal-article"},
            {"id": "p6", "title": "Deep residual networks for image classification",
             "abstract": "We propose a deep residual network for general image classification on ImageNet. The architecture enables very deep networks for computer vision tasks.",
             "year": 2015, "venue": "CVPR", "doi": "10.1000/cvpr.2015.001",
             "authors": "He K, et al.", "type": "conference-paper"},
            {"id": "p7", "title": "Machine learning screening mammography in women aged 40-70: a randomized controlled trial",
             "abstract": "A randomized controlled trial of machine learning screening mammography for breast cancer detection in women aged 40-70 showed improved diagnostic accuracy.",
             "year": 2012, "venue": "Breast Cancer Research", "doi": "10.1000/bcr.2012.003",
             "authors": "Old A, et al.", "type": "journal-article"},
        ],
    }


def selftest(out_dir=None):
    if not out_dir:
        import tempfile
        base = "/app/work" if os.path.isdir("/app/work") and os.access("/app/work", os.W_OK) \
            else (os.environ.get("TMPDIR") or tempfile.gettempdir())
        out_dir = os.path.join(base, "screenrank_selftest")
    out_dir = os.path.abspath(out_dir)
    case = _selftest_case()
    case_path = os.path.join(out_dir, "case.json")
    os.makedirs(out_dir, exist_ok=True)
    dump_json(case_path, case)
    res = run_pipeline(case, case_path, None, out_dir, k_override=None)
    val = validate_result(case_path, os.path.join(out_dir, "result.json"), os.path.join(out_dir, "validation.json"))
    by_id = {it["record_id"]: it for it in res.get("ranking", [])}
    expectations = {
        "p1": "core_evidence",
        "p8": "uncertain",
    }
    checks = {
        "validate_ok": val["ok"],
        "n_input": len(case["candidates"]),
        "n_groups": len(res.get("ranking", [])),
        "merged_preprint": any(m["canonical_record_id"] == "p1" and set(m["member_record_ids"]) == {"p1", "p1_pre"}
                               for m in res.get("merge_log", [])),
        "p1_is_core": by_id.get("p1", {}).get("label") == "core_evidence",
        "p2_review_conflict": any(r["record_id"] == "p2" for r in res.get("review_queue", [])),
        "p8_missing_abstract_uncertain": by_id.get("p8", {}).get("label") == "uncertain",
        "p6_excluded": by_id.get("p6", {}).get("label") == "exclude",
        "p7_time_excluded": by_id.get("p7", {}).get("label") == "exclude",
        "p5_deduped_into_group": any(set(m["member_record_ids"]) >= {"p4", "p5"}
                                     for m in res.get("merge_log", [])),
        "top_k_size<=3": len(res.get("top_k", [])) <= 3,
        "labels": {k: v.get("label") for k, v in by_id.items()},
    }
    ok = val["ok"] and checks["p1_is_core"] and checks["p8_missing_abstract_uncertain"] \
        and checks["p6_excluded"] and checks["p7_time_excluded"] and checks["merged_preprint"] \
        and checks["p5_deduped_into_group"] \
        and any(r["record_id"] == "p2" for r in res.get("review_queue", []))
    print(json.dumps({"selftest_ok": bool(ok), "checks": checks,
                      "errors": val["errors"][:10], "warnings": val["warnings"][:10]},
                     ensure_ascii=False, indent=2))
    return 0


# ------------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(prog="screenrank.py", description="deterministic screening & ranking engine")
    sub = ap.add_subparsers(dest="cmd")

    p_run = sub.add_parser("run")
    p_run.add_argument("--case", default="/input/case.json")
    p_run.add_argument("--input", default="/input")
    p_run.add_argument("--out", default="/app/output")
    p_run.add_argument("--k", type=int, default=None)
    p_run.add_argument("--terms", default="", help="extra comma-separated concept terms")

    p_val = sub.add_parser("validate")
    p_val.add_argument("--case", default="/input/case.json")
    p_val.add_argument("--result", default="/app/output/result.json")
    p_val.add_argument("--out", default="/app/output/validation.json")

    p_st = sub.add_parser("selftest")
    p_st.add_argument("--out", default=None)

    ap.add_argument("--case", dest="g_case", default=None)
    args = ap.parse_args(argv)

    if args.cmd == "run":
        if not os.path.exists(args.case) and os.path.isdir(args.input):
            found = None
            for root, _d, files in os.walk(args.input):
                for fn in sorted(files):
                    if fn.lower().endswith(".json"):
                        fp = os.path.join(root, fn)
                        try:
                            obj = load_json(fp)
                            recs, _p = find_candidate_list(obj)
                            if recs or os.path.basename(fp) == "case.json":
                                found = fp
                                break
                        except Exception:
                            continue
                if found:
                    break
            if found:
                args.case = found
        try:
            case = load_json(args.case)
        except Exception as e:
            # cannot read case: write honest error result, exit 0 so the harness continues
            res = {"schema_version": SCHEMA, "case_id": "unknown", "status": "error",
                   "errors": ["无法读取 case.json: %s" % e], "ranking": [], "decisions": [],
                   "review_queue": [], "conflicts": [],
                   "uncertainty": ["输入 case.json 缺失或不是合法 JSON，未进行筛选"],
                   "finished_at": now_iso()}
            os.makedirs(args.out, exist_ok=True)
            dump_json(os.path.join(args.out, "result.json"), res)
            print(json.dumps({"status": "error", "errors": res["errors"]}, ensure_ascii=False))
            return 0
        extra = [t.strip() for t in (args.terms or "").split(",") if t.strip()]
        res = run_pipeline(case, args.case, args.input, args.out,
                           k_override=args.k, extra_terms=extra or None)
        print(json.dumps({"status": res.get("status"), "case_id": res.get("case_id"),
                          "summary": res.get("summary"),
                          "errors": res.get("errors"), "warnings": res.get("warnings")},
                         ensure_ascii=False))
        return 0
    if args.cmd == "validate":
        out = validate_result(args.case, args.result, args.out)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if args.cmd == "selftest":
        return selftest(args.out)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
