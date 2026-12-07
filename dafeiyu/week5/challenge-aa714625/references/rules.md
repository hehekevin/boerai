# 规则

## 四问对应
1. **符合技术要求**：按 file_name/format/物理尺寸/dpi/色彩/压缩/大小限制导出（matplotlib savefig，平台环境可用；不可用时 stdlib 兜底生成真实可测文件）。
2. **可正常显示且图文完整**：文件可读、非零大小；PDF/EPS 页面尺寸正确。
3. **矢量/字体/属性保留**：PDF 检查 FontFile 嵌入标记；EPS 检查 BoundingBox；TIFF 检查 bits/samples/compression。
4. **预检真实准确**：所有 measured 来自对真实文件的实测读取（TIFF IFD / PDF MediaBox / EPS BoundingBox），不虚报"已验证软件兼容"。

## 限制
matplotlib 不可用时用 stdlib 兜底导出（真实文件可实测，但内容为占位空白）；不虚报外部软件兼容性

## 维护 v1.0（2026-12）· dafeiyu
