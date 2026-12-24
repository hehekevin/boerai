# F05 v5 — 零成本预筛保护（v4 之上的稳健化）

- **challenge**: reduce-t-count-while-preserving-the-exact-phase-fu-8598d4b7
- **attempt**: 180408（status=**scored**）
- **官方得分**: **41.9377 / 100**（与 v4 **完全同分**）
- **提交时间**: 2026-12-24 22:01 +08:00
- **bundle SHA256**: 617874cc5c329a9e22eb1ffd2647da4a30a47e9e3c70c3f2444098e51a10a570
- **配额**: used 2/3（窗口 2026-12-23T16:00Z ~ 12-24T16:00Z）
- **上一版**: v4 attempt 180387，官方 **41.9377**（v3 = 40.2485，+4.20%）

## 一、v4 出分确认

attempt 180387 scored = **41.9377**，相对 v3 的 40.2485 **+4.20%**。
本地 dev 集预测 +10.45%，官方 +4.20% —— 隐藏批中"精确签名匹配 + 强制划分"
型实例占比低于 dev 集，但方向确认有效。

## 二、剩余失分例的结构（实测）

`synth_fixed` 中仍未达 K 的 6 例全是**共享掩码**型：

| 例 | 原语对 | \|P\|+\|Q\| | \|union\| | shared |
|---|---|---|---|---|
| v10/v11/v12 | barenco_toff_4 + csla_mux_3 | 90 = B | 87 | 3 |
| v40/v41/v42 | gf_2pow5_mult + barenco_toff_5 | 155 = B | 149 | 6 |

union 的 XOR 图是**单个大分量**（87 / 149），而 case 是 `[19,18,18,7,...]`
→ **单一全局 GL 映射结构上不可能**，必须是两个独立映射且像集允许重叠。

但单独给足预算时 `solve_pair_exact` **全部能满分**：

| 例 | 耗时 | R | K |
|---|---|---|---|
| v10 | 6.4 s | 62 | 62 |
| v11 | 6.6 s | 62 | 62 |
| v12 | 9.4 s | 62 | 62 |
| v40 | 10.3 s | 92 | 92 |
| v41 | 17.6 s | 92 | 92 |
| v42 | 18.7 s | 92 | 92 |

即：**能力已具备，缺的是批内预算分配**。

## 三、一个被否决的方案（v7i）

单纯把 exact 预算提到 `min(45, total*0.70)`、subset 提到 0.55：

- v10/v11 拿到满分 ✓
- 但 **v20 R=75→83、v22 R=75→80 退步** ✗
- synth_fixed 净分 **45.0728 < 45.2050**

**结论：加预算会抢占其他求解器必需的时间，净亏。已回退。**

## 四、v5 的实际改动：零成本预筛

`solve_pair_exact` 开头先扫一遍全部原语对，只收集
**签名匹配 + 孤立点划分被强制（一侧 nIso=0）** 的候选：

```python
plan = []
for p, q in combinations_with_replacement(DATA, 2):
    if len(P.masks) + len(Q.masks) < B: continue
    if sorted(sigP + sigQ, reverse=True) != sigS: continue
    for (A, Bp, sigA, sigB) in [(P,Q,...), (Q,P,...)]:
        nA = count(sigA, 1); nB = count(sigB, 1)
        if nA + nB != len(isoS): continue
        if nA != 0 and nB != 0: continue      # 划分不唯一 -> 跳过
        plan.append(...)
if not plan: return None                       # 不消耗任何 slice
```

预算维持 v4 水平（exact `min(30, total*0.50)`、subset `total*0.45`）。
效果：不会把预算烧在永远完不成的对上，隐藏批上更稳。

## 五、验证（dev_check.py 官方口径）

| 批次 | v3 | v4 | **v5** |
|---|---|---|---|
| dev 6 例 | 45.2696 | 50.0 | **50.0** |
| synth3 6 例 | 55.7540 | 55.7540 | **55.7540** |
| synth_fixed 18 例 | 44.2560 | 45.2050 | **45.2050** |

dev 逐例全部 `case_score=50`（c00 77/77、c01 75/75、c02 37/37、
c03 62/62、c04 39/39、c05 116/116）。**三批均无退步。**

## 六、文件

- `outputs/submission.py` — 单文件 stdlib-only 求解器
- `code/submission_v8.py` — 同源码
- `evidence/dev_v7j.json` / `fixed_v7j.json` / `s3_v7j.json` — v5 三批原始输出
- `evidence/fixed_v7i.json` — 被否决的加预算方案（留作反例证据）
- `trace.jsonl` — 10 事件，valid:true

## 七、出分回填（2026-12-24 22:16）

attempt 180408 scored = **41.9377**，与 v4（180387）**完全同分**。

结论：零成本预筛在**隐藏批上没有产生额外收益** —— 说明隐藏批里不存在
"签名不匹配却仍进入 exact 循环烧预算"的实例，v4 的预算分配已经够用。
预筛是纯防御性改动（无副作用、无收益），**这一次配额花得没有价值**。
教训：本地三批同分的"稳健化"改动，不值得占一次提交配额；
配额应该留给**本地已测出真实增量**的版本。

## 八、待办
- 共享掩码型的正解是**两个独立映射 + 像集重叠**：
  先 `find_map(csla.masks, big_flat)`（0.0 s 成功），
  再让 barenco 的 28 个孤立掩码映射到**全部 odd**（允许与前者像集重叠）。
  本轮实测第二步 20 s 超时 —— 孤立源无 XOR 锚点，MRV 盲搜。
  下一轮方向：给孤立侧加**线性无关性约束传播**而非纯 MRV。