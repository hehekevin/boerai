"""Locate coil0 peak-field hot spot: per-section boundary |B| profile.
Reuses fix5 peak0 kernel but returns the full (sections, perimeter) map.
"""
import importlib.util, json, sys, time
from pathlib import Path
import numpy as np
import simsoptpp as sopp

HERE = Path('/root/work/f08')
spec = importlib.util.spec_from_file_location('f5', HERE / 'fix5.py')
f5 = importlib.util.module_from_spec(spec); spec.loader.exec_module(f5)

base = json.loads((HERE / 'fix5_out.json').read_text())
x = np.load(HERE / 'fix5_x.npy')
coefs = f5.build(x)
rot0 = np.asarray(base['coils'][0]['rotation'])

C = f5.C0PEAK
C.local_full_x = np.asarray(coefs[0]).ravel()
g, gd, n, b, nd, bd = f5.frame_of(C, rot0)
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
mag = np.linalg.norm(boundary, axis=-1)  # (nsec, perimeter)
per_sec = mag.max(axis=1)
nsec = len(per_sec)
print('nsec=', nsec, 'global_peak=', round(float(mag.max()), 3))
# top 8 sections
order = np.argsort(per_sec)[::-1][:8]
for k in order:
    t = k / nsec
    pt = g[f5.SECTIONS0[k]]
    R = float(np.hypot(pt[0], pt[1])); Z = float(pt[2])
    kap = float(C.kappa()[f5.SECTIONS0[k]]) if hasattr(C, 'kappa') else -1
    print(f'sec={k:3d} t={t:.3f} peak={per_sec[k]:.3f} R={R:.3f} Z={Z:.3f} kappa={kap:.4f}')
# curvature profile of coil0
kap = np.asarray(C.kappa())
print('kappa max=', round(float(kap.max()), 4), 'at t=', round(int(np.argmax(kap)) / len(kap), 3))
# where is peak relative to kappa max
print('peak section t=', round(int(np.argmax(per_sec)) / nsec, 3))
np.save(HERE / 'peak0_profile.npy', per_sec)
