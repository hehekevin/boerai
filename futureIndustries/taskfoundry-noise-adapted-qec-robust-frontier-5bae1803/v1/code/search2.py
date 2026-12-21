"""F04 deeper search: structured encoders beyond bitflip5, angle optimization,
CX mutation hill-climb. Target: worst-case (mixed) fidelity improvement."""
import json, sys, time, math, random, itertools
from pathlib import Path
import numpy as np

ENV = Path(__file__).resolve().parent.parent.parent / 'tasks/F04/env/environment'
sys.path.insert(0, str(ENV))
import model as M
import gradients as G
from search import (CFG, F0_B, W_B, CX, RY, RZ, RX, inv_gates, pair_from_enc,
                    score, get_thetas, set_thetas, optimize_angles)

def enc_concat():
    # bitflip5 + phase protection on middle: extra RY layer
    return [CX(0,1), CX(1,2), CX(2,3), CX(3,4),
            RY(0, 0.3), RY(2, 0.3), RY(4, 0.3)]

def enc_bitflip3_line():
    # repetition on q0,q1,q2 via line (CX 0->1, 1->2)
    return [CX(0,1), CX(1,2)]

def enc_bitflip4():
    return [CX(0,1), CX(1,2), CX(2,3)]

def enc_shor9_style():
    # 3-block phase repetition of bitflip3 (needs 9q; compress to 5: skip)
    return None

def enc_zz_aware():
    # ZZ errors on edges commute with Z-type stabilizers; bitflip code detects Z.
    # Add RZ rotations to refocus coherent ZZ phase.
    return [CX(0,1), CX(1,2), CX(2,3), CX(3,4),
            RZ(0, 0.2), RZ(1, 0.2), RZ(2, 0.2), RZ(3, 0.2), RZ(4, 0.2)]

def enc_asym():
    # asymmetric: protect q0 with 2 ancilla, partial others
    return [CX(0,1), CX(0,2) if False else CX(1,2), RY(3, 0.5), CX(3,4)]

def enc_double():
    # two layers of bitflip with intermediate rotations
    return [CX(0,1), CX(1,2), CX(2,3), CX(3,4),
            RY(0, 0.1), RY(1, 0.1), RY(2, 0.1), RY(3, 0.1), RY(4, 0.1),
            CX(3,4), CX(2,3), CX(1,2), CX(0,1)]

def mutate(pair, rng):
    enc = [dict(g) for g in pair['encoder']]
    op = rng.random()
    if op < 0.3 and len(enc) > 2:
        del enc[rng.randrange(len(enc))]
    elif op < 0.6:
        c = rng.randrange(4)
        t = c+1 if rng.random() < 0.5 else c-1
        if t < 0 or t > 4: t = c+1 if c == 0 else c-1
        enc.insert(rng.randrange(len(enc)+1), CX(c, t))
    else:
        q = rng.randrange(5)
        g = {'gate': rng.choice(['RX','RY','RZ']), 'qubits': [q],
             'theta': rng.uniform(-0.6, 0.6)}
        enc.insert(rng.randrange(len(enc)+1), g)
    return pair_from_enc(enc)

def main():
    rng = random.Random(7)
    families = {
        'bitflip3line': enc_bitflip3_line(),
        'bitflip4': enc_bitflip4(),
        'concat': enc_concat(),
        'zz_aware': enc_zz_aware(),
        'double': enc_double(),
    }
    results = []
    for name, enc in families.items():
        pair = pair_from_enc(enc)
        s = score(pair)
        if s is None:
            print(name, 'invalid'); continue
        print(f'{name}: F0={s["F0"]:.6f} W={s["W"]:.6f} s={s["s"]:.4f}', flush=True)
        results.append((name, pair, s))
    results.sort(key=lambda x: -x[2]['s'])
    # optimize angles of top families
    for name, pair, s in results[:4]:
        pair2, s2 = optimize_angles(pair, seconds=60, p=40.0)
        if s2 and s2['s'] > s['s']:
            print(f'{name} opt: F0={s2["F0"]:.6f} W={s2["W"]:.6f} s={s2["s"]:.4f}', flush=True)
            json.dump(pair2, open(f'cand2_{name}.json', 'w'))
            results.append((name+'_opt', pair2, s2))
    # hill-climb from best
    results.sort(key=lambda x: -x[2]['s'])
    best_name, best_pair, best_s = results[0]
    print('hill-climb from', best_name, 's=', best_s['s'], flush=True)
    t0 = time.time()
    cur_pair, cur_s = best_pair, best_s
    for it in range(400):
        if time.time()-t0 > 420: break
        cand = mutate(cur_pair, rng)
        s = score(cand)
        if s is None: continue
        if s['s'] > cur_s['s'] + 1e-9:
            cur_pair, cur_s = cand, s
            print(f'it{it}: s={s["s"]:.4f} F0={s["F0"]:.6f} W={s["W"]:.6f}', flush=True)
            # quick angle polish
            cand2, s2 = optimize_angles(cand, seconds=20, p=40.0)
            if s2 and s2['s'] > cur_s['s']:
                cur_pair, cur_s = cand2, s2
                print(f'  polished: s={s2["s"]:.4f}', flush=True)
    json.dump(cur_pair, open('cand_hill.json', 'w'))
    print('final hill s=', cur_s['s'], 'F0=', cur_s['F0'], 'W=', cur_s['W'], flush=True)
    # 12-CX budget version: trim
    tot = M.validate_pair(cur_pair, 24, CFG)
    print('resources:', tot)

if __name__ == '__main__':
    main()
