---
name: battery-cycling-plotter
description: 电池充放电与循环性能作图。按 JSON 配置口径从测试 CSV 识别充电/放电工步与有效循环，按活性物质量换算比容量，按指定基准计算容量保持率与库仑效率，缺失记录不补造并在图上标注，输出矢量 figure.svg（可选 PNG）与运行摘要。适用于声明范围内的列名变体/单位/容量计数方式/局部缺失。
---

# battery-cycling-plotter — 电池充放电与循环性能作图

一句话：**工步识别准、换算留公式、指标服从配置、缺失不编造。**

## 适用边界
- 适用：锂/钠电池等充放电测试记录（CSV）+ 作图配置（JSON），双面板（容量 vs 循环、库仑效率 vs 循环）或单面板。
- 不适用：市面所有测试仪私有原始格式；不保证任意异常数据。
- 严禁：补造缺失测量值；擅自改换配置指定的指标口径（容量类型/保持率基准/库仑效率定义）。

## 调用（平台运行契约）
入口脚本位于**包根目录** `plot_cycles.py`（单文件、自包含、零第三方依赖）：

```bash
python plot_cycles.py <数据.csv> <要求.json> <输出目录>
```
产物：`figure.svg`（必需）、`figure.png`（配置 want_png=true 时）、`result.json`。

## 执行步骤（供执行本 Skill 的 Agent 使用）

按顺序执行，不要跳过验证：

1. **定位 Skill 脚本**（二选一，优先第一个）：
   ```bash
   ls /skills/weekly-skill/plot_cycles.py 2>/dev/null || \
     SKILL_DIR=$(dirname "$(find / -name plot_cycles.py -not -path '*/node_modules/*' 2>/dev/null | head -1)") && echo "$SKILL_DIR"
   ```
2. **定位输入材料**（平台测试材料常在 `/env`、`/input`、`/app/case` 或当前目录）：
   ```bash
   find / -maxdepth 4 \( -name "*.csv" -o -name "*require*.json" -o -name "config.json" \) -not -path "/proc/*" 2>/dev/null | head -20
   ```
   用文件内容（表头含 cycle/step/capacity 的是数据；含 active_mass_mg 的是配置）确认角色。
3. **执行**（输出目录优先 `/app/output`，不存在则自建）：
   ```bash
   mkdir -p /app/output 2>/dev/null || mkdir -p ./output
   python "<SKILL_DIR>/plot_cycles.py" "<数据.csv>" "<要求.json>" /app/output
   ```
4. **验证**（必须做）：`ls /app/output`；`cat /app/output/result.json`；确认 `status` 为 success 且 `figure.svg` 存在。
5. **报告**：status 非 success 时按 `status_reason` 排查（缺容量列/单位问题/口径缺失），如实说明，不把失败伪造成成功。

## 配置字段（严格服从）
| 字段 | 含义 | 缺省 |
|-|-|-|
| active_mass_mg | 活性物质量（mg） | 无→不换算 |
| target_cycles | 目标循环数 | 全部循环 |
| retention_basis | first / mean_first_n | first |
| retention_n | mean_first_n 的 n | 5 |
| capacity_type | discharge / charge | discharge |
| coulombic_definition | discharge_over_charge | 同左 |
| figure_width / panel / want_png | 画布与输出 | 640/dual/false |

## 处理流程
1. **列识别**：cycle/step/capacity 等列名变体（中英）自动映射；找不到容量列→失败报告（不猜测）。
2. **工步识别**：step 列文本（charge/放电/d…）；无 step 列时按配置容量类型取列；每循环充电/放电容量分别保留。
3. **单位换算**：列名为绝对容量（mAh）且有 active_mass_mg → 比容量 = cap/(mass_g)，公式写入 result；已是 mAh/g 则原样。
4. **指标**：按 cap_type 取容量；缺失该类型→记 gap（不用另一类型顶替）；保持率基准按配置；库仑效率按定义口径。
5. **绘图**：双面板坐标轴 + nice ticks；缺失循环处不插值，图内标注 "data gaps at cycles [...]"。
6. **自检**：SVG 可解析、PNG 可解码、result 指标与图中一致。

## 资源
scripts/plot_cycles.py（主程序，零依赖）、svgkit.py、pngkit.py；references/rules.md；examples/。
