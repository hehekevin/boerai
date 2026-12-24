"""F05: two-stage SUBSET pair solver -- kills the isolated-point split wall.

Measured root cause
-------------------
`solve_pair_separate` pre-partitions the case's isolated masks into two fixed
groups BEFORE mapping, and only samples 31 of C(40,16) ~ 6.3e10 splits.  More
time does not help (120 s still None).  Random 16-subsets with init=lm also all
fail (60 tries / 101 s) because isolated images are NOT free: they must keep the
combined map injective on span(P)+span(Q).

Breakthrough (measured)
-----------------------
    find_map_subset(P['masks'], ALL_odd, n, deadline)  ->  LM in 0.0 s
`find_map_subset` allows |S| >= |P| and CHOOSES the images itself with MRV +
degree pruning + span-consistency propagation.  So we never pre-partition:

  stage 1: lmP = find_map_subset(P.masks, odd)          # picks its own images
  stage 2: rem = odd - images(lmP, P.masks)
           lmQ = find_map_subset(Q.masks, rem)          # |rem| == |Q| usually
  cand   = transport(P.decomp, lmP) + transport(Q.decomp, lmQ)
  verify : clifford_fix + coeffs equality (exact phase polynomial mod 8)

If stage 2 fails we retry stage 1 with a different seed / different primitive
ordering, and we also try mapping the LARGER primitive first.
"""
import json, sys, time, types, itertools, random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = (ROOT / 'outputs/submission.py').read_text(encoding='utf-8').split('def main()')[0]
M = types.ModuleType('sub')
exec(SRC, M.__dict__)

DATA, Ktab, LM = M.DATA, M.Ktab, M.LM


def _transport(lm, prim):
    out = []
    for m in prim['decomp']:
        v = lm.get(m)
        if v is None or v == 0:
            return None
        out.append([v, 1])
    return out


def _images(lm, masks):
    s = set()
    for m in masks:
        v = lm.get(m)
        if v is None:
            return None
        s.add(v)
    return s


def solve_pair_subset(case, deadline, tries=3):
    n = case['n']
    coef = {}
    for mask, c in case['terms']:
        coef[mask] = (coef.get(mask, 0) + c) % 8
    odd = sorted(m for m, c in coef.items() if c % 2)
    B = len(odd)
    K = case['calibration_t_count']
    sigS = M.sig_of(odd)
    names = list(DATA)

    cands = []
    for p, q in itertools.combinations_with_replacement(names, 2):
        P, Q = DATA[p], DATA[q]
        if P['n'] > n or Q['n'] > n:
            continue
        if len(P['masks']) + len(Q['masks']) < B:
            continue
        sigP, sigQ = M.sig_of(P['masks']), M.sig_of(Q['masks'])
        exact = sorted(sigP + sigQ, reverse=True) == sigS
        cands.append((0 if exact else 1, abs(Ktab[p] + Ktab[q] - K),
                      -(len(P['masks']) + len(Q['masks'])), p, q))
    cands.sort()

    for _, _, _, p, q in cands:
        if time.time() > deadline:
            break
        P, Q = DATA[p], DATA[q]
        # Map the STRUCTURALLY RICHER fragment first: its big XOR components
        # pin down most of the GL map, so MRV converges instantly.  A purely
        # isolated fragment (all sig==1) has no anchors and burns the budget.
        # NOTE: find_map_subset ignores `seed`, so retrying it is pointless --
        # one short attempt per ordering, then move on.
        def richness(X):
            sg = M.sig_of(X['masks'])
            return (sum(1 for s in sg if s > 1), max(sg) if sg else 0, len(X['masks']))
        orders = [(P, Q), (Q, P)]
        if richness(Q) > richness(P):
            orders.reverse()
        for A, Bp in orders:
            if time.time() > deadline:
                break
            dl1 = min(deadline, time.time() + 3.0)
            lmA = M.find_map_subset(A['masks'], odd, n, dl1)
            if not isinstance(lmA, LM):
                continue
            imgA = _images(lmA, A['masks'])
            if imgA is None:
                continue
            rem = sorted(set(odd) - imgA)
            if len(rem) < len(Bp['masks']):
                continue
            dl2 = min(deadline, time.time() + 3.0)
            lmB = M.find_map_subset(Bp['masks'], rem, n, dl2)
            if not isinstance(lmB, LM):
                continue
            ca = _transport(lmA, A)
            cb = _transport(lmB, Bp)
            if ca is None or cb is None:
                continue
            out = M.clifford_fix(n, case['terms'], ca + cb)
            if out is not None and M.coeffs(n, out) == M.coeffs(n, case['terms']):
                return out
    return None


def solve_case_v7(case, deadline):
    out = M.solve_single(case, deadline)
    if out is not None:
        return out
    total = max(1.0, deadline - time.time())
    if time.time() < deadline:
        out = solve_pair_subset(case, time.time() + total * 0.45)
        if out is not None:
            return out
    if time.time() < deadline:
        out = M.solve_pair_separate(case, time.time() + total * 0.15)
        if out is not None:
            return out
    if time.time() < deadline:
        out = M.solve_pair_fragment(case, time.time() + total * 0.15)
        if out is not None:
            return out
    if time.time() < deadline:
        out = M.solve_pair_coset(case, time.time() + total * 0.15)
        if out is not None:
            return out
    if time.time() < deadline:
        out = M.solve_pair_shifted(case, deadline)
        if out is not None:
            return out
    return M.subspace_fallback(case)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--inputs', default='synth_inputs.json')
    ap.add_argument('--per', type=float, default=25.0)
    ap.add_argument('--only', default=None)
    ap.add_argument('--tries', type=int, default=3)
    ap.add_argument('--out', default=None)
    a = ap.parse_args()
    d = json.load(open(ROOT / a.inputs, encoding='utf-8'))
    cases = d['cases']
    if a.only:
        keep = set(a.only.split(','))
        cases = [c for c in cases if c['id'] in keep]
    tot = 0.0
    t0 = time.time()
    answers = []
    for c in cases:
        st = time.time()
        out = solve_case_v7(c, time.time() + a.per)
        R = sum(1 for _, v in out if v % 2)
        B, K = len(c['terms']), c['calibration_t_count']
        ok = M.coeffs(c['n'], out) == M.coeffs(c['n'], c['terms'])
        I = min(1, max(0, (B - R) / (B - K)))
        E = min(1, max(0, (K - R) / max(.25 * K, 1)))
        sc = 20 + 30 * I + 50 * E if ok else 0
        tot += sc
        answers.append({'id': c['id'], 'terms': out})
        print(f"{c['id']} eq={ok} K={K} R={R} score={sc:.2f} t={time.time()-st:.1f}s",
              flush=True)
    print(f'MEAN {tot/len(cases):.4f}  wall={time.time()-t0:.0f}s', flush=True)
    if a.out:
        json.dump({'version': '3.0.0', 'cases': answers},
                  open(ROOT / a.out, 'w', encoding='utf-8'), separators=(',', ':'))


if __name__ == '__main__':
    main()