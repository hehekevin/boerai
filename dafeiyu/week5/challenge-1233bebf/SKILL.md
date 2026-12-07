---
name: relation-arrow-forge
description: 关系图箭头校正与版面重排。从原图位图提取节点（腐蚀+连通域，节点片段保留原文字样式），按正确关系清单重排节点并精确绘制箭头（方向/端点/双向/标签），Pillow 渲染输出 PNG，修正记录逐条可核对。触发词：关系图、箭头校正、版面重排、流程图修正。
---

# relation-arrow-forge — 关系图箭头校正与版面重排

一句话：**节点原样保留，箭头按清单精确重画，每条修正有记录。**

## 适用与边界
- 适用：节点-箭头型科研示意图（流程图/框架图/机制图）的箭头方向校正与版面重排。
- 不适用：照片级插图；需要重绘节点内部结构（只保留原节点外观）。
- 严禁：改变节点的文字/颜色/形状语义；增删节点；把"综述转述"当原始关系。

## 运行环境（Harbor 契约）
输入：原图（PNG/JPG）+ 正确关系清单 + 目标版面要求；输出 `/app/output`。Skill 在 `/skills/weekly-skill`。

## 两步核心工具

### 步骤 1 · 节点提取（0 请求）
```bash
python /skills/weekly-skill/scripts/node_extract.py origin.png out/nodes --min-area 150
```
- 背景自动检测（四角中位色，容差 12）
- **腐蚀（9×9，2/3 多数票）去细箭头线**，连通域提取节点色块
- 每个节点输出 bbox/中心/主色/**裁剪片段 clip_*.png（原文字与样式 100% 保留）**
- 产物 `nodes.json`

### 步骤 2 · 识别与清单（1-2 请求）
Agent 读取各 clip 片段 → 识别节点标签文字（如"数据采集"）→ 建立 id↔标签映射；
对照"正确关系清单"，列出与原图的差异（哪条箭头方向反/连错/缺失）→ 写 `relations.json`：
```json
{"relations":[
  {"from":"N02","to":"N00","label":"原始数据"},
  {"from":"N00","to":"N01","label":"特征向量"}],
 "fixes":[{"problem":"模型训练→特征提取 方向反了","original":"模型训练→特征提取",
           "fixed":"特征提取→模型训练","basis":"正确关系清单：特征产生后才能训练"}],
 "layout":{"portrait":false,"margin":40,"gap":80}}
```
节点 id ↔ 标签映射必须写进 fixes.json（供复核）。

### 步骤 3 · 矢量重绘（0 请求）
```bash
python /skills/weekly-skill/scripts/redraw.py out/nodes/nodes.json relations.json /app/output --canvas 900x600
```
- 节点：贴原片段（原文字/颜色/边框不变）
- 箭头：**从节点边缘到边缘**精确绘制（方向/双向/线宽/颜色按清单），端点不插入节点内部
- 标签：箭头中部白底圆角框 + 中文文字
- 渲染：Pillow（节点片段/中文标签/箭头头）；无 Pillow 时回退 SVG 栅格化
- 横版改竖版：`--portrait`（列式布局）；仅修箭头不改版面：`--keep-original-positions`
- 产物：`figure.svg`（矢量底稿）、`figure.png`（交付图）、`fixes.json`、`result.json`

### 步骤 4 · 自检（0 请求）
- [ ] `fixes.json` 的每条 fix 都有 original/fixed/basis 三要素
- [ ] 箭头数 = 清单关系数；方向逐一核对
- [ ] 节点数与原图一致（不增不减）；节点文字可读
- [ ] 无元素溢出画布；标签不遮挡节点
- [ ] `result.json`：case_id/status/result/evidence/uncertainties 五字段

## 资源
- `scripts/node_extract.py`（节点提取，零依赖）
- `scripts/redraw.py`（重排+箭头+Pillow 渲染，Pillow 可选）
- `references/rules.md`（腐蚀参数/布局规则/判据）
- `examples/`（三节点含错误箭头的完整样例）

## 预算
64 次模型请求 / 900 秒 / 16384 token。确定性步骤（提取/重绘/渲染）0 请求。
