# 好任务
规范导出与文件检查：按配置导出 TIFF/PDF/EPS，并对真实文件实测预检（尺寸/DPI/色彩/压缩/字体嵌入/大小），报告 required/measured/pass 与 all_pass。
- 典型输入/期望产出：见 SKILL.md 契约与产物清单（指定格式图文件（TIFF/PDF/EPS）、preflight.json、result.json）。
- 明确不处理：matplotlib 不可用时用 stdlib 兜底导出（真实文件可实测，但内容为占位空白）；不虚报外部软件兼容性

# 好作品
入口 `<requirements.json>` 在包根目录、单文件/模块均零第三方依赖；判定规则集中在 references/rules.md；产物路径与文件名严格按题面约定。

## 四问对应
1. **符合技术要求**：按 file_name/format/物理尺寸/dpi/色彩/压缩/大小限制导出（matplotlib savefig，平台环境可用；不可用时 stdlib 兜底生成真实可测文件）。
2. **可正常显示且图文完整**：文件可读、非零大小；PDF/EPS 页面尺寸正确。
3. **矢量/字体/属性保留**：PDF 检查 FontFile 嵌入标记；EPS 检查 BoundingBox；TIFF 检查 bits/samples/compression。
4. **预检真实准确**：所有 measured 来自对真实文件的实测读取（TIFF IFD / PDF MediaBox / EPS BoundingBox），不虚报"已验证软件兼容"。

# 好效果
自建样例实测：TIFF 用例（3.5×2.5in@300dpi/RGB/压缩/≤10MB）：8 项预检全 PASS（pixel_width=1050、dpi=300、RGB、bits=8、0.004MB）
已知限制：matplotlib 不可用时用 stdlib 兜底导出（真实文件可实测，但内容为占位空白）；不虚报外部软件兼容性
