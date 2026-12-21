"""F03 v3: minimax polish on the true worst-case R with hard E0/L caps.
Start from v2 best. Use SLSQP epigraph on the top-K worst grid points,
then true-score pattern search. Multi-start with perturbations.
"""
import json, time
import numpy as np
from scipy.optimize import minimize
import fast_model as fm

BASE = json.load(open("baseline_metrics.json"))
R_B, L_B, E0_B = BASE["R_B"], BASE["L_B"], BASE["E0_B"]
BOUNDS = [tuple(b) for b in fm.COEFFICIENT_BOUNDS]
(d31, t31), (dm, tm) = fm.scoring_grids()
DALL = np.concatenate([np.repeat(d31, 31), np.repeat(dm, 30)])
TALL = np.concatenate([np.tile(t31, 31), np.tile(tm, 30)])
P = len(DALL)

def full_metrics(x):
    e, l = fm.eval_grid(x, DALL, TALL)  # not outer product! need proper grid
    return e, l

def grid_eval(x):
    e1, l1 = fm.eval_grid(x, d31, t31)
    e2, l2 = fm.eval_grid(x, dm, tm)
    e = np.concatenate([e1.ravel(), e2.ravel()])
    l = np.concatenate([l1.ravel(), l2.ravel()])
    e0, l0 = fm.eval_grid(x, [0.0], [1.2])
    return e, l, float(e0[0,0]), float(l0[0,0])

def score_x(x):
    e, l, E0, L0 = grid_eval(x)
    R, L = float(e.max()), float(l.max())
    return fm.score(R, L, E0, R_B, L_B, E0_B), R, L, E0

def epigraph_obj(z, K=24):
    x = z[:6]; t = z[6]
    if not fm.feasible(x):
        return 1e3 + float(np.sum((x - np.clip(x, fm.COEFFICIENT_BOUNDS[:,0], fm.COEFFICIENT_BOUNDS[:,1]))**2))*1e3
    e, l, E0, L0 = grid_eval(x)
    top = np.sort(e)[-K:]
    pen = 0.0
    if E0 > E0_B: pen += 300*(E0-E0_B)
    if l.max() > L_B: pen += 300*(l.max()-L_B)
    # smooth max via logsumexp
    m = top.max()
    sm = m + np.log(np.sum(np.exp((top-m)*400)))/400
    return t + pen + 10*float(np.sum(np.maximum(top - t, 0)**2))

def slsqp_polish(x0, rounds=3):
    x = np.array(x0, float)
    best_s, best_R, *_ = score_x(x)
    for rd in range(rounds):
        e, l, E0, L0 = grid_eval(x)
        t0 = float(e.max())
        z0 = np.concatenate([x, [t0]])
        cons = []
        # constraints: top-K errors <= t, E0 <= E0_B, L <= L_B
        K = 20
        def mk_cons():
            idx = np.argsort(grid_eval(z0[:6])[0])[-K:]
            def c_top(z):
                e, l, E0, L0 = grid_eval(z[:6])
                return z[6] - e[idx]
            def c_e0(z):
                e, l, E0, L0 = grid_eval(z[:6])
                return E0_B - E0
            def c_l(z):
                e, l, E0, L0 = grid_eval(z[:6])
                return L_B - l.max()
            return [{'type':'ineq','fun':c_top},{'type':'ineq','fun':c_e0},{'type':'ineq','fun':c_l}]
        cons = mk_cons()
        bnds = BOUNDS + [(0.0, 0.2)]
        res = minimize(lambda z: z[6], z0, method='SLSQP', bounds=bnds,
                       constraints=cons, options={'maxiter':120,'ftol':1e-14})
        if fm.feasible(res.x[:6]):
            s, R, L, E0 = score_x(res.x[:6])
            if s > best_s:
                best_s, x = s, res.x[:6]
    return x, best_s

def pattern(x, best_s, t_limit):
    step = 0.004
    rng = np.random.default_rng(5)
    stall = 0
    while step > 2e-5 and stall < 5 and time.time() < t_limit:
        improved = False
        for i in rng.permutation(6):
            for d in (step, -step):
                y = x.copy(); y[i] += d
                y = np.clip(y, fm.COEFFICIENT_BOUNDS[:,0], fm.COEFFICIENT_BOUNDS[:,1])
                if not fm.feasible(y): continue
                s, *_ = score_x(y)
                if s > best_s + 1e-9:
                    best_s, x, improved = s, y, True
        if improved: stall = 0
        else: stall += 1; step *= 0.5
    return x, best_s

def main():
    t0 = time.time()
    cur = json.load(open("outputs/pulse.json"))
    x0 = np.array(cur["coefficients"])
    s0, R0, L0, E00 = score_x(x0)
    print(f"start score={s0:.5f} R={R0:.6f}", flush=True)
    best_x, best_s = x0, s0
    rng = np.random.default_rng(77)
    trial = 0
    while time.time() - t0 < 3300:
        trial += 1
        if trial == 1:
            xs = x0.copy()
        else:
            xs = best_x + rng.normal(0, 0.006, 6)
            xs = np.clip(xs, fm.COEFFICIENT_BOUNDS[:,0], fm.COEFFICIENT_BOUNDS[:,1])
            if not fm.feasible(xs): continue
        x, s = slsqp_polish(xs)
        x, s = pattern(x, s, t0 + 3300)
        s2, R, L, E0 = score_x(x)
        print(f"trial{trial}: score={s2:.5f} R={R:.6f} L={L:.6f} E0={E0:.6f} t={time.time()-t0:.0f}s", flush=True)
        if s2 > best_s:
            best_x, best_s = x, s2
            json.dump({"coefficients": list(map(float, best_x)), "score": best_s},
                      open("v3_best.json", "w"), indent=1)
    s, R, L, E0 = score_x(best_x)
    print(f"BEST score={s:.5f} R={R:.6f} L={L:.6f} E0={E0:.6f}", flush=True)
    print("coeffs:", list(map(float, best_x)), flush=True)

if __name__ == "__main__":
    main()
