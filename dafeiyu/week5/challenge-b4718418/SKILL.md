---
name: fluor-multichannel-figure
description: 荧光显微多通道组图与比例尺。读取多页16位灰度TIFF及物理像素尺寸元数据（OME-XML或同名JSON），核对样品-通道对应，同一通道跨样品使用统一显示范围，伪彩上色与Merge合成，按实际像素尺寸计算并绘制比例尺，输出可编辑文字的 figure.svg、figure.pdf、300dpi figure.png 与 figure_info.json。保留完整视野与原始纵横比，禁止裁剪/拉伸/生图重绘。
---

# fluor-multichannel-figure — 荧光显微组图与比例尺

一句话：**通道对齐、范围统一、比例尺按真实像素算、三态产物一致。**

## 适用边界与硬约束
- 适用：多页16位灰度TIFF（每页一通道）+ figure.json 组图配置；元数据来自 OME-XML 或同名 JSON。
- **硬约束**：保留完整视野与原始纵横比；不裁剪、非等比拉伸；不得用生图模型重绘或篡改显微结构；同一荧光通道跨样品显示范围一致；比例尺严格按物理像素尺寸计算。
- 不适用：细胞计数、图像分割、病理诊断等额外任务。

## 调用（平台运行契约）
```bash
python make_figure.py <输入目录> <输出目录>
```
产物：figure.svg（base64 内嵌位图 + 可编辑 <text>）、figure.pdf（Flate RGB 图像）、figure.png（2x 像素）、figure_info.json（位深/像素尺寸/每通道显示范围/比例尺换算）、result.json。

## 处理流程
1. **加载**：多页 16 位 TIFF 逐页读取（纯标准库 LZW/PackBits/未压缩）；元数据优先级：同名JSON > OME-XML > figure.json default。
2. **通道注册**：按 figure.json 的 samples[].channels 名称绑定页序；名称缺失回退 Ch1..N 并在 info 记录。
3. **全局范围**：同通道跨所有样品求 min/max 作为统一显示范围（norm 到 8bit 用该范围）——这是可比性基础。
4. **伪彩与 Merge**：固定调色板按通道序着色；Merge=通道加性叠加。
5. **比例尺**：bar_px = bar_um / pixel_size_um；取 ≤目标值的"整数刻度"合理长度；缺元数据→不画标尺并写入 warnings（不虚构）。
6. **布局**：行=样品，列=通道+Merge；等比缩放（meet）；每格下方可编辑文字标签。
7. **自检**：SVG 可解析、PNG 可解码、PDF 头合法、figure_info 与 result 的显示范围与比例尺一致。

## 资源
scripts/make_figure.py（主程序，零依赖）、svgkit.py、pngkit.py、tiffkit.py；references/rules.md；examples/。
