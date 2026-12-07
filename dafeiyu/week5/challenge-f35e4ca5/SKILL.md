---
name: figure-parse-forge
description: 科研图表解析：坐标轴类型（线性/对数/双轴）与单位量级读准（mV≠V、对数≠线性），曲线/数据点/误差线/峰位提全，图注要素完整，数值带像素定位。
---

# figure-parse-forge

## 四问对应（不可违反）
1. **读得准**：轴类型（linear/log）、刻度起点与间隔、单位量级必查——`chart_parse.py` 的内置量级陷阱表（mV vs V、μm vs m、mg vs g、MPa vs Pa）触发即列入 issues；对数轴最小值≤0 立刻报错。
2. **提得全**：曲线系列按颜色分离（容差 24）逐点提取，标注像素坐标+数值；误差线/峰位/数据点逐项记录。
3. **说得清**：图注五要素（轴标签单位/图例/误差线定义/n/统计方法）逐项核对，缺失列明。
4. **回得去**：每个数值带像素坐标（px,py）或图表位置定位，可回到原图核对。

## 运行环境（Harbor 契约）
执行时原始输入为 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。脚本以自身所在目录定位资源，不依赖外部路径。

## 工作流程
1. 读 `/input/case.json`：图表元数据（axes/plot_box/series_colors）与图注。
2. `python scripts/chart_parse.py --image chart.png --meta chart_meta.json --out /app/output`（或 --caption 文字核对）
3. 按 axes.issues 与 unit_issues 复核轴与单位；caption_missing 逐项补说明。
4. result.json 汇总：轴清单、系列点数、图注缺项、量级陷阱。

### 交付（0 模型请求）
组装 `/app/output/result.json`：case_id、result（主结果）、evidence（来源/定位/依据）、status、uncertainties。

## 资源
- scripts：chart_parse.py, pngkit.py
- references/rules.md、templates/result.schema.json、examples/minimal-example.md
- 全部脚本为 Python 标准库实现（零第三方依赖）

## 预算
64 次模型请求 / 900 秒 / 单响应 16384 token；确定性步骤 0 请求。
