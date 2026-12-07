# 好任务
**面向的任务**：专业领域中英术语库建设——从文献证据积累术语、逐条绑定出处、无证据进待补证表、可与既有词库合并维护。
- 输入：文献段落、既有词库、待补证项。
- 产出：termbank.json/csv（含 evidence 与 status）+ result.json。
- 不处理：无出处的术语不录入正文词库（只进 pending_proof）。
- 价值：术语库只有在"每条都有出处、缺证可见"时才可被后续翻译/写作真正执行。

# 好作品
规则与数据结构在 SKILL.md / references/rules.md；`termbank_build.py` 负责合并、去重、同义冲突检测与导出；人工修订以 revision_log 保留。

## 四问对应
1. 建表：字段固定（term_zh/term_en/domain/type/definition/source/evidence/status）。
2. 逐条证据：paper/para/excerpt；无证据→pending。
3. 维护：existing/new/updated 区分；同英文多译名→conflicts。
4. 交付：JSON+CSV，保留原始输出与修订记录。

# 好效果
自建样例（带隙 band gap 有证据 / 准确率 accuracy 有证据 / 钙钛矿 perovskite 无证据）：
stats = {n_total:3, new:2, pending:1}——无证据项正确进入待补证表而非正文。
限制：①术语对需输入侧提供或模型抽取；②跨库合并的别名规则需按领域扩展；③不处理多语言（仅中英）。
