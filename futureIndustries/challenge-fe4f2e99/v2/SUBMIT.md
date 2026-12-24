# F08 challenge-fe4f2e99 · v2

- 提交时间：2026-12-24 19:27 (+08)
- Attempt ID：**180248**（status=**scored**）
- 配额：future-industries-fusion 窗口 12/23 16:00Z–12/24 16:00Z，used=1/limit=1
- bundle SHA256：1d46ab3e9a130306c591630017467f56df056c12c71cce6efc47d5e16698eb64
- bundle bytes：241060
- **本地官方 public 自检：reward=0.041698768**（v1 官方 0.0385628 → 预期 **+8.13%**）
- **官方得分：4.16709 / 100**（v1 = 3.85628 → **+8.06%**；本地自检预测 +8.13%，误差 0.07pp）

## 变更（v1 → v2）
v1 = fix5 几何修复产物；v2 = **fix8 真实收益坐标下降**产物。

fix8 目标函数直接对齐官方评分：
```
reward_hat = atan2(3, 5700*emax) * exp(-v_e - v_pk)
v_e = max(0, emax*1.018 - 0.001)/1e-4     # 1.018 审计膨胀（官方标定）
v_pk = max(0, pk0 + 0.164 - 20)/1.0       # 0.164 粗细网格差（官方标定）
硬护栏：gv_proxy > 0.02 直接拒绝
```
移动集：coil0 全阶 Fourier + coil0 旋转 5 谐波 + 其他线圈低阶。预算 3300 s。

## 官方自检结果（wd_fix8chk2 / res_fix8chk2，wall 2616.6 s）
```
reward=0.041698767830429376  valid=true  feasible=false  evaluator_error=0
J_mT   = 7.451776   (v1: 7.26)
base   = (2/pi)*atan2(3, J_mT) = 0.243657
v_e    = 0.4260   (nominal_e = 0.0010425986)
v_pk   = 1.3393   (peak_field = 21.339305 T)
Σv     = 1.7653   (v1: 1.85)
reward = base*exp(-Σv) = 0.041699  ← 与官方逐位吻合
```

## 几何 29 项约束全部达标
| 指标 | 实测 | 门槛 |
|---|---|---|
| kappa_upper_per_m | 0.51911 | ≤0.55 |
| pack_radius_min_lower_m | 2.52106 | ≥2.5 |
| base_length_sum_upper_m | 196.285 | ≤200 |
| coil_distance_lower_m | 0.91371 | ≥0.85 |
| plasma_distance_lower_m | 2.81137 | ≥2.4 |
| self_distance_lower_m | 0.98844 | ≥0.5 |
| radius_max_upper_m | 20.0668 | ≤22 |
| z_max_upper_m | 9.4545 | ≤10 |
| pack_coil_distance_lower_m | 0.19260 | ≥0.1 |
| pack_plasma_distance_lower_m | 2.45081 | ≥2.4 |
| link_axis_error / interlink | 0 / 0 | ≤0.001 |
| first_current_relative_error | 0 | ≤1e-10 |
| bmin / bmax | 5.0756 / 6.3968 | ≥3 / ≤9 |
| brms_error_upper_T | 0.00055 | ≤0.114 |
| force_per_length_max | 1.44376e8 N/m | — |

仅剩 **nominal_e** 与 **peak_field** 两项超限。

## 优化轨迹（真实运行记录）
```
it1 R=0.02023 emax=0.001136 pk0=21.342 t=456s
it1 R=0.02066 emax=0.001134 pk0=21.335 t=1367s
it1 R=0.02101 emax=0.001133 pk0=21.336 t=1671s
it1 R=0.02127 emax=0.001132 pk0=21.335 t=1709s
it1 R=0.02209 emax=0.001128 pk0=21.336 t=1860s
it1 R=0.02226 emax=0.001127 pk0=21.341 t=2885s
it1 R=0.02281 emax=0.001124 pk0=21.344 t=3286s
it1 R=0.02297 emax=0.001123 pk0=21.357 t=3392s
```
emax 从 fix5 的 0.00116 降到 0.001123（−3.2%）。

## 峰值场瓶颈：已穷尽微调路线
coil0 热点 t≈0.484（R=8.4 m, Z=−0.2 m，中平面附近）：
**自场 13.7 T + flip 对称拷贝互场 14.5 T 同向矢量叠加**。

已验证无效的四条路线：
1. 均匀截面旋转 a0∈[−0.6,0.6] → 最低仅 21.26 T
2. 谐波旋转 s1/c1/s2/c2 ±0.5 → 最低 21.30 T（−0.05 T）
3. fix6 加权和（pk 权重 40）→ pk −0.11 T 换 emax +0.0002，比率极差
4. fix7 字典序（gv=0 → pk<19.85 → min emax）→ pk 每 −0.01 T 换 emax +0.00006（v_e +0.6），得不偿失

**结论：Fourier/旋转微调已到极限，下一步必须动几何拉开 coil0 与 flip 拷贝的 0.14 m 间隙。**

## 历史
- v1 attempt 178633：**3.856283**（2026-12-23 出分）
- v2 attempt 180248：scoring（本地自检 0.041699，预期 ~4.17）