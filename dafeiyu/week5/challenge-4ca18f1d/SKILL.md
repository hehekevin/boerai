---
name: termbank-forge
description: 专业领域中英术语库建设。从文献证据积累术语（每条必须有出处，无证据进待补证表），与既有词库合并区分已有/补证/新增，同义合并与冲突标注，导出 JSON/CSV（不收 XLSX）。
---

# termbank-forge

## 四问对应
1. **建表**：字段 term_zh/term_en/domain/type/definition/source/evidence/status；用本包 JSON 结构（CSV 同字段，不收 XLSX）。
2. **逐条证据**：每条术语带 paper/para/excerpt；无证据→pending_proof 待补证表（不编造出处）。
3. **维护**：与既有词库合并区分 existing/new/updated；同义合并、缩写展开；同英文多译名→conflicts。
4. **交付**：termbank.json + termbank.csv + result.json；允许人工修订但保留原始输出与修订记录。

## 运行环境
输入 `/input/case.json`（文献段落/既有词库/待补证项）；输出 `/app/output`；Skill 在 `/skills/weekly-skill`。

## 工作流程
1. 读输入：文献段落、既有词库、待补证清单。
2. `python scripts/termbank_build.py --input terms_input.json --existing existing.json --out /app/output`
3. 核对 stats 与 conflicts；人工修订写入 revision_log（保留原始输出）。
4. 交付 termbank.json / termbank.csv / result.json。

## 资源
scripts/termbank_build.py（零依赖）；references/rules.md；examples/。

## 预算
64 请求 / 900 秒 / 16384 token。
