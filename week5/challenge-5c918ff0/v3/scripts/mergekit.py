#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mergekit.py — 多数据库联合检索合并引擎（multidb-mergekit v3.0.0）

子命令
  run       --case /input/case.json --input /input --out /app/output [--policy p.json] [--field-map f.json]
            读取 case.json（结构自动探测）→ 字段映射与三态 → 并查集去重 → 策略合并与冲突记录
            → 仲裁队列 → 查询适配/贡献矩阵 → 参考集覆盖率/漏检 → 增量/迭代 diff
            → 失败降级/缺口 → 撤回/编码修复 → result.json 及其它交付物
  validate  --case /input/case.json --result /app/output/result.json [--out /app/output/validation.json]
            独立校验守恒与一致性不变量（20 项）
  selftest  --out <dir>
            合成数据回归（含边界：空集/缺失/冲突/编码/撤回/限流超时/同分确定性/幂等）

设计约束：仅标准库、零第三方依赖、不联网、退出码恒 0；任何失败都会写出诚实的 result.json
（status=error/empty + errors/uncertainty），不补造文献、年份、覆盖率或评分。
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import html
import io
import json
import math
import os
import re
import sys
import unicodedata

VERSION = "3.0.0"
SCHEMA = "multidb-merge/3.0"
FIELD_MAP_VERSION = "1.0"
POLICY_VERSION = "3.0.0"
ENGINE_NAME = "mergekit"

# ---------------------------------------------------------------------------
# 常量：数据库名 / 字段映射词典 v1 / 文献类型 / 三态 / 规则码
# ---------------------------------------------------------------------------
DB_ALIASES = {
    "europe pmc": "europepmc", "europe-pmc": "europepmc", "europe_pmc": "europepmc",
    "epmc": "europepmc", "europepmc": "europepmc", "europe pmc rest": "europepmc",
    "pub med": "pubmed", "pub-med": "pubmed", "pubmed": "pubmed", "medline": "pubmed",
    "ncbi pubmed": "pubmed", "pubmed central": "pmc",
    "cross ref": "crossref", "cross-ref": "crossref", "crossref": "crossref",
    "crossref api": "crossref",
    "open alex": "openalex", "open-alex": "openalex", "openalex": "openalex",
    "semantic scholar": "semantic_scholar", "semanticscholar": "semantic_scholar",
    "semantic_scholar": "semantic_scholar", "s2": "semantic_scholar",
    "scopus": "scopus", "wos": "wos", "web of science": "wos", "webofscience": "wos",
    "clarivate": "wos", "isi": "wos",
    "publisher": "publisher", "sciencedirect": "publisher", "elsevier": "publisher",
    "springer": "publisher", "wiley": "publisher", "nature": "publisher",
    "pnas": "publisher", "cell": "publisher", "mdpi": "publisher", "acs": "publisher",
    "rsc": "publisher", "taylor & francis": "publisher", "tandf": "publisher",
    "oxford": "publisher", "cambridge": "publisher", "bmj": "publisher",
    "arxiv": "arxiv", "biorxiv": "biorxiv", "medrxiv": "medrxiv", "doaj": "doaj",
    "core": "core", "dblp": "dblp", "ads": "ads", "ieee": "ieee", "acm": "acm",
    "pubmed_publisher": "publisher",
}
DEFAULT_DB_PRIORITY = ["crossref", "pubmed", "europepmc", "publisher", "openalex",
                       "semantic_scholar", "scopus", "wos", "arxiv", "biorxiv", "medrxiv", "*"]

# 字段别名词典 v1（大小写不敏感；比较时同时忽略空格/下划线/连字符/点号）
FIELD_ALIASES = {
    "title": ["title", "title.primary", "article-title", "article_title", "ti", "dc:title",
              "display_name", "primary_title", "primarytitle", "标题", "题名", "篇名", "名称"],
    "authors": ["authors", "author", "author_list", "authors_list", "creators",
                "author_names", "contributors", "byline", "author_full_names", "authorstring",
                "author_string", "authorlist", "author_list", "authorslist", "creator", "dc:creator", "作者"],
    "year": ["year", "publication_year", "pub_year", "issued", "issued_year", "pubyear",
             "date", "publication_date", "publish_year", "published", "published_year",
             "出版年", "年份"],
    "venue": ["venue", "journal", "journal_title", "container-title", "container_title",
              "journal-name", "periodical", "source_title", "publication", "刊名", "期刊",
              "来源", "source_name"],
    "doi": ["doi", "doi_url", "digital_object_identifier", "identifier.doi", "doi_identifier",
            "doi_id"],
    "pmid": ["pmid", "pubmed_id", "pubmedid", "medline_id", "pm_id"],
    "pmcid": ["pmcid", "pmc_id", "pmc"],
    "arxiv_id": ["arxiv_id", "arxiv", "arxivid", "arxiv_identifier"],
    "abstract": ["abstract", "summary", "abstract_text", "ab", "dc:description", "description",
                 "abstract_snippet", "摘要"],
    "type": ["type", "article_type", "publication_type", "doc_type", "document_type",
             "work_type", "pub_type", "genre", "resource_type", "文献类型"],
    "volume": ["volume", "vol", "journal_volume", "issue_volume", "卷"],
    "issue": ["issue", "journal_issue", "number", "num", "期"],
    "pages": ["pages", "page", "page_range", "first_page", "fpage", "lpage", "页码"],
    "publisher": ["publisher", "publisher_name", "出版者", "出版社"],
    "language": ["language", "lang", "dc:language", "语种"],
    "issn": ["issn", "journal_issn", "issn_print", "issn_electronic"],
    "isbn": ["isbn"],
    "url": ["url", "link", "uri", "web_url", "landing_page_url", "fulltext_url"],
    "keywords": ["keywords", "keyword", "subject", "subjects", "mesh_terms", "tags", "关键词"],
}
CANONICAL_FIELDS = ["title", "authors", "year", "venue", "doi", "pmid", "pmcid", "arxiv_id",
                    "abstract", "type", "volume", "issue", "pages", "publisher", "language",
                    "issn", "url", "keywords"]
CRITICAL_FIELDS = ["title", "authors", "year"]
NORMALIZED_FIELDS = ["title", "authors", "year", "venue", "doi", "pmid", "pmcid", "arxiv_id",
                     "abstract", "type", "volume", "issue", "pages", "publisher", "language",
                     "issn", "url", "keywords"]

TYPE_ALIASES = {
    "journal-article": "research_article", "journal article": "research_article",
    "article": "research_article", "research-article": "research_article",
    "research article": "research_article", "original research": "research_article",
    "original article": "research_article", "paper": "research_article",
    "research_paper": "research_article", "article-journal": "research_article",
    "review": "review", "review-article": "review", "review article": "review",
    "systematic review": "review", "meta-analysis": "review", "meta analysis": "review",
    "preprint": "preprint", "posted-content": "preprint", "preprint-article": "preprint",
    "posted content": "preprint",
    "proceedings-article": "proceedings", "conference-paper": "proceedings",
    "conference": "proceedings", "proceedings": "proceedings", "conference paper": "proceedings",
    "book-chapter": "book_chapter", "book chapter": "book_chapter", "chapter": "book_chapter",
    "book": "book", "book-section": "book_chapter",
    "dataset": "dataset", "software": "software", "thesis": "thesis",
    "dissertation": "thesis", "report": "report", "report-component": "report",
    "retraction": "retraction", "retraction-notice": "retraction",
    "erratum": "erratum", "correction": "erratum", "corrigendum": "erratum",
    "editorial": "editorial", "letter": "letter", "other": "other",
}
NA_RULES = {
    "volume": {"preprint", "dataset", "software", "thesis", "report"},
    "issue": {"preprint", "dataset", "software", "thesis", "report"},
    "pages": {"preprint", "dataset", "software", "thesis", "report"},
    "issn": {"preprint", "dataset", "software", "thesis", "report"},
    "pmid": {"preprint", "dataset", "software", "thesis"},
    "pmcid": {"preprint", "dataset", "software", "thesis"},
    "isbn": {"preprint", "dataset", "software", "research_article", "review"},
}
STATES = ("present", "missing", "unknown", "not_applicable")
PLACEHOLDERS = {"", "n/a", "na", "n.a.", "n.a", "unknown", "unk", "null", "none", "-", "--",
                "tbd", "?", "????", "not available", "not reported", "未报告", "未知", "无",
                "不详", "未提供"}
MOJIBAKE_HINT = re.compile(r"Ã[\x80-\xbf]|Â[\x80-\xbf]|â€|ï¿½|Ã©|Ã¨|Ã¼|Ã¶|Ã¤|Ã±|Ã§|æ[\x80-\xbf]|å[\x80-\xbf]|ç[\x80-\xbf]")
YEAR_RE = re.compile(r"(1[5-9]\d{2}|20[0-4]\d)")
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
ARXIV_RE = re.compile(r"^(\d{4}\.\d{4,5}|[a-z\-]+/\d{7})(v\d+)?$", re.I)

# 规则码（去重合并）
DEDUP_RULE_CODES = ["DOI_EXACT", "PMID_EXACT", "PMCID_EXACT", "ARXIV_EXACT",
                    "TITLE_EXACT", "AUTHOR_YEAR_TITLE_FUZZY", "TITLE_FUZZY_HIGH"]
DEDUP_REJECT_CODES = ["DOI_CONFLICT", "AUTHOR_CONFLICT", "YEAR_CONFLICT", "TITLE_BELOW_THRESHOLD"]
MERGE_RULE_CODES = ["UNANIMOUS", "FIELD_PRIORITY", "FIELD_PRIORITY_NORMALIZED"]
HEALTH_STATES = ["ok", "rate_limited", "timeout", "field_changed", "failed"]
GAP_TYPES = ["db_unavailable", "db_rate_limited", "db_timeout", "db_field_changed",
             "db_partial_page", "db_empty", "expected_db_missing", "retracted",
             "retraction_conflict", "encoding_unresolved",
             "missing_critical_field", "duplicate_doi_conflict"]
MISS_CLASSES = ["query_vocab", "field_restriction", "time_window", "source_not_indexed",
                "record_anomaly", "not_retrievable", "pending_review"]
QUERY_TEXT_KEYS = ["query", "query_string", "query_text", "search_query", "search_string",
                   "expression", "q", "query_term", "query_terms", "boolean_query",
                   "raw_query", "search_expression", "query_str"]
QUERY_ID_KEYS = ["query_id", "qid", "id", "name", "label"]
DB_FIELD_KEYS = ["source_db", "source", "database", "db", "provider", "index",
                 "repository", "source_name", "api", "service"]
RECORD_ID_KEYS = ["record_id", "id", "uid", "key", "local_id", "doc_id", "entry_id",
                  "item_id", "source_id"]
TITLE_KEYS = ["title", "title.primary", "article-title", "article_title", "ti", "dc:title",
              "display_name", "primary_title", "标题", "题名", "篇名"]
RECORD_CONTAINER_KEYS = {"records", "results", "hits", "items", "documents", "entries",
                         "works", "response", "data", "records_list", "record_list",
                         "candidates", "list", "items_list", "docs", "search_results"}
EXCLUDE_CONTAINER_HINTS = ["reference", "gold", "expected", "target", "seed", "benchmark",
                           "eval", "rubric", "ground_truth", "answer", "whiteboard",
                           "previous", "prev_", "prior", "baseline", "history",
                           "incremental", "import_state", "state_history", "snapshot_prev",
                           "earlier", "before"]
QUERY_CONTAINER_KEYS = ["queries", "query_log", "search_log", "query_plan", "requests",
                        "query_history", "search_queries", "query_trace"]
REF_CONTAINER_KEYS = ["references", "reference_set", "reference_records", "refs",
                      "gold_set", "gold", "gold_records", "expected_records", "seed_set",
                      "seed_references", "reference_graph", "citation_graph", "known_relevant",
                      "target_set", "target_records", "benchmark_records", "eval_set"]
INCR_CONTAINER_KEYS = ["incremental", "incremental_import", "import_states", "imports",
                       "previous_snapshot", "prev_snapshot", "prev_records", "previous_records",
                       "baseline_records", "snapshot_history", "state_history",
                       "prior_snapshot", "previous"]
ITER_CONTAINER_KEYS = ["iterations", "rounds", "cycles", "iteration_log", "search_rounds",
                       "loop_rounds", "iter_history"]
EXPECTED_DB_KEYS = ["databases_required", "required_databases", "expected_dbs",
                    "databases_expected", "target_databases", "db_scope", "required_sources",
                    "required_dbs"]
STATUS_KEYS = ["status", "state", "http_status", "httpStatus", "code", "result_status",
               "response_status"]
ERROR_KEYS = ["error", "errors", "error_message", "message", "detail", "reason",
              "failure", "exception"]
DATE_RANGE_KEYS = ["date_range", "year_range", "time_window", "years", "time_range",
                   "publication_years", "year_min", "year_max", "from_year", "to_year"]
QUERY_LIST_KEYS = ["queries", "search_queries", "query_strings", "query_list"]

# ---------------------------------------------------------------------------
# 默认合并策略表（可被 --policy <merge_policy.json> 覆盖；加载时记录 sha1）
# ---------------------------------------------------------------------------
DEFAULT_POLICY = {
    "version": POLICY_VERSION,
    "description": "多数据库联合检索合并策略表：字段优先级、冲突判定、去重阈值、仲裁升级规则",
    "db_priority": DEFAULT_DB_PRIORITY,
    "field_priority": {
        "title": ["crossref", "pubmed", "europepmc", "publisher", "openalex", "*"],
        "authors": ["crossref", "pubmed", "europepmc", "publisher", "openalex", "*"],
        "year": ["crossref", "pubmed", "europepmc", "publisher", "openalex", "*"],
        "venue": ["crossref", "pubmed", "europepmc", "publisher", "openalex", "*"],
        "doi": ["crossref", "pubmed", "europepmc", "publisher", "openalex", "*"],
        "pmid": ["pubmed", "europepmc", "crossref", "*"],
        "pmcid": ["europepmc", "pubmed", "crossref", "*"],
        "arxiv_id": ["arxiv", "crossref", "openalex", "*"],
        "abstract": ["publisher", "pubmed", "europepmc", "crossref", "openalex", "*"],
        "type": ["crossref", "pubmed", "europepmc", "publisher", "*"],
        "volume": ["crossref", "pubmed", "europepmc", "publisher", "*"],
        "issue": ["crossref", "pubmed", "europepmc", "publisher", "*"],
        "pages": ["crossref", "pubmed", "europepmc", "publisher", "*"],
        "publisher": ["crossref", "publisher", "openalex", "*"],
        "language": ["pubmed", "europepmc", "crossref", "publisher", "*"],
        "issn": ["crossref", "publisher", "openalex", "*"],
        "url": ["publisher", "crossref", "europepmc", "openalex", "*"],
        "keywords": ["pubmed", "europepmc", "crossref", "openalex", "*"],
    },
    "dedup": {
        "author_year_title_jaccard": 0.90,
        "title_fuzzy_high_jaccard": 0.97,
        "title_fuzzy_length_ratio": 0.80,
        "title_exact_min_chars": 12,
        "year_tolerance": 1,
        "require_author_match_for_fuzzy": True,
    },
    "conflict": {
        "major_fields": ["title", "authors", "year", "doi", "type"],
        "minor_fields": ["venue", "volume", "issue", "pages", "publisher", "language",
                         "issn", "url", "keywords"],
        "abstract_conflict": "length_only",
        "escalate_major_to_arbitration": True,
    },
    "arbitration": {
        "escalate": ["DOI_CONFLICT", "AUTHOR_CONFLICT", "YEAR_CONFLICT",
                     "MAJOR_FIELD_CONFLICT", "RETRACTION_CONFLICT",
                     "MISSING_CRITICAL_FIELD", "AMBIGUOUS_TITLE_MATCH"],
    },
    "query": {
        "adaptation_markers": ["[mesh]", "[tiab]", "[au]", "title-abs-key", "ts=", "au=",
                               "ti=", "mesh:", "filter=", "in:title", "in:abstract",
                               "and ", " or ", "field:", "query.bibliographic", "&page=",
                               "&per-page=", "&filter=", "titles.abs", "abstract:", "title:"],
    },
    "date_range": None,
}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _now():
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha1_text(s):
    return hashlib.sha1((s or "").encode("utf-8", "replace")).hexdigest()


def _sha256_file(path, n=16):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    except Exception:
        return None
    return h.hexdigest()[:n]


def _compact_key(k):
    return re.sub(r"[\s_\-\.:/]+", "", str(k or "").casefold())


def _clean_str(x):
    if x is None:
        return ""
    if isinstance(x, (int, float)):
        if isinstance(x, float) and x.is_integer():
            return str(int(x))
        return str(x)
    if isinstance(x, str):
        return x
    if isinstance(x, list):
        return "; ".join(_clean_str(v) for v in x if v is not None)
    if isinstance(x, dict):
        for k in ("value", "text", "name", "title", "raw"):
            if k in x:
                return _clean_str(x[k])
        return json.dumps(x, ensure_ascii=False)
    return str(x)


def collapse_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def repair_text(s):
    """编码/HTML 修复。返回 (text, repairs[list of {action,before,after,unresolved?}])。"""
    if not isinstance(s, str):
        return s, []
    orig = s
    t = s
    reps = []
    if "&" in t and re.search(r"&(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);", t):
        t2 = html.unescape(t)
        if t2 != t:
            reps.append({"action": "html_unescape", "before": t[:90], "after": t2[:90]})
            t = t2
    if re.search(r"<[a-zA-Z/][^>]{0,60}>", t):
        t2 = collapse_ws(re.sub(r"<[^>]+>", " ", t))
        if t2 != t:
            reps.append({"action": "strip_html_tags", "before": t[:90], "after": t2[:90]})
            t = t2
    if MOJIBAKE_HINT.search(t):
        fixed = None
        for enc in ("cp1252", "latin-1"):
            try:
                cand = t.encode(enc).decode("utf-8")
            except Exception:
                continue
            if cand and cand != t and not MOJIBAKE_HINT.search(cand):
                fixed = cand
                break
        if fixed is not None:
            reps.append({"action": "mojibake_latin1_to_utf8", "before": t[:90], "after": fixed[:90]})
            t = fixed
    if "\ufffd" in t:
        reps.append({"action": "replacement_char_present", "before": t[:90], "after": t[:90],
                     "unresolved": True})
    t = unicodedata.normalize("NFC", t)
    t = collapse_ws(t)
    return t, reps


def _strip_accents(s):
    t = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in t if not unicodedata.combining(c))


_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
STOPWORDS = {"the", "a", "an", "of", "and", "in", "on", "for", "to", "with", "by", "is", "are",
             "from", "at", "as", "or", "be", "via", "using", "into", "de", "la", "el", "der",
             "die", "das", "le", "les", "et", "und"}


def norm_title(s):
    t = _strip_accents(s or "").casefold()
    t = _PUNCT_RE.sub(" ", t)
    return collapse_ws(t)


def title_tokens(s):
    return {w for w in norm_title(s).split() if w not in STOPWORDS and len(w) > 1}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def norm_doi(doi):
    d = (doi or "").strip().casefold()
    for p in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/",
              "doi.org/", "dx.doi.org/", "doi:", "doi "):
        if d.startswith(p):
            d = d[len(p):]
    return d.strip().strip(".")


def norm_arxiv(x):
    a = _clean_str(x).strip().casefold()
    for p in ("https://arxiv.org/abs/", "http://arxiv.org/abs/", "arxiv:", "arxiv "):
        if a.startswith(p):
            a = a[len(p):]
    a = a.strip()
    a = re.sub(r"v\d+$", "", a)
    return a


def norm_db_name(x):
    s = _clean_str(x).strip().casefold()
    if not s:
        return ""
    s2 = re.sub(r"[\s_\-]+", " ", s).strip()
    if s in DB_ALIASES:
        return DB_ALIASES[s]
    if s2 in DB_ALIASES:
        return DB_ALIASES[s2]
    if "europe" in s2 and "pmc" in s2:
        return "europepmc"
    if "pubmed" in s2 or "medline" in s2:
        return "pubmed"
    if "crossref" in s2 or "cross ref" in s2:
        return "crossref"
    if "openalex" in s2 or "open alex" in s2:
        return "openalex"
    if "semantic" in s2 and "scholar" in s2:
        return "semantic_scholar"
    return re.sub(r"\s+", "_", s2)


def norm_type(raw):
    if raw is None:
        return None
    s = _clean_str(raw).strip().casefold()
    if not s or s in PLACEHOLDERS:
        return None
    if s in TYPE_ALIASES:
        return TYPE_ALIASES[s]
    s2 = s.replace("_", " ").replace("-", " ")
    if s2 in TYPE_ALIASES:
        return TYPE_ALIASES[s2]
    for k, v in TYPE_ALIASES.items():
        if k in s2:
            return v
    return "other"


def parse_year(v):
    if v is None:
        return None, "missing"
    if isinstance(v, bool):
        return None, "unknown"
    if isinstance(v, (int, float)):
        y = int(v)
        if isinstance(v, float) and not float(v).is_integer():
            return None, "unknown"
        return (y, "present") if 1500 <= y <= 2050 else (None, "unknown")
    s = _clean_str(v).strip()
    if not s or s.casefold() in PLACEHOLDERS:
        return None, "unknown" if s else "unknown"
    m = YEAR_RE.search(s)
    if m:
        return int(m.group(1)), "present"
    return None, "unknown"


def parse_authors(v):
    """returns (list[str], state)"""
    if v is None:
        return [], "missing"
    out = []
    if isinstance(v, str):
        s = collapse_ws(v)
        if not s or s.casefold() in PLACEHOLDERS:
            return [], "unknown"
        parts = re.split(r"\s*(?:;|\band\b|&|\||、|；)\s*", s)
        out = [collapse_ws(p) for p in parts if collapse_ws(p)]
    elif isinstance(v, list):
        for a in v:
            if isinstance(a, dict):
                nm = collapse_ws(_clean_str(a.get("name") or a.get("full_name") or
                                             a.get("display_name") or ""))
                if not nm and (a.get("family") or a.get("given")):
                    fam = _clean_str(a.get("family") or a.get("last") or "")
                    giv = _clean_str(a.get("given") or a.get("first") or "")
                    nm = collapse_ws((fam + ", " + giv) if (fam and giv) else (fam or giv))
            else:
                nm = collapse_ws(_clean_str(a))
            if nm and nm.casefold() not in PLACEHOLDERS:
                out.append(nm)
    elif isinstance(v, dict):
        nm = collapse_ws(_clean_str(v.get("name") or v.get("family") or ""))
        if nm:
            out.append(nm)
    else:
        return [], "unknown"
    if not out:
        return [], "unknown"
    return out, "present"


def first_surname(authors):
    if isinstance(authors, str):
        authors = [authors]
    if not authors:
        return ""
    a = collapse_ws(_clean_str(authors[0]))
    if not a:
        return ""
    if "," in a:
        return norm_title(a.split(",", 1)[0]).replace(" ", "")
    parts = norm_title(a).split()
    return parts[-1] if parts else ""


def norm_venue(v):
    s = collapse_ws(_clean_str(v))
    return s


def norm_keywords(v):
    if v is None:
        return []
    if isinstance(v, str):
        s = collapse_ws(v)
        if not s or s.casefold() in PLACEHOLDERS:
            return []
        return [collapse_ws(x) for x in re.split(r"[;,；，]|\s\|\s", s) if collapse_ws(x)]
    if isinstance(v, list):
        return [collapse_ws(_clean_str(x)) for x in v if collapse_ws(_clean_str(x))]
    return [_clean_str(v)]


def canonical_field_value(field, raw, repairs_out=None, where=""):
    """把原始字段值规范化为 (value, state)。repairs_out 收集修复记录。"""
    def _rep(s):
        if isinstance(s, str) and repairs_out is not None:
            t, reps = repair_text(s)
            for r in reps:
                r = dict(r)
                r["where"] = where
                repairs_out.append(r)
            return t
        return s

    if field in ("title", "venue", "publisher", "language", "url", "abstract"):
        s = _rep(collapse_ws(_clean_str(raw))) if raw is not None else ""
        if raw is None:
            return None, "missing"
        if not s or s.casefold() in PLACEHOLDERS:
            return None, "unknown"
        if field == "title":
            s = re.sub(r"[.\s]+$", "", s)
        return s, "present"
    if field == "authors":
        if raw is None:
            return None, "missing"
        if isinstance(raw, list):
            cleaned = []
            for a in raw:
                if isinstance(a, dict):
                    fam = _rep(collapse_ws(_clean_str(a.get("family") or "")))
                    giv = _rep(collapse_ws(_clean_str(a.get("given") or "")))
                    nm = _rep(collapse_ws(_clean_str(a.get("name") or "")))
                    if fam and giv:
                        cleaned.append(f"{fam}, {giv}")
                    elif fam:
                        cleaned.append(fam)
                    elif nm:
                        cleaned.append(nm)
                else:
                    nm = _rep(collapse_ws(_clean_str(a)))
                    if nm and nm.casefold() not in PLACEHOLDERS:
                        cleaned.append(nm)
            if not cleaned:
                return None, "unknown"
            return cleaned, "present"
        lst, st = parse_authors(raw)
        lst = [_rep(x) for x in lst]
        if st != "present":
            return None, st
        return lst, "present"
    if field == "year":
        if raw is None:
            return None, "missing"
        y, st = parse_year(raw)
        return y, st
    if field == "doi":
        if raw is None:
            return None, "missing"
        d = norm_doi(_clean_str(raw))
        if not d or d.casefold() in PLACEHOLDERS:
            return None, "unknown"
        if not DOI_RE.match(d):
            return None, "unknown"
        return d, "present"
    if field == "pmid":
        if raw is None:
            return None, "missing"
        s = re.sub(r"^(pmid[:\s]*|pm\s*)", "", _clean_str(raw).strip(), flags=re.I)
        s = s.strip()
        if not s or s.casefold() in PLACEHOLDERS:
            return None, "unknown"
        m = re.search(r"\d{1,12}", s)
        return (m.group(0), "present") if m else (None, "unknown")
    if field == "pmcid":
        if raw is None:
            return None, "missing"
        s = _clean_str(raw).strip().upper()
        if not s or s.casefold() in PLACEHOLDERS:
            return None, "unknown"
        m = re.search(r"PMC\d+", s)
        return (m.group(0), "present") if m else (None, "unknown")
    if field == "arxiv_id":
        if raw is None:
            return None, "missing"
        a = norm_arxiv(raw)
        if not a or a.casefold() in PLACEHOLDERS:
            return None, "unknown"
        return (a, "present") if ARXIV_RE.match(a) else (None, "unknown")
    if field == "type":
        if raw is None:
            return None, "missing"
        ty = norm_type(raw)
        return (ty, "present") if ty else (None, "unknown")
    if field in ("volume", "issue"):
        if raw is None:
            return None, "missing"
        s = _rep(collapse_ws(_clean_str(raw)))
        if not s or s.casefold() in PLACEHOLDERS:
            return None, "unknown"
        return s, "present"
    if field == "pages":
        if raw is None:
            return None, "missing"
        s = _rep(collapse_ws(_clean_str(raw)))
        if not s or s.casefold() in PLACEHOLDERS:
            return None, "unknown"
        return s, "present"
    if field == "issn":
        if raw is None:
            return None, "missing"
        vals = raw if isinstance(raw, list) else [raw]
        out = []
        for v in vals:
            s = _clean_str(v).strip()
            m = re.search(r"\d{4}-\d{3}[\dXx]", s)
            if m:
                out.append(m.group(0).upper())
        if not out:
            return None, "unknown"
        return sorted(set(out)), "present"
    if field == "url":
        if raw is None:
            return None, "missing"
        s = _rep(_clean_str(raw).strip())
        if not s or s.casefold() in PLACEHOLDERS:
            return None, "unknown"
        if not re.match(r"^https?://", s, re.I):
            return None, "unknown"
        return s, "present"
    if field == "keywords":
        if raw is None:
            return None, "missing"
        kws = norm_keywords(raw)
        if not kws:
            return None, "unknown"
        return sorted({collapse_ws(x) for x in kws}), "present"
    # fallback
    if raw is None:
        return None, "missing"
    s = _rep(collapse_ws(_clean_str(raw)))
    return (s, "present") if s else (None, "unknown")


def _deep_find_key(d, key_norms):
    """在 dict 中按规范化键名（compact）查找第一个存在的键，返回 (orig_key, value) 或 (None, None)。"""
    if not isinstance(d, dict):
        return None, None
    for k, v in d.items():
        if _compact_key(k) in key_norms:
            return k, v
    return None, None


# ---------------------------------------------------------------------------
# 字段别名词典索引
# ---------------------------------------------------------------------------
def _build_field_index():
    idx = {}
    for canon, aliases in FIELD_ALIASES.items():
        for a in aliases:
            idx[_compact_key(a)] = (canon, a)
    return idx


FIELD_INDEX = _build_field_index()
EXCLUDE_HINT_SET = {_compact_key(x) for x in EXCLUDE_CONTAINER_HINTS}
RECORD_CONTAINER_SET = {_compact_key(x) for x in RECORD_CONTAINER_KEYS}
QUERY_CONTAINER_SET = {_compact_key(x) for x in QUERY_CONTAINER_KEYS}
REF_CONTAINER_SET = {_compact_key(x) for x in REF_CONTAINER_KEYS}
INCR_CONTAINER_SET = {_compact_key(x) for x in INCR_CONTAINER_KEYS}
ITER_CONTAINER_SET = {_compact_key(x) for x in ITER_CONTAINER_KEYS}
EXPECTED_DB_SET = {_compact_key(x) for x in EXPECTED_DB_KEYS}
DATE_RANGE_SET = {_compact_key(x) for x in DATE_RANGE_KEYS}
QUERY_TEXT_SET = {_compact_key(x) for x in QUERY_TEXT_KEYS}
QUERY_ID_SET = {_compact_key(x) for x in QUERY_ID_KEYS}
DB_FIELD_SET = {_compact_key(x) for x in DB_FIELD_KEYS}
RECORD_ID_SET = {_compact_key(x) for x in RECORD_ID_KEYS}
STATUS_KEY_SET = {_compact_key(x) for x in STATUS_KEYS}
ERROR_KEY_SET = {_compact_key(x) for x in ERROR_KEYS}
TITLE_KEY_SET = {_compact_key(x) for x in TITLE_KEYS}
DB_BLOCK_CONTAINERS = {_compact_key(x) for x in (
    "databases", "dbs", "database_responses", "db_results", "dbresults", "sources",
    "responses", "search_results", "search_snapshots", "snapshots", "providers", "indexes",
    "database_records", "db_snapshots", "source_results", "search_providers")}
GENERIC_NEST_KEYS = {_compact_key(x) for x in (
    "response", "response_body", "body", "payload", "message", "result", "results", "data",
    "records", "hits", "items", "documents", "entries", "works", "list", "content",
    "records_list", "record_list", "search_results", "docs", "items_list")}
QUESTION_KEYS = {"question", "researchquestion", "research_question", "topic", "userquery",
                 "user_query", "basequery", "base_query", "originalquery", "original_query",
                 "query", "task", "taskdescription", "task_description", "objective"}


def _find_canon_key(d, canon):
    """返回 (orig_key, raw_value)；按 FIELD_ALIASES 中该 canon 的别名顺序取第一个命中的键。"""
    if not isinstance(d, dict):
        return None, None
    for alias in FIELD_ALIASES.get(canon, []):
        for k, v in d.items():
            if _compact_key(k) == _compact_key(alias):
                return k, v
    return None, None


def looks_like_record(obj):
    if not isinstance(obj, dict):
        return False
    hits = 0
    has_id = False
    for k in obj.keys():
        c = FIELD_INDEX.get(_compact_key(k))
        if c:
            hits += 1
            if c[0] in ("title", "doi"):
                has_id = True
    if not has_id:
        return False
    # 至少有 title 或 doi + 另一规范字段，或 title 单独存在且值非空
    has_title = False
    for k, v in obj.items():
        if _compact_key(k) in TITLE_KEY_SET and _clean_str(v).strip():
            has_title = True
    if has_title and hits >= 1:
        # 排除像查询对象/配置对象：若含 query 文本键且没有任何其他书目字段，则不算记录
        if len(obj) <= 3 and any(_compact_key(k) in QUERY_TEXT_SET for k in obj) and hits == 1:
            return False
        return True
    return has_id and hits >= 2


def _path_get(case, path):
    """按点/下标路径取值（用于自检 provenance path 可解析）。"""
    cur = case
    if not path:
        return case
    for tok in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        if tok.startswith("["):
            i = int(tok[1:-1])
            if not isinstance(cur, list) or i >= len(cur):
                return None
            cur = cur[i]
        else:
            if not isinstance(cur, dict) or tok not in cur:
                return None
            cur = cur[tok]
    return cur


def _child_path(path, key):
    return (path + "." + str(key)) if path else str(key)


def _idx_path(path, i):
    return f"{path}[{i}]"


def _extract_query_text(val):
    if isinstance(val, str):
        return collapse_ws(val)
    if isinstance(val, dict):
        parts = []
        for k in ("query", "text", "string", "expression", "value", "term", "terms", "q"):
            if k in val and not isinstance(val[k], (dict, list)):
                parts.append(collapse_ws(_clean_str(val[k])))
        for k, v in val.items():
            if isinstance(v, (dict, list)) and k not in ("results", "records", "hits", "response"):
                parts.append(f"{k}={json.dumps(v, ensure_ascii=False, sort_keys=True)}")
        if parts:
            return collapse_ws(" ".join(p for p in parts if p))
    return collapse_ws(_clean_str(val))


class Discovery:
    def __init__(self, case, input_dir=None):
        self.case = case if isinstance(case, dict) else {}
        self.input_dir = input_dir
        self.records = []            # main candidate records
        self.queries = []            # query log entries
        self.db_blocks = {}          # db -> raw block info
        self.db_status = {}          # db -> {raw_status, http_status, error, total, returned, has_more, path}
        self.reference_sets = []     # [{name, path, records:[{raw, path}]}]
        self.incremental_states = [] # [{name, path, records:[raw...]}]
        self.iterations = []         # [{name, path, raw}]
        self.expected_dbs = []
        self.date_range = None
        self.base_query = ""
        self.consumed_paths = set()
        self.seen_record_paths = set()
        self.seen_record_keys = set()
        self.notes = []

    # ---- record / query 收集 ------------------------------------------------
    def _rec_id(self, raw, db, seq):
        for k, v in raw.items():
            if _compact_key(k) in RECORD_ID_SET and _clean_str(v).strip() and not isinstance(v, (dict, list)):
                rid = _clean_str(v).strip()
                if rid:
                    return rid
        return f"r{seq}"

    def _add_record(self, raw, db, path, query_id=None, attribution=None):
        if path in self.seen_record_paths:
            return None
        db = norm_db_name(db) or "unknown_db"
        # 同一库内相同 id 且内容完全一致的重复对象只保留第一个
        seq = sum(1 for r in self.records if r["db"] == db) + 1
        rid = self._rec_id(raw, db, seq)
        key = f"{db}::{rid}"
        if key in self.seen_record_keys:
            self.notes.append({"type": "duplicate_input_id", "db": db, "record_id": rid, "path": path,
                                "note": "同库内相同记录 id 的重复对象，保留首次出现"})
            self.seen_record_paths.add(path)
            return None
        self.seen_record_paths.add(path)
        self.seen_record_keys.add(key)
        rec = {"key": key, "db": db, "record_id": rid, "raw": raw, "path": path,
               "query_ids": [query_id] if query_id else [], "attribution": attribution or "",
               "order": len(self.records)}
        self.records.append(rec)
        return rec

    def _add_query(self, raw_entry, db, path, query_id=None, text=None):
        db = norm_db_name(db) or "unknown_db"
        qid = query_id
        if not qid:
            for k, v in raw_entry.items():
                if _compact_key(k) in QUERY_ID_SET and not isinstance(v, (dict, list)) and _clean_str(v).strip():
                    qid = _clean_str(v).strip()
                    break
        if not qid:
            n = sum(1 for q in self.queries if q["db"] == db) + 1
            qid = f"Q{len(self.queries) + 1:02d}"
        # 与已有同名 query 合并（同一 query 在 db 块和列表里重复声明时）
        for q in self.queries:
            if q["db"] == db and q["query_id"] == qid:
                if text and not q.get("text"):
                    q["text"] = text
                if path not in q["paths"]:
                    q["paths"].append(path)
                return q
        q = {"query_id": qid, "db": db, "text": text or "", "path": path, "paths": [path],
             "raw": raw_entry if isinstance(raw_entry, dict) else {"query": raw_entry},
             "adapted_declared": None, "status": None, "returned_n": None}
        if isinstance(raw_entry, dict):
            for k, v in raw_entry.items():
                ck = _compact_key(k)
                if ck in ("adapted", "isadapted", "localized", "is_localized"):
                    q["adapted_declared"] = bool(v)
                if ck in STATUS_KEY_SET and not isinstance(v, (dict, list)):
                    q["status"] = _clean_str(v)
                if ck in ("returned", "returnedn", "returned_count", "total", "total_results",
                          "totalhits", "n_results", "count"):
                    try:
                        q["returned_n"] = int(v)
                    except Exception:
                        pass
        self.queries.append(q)
        return q

    def _scan_query_container(self, container, db, path):
        if isinstance(container, dict):
            # dict of query_id -> query obj/str
            for qid, qv in container.items():
                p = _child_path(path, qid)
                if isinstance(qv, str) or isinstance(qv, (int, float)):
                    self._add_query({"query": _clean_str(qv)}, db, p, query_id=str(qid))
                elif isinstance(qv, dict):
                    if looks_like_record(qv):
                        continue
                    q = self._add_query(qv, db, p, query_id=str(qid),
                                        text=self._query_text_from(qv))
                    self._scan_query_body(qv, db, p, q)
                elif isinstance(qv, list):
                    self._scan_query_container(qv, db, p)
            return
        if isinstance(container, list):
            for i, qv in enumerate(container):
                p = _idx_path(path, i)
                if isinstance(qv, str):
                    self._add_query({"query": qv}, db, p)
                elif isinstance(qv, dict):
                    if looks_like_record(qv) and not any(_compact_key(k) in QUERY_TEXT_SET for k in qv):
                        continue
                    q = self._add_query(qv, db, p, text=self._query_text_from(qv))
                    self._scan_query_body(qv, db, p, q)
                elif isinstance(qv, list):
                    self._scan_query_container(qv, db, p)

    def _query_text_from(self, qv):
        if not isinstance(qv, dict):
            return _extract_query_text(qv)
        for k, v in qv.items():
            if _compact_key(k) in QUERY_TEXT_SET:
                return _extract_query_text(v)
        for k in ("query", "query_string", "q", "search", "text"):
            if k in qv:
                return _extract_query_text(qv[k])
        return ""

    def _scan_query_body(self, qv, db, path, q):
        """query 对象内嵌的 results/records/hits：收集为记录并关联 query_id。"""
        if not isinstance(qv, dict):
            return
        for k, v in qv.items():
            ck = _compact_key(k)
            if ck in RECORD_CONTAINER_SET or ck in GENERIC_NEST_KEYS:
                if isinstance(v, list):
                    self.consumed_paths.add(_child_path(path, k))
                    for i, item in enumerate(v):
                        ip = _idx_path(_child_path(path, k), i)
                        if looks_like_record(item):
                            self._add_record(item, db, ip, query_id=q["query_id"],
                                             attribution="query_results")
                        elif isinstance(item, dict):
                            self._walk_records(item, ip, db, excluded=False, query_id=q["query_id"])
                elif isinstance(v, dict):
                    self.consumed_paths.add(_child_path(path, k))
                    self._walk_records(v, _child_path(path, k), db, excluded=False, query_id=q["query_id"])

    def _status_from_block(self, block, db, path):
        info = {"db": db, "path": path, "raw_status": None, "http_status": None,
                "error": None, "retry_after": None, "total": None, "returned": None,
                "has_more": False, "partial_declared": False, "declared_schema_error": False}
        if not isinstance(block, dict):
            return info
        for k, v in block.items():
            ck = _compact_key(k)
            if ck in STATUS_KEY_SET and not isinstance(v, (dict, list)):
                s = _clean_str(v).strip()
                if ck in ("httpstatus", "http_status", "code") and re.match(r"^\d{3}$", s):
                    try:
                        info["http_status"] = int(s)
                    except Exception:
                        pass
                elif info["raw_status"] is None:
                    info["raw_status"] = s
            if ck in ERROR_KEY_SET and not isinstance(v, (dict, list)) and _clean_str(v).strip():
                err = collapse_ws(_clean_str(v))
                if err.casefold() not in ("none", "null", "ok", "0", "false"):
                    info["error"] = (info["error"] + "; " + err) if info["error"] else err
            if ck == "retryafter" or ck == "retry_after":
                info["retry_after"] = _clean_str(v)
            if ck in ("total", "totalresults", "total_results", "totalhits", "total_hits",
                      "totalcount", "total_count", "hitcount", "hit_count", "count"):
                try:
                    info["total"] = int(v)
                except Exception:
                    pass
            if ck in ("hasmore", "has_more", "truncated", "is_truncated", "incomplete"):
                if v is True or _clean_str(v).casefold() in ("true", "1", "yes"):
                    info["has_more"] = True
            if ck in ("nextcursor", "next_cursor", "nextpage", "next_page", "nextpagetoken",
                      "next_page_token", "next") and v not in (None, "", False):
                info["has_more"] = True
            if ck in ("schemaname", "schema", "api_version", "apiversion"):
                info["schema_seen"] = _clean_str(v)
            if ck in ("fieldsreceived", "fields_received", "schemafields", "schema_fields") and isinstance(v, list):
                info["fields_seen"] = v
        if info["raw_status"]:
            ls = info["raw_status"].casefold()
            if ls in ("field_changed", "field-changed", "schema_changed", "schema-mismatch",
                      "unknown_fields", "invalid_fields", "fields_missing", "parse_error"):
                info["declared_schema_error"] = True
        return info

    def process_db_block(self, db, block, path):
        db = norm_db_name(db)
        if not db:
            return
        info = self._status_from_block(block, db, path)
        if isinstance(block, list):
            # 列表块：元素可能是记录、query 或子状态
            if block and all(isinstance(x, str) for x in block):
                self.expected_dbs.extend(norm_db_name(x) for x in block)
                return
            container_path = path
            self.consumed_paths.add(container_path)
            for i, item in enumerate(block):
                ip = _idx_path(path, i)
                if looks_like_record(item):
                    self._add_record(item, db, ip)
                elif isinstance(item, dict) and any(_compact_key(k) in QUERY_TEXT_SET for k in item):
                    q = self._add_query(item, db, ip, text=self._query_text_from(item))
                    self._scan_query_body(item, db, ip, q)
                elif isinstance(item, dict):
                    self.process_db_block(db, item, ip)
            self.db_status[db] = self._merge_status(self.db_status.get(db), info)
            return
        if not isinstance(block, dict):
            return
        self.consumed_paths.add(path)
        # 回填 returned / total
        rec_count_before = sum(1 for r in self.records if r["db"] == db)
        status_from_block = self._status_from_block(block, db, path)
        for k, v in block.items():
            ck = _compact_key(k)
            p = _child_path(path, k)
            if ck in QUERY_CONTAINER_SET:
                self._scan_query_container(v, db, p)
            elif ck in RECORD_CONTAINER_SET:
                self._scan_records_container(v, db, p)
            elif ck in ("status", "health", "meta", "metadata", "pagination", "page_info",
                        "response_meta", "response_metadata") and isinstance(v, dict):
                sub = self._status_from_block(v, db, p)
                info = self._merge_status(info, sub)
            elif isinstance(v, dict) and ck in GENERIC_NEST_KEYS:
                # Crossref 风格 message.items / response.records 等
                self._scan_nested_records(v, db, p)
            elif isinstance(v, dict) and _compact_key(k) == "message":
                self._scan_nested_records(v, db, p)
        rec_count_after = sum(1 for r in self.records if r["db"] == db)
        info["returned"] = rec_count_after - rec_count_before if info.get("returned") is None else info["returned"]
        merged = self._merge_status(self.db_status.get(db), info)
        merged["returned"] = max(merged.get("returned") or 0, rec_count_after - 0 if not merged.get("returned") else merged.get("returned"))
        # 记录 db 块内查询的返回数
        qn = sum(1 for q in self.queries if q["db"] == db)
        merged["queries"] = qn
        self.db_status[db] = merged
        self.db_blocks.setdefault(db, []).append(path)

    def _merge_status(self, old, new):
        if not old:
            return dict(new)
        out = dict(old)
        for k in ("raw_status", "http_status", "error", "retry_after", "total", "schema_seen"):
            if out.get(k) in (None, "") and new.get(k) not in (None, ""):
                out[k] = new.get(k)
        out["has_more"] = bool(old.get("has_more") or new.get("has_more"))
        out["partial_declared"] = bool(old.get("partial_declared") or new.get("partial_declared"))
        out["declared_schema_error"] = bool(old.get("declared_schema_error") or new.get("declared_schema_error"))
        if new.get("error") and new["error"] not in (out.get("error") or ""):
            out["error"] = ((out.get("error") or "") + "; " + new["error"]).strip("; ")
        if new.get("returned") is not None:
            out["returned"] = max(out.get("returned") or 0, new["returned"])
        if new.get("path") and not out.get("path"):
            out["path"] = new["path"]
        return out

    def _scan_records_container(self, v, db, path):
        if isinstance(v, list):
            self.consumed_paths.add(path)
            for i, item in enumerate(v):
                ip = _idx_path(path, i)
                if looks_like_record(item):
                    self._add_record(item, db, ip)
                elif isinstance(item, dict):
                    self._walk_records(item, ip, db, excluded=False)
        elif isinstance(v, dict):
            self.consumed_paths.add(path)
            self._walk_records(v, path, db, excluded=False)

    def _scan_nested_records(self, v, db, path):
        """在 response/message/data 等嵌套容器内寻找记录列表。"""
        if isinstance(v, list):
            self.consumed_paths.add(path)
            for i, item in enumerate(v):
                ip = _idx_path(path, i)
                if looks_like_record(item):
                    self._add_record(item, db, ip)
                elif isinstance(item, dict):
                    self._walk_records(item, ip, db, excluded=False)
            return
        if isinstance(v, dict):
            self.consumed_paths.add(path)
            for k, vv in v.items():
                p = _child_path(path, k)
                ck = _compact_key(k)
                if isinstance(vv, (list, dict)) and (ck in RECORD_CONTAINER_SET or ck in GENERIC_NEST_KEYS):
                    self._scan_nested_records(vv, db, p)
                elif isinstance(vv, dict):
                    self._scan_nested_records(vv, db, p) if any(
                        _compact_key(x) in RECORD_CONTAINER_SET | GENERIC_NEST_KEYS for x in vv) else None
            return

    # ---- 通用 walker（只收集未消费的记录/查询） -----------------------------
    def _walk_records(self, obj, path, db_hint=None, excluded=False, query_id=None):
        if isinstance(obj, list):
            for i, item in enumerate(obj):
                ip = _idx_path(path, i)
                if ip in self.consumed_paths:
                    continue
                self._walk_records(item, ip, db_hint, excluded, query_id)
            return
        if not isinstance(obj, dict):
            return
        if path in self.seen_record_paths:
            return
        # 显式 db
        db = db_hint
        for k, v in obj.items():
            if _compact_key(k) in DB_FIELD_SET and isinstance(v, (str, int)):
                nd = norm_db_name(v)
                if nd:
                    db = nd
                    break
        if looks_like_record(obj) and not excluded:
            if db and not query_id and any(q["db"] == db for q in self.queries):
                qs = [q["query_id"] for q in self.queries if q["db"] == db]
                attr = "db_level_single_query" if len(qs) == 1 else "db_level_shared_inferred"
            else:
                qs = [query_id] if query_id else []
                attr = "query_results" if query_id else ""
            self._add_record(obj, db or "unknown_db", path,
                             query_id=(qs[0] if qs else None), attribution=attr)
            if len(qs) > 1:
                self.records[-1]["query_ids"] = qs
            return
        for k, v in obj.items():
            ck = _compact_key(k)
            p = _child_path(path, k)
            if p in self.consumed_paths:
                continue
            kl = str(k).casefold()
            child_excl = excluded or (ck in EXCLUDE_HINT_SET) or (ck in REF_CONTAINER_SET) or \
                (ck in INCR_CONTAINER_SET) or (ck in ITER_CONTAINER_SET) or any(
                    h in kl for h in ("reference", "gold", "previous", "prev_", "prior_",
                                      "baseline", "incremental", "import_state", "history"))
            child_db = db_hint
            if isinstance(v, dict) and db_hint is None and norm_db_name(k) and (
                    ck not in GENERIC_NEST_KEYS and ck not in QUERY_CONTAINER_SET
                    and ck not in RECORD_CONTAINER_SET):
                # 仅当 key 本身就是已知库名（如 "crossref": {...}）才视为 db 提示
                if k.casefold() in DB_ALIASES or k.casefold().replace("_", " ") in DB_ALIASES:
                    child_db = norm_db_name(k)
            if isinstance(v, (dict, list)):
                self._walk_records(v, p, child_db, child_excl, query_id)

    # ---- 主要发现流程 -------------------------------------------------------
    def run(self):
        case = self.case
        if not isinstance(case, dict):
            self.notes.append({"type": "case_not_dict", "note": "case.json 顶层不是对象"})
            return self
        # base query / question（优先显式 base_query/query/original_query，其次研究问题）
        for pref in ("basequery", "base_query", "originalquery", "original_query",
                     "userquery", "user_query", "query"):
            for k, v in case.items():
                if _compact_key(k) == _compact_key(pref) and isinstance(v, str) and v.strip():
                    self.base_query = collapse_ws(v)
                    break
            if self.base_query:
                break
        if not self.base_query:
            for k, v in case.items():
                if _compact_key(k) in QUESTION_KEYS and isinstance(v, str) and 3 <= len(v.strip()) <= 600:
                    self.base_query = collapse_ws(v)
                    break
        # date range
        for k, v in case.items():
            if _compact_key(k) in DATE_RANGE_SET:
                self.date_range = _parse_date_range(v)
                break
        if not self.date_range and isinstance(case.get("scope"), dict):
            dr = _parse_date_range(case["scope"])
            if dr:
                self.date_range = dr
        # expected dbs
        for k, v in case.items():
            if _compact_key(k) in EXPECTED_DB_SET:
                if isinstance(v, list):
                    for x in v:
                        if isinstance(x, str):
                            self.expected_dbs.append(norm_db_name(x))
                        elif isinstance(x, dict):
                            nm = x.get("name") or x.get("db") or x.get("database")
                            if nm:
                                self.expected_dbs.append(norm_db_name(nm))
                elif isinstance(v, dict):
                    for x in v.keys():
                        self.expected_dbs.append(norm_db_name(x))
                elif isinstance(v, str):
                    self.expected_dbs.append(norm_db_name(v))
        # 1) databases / sources 块
        for k, v in case.items():
            ck = _compact_key(k)
            if ck in DB_BLOCK_CONTAINERS:
                p = _child_path("", k)
                if isinstance(v, dict):
                    # 判断是 db 名映射还是单个 db 块
                    if any(_compact_key(x) in (RECORD_CONTAINER_SET | QUERY_CONTAINER_SET | {"status", "error", "records"})
                           for x in v.keys()):
                        # 单块：名字取 k
                        self.process_db_block(k, v, p)
                    else:
                        self.consumed_paths.add(p)
                        for dname, block in v.items():
                            dp = _child_path(p, dname)
                            if isinstance(block, (dict, list)):
                                self.process_db_block(dname, block, dp)
                            elif isinstance(block, str):
                                # 文件路径/名称描述，跳过
                                self.notes.append({"type": "db_block_not_inline", "db": dname,
                                                    "path": dp, "value": block[:120]})
                elif isinstance(v, list):
                    self.consumed_paths.add(p)
                    for i, block in enumerate(v):
                        bp = _idx_path(p, i)
                        if isinstance(block, str):
                            self.expected_dbs.append(norm_db_name(block))
                        elif isinstance(block, dict):
                            nm = None
                            for kk in ("name", "db", "source", "database", "provider", "id"):
                                if kk in block and isinstance(block[kk], str):
                                    nm = block[kk]
                                    break
                            if nm:
                                self.process_db_block(nm, block, bp)
                            elif looks_like_record(block):
                                d = "unknown_db"
                                for kk, vv in block.items():
                                    if _compact_key(kk) in DB_FIELD_SET:
                                        d = norm_db_name(vv)
                                self._add_record(block, d, bp)
                            else:
                                self._walk_records(block, bp, None, False, None)
        # 2) 顶层 query 容器
        for k, v in case.items():
            ck = _compact_key(k)
            if ck in QUERY_CONTAINER_SET and not isinstance(v, str):
                p = _child_path("", k)
                # 若每项带 db 字段，按项归库
                if isinstance(v, list):
                    for i, item in enumerate(v):
                        ip = _idx_path(p, i)
                        if ip in self.consumed_paths:
                            continue
                        if isinstance(item, dict):
                            d = None
                            for kk, vv in item.items():
                                if _compact_key(kk) in DB_FIELD_SET and isinstance(vv, str):
                                    d = norm_db_name(vv)
                                    break
                            if d:
                                q = self._add_query(item, d, ip, text=self._query_text_from(item))
                                self._scan_query_body(item, d, ip, q)
                            else:
                                self._scan_query_container([item], "", ip)
                else:
                    self._scan_query_container(v, "", p)
        # 3) 顶层 records 容器（可能无 db 字段）
        for k, v in case.items():
            ck = _compact_key(k)
            if ck in RECORD_CONTAINER_SET and isinstance(v, (list, dict)):
                p = _child_path("", k)
                if p in self.consumed_paths:
                    continue
                if isinstance(v, dict) and not looks_like_record(v) and any(_compact_key(x) in DB_BLOCK_CONTAINERS for x in v.keys()):
                    # 该 dict 其实是「库 → 库块」映射：逐库递归走记录发现，避免丢库归属
                    for dname, dblock in v.items():
                        nm = norm_db_name(dname)
                        dp = _child_path(p, dname)
                        if nm:
                            self.process_db_block(nm, dblock, dp)
                        else:
                            self._walk_records(dblock, dp, None, False, None)
                    self.consumed_paths.add(p)
                    continue
                self.consumed_paths.add(p)
                if isinstance(v, list):
                    for i, item in enumerate(v):
                        ip = _idx_path(p, i)
                        if looks_like_record(item):
                            d = None
                            for kk, vv in item.items():
                                if _compact_key(kk) in DB_FIELD_SET:
                                    d = norm_db_name(vv)
                                    break
                            self._walk_records(item, ip, d, False, None)
                        elif isinstance(item, dict):
                            self._walk_records(item, ip, None, False, None)
                else:
                    self._walk_records(v, p, None, False, None)
        # 4) 全局 walker 收集其它位置（排除参考集/增量/历史容器）
        self._walk_records(case, "", None, False, None)
        # 5) 参考集
        self._collect_reference_sets(case, "", False)
        # 6) 增量状态
        self._collect_incremental(case, "", False)
        # 7) 迭代
        self._collect_iterations(case, "", False)
        # 8) 补齐 db 状态（有记录/查询但无块）；仅声明 required 却完全无响应块的库不补状态，
        #    交由健康检查记为 failed + expected_db_missing 缺口
        for db in sorted({r["db"] for r in self.records} | {q["db"] for q in self.queries}):
            if db not in self.db_status:
                n_ret = sum(1 for r in self.records if r["db"] == db)
                self.db_status[db] = {"db": db, "path": None, "raw_status": None, "http_status": None,
                                      "error": None, "retry_after": None, "total": None,
                                      "returned": n_ret, "has_more": False, "partial_declared": False,
                                      "declared_schema_error": False}
        # 每库记录回填返回数
        for db, st in self.db_status.items():
            n_ret = sum(1 for r in self.records if r["db"] == db)
            if st.get("returned") is None:
                st["returned"] = n_ret
            st["queries"] = sum(1 for q in self.queries if q["db"] == db)
        self.expected_dbs = sorted({d for d in self.expected_dbs if d})
        return self

    def _collect_reference_sets(self, obj, path, inside):
        if isinstance(obj, dict):
            for k, v in obj.items():
                ck = _compact_key(k)
                kl = str(k).casefold()
                p = _child_path(path, k)
                is_ref = ck in REF_CONTAINER_SET or any(
                    h in kl for h in ("reference_set", "gold_set", "reference_graph",
                                      "gold_records", "expected_records", "reference_records"))
                if ck in INCR_CONTAINER_SET or ck in ITER_CONTAINER_SET:
                    continue
                if is_ref and isinstance(v, (dict, list)):
                    self._add_reference_container(v, p)
                elif isinstance(v, (dict, list)):
                    self._collect_reference_sets(v, p, inside)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                if isinstance(item, (dict, list)):
                    self._collect_reference_sets(item, _idx_path(path, i), inside)

    def _add_reference_container(self, v, path):
        recs = []
        if isinstance(v, list):
            for i, item in enumerate(v):
                ip = _idx_path(path, i)
                if isinstance(item, dict) and looks_like_record(item):
                    recs.append({"raw": item, "path": ip})
                elif isinstance(item, dict):
                    # 可能嵌套 nodes/records
                    for kk, vv in item.items():
                        if isinstance(vv, list):
                            for j, y in enumerate(vv):
                                if isinstance(y, dict) and looks_like_record(y):
                                    recs.append({"raw": y, "path": f"{ip}.{kk}[{j}]"})
        elif isinstance(v, dict):
            if looks_like_record(v):
                recs.append({"raw": v, "path": path})
            else:
                for k, vv in v.items():
                    p2 = _child_path(path, k)
                    if isinstance(vv, dict) and looks_like_record(vv):
                        recs.append({"raw": vv, "path": p2})
                    elif isinstance(vv, list):
                        for i, item in enumerate(vv):
                            if isinstance(item, dict) and looks_like_record(item):
                                recs.append({"raw": item, "path": _idx_path(p2, i)})
                    elif isinstance(vv, dict):
                        for kk, vvv in vv.items():
                            if isinstance(vvv, dict) and looks_like_record(vvv):
                                recs.append({"raw": vvv, "path": _child_path(p2, kk)})
                            elif isinstance(vvv, list):
                                for i, item in enumerate(vvv):
                                    if isinstance(item, dict) and looks_like_record(item):
                                        recs.append({"raw": item, "path": _idx_path(_child_path(p2, kk), i)})
        if recs:
            # 去重（按路径）
            seen, uniq = set(), []
            for r in recs:
                if r["path"] not in seen:
                    seen.add(r["path"])
                    uniq.append(r)
            self.reference_sets.append({"name": path, "path": path, "records": uniq})

    def _collect_incremental(self, obj, path, inside):
        if not isinstance(obj, (dict, list)):
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                ck = _compact_key(k)
                kl = str(k).casefold()
                p = _child_path(path, k)
                if ck in REF_CONTAINER_SET:
                    continue
                if ck in INCR_CONTAINER_SET or any(h in kl for h in ("incremental_", "import_state", "prev_snapshot", "previous_snapshot", "snapshot_history", "state_history")):
                    self._parse_incremental_container(v, p)
                else:
                    self._collect_incremental(v, p, inside)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                self._collect_incremental(item, _idx_path(path, i), inside)

    def _records_in(self, v, path):
        out = []
        if isinstance(v, list):
            for i, item in enumerate(v):
                if isinstance(item, dict) and looks_like_record(item):
                    out.append({"raw": item, "path": _idx_path(path, i)})
        elif isinstance(v, dict):
            if looks_like_record(v):
                out.append({"raw": v, "path": path})
            else:
                for k, vv in v.items():
                    if isinstance(vv, list):
                        out.extend(self._records_in(vv, _child_path(path, k)))
                    elif isinstance(vv, dict) and looks_like_record(vv):
                        out.append({"raw": vv, "path": _child_path(path, k)})
        return out

    def _parse_incremental_container(self, v, path):
        if isinstance(v, list):
            # 情况 A：状态列表 [{name/round, records:[...]}]；情况 B：直接记录列表
            if v and all(isinstance(x, dict) and not looks_like_record(x) and
                         any(isinstance(vv, list) and any(looks_like_record(y) for y in vv)
                             for vv in x.values()) for x in v[:5]):
                for i, st in enumerate(v):
                    sp = _idx_path(path, i)
                    nm = None
                    for kk in ("name", "state", "round", "label", "snapshot", "stage", "id"):
                        if kk in st and not isinstance(st[kk], (dict, list)):
                            nm = _clean_str(st[kk])
                            break
                    recs = []
                    for kk, vv in st.items():
                        if isinstance(vv, list):
                            recs.extend(self._records_in(vv, _child_path(sp, kk)))
                    self.incremental_states.append({"name": nm or f"state_{i+1}", "path": sp,
                                                    "records": [r["raw"] for r in recs],
                                                    "record_paths": [r["path"] for r in recs]})
            else:
                recs = self._records_in(v, path)
                if recs:
                    self.incremental_states.append({"name": os.path.basename(path) or "previous",
                                                    "path": path,
                                                    "records": [r["raw"] for r in recs],
                                                    "record_paths": [r["path"] for r in recs]})
        elif isinstance(v, dict):
            # 字典映射：state_name -> records / block
            if looks_like_record(v):
                self.incremental_states.append({"name": os.path.basename(path) or "previous",
                                                "path": path, "records": [v], "record_paths": [path]})
                return
            # {"previous": [...], "current": [...]} 等
            treated = False
            for k, vv in v.items():
                ck = _compact_key(k)
                p = _child_path(path, k)
                if ck in ("records", "record_list", "items", "list") and isinstance(vv, list):
                    recs = self._records_in(vv, p)
                    if recs:
                        self.incremental_states.append({"name": os.path.basename(path) or "previous",
                                                        "path": path,
                                                        "records": [r["raw"] for r in recs],
                                                        "record_paths": [r["path"] for r in recs]})
                    treated = True
                elif isinstance(vv, (list, dict)):
                    sub = self._records_in(vv, p)
                    if sub and not any(isinstance(x, dict) and looks_like_record(x) for x in (vv if isinstance(vv, list) else [])):
                        # 主要是记录列表
                        self.incremental_states.append({"name": _clean_str(k), "path": p,
                                                        "records": [r["raw"] for r in sub],
                                                        "record_paths": [r["path"] for r in sub]})
                        treated = True
                    elif sub:
                        self.incremental_states.append({"name": _clean_str(k), "path": p,
                                                        "records": [r["raw"] for r in sub],
                                                        "record_paths": [r["path"] for r in sub]})
                        treated = True
            if not treated:
                recs = self._records_in(v, path)
                if recs:
                    self.incremental_states.append({"name": os.path.basename(path) or "previous",
                                                    "path": path,
                                                    "records": [r["raw"] for r in recs],
                                                    "record_paths": [r["path"] for r in recs]})

    def _collect_iterations(self, obj, path, inside):
        if isinstance(obj, dict):
            for k, v in obj.items():
                ck = _compact_key(k)
                kl = str(k).casefold()
                p = _child_path(path, k)
                if ck in REF_CONTAINER_SET:
                    continue
                if ck in ITER_CONTAINER_SET or any(h in kl for h in ("iteration", "rounds", "search_cycle")):
                    if isinstance(v, list):
                        for i, rd in enumerate(v):
                            ip = _idx_path(p, i)
                            self.iterations.append({"name": f"round_{i+1}", "path": ip, "raw": rd})
                    elif isinstance(v, dict):
                        self.iterations.append({"name": "iterations", "path": p, "raw": v})
                else:
                    self._collect_iterations(v, p, inside)
        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                self._collect_iterations(item, _idx_path(path, i), inside)


def _parse_date_range(v):
    """解析时间范围，返回 {"year_min":int|None,"year_max":int|None,"raw":...} 或 None。"""
    if v is None:
        return None
    ymin = ymax = None
    if isinstance(v, dict):
        for k, vv in v.items():
            ck = _compact_key(k)
            y = None
            try:
                y = int(re.search(r"\d{4}", _clean_str(vv)).group(0))
            except Exception:
                y = None
            if y is None:
                continue
            if ck in ("yearmin", "min", "from", "fromyear", "start", "startyear", "lower"):
                ymin = y
            elif ck in ("yearmax", "max", "to", "toyear", "end", "endyear", "upper"):
                ymax = y
        if ymin is None and ymax is None:
            return None
        return {"year_min": ymin, "year_max": ymax, "raw": v}
    years = [int(m) for m in re.findall(r"\b(1[5-9]\d{2}|20[0-4]\d)\b", _clean_str(v))]
    if not years:
        return None
    ymin, ymax = min(years), max(years)
    return {"year_min": ymin, "year_max": ymax, "raw": v}


# ---------------------------------------------------------------------------
# 归一化、三态、撤回检测
# ---------------------------------------------------------------------------
RETRACT_TITLE_RE = re.compile(
    r"^\s*\[?\s*(retracted|retraction)\b|retraction notice|this article has been retracted|撤稿|已撤回",
    re.I)
NOT_RETRACTED_VALUES = {"false", "0", "no", "n", "not retracted", "none", "否", "未撤回"}


def detect_retraction(raw, values):
    """返回 (retracted: bool, explicit_not: bool, evidence: list[dict])"""
    ev = []
    explicit_not = False
    for k, v in raw.items():
        ck = _compact_key(k)
        kl = str(k).casefold()
        if ck in ("retracted", "isretracted", "retractionstatus", "retractedflag",
                  "is_retracted", "withdrawn"):
            s = _clean_str(v).strip().casefold()
            if v is True or s in ("true", "yes", "1", "retracted", "retraction", "withdrawn", "撤稿"):
                ev.append({"field": k, "value": _clean_str(v), "path": rec_field_path(raw, k)})
            elif v is False or s in NOT_RETRACTED_VALUES:
                explicit_not = True
        elif ck in ("updateto", "updatedby", "update_type", "updatetype", "notice_type",
                    "noticetype", "relation", "update_reason", "comment", "correction_type"):
            s = _clean_str(v).casefold()
            if "retract" in s or "withdraw" in s or "撤稿" in s:
                ev.append({"field": k, "value": _clean_str(v)[:160], "path": rec_field_path(raw, k)})
        elif ck in ("title", "typename") or (ck in ("type", "articletype", "publicationtype") and False):
            s = _clean_str(v)
            if s and RETRACT_TITLE_RE.search(s):
                ev.append({"field": k, "value": s[:160], "path": rec_field_path(raw, k)})
        elif ck in ("type", "articletype", "publicationtype", "publication_type", "article_type"):
            s = _clean_str(v).casefold()
            if s in ("retraction", "retraction-notice", "retraction_notice", "retracted"):
                ev.append({"field": k, "value": _clean_str(v), "path": rec_field_path(raw, k)})
    return (len(ev) > 0), explicit_not, ev


def rec_field_path(raw, key):
    return str(key)


def normalize_record(rec, repairs):
    raw = rec["raw"] if isinstance(rec.get("raw"), dict) else {}
    out = {"key": rec["key"], "db": rec["db"], "record_id": rec["record_id"],
           "path": rec["path"], "query_ids": list(rec.get("query_ids") or []),
           "attribution": rec.get("attribution") or "", "order": rec.get("order", 0),
           "values": {}, "states": {}, "raw_keys": {}, "raw_paths": {}, "raw_aliases": {},
           "raw": raw}
    raw_by_canon = {}
    for k, v in raw.items():
        c = FIELD_INDEX.get(_compact_key(k))
        if not c:
            continue
        canon, alias = c
        if canon not in raw_by_canon:
            raw_by_canon[canon] = (k, v, alias)
    local_repairs = []
    for f in CANONICAL_FIELDS:
        if f in raw_by_canon:
            k, v, alias = raw_by_canon[f]
            val, st = canonical_field_value(f, v, local_repairs, where=None)
            out["values"][f] = val
            out["states"][f] = st
            out["raw_keys"][f] = k
            out["raw_paths"][f] = f"{rec['path']}.{k}"
            out["raw_aliases"][f] = alias
        else:
            out["values"][f] = None
            out["states"][f] = "missing"
            out["raw_keys"][f] = None
            out["raw_paths"][f] = None
            out["raw_aliases"][f] = None
    ty = out["values"].get("type")
    if ty in ("preprint", "dataset", "software", "thesis", "report"):
        for f, types in NA_RULES.items():
            if f in out["states"] and out["states"][f] in ("missing", "unknown") and ty in types:
                out["states"][f] = "not_applicable"
    retracted, explicit_not, rev = detect_retraction(raw, out["values"])
    out["retracted"] = retracted
    out["explicit_not_retracted"] = explicit_not
    out["retraction_evidence"] = [dict(e, record_key=rec["key"], db=rec["db"],
                                       source_path=f"{rec['path']}.{e['field']}") for e in rev]
    unresolved = False
    for rp in local_repairs:
        rp = dict(rp)
        rp["record_key"] = rec["key"]
        rp["record_id"] = rec["record_id"]
        rp["db"] = rec["db"]
        rp["path"] = rec["path"]
        if rp.get("unresolved"):
            unresolved = True
        repairs.append(rp)
    out["has_unresolved_encoding"] = unresolved or any(
        isinstance(v, str) and "\ufffd" in v for v in out["values"].values())
    return out


def canon_compare_key(field, val):
    """用于判断两库取值是否“实质不同”的规范化比较键。"""
    if field == "title":
        return norm_title(val)
    if field == "venue":
        return norm_title(val)
    if field == "authors":
        return [norm_title(a) for a in (val or [])]
    if field == "abstract":
        return norm_title(val)
    if field == "type":
        return val
    if field == "year":
        return val
    if field in ("doi", "pmid", "pmcid", "arxiv_id"):
        return _clean_str(val).casefold()
    if field == "keywords":
        return sorted(norm_title(x) for x in (val or []))
    if isinstance(val, list):
        return [norm_title(_clean_str(x)) for x in val]
    return norm_title(_clean_str(val)) if isinstance(val, str) else val


# ---------------------------------------------------------------------------
# 去重：并查集 + 规则码
# ---------------------------------------------------------------------------
def _fillna(answer, default="unknown"):
    return default if answer is None else answer


def author_tokens(author_str):
    return {t for t in norm_title(author_str).split() if t}


def author_compat(a_authors, b_authors):
    """首作者 token 兼容性：返回 'match' | 'conflict' | 'unknown'（任一方缺作者）。"""
    if not a_authors or not b_authors:
        return "unknown"
    ta = author_tokens(a_authors[0])
    tb = author_tokens(b_authors[0])
    if not ta or not tb:
        return "unknown"
    return "match" if (ta & tb) else "conflict"


def match_records(a, b, policy):
    """比较两条规范化记录。返回 dict:
       {decision:"merge"|"reject"|"none", rule, score, detail}
    """
    dd = policy.get("dedup") or {}
    va, vb = a["values"], b["values"]
    # 1) DOI
    da, db_ = va.get("doi"), vb.get("doi")
    ta, tb = norm_title(va.get("title") or ""), norm_title(vb.get("title") or "")
    ja = jaccard(title_tokens(va.get("title") or ""), title_tokens(vb.get("title") or ""))
    if da and db_:
        if da == db_:
            return {"decision": "merge", "rule": "DOI_EXACT", "score": 1.0,
                    "detail": {"doi": da}}
        # DOI 不同：永不合并；若题名/标识相近则记 DOI_CONFLICT 供仲裁
        if (ta and tb and (ta == tb or ja >= 0.85)):
            return {"decision": "reject", "rule": "DOI_CONFLICT", "score": round(ja, 3),
                    "detail": {"doi_a": da, "doi_b": db_, "title_jaccard": round(ja, 3),
                               "title_a": va.get("title"), "title_b": vb.get("title")}}
        return {"decision": "none", "rule": "TITLE_BELOW_THRESHOLD", "score": round(ja, 3), "detail": {}}
    # 2) 其他精确标识符
    for fld, code in (("pmid", "PMID_EXACT"), ("pmcid", "PMCID_EXACT"), ("arxiv_id", "ARXIV_EXACT")):
        xa, xb = va.get(fld), vb.get(fld)
        if xa and xb and _clean_str(xa).casefold() == _clean_str(xb).casefold():
            return {"decision": "merge", "rule": code, "score": 1.0, "detail": {fld: xa}}
    # 3) 标题
    ac = author_compat(va.get("authors"), vb.get("authors"))
    ya, yb = va.get("year"), vb.get("year")
    tol = int(dd.get("year_tolerance", 1))
    year_conflict = bool(ya is not None and yb is not None and abs(ya - yb) > tol)
    min_chars = int(dd.get("title_exact_min_chars", 12))
    len_ratio = 0.0
    if ta and tb:
        len_ratio = min(len(ta), len(tb)) / max(len(ta), len(tb))
    if ta and tb and ta == tb and len(ta) >= min_chars:
        if ac == "conflict":
            return {"decision": "reject", "rule": "AUTHOR_CONFLICT", "score": 1.0,
                    "detail": {"title": va.get("title"), "author_a": (va.get("authors") or [""])[0],
                               "author_b": (vb.get("authors") or [""])[0]}}
        if year_conflict:
            return {"decision": "reject", "rule": "YEAR_CONFLICT", "score": 1.0,
                    "detail": {"title": va.get("title"), "year_a": ya, "year_b": yb}}
        return {"decision": "merge", "rule": "TITLE_EXACT", "score": 1.0,
                "detail": {"title": va.get("title"), "title_jaccard": 1.0}}
    # 4) 模糊
    thresh = float(dd.get("author_year_title_jaccard", 0.90))
    high = float(dd.get("title_fuzzy_high_jaccard", 0.97))
    lrat = float(dd.get("title_fuzzy_length_ratio", 0.80))
    req_auth = bool(dd.get("require_author_match_for_fuzzy", True))
    if ta and tb and not year_conflict:
        if ja >= thresh and (not req_auth or ac == "match") and (ac != "conflict"):
            return {"decision": "merge", "rule": "AUTHOR_YEAR_TITLE_FUZZY", "score": round(ja, 3),
                    "detail": {"title_jaccard": round(ja, 3), "author_compat": ac,
                               "year_a": ya, "year_b": yb}}
        if ja >= high and len_ratio >= lrat and ac != "conflict":
            return {"decision": "merge", "rule": "TITLE_FUZZY_HIGH", "score": round(ja, 3),
                    "detail": {"title_jaccard": round(ja, 3), "length_ratio": round(len_ratio, 3),
                               "author_compat": ac, "year_a": ya, "year_b": yb}}
        # 近阈值候选 → 仲裁队列（不合并）
        if 0.78 <= ja < thresh and ac != "conflict" and not year_conflict:
            return {"decision": "reject", "rule": "AMBIGUOUS_TITLE_MATCH", "score": round(ja, 3),
                    "detail": {"title_jaccard": round(ja, 3), "author_compat": ac,
                               "title_a": va.get("title"), "title_b": vb.get("title"),
                               "year_a": ya, "year_b": yb}}
        if ja > 0 and ja < 0.78:
            return {"decision": "none", "rule": "TITLE_BELOW_THRESHOLD", "score": round(ja, 3), "detail": {}}
    if year_conflict and ta and tb and ja >= 0.6:
        return {"decision": "reject", "rule": "YEAR_CONFLICT", "score": round(ja, 3),
                "detail": {"title_a": va.get("title"), "title_b": vb.get("title"),
                           "year_a": ya, "year_b": yb, "title_jaccard": round(ja, 3)}}
    return {"decision": "none", "rule": "TITLE_BELOW_THRESHOLD", "score": round(ja, 3), "detail": {}}


def dedup_union(norm_records, policy):
    """并查集去重。返回 {clusters, edges, rejects, summary}"""
    n = len(norm_records)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra == rb:
            return False
        if ra < rb:
            parent[rb] = ra
        else:
            parent[ra] = rb
        return True

    m = len(DEDUP_RULE_CODES)
    merge_cands, rejects = [], []
    for i in range(n):
        for j in range(i + 1, n):
            r = match_records(norm_records[i], norm_records[j], policy)
            if r["decision"] == "merge":
                rank = DEDUP_RULE_CODES.index(r["rule"]) if r["rule"] in DEDUP_RULE_CODES else m
                merge_cands.append({"i": i, "j": j, "rule": r["rule"], "score": r["score"],
                                    "detail": r["detail"], "rank": rank})
            elif r["decision"] == "reject":
                rejects.append({"i": i, "j": j, "code": r["rule"], "score": r["score"],
                                "detail": r["detail"]})
    merge_cands.sort(key=lambda e: (e["rank"], -e["score"], e["i"], e["j"]))
    reject_pairs = [(r["i"], r["j"], r["code"]) for r in rejects]

    def _blocking_reject(i, j):
        """合并 i 所在分量与 j 所在分量是否会连起一对已拒绝合并的记录（如 DOI 冲突）。"""
        ri, rj = find(i), find(j)
        for u, v, code in reject_pairs:
            ru, rv = find(u), find(v)
            if (ru == ri and rv == rj) or (ru == rj and rv == ri):
                return (u, v, code)
        return None

    edges, blocked = [], []
    for e in merge_cands:
        if find(e["i"]) == find(e["j"]):
            continue
        blk = _blocking_reject(e["i"], e["j"])
        if blk is not None:
            blocked.append({"rule": e["rule"], "score": e["score"],
                            "record_keys": [norm_records[e["i"]]["key"], norm_records[e["j"]]["key"]],
                            "detail": e["detail"],
                            "blocked_reject_pair": [norm_records[blk[0]]["key"], norm_records[blk[1]]["key"]],
                            "blocked_reject_code": blk[2],
                            "reason": "传递合并会把一对已拒绝合并的记录并入同一簇；保守不合并，交人工",
                            "disclosed": True})
            continue
        union(e["i"], e["j"])
        edges.append({"rule": e["rule"], "score": e["score"],
                      "record_keys": [norm_records[e["i"]]["key"], norm_records[e["j"]]["key"]],
                      "detail": e["detail"]})
    # 聚类
    comps = {}
    for i in range(n):
        comps.setdefault(find(i), []).append(i)
    groups = sorted(comps.values(), key=lambda ms: min(ms))
    clusters = []
    for ci, members in enumerate(groups, start=1):
        cid = f"C{ci:03d}"
        mids = [norm_records[i] for i in sorted(members)]
        clusters.append({"cluster_id": cid, "record_id": f"M{ci:03d}",
                         "members": sorted(members), "member_keys": [x["key"] for x in mids],
                         "order": min(members)})
    key_to_cluster = {}
    for c in clusters:
        for i in c["members"]:
            key_to_cluster[norm_records[i]["key"]] = c["cluster_id"]
    for e in edges:
        e["cluster_id"] = key_to_cluster.get(e["record_keys"][0])
    for r in rejects:
        r["record_keys"] = [norm_records[r["i"]]["key"], norm_records[r["j"]]["key"]]
    summary = {"input_records": n, "clusters": len(clusters), "edges_accepted": len(edges),
               "edges_blocked": len(blocked),
               "rules": {code: sum(1 for e in edges if e["rule"] == code) for code in DEDUP_RULE_CODES},
               "rejections": {code: sum(1 for r in rejects if r["code"] == code)
                              for code in sorted({r["code"] for r in rejects})}}
    return {"clusters": clusters, "edges": edges, "blocked": blocked, "rejects": rejects,
            "summary": summary}


# ---------------------------------------------------------------------------
# 合并：字段优先级、冲突记录、字段级 provenance、仲裁队列
# ---------------------------------------------------------------------------
def db_priority_rank(db, order):
    if db in order:
        return order.index(db)
    if "*" in order:
        return order.index("*") + 100
    return 1000


def merge_cluster(cluster, norm_records, policy, ctx):
    """合并一个 cluster。ctx 持有 conflicts/arbitration/conflicts_counter 等可变容器。"""
    members = [norm_records[i] for i in cluster["members"]]
    major_fields = set(policy["conflict"].get("major_fields") or [])
    out = {"record_id": cluster["record_id"], "cluster_id": cluster["cluster_id"]}
    field_sources, field_states, provenance = {}, {}, {}
    conflicts_here = []
    source_entries = []
    for r in members:
        source_entries.append({"db": r["db"], "record_id": r["record_id"], "path": r["path"],
                               "query_ids": list(r["query_ids"]),
                               "attribution": r["attribution"]})
    for f in CANONICAL_FIELDS:
        states_by_db = {}
        cands = []
        counts = {"present": 0, "missing": 0, "unknown": 0, "not_applicable": 0}
        for r in members:
            st = r["states"].get(f, "missing")
            counts[st] = counts.get(st, 0) + 1
            states_by_db[f"{r['db']}::{r['record_id']}"] = st
            if st == "present":
                cands.append((r["values"].get(f), r))
        if not cands:
            if counts["unknown"] > 0:
                mstate = "unknown"
            elif counts["missing"] > 0:
                mstate = "missing"
            elif counts["not_applicable"] > 0:
                mstate = "not_applicable"
            else:
                mstate = "missing"
            field_states[f] = {"state": mstate, "states_by_db": states_by_db,
                               "contributing_dbs": [], "source_counts": counts}
            field_sources[f] = None
            provenance[f] = {"state": mstate, "source_counts": counts, "chosen": None,
                             "candidates": []}
            continue
        prio = policy["field_priority"].get(f) or policy.get("db_priority") or DEFAULT_DB_PRIORITY
        ranked = sorted(cands, key=lambda cr: (db_priority_rank(cr[1]["db"], prio),
                                               cr[1]["order"]))
        win_val, win_rec = ranked[0]
        ckeys = {json.dumps(canon_compare_key(f, v), ensure_ascii=False, sort_keys=True) for v, _ in cands}
        normalized_equal = len(ckeys) == 1
        if normalized_equal:
            rule = "UNANIMOUS" if all(json.dumps(v, ensure_ascii=False, sort_keys=True) ==
                                      json.dumps(win_val, ensure_ascii=False, sort_keys=True)
                                      for v, _ in cands) else "FIELD_PRIORITY_NORMALIZED"
        else:
            rule = "FIELD_PRIORITY"
        field_sources[f] = {"db": win_rec["db"], "record_id": win_rec["record_id"],
                            "rule": rule, "priority_rank": db_priority_rank(win_rec["db"], prio)}
        field_states[f] = {"state": "present", "states_by_db": states_by_db,
                           "contributing_dbs": sorted({r["db"] for _, r in cands}),
                           "source_counts": counts}
        provenance[f] = {
            "state": "present", "value": win_val, "rule": rule,
            "chosen": {"db": win_rec["db"], "record_id": win_rec["record_id"],
                       "path": win_rec["raw_paths"].get(f),
                       "raw_key": win_rec["raw_keys"].get(f),
                       "alias": win_rec["raw_aliases"].get(f),
                       "raw_value": win_rec["raw"].get(win_rec["raw_keys"].get(f)) if win_rec["raw_keys"].get(f) else None},
            "priority_order": prio,
            "source_states": states_by_db,
            "candidates": [{"db": r["db"], "record_id": r["record_id"],
                            "path": r["raw_paths"].get(f), "value": v,
                            "normalized_equal_to_chosen": bool(
                                json.dumps(canon_compare_key(f, v), ensure_ascii=False, sort_keys=True) ==
                                json.dumps(canon_compare_key(f, win_val), ensure_ascii=False, sort_keys=True)),
                            "priority_rank": db_priority_rank(r["db"], prio)}
                           for v, r in ranked],
        }
        out[f] = win_val
        if not normalized_equal:
            ctx["conflict_seq"] += 1
            cf_id = f"CF{ctx['conflict_seq']:03d}"
            conflict_detail = {
                "conflict_id": cf_id, "cluster_id": cluster["cluster_id"],
                "record_id": cluster["record_id"], "field": f,
                "chosen": win_val, "chosen_from": {"db": win_rec["db"], "record_id": win_rec["record_id"],
                                                   "path": win_rec["raw_paths"].get(f)},
                "alternatives": [{"db": r["db"], "record_id": r["record_id"],
                                  "path": r["raw_paths"].get(f), "value": v}
                                 for v, r in ranked[1:]],
                "rule": rule, "policy": f"field_priority:{f}",
                "priority_order": prio,
                "severity": "major" if f in major_fields else "minor",
                "note": "abstract length differs" if f == "abstract" else "",
            }
            conflicts_here.append(cf_id)
            ctx["conflicts"].append(conflict_detail)
            if f in major_fields and policy["conflict"].get("escalate_major_to_arbitration", True):
                ctx["arb_seq"] += 1
                ctx["arbitration"].append({
                    "queue_id": f"ARB{ctx['arb_seq']:03d}", "type": "MAJOR_FIELD_CONFLICT",
                    "priority": "P1" if f in ("title", "authors", "doi", "year") else "P2",
                    "cluster_ids": [cluster["cluster_id"]],
                    "record_keys": cluster["member_keys"],
                    "field": f,
                    "question": f"字段 {f} 在多库取值不一致，已按字段优先级取 '{win_rec['db']}' 的值；请确认是否接受。",
                    "evidence": {"chosen": win_val, "chosen_from": win_rec["db"],
                                 "alternatives": [{"db": r["db"], "value": v} for v, r in ranked[1:]],
                                 "conflict_id": cf_id},
                    "suggested_action": "核对原文或出版方页面后确认/改判；改判须在 arbitration_resolution 中记录依据",
                })
    # 撤回
    retracted_members = [r for r in members if r.get("retracted")]
    explicit_not = [r for r in members if r.get("explicit_not_retracted")]
    retraction = None
    if retracted_members:
        ev = []
        for r in retracted_members:
            ev.extend(r.get("retraction_evidence") or [])
        conflict_flag = bool(explicit_not)
        retraction = {"retracted": True, "evidence": ev,
                      "flagged_by_dbs": sorted({r["db"] for r in retracted_members}),
                      "conflict_with_non_retracted_sources": conflict_flag,
                      "non_retracted_dbs": sorted({r["db"] for r in explicit_not})}
        if conflict_flag:
            ctx["arb_seq"] += 1
            ctx["arbitration"].append({
                "queue_id": f"ARB{ctx['arb_seq']:03d}", "type": "RETRACTION_CONFLICT",
                "priority": "P1", "cluster_ids": [cluster["cluster_id"]],
                "record_keys": cluster["member_keys"], "field": "retracted",
                "question": "部分来源标记该文献已撤回，另有来源标记为未撤回；请人工确认撤稿状态。",
                "evidence": retraction, "suggested_action": "以出版方/撤稿公告为准，保守保留 retracted=true 并在交付中标明"})
            ctx["gaps"].append({"type": "retraction_conflict", "cluster_id": cluster["cluster_id"],
                                "record_id": cluster["record_id"],
                                "detail": f"撤回标记冲突：{[r['db'] for r in retracted_members]} 标撤回，{[r['db'] for r in explicit_not]} 标未撤回"})
        else:
            ctx["gaps"].append({"type": "retracted", "cluster_id": cluster["cluster_id"],
                                "record_id": cluster["record_id"],
                                "detail": f"检测到撤回标记（来源：{sorted({r['db'] for r in retracted_members})}）；记录保留并显式标注，不静默丢弃",
                                "evidence_fields": sorted({e["field"] for e in ev})})
    out["retracted"] = bool(retracted_members)
    out["retraction"] = retraction
    out["sources"] = source_entries
    out["source_dbs"] = sorted({r["db"] for r in members})
    out["query_ids"] = sorted({q for r in members for q in (r["query_ids"] or [])})
    out["field_sources"] = field_sources
    out["field_states"] = field_states
    out["provenance"] = provenance
    out["conflicts"] = conflicts_here
    # 置信度（确定性公式，写入 method）
    present_n = sum(1 for f in CANONICAL_FIELDS if field_states[f]["state"] == "present")
    completeness = present_n / len(CANONICAL_FIELDS)
    multi = min(1.0, len(out["source_dbs"]) / 2.0)
    conflict_penalty = 1.0 if not any(c["severity"] == "major" for c in
                                       [ctx_c for ctx_c in ctx["conflicts"] if ctx_c["conflict_id"] in conflicts_here]) else 0.5
    out["merge_confidence"] = round(0.5 * completeness + 0.25 * multi + 0.25 * conflict_penalty, 3)
    out["confidence_formula"] = "0.5*(present_fields/18) + 0.25*min(1,source_dbs/2) + 0.25*(no_major_conflict?1:0.5)"
    # 关键字段缺失 → 仲裁 + 缺口
    for cf in CRITICAL_FIELDS:
        st = field_states[cf]["state"]
        if st in ("missing", "unknown"):
            out.setdefault("missing_critical", []).append({"field": cf, "state": st})
            ctx["arb_seq"] += 1
            ctx["arbitration"].append({
                "queue_id": f"ARB{ctx['arb_seq']:03d}", "type": "MISSING_CRITICAL_FIELD",
                "priority": "P2", "cluster_ids": [cluster["cluster_id"]],
                "record_keys": cluster["member_keys"], "field": cf,
                "question": f"合并记录的关键字段 {cf} 在全部来源中缺失或不可解析（state={st}），无法补造。",
                "evidence": {"field": cf, "state": st,
                             "states_by_db": field_states[cf]["states_by_db"]},
                "suggested_action": "回查原始响应或人工补录，并在 uncertainty 中保留该缺口"})
            ctx["gaps"].append({"type": "missing_critical_field", "cluster_id": cluster["cluster_id"],
                                "record_id": cluster["record_id"], "field": cf, "state": st,
                                "detail": f"关键字段 {cf} 的合并状态为 {st}"})
    if any(r.get("has_unresolved_encoding") for r in members) or out.get("title") and "\ufffd" in _clean_str(out.get("title")):
        ctx["gaps"].append({"type": "encoding_unresolved", "cluster_id": cluster["cluster_id"],
                            "record_id": cluster["record_id"],
                            "detail": "存在无法修复的替换字符（U+FFFD），相关字段状态记为 unknown/保留原样"})
    return out


# ---------------------------------------------------------------------------
# 数据库健康、缺口、查询适配、贡献矩阵、参考集覆盖率、增量
# ---------------------------------------------------------------------------
def classify_health(db, st):
    raw = _clean_str(st.get("raw_status"))
    err = _clean_str(st.get("error"))
    http = st.get("http_status")
    s = (raw + " " + err).casefold()
    if raw.strip().casefold() in HEALTH_STATES:
        return raw.strip().casefold()
    if st.get("declared_schema_error"):
        return "field_changed"
    if http == 429 or any(k in s for k in ("rate limit", "rate_limit", "ratelimited", "rate-limited",
                                           "too many requests", "throttl", "quota exceeded",
                                           "quota_exceeded", "429", "限流", "额度")):
        return "rate_limited"
    if http in (408, 504) or any(k in s for k in ("timeout", "timed out", "timed_out", "deadline",
                                                  "gateway timeout", "超时")):
        return "timeout"
    if any(k in s for k in ("field changed", "field_changed", "schema change", "schema_changed",
                            "schema mismatch", "schema_mismatch", "unknown field", "unknown_field",
                            "unexpected field", "invalid field", "missing field", "parse error",
                            "parse_error", "format error", "malformed", "字段变更", "字段变化",
                            "字段不兼容", "schema")):
        return "field_changed"
    if (http and isinstance(http, int) and http >= 400) or any(
            k in s for k in ("fail", "error", "unavailable", "denied", "forbidden", "unauthorized",
                             "not found", "refused", "5xx", "502", "503", "500", "未授权", "权限",
                             "失败", "不可用", "无权限")):
        return "failed"
    return "ok"


def build_health_and_gaps(discovery, gap_list):
    health = {}
    gaps = []
    db_names = sorted(set(discovery.db_status.keys()) | set(discovery.expected_dbs) - {""})
    for db in db_names:
        st = discovery.db_status.get(db)
        if st is None:
            health[db] = {"db": db, "status": "failed", "expected": True, "raw_status": None,
                          "http_status": None, "error": "在输入中未找到该库的响应块",
                          "returned": 0, "total": None, "has_more": False, "queries": 0,
                          "gap_disclosed": True, "path": None}
            gaps.append({"type": "expected_db_missing", "db": db,
                         "detail": "任务声明的必需库在输入中无任何响应（未查询或未提供），已披露而非静默略过",
                         "impact": "该库可能覆盖的文献与字段未纳入合并", "disclosed": True})
            continue
        status = classify_health(db, st)
        returned = st.get("returned")
        if returned is None:
            returned = sum(1 for r in discovery.records if r["db"] == db)
        total = st.get("total")
        health[db] = {"db": db, "status": status, "expected": db in discovery.expected_dbs,
                      "raw_status": st.get("raw_status"), "http_status": st.get("http_status"),
                      "error": st.get("error"), "retry_after": st.get("retry_after"),
                      "returned": returned, "total": total,
                      "has_more": bool(st.get("has_more")),
                      "queries": sum(1 for q in discovery.queries if q["db"] == db),
                      "gap_disclosed": status != "ok" or bool(st.get("has_more")),
                      "path": st.get("path")}
        if status == "rate_limited":
            gaps.append({"type": "db_rate_limited", "db": db,
                         "detail": f"该库返回限流（raw_status={st.get('raw_status')!r}, http={st.get('http_status')!r}, "
                                   f"error={st.get('error')!r}, retry_after={st.get('retry_after')!r}）",
                         "impact": "该库结果不完整或为空；overall 记为 incomplete", "disclosed": True})
        elif status == "timeout":
            gaps.append({"type": "db_timeout", "db": db,
                         "detail": f"该库请求超时（raw_status={st.get('raw_status')!r}, http={st.get('http_status')!r}）",
                         "impact": "该库结果未返回；overall 记为 incomplete", "disclosed": True})
        elif status == "field_changed":
            gaps.append({"type": "db_field_changed", "db": db,
                         "detail": f"该库字段/模式变更或解析失败（raw_status={st.get('raw_status')!r}, error={st.get('error')!r}）",
                         "impact": "该库字段可能未按映射词典识别，未识别字段不参与合并；overall 记为 incomplete",
                         "disclosed": True})
        elif status == "failed":
            gaps.append({"type": "db_unavailable", "db": db,
                         "detail": f"该库不可用/失败（raw_status={st.get('raw_status')!r}, http={st.get('http_status')!r}, error={st.get('error')!r}）",
                         "impact": "该库结果缺失；overall 记为 incomplete", "disclosed": True})
        else:
            if st.get("has_more") or (total is not None and returned is not None and total > returned):
                gaps.append({"type": "db_partial_page", "db": db,
                             "detail": f"该库返回分页/截断：returned={returned}, total={total}, has_more={bool(st.get('has_more'))}",
                             "impact": "仅首页/已返回部分纳入合并；overall 记为 incomplete", "disclosed": True})
            elif returned == 0:
                gaps.append({"type": "db_empty", "db": db,
                             "detail": "该库响应成功但返回 0 条记录（可能查询无命中或过滤过严）",
                             "impact": "该库无贡献；不推断为覆盖为空", "disclosed": True})
    gap_seq = 0
    out = []
    for g in gaps:
        gap_seq += 1
        gg = {"gap_id": f"GAP{gap_seq:03d}"}
        gg.update(g)
        gg.setdefault("disclosed", True)
        out.append(gg)
    return health, out


def classify_queries(discovery, policy, base_query):
    markers = [m.casefold() for m in (policy.get("query") or {}).get("adaptation_markers") or []]
    base_tokens = title_tokens(base_query) if base_query else set()
    qout = []
    per_db = {}
    for q in discovery.queries:
        text = collapse_ws(q.get("text") or "")
        low = text.casefold()
        found = sorted({m.strip() for m in markers if m in low})
        qtok = title_tokens(text)
        jac = round(jaccard(qtok, base_tokens), 4) if base_tokens and qtok else None
        declared = q.get("adapted_declared")
        if not text:
            adapted = declared
            evidence = {"declared": declared, "markers_found": [], "text_missing": True}
        else:
            tokens_differ = bool(base_tokens and qtok and qtok != base_tokens)
            adapted = True if (declared is True or found or tokens_differ) else False
            if declared is False and not found and not tokens_differ:
                adapted = False
            evidence = {"declared": declared, "markers_found": found,
                        "base_query": base_query[:200],
                        "token_jaccard_vs_base": jac,
                        "tokens_differ_from_base": tokens_differ}
        entry = {"query_id": q["query_id"], "db": q["db"], "text": text,
                 "adaptation": "adapted" if adapted else ("copied" if adapted is False else "unknown"),
                 "adapted": adapted, "evidence": evidence, "path": q["path"],
                 "status": q.get("status"), "returned_n": q.get("returned_n")}
        qout.append(entry)
        d = per_db.setdefault(q["db"], {"queries": 0, "adapted": 0, "copied": 0, "unknown": 0})
        d["queries"] += 1
        d["adapted" if adapted is True else ("copied" if adapted is False else "unknown")] += 1
    return {"count": len(qout), "queries": qout, "per_db": per_db,
            "base_query": base_query,
            "rule": "adapted = 库方言标记(如 [Mesh]/TITLE-ABS-KEY/TS=/filter=) 或与基准查询词元不一致 或 输入显式声明；否则 copied；无文本为 unknown"}


def build_contribution(norm_records, clusters, merged_records, health):
    dbs = sorted({r["db"] for r in norm_records} | set(health.keys()))
    contrib = {}
    for db in dbs:
        contrib[db] = {"records_raw": 0, "clusters_contributed": 0, "clusters_unique_to_db": 0,
                       "clusters_shared": 0, "fields_provided_present": 0, "fields_won": {},
                       "single_db_only_record_ids": [], "status": health.get(db, {}).get("status", "ok")}
    for r in norm_records:
        if r["db"] in contrib:
            contrib[r["db"]]["records_raw"] += 1
    for m in merged_records:
        sd = m["source_dbs"]
        for db in sd:
            if db not in contrib:
                contrib[db] = {"records_raw": 0, "clusters_contributed": 0, "clusters_unique_to_db": 0,
                               "clusters_shared": 0, "fields_provided_present": 0, "fields_won": {},
                               "single_db_only_record_ids": [], "status": "ok"}
            contrib[db]["clusters_contributed"] += 1
            if len(sd) == 1:
                contrib[db]["clusters_unique_to_db"] += 1
                contrib[db]["single_db_only_record_ids"].append(m["record_id"])
            else:
                contrib[db]["clusters_shared"] += 1
        for f, fs in m["field_sources"].items():
            if fs:
                db = fs["db"]
                contrib.setdefault(db, {"records_raw": 0, "clusters_contributed": 0,
                                        "clusters_unique_to_db": 0, "clusters_shared": 0,
                                        "fields_provided_present": 0, "fields_won": {},
                                        "single_db_only_record_ids": [], "status": "ok"})
                contrib[db]["fields_won"][f] = contrib[db]["fields_won"].get(f, 0) + 1
        for f, stt in m["field_states"].items():
            if stt["state"] == "present":
                for db in stt["contributing_dbs"]:
                    if db in contrib:
                        contrib[db]["fields_provided_present"] += 1
    for db in contrib:
        contrib[db]["single_db_only_count"] = len(contrib[db]["single_db_only_record_ids"])
    return {"per_db": contrib,
            "note": "records_raw=该库原始返回条数；clusters_unique_to_db=仅该库收录的合并记录；fields_won=按字段优先级胜出的字段数"}


def reference_coverage(ref_sets, norm_records, clusters, policy, health, queries, date_range, gap_list):
    out_sets = []
    all_query_tokens = set()
    for q in queries:
        all_query_tokens |= title_tokens(q.get("text") or "")
    for rs in ref_sets:
        refs = []
        for i, item in enumerate(rs["records"], start=1):
            raw = item["raw"]
            rrec = {"key": f"ref::{i}", "db": "reference", "record_id": None,
                    "raw": raw, "path": item["path"], "query_ids": [], "attribution": "",
                    "order": i - 1}
            # 用与主记录相同的 id 规则
            rid = None
            for k, v in raw.items():
                if _compact_key(k) in RECORD_ID_SET and _clean_str(v).strip() and not isinstance(v, (dict, list)):
                    rid = _clean_str(v).strip()
                    break
            rrec["record_id"] = rid or f"REF{i:03d}"
            refs.append(normalize_record(rrec, []))
        usable, excluded = [], []
        for r in refs:
            raw = r["raw"]
            is_excl = False
            for k in ("usable", "is_usable", "included", "eligible", "is_usable_ref"):
                if k in raw and raw[k] is False:
                    is_excl = True
            if raw.get("excluded") is True:
                is_excl = True
            if is_excl:
                excluded.append(r)
            else:
                usable.append(r)
        # 匹配
        per_ref = []
        hits = 0
        db_failed = {db for db, h in health.items() if h["status"] != "ok"}
        has_field_changed = any(h["status"] == "field_changed" for h in health.values())
        for r in usable:
            best = None
            for idx, nr in enumerate(norm_records):
                mr = match_records(r, nr, policy)
                if mr["decision"] == "merge":
                    rank = DEDUP_RULE_CODES.index(mr["rule"]) if mr["rule"] in DEDUP_RULE_CODES else 99
                    key = (rank, -mr["score"], idx)
                    if best is None or key < best[0]:
                        best = (key, mr, idx)
            if best:
                hits += 1
                cid = clusters.get(norm_records[best[2]]["key"])
                per_ref.append({"ref_id": r["record_id"], "title": r["values"].get("title"),
                                "year": r["values"].get("year"), "matched": True,
                                "cluster_id": cid, "matched_by_rule": best[1]["rule"],
                                "matched_record": norm_records[best[2]]["key"],
                                "matched_by_dbs": None,
                                "ref_path": r["path"]})
            else:
                # 漏检分类（候选类 + 可观察证据；不冒充已确认结论）
                yr = r["values"].get("year")
                rtoks = title_tokens(r["values"].get("title") or "")
                overlap = round(len(rtoks & all_query_tokens) / len(rtoks), 4) if rtoks else None
                if not r["values"].get("title") and not r["values"].get("doi"):
                    cls = "record_anomaly"
                    ev = {"has_title": False, "has_doi": False}
                elif date_range and yr is not None and (
                        (date_range.get("year_min") and yr < date_range["year_min"]) or
                        (date_range.get("year_max") and yr > date_range["year_max"])):
                    cls = "time_window"
                    ev = {"ref_year": yr, "date_range": date_range}
                elif health and all(h["status"] != "ok" for h in health.values()):
                    cls = "source_not_indexed"
                    ev = {"db_status": {k: v["status"] for k, v in health.items()}}
                elif overlap is not None and overlap < 0.34:
                    cls = "query_vocab"
                    ev = {"ref_title_tokens": len(rtoks), "query_token_overlap": overlap}
                elif has_field_changed:
                    cls = "field_restriction"
                    ev = {"field_changed_dbs": sorted(db for db, h in health.items()
                                                      if h["status"] == "field_changed"),
                          "query_token_overlap": overlap}
                elif any(h["status"] in ("rate_limited", "timeout", "failed") for h in health.values()):
                    cls = "not_retrievable"
                    ev = {"degraded_dbs": sorted(db_failed), "query_token_overlap": overlap}
                elif overlap is not None and overlap >= 0.34 and not r["values"].get("doi"):
                    cls = "query_vocab"
                    ev = {"ref_title_tokens": len(rtoks), "query_token_overlap": overlap}
                else:
                    cls = "pending_review"
                    ev = {"query_token_overlap": overlap}
                per_ref.append({"ref_id": r["record_id"], "title": r["values"].get("title"),
                                "year": yr, "matched": False, "cluster_id": None,
                                "matched_by_rule": None, "candidate_class": cls,
                                "evidence": ev,
                                "note": "candidate only; confirm with query/source evidence",
                                "ref_path": r["path"]})
        usable_n = len(usable)
        coverage = round(hits / usable_n, 4) if usable_n else None
        out_sets.append({
            "set_name": rs["name"], "path": rs["path"],
            "reference_count": len(refs), "usable_refs": usable_n,
            "excluded_refs": [{"ref_id": r["record_id"], "title": r["values"].get("title")}
                              for r in excluded],
            "matched": hits, "coverage": coverage,
            "missing": usable_n - hits,
            "per_reference": per_ref,
            "miss_class_counts": {c: sum(1 for x in per_ref if not x["matched"] and x["candidate_class"] == c)
                                  for c in MISS_CLASSES
                                  if any(not x["matched"] and x["candidate_class"] == c for x in per_ref)},
            "denominator_note": "denominator = frozen usable reference count in the case's reference set, never the result set itself",
        })
    return out_sets


def diff_records(prev_records, curr_records, policy):
    """按同一套去重规则比对两个记录集，返回 new/removed/matched。"""
    prev_n = [normalize_record({"key": f"prev::{i}", "db": r.get("source_db", "prev"),
                                "record_id": str(r.get("id", i)), "raw": r, "path": f"prev[{i}]",
                                "query_ids": [], "attribution": "", "order": i}, [])
              for i, r in enumerate(prev_records)]
    curr_n = [normalize_record({"key": f"curr::{i}", "db": r.get("source_db", "curr"),
                                "record_id": str(r.get("id", i)), "raw": r, "path": f"curr[{i}]",
                                "query_ids": [], "attribution": "", "order": i}, [])
              for i, r in enumerate(curr_records)]
    used = set()
    matched, new_items = [], []
    for i, c in enumerate(curr_n):
        hit = None
        for j, p in enumerate(prev_n):
            if j in used:
                continue
            mr = match_records(c, p, policy)
            if mr["decision"] == "merge":
                hit = (j, mr["rule"], mr["score"])
                break
        if hit:
            used.add(hit[0])
            matched.append({"current_index": i, "current_key": c["key"],
                            "previous_key": prev_n[hit[0]]["key"],
                            "rule": hit[1], "score": hit[2],
                            "current_record_id": c["record_id"],
                            "title": c["values"].get("title")})
        else:
            new_items.append({"record_id": c["record_id"], "title": c["values"].get("title"),
                              "doi": c["values"].get("doi"), "year": c["values"].get("year"),
                              "source_db": c["db"],
                              "basis": "no identity match in frozen previous snapshot (checked doi/title/author-year)"})
    removed = [{"record_id": p["record_id"], "title": p["values"].get("title"),
                "doi": p["values"].get("doi"), "year": p["values"].get("year"),
                "basis": "present in previous snapshot, absent in current"}
               for j, p in enumerate(prev_n) if j not in used]
    return {"previous_n": len(prev_n), "current_n": len(curr_n),
            "matched_n": len(matched), "new_n": len(new_items), "removed_n": len(removed),
            "new": new_items, "removed": removed, "matched": matched}


def build_incremental(discovery, policy):
    states = discovery.incremental_states
    if not states:
        return None
    names = [s["name"] for s in states]
    curr_names = {"current", "after", "new", "latest", "now"}
    prev_states = [s for s in states if s["name"].strip().casefold() not in curr_names]
    curr_states = [s for s in states if s["name"].strip().casefold() in curr_names]
    main_curr = [r["raw"] for r in discovery.records]
    state_seq = [{"name": s["name"], "records": s["records"]} for s in prev_states]
    if curr_states:
        for s in curr_states:
            state_seq.append({"name": s["name"], "records": s["records"]})
    else:
        state_seq.append({"name": "current_input", "records": main_curr if main_curr else
                          (states[-1]["records"] if states else [])})
    if len(state_seq) < 2:
        prev_recs = state_seq[0]["records"]
        cur_recs = main_curr if main_curr else prev_recs
        if prev_recs is not cur_recs:
            state_seq = [state_seq[0], {"name": "current_input", "records": cur_recs}]
    diffs = []
    for i in range(1, len(state_seq)):
        d = diff_records(state_seq[i - 1]["records"], state_seq[i]["records"], policy)
        d["from_state"] = state_seq[i - 1]["name"]
        d["to_state"] = state_seq[i]["name"]
        d["note"] = "按冻结快照逐条身份比对（DOI/标题/首作者+年份），不做基于列表位置的推断"
        diffs.append(d)
    return {"states": [{"name": s["name"], "n": len(s["records"])} for s in state_seq],
            "diffs": diffs,
            "summary": {"n_states": len(state_seq),
                        "total_new": sum(d["new_n"] for d in diffs),
                        "total_removed": sum(d["removed_n"] for d in diffs),
                        "total_matched": sum(d["matched_n"] for d in diffs)},
            "note": "增量/导入状态 diff：new=当前快照中与冻结上一快照无身份匹配；removed=上一快照有而当前无；matched=身份匹配（附规则码）"}


def build_iterations(discovery):
    if not discovery.iterations:
        return None
    rounds = []
    for i, it in enumerate(discovery.iterations, start=1):
        raw = it["raw"]
        qtexts = []

        def _scan(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if _compact_key(k) in QUERY_TEXT_SET and isinstance(v, (str, int, float)):
                        qtexts.append(collapse_ws(_clean_str(v)))
                    else:
                        _scan(v)
            elif isinstance(o, list):
                for x in o:
                    _scan(x)
        _scan(raw)
        nm = it["name"]
        if isinstance(raw, dict):
            for k in ("round", "iteration", "name", "id", "step"):
                if k in raw and not isinstance(raw[k], (dict, list)):
                    nm = f"{it['name']}:{raw[k]}"
                    break
        rounds.append({"round": i, "name": nm, "path": it["path"],
                       "queries_declared": qtexts,
                       "n_queries_declared": len(qtexts),
                       "n_record_mentions": len(discovery._records_in(raw, it["path"]))})
    return {"rounds": rounds, "n_rounds": len(rounds),
            "note": "迭代轮次按其输入结构中显式声明的查询与记录计数；未声明的轮次不补造"}


# ---------------------------------------------------------------------------
# 策略 / 词典加载
# ---------------------------------------------------------------------------
def _deep_merge(base, override):
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            sub = dict(out[k])
            sub.update(v)
            out[k] = sub
        else:
            out[k] = v
    return out


def load_policy(path, warnings):
    meta = {"source": "builtin", "path": None, "sha1": None, "version": POLICY_VERSION,
            "applied": False, "applied_keys": [], "ignored_keys": []}
    policy = json.loads(json.dumps(DEFAULT_POLICY))
    if not path:
        return policy, meta
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = fh.read()
        cfg = json.loads(raw)
        if not isinstance(cfg, dict):
            raise ValueError("policy 顶层不是对象")
    except Exception as e:
        warnings.append({"type": "policy_load_failed", "path": str(path), "error": str(e)[:200]})
        meta["error"] = str(e)[:200]
        return policy, meta
    known = set(DEFAULT_POLICY.keys()) | {"description"}
    applied = []
    ignored = []
    for k, v in cfg.items():
        if k not in known:
            ignored.append(k)
            warnings.append({"type": "policy_key_ignored", "key": k, "note": "未知配置键已忽略"})
            continue
        if k in ("version", "description"):
            if k == "version":
                policy["version"] = str(v)
            continue
        if k == "db_priority":
            if isinstance(v, list) and v and all(isinstance(x, str) for x in v):
                policy["db_priority"] = [norm_db_name(x) if x != "*" else "*" for x in v]
                applied.append(k)
            else:
                warnings.append({"type": "policy_invalid", "key": k, "note": "应为非空字符串列表，已忽略"})
            continue
        if k == "field_priority":
            if isinstance(v, dict):
                for f, order in v.items():
                    if f in CANONICAL_FIELDS and isinstance(order, list) and order:
                        policy["field_priority"][f] = [("*" if x == "*" else norm_db_name(x)) for x in order]
                    else:
                        warnings.append({"type": "policy_invalid", "key": f"field_priority.{f}", "note": "字段名或优先级列表非法，已忽略"})
                applied.append(k)
            else:
                warnings.append({"type": "policy_invalid", "key": k, "note": "应为对象，已忽略"})
            continue
        if k == "dedup":
            if isinstance(v, dict):
                for kk, vv in v.items():
                    if kk in ("author_year_title_jaccard", "title_fuzzy_high_jaccard", "title_fuzzy_length_ratio"):
                        try:
                            fv = float(vv)
                            if 0.0 < fv <= 1.0:
                                policy["dedup"][kk] = fv
                            else:
                                raise ValueError
                        except Exception:
                            warnings.append({"type": "policy_invalid", "key": f"dedup.{kk}", "note": "应为 (0,1] 浮点数，已忽略"})
                    elif kk in ("title_exact_min_chars", "year_tolerance"):
                        try:
                            policy["dedup"][kk] = int(vv)
                        except Exception:
                            warnings.append({"type": "policy_invalid", "key": f"dedup.{kk}", "note": "应为整数，已忽略"})
                    elif kk == "require_author_match_for_fuzzy":
                        policy["dedup"][kk] = bool(vv)
                    else:
                        ignored.append(f"dedup.{kk}")
                applied.append(k)
            continue
        if k == "conflict":
            if isinstance(v, dict):
                if isinstance(v.get("major_fields"), list):
                    policy["conflict"]["major_fields"] = [x for x in v["major_fields"] if x in CANONICAL_FIELDS]
                if isinstance(v.get("minor_fields"), list):
                    policy["conflict"]["minor_fields"] = [x for x in v["minor_fields"] if x in CANONICAL_FIELDS]
                if "escalate_major_to_arbitration" in v:
                    policy["conflict"]["escalate_major_to_arbitration"] = bool(v["escalate_major_to_arbitration"])
                applied.append(k)
            continue
        if k == "arbitration":
            if isinstance(v, dict) and isinstance(v.get("escalate"), list):
                policy["arbitration"]["escalate"] = [str(x) for x in v["escalate"]]
                applied.append(k)
            continue
        if k == "query":
            if isinstance(v, dict) and isinstance(v.get("adaptation_markers"), list):
                policy["query"]["adaptation_markers"] = [str(x) for x in v["adaptation_markers"]]
                applied.append(k)
            continue
        if k == "date_range":
            if v is None or isinstance(v, (dict, str)):
                policy["date_range"] = v
                applied.append(k)
            continue
        policy[k] = v
        applied.append(k)
    meta.update({"source": "policy_file", "path": str(path), "sha1": _sha1_text(raw),
                 "version": policy.get("version", POLICY_VERSION), "applied": bool(applied),
                 "applied_keys": sorted(set(applied)), "ignored_keys": sorted(set(ignored))})
    return policy, meta


def load_field_map(path, warnings):
    meta = {"source": "builtin", "path": None, "sha1": None, "version": FIELD_MAP_VERSION,
            "applied": False, "aliases_added": 0}
    reset_field_index()
    if not path:
        return meta
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = fh.read()
        cfg = json.loads(raw)
        aliases = cfg.get("aliases") if isinstance(cfg, dict) else None
        if not isinstance(aliases, dict):
            raise ValueError("field map 缺少 aliases 对象")
        added = 0
        for canon, al in aliases.items():
            if canon not in CANONICAL_FIELDS or not isinstance(al, list):
                warnings.append({"type": "field_map_invalid", "key": str(canon), "note": "未知规范字段或别名不是列表，已忽略"})
                continue
            for a in al:
                k = _compact_key(a)
                if k and k not in FIELD_INDEX:
                    FIELD_INDEX[k] = (canon, str(a))
                    added += 1
        meta.update({"source": "field_map_file", "path": str(path), "sha1": _sha1_text(raw),
                     "version": str(cfg.get("version", "custom")), "applied": True, "aliases_added": added})
    except Exception as e:
        warnings.append({"type": "field_map_load_failed", "path": str(path), "error": str(e)[:200]})
        meta["error"] = str(e)[:200]
    return meta


_BASE_FIELD_INDEX = dict(FIELD_INDEX)


def reset_field_index():
    FIELD_INDEX.clear()
    FIELD_INDEX.update(_BASE_FIELD_INDEX)


# ---------------------------------------------------------------------------
# 附加材料文件（/input 下其它 JSON/JSONL）
# ---------------------------------------------------------------------------
def discover_extra_files(discovery, input_dir, case_path):
    extra = []
    if not input_dir or not os.path.isdir(input_dir):
        return extra
    try:
        names = sorted(os.listdir(input_dir))
    except Exception:
        return extra
    case_abs = os.path.abspath(case_path) if case_path else ""
    main_cid = _case_id(discovery.case) if isinstance(discovery.case, dict) else ""
    aux_tokens = ("expected", "gold", "rubric", "policy", "field_map", "fieldmap",
                  "readme", "manifest", "schema", "task")
    for nm in names:
        low = nm.casefold()
        if not (low.endswith(".json") or low.endswith(".jsonl")):
            continue
        fp = os.path.join(input_dir, nm)
        if os.path.abspath(fp) == case_abs:
            continue
        if any(t in low for t in aux_tokens):
            # 预期输出/评分表/策略/说明等辅助文件不是补充检索快照，不并入合并
            continue
        if low.endswith(".jsonl"):
            items = []
            try:
                with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        line = line.strip()
                        if line:
                            try:
                                items.append(json.loads(line))
                            except Exception:
                                pass
            except Exception:
                continue
            if not items:
                continue
            sub = Discovery({"records": items}, input_dir).run()
        else:
            try:
                with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                    obj = json.load(fh)
            except Exception:
                continue
            if isinstance(obj, list):
                sub = Discovery({"records": obj}, input_dir).run()
            elif isinstance(obj, dict):
                if "expect" in obj or "expected" in obj:
                    continue
                cid = obj.get("case_id")
                if isinstance(cid, str) and cid.strip() and main_cid and cid.strip() != main_cid:
                    # 同目录下另一个独立案例（case_id 不同）不视为补充快照
                    discovery.notes.append({"type": "extra_file_skipped_other_case", "file": nm,
                                            "case_id": cid.strip()})
                    continue
                sub = Discovery(obj, input_dir).run()
            else:
                continue
        if sub.records or sub.queries or sub.reference_sets or sub.incremental_states:
            stem = os.path.splitext(nm)[0]
            for r in sub.records:
                r2 = dict(r)
                r2["key"] = f"{r['db']}::{r['record_id']}"
                r2["path"] = f"file:{nm}:{r['path']}"
                r2["order"] = len(discovery.records) + r["order"]
                if r2["key"] not in discovery.seen_record_keys:
                    discovery.seen_record_keys.add(r2["key"])
                    discovery.records.append(r2)
            for q in sub.queries:
                q2 = dict(q)
                q2["path"] = f"file:{nm}:{q['path']}"
                discovery.queries.append(q2)
            for k, v in sub.db_status.items():
                if k not in discovery.db_status:
                    v2 = dict(v)
                    v2["path"] = f"file:{nm}:{v.get('path')}"
                    discovery.db_status[k] = v2
            for rs in sub.reference_sets:
                rs2 = dict(rs)
                rs2["name"] = f"file:{nm}:{rs['name']}"
                rs2["path"] = f"file:{nm}:{rs['path']}"
                rs2["records"] = [{"raw": x["raw"], "path": f"file:{nm}:{x['path']}"} for x in rs["records"]]
                discovery.reference_sets.append(rs2)
            for st in sub.incremental_states:
                st2 = dict(st)
                st2["name"] = f"file:{nm}:{st['name']}"
                discovery.incremental_states.append(st2)
            extra.append({"file": fp, "name": nm, "sha256": _sha256_file(fp),
                          "records": len(sub.records), "queries": len(sub.queries),
                          "reference_sets": len(sub.reference_sets)})
            discovery.notes.append({"type": "extra_material_file", "file": nm,
                                    "records": len(sub.records), "queries": len(sub.queries)})
    return extra


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def run_pipeline(case, case_path, input_dir, out_dir, policy_path=None, field_map_path=None):
    started = _now()
    warnings = []
    errors = []
    policy, policy_meta = load_policy(policy_path, warnings)
    field_map_meta = load_field_map(field_map_path, warnings)
    fatal = False
    if not isinstance(case, dict):
        fatal = True
        errors.append("case.json 顶层不是 JSON 对象")
        case = {}
    discovery = Discovery(case, input_dir).run()
    extra_files = discover_extra_files(discovery, input_dir, case_path)
    if not discovery.base_query:
        # 退回：用研究问题类字段或 queries 的第一条作为基准
        for k, v in case.items():
            if _compact_key(k) in QUESTION_KEYS and isinstance(v, str) and v.strip():
                discovery.base_query = collapse_ws(v)
                break
    repairs = []
    norm_records = [normalize_record(r, repairs) for r in discovery.records]
    dedup = dedup_union(norm_records, policy)
    key_to_cluster = {}
    for c in dedup["clusters"]:
        for i in c["members"]:
            key_to_cluster[norm_records[i]["key"]] = c["cluster_id"]
    ctx = {"conflicts": [], "conflict_seq": 0, "arbitration": [], "arb_seq": 0, "gaps": []}
    merged_records = []
    for c in dedup["clusters"]:
        merged_records.append(merge_cluster(c, norm_records, policy, ctx))
    # 去重拒绝候选 → 仲裁队列
    reject_prio = {"DOI_CONFLICT": ("P1", "同一文献在来源库中 DOI 不同；未合并，请人工确认是否同一作品或版本差异"),
                   "AUTHOR_CONFLICT": ("P2", "标题相同但首作者冲突；未合并，请确认是否同名/不同文献"),
                   "YEAR_CONFLICT": ("P2", "标题高度相近但年份超出容差；未合并，请确认是否为同一作品"),
                   "AMBIGUOUS_TITLE_MATCH": ("P3", "标题 Jaccard 落入近阈值带（0.78–阈值）；未合并，建议人工复核")}
    for r in dedup["rejects"]:
        pr = reject_prio.get(r["code"], ("P2", "去重候选被拒绝"))
        ctx["arb_seq"] += 1
        ctx["arbitration"].append({
            "queue_id": f"ARB{ctx['arb_seq']:03d}", "type": r["code"], "priority": pr[0],
            "cluster_ids": sorted({key_to_cluster.get(k) for k in r["record_keys"] if key_to_cluster.get(k)}),
            "record_keys": r["record_keys"], "field": "identity",
            "question": pr[1], "evidence": {"score": r["score"], "detail": r["detail"]},
            "suggested_action": "人工确认后可在 arbitration_resolution 中记录结论（合并/不合并及依据）"})
        if r["code"] == "DOI_CONFLICT":
            ctx["gaps"].append({"type": "duplicate_doi_conflict",
                                "detail": f"DOI 冲突候选对：{r['record_keys']}（未合并）",
                                "evidence": r["detail"]})
    health, health_gaps = build_health_and_gaps(discovery, ctx["gaps"])
    all_gaps = []
    for i, g in enumerate(ctx["gaps"] + health_gaps, start=1):
        gg = dict(g)
        gg["gap_id"] = f"GAP{i:03d}"
        gg.setdefault("disclosed", True)
        all_gaps.append(gg)
    qa = classify_queries(discovery, policy, discovery.base_query)
    contribution = build_contribution(norm_records, dedup, merged_records, health)
    date_range = discovery.date_range or (policy.get("date_range") if isinstance(policy.get("date_range"), dict) else None)
    if date_range is None and policy.get("date_range"):
        date_range = _parse_date_range(policy.get("date_range"))
    ref_cov = reference_coverage(discovery.reference_sets, norm_records, key_to_cluster, policy,
                                 health, discovery.queries, date_range, all_gaps)
    by_cid = {m["cluster_id"]: m for m in merged_records}
    for rs in ref_cov:
        for pr in rs["per_reference"]:
            if pr.get("matched") and pr.get("cluster_id") in by_cid:
                m = by_cid[pr["cluster_id"]]
                pr["matched_record_id"] = m["record_id"]
                pr["matched_by_dbs"] = m["source_dbs"]
    incremental = build_incremental(discovery, policy)
    iterations = build_iterations(discovery)
    # overall=complete 的阻断条件：非 ok 库、分页/编码未修复、未合并的 DOI 冲突、
    # 关键字段缺失、撤稿状态冲突、缺失可解析 title
    BLOCKING_GAP_TYPES = ("db_partial_page", "encoding_unresolved", "duplicate_doi_conflict",
                          "missing_critical_field", "retraction_conflict")
    incomplete_reasons = []
    for db in sorted(health):
        if health[db]["status"] != "ok":
            incomplete_reasons.append(f"db:{db}:{health[db]['status']}")
    for g in all_gaps:
        if g["type"] in BLOCKING_GAP_TYPES:
            incomplete_reasons.append(g["type"] + ((":" + g["db"]) if g.get("db") else ""))
    n_rec = len(discovery.records)
    if fatal:
        status = "error"
        overall = "incomplete"
    elif n_rec == 0:
        status = "empty"
        overall = "incomplete"
        incomplete_reasons.append("empty_result")
    else:
        for m in merged_records:
            if m["field_states"]["title"]["state"] != "present":
                incomplete_reasons.append(f"missing_title:{m['record_id']}")
        overall = "complete" if not incomplete_reasons else "incomplete"
        status = "success" if overall == "complete" else "partial"
    if fatal:
        merged_records = []
        dedup = {"clusters": [], "edges": [], "rejects": [], "summary": {"input_records": 0, "clusters": 0,
                 "edges_accepted": 0, "rules": {}, "rejections": {}}}
    # ---- conservation ----
    conservation = compute_conservation(discovery, norm_records, dedup, merged_records,
                                        ctx["conflicts"], ctx["arbitration"], all_gaps)
    # ---- summary ----
    field_totals = {s: 0 for s in STATES}
    for m in merged_records:
        for f in CANONICAL_FIELDS:
            field_totals[m["field_states"][f]["state"]] += 1
    n_multi = sum(1 for m in merged_records if len(m["source_dbs"]) > 1)
    summary = {
        "input_records": n_rec,
        "input_records_by_db": {db: sum(1 for r in norm_records if r["db"] == db) for db in sorted({r["db"] for r in norm_records})},
        "clusters": len(dedup["clusters"]),
        "merged_records": len(merged_records),
        "duplicates_removed": n_rec - len(merged_records),
        "records_multi_source": n_multi,
        "records_single_source": len(merged_records) - n_multi,
        "field_state_totals": field_totals,
        "conflicts_total": len(ctx["conflicts"]),
        "conflicts_major": sum(1 for c in ctx["conflicts"] if c["severity"] == "major"),
        "conflicts_minor": sum(1 for c in ctx["conflicts"] if c["severity"] == "minor"),
        "arbitration_queue_size": len(ctx["arbitration"]),
        "gaps_total": len(all_gaps),
        "gap_types": sorted({g["type"] for g in all_gaps}),
        "retracted_records": sum(1 for m in merged_records if m.get("retracted")),
        "encoding_repairs": len(repairs),
        "encoding_unresolved": sum(1 for r in repairs if r.get("unresolved")),
        "db_status": {db: health[db]["status"] for db in sorted(health)},
        "overall": overall,
        "query_count": qa["count"],
        "queries_adapted": sum(1 for q in qa["queries"] if q["adapted"] is True),
        "queries_copied": sum(1 for q in qa["queries"] if q["adapted"] is False),
        "reference_sets": len(ref_cov),
        "reference_coverage": [{"set_name": r["set_name"], "usable_refs": r["usable_refs"],
                                "matched": r["matched"], "coverage": r["coverage"]} for r in ref_cov],
        "incremental_present": incremental is not None,
        "incremental_new": incremental["summary"]["total_new"] if incremental else None,
        "incremental_removed": incremental["summary"]["total_removed"] if incremental else None,
    }
    # ---- uncertainty ----
    uncertainty = []
    def _unc(topic, detail):
        uncertainty.append({"id": f"U{len(uncertainty) + 1:02d}", "topic": topic, "detail": detail})
    if n_rec == 0:
        _unc("empty_result", "未在输入中发现任何候选文献记录（可能输入为空或结构未被识别）；不补造文献。")
    if fatal:
        _unc("input_error", "; ".join(errors))
    for db in sorted(health):
        if health[db]["status"] != "ok":
            _unc("db_degraded", f"数据库 {db} 状态为 {health[db]['status']}，其覆盖不完整，结果已按缺口披露。")
    if any(g["type"] == "db_partial_page" for g in all_gaps):
        _unc("partial_page", "存在分页/截断响应，仅已返回部分纳入合并。")
    if field_totals.get("unknown", 0) > 0:
        _unc("unknown_fields", f"{field_totals['unknown']} 个字段单元状态为 unknown（原始值存在但不可解析/占位符），未被填充。")
    if field_totals.get("missing", 0) > 0:
        _unc("missing_fields", f"{field_totals['missing']} 个字段单元状态为 missing（所有来源均未提供），未被填充。")
    if field_totals.get("not_applicable", 0) > 0:
        _unc("not_applicable_fields", f"{field_totals['not_applicable']} 个字段单元按文献类型判为 not_applicable（如预印本无卷期页）。")
    if any(m["field_states"]["title"]["state"] != "present" for m in merged_records):
        _unc("missing_title", "存在合并记录缺少可解析标题，无法可靠展示/排序。")
    if ctx["arbitration"]:
        _unc("pending_arbitration", f"{len(ctx['arbitration'])} 条仲裁队列待人工确认（字段冲突/标识冲突/缺失关键字段等）。")
    if any(q["adapted"] is None for q in qa["queries"]):
        _unc("query_text_missing", "存在缺少查询文本的查询条目，适配判定记为 unknown。")
    inferred = sum(1 for r in norm_records if r.get("attribution") == "db_level_shared_inferred")
    if inferred:
        _unc("query_attribution_inferred", f"{inferred} 条记录挂在库级响应下且该库有多个查询，query_ids 标为库级共享推断。")
    if ref_cov:
        for rs in ref_cov:
            n_un = sum(1 for x in rs["per_reference"] if not x["matched"] and x.get("candidate_class") == "pending_review")
            if n_un:
                _unc("reference_misses", f"参考集 {rs['set_name']} 有 {n_un} 条漏检未自动归类（pending_review），需人工确认漏检原因。")
            _unc("coverage_scope", f"覆盖率仅基于输入给出的冻结参考集（usable={rs['usable_refs']}），不代表对数据库全量的覆盖率。")
    if any(g["type"] == "encoding_unresolved" for g in all_gaps):
        _unc("encoding_unresolved", "存在无法修复的编码替换字符（U+FFFD），对应取值保留原样并记 unknown。")
    _unc("offline_snapshots", "本运行只分析输入的数据库响应快照，不发起实时联网检索；如需最新覆盖请以新快照重跑。")
    if not ref_cov:
        _unc("no_reference_set", "输入未提供冻结参考集，因此不计算覆盖率（不凭空估计覆盖率）。")
    # ---- changes ----
    changes = []
    for rp in repairs:
        changes.append({"id": f"CH{len(changes) + 1:03d}", "action": "encoding_or_text_repaired",
                        "field": None, "record_key": rp.get("record_key"), "db": rp.get("db"),
                        "detail": f"{rp['action']}: {rp.get('before', '')[:120]!r} -> {rp.get('after', '')[:120]!r}"})
    if policy_meta.get("applied"):
        changes.append({"id": f"CH{len(changes) + 1:03d}", "action": "policy_applied",
                        "detail": f"policy_file sha1={policy_meta.get('sha1')} applied_keys={policy_meta.get('applied_keys')}"})
    if field_map_meta.get("applied"):
        changes.append({"id": f"CH{len(changes) + 1:03d}", "action": "field_map_applied",
                        "detail": f"field_map sha1={field_map_meta.get('sha1')} aliases_added={field_map_meta.get('aliases_added')}"})
    for ef in extra_files:
        changes.append({"id": f"CH{len(changes) + 1:03d}", "action": "extra_material_file_read",
                        "detail": f"{ef['name']}: records={ef['records']} queries={ef['queries']}"})
    # ---- sources ----
    sources = []
    if case_path and os.path.exists(case_path):
        sources.append({"id": "S1", "path": os.path.abspath(case_path),
                        "sha256": _sha256_file(case_path), "role": "case_input"})
    for i, ef in enumerate(extra_files, start=len(sources) + 1):
        sources.append({"id": f"S{i}", "path": os.path.abspath(ef["file"]),
                        "sha256": ef["sha256"], "role": "material_input"})
    if policy_path and os.path.exists(policy_path):
        sources.append({"id": f"S{len(sources) + 1}", "path": os.path.abspath(policy_path),
                        "sha256": _sha256_file(policy_path), "role": "policy_input"})
    if field_map_path and os.path.exists(field_map_path):
        sources.append({"id": f"S{len(sources) + 1}", "path": os.path.abspath(field_map_path),
                        "sha256": _sha256_file(field_map_path), "role": "field_map_input"})
    method = {
        "engine": {"name": ENGINE_NAME, "version": VERSION, "schema": SCHEMA, "dependencies": "python-stdlib-only",
                   "network": "none", "exit_code_policy": "always 0 (honest result.json on failure)"},
        "field_map": {"version": FM_VERSION(), "source": field_map_meta.get("source"),
                      "path": field_map_meta.get("path"), "sha1": field_map_meta.get("sha1"),
                      "aliases_added": field_map_meta.get("aliases_added", 0),
                      "canonical_fields": CANONICAL_FIELDS,
                      "state_semantics": {
                          "present": "原始值存在且可解析为规范值",
                          "missing": "原始记录中不存在任何该字段别名键",
                          "unknown": "原始键存在但值为空/占位符/无法解析（不臆测）",
                          "not_applicable": "按文献类型该字段在语义上不适用（如 preprint 的卷/期/页/ISSN）；规则见 NA_RULES"}},
        "policy": {"source": policy_meta["source"], "path": policy_meta["path"], "sha1": policy_meta["sha1"],
                   "version": policy_meta["version"], "applied": policy_meta["applied"],
                   "applied_keys": policy_meta["applied_keys"], "ignored_keys": policy_meta["ignored_keys"]},
        "dedup": {"method": "union-find over all record pairs",
                  "rule_order": DEDUP_RULE_CODES,
                  "reject_codes": DEDUP_REJECT_CODES,
                  "thresholds": policy.get("dedup"),
                  "rule_semantics": {
                      "DOI_EXACT": "规范化 DOI 相等（去前缀、小写）",
                      "PMID_EXACT": "PMID 相等", "PMCID_EXACT": "PMCID 相等", "ARXIV_EXACT": "arXiv 基础号相等（去版本后缀）",
                      "TITLE_EXACT": "规范化标题完全相等且长度≥阈值，且无作者/年份冲突",
                      "AUTHOR_YEAR_TITLE_FUZZY": "首作者 token 相容 + 年份差≤容差 + 标题 Jaccard≥阈值",
                      "TITLE_FUZZY_HIGH": "标题 Jaccard≥高阈值且长度比达标且无作者冲突",
                      "DOI_CONFLICT": "双方 DOI 均存在但不同 → 不合并并进仲裁",
                      "AUTHOR_CONFLICT": "标题相同但首作者 token 不相容 → 不合并", "YEAR_CONFLICT": "年份差超容差 → 不合并"}},
        "merge": {"rule": "per-field value priority table; all candidates retained in provenance",
                  "db_priority": policy.get("db_priority"),
                  "field_priority": policy.get("field_priority"),
                  "conflict": policy.get("conflict"),
                  "provenance_fields": ["db", "record_id", "path", "raw_key", "alias", "raw_value", "value", "rule"]},
        "query_adaptation": {"rule": qa["rule"], "markers": (policy.get("query") or {}).get("adaptation_markers")},
        "health_status_enum": HEALTH_STATES,
        "overall_rule": "complete 仅当所有出现/声明的库状态均为 ok、无分页截断、无未修复编码、无未合并的 DOI 冲突、无关键字段缺失、无撤稿冲突、且每条合并记录 title 可解析；否则 incomplete",
        "gap_rule": "任何非 ok 库、分页截断、期望库缺失、撤回/撤回冲突、关键字段缺失、编码修复/未修复均写入 gaps 并 disclosed=true",
        "coverage_formula": "coverage = matched_usable_refs / usable_refs；分母来自输入冻结参考集，不用结果集反推",
        "miss_classes": MISS_CLASSES,
        "confidence_formula": "0.5*(present_fields/18) + 0.25*min(1, source_dbs/2) + 0.25*(no_major_conflict?1:0.5)",
        "determinism": "无随机数；所有排序按 (规则优先级, 分数, 输入顺序) 确定；同输入两次运行除时间戳外内容一致",
    }
    # 契约
    contract_raw = case.get("output_contract") if isinstance(case, dict) else None
    ctx_out = {
        "merged_records": merged_records,
        "merge_audit": {"dedup_summary": dedup["summary"], "dedup_log": dedup["edges"],
                        "dedup_rejections": dedup["rejects"], "conflicts": ctx["conflicts"],
                        "arbitration_queue": ctx["arbitration"], "conservation": conservation},
        "provenance_summary": {"artifact": "provenance.json", "record_count": len(merged_records),
                               "index": {m["record_id"]: {"cluster_id": m["cluster_id"],
                                                          "source_dbs": m["source_dbs"],
                                                          "fields": {f: (m["field_sources"][f] or {}).get("db")
                                                                     for f in CANONICAL_FIELDS}} for m in merged_records},
                               "note": "每条记录每个字段的完整 provenance 见 merged_records[*].provenance 与 provenance.json"},
        "conflict_summary": {"conflicts": ctx["conflicts"], "arbitration_queue": ctx["arbitration"]},
        "coverage_summary": {"reference_coverage": ref_cov, "db_contribution": contribution,
                             "database_health": health},
        "health_summary": {"overall": overall, "databases": health, "gaps": all_gaps},
        "queries": qa,
        "incremental_summary": {"incremental": incremental, "iterations": iterations},
        "field_state_summary": {"totals": field_totals,
                                "per_record": {m["record_id"]: {f: m["field_states"][f]["state"] for f in CANONICAL_FIELDS}
                                               for m in merged_records}},
        "retractions": {"retracted_records": [{"record_id": m["record_id"], "title": m.get("title"),
                                               "retraction": m.get("retraction")}
                                              for m in merged_records if m.get("retracted")]},
        "uncertainty": uncertainty, "changes": changes,
        "sources_block": {"sources": sources, "notes": discovery.notes},
        "status_block": {"status": status, "overall": overall, "incomplete_reasons": sorted(set(incomplete_reasons)),
                         "errors": errors, "warnings": warnings + discovery.notes},
        "summary": summary,
        "report_markdown": "",
    }
    result = {
        "case_id": _case_id(case),
        "status": status,
        "overall": overall,
        "schema_version": SCHEMA,
        "engine": {"name": ENGINE_NAME, "version": VERSION, "policy_version": policy_meta["version"],
                   "field_map_version": FM_VERSION()},
        "generated_at": _now(),
        "started_at": started,
        "errors": errors,
        "warnings": warnings + discovery.notes,
        "incomplete_reasons": sorted(set(incomplete_reasons)),
        "summary": summary,
        "databases": health,
        "queries": qa,
        "merged_records": merged_records,
        "dedup": {"summary": dedup["summary"], "edges": dedup["edges"], "rejections": dedup["rejects"]},
        "conflicts": ctx["conflicts"],
        "arbitration_queue": ctx["arbitration"],
        "db_contribution": contribution,
        "reference_coverage": ref_cov,
        "incremental": incremental,
        "iterations": iterations,
        "gaps": all_gaps,
        "retractions": ctx_retractions(merged_records),
        "encoding_repairs": repairs,
        "field_state_summary": ctx_out["field_state_summary"],
        "conservation": conservation,
        "validation": None,
        "uncertainty": uncertainty,
        "changes": changes,
        "sources": sources,
        "limits": build_limits(ref_cov),
        "method": method,
        "output_contract": {},
        "artifacts": {},
        "report_markdown": "",
    }
    # 写入文件（先写各交付物，再组装 report/契约/result）
    os.makedirs(out_dir, exist_ok=True)
    write_outputs(result, norm_records, dedup, ctx_out, out_dir)
    report_md = make_report(result)
    result["report_markdown"] = report_md
    ctx_out["report_markdown"] = report_md
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(report_md)
    # 契约映射
    contract_vals = resolve_contract(contract_raw, ctx_out)
    result["output_contract"] = contract_vals
    for k, v in contract_vals.items():
        if k not in result:
            result[k] = v
    # 产物描述
    artifact_names = ["result.json", "merged.json", "merged.csv", "provenance.json",
                      "merge_audit.json", "arbitration_queue.json", "report.md",
                      "coverage_by_db.md"]
    result["artifacts"] = {nm: {"filename": nm, "path": os.path.join(os.path.abspath(out_dir), nm)}
                           for nm in artifact_names}
    # 自检并写 validation.json
    val = validate_result(case if isinstance(case, dict) else {}, result, case_path)
    result["validation"] = {"ok": val["ok"], "n_checks": len(val["checks"]),
                            "failed": [c["name"] for c in val["checks"] if not c["ok"]],
                            "errors": val["errors"]}
    write_result_files(result, out_dir, val)
    return result, val, ctx_out


def FM_VERSION():
    return FIELD_MAP_VERSION


def ctx_retractions(merged_records):
    return [{"record_id": m["record_id"], "cluster_id": m["cluster_id"], "title": m.get("title"),
             "doi": m.get("doi"), "retraction": m.get("retraction")}
            for m in merged_records if m.get("retracted")]


def _case_id(case):
    if isinstance(case, dict):
        for k in ("case_id", "caseId", "id", "challenge_id"):
            v = case.get(k)
            if isinstance(v, (str, int)) and _clean_str(v).strip():
                return _clean_str(v).strip()
    return "unknown-case"


def build_limits(ref_cov):
    lim = [
        "本引擎只对输入快照做确定性合并，不发起实时联网检索；覆盖率仅在输入提供冻结参考集时计算，不代表数据库全量覆盖。",
        "字段映射基于别名词典与规范化规则；词典未覆盖的厂商字段不会被识别（会保留在原始来源中但不参与合并）。",
        "相关性/字段取值依据输入的原始响应；不补造缺失的年份、作者、摘要或撤稿状态。",
        "漏检分类为基于可观察证据的候选类（candidate only），需结合人工/原始查询日志确认。",
        "同一记录若在不同库均有 DOI 但 DOI 不同，按策略不合并并进入仲裁队列；不擅自判断版本关系。",
        "置信度为确定性启发式（见 method.confidence_formula），仅用于排序复核参考，不是统计置信度。",
    ]
    if not ref_cov:
        lim.append("输入未包含冻结参考集：未计算覆盖率（coverage=null 而非估计值）。")
    return lim


# ---------------------------------------------------------------------------
# 守恒校验
# ---------------------------------------------------------------------------
def compute_conservation(discovery, norm_records, dedup, merged_records, conflicts, arbitration, gaps):
    clusters = dedup.get("clusters") or []
    all_keys = sorted(r["key"] for r in norm_records)
    member_keys = sorted(norm_records[i]["key"] for c in clusters for i in c["members"])
    accounted = (all_keys == member_keys) and (len(member_keys) == len(set(member_keys)))
    clusters_ok = len(clusters) == len(merged_records) and all(
        len(c["members"]) >= 1 for c in clusters)
    cells = 0
    cells_ok = True
    values_ok = True
    prov_ok = True
    conflict_ok = True
    by_cid = {m["cluster_id"]: m for m in merged_records}
    for m in merged_records:
        n_members = len(m["sources"])
        for f in CANONICAL_FIELDS:
            fs = m["field_states"].get(f)
            if not fs:
                cells_ok = False
                continue
            cells += 1
            if sum(fs["source_counts"].values()) != n_members:
                cells_ok = False
            if fs["state"] not in STATES:
                cells_ok = False
            if fs["state"] == "present":
                prov = m["provenance"].get(f) or {}
                chosen = prov.get("chosen") or {}
                if chosen.get("db") not in m["source_dbs"]:
                    prov_ok = False
                if not chosen.get("record_id") or not chosen.get("path"):
                    prov_ok = False
                if m.get(f) != prov.get("value"):
                    values_ok = False
                fsrc = (m.get("field_sources") or {}).get(f) or {}
                if not fsrc.get("db") or not fsrc.get("record_id"):
                    prov_ok = False
            else:
                if m.get(f) is not None:
                    values_ok = False
    cids = [c["conflict_id"] for c in conflicts]
    conflict_ids_unique = len(cids) == len(set(cids))
    for c in conflicts:
        m = by_cid.get(c["cluster_id"])
        if not m:
            conflict_ok = False
            break
        if m["field_states"].get(c["field"], {}).get("state") != "present":
            conflict_ok = False
        if m.get(c["field"]) != c["chosen"]:
            conflict_ok = False
        if c["chosen_from"].get("db") not in m["source_dbs"]:
            conflict_ok = False
    arb_ids = [a["queue_id"] for a in arbitration]
    arb_ok = len(arb_ids) == len(set(arb_ids))
    for a in arbitration:
        for cid in a.get("cluster_ids") or []:
            if cid and cid not in by_cid:
                arb_ok = False
    gap_ids = [g.get("gap_id") for g in gaps]
    gap_ok = all(gap_ids) and len(gap_ids) == len(set(gap_ids))
    ok = all([accounted, clusters_ok, cells_ok, values_ok, prov_ok, conflict_ids_unique,
              conflict_ok, arb_ok, gap_ok])
    return {
        "input_records": len(norm_records),
        "clusters": len(clusters),
        "merged_records": len(merged_records),
        "cluster_member_sum": len(member_keys),
        "all_input_records_accounted_once": accounted,
        "clusters_match_merged": clusters_ok,
        "field_state_cells": cells,
        "field_state_counts_sum_ok": cells_ok,
        "merged_values_from_source_values": values_ok,
        "provenance_points_to_real_sources": prov_ok,
        "conflict_ids_unique": conflict_ids_unique,
        "conflicts_consistent_with_merged": conflict_ok,
        "arbitration_ids_unique_and_valid": arb_ok,
        "gap_ids_unique": gap_ok,
        "ok": ok,
        "note": "守恒校验：N输入 = Σ簇成员数；每字段状态计数和 = 成员数；present 值必等于某条来源值且 provenance 指向该来源",
    }


# ---------------------------------------------------------------------------
# 输出文件
# ---------------------------------------------------------------------------
def _write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def _csv_cell(v):
    if v is None:
        return ""
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False, sort_keys=True)
    return _clean_str(v)


def write_outputs(result, norm_records, dedup, ctx_out, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cid = result.get("case_id")
    merged = result.get("merged_records") or []
    _write_json(os.path.join(out_dir, "merged.json"),
                {"schema_version": SCHEMA, "case_id": cid, "count": len(merged),
                 "records": merged})
    # CSV
    cols = ["record_id", "cluster_id", "title", "authors", "year", "venue", "doi", "pmid",
            "pmcid", "type", "volume", "issue", "pages", "retracted", "source_dbs",
            "n_sources", "query_ids", "conflicts", "missing_fields", "merge_confidence"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for m in merged:
        missing = sorted(f for f in CANONICAL_FIELDS
                         if m["field_states"][f]["state"] in ("missing", "unknown"))
        w.writerow([m.get("record_id"), m.get("cluster_id"), _csv_cell(m.get("title")),
                    _csv_cell(m.get("authors")), _csv_cell(m.get("year")), _csv_cell(m.get("venue")),
                    _csv_cell(m.get("doi")), _csv_cell(m.get("pmid")), _csv_cell(m.get("pmcid")),
                    _csv_cell(m.get("type")), _csv_cell(m.get("volume")), _csv_cell(m.get("issue")),
                    _csv_cell(m.get("pages")), _csv_cell(m.get("retracted")),
                    ";".join(m.get("source_dbs") or []), len(m.get("sources") or []),
                    ";".join(m.get("query_ids") or []), ";".join(m.get("conflicts") or []),
                    ";".join(missing), m.get("merge_confidence")])
    with open(os.path.join(out_dir, "merged.csv"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(buf.getvalue())
    # provenance.json
    prov = {"schema_version": SCHEMA, "case_id": cid,
            "note": "每条合并记录 × 每个规范字段的字段级 provenance：chosen(db/record_id/source path/raw key/alias/raw value)、rule、priority_order、candidates、source_states",
            "records": {}}
    for m in merged:
        prov["records"][m["record_id"]] = {"cluster_id": m["cluster_id"],
                                           "source_dbs": m["source_dbs"],
                                           "sources": m["sources"],
                                           "fields": m["provenance"]}
    _write_json(os.path.join(out_dir, "provenance.json"), prov)
    # merge_audit.json
    ma = {"schema_version": SCHEMA, "case_id": cid,
          "dedup_summary": dedup.get("summary"),
          "dedup_log": dedup.get("edges"),
          "dedup_rejections": dedup.get("rejects"),
          "conflicts": result.get("conflicts"),
          "arbitration_queue": result.get("arbitration_queue"),
          "conservation": result.get("conservation"),
          "policy": result.get("method", {}).get("policy"),
          "field_map": result.get("method", {}).get("field_map")}
    _write_json(os.path.join(out_dir, "merge_audit.json"), ma)
    # arbitration_queue.json
    _write_json(os.path.join(out_dir, "arbitration_queue.json"),
                {"schema_version": SCHEMA, "case_id": cid,
                 "count": len(result.get("arbitration_queue") or []),
                 "queue": result.get("arbitration_queue") or []})
    # coverage_by_db.md
    with open(os.path.join(out_dir, "coverage_by_db.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(make_coverage_md(result))


def write_result_files(result, out_dir, val):
    _write_json(os.path.join(out_dir, "result.json"), result)
    _write_json(os.path.join(out_dir, "validation.json"), val)


def resolve_contract(contract, ctx):
    keys = _contract_keys(contract)
    out = {}
    for k in keys:
        out[k] = _resolve_contract_one(k, ctx)
    return out


def _contract_keys(contract):
    if not contract:
        return []
    if isinstance(contract, dict):
        c = contract.get("output_contract", contract)
        if isinstance(c, dict):
            return [str(k) for k in c.keys()]
        contract = c
    keys = []
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str) and item.strip():
                keys.append(item.strip())
            elif isinstance(item, dict):
                for kk in ("name", "field", "key", "id"):
                    if item.get(kk):
                        keys.append(str(item[kk]))
                        break
    elif isinstance(contract, str):
        keys = [contract]
    return keys


def _resolve_contract_one(key, ctx):
    low = key.casefold()
    def kw(*words):
        return any(w in low for w in words)
    if kw("dedup", "duplicate", "merge_log", "merge_audit", "去重日志", "去重"):
        return ctx["merge_audit"]
    if kw("provenance", "field_source", "trace", "mapping", "字段来源", "来源映射", "回溯"):
        return ctx["provenance_summary"]
    if kw("conflict", "arbitration", "冲突", "仲裁"):
        return ctx["conflict_summary"]
    if kw("coverage", "contribution", "matrix", "覆盖", "贡献"):
        return ctx["coverage_summary"]
    if kw("retract", "withdraw", "撤稿", "撤回"):
        return ctx["retractions"]
    if kw("field_state", "missing_field", "missing_fields", "三态", "状态分布"):
        return ctx["field_state_summary"]
    if kw("gap", "degrad", "failure", "health", "database", "db_", "缺口", "降级", "健康", "库状态"):
        return ctx["health_summary"]
    if kw("query", "search", "检索", "查询"):
        return ctx["queries"]
    if kw("increment", "delta", "import", "iteration", "round", "增量", "迭代"):
        return ctx["incremental_summary"]
    if kw("uncertain", "不确定"):
        return ctx["uncertainty"]
    if kw("change", "变更", "修改"):
        return ctx["changes"]
    if kw("source", "evidence", "来源", "证据"):
        return ctx["sources_block"]
    if kw("report", "markdown", "note", "readme", "报告", "说明"):
        return ctx["report_markdown"]
    if kw("status", "状态"):
        return ctx["status_block"]
    if kw("summary", "count", "stat", "统计", "概览"):
        return ctx["summary"]
    if kw("merged", "record", "candidate", "result", "ranking", "文献", "合并", "结果"):
        return ctx["merged_records"]
    return {"status": "not_produced", "reason": f"no matched section for contract key '{key}'",
            "see": "result.json"}


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------
def _md_escape(s):
    return _clean_str(s).replace("|", "\\|").replace("\n", " ")


def make_coverage_md(result):
    L = ["# 逐库覆盖与贡献（coverage_by_db）", "",
         f"- case_id: `{result.get('case_id')}`；overall: `{result.get('overall')}`",
         "- 计数口径：records_raw=该库原始返回条数；unique=仅该库收录的合并记录；shared=与其他库共同收录；"
         "fields_won=按字段优先级表胜出的字段数；fields_provided=该库提供了 present 值的字段数。", ""]
    L.append("| 库 | status | queries | records_raw | clusters_contributed | unique_to_db | shared | fields_won_total |")
    L.append("|-|-|-|-|-|-|-|-|")
    dbs = result.get("databases") or {}
    contrib = (result.get("db_contribution") or {}).get("per_db") or {}
    for db in sorted(set(dbs) | set(contrib)):
        h = dbs.get(db, {})
        c = contrib.get(db, {})
        L.append(f"| {db} | {h.get('status', c.get('status', '?'))} | {h.get('queries', 0)} | "
                 f"{c.get('records_raw', 0)} | {c.get('clusters_contributed', 0)} | "
                 f"{c.get('clusters_unique_to_db', 0)} | {c.get('clusters_shared', 0)} | "
                 f"{sum((c.get('fields_won') or {}).values())} |")
    L.append("")
    # 字段三态矩阵（按库）
    merged = result.get("merged_records") or []
    dbs_all = sorted(set(dbs) | set(contrib))
    matrix = {db: {f: {"present": 0, "unknown": 0, "missing": 0, "not_applicable": 0} for f in CANONICAL_FIELDS}
              for db in dbs_all}
    for m in merged:
        for f in CANONICAL_FIELDS:
            st = m["field_states"][f]
            for key, s in (st.get("states_by_db") or {}).items():
                db = key.split("::", 1)[0]
                if db in matrix and s in matrix[db][f]:
                    matrix[db][f][s] += 1
    L.append("## 字段三态矩阵（每库 × 每规范字段；present / unknown / missing / not_applicable 的合并记录数）")
    L.append("")
    hdr = "| 字段 | " + " | ".join(dbs_all) + " |"
    L.append(hdr)
    L.append("|-|" + "|".join(["---"] * len(dbs_all)) + "|")
    for f in CANONICAL_FIELDS:
        cells = []
        for db in dbs_all:
            c = matrix[db][f]
            cells.append(f"P{c['present']}/U{c['unknown']}/M{c['missing']}/N{c['not_applicable']}")
        L.append(f"| {f} | " + " | ".join(cells) + " |")
    L.append("")
    L.append("P=present U=unknown M=missing N=not_applicable；unknown 与 missing 严格区分（见 references/field-map.md）。")
    L.append("")
    gaps = result.get("gaps") or []
    if gaps:
        L.append("## 缺口（gaps）")
        L.append("")
        L.append("| gap_id | type | db/cluster | detail | disclosed |")
        L.append("|-|-|-|-|-|")
        for g in gaps:
            tgt = g.get("db") or g.get("cluster_id") or "-"
            L.append(f"| {g.get('gap_id')} | {g.get('type')} | {tgt} | {_md_escape(g.get('detail'))} | {g.get('disclosed')} |")
        L.append("")
    return "\n".join(L) + "\n"


def make_report(result):
    L = []
    L.append(f"# 多数据库联合检索合并报告（{ENGINE_NAME} v{VERSION}）")
    L.append("")
    L.append(f"- case_id: `{result.get('case_id')}`")
    L.append(f"- status: `{result.get('status')}`；overall: `{result.get('overall')}`")
    L.append(f"- 生成时间见 `result.json.generated_at`；本报告全部数字可由 result.json 复算")
    L.append("")
    s = result.get("summary") or {}
    L.append("## 1. 概览")
    L.append("")
    L.append("| 指标 | 值 |")
    L.append("|-|-|")
    for k in ("input_records", "clusters", "merged_records", "duplicates_removed",
              "records_multi_source", "records_single_source", "conflicts_total",
              "conflicts_major", "conflicts_minor", "arbitration_queue_size", "gaps_total",
              "retracted_records", "encoding_repairs", "query_count", "queries_adapted",
              "queries_copied"):
        L.append(f"| {k} | {s.get(k)} |")
    L.append(f"| overall | {s.get('overall')} |")
    L.append(f"| 字段三态单元数 | present={s.get('field_state_totals', {}).get('present', 0)}, "
             f"unknown={s.get('field_state_totals', {}).get('unknown', 0)}, "
             f"missing={s.get('field_state_totals', {}).get('missing', 0)}, "
             f"not_applicable={s.get('field_state_totals', {}).get('not_applicable', 0)} |")
    L.append("")
    L.append("## 2. 数据库健康与缺口")
    L.append("")
    L.append("| 库 | status | expected | queries | returned | total | has_more | error/raw |")
    L.append("|-|-|-|-|-|-|-|-|")
    for db in sorted((result.get("databases") or {}).keys()):
        h = result["databases"][db]
        msg = h.get("error") or h.get("raw_status") or ""
        L.append(f"| {db} | {h.get('status')} | {h.get('expected')} | {h.get('queries')} | "
                 f"{h.get('returned')} | {h.get('total')} | {h.get('has_more')} | {_md_escape(msg)[:80]} |")
    L.append("")
    gaps = result.get("gaps") or []
    if gaps:
        L.append("| gap_id | type | db/cluster | detail |")
        L.append("|-|-|-|-|")
        for g in gaps:
            L.append(f"| {g.get('gap_id')} | {g.get('type')} | {g.get('db') or g.get('cluster_id') or '-'} | {_md_escape(g.get('detail'))[:160]} |")
        L.append("")
    L.append("## 3. 查询适配（adapted / copied）")
    L.append("")
    L.append(f"基准查询：`{_md_escape(result.get('queries', {}).get('base_query', ''))[:160]}`")
    L.append("")
    L.append("| query_id | db | adaptation | markers/tokens 证据 |")
    L.append("|-|-|-|-|")
    for q in (result.get("queries") or {}).get("queries") or []:
        ev = q.get("evidence") or {}
        evs = []
        if ev.get("markers_found"):
            evs.append("markers=" + ",".join(ev["markers_found"][:6]))
        if ev.get("token_jaccard_vs_base") is not None:
            evs.append(f"tokens_jaccard={ev['token_jaccard_vs_base']}")
        if ev.get("tokens_differ_from_base") is not None:
            evs.append(f"differ={ev['tokens_differ_from_base']}")
        if ev.get("declared") is not None:
            evs.append(f"declared={ev['declared']}")
        L.append(f"| {q.get('query_id')} | {q.get('db')} | {q.get('adaptation')} | {'; '.join(evs) or '-'} |")
    L.append("")
    L.append("## 4. 去重日志（并查集 + 规则码）")
    L.append("")
    ds = (result.get("dedup") or {}).get("summary") or {}
    L.append(f"- 输入记录 {ds.get('input_records')} → 合并后 {ds.get('clusters')} 簇；接受边 {ds.get('edges_accepted')} 条")
    L.append("- 规则命中：" + "，".join(f"{k}={v}" for k, v in (ds.get("rules") or {}).items() if v) if ds.get("rules") else "- 规则命中：-")
    L.append("- 拒绝候选：" + ("，".join(f"{k}={v}" for k, v in (ds.get("rejections") or {}).items()) or "无"))
    L.append("")
    edges = (result.get("dedup") or {}).get("edges") or []
    if edges:
        L.append("| 规则 | 分数 | 合并记录对 | 簇 |")
        L.append("|-|-|-|-|")
        for e in edges:
            L.append(f"| {e.get('rule')} | {e.get('score')} | {', '.join(e.get('record_keys') or [])} | {e.get('cluster_id')} |")
        L.append("")
    L.append("## 5. 字段合并与冲突")
    L.append("")
    conflicts = result.get("conflicts") or []
    if conflicts:
        L.append(f"共 {len(conflicts)} 条字段冲突（major="
                 f"{sum(1 for c in conflicts if c.get('severity') == 'major')}），全部逐条记录，不取平均：")
        L.append("")
        L.append("| conflict_id | 记录 | 字段 | 选用值(来源) | 备选值(来源) | 规则 | 级别 |")
        L.append("|-|-|-|-|-|-|-|")
        for c in conflicts:
            alts = "; ".join(f"{_md_escape(a.get('value'))[:60]}({a.get('db')})" for a in c.get("alternatives") or [])
            L.append(f"| {c.get('conflict_id')} | {c.get('record_id')} | {c.get('field')} | "
                     f"{_md_escape(c.get('chosen'))[:60]}({c.get('chosen_from', {}).get('db')}) | "
                     f"{alts[:140]} | {c.get('rule')} | {c.get('severity')} |")
    else:
        L.append("无字段冲突。")
    L.append("")
    L.append("## 6. 字段三态（missing / unknown / not_applicable）")
    L.append("")
    ft = s.get("field_state_totals") or {}
    L.append(f"- 合并后字段单元：present={ft.get('present', 0)}, unknown={ft.get('unknown', 0)}, "
             f"missing={ft.get('missing', 0)}, not_applicable={ft.get('not_applicable', 0)}")
    L.append("- 每库 × 每字段的三态矩阵见 `coverage_by_db.md`；unknown=原始键存在但值不可解析，missing=原始记录无该键，not_applicable=按文献类型不适用。")
    L.append("")
    L.append("## 7. 逐库贡献矩阵")
    L.append("")
    L.append("| 库 | records_raw | clusters_contributed | unique_to_db | shared | fields_won_total |")
    L.append("|-|-|-|-|-|-|")
    per = (result.get("db_contribution") or {}).get("per_db") or {}
    for db in sorted(per):
        c = per[db]
        L.append(f"| {db} | {c.get('records_raw')} | {c.get('clusters_contributed')} | "
                 f"{c.get('clusters_unique_to_db')} | {c.get('clusters_shared')} | {sum((c.get('fields_won') or {}).values())} |")
    L.append("")
    only = []
    for db in sorted(per):
        for rid in per[db].get("single_db_only_record_ids") or []:
            only.append(f"{rid}({db})")
    L.append("只在单库收录的合并记录：" + ("，".join(only) if only else "无"))
    L.append("")
    L.append("## 8. 参考集覆盖率与漏检分类")
    L.append("")
    rcs = result.get("reference_coverage") or []
    if rcs:
        for rs in rcs:
            L.append(f"### {rs.get('set_name')}")
            L.append("")
            L.append(f"- 参考记录 {rs.get('reference_count')} 条，usable {rs.get('usable_refs')} 条，命中 {rs.get('matched')} 条，"
                     f"coverage={rs.get('coverage')}（分母为冻结参考集，非结果集）")
            if rs.get("miss_class_counts"):
                L.append("- 漏检候选分类计数：" + "，".join(f"{k}={v}" for k, v in rs["miss_class_counts"].items()))
            for pr in rs.get("per_reference") or []:
                if not pr.get("matched"):
                    L.append(f"  - 漏检 {pr.get('ref_id')}《{_md_escape(pr.get('title'))[:60]}》 → 候选类 `{pr.get('candidate_class')}`；证据 `{json.dumps(pr.get('evidence'), ensure_ascii=False)}`")
            L.append("")
    else:
        L.append("输入未提供冻结参考集，未计算覆盖率（不凭空估计）。")
        L.append("")
    L.append("## 9. 增量 / 迭代")
    L.append("")
    inc = result.get("incremental")
    if inc:
        L.append(f"- 状态序列：" + " → ".join(f"{x['name']}({x['n']})" for x in inc.get("states") or []))
        for d in inc.get("diffs") or []:
            L.append(f"- {d.get('from_state')} → {d.get('to_state')}：previous_n={d.get('previous_n')}, current_n={d.get('current_n')}, "
                     f"matched={d.get('matched_n')}, new={d.get('new_n')}, removed={d.get('removed_n')}")
            for x in d.get("new") or []:
                L.append(f"  - new: {x.get('record_id')}《{_md_escape(x.get('title'))[:60]}》 {x.get('doi') or ''}")
            for x in d.get("removed") or []:
                L.append(f"  - removed: {x.get('record_id')}《{_md_escape(x.get('title'))[:60]}》")
    else:
        L.append("输入未包含增量/导入状态。")
    it = result.get("iterations")
    if it:
        L.append("")
        L.append(f"- 迭代轮次：{it.get('n_rounds')} 轮；" + "；".join(
            f"{r['round']}:{r['name']} queries={r['n_queries_declared']} record_mentions={r['n_record_mentions']}"
            for r in it.get("rounds") or []))
    L.append("")
    L.append("## 10. 撤回与编码修复")
    L.append("")
    rets = result.get("retractions") or []
    if rets:
        for r in rets:
            ev = (r.get("retraction") or {}).get("evidence") or []
            L.append(f"- 撤回标记：{r.get('record_id')}《{_md_escape(r.get('title'))[:60]}》 证据字段={[e.get('field') for e in ev]}；"
                     f"冲突={((r.get('retraction') or {}).get('conflict_with_non_retracted_sources'))}（记录保留并标明，不静默丢弃）")
    else:
        L.append("- 未检测到撤回标记。")
    reps = result.get("encoding_repairs") or []
    if reps:
        L.append(f"- 编码/文本修复 {len(reps)} 处：")
        for rp in reps[:30]:
            L.append(f"  - {rp.get('db')}/{rp.get('record_key')}: {rp.get('action')} `{_clean_str(rp.get('before'))[:50]}` → `{_clean_str(rp.get('after'))[:50]}`"
                     + ("（未修复）" if rp.get("unresolved") else ""))
    else:
        L.append("- 无需编码/文本修复。")
    L.append("")
    L.append("## 11. 仲裁队列（人工入口）")
    L.append("")
    arb = result.get("arbitration_queue") or []
    if arb:
        L.append("| queue_id | 优先级 | 类型 | 关联簇 | 问题 |")
        L.append("|-|-|-|-|-|")
        for a in arb:
            L.append(f"| {a.get('queue_id')} | {a.get('priority')} | {a.get('type')} | {','.join(a.get('cluster_ids') or []) or '-'} | {_md_escape(a.get('question'))[:120]} |")
    else:
        L.append("无待仲裁项。")
    L.append("")
    L.append("## 12. 局限")
    L.append("")
    for x in result.get("limits") or []:
        L.append(f"- {x}")
    L.append("")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# validate：20 项不变量
# ---------------------------------------------------------------------------
def validate_result(case, result, case_path=None):
    checks = []
    errors = []
    warnings = []

    def chk(name, fn):
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, f"exception: {type(e).__name__}: {e}"
        if not ok:
            errors.append({"check": name, "detail": detail})
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    def _sections():
        need = ["case_id", "status", "overall", "summary", "databases", "merged_records",
                "dedup", "conflicts", "arbitration_queue", "db_contribution", "gaps",
                "conservation", "uncertainty", "changes", "sources", "method",
                "output_contract", "report_markdown"]
        miss = [k for k in need if k not in result]
        return (not miss), ("missing=" + ",".join(miss) if miss else "all present")

    def _status():
        return result.get("status") in ("success", "partial", "error", "empty"), result.get("status")

    def _overall():
        overall = result.get("overall")
        if overall not in ("complete", "incomplete"):
            return False, overall
        if overall == "complete":
            if result.get("status") != "success":
                return False, f"overall=complete but status={result.get('status')}"
            bad = [db for db, h in (result.get("databases") or {}).items() if h.get("status") != "ok"]
            if bad:
                return False, f"overall=complete but non-ok dbs: {bad}"
            if any(g.get("type") in ("db_partial_page", "encoding_unresolved", "duplicate_doi_conflict",
                                     "missing_critical_field", "retraction_conflict")
                   for g in result.get("gaps") or []):
                return False, "overall=complete but blocking gaps present"
        return True, f"overall={overall}, status={result.get('status')}"

    def _case_id():
        v = result.get("case_id")
        return isinstance(v, str) and len(v.strip()) > 0, v

    def _conservation():
        c = result.get("conservation") or {}
        return bool(c.get("ok")) and bool(c.get("all_input_records_accounted_once")), \
            {"ok": c.get("ok"), "accounted": c.get("all_input_records_accounted_once")}

    def _merged_shape():
        merged = result.get("merged_records") or []
        ids = [m.get("record_id") for m in merged]
        cids = [m.get("cluster_id") for m in merged]
        if len(ids) != len(set(ids)) or len(cids) != len(set(cids)):
            return False, "duplicate record_id/cluster_id"
        for m in merged:
            if not m.get("sources"):
                return False, f"{m.get('record_id')} has no sources"
            conf = m.get("merge_confidence")
            if not isinstance(conf, (int, float)) or not (0.0 <= conf <= 1.0):
                return False, f"{m.get('record_id')} bad confidence {conf}"
        return True, f"{len(merged)} merged records"

    def _field_states():
        merged = result.get("merged_records") or []
        for m in merged:
            fs = m.get("field_states") or {}
            if set(fs.keys()) != set(CANONICAL_FIELDS):
                return False, f"{m.get('record_id')} field_states keys mismatch"
            for f in CANONICAL_FIELDS:
                st = fs[f]
                if st.get("state") not in STATES:
                    return False, f"{m.get('record_id')}.{f} state={st.get('state')}"
                if sum((st.get("source_counts") or {}).values()) != len(m.get("sources") or []):
                    return False, f"{m.get('record_id')}.{f} source_counts sum mismatch"
        return True, "field_states valid"

    def _present_values():
        for m in (result.get("merged_records") or []):
            for f in CANONICAL_FIELDS:
                st = m["field_states"][f]["state"]
                if st == "present":
                    if m.get(f) is None:
                        return False, f"{m['record_id']}.{f} present but value None"
                    pv = (m.get("provenance") or {}).get(f) or {}
                    if pv.get("value") != m.get(f):
                        return False, f"{m['record_id']}.{f} value != provenance.value"
                else:
                    if m.get(f) is not None:
                        return False, f"{m['record_id']}.{f} non-present but value not None"
        return True, "values consistent with states"

    def _provenance():
        for m in (result.get("merged_records") or []):
            sids = {(s.get("db"), s.get("record_id")) for s in m.get("sources") or []}
            for f in CANONICAL_FIELDS:
                if m["field_states"][f]["state"] != "present":
                    continue
                fs = m.get("field_sources", {}).get(f) or {}
                if fs.get("db") not in m.get("source_dbs", []):
                    return False, f"{m['record_id']}.{f} field_source db not in sources"
                if (fs.get("db"), fs.get("record_id")) not in sids:
                    return False, f"{m['record_id']}.{f} field_source record not in sources"
                chosen = ((m.get("provenance") or {}).get(f) or {}).get("chosen") or {}
                if not chosen.get("path") or not chosen.get("record_id"):
                    return False, f"{m['record_id']}.{f} provenance missing path/record_id"
        return True, "provenance points to real sources"

    def _dedup_log():
        dedup = result.get("dedup") or {}
        cids = {m.get("cluster_id") for m in result.get("merged_records") or []}
        for e in dedup.get("edges") or []:
            if e.get("rule") not in DEDUP_RULE_CODES:
                return False, f"bad rule code {e.get('rule')}"
            if e.get("cluster_id") not in cids:
                return False, f"edge cluster {e.get('cluster_id')} not in merged"
            if len(e.get("record_keys") or []) != 2:
                return False, "edge without 2 record_keys"
        for r in dedup.get("rejections") or []:
            if r.get("code") not in DEDUP_REJECT_CODES + ["AMBIGUOUS_TITLE_MATCH"]:
                return False, f"bad reject code {r.get('code')}"
        # 被拒绝合并的记录对不得经由传递合并落入同一簇
        key_cluster = {}
        for m in result.get("merged_records") or []:
            for s in m.get("sources") or []:
                key_cluster[f"{s.get('db')}::{s.get('record_id')}"] = m.get("cluster_id")
        for r in dedup.get("rejects") or []:
            if r.get("code") not in DEDUP_REJECT_CODES + ["AMBIGUOUS_TITLE_MATCH"]:
                return False, f"bad reject code {r.get('code')}"
            ks = r.get("record_keys") or []
            if len(ks) == 2 and key_cluster.get(ks[0]) and key_cluster.get(ks[0]) == key_cluster.get(ks[1]):
                return False, f"rejected pair {ks} merged into same cluster {key_cluster.get(ks[0])}"
        return True, f"{len(dedup.get('edges') or [])} edges, {len(dedup.get('rejects') or [])} rejections"

    def _conflicts():
        by_cid = {m["cluster_id"]: m for m in (result.get("merged_records") or [])}
        seen = set()
        for c in (result.get("conflicts") or []):
            if c.get("conflict_id") in seen:
                return False, f"duplicate conflict_id {c.get('conflict_id')}"
            seen.add(c.get("conflict_id"))
            if c.get("severity") not in ("major", "minor"):
                return False, f"bad severity {c.get('severity')}"
            m = by_cid.get(c.get("cluster_id"))
            if not m:
                return False, f"conflict cluster {c.get('cluster_id')} not found"
            if m.get(c.get("field")) != c.get("chosen"):
                return False, f"{c.get('conflict_id')} chosen != merged value"
            if c.get("chosen_from", {}).get("db") not in m.get("source_dbs", []):
                return False, f"{c.get('conflict_id')} chosen_from db not in sources"
            if not c.get("alternatives"):
                return False, f"{c.get('conflict_id')} has no alternatives"
        return True, f"{len(seen)} conflicts consistent"

    def _arbitration():
        seen = set()
        cids = {m["cluster_id"] for m in (result.get("merged_records") or [])}
        for a in (result.get("arbitration_queue") or []):
            if a.get("queue_id") in seen:
                return False, f"duplicate queue_id {a.get('queue_id')}"
            seen.add(a.get("queue_id"))
            if a.get("priority") not in ("P1", "P2", "P3"):
                return False, f"bad priority {a.get('priority')}"
            for cid in a.get("cluster_ids") or []:
                if cid and cid not in cids:
                    return False, f"arbitration references unknown cluster {cid}"
            if not a.get("question"):
                return False, f"{a.get('queue_id')} missing question"
        return True, f"{len(seen)} arbitration items"

    def _queries():
        qobj = result.get("queries") or {}
        per = qobj.get("per_db") or {}
        cnt = {"adapted": 0, "copied": 0, "unknown": 0}
        for q in qobj.get("queries") or []:
            if q.get("adaptation") not in ("adapted", "copied", "unknown"):
                return False, f"bad adaptation {q.get('adaptation')}"
            if q.get("adapted") not in (True, False, None):
                return False, f"bad adapted {q.get('adapted')}"
            if not q.get("db"):
                return False, f"query {q.get('query_id')} missing db"
            cnt[q["adaptation"]] += 1
        for db, d in per.items():
            if d.get("queries") != d.get("adapted", 0) + d.get("copied", 0) + d.get("unknown", 0):
                return False, f"per_db counts mismatch for {db}"
        if qobj.get("count") != len(qobj.get("queries") or []):
            return False, "count != len(queries)"
        return True, f"adapted={cnt['adapted']} copied={cnt['copied']} unknown={cnt['unknown']}"

    def _health():
        h = result.get("databases") or {}
        for db, x in h.items():
            if x.get("status") not in HEALTH_STATES:
                return False, f"{db} status={x.get('status')}"
        for g in result.get("gaps") or []:
            if not g.get("gap_id"):
                return False, "gap without gap_id"
            if g.get("disclosed") is not True:
                return False, f"gap {g.get('gap_id')} not disclosed"
        if any(x.get("status") != "ok" for x in h.values()) and result.get("overall") == "complete":
            return False, "non-ok db but overall=complete"
        if any(g.get("type") == "db_rate_limited" for g in result.get("gaps") or []) and \
                result.get("overall") == "complete":
            return False, "rate_limited gap but overall=complete"
        for m in result.get("merged_records") or []:
            for db in m.get("source_dbs") or []:
                if db not in h and db != "unknown_db":
                    return False, f"source db {db} not in databases health block"
        return True, f"{len(h)} dbs, {len(result.get('gaps') or [])} gaps"

    def _incomplete_disclosed():
        if result.get("overall") == "incomplete":
            if result.get("status") in ("empty", "error"):
                return True, f"status={result.get('status')}"
            return bool(result.get("incomplete_reasons") or result.get("gaps")), \
                result.get("incomplete_reasons")
        return True, "n/a"

    def _refcov():
        for rs in result.get("reference_coverage") or []:
            if rs.get("denominator_note") is None:
                return False, "missing denominator_note"
            usable = rs.get("usable_refs")
            matched = rs.get("matched")
            if usable is None or matched is None or matched > usable:
                return False, f"bad counts usable={usable} matched={matched}"
            exp = round(matched / usable, 4) if usable else None
            if rs.get("coverage") != exp:
                return False, f"coverage {rs.get('coverage')} != {exp}"
            prs = rs.get("per_reference") or []
            if len([x for x in prs if x.get("matched")]) != matched:
                return False, "per_reference matched count mismatch"
            if len(prs) - matched != usable - matched:
                return False, "per_reference length mismatch"
            for x in prs:
                if not x.get("matched") and x.get("candidate_class") not in MISS_CLASSES:
                    return False, f"bad candidate_class {x.get('candidate_class')}"
        return True, f"{len(result.get('reference_coverage') or [])} reference sets"

    def _incremental():
        inc = result.get("incremental")
        if not inc:
            return True, "no incremental"
        for d in inc.get("diffs") or []:
            if d.get("new_n") != len(d.get("new") or []):
                return False, "new_n != len(new)"
            if d.get("removed_n") != len(d.get("removed") or []):
                return False, "removed_n != len(removed)"
            if d.get("matched_n") != len(d.get("matched") or []):
                return False, "matched_n != len(matched)"
            if d.get("previous_n") != (d.get("matched_n") or 0) + (d.get("removed_n") or 0):
                return False, "previous_n != matched+removed"
            if d.get("current_n") != (d.get("matched_n") or 0) + (d.get("new_n") or 0):
                return False, "current_n != matched+new"
        return True, f"{len(inc.get('diffs') or [])} diffs balanced"

    def _retract():
        merged = result.get("merged_records") or []
        ret_ids = {m["record_id"] for m in merged if m.get("retracted")}
        listed = {r.get("record_id") for r in (result.get("retractions") or [])}
        if ret_ids != listed:
            return False, f"retraction list mismatch {ret_ids} vs {listed}"
        if ret_ids:
            gap_types = {g.get("type") for g in result.get("gaps") or []}
            if not (gap_types & {"retracted", "retraction_conflict"}):
                return False, "retracted records but no retraction gap disclosed"
            for m in merged:
                if m.get("retracted"):
                    ev = (m.get("retraction") or {}).get("evidence") or []
                    if not ev:
                        return False, f"{m['record_id']} retracted without evidence"
        return True, f"{len(ret_ids)} retracted records disclosed"

    def _contract():
        keys = _contract_keys((case or {}).get("output_contract") if isinstance(case, dict) else None)
        if not keys:
            return True, "no contract keys declared"
        miss = [k for k in keys if k not in result]
        if miss:
            return False, f"contract keys not mirrored at top level: {miss}"
        oc = result.get("output_contract") or {}
        miss2 = [k for k in keys if k not in oc]
        if miss2:
            return False, f"output_contract missing keys: {miss2}"
        for k in keys:
            v = oc.get(k)
            if isinstance(v, dict) and v.get("status") == "not_produced":
                return False, f"contract key {k} not produced"
        return True, f"{len(keys)} contract keys mirrored"

    def _summary():
        s = result.get("summary") or {}
        merged = result.get("merged_records") or []
        if s.get("merged_records") != len(merged):
            return False, f"summary.merged_records={s.get('merged_records')} != {len(merged)}"
        if s.get("input_records") != sum((s.get("input_records_by_db") or {}).values()):
            return False, "summary.input_records != sum(input_records_by_db)"
        if (s.get("input_records") or 0) - (s.get("merged_records") or 0) != (s.get("duplicates_removed") or 0):
            return False, "input - merged != duplicates_removed"
        if (s.get("arbitration_queue_size") or 0) != len(result.get("arbitration_queue") or []):
            return False, "arbitration_queue_size != len(arbitration_queue)"
        if (s.get("gaps_total") or 0) != len(result.get("gaps") or []):
            return False, "gaps_total != len(gaps)"
        return True, "summary counts consistent with arrays"

    chk("sections_present", _sections)
    chk("status_enum", _status)
    chk("overall_consistent_with_health", _overall)
    chk("case_id_nonempty", _case_id)
    chk("input_conservation", _conservation)
    chk("merged_records_shape", _merged_shape)
    chk("field_states_valid", _field_states)
    chk("present_values_match_states", _present_values)
    chk("provenance_points_to_sources", _provenance)
    chk("dedup_rule_codes_valid", _dedup_log)
    chk("conflicts_consistent", _conflicts)
    chk("arbitration_valid", _arbitration)
    chk("query_adaptation_flags_valid", _queries)
    chk("db_health_and_gaps_consistent", _health)
    chk("overall_incomplete_reason_disclosed", _incomplete_disclosed)
    chk("reference_coverage_math", _refcov)
    chk("incremental_diff_balanced", _incremental)
    chk("retraction_evidence_disclosed", _retract)
    chk("output_contract_mirrored", _contract)
    chk("summary_counts_consistent", _summary)
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "errors": errors,
            "warnings": warnings, "case_path": case_path}


# ---------------------------------------------------------------------------
# 安全入口（永不抛异常；失败写诚实 result.json）
# ---------------------------------------------------------------------------
def _skeleton_result(case_id):
    return {
        "case_id": case_id or "unknown-case", "status": "error", "overall": "incomplete",
        "schema_version": SCHEMA,
        "engine": {"name": ENGINE_NAME, "version": VERSION, "policy_version": POLICY_VERSION,
                   "field_map_version": FIELD_MAP_VERSION},
        "generated_at": _now(), "started_at": _now(),
        "errors": [], "warnings": [], "incomplete_reasons": ["input_error"],
        "summary": {"input_records": 0, "clusters": 0, "merged_records": 0, "overall": "incomplete",
                    "field_state_totals": {s: 0 for s in STATES}},
        "databases": {}, "queries": {"count": 0, "queries": [], "per_db": {}, "base_query": "", "rule": ""},
        "merged_records": [], "dedup": {"summary": {}, "edges": [], "rejections": []},
        "conflicts": [], "arbitration_queue": [],
        "db_contribution": {"per_db": {}, "note": ""}, "reference_coverage": [],
        "incremental": None, "iterations": None, "gaps": [], "retractions": [],
        "encoding_repairs": [],
        "field_state_summary": {"totals": {s: 0 for s in STATES}, "per_record": {}},
        "conservation": {"ok": True, "all_input_records_accounted_once": True,
                         "input_records": 0, "clusters": 0, "merged_records": 0,
                         "cluster_member_sum": 0, "note": "error skeleton"},
        "validation": None, "uncertainty": [], "changes": [], "sources": [],
        "limits": ["运行失败：见 errors；未产生任何合并结果，未补造任何数据。"],
        "method": {"engine": {"name": ENGINE_NAME, "version": VERSION, "schema": SCHEMA},
                   "policy": {"source": "builtin", "applied": False},
                   "field_map": {"version": FIELD_MAP_VERSION, "source": "builtin"}},
        "output_contract": {}, "artifacts": {}, "report_markdown": "",
    }


def error_result(case_id, messages, case_path=None, out_dir=None):
    r = _skeleton_result(case_id)
    r["errors"] = list(messages)
    r["uncertainty"] = [{"id": "U01", "topic": "input_error",
                         "detail": "; ".join(str(m) for m in messages)}]
    if case_path:
        r["sources"] = [{"id": "S1", "path": os.path.abspath(case_path), "sha256": None,
                         "role": "case_input", "exists": os.path.exists(case_path)}]
    r["report_markdown"] = ("# 多数据库联合检索合并报告（mergekit）\n\n- case_id: `%s`\n"
                            "- status: `error`；overall: `incomplete`\n\n## 错误\n\n%s\n"
                            % (r["case_id"], "\n".join(f"- {m}" for m in messages)))
    if out_dir:
        try:
            os.makedirs(out_dir, exist_ok=True)
            write_outputs(r, [], {"summary": {}}, {}, out_dir)
            with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(r["report_markdown"])
            val = validate_result({}, r, case_path)
            r["validation"] = {"ok": val["ok"], "n_checks": len(val["checks"]),
                               "failed": [c["name"] for c in val["checks"] if not c["ok"]],
                               "errors": val["errors"]}
            write_result_files(r, out_dir, val)
        except Exception as e:
            r["errors"].append("write error result failed: %s" % e)
    return r


def run_from_path(case_path=None, input_dir="/input", out_dir="/app/output",
                  policy_path=None, field_map_path=None):
    """永不抛异常；返回 (result, validation, ctx_out)"""
    try:
        path = case_path
        if not path or not os.path.exists(path):
            alt = os.path.join(input_dir or "", "case.json")
            if path and path != alt and os.path.exists(alt):
                path = alt
        if not path or not os.path.exists(path):
            r = error_result("unknown-case", [f"case.json 不存在: {case_path!r}（也未在 input 目录找到）"],
                             case_path, out_dir)
            return r, _minimal_val(r), {}
        try:
            with open(path, "r", encoding="utf-8", errors="strict") as fh:
                raw = fh.read()
        except UnicodeDecodeError:
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    raw = fh.read()
            except Exception as e:
                r = error_result("unknown-case", [f"case.json 无法读取: {e}"], path, out_dir)
                return r, _minimal_val(r), {}
        try:
            case = json.loads(raw)
        except Exception as e:
            r = error_result("unknown-case", [f"case.json 不是合法 JSON: {e}"], path, out_dir)
            return r, _minimal_val(r), {}
        try:
            return run_pipeline(case, path, input_dir, out_dir, policy_path, field_map_path)
        except Exception as e:
            import traceback
            r = error_result(_case_id(case) if isinstance(case, dict) else "unknown-case",
                             [f"管線异常: {type(e).__name__}: {e}"], path, out_dir)
            r["errors"].append(traceback.format_exc()[-800:])
            return r, _minimal_val(r), {}
    except Exception as e:
        r = error_result("unknown-case", [f"fatal: {e}"], case_path, out_dir)
        return r, _minimal_val(r), {}


def _minimal_val(r):
    return {"ok": True, "checks": [], "errors": [], "warnings": [], "note": "error skeleton"}


def _stable_hash(obj):
    """剔除时间戳与绝对路径后的稳定 hash，用于幂等校验。"""
    def strip(o):
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                if k in ("generated_at", "started_at", "finished_at", "time_utc", "timestamp"):
                    continue
                if k == "artifacts":
                    continue
                out[k] = strip(v)
            return out
        if isinstance(o, list):
            return [strip(x) for x in o]
        return o
    s = json.dumps(strip(obj), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# selftest：合成数据回归 + 边界
# ---------------------------------------------------------------------------
def _case_a():
    return {
        "case_id": "syn-mergekit-001",
        "base_query": "drug X septic shock mortality",
        "research_question": "Does drug X reduce mortality in septic shock?",
        "databases_required": ["crossref", "europepmc", "openalex"],
        "date_range": {"year_min": 2015, "year_max": 2024},
        "output_contract": {
            "merged_records": "合并后记录集",
            "dedup_log": "去重日志",
            "provenance": "字段级来源",
            "conflicts_and_arbitration": "冲突与仲裁队列",
            "coverage": "覆盖率与贡献矩阵",
            "database_health_and_gaps": "数据库健康与缺口",
            "query_plan": "查询适配",
            "uncertainty": "不确定性",
            "report": "报告",
        },
        "databases": {
            "crossref": {
                "status": "ok",
                "queries": [{"query_id": "cr-q1", "query": "drug X septic shock mortality"}],
                "records": [
                    {"doi": "10.1000/a1", "title": "Drug X in septic shock: a randomized trial",
                     "authors": [{"family": "Smith", "given": "J"}], "year": 2020,
                     "journal": "NEJM", "type": "journal-article", "volume": "10", "issue": "2",
                     "pages": "1-9", "abstract": "A randomized trial of drug X."},
                    {"doi": "10.1000/b1", "title": "Drug X pharmacokinetics",
                     "authors": ["Lee K"], "year": 2019, "type": "journal-article"},
                    {"title": "Drug X &amp; sepsis â€” outcomes", "authors": ["Wang, L"],
                     "year": 2021, "type": "journal-article",
                     "abstract": "<jats:p>Drug X reduces cytokine release.</jats:p>"},
                    {"title": "Retracted: Drug X mortality trial", "authors": ["Doe, A"],
                     "year": 2022, "type": "journal-article"},
                ],
            },
            "europepmc": {
                "status": "ok",
                "queries": [{"query_id": "epmc-q1",
                             "query": "TITLE-ABS-KEY(\"drug X\" AND mortality) AND SRC:MED"}],
                "records": [
                    {"id": "epmc-1", "doi": "https://doi.org/10.1000/a1",
                     "title": "Drug X in septic shock: a randomized trial.",
                     "authorString": "Smith J; Brown M", "pubYear": "2020",
                     "journalTitle": "N Engl J Med", "pmid": "12345678",
                     "abstract": "A randomized trial of drug X in 200 adults."},
                    {"id": "epmc-2", "doi": "10.1000/c9",
                     "title": "Drug X in septic shock: a randomized trial",
                     "authors": ["Smith J"], "year": 2020, "pmid": "999"},
                    {"id": "epmc-3", "title": "Drug X pharmacokinetics",
                     "authors": ["Lee K"], "year": 2019, "volume": "5", "pages": "10-20",
                     "abstract": "PK study"},
                    {"id": "epmc-4", "title": "Unrelated marine algae study",
                     "authors": ["Green, T"], "year": 2018, "type": "journal-article"},
                    {"id": "epmc-5", "title": "Preprint on Drug X mechanisms",
                     "authors": ["Kim, S"], "year": 2023, "type": "preprint",
                     "abstract": "Mechanism study"},
                    {"id": "epmc-6", "title": "Drug X quality of life study",
                     "authors": ["Park, H"], "year": "in press", "doi": "not-a-doi",
                     "type": "journal-article", "abstract": "N/A"},
                ],
            },
            "openalex": {
                "status": "rate_limited", "http_status": 429, "error": "Too Many Requests",
                "queries": [{"query_id": "oa-q1", "query": "drug X septic shock"}],
                "records": [],
            },
        },
        "incremental": {
            "previous": [
                {"id": "old1", "title": "Drug X pharmacokinetics", "authors": ["Lee K"],
                 "year": 2019, "doi": "10.1000/b1"},
                {"id": "old2", "title": "Removed paper", "authors": ["Zed"], "year": 2018},
            ],
            "current": [
                {"id": "old1", "title": "Drug X pharmacokinetics", "authors": ["Lee K"],
                 "year": 2019, "doi": "10.1000/b1"},
                {"id": "new1", "title": "Drug X new trial 2024", "authors": ["New, A"],
                 "year": 2024},
            ],
        },
        "references": {"records": [
            {"id": "R1", "doi": "10.1000/a1", "title": "Drug X in septic shock: a randomized trial",
             "authors": ["Smith J"], "year": 2020},
            {"id": "R2", "title": "Old drug X paper", "authors": ["Old"], "year": 2001},
            {"id": "R3", "title": "Zebra unicorn unrelated terms", "authors": ["Q"], "year": 2020},
            {"id": "R4", "usable": False, "exclude_reason": "撤稿",
             "title": "Retracted reference", "authors": ["X"], "year": 2020},
        ]},
    }


def _write_case(tmp, name, case_obj):
    d = os.path.join(tmp, name)
    ind = os.path.join(d, "input")
    outd = os.path.join(d, "output")
    os.makedirs(ind, exist_ok=True)
    p = os.path.join(ind, "case.json")
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(case_obj, fh, ensure_ascii=False, indent=1)
    return p, ind, outd


def _run_syn(tmp, name, case_obj, policy=None, field_map=None):
    p, ind, outd = _write_case(tmp, name, case_obj)
    res, val, ctx = run_from_path(p, ind, outd, policy, field_map)
    return res, val, ctx, p, ind, outd


def selftest(out_dir=None):
    import tempfile
    import shutil
    tmp = out_dir or tempfile.mkdtemp(prefix="mergekit_selftest_")
    os.makedirs(tmp, exist_ok=True)
    checks = {}
    ext = {}
    errors = []
    warnings = []

    def setc(name, cond, detail=""):
        checks[name] = bool(cond)
        if not cond:
            errors.append({"check": name, "detail": str(detail)})

    try:
        reset_field_index()
        # ---------------- Case A: 端到端 ----------------
        caseA = _case_a()
        rA, vA, ctxA, pA, indA, outA = _run_syn(tmp, "caseA", caseA)
        setc("validate_ok", bool(vA.get("ok")), [c["name"] for c in vA.get("checks", []) if not c["ok"]])
        setc("status_partial_due_to_rate_limit", rA["status"] == "partial" and rA["overall"] == "incomplete",
             (rA["status"], rA["overall"]))
        setc("input_count_10", rA["summary"]["input_records"] == 10, rA["summary"]["input_records"])
        setc("merged_count_8", rA["summary"]["merged_records"] == 8, rA["summary"]["merged_records"])
        setc("conservation_ok", rA["conservation"]["ok"] is True, rA["conservation"])
        # 去重
        rules = rA["dedup"]["summary"]["rules"]
        setc("dedup_doi_exact", rules.get("DOI_EXACT", 0) >= 1, rules)
        setc("dedup_title_exact", rules.get("TITLE_EXACT", 0) >= 1, rules)
        setc("dedup_doi_conflict_rejected", rA["dedup"]["summary"]["rejections"].get("DOI_CONFLICT", 0) >= 1,
             rA["dedup"]["summary"]["rejections"])
        arb_types = [a["type"] for a in rA["arbitration_queue"]]
        setc("doi_conflict_arbitration", "DOI_CONFLICT" in arb_types, arb_types)
        # 找合并记录（按来源记录定位，避免同标题不同 DOI 的记录互相覆盖）
        by_source = {}
        by_title = {}
        for m in rA["merged_records"]:
            for s in m["sources"]:
                by_source[(s["db"], s["record_id"])] = m
            t = m.get("title") or ""
            if sum(1 for x in rA["merged_records"] if (x.get("title") or "") == t) == 1:
                by_title[t] = m
        m_a1 = by_source.get(("crossref", "r1"))
        setc("merged_a1_two_sources", bool(m_a1) and len(m_a1["source_dbs"]) == 2 and
             set(m_a1["source_dbs"]) == {"crossref", "europepmc"}, m_a1 and m_a1["source_dbs"])
        # 字段级优先级 + 冲突记录
        if m_a1:
            setc("authors_conflict_major_logged",
                 any(c["field"] == "authors" and c["severity"] == "major" and c["record_id"] == m_a1["record_id"]
                     for c in rA["conflicts"]),
                 [c for c in rA["conflicts"] if c.get("record_id") == m_a1["record_id"]])
            setc("authors_chosen_by_priority", (m_a1["field_sources"].get("authors") or {}).get("db") == "crossref",
                 m_a1["field_sources"].get("authors"))
            setc("pmid_from_europepmc", m_a1.get("pmid") == "12345678", m_a1.get("pmid"))
            setc("venue_from_crossref", m_a1.get("venue") == "NEJM" and
                 (m_a1["field_sources"].get("venue") or {}).get("db") == "crossref", m_a1.get("venue"))
            setc("abstract_conflict_minor",
                 any(c["field"] == "abstract" and c["severity"] == "minor" and c["record_id"] == m_a1["record_id"]
                     for c in rA["conflicts"]), "")
            setc("provenance_every_present_has_chosen",
                 all((m_a1["provenance"][f].get("chosen") or {}).get("path") and
                     (m_a1["provenance"][f].get("chosen") or {}).get("raw_value") is not None
                     for f in CANONICAL_FIELDS if m_a1["field_states"][f]["state"] == "present"), "")
        # provenance 路径可解析回原始 case.json
        resolvable = True
        for m in rA["merged_records"]:
            for f in CANONICAL_FIELDS:
                if m["field_states"][f]["state"] == "present":
                    pth = m["provenance"][f]["chosen"]["path"]
                    if _path_get(caseA, pth) is None:
                        resolvable = False
        setc("provenance_paths_resolvable_in_case", resolvable, "")
        # 三态
        m_epmc5 = by_title.get("Preprint on Drug X mechanisms")
        setc("preprint_volume_not_applicable", bool(m_epmc5) and
             m_epmc5["field_states"]["volume"]["state"] == "not_applicable" and
             m_epmc5["field_states"]["pages"]["state"] == "not_applicable",
             m_epmc5 and m_epmc5["field_states"]["volume"])
        m_epmc6 = by_title.get("Drug X quality of life study")
        setc("unknown_state_for_unparseable", bool(m_epmc6) and
             m_epmc6["field_states"]["year"]["state"] == "unknown" and
             m_epmc6["field_states"]["doi"]["state"] == "unknown" and
             m_epmc6["field_states"]["abstract"]["state"] == "unknown" and
             m_epmc6["field_states"]["year"]["state"] != "missing", m_epmc6 and m_epmc6["field_states"]["year"])
        m_b1 = by_title.get("Drug X pharmacokinetics")
        setc("title_exact_merge_fills_volume", bool(m_b1) and m_b1.get("volume") == "5" and
             m_b1.get("pages") == "10-20" and len(m_b1["source_dbs"]) == 2,
             m_b1 and (m_b1.get("volume"), m_b1.get("pages")))
        setc("missing_state_for_absent_field", bool(m_b1) and
             m_b1["field_states"]["pmid"]["state"] == "missing", m_b1 and m_b1["field_states"]["pmid"])
        # 编码修复
        m_moji = by_title.get("Drug X & sepsis — outcomes")
        acts = {r["action"] for r in rA["encoding_repairs"]}
        setc("encoding_mojibake_repaired", bool(m_moji), list(by_title.keys()))
        setc("encoding_html_unescape", "html_unescape" in acts, acts)
        setc("encoding_latin1_to_utf8", "mojibake_latin1_to_utf8" in acts, acts)
        setc("encoding_strip_html", "strip_html_tags" in acts, acts)
        # 撤回
        setc("retracted_flagged_and_kept",
             any(m.get("retracted") for m in rA["merged_records"]) and
             any(m.get("title", "").startswith("Retracted:") for m in rA["merged_records"]), "")
        gap_types = {g["type"] for g in rA["gaps"]}
        setc("gap_retracted_disclosed", "retracted" in gap_types, gap_types)
        setc("gap_rate_limited_disclosed", "db_rate_limited" in gap_types, gap_types)
        setc("gap_duplicate_doi_conflict", "duplicate_doi_conflict" in gap_types, gap_types)
        setc("openalex_health_rate_limited", rA["databases"]["openalex"]["status"] == "rate_limited",
             rA["databases"]["openalex"])
        # 查询适配
        qa = rA["queries"]
        setc("queries_copied_one", qa["count"] == 3 and sum(1 for q in qa["queries"] if q["adapted"] is False) == 1,
             [(q["query_id"], q["adaptation"]) for q in qa["queries"]])
        setc("queries_adapted_two", sum(1 for q in qa["queries"] if q["adapted"] is True) == 2,
             [(q["query_id"], q["adaptation"]) for q in qa["queries"]])
        setc("query_marker_evidence", any("title-abs-key" in (q["evidence"].get("markers_found") or [])
                                          for q in qa["queries"]), "")
        # 贡献矩阵
        per = rA["db_contribution"]["per_db"]
        setc("contribution_crossref_unique_2", per.get("crossref", {}).get("clusters_unique_to_db") == 2,
             per.get("crossref"))
        setc("contribution_europepmc_unique_4", per.get("europepmc", {}).get("clusters_unique_to_db") == 4,
             per.get("europepmc"))
        setc("single_db_only_listed", len(per.get("crossref", {}).get("single_db_only_record_ids") or []) == 2, "")
        # 参考集覆盖率
        rc = rA["reference_coverage"][0]
        setc("reference_usable_3_matched_1", rc["usable_refs"] == 3 and rc["matched"] == 1,
             (rc["usable_refs"], rc["matched"]))
        setc("reference_coverage_03333", rc["coverage"] == 0.3333, rc["coverage"])
        cls = {x["ref_id"]: x.get("candidate_class") for x in rc["per_reference"] if not x["matched"]}
        setc("reference_miss_time_window", cls.get("R2") == "time_window", cls)
        setc("reference_miss_query_vocab", cls.get("R3") == "query_vocab", cls)
        setc("reference_excluded_respected", len(rc["excluded_refs"]) == 1 and rc["excluded_refs"][0]["ref_id"] == "R4",
             rc["excluded_refs"])
        # 增量
        inc = rA["incremental"]
        setc("incremental_diff_counts",
             inc and inc["diffs"][0]["new_n"] == 1 and inc["diffs"][0]["removed_n"] == 1 and
             inc["diffs"][0]["matched_n"] == 1, inc and inc["diffs"][0])
        # 契约
        contract_keys = list(caseA["output_contract"].keys())
        setc("contract_mirrored", all(k in rA and k in rA["output_contract"] for k in contract_keys),
             [k for k in contract_keys if k not in rA or k not in rA["output_contract"]])
        setc("contract_report_is_markdown", isinstance(rA["output_contract"].get("report"), str) and
             len(rA["output_contract"]["report"]) > 100, "")
        # 幂等
        h1 = _stable_hash(rA)
        rA2, vA2, _ = run_from_path(pA, indA, outA)
        h2 = _stable_hash(rA2)
        setc("idempotent_hash_equal", h1 == h2, (h1[:12], h2[:12]))
        # 文件写出
        files_ok = all(os.path.exists(os.path.join(outA, f)) for f in
                       ["result.json", "merged.json", "merged.csv", "provenance.json",
                        "merge_audit.json", "arbitration_queue.json", "report.md",
                        "coverage_by_db.md", "validation.json"])
        setc("output_files_written", files_ok, sorted(os.listdir(outA)) if os.path.isdir(outA) else [])

        # ---------------- 边界 ----------------
        # 空集
        rE, vE, _, _, _, _ = _run_syn(tmp, "empty", {"case_id": "empty-1", "databases": {}})
        setc("empty_case_status", rE["status"] == "empty" and rE["overall"] == "incomplete" and vE["ok"],
             (rE["status"], vE["ok"]))
        # 缺失 case 文件
        rM, vM, _ = run_from_path(os.path.join(tmp, "nope", "case.json"),
                                  os.path.join(tmp, "nope"), os.path.join(tmp, "nope_out"))
        setc("missing_case_honest_error", rM["status"] == "error" and bool(rM["errors"]), rM["errors"])
        # 非法 JSON
        badp = os.path.join(tmp, "bad.json")
        with open(badp, "w", encoding="utf-8") as fh:
            fh.write("{not valid json")
        rB, _, _ = run_from_path(badp, tmp, os.path.join(tmp, "bad_out"))
        setc("invalid_json_honest_error", rB["status"] == "error", rB["errors"])
        # 缺字段不崩
        case_mf = {"case_id": "mf-1", "databases": {"crossref": {"status": "ok", "records": [
            {"title": "Only a title without any metadata"}]}}}
        rMF, vMF, _, _, _, _ = _run_syn(tmp, "missing_fields", case_mf)
        setc("missing_fields_no_crash", rMF["summary"]["merged_records"] == 1 and vMF["ok"],
             [c["name"] for c in vMF["checks"] if not c["ok"]])
        setc("missing_critical_field_queued",
             any(a["type"] == "MISSING_CRITICAL_FIELD" for a in rMF["arbitration_queue"]) and
             any(g["type"] == "missing_critical_field" for g in rMF["gaps"]), rMF["gaps"])
        # 10 个库同标题同作者同年 → 1 簇 + 确定性
        dbs = {}
        for i in range(10):
            dbs[f"db{i}"] = {"status": "ok", "records": [
                {"title": "Identical deterministic title for tie testing",
                 "authors": ["Dup, A"], "year": 2021, "abstract": "same"}]}
        case_tie = {"case_id": "tie-1", "databases": dbs}
        rT, vT, _, pT, indT, outT = _run_syn(tmp, "tie10", case_tie)
        setc("ten_dbs_same_title_single_cluster",
             rT["summary"]["merged_records"] == 1 and rT["summary"]["input_records"] == 10 and
             len(rT["merged_records"][0]["source_dbs"]) == 10 and vT["ok"],
             (rT["summary"]["merged_records"], rT["summary"]["input_records"]))
        rT2, _, _ = run_from_path(pT, indT, outT)
        setc("ten_dbs_order_deterministic", _stable_hash(rT) == _stable_hash(rT2), "")
        # 策略覆盖
        pol_path = os.path.join(tmp, "policy_override.json")
        with open(pol_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"version": "3.0.0-test",
                       "field_priority": {"title": ["europepmc", "crossref", "*"]},
                       "dedup": {"year_tolerance": 0}}, fh, ensure_ascii=False)
        rP, vP, _, _, _, _ = _run_syn(tmp, "policy_ok", _case_a(), policy=pol_path)
        m_p = next((m for m in rP["merged_records"]
                    if any(s["db"] == "crossref" and s["record_id"] == "r1" for s in m["sources"])), None)
        setc("policy_override_applied",
             rP["method"]["policy"]["applied"] is True and rP["method"]["policy"]["sha1"] and
             m_p is not None and (m_p["field_sources"]["title"] or {}).get("db") == "europepmc" and vP["ok"],
             (rP["method"]["policy"], m_p and m_p["field_sources"]["title"]))
        pol_bad = os.path.join(tmp, "policy_bad.json")
        with open(pol_bad, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"dedup": {"year_tolerance": "not-an-int"}, "bogus_key": 1}, fh, ensure_ascii=False)
        rPB, vPB, _, _, _, _ = _run_syn(tmp, "policy_bad", _case_a(), policy=pol_bad)
        wt = {w.get("type") for w in rPB["warnings"]}
        setc("policy_invalid_rejected_with_warning",
             "policy_invalid" in wt and "policy_key_ignored" in wt and vPB["ok"], wt)
        # 撤回冲突
        case_rc = {"case_id": "rc-1", "databases": {
            "crossref": {"status": "ok", "records": [
                {"doi": "10.1000/r1", "title": "Trial that was retracted later", "authors": ["Smith, J"],
                 "year": 2020, "type": "journal-article", "retracted": True,
                 "update_to": "retraction"}]},
            "europepmc": {"status": "ok", "records": [
                {"doi": "10.1000/r1", "title": "Trial that was retracted later", "authors": ["Smith J"],
                 "year": 2020, "retracted": False}]},
        }}
        rRC, vRC, _, _, _, _ = _run_syn(tmp, "retract_conflict", case_rc)
        setc("retraction_conflict_flagged",
             rRC["summary"]["merged_records"] == 1 and rRC["merged_records"][0]["retracted"] is True and
             any(g["type"] == "retraction_conflict" for g in rRC["gaps"]) and
             any(a["type"] == "RETRACTION_CONFLICT" for a in rRC["arbitration_queue"]) and vRC["ok"],
             rRC["gaps"])
        # 字段变更 + 超时 + 失败 + 分页
        case_h = {"case_id": "h-1", "databases_required": ["db_ok", "db_to", "db_fc", "db_fail", "db_missing"],
                  "databases": {
                      "db_ok": {"status": "ok", "total": 99, "records": [
                          {"title": "Partial page record one", "authors": ["A, B"], "year": 2021}]},
                      "db_to": {"status": "timeout", "error": "Read timed out"},
                      "db_fc": {"status": "field_changed", "error": "schema mismatch: 'primary_location' missing"},
                      "db_fail": {"http_status": 503, "error": "Service Unavailable"},
                  }}
        rH, vH, _, _, _, _ = _run_syn(tmp, "health", case_h)
        gt = {g["type"]: g.get("db") for g in rH["gaps"]}
        setc("health_all_states_classified",
             rH["databases"]["db_to"]["status"] == "timeout" and
             rH["databases"]["db_fc"]["status"] == "field_changed" and
             rH["databases"]["db_fail"]["status"] == "failed" and
             rH["databases"]["db_missing"]["status"] == "failed" and rH["overall"] == "incomplete",
             {k: v["status"] for k, v in rH["databases"].items()})
        setc("health_gaps_disclosed",
             gt.get("db_timeout") == "db_to" and gt.get("db_field_changed") == "db_fc" and
             gt.get("db_unavailable") == "db_fail" and gt.get("expected_db_missing") == "db_missing" and
             gt.get("db_partial_page") == "db_ok" and vH["ok"], gt)
        # 映射词典扩展
        fmap = os.path.join(tmp, "fieldmap.json")
        with open(fmap, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"version": "1.0+test", "aliases": {"title": ["custom_title_xyz"]}}, fh, ensure_ascii=False)
        case_fm = {"case_id": "fm-1", "databases": {"custom": {"status": "ok", "records": [
            {"custom_title_xyz": "Custom alias title here", "authors": ["Z, Q"], "year": 2020}]}}}
        rFM, vFM, _, _, _, _ = _run_syn(tmp, "fieldmap", case_fm, field_map=fmap)
        setc("field_map_extension_applied",
             rFM["merged_records"] and rFM["merged_records"][0]["title"] == "Custom alias title here" and
             rFM["method"]["field_map"]["aliases_added"] >= 1 and vFM["ok"],
             rFM["merged_records"] and rFM["merged_records"][0].get("title"))
        # 额外材料文件
        d_ex = os.path.join(tmp, "extra")
        os.makedirs(os.path.join(d_ex, "input"), exist_ok=True)
        with open(os.path.join(d_ex, "input", "case.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"case_id": "ex-1", "databases": {"crossref": {"status": "ok", "records": [
                {"doi": "10.1000/x1", "title": "Main case record", "authors": ["A, B"], "year": 2020}]}}},
                fh, ensure_ascii=False)
        with open(os.path.join(d_ex, "input", "extra_snapshot.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"databases": {"europepmc": {"status": "ok", "records": [
                {"doi": "10.1000/x1", "title": "Main case record", "authors": ["A B"], "year": 2020},
                {"title": "Extra file only record", "authors": ["C, D"], "year": 2021}]}}},
                fh, ensure_ascii=False)
        rEX, vEX, _ = run_from_path(os.path.join(d_ex, "input", "case.json"),
                                             os.path.join(d_ex, "input"), os.path.join(d_ex, "out"))
        setc("extra_material_file_merged",
             rEX["summary"]["input_records"] == 3 and rEX["summary"]["merged_records"] == 2 and vEX["ok"],
             rEX["summary"].get("input_records"))

        # ---------------- 随包示例一致性 ----------------
        here = os.path.dirname(os.path.abspath(__file__))
        ex_cands = [os.path.join(here, "examples"), os.path.join(os.path.dirname(here), "examples"),
                    os.path.join(os.getcwd(), "examples"), os.path.join(os.getcwd(), "submission_v3", "examples")]
        ex_dir = next((c for c in ex_cands if os.path.isdir(c)), ex_cands[1])
        for nm in ("mini-case-1", "mini-case-2"):
            cp = os.path.join(ex_dir, nm + ".json")
            ep = os.path.join(ex_dir, nm + ".expected.json")
            cond = os.path.exists(cp) and os.path.exists(ep)
            if not cond:
                ext["examples_" + nm] = False
                continue
            with open(cp, encoding="utf-8") as fh:
                cobj = json.load(fh)
            with open(ep, encoding="utf-8") as fh:
                eobj = json.load(fh)
            er, ev, _, _, _, _ = _run_syn(tmp, "ex_" + nm, cobj)
            exp = eobj.get("expect") or {}
            good = True
            details = []
            for k in ("status", "overall", "input_records", "merged_records"):
                if k in exp:
                    got = er["summary"].get(k) if k in ("input_records", "merged_records") else er.get(k)
                    if got != exp[k]:
                        good = False
                        details.append(f"{k}:{got}!={exp[k]}")
            for k, v in (exp.get("dedup_rules") or {}).items():
                if er["dedup"]["summary"]["rules"].get(k, 0) != v:
                    good = False
                    details.append(f"rule {k}:{er['dedup']['summary']['rules'].get(k, 0)}!={v}")
            for g in exp.get("gap_types_include") or []:
                if g not in {x["type"] for x in er["gaps"]}:
                    good = False
                    details.append(f"gap {g} missing")
            for a in exp.get("arbitration_types_include") or []:
                if a not in {x["type"] for x in er["arbitration_queue"]}:
                    good = False
                    details.append(f"arb {a} missing")
            if "queries" in exp:
                got = {"adapted": sum(1 for q in er["queries"]["queries"] if q["adapted"] is True),
                       "copied": sum(1 for q in er["queries"]["queries"] if q["adapted"] is False)}
                if got != exp["queries"]:
                    good = False
                    details.append(f"queries {got}!={exp['queries']}")
            if "reference_coverage" in exp and er["reference_coverage"]:
                rc0 = er["reference_coverage"][0]
                for k, v in exp["reference_coverage"].items():
                    if rc0.get(k) != v:
                        good = False
                        details.append(f"refcov {k}:{rc0.get(k)}!={v}")
            if "incremental" in exp and er["incremental"]:
                d0 = er["incremental"]["diffs"][0]
                for k, v in exp["incremental"].items():
                    if d0.get(k) != v:
                        good = False
                        details.append(f"inc {k}:{d0.get(k)}!={v}")
            if "min_conflicts_major" in exp and er["summary"]["conflicts_major"] < exp["min_conflicts_major"]:
                good = False
                details.append(f"conflicts_major={er['summary']['conflicts_major']}")
            if "min_encoding_repairs" in exp and er["summary"]["encoding_repairs"] < exp["min_encoding_repairs"]:
                good = False
                details.append("encoding_repairs too few")
            for rc in exp.get("record_checks") or []:
                hit = [m for m in er["merged_records"] if rc["title_contains"] in (m.get("title") or "")]
                if not hit:
                    good = False
                    details.append(f"record not found: {rc['title_contains']}")
                elif "state" in rc:
                    st = hit[0]["field_states"].get(rc["field"], {}).get("state")
                    if st != rc["state"]:
                        good = False
                        details.append(f"{rc['field']} state {st}!={rc['state']}")
                elif rc.get("retracted") is not None and bool(hit[0].get("retracted")) != rc["retracted"]:
                    good = False
                    details.append("retracted mismatch")
            if not ev.get("ok"):
                good = False
                details.append("validate failed: " + str([c["name"] for c in ev["checks"] if not c["ok"]]))
            ext["examples_" + nm] = good
            if not good:
                errors.append({"check": "examples_" + nm, "detail": "; ".join(details)})
    except Exception as e:
        import traceback
        checks["selftest_exception"] = False
        errors.append({"check": "selftest_exception", "detail": f"{type(e).__name__}: {e}; {traceback.format_exc()[-400:]}"})

    base_ok = all(checks.values())
    ext_ok = all(ext.values()) if ext else False
    out = {"selftest_ok": bool(base_ok and ext_ok and not errors),
           "checks": checks,
           "extended": ext,
           "errors": errors,
           "warnings": warnings,
           "engine": {"name": ENGINE_NAME, "version": VERSION},
           "out_dir": tmp}
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(prog="mergekit", description="多数据库联合检索合并引擎 mergekit v" + VERSION)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("run", help="读取 case.json 并产出合并结果")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--input", default="/input")
    p.add_argument("--out", default="/app/output")
    p.add_argument("--policy", default=None)
    p.add_argument("--field-map", default=None)
    p = sub.add_parser("validate", help="校验 result.json 的 20 项不变量")
    p.add_argument("--case", default="/input/case.json")
    p.add_argument("--result", default="/app/output/result.json")
    p.add_argument("--out", default="")
    p = sub.add_parser("selftest", help="合成数据回归测试")
    p.add_argument("--out", default=None)
    try:
        args, rest = ap.parse_known_args(argv)
    except SystemExit:
        return 0
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 0
    if not args.cmd:
        print("usage: mergekit.py [run|validate|selftest] ...")
        return 0
    try:
        if args.cmd == "run":
            res, val, ctx = run_from_path(args.case, args.input, args.out, args.policy, args.field_map)
            out = {"case_id": res.get("case_id"), "status": res.get("status"), "overall": res.get("overall"),
                   "input_records": (res.get("summary") or {}).get("input_records"),
                   "merged_records": (res.get("summary") or {}).get("merged_records"),
                   "gaps": (res.get("summary") or {}).get("gaps_total"),
                   "arbitration_queue": (res.get("summary") or {}).get("arbitration_queue_size"),
                   "validation_ok": bool((res.get("validation") or {}).get("ok")),
                   "out": os.path.abspath(args.out), "errors": res.get("errors")}
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return 0
        if args.cmd == "validate":
            case = {}
            try:
                if os.path.exists(args.case):
                    with open(args.case, encoding="utf-8", errors="replace") as fh:
                        case = json.load(fh)
            except Exception:
                case = {}
            result = {}
            if os.path.exists(args.result):
                try:
                    with open(args.result, encoding="utf-8", errors="replace") as fh:
                        result = json.load(fh)
                except Exception as e:
                    result = _skeleton_result("unreadable")
                    result["errors"] = [f"result.json 不是合法 JSON: {e}"]
            else:
                result = _skeleton_result("missing")
                result["errors"] = [f"result.json 不存在: {args.result}"]
            val = validate_result(case if isinstance(case, dict) else {}, result, args.case)
            if args.out:
                _write_json(args.out, val)
                print(json.dumps({"ok": val["ok"], "out": os.path.abspath(args.out),
                                  "failed": [c["name"] for c in val["checks"] if not c["ok"]]},
                                 ensure_ascii=False, indent=1))
            else:
                print(json.dumps(val, ensure_ascii=False, indent=1))
            return 0
        if args.cmd == "selftest":
            out = selftest(args.out)
            print(json.dumps(out, ensure_ascii=False, indent=1))
            return 0
    except Exception as e:
        import traceback
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}",
                          "trace": traceback.format_exc()[-500:]}, ensure_ascii=False))
        return 0
    print("unknown command:", args.cmd)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(argv=sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as _e:  # 退出码恒 0
        print(json.dumps({"ok": False, "fatal": str(_e)}, ensure_ascii=False))
        sys.exit(0)
