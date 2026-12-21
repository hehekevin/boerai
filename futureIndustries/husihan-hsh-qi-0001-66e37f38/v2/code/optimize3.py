"""F01 v3: multi-seed robust sigma10 optimization.

Official eval: 500k samples, private 128-bit seed, yield>=0.1 with simultaneous
Clopper-Pearson lower bound. Local proxy: 16384 samples x 3 seeds, require the
7.0 grid point to pass on ALL seeds (margin against seed luck), then push 7.1.

Two-stage: cheap soft-min-margin pattern search -> exact multi-seed sigma10
verification; keep the best verified candidate.
"""
import json, sys, time
from pathlib import Path
import numpy as np

ENV = Path(__file__).resolve().parent.parent.parent / 'tasks/F01/env/environment'
sys.path.insert(0, str(ENV))
import optimize as O
import threshold_grid as T
import study_contract as S

GRID = np.asarray(S.sigma_grid())
ALPHA = S.SIMULTANEOUS_ALPHA / len(GRID)
SEEDS = (999, 12345, 777)
NS = 16384


def yields_at(f, idx, seeds=SEEDS, ns=NS):
    """Return min lower-bound yield over seeds at grid index idx."""
    from scipy.stats import beta
    vals = []
    for sd in seeds:
        counts = T.sample_grid([float(x) for x in f], ns, sd, GRID)
        k = int(counts[idx])
        L = 0.0 if k == 0 else float(beta.ppf(ALPHA, k, ns - k + 1))
        vals.append(L)
    return min(vals), vals


def verified_sigma10(f, seeds=SEEDS, ns=NS):
    """Highest grid sigma whose lower bound >= 0.1 on every seed."""
    from scipy.stats import beta
    counts = [T.sample_grid([float(x) for x in f], ns, sd, GRID) for sd in seeds]
    last = -1
    for i in range(len(GRID)):
        ok = True
        for c in counts:
            k = int(c[i])
            L = 0.0 if k == 0 else float(beta.ppf(ALPHA, k, ns - k + 1))
            if L < S.TARGET_YIELD:
                ok = False
                break
        if ok:
            last = i
        else:
            break
    return float(GRID[last]) if last >= 0 else 0.0


def main():
    f = np.load('opt_freqs2.npy')
    t0 = time.time()
    s0 = verified_sigma10(f)
    print(f'start verified_sigma10={s0}', flush=True)
    best_f, best_s = f.copy(), s0
    # objective: min over seeds of yield at 7.0 (idx 70); tie-break 7.1 (idx 71)
    def obj(f2):
        m70, v70 = yields_at(f2, 70)
        m71, _ = yields_at(f2, 71)
        return m70 + 0.3 * m71, m70, m71
    cur_obj, m70, m71 = obj(f)
    print(f'start minL70={m70:.4f} minL71={m71:.4f}', flush=True)
    rng = np.random.default_rng(42)
    step = 3.0
    stall = 0
    it = 0
    while time.time() - t0 < 3000:
        it += 1
        improved = False
        order = rng.permutation(np.arange(1, 16))
        for i in order:
            for d in (step, -step, step * 0.4, -step * 0.4):
                f2 = f.copy(); f2[i] += d
                if not O.feasible(f2):
                    continue
                o2, a70, a71 = obj(f2)
                if o2 > cur_obj + 1e-5:
                    cur_obj, m70, m71 = o2, a70, a71
                    f = f2
                    improved = True
                    print(f'it{it} node{i} d={d:.2f} minL70={a70:.4f} minL71={a71:.4f} t={time.time()-t0:.0f}s', flush=True)
                    break
            if improved:
                break
        if not improved:
            stall += 1
            step *= 0.6
            if step < 0.25:
                step = 3.0
                for _ in range(4):
                    i = rng.integers(1, 16)
                    f2 = f.copy(); f2[i] += rng.normal() * 5
                    if O.feasible(f2):
                        o2, _, _ = obj(f2)
                        if o2 >= cur_obj - 0.01:
                            f = f2; cur_obj = o2
                            break
        else:
            stall = 0
            step = min(step * 1.05, 6.0)
        if it % 10 == 0:
            sv = verified_sigma10(f)
            if sv > best_s:
                best_s, best_f = sv, f.copy()
                np.save('opt_freqs3.npy', best_f)
                print(f'it{it} VERIFIED sigma10={sv} saved t={time.time()-t0:.0f}s', flush=True)
    sv = verified_sigma10(f)
    if sv > best_s:
        best_s, best_f = sv, f.copy()
    np.save('opt_freqs3.npy', best_f)
    print(f'FINAL verified_sigma10={best_s} t={time.time()-t0:.0f}s', flush=True)
    # big-sample confirmation
    from scipy.stats import beta
    counts = T.sample_grid([float(x) for x in best_f], 65536, 999, GRID)
    for i in range(68, 74):
        k = int(counts[i]); n = 65536
        L = 0.0 if k == 0 else float(beta.ppf(ALPHA, k, n - k + 1))
        print(f'65k sigma={GRID[i]:.1f} yield={k/n:.4f} L={L:.4f}', flush=True)


if __name__ == '__main__':
    main()