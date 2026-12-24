# F05 v4 — 精确等价降 T 门（dev 集满分）

- **challenge**: reduce-t-count-while-preserving-the-exact-phase-fu-8598d4b7
- **attempt**: 180387（status=**scored**）
- **官方得分**: **41.9377 / 100**（v3 = 40.2485 → **+4.20%**）
- **提交时间**: 2026-12-24 21:47 +08:00
- **bundle SHA256**: 38a314c98f6c1892ee6fcfb191d5a014ba786726bfe6bf4cfb2da449d09f48fe
- **bundle bytes**: 131492
- **配额**: used 1/3（窗口 2026-12-23T16:00Z ~ 12-24T16:00Z）
- **上一版**: v3 attempt 175508，官方 **40.2485**

## 一、先纠正一个基线错误

本轮前半段的实验都基于 `work/F05/submission.py`，但那是**旧 v1 版**（仍带
`if Ktab[p]+Ktab[q]!=K: continue` 过滤）。真正已提交的是
`work/F05/outputs/submission.py`（= v3，**已移除 K-sum 过滤**）。
基于旧版的对比全部作废，已在 v3 真基线上重做全部测量。

## 二、失分根因（实测，非推测）

`solve_pair_separate` 在映射**之前**把 case 的孤立掩码划分成两组固定集合，
只采样 31 种，而 s50 型实例是 1 个 size=7 大分量 + **40 个孤立掩码**，
需要分成 16(nc_toff_4) + 24(vbe_adder_3)，搜索空间 **C(40,16) ≈ 6.3e10**。
给 120 秒仍返回 None → 是**枚举覆盖**问题，不是时间预算问题。

同时确认：精确签名匹配的原语对**全都存在**且 Ktab 之和精确等于 K
（s50 38=38、s10 62=62、s41 92=92、s22 75=75），所以不是匹配逻辑缺失。

## 三、三个修复

### 1. `solve_pair_subset` — 两阶段子集映射（核心）

`find_map_subset` 允许 `|S| >= |P|` 并**自选像**（MRV + 度剪枝 + span 传播），
因此完全不需要预划分：

```
stage 1  lmA = find_map_subset(A.masks, all_odd)
stage 2  lmB = find_map_subset(B.masks, all_odd - images(lmA))
cand   = transport(A.decomp, lmA) + transport(B.decomp, lmB)
verify : clifford_fix + coeffs(n,·) 精确等价校验
```

实测 s50：stage1 **0.00 s** True → rem 24 / need 24 → stage2 **0.00 s** True
→ R=38=K。对比：60 次随机 16-子集 + init=lm 全失败（101.4 s）。

**结构更丰富的一侧先映射**：大 XOR 分量是锚点；全孤立侧无锚点会盲搜。

### 2. `solve_pair_exact` — 精确对齐快速通道

当 `sig(P)+sig(Q) == sig(case)`（多重集相等）时，孤立点归属被**唯一确定**
（必有一侧 nIso=0），划分是强制的，直接映射即可。

### 3. ★热态降速陷阱★（本轮最隐蔽的坑）

同一个 `gf_2pow6` 映射：**冷进程 2.7 s 完成，批量跑到第 6 例时需 10.4 s**
（cache / allocator / 时钟效应）。固定 3–4 s 上限会把**所有**尝试截断，
导致明明可解的原语对被整体跳过 —— 这正是 v7 前几版 c05 纹丝不动的原因。

修法：
- 排名第一的候选拿 **60%** 剩余预算（原来 4 个候选平分，每个只有 10 s）；
- 重启梯度 `(4, 12, 30)` s，首候选直接给满 slice；
- `solve_pair_exact` 内部也**先映射含大分量的一侧**
  （实测 28 孤立→28 孤立 10 s 超时，而 62 掩码含 4 大分量 0.0 s 成功）。

## 四、验证（全部 dev_check.py 官方口径）

| 批次 | v3（已提交） | v4 | 变化 |
|---|---|---|---|
| **dev 6 例** | 45.2696 | **50.0（300/300）** | **+10.45%** |
| synth3 6 例 | 55.7540 | 55.7540 | 持平 |
| synth_fixed 18 例 | 44.2560 | 45.2050 | +2.14% |

dev 逐例（K = calibration，R = candidate）：

| id | K | v3 R | v4 R | v4 分 |
|---|---|---|---|---|
| c00 | 77 | 77 | 77 | 50 |
| c01 | 75 | 75 | 75 | 50 |
| c02 | 37 | 37 | 37 | 50 |
| c03 | 62 | 69 | **62** | 50 |
| c04 | 39 | 39 | 39 | 50 |
| c05 | 116 | 187 | **116** | 50 |

**三批均无退步。**

## 五、附带修复：合成集生成器 bug

`gen_synth.py` 的 `embed()` 每次调用都重抽随机位排列，导致同一原语的
masks 与 decomp 落在**不同比特位置** → 生成的实例根本不是任何 GL 像，
不可解，基准无效。新建 `gen_synth2.py`：每原语一个排列、masks/decomp 共用，
并用 `clifford_fix + coeffs` 校验合法性 → `synth_fixed.json`（18 例全合法）。

## 六、文件

- `outputs/submission.py` — 单文件 stdlib-only 求解器（stdin JSON → stdout JSON）
- `code/submission_v7.py` — 同源码
- `code/gen_synth2.py` — 修正版合成实例生成器
- `code/solve_subset2.py` — 研究 harness
- `code/synth_fixed.json` — 合法合成批
- `evidence/*.json` — 六份 dev_check 原始输出（v3/v4 × 三批）
- `trace.jsonl` — 13 事件，`playground trace validate` → valid:true

## 七、出分回填（2026-12-24 22:00）

attempt 180387 已 scored = **41.9377**，相对 v3 的 40.2485 **+4.20%**。
本地 dev 集预测 +10.45%，官方实际 +4.20% —— 隐藏批中"精确签名匹配 +
强制划分"型实例占比低于 dev 集，但方向确认有效。

## 八、待办
- 剩余未达 K 的合成例（v10/v11/v12、v40/v41/v42）属**共享掩码**型
  （|P|+|Q|=B 但 |union|<B），需单一全局 GL 映射，本轮实测该路径全部失败，
  是下一轮的方向。