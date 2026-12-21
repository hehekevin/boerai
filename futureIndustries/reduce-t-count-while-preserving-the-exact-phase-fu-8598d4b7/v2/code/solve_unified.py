"""Unified F05 solver: identify primitive composition, recover GL map, apply
archive decomposition, Clifford-fix, verify. Targets R<=K on all cases.

Strategy:
1. Single primitive: match B + XOR-graph component sizes, recover linear G(P)=S.
2. Two primitives: enumerate pairs with B_p+B_q-2*inter=B and K_p+K_q=K,
   recover G on the union. Components may merge across fragments.
3. Fallback: enhanced subspace rewrite.
"""
import json, glob, time, itertools, sys, random
from collections import Counter, defaultdict
import numpy as np

ALIAS={'barenco_tof_4':'barenco_toff_4','barenco_tof_5':'barenco_toff_5',
       'nc_tof_4':'nc_toff_4','nc_tof_5':'nc_toff_5'}
Ktab={'barenco_toff_4':23,'barenco_toff_5':33,'csla_mux_3':39,'hamming_15_med_block1':38,
      'hwb_6':51,'mod_mult_55':17,'mod_red_21':51,'nc_toff_4':19,'nc_toff_5':25,
      'rc_adder_6':37,'vbe_adder_3':19,'grover_5_block2':45,'gf_2pow4_mult_comp1':39,
      'gf_2pow5_mult_comp1':59,'gf_2pow6_mult_comp1':77,'gf_2pow7_mult_comp1':104,
      'gf_2pow8_mult_comp1':123,'gf_2pow9_mult_comp1':161}

def load_prims():
    prims={}
    for f in sorted(glob.glob('upstream/matrices/*.matrix.npy')):
        key=f.replace('\\','/').split('/')[-1].replace('.matrix.npy','')
        name=ALIAS.get(key,key)
        M=np.load(f); n=M.shape[0]
        masks=[int(sum(int(M[i,j])<<i for i in range(n))) for j in range(M.shape[1])]
        c=Counter(masks)
        odd=sorted(m for m,k in c.items() if k%2)
        prims[name]={'n':n,'odd':odd,'B':len(odd)}
    return prims

def load_decomps():
    z1=np.load('upstream/benchmarks_no_gadgets.npz',allow_pickle=True)
    z2=np.load('upstream/multiplication_finite_fields_no_gadgets.npz',allow_pickle=True)
    dec={}
    for name in Ktab:
        arr=(z1 if name in z1 else z2)[name][0]
        nf,nn=arr.shape
        dec[name]=[int(sum(int(arr[r,i])<<i for i in range(nn))) for r in range(nf)]
    return dec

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

def find_map_mrv(P,S,n,deadline,seed=0,init=None):
    """Direct MRV backtracking over a GF(2) basis of span(P) drawn from P.
    Full pair constraint against all determined P images. Fast on dense sets.
    init: optional LM with pre-existing constraints to extend."""
    P=sorted(P); S=sorted(S)
    if len(P)!=len(S): return None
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
    partners=[[] for _ in range(r)]
    for i in range(r):
        for j in range(r):
            if i!=j and (vec[i]^vec[j]) in pindex: partners[i].append(j)
    img=[-1]*r; pimg=[None]*len(P); used=set()
    rng=random.Random(seed)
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
    """Find linear G with G(P)=S, extending init constraints. Uses component
    pairing but seeds the joint LM with init so cross-component span overlaps
    are respected. Returns LM or None/'TIMEOUT'."""
    P=sorted(P); S=sorted(S)
    if len(P)!=len(S): return None
    Sset=set(S); Pset=set(P)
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
                # early: determined compP elements must land in compS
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
                imgs=set()
                good=True
                for a in P:
                    im=res.get(a)
                    if im is None: good=False; break
                    imgs.add(im)
                if good and imgs==Sset: return res
    except TimeoutError:
        return 'TIMEOUT'
    return None

def find_map(P,S,n,deadline,init=None):
    """Linear G(P)=S. Try fast MRV first; fall back to component method."""
    P=sorted(P); S=sorted(S)
    if len(P)!=len(S): return None
    if init is not None:
        return find_map_union(P,S,n,deadline,init)
    t_mrv=min(deadline,time.time()+8)
    res=find_map_mrv(P,S,n,t_mrv)
    if isinstance(res,LM): return res
    if time.time()>=deadline: return 'TIMEOUT' if res=='TIMEOUT' else None
    Sset=set(S); Pset=set(P)
    gP=xor_graph(P); gS=xor_graph(S)
    cP=components(gP,P); cS=components(gS,S)
    if sorted(map(len,cP))!=sorted(map(len,cS)): return None
    byszP=defaultdict(list); byszS=defaultdict(list)
    for c in cP: byszP[len(c)].append(c)
    for c in cS: byszS[len(c)].append(c)
    sizes=sorted(byszP,reverse=True)
    # map nontrivial components first; isolated handled jointly at the end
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
            lm=LM(n); ok=True
            for compP,compS in pairs:
                lm=map_comp(compP,compS,lm)
                if lm is None: ok=False; break
            if not ok: continue
            res=solve_iso(lm)
            if res is not None:
                imgs=set()
                good=True
                for a in P:
                    im=res.get(a)
                    if im is None: good=False; break
                    imgs.add(im)
                if good and imgs==Sset: return res
    except TimeoutError:
        return 'TIMEOUT'
    return None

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

def solve_case(case,prims,dec,deadline):
    n=case['n']
    coef={}
    for m,c in case['terms']: coef[m]=(coef.get(m,0)+c)%8
    odd=sorted(m for m,c in coef.items() if c%2)
    B=len(odd); K=case['calibration_t_count']
    oddset=set(odd)
    # 1) single primitive
    for name,p in prims.items():
        if p['B']!=B: continue
        if time.time()>deadline: break
        lm=find_map(p['odd'],odd,n,min(deadline,time.time()+20))
        if lm is None or lm=='TIMEOUT': continue
        cand=[[lm.get(m),1] for m in dec[name]]
        if any(m is None or m==0 for m,_ in cand): continue
        out=clifford_fix(n,case['terms'],cand)
        if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
            return ('single',name),out
    # 2) two primitives with shifts: union odd set must equal case odd set
    names=list(prims)
    for p,q in itertools.combinations_with_replacement(names,2):
        if time.time()>deadline: break
        P,Q=prims[p],prims[q]
        if Ktab[p]+Ktab[q]!=K: continue
        for (A,Bp,an,bn) in [(P,Q,p,q),(Q,P,q,p)]:
            na,nb=A['n'],Bp['n']
            if max(na,nb)>n: continue
            for ga in range(n-na+1):
                for gb in range(n-nb+1):
                    if time.time()>deadline: break
                    As={m<<ga for m in A['odd']}
                    Bs={m<<gb for m in Bp['odd']}
                    inter=len(As&Bs)
                    if A['B']+Bp['B']-2*inter!=B: continue
                    U=sorted(As^Bs)  # symmetric difference = merged odd set
                    if len(U)!=B: continue
                    lm=find_map(U,odd,n,min(deadline,time.time()+15))
                    if lm is None or lm=='TIMEOUT': continue
                    # candidate: G(decomp_p shifted) + G(decomp_q shifted), coeff1 each
                    cand=[]
                    for m in dec[an]: cand.append([lm.get(m<<ga),1])
                    for m in dec[bn]: cand.append([lm.get(m<<gb),1])
                    if any(m is None or m==0 for m,_ in cand): continue
                    out=clifford_fix(n,case['terms'],cand)
                    if out is not None and coeffs(n,out)==coeffs(n,case['terms']):
                        return ('pair',an,bn,ga,gb),out
    return None,None

def main():
    prims=load_prims(); dec=load_decomps()
    dev=json.load(open('dev_inputs.json'))
    targets=sys.argv[1:] or [c['id'] for c in dev['cases']]
    for case in dev['cases']:
        if case['id'] not in targets: continue
        t0=time.time()
        info,out=solve_case(case,prims,dec,time.time()+120)
        if out is None:
            print(f"{case['id']}: FAILED ({time.time()-t0:.1f}s)",flush=True)
            continue
        B=t_count(case['terms']); K=case['calibration_t_count']; R=t_count(out)
        I=min(1,max(0,(B-R)/(B-K))); E=min(1,max(0,(K-R)/max(.25*K,1)))
        score=20+30*I+50*E
        print(f"{case['id']}: {info} B={B} K={K} R={R} score={score:.1f} ({time.time()-t0:.1f}s)",flush=True)
        json.dump(out,open(f"out_{case['id']}.json",'w'))

if __name__=='__main__':
    main()