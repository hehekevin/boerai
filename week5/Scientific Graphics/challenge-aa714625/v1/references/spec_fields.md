# 技术要求字段说明（requirements JSON）

脚本对字段做别名归一。未识别字段原样保留在 `raw` 中，不会被静默丢弃。

## 目标文件
| 规范字段 | 别名 | 说明 |
|---|---|---|
| `file_name` | filename, output, output_file | 输出文件名（不含扩展名时按 format 补） |
| `format` | file_format, fmt | `tiff`/`pdf`/`eps`；缺省由 file_name 扩展名推断，再缺省为 tiff |

## 物理尺寸（统一换算为 mm）
| 字段 | 单位 |
|---|---|
| `width_mm` / `height_mm` | 毫米（优先） |
| `width_in` / `height_in`（或 `_inch`） | 英寸，×25.4 |
| `physical_size` / `size` / `dimensions` | 形如 `"85mm x 66mm"`、`"3.35in x 2.6in"`，按单位解析 |

## 分辨率
`dpi` / `resolution_dpi` / `resolution` / `render_dpi`。缺省 300。
TIFF 真实按此 DPI 渲染；PDF/EPS 为矢量，标注"分辨率无关"，不虚构单一 DPI。

## 颜色模式
`color_mode`（别名 colour_mode/colorspace/color_space/color）。
取值归一：`RGB`；`CMYK`（c/devicecmyk）；`Gray`（gray/grey/grayscale/greyscale/l/bw/monochrome）。
TIFF 用 PIL 转换；PDF/EPS 用 ghostscript 转换。均为真实空间转换，不重采样。

## 压缩（仅 TIFF）
`compression`。映射：`lzw→tiff_lzw`、`zip/deflate→tiff_adobe_deflate`、`none/raw/uncompressed→raw`、`packbits`、`jpeg`。

## 字体嵌入
`embed_fonts` / `font_embed` / `fonts_embedded` / `embed_font`（布尔）。
PDF 固定 `pdf.fonttype=42`、EPS 固定 `ps.fonttype=42` 以嵌入 TrueType。

## 透明度
`allow_transparency` / `transparency` / `alpha` / `transparent`（布尔）。
EPS 不支持透明度：若为 True，判冲突（pass=False）。TIFF 未要求透明时去 alpha 为 RGB。

## 线宽
`min_line_width_pt` / `line_width_pt` / `min_linewidth_pt` / `line_width`（点）。
实测取图稿可见线 artist 的最小 `linewidth`，要求 ≥ 规定值。

## 文件大小上限
`max_file_size_kb` / `max_size_kb` / `file_size_kb`（KB）、`max_file_size_mb`（MB）、`max_file_size_bytes`（B）。实测 `os.path.getsize` 不得超过。

## 存疑与默认
- 字段缺失：该检查项不生成，不判过也不判失，仅在需要时记 uncertainty。
- 单位无法解析：对应尺寸项 `pass=null`，写入 uncertainty，不猜测数值。
