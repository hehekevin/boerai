# dsh-figure-reconcile（财报图表核对交接）

## 解决的真实协作困难
做业绩说明会 PPT 时，制图的人（编写者）从年报提数作图，审核的人要核对"图上的 123.46 亿元是不是年报第 1 页那个数、口径对不对"。原来的做法是来回发截图+口头描述位置，一轮下来大量时间花在"你说的是哪张图/哪一页"。

## 用法（两人分头工作，文件交接）
1. 编写者：`python tools/fig_card.py create figures.json out/` → 生成 cards.json（每图带页码/excerpt）
2. 审核者：填 `out/reviews_template.csv`（fig_id,verdict,comment）→ `python tools/fig_card.py review out/cards.json reviews.csv`
3. 双方：`python tools/fig_card.py merge out/cards.json reviews.csv out/` → 只看分歧项
4. 辅助：`python tools/fig_card.py verify out/cards.json 年报.pdf`

## 安装（科学空间桌面客户端）
`npm pack` → 安装 .tgz → 新建本地任务 → 用 `examples/` 的样例跑通 create→review→merge。

## 依赖
Python 3.9+（标准库）；Node（宿主 DSH 提供）。

## 版本
0.1.0 · 2026-12 · dafeiyu
