# F05 reduce-t-count-while-preserving-the-exact-phase-fu-8598d4b7 · v1

- 提交时间：2026-12-21 23:01 (+08)
- Attempt ID：175017
- 配额：future-industries-quantum 窗口 20:00–24:00
- bundle SHA256：3a9dd5e2e9569ea084c21489dacedb2d18eece9c7c290ec908b9000d240c235c
- 方法：XOR-pair 图连通分量签名（GL(n,2) 不变量）识别原语构成 → 增量 GF(2) 线性映射 LM + MRV 全配对约束求解器恢复基变换 → 应用 AlphaTensor 公开分解 → Clifford 偶系数修正 → 1/2/3 阶多线性系数 mod 8 精确等价校验
- 单文件 submission.py（39.6KB，嵌入 18 原语 masks+decomp base64+zlib），求解链 single→pair_separate→pair_coset→pair_shifted→subspace_fallback，纯标准库，180s 预算内
- dev_check：validity=True，score=46.52
  - c00 gf_2pow6：B150→R77=K（50）
  - c01 hamming+rc_adder：B93→R75=K（50，陪集平行四边形约束法）
  - c02 rc_adder_6：B47→R37=K（50）
  - c03 barenco_toff_4+csla_mux_3：B90→R62=K（50）
  - c04 csla_mux_3：B62→R39=K（50）
  - c05 gf_2pow4+gf_2pow6：B218→R187（29.12，子空间兜底；大分量 203 跨片合并待后续攻克）
- 评分状态：**scored = 40.2485 / 100**（attempt 175017，正式保留实例得分；dev 46.52，平台已确认）
