---
name: paper-translate-forge
description: 文献翻译：术语表驱动（同术语全篇同一译名，术语表真正被执行而非写在提示里）、段落完整（跨页/跨栏不漏段不错位）、公式与引用保护、译文可核验。
---

# paper-translate-forge

## 四问对应（不可违反）
1. **术语稳**：术语表（glossary.csv）在译前建立、译后被 `verify_translation.py` 逐段校验；同一术语在标题/摘要/正文/图注/结论必须同译名；新术语即时入表。
2. **段落全**：按段翻译（segment_source.py 分段），段号与原文一一对应；跨页/跨栏/跨章节不漏不重；合并段必须记录原段号。
3. **公式与引用保护**：公式/单位/引用标记原样保留（LaTeX 片段、[n] 标记不翻译），位置与原文对齐。
4. **可核验**：双语对照表（段号|原文|译文|术语命中）供逐段核对；FAIL 项修正后重校。

## 运行环境（Harbor 契约）
执行时原始输入为 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。脚本以自身所在目录定位资源，不依赖外部路径。

## 工作流程
1. 读 `/input/case.json`：原文（PDF/文本）、术语要求、目标语言。
2. 若为 PDF：`python scripts/segment_source.py --segment text.txt --text --out seg.json`；建表 `python scripts/build_glossary.py --segments seg.json --out glossary.csv`。
3. 逐段翻译（术语严格按表；公式/引用原样）；新术语写入 glossary.csv。
4. `python scripts/verify_translation.py --source text.txt --bilingual bilingual.md --glossary glossary.csv`，FAIL 修正重校。
5. result.json：术语表、双语对照、校验结果。

### 交付（0 模型请求）
组装 `/app/output/result.json`：case_id、result（主结果）、evidence（来源/定位/依据）、status、uncertainties。

## 资源
- scripts：segment_source.py, build_glossary.py, verify_translation.py
- references/rules.md、templates/result.schema.json、examples/minimal-example.md
- 全部脚本为 Python 标准库实现（零第三方依赖）

## 预算
64 次模型请求 / 900 秒 / 单响应 16384 token；确定性步骤 0 请求。
