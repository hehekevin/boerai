# SUBMISSION

## 好任务

本 Skill 面向"规范导出与文件检查"中的**按技术规范导出科研图稿并对真实文件做预检**这一类任务。

* **适用对象与场景**：已有作图脚本（提供 `make_figure()` 的 Python 脚本）和一份技术要求（目标格式 TIFF/PDF/EPS、物理尺寸、分辨率、颜色模式、压缩、字体嵌入、透明度、线宽、文件大小上限），需要产出可直接交付的图文件，并确认它真的达标、能正常打开、图文完整。
* **典型输入**：技术要求 JSON + 含 `make_figure()` 的作图脚本。
* **期望产出**：合规的图文件、`preflight.json`（逐项 required/measured/pass + all_pass）、`result.json`。
* **明确不处理**：不重新设计科研内容、不做数据分析；不编造实测值；不声称未实际运行的软件兼容；不把改 DPI 标签或插值放大当作"恢复原生高分辨率"。
* **为什么值得做**：这类任务的失败往往不可见——图在编辑器里正常，导出后边缘文字被裁、特殊符号变方框、CMYK 变 RGB、尺寸差一毫米、文件在投稿系统里打不开。人工逐项核对既慢又易漏，且"看起来没问题"不等于"实测达标"。把导出与预检固化成可复跑的脚本链，让"达标"变成可核验的实测结论而非印象。

## 好作品

入口 `SKILL.md` 给出适用边界、调用方式与判断规则；核心实现是单个可独立运行的 `export_artwork.py`，职责清晰：

| 文件 | 分工 |
|---|---|
| `SKILL.md` | 适用条件、输入输出、工作流、预检实测方法表、异常处理、限制 |
| `export_artwork.py` | 解析要求 → 载入 `make_figure()` → 按规范导出 → 对真实文件逐项实测 → 写 preflight.json / result.json |
| `selftest.py` | 20 项断言：覆盖 TIFF/PDF/EPS × RGB/CMYK/灰度、字体嵌入、真实 DPI、压缩、尺寸、两个故意不合格案例（超大小、裁切）的检出 |
| `references/spec_fields.md` | 技术要求字段、别名、单位换算与默认/存疑规则 |
| `references/verification.md` | 每项指标的实测方法与不可实测时的诚实降级 |
| `examples/` | 演示用要求 JSON 与作图脚本（合成数据） |

**主要步骤与判断规则**：先统一单位并规范化要求；在固定物理尺寸内 `tight_layout` 防止边缘裁切；按格式导出（TIFF 真实按 DPI 渲染，PDF/EPS 嵌入字体）；颜色模式用 PIL（TIFF）或 ghostscript（PDF/EPS）做真实空间转换；随后**重新打开导出的文件**读取尺寸、DPI、颜色模式、压缩、字体、大小，并用 ghostscript 真实渲染 PDF/EPS 验证能正常显示；任何无法实测的项标 `pass=null` 而不是判过。

**如何复用到新案例**：`python export_artwork.py <要求.json> <作图脚本.py> <输出目录>`。新要求只需换 JSON；新作图脚本只需暴露 `make_figure()`，无需改动本 Skill。

## 好效果

我在沙箱中真实运行了 `selftest.py`（20 项断言全部通过），验证均基于真实生成并重新读取的文件，非纸面推断：

* **格式与颜色**：TIFF 导出为真实 RGB（去掉未要求的 alpha）、CMYK（PIL `convert("CMYK")`，`mode` 实测为 CMYK）、灰度（`mode` 实测为 L）；PDF 经 ghostscript 转 CMYK 后，内容流实测出现 `k` 操作符、无 `rg`。
* **物理尺寸与分辨率**：85 mm 单栏图在 600 dpi 下实测像素 ÷ DPI ≈ 85 mm（亚毫米取整误差内）；TIFF `dpi` 字段实测为 600，且是真实渲染所得而非改标签。
* **字体与压缩**：PDF 用 `pdffonts` 实测字体 `emb=yes`；TIFF `compression` 实测为 `tiff_lzw`。
* **可读与完整性**：PDF/EPS 用 ghostscript 真实渲染成功且位图非空白；`tight_layout` 后正常图不报裁切，故意把文本放到画布外的案例被 `no_clipped_text=False` 检出。
* **诚实性**：故意把文件大小上限设为 30 KB 时，`max_file_size_bytes` 判 False、`all_pass=False`；无法实测的项（如某些透明度核验）标 `pass=null` 并写入 `uncertainty`，没有冒充通过。
* **不同图稿与尺寸**：双栏 180 mm 折线图、带中文标签的柱状图均真实导出并通过预检；中文标签未出现方框。
* **误报修正（实测发现）**：初版把 PDF 文本里的字母（如 "kinetics" 的 k）误判为 CMYK 操作符，已改为按"数值前缀 + 操作符"识别；初版把 matplotlib 视域外、实际不渲染的刻度标签误报为裁切，已改为只检查内容性文本（轴标签/标题/注释/图例）。修正后正常图不再误判，故意超界的注释仍被检出。

**仍会失败或有限制的情况**：物理尺寸存在亚毫米取整误差（容差 0.6 mm）；EPS 的字体嵌入与透明度在不渲染时无法完全核验，已如实标注；线宽取图稿 artist 声明值而非逐像素测量；ghostscript 或 `pdffonts` 缺失的环境，相应检查降级为 `pass=null` 而非判过。以上均写入 `SKILL.md` 的"限制"。
