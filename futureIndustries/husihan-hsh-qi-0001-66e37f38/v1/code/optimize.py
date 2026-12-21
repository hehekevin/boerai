"""F01 frequency optimizer: maximize whole-chip sigma10 yield threshold.

Uses official collision_model (32x32 open, 55129 windows). Objective: soften
the min normalized margin over all windows under fixed shared standard-normal
noise (proxy for yield at high sigma), then verify with threshold_grid.
Constraints: f[0]=6000, periodic control-target detunings in [-1050,-350],
nominal point outside all 792 periodic windows (margin>=0).
"""
import json, sys, time, math
from pathlib import Path
import numpy as np

ENV = Path(__file__).resolve().parent.parent.parent / 'tasks/F01/env/environment'
sys.path.insert(0, str(ENV))
import collision_model as C
import threshold_grid as T
import study_contract as S

M4 = C.build(4, 'periodic')
M32 = C.build(32, 'open')
A32 = M32['a'].toarray()          # (55129, 1024) dense - 56M floats ~ 450MB, use sparse instead
A32 = M32['a']                    # sparse csr
LO32, HI32, NORM32 = M32['lo'], M32['hi'], M32['norm']
A4 = M4['a']
LO4, HI4, NORM4 = M4['lo'], M4['hi'], M4['norm']
EDGES4 = M4['edges']
FINITE = np.isfinite(LO32) & np.isfinite(HI32)

def tile(f):
    return np.tile(np.asarray(f).reshape(4,4),(8,8)).ravel()

def nominal_margin(f):
    proj = A4 @ f
    return np.maximum(LO4 - proj, proj - HI4) / NORM4

def detuning_ok(f):
    d = np.asarray([f[c]-f[t] for c,t in EDGES4])
    return d.min() >= -1050-1e-9 and d.max() <= -350+1e-9

def feasible(f):
    if abs(f[0]-6000) > 1e-9: return False
    if not detuning_ok(f): return False
    return nominal_margin(f).min() >= -1e-9

def make_noise(nsamp, seed):
    rng = np.random.Generator(np.random.PCG64(seed))
    return rng.standard_normal((1024, nsamp))   # (nodes, samples)

def window_extremes(noise):
    lo_n, hi_n = noise.min(axis=1), noise.max(axis=1)   # (1024,)
    mn = M32['positive'] @ lo_n + M32['negative'] @ hi_n   # (W,)
    mx = M32['positive'] @ hi_n + M32['negative'] @ lo_n
    return mn, mx

def soft_min_margin(f, noise, mn, mx, p=0.5):
    """Soft-min over windows of normalized safe distance under worst-case
    noise envelope. Higher = better."""
    center = A32 @ tile(f)
    d_lo = LO32 - (center + mx)   # >0 means below window
    d_hi = (center + mn) - HI32   # >0 means above window
    dist = np.maximum(d_lo, d_hi) / NORM32
    m = dist.min()
    w = np.exp(-p * (dist - m))
    return float(m + np.sum(w*(dist-m))/np.sum(w))

def exact_sigma10(f, samples, seed):
    grid = np.asarray(S.sigma_grid())
    counts = T.sample_grid([float(x) for x in f], samples, seed, grid)
    from scipy.stats import beta
    alpha = S.SIMULTANEOUS_ALPHA / len(grid)
    last = -1
    for i,k in enumerate(counts):
        n = samples
        L = 0.0 if k==0 else float(beta.ppf(alpha, k, n-k+1))
        if L >= S.TARGET_YIELD: last = i
        else: break
    return grid[last] if last>=0 else 0.0, counts

def optimize(f0, seconds=600, nsamp=256, seed=12345):
    f = np.asarray(f0, dtype=float).copy()
    noise = make_noise(nsamp, seed)
    mn, mx = window_extremes(noise)
    best_f = f.copy(); best_obj = soft_min_margin(f, noise, mn, mx)
    rng = np.random.default_rng(7)
    t0 = time.time()
    step = 8.0
    it = 0
    while time.time()-t0 < seconds:
        it += 1
        # coordinate perturbation: pick random node (not anchor), random delta
        i = rng.integers(1, 16)
        delta = rng.normal()*step
        f2 = f.copy(); f2[i] += delta
        if not feasible(f2):
            # try smaller
            f2 = f.copy(); f2[i] += delta*0.2
            if not feasible(f2): continue
        obj = soft_min_margin(f2, noise, mn, mx)
        if obj > best_obj:
            best_obj = obj; best_f = f2.copy(); f = f2
            step = min(step*1.05, 20.0)
        else:
            f = best_f.copy()
            step = max(step*0.97, 0.5)
        if it % 200 == 0:
            print(f'it={it} obj={best_obj:.4f} step={step:.2f} t={time.time()-t0:.0f}s', flush=True)
    return best_f, best_obj

if __name__ == '__main__':
    cell = json.loads((ENV/'model.json').read_text())['frequencies_node_1_to_16_mhz']
    f0 = np.asarray(cell, dtype=float)
    print('baseline feasible:', feasible(f0), 'nominal min margin:', nominal_margin(f0).min())
    secs = float(sys.argv[1]) if len(sys.argv)>1 else 600
    f, obj = optimize(f0, seconds=secs)
    print('optimized obj:', obj)
    print('freqs:', [round(float(x),3) for x in f])
    s10, counts = exact_sigma10(f, 8192, 999)
    s10b, _ = exact_sigma10(f0, 8192, 999)
    print(f'sigma10 (8192 samples): baseline={s10b} optimized={s10}')
    print('score:', S.continuous_score(s10))
    out = {'schema_version': 3, 'experiment_id': S.experiment_id(),
           'candidate_mhz': [float(x) for x in f]}
    Path('candidate_v1.json').write_text(json.dumps(out, indent=1))
    np.save('opt_freqs.npy', f)
