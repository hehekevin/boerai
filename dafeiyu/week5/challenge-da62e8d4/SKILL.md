---
name: reproduce-forge
description: 论文复现与方法验证：代码/数据/参数/依赖/许可证定位到版本（缺失显式登记），运行参数按论文复原（非仓库默认），结果对比带容差，差异可归因。
---

# reproduce-forge

## 四问对应（不可违反）
1. **找得齐**：code/data/params/deps/license 五项逐一判定 located / paper_only / repo_only / missing；missing 必须显式登记（不得默默跳过）。
2. **跑得对**：论文参数与实际运行参数逐项比对（`--params`）：缺失项=可能用默认值（必须复原）；值不一致=按论文复原；单位不一致=记录换算。
3. **对得上**：复现结果 vs 论文结果逐指标对比（相对容差 2% / 绝对 0.01）；超差指标列明 diff/rel_diff。
4. **归因**：差异归因候选（随机种子/数据版本/超参/评价口径/预处理）按证据强弱排序，写清是"证据"还是"假设"。

## 运行环境（Harbor 契约）
执行时原始输入为 `/input/case.json` 与 `/input/task.md`；输出 `/app/output`；Skill 安装于 `/skills/weekly-skill`。脚本以自身所在目录定位资源，不依赖外部路径。

## 工作流程
1. 读 `/input/case.json`：论文声明（参数/结果）、仓库信息、复现运行记录。
2. `python scripts/reproduce_audit.py --paper paper.json --repo repo.json --results results.json --out /app/output`
3. 按 find_all 缺失项补登记；按 run_right 逐个复原参数（记录换算）；按 match_up 计算容差；按 attribution 排序归因。
4. result.json：conclusion = reproduced_within_tolerance / partial / not_compared，并附证据定位。

### 交付（0 模型请求）
组装 `/app/output/result.json`：case_id、result（主结果）、evidence（来源/定位/依据）、status、uncertainties。

## 资源
- scripts：reproduce_audit.py
- references/rules.md、templates/result.schema.json、examples/minimal-example.md
- 全部脚本为 Python 标准库实现（零第三方依赖）

## 预算
64 次模型请求 / 900 秒 / 单响应 16384 token；确定性步骤 0 请求。
