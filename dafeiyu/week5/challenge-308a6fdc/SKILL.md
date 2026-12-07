---
name: sci-writing-forge
description: 学术论文写作：数值/单位/样本量/图注/结论必须来自给定材料；每条引用支撑其所在论断；章节完整且摘要-结论呼应；材料不足与冲突显式标注。
---

# sci-writing-forge

## 四问对应（不可违反）
1. **写得实**：稿件每个数值/单位/样本量必须能在材料中找到（`write_audit.py --draft --materials` 逐项回查，找不到=must_fix 必须移除或替换为材料值）；不得用常识补全数值。
2. **引得对**：每条 `[n]` 引用须与所在句词汇有实质关联（引擎按词重叠+引用表存在性判定，弱关联标 review）；转引必须写明"转引自"。
3. **章节完整**：abstract/introduction/method/result/discussion/conclusion 齐备；摘要数值必须在正文出现（abstract_body_mismatch 检查）；结论回应引言问题。
4. **说得清**：材料不足、冲突、需人工确认的内容写入 uncertainties，不掩盖。

## 运行环境（Harbor 契约）
执行时原始输入为 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。脚本以自身所在目录定位资源，不依赖外部路径。

## 工作流程
1. 读取 `/input/case.json`（事实底稿/受众/文体/格式约束）。
2. 按文体与受众起草：每个事实句标注来源（材料键或引用编号）。
3. 运行 `python scripts/write_audit.py --draft draft.md --materials materials.json --out /app/output`：
   - must_fix 项逐条修正（移除无源数值/替换为材料值/补引用）
   - review 项人工复核后在 uncertainties 说明
4. 修正后重跑审计直至 must_fix=0；输出 result.json（含修改记录 evidence）。

### 交付（0 模型请求）
组装 `/app/output/result.json`：case_id、result（主结果）、evidence（来源/定位/依据）、status、uncertainties。

## 资源
- scripts：write_audit.py
- references/rules.md、templates/result.schema.json、examples/minimal-example.md
- 全部脚本为 Python 标准库实现（零第三方依赖）

## 预算
64 次模型请求 / 900 秒 / 单响应 16384 token；确定性步骤 0 请求。
