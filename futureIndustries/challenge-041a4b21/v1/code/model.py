"""Public four-spin model. No private scoring or submitted-code execution."""
from __future__ import annotations
import json, math
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent
CONFIG=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
I=np.eye(2,dtype=complex); X=np.array([[0,1],[1,0]],complex)
Y=np.array([[0,-1j],[1j,0]],complex); Z=np.diag([1,-1]).astype(complex)
SINGLE={'I':I,'X':X,'Y':Y,'Z':Z}
def pauli(label):
    out=np.array([[1]],complex)
    for a in label: out=np.kron(out,SINGLE[a])
    return out
PAULIS={s:pauli(s) for s in {x['pauli'] for x in CONFIG['hamiltonian']}|{s for g in CONFIG['groups'] for s in g['terms']}}
LOCAL={(q,a):pauli('I'*q+a+'I'*(3-q)) for q in range(4) for a in 'XYZ'}
def initial(instance):
    ket=np.array([1],complex)
    for a,b in zip(instance['theta'],instance['phi']):
        ket=np.kron(ket,np.array([math.cos(a/2),np.exp(1j*b)*math.sin(a/2)]))
    return np.outer(ket,ket.conj())
def depol(rho,q,p):
    if p==0: return rho
    # Matrix partial trace: (1-p)rho + (p/3) sum_P P rho P.
    resh=rho.reshape([2]*8)
    reduced=np.trace(resh,axis1=q,axis2=4+q)
    rebuilt=np.zeros_like(resh)
    for bit in (0,1):
        sl=[slice(None)]*8;sl[q]=bit;sl[4+q]=bit
        rebuilt[tuple(sl)]=reduced/2
    lam=1-4*p/3
    return lam*rho+(1-lam)*rebuilt.reshape(16,16)
def sequence(order,permutation,steps,t):
    terms={a['id']:a for a in CONFIG['hamiltonian']}
    ids=list(permutation)
    one=[(terms[k],t/steps) for k in ids] if order==1 else [(terms[k],t/(2*steps)) for k in ids+ids[::-1]]
    return one*steps
def evolve(instance,order,permutation,steps,noisy):
    rho=initial(instance)
    for term,dt in sequence(order,permutation,steps,instance['time']):
        a=term['coefficient']*dt;P=PAULIS[term['pauli']]
        u=math.cos(a)*np.eye(16)-1j*math.sin(a)*P
        rho=u@rho@u.conj().T
        if noisy:
            support=[q for q,x in enumerate(term['pauli']) if x!='I']
            p=instance['p1'] if len(support)==1 else instance['p2']
            for q in support:rho=depol(rho,q,p)
    return rho
def exact(instance):
    H=sum(a['coefficient']*PAULIS[a['pauli']] for a in CONFIG['hamiltonian'])
    val,vec=np.linalg.eigh(H);u=(vec*np.exp(-1j*val*instance['time']))@vec.conj().T
    rho=u@initial(instance)@u.conj().T
    return float(sum(c*np.trace(rho@PAULIS[s]).real for g in CONFIG['groups'] for s,c in g['terms'].items()))
def measurement(rho,group,p1):
    # Every bit is measured; group is a single common X/Y/Z basis.
    h=(X+Z)/np.sqrt(2);sd=np.diag([1,-1j])
    for q in range(4):
        gates=[] if group['id']=='Z' else ([h] if group['id']=='X' else [sd,h])
        for gate in gates:
            u=np.array([[1]],complex)
            for k in range(4):u=np.kron(u,gate if k==q else I)
            rho=u@rho@u.conj().T;rho=depol(rho,q,p1)
    probs=np.maximum(np.diag(rho).real,0);probs/=probs.sum()
    outcomes=np.zeros(16)
    for s,c in group['terms'].items():
        support=[q for q,a in enumerate(s) if a!='I']
        for bit in range(16):outcomes[bit]+=c*((-1)**sum((bit>>(3-q))&1 for q in support))
    mean=float(probs@outcomes);var=max(0.,float(probs@(outcomes**2)-mean**2))
    return mean,var
def moments(instance,order,permutation,steps):
    clean=evolve(instance,order,permutation,steps,False)
    noisy=evolve(instance,order,permutation,steps,True)
    trotter=float(sum(c*np.trace(clean@PAULIS[s]).real for g in CONFIG['groups'] for s,c in g['terms'].items()))
    mv=[measurement(noisy,g,instance['p1']) for g in CONFIG['groups']]
    seq=sequence(order,permutation,steps,instance['time'])
    gate1=sum(sum(a!='I' for a in term['pauli'])==1 for term,_ in seq)
    gate2=len(seq)-gate1
    basis=[4,8,0]
    costs=[8+gate1+4*gate2+b for b in basis]
    return {'ideal':exact(instance),'trotter_mean':trotter,'device_mean':sum(m for m,v in mv),
            'group_means':[m for m,v in mv],'group_variances':[v for m,v in mv],
            'cost_per_shot':costs,'evolution_gate_counts':[gate1,gate2]}
def allocate(variances,costs,budget,equal=False):
    if budget<sum(costs):raise ValueError('at least one shot per group required')
    if equal:
        return [budget//sum(costs)]*3
    else:
        v=np.maximum(variances,1e-18);c=np.array(costs)
        scale=budget/float(np.sqrt(v*c).sum())
        n=np.maximum(1,np.floor(scale*np.sqrt(v/c)).astype(int)).tolist()
        while sum(a*b for a,b in zip(n,costs))>budget:
            choices=[i for i in range(3) if n[i]>1]
            i=min(choices,key=lambda k:variances[k]/(n[k]*(n[k]-1)*costs[k]));n[i]-=1
    while True:
        choices=[i for i in range(3) if sum(a*b for a,b in zip(n,costs))+costs[i]<=budget]
        if not choices:break
        i=max(choices,key=lambda k:variances[k]/(n[k]*(n[k]+1)*costs[k]));n[i]+=1
    return n
def evaluate(instance,order,permutation,steps,shots,known=None):
    m=dict(known or moments(instance,order,permutation,steps))
    tb=m['trotter_mean']-m['ideal'];nb=m['device_mean']-m['trotter_mean']
    variance=sum(v/n for v,n in zip(m['group_variances'],shots))
    m.update(trotter_bias=tb,noise_bias=nb,total_bias=tb+nb,variance=variance,mse=(tb+nb)**2+variance,
             shots=sum(shots),weighted_cost=sum(c*n for c,n in zip(m['cost_per_shot'],shots)),
             total_evolution_gates=[sum(shots)*a for a in m['evolution_gate_counts']],
             basis_gates=4*shots[0]+8*shots[1],preparation_units=4*sum(shots),readout_units=4*sum(shots))
    return m
def row(instance,budget,order,permutation,steps,shots=None,known=None):
    m=known or moments(instance,order,permutation,steps)
    shots=shots or allocate(m['group_variances'],m['cost_per_shot'],budget)
    return {'instance_id':instance['id'],'budget':budget,'order':order,'permutation':list(permutation),'steps':steps,
            'group_shots':shots,'metrics':evaluate(instance,order,permutation,steps,shots,m)}
