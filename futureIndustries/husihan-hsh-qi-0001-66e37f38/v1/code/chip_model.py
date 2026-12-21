"""F01 whole-chip frequency-collision yield model (local reconstruction).

Builds the 32x32 open-boundary chip from a 4x4 periodic unit cell, enumerates
all 17 far-detuned CR collision processes per directed edge with spectator
neighbors, and evaluates chip failure under i.i.d. Gaussian fabrication noise.

Window convention: collision iff lower < projection < upper (strict), missing
bounds are +/-inf. Projection = sum(coeff * [f_c, f_t, f_s]) + constant.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
MODEL = json.loads((ROOT / "model.json").read_text(encoding="utf-8"))
PROCESSES = MODEL["processes"]
CONTROL = set(MODEL["control_nodes"])  # 1-based cell ids
CELL = 4
CHIP = 32


def cell_id(x, y):
    return 1 + (x % CELL) + CELL * (y % CELL)


def build_windows():
    """Return (idx, coef, lo, hi, const) arrays for every physical window.

    idx: (W,3) physical node indices (spectator repeated when absent)
    coef: (W,3) float coefficients on (f_c, f_t, f_s)
    """
    # physical neighbors on open 32x32 grid
    def neighbors(n):
        x, y = n % CHIP, n // CHIP
        out = []
        if x > 0: out.append(n - 1)
        if x < CHIP - 1: out.append(n + 1)
        if y > 0: out.append(n - CHIP)
        if y < CHIP - 1: out.append(n + CHIP)
        return out

    nbr = [neighbors(n) for n in range(CHIP * CHIP)]
    idx_l, coef_l, lo_l, hi_l, const_l = [], [], [], [], []
    n_edges = 0
    for cy in range(CHIP):
        for cx in range(CHIP):
            c = cx + CHIP * cy
            if cell_id(cx, cy) not in CONTROL:
                continue
            for t in nbr[c]:
                n_edges += 1
                tx, ty = t % CHIP, t // CHIP
                for p in PROCESSES:
                    a, b, cc = p["coefficients"]
                    lo = -np.inf if p["lower_mhz"] is None else p["lower_mhz"]
                    hi = np.inf if p["upper_mhz"] is None else p["upper_mhz"]
                    if p["topology"] == "t-c-s":
                        # spectator: other neighbors of control
                        specs = [s for s in nbr[c] if s != t]
                    else:  # c-t-s: other neighbors of target
                        specs = [s for s in nbr[t] if s != c]
                    if cc == 0:
                        specs = [t]  # dummy, coefficient zero
                    for s in specs:
                        idx_l.append((c, t, s))
                        coef_l.append((a, b, cc))
                        lo_l.append(lo); hi_l.append(hi)
                        const_l.append(p["constant_mhz"])
    return (np.array(idx_l, dtype=np.int32), np.array(coef_l, dtype=np.float64),
            np.array(lo_l), np.array(hi_l), np.array(const_l), n_edges)


def nominal_projections(freqs16, windows):
    idx, coef, lo, hi, const, _ = windows
    f = np.asarray(freqs16, float)
    phys = f[np.array([[cell_id(n % CHIP, n // CHIP) - 1 for n in range(CHIP * CHIP)]])]
    vals = (coef * phys[0][idx]).sum(axis=1) + const
    return vals


def chip_yield(freqs16, sigma, windows, Z, chunk=20000):
    """Fraction of collision-free chips for noise draws Z (S,1024)."""
    idx, coef, lo, hi, const, _ = windows
    f = np.asarray(freqs16, float)
    cell_of = np.array([cell_id(n % CHIP, n // CHIP) - 1 for n in range(CHIP * CHIP)])
    nom = f[cell_of]                       # (1024,)
    vals_nom = (coef * nom[idx]).sum(axis=1) + const   # (W,)
    S = Z.shape[0]
    ok = 0
    # precompute per-window node coefficient rows for speed
    for st in range(0, S, chunk):
        zz = Z[st:st + chunk]              # (s,1024)
        F = nom[None, :] + sigma * zz      # (s,1024)
        # projections: (s,W)
        proj = (F[:, idx[:, 0]] * coef[:, 0]
                + F[:, idx[:, 1]] * coef[:, 1]
                + F[:, idx[:, 2]] * coef[:, 2] + const)
        hit = ((proj > lo) & (proj < hi)).any(axis=1)
        ok += int((~hit).sum())
    return ok / S


if __name__ == "__main__":
    w = build_windows()
    idx, coef, lo, hi, const, n_edges = w
    print("directed edges:", n_edges, "(expect 1984)")
    print("windows:", len(idx), "(expect 55129)")
    freqs = MODEL["frequencies_node_1_to_16_mhz"]
    vals = nominal_projections(freqs, w)
    hit = (vals > lo) & (vals < hi)
    print("published layout nominal collisions:", int(hit.sum()))
    # detuning constraint check on the periodic cell
    bad = 0
    for y in range(CELL):
        for x in range(CELL):
            cid = cell_id(x, y)
            if cid not in CONTROL:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                tid = cell_id(x + dx, y + dy)
                d = freqs[cid - 1] - freqs[tid - 1]
                if not (-1050 <= d <= -350):
                    bad += 1
    print("cell detuning violations (published layout):", bad)
