# 规范导出与文件检查 Skill

把"读技术要求 → 调用作图脚本 → 按规范导出 TIFF/PDF/EPS → 对真实文件逐项预检"固化为可复跑脚本链。

## 调用
```bash
python export_artwork.py <要求.json> <作图脚本.py> <输出目录>
```

## 产物
- 按 `file_name` 与格式导出的图文件
- `preflight.json`：逐项 `required/measured/pass` + `all_pass`
- `result.json`：状态、产物、实测、不确定性、工作日志

## 自测
```bash
python selftest.py    # 20 项断言，含真实颜色转换、字体嵌入与两个不合格案例的检出
```

## 文档
- `SKILL.md`：适用边界、工作流、实测方法、异常处理、限制
- `SUBMISSION.md`：任务选择、设计与实际验证效果
- `references/spec_fields.md`：要求字段与别名、单位换算、默认规则
- `references/verification.md`：逐项实测方法与诚实降级

## 依赖
Python 3.9+，matplotlib、Pillow、pypdf；可选 ghostscript（CMYK/灰度 PDF/EPS 转换与渲染验证）、poppler `pdffonts`（字体嵌入实测）。缺失的可选工具会使对应检查降级为 `pass=null` 并注明，不会冒充通过。
