"""F03 v2: directly maximize the official score with multi-start DE + CMA-like
local pattern polish. Target: push worst-case R well below R_B - 0.002 while
keeping E0 <= E0_B and Lmax <= L_B (so a_E = a_L = 1).
"""
import json, time
import numpy as np
from scipy.optimize import differential_evolution, minimize
import fast_model as fm

BASE = json.load(open("baseline_metrics.json"))
R_B, L_B, E0_B = BASE["R_B"], BASE["L_B"], BASE["E0_B"]
BOUNDS = [tuple(b) for b in fm.COEFFICIENT_BOUNDS]
(d31, t31), (dm, tm) = fm.scoring_grids()


def full(x):
    e1, l1 = fm.eval_grid(x, d31, t31)
    e2, l2 = fm.eval_grid(x, dm, tm)
    e = np.concatenate([e1.ravel(), e2.ravel()])
    l = np.concatenate([l1.ravel(), l2.ravel()])
    e0, l0 = fm.eval_grid(x, [0.0], [1.2])
    return float(e.max()), float(l.max()), float(e0[0, 0]), float(l0[0, 0])


def score_x(x):
    R, L, E0, L0 = full(x)
    return fm.score(R, L, E0, R_B, L_B, E0_B), R, L, E0


def objective(x, p=24.0):
    if not fm.feasible(x):
        return 1e3
    e1, l1 = fm.eval_grid(x, d31, t31)
    e2, l2 = fm.eval_grid(x, dm, tm)
    e = np.concatenate([e1.ravel(), e2.ravel()])
    l = np.concatenate([l1.ravel(), l2.ravel()])
    e0, l0 = fm.eval_grid(x, [0.0], [1.2])
    R = float((np.mean(e ** p)) ** (1 / p))
    pen = 0.0
    if e0[0, 0] > E0_B:
        pen += 100 * (e0[0, 0] - E0_B)
    if l.max() > L_B:
        pen += 100 * (l.max() - L_B)
    # score is monotone decreasing in R once caps satisfied -> minimize R
    return R + pen


def polish(x0):
    x = np.array(x0, float)
    best_s, *_ = score_x(x)
    for p in (24.0, 48.0, 96.0):
        res = minimize(objective, x, args=(p,), method="L-BFGS-B",
                       bounds=BOUNDS, options={"maxiter": 400, "ftol": 1e-18})
        if fm.feasible(res.x):
            s, *_ = score_x(res.x)
            if s > best_s:
                best_s, x = s, res.x
    # coordinate pattern search on true score
    step = 0.01
    rng = np.random.default_rng(11)
    stall = 0
    while step > 1e-5 and stall < 6:
        improved = False
        for i in rng.permutation(6):
            for d in (step, -step):
                y = x.copy(); y[i] += d
                y = np.clip(y, fm.COEFFICIENT_BOUNDS[:, 0], fm.COEFFICIENT_BOUNDS[:, 1])
                if not fm.feasible(y):
                    continue
                s, *_ = score_x(y)
                if s > best_s + 1e-9:
                    best_s, x, improved = s, y, True
        if improved:
            stall = 0
        else:
            stall += 1; step *= 0.5
    return x, best_s


def main():
    t0 = time.time()
    cur = json.load(open("outputs/pulse.json"))
    x0 = np.array(cur["coefficients"])
    s0, R0, L0, E00 = score_x(x0)
    print(f"start score={s0:.5f} R={R0:.6f}", flush=True)
    best_x, best_s = x0, s0
    results = []
    for seed in (10, 11, 12, 13, 14, 15):
        if time.time() - t0 > 2400:
            break
        res = differential_evolution(objective, BOUNDS, seed=seed, popsize=16,
                                     maxiter=400, tol=1e-13, atol=1e-15,
                                     polish=False, init="sobol",
                                     x0=best_x if seed % 2 else None)
        x, s = polish(res.x)
        s2, R, L, E0 = score_x(x)
        print(f"seed{seed}: score={s2:.5f} R={R:.6f} L={L:.6f} E0={E0:.6f} t={time.time()-t0:.0f}s", flush=True)
        results.append({"seed": seed, "score": s2, "R": R, "L": L, "E0": E0,
                        "coefficients": list(map(float, x))})
        if s2 > best_s:
            best_s, best_x = s2, x
            json.dump({"score": best_s, "coefficients": list(map(float, best_x))},
                      open("candidate_v2_best.json", "w"), indent=1)
    json.dump(results, open("candidate_v2_all.json", "w"), indent=1)
    s, R, L, E0 = score_x(best_x)
    print(f"BEST score={s:.5f} R={R:.6f} L={L:.6f} E0={E0:.6f}", flush=True)
    print("coeffs:", list(map(float, best_x)), flush=True)


if __name__ == "__main__":
    main()