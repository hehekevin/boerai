# F01 husihan-hsh-qi-0001-66e37f38 · v3

- 提交时间：2026-12-22 20:29 (+08)
- Attempt ID：176823
- **官方得分：41.8182/100**（v2 为 36，+5.82）
- 官方 sigma10 = **7.1 MHz**（0.2+0.8×0.3/1.1=0.41818 反推确认）
- bundle SHA256：598c3f17dd41fd782b5d3285d06bda2ead3d070a3372bacd88797b585b6bdef7
- 配额：future-industries-quantum 窗口 used=2/3（本提交不占配额 countsTowardQuota=false，另见平台回执）

## 方法
- v5 直接 yield 搜索（optimize5.py）：官方 threshold_grid.sample_grid 代理，
  目标 minL70+0.3*minL71，坐标模式搜索。FINAL opt_freqs5.npy。
- 提交前 500k 样本 × 3 独立种子（999/12345/777）全量复核（verify500k.log）：
  - seed999:   s71 y=0.1037 L=0.1022 PASS
  - seed12345: s71 y=0.1051 L=0.1036 PASS
  - seed777:   s71 y=0.1048 L=0.1034 PASS
  - s72 全部 FAIL（y≈0.079），7.1 为当前候选上限。
- answer.json candidate_mhz 与 opt_freqs5.npy max diff 0.0；trace validate usable_events=4 valid=true。

## 候选频率（MHz）
见 outputs/answer.json（16 节点，6000.0 起）。

## 下一步（如需冲 7.2）
- 7.2 点 yield≈0.079，需把 s72 良率抬 ~2.2pp 才能过 L≥0.1；
  需以 minL71+0.5*minL72 为目标重新搜索，且 7.1 裕度不能丢。
- 配额窗口内还剩 1 次，留作 7.2 尝试或保底。

## 历史
- v1 attempt 175112：36（sigma10=7.0）
- v2 attempt 175471：36（sigma10=7.0，裕度加厚）
- v3 attempt 176823：**41.8182（sigma10=7.1）**