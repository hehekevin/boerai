---
name: nanopub-forge
description: Nanopublication：断言拆分为可独立判真的单元（数值/比较/因果/范围），最小证据绑定（句子级 excerpt + 段落/页码），来源可追溯，JSON-LD + Turtle 导出可用。
---

# nanopub-forge

## 四问对应
1. **拆得细**：句子级切分 + 转折/因果连接词二次切分；每断言标注 kinds（numeric/comparison/causal/scoped）与 falsifiable。
2. **对得上**：词重叠（中英对照扩展）定位最小证据 excerpt；support 四态 supported/partial/unsupported——无证据绝不编造，列入待补。
3. **来源可追溯**：每条断言绑定 paper/para/page 定位。
4. **导出可用**：nanopublication.json（assertion/provenance/pubinfo 三图 JSON-LD）+ .ttl 文本。

## 运行环境（Harbor 契约）
原始输入 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。

## 工作流程
1. 读 `/input/case.json`（结论文本、来源段落）。
2. `python scripts/nano_build.py --claim "<结论>" --source source.json --out /app/output`
3. 核对 assertions.json 的 support 分布；unsupported 项在 uncertainties 明确列出（不补造证据）。
4. 交付 assertions.json + nanopublication.json + .ttl + result.json。

### 交付
`/app/output/result.json`：case_id、result、evidence、status、uncertainties。

## 资源
scripts：nano_build.py（零第三方依赖）；references/rules.md；templates/result.schema.json；examples/。

## 预算
64 请求 / 900 秒 / 16384 token；确定性步骤 0 请求。
