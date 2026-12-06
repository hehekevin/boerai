# 预检实测方法与诚实降级

原则：`preflight.json` 的每个 `measured` 都来自对**真实导出文件**（或其真实渲染）的读取；无法实测的一律 `measured=null, pass=null`，写入 `uncertain_checks` 与 `uncertainty`，绝不静默判过。

## 可读性
- TIFF：`PIL.Image.open` 成功。
- PDF：`pypdf.PdfReader` 成功且页数 ≥ 1。
- EPS：文本可解析且含 `%%BoundingBox`。

## 物理尺寸
- TIFF：`像素 ÷ 实测 DPI × 25.4`（mm）。
- PDF：`MediaBox 磅 ÷ 72 × 25.4`。
- EPS：`%%BoundingBox` 磅 ÷ 72 × 25.4。
- 取整容差默认 0.6 mm。

## 分辨率
- TIFF：读 `info['dpi']`，且像素 = 物理尺寸 × DPI（真实渲染的证据）。
- PDF/EPS：矢量内容分辨率无关，标 `"vector (no raster dpi)"`，`pass=null`，不虚构数值。

## 颜色模式
- TIFF：`Image.mode`（RGB/CMYK/L）。
- PDF：解析页面内容流颜色操作符——`k/K`→CMYK、`rg/RG`→RGB、`g/G`→Gray，CMYK 优先于 RGB 优先于 Gray（含灰线的彩图仍判 RGB）。
- EPS：查 `setcmykcolor`/`/DeviceCMYK` 与 `setrgbcolor`/`/DeviceRGB`。

## 字体嵌入
- PDF：优先 `pdffonts` 读 `emb` 列（`all_embedded`）；`pdffonts` 缺失时降级为 pypdf 字体描述符探测并注明，必要时 `pass=null`。
- EPS：列 `%%DocumentFonts` 声明字体，注明需渲染复核，`pass=null`。

## 裁切与显示
- 裁切：导出前对 Figure 检查可见文本布局包围盒是否越出画布；`tight_layout` 后仍越界者列出文本与方向。
- 显示：PDF/EPS 用 ghostscript `-sDEVICE=png16m` 真实渲染，要求返回码 0、输出非空、位图含非白内容。

## 不做什么
- 不用"改 DPI 标签"冒充高分辨率；不插值放大位图冒充恢复细节。
- 不声称在未实际运行的软件中验证过兼容性。
- 不把单个未实测项当作通过。
