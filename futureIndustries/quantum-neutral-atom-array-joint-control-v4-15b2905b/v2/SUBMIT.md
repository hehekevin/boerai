# F02 中性原子阵列联合控制 · v2 提交记录

- **题目 ID**: quantum-neutral-atom-array-joint-control-v4-15b2905b
- **attempt_id**: **181595**
- **提交时间**: 2026-12-25 21:27 (+08:00)
- **配额**: 3 次/天，本次为当日第 1 次
- **bundle_sha256**: 17033567a9c8b73a25c3266f2509c5d169db7683dafaf0aea4389c660abba9a1
- **bundle bytes**: 13679400
- **本地 eff_proxy**: **0.9394195**（v1 = 0.8939 → **+5.1%**）
- **评分状态**: scoring（待回填）

## 一、v1 → v2 变更：一行

```diff
-    "r": "inf", "u": 1, "s": "inf", "z": "1.00", "b": None,
+    "r": "inf", "u": 1, "s": "inf", "z": "0.60", "b": None,
```

其余全部保持 v1 不变：FastDetector（与官方 MATCH_R3 逐位等价的向量化检测器）、
Hungarian 路由、V1 确认图交付、`detector/` 官方模型、strategy.json 的
entrypoint 与 python_distributions（numpy 2.2.6 / scipy 1.15.3）。

与 v1 `policy.py` 逐行 diff 的净差异 = **z 一行 + 5 行 docstring + 1 行注释改写**，
无其它改动（行尾已归一化为 LF）。

## 二、z 的真实语义（先读代码，别猜）

`prepare_api/baseline.py:130`：

```python
if self.rounds >= self.r or (self.rounds > 0 and
        (defects / count > self.z or self.stagnation >= self.s)):
    return self._reload_or_stop(...)
```

**z 不是修复轮数上限，而是「放弃当前修复轮、转去 reload」的缺陷率阈值。**
降 z = 更早放弃修复、更早重装载。这与直觉相反，必须实测。

## 三、扫描结果（24 requests × 8 holdout groups，节点 fi-f02-dev 16C31G）

| 变体 | mean_p | mean_s | **eff_proxy** |
|---|---|---|---|
| V1_u1（z=1.00，= v1 已提交） | 0.9792 | 1.212 | 0.8939 |
| V2_u1 | 0.9792 | 1.210 | 0.8939 |
| V2_u2 | 0.9688 | 1.297 | 0.8406 |
| **V1_u1_z060（本次提交）** | **0.9792** | **1.150** | **0.9394** |
| V1_u1_z080 | — | — | 0.9340 |
| V1_u1_z040 | 0.9792 | 1.266 | 0.8743 |
| V1_u1_z025 | 0.9583 | 1.481 | 0.7182 |
| V2_u1_z060 | 0.9896 | 1.253 | 0.8618 |
| V2_u1_z060（复测） | 0.9792 | 1.258 | 0.8706 |
| V2_u1_z040 | 0.9792 | 1.318 | 0.8246 |
| V2_u1_z025 | 0.9688 | 1.492 | 0.7131 |
| V2_u1_r4 | 0.9688 | 1.406 | 0.7660 |

**z=0.60 是真实内点最优**：两侧（0.80 / 0.40）都退步，0.25 大幅崩塌。
**V2 交付在所有 z 下都不如 V1** —— 确认图的代价大于它带来的假阳性收益。

## 四、增益机理（定位到 group 0）

group 0 是 n=10 的最大阵列。z=1.00 时它把整个 5 s 请求预算耗在修复轮上直到超时：
`control_preparation_cpu = 0.887 s`、`complete = False`、reload 3–4 次。

降 z 到 0.60 让它早点放弃修复并重装载：

- overall `mean_s` 1.212 → **1.150**
- group 6 的 p 0.958 → **1.0**
- group 0 的 mean_s 显著下降（2.67 量级 → 1.9 量级）

z=0.40 反而过头：group 0 变得**过于急切地 reload**，p 掉到 0.917、mean_s 反弹到 2.19。

## 五、评分公式（官方）

```
effective = r · min(1, p/0.90)，8 组等权 → x
总分 = 20·min(1, x/b) + 80·d/(d+0.30)，d = max(0, x−b)，对照 id=2
eff_proxy = mean_g[(1/mean_s)·min(1, p/0.90)]
```

计时是**模拟成本模型**（`motion.py wait_seconds` 只累计真空损失、不真 sleep），
所以节点负载不会污染数值，本地代理与平台口径一致。

## 六、提交物

- `outputs/policy.py`：cand06 几何 + z=0.60 + FastDetector patch
- `outputs/strategy.json`：entrypoint=policy.py，numpy 2.2.6 / scipy 1.15.3
- `outputs/detector/`：官方 MATCH_R3（detector.json + templates.npz）
- `trace.jsonl`：18 条真实工作记录，`playground trace validate` 通过
- `code/`：sweep_delivery.py / test_submission.py / verify_detector.py / bench.py

## 七、风险

只改一个已实测的标量参数，不引入新代码路径，不触碰模拟器内部状态或私有结果。
风险极低。