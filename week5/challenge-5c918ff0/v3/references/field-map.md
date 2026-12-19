# 字段映射词典 v1 与三态语义（field-map）

本文件是 `mergekit.py` 内置字段别名词典（`FIELD_MAP_VERSION = "1.0"`）的可读版本，说明「原始响应里的键 → 18 个规范字段」如何映射、如何判定状态，以及如何用 `--field-map` 在不改内置词典的前提下扩展。

## 1. 匹配方式

- 原始键名先经 `compact`：`casefold()` 后去掉空格、下划线、连字符、点号、冒号、斜杠。因此 `journal_title`、`journalTitle`、`journal-title` 命中同一个别名。
- 词典大小写不敏感；同一原始记录内若多个键映射到同一规范字段，取 JSON 中出现较早者。
- 未命中词典的键不会被丢弃：原样保留在输入的来源路径中（`sources[].path` 可回查），但不参与合并与 `field_states` 统计。

## 2. 18 个规范字段与代表性别名

| 规范字段 | 含义 | 代表性别名（节选，完整见 `mergekit.py` 的 `FIELD_ALIASES`） |
|-|-|-|
| `title` | 标题 | title, article-title, display_name, primary_title, ti, 标题, 题名 |
| `authors` | 作者列表 | authors, author_list, creators, author_names, byline, authorString, authorList, author_string, 作者 |
| `year` | 出版年 | year, publication_year, pub_year, issued, pubYear, date, publication_date, 出版年 |
| `venue` | 期刊/会议/来源 | venue, journal, journalTitle, journal_title, container-title, periodical, 刊名 |
| `doi` | DOI | doi, doi_url, digital_object_identifier, doi_identifier |
| `pmid` | PubMed ID | pmid, pubmed_id, pubmedid, medline_id, pm_id |
| `pmcid` | PubMed Central ID | pmcid, pmc_id, pmc |
| `arxiv_id` | arXiv 号 | arxiv_id, arxiv, arxivid, arxiv_identifier |
| `abstract` | 摘要 | abstract, summary, abstract_text, abstract_snippet, dc:description, 摘要 |
| `type` | 文献类型 | type, article_type, publication_type, doc_type, work_type, pubType, genre, 文献类型 |
| `volume` | 卷 | volume, vol, journal_volume, 卷 |
| `issue` | 期 | issue, journal_issue, number, num, 期 |
| `pages` | 页码 | pages, page, page_range, first_page, fpage, lpage, 页码 |
| `publisher` | 出版者 | publisher, publisher_name, 出版者, 出版社 |
| `language` | 语种 | language, lang, dc:language, 语种 |
| `issn` | ISSN | issn, journal_issn, issn_print, issn_electronic |
| `url` | 链接 | url, link, uri, web_url, landing_page_url, fulltext_url |
| `keywords` | 关键词/主题词 | keywords, keyword, subject, subjects, mesh_terms, tags, 关键词 |

关键字段（`CRITICAL_FIELDS`）：`title`、`authors`、`year`。任一关键字段最终状态为 `missing`/`unknown` 时会产生 `missing_critical_field` 缺口并进入仲裁队列（`MISSING_CRITICAL_FIELD`，P2）。

## 3. 四态语义（`field_states[field].state`）

| 状态 | 含义 | 触发条件 |
|-|-|-|
| `present` | 有可用的规范化值 | 原始值非空、非占位符且通过该字段校验 |
| `missing` | 来源里根本没有该字段 | 原始记录中不存在对应键；或值为空字符串/占位符（`n/a`、`unknown`、`none`、`-`、`未报告` 等），且该字段对该文献类型**适用** |
| `unknown` | 给了字段但无法解析或非法 | 值存在却解析失败或校验不通过，例如 `year="in press"`、`doi="not-a-doi"`、`issn="12-34"`、`url="ftp://..."`、摘要为占位符 |
| `not_applicable` | 该字段对该文献类型不适用 | 命中 `NA_RULES`（见下表）：字段缺失/未知且类型匹配 |

`missing` 与 `unknown` 的区别是：前者表示「来源没提供」，后者表示「来源提供了但不可用」，两者都不会被补造；下游 `merged.csv` 的 `missing_fields` 列列出所有 `missing`/`unknown` 字段，`unknown` 同时计入 `uncertainty` 的 `unknown_fields`。

### NA_RULES（不适用规则）

| 字段 | 不适用的文献类型 |
|-|-|
| `volume` / `issue` / `pages` / `issn` | `preprint`, `dataset`, `software`, `thesis`, `report` |
| `pmid` / `pmcid` | `preprint`, `dataset`, `software`, `thesis` |
| `isbn` | `preprint`, `dataset`, `software`, `research_article`, `review` |

文献类型先经 `TYPE_ALIASES` 归一到 `research_article`、`review`、`preprint`、`proceedings`、`book_chapter`、`book`、`dataset`、`software`、`thesis`、`report`、`retraction`、`erratum`、`editorial`、`letter`、`other` 等。

## 4. 字段规范化与校验

| 字段 | 规范化 | 校验失败 → `unknown` |
|-|-|-|
| `title` / `venue` / `abstract` | 编码修复（见下）→ NFC → 折叠空白；比较键 `norm_title`：去重音、casefold、标点转空格 | — |
| `authors` | 字符串按 `;`、`and`、`&`、`\|`、`、`、`；` 切分；对象取 `family, given`；保留展示顺序，比较时按 `norm_title` 列表 | 空列表/占位符 |
| `year` | 抽 4 位年份（1500–2049） | 抽不到 → `unknown` |
| `doi` | 去 `https://doi.org/`、`dx.doi.org/`、`doi:` 前缀，casefold，去尾部句点 | 不符合 DOI 形态（需含 `10.` 前缀与斜杠）→ `unknown` |
| `pmid` | 抽数字串 | 无数字 → `unknown` |
| `pmcid` | 规范为 `PMC\d+`（大写） | 不匹配 → `unknown` |
| `arxiv_id` | 去 `arXiv:` 前缀与版本后缀 `vN` | — |
| `issn` | 规范为 `\d{4}-\d{3}[\dXx]` | 不匹配 → `unknown` |
| `url` | 去首尾空白 | 非 `http(s)://` 开头 → `unknown` |
| `keywords` | 字符串按 `;`/`,` 切分或列表展平，逐个规范化 | 空 → `unknown` |
| `type` | `TYPE_ALIASES` 归一 | 未识别保留原值 |

### 编码修复（`repair_text`，在规范化前执行）

1. `html_unescape`：含 HTML 实体（`&amp;`、`&#x2014;` 等）时反转义；
2. `strip_html_tags`：含 `<jats:p>` 等标签时去标签并折叠空白；
3. `mojibake_latin1_to_utf8`：识别乱码特征（如 `â€”`、`Ã©`）时，依次尝试 `cp1252`、`latin-1` 重编码为字节再按 UTF-8 解码，成功且不再含乱码特征才采用；
4. 仍含替换符 `U+FFFD` 时记 `replacement_char_present`（`unresolved: true`）→ 缺口 `encoding_unresolved`，`overall` 记 `incomplete`；
5. 每次修复都写入 `result.json.encoding_repairs`（`action/before/after/record_key/record_id/db/path`）与 `changes`（`CH...`）。

## 5. 扩展词典（`--field-map`）

不改内置词典，用外部 JSON 追加别名即可：

```json
{
  "version": "1.0+custom",
  "aliases": {
    "title": ["custom_title_xyz"],
    "authors": ["contributor_list"]
  }
}
```

- 键必须是 18 个规范字段之一；值是非空字符串列表，逐项经 `compact` 后并入 `FIELD_INDEX`。
- 生效情况写入 `result.json.method.field_map`：`source`、`path`、`sha1`、`version`、`aliases_added`（新增条数）、`invalid`（被忽略项）。
- 文件不存在或非法 JSON 时不会中断：记 `warnings`（`field_map_load_failed` / `field_map_invalid`）并用内置词典继续，退出码仍为 0。
- 词典只影响「识别哪些原始键」；取值选择、冲突判定与去重阈值由 `merge_policy.json` 控制，见 `references/merge-policy.md`。
