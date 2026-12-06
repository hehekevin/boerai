---
name: scientific-artwork-export-preflight
description: "Export a matplotlib figure to TIFF/PDF/EPS exactly to a technical specification (physical size, DPI, colour mode, compression, embedded fonts, line width, file-size cap), then measure the REAL exported file and write an honest preflight.json. Use when a case supplies a requirements JSON plus a Python script exposing make_figure() and asks to export compliant artwork and verify it. NOT for redesigning the scientific content, for inventing measured values, for claiming software compatibility that was never run, or for passing off a DPI-tag edit or upsampling as recovered resolution."
---

# 规范导出与文件检查：按要求导出，并对真实文件逐项实测

本技能解决一个具体而高频的问题：科研图在作图软件里看着正常，导出后却出现边缘文字被裁、特殊符号缺失、颜色模式不对、文件打不开、物理尺寸或分辨率不达标。它把"读技术要求 → 调用作图脚本 → 按规范导出 → 对真实文件逐项预检"固化成一条可复跑的脚本链，核心原则是**预检报告里的每个实测值都来自对真实导出文件的读取，而不是来自要求值或想象**。

## 何时使用

* 用例提供：一份技术要求配置（JSON）+ 一个含 `make_figure()`（返回 matplotlib Figure）的 Python 作图脚本。
* 要求产出：按 `file_name` 与格式导出的 TIFF/PDF/EPS、`preflight.json`（每项 required/measured/pass + all_pass）、`result.json`。

**不适用**：重新设计科研内容或做数据分析；编造实测值；声称未实际运行的软件兼容；把改 DPI 标签或插值放大当成"恢复原生高分辨率"。

## 输入

| 输入 | 说明 |
|---|---|
| 技术要求 JSON | `file_name`、`format`（tiff/pdf/eps）、`width_mm`/`height_mm`（或 inch）、`dpi`、`color_mode`（RGB/CMYK/grayscale）、`compression`（lzw/none/...）、`embed_fonts`、`allow_transparency`、`min_line_width_pt`、`max_file_size_kb`/`_mb` |
| 作图脚本 `.py` | 必须暴露 `make_figure()`，返回 `matplotlib.figure.Figure` |

字段别名与尺寸单位换算见 `references/spec_fields.md`；缺失或歧义字段按其中的默认与存疑规则处理。

## 输出（写入指定输出目录）

| 文件 | 内容 |
|---|---|
| `<file_name>` | 按要求导出的图文件（真实渲染，物理尺寸与颜色模式达标） |
| `preflight.json` | 每项 `required / measured / pass`，`all_pass` 汇总；不可测项 `pass=null` 并注明 |
| `result.json` | `status`（success/partial/failed）、`artifacts`、`output_contract`、`measured`、`uncertainty`、`worklog` |

## 工作流

```bash
# 运行时脚本的标准调用方式（题面约定）
python export_artwork.py <要求.json> <作图脚本.py> <输出目录>
```

脚本内部步骤（已封装，可直接复用到新案例）：

1. **解析要求**：规范化格式、尺寸（mm/inch 统一成 mm）、DPI、颜色模式、压缩、字体、透明度、线宽、大小上限；未识别字段原样保留在 `raw`。
2. **载入图稿**：导入作图脚本并调用 `make_figure()`；按 `width_mm×height_mm` 设定物理尺寸；在固定尺寸内 `tight_layout` 以避免边缘文字被裁（不改变科学内容，只调整排版）。
3. **按规范导出**：
   * TIFF：以目标 DPI 真实渲染（`savefig(dpi=...)`），按 `compression` 写入压缩；RGB 默认去掉未要求的 alpha；CMYK/灰度用 PIL 做颜色空间转换（不重采样）。
   * PDF：`pdf.fonttype=42` 嵌入 TrueType；CMYK/灰度用 ghostscript 转换。
   * EPS：`ps.fonttype=42`；EPS 不支持透明度，若要求透明须报告冲突。
4. **对真实文件逐项实测**（见下表）。
5. **写出 preflight.json 与 result.json**，返回码：全过 0，有未过项 1，导出失败 2。

## 预检实测方法（每条都读真实文件）

| 检查项 | 实测手段 |
|---|---|
| 格式与可读性 | 文件存在且能被对应解析器打开（PIL / pypdf / EPS 文本） |
| 物理尺寸 | TIFF：像素 ÷ 实测 DPI；PDF：MediaBox 磅→mm；EPS：`%%BoundingBox` 磅→mm |
| 分辨率 | TIFF 实测 DPI（真实渲染，非改标签）；PDF/EPS 矢量内容标注为分辨率无关，不虚构 |
| 颜色模式 | TIFF 读 `mode`；PDF 解析内容流颜色操作符（`k`→CMYK、`rg`→RGB、`g`→Gray，CMYK 优先）；EPS 查 `setcmykcolor`/`setrgbcolor` |
| 压缩方式 | TIFF 读 `compression` 字段 |
| 字体嵌入 | PDF 用 `pdffonts` 读 `emb` 列；EPS 列声明字体并注明需渲染复核 |
| 线宽 | 取图稿所有可见线 artist 的最小 `linewidth`（点） |
| 文件大小 | `os.path.getsize` |
| 边缘裁切 | 导出前检查所有可见文本的布局包围盒是否越出画布；`tight_layout` 后仍越界者列出 |
| 正常显示 | PDF/EPS 用 ghostscript 真实渲染成位图，确认渲染成功且非空白 |

任何在当前环境无法实测的项，`measured=null, pass=null` 并写入 `uncertain_checks` 与 `uncertainty`，**不静默判过**。

## 异常处理

| 情况 | 处置 |
|---|---|
| 作图脚本无 `make_figure()` | 报错并在 result.json 记 `status=failed`，不伪造输出 |
| EPS 要求透明度 | `transparency` 检查判 False，注明 EPS 格式限制，交要求方裁决 |
| ghostscript 缺失且要求 CMYK PDF/EPS | worklog 记录转换未执行，相应项 `pass=null`，不谎称已转 |
| `pdffonts` 缺失 | 字体嵌入项 `pass=null` 并注明，改用 pypdf 字体描述符尽量判断 |
| 尺寸/大小/线宽不达标 | 对应项 `pass=False`，`all_pass=False`，`status=partial`，列出实测值 |
| 标签越界 | `no_clipped_text=False`，列出越界文本与方向，供修改作图脚本 |

## 最小示例（合成数据，非正式案例结果）

```bash
python export_artwork.py examples/requirements_tiff.json examples/make_figure_demo.py /tmp/demo_out
# 自测（20 项断言，含 CMYK/灰度/字体嵌入的真实转换与两个故意不合格案例）
python selftest.py
```

`examples/` 中的要求与作图脚本均为演示用合成数据，导出的文件不进提交包。

## 限制

* 物理尺寸为像素/磅换算值，允许亚毫米级取整误差（默认容差 0.6 mm）。
* EPS 的字体嵌入与透明度无法在不渲染的情况下完全核验，相应项如实标注。
* 线宽取的是图稿 artist 的声明值（点），非渲染后逐像素测量。
* 颜色模式转换是真实的空间转换（PIL/ghostscript），不是"恢复细节"；位图内容不会被插值放大。
