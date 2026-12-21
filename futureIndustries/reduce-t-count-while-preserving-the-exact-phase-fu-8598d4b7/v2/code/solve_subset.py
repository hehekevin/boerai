"""Subset-embedding GF(2) linear map solver for merged-fragment cases (c05).

Find injective linear G with G(P) subset of S (|S| > |P|), preserving XOR
structure one-way: p^q in P => G(p)^G(q) in S. Uses MRV over a GF(2) basis
of span(P) drawn from P, with forward checking on determined P images.
"""
import json, time, random, sys
from collections import defaultdict
import solve_unified as U

def find_map_subset(P, S, n, deadline, seed=0, init=None, extra_check=None):
    P=sorted(P); S=sorted(S)
    if len(P)>len(S): return None
    Sset=set(S); Pset=set(P)
    # row-echelon basis from P
    piv=[0]*n; pivrep=[0]*n; pividx={}; vec=[]
    for p in P:
        v=p; combo=0
        for i in range(n-1,-1,-1):
            if not (v>>i)&1: continue
            if piv[i]: v^=piv[i]; combo^=pivrep[i]
            else:
                idx=len(vec); vec.append(p)
                piv[i]=v; pividx[i]=idx; pivrep[i]=combo|(1<<idx)
                v=0; break
    r=len(vec)
    reps=[]
    for p in P:
        v=p; combo=0
        for i in range(n-1,-1,-1):
            if not (v>>i)&1: continue
            v^=piv[i]; combo^=pivrep[i]
        reps.append(combo)
    pindex={p:i for i,p in enumerate(P)}
    basis_pidx=[pindex[v] for v in vec]
    degP={p:sum(1 for q in P if q!=p and (p^q) in Pset) for p in P}
    degS={s:sum(1 for t in S if t!=s and (s^t) in Sset) for s in S}
    S_sorted=sorted(S,key=lambda s:-degS[s])
    order=sorted(range(r),key=lambda i:-degP[vec[i]])
    img=[-1]*r; pimg=[None]*len(P); used=set()
    nodes=0
    def assign(bi,s):
        trail=[]
        img[bi]=s; used.add(s); trail.append(('b',bi,s))
        bpi=basis_pidx[bi]
        if pimg[bpi] is None:
            pimg[bpi]=s; trail.append(('p',bpi,s))
        cm=0
        for i in range(r):
            if img[i]!=-1: cm|=1<<i
        queue=[idx for idx in range(len(P)) if pimg[idx] is None and reps[idx]&~cm==0]
        for idx in queue:
            rp=reps[idx]; v=0; mm=rp
            while mm:
                b=mm&-mm; mm^=b
                v^=img[b.bit_length()-1]
            if v not in Sset or v in used:
                undo(trail); return None
            pimg[idx]=v; used.add(v); trail.append(('p',idx,v))
        return trail
    def undo(trail):
        for kind,idx,v in reversed(trail):
            if kind=='b': img[idx]=-1
            else: pimg[idx]=None
            used.discard(v)
    def dfs(k):
        nonlocal nodes
        nodes+=1
        if nodes%2000==0 and time.time()>deadline: raise TimeoutError
        if k==r:
            if not all(pi is not None for pi in pimg): return False
            if extra_check is not None:
                lm=U.LM(n)
                for i in range(r): lm.add(vec[i],img[i])
                return extra_check(lm)
            return True
        det=[(P[i],pimg[i]) for i in range(len(P)) if pimg[i] is not None]
        best_bi=-1; best_cands=None
        for bi in order[k:]:
            bv=vec[bi]
            cands=[]
            for s in S_sorted:
                if s in used: continue
                if degP.get(bv,0)>degS.get(s,0): continue
                ok=True
                for b,u in det:
                    inP=(bv^b) in Pset
                    inS=(s^u) in Sset
                    if inP and not inS: ok=False; break
                    if inP and inS:
                        xi=pindex[bv^b]
                        if pimg[xi] is not None:
                            if pimg[xi]!=(s^u): ok=False; break
                        elif (s^u) in used: ok=False; break
                if ok: cands.append(s)
            if best_cands is None or len(cands)<len(best_cands):
                best_bi=bi; best_cands=cands
                if len(cands)<=1: break
        if not best_cands: return False
        pos=order.index(best_bi,k)
        order[k],order[pos]=order[pos],order[k]
        for s in best_cands:
            trail=assign(best_bi,s)
            if trail is None: continue
            if dfs(k+1): return True
            undo(trail)
        return False
    try:
        if dfs(0):
            lm=U.LM(n)
            for i in range(r): lm.add(vec[i],img[i])
            return lm
    except TimeoutError:
        return 'TIMEOUT'
    return None

def solve_c05(deadline_total=280):
    prims=U.load_prims(); dec=U.load_decomps()
    dev=json.load(open('dev_inputs.json'))
    case=[c for c in dev['cases'] if c['id']=='c05'][0]
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2); oddset=set(odd)
    g4=prims['gf_2pow4_mult_comp1']; g6=prims['gf_2pow6_mult_comp1']
    t0=time.time()
    # G determined by gf6 (rank 18 = full). Find G with G(gf6_odd) subset odd,
    # then check gf4 (some shift) fits in remainder.
    # gf4 n=12, case n=18: shift ga in 0..6. But G is global; gf4 masks shifted then G applied.
    # Actually fragments: case = G_global(fragA + G_fragB(shifted)). Both fragments' odd
    # sets map into case odd. We search G on gf6 first; gf4 image must be in odd \ G(gf6).
    # gf4 has 68 masks; remainder has 68. So G(gf4_odd shifted) == odd \ G(gf6_odd).
    # Try shifts: for ga in range(7): P4 = {m<<ga}. Need G(P4) = remainder.
    # Since G rank 18 full, G(P4) determined once G fixed. Check equality.
    for seed in range(50):
        if time.time()-t0>deadline_total: break
        lm=find_map_subset(g6['odd'],odd,n,min(t0+deadline_total,time.time()+15),seed=seed)
        if not isinstance(lm,U.LM): continue
        img6=set(lm.get(m) for m in g6['odd'])
        if None in img6 or len(img6)!=150: continue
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
                print(f'SOLVED c05 seed={seed} ga={ga} R={R} {time.time()-t0:.1f}s',flush=True)
                json.dump(out,open('out_c05.json','w'))
                json.dump({'piv':lm.piv,'pimg':lm.pimg,'ga':ga},open('c05_map.json','w'))
                return out
        print(f'seed {seed}: gf6 mapped, no gf4 shift fits ({time.time()-t0:.1f}s)',flush=True)
    return None

if __name__=='__main__':
    solve_c05()
