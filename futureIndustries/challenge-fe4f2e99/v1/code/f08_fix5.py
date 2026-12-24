"""F08 fix5: cached-kernel coordinate descent from _tmp_field.json.
Per-eval work = numpy coefficient updates + simsoptpp Biot-Savart calls.
e^2 = sum dA (B.n_hat)^2 / sum dA |B|^2  (SquaredFlux 'normalized', verified).
Objective: emax*1000 + gv_proxy*80 + max(0, pk0-19.3)*4.
Budget 2700 s; final official-resolution geometry + accurate peak check.
"""
import os
os.environ['OMP_NUM_THREADS'] = '1'
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['MKL_NUM_THREADS'] = '1'
import importlib.util, json, math, sys, time
from pathlib import Path
import numpy as np
from numpy.polynomial.legendre import leggauss
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
import simsoptpp as sopp
from simsopt.geo import CurveXYZFourier, FrameRotation, FramedCurveCentroid, RotatedCurve

HERE = Path('/root/work/f08')
spec = importlib.util.spec_from_file_location('ev', HERE / 'eval.py')
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)
spec2 = importlib.util.spec_from_file_location('ce', HERE / 'coil_engineering.py')
ce = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(ce)
case = json.loads((HERE / 'case.json').read_text())
root = HERE / 'assets'
base = json.loads((HERE / '_tmp_field.json').read_text())
ORDER = base['order']
NM = 2 * ORDER + 1
N = 3 * NM
NC = len(base['coils'])
bank = np.load(HERE / 'assets' / 'search_scenarios.npz')['errors']
SCEN = [None] + [bank[i] for i in (0, 48, 96)]
PACK = case['winding_pack']
CFG = case['peak_field']
BASE_COEF = [np.asarray([e['x'], e['y'], e['z']]) for e in base['coils']]
ROTATIONS = [np.asarray(e['rotation']) for e in base['coils']]
CURRENTS = [e['current'] for e in base['coils']]

def Fourier(count):
    return CurveXYZFourier(count, ORDER)

def frame_of(curve, rotation):
    ang = FrameRotation(curve.quadpoints, 2, scale=1.)
    ang.local_full_x = np.asarray(rotation)
    fr = FramedCurveCentroid(curve, ang)
    g = np.asarray(fr.curve.gamma()); gd = np.asarray(fr.curve.gammadash())
    _, n, b = (np.asarray(a) for a in fr.rotated_frame())
    _, nd, bd = (np.asarray(a) for a in fr.rotated_frame_dash())
    return g, gd, n, b, nd, bd

# ---------------- symmetry maps ----------------
probe = Fourier(8)
MAPS = []
for k in range(base['nfp']):
    for flip in (False, True):
        M = np.eye(3) if (k == 0 and not flip) else RotatedCurve(probe, 2 * np.pi * k / base['nfp'], flip).rotmat
        MAPS.append((np.asarray(M), -1.0 if flip else 1.0))

# ---------------- flux cache ----------------
COUNT_F, NPHI, NTHETA, SEC = 384, 96, 48, 3
surf = ev.surface(case, root, NPHI, NTHETA)
s_gamma = np.asarray(surf.gamma()).reshape(-1, 3)
s_normal = np.asarray(surf.normal())
s_target = np.zeros((NPHI, NTHETA))
NODES, WEIGHTS = leggauss(SEC)
OFFS = np.array([[PACK['width_m'] * x / 2, PACK['height_m'] * y / 2] for x in NODES for y in NODES])
FW = np.array([wx * wy / 4 for wx in WEIGHTS for wy in WEIGHTS])
CURVE_F = [Fourier(COUNT_F) for _ in range(NC)]
SCEN_ROT = [None] + [np.stack([Rotation.from_rotvec(sc[j, 3:]).as_matrix() for j in range(NC)]) for sc in SCEN[1:]]

def filaments_of(coef, ci, count=None):
    c = CURVE_F[ci]
    c.local_full_x = np.asarray(coef).ravel()
    g, gd, n, b, nd, bd = frame_of(c, ROTATIONS[ci])
    fg = (g[:, None, :] + OFFS[None, :, 0:1] * n[:, None, :] + OFFS[None, :, 1:2] * b[:, None, :]).reshape(-1, 3)
    fd = (gd[:, None, :] + OFFS[None, :, 0:1] * nd[:, None, :] + OFFS[None, :, 1:2] * bd[:, None, :]).reshape(-1, 3)
    return fg, fd

def field_at(coefs, pts):
    gammas, dashes, currents = [], [], []
    for ci in range(NC):
        coef = np.asarray(coefs[ci]).reshape(3, NM)
        for M, sign in MAPS:
            # centroid frame is NOT covariant under flip; rebuild frame on the
            # rotated coefficients (matches official RotatedCurve + pack_filaments)
            rc = CURVE_F[ci]
            rc.local_full_x = (M.T @ coef).ravel()
            g, gd, n, b, nd, bd = frame_of(rc, ROTATIONS[ci])
            for k in range(len(FW)):
                gammas.append(np.ascontiguousarray(g + OFFS[k, 0] * n + OFFS[k, 1] * b))
                dashes.append(np.ascontiguousarray(gd + OFFS[k, 0] * nd + OFFS[k, 1] * bd))
                currents.append(sign * CURRENTS[ci] * FW[k])
    return np.asarray(sopp.biot_savart_B(np.ascontiguousarray(pts), gammas, dashes, currents))

def e_scenario(coefs, si):
    sc = SCEN[si]
    cc = []
    for ci in range(NC):
        coef = np.asarray(coefs[ci]).reshape(3, NM).copy()
        if sc is not None:
            R = SCEN_ROT[si][ci]
            cen = CENTERS[ci]
            coef = R @ coef
            coef[:, 0] += cen + sc[ci, :3] - R @ cen
        cc.append(coef)
    B = field_at(cc, s_gamma).reshape(NPHI, NTHETA, 3)
    J = float(sopp.integral_BdotN(np.ascontiguousarray(B), s_target, s_normal, 'normalized'))
    return math.sqrt(2 * J)

CENTERS = []
for ci in range(NC):
    CURVE_F[ci].local_full_x = BASE_COEF[ci].ravel()
    CENTERS.append(np.asarray(CURVE_F[ci].centroid()))

def emax_of(coefs):
    return max(e_scenario(coefs, si) for si in range(len(SCEN)))

# ---------------- peak0 cache ----------------
def pack_dict(d):
    return dict(d, stellsym=True, coils=[dict(row, width_m=PACK['width_m'], height_m=PACK['height_m']) for row in d['coils']])

cs0 = ce.CoilSet(pack_dict(base))
spacing = CFG['quad_spacing_fraction_of_first_offset'] * CFG['offsets_fraction_of_min_side'][0] * min(PACK['width_m'], PACK['height_m'])
COUNT0 = cs0.count(0, spacing, multiple=2 * CFG['sections_per_coil'])
NSEC = CFG['sections_per_coil']
SECTIONS0 = np.arange(NSEC) * (COUNT0 // NSEC)
centre_tree = cKDTree(cs0.curve(0, 512).gamma())
NEAR = {}
for j, m in cs0.copies():
    other = cs0.curve(j, 512).gamma() @ cs0.maps[m][0]
    NEAR[(j, m)] = float(centre_tree.query(other)[0].min()) < CFG['near_distance_m']
NB_G, NB_D, NB_I = [], [], []
for j, m in cs0.copies():
    if j == 0 and m == 0: continue
    n_cells = CFG['filaments']['near' if NEAR[(j, m)] else 'far']
    matrix, sign = cs0.maps[m]
    for g, gd, cur in ce._filaments(cs0, j, cs0.count(j, cs0.lengths[0] / COUNT0), n_cells):
        NB_G.append(np.ascontiguousarray(g @ matrix)); NB_D.append(np.ascontiguousarray(gd @ matrix)); NB_I.append(sign * cur)
# NOTE: ce._filaments returns per-filament arrays already (one entry per Gauss node pair)
UV, OUT = ce.perimeter(PACK['width_m'], PACK['height_m'], CFG['points_per_side'])
OFFSETS = np.asarray(CFG['offsets_fraction_of_min_side']) * min(PACK['width_m'], PACK['height_m'])
LAG = ce._lagrange_at_zero(OFFSETS)
C0PEAK = Fourier(COUNT0)
SELF_X, SELF_W = leggauss(CFG['filaments']['self'])

def peak0(coefs):
    C0PEAK.local_full_x = np.asarray(coefs[0]).ravel()
    g, gd, n, b, nd, bd = frame_of(C0PEAK, ROTATIONS[0])
    pts = []
    for d in OFFSETS:
        u = UV[:, 0] + d * OUT[:, 0]; v = UV[:, 1] + d * OUT[:, 1]
        pts.append(g[SECTIONS0, None, :] + u[None, :, None] * n[SECTIONS0, None, :] + v[None, :, None] * b[SECTIONS0, None, :])
    pts = np.stack(pts)
    gammas, dashes, currents = list(NB_G), list(NB_D), list(NB_I)
    for p, wp in zip(SELF_X, SELF_W):
        for q, wq in zip(SELF_X, SELF_W):
            dn, db = PACK['width_m'] * p / 2, PACK['height_m'] * q / 2
            gammas.append(np.ascontiguousarray(g + dn * n + db * b))
            dashes.append(np.ascontiguousarray(gd + dn * nd + db * bd))
            currents.append(CURRENTS[0] * wp * wq / 4)
    field = np.asarray(sopp.biot_savart_B(np.ascontiguousarray(pts.reshape(-1, 3)), gammas, dashes, currents)).reshape(pts.shape)
    boundary = np.tensordot(LAG, field, axes=1)
    return float(np.linalg.norm(boundary, axis=-1).max())

# ---------------- geometry proxy ----------------
GCOUNT = 2048
GCURVES = [Fourier(GCOUNT) for _ in range(NC)]
SURF_G = ev.surface(case, root, 256, 64)
SG_PTS = SURF_G.gamma().reshape(-1, 3)
SG_TREE = cKDTree(SG_PTS)
FLIP1 = np.array([1, -1, -1]); ROTM = np.array([[-1.0, 0, 0], [0, -1.0, 0], [0, 0, 1.0]])

def geom_proxy(coefs):
    gammas = []
    ks = []; lengths = []; rmin = 1e9
    for ci in range(NC):
        c = GCURVES[ci]
        c.local_full_x = np.asarray(coefs[ci]).ravel()
        g = c.gamma(); gammas.append(g)
        ks.append(float(max(c.kappa())))
        lengths.append(float(np.mean(np.linalg.norm(c.gammadash(), axis=1))))
        rmin = min(rmin, float(np.hypot(g[:, 0], g[:, 1]).min()))
    allg = []
    for g in gammas:
        allg.append(g); allg.append(g * FLIP1)
        rot = g @ ROTM
        allg.append(rot); allg.append(rot * FLIP1)
    cc = float('inf')
    for i in range(len(allg)):
        tree = cKDTree(allg[i])
        for j in range(i):
            cc = min(cc, float(tree.query(allg[j])[0].min()))
    csd = min(float(SG_TREE.query(g)[0].min()) for g in allg)
    return {'minR': rmin, 'kappa': max(ks), 'length': sum(lengths), 'cc': cc, 'plasma': csd}

def gv_of(gm):
    return (max(0.0, 2.911 - gm['minR']) / 0.05
            + max(0.0, gm['kappa'] - 0.548) / 0.01
            + max(0.0, gm['length'] - 199.0) / 2.0
            + max(0.0, 0.90 - gm['cc']) / 0.01
            + max(0.0, 2.80 - gm['plasma']) / 0.05)

def build(x):
    coefs = [BASE_COEF[ci] + x[ci * N:(ci + 1) * N].reshape(3, NM) for ci in range(NC)]
    return coefs

def coefs_to_json(coefs):
    d = json.loads(json.dumps(base))
    for ci in range(NC):
        for k in range(3):
            d['coils'][ci]['xyz'[k]] = np.asarray(coefs[ci])[k].tolist()
    return d

def evaluate(x, with_peak=True):
    coefs = build(x)
    em = emax_of(coefs)
    gm = geom_proxy(coefs)
    gv = gv_of(gm)
    pk = peak0(coefs) if with_peak else None
    return em, gv, pk, gm

def obj(x):
    try:
        em, gv, pk, gm = evaluate(x)
    except Exception:
        return 1e4 + float(np.sum(x * x)) * 100
    return em * 1000 + gv * 80 + max(0.0, pk - 19.3) * 4.0 + 0.001 * float(np.sum(x * x))

def save_best(best):
    coefs = build(best[1])
    out = coefs_to_json(coefs)
    tmp = HERE / 'fix5_out.tmp'
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(HERE / 'fix5_out.json')
    np.save(HERE / 'fix5_x.npy', best[1])
    (HERE / 'fix5_obj.txt').write_text(f'{best[0]:.6f}')

if __name__ == '__main__':
    import threading
    # watchdog: hard-exit after 3300 s so incremental saves are the deliverable
    def _wd():
        time.sleep(3300)
        os._exit(3)
    threading.Thread(target=_wd, daemon=True).start()
    t0 = time.time()
    x0 = np.zeros(NC * N)
    # verify e formula against official SquaredFlux once
    coefs0 = build(x0)
    e_fast = emax_of(coefs0)
    d0 = coefs_to_json(coefs0)
    tmp = HERE / '_tmp_fix5.json'; tmp.write_text(json.dumps(d0))
    data = ev.read_submission(tmp, case)
    from simsopt.field import BiotSavart, Coil, Current
    from simsopt.objectives import SquaredFlux
    s = ev.surface(case, root, NPHI, NTHETA)
    _, _, cs = ev.reconstruct(data, COUNT_F)
    nomc = [ev.materialize(c, data['order'], COUNT_F) for c in cs]
    centers = [np.asarray(c.centroid()) for c in nomc]
    act = [ev.materialize(c, data['order'], COUNT_F) for c in cs]
    cc = []
    for curve, orig in zip(act, cs):
        fils = ev.pack_filaments(curve, orig.pack_rotation, case, SEC)
        cc.extend(Coil(f, Current(orig.current.get_value() * f.quadrature_weight)) for f in fils)
    b = BiotSavart(cc); flux = SquaredFlux(s, b, definition='normalized')
    for j in range(len(cs)): act[j].local_full_x = nomc[j].local_full_x
    e_off = math.sqrt(2 * float(flux.J()))
    print(f'CHECK e_fast={e_fast:.8f} e_official_nominal={e_off:.8f} ratio={e_fast/e_off:.6f}', flush=True)
    e0, gv0, pk0, gm0 = evaluate(x0)
    print(f'start emax={e0:.6f} gv={gv0:.4f} pk0={pk0:.3f} t={time.time()-t0:.0f}', flush=True)
    best = (obj(x0), x0.copy())
    save_best(best)
    rng = np.random.default_rng(51)
    idx = [0 * N + k * NM + j for k in range(3) for j in range(0, 9)]
    idx += [ci * N + k * NM + j for ci in (1, 2, 3) for k in range(3) for j in range(0, 4)]
    step = 0.01
    it = 0
    while time.time() - t0 < 2700:
        it += 1
        improved = False
        for i in rng.permutation(idx):
            for sgn in (1, -1):
                x = best[1].copy(); x[i] += sgn * step
                val = obj(x)
                if val < best[0] - 1e-6:
                    best = (val, x); improved = True
                    save_best(best)
                    e, gv, pk, gm = evaluate(x)
                    print(f'it{it} obj={val:.4f} emax={e:.6f} gv={gv:.3f} pk0={pk:.3f} t={time.time()-t0:.0f}', flush=True)
                    break
        if not improved:
            step *= 0.6
            if step < 0.001:
                step = 0.01
    x = best[1]
    coefs = build(x)
    out = coefs_to_json(coefs)
    (HERE / 'fix5_out.json').write_text(json.dumps(out, indent=1))
    e, gv, pk, gm = evaluate(x)
    tmp = HERE / '_tmp_fix5.json'; tmp.write_text(json.dumps(out))
    data = ev.read_submission(tmp, case)
    details = {}
    values, centers = ev.geometry(data, case, root, details)
    ev.pack_geometry(data, case, values, details)
    viol = {}
    for name, c in case['constraints'].items():
        if name not in values: continue
        v = values[name]
        diff = v - c['threshold'] if c['sense'] == 'upper' else c['threshold'] - v
        if diff > 0: viol[name] = diff / c['scale']
    rep = {'obj': best[0], 'emax': e, 'gv_proxy': gv, 'pk0_coarse': pk,
           'gv_full': sum(viol.values()), 'viol_full': viol,
           'kappa': values['kappa_upper_per_m'], 'pack_rmin': values['pack_radius_min_lower_m']}
    (HERE / 'fix5_report.json').write_text(json.dumps(rep, indent=1))
    print('FINAL', json.dumps(rep), flush=True)