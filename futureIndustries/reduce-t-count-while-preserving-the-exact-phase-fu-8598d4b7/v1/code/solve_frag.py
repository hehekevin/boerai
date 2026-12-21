"""Fragment-aware F05 solver.

Case = G_global( fragmentA + G_frag(fragmentB shifted) ), fragments are known
primitives. XOR-graph components are GL-invariant, so component size multiset
identifies the fragment partition. Recover a linear map per fragment onto its
case component union, apply archive decompositions, Clifford-fix, verify.
"""
import json, glob, time, itertools, sys, random
from collections import Counter, defaultdict
import numpy as np
import solve_unified as U

def comp_signature(S):
    g=U.xor_graph(S); cs=U.components(g,S)
    return sorted(map(len,cs),reverse=True), cs

def partition_components(cs, sizes_target):
    """Group case components into fragments whose size multisets match targets."""
    # simple backtracking assignment of components to fragment bins
    pass

def solve_fragment_case(case, prims, dec, deadline, verbose=True):
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd); K=case['calibration_t_count']
    oddset=set(odd)
    sigS,csS=comp_signature(odd)
    bigS=[c for c in csS if len(c)>1]
    isoS=[c[0] for c in csS if len(c)==1]
    names=list(prims)
    # candidate fragment pairs: K sum == K, B sum >= B (overlap reduces B)
    for p,q in itertools.combinations_with_replacement(names,2):
        if U.Ktab[p]+U.Ktab[q]!=K: continue
        P,Q=prims[p],prims[q]
        sigP,_=comp_signature(P['odd'])
        sigQ,_=comp_signature(Q['odd'])
        # merged signature if fragments don't interact: multiset union
        merged=sorted(sigP+sigQ,reverse=True)
        # also allow interaction: big comps merge. Try exact non-interacting first.
        if merged!=sigS:
            continue
        if verbose: print(f"  candidate {p}+{q} sig match",flush=True)
        # partition case components by size multiset of each fragment
        # assign big comps: match sizes
        def assign_comps(sigF, big_avail, iso_count):
            # choose comps from big_avail matching sigF big sizes, plus iso_count isolated
            need_big=[s for s in sigF if s>1]
            need_iso=sum(1 for s in sigF if s==1)
            if need_iso>len(isoS): return None
            # backtracking over big comp choices
            def rec(i,avail,chosen):
                if i==len(need_big):
                    return chosen
                sz=need_big[i]
                for j,c in enumerate(avail):
                    if len(c)==sz:
                        r=rec(i+1,avail[:j]+avail[j+1:],chosen+[c])
                        if r is not None: return r
                return None
            return rec(0,big_avail,[])
        # try both orders (p gets which comps)
        for (A,Bp,an,bn,sigA,sigB) in [(P,Q,p,q,sigP,sigQ),(Q,P,q,p,sigQ,sigP)]:
            bigA=assign_comps(sigA,bigS,0)
            if bigA is None: continue
            usedA=set(id(c) for c in bigA)
            bigB=[c for c in bigS if id(c) not in usedA]
            # check bigB sizes match sigB big sizes
            if sorted(map(len,bigB),reverse=True)!=[s for s in sigB if s>1]: continue
            isoA_count=sum(1 for s in sigA if s==1)
            isoB_count=sum(1 for s in sigB if s==1)
            if isoA_count+isoB_count!=len(isoS): continue
            # map fragment A onto bigA + first isoA_count isolated
            for iso_split in itertools.combinations(range(len(isoS)),isoA_count):
                if time.time()>deadline: return None,None
                isoA=[isoS[i] for i in iso_split]
                isoB=[isoS[i] for i in range(len(isoS)) if i not in set(iso_split)]
                SA=sorted([m for c in bigA for m in c]+isoA)
                SB=sorted([m for c in bigB for m in c]+isoB)
                if len(SA)!=A['B'] or len(SB)!=Bp['B']: continue
                lmA=U.find_map(A['odd'],SA,n,min(deadline,time.time()+20))
                if not isinstance(lmA,U.LM): continue
                lmB=U.find_map(Bp['odd'],SB,n,min(deadline,time.time()+20))
                if not isinstance(lmB,U.LM): continue
                cand=[[lmA.get(m),1] for m in dec[an]]+[[lmB.get(m),1] for m in dec[bn]]
                if any(m is None or m==0 for m,_ in cand): continue
                out=U.clifford_fix(n,case['terms'],cand)
                if out is not None and U.coeffs(n,out)==U.coeffs(n,case['terms']):
                    return ('frag',an,bn),out
    return None,None

def main():
    prims=U.load_prims(); dec=U.load_decomps()
    dev=json.load(open('dev_inputs.json'))
    targets=sys.argv[1:] or [c['id'] for c in dev['cases']]
    for case in dev['cases']:
        if case['id'] not in targets: continue
        t0=time.time()
        info,out=solve_fragment_case(case,prims,dec,time.time()+150)
        if out is None:
            print(f"{case['id']}: FAILED ({time.time()-t0:.1f}s)",flush=True)
            continue
        B=U.t_count(case['terms']); K=case['calibration_t_count']; R=U.t_count(out)
        I=min(1,max(0,(B-R)/(B-K))); E=min(1,max(0,(K-R)/max(.25*K,1)))
        score=20+30*I+50*E
        print(f"{case['id']}: {info} B={B} K={K} R={R} score={score:.1f} ({time.time()-t0:.1f}s)",flush=True)
        json.dump(out,open(f"out_{case['id']}.json",'w'))

if __name__=='__main__':
    main()