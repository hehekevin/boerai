"""F01 direct sigma10 optimization: pattern search on exact grid metric."""
import json, sys, time
from pathlib import Path
import numpy as np

ENV = Path(__file__).resolve().parent.parent.parent / 'tasks/F01/env/environment'
sys.path.insert(0, str(ENV))
import optimize as O
import study_contract as S

def sigma10_fast(f, samples=8192, seed=999):
    s, _ = O.exact_sigma10(f, samples, seed)
    return s

def main():
    f = np.load('opt_freqs.npy')
    best_s = sigma10_fast(f)
    print('start sigma10:', best_s, flush=True)
    rng = np.random.default_rng(3)
    t0 = time.time()
    step = 4.0
    stall = 0
    it = 0
    while time.time()-t0 < 900:
        it += 1
        improved = False
        # pattern: try each coordinate +/- step
        order = rng.permutation(np.arange(1,16))
        for i in order:
            for d in (step, -step):
                f2 = f.copy(); f2[i] += d
                if not O.feasible(f2): continue
                s = sigma10_fast(f2)
                if s > best_s + 1e-9:
                    best_s = s; f = f2; improved = True
                    print(f'it{it} node{i} d={d:.2f} sigma10={s} t={time.time()-t0:.0f}s', flush=True)
                    break
            if improved: break
        if not improved:
            stall += 1
            step *= 0.6
            if step < 0.3:
                step = 4.0
                # random restart perturbation
                for _ in range(3):
                    i = rng.integers(1,16)
                    f2 = f.copy(); f2[i] += rng.normal()*6
                    if O.feasible(f2):
                        s = sigma10_fast(f2)
                        if s >= best_s - 0.1: f = f2; break
        if it % 50 == 0:
            print(f'it{it} best={best_s} step={step:.2f} t={time.time()-t0:.0f}s', flush=True)
    print('final sigma10:', best_s, 'score:', S.continuous_score(best_s), flush=True)
    print('freqs:', [round(float(x),3) for x in f], flush=True)
    np.save('opt_freqs2.npy', f)
    out = {'schema_version': 3, 'experiment_id': S.experiment_id(),
           'candidate_mhz': [float(x) for x in f]}
    Path('candidate_v2.json').write_text(json.dumps(out, indent=1))

if __name__ == '__main__':
    main()
