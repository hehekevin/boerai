# F07 challenge-40bba745 · v1（首提交）

- 提交时间：2026-12-23 20:24 (+08)
- Attempt ID：**178634**
- 配额：future-industries-fusion 窗口 used=1/limit=1（与 F08 共用聚变组窗口，本日为 F08+F07 各 1 次获准入）
- bundle SHA256：fb2b28b17764b046a4159c1b15bcd02442aebf4f19d740b47d6486c61d4333db
- **官方得分：3.222248/100**（本地估 4.0，f_alpha 私有种子有少量损失）

## 设计
- 提交 **QHS46 原构型**（nfp=4，21 模，rbc00=6.0）。
- 本地指标：A=6.699、kappa=3.11、iota_min=1.015、lgradb 达标、Boozer e_B=2.17e-5 收敛。
- 违反：eps_eff_max=0.01275（v=1.33）、well=-0.00153（v=0.15）。
- compact=1/(1+exp(2.199))≈0.10 → S≈0.10/2.48≈0.040。

## 候选扫描结论（为何选 QHS46）
- qaw_f80（QA m0×0.8，A=4.81）：eps/lgradb/几何全过，但 SIMPLE 实测 α 损失 23.4% → 真实分 0.02。
- qhsF_f104–106（QHS46 m0 放大）：well 转正但 A=6.96–7.10 更大，分 0.03。
- qhsX_f108：f_alpha≈5.5% 贴门槛且 A=7.23，分 0.02。
- ESTELL：Boozer 不收敛 + iota/well 双硬违反，弃用。
- QHS46 是当前最有把握的非零候选；QH 对称性保 α 约束，f_alpha 达标概率高。

## 下一步
- 找 A<5.5 且六项全达标的构型（QA/QH 混合 shaping、ConStellaration 数据库起点）。
- 若官方 f_alpha 超 5%，按实际违反量修正估分。

## 历史
- v1 attempt 178634：**3.222248**（2026-12-23 出分）
