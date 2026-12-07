# 口径与判定规则
## 1. 容量类型
capacity_type=discharge 时只取放电容量；该循环无放电记录→gap。charge 同理。禁止互相顶替。
## 2. 保持率
first: retention = cap_N / cap_first ×100。mean_first_n: 基准=前 n 个有效循环均值。
## 3. 库仑效率
discharge_over_charge: CE = Q_dis/Q_chg ×100（同循环）。其他定义需在配置说明并在 result 声明。
## 4. 单位
绝对容量(mAh)+active_mass_mg → 比容量 mAh/g，公式入 result；已是比容量则原样，绝不重复除。
## 5. 缺失
不插值不补造；图内文字标注缺口循环；result.missing_cycles 列明。
## 6. 列名变体
见 plot_cycles.py COL_ALIASES；新增测试仪方言在此表扩展。
