"""Generate synthetic F05 cases mimicking official: two primitives on shared
register, one fragment gets internal GL transform, then global GL transform.
Merge terms mod 8, recompute B and K from transformed calibration."""
import json, random, sys, itertools
import numpy as np

src = open('outputs/submission.py').read().split('def main()')[0]
import types
m = types.ModuleType('sub'); exec(src, m.__dict__)
DATA, Ktab = m.DATA, m.Ktab
LM = m.LM

def rand_gl(n, rng):
    """Random invertible n x n GF(2) matrix as list of column images."""
    while True:
        cols = []
        basis = LM(n)
        ok = True
        for i in range(n):
            for _ in range(200):
                v = rng.getrandbits(n)
                if v == 0: continue
                if basis.copy().add(v, 1 << i) is not False:
                    b2 = basis.copy()
                    if b2.add(v, 1 << i):
                        basis = b2; cols.append(v); break
            else:
                ok = False; break
        if ok and len(cols) == n:
            return cols

def apply_gl(cols, mask, n):
    """Image of mask under GL map defined by column images (bit i -> cols[i])."""
    r = 0
    for i in range(n):
        if mask >> i & 1:
            r ^= cols[i]
    return r

def apply_gl_terms(cols, terms, n):
    out = {}
    for mask, c in terms:
        img = apply_gl(cols, mask, n)
        out[img] = (out.get(img, 0) + c) % 8
    return [[k, v] for k, v in sorted(out.items()) if v]

def embed(masks, n, offset, rng):
    """Place primitive masks into n-bit register at random bit positions."""
    perm = rng.sample(range(n), max(m.bit_length() for m in masks))
    out = []
    for mask in masks:
        r = 0
        for i in range(mask.bit_length()):
            if mask >> i & 1:
                r |= 1 << perm[i]
        out.append(r)
    return out

def make_case(pid, p, q, n, seed, frag_gl=True):
    rng = random.Random(seed)
    P, Q = DATA[p], DATA[q]
    # embed both into n bits with random position maps
    ep = embed(P['masks'], n, 0, rng)
    eq = embed(Q['masks'], n, 0, rng)
    dp = embed(P['decomp'], n, 0, rng)
    dq = embed(Q['decomp'], n, 0, rng)
    # internal GL on fragment Q (within its support span)
    if frag_gl:
        # GL on full n bits but acting only on Q's embedded support
        colsQ = rand_gl(n, rng)
        eq2 = [apply_gl(colsQ, x, n) for x in eq]
        dq2 = [apply_gl(colsQ, x, n) for x in dq]
    else:
        eq2, dq2 = eq, dq
    # global GL
    colsG = rand_gl(n, rng)
    terms_in = apply_gl_terms(colsG, [[x,1] for x in ep] + [[x,1] for x in eq2], n)
    terms_cal = apply_gl_terms(colsG, [[x,1] for x in dp] + [[x,1] for x in dq2], n)
    co = {}
    for mask, c in terms_in: co[mask] = (co.get(mask,0)+c)%8
    B = sum(1 for v in co.values() if v%2)
    K = m.t_count(terms_cal)
    if not (B > K > 0): return None
    return {'id': f's{pid}', 'n': n, 'terms': terms_in, 'calibration_t_count': K,
            'meta': {'p': p, 'q': q, 'frag_gl': frag_gl, 'seed': seed}}

if __name__ == '__main__':
    pairs = [('gf_2pow4_mult_comp1','gf_2pow6_mult_comp1'),
             ('barenco_toff_4','csla_mux_3'),
             ('hamming_15_med_block1','rc_adder_6'),
             ('nc_toff_5','mod_mult_55'),
             ('gf_2pow5_mult_comp1','barenco_toff_5'),
             ('vbe_adder_3','nc_toff_4')]
    cases = []
    for i,(p,q) in enumerate(pairs):
        n = max(DATA[p]['n'], DATA[q]['n']) + 3
        for seed in range(3):
            c = make_case(i*10+seed, p, q, n, seed+100*i)
            if c: cases.append(c)
    json.dump({'version':'3.0.0','cases':cases}, open('synth_inputs.json','w'))
    print('generated', len(cases), 'cases')
    for c in cases:
        co={}
        for mask,v in c['terms']: co[mask]=(co.get(mask,0)+v)%8
        B=sum(1 for v in co.values() if v%2)
        print(c['id'], c['meta']['p'][:12],'+',c['meta']['q'][:12], 'n=',c['n'],'B=',B,'K=',c['calibration_t_count'])
