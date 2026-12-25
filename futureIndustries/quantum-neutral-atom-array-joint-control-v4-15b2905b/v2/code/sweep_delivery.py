"""F02: sweep delivery rule / confirm budget.  Diagnosed failures are either
5 s timeouts (loading 0.5 s each + control-prep CPU) or premature delivery on a
detector false positive (group4: delivered at 0.6 s, success=0).  V2 requires two
consecutive complete images and costs only ~0.09 s, so it should lift p."""
import os
for _v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_v]='1'
import sys, json, time, math
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'submission'))
from prepare_api.conditions import sample_condition
from prepare_api.service import run_request
from prepare_api.baseline import BaselinePolicy
from prepare_api.detection import load_detector
import policy as P   # installs the fast detector patch

DET = load_detector(ROOT/'submission'/'detector')
BASE = {"id":6,"method":"H","delivery":"V1","r":"inf","u":1,"s":"inf","z":"1.00","b":None}

VARIANTS = [
    ('V1_u1',      dict(delivery='V1', u=1)),
    ('V2_u1',      dict(delivery='V2', u=1)),
    ('V2_u2',      dict(delivery='V2', u=2)),
    ('V1_u1_z060', dict(delivery='V1', u=1, z='0.60')),
    ('V2_u1_z060', dict(delivery='V2', u=1, z='0.60')),
]

def run(requests=16, seed0=20261221, groups=range(8)):
    out={}
    for name,over in VARIANTS:
        cand=dict(BASE); cand.update(over)
        pol=BaselinePolicy(cand, detector=DET)
        res={}
        t0=time.time()
        for g in groups:
            succ=0; secs=[]
            for i in range(requests):
                seed=seed0+g*100000+i
                cond=sample_condition(g,np.random.default_rng(seed),holdout=True)
                r=run_request(cond,seed,pol)
                succ+=r['success']; secs.append(r['seconds'])
            res[g]={'p':succ/requests,'mean_s':float(np.mean(secs))}
        mp=sum(res[g]['p'] for g in res)/len(res)
        ms=sum(res[g]['mean_s'] for g in res)/len(res)
        # effective-rate proxy: (1/mean_s) * min(1, p/0.90), equal weight
        eff=sum((1.0/res[g]['mean_s'])*min(1.0,res[g]['p']/0.90) for g in res)/len(res)
        out[name]={'groups':res,'mean_p':mp,'mean_s':ms,'eff_proxy':eff,'wall':time.time()-t0}
        print(f"{name}: mean_p={mp:.4f} mean_s={ms:.3f} eff_proxy={eff:.4f} wall={time.time()-t0:.0f}s",flush=True)
        print('   ',{g:(round(res[g]['p'],3),round(res[g]['mean_s'],2)) for g in res},flush=True)
        (ROOT/'sweep_delivery.json').write_text(json.dumps(out,indent=1))
    best=max(out,key=lambda k:out[k]['eff_proxy'])
    print('BEST',best,out[best]['eff_proxy'])

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument('--requests',type=int,default=16)
    a=ap.parse_args(); run(a.requests)
