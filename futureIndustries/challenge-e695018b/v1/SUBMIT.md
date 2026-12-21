# F09 燃烧等离子体增益控制 — v1

- challenge-id: challenge-e695018b
- attempt: 175340（2026-12-22 01:12 +08:00 提交）
- 提交物: outputs/controller.onnx（91 节点 / 6260 字节，opset18）
- 本地评估（coarse 100 网格，官方 eval.py，Bohrium 节点）:
  - reward = 0.31921, valid=true, feasible=true, evaluator_error=false
  - 四场景 S = 0.3051 / 0.2964 / 0.3086 / 0.3626，Q = 2.195 / 2.106 / 2.232 / 2.845，violations 全空
- nominal 基线 S=0.0319（场景2 塌缩）→ v4 控制器提升约 10 倍

## 策略要点
- 手工 ONNX 构图（无 torch），规则反馈 + 记忆槽（事件标志/时间/qmin EMA/辐射基线 MW/fgw EMA）
- Ip 恒 10.5MA（q95<3.05 时 11.0）；rho_NBI 0.40、rho_EC 0.45
- NBI 全程 33MW，仅 t>85 无事件且 fgw<0.72 且 qmin>1.10 才降 26；qmin<1.06 强制 33
- EC: clip(12+40*(1.12-qmin_f),4,20)，辐射比>1.15 抬 18，事件期 +20 后 clip 20
- 供气 0.9e22→0.4e22（t=30 起 20s 斜坡）；钨事件（Prad 比基线>1.35，t>25）+0.15e22 仅 fgw<0.72；fgw>0.78 硬砍 0.2e22
- 记忆全部存 MW 量纲，确保 next_state ∈ [-100,100]

## 迭代历史
- nominal 0.0319 → v1 场景2 塌缩（NBI 降功率遇钨事件）→ v2 greenwald 违反 → v3 部分改善 → v4 全场景 feasible
