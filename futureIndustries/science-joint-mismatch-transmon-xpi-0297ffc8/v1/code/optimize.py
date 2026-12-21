"""F03 robust X-pi pulse search: minimize worst-case gate error over the
official joint (delta, tau) grids while keeping nominal error and leakage
below the frozen baseline.

Strategy: multi-start differential evolution on the 6-coefficient box with a
smooth p-norm surrogate of the max error, then exact-max polish. Feasibility
(amplitude/slew/endpoint) enforced by penalty.
"""
import json
import time
import numpy as np
from scipy.optimize import differential_evolution, minimize
import fast_model as fm

BASE = json.load(open("baseline_metrics.json"))
R_B, L_B, E0_B = BASE["R_B"], BASE["L_B"], BASE["E0_B"]
BOUNDS = [tuple(b) for b in fm.COEFFICIENT_BOUNDS]

(d31, t31), (dm, tm) = fm.scoring_grids()
# combined evaluation grid (concatenate as flat points via two calls)
PNORM = 12.0


def grid_metrics(x):
    e1, l1 = fm.eval_grid(x, d31, t31)
    e2, l2 = fm.eval_grid(x, dm, tm)
    e = np.concatenate([e1.ravel(), e2.ravel()])
    l = np.concatenate([l1.ravel(), l2.ravel()])
    e0, l0 = fm.eval_grid(x, [0.0], [1.2])
    return e, l, float(e0[0, 0]), float(l0[0, 0])


def objective(x, p=PNORM):
    if not fm.feasible(x):
        return 1e3
    e, l, e0, l0 = grid_metrics(x)
    # smooth max of error; leakage and nominal kept under baseline via penalty
    R = float((np.mean(e ** p)) ** (1 / p))
    Lmax = float(l.max())
    pen = 0.0
    if e0 > E0_B:
        pen += 50 * (e0 - E0_B)
    if Lmax > L_B:
        pen += 50 * (Lmax - L_B)
    return R + pen


def polish(x0):
    # exact max via L-BFGS-B on smooth surrogate with increasing p
    x = np.array(x0, float)
    for p in (12.0, 24.0, 48.0):
        res = minimize(objective, x, args=(p,), method="L-BFGS-B",
                       bounds=BOUNDS, options={"maxiter": 300, "ftol": 1e-16})
        if fm.feasible(res.x):
            x = res.x
    return x


def report(x, tag):
    R, Lmax, E0, L0 = fm.metrics(x)
    s = fm.score(R, Lmax, E0, R_B, L_B, E0_B)
    print(f"[{tag}] R={R:.6e} Lmax={Lmax:.6e} E0={E0:.6e} score={s:.4f}")
    return {"coefficients": list(map(float, x)), "R": R, "Lmax": Lmax,
            "E0": E0, "L0": L0, "score": s}


def main():
    t0 = time.perf_counter()
    results = []
    base_c = BASE["coefficients"]
    results.append(report(base_c, "baseline"))
    rng = np.random.default_rng(7)
    for seed in (0, 1, 2):
        res = differential_evolution(objective, BOUNDS, seed=seed, popsize=12,
                                     maxiter=250, tol=1e-12, atol=1e-14,
                                     polish=False, init="sobol")
        x = polish(res.x)
        results.append(report(x, f"DE-seed{seed}"))
    best = min(results, key=lambda r: -r["score"])
    # keep the best by score
    best = max(results, key=lambda r: r["score"])
    with open("candidate_v1.json", "w") as f:
        json.dump(best, f, indent=1)
    print("elapsed:", round(time.perf_counter() - t0, 1), "s")
    print("best:", json.dumps(best["coefficients"]))


if __name__ == "__main__":
    main()
