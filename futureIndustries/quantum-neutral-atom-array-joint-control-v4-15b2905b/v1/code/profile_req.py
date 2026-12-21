"""Micro-benchmark: per-phase charged CPU for a single request (id=2 vs fast)."""
import os
for _v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_v]='1'
import sys, time, json
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_api.conditions import sample_condition
from prepare_api.service import RequestEngine
from prepare_api.detection import load_detector, detect
from prepare_api.baseline import BaselinePolicy, load_candidates, plan
from prepare_api.capacity import adapt_plan

ROOT=Path(__file__).resolve().parent
det=load_detector(ROOT/'detector')
cand2=next(c for c in load_candidates(ROOT/'baseline_protocol.json') if c['id']==2)

def profile(seed=20261221, group=0, n=8):
    rng=np.random.default_rng(seed)
    cond=sample_condition(group, rng, holdout=True, side=n)
    eng=RequestEngine(cond, seed)
    obs=eng.start()
    pol=BaselinePolicy(cand2, detector=det)
    ledger={}
    while not eng.finished:
        t0=time.process_time()
        act=pol(obs)
        cpu=time.process_time()-t0
        ledger.setdefault('policy_cpu',0.); ledger['policy_cpu']+=cpu
        obs=eng.apply(act, cpu)
    res=eng.cleanup()
    # aggregate engine ledger by kind
    agg={}
    for e in res['ledger']:
        agg.setdefault(e['kind'],0.); agg[e['kind']]+=e['seconds']
    print(f"n={n} group={group} success={res['success']} total={res['seconds']:.3f}s loads={res['loads']}")
    print("  engine ledger (charged seconds):")
    for k,v in sorted(agg.items(), key=lambda x:-x[1]):
        print(f"    {k:28s} {v:.4f}")
    print(f"  policy_cpu (subset of strategy_cpu): {ledger['policy_cpu']:.4f}")
    return agg

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument('--n',type=int,default=8); ap.add_argument('--group',type=int,default=0); ap.add_argument('--seed',type=int,default=20261221)
    a=ap.parse_args()
    profile(a.seed,a.group,a.n)