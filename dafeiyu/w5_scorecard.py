#!/usr/bin/env python3
"""w5_scorecard.py — 第5期各题得分明细（按历史最佳分统计）。

数据源：
  - dafeiyu/w5-progress.json 的 submitted / submitted_history（attempt 号）
  - playground status 逐个查分（含 scored/submitted/pending_review/quota）
输出：
  dafeiyu/w5-scorecard.md   明细表 + 赛道汇总 + 分布
  dafeiyu/w5-scorecard.csv  逐题一行（便于导入表格）
"""
import csv
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict

ROOT = 'dafeiyu'
PROG = os.path.join(ROOT, 'w5-progress.json')
PLAN = os.path.join(ROOT, 'w5-plan.json')
NODE = r'C:\Users\Administrator\.workbuddy\binaries\node\versions\22.23.4-6\node.exe'
CLI = r'C:\Users\Administrator\.workbuddy\binaries\playground-cli\package\dist\index.js'

CACHE = os.path.join(ROOT, '.score_cache.json')


def query(attempt):
    try:
        r = subprocess.run([NODE, CLI, 'status', '--attempt-id', str(attempt)],
                           capture_output=True, text=True, timeout=60)
        raw = r.stdout or ''
        i = raw.find('{')
        if i < 0:
            return None
        d = json.loads(raw[i:])
        sd = d.get('scoringDetails') or {}
        return {"status": d.get('status'), "score": sd.get('total_score'),
                "summary": (sd.get('summary') or '')[:200],
                "final": (d.get('scoringState') or {}).get('scoreIsFinal')}
    except Exception:
        return None


def main():
    prog = json.load(open(PROG, encoding='utf-8'))
    plan = json.load(open(PLAN, encoding='utf-8'))
    track_of = {}
    for track, meta in plan.get('tracks', {}).items():
        ids = meta.get('ids', []) if isinstance(meta, dict) else (meta or [])
        for cid in ids:
            track_of[cid] = track
    cache = json.load(open(CACHE, encoding='utf-8')) if os.path.exists(CACHE) else {}

    rows = []
    for cid, meta in prog.get('challenges', {}).items():
        attempts = []
        for a in (meta.get('submitted_history') or []):
            if a:
                attempts += re.findall(r'\b1\d{5}\b', str(a))
        if meta.get('submitted'):
            attempts += re.findall(r'\b1\d{5}\b', str(meta.get('submitted')))
        attempts = list(dict.fromkeys(attempts))
        if not attempts:
            continue
        recs = []
        for a in attempts:
            if a in cache and cache[a].get('status') == 'scored':
                recs.append((a, cache[a]))
                continue
            st = query(a)
            if st:
                cache[a] = st
                recs.append((a, st))
            time.sleep(0.2)
        json.dump(cache, open(CACHE, 'w', encoding='utf-8'), ensure_ascii=False)
        scored = [(a, s) for a, s in recs if s.get('score') is not None]
        best = max(scored, key=lambda x: x[1]['score']) if scored else None
        latest = recs[-1] if recs else None
        rows.append({
            "cid": cid, "title": meta.get('title', ''),
            "track": track_of.get(cid, meta.get('category', '')),
            "category": meta.get('category', ''),
            "best_score": best[1]['score'] if best else None,
            "best_attempt": best[0] if best else None,
            "latest_status": latest[1].get('status') if latest else None,
            "latest_score": latest[1].get('score') if latest else None,
            "n_attempts": len(attempts),
            "quota_used": meta.get('quota_used'),
            "quota_full": bool(meta.get('quota_full')),
            "summary": (best[1].get('summary') or '') if best else (latest[1].get('summary') or '' if latest else ''),
        })

    scored_rows = [r for r in rows if r['best_score'] is not None]
    pending_rows = [r for r in rows if r['best_score'] is None]
    total = round(sum(r['best_score'] for r in scored_rows), 2)
    avg = round(total / len(scored_rows), 2) if scored_rows else None
    scores = sorted((r['best_score'] for r in scored_rows), reverse=True)

    def bucket(s):
        if s >= 80: return 'A ≥80'
        if s >= 70: return 'B 70-79'
        if s >= 60: return 'C 60-69'
        if s > 0: return 'D 1-59'
        return 'E 0'

    dist = defaultdict(int)
    for r in scored_rows:
        dist[bucket(r['best_score'])] += 1
    by_track = defaultdict(list)
    for r in scored_rows:
        by_track[r['track']].append(r['best_score'])

    # Markdown
    L = []
    L.append("# 第5期赛期得分明细（按历史最佳分）\n")
    L.append(f"统计时间：{time.strftime('%Y-%m-%d %H:%M')}｜赛期：2026-12-02 ~ 2026-12-31（bohr-product）\n")
    L.append("## 一、总览\n")
    L.append(f"| 指标 | 数值 |\n|-|-|")
    L.append(f"| 已出分题数 | **{len(scored_rows)}** / {len(rows)} |")
    L.append(f"| 总分（最佳分合计） | **{total}** |")
    L.append(f"| 均分 | **{avg}** |")
    L.append(f"| 最高 | {scores[0] if scores else '—'} |")
    L.append(f"| 最低（非零） | {min([s for s in scores if s > 0]) if any(s > 0 for s in scores) else '—'} |")
    L.append(f"| 未出分/评审中 | {len(pending_rows)} |\n")
    L.append("## 二、分数分布\n")
    L.append("| 区间 | 题数 |\n|-|-|")
    for k in ('A ≥80', 'B 70-79', 'C 60-69', 'D 1-59', 'E 0'):
        L.append(f"| {k} | {dist.get(k, 0)} |")
    L.append("\n## 三、赛道汇总（仅已出分）\n")
    L.append("| 赛道 | 已出分 | 均分 | 最高 | 最低 |\n|-|-|-|-|-|")
    for track, vals in sorted(by_track.items(), key=lambda x: -sum(x[1]) / len(x[1])):
        L.append(f"| {track} | {len(vals)} | {round(sum(vals)/len(vals),1)} | {max(vals)} | {min(vals)} |")
    L.append("\n## 四、逐题明细（按分数降序）\n")
    L.append("| # | 题号 | 赛道 | 最佳分 | 最佳attempt | 提交次数 | 配额used | 最新状态 | 标题 |")
    L.append("|-|-|-|-|-|-|-|-|-|")
    for i, r in enumerate(sorted(scored_rows, key=lambda x: -x['best_score']), 1):
        L.append(f"| {i} | {r['cid']} | {r['track']} | **{r['best_score']:g}** | {r['best_attempt']} | "
                 f"{r['n_attempts']} | {r['quota_used'] or '—'} | {r['latest_status']} | {r['title'][:26]} |")
    if pending_rows:
        L.append("\n## 五、未出分/评审中\n")
        L.append("| 题号 | 赛道 | 最新状态 | 提交次数 | 标题 |\n|-|-|-|-|-|")
        for r in sorted(pending_rows, key=lambda x: x['cid']):
            L.append(f"| {r['cid']} | {r['track']} | {r['latest_status']} | {r['n_attempts']} | {r['title'][:26]} |")
    L.append("\n## 六、失分原因摘要（<70 分题）\n")
    for r in sorted([x for x in scored_rows if x['best_score'] < 70], key=lambda x: x['best_score']):
        s = (r['summary'] or '').replace('\n', ' ')
        L.append(f"- **{r['cid']}（{r['best_score']:g}）**：{s[:150]}")
    open(os.path.join(ROOT, 'w5-scorecard.md'), 'w', encoding='utf-8').write("\n".join(L) + "\n")

    with open(os.path.join(ROOT, 'w5-scorecard.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=["cid", "title", "track", "category", "best_score",
                                          "best_attempt", "latest_status", "latest_score",
                                          "n_attempts", "quota_used", "quota_full", "summary"])
        w.writeheader()
        for r in sorted(rows, key=lambda x: (x['best_score'] is None, -(x['best_score'] or 0))):
            w.writerow(r)
    print(json.dumps({"scored": len(scored_rows), "pending": len(pending_rows),
                      "total": total, "avg": avg, "dist": dict(dist)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
