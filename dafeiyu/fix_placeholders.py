#!/usr/bin/env python3
"""fix_placeholders.py — 批量修复第5期 SKILL.md 的占位符（<SKILL_DIR>/关键词/p1,p2,p3）。

对每题：
  1. 从 SKILL.md 的"四问/核心原则"提取真实关键词（加粗词或编号项首词）
  2. 从包内实际产物文件推断 --names
  3. 替换 <SKILL_DIR> → /skills/weekly-skill
  4. 重写校验命令行（--require 真实关键词 --names 真实字段）
只改文档，不改业务逻辑。输出变更报告。
"""
import glob
import json
import os
import re

ROOT = 'dafeiyu/week5'
KW_STRIP = re.compile(r"[（(].*?[)）]|[`*\"'：:，,。\.]")


def extract_keywords(skill_text, limit=4):
    """Priority: 四问对应/核心原则 section bold labels; fallback to section heads."""
    kws = []
    # bold items like **写得实**： / **1. 目标可检查**：
    for m in re.finditer(r"\*\*([^*\n]{2,14}?)\*\*", skill_text):
        t = KW_STRIP.sub("", m.group(1)).strip()
        t = re.sub(r"^\d+[\.、]\s*", "", t)
        if 2 <= len(t) <= 12 and t not in kws and not t.isdigit():
            kws.append(t)
        if len(kws) >= limit:
            break
    if not kws:
        for m in re.finditer(r"^#{2,3}\s*(.+)$", skill_text, re.M):
            t = KW_STRIP.sub("", m.group(1)).strip()
            if 2 <= len(t) <= 12:
                kws.append(t)
            if len(kws) >= limit:
                break
    return kws[:limit]


def infer_names(pkg_dir):
    """Product file names referenced in SKILL.md / result.json keys."""
    names = []
    sk = os.path.join(pkg_dir, 'SKILL.md')
    if os.path.exists(sk):
        txt = open(sk, encoding='utf-8').read()
        for m in re.finditer(r"([A-Za-z0-9_\-]+\.(?:md|json|csv|svg|txt|tex))", txt):
            n = m.group(1)
            if n not in names and n not in ('SKILL.md', 'SUBMISSION.md', 'README.md', 'rules.md'):
                names.append(n)
    return names[:4]


def fix_one(cid, dry=False):
    pkg = os.path.join(ROOT, cid)
    sk = os.path.join(pkg, 'SKILL.md')
    if not os.path.exists(sk):
        return None
    txt = open(sk, encoding='utf-8').read()
    orig = txt
    kws = extract_keywords(txt)
    kw_str = ",".join(kws) if kws else "核心原则,工作流程,异常处置"
    names = infer_names(pkg)
    name_str = ",".join(names) if names else "result"
    # 1) SKILL_DIR
    txt = txt.replace('<SKILL_DIR>', '/skills/weekly-skill')
    # 2) require 关键词
    txt = re.sub(r'--require\s+"[^"]*"', f'--require "{kw_str}"', txt)
    txt = re.sub(r"--require\s+'[^']*'", f'--require "{kw_str}"', txt)
    txt = re.sub(r'--require\s+原则关键词1,原则关键词2,异常关键词', f'--require "{kw_str}"', txt)
    # 3) names
    txt = re.sub(r'--names\s+"[^"]*"', f'--names "{name_str}"', txt)
    txt = re.sub(r"--names\s+'[^']*'", f'--names "{name_str}"', txt)
    txt = txt.replace('异常关键词', kw_str)
    changed = txt != orig
    if changed and not dry:
        open(sk, 'w', encoding='utf-8').write(txt)
    return {"cid": cid, "changed": changed, "keywords": kws, "names": names}


def main():
    queue = json.load(open('dafeiyu/w5-improve-queue.json', encoding='utf-8'))['items']
    targets = [q['cid'] for q in queue if q['category'] != 'C-script-exec']
    fixed, skipped = [], []
    for cid in targets:
        r = fix_one(cid)
        if r and r['changed']:
            fixed.append(r)
        else:
            skipped.append(cid)
    print(json.dumps({"fixed": len(fixed), "skipped": len(skipped)}, ensure_ascii=False))
    for r in fixed[:30]:
        print(f"  {r['cid']:28s} require={r['keywords']} names={r['names']}")
    return 0


if __name__ == '__main__':
    main()
