import json, os, re, subprocess, time
NODE=r'C:/Users/Administrator/.workbuddy/binaries/node/versions/22.23.4-6/node.exe'
CLI=r'C:/Users/Administrator/.workbuddy/binaries/playground-cli/package/dist/index.js'
done={'challenge-073af7d3','ppt-c7b80f0d','challenge-8354c69a','challenge-80dd5ddc',
      'challenge-2e2c5820','challenge-666fefb0','challenge-041f89c5','ppt-6ad93034',
      'challenge-4ca18f1d'}  # 已提交或正在增强
q=json.load(open('dafeiyu/w5-improve-queue.json',encoding='utf-8'))['items']
targets=[x['cid'] for x in q if x['category']!='C-script-exec'
         and os.path.isdir(f'dafeiyu/week5/{x["cid"]}') and x['cid'] not in done]
print(f"待提交 {len(targets)} 题")
prog=json.load(open('dafeiyu/w5-progress.json',encoding='utf-8'))
log=[]
for cid in targets:
    r=subprocess.run([NODE,CLI,'submit','--challenge-id',cid,
                      '--outputs',f'dafeiyu/week5/{cid}','--trace','session-trace-week4.jsonl'],
                     capture_output=True,text=True,timeout=120)
    out=(r.stdout or '')+(r.stderr or '')
    m=re.search(r'"attempt_id":\s*(\d+)',out)
    used=re.search(r'"used":\s*(\d+)',out)
    refused='quota_exceeded' in out or '"refused": true' in out
    if m and not refused:
        aid=m.group(1)
        c=prog['challenges'].setdefault(cid,{})
        c.setdefault('submitted_history',[]).append(c.get('submitted'))
        c['submitted']=aid
        c['quota_used']=int(used.group(1)) if used else None
        c['handled_at']=time.strftime('%Y-%m-%d %H:%M')
        log.append((cid,'OK',aid,c['quota_used']))
        print(f"OK {cid} -> {aid} (used={c['quota_used']})")
    else:
        c=prog['challenges'].setdefault(cid,{})
        if refused:
            c['quota_full']=True
        log.append((cid,'REFUSED' if refused else 'FAIL','',None))
        print(f"SKIP {cid}: {'quota_full' if refused else out[-120:]}")
    json.dump(prog,open('dafeiyu/w5-progress.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    time.sleep(1)
print(json.dumps({"ok":sum(1 for x in log if x[1]=='OK'),
                  "refused":sum(1 for x in log if x[1]=='REFUSED'),
                  "fail":sum(1 for x in log if x[1]=='FAIL')},ensure_ascii=False))
