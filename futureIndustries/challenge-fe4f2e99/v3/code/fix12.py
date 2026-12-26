"""F08 fix12: push emax just below the audit cliff, cheaply.

Official self-check of fix10 (rw_fix10chk, wall 2675 s):
    reward = 0.06413544184129967   (submitted v2 = 0.041699 -> +53.8%)
    J_mT = 7.31959376, nominal_e = 0.00101020, peak = 21.24891342
    27 of 29 constraints exactly zero; only nominal_e (0.102) and peak (1.249)

Re-deriving the calibration at THIS geometry (local emax=0.0010761, pk0=21.3330):
    K_E = 0.938763   K_PK = -0.084087   K_J = 6802.0
Replay error -0.0008%, so the model is trustworthy again.  Note the coefficients
DRIFT with geometry (they were 0.928405 / -0.0177 / 6635.6 at fix8), which is why
fix10 landed at nominal_e=0.0010102 rather than fully below 0.001.

New cliff: E_CLIFF = 0.001/0.938763 = 0.0010652.  We are 1.09e-5 above it.
Crossing it zeroes v_e (0.102 -> 0) and is worth a further +11.7%.

Speed fix: fix11 took 26 MINUTES per accepted step because every candidate paid
for emax_rot (all assembly scenarios) + peak0_rot (in-pack self field) +
geom_proxy (KDTree over 8 curves).  Here the search only evaluates emax_rot;
peak and geometry are checked ONLY when emax actually improves.  Since we accept
a move solely for lowering emax, and peak/geometry move slowly, this is safe and
several times faster.  A full official-style constraint check runs at the end.
"""
import os
os.environ['OMP_NUM_THREADS'] = '4'
os.environ['OPENBLAS_NUM_THREADS'] = '4'
os.environ['MKL_NUM_THREADS'] = '4'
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

# calibration re-derived at the fix10 geometry (see docstring)
K_E, K_PK, K_J = 0.938763, -0.084087, 6802.0
E_CLIFF = 0.001 / K_E


def true_reward(em, pk):
    ve = max(0.0, em * K_E - 0.001) / 1e-4
    vp = max(0.0, pk + K_PK - 20.0)
    return (2.0 / math.pi) * math.atan2(3.0, em * K_J) * math.exp(-ve - vp)


def emax_of(s):
    coefs = f5.build(s[:NX])
    rots = [s[NX:]] + BASE_ROTS[1:]
    return rs.emax_rot(coefs, rots)


def full_of(s):
    coefs = f5.build(s[:NX])
    gv = f5.gv_of(f5.geom_proxy(coefs))
    pk = rs.peak0_rot(coefs, s[NX:])
    return gv, pk


def emit(s, name):
    coefs = f5.build(s[:NX])
    out = f5.coefs_to_json(coefs)
    out['coils'][0]['rotation'] = [float(v) for v in s[NX:]]
    tmp = HERE / (name + '.tmp')
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(HERE / (name + '.json'))
    np.save(HERE / (name.replace('_out', '') + '_state.npy'), s)


if __name__ == '__main__':
    def _wd():
        time.sleep(4200)
        os._exit(3)
    threading.Thread(target=_wd, daemon=True).start()
    t0 = time.time()

    s = np.load(HERE / 'fix10_state.npy')
    em = emax_of(s)
    gv, pk = full_of(s)
    print('start emax=%.8f cliff=%.8f gap=%.3e pk0=%.4f gv=%.3f R=%.6f'
          % (em, E_CLIFF, em - E_CLIFF, pk, gv, true_reward(em, pk)), flush=True)
    best_em, best_s = em, s.copy()
    emit(s, 'fix12_out')

    rng = np.random.default_rng(2718)
    idx0 = [k * NM + j for k in range(3) for j in range(NM)]
    idxr = list(range(NX, NX + 5))
    idxo = [ci * N + k * NM + j for ci in (1, 2, 3) for k in range(3) for j in range(6)]
    step_g, step_r = 0.006, 0.05
    it = 0
    n_eval = 0
    while time.time() - t0 < 3600:
        it += 1
        improved = False
        order = (list(rng.permutation(idx0)) + list(rng.permutation(idxr))
                 + list(rng.permutation(idxo)))
        for i in order:
            st = step_r if i >= NX else step_g
            for sgn in (1, -1):
                cand = best_s.copy(); cand[i] += sgn * st
                if i >= NX and abs(cand[i]) > 1.0:
                    continue
                try:
                    e = emax_of(cand)          # cheap: the only cost in the loop
                except Exception:
                    continue
                n_eval += 1
                if e < best_em - 1e-10:
                    # only now pay for geometry + peak
                    g2, p2 = full_of(cand)
                    if g2 > 0.02:
                        continue
                    best_em, best_s = e, cand
                    improved = True
                    emit(cand, 'fix12_out')
                    print('it%d emax=%.8f gap=%.3e pk0=%.4f gv=%.3f R=%.6f evals=%d t=%.0f'
                          % (it, e, e - E_CLIFF, p2, g2, true_reward(e, p2),
                             n_eval, time.time() - t0), flush=True)
                    if e <= E_CLIFF - 2e-6:
                        print('CLIFF_CROSSED_WITH_MARGIN', flush=True)
                    break
        if not improved:
            step_g *= 0.75; step_r *= 0.75
            if step_g < 0.0008:
                step_g, step_r = 0.006, 0.05
        if it % 10 == 0:
            print('  [it%d] emax=%.8f gap=%.3e evals=%d t=%.0f'
                  % (it, best_em, best_em - E_CLIFF, n_eval, time.time() - t0), flush=True)
        if best_em <= E_CLIFF - 5e-6:
            print('TARGET_REACHED_STOP', flush=True)
            break

    s = best_s
    emit(s, 'fix12_out')
    gv, pk = full_of(s)
    tmp = HERE / '_tmp_fix12.json'
    tmp.write_text(json.dumps(json.loads((HERE / 'fix12_out.json').read_text())))
    data = f5.ev.read_submission(tmp, f5.case)
    details = {}
    values, centers = f5.ev.geometry(data, f5.case, f5.root, details)
    f5.ev.pack_geometry(data, f5.case, values, details)
    viol = {}
    for name, c in f5.case['constraints'].items():
        if name not in values:
            continue
        v = values[name]
        diff = v - c['threshold'] if c['sense'] == 'upper' else c['threshold'] - v
        if diff > 0:
            viol[name] = diff / c['scale']
    rep = {'emax': best_em, 'pk0': pk, 'E_CLIFF': E_CLIFF,
           'pred_nominal_e': best_em * K_E, 'pred_peak': pk + K_PK,
           'pred_reward': true_reward(best_em, pk),
           'gv_full': sum(viol.values()), 'viol_full': viol,
           'kappa': values['kappa_upper_per_m'],
           'pack_rmin': values['pack_radius_min_lower_m'],
           'n_eval': n_eval, 'wall': time.time() - t0}
    (HERE / 'fix12_report.json').write_text(json.dumps(rep, indent=1))
    print('FINAL', json.dumps(rep), flush=True)