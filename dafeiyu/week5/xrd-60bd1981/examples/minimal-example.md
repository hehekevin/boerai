# 最小示例（说明用；正式测试样例由平台提供）

## 样例包结构
```
xrd_pkg/
├── figure.svg        # 双面板 XRD 图（含埋入的标注错误）
├── data.json         # 真值：样品名/峰位/卡片
└── tools/svg2png.py  # 平台转换工具（可选）
```

## 运行
```bash
python scripts/fix_figure.py xrd_pkg out/
```

## 示意 issues.json
```json
{"n_issues": 4,
 "issues": [
  {"type": "sample_name", "original": "alpha-fe2o3", "fixed": "alpha-Fe2O3",
   "basis": "data.json 样品名 'alpha-Fe2O3'"},
  {"type": "peak_position", "original": "33.9", "fixed": "33.2",
   "basis": "data.json 峰位最近值 33.2°（差值 0.7° < 1.2° 唯一匹配）"},
  {"type": "card_id", "original": "PDF#99-9999", "fixed": "PDF#33-0664",
   "basis": "该面板样品 'alpha-Fe2O3' 对应卡片 PDF#33-0664"},
  {"type": "legend_colour", "severity": "warning",
   "basis": "图例色块重复，需人工确认配色"}
 ],
 "summary": {"error": 3, "warning": 1, "fixed": 3, "flagged_for_review": 0}}
```

自建样例复现：2 样品 8 峰位、4 类埋入错误 → 检出 4、自动修复 3、warning 1。
