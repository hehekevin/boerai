"""F08 fix7: peak-field-first lexicographic optimization.
Lesson from fix6: weighted sum traded emax for peak at bad rate. Here:
  tier 1: pk0 must drop below 19.85 (official adds ~0.16 T coarse->fine)
  tier 2: among peak-feasible, minimize emax
  hard guard: gv_proxy == 0 (official geometry re-checked at end)
Move set: coil0 all orders + rotation harmonics (rotation via separate cache).
Budget 3300 s, watchdog 3700 s, incremental save.
"""
import os
os.environ['OMP_NUM_THREADS'] = '2'
os.environ['OPENBLAS_NUM_THREADS'] = '2'
os.environ['MKL_NUM_THREADS'] = '2'
import importlib.util, json, math, sys, time, threading
from pathlib import Path
import numpy as np

HERE = Path('/root/work/f08')
spec = importlib.util.spec_from_file_location('f5', HERE / 'fix5.py')
f5 = importlib.util.module_from_spec(spec); spec.loader.exec_module(f5)
spec2 = importlib.util.spec_from_file_location('rs', HERE / 'rot_sweep.py')
rs = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(rs)

N, NM, NC = f5.N, f5.NM, f5.NC
PK_TARGET = 19.85
base = json.loads((HERE / 'fix5_out.json').read_text())
BASE_ROTS = [np.asarray(c['rotation']) for c in base['coils']]
# state vector: x (NC*N) + rot0 harmonics (5)
NX = NC * N
ROT_SLICE = slice(NX, NX + 5)

def full_state(x, rot0):
    return np.concatenate([x, rot0])

def save_best(s):
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    out = f5.coefs_to_json(coefs)
    out['coils'][0]['rotation'] = [float(v) for v in rot0]
    tmp = HERE / 'fix7_out.tmp'
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(HERE / 'fix7_out.json')
    np.save(HERE / 'fix7_state.npy', s)

def measure(s):
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    rots = [rot0] + BASE_ROTS[1:]
    em = rs.emax_rot(coefs, rots)
    gm = f5.geom_proxy(coefs)
    gv = f5.gv_of(gm)
    pk = rs.peak0_rot(coefs, rot0)
    return em, gv, pk

def key_of(m):
    em, gv, pk = m
    # lexicographic: (geometry feasible, peak feasible, peak if infeasible, emax)
    return (gv > 1e-9, pk > PK_TARGET, pk if pk > PK_TARGET else 0.0, em + gv * 0.05)

if __name__ == '__main__':
    def _wd():
        time.sleep(3700)
        os._exit(3)
    threading.Thread(target=_wd, daemon=True).start()
    t0 = time.time()
    x0 = np.load(HERE / 'fix5_x.npy')
    s0 = full_state(x0, BASE_ROTS[0].copy())
    m0 = measure(s0)
    print(f'start emax={m0[0]:.6f} gv={m0[1]:.3f} pk0={m0[2]:.3f}', flush=True)
    best = (key_of(m0), s0.copy(), m0)
    save_best(s0)
    rng = np.random.default_rng(123)
    idx_geo = [k * NM + j for k in range(3) for j in range(NM)]          # coil0 all
    idx_rot = list(range(NX, NX + 5))
    idx_other = [ci * N + k * NM + j for ci in (1, 2, 3) for k in range(3) for j in range(6)]
    it = 0
    step_geo, step_rot = 0.02, 0.15
    since = 0
    while time.time() - t0 < 3300:
        it += 1
        improved = False
        order = list(rng.permutation(idx_geo)) + list(rng.permutation(idx_rot))
        if best[0][1]:  # peak still infeasible: occasionally move other coils too
            order += list(rng.permutation(idx_other))
        for i in order:
            st = step_rot if i >= NX else step_geo
            for sgn in (1, -1):
                s = best[1].copy(); s[i] += sgn * st
                if i >= NX and abs(s[i]) > 1.2:  # rotation bound (twist guard handled by gv? keep small)
                    continue
                try:
                    m = measure(s)
                except Exception:
                    continue
                k = key_of(m)
                if k < best[0]:
                    best = (k, s, m); improved = True
                    save_best(s)
                    print(f'it{it} pk0={m[2]:.3f} emax={m[0]:.6f} gv={m[1]:.3f} t={time.time()-t0:.0f}', flush=True)
                    break
        if improved:
            since = 0
        else:
            since += 1
            step_geo *= 0.75; step_rot *= 0.75
            if step_geo < 0.002:
                step_geo, step_rot = 0.02, 0.15
    s = best[1]
    save_best(s)
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    out = f5.coefs_to_json(coefs)
    out['coils'][0]['rotation'] = [float(v) for v in rot0]
    (HERE / 'fix7_out.json').write_text(json.dumps(out, indent=1))
    tmp = HERE / '_tmp_fix7.json'; tmp.write_text(json.dumps(out))
    data = f5.ev.read_submission(tmp, f5.case)
    details = {}
    values, centers = f5.ev.geometry(data, f5.case, f5.root, details)
    f5.ev.pack_geometry(data, f5.case, values, details)
    viol = {}
    for name, c in f5.case['constraints'].items():
        if name not in values: continue
        v = values[name]
        diff = v - c['threshold'] if c['sense'] == 'upper' else c['threshold'] - v
        if diff > 0: viol[name] = diff / c['scale']
    rep = {'key': list(best[0]), 'metrics': list(best[2]), 'gv_full': sum(viol.values()),
           'viol_full': viol, 'kappa': values['kappa_upper_per_m'],
           'pack_rmin': values['pack_radius_min_lower_m'],
           'pack_twist': values.get('pack_twist_upper_per_m')}
    (HERE / 'fix7_report.json').write_text(json.dumps(rep, indent=1))
    print('FINAL', json.dumps(rep), flush=True)
