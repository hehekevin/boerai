---
name: relation-arrow-forge
description: 科研绘图·关系图的箭头校正与版面重排：核对节点与关系清单修正箭头方向与端点，横版转竖版时重排节点/文字避免遮挡，科学关系完整保留。
---

# relation-arrow-forge

## 四问对应
1. **连线和箭头正确**：按给出的关系清单（from→to, 类型）核对每条箭头；方向反了/连错对象必须修正并记录。
2. **清楚可读**：重排后节点、标签、连线不交错不遮挡（区域密度检查）。
3. **内容完整与版面**：节点/标签/关系不增不减；满足目标版面（横/竖、尺寸）。
4. **可直接使用**：输出图可直接用（清晰度/尺寸符合要求）。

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
1. 读关系清单（correct relations）与原图；列出节点与连线（方向/端点）。
2. 逐条比对：错误箭头列 fix 清单（方向反转/端点改接/缺失）。
3. 重排：按目标版式重新布局节点（层级/列），文字标签避让。
4. 生图或重绘执行修改 → `image_edit_audit.py` 校验目标区改动+保护区（无关区域）；产出修改说明+result.json。

## 资源
scripts/image_edit_audit.py（像素级对比校验，零依赖）、pngkit.py；references/rules.md；examples/。

## 预算
64 请求 / 900 秒 / 16384 token。
