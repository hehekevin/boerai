# worklog — challenge-2dd1f64c 文献筛选与智能排序

- 完整阅读 task.md 与 challenge.json：确认题目为 Skill 创作题（Harbor 外部评测），平台固定 3 个案例、比较基础 Agent 与加载 Skill 的 Agent；评分 实际效果40/使用增益25/创新增益15/可靠体验10/生态贡献10 + GitHub 链接5；运行预算 64 请求/900秒/16384 tokens；Skill 资源 ≤50 个 UTF-8 文本文件、单文件 500KB、总量 2MB。
- 核查资源：task download 返回 datasets=[]，challenge.json 无 datasets，resources 仅名称（interface-example/execution-contract/工具名）无下载链接；确认本题无可用数据集下载，案例由平台在 /input/case.json 注入。
- 确定方案：制作 literature-screen-rank Skill，核心为单文件零依赖确定性引擎 scripts/screenrank.py（run / validate / selftest），把「相关性三档 + 分层标签 + 加权排序 + 平局规则 + 去重/版本合并 + 冲突升级 + 逐条理由/证据/置信度 + 覆盖性」做成可复算流程。
- 编写 scripts/screenrank.py：case.json 结构自动探测（候选列表/字典映射、研究问题、纳排标准、时间范围、k、output_contract）；并查集去重与版本合并（同 DOI/arXiv 基础号/规范化标题/近重复标题+首作者年份相容；正式版优先）；概念抽取（英文词元+中英术语表+同义词组）与三档相关性；五分量加权（0.55/0.15/0.10/0.10/0.10）；标签判定顺序（排除→待定→核心证据→方法参考→背景资料）；平局规则与并列组；冲突（标注冲突、标注vs引擎、元数据冲突、预印本版本、同研究多篇报道）；review_queue 分级 P1/P2/P3；输出 result.json/ranked.csv/decisions.json/review_queue.json/report.md/validation.json 并映射 output_contract 字段。
- 修复引擎缺陷：近重复标题误合并不同论文 → 增加首作者一致/年份相容门；预印本与正式版年份差异被误判元数据冲突 → 冲突只在可比较的正式版成员间判定；中文字典映射键的候选与中文摘要匹配 → 术语表概念同时保留中文词；无概念时不应自动排除 → 改用 FLAG_NO_CRITERIA 转待定；k 解析优先级与非法值过滤。
- 运行 selftest 通过（selftest_ok=true）：预印本合并到正式版、标注冲突 P1 待定、缺摘要 P2 待定、不相关与超年份排除且保留 decisions、Top-k 仅非排除、validate.ok=true（11 项不变量）。
- 边界输入测试通过：空候选集（empty_candidate_set）、字典键候选映射、中文研究问题+中文文献、缺研究问题（全部待定）、case.json 缺失（status=error 诚实结果，退出码 0）。
- 编写 SKILL.md（YAML frontmatter + 调用命令 + 判定口径 + 运行后核验 + 异常处置速查）、references/rubric.md（量表/权重/阈值/标签条件/理由码表/冲突与异常处置/限制）、templates/result.schema.json、examples/mini-case.json 与 examples/mini-result.md（标明示意输出）、README.md（安装、调用、输入输出、方法、限制、维护）、SUBMISSION.md（好任务/好作品/好效果）。
- 自查资源限制：文件数与字节数在 50 个/500KB/2MB 以内，全部为 UTF-8 文本，无二进制文件，无账号凭证或 API Key。
- 生成 trace.jsonl 并运行 trace validate、submit 前 dry-run，核对通过后在额度内提交一次（不重复提交）。
