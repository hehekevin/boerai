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

## v3（引擎 v2.0.0，2026-12）
- 复盘 v2 提交（attempt 170066，70.0 分）与历次最高分，按已确认的 v3 七条方案逐条落地：查询输入并入概念+PICO×IDF、有界语义复核 --adjudicate、study_family 版本链、audit 增益审计、可靠体验补齐、生态贡献资源、文档与契约更新；不改 output_contract 字段名、不加依赖、不覆盖 v2（submission_v2_backup 保留）。
- 重写 scripts/screenrank.py 至 v2.0.0：新增 collect_query_inputs 递归读取 keywords/search_terms/queries 等字段生成 query_inputs/query_hits；build_concepts 支持 origin=query_input 与 query_refs，剥离维度前缀并过滤元词；finalize_concept_weights 计算批内 IDF 与 PICO 维度权重（人群/干预1.0、设计0.9、通用0.7、结局0.6），权重写入 criteria_matched 与 method.relevance_rule。
- 新增有界语义复核 --adjudicate：仅可改判 label=uncertain 的记录，校验 quote 为原文逐字子串（≥8字符）、上限 floor(待定组数×0.2)，9 类拒收码、接受项写 label_source=adjudicated/adjudication/AGENT_ADJUDICATED/移出 review_queue，全部记入 adjudications 与 changes；不传时与 v2 行为一致。
- 新增 study_family：同作者同年份标题 Jaccard 0.55–0.85 不再合并，并查集标 F001… 并输出 study_family_index/family_blocks；top-k 每家族至多 1 篇，其余标 family_suppressed_in_topk 与 TOP_K_FAMILY_DEDUPED。
- 新增设计约束降级：要求原始研究时综述降为 background（REVIEW_NOT_ORIGINAL）；仅要求 RCT 且设计契合<0.5 降为 method_reference（DESIGN_NOT_RCT）；扩充材料/医学词表避免概念漂移。
- 新增 audit 子命令：朴素基线（标题词频+原序）对比 top-k 重合/重合率/非可执行条数/Spearman；固定种子 20261202 随机丢弃 10% 候选重复 20 次报告扰动稳定性；待定占比与人工复核负担；写 audit.json/audit.md。
- 新增 --config 配置加载（templates/rubric.config.json）：校验 weights/thresholds/default_k/pico_weights/idf/query_inputs/adjudication/perturbation，非法项 warnings 忽略，合法项记录 config sha1；validate 扩展至 14 项不变量（新增改判有界且逐字、top-k 每家族至多 1、查询命中可追溯）。
- 扩展 selftest 至基础+25 项：查询输入/查询命中/概念维度权重/改判拒收码序列（REJECT_QUOTE_NOT_VERBATIM→REJECT_NOT_BOUNDARY→OK→REJECT_QUOTA_EXCEEDED）/改判后 validate/空集/非法输入/缺字段/15 条同分单一 tie_group 且顺序确定/幂等 hash 一致/study_family/配置应用与非法拒绝/audit 三指标/三示例预期标签一致；修复 15 条同分因循环移位标题被规范化合并、以及 IDF 加权后示例标签漂移（元词过滤+词表+设计约束降级）。
- 新增 references/annotation-guide.md（每标签 3 类边界例+5 条合成示例逐条判定+改判操作与常见误判）、templates/rubric.config.json、examples/mini-case-medical.json、examples/mini-case-materials.json；重写 references/rubric.md（v2.0.0）与 templates/result.schema.json（screening-rank/1.1）；重新生成 examples/mini-result.md（标明示意输出）。
- 三个合成示例本地运行与 audit 实测：标签与预期一致（mini-case 7 组：core 3/uncertain 2/exclude 2；medical 5 组：core 1/uncertain 1/background 1/method_reference 1/exclude 1；materials 6 组：core 2/background 1/exclude 2/uncertain 1）；audit 输出 top-k 重合 2/3（0.5）、扰动 top-k 重合均值 0.8667/0.7334/0.8333、待定占比 28.57%/20%/16.67%。
- 更新 SKILL.md（v2.0.0，新增能力→方法→证据三行表、audit/adjudicate/--config 用法、异常速查、资源清单）、README.md（v2.0.0，与基线 Agent/朴素排序差异对照表、新参数与限制）、SUBMISSION.md（好效果改用 audit 实测并标注合成自测）、CHANGELOG.md（1.0.0→2.0.0）、GITHUB_URL.txt（v3 链接 + 第二行 SKILL.md）。
- 清理临时运行目录，执行代码语法检查、selftest、交付规则预检（文件数/体积/UTF-8/frontmatter/SUBMISSION 三段/GITHUB_URL/无凭证），将 v3 包复制到 boerai/week5/challenge-2dd1f64c/v3 并提交推送 GitHub（不覆盖 v2），验证仓库链接可访问。
- 由 v3 worklog 重新生成 trace，运行 trace validate 与 submit --dry-run 核对通过后在额度内提交一次（不重复提交）。
