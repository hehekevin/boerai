---
name: series-style-forge
description: 科研绘图·系列图的素材与风格统一：同一系列多张图的同类对象画法、图标、配色、字体保持一致；新增/替换图沿用已确认的素材与样式规则；原有科学内容准确保留。
---

# series-style-forge

## 四问对应
1. **对象与素材用对**：每张图必须使用案例指定的对象与素材（数量、类型核对清单）。
2. **风格统一**：建立 style_config.json（调色板/字号/线宽/图标形状/画布比例），系列每张图严格套用；新增图沿用同一配置。
3. **内容保留**：原有科学结构（实体/关系/标注）在重绘中不增不减；改动前后逐图 diff。
4. **交付**：系列图稿 + style_config.json（可复用）+ 素材对应关系 + result.json。

## 运行环境（Harbor 契约）
输入：环境提供的原图与要求（`environment/**`）；输出 `/app/output`；Skill 在 `/skills/weekly-skill`。
本题为图片输入场景，产物为实际修改后的图片（不强制原生矢量）。

## 生图工作流（关键）
1. **读图与定位**：先分析原图，列出实体/区域清单（目标区、保护区的像素范围）。用 `pngkit.read_png` 或图像工具确认尺寸。
2. **构造精确提示**：提示词 = ①只修改<目标区域描述> ②其余区域（背景/其他对象/文字）严格保持像素不变 ③风格与色彩沿用原图 ④禁止新增/删除对象。
3. **执行生图**（平台生图工具）：以原图为参考图，局部重绘目标区。
4. **后处理与校验**（强制）：`python scripts/image_edit_audit.py --before 原图 --after 产物 --target-regions "..." --protect-regions "..."`；
   - targets_ok 必须为 true（目标区确实改了）
   - protect_ok 必须为 true（保护区未被误改，changed_ratio ≤1%）
   - 不通过 → 重新生图或本地图像修补后重校。
5. **记录**：前后对照 + edit_audit.json + result.json。

## 工作流程（本题）
1. 分析系列图：逐张提取对象/图标/配色/字体（image_edit_audit 辅助对比）。
2. 冻结 style_config.json（配色 hex、字号阶梯、线宽、图标族、画布尺寸）。
3. 逐张生成/重绘：提示词中固定 style_config；内容以原图为准。
4. 校验：每张图的目标对象数量与配色一致性 + 内容 diff；产出 style_config + 对照 + result.json。

## 资源
scripts/image_edit_audit.py（像素级对比校验，零依赖）、pngkit.py；references/rules.md；examples/。

## 预算
64 请求 / 900 秒 / 16384 token。
