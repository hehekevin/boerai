---
name: xrd-figure-checker
description: XRD 双面板图稿自查与修复。以 data.json 为唯一依据，核对样品名、衍射峰位标签、PDF 标准卡片号与图例配色，只修正确认错误、保留正确元素与实验曲线，输出修复后 figure.svg、重导出 figure.png 与逐项 issues.json。适用于约定双面板 XRD 模板；不做物相识别或晶体结构分析。
---

# xrd-figure-checker — XRD 图稿自查与修复

一句话：**以数据为尺、只改错的不改对的、每项修复带依据、矢量位图同源导出。**

## 适用边界（先行声明）

- **适用**：约定双面板 XRD 图稿模板（figure.svg + data.json + tools/svg2png.py），样品数量与名称、衍射峰位、坐标刻度、标准卡片数据、单/双栏版面在声明范围内变化。
- **不适用**：任意科研图像修复；物相自动识别；晶体结构分析；材料学结论生成。
- **严禁**：修改实验曲线数据与原本正确的数据位置；删除无法归属的标注（一律转人工复核清单）。

## 环境与零依赖

全部脚本为 **Python 标准库实现**（xml.etree / json / re / zlib / struct），不需要 numpy、matplotlib、PIL。PNG 导出优先调用图稿包自带 `tools/svg2png.py`，缺失时用内置光栅化器（保证可跑）。

## 调用方式（平台运行契约）

入口脚本位于**包根目录** `fix_figure.py`（单文件、自包含、零第三方依赖，不要从 scripts/ 调用）：

```bash
python fix_figure.py <图稿包目录> <输出目录>
```

若你是执行本 Skill 的 Agent：在工作目录中运行上面这条命令，`<图稿包目录>` 指包含 figure.svg 与 data.json 的目录，`<输出目录>` 自建；运行后核对输出目录四个文件（figure.svg / figure.png / issues.json / result.json）齐备。脚本对未知结构做了兜底：任何异常都会仍然产出这四个文件（result.json 中 status=failed/partial 并说明原因），不会静默失败。

产物：

| 文件 | 内容 |
|-|-|
| `<out>/figure.svg` | 修复后的矢量图（仅标注文本/归属变化，曲线与坐标原样） |
| `<out>/figure.png` | 由修复后 SVG 重新导出的位图（同一 SVG 导出，保证一致性） |
| `<out>/issues.json` | 逐项问题：元素、类型、问题描述、原文、修复值、依据、severity |
| `<out>/result.json` | 平台统一约定结果 |

## 检查与修复规则

1. **样品名核对**：SVG 内样品标题与 data.json 名称逐字符比对（大小写、空格、化学式写法）；不一致→修正为数据名称，依据写数据来源。
2. **峰位标签核对**：所有 `xx.x°` 标签对照 data.json 峰位集合；差值 < 1.2° 且唯一匹配→修正为目标峰位（记录差值）；无匹配→标记人工复核，不删除。
3. **PDF 卡片号核对**：卡片号与 data.json 不一致时，按 **面板归属**（文本 x 坐标 ↔ 面板分界）定位该面板样品，取该样品正确卡片替换；面板归属不唯一→转人工复核。
4. **图例配色核对**：图例色块与曲线 stroke 一一对应；重复/不匹配→记 warning，输出映射对照。
5. **保留原则**：非标注元素（曲线 polyline、坐标轴、刻度线、标题）序列化后保持不变；`issues.json` 中 `fixed` 为 null 的条目即人工复核清单。

## 输出与自检

- 每轮修复后自检：`figure.svg` 可被 XML 解析；修复项数 = issues 中 fixed 非空数；`figure.png` 文件存在且可解码（内置 decoder 复检）。
- 修复前后对照：issues.json 提供 original/fixed 字段，可直接逐项核对。
- 失败处理：图稿包缺 data.json → 全部标注仅做格式检查并声明"无依据不修改"；figure.svg 不可解析 → 输出失败报告与可诊断信息。

## 资源

- `fix_figure.py`（包根目录）— 检查与修复主程序（单文件自包含，平台调用入口）
- `scripts/fix_figure.py` — 同一程序的模块化版本（保留供调试）
- `scripts/svgkit.py` — 纯标准库 SVG 构建/解析工具
- `scripts/pngkit.py` — 纯标准库 PNG 编解码 + 简体光栅化（回退导出）
- `references/xrd-check-rules.md` — 判定规则与容差说明
- `examples/minimal-example.md` — 样例说明（测试时真实样例由平台提供）
- `SUBMISSION.md` — 好任务/好作品/好效果
- `README.md` — 使用说明
