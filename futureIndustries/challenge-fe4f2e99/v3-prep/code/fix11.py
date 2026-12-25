"""F08 fix11: attack peak_field, not emax, using the CORRECTED official reward.

Why this exists
---------------
fix8/9/10 optimised a reward_hat with three wrong calibration constants
(E_INFL=1.018, PK_OFF=+0.164, base=atan2 without 2/pi and a 5700 J proxy).
Re-derived against the official run res_fix8chk2/details.json:

    K_E = 0.928405   K_PK = -0.0177   K_J = 6635.6   base = (2/pi)*atan2(3, J)

Replaying fix8 through the corrected model reproduces the official reward
0.041698767830429376 to 0.0000%.

The consequence: nominal_e crosses its 0.001 threshold at
    E_CLIFF = 0.001 / K_E = 0.0010771
fix9 landed at emax=0.001077, i.e. JUST below the cliff, so v_e collapsed
0.426 -> 0.  fix10 is now at 0.001076 with only 1.1e-6 of margin, and it keeps
spending its whole budget pushing emax down, where the marginal return is a
mere +0.8% per 1e-5.  Meanwhile peak is worth +10.5% per 0.1 T -- a 13x better
lever.  fix10 has been stuck at one accepted step for 20+ minutes for exactly
this reason.

Strategy
--------
Treat the cliff as a HARD CONSTRAINT (emax <= E_CLIFF - margin) and spend the
entire search budget on peak0.  Accept a move only if it keeps us below the
cliff and lowers the true reward-weighted objective.  Because v_e is pinned at
0, the objective reduces to base(emax)*exp(-v_pk): lowering peak dominates,
with a small bonus for lowering emax (which also lowers J and raises base).

Moves: coil0 all Fourier orders + coil0 rotation harmonics + neighbours low
order (same move set as fix10, but scored correctly and peak-first).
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

# --- corrected calibration (see f08_true_reward.py) ---
K_E = 0.0010425985735495642 / 0.001123
K_PK = 21.339305296033885 - 21.357
K_J = 7.451775584526152 / 0.001123
E_CLIFF = 0.001 / K_E
# The cap must never exceed the cliff, but it also must not be tighter than the
# resume point, or every move is rejected and the search stalls (observed with a
# hard-coded 3e-6 margin: start emax=0.0010761 was already OVER a 0.0010741 cap).
# Set at runtime to min(cliff - small margin, start_emax) so we can only improve.
E_MARGIN = 1e-6
E_CAP = E_CLIFF - E_MARGIN   # tightened to the resume point in __main__


def true_reward(em, pk):
    ne = em * K_E
    vp = max(0.0, pk + K_PK - 20.0)
    ve = max(0.0, ne - 0.001) / 1e-4
    J = em * K_J
    return (2.0 / math.pi) * math.atan2(3.0, J) * math.exp(-ve - vp)


def save_best(s):
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    out = f5.coefs_to_json(coefs)
    out['coils'][0]['rotation'] = [float(v) for v in rot0]
    tmp = HERE / 'fix11_out.tmp'
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(HERE / 'fix11_out.json')
    np.save(HERE / 'fix11_state.npy', s)


def measure(s):
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    rots = [rot0] + BASE_ROTS[1:]
    em = rs.emax_rot(coefs, rots)
    gv = f5.gv_of(f5.geom_proxy(coefs))
    pk = rs.peak0_rot(coefs, rot0)
    return em, gv, pk


if __name__ == '__main__':
    def _wd():
        time.sleep(5800)
        os._exit(3)
    threading.Thread(target=_wd, daemon=True).start()
    t0 = time.time()

    prev = HERE / 'fix10_state.npy'
    if not prev.exists():
        prev = HERE / 'fix9_state.npy'
    s0 = np.load(prev)
    print('RESUMED from %s  E_CLIFF=%.7f E_CAP=%.7f' % (prev.name, E_CLIFF, E_CAP), flush=True)

    em, gv, pk = measure(s0)
    r0 = true_reward(em, pk)
    # Never demand more than the resume point already achieves.
    E_CAP = min(E_CLIFF - E_MARGIN, em)
    print('start emax=%.7f (cap %.7f, %s) pk0=%.4f gv=%.3f TRUE_reward=%.6f'
          % (em, E_CAP, 'OK' if em <= E_CAP else 'OVER', pk, gv, r0), flush=True)
    best = (r0, s0.copy(), (em, gv, pk))
    save_best(s0)

    rng = np.random.default_rng(3141)
    idx0 = [k * NM + j for k in range(3) for j in range(NM)]
    idxr = list(range(NX, NX + 5))
    idxo = [ci * N + k * NM + j for ci in (1, 2, 3) for k in range(3) for j in range(6)]
    it = 0
    step_g, step_r = 0.010, 0.08
    nrej_cap = nrej_gv = 0
    while time.time() - t0 < 5400:
        it += 1
        improved = False
        # rotation first: it moves the hot-spot frame and is the cheapest peak lever
        order = (list(rng.permutation(idxr)) + list(rng.permutation(idx0))
                 + list(rng.permutation(idxo)))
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
                    nrej_gv += 1
                    continue
                if em > E_CAP:          # hard cliff guard
                    nrej_cap += 1
                    continue
                r = true_reward(em, pk) - gv * 0.02
                if r > best[0] + 1e-9:
                    best = (r, s, (em, gv, pk)); improved = True
                    save_best(s)
                    print('it%d R=%.6f emax=%.7f pk0=%.4f gv=%.3f t=%.0f'
                          % (it, r, em, pk, gv, time.time() - t0), flush=True)
                    break
        if not improved:
            step_g *= 0.7; step_r *= 0.7
            if step_g < 0.0012:
                step_g, step_r = 0.010, 0.08
        if it % 20 == 0:
            print('  [it%d] best R=%.6f pk0=%.4f emax=%.7f rej_cap=%d rej_gv=%d t=%.0f'
                  % (it, best[0], best[2][2], best[2][0], nrej_cap, nrej_gv,
                     time.time() - t0), flush=True)

    s = best[1]
    save_best(s)
    x = s[:NX]; rot0 = s[NX:]
    coefs = f5.build(x)
    out = f5.coefs_to_json(coefs)
    out['coils'][0]['rotation'] = [float(v) for v in rot0]
    (HERE / 'fix11_out.json').write_text(json.dumps(out, indent=1))

    # full official constraint self-check on the final geometry
    tmp = HERE / '_tmp_fix11.json'; tmp.write_text(json.dumps(out))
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
    em, gv, pk = best[2]
    rep = {'true_reward': best[0], 'emax': em, 'pk0': pk,
           'pred_nominal_e': em * K_E, 'pred_peak': pk + K_PK, 'pred_J_mT': em * K_J,
           'E_CLIFF': E_CLIFF, 'E_CAP': E_CAP,
           'gv_full': sum(viol.values()), 'viol_full': viol,
           'kappa': values['kappa_upper_per_m'],
           'pack_rmin': values['pack_radius_min_lower_m'],
           'rej_cap': nrej_cap, 'rej_gv': nrej_gv}
    (HERE / 'fix11_report.json').write_text(json.dumps(rep, indent=1))
    print('FINAL', json.dumps(rep), flush=True)