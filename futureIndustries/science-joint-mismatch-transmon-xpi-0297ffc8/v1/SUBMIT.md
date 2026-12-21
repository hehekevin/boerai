# F03 science-joint-mismatch-transmon-xpi-0297ffc8 · v1

- 提交时间：2026-12-21 22:54 (+08)
- Attempt ID：175002（首次 174971 因输出文件名 pulse_v1.json 不符合契约被判 0；契约要求 outputs/pulse.json，已改名重新提交）
- 配额：future-industries-quantum 窗口 20:00–24:00
- bundle SHA256：4afe8a2bddfa1b5f9c4e47f81f2cb92846b1e09cea4f0612655c28f9f7421f51
- 方法：冻结基线复现（R_B=0.031287，L_B=0.000476，E0_B=0.003173）→ 向量化三能级模型 fast_model.py（与官方误差 5.4e-15）→ scipy 差分进化三起点（sobol 初始化，popsize=12，maxiter=250）+ p-norm(12→24→48) 光滑最坏误差代理 + L-BFGS-B 抛光
- 候选系数：[0.21275081, -0.12, -0.05270528, -9.1331e-05, 0.01327618, -0.04996049]
- 本地指标：R=0.03068488（较基线降 1.92%），Lmax=0.00046778，E0=0.00314731，L0=1.4448e-05
- 本地 score=0.3851（基线 0.2）；官方 evaluate_public.py 独立验证一致，feasible=True
- 评分状态：**scored = 38.5128 / 100**（attempt 175002，与本地 score 0.385128 完全一致，平台已确认）
