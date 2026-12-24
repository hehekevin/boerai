"""Decompose coil0 peak field at hot spot: self vs each neighbour copy.
Also run official full-constraint self-check on fix5_out.json.
"""
import importlib.util, json, math, sys, time
from pathlib import Path
import numpy as np
import simsoptpp as sopp

HERE = Path('/root/work/f08')
spec = importlib.util.spec_from_file_location('f5', HERE / 'fix5.py')
f5 = importlib.util.module_from_spec(spec); spec.loader.exec_module(f5)
ev, ce = f5.ev, f5.ce

base = json.loads((HERE / 'fix5_out.json').read_text())
x = np.load(HERE / 'fix5_x.npy')
coefs = f5.build(x)
rot0 = np.asarray(base['coils'][0]['rotation'])

# --- official self-check ---
t0 = time.time()
tmp = HERE / '_tmp_check.json'; tmp.write_text(json.dumps(base))
data = ev.read_submission(tmp, f5.case)
details = {}
values, centers = ev.geometry(data, f5.case, f5.root, details)
ev.pack_geometry(data, f5.case, values, details)
viol = {}
for name, c in f5.case['constraints'].items():
    if name not in values: continue
    v = values[name]
    diff = v - c['threshold'] if c['sense'] == 'upper' else c['threshold'] - v
    if diff > 0: viol[name] = round(diff / c['scale'], 4)
print('GEOM viol=', json.dumps(viol), 'sum=', round(sum(viol.values()), 4), 't=', round(time.time()-t0), flush=True)
for k in ('kappa_upper_per_m', 'pack_radius_min_lower_m', 'centre_length_total_m',
          'centre_centre_distance_min_m', 'centre_plasma_distance_min_m'):
    if k in values: print(' ', k, '=', round(values[k], 4), flush=True)

# --- peak decomposition at hot section ---
C = f5.C0PEAK
C.local_full_x = np.asarray(coefs[0]).ravel()
g, gd, n, b, nd, bd = f5.frame_of(C, rot0)
# hot section index 31 (t=0.484); evaluate boundary points there
k = 31
pts = []
for d in f5.OFFSETS:
    u = f5.UV[:, 0] + d * f5.OUT[:, 0]; v = f5.UV[:, 1] + d * f5.OUT[:, 1]
    pts.append(g[f5.SECTIONS0[k]] + u[:, None] * n[f5.SECTIONS0[k]] + v[:, None] * b[f5.SECTIONS0[k]])
pts = np.stack(pts)  # (offsets, perimeter, 3)
npts = pts.reshape(-1, 3)

def bnd_from(gammas, dashes, currents):
    fld = np.asarray(sopp.biot_savart_B(np.ascontiguousarray(npts), gammas, dashes, currents)).reshape(pts.shape)
    bnd = np.tensordot(f5.LAG, fld, axes=1)
    return np.linalg.norm(bnd, axis=-1)

# self only
sg, sd, si = [], [], []
for p, wp in zip(f5.SELF_X, f5.SELF_W):
    for q, wq in zip(f5.SELF_X, f5.SELF_W):
        dn, db = f5.PACK['width_m'] * p / 2, f5.PACK['height_m'] * q / 2
        sg.append(np.ascontiguousarray(g + dn * n + db * b))
        sd.append(np.ascontiguousarray(gd + dn * nd + db * bd))
        si.append(f5.CURRENTS[0] * wp * wq / 4)
self_mag = bnd_from(sg, sd, si)
print('SELF peak at hot sec=', round(float(self_mag.max()), 3), flush=True)

# per neighbour copy contribution (vector sum matters; report each |B| and combined)
cs0 = f5.cs0
contrib = []
for (j, m), isnear in f5.NEAR.items():
    n_cells = f5.CFG['filaments']['near' if isnear else 'far']
    matrix, sign = cs0.maps[m]
    gg, dd, ii = [], [], []
    for gf, gdf, cur in ce._filaments(cs0, j, cs0.count(j, cs0.lengths[0] / f5.COUNT0), n_cells):
        gg.append(np.ascontiguousarray(gf @ matrix)); dd.append(np.ascontiguousarray(gdf @ matrix)); ii.append(sign * cur)
    fld = np.asarray(sopp.biot_savart_B(np.ascontiguousarray(npts), gg, dd, ii)).reshape(pts.shape)
    bnd = np.tensordot(f5.LAG, fld, axes=1)
    # vector field at the max-self point
    contrib.append((j, m, float(np.linalg.norm(bnd, axis=-1).max()), bnd))
contrib.sort(key=lambda z: -z[2])
print('TOP neighbour |B| at hot sec:', flush=True)
for j, m, mx, _ in contrib[:8]:
    print(f'  coil{j} map{m}: |B|={mx:.3f}', flush=True)
# total neighbour vector sum at the global max point
allg = list(sg); alld = list(sd); alli = list(si)
for j, m, mx, bnd in contrib:
    pass
tot = bnd_from(list(f5.NB_G) + sg, list(f5.NB_D) + sd, list(f5.NB_I) + si)
print('TOTAL peak at hot sec=', round(float(tot.max()), 3), flush=True)
