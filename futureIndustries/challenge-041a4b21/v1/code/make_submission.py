"""Assemble the five F06 submission artifacts from searched decisions.

Recomputes every metric with the public model; builds the three ablations per
point; verifies no point regresses against the frozen baseline.
"""
import json
import time
import numpy as np
from model import CONFIG, moments, row, allocate

IDS = [a["id"] for a in CONFIG["hamiltonian"]]


def load_runs():
    base = {(r["instance_id"], r["budget"]): r
            for r in json.load(open("baseline.json", encoding="utf-8"))["runs"]}
    best = {(r["instance_id"], r["budget"]): r
            for r in json.load(open("search_v1.json", encoding="utf-8"))["runs"]}
    for r in json.load(open("search_hard.json", encoding="utf-8")):
        best[(r["instance_id"], r["budget"])] = r
    return base, best


def rebuild(inst, budget, dec):
    """Recompute metrics for a decision (order/perm/steps/shots)."""
    return row(inst, budget, dec["order"], dec["permutation"], dec["steps"],
               dec["group_shots"])


def ablations(inst, budget, main):
    m_main = moments(inst, main["order"], main["permutation"], main["steps"])
    # fixed_equal: canonical order-1 4-step, strictly equal shots
    fe = row(inst, budget, 1, IDS, 4,
             allocate(moments(inst, 1, IDS, 4)["group_variances"],
                      moments(inst, 1, IDS, 4)["cost_per_shot"], budget, equal=True))
    # measurement_only: same fixed decomposition, freely allocated shots
    m_fe = moments(inst, 1, IDS, 4)
    mo = row(inst, budget, 1, IDS, 4,
             allocate(m_fe["group_variances"], m_fe["cost_per_shot"], budget))
    # formula_only: main candidate decomposition, strictly equal shots
    fo = row(inst, budget, main["order"], main["permutation"], main["steps"],
             allocate(m_main["group_variances"], m_main["cost_per_shot"], budget,
                      equal=True))
    return {"instance_id": inst["id"], "budget": budget,
            "fixed_equal": fe, "measurement_only": mo, "formula_only": fo}


def main():
    t0 = time.perf_counter()
    c0 = time.process_time()
    base, best = load_runs()
    runs, abls, details = [], [], []
    for inst in CONFIG["instances"]:
        for b in CONFIG["budgets"]:
            k = (inst["id"], b)
            r = rebuild(inst, b, best[k])
            # no-regression guard: fall back to baseline decision if worse
            if r["metrics"]["mse"] > base[k]["metrics"]["mse"] + 1e-12:
                r = rebuild(inst, b, base[k])
            gain = max(0.0, 1 - r["metrics"]["mse"] / base[k]["metrics"]["mse"])
            if abs(r["metrics"]["mse"] - base[k]["metrics"]["mse"]) <= 1e-12:
                gain = 0.0
            runs.append(r)
            abls.append(ablations(inst, b, r))
            details.append((k, gain))
            print(f"{k[0]:14s} {k[1]:7d} gain={gain*100:6.2f}%")
    raw = float(np.mean([g for _, g in details]))
    print(f"raw_mean_relative_reduction={raw:.4f} -> score {100*min(1,raw/0.2):.1f}")
    sub = {"schema_version": "trotter-submission-v1", "runs": runs, "ablations": abls}
    import os
    os.makedirs("outputs", exist_ok=True)
    with open("outputs/submission.json", "w", encoding="utf-8") as f:
        json.dump(sub, f, ensure_ascii=False, allow_nan=False)
    # copy baseline artifact
    bl = json.load(open("baseline.json", encoding="utf-8"))
    with open("outputs/baseline.json", "w", encoding="utf-8") as f:
        json.dump({"schema_version": bl["schema_version"], "runs": bl["runs"]},
                  f, ensure_ascii=False, allow_nan=False)
    elapsed = time.perf_counter() - t0
    cpu = time.process_time() - c0
    json.dump({"elapsed": elapsed, "cpu": cpu, "raw_mean": raw},
              open("assembly_timing.json", "w"))
    print(f"assembly: wall={elapsed:.2f}s cpu={cpu:.2f}s")


if __name__ == "__main__":
    main()
