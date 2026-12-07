# 规则（rules.md）

## 四问对应（不可违反）
1. **写得实**：稿件每个数值/单位/样本量必须能在材料中找到（`write_audit.py --draft --materials` 逐项回查，找不到=must_fix 必须移除或替换为材料值）；不得用常识补全数值。
2. **引得对**：每条 `[n]` 引用须与所在句词汇有实质关联（引擎按词重叠+引用表存在性判定，弱关联标 review）；转引必须写明"转引自"。
3. **章节完整**：abstract/introduction/method/result/discussion/conclusion 齐备；摘要数值必须在正文出现（abstract_body_mismatch 检查）；结论回应引言问题。
4. **说得清**：材料不足、冲突、需人工确认的内容写入 uncertainties，不掩盖。

## 异常处置

见 SKILL.md 各阶段；一切缺失项显式登记，不静默跳过。

## 维护
v1.0（2026-12）· dafeiyu
