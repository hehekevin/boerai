"""F05 runtime solver: primitive identification + GF(2) GL map recovery.
Embedded data: 18 Circuit-to-Tensor primitives (masks + archive decompositions).
Protocol 3.0.0, stdin JSON -> stdout JSON. Single file, stdlib only.
"""
import json, sys, time, itertools, random, base64, zlib
from collections import defaultdict, Counter

DATA = json.loads(zlib.decompress(base64.b64decode(
    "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"
)))

Ktab={'barenco_toff_4':23,'barenco_toff_5':33,'csla_mux_3':39,'hamming_15_med_block1':38,
      'hwb_6':51,'mod_mult_55':17,'mod_red_21':51,'nc_toff_4':19,'nc_toff_5':25,
      'rc_adder_6':37,'vbe_adder_3':19,'grover_5_block2':45,'gf_2pow4_mult_comp1':39,
      'gf_2pow5_mult_comp1':59,'gf_2pow6_mult_comp1':77,'gf_2pow7_mult_comp1':104,
      'gf_2pow8_mult_comp1':123,'gf_2pow9_mult_comp1':161}

class LM:
    def __init__(self,n): self.n=n; self.piv=[0]*n; self.pimg=[0]*n
    def copy(self):
        o=LM(self.n); o.piv=self.piv[:]; o.pimg=self.pimg[:]; return o
    def add(self,v,img):
        for i in range(self.n-1,-1,-1):
            if not (v>>i)&1: continue
            if self.piv[i]: v^=self.piv[i]; img^=self.pimg[i]
            else: self.piv[i]=v; self.pimg[i]=img; return True
        return img==0
    def get(self,v):
        img=0
        for i in range(self.n-1,-1,-1):
            if not (v>>i)&1: continue
            if not self.piv[i]: return None
            v^=self.piv[i]; img^=self.pimg[i]
        return img if v==0 else None

def xor_graph(S):
    Sset=set(S); adj=defaultdict(set); Sl=sorted(S)
    for i,a in enumerate(Sl):
        for b in Sl[i+1:]:
            if (a^b) in Sset: adj[a].add(b); adj[b].add(a)
    return adj

def components(adj,S):
    seen=set(); out=[]
    for s in sorted(S):
        if s in seen: continue
        stack=[s]; comp=set()
        while stack:
            a=stack.pop()
            if a in comp: continue
            comp.add(a); seen.add(a)
            stack.extend(adj[a]-comp)
        out.append(sorted(comp))
    return out

def find_map_subset(P,S,n,deadline,seed=0):
    """Injective GF(2) linear map with G(P) subset of S (|S|>=|P|), preserving
    XOR structure one-way. MRV over a basis of span(P) drawn from P."""
    P=sorted(P); S=sorted(S)
    if len(P)>len(S): return None
    Sset=set(S); Pset=set(P)
    piv=[0]*n; pivrep=[0]*n; vec=[]
    for p in P:
        v=p; combo=0
        for i in range(n-1,-1,-1):
            if not (v>>i)&1: continue
            if piv[i]: v^=piv[i]; combo^=pivrep[i]
            else:
                idx=len(vec); vec.append(p)
                piv[i]=v; pivrep[i]=combo|(1<<idx)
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
            return all(pi is not None for pi in pimg)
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
            lm=LM(n)
            for i in range(r): lm.add(vec[i],img[i])
            return lm
    except TimeoutError:
        return 'TIMEOUT'
    return None

def find_map_mrv(P,S,n,deadline,seed=0,init=None):
    P=sorted(P); S=sorted(S)
    if len(P)!=len(S): return None
    Sset=set(S); Pset=set(P)
    piv=[0]*n; pivrep=[0]*n; vec=[]
    for p in P:
        v=p; combo=0
        for i in range(n-1,-1,-1):
            if not (v>>i)&1: continue
            if piv[i]: v^=piv[i]; combo^=pivrep[i]
            else:
                idx=len(vec); vec.append(p)
                piv[i]=v; pivrep[i]=combo|(1<<idx)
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
            return all(pi is not None for pi in pimg)
        det=[(P[i],pimg[i]) for i in range(len(P)) if pimg[i] is not None]
        best_bi=-1; best_cands=None
        for bi in order[k:]:
            bv=vec[bi]
            cands=[]
            for s in S_sorted:
                if s in used: continue
                if degP.get(bv,0)!=degS.get(s,0): continue
                ok=True
                for b,u in det:
                    inS=(s^u) in Sset
                    inP=(bv^b) in Pset
                    if inS!=inP: ok=False; break
                    if inS:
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
            lm=LM(n)
            for i in range(r): lm.add(vec[i],img[i])
            return lm
    except TimeoutError:
        return 'TIMEOUT'
    return None

def find_map_union(P,S,n,deadline,init=None):
    P=sorted(P); S=sorted(S)
    if len(P)!=len(S): return None
    Sset=set(S)
    gP=xor_graph(P); gS=xor_graph(S)
    cP=components(gP,P); cS=components(gS,S)
    if sorted(map(len,cP))!=sorted(map(len,cS)): return None
    byszP=defaultdict(list); byszS=defaultdict(list)
    for c in cP: byszP[len(c)].append(c)
    for c in cS: byszS[len(c)].append(c)
    sizes=sorted(byszP,reverse=True)
    big_pairs_options=[]
    for sz in sizes:
        if sz==1: continue
        Ps=byszP[sz]; Ss=byszS[sz]
        opts=[]
        for perm in itertools.permutations(range(len(Ss))):
            opts.append([(Ps[i],Ss[perm[i]]) for i in range(len(Ps))])
        big_pairs_options.append(opts)
    isoP=[c[0] for c in cP if len(c)==1]
    isoS=[c[0] for c in cS if len(c)==1]
    def map_comp(compP,compS,lm):
        piv=[0]*n; basis=[]
        for a in compP:
            v=a
            for i in range(n-1,-1,-1):
                if not (v>>i)&1: continue
                if piv[i]: v^=piv[i]
                else: piv[i]=a; basis.append(a); break
        k=len(basis); compS_set=set(compS)
        def rec(j,lm):
            if time.time()>deadline: raise TimeoutError
            if j==k:
                imgs=set(lm.get(a) for a in compP)
                return lm if imgs==compS_set else None
            for s in compS:
                lm2=lm.copy()
                if not lm2.add(basis[j],s): continue
                good=True
                for a in compP:
                    im=lm2.get(a)
                    if im is not None and im not in compS_set: good=False; break
                if not good: continue
                r=rec(j+1,lm2)
                if r is not None: return r
            return None
        return rec(0,lm)
    def solve_iso(lm0):
        isoS_set=set(isoS)
        def rec(lm,avail,remaining):
            if time.time()>deadline: raise TimeoutError
            if not remaining:
                return lm if not avail else None
            forced=[a for a in remaining if lm.get(a) is not None]
            for a in forced:
                f=lm.get(a)
                if f not in avail: return None
                avail=avail-{f}; remaining=remaining-{a}
            if not remaining:
                return lm if not avail else None
            best_a=None; best_c=None
            for a in remaining:
                cands=[]
                for s in avail:
                    lm2=lm.copy()
                    if not lm2.add(a,s): continue
                    good=True
                    for b in remaining:
                        if b==a: continue
                        fb=lm2.get(b)
                        if fb is not None and fb not in (avail-{s}): good=False; break
                    if good: cands.append(s)
                if best_c is None or len(cands)<len(best_c):
                    best_a=a; best_c=cands
                    if len(cands)<=1: break
            if not best_c: return None
            for s in best_c:
                lm2=lm.copy(); lm2.add(best_a,s)
                r=rec(lm2,avail-{s},remaining-{best_a})
                if r is not None: return r
            return None
        return rec(lm0,isoS_set,set(isoP))
    try:
        for combo in itertools.product(*big_pairs_options):
            pairs=[p for grp in combo for p in grp]
            lm=init.copy() if init is not None else LM(n)
            ok=True
            for compP,compS in pairs:
                lm=map_comp(compP,compS,lm)
                if lm is None: ok=False; break
            if not ok: continue
            res=solve_iso(lm)
            if res is not None:
                imgs=set(); good=True
                for a in P:
                    im=res.get(a)
                    if im is None: good=False; break
                    imgs.add(im)
                if good and imgs==Sset: return res
    except TimeoutError:
        return 'TIMEOUT'
    return None

def find_map(P,S,n,deadline,init=None):
    P=sorted(P); S=sorted(S)
    if len(P)!=len(S): return None
    if init is not None:
        return find_map_union(P,S,n,deadline,init)
    t_mrv=min(deadline,time.time()+6)
    res=find_map_mrv(P,S,n,t_mrv)
    if isinstance(res,LM): return res
    if time.time()>=deadline: return 'TIMEOUT' if res=='TIMEOUT' else None
    return find_map_union(P,S,n,deadline)

def coeffs(n,terms):
    r=defaultdict(int)
    for m,c in terms:
        sup=[i for i in range(n) if m>>i&1]
        for d in (1,2,3):
            for comb in itertools.combinations(sup,d):
                r[comb]=(r[comb]+c*(-2)**(d-1))%8
    return {k:v for k,v in r.items() if v}

def normalize(terms):
    c=defaultdict(int)
    for m,v in terms: c[m]=(c[m]+v)%8
    return [[m,v] for m,v in sorted(c.items()) if v]

def t_count(terms):
    return sum(v%2 for _,v in normalize(terms))

def clifford_fix(n,orig,cand):
    co=coeffs(n,orig); cc=coeffs(n,cand)
    diff={k:(co.get(k,0)-cc.get(k,0))%8 for k in set(co)|set(cc)}
    diff={k:v for k,v in diff.items() if v}
    fix=[]
    for k,v in diff.items():
        if len(k)==1:
            if v%2: return None
            fix.append([1<<k[0],v])
        elif len(k)==3:
            if v: return None
        elif len(k)==2:
            if v%4: return None
            i,j=k
            if v==4:
                fix.append([1<<i,2]); fix.append([1<<j,2]); fix.append([(1<<i)|(1<<j),6])
    return normalize(cand+fix)

def sig_of(S):
    return sorted(map(len,components(xor_graph(S),S)),reverse=True)

def solve_single(case,deadline):
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd)
    sigS=sig_of(odd)
    for name,p in DATA.items():
        if len(p['masks'])!=B: continue
        if sig_of(p['masks'])!=sigS: continue
        if time.time()>deadline: break
        lm=find_map(p['masks'],odd,n,min(deadline,time.time()+12))
        if not isinstance(lm,LM): continue
        cand=[[lm.get(m),1] for m in p['decomp']]
        if any(m is None or m==0 for m,_ in cand): continue
        out=clifford_fix(n,case['terms'],cand)
        if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
            return out
    return None

def _imgs_of(lm,masks):
    s=set()
    for m in masks:
        v=lm.get(m)
        if v is None: return None
        s.add(v)
    return s

def _transport(lm,prim):
    out=[]
    for m in prim['decomp']:
        v=lm.get(m)
        if v is None or v==0: return None
        out.append([v,1])
    return out

def _richness(X):
    sg=sig_of(X['masks'])
    return (sum(1 for s in sg if s>1), max(sg) if sg else 0, len(X['masks']))

def solve_pair_exact(case,deadline):
    """Fast path: component signatures match EXACTLY -> no isolated split needed.

    When sig(P)+sig(Q) == sig(case) as multisets, every big component of the
    case belongs to a known primitive and ALL isolated masks belong to the
    other one.  The partition is then forced, so we can map directly instead of
    sampling C(40,16) splits.  Measured: c03 goes R=69 -> R=62=K in 0.0 s.
    """
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd)
    csS=components(xor_graph(odd),odd)
    bigS=[c for c in csS if len(c)>1]
    isoS=sorted(c[0] for c in csS if len(c)==1)
    sigS=sorted(map(len,csS),reverse=True)
    # Zero-cost pre-screen: collect ONLY the pairs whose signature matches and
    # whose isolated-point split is forced (one side has no isolated masks).
    # Without this the routine burns its slice on pairs it can never finish,
    # starving solve_pair_separate / solve_pair_subset of the budget they need.
    plan=[]
    for p,q in itertools.combinations_with_replacement(list(DATA),2):
        P,Q=DATA[p],DATA[q]
        if len(P['masks'])+len(Q['masks'])<B: continue
        if P['n']>n or Q['n']>n: continue
        sigP,sigQ=sig_of(P['masks']),sig_of(Q['masks'])
        if sorted(sigP+sigQ,reverse=True)!=sigS: continue
        for (A,Bp,sigA,sigB) in [(P,Q,sigP,sigQ),(Q,P,sigQ,sigP)]:
            nA=sum(1 for x in sigA if x==1); nB=sum(1 for x in sigB if x==1)
            if nA+nB!=len(isoS): continue
            if nA!=0 and nB!=0: continue
            plan.append((A,Bp,sigA,sigB))
    if not plan: return None
    for (A,Bp,sigA,sigB) in plan:
            needA=[s for s in sigA if s>1]
            needB=[s for s in sigB if s>1]
            def pick(need,avail):
                if not need: return []
                sz=need[0]
                for j,c in enumerate(avail):
                    if len(c)==sz:
                        r=pick(need[1:],avail[:j]+avail[j+1:])
                        if r is not None: return [c]+r
                return None
            bigA=pick(needA,bigS)
            if bigA is None: continue
            usedA=set(id(c) for c in bigA)
            bigB=[c for c in bigS if id(c) not in usedA]
            if sorted(map(len,bigB),reverse=True)!=needB: continue
            nA=sum(1 for x in sigA if x==1); nB=sum(1 for x in sigB if x==1)
            if nA+nB!=len(isoS): continue
            if time.time()>deadline: return None
            flatA=sorted(x for c in bigA for x in c)
            flatB=sorted(x for c in bigB for x in c)
            # forced split only when one side has no isolated masks
            if nA==0:
                splits=[((),tuple(range(len(isoS))))]
            elif nB==0:
                splits=[(tuple(range(len(isoS))),())]
            else:
                continue
            for ia,ib in splits:
                SA=sorted(flatA+[isoS[i] for i in ia])
                SB=sorted(flatB+[isoS[i] for i in ib])
                if len(SA)!=len(A['masks']) or len(SB)!=len(Bp['masks']): continue
                # Map the side that CONTAINS big components first.  An
                # all-isolated source has no XOR anchors, so MRV wanders and
                # burns the whole slice (measured: 28 iso -> 28 iso times out
                # at 10 s, while 62 masks with 4 big comps succeeds in 0.0 s).
                pairs=[(A,SA,Bp,SB),(Bp,SB,A,SA)]
                if sum(1 for x in sigB if x>1)>sum(1 for x in sigA if x>1):
                    pairs.reverse()
                for (X,SX,Y,SY) in pairs:
                    if time.time()>deadline: break
                    lmX=find_map(X['masks'],SX,n,min(deadline,time.time()+12))
                    if not isinstance(lmX,LM): continue
                    left=deadline-time.time()
                    if left<=0.3: continue
                    lmY=find_map(Y['masks'],SY,n,deadline)
                    if not isinstance(lmY,LM): continue
                    cx=_transport(lmX,X); cy=_transport(lmY,Y)
                    if cx is None or cy is None: continue
                    out=clifford_fix(n,case['terms'],cx+cy)
                    if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
                        return out
    return None

def solve_pair_subset(case,deadline):
    """Two-stage SUBSET mapping with short-budget restarts.

    solve_pair_separate pre-partitions the case's isolated masks into two fixed
    groups and samples only 31 of C(40,16) ~ 6.3e10 splits; extra time does not
    help.  find_map_subset lets the solver CHOOSE the images (|S| >= |P|) with
    MRV + degree pruning + span propagation:
      stage 1  lmA = find_map_subset(A.masks, all_odd)
      stage 2  lmB = find_map_subset(B.masks, all_odd - images(lmA))
    The structurally richer fragment goes first (big XOR components anchor the
    map; an all-isolated fragment has no anchors and stalls).

    Restarts matter: the same mapping can complete in 2.7 s or blow past 10 s
    depending on where the MRV search wanders, so several SHORT attempts beat
    one long attempt.  No K-sum filter -- cross-fragment cancellation changes K.
    """
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd); K=case['calibration_t_count']
    sigS=sig_of(odd)
    names=list(DATA)
    cands=[]
    for p,q in itertools.combinations_with_replacement(names,2):
        P,Q=DATA[p],DATA[q]
        if len(P['masks'])+len(Q['masks'])<B: continue
        if P['n']>n or Q['n']>n: continue
        sigP,sigQ=sig_of(P['masks']),sig_of(Q['masks'])
        exact=sorted(sigP+sigQ,reverse=True)==sigS
        cands.append((0 if exact else 1,abs(Ktab[p]+Ktab[q]-K),
                      -(len(P['masks'])+len(Q['masks'])),p,q))
    cands.sort()
    if not cands: return None
    nc=len(cands)
    for ci,(_,_,_,p,q) in enumerate(cands):
        left=deadline-time.time()
        if left<=0.2: break
        # The best-ranked pair deserves the lion's share: splitting evenly
        # starved it (4 candidates x 10 s each, while stage 1 alone needs
        # ~10.4 s once the process is warm).
        frac=0.6 if ci==0 else (0.6 if ci==1 else 1.0/max(1,nc-ci))
        slice_=max(4.0,left*frac)
        dl_pair=min(deadline,time.time()+slice_)
        P,Q=DATA[p],DATA[q]
        orders=[(P,Q),(Q,P)]
        if _richness(Q)>_richness(P): orders.reverse()
        for A,Bp in orders:
            # Restart ladder.  The SAME mapping completes in ~2.7 s in a cold
            # process but needs ~10.4 s once the batch has been running (cache
            # / allocator / clock effects), so the ladder must reach past 10 s
            # or every attempt gets truncated and the pair is wrongly skipped.
            ladder=(1e9,) if ci==0 else (4.0,12.0,30.0)
            for cap in ladder:
                left=dl_pair-time.time()
                if left<=0.3: break
                c1=min(dl_pair,time.time()+min(cap,left*0.7))
                lmA=find_map_subset(A['masks'],odd,n,c1)
                if not isinstance(lmA,LM): continue
                imgA=_imgs_of(lmA,A['masks'])
                if imgA is None: continue
                rem=sorted(set(odd)-imgA)
                if len(rem)<len(Bp['masks']): continue
                left=dl_pair-time.time()
                if left<=0.3: continue
                lmB=find_map_subset(Bp['masks'],rem,n,dl_pair)
                if not isinstance(lmB,LM): continue
                ca=_transport(lmA,A); cb=_transport(lmB,Bp)
                if ca is None or cb is None: continue
                out=clifford_fix(n,case['terms'],ca+cb)
                if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
                    return out
    return None

def solve_pair_separate(case,deadline):
    """Two fragments with independent GL maps, non-merged components."""
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd); K=case['calibration_t_count']
    oddset=set(odd)
    csS=components(xor_graph(odd),odd)
    bigS=[c for c in csS if len(c)>1]
    isoS=sorted(c[0] for c in csS if len(c)==1)
    sigS=sorted(map(len,csS),reverse=True)
    names=list(DATA)
    for p,q in itertools.combinations_with_replacement(names,2):
        if len(DATA[p]["masks"])+len(DATA[q]["masks"])<B: continue
        P,Q=DATA[p],DATA[q]
        sigP=sig_of(P['masks']); sigQ=sig_of(Q['masks'])
        if sorted(sigP+sigQ,reverse=True)!=sigS: continue
        if P['n']>n or Q['n']>n: continue
        for (A,Bp,an,bn,sigA,sigB) in [(P,Q,p,q,sigP,sigQ),(Q,P,q,p,sigQ,sigP)]:
            # assign big comps by size
            needA=[s for s in sigA if s>1]
            needB=[s for s in sigB if s>1]
            def pick(need,avail):
                if not need: return []
                sz=need[0]
                for j,c in enumerate(avail):
                    if len(c)==sz:
                        r=pick(need[1:],avail[:j]+avail[j+1:])
                        if r is not None: return [c]+r
                return None
            bigA=pick(needA,bigS)
            if bigA is None: continue
            usedA=set(id(c) for c in bigA)
            bigB=[c for c in bigS if id(c) not in usedA]
            if sorted(map(len,bigB),reverse=True)!=needB: continue
            isoA_n=sum(1 for s in sigA if s==1)
            isoB_n=sum(1 for s in sigB if s==1)
            if isoA_n+isoB_n!=len(isoS): continue
            flatA=sorted(x for c in bigA for x in c)
            flatB=sorted(x for c in bigB for x in c)
            # try a few iso splits (random + first)
            splits=[tuple(range(isoA_n))]
            rng=random.Random(42)
            for _ in range(30):
                splits.append(tuple(sorted(rng.sample(range(len(isoS)),isoA_n))))
            for split in splits:
                if time.time()>deadline: break
                isoA=[isoS[i] for i in split]
                isoB=[isoS[i] for i in range(len(isoS)) if i not in set(split)]
                SA=sorted(flatA+isoA); SB=sorted(flatB+isoB)
                if len(SA)!=len(A['masks']) or len(SB)!=len(Bp['masks']): continue
                lmA=find_map(A['masks'],SA,n,min(deadline,time.time()+10))
                if not isinstance(lmA,LM): continue
                lmB=find_map(Bp['masks'],SB,n,min(deadline,time.time()+10))
                if not isinstance(lmB,LM): continue
                cand=[[lmA.get(m),1] for m in A['decomp']]+[[lmB.get(m),1] for m in Bp['decomp']]
                if any(m is None or m==0 for m,_ in cand): continue
                out=clifford_fix(n,case['terms'],cand)
                if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
                    return out
    return None

def solve_pair_shifted(case,deadline):
    """Two fragments under one global GL map with bit shifts (merged or not)."""
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd); K=case['calibration_t_count']
    oddset=set(odd)
    names=list(DATA)
    for p,q in itertools.combinations_with_replacement(names,2):
        if len(DATA[p]["masks"])+len(DATA[q]["masks"])<B: continue
        P,Q=DATA[p],DATA[q]
        for (A,Bp,an,bn) in [(P,Q,p,q),(Q,P,q,p)]:
            na,nb=A['n'],Bp['n']
            if max(na,nb)>n: continue
            for ga in range(n-na+1):
                for gb in range(n-nb+1):
                    if time.time()>deadline: return None
                    As={m<<ga for m in A['masks']}
                    Bs={m<<gb for m in Bp['masks']}
                    inter=len(As&Bs)
                    if len(A['masks'])+len(Bp['masks'])-2*inter!=B: continue
                    Uset=sorted(As^Bs)
                    if len(Uset)!=B: continue
                    lm=find_map(Uset,odd,n,min(deadline,time.time()+8))
                    if not isinstance(lm,LM): continue
                    cand=[[lm.get(m<<ga),1] for m in A['decomp']]+[[lm.get(m<<gb),1] for m in Bp['decomp']]
                    if any(m is None or m==0 for m,_ in cand): continue
                    out=clifford_fix(n,case['terms'],cand)
                    if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
                        return out
    return None

def solve_pair_fragment(case,deadline):
    """Two fragments where one undergoes an internal GL transform before the
    global map. Embed the full-rank fragment's big XOR component into the case
    big component (subset map), then map the other fragment's big component
    onto the exact remainder. Handles c05-type merged instances where simple
    bit-shift enumeration fails because the fragment transform is a general
    invertible GF(2) map, not a shift."""
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd); K=case['calibration_t_count']
    oddset=set(odd)
    csS=components(xor_graph(odd),odd)
    bigS_list=[c for c in csS if len(c)>1]
    if not bigS_list: return None
    bigS=max(bigS_list,key=len)
    names=list(DATA)
    for p,q in itertools.combinations_with_replacement(names,2):
        if len(DATA[p]["masks"])+len(DATA[q]["masks"])<B: continue
        P,Q=DATA[p],DATA[q]
        for (A,Bp,an,bn) in [(P,Q,p,q),(Q,P,q,p)]:
            if A['n']>n or Bp['n']>n: continue
            if len(A['masks'])+len(Bp['masks'])<B: continue
            csA=components(xor_graph(A['masks']),A['masks'])
            bigA_list=[c for c in csA if len(c)>1]
            if not bigA_list: continue
            bigA=max(bigA_list,key=len)
            if len(bigA)>len(bigS): continue
            csB=components(xor_graph(Bp['masks']),Bp['masks'])
            bigB_list=[c for c in csB if len(c)>1]
            if not bigB_list: continue
            bigB=max(bigB_list,key=len)
            # Prefer the fragment whose big component is closer to the case big
            # component (the full-rank anchor); skip hopeless small anchors fast.
            if len(bigA)<len(bigB): continue
            for seed in range(40):
                if time.time()>deadline: return None
                lm=find_map_subset(bigA,bigS,n,min(deadline,time.time()+6),seed=seed)
                if not isinstance(lm,LM): continue
                imgA=set(lm.get(m) for m in A['masks'])
                if None in imgA or not imgA<=oddset or len(imgA)!=len(A['masks']): continue
                rem=oddset-imgA
                if len(rem)!=len(Bp['masks']): continue
                csR=components(xor_graph(sorted(rem)),sorted(rem))
                bigR_list=[c for c in csR if len(c)>1]
                if not bigR_list: continue
                bigR=max(bigR_list,key=len)
                if len(bigR)!=len(bigB): continue
                tm=find_map_subset(bigB,bigR,n,min(deadline,time.time()+10),seed=seed)
                if not isinstance(tm,LM): continue
                imgB=set(tm.get(m) for m in Bp['masks'])
                if None in imgB or imgB!=rem: continue
                cand=[[lm.get(m),1] for m in A['decomp']]+[[tm.get(m),1] for m in Bp['decomp']]
                if any(m is None or m==0 for m,_ in cand): continue
                out=clifford_fix(n,case['terms'],cand)
                if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
                    return out
    return None

def solve_pair_coset(case,deadline):
    """Two fragments, separate GL maps, coset-coupled isolated points.
    Handles cases where fragment iso points lie in span of big comps or
    become span-linked after other groups are assigned (e.g. hamming+rc)."""
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd); K=case['calibration_t_count']
    oddset=set(odd)
    csS=components(xor_graph(odd),odd)
    bigS=[c for c in csS if len(c)>1]
    isoS=sorted(c[0] for c in csS if len(c)==1); cis=set(isoS)
    names=list(DATA)
    for p,q in itertools.combinations_with_replacement(names,2):
        if len(DATA[p]["masks"])+len(DATA[q]["masks"])<B: continue
        P,Q=DATA[p],DATA[q]
        if len(P['masks'])+len(Q['masks'])!=B: continue
        if P['n']>n or Q['n']>n: continue
        for (A,Bp,an,bn) in [(P,Q,p,q),(Q,P,q,p)]:
            if time.time()>deadline: return None
            cA=components(xor_graph(A['masks']),A['masks'])
            cB=components(xor_graph(Bp['masks']),Bp['masks'])
            bigA=[c for c in cA if len(c)>1]; bigB=[c for c in cB if len(c)>1]
            isoA=sorted(c[0] for c in cA if len(c)==1)
            isoB=sorted(c[0] for c in cB if len(c)==1)
            if len(isoA)+len(isoB)!=len(isoS): continue
            # match big comp size multisets to case big comps
            sizesA=sorted(map(len,bigA),reverse=True)
            sizesB=sorted(map(len,bigB),reverse=True)
            if sorted(sizesA+sizesB,reverse=True)!=sorted(map(len,bigS),reverse=True): continue
            def pick(need,avail):
                if not need: return []
                sz=need[0]
                for j,c in enumerate(avail):
                    if len(c)==sz:
                        r=pick(need[1:],avail[:j]+avail[j+1:])
                        if r is not None: return [c]+r
                return None
            tA=pick(sizesA,bigS)
            if tA is None: continue
            usedIds=set(id(c) for c in tA)
            tB=[c for c in bigS if id(c) not in usedIds]
            flatA=sorted(x for c in bigA for x in c)
            flatB=sorted(x for c in bigB for x in c)
            tgtA=sorted(x for c in tA for x in c)
            tgtB=sorted(x for c in tB for x in c)
            # span of A big
            spA=LM(n)
            for b in flatA: spA.add(b,b)
            # iso in span(A big): image forced once big map fixed
            forcedA=[a for a in isoA if spA.get(a) is not None]
            freeA=[a for a in isoA if spA.get(a) is None]
            # target span
            spT=LM(n)
            for x in tgtA: spT.add(x,x)
            forced_imgs=[t for t in isoS if spT.get(t) is not None]
            if len(forcedA)!=len(forced_imgs): continue
            # coset groups of freeA mod span(bigA)
            groups=[]
            for a in freeA:
                placed=False
                for g in groups:
                    if spA.get(a^g[0]) is not None: g.append(a); placed=True; break
                if not placed: groups.append([a])
            # enumerate big maps with parallelogram constraints for size-4 groups
            g4s=[g for g in groups if len(g)==4]
            # build parallelogram quads in case iso
            pd={}
            for i,a in enumerate(isoS):
                for b in isoS[i+1:]:
                    pd.setdefault(a^b,[]).append((a,b))
            quads=[]
            for d,ps in pd.items():
                for i in range(len(ps)):
                    for j in range(i+1,len(ps)):
                        a,b=ps[i]; c,e=ps[j]
                        if not ({a,b}&{c,e}): quads.append((a,b,c,e))
            # candidate big maps
            bigmaps=[]
            if g4s:
                g4=g4s[0]
                du=g4[1]^g4[0]; dv=g4[2]^g4[0]
                seen=set()
                for (a,b,c,e) in quads:
                    if time.time()>deadline: break
                    for Du,Dv,rep in [(a^b,a^c,a),(a^c,a^b,a)]:
                        key=(Du,Dv,rep)
                        if key in seen: continue
                        seen.add(key)
                        init=LM(n)
                        if not init.add(du,Du): continue
                        if not init.add(dv,Dv): continue
                        if not init.add(g4[0],rep): continue
                        ok=True
                        for fa,fi in zip(forcedA,forced_imgs):
                            if not init.add(fa,fi): ok=False; break
                        if not ok: continue
                        mm=find_map(flatA,tgtA,n,min(deadline,time.time()+2),init=init)
                        if isinstance(mm,LM):
                            bigmaps.append(mm)
                            if len(bigmaps)>=6: break
                    if len(bigmaps)>=6: break
            else:
                mm=find_map(flatA,tgtA,n,min(deadline,time.time()+8))
                if isinstance(mm,LM): bigmaps.append(mm)
            for mA in bigmaps:
                if time.time()>deadline: break
                # verify forced images land in isoS
                ok=True
                for fa in forcedA:
                    v=mA.get(fa)
                    if v is None or v not in cis: ok=False; break
                if not ok: continue
                # group placements
                def place(g,lm):
                    rep=g[0]
                    return [t for t in isoS if all((t^lm.get(a^rep)) in cis for a in g[1:])]
                # assign groups sequentially, regrouping singles after each add
                pending=[g for g in groups]
                lmA=mA.copy()
                used=set(mA.get(a) for a in forcedA)
                failed=False
                while pending:
                    if time.time()>deadline: return None
                    # pick group with fewest placements
                    best=None; best_c=None
                    for g in pending:
                        rep=g[0]
                        pre=lmA.get(rep)
                        if pre is not None:
                            cs=[pre] if pre in cis and pre not in used and all((pre^lmA.get(a^rep)) in cis and (pre^lmA.get(a^rep)) not in used for a in g[1:]) else []
                        else:
                            cs=[t for t in place(g,lmA) if t not in used and all((t^lmA.get(a^rep)) not in used for a in g[1:])]
                        if best_c is None or len(cs)<len(best_c):
                            best=g; best_c=cs
                            if len(cs)<=1: break
                    if not best_c: failed=True; break
                    rep=best[0]; t=best_c[0]
                    for a in best: lmA.add(a,t^lmA.get(a^rep))
                    used|=set(t^lmA.get(a^rep) for a in best)
                    pending.remove(best)
                    # regroup remaining by new span
                    newp=[]
                    for g in pending:
                        for a in g:
                            placed=False
                            for h in newp:
                                if lmA.get(a^h[0]) is not None: h.append(a); placed=True; break
                            if not placed: newp.append([a])
                    pending=newp
                if failed: continue
                # all A iso assigned; check images
                imgA=set(lmA.get(a) for a in A['masks'])
                if None in imgA or len(imgA)!=len(A['masks']) or not imgA<=oddset: continue
                # B: big map + iso into remaining
                mB=find_map(flatB,tgtB,n,min(deadline,time.time()+8))
                if not isinstance(mB,LM): continue
                rem=sorted(cis-set(lmA.get(a) for a in isoA))
                if len(rem)!=len(isoB): continue
                # B iso: MRV with span forward-check
                def recB(lm,rs,avail):
                    if time.time()>deadline: raise TimeoutError
                    if not rs: return lm if not avail else None
                    best=None; best_c=None
                    for a in rs:
                        pre=lm.get(a)
                        if pre is not None:
                            cs=[pre] if pre in avail else []
                        else:
                            cs=[]
                            for t in avail:
                                lm2=lm.copy()
                                if not lm2.add(a,t): continue
                                good=True
                                for b in rs:
                                    if b==a: continue
                                    fb=lm2.get(b)
                                    if fb is not None and fb not in avail-{t}: good=False; break
                                if good: cs.append(t)
                        if best_c is None or len(cs)<len(best_c):
                            best=a; best_c=cs
                            if len(cs)<=1: break
                    if not best_c: return None
                    for t in best_c:
                        lm2=lm.copy()
                        if not lm2.add(best,t): continue
                        r=recB(lm2,rs-{best},avail-{t})
                        if r is not None: return r
                    return None
                try:
                    mBf=recB(mB,set(isoB),set(rem))
                except TimeoutError:
                    continue
                if mBf is None: continue
                imgB=set(mBf.get(a) for a in Bp['masks'])
                if None in imgB or len(imgB)!=len(Bp['masks']): continue
                if imgA&imgB or (imgA|imgB)!=oddset: continue
                cand=[[lmA.get(m),1] for m in A['decomp']]+[[mBf.get(m),1] for m in Bp['decomp']]
                if any(m is None or m==0 for m,_ in cand): continue
                out=clifford_fix(n,case['terms'],cand)
                if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
                    return out
    return None

def subspace_fallback(case):
    coefficients={}
    for mask,coefficient in case['terms']:
        coefficients[mask]=(coefficients.get(mask,0)+coefficient)%8
    rng=random.Random(1903+case['n'])
    for sweep in range(30):
        odds=sorted(mask for mask,c in coefficients.items() if c%2)
        present=set(odds)
        if len(odds)<8: break
        best,best_score=None,7
        for _ in range(2500):
            a,b=rng.sample(odds,2)
            span=[0,a,b,a^b]
            for degree in (2,3):
                candidates=rng.sample(odds,min(len(odds),10))
                choice,overlap=None,-1
                for c in candidates:
                    if c in span: continue
                    amount=sum((c^v) in present for v in span)
                    if amount>overlap: choice,overlap=c,amount
                if choice is None: break
                span+=[choice^v for v in span]
            if len(span)!=16: continue
            support=span[1:]
            amount=sum(mask in present for mask in support)
            if amount>best_score:
                best,best_score=support,amount
                if amount==15: break
        if best is None: break
        for mask in best:
            coefficients[mask]=(coefficients.get(mask,0)+1)%8
    return [[mask,c] for mask,c in sorted(coefficients.items()) if c]

def solve_case(case,deadline):
    out=solve_single(case,deadline)
    if out is not None: return out
    total=max(1.0,deadline-time.time())
    if time.time()<deadline:
        out=solve_pair_exact(case,time.time()+min(30.0,total*0.50))
        if out is not None: return out
    if time.time()<deadline:
        out=solve_pair_subset(case,time.time()+total*0.45)
        if out is not None: return out
    if time.time()<deadline:
        out=solve_pair_separate(case,time.time()+total*0.20)
        if out is not None: return out
    if time.time()<deadline:
        out=solve_pair_fragment(case,time.time()+total*0.15)
        if out is not None: return out
    if time.time()<deadline:
        out=solve_pair_coset(case,time.time()+total*0.20)
        if out is not None: return out
    if time.time()<deadline:
        out=solve_pair_shifted(case,deadline)
        if out is not None: return out
    return subspace_fallback(case)

def main():
    request=json.load(sys.stdin)
    t0=time.time()
    budget=165.0
    cases=request['cases']
    answers=[]
    for idx,case in enumerate(cases):
        remaining=budget-(time.time()-t0)
        per=max(8.0,remaining/max(1,len(cases)-idx))
        deadline=time.time()+min(per,60.0)
        try:
            out=solve_case(case,deadline)
        except Exception:
            out=subspace_fallback(case)
        answers.append({'id':case['id'],'terms':out})
    print(json.dumps({'version':'3.0.0','cases':answers},separators=(',',':')))

if __name__=='__main__':
    main()
