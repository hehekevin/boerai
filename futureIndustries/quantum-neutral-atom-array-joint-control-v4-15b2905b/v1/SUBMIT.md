# F02 中性原子阵列联合控制 · v1 提交记录

- **题目 ID**: quantum-neutral-atom-array-joint-control-v4-15b2905b
- **attempt_id**: 175270（job_id 145291）
- **提交时间**: 2026-12-22 00:30 (Asia/Shanghai)
- **配额窗口**: 2026-12-22 00:00–04:00，used 1/3
- **bundle_sha256**: 7a2abfef04ca1c30a80068e82f5799ed1a01e4937554eaa2053f099ff173ca82
- **评分状态**: queued（待出分，出分后回填）

## 策略要点

1. **成本模型核心发现**：RF 样本生成 CPU 正比播放时长（每 ms 播放 ≈ 0.045s CPU + 0.008s 传输），
   环境强制生成真实 int16 样本，自写快速编译器无法绕过（compare_compile.py 对照证明 bytes/playback 完全一致）。
   → 优化方向锁定为「减少播放总时长 + 高吞吐候选配置」，而非省编译。
2. **候选选择**：64 候选可靠性扫描（37 完成）+ 吞吐基准 → **cand06（method=H, delivery=V1, r=inf, u=1, s=inf, z=1.00）**。
   group3 吞吐 0.750 vs 对照 id=2 的 0.675；可靠性 p 同为 0.977。
3. **快速检测器**：`_FastDetector` 预计算每 (n, exposure) 的 ROI idx/wmat/bgs/norms，向量化打分；
   40 张 C-split 图像与参考实现逐位比对 **0 失配**（verify_detector.py）。
   policy.py 导入时 monkey-patch `detect`，控制器仍用官方 BaselinePolicy + Hungarian 路由。
4. **交付方式**：保留 V1 确认图（盲交付 O 的 mean_p≈0.75 < 0.90 会被折扣，弃用）。
5. **greedy 顺序单焦点路由**（BFS+Hungarian）帧数过多导致播放时长暴增，实验后弃用（fast_policy.py 保留研究代码）。

## 本地验证（holdout, test_submission.py --requests 8）

```
group 0: p=0.750 mean_s=2.67 / group 1: p=1.000 mean_s=0.98
group 2: p=1.000 mean_s=0.98 / group 3: p=1.000 mean_s=1.11
group 4: p=0.875 mean_s=1.79 / group 5: p=1.000 mean_s=1.05
group 6: p=1.000 mean_s=0.99 / group 7: p=1.000 mean_s=0.75
OVERALL mean_p=0.953 mean_s=1.290   （对照 id=2 mean_s=1.32）
```

## 评分公式（官方）

effective = r·min(1, p/0.90)，8 组等权 x；
总分 = 20·min(1, x/b) + 80·d/(d+0.30)，d = max(0, x−b)，对照 id=2。

## 提交物

- `outputs/strategy.json`：entrypoint=policy.py，python_distributions 声明 numpy 2.2.6 / scipy 1.15.3（与 offline/wheels 一致）
- `outputs/policy.py`：cand06 + FastDetector patch
- `outputs/detector/`：官方 MATCH_R3 检测器（detector.json + templates.npz）
- `trace.jsonl`：10 条真实工作记录，validate 通过
- `code/`：研究脚本（fast_policy / profile_req / compare_compile / verify_detector / test_submission / bench）