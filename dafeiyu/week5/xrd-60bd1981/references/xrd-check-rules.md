# XRD 检查规则与容差（xrd-check-rules.md）

## 1. 真值优先级
`data.json` 是唯一依据。字段：`samples[].name / peaks[] / card`，`panel`（dual-column/single-column），`x_range`。字段缺失时对应检查降级为"仅格式检查"并在 result.json 声明。

## 2. 峰位标签判定
- 模式：文本内含 `xx.x`（1-2 位整数 + 1 位小数）且长度 ≤ 12。
- 匹配：与全部给定峰位求差值；取 **差值 < 1.2° 且唯一最近** 的峰位为目标值。
- 修正：最小替换（只改数字串），不重排标签位置。
- 无匹配 / 多候选等距：`fixed: null` 转人工复核。

## 3. 卡片号判定
- 模式：`PDF#NN-NNNN` / `NN-NNNN` / `JCPDS NN-NNNN`。
- 面板归属：文本 `x` 与 `viewBox 宽/2` 比较（可配置）；取该面板样品的 `card`。
- 修正：保留原前缀写法，只替换编号本体（保留连字符与位数）。
- 归属不唯一（单面板多样品 / 样品缺 card）：转人工复核。

## 4. 图例配色判定
- 图例色块（class 含 legend 的 rect/line）与曲线 stroke 依次比对。
- 重复色 / 数量不匹配：warning，输出 `图例色 → 曲线色` 对照表；不自动改色。

## 5. 保留原则（硬约束）
- 曲线 `polyline/path` 的 points/d 属性不得改变。
- 坐标轴、刻度线、标题、反射指数 `(hkl)` 不做修改。
- 所有修改必须在 issues.json 中有 original 与 fixed 两值可对照。

## 6. 容差可配置
`fix_figure.py` 顶部 `nearest_peak(tol=1.2)`；如案例刻度更密可调小。改动写入 SUBMISSION.md 的"好作品"节。
