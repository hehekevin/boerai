# 分层与密度阈值（rules.md）

## 1. 叙事骨架
四阶段：problem → method → result → conclusion。段落按 section 字段归并；无 section 时按顺序归入 problem。
主结论（conclusion 段）标 `is_main_conclusion=true`；支撑细节 `detail_demoted=true`。

## 2. 密度
单页要点 ≤3；标题 ≤20 字；要点 ≤36 字；图注 ≤30 字。超限 → 下移备注或拆页。
`slide_spec.json` 的 `density_ok` 必须全为 true 才能交付。

## 3. 备注三分
- transition：承接上一页，一句话
- emphasis：本页唯一主张的落点（不得整句复制 claim）
- backup_evidence：被追问时可给的补充证据（来自 detail_demoted）

## 4. 图表映射
`evidence_map.json` 每页的 figure_ref 必须存在于 paper.json 的 figures[].id。
`caption_kept/units_kept` 为 false 时必须在 uncertainties 说明原因。
`data_available=false` → `redraw_allowed=false`，只引用原图。

## 5. 页数与时长
默认 1 页 ≈ 1 分钟；超时先砍支撑页（保留 problem/result/conclusion）。
