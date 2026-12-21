"""Test the F02 submission policy via run_request (development engine)."""
import os
for _v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_v]='1'
import sys, json, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_api.conditions import sample_condition
from prepare_api.service import run_request

ROOT=Path(__file__).resolve().parent
SUB=ROOT/'submission'
sys.path.insert(0, str(SUB))
import policy as sub_policy

def test(requests=16, holdout=True, seed0=20261221):
    results={}
    for g in range(8):
        succ=0; secs=[]
        for i in range(requests):
            seed=seed0+g*100000+i
            rng=np.random.default_rng(seed)
            cond=sample_condition(g, rng, holdout=holdout)
            # fresh controller per request (module-level _controller is reused;
            # BaselinePolicy resets on loads change, but to mirror official
            # per-request process we reload the module state)
            t0=time.time()
            res=run_request(cond, seed, sub_policy.policy)
            succ+=res['success']; secs.append(res['seconds'])
        results[g]={'p':succ/requests,'mean_s':float(np.mean(secs))}
        print(f"group {g}: p={succ/requests:.3f} mean_s={np.mean(secs):.2f}", flush=True)
    mp=sum(results[g]['p'] for g in range(8))/8
    ms=sum(results[g]['mean_s'] for g in range(8))/8
    print(f"OVERALL mean_p={mp:.3f} mean_s={ms:.3f}")
    (ROOT/'sub_rel_test.json').write_text(json.dumps(results,indent=1))

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument('--requests',type=int,default=16)
    a=ap.parse_args()
    test(a.requests)