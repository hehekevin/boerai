# F05 v3 — 精确等价降 T 门

- **challenge**: reduce-t-count-while-preserving-the-exact-phase-fu-8598d4b7
- **attempt**: 175508（另有重复 175507）
- **提交时间**: 2026-12-22 05:09 +08:00
- **bundle SHA256**: 3d7b4c7294fc75b82aa61b99d698b14a755eea0884a19ad8fa18c0c468479603
- **配额**: used 2/3（窗口 2026-12-21T16:00Z ~ 12-22T16:00Z）

## 核心修复（相对 v2）

v1/v2 官方分数完全相同（40.2485），证明 v2 新增的 fragment 求解器在隐藏批上从未触发。
根因：所有 pair 求解器的 `if Ktab[p]+Ktab[q]!=K: continue` 过滤器。
题面明确「组合后的 K 不应直接假定为两个原语门数之和：跨片段抵消可能改变计数」。
隐藏实例存在跨片段抵消（K ≠ 原语 K 之和），过滤器把真原语对全部拒掉，落到确定性
subspace_fallback，故 v1/v2 输出逐字节一致、分数一致。

v3 改动：
1. **移除 K-sum 过滤**，改用掩码数兼容 `len(P.masks)+len(Q.masks) >= B`。
2. **重平衡时间预算**：separate 0.45 / coset 0.25 / fragment 0.20 / shifted 余量。
   （v2 separate 仅 0.25，常因 ~7s 需求 vs 6.75s 预算而差一点超时。）
3. 保留 fragment 子集嵌入（gf4+gf6 型）与 single/coset/shifted。

## 验证

| 批次 | v2 | v3 |
|---|---|---|
| dev 6 例 | 300/300 | 300/300（31.7s） |
| 合成重叠/跨抵消 6 例 | ~34 | **54.17**（o0 R=114=K，o1 R=42<K=48 得 75） |
| 合成多样原语对 18 例 | 46.71 | **48.14**（13/18 达 K） |

## 文件
- `outputs/submission.py` — 单文件 stdlib-only 求解器（stdin JSON → stdout JSON）
- `code/submission_v3.py` — 同源码
- `code/gen_synth.py` — 合成实例生成器（模拟官方共享寄存器+GL 变换+跨抵消）
- `code/synth_inputs.json`, `code/synth3_inputs.json` — 合成测试批
- `trace.jsonl` — 提交 trace（6 事件，valid）

## 待办
- 等官方出分（175508），更新本文件并 push。