---
name: sample-count-forge
description: 生物实验样本计数与误差线：技术重复先聚合到独立个体、n 与配对剔除正确、线性和对数口径统计按 design.json、图与英文图注一致完整。
---

# sample-count-forge

## 四问对应
1. **样本汇总与配对**：技术重复先聚合（对数口径在 log10 空间聚合）；n=独立个体数；配对设计缺任一条件个体整体剔除并在 result 记录。
2. **均值与误差线**：线性=算术均值；对数=log10→统计→10^x 显示（几何均值）；误差线 SD/SEM/95%CI 严格取 design.json。
3. **图与图注一致**：个体点+中心值+误差线+英文 caption（含每组 n、误差线定义、口径声明）四项一致。
4. **数据完整可见**：个体点全部绘出（jitter 不重叠）、n=0 组显式标注、不截断。

## 运行环境（Harbor 契约）
入口脚本在**包根目录**同名文件；零第三方依赖（纯标准库）。

```bash
python make_plot.py <raw.csv> <design.json> <output-dir>
```

产物：figure.svg、figure.png（600dpi）、caption.txt、result.json

## 工作流程
1. 读 raw.csv 与 design.json（组/个体/技术重复/配对/误差线/口径）。
2. `python make_plot.py <raw.csv> <design.json> <outdir>`
3. 核对 result.json 的 groups[].n 与 tech_reps_per_subject、paired_excluded；核对 caption.txt 与图中 n 一致。
4. 交付 figure.svg / figure.png(600dpi) / caption.txt / result.json。

## 执行步骤（供执行本 Skill 的 Agent）
1. 定位：`ls /skills/weekly-skill/<raw.csv> 2>/dev/null || find / -name "<raw.csv>" -not -path '*/node_modules/*' 2>/dev/null | head -1`
2. 找输入：`find / -maxdepth 4 \( -name "*.csv" -o -name "*.json" -o -name "*.png" -o -name "*.jpg" -o -name "*.tif" \) -not -path "/proc/*" 2>/dev/null | head -20`，按内容判断角色。
3. 执行（输出目录优先 /app/output）并核对产物四件套。
4. 如实报告 status；失败按 result.json 的 reason 排查。

## 资源
scripts/<raw.csv>（+ 依赖模块）；references/rules.md；templates/result.schema.json；examples/；SUBMISSION.md。

## 预算
64 请求 / 900 秒 / 16384 token。
