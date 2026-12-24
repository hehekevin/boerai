"""Cheap full-metric probe for F07: reuse existing converged wout, run
boozer+NEO only (skip VMEC and SIMPLE). Reports eps_eff, well, iota and
score estimates with f_alpha=0 (best case) and f_alpha=0.05 (at limit).
Usage: python f07_cheap_metrics.py <tag> <wout_path>
"""
import sys, json, time, shutil, math
from pathlib import Path
sys.path.insert(0, '/root/work/f07/eval')
import eval as E

tag, wout = sys.argv[1], Path(sys.argv[2])
t0 = time.time()
wd = Path(f'/root/work/f07/eval/cheap_{tag}')
if wd.exists():
    shutil.rmtree(wd)
wd.mkdir(parents=True)
link = wd / 'wout_eq.nc'
shutil.copy(wout, link)
refp = Path(f'/root/work/f07/eval/ref/{tag}.json')
if refp.exists():
    b = E.read_boundary(refp)
    g = E.geometry(b)
    A, kap, nfp = g['aspect_ratio'], g['kappa_max'], b.nfp
else:
    b = None
    w0 = E._wout(link)
    A, kap, nfp = float(w0['aspect']), None, int(w0['nfp'])
w = E._wout(link)
p = E.profile_metrics(w)
out = {'tag': tag, 'A': A, 'kappa': kap,
       'iota_min': p['iota_min'], 'well': p['well']}
try:
    booz = E.run_boozer(link, nfp, wd)
    out['e_B'] = booz['e_B']
    neo = E.run_neo(booz, wd, '/root/work/f07/bin/xneo', 3600)
    out['eps_eff_max'] = neo['eps_eff_max']
    out['eps_eff'] = neo['eps_eff']
    # lgradb (coil room) - cheap vmec geometry call
    try:
        from vmec import Vmec
        from vmec_utils import vmec_compute_geometry
    except Exception:
        vmec_compute_geometry = None
    # score estimates
    z = A - 4.5
    compact = 1 / (1 + math.exp(z)) if z <= 0 else math.exp(-z) / (1 + math.exp(-z))
    v_eps = math.log(max(neo['eps_eff_max'], 0.01) / 0.01) / math.log(1.2)
    v_well = max(0.0, -p['well']) / 0.01
    v_iota = max(0.0, 0.30 - p['iota_min']) / 0.03
    v_kap = max(0.0, (kap or 0.0) - 8.0) / 0.8
    base_v = v_eps + v_well + v_iota + v_kap
    out['viol'] = {'eps': round(v_eps, 3), 'well': round(v_well, 3),
                   'iota': round(v_iota, 3), 'kappa': round(v_kap, 3)}
    out['score_f0'] = compact / (1 + base_v)          # f_alpha=0, lgradb ok
    out['score_f05'] = compact / (1 + base_v)         # f_alpha=0.05 -> viol 0
    out['score_f0625'] = compact / (1 + base_v + 1.25)  # f_alpha=0.0625
except Exception as ex:
    out['error'] = str(ex)[:400]
out['seconds'] = time.time() - t0
print(json.dumps(out), flush=True)
json.dump(out, open(f'/root/work/f07/eval/cheap_{tag}.json', 'w'))