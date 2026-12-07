# 规则

## 四问对应
1. **建表**：字段 term_zh/term_en/domain/type/definition/source/evidence/status；用本包 JSON 结构（CSV 同字段，不收 XLSX）。
2. **逐条证据**：每条术语带 paper/para/excerpt；无证据→pending_proof 待补证表（不编造出处）。
3. **维护**：与既有词库合并区分 existing/new/updated；同义合并、缩写展开；同英文多译名→conflicts。
4. **交付**：termbank.json + termbank.csv + result.json；允许人工修订但保留原始输出与修订记录。

## 结构
```json
{"terms":[{"term_zh":"","term_en":"","domain":"","type":"noun","definition":"","source":"","evidence":[{"paper":"","para":0,"excerpt":""}],"status":"existing|new|updated|pending"}],"pending_proof":[],"conflicts":[]}
```

## 维护 v1.0（2026-12）· dafeiyu
