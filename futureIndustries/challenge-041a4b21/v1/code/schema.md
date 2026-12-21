# 封闭 JSON schema（v1）

所有对象只能有本文列出的键，大小写固定。JSON 工件使用 UTF-8，允许文件开头的 UTF-8 BOM（读取 JSON 时忽略该 BOM）。JSON 嵌套深度不得超过 64；合法的本题 schema 不需要接近该上限。JSON 数字必须有限；整数不接受 bool。每个 JSON 整数 token 最多 10000 个十进制数字，不计负号；超出此上限视为格式不合规。

执行工作目录（workdir）为 `/app`，公开资源稳定路径为 `/app/environment`。评分器默认答卷目录和源码目录（source）均为 `/app/outputs`，源码核查读取 `/app/outputs/solve.py`。

`submission.json` 根：`schema_version="trotter-submission-v1"`, `runs=[row×12]`, `ablations=[ablation×12]`。

`baseline.json` 根：`schema_version="trotter-baseline-v1"`, `runs=[row×12]`。每行决策必须与公开reference.json同点完全相同；metrics独立重算。

在 `/app` 运行公开辅助命令 `python environment/baseline.py`，默认写出 `/app/baseline-reproduction.json`，其 `panel`、`resources` 是完整复现记录，不属于上述提交 schema。生成必交 `baseline.json` 时，在同一工作目录使用 `python environment/baseline.py --output baseline-reproduction.json --submission-output outputs/baseline.json`：前者保留辅助记录，后者严格仅含 `schema_version`、`runs`。两个路径必须不同，完整复现记录不能放进只允许五份提交文件的 `/app/outputs`。`--output` 单独使用时始终输出完整复现记录。

row：`instance_id`（config中的字符串），`budget`（12000/48000/192000整数），`order`（1/2整数），`permutation`（h0…h9恰好各一次的字符串数组），`steps`（1…12整数），`group_shots`（[nX,nY,nZ]，每个1…192000整数），`metrics`（下述对象）。12行实例/预算配对唯一且覆盖完整；允许重排行序。

metrics封闭键：

- 标量实数：`ideal`, `trotter_mean`, `device_mean`, `trotter_bias`, `noise_bias`, `total_bias`, `variance`, `mse`。
- 长3数值数组，顺序X/Y/Z：`group_means`, `group_variances`, `cost_per_shot`（成本为整数）。
- 长2整数数组，顺序原生单/双比特Pauli旋转：`evolution_gate_counts`（每shot）, `total_evolution_gates`（所有shot总和）。
- 整数：`shots`（总shot）, `weighted_cost`, `basis_gates`, `preparation_units`, `readout_units`。

成本和门数在JSON中须为整数。其他所有标量及数组元素为有限数字。误差、方差、门数和设备成本由独立评分器重算，不信任自报。运行时间和搜索计数按实际执行记录。

ablation封闭键：`instance_id`, `budget`, `fixed_equal`, `measurement_only`, `formula_only`。后三者各为完整row，id和预算须与外层相同；规则见题面第5节。不要求经典精确结果作为额外工件，报告给出重算方法/CPU时间即可。

`runlog.json` 根：`schema_version="trotter-runlog-v1"`, `runs`（至少1个run对象）, `software`（字符串→字符串对象）。每个run封闭键：`seed`（整数）, `method`（1…2000字符）, `unique_circuit_evaluations`（非负整数）, `elapsed_seconds`（非负有限数）, `stop_reason`（1…2000字符）。如果包含额外训练/探测/失败/重试，分别增加run，不能隐去；阶段细节可编码进method和report。基准搜索和候选搜索的计数分开记录。

`elapsed_seconds` 必须是实际测得的 `time.perf_counter()` 差值，单位为墙钟秒，包含等待。CPU 秒另用 `time.process_time()` 差值实测，表示当前进程用户态与内核态 CPU 时间，不含子进程。run 对象不接受 `cpu_seconds` 键；每个 run 在 `method` 中写入 `cpu_seconds=<实际数值>` 与计时范围，时钟方法可写入 `software` 的字符串值，`report.md` 汇总 CPU 秒、墙钟秒和线程数。多进程开销须另报子进程 CPU 秒及汇总方法，不能将主进程 CPU 秒当作全部进程开销。

完整复现记录中的 `resources.cpu_seconds` 和 `resources.elapsed_seconds` 分别使用上述 CPU 时钟和墙钟，测量公开 `run()` 的搜索及行构建，排除模块导入和 JSON 写盘；该资源对象还标明时钟及测量范围。它不允许出现在提交的 `baseline.json` 根对象中。

`solve.py`、`report.md`也被评分器实际读取；代码只作为 UTF-8 文本读取，不执行。行序和对象键顺序可变。非整数字段允许数值等价的 JSON 写法；标注为整数的字段必须使用 JSON 整数 token，不得使用小数点或指数形式（如 12000.0、1.2e4 均不接受），即使数学上等于整数。不会将科学含义不同的排列反转认作同一个演化；各自按执行序重算。

## 评分输出说明

以下是评分结果的含义，不是提交 JSON 可添加的键。原始平均改善率 `raw_mean_relative_reduction` 是 12 点 `max(0,1-MSE_candidate/MSE_baseline)` 的平均；MSE 差值<=1e-12的点记0。通过全点不退化门槛后，`reward=min(1,raw_mean_relative_reduction/0.20)`；任一点劣于基准超过1e-12时，奖励仍为0。`target_relative_reduction=0.20`，`score_policy="mean-relative-reduction-target-20pct-v1"`，`score_out_of_100=100*reward`。每点结果见 `details`。

例如平均 MSE 改善 9% 对应 45 分，10% 对应 50 分，达到或超过 20% 对应 100 分。平均改善达到 20% 后得分固定为 100 分。复现基准得 0 分。

依赖、评分器、挂载路径或资源故障为 `ENVIRONMENT_FAILURE`，不记为科学零分，也不能当作合法零改善或解题科学失败；应修复环境后重跑。
