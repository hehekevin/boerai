---
name: termbank-forge
description: 专业领域中英术语库建设。从文献证据积累术语（每条必须有出处，无证据进待补证表），与既有词库合并区分已有/补证/新增，同义合并与冲突标注，导出 JSON/CSV（不收 XLSX），并提供 termbank_build --validate 自校验与 revision_log 修订留痕。
---

# termbank-forge — 专业领域中英术语库

一句话：**每条术语都有出处；没出处的进待补证，不进正文词库。**

## 适用与边界
- 适用：把专业文献（论文/年报/标准）中的中英术语对整理成可维护词库，供后续翻译、写作、校对使用。
- 不适用：无文献依据的术语创译；多语言（仅中英）；XLSX 等二进制格式。
- 严禁：为凑数量编造出处；把"未验证译名"混入正文词库；覆盖既有词库的人工修订而不留痕。

## 四问对应（判定标准）

| 四问 | 具体要求 | 可核对产物 |
|-|-|-|
| 建表 | 字段固定：term_zh / term_en / domain / type / definition / source / evidence[] / status | `termbank.json`（schema=termbank/v1） |
| 逐条证据 | 每条术语 evidence 至少含 paper / para / excerpt；无证据 → status=pending，进 `pending_proof` | `termbank.json.pending_proof` |
| 维护 | 与既有词库合并区分 existing / new / updated；同义合并（aliases）；同英文多译名 → `conflicts` | `termbank.json.stats` / `conflicts` |
| 交付 | JSON + CSV 同字段；人工修订写 `revision_log.json`（保留原始输出） | `termbank.json`、`termbank.csv`、`revision_log.json` |

## 运行环境（Harbor 契约）
输入 `/input/case.json`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。

## 工作流程
1. **读输入**：文献段落（含 page/para/excerpt）、既有词库（可选）、待补证清单。
2. **建表**：
   ```bash
   python /skills/weekly-skill/scripts/termbank_build.py --input terms_input.json --existing existing.json --out /app/output
   ```
   产出 `termbank.json`、`termbank.csv`、`result.json`。
3. **自校验**：
   ```bash
   python /skills/weekly-skill/scripts/termbank_build.py --input terms_input.json --out /app/output --validate
   ```
   校验项：①所有 status!=pending 的条目 evidence 非空且含 paper+para+excerpt；②统计数（n_total/existing/new/updated/pending）与条目一致；③CSV 行数 = JSON 条目数；④conflicts 每条含两个译名与处理建议。任一项失败 → 修正后重跑。
4. **人工修订**：修改 termbank.json 后必须写 `revision_log.json`：
   ```json
   {"revisions":[{"term_en":"band gap","field":"term_zh","from":"带隙","to":"能隙","reason":"标准术语表","by":"human","at":"2026-12"}]}
   ```
5. **交付自检**：`result.json` 五字段（case_id/status/result/evidence/uncertainties）；pending 项在 uncertainties 列出。

## 术语质量规则
- 单位/符号：保留原文写法（如 mA h g⁻¹），不擅自改写为 cm² 等。
- 同义合并：`aliases` 保留别名；主译名选"文献中使用频次最高"的一个，并在 definition 说明取舍。
- 冲突：同一 term_en 出现两个 term_zh 时**不自动覆盖**，写 conflicts 交人工裁决。
- 领域限定：domain 必填（materials / electrochemistry / ML …），同词跨领域可建独立条目。

## 异常处置
| 情形 | 处置 |
|-|-|
| 术语无出处 | status=pending，进 pending_proof，不进正文统计 |
| 既有词库与本轮冲突 | 保留既有值 + conflicts 记录，不静默覆盖 |
| 中英不对应 | 标 conflicts（term_zh 与 term_en 语义不符需人工确认） |
| 输入为 XLSX | 明确拒绝并提示转 CSV/JSON |

## 资源
- `scripts/termbank_build.py`（建表/合并/校验，零依赖）
- `references/rules.md`、`examples/termbank_sample.md`（20 条实物样例）
- `templates/result.schema.json`

## 预算
64 次模型请求 / 900 秒 / 16384 token。
