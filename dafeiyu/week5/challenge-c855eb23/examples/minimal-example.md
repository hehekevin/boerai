# 最小示例（测试时真实样例由平台提供）
```bash
python scripts/plot_cycles.py test_data.csv config.json out/
```
样例：10循环、Capacity(mAh) 绝对容量、active_mass_mg=2.0、第5循环缺放电。
预期：charge=10/discharge=9、比容量≈502 mAh/g、保持率≈99.1%、gap=[5] 图内标注。
