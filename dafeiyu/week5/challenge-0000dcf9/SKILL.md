---
name: local-edit-forge
description: 科研绘图·局部修改与连续版本保护：只改图中指定对象/区域（颜色/材质/形状/替换素材），其他区域保持原样；多轮修改基于指定版本并继承已确认结果。
---

# local-edit-forge

## 四问对应
1. **指定部分改好**：目标对象的属性修改准确落实（颜色/材质/形状按指令）。
2. **不该改的保持原样**：保护区像素差 ≤1%（image_edit_audit protect_ok）。
3. **多轮继承**：每轮基于指定基线版本（chain 记录 baseline_used）；前轮确认结果不被覆盖。
4. **融合与交付**：局部视觉融合自然（边缘无明显痕迹）、产物符合要求。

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
1. 读指令：目标对象/区域 + 要改的属性 + 指定基线版本。
2. 圈定 target-regions（目标）与 protect-regions（其余全部/指定保护对象）。
3. 生图（原图为参考，仅局部重绘）或本地像素修补。
4. `image_edit_audit.py --before 基线 --after 产物 --target-regions ... --protect-regions ... --chain "vN"`；
   targets_ok/protect_ok 双通过才算完成；多轮时 before 必须用指定基线。
5. 产出前后对照+修改记录（含版本链）+result.json。

## 资源
scripts/image_edit_audit.py（像素级对比校验，零依赖）、pngkit.py；references/rules.md；examples/。

## 预算
64 请求 / 900 秒 / 16384 token。
