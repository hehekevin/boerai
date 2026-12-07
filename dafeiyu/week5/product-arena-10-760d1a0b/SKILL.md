---
name: kg-forge
description: 文献知识图谱：实体真实来自论文（带段落证据）、关系类型/方向取自原文动词（共现不算关系）、别名归一防重复节点与同名冲突、查询可回到原文定位。
---

# kg-forge

## 四问对应
1. **抽得准**：五类实体（material/method/metric/object/task）正则抽取，每个实体带 evidence（paper/para/page）。
2. **连得对**：关系取自原文动词（uses/improves/reduces/is_a）+ trigger 词记录；condition_note 声明"共现/转述不算直接证据"。
3. **对得齐**：norm_alias 归一（大小写/空格/常见缩写映射）；同名异义（label 同 kind 不同）列 ambiguous。
4. **查得到、回得去**：`--query` 返回节点+边，全部带原文定位。

## 运行环境（Harbor 契约）
原始输入 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。

## 工作流程
1. 读 `/input/case.json`（论文段落）。
2. `python scripts/kg_build.py --input papers.json --query "<实体>" --out /app/output`
3. 核对 kg.json（nodes/edges/stats）与 triples.jsonl；ambiguous 项在 uncertainties 说明。
4. result.json：节点数/边数/类型分布/查询结果路径。

### 交付
`/app/output/result.json`：case_id、result、evidence、status、uncertainties。

## 资源
scripts：kg_build.py（零第三方依赖）；references/rules.md；templates/result.schema.json；examples/。

## 预算
64 请求 / 900 秒 / 16384 token；确定性步骤 0 请求。
