"""Reproduce the disclosed filter-only baseline (seed=0) with the fast model,
then verify the resulting coefficients against the public scalar model.

The public reference uses scipy differential_evolution with seed=0, popsize=8,
maxiter=100, tol=0, atol=0, polish=False, workers=1 and objective
max(E)+20*max(L) over tau in {.6,1.2,2.5,4.0} at delta=0, penalty 1e6.
We replicate the exact same call so the RNG stream matches; only `simulate`
is replaced by the vectorized equivalent (values agree to ~1e-14, which does
not change DE decisions except in exact-tie cases).
"""
import json
import numpy as np
from scipy.optimize import differential_evolution
import fast_model as fm
import model as pub

BOUNDS = [tuple(b) for b in fm.COEFFICIENT_BOUNDS]
TAUS = (0.6, 1.2, 2.5, 4.0)


def objective(x):
    if not fm.feasible(x):
        return 1e6
    e, l = fm.eval_grid(x, [0.0], TAUS)
    return float(e.max() + 20 * l.max())


def main():
    initial = [(lo + hi) / 2 for lo, hi in BOUNDS]
    best = {"value": float("inf"), "coefficients": initial}

    def obj_tracked(x):
        v = objective(x)
        if v < best["value"]:
            best.update(value=v, coefficients=x.tolist())
        return v

    res = differential_evolution(obj_tracked, BOUNDS, seed=0, popsize=8,
                                 maxiter=100, tol=0, atol=0, polish=False,
                                 workers=1)
    c = best["coefficients"]
    print("baseline coefficients:", json.dumps(c))
    print("training objective:", best["value"])
    # verify with the public scalar simulator on the training points
    pulse = pub.pulse_dict(c)
    vals = [pub.simulate(pulse, 0.0, t) for t in TAUS]
    print("public-model check max(E)+20max(L):",
          max(e for e, l in vals) + 20 * max(l for e, l in vals))
    R, Lmax, E0, L0 = fm.metrics(c)
    print(f"official-grid metrics: R={R:.6e} Lmax={Lmax:.6e} E0={E0:.6e} L0={L0:.6e}")
    with open("baseline_metrics.json", "w") as f:
        json.dump({"coefficients": c, "R_B": R, "L_B": Lmax, "E0_B": E0,
                   "L0_B": L0, "train_objective": best["value"]}, f, indent=1)
    with open("baseline_pulse.json", "w") as f:
        json.dump(pulse, f)


if __name__ == "__main__":
    main()
