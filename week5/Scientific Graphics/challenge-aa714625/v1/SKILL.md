---
name: scientific-artwork-export-preflight
description: "Export a matplotlib figure to TIFF/PDF/EPS exactly to a technical specification (physical size, DPI, colour mode, compression, embedded fonts, line width, file-size cap), then measure the REAL exported file and write an honest preflight.json plus result.json. Use when a case supplies a requirements JSON plus a Python script exposing make_figure() and asks to export compliant artwork and verify it. NOT for redesigning the scientific content, inventing measured values, claiming software compatibility that was never run, or passing off a DPI-tag edit / upsampling as recovered resolution."
---

# 规范导出与文件检查

本 Skill 把"读技术要求 → 调用作图脚本 → 按规范导出 TIFF/PDF/EPS → 对真实导出文件逐项实测 → 写预检报告"固化为一个可直接运行的脚本。**你的任务是实际运行脚本、在输出目录生成真实文件，而不是只写一段说明或只输出 JSON 文本。**

## 你必须做的事（Harbor 执行指令）

按顺序执行，每一步都要真正发生：

1. **定位输入**。案例会给出两份材料（路径以案例实际指定为准；Harbor 默认在 `/input/`）：
   * 技术要求 `*.json`（含 `file_name`、`format`、`width_mm`/`height_mm`、`dpi`、`color_mode`、`compression`、`embed_fonts`、`allow_transparency`、`min_line_width_pt`、`max_file_size_kb` 等字段）。
   * 作图脚本 `*.py`，其中定义了 `make_figure()`，返回 `matplotlib.figure.Figure`。
   若不确定文件名，先 `ls /input` 查看。

2. **定位本 Skill 自带的导出脚本** `export_artwork.py`。它随本 Skill 一起安装，通常位于 `/skills/weekly-skill/export_artwork.py`。若不在，运行 `find / -name export_artwork.py 2>/dev/null` 定位。**不要自己重写导出逻辑——直接运行这个脚本。**

3. **确定输出目录**。使用案例指定的输出目录；Harbor 默认为 `/app/output`。先 `mkdir -p` 确保存在。

4. **运行导出脚本**（参数顺序固定：要求.json 作图脚本.py 输出目录）：

   ```bash
   python /skills/weekly-skill/export_artwork.py /input/<要求>.json /input/<作图脚本>.py /app/output
   ```

   脚本会：解析要求 → 调用 `make_figure()` → 在固定物理尺寸内排版防裁切 → 按规范真实导出 → 重新打开真实文件逐项实测 → 写出预检与结果文件。返回码：全过 0，有未过项 1，导出失败 2。

5. **核对输出目录确实生成了三类文件**（缺任何一项都算未完成）：
   * 按 `file_name` 与格式命名的图文件（`.tif`/`.pdf`/`.eps`）；
   * `preflight.json`：每项 `required / measured / pass`，`all_pass` 汇总；
   * `result.json`：含 `case_id`、`status`、`output_contract`、`measured`、`uncertainty`。
   `case_id` 用案例实际 ID（要求 JSON 的 `case_id` 字段，或案例/任务文本指定值）。

6. **如实上报**。若某指标未达标或无法实测，保留脚本给出的 `pass=false` / `pass=null` 与 `uncertainty`，不要改成通过；把未通过项写进最终答复。

## 输入字段（requirements JSON）

| 字段 | 含义 |
|---|---|
| `file_name` | 输出文件名（无扩展名时按 format 补） |
| `format` | `tiff`/`pdf`/`eps`（`tif` 视为 `tiff`） |
| `width_mm` / `height_mm` | 物理尺寸（毫米）；也接受 `width_in`/`height_in`（英寸） |
| `dpi` | 分辨率；TIFF 真实按此渲染，PDF/EPS 矢量内容标"分辨率无关" |
| `color_mode` | `RGB` / `CMYK` / `grayscale` |
| `compression` | TIFF 压缩：`lzw`/`none`/`zip`/`packbits`/`jpeg` |
| `embed_fonts` | PDF/EPS 是否嵌入字体（布尔） |
| `allow_transparency` | 是否保留透明度（布尔；EPS 不支持，要求透明会判冲突） |
| `min_line_width_pt` | 最小线宽（点） |
| `max_file_size_kb` / `max_file_size_mb` / `max_file_size_bytes` | 文件大小上限 |

字段别名与单位换算见 `references/spec_fields.md`。缺失字段不生成对应检查项，不判过也不判失。

## 预检实测方法（每条都读真实文件，不是要求值）

| 检查项 | 实测手段 |
|---|---|
| 格式与可读性 | 文件存在且能被 PIL / pypdf / EPS 解析打开 |
| 物理尺寸 | TIFF：像素 ÷ 实测 DPI；PDF：MediaBox 磅→mm；EPS：`%%BoundingBox` 磅→mm |
| 分辨率 | TIFF 实测 DPI（真实渲染，非改标签）；PDF/EPS 标矢量分辨率无关 |
| 颜色模式 | TIFF 读 `mode`；PDF 解析内容流"数值前缀+操作符"（`c c c c k`→CMYK、`r g b rg`→RGB、`v g`→Gray）；EPS 查 `setcmykcolor`/`setrgbcolor` |
| 压缩方式 | TIFF 读 `compression` |
| 字体嵌入 | PDF 用 `pdffonts` 读 `emb` 列；EPS 列声明字体并注明需渲染复核 |
| 线宽 | 取图稿可见线 artist 的最小 `linewidth`（点） |
| 文件大小 | `os.path.getsize` |
| 边缘裁切 | 排版后检查内容性文本（轴标签/标题/注释/图例）是否越出画布；不渲染的视域外刻度标签不计 |
| 正常显示 | PDF/EPS 用 ghostscript 真实渲染成位图，确认渲染成功且非空白 |

无法实测的项：`measured=null, pass=null`，写入 `uncertain_checks` 与 `uncertainty`，**不静默判过**。

## 异常处理

| 情况 | 处置 |
|---|---|
| 作图脚本无 `make_figure()` | 脚本返回码 2，result.json 记 `status=failed`；不要伪造输出 |
| EPS 要求透明度 | `transparency` 判 False，注明 EPS 格式限制，交要求方裁决 |
| ghostscript 缺失且要求 CMYK/灰度 PDF/EPS | worklog 记录转换未执行，相应项 `pass=null`，不谎称已转 |
| `pdffonts` 缺失 | 字体嵌入项 `pass=null` 并注明 |
| 尺寸/大小/线宽不达标 | 对应项 `pass=False`，`all_pass=False`，`status=partial`，保留实测值 |
| 内容性文本越界 | `no_clipped_text=False`，列出越界文本与方向，供修改作图脚本 |

## 最小示例（合成数据）

```bash
python /skills/weekly-skill/export_artwork.py \
  /skills/weekly-skill/examples/requirements_tiff.json \
  /skills/weekly-skill/examples/make_figure_demo.py /tmp/demo_out
# 自测：20 项断言，含真实颜色转换、字体嵌入与两个故意不合格案例的检出
python /skills/weekly-skill/selftest.py
```

`examples/` 为演示用合成数据，导出的图像文件不进提交包。

## 限制

* 物理尺寸为像素/磅换算值，允许亚毫米级取整误差（默认容差 0.6 mm）。
* EPS 的字体嵌入与透明度在不渲染时无法完全核验，相应项如实标注。
* 线宽取图稿 artist 声明值（点），非逐像素测量。
* 颜色模式转换是真实空间转换（PIL/ghostscript），不是"恢复细节"；位图内容不会被插值放大，也不会靠改 DPI 标签冒充高分辨率。
