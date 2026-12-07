# 最小示例（4 页论文 → slide spec）

## 输入
paper.json：4 段（Introduction/Methods/Results/Conclusion）+ 3 个图表（Fig1/Fig2/Tab1）

## 执行
```bash
python scripts/ppt_engine.py --outline paper.json > outline.json
python scripts/ppt_engine.py --slidespec paper.json outline.json --out out/
```

## 产出（节选）
```json
{"n_slides":4,"slides":[
 {"slide_no":1,"role":"problem","unique_claim":"Deep learning improves tumor diagnosis b...",
  "points_count":0,"density_ok":true,"figure_slot":{"ref":"Fig1"},
  "notes":{"transition":"过渡：从开场承接","emphasis":"强调：Deep learning improves...","backup_evidence":""}},
 {"slide_no":3,"role":"result","figure_slot":{"ref":"Tab1"},...}]}
```
`evidence_map.json`：4 条映射（Fig1/Fig2/Tab1 + 1 页无图标注）。
自测结果：`density_violations=0`，`evidence=4`。
