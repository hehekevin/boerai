"""F08 fix8: true-reward coordinate descent with hard peak penalty.
reward_hat = atan2(3, 5700*emax) * exp(-v_e - v_pk)
v_e = max(0, emax*1.018-0.001)/1e-4   (audit inflation calibrated from official)
v_pk = max(0, pk0+0.164-20)/1.0
Hard guard: gv_proxy <= 0.02 else reject.
Moves: coil0 all Fourier orders + coil0 rotation (5 harmonics) + others low order.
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
NX = NC * N
base = json.loads((HERE / 'fix5_out.json').read_text())
BASE_ROTS = [np.asarray(c['rotation']) for c in base['coils']]
E_INFL = 1.018
PK_OFF = 0.164

def reward_hat(em, pk):
    ve = max(0.0, em * E_INFL - 0.001) / 1e-4
    vp = max(0.0, pk + PK_OFF - 20.0)
    return math.atan2(3.0, 5700.0 * em) * math.exp(-ve - vp)

def save_best(s):
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    out = f5.coefs_to_json(coefs)
    out['coils'][0]['rotation'] = [float(v) for v in rot0]
    tmp = HERE / 'fix8_out.tmp'
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(HERE / 'fix8_out.json')
    np.save(HERE / 'fix8_state.npy', s)

def measure(s):
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    rots = [rot0] + BASE_ROTS[1:]
    em = rs.emax_rot(coefs, rots)
    gm = f5.geom_proxy(coefs)
    gv = f5.gv_of(gm)
    pk = rs.peak0_rot(coefs, rot0)
    return em, gv, pk

if __name__ == '__main__':
    def _wd():
        time.sleep(3700)
        os._exit(3)
    threading.Thread(target=_wd, daemon=True).start()
    t0 = time.time()
    x0 = np.load(HERE / 'fix5_x.npy')
    s0 = np.concatenate([x0, BASE_ROTS[0].copy()])
    em, gv, pk = measure(s0)
    r0 = reward_hat(em, pk)
    print(f'start emax={em:.6f} gv={gv:.3f} pk0={pk:.3f} reward_hat={r0:.5f}', flush=True)
    best = (r0, s0.copy(), (em, gv, pk))
    save_best(s0)
    rng = np.random.default_rng(2024)
    idx0 = [k * NM + j for k in range(3) for j in range(NM)]
    idxr = list(range(NX, NX + 5))
    idxo = [ci * N + k * NM + j for ci in (1, 2, 3) for k in range(3) for j in range(6)]
    it = 0
    step_g, step_r = 0.012, 0.10
    while time.time() - t0 < 3300:
        it += 1
        improved = False
        order = list(rng.permutation(idx0)) + list(rng.permutation(idxr)) + list(rng.permutation(idxo))
        for i in order:
            st = step_r if i >= NX else step_g
            for sgn in (1, -1):
                s = best[1].copy(); s[i] += sgn * st
                if i >= NX and abs(s[i]) > 1.0:
                    continue
                try:
                    em, gv, pk = measure(s)
                except Exception:
                    continue
                if gv > 0.02:
                    continue
                r = reward_hat(em, pk) - gv * 0.02
                if r > best[0] + 1e-7:
                    best = (r, s, (em, gv, pk)); improved = True
                    save_best(s)
                    print(f'it{it} R={r:.5f} emax={em:.6f} pk0={pk:.3f} gv={gv:.3f} t={time.time()-t0:.0f}', flush=True)
                    break
        if not improved:
            step_g *= 0.7; step_r *= 0.7
            if step_g < 0.0015:
                step_g, step_r = 0.012, 0.10
    s = best[1]
    save_best(s)
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    out = f5.coefs_to_json(coefs)
    out['coils'][0]['rotation'] = [float(v) for v in rot0]
    (HERE / 'fix8_out.json').write_text(json.dumps(out, indent=1))
    tmp = HERE / '_tmp_fix8.json'; tmp.write_text(json.dumps(out))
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
    em, gv, pk = best[2]
    rep = {'reward_hat': best[0], 'emax': em, 'pk0': pk, 'gv_full': sum(viol.values()),
           'viol_full': viol, 'kappa': values['kappa_upper_per_m'],
           'pack_rmin': values['pack_radius_min_lower_m'],
           'pack_twist': values.get('pack_twist_upper_per_m'),
           'pack_cc': values.get('pack_coil_distance_lower_m')}
    (HERE / 'fix8_report.json').write_text(json.dumps(rep, indent=1))
    print('FINAL', json.dumps(rep), flush=True)
