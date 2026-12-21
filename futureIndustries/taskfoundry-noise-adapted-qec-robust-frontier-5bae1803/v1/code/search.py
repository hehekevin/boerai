"""F04 noise-adapted QEC circuit search.

Strategy: structured ansatz families on the 0-1-2-3-4 line, exact fidelities
via official model.py, angle optimization via gradients.py (soft-min over 7
cases with nominal constraint), CX structure search by mutation.
"""
import json, sys, time, math, random
from pathlib import Path
import numpy as np

ENV = Path(__file__).resolve().parent.parent.parent / 'tasks/F04/env/environment'
sys.path.insert(0, str(ENV))
import model as M
import gradients as G

CFG = M.load_config()
CASES = CFG['cases']
BASE = M.fidelities({'encoder': [], 'decoder': []})
F0_B, W_B = float(BASE[0]), float(BASE.min())

def CX(c, t): return {'gate': 'CX', 'qubits': [c, t]}
def RY(q, th): return {'gate': 'RY', 'qubits': [q], 'theta': float(th)}
def RZ(q, th): return {'gate': 'RZ', 'qubits': [q], 'theta': float(th)}
def RX(q, th): return {'gate': 'RX', 'qubits': [q], 'theta': float(th)}

def inv_gates(gates):
    out = []
    for g in reversed(gates):
        if g['gate'] == 'CX': out.append(dict(g))
        else: out.append({'gate': g['gate'], 'qubits': g['qubits'][:], 'theta': -g['theta']})
    return out

def pair_from_enc(enc, dec=None):
    return {'encoder': enc, 'decoder': dec if dec is not None else inv_gates(enc)}

def score(pair):
    try:
        M.validate_pair(pair, 24, CFG)
    except ValueError:
        return None
    r = M.fidelities(pair, CFG)
    F0, W = float(r[0]), float(r.min())
    a = min(1, F0/F0_B, W/W_B)
    g = min(1, (W-W_B)/max(1e-12, 1-W_B)) if (F0 >= F0_B-1e-6 and W-W_B > 1e-6) else 0
    return {'F': r.tolist(), 'F0': F0, 'W': W, 's': 0.2*a+0.8*g}

def rotation_indices(gates):
    return [i for i, g in enumerate(gates) if 'theta' in g]

def set_thetas(pair, thetas):
    enc = [dict(g) for g in pair['encoder']]
    dec = [dict(g) for g in pair['decoder']]
    idx = 0
    for g in enc + dec:
        if 'theta' in g:
            g['theta'] = float(thetas[idx]); idx += 1
    return {'encoder': enc, 'decoder': dec}

def get_thetas(pair):
    return [g['theta'] for g in pair['encoder'] + pair['decoder'] if 'theta' in g]

def optimize_angles(pair, seconds=60, p=30.0):
    """L-BFGS on soft-min fidelity with nominal penalty."""
    from scipy.optimize import minimize
    th0 = np.asarray(get_thetas(pair))
    if len(th0) == 0: return pair, score(pair)
    n = len(th0)
    def obj(th):
        pr = set_thetas(pair, th)
        vals, jac = G.values_and_jacobian(pr, CFG)
        # soft-min over cases
        m = vals.min()
        w = np.exp(-p*(vals-m)); w /= w.sum()
        soft = float(np.sum(w*vals))
        dsoft = jac.T @ w
        # nominal penalty
        pen = 0.0; dpen = np.zeros(n)
        if vals[0] < F0_B - 1e-6:
            deficit = F0_B - vals[0]
            pen = 100*deficit**2
            dpen = -200*deficit*jac[0]
        return -(soft - pen), -(dsoft - dpen)
    best = [None, -1]
    def cb(x):
        pr = set_thetas(pair, x)
        s = score(pr)
        if s and s['s'] > best[1]: best[0], best[1] = x.copy(), s['s']
    t0 = time.time()
    res = minimize(obj, th0, jac=True, method='L-BFGS-B', callback=cb,
                   options={'maxiter': 300, 'maxfun': 600})
    if best[0] is None: best[0] = res.x
    return set_thetas(pair, best[0]), score(set_thetas(pair, best[0]))

# ---------- ansatz families ----------

def enc_bitflip3():
    # repetition on q0,q1,q2 for Z errors (3 CX), decode 3 CX
    return [CX(0,1), CX(0,2)]

def enc_bitflip5():
    return [CX(0,1), CX(1,2), CX(2,3), CX(3,4)]

def enc_zz_pair():
    # ZZ-correlation tailored: encode into pairs with parity protection
    # logical |0> -> |00000>, |1> -> |11000>? test families
    return [RY(0, math.pi/2), CX(0,1), RY(0, -math.pi/2)]

def enc_5qubit_style():
    # simplified [[5,1,3]]-inspired encoder on the line (8 CX)
    return [RY(0, math.pi/2), CX(0,1), CX(1,2), CX(2,3), CX(3,4),
            RZ(0, math.pi/2), RZ(1, math.pi/2), CX(4,3), CX(2,1)]

def enc_phase_flip():
    # phase-flip repetition: H-like via RY, CX, undo
    return [RY(0, math.pi/2), CX(0,1), CX(0,2), RY(0, -math.pi/2), RY(1, -math.pi/2), RY(2, -math.pi/2)]

def random_enc(ncx, nrot, rng):
    gates = []
    for _ in range(ncx):
        c = rng.randrange(4)
        t = c+1 if rng.random() < 0.5 else c-1
        if t < 0 or t > 4: t = c+1 if c == 0 else c-1
        gates.append(CX(c, t))
        if rng.random() < 0.5 and nrot > 0:
            q = rng.randrange(5)
            gates.append({'gate': rng.choice(['RX','RY','RZ']), 'qubits': [q],
                          'theta': rng.uniform(-math.pi, math.pi)})
            nrot -= 1
    return gates

def main():
    rng = random.Random(42)
    results = []
    families = {
        'bitflip3': enc_bitflip3(),
        'bitflip5': enc_bitflip5(),
        'zz_pair': enc_zz_pair(),
        '5qubit': enc_5qubit_style(),
        'phaseflip': enc_phase_flip(),
    }
    for name, enc in families.items():
        pair = pair_from_enc(enc)
        try:
            tot = M.validate_pair(pair, 24, CFG)
        except ValueError as e:
            print(name, 'invalid:', e); continue
        s = score(pair)
        print(f'{name}: cx={tot["cx"]} F0={s["F0"]:.6f} W={s["W"]:.6f} s={s["s"]:.4f}', flush=True)
        results.append((name, pair, s))
    # optimize angles of the best families
    results.sort(key=lambda x: -x[2]['s'])
    for name, pair, s in results[:3]:
        t0 = time.time()
        pair2, s2 = optimize_angles(pair, seconds=90)
        if s2:
            print(f'{name} optimized: F0={s2["F0"]:.6f} W={s2["W"]:.6f} s={s2["s"]:.4f} ({time.time()-t0:.0f}s)', flush=True)
            json.dump(pair2, open(f'cand_{name}.json', 'w'))
    # random structure search (small)
    best = None
    for trial in range(60):
        ncx = rng.choice([4, 6, 8, 10])
        enc = random_enc(ncx, 6, rng)
        pair = pair_from_enc(enc)
        s = score(pair)
        if s is None: continue
        if best is None or s['s'] > best[1]['s']:
            best = (pair, s)
            print(f'random trial {trial}: cx={ncx} F0={s["F0"]:.6f} W={s["W"]:.6f} s={s["s"]:.4f}', flush=True)
    if best:
        pair2, s2 = optimize_angles(best[0], seconds=120)
        if s2:
            print(f'random optimized: F0={s2["F0"]:.6f} W={s2["W"]:.6f} s={s2["s"]:.4f}', flush=True)
            json.dump(pair2, open('cand_random.json', 'w'))

if __name__ == '__main__':
    main()
