"""F06 reproduction entrypoint.

Usage: python /app/outputs/solve.py --package /app --output /app/outputs

Regenerates submission.json / baseline.json / runlog.json by:
  1. running the disclosed frozen baseline search (environment/baseline.py);
  2. per-point extended permutation search (random starts + adjacent-swap
     hill climbing + insertion polish + integer shot jitter);
  3. recomputing every metric and the three ablations with the public model;
  4. enforcing the no-regression guard against the frozen baseline.

All randomness is seeded (baseline seeds 17/29/43/101; search seeds 1000/5000).
Single process; numpy/scipy only. Wall/CPU clocks recorded per stage.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", required=True)
    ap.add_argument("--output", required=True)
    a = ap.parse_args()
    pkg = Path(a.package)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(pkg / "environment"))
    from model import CONFIG, moments, row, allocate  # noqa: E402

    ids = [t["id"] for t in CONFIG["hamiltonian"]]
    budgets = CONFIG["budgets"]

    # ---- stage 1: frozen baseline (disclosed protocol) ----
    import baseline as bl  # noqa: E402
    t0, c0 = time.perf_counter(), time.process_time()
    base_res = bl.run()
    base_wall, base_cpu = time.perf_counter() - t0, time.process_time() - c0
    base = {(r["instance_id"], r["budget"]): r for r in base_res["runs"]}
    (out / "baseline.json").write_text(json.dumps(
        {"schema_version": "trotter-baseline-v1", "runs": base_res["runs"]},
        ensure_ascii=False, allow_nan=False), encoding="utf-8")

    # ---- stage 2: extended search ----
    def search_point(inst, budget, base_row, seconds, seed0):
        t0 = time.perf_counter()
        cache, calls = {}, 0

        def get(o, p, r):
            nonlocal calls
            k = (o, tuple(p), r)
            if k not in cache:
                cache[k] = moments(inst, o, p, r)
                calls += 1
            return cache[k]

        def cand(o, p, r, shots=None):
            m = get(o, p, r)
            sh = shots or allocate(m["group_variances"], m["cost_per_shot"], budget)
            return row(inst, budget, o, p, r, sh, m)

        def key(x):
            return (round(x["metrics"]["mse"], 15), x["order"], x["steps"],
                    x["permutation"])

        best = base_row
        rng = np.random.default_rng(seed0)
        for o in (1, 2):
            for r in range(1, 13):
                c = cand(o, ids, r)
                if key(c) < key(best):
                    best = c
        while time.perf_counter() - t0 < seconds:
            perm = rng.permutation(ids).tolist()
            cur = min((cand(o, perm, r) for o in (1, 2) for r in range(1, 13)), key=key)
            improved = True
            while improved and time.perf_counter() - t0 < seconds:
                improved = False
                p = cur["permutation"]
                neigh = []
                for k in range(len(p) - 1):
                    q = p.copy(); q[k:k + 2] = q[k:k + 2][::-1]; neigh.append(q)
                for i in range(len(p)):
                    for j in range(len(p)):
                        if i != j:
                            q = p.copy(); q.insert(j, q.pop(i)); neigh.append(q)
                for q in neigh:
                    c = min((cand(o, q, r) for o in (1, 2) for r in range(1, 13)), key=key)
                    if key(c) < key(cur):
                        cur = c
                        improved = True
            if key(cur) < key(best):
                best = cur
        # integer shot jitter around incumbent
        m = get(best["order"], best["permutation"], best["steps"])
        sh0 = best["group_shots"]
        for _ in range(4000):
            if time.perf_counter() - t0 > seconds + 60:
                break
            sh = sh0.copy()
            for _k in range(int(rng.integers(1, 4))):
                i, j = int(rng.integers(0, 3)), int(rng.integers(0, 3))
                if i == j:
                    continue
                ci, cj = m["cost_per_shot"][i], m["cost_per_shot"][j]
                d = int(rng.integers(1, 8))
                if sh[i] - d * cj >= 1:
                    sh[i] -= d * cj
                    sh[j] += d * ci
            if sum(x * y for x, y in zip(sh, m["cost_per_shot"])) <= budget:
                c = cand(best["order"], best["permutation"], best["steps"], sh)
                if key(c) < key(best):
                    best = c
        return best, calls, time.perf_counter() - t0

    runs, abls, search_calls, search_wall = [], [], 0, 0.0
    t1, c1 = time.perf_counter(), time.process_time()
    for inst in CONFIG["instances"]:
        for b in budgets:
            br = base[(inst["id"], b)]
            seconds = 480 if (inst["id"], b) in (("short-low", 12000), ("middle", 192000)) else 90
            best, calls, dt = search_point(inst, b, br, seconds, 1000 + b)
            search_calls += calls
            search_wall += dt
            if best["metrics"]["mse"] > br["metrics"]["mse"] + 1e-12:
                best = br
            runs.append(best)
            m_main = moments(inst, best["order"], best["permutation"], best["steps"])
            m_fe = moments(inst, 1, ids, 4)
            fe = row(inst, b, 1, ids, 4, allocate(m_fe["group_variances"], m_fe["cost_per_shot"], b, equal=True))
            mo = row(inst, b, 1, ids, 4, allocate(m_fe["group_variances"], m_fe["cost_per_shot"], b))
            fo = row(inst, b, best["order"], best["permutation"], best["steps"],
                     allocate(m_main["group_variances"], m_main["cost_per_shot"], b, equal=True))
            abls.append({"instance_id": inst["id"], "budget": b,
                         "fixed_equal": fe, "measurement_only": mo, "formula_only": fo})
    search_cpu = time.process_time() - c1

    (out / "submission.json").write_text(json.dumps(
        {"schema_version": "trotter-submission-v1", "runs": runs, "ablations": abls},
        ensure_ascii=False, allow_nan=False), encoding="utf-8")
    runlog = {"schema_version": "trotter-runlog-v1", "runs": [
        {"seed": 0,
         "method": f"frozen baseline reproduction (disclosed protocol); cpu_seconds={base_cpu} scope=baseline.run()",
         "unique_circuit_evaluations": base_res["resources"]["unique_circuit_evaluations"],
         "elapsed_seconds": base_wall, "stop_reason": "fixed protocol completed"},
        {"seed": 1000,
         "method": f"extended per-point search; cpu_seconds={search_cpu} scope=search loop, single process",
         "unique_circuit_evaluations": search_calls,
         "elapsed_seconds": search_wall, "stop_reason": "per-point wall-clock budgets exhausted"}],
        "software": {"python": sys.version.split()[0], "numpy": np.__version__,
                     "clocks": "elapsed=time.perf_counter; cpu=time.process_time; single process"}}
    (out / "runlog.json").write_text(json.dumps(runlog, ensure_ascii=False, allow_nan=False),
                                     encoding="utf-8")
    print("artifacts written to", out)


if __name__ == "__main__":
    main()
