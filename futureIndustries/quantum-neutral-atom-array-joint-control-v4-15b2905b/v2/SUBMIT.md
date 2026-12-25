# F02 中性原子阵列联合控制 · v2 提交记录

- **题目 ID**: quantum-neutral-atom-array-joint-control-v4-15b2905b
- **attempt_id**: **181595**
- **提交时间**: 2026-12-25 21:27 (+08:00)
- **配额**: 3 次/天，本次为当日第 1 次
- **bundle_sha256**: 17033567a9c8b73a25c3266f2509c5d169db7683dafaf0aea4389c660abba9a1
- **bundle bytes**: 13679400
- **本地 eff_proxy**: **0.9394195**（v1 = 0.8939 → **+5.1%**）
- **评分状态**: **scored = 23.677**（v1 = 24.335 → **−2.70%，本地预测方向反了**）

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
---

## ★出分回填（2026-12-25 22:05）：官方 23.677，比 v1 的 24.335 **退步 2.70%**★

本地 eff_proxy 预测 +5.1%，官方实际 **−2.70%**。**方向反了。** 必须记录根因。

### 根因：本地代理与官方的「测量协议」不一致（不是公式错，是协议错）

官方 `spec/EVALUATION.md` 第 2 条：

> **交付率 r**：另测 **32 个 10 秒窗口**，记完整交付总数 **除以 320 秒**。

本地 `eff_proxy = mean_g[(1/mean_s)·min(1, p/0.90)]` 用的是
**单请求平均耗时的倒数**；`test_submission.py` 只跑独立单请求，
**完全没有模拟 10 秒窗口**。

两者在窗口尺度上不等价。关键代码 `prepare_api/service.py:24`：

```python
self.deadline = min(5., available_seconds)   # 窗口剩余不足 5 s 时，请求 deadline 被压缩
```

配合 `_cost()` 里 `complete = seconds <= remaining + 1e-12`。

### 降 z 的真实代价

更早放弃修复 → **reload 次数增加**（每次 0.5 s + 5 ms 固定开销）。
单请求平均耗时确实降了（1.212 → 1.150），但在 10 秒窗口里：

1. reload 的固定开销累积，窗口内能处理的请求数反而变少；
2. 窗口尾部更容易撞上被压缩的 deadline 而失败。

### 官方口径反解

两版分数都 > 20，说明 `x > b`，用 `score = 20 + 80d/(d+0.30)` 反解：

| 版本 | 官方分 | d = x − b（阵列/秒） |
|---|---|---|
| v1 | 24.335 | **0.017188** |
| v2 | 23.677 | **0.014453**（−15.9%） |

注意官方 d 是 **0.017 量级**（有效交付率的绝对超出量），
本地 eff_proxy 是 **0.89 量级**（1/秒的吞吐代理）——**根本不是同一个量**。

### 教训（跨题通用）

**本地代理必须与官方评分的「测量协议」对齐，不只是公式对齐。**

- F08 的问题是「公式系数错」（三处标定），
- F02 这次是「测量协议错」（单请求 vs 32×10 s 窗口）。

后者更隐蔽，因为公式看起来一模一样，而且本地扫描内部自洽
（z=0.60 在单请求口径下确实是内点最优，两侧都退步）——
**自洽不等于正确**。

### 后续要求

若要继续优化 F02，**必须先实现窗口级 bench**：
32 个 10 秒窗口、按 `available_seconds` 递减传入 `run_request`、
统计完整交付总数 / 320 s。否则任何单请求代理都不可信。

**当前最优仍是 v1（z=1.00，官方 24.335）。**
