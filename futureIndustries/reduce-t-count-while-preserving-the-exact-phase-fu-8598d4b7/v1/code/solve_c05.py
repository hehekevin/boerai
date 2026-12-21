"""c05 dedicated solver: merged big component (203 = gf6 138 + gf4 64 + 1 iso).

Hypothesis: case = G_global(gf6_odd ∪ shift(gf4_odd)), one global GL map G,
fragments overlap in span but odd sets disjoint (B=218=150+68).
The +1 in big comp: one primitive iso gained cross edges.

Strategy: enumerate G via gf6 big-comp embedding into case big (203),
using MRV with subset constraint; then require gf4 (shifted) image = remainder.
"""
import json, time, random, sys, itertools
from collections import defaultdict
import solve_unified as U
from solve_subset import find_map_subset

def main():
    prims=U.load_prims(); dec=U.load_decomps()
    dev=json.load(open('dev_inputs.json'))
    case=[c for c in dev['cases'] if c['id']=='c05'][0]
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2); oddset=set(odd)
    g4=prims['gf_2pow4_mult_comp1']; g6=prims['gf_2pow6_mult_comp1']
    csS=U.components(U.xor_graph(odd),odd)
    big=[c for c in csS if len(c)>1][0]
    iso=sorted(c[0] for c in csS if len(c)==1)
    g6b=[c for c in U.components(U.xor_graph(g6['odd']),g6['odd']) if len(c)>1][0]
    g6i=sorted(c[0] for c in U.components(U.xor_graph(g6['odd']),g6['odd']) if len(c)==1)
    g4b=[c for c in U.components(U.xor_graph(g4['odd']),g4['odd']) if len(c)>1][0]
    g4i=sorted(c[0] for c in U.components(U.xor_graph(g4['odd']),g4['odd']) if len(c)==1)
    t0=time.time()
    # G(g6b) must be a 138-subset of big (203). G(g6i): 12 iso -> case iso or big.
    # case iso = 15; g4 iso = 4 -> 12+4=16 = 15+1 merged. So one of g6i/g4i lands in big.
    # Try: G(g6_odd) subset of odd with g6b -> big only.
    # extra_check: remainder (68) must equal G(shift(g4_odd)) for some shift.
    def make_check(ga):
        P4=[m<<ga for m in g4['odd']]
        def check(lm):
            img6=set(lm.get(m) for m in g6['odd'])
            if None in img6: return False
            rem=oddset-img6
            if len(rem)!=68: return False
            img4=set(lm.get(m) for m in P4)
            return None not in img4 and img4==rem
        return check
    # Two-stage: first embed g6b (138) into big (203) subset; g6i images free in odd.
    # Then extend to full g6_odd; check gf4 shift fits remainder.
    bigset=set(big)
    def check6(lm):
        # all g6b images in big; g6i images anywhere in odd
        for a in g6b:
            v=lm.get(a)
            if v is None or v not in bigset: return False
        return True
    for seed in range(200):
        if time.time()-t0>280: break
        lm=find_map_subset(g6b,big,n,min(t0+280,time.time()+10),seed=seed,extra_check=check6)
        if not isinstance(lm,U.LM): continue
        # extend: g6i (12) -> odd \ img6b, must keep xor structure (all in span already?)
        # g6i all in span(g6b) per earlier analysis -> images determined!
        det=[lm.get(a) for a in g6i]
        if any(v is None for v in det):
            print('g6i not determined?!',flush=True); continue
        img6=set(lm.get(m) for m in g6['odd'])
        if None in img6 or len(img6)!=150 or not img6<=oddset: continue
        rem=oddset-img6
        if len(rem)!=68: continue
        for ga in range(7):
            P4=[m<<ga for m in g4['odd']]
            img4=set(lm.get(m) for m in P4)
            if None in img4 or img4!=rem: continue
            cand=[[lm.get(m),1] for m in dec['gf_2pow6_mult_comp1']]+[[lm.get(m<<ga),1] for m in dec['gf_2pow4_mult_comp1']]
            if any(x is None or x==0 for x,_ in cand): continue
            out=U.clifford_fix(n,case['terms'],cand)
            if out is not None and U.coeffs(n,out)==U.coeffs(n,case['terms']):
                R=U.t_count(out)
                print(f'SOLVED c05 ga={ga} seed={seed} R={R} {time.time()-t0:.1f}s',flush=True)
                json.dump(out,open('out_c05.json','w'))
                json.dump({'piv':lm.piv,'pimg':lm.pimg,'ga':ga},open('c05_map.json','w'))
                return
        if seed%20==0: print(f'seed {seed}: g6 embedded, no gf4 fit ({time.time()-t0:.1f}s)',flush=True)
    print('FAILED',f'{time.time()-t0:.1f}s')

if __name__=='__main__':
    main()
