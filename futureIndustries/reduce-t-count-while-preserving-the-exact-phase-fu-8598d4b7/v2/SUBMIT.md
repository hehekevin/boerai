# F05 reduce-t-count-while-preserving-the-exact-phase-fu-8598d4b7 · v2

- 提交时间：2026-12-22 04:05 (+08)
- Attempt ID：175475
- 配额：future-industries-quantum 窗口 20:00–24:00，used=2/limit=3
- 方法：单文件 stdlib-only 运行时求解器（protocol 3.0.0，stdin JSON→stdout JSON）。内嵌 18 个 Circuit-to-Tensor 原语（masks+archive decompositions）。
- **核心突破（c05）**：识别片段内一般可逆 GF(2) 变换（非简单位移）。题面允许「对其中一个片段施加可逆 GF(2) 变换，再对整个实例施加可逆 GF(2) 变换」。此前枚举所有 gf4/gf6 位移组合的对称差均不匹配 c05 奇数集。
- **子集嵌入两步法**：
  1. 把满秩 gf6 的大 XOR 分量（138 点）嵌入实例大分量（203 点），得全局映射 G（find_map_subset，MRV+前向检查）。
  2. 余集 rem（68 点）的 XOR 分量结构恰为 [64,4×1]，与 gf4 大分量同构。求 gf4 大分量（64 点）到 rem 大分量（64 点）的 GF(2) 映射 T。
  3. cand = gf6_decomp 经 G + gf4_decomp 经 T，clifford_fix 后 coeffs mod8 精确等价，R=116=K。
- 新增函数：find_map_subset（子集嵌入）、solve_pair_fragment（片段变换策略）。solve_case 调度：single→separate→fragment→coset→shifted→fallback。fragment 优先锚定大分量更接近实例大分量的片段（满秩锚），跳过小锚避免超时。
- dev 集全 6 例：c00-c05 全部 R=K、coeffs mod8 精确等价，各 50 分，TOTAL 300/300，运行 25s（≤180s 限制）。
- c05 从 v1 的 R=187（29.1 分）提升到 R=116（50 分）。
- 预期分数：50/100（v1 40.25→50，+9.75）
- v1 评分：40.2485/100（attempt 175017）
- **评分状态：待出分**