#!/usr/bin/env python3
"""w5_watch.py — 第5期查分与优化队列（供 15 分钟自动化任务调用）。

用法：
  python w5_watch.py [--submit-if score_below]   # 默认只查分与排队，不自动提交
  python w5_watch.py --report                   # 只输出报告

行为：
  1. 读 dafeiyu/w5-progress.json 中 submitted 的题（attempt 号）
  2. 逐条 playground status → 取 status/score/scoring summary
  3. 写回 last_score / last_status / scored_at
  4. 分数 < THRESHOLD(80) 且已出分 → 写入 dafeiyu/w5-improve-queue.json（待优化清单）
  5. 输出 dafeiyu/w5-watch-report.md
零第三方依赖。token 从环境变量 PLAYGROUND_TOKEN 读取。
"""
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))  # dafeiyu/
PROG = os.path.join(ROOT, 'w5-progress.json')
QUEUE = os.path.join(ROOT, 'w5-improve-queue.json')
REPORT = os.path.join(ROOT, 'w5-watch-report.md')
NODE = r'C:\Users\Administrator\.workbuddy\binaries\node\versions\22.23.4-6\node.exe'
CLI = r'C:\Users\Administrator\.workbuddy\binaries\playground-cli\package\dist\index.js'
THRESHOLD = 80


def status_of(attempt):
    try:
        r = subprocess.run([NODE, CLI, 'status', '--attempt-id', str(attempt)],
                           capture_output=True, text=True, timeout=60)
        raw = r.stdout or ''
        i = raw.find('{')
        if i < 0:
            return None
        d = json.loads(raw[i:])
        sd = d.get('scoringDetails') or {}
        return {"status": d.get('status'),
                "score": sd.get('total_score'),
                "summary": (sd.get('summary') or '')[:300],
                "challenge": d.get('challengeId'),
                "final": (d.get('scoringState') or {}).get('scoreIsFinal')}
    except Exception:
        return None


def main():
    os.environ.setdefault('PLAYGROUND_TOKEN', os.environ.get('PLAYGROUND_TOKEN', ''))
    prog = json.load(open(PROG, encoding='utf-8'))
    chs = prog.get('challenges', {})
    now = time.strftime('%Y-%m-%d %H:%M')
    rows, queue, changes = [], [], []
    for cid, meta in chs.items():
        attempt = str(meta.get('submitted') or '')
        nums = re.findall(r'\b1\d{5}\b', attempt)
        if not nums:
            continue
        latest = nums[-1]
        st = status_of(latest)
        if not st:
            rows.append({"cid": cid, "title": meta.get('title', ''), "attempt": latest,
                          "status": "unknown", "score": None})
            continue
        old = meta.get('last_score')
        meta['last_status'] = st['status']
        if st['score'] is not None:
            meta['last_score'] = st['score']
            meta['scored_at'] = now
            if old != st['score']:
                changes.append({"cid": cid, "from": old, "to": st['score'], "status": st['status']})
        rows.append({"cid": cid, "title": meta.get('title', ''), "attempt": latest,
                     "status": st['status'], "score": st['score'], "summary": st.get('summary', '')})
        # queue for improvement when scored and below threshold
        if st['score'] is not None and st['score'] < THRESHOLD and st['status'] == 'scored':
            queue.append({"cid": cid, "title": meta.get('title', ''), "attempt": latest,
                          "score": st['score'], "gap": round(THRESHOLD - st['score'], 1),
                          "summary": st.get('summary', ''), "category": meta.get('category', ''),
                          "path": f"dafeiyu/week5/{cid}"})

    # merge queue with existing (keep history, avoid dup)
    old_q = []
    if os.path.exists(QUEUE):
        old_q = json.load(open(QUEUE, encoding='utf-8')).get('items', [])
    seen = {(q['cid']): q for q in old_q}
    for q in queue:
        seen[q['cid']] = q
    json.dump({"updated_at": now, "threshold": THRESHOLD,
               "items": list(seen.values())}, open(QUEUE, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump(prog, open(PROG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    scored = [r for r in rows if r['score'] is not None]
    pending = [r for r in rows if r['score'] is None]
    avg = round(sum(r['score'] for r in scored) / len(scored), 2) if scored else None
    lines = [f"# 第5期查分报告（{now}）", "",
             f"- 已出分：**{len(scored)}** 题｜未出分/评审中：{len(pending)} 题｜均分：{avg if avg is not None else '—'}",
             f"- 低于 {THRESHOLD} 分待优化：**{len(queue)}** 题（清单见 w5-improve-queue.json）", ""]
    if changes:
        lines.append("## 本轮分数变化")
        for c in changes:
            lines.append(f"- {c['cid']}：{c['from']} → **{c['to']}**（{c['status']}）")
        lines.append("")
    if scored:
        lines.append("## 已出分一览")
        lines.append("| 题 | attempt | 分数 | 状态 |")
        lines.append("|-|-|-|-|")
        for r in sorted(scored, key=lambda x: (x['score'] is None, x['score'])):
            lines.append(f"| {r['cid']} | {r['attempt']} | **{r['score']}** | {r['status']} |")
        lines.append("")
    if queue:
        lines.append("## 待优化（<80，需有实质改进后再提交）")
        for q in queue:
            lines.append(f"- {q['cid']}（{q['score']} 分，差 {q['gap']}）：{q['summary'][:120]}")
        lines.append("")
    if pending:
        lines.append("## 评审中（未出分）")
        for r in pending:
            lines.append(f"- {r['cid']}（{r['attempt']}，{r['status']}）")
    open(REPORT, 'w', encoding='utf-8').write("\n".join(lines) + "\n")
    print(json.dumps({"scored": len(scored), "pending": len(pending), "avg": avg,
                      "queue": len(queue), "changes": len(changes)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
