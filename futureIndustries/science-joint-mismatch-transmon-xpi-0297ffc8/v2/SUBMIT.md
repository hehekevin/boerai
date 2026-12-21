# F03 v2 — 抗失配 Xπ 脉冲（science-joint-mismatch-transmon-xpi-0297ffc8）

- **attempt**: 175409（2026-12-22 02:32 +08:00）
- **v1**: attempt 175002，score 38.5128
- **本地官方公式复算 score**: 0.43181（预期 43.18，+12.1%）

## 指标（官方 evaluate_public.py 独立验证）

| 指标 | v1 | v2 | 基线上限 |
|---|---|---|---|
| R = joint max gate_infidelity | 0.030685 | **0.0304711** | R_B=0.0312870 |
| L = joint max leakage | 0.000468 | **0.00046787** | L_B=0.00047629 |
| E0 = nominal infidelity | 0.003147 | **0.00316973** | E0_B=0.0031733 |

a_E = a_L = 1，score = 0.2·min(a_R,1,1) + 0.8·g，g=(R_B−R)/(R_B−R+0.002)。

## 方法

v1 用 p-norm(p=16) 近似 max；v2 直接以官方 score 为目标：
- 目标函数 R 用 p=24 p-norm + E0/L 硬惩罚（100×超限）
- scipy differential_evolution 多种子（seed10/11，popsize=16，maxiter=400，sobol）
- L-BFGS-B（p=24/48/96）polish + 真实分数坐标模式搜索
- fast_model.py 向量化三能级演化，单次全网格 ~47ms，与官方 model.py 逐点交叉验证

最优系数（a0,a1,a2,b0,b1,b2）：
```
[0.21275311263991686, -0.12, -0.05271696013574303,
 -9.960170505191233e-05, 0.013682519622424394, -0.049765625]
```

## 文件

- `code/optimize_v2.py` — 优化主脚本
- `code/fast_model.py` — 向量化物理模型（含官方 score 公式）
- `code/candidate_v2_best.json` / `candidate_v2_all.json` — 候选记录
- `outputs/pulse.json` — 提交产物（n=24，六系数 + I/Q 波形）
- `trace.jsonl` — 提交 trace