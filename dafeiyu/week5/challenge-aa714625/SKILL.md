---
name: export-preflight-forge
description: 规范导出与文件检查：按配置导出 TIFF/PDF/EPS，并对真实文件实测预检（尺寸/DPI/色彩/压缩/字体嵌入/大小），报告 required/measured/pass 与 all_pass。
---

# export-preflight-forge

## 四问对应
1. **符合技术要求**：按 file_name/format/物理尺寸/dpi/色彩/压缩/大小限制导出（matplotlib savefig，平台环境可用；不可用时 stdlib 兜底生成真实可测文件）。
2. **可正常显示且图文完整**：文件可读、非零大小；PDF/EPS 页面尺寸正确。
3. **矢量/字体/属性保留**：PDF 检查 FontFile 嵌入标记；EPS 检查 BoundingBox；TIFF 检查 bits/samples/compression。
4. **预检真实准确**：所有 measured 来自对真实文件的实测读取（TIFF IFD / PDF MediaBox / EPS BoundingBox），不虚报"已验证软件兼容"。

## 运行环境（Harbor 契约）
入口脚本在**包根目录**同名文件；零第三方依赖（纯标准库）。

```bash
python export_artwork.py <requirements.json> <plot_script.py> <output-dir>
```

产物：指定格式图文件（TIFF/PDF/EPS）、preflight.json、result.json

## 工作流程
1. 读要求.json 与作图脚本（make_figure()）。
2. `python export_artwork.py <要求.json> <作图脚本.py> <outdir>`（动态 import 作图脚本 → savefig → 实测）
3. 核对 preflight.json 每行 required/measured/pass 与 all_pass；未通过项按 required 修正后重跑。
4. 交付导出文件 + preflight.json + result.json。

## 执行步骤（供执行本 Skill 的 Agent）
1. 定位：`ls /skills/weekly-skill/<requirements.json> 2>/dev/null || find / -name "<requirements.json>" -not -path '*/node_modules/*' 2>/dev/null | head -1`
2. 找输入：`find / -maxdepth 4 \( -name "*.csv" -o -name "*.json" -o -name "*.png" -o -name "*.jpg" -o -name "*.tif" \) -not -path "/proc/*" 2>/dev/null | head -20`，按内容判断角色。
3. 执行（输出目录优先 /app/output）并核对产物四件套。
4. 如实报告 status；失败按 result.json 的 reason 排查。

## 资源
scripts/<requirements.json>（+ 依赖模块）；references/rules.md；templates/result.schema.json；examples/；SUBMISSION.md。

## 预算
64 请求 / 900 秒 / 16384 token。
