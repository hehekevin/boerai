# 规则

## 四问对应
1. **抽得准**：五类实体（material/method/metric/object/task）正则抽取，每个实体带 evidence（paper/para/page）。
2. **连得对**：关系取自原文动词（uses/improves/reduces/is_a）+ trigger 词记录；condition_note 声明"共现/转述不算直接证据"。
3. **对得齐**：norm_alias 归一（大小写/空格/常见缩写映射）；同名异义（label 同 kind 不同）列 ambiguous。
4. **查得到、回得去**：`--query` 返回节点+边，全部带原文定位。

## 异常处置
一切缺失/冲突显式登记。

## 维护
v1.0（2026-12）· dafeiyu
