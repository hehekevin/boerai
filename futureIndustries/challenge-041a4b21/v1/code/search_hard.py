"""Deep search on the two F06 points that resisted improvement:
short-low/12000 and middle/192000. Larger start pool + insertion polish +
exhaustive 2-swap neighborhood on incumbents + shot-allocation jitter.
"""
import json
import time
import numpy as np
from model import CONFIG, moments, row, allocate

IDS = [a["id"] for a in CONFIG["hamiltonian"]]


def search(inst, budget, base_row, seconds=480, seed0=5000):
    t0 = time.perf_counter()
    cache = {}

    def get(o, p, r):
        k = (o, tuple(p), r)
        if k not in cache:
            cache[k] = moments(inst, o, p, r)
        return cache[k]

    def cand(o, p, r, shots=None):
        m = get(o, p, r)
        sh = shots or allocate(m["group_variances"], m["cost_per_shot"], budget)
        return row(inst, budget, o, p, r, sh, m)

    def key(a):
        return (round(a["metrics"]["mse"], 15), a["order"], a["steps"], a["permutation"])

    best = base_row
    rng = np.random.default_rng(seed0)

    def climb(perm):
        cur = min((cand(o, perm, r) for o in (1, 2) for r in range(1, 13)), key=key)
        improved = True
        while improved and time.perf_counter() - t0 < seconds:
            improved = False
            p = cur["permutation"]
            # adjacent swaps + all insertions
            neigh = []
            for k in range(len(p) - 1):
                q = p.copy(); q[k:k+2] = q[k:k+2][::-1]; neigh.append(q)
            for i in range(len(p)):
                for j in range(len(p)):
                    if i != j:
                        q = p.copy(); q.insert(j, q.pop(i)); neigh.append(q)
            for q in neigh:
                c = min((cand(o, q, r) for o in (1, 2) for r in range(1, 13)), key=key)
                if key(c) < key(cur):
                    cur = c; improved = True
        return cur

    n = 0
    while time.perf_counter() - t0 < seconds:
        perm = rng.permutation(IDS).tolist()
        c = climb(perm)
        if key(c) < key(best):
            best = c
            print(f"  improved at start {n}: mse={best['metrics']['mse']:.6e} "
                  f"order={best['order']} steps={best['steps']} perm={best['permutation']}", flush=True)
        n += 1
    # shot allocation jitter around best circuit (integer neighbors)
    m = get(best["order"], best["permutation"], best["steps"])
    base_shots = best["group_shots"]
    for _ in range(4000):
        if time.perf_counter() - t0 > seconds + 60:
            break
        sh = base_shots.copy()
        for _k in range(int(rng.integers(1, 4))):
            i = int(rng.integers(0, 3)); j = int(rng.integers(0, 3))
            if i == j:
                continue
            # move cost-equivalent shots between groups
            ci, cj = m["cost_per_shot"][i], m["cost_per_shot"][j]
            delta = int(rng.integers(1, 8))
            if sh[i] - delta * cj >= 1:
                sh[i] -= delta * cj
                sh[j] += delta * ci
        if sum(a*b for a, b in zip(sh, m["cost_per_shot"])) <= budget:
            c = cand(best["order"], best["permutation"], best["steps"], sh)
            if key(c) < key(best):
                best = c
                print(f"  shot-jitter improved: mse={best['metrics']['mse']:.6e}", flush=True)
    return best, n, time.perf_counter() - t0


def main():
    base = {(r["instance_id"], r["budget"]): r
            for r in json.load(open("baseline.json", encoding="utf-8"))["runs"]}
    prev = {(r["instance_id"], r["budget"]): r
            for r in json.load(open("search_v1.json", encoding="utf-8"))["runs"]}
    targets = [("short-low", 12000), ("middle", 192000)]
    out = []
    for iid, b in targets:
        inst = next(i for i in CONFIG["instances"] if i["id"] == iid)
        start = prev[(iid, b)]
        print(f"== {iid} {b}: start mse={start['metrics']['mse']:.6e}", flush=True)
        best, n, dt = search(inst, b, start)
        gain = 1 - best["metrics"]["mse"] / base[(iid, b)]["metrics"]["mse"]
        print(f"== {iid} {b}: final mse={best['metrics']['mse']:.6e} gain={gain*100:.2f}% ({n} starts, {dt:.0f}s)", flush=True)
        out.append(best)
    json.dump(out, open("search_hard.json", "w"), indent=1)


if __name__ == "__main__":
    main()
