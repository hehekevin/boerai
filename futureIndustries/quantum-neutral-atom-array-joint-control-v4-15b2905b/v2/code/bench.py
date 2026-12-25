"""F02 local benchmark: reliability (128 req/group) + throughput (32x10s windows/group).

Mirrors spec/EVALUATION.md:
  effective = r * min(1, p/0.90); x = mean over 8 groups; score vs reference id=2.
Usage:
  python bench.py --mode reliability --requests 16 --groups all --policy cand.json
  python bench.py --mode throughput --windows 4 --policy cand.json
Policy spec JSON: {"method":"H|PH|BC/PH","delivery":"O|V1|V2","r":2,"u":1,"s":"inf","z":"1.00","b":0.8}
or {"custom":"module:Factory"} for a custom policy class.
"""
import os
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
           'NUMEXPR_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    os.environ[_v] = '1'
import argparse, json, math, time, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_api.conditions import sample_condition
from prepare_api.service import run_request, RequestEngine
from prepare_api.detection import load_detector
from prepare_api.baseline import BaselinePolicy, load_candidates

ROOT = Path(__file__).resolve().parent


def make_policy(spec, detector):
    if 'custom' in spec:
        mod, fac = spec['custom'].split(':')
        import importlib
        m = importlib.import_module(mod)
        return getattr(m, fac)(spec, detector)
    cand = dict(spec)
    cand.setdefault('id', 0)
    return BaselinePolicy(cand, detector=detector)


def reliability(policy_factory, requests, groups, seed0, holdout, out):
    detector = load_detector(ROOT / 'detector')
    results = {}
    for g in groups:
        succ, secs = 0, []
        for i in range(requests):
            seed = seed0 + g * 100000 + i
            rng = np.random.default_rng(seed)
            cond = sample_condition(g, rng, holdout=holdout)
            pol = policy_factory(detector)
            t0 = time.time()
            res = run_request(cond, seed, pol)
            succ += res['success']
            secs.append(res['seconds'])
        results[g] = {'p': succ / requests, 'mean_seconds': float(np.mean(secs)),
                      'success': succ, 'requests': requests}
        print(f"group {g}: p={succ/requests:.3f} mean_s={np.mean(secs):.2f}", flush=True)
    Path(out).write_text(json.dumps(results, indent=1))
    return results


def throughput(policy_factory, windows, groups, seed0, holdout, out):
    detector = load_detector(ROOT / 'detector')
    results = {}
    for g in groups:
        total_succ, total_time = 0, 0.0
        for w in range(windows):
            win_seed = seed0 + g * 100000 + w * 1000
            req_i, win_elapsed = 0, 0.0
            while True:
                remaining = 10.0 - win_elapsed
                if remaining <= 0.05:
                    break
                seed = win_seed + req_i
                rng = np.random.default_rng(seed)
                cond = sample_condition(g, rng, holdout=holdout)
                pol = policy_factory(detector)
                res = run_request(cond, seed, pol, available_seconds=remaining)
                win_elapsed += res['seconds']
                total_succ += res['success']
                req_i += 1
                if win_elapsed >= 10.0:
                    break
            total_time += min(10.0, win_elapsed)
        results[g] = {'r': total_succ / total_time if total_time else 0.0,
                      'success': total_succ, 'windows': windows}
        print(f"group {g}: r={results[g]['r']:.4f} succ={total_succ}", flush=True)
    Path(out).write_text(json.dumps(results, indent=1))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['reliability', 'throughput'], required=True)
    ap.add_argument('--requests', type=int, default=16)
    ap.add_argument('--windows', type=int, default=4)
    ap.add_argument('--groups', default='all')
    ap.add_argument('--policy', required=True, help='JSON file or inline JSON')
    ap.add_argument('--seed0', type=int, default=20261221)
    ap.add_argument('--holdout', action='store_true')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    spec = json.loads(Path(a.policy).read_text()) if Path(a.policy).exists() else json.loads(a.policy)
    groups = list(range(8)) if a.groups == 'all' else [int(x) for x in a.groups.split(',')]
    factory = lambda det: make_policy(spec, det)
    if a.mode == 'reliability':
        reliability(factory, a.requests, groups, a.seed0, a.holdout, a.out)
    else:
        throughput(factory, a.windows, groups, a.seed0, a.holdout, a.out)


if __name__ == '__main__':
    main()