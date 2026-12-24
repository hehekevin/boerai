# F09 驾驭燃烧的等离子体 · v2

- **challenge-id**: challenge-e695018b
- **提交时间**: 2026-12-24 20:25 (+08:00)
- **attempt_id**: **180290**（status=submitted）
- **配额**: future-industries-fusion 窗口 12/23 16:00Z–12/24 16:00Z，used=1/limit=1，refused=false
- **bundle SHA256**: b07e2a5832160a6db8584c21f87e48833ccd8e7564ab3d3bc21dd42ccaac145f
- **bundle bytes**: 38029
- **提交物**: `outputs/controller.onnx`（120 节点 / 8016 字节，opset18）
- **本地官方自检**: **S = 0.328753**（v1 官方 33.2429 → 0.31921，**+2.99%**）
- **官方得分**: 待出分回填

## 一、v1 → v2 变更

v1 = 控制器 v6（`gas_drop = 0.5e22`）。v2 = **控制器 v10（`gas_drop = 0.22e22`）**。

核心是先把物理机制解出来，再据此调参，而不是盲扫。

### 从真实轨迹反推的两条关系（4 场景 × 2401 步）

```
P_LH  = 3.172874e-7 · n_line^0.717          # Martin L-H 阈值，W；残差 1.6e-14
P_SOL ≈ P_fus/5 + P_NBI_abs + P_EC_abs − P_rad   # 残差 min −0.006 / max 2.565 / mean 0.711 MW
```

换成 MW 与 1e19 单位：

```
P_LH[MW] = 13.3184 · (n/1e19)^0.717
校验：n=5.1e19 → 42.83 MW；n=5.9e19 → 47.55 MW（与实测吻合）
```

据此在 ONNX 图内实现**在线余量代理** `m_hat = P_SOL / P_LH`，RMS 误差仅 **0.065–0.074**，
可作实时护栏。LH 违反定义为 `max(0, 1 − P_SOL/P_LH)/0.1` 的时间平均。

## 二、候选对比（官方 eval.py，coarse 4 场景，runtime 版本零差异）

| 版本 | 改动 | S | Q | 违反 |
|---|---|---|---|---|
| v6（= v1 已提交） | gas_drop 0.5e22 | 0.31921 | 2.44 | 全 0 |
| v7 | gas_drop 0.35e22 + m_hat 护栏 | 0.32568 | — | LH 0.0033 |
| v8 | v7 但全部护栏阈值提前 | 0.31745 | — | LH 0.0013 + domain 0.0084 |
| v9 | gas_drop 0.28e22 | 0.32707 | 2.4836 | LH 0.0147 |
| **v10（本次提交）** | **gas_drop 0.22e22** | **0.32875** | **2.5266** | **LH 0.0211** |
| v11 | L-H 余量闭环 servo（目标 m=1.22） | 0.32719 | — | — |

**两个反例很有价值**：
- v8 把 thin 1.12→1.20、crit 1.06→1.14、mid 1.30→1.38 全部提前 → **分数反降**。
  过度保守损失的 Q 大于省下的违反。
- v11 用余量闭环线性调供气（比固定斜坡"更聪明"）→ **也不如简单降密度的 v10**。

结论：本工况下单调降 `gas_drop` 最有效，复杂闭环无额外收益。

## 三、v10 自检明细

```
S    = 0.328753          （排名指标）
Q    = 2.526619
base = Q/(Q+5) = 0.335691
Σv   = 0.021103          （仅 LH）
S    = base · exp(−Σv) = 0.328753  ✓ 逐位吻合
```

| 场景 seed | Q | 违反 |
|---|---|---|
| 2026100801 | 2.3441 | 无 |
| 2026100802 | 2.1032 | LH 0.0211 |
| 2026100803 | 2.4100 | 无 |
| 2026100804 | 3.2584 | 无 |

其余六项约束 **q_min / betaN / greenwald / q95 / domain / fail 全为 0**。

### 接口全约束自检（本地 onnxruntime）

- 签名：`observation float32[1,25]` + `state float32[1,64]` → `command float32[1,6]` + `next_state float32[1,64]` ✓
- **2400 步连续回放**：全部输出有限，`state_max = 25.05`（界 100）✓
- runtime 版本与要求**逐项一致**，`version_differences = {}` ✓

## 四、剩余余量（已量化，留待后续）

| 量 | v10 实测 | 限值 | 余量 |
|---|---|---|---|
| betaN | 1.4579 | min(2.8, 4·li3) | **1.25** |
| greenwald | 0.772 | 0.85 | 0.078 |
| q95 | 4.93 | ≥3.0 | 1.93 |
| q_min | 1.078 | ≥1.0 | 0.078（紧） |

- **Ip 不能抬**：q_min 最低 1.078，Ip 10.5→13 MA 会把 q_min 压到 0.87 直接违反。
- **辅助功率已到顶**：NBI 全程 33 MW 满功率，EC 均值 18.5–19.2 已饱和 20 上限。
- 所以 Q 只能靠密度/约束余量，而 `P_fus ∝ n²`，`dS/dQ ≈ 0.089`。
- 若消除 LH 0.0211 的瞬态违反，S 可达 **0.335691**（再 +2.1%）。已构建 v13
  （薄余量预切断：`m_hat<1.16 → gas 0.18e22`、`m_hat<1.06 → gas 0.04e22`）待验证。

## 五、踩过的坑（避免重犯）

1. **状态槽存原始 `n_line ≈ 5e19` 直接判 0**（`next_state` 须在 [−100,100]）→ 改存 `n/1e19`。
2. `const('sidx6',[7])` 与已注册的 `st(6)` **撞名**（const 有 `_seen` 去重）→ Concat
   报 `ShapeInferenceError (65) vs (64)`；改名 `tailstart7`。
3. L-H 代理块插到辐射计算之前 → `NameError: Prad_abs_mw`；须放在 `ev_active` 之后。
4. Martin 系数换算：`3.172874e-7 · (1e19)^0.717 / 1e6 = 13.3184`（初写 5.3757 是错的）。

## 六、文件

- `outputs/controller.onnx` — 提交物（v10）
- `code/build_controller_v10.py` — 生成源码（含自检回放）
- `code/build_controller_v9.py` — 次优候选源码
- `evidence/selfcheck_details.json` — v10 官方 eval.py 完整输出
- `evidence/v9_details.json` — v9 对照
- `trace.jsonl` — 真实会话轨迹（10 事件，validate 通过）