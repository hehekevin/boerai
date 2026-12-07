---
name: digitize-forge
description: 曲线图片数据恢复与可编辑重绘：从 PNG/JPG 曲线图按 meta.json 标定恢复数据表，重绘为真矢量 SVG（文字可编辑，绝不嵌入原位图）。
---

# digitize-forge

## 四问对应
1. **系列区分与坐标标定**：轴框自动检测（长直线极值）或 meta.plot_box；横轴线性、纵轴线性/对数/按框高比例；像素→数值映射逐点记录。
2. **数据合理反映原图**：按系列颜色（容差）分离；折线取列中位、竖棒取列顶点；data.csv 表头固定 series,x,y。
3. **重绘图与原图对应**：轴范围/刻度/轴名/系列颜色/图例按 meta 重绘。
4. **真正可编辑**：SVG 中数据对象为 `<polyline>/<rect>` 真矢量、文字为 `<text>`——**绝不含 base64 位图**。

## 运行环境（Harbor 契约）
入口脚本在**包根目录**同名文件；零第三方依赖（纯标准库）。

```bash
python digitize.py <image> <meta.json> <output-dir>
```

产物：data.csv（series,x,y）、figure.svg（真矢量）、result.json

## 工作流程
1. 读图（PNG 直读；JPEG 用内置 baseline 解码器）与 meta.json。
2. `python digitize.py <image> <meta.json> <outdir>`
3. 核对 result.json 的 calibration（plot_box/axes/box_source）与各系列 n_points；抽查 data.csv 首末点与图中位置。
4. 交付 data.csv / figure.svg / result.json。

## 执行步骤（供执行本 Skill 的 Agent）
1. 定位：`ls /skills/weekly-skill/<image> 2>/dev/null || find / -name "<image>" -not -path '*/node_modules/*' 2>/dev/null | head -1`
2. 找输入：`find / -maxdepth 4 \( -name "*.csv" -o -name "*.json" -o -name "*.png" -o -name "*.jpg" -o -name "*.tif" \) -not -path "/proc/*" 2>/dev/null | head -20`，按内容判断角色。
3. 执行（输出目录优先 /app/output）并核对产物四件套。
4. 如实报告 status；失败按 result.json 的 reason 排查。

## 资源
scripts/<image>（+ 依赖模块）；references/rules.md；templates/result.schema.json；examples/；SUBMISSION.md。

## 预算
64 请求 / 900 秒 / 16384 token。
