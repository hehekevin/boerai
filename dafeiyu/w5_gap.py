#!/usr/bin/env python3
"""w5_gap.py — 每题「全平台最高分 vs 我的最佳分」差距分析。

数据源：/api/challenges/{id}/attempts（返回各参赛者 attempt，按分数降序）
输出：dafeiyu/w5-gap.md / w5-gap.csv
"""
import csv
import json
import os
import subprocess
import time
import urllib.request

TOKEN = os.environ.get('PLAYGROUND_TOKEN') or ''
if not TOKEN:
    env = os.path.join(os.path.expanduser('~'), '.config', 'playground', 'credentials.env')
    for line in open(env, encoding='utf-8'):
        if line.startswith('PLAYGROUND_TOKEN='):
            TOKEN = line.split('=', 1)[1].strip()

ROOT = 'dafeiyu'
PROG = os.path.join(ROOT, 'w5-progress.json')
PLAN = os.path.join(ROOT, 'w5-plan.json')
ME = 'dafeiyu'


def api(cid):
    req = urllib.request.Request(f'https://play.bohrium.com/api/challenges/{cid}/attempts',
                                 headers={'Authorization': f'Bearer {TOKEN}'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode('utf-8')).get('attempts', [])
    except Exception as e:
        return []


def main():
    prog = json.load(open(PROG, encoding='utf-8'))['challenges']
    plan = json.load(open(PLAN, encoding='utf-8'))
    track_of = {}
    for t, meta in plan.get('tracks', {}).items():
        ids = meta.get('ids', []) if isinstance(meta, dict) else (meta or [])
        for cid in ids:
            track_of[cid] = t

    rows = []
    for cid, meta in prog.items():
        mine = meta.get('last_score')
        recs = api(cid)
        scored = [r for r in recs if isinstance(r.get('score'), (int, float)) and r.get('status') == 'scored']
        if not scored:
            rows.append({"cid": cid, "track": track_of.get(cid, ''), "mine": mine,
                         "platform_best": None, "best_by": None, "n_scored": 0,
                         "platform_avg": None, "gap": None, "my_rank": None})
            time.sleep(0.3)
            continue
        best = max(scored, key=lambda r: r['score'])
        avg = round(sum(r['score'] for r in scored) / len(scored), 2)
        mine_vals = [r['score'] for r in scored if r.get('authorId') == ME]
        my_best = max(mine_vals) if mine_vals else mine
        # rank of my best among all scored
        rank = 1 + sum(1 for r in scored if r['score'] > (my_best or -1))
        gap = round(best['score'] - my_best, 2) if my_best is not None else None
        rows.append({"cid": cid, "track": track_of.get(cid, ''),
                     "mine": round(my_best, 2) if my_best is not None else None,
                     "platform_best": round(best['score'], 2),
                     "best_by": best.get('authorId'),
                     "n_scored": len(scored),
                     "platform_avg": avg,
                     "gap": gap,
                     "my_rank": rank})
        time.sleep(0.3)

    comparable = [r for r in rows if r['gap'] is not None]
    comparable.sort(key=lambda r: -r['gap'])
    L = ["# 第5期：全平台最高分 vs 我的最佳分（差距分析）\n",
         f"统计时间：{time.strftime('%Y-%m-%d %H:%M')}\n",
         "## 一、差距最大的 20 题（最有提升空间）\n",
         "| 差距 | 我的 | 平台最高 | 最高分选手 | 平台均分 | 我的排名 | 赛道 | 题号 |",
         "|-|-|-|-|-|-|-|-|"]
    for r in comparable[:20]:
        L.append(f"| **+{r['gap']}** | {r['mine']} | {r['platform_best']} | {r['best_by']} | "
                 f"{r['platform_avg']} | {r['my_rank']}/{r['n_scored']} | {r['track']} | {r['cid']} |")
    L.append("\n## 二、领先或接近平台最高（差距 ≤3）\n")
    L.append("| 差距 | 我的 | 平台最高 | 最高分选手 | 赛道 | 题号 |")
    L.append("|-|-|-|-|-|-|")
    for r in comparable:
        if r['gap'] <= 3:
            L.append(f"| +{r['gap']} | {r['mine']} | {r['platform_best']} | {r['best_by']} | {r['track']} | {r['cid']} |")
    # 0 分题：平台是否也 0
    zeros = [r for r in rows if r['mine'] == 0]
    if zeros:
        L.append("\n## 三、我的 0 分题：平台情况\n")
        L.append("| 题号 | 平台最高 | 平台均分 | 已出分人数 | 判断 |")
        L.append("|-|-|-|-|-|")
        for r in zeros:
            verdict = ("全平台普遍低分 → 题目/机制问题" if (r['platform_best'] or 0) < 40
                       else "有人拿到高分 → 我的交付物有问题")
            L.append(f"| {r['cid']} | {r['platform_best']} | {r['platform_avg']} | {r['n_scored']} | {verdict} |")
    nonscored = [r for r in rows if r['platform_best'] is None]
    if nonscored:
        L.append("\n## 四、平台暂无出分记录\n")
        L.append("、".join(r['cid'] for r in nonscored))
    # 汇总
    if comparable:
        avg_gap = round(sum(r['gap'] for r in comparable) / len(comparable), 2)
        big = [r for r in comparable if r['gap'] >= 15]
        L.insert(4, f"- 可比题：{len(comparable)}｜平均差距：**{avg_gap}**｜差距≥15 分：**{len(big)}** 题")
    open(os.path.join(ROOT, 'w5-gap.md'), 'w', encoding='utf-8').write("\n".join(L) + "\n")

    with open(os.path.join(ROOT, 'w5-gap.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=["cid", "track", "mine", "platform_best", "best_by",
                                          "n_scored", "platform_avg", "gap", "my_rank"])
        w.writeheader()
        for r in sorted(rows, key=lambda x: (-(x['gap'] if x['gap'] is not None else -99))):
            w.writerow(r)
    print(json.dumps({"comparable": len(comparable),
                      "avg_gap": round(sum(r['gap'] for r in comparable) / len(comparable), 2) if comparable else None,
                      "gap>=15": len([r for r in comparable if r['gap'] >= 15]),
                      "zeros": len(zeros)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    main()
