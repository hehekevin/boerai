# 使用说明（README）

## 这是什么
XRD 双面板图稿的自动自查与修复 Skill。以 `data.json` 为唯一依据核对标注，只修正确认错误，输出修复图与逐项报告。

## 环境
- Python 3.9+（仅标准库，无需 pip 安装任何包）
- 无系统字体/图形库依赖

## 调用
```bash
python scripts/fix_figure.py <图稿包目录> <输出目录>
```
图稿包需包含：`figure.svg`、`data.json`（可选 `tools/svg2png.py`）。

## 输出
| 文件 | 说明 |
|-|-|
| figure.svg | 修复后矢量图（曲线与坐标未动） |
| figure.png | 同源导出位图 |
| issues.json | 逐项问题（element/type/problem/original/fixed/basis/severity） |
| result.json | 平台约定结果 |

## 核对方法
打开 `issues.json`：`fixed` 非 null 的条目即实际改动，可逐条对照 original/fixed；`fixed: null` 的条目是人工复核清单（引擎不擅自处理）。

## 限制
- 仅支持约定双面板模板；面板分界默认居中，非居中案例请调 `references/xrd-check-rules.md §3`。
- 峰位容差 1.2°，超出的不自动改。
- 不识别物相、不做晶体结构分析。

## 版本
v1.0（2026-12）· 零依赖实现 · dafeiyu
