"""F05 synthetic case generator -- FIXED.

Bug in gen_synth.py: `embed` draws a fresh random bit permutation on every call,
so masks and decomp of the SAME primitive were placed at DIFFERENT bit
positions.  The resulting case is then not a GL image of any primitive pair,
which makes those cases unsolvable by construction and the benchmark useless.

Fix: draw ONE permutation per primitive and reuse it for both masks and decomp.
Also verify, before emitting, that the case really is reconstructible: the
transported decomp under the known maps must reproduce the calibration terms.
"""
import json, random, types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = (ROOT / 'submission.py').read_text(encoding='utf-8').split('def main()')[0]
M = types.ModuleType('sub')
exec(SRC, M.__dict__)
DATA, Ktab, LM = M.DATA, M.Ktab, M.LM


def rand_gl(n, rng):
    basis = LM(n)
    cols = []
    for i in range(n):
        for _ in range(500):
            v = rng.getrandbits(n)
            if v == 0:
                continue
            b2 = basis.copy()
            if b2.add(v, 1 << i):
                basis = b2
                cols.append(v)
                break
        else:
            return None
    return cols


def apply_gl(cols, mask):
    r = 0
    i = 0
    while mask:
        if mask & 1:
            r ^= cols[i]
        mask >>= 1
        i += 1
    return r


def gl_terms(cols, terms):
    out = {}
    for mask, c in terms:
        img = apply_gl(cols, mask)
        out[img] = (out.get(img, 0) + c) % 8
    return [[k, v] for k, v in sorted(out.items()) if v]


def perm_map(masks, n, rng):
    width = max(m.bit_length() for m in masks)
    pos = rng.sample(range(n), width)

    def f(mask):
        r = 0
        for i in range(mask.bit_length()):
            if mask >> i & 1:
                r |= 1 << pos[i]
        return r
    return f


def make_case(pid, p, q, n, seed, frag_gl=True):
    rng = random.Random(seed)
    P, Q = DATA[p], DATA[q]
    # ONE permutation per primitive, shared by masks AND decomp
    fp = perm_map(P['masks'] + P['decomp'], n, rng)
    fq = perm_map(Q['masks'] + Q['decomp'], n, rng)
    ep = [fp(x) for x in P['masks']]
    dp = [fp(x) for x in P['decomp']]
    eq = [fq(x) for x in Q['masks']]
    dq = [fq(x) for x in Q['decomp']]
    if frag_gl:
        colsQ = rand_gl(n, rng)
        if colsQ is None:
            return None
        eq = [apply_gl(colsQ, x) for x in eq]
        dq = [apply_gl(colsQ, x) for x in dq]
    colsG = rand_gl(n, rng)
    if colsG is None:
        return None
    terms_in = gl_terms(colsG, [[x, 1] for x in ep + eq])
    terms_cal = gl_terms(colsG, [[x, 1] for x in dp + dq])
    co = {}
    for mask, c in terms_in:
        co[mask] = (co.get(mask, 0) + c) % 8
    B = sum(1 for v in co.values() if v % 2)
    K = M.t_count(terms_cal)
    if not (B > K > 0):
        return None
    # sanity: decomp carries unit coefficients, so the archive decomposition is
    # only phase-equivalent up to a Clifford correction.  Require that the
    # correction exists and closes exactly -- otherwise the case is not a legal
    # instance of the task and would poison the benchmark.
    fixed = M.clifford_fix(n, terms_in, terms_cal)
    if fixed is None or M.coeffs(n, fixed) != M.coeffs(n, terms_in):
        return None
    return {'id': f'v{pid}', 'n': n, 'terms': terms_in, 'calibration_t_count': K,
            'meta': {'p': p, 'q': q, 'frag_gl': frag_gl, 'seed': seed, 'B': B}}


if __name__ == '__main__':
    pairs = [('gf_2pow4_mult_comp1', 'gf_2pow6_mult_comp1'),
             ('barenco_toff_4', 'csla_mux_3'),
             ('hamming_15_med_block1', 'rc_adder_6'),
             ('nc_toff_5', 'mod_mult_55'),
             ('gf_2pow5_mult_comp1', 'barenco_toff_5'),
             ('vbe_adder_3', 'nc_toff_4')]
    cases = []
    for i, (p, q) in enumerate(pairs):
        n = max(DATA[p]['n'], DATA[q]['n']) + 3
        for seed in range(3):
            c = make_case(i * 10 + seed, p, q, n, seed + 100 * i)
            if c:
                cases.append(c)
    json.dump({'version': '3.0.0', 'cases': cases},
              open(ROOT / 'synth_fixed.json', 'w'), separators=(',', ':'))
    print('generated', len(cases), 'valid cases')
    for c in cases:
        print(c['id'], c['meta']['p'][:14], '+', c['meta']['q'][:14],
              'n=', c['n'], 'B=', c['meta']['B'], 'K=', c['calibration_t_count'])