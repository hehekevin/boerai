# 最小示例（对照两组序列）

## 真拐点序列（2015-2024：10,11,12,13,14,15,28,40,52,64）
```bash
python scripts/trend_engine.py --changepoint series.json --out out/
```
结果：`changepoint_year=2021`，`slope_before=1.0`，`slope_after=12.0`，`verdict=真实拐点`，`sse_improvement=1.0`。

## 噪声序列（10,13,11,14,12,15,13,16,14,17）
结果：`verdict=疑似波动，不判为拐点`，`sse_improvement=0.214`（<0.35 阈值）。

## 四子命令串联
```bash
python scripts/trend_engine.py --timeline papers.json --changepoint series.json \
  --terms terms.json --representatives papers.json --out out/
```
产物：`trend_report.json`（timeline/changepoint/terms/representatives 四段）+ `result.json`。
