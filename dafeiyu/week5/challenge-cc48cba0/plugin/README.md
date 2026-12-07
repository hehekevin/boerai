# dsh-annual-report-ppt（年报→财报PPT）

## 解决的真实困难
写业绩说明会 PPT 时，每个财务数字都要回年报翻原文核对：营收/净利在哪一页、毛利率的口径、同比是否可引用。人工逐项翻页既慢又容易记错页码，一旦口径或页码错，现场被问就答不上来。

## 安装（科学空间桌面客户端）
1. 打包：在本目录运行 `npm pack`（或 `pnpm pack`）→ 得到 `dsh-annual-report-ppt-0.1.0.tgz`
2. 客户端：智能体广场 → 插件 → 添加插件 → 安装本地插件 → 选该 tgz
3. 新建本地任务，用随包样例 `examples/sample_annual.pdf` 跑通一次：
   `python tools/fin_extract.py extract examples/sample_annual.pdf out/` → `verify` → `outline`

## 调用与核对
- 三个工具：extract / verify / outline（见 SKILL.md）
- 每个指标带 `source.page` 与原文 `excerpt`；`verify_report.json` 的 `found` 数应等于指标数
- 换一台设备复测：本包不写死开发机路径，仅依赖系统 `python3`（标准库）与 Node（宿主提供）

## 依赖
- Python 3.9+（仅标准库：zlib/re/json，PDF 解析为自带 pdfkit）
- 宿主：玻尔科学空间桌面客户端（DSH 组合包，`dsh.bundle.patch`）

## 版本
0.1.0 · 2026-12 · dafeiyu
