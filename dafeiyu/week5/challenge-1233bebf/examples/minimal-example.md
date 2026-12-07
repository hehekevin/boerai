# 完整样例（三节点、含方向错误的箭头）

## 输入
- `origin.png`（400×260@2x）：数据采集 / 特征提取 / 模型训练 三节点；"模型训练→特征提取"箭头**方向反了**
- 正确关系：数据采集→特征提取→模型训练

## 执行
```bash
python scripts/node_extract.py origin.png out/nodes --min-area 150
# → 3 节点：N02(数据采集,蓝) N00(特征提取,绿) N01(模型训练,黄)，clip 保留原文字
python scripts/redraw.py out/nodes/nodes.json relations.json out/ --canvas 900x600
```

## relations.json（Agent 识别后填写）
见 SKILL.md 步骤 2 示例；fixes 记录"方向反了→修正→依据清单"。

## 产出
- `figure.png`：三节点按网格重排、两条箭头方向正确、标签"原始数据/特征向量"白底可读
- `fixes.json`：n_relations=2，drawn=[N02→N00, N00→N01]，fixes 含方向修正三要素
- 实测：节点颜色/文字保留（蓝/绿/黄框），箭头端点在节点边缘，无溢出
