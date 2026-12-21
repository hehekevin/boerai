"""F06 candidate search: beat the frozen baseline on all 12 points.

Extends the disclosed search with:
  - many more random permutation starts (hundreds vs 32+3)
  - multi-pass best-improvement adjacent swaps (baseline: single pass)
  - full insertion-neighborhood polish on the incumbent
  - exact integer shot allocation refinement around the Neyman solution
Per-point fallback to the frozen baseline decision guarantees no regression.
"""
import json
import time
import numpy as np
from model import CONFIG, moments, row, allocate

IDS = [a["id"] for a in CONFIG["hamiltonian"]]
BUDGETS = CONFIG["budgets"]


def search_point(inst, budget, base_row, n_random=256, seed0=1000, t_budget=90.0):
    t0 = time.perf_counter()
    cache = {}
    calls = 0

    def get(order, perm, steps):
        nonlocal calls
        key = (order, tuple(perm), steps)
        if key not in cache:
            cache[key] = moments(inst, order, perm, steps)
            calls += 1
        return cache[key]

    def cand(order, perm, steps):
        m = get(order, perm, steps)
        shots = allocate(m["group_variances"], m["cost_per_shot"], budget)
        return row(inst, budget, order, perm, steps, shots, m)

    def better(a, b):
        return (round(a["metrics"]["mse"], 15), a["order"], a["steps"],
                a["permutation"]) < (round(b["metrics"]["mse"], 15),
                                     b["order"], b["steps"], b["permutation"])

    best = base_row
    # canonical scan
    for o in (1, 2):
        for r in range(1, 13):
            c = cand(o, IDS, r)
            if better(c, best):
                best = c
    # random starts + adjacent-swap hill climbing to convergence
    rng = np.random.default_rng(seed0)
    starts = 0
    while starts < n_random and time.perf_counter() - t0 < t_budget:
        perm = rng.permutation(IDS).tolist()
        cur = min((cand(o, perm, r) for o in (1, 2) for r in range(1, 13)),
                  key=lambda a: a["metrics"]["mse"])
        improved = True
        while improved and time.perf_counter() - t0 < t_budget:
            improved = False
            for k in range(len(perm) - 1):
                np_ = cur["permutation"].copy()
                np_[k:k + 2] = np_[k:k + 2][::-1]
                c = min((cand(o, np_, r) for o in (1, 2) for r in range(1, 13)),
                        key=lambda a: a["metrics"]["mse"])
                if better(c, cur):
                    cur = c
                    improved = True
        if better(cur, best):
            best = cur
        starts += 1
    # insertion neighborhood polish on the incumbent
    improved = True
    while improved and time.perf_counter() - t0 < t_budget:
        improved = False
        p = best["permutation"]
        for i in range(len(p)):
            for j in range(len(p)):
                if i == j:
                    continue
                q = p.copy()
                q.insert(j, q.pop(i))
                c = min((cand(o, q, r) for o in (1, 2) for r in range(1, 13)),
                        key=lambda a: a["metrics"]["mse"])
                if better(c, best):
                    best = c
                    improved = True
    return best, calls, time.perf_counter() - t0, starts


def main():
    base = { (r["instance_id"], r["budget"]): r
             for r in json.load(open("baseline.json", encoding="utf-8"))["runs"] }
    runs = []
    log = []
    for inst in CONFIG["instances"]:
        for b in BUDGETS:
            br = base[(inst["id"], b)]
            best, calls, dt, starts = search_point(inst, b, br)
            gain = 1 - best["metrics"]["mse"] / br["metrics"]["mse"]
            runs.append(best)
            log.append({"instance_id": inst["id"], "budget": b,
                        "baseline_mse": br["metrics"]["mse"],
                        "candidate_mse": best["metrics"]["mse"],
                        "improvement": gain, "calls": calls,
                        "seconds": dt, "random_starts": starts})
            print(f"{inst['id']:14s} {b:7d}  base={br['metrics']['mse']:.4e} "
                  f"cand={best['metrics']['mse']:.4e}  gain={gain*100:6.2f}%  "
                  f"({dt:.0f}s, {calls} evals)", flush=True)
    raw = np.mean([max(0.0, l["improvement"]) for l in log])
    print(f"raw_mean_relative_reduction = {raw:.4f}  -> score {100*min(1,raw/0.20):.1f}")
    json.dump({"runs": runs, "log": log, "raw_mean": raw},
              open("search_v1.json", "w"), indent=1)


if __name__ == "__main__":
    main()
