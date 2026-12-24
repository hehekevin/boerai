"""F08 rotation sweep: vary coil0 uniform rotation a0, measure peak0 + emax.
Reuses fix5 cached kernels. Rotation changes BOTH self-field peak and flux error.
Usage: python rot_sweep.py [base_json]
"""
import importlib.util, json, math, sys, time
from pathlib import Path
import numpy as np
import simsoptpp as sopp

HERE = Path('/root/work/f08')
spec = importlib.util.spec_from_file_location('f5', HERE / 'fix5.py')
f5 = importlib.util.module_from_spec(spec); spec.loader.exec_module(f5)

base_path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / '_tmp_field.json'
base = json.loads(base_path.read_text())
ROT0 = np.asarray(base['coils'][0]['rotation'])  # [a0,s1,c1,s2,c2]

# ---- peak0 with variable rotation (reuse neighbour cache from fix5) ----
def peak0_rot(coefs, rot):
    C = f5.C0PEAK
    C.local_full_x = np.asarray(coefs[0]).ravel()
    g, gd, n, b, nd, bd = f5.frame_of(C, rot)
    pts = []
    for d in f5.OFFSETS:
        u = f5.UV[:, 0] + d * f5.OUT[:, 0]; v = f5.UV[:, 1] + d * f5.OUT[:, 1]
        pts.append(g[f5.SECTIONS0, None, :] + u[None, :, None] * n[f5.SECTIONS0, None, :] + v[None, :, None] * b[f5.SECTIONS0, None, :])
    pts = np.stack(pts)
    gammas, dashes, currents = list(f5.NB_G), list(f5.NB_D), list(f5.NB_I)
    for p, wp in zip(f5.SELF_X, f5.SELF_W):
        for q, wq in zip(f5.SELF_X, f5.SELF_W):
            dn, db = f5.PACK['width_m'] * p / 2, f5.PACK['height_m'] * q / 2
            gammas.append(np.ascontiguousarray(g + dn * n + db * b))
            dashes.append(np.ascontiguousarray(gd + dn * nd + db * bd))
            currents.append(f5.CURRENTS[0] * wp * wq / 4)
    field = np.asarray(sopp.biot_savart_B(np.ascontiguousarray(pts.reshape(-1, 3)), gammas, dashes, currents)).reshape(pts.shape)
    boundary = np.tensordot(f5.LAG, field, axes=1)
    return float(np.linalg.norm(boundary, axis=-1).max())

# ---- emax with variable coil0 rotation: patch field_at to use per-coil rot ----
def field_at_rot(coefs, rots, pts):
    gammas, dashes, currents = [], [], []
    for ci in range(f5.NC):
        coef = np.asarray(coefs[ci]).reshape(3, f5.NM)
        for M, sign in f5.MAPS:
            rc = f5.CURVE_F[ci]
            rc.local_full_x = (M.T @ coef).ravel()
            g, gd, n, b, nd, bd = f5.frame_of(rc, rots[ci])
            for k in range(len(f5.FW)):
                gammas.append(np.ascontiguousarray(g + f5.OFFS[k, 0] * n + f5.OFFS[k, 1] * b))
                dashes.append(np.ascontiguousarray(gd + f5.OFFS[k, 0] * nd + f5.OFFS[k, 1] * bd))
                currents.append(sign * f5.CURRENTS[ci] * f5.FW[k])
    return np.asarray(sopp.biot_savart_B(np.ascontiguousarray(pts), gammas, dashes, currents))

def emax_rot(coefs, rots):
    worst = 0.0
    for si in range(len(f5.SCEN)):
        sc = f5.SCEN[si]
        cc = []
        for ci in range(f5.NC):
            coef = np.asarray(coefs[ci]).reshape(3, f5.NM).copy()
            if sc is not None:
                R = f5.SCEN_ROT[si][ci]; cen = f5.CENTERS[ci]
                coef = R @ coef
                coef[:, 0] += cen + sc[ci, :3] - R @ cen
            cc.append(coef)
        B = field_at_rot(cc, rots, f5.s_gamma).reshape(f5.NPHI, f5.NTHETA, 3)
        J = float(sopp.integral_BdotN(np.ascontiguousarray(B), f5.s_target, f5.s_normal, 'normalized'))
        worst = max(worst, math.sqrt(2 * J))
    return worst

if __name__ == '__main__':
    x = np.load(HERE / 'fix5_x.npy') if (HERE / 'fix5_x.npy').exists() else np.zeros(f5.NC * f5.N)
    coefs = f5.build(x)
    rots = [np.asarray(c['rotation']) for c in base['coils']]
    t0 = time.time()
    print(f'base={base_path.name} x_from={"fix5_x" if (HERE/"fix5_x.npy").exists() else "zero"}', flush=True)
    for a0 in (-0.6, -0.4, -0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3, 0.4, 0.6):
        r = rots[0].copy(); r[0] = a0
        rr = [r] + rots[1:]
        pk = peak0_rot(coefs, r)
        em = emax_rot(coefs, rr)
        print(f'a0={a0:+.2f} peak0={pk:.3f} emax={em:.6f} t={time.time()-t0:.0f}', flush=True)
