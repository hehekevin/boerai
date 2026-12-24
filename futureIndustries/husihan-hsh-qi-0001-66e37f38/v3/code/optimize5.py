"""F01 v5: direct yield-at-7.1 pattern search (8192 samples, seed 999),
then multi-seed verification. The envelope proxy was insensitive; optimize
the actual collision count at sigma=7.1 instead.
"""
import json, sys, time
from pathlib import Path
import numpy as np
ENV = Path(__file__).resolve().parent.parent.parent / 'tasks/F01/env/environment'
sys.path.insert(0, str(ENV))
import optimize as O
import threshold_grid as T
import study_contract as S
from scipy.stats import beta
GRID = np.asarray(S.sigma_grid())
ALPHA = S.SIMULTANEOUS_ALPHA / len(GRID)
SEEDS = (999, 12345, 777)

def yield_at(f, idx, ns=8192, seed=999):
    c = T.sample_grid([float(x) for x in f], ns, seed, GRID)
    k = int(c[idx])
    L = float(beta.ppf(ALPHA, k, ns-k+1)) if k else 0.0
    return k/ns, L

def verified(f, ns=8192):
    counts = [T.sample_grid([float(x) for x in f], ns, sd, GRID) for sd in SEEDS]
    last = -1
    for i in range(len(GRID)):
        ok = True
        for c in counts:
            k = int(c[i])
            L = 0.0 if k == 0 else float(beta.ppf(ALPHA, k, ns-k+1))
            if L < S.TARGET_YIELD: ok = False; break
        if ok: last = i
        else: break
    return float(GRID[last]) if last >= 0 else 0.0

def main():
    f = np.load('opt_freqs3.npy')
    t0 = time.time(); TOTAL = 3300
    # objective: yield at 7.1 (idx71) + 0.3*yield at 7.0 (idx70) to keep 7.0 safe
    def obj(f2):
        if not O.feasible(f2): return -1
        y71, _ = yield_at(f2, 71)
        y70, _ = yield_at(f2, 70)
        return y71 + 0.3*y70
    cur = obj(f)
    print(f'start obj={cur:.4f} verified={verified(f)}', flush=True)
    best_f, best_v = f.copy(), verified(f)
    rng = np.random.default_rng(5)
    step = 1.5
    it = 0
    while time.time() - t0 < TOTAL:
        it += 1
        improved = False
        order = rng.permutation(np.arange(1, 16))
        for i in order:
            for d in (step, -step):
                f2 = f.copy(); f2[i] += d
                o2 = obj(f2)
                if o2 > cur + 1e-6:
                    f, cur = f2, o2; improved = True
        if not improved:
            step *= 0.6
            if step < 0.03: step = 1.5
        if it % 3 == 0:
            v = verified(f)
            print(f'it{it} obj={cur:.4f} verified={v} step={step:.2f} t={time.time()-t0:.0f}s', flush=True)
            if v > best_v:
                best_v = v; best_f = f.copy()
                np.save('opt_freqs5.npy', best_f)
                json.dump({'verified_sigma10': best_v, 'freqs': best_f.tolist()},
                          open('v5_best.json', 'w'), indent=1)
                print(f'NEW BEST verified={best_v}', flush=True)
            if best_v >= 7.1:
                v65 = verified(f, ns=65536)
                print(f'65k confirm={v65}', flush=True)
                if v65 >= 7.1:
                    np.save('opt_freqs5.npy', f)
                    json.dump({'verified_sigma10': v65, 'freqs': f.tolist()},
                              open('v5_best.json', 'w'), indent=1)
                    print('TARGET 7.1 REACHED', flush=True); break
    print(f'FINAL best_verified={best_v}', flush=True)

if __name__ == '__main__':
    main()
