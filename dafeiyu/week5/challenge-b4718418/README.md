# 使用说明
## 环境：Python 3.9+，仅标准库。
## 调用：`python scripts/make_figure.py <输入目录> <输出目录>`
## 输入：figure.json + 多页16位TIFF +（同名JSON或OME-XML元数据）
## 输出：figure.svg / figure.pdf / figure.png / figure_info.json / result.json
## 核对：figure_info.json 的 channels[].display_range 与 scale_bar.bar_px 可逐项复核。
## 硬约束：不裁剪/不拉伸/不生图重绘；同通道跨样品同一显示范围。
## 版本 v1.0（2026-12）· dafeiyu
