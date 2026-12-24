"""F07 generic chunked SIMPLE runner: python f07_simple_generic.py <tag> [threads]

Uses wd_<tag> (full-eval workdir with vmec_attempt1 + boozmn_eq.nc) and runs
SIMPLE in 64-particle chunks under <tag>_chunks/. Merges to a 2048-row
orbit_exit_code_full.dat and writes result.json with the official score.
"""
import json, os, subprocess, sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, '/root/work/f07/eval')
import eval as E

TAG = sys.argv[1]
THREADS = int(sys.argv[2]) if len(sys.argv) > 2 else 8
WD = Path(f'/root/work/f07/eval/wd_{TAG}')
OUT = Path(f'/root/work/f07/eval/{TAG}_chunks')
OUT.mkdir(exist_ok=True)
CHUNK = 64
N = E.N_ALPHA  # 2048

wout = WD / 'vmec_attempt1' / 'wout_eq.nc'
w = E._wout(wout)
b = E.read_boundary(Path(f'/root/work/f07/eval/ref/{TAG}.json'))
sub = E.geometry(b)
b = b.scaled(E.MINOR_RADIUS / sub['minor_radius'])

import booz_xform as bx
bb = bx.Booz_xform(); bb.verbose = 0
bb.read_boozmn(str(WD / 'boozmn_eq.nc'))
i00 = int(np.flatnonzero((np.asarray(bb.xm_b) == 0) & (np.asarray(bb.xn_b) == 0))[0])
b00 = np.asarray(bb.bmnc_b)[i00]
surfs = sorted(bb.compute_surfs)
ns = bb.ns_in + 1
s = (np.asarray(surfs) + 0.5) / (ns - 1)
b00_axis = float(b00[0] - s[0] * (b00[1] - b00[0]) / (s[1] - s[0]))
field_scale = E.AXIS_FIELD / b00_axis
starts = E.alpha_starts(w, b.nfp)
print(f'tag={TAG} field_scale={field_scale:.6f} starts={starts.shape}', flush=True)

base_input = E.simple_input(field_scale)

def run_chunk(ci):
    d = OUT / f'chunk_{ci:03d}'
    d.mkdir(exist_ok=True)
    lo, hi = ci * CHUNK, (ci + 1) * CHUNK
    done_marker = d / 'DONE'
    if done_marker.exists():
        return 'cached'
    inp = base_input.replace(f'ntestpart = {N}', f'ntestpart = {CHUNK}')
    (d / 'simple.in').write_text(inp)
    np.savetxt(d / 'start.dat', starts[lo:hi], fmt='%.17e')
    link = d / 'wout.nc'
    if not link.exists():
        link.symlink_to(wout.resolve())
    env = dict(os.environ, OMP_NUM_THREADS=str(THREADS),
               GFORTRAN_UNBUFFERED_PRECONNECTED='y')
    t0 = time.time()
    with open(d / 'log.txt', 'w') as log:
        r = subprocess.run(['/root/work/f07/bin/simple.x', 'simple.in'],
                           cwd=d, stdout=log, stderr=subprocess.STDOUT,
                           env=env, timeout=7200)
    dt = time.time() - t0
    if r.returncode != 0:
        print(f'chunk {ci} FAILED rc={r.returncode} t={dt:.0f}s', flush=True)
        return 'failed'
    tab = np.loadtxt(d / 'orbit_exit_code.dat', ndmin=2)
    assert tab.shape[0] == CHUNK, f'chunk {ci}: {tab.shape}'
    done_marker.write_text(f'{dt:.1f}')
    codes = tab[:, 1].astype(int)
    print(f'chunk {ci} OK t={dt:.0f}s lost+unres={int((~(codes==0)).sum())}/{CHUNK}', flush=True)
    return 'ok'

t_start = time.time()
nchunks = N // CHUNK
for ci in range(nchunks):
    st = run_chunk(ci)
    if st == 'failed':
        print('STOPPING on failure', flush=True)
        break
    el = time.time() - t_start
    ndone = sum(1 for c in range(nchunks) if (OUT / f'chunk_{c:03d}' / 'DONE').exists())
    print(f'progress {ndone}/{nchunks} elapsed={el:.0f}s '
          f'eta={el/max(ndone,1)*(nchunks-ndone):.0f}s', flush=True)

rows = []
ok = True
for ci in range(nchunks):
    p = OUT / f'chunk_{ci:03d}' / 'orbit_exit_code.dat'
    if not p.exists():
        ok = False
        break
    tab = np.loadtxt(p, ndmin=2)
    tab[:, 0] = np.arange(ci * CHUNK + 1, (ci + 1) * CHUNK + 1)
    rows.append(tab)
if ok:
    full = np.vstack(rows)
    np.savetxt(OUT / 'orbit_exit_code_full.dat', full, fmt=['%d', '%d', '%.17e', '%.17e', '%.17e'])
    codes = full[:, 1].astype(int)
    lost = np.isin(codes, (1, 2)) & (full[:, 2] <= E.ALPHA_TIME)
    confined = codes == 0
    unresolved = ~(lost | confined)
    f_alpha = float((lost.sum() + unresolved.sum()) / N)
    half = N // 2
    groups = [float((lost | unresolved)[i*half:(i+1)*half].mean()) for i in range(2)]
    prof = E.profile_metrics(w)
    geo = E.geometry(b)
    coil = E.coil_room(wout, b.nfp)
    neo = np.atleast_2d(np.loadtxt(WD / 'neo' / 'neo_out.eq'))
    eps = float((neo[:, 1] ** (2.0/3.0)).max())
    metrics = {'aspect_ratio': geo['aspect_ratio'], 'f_alpha': f_alpha,
               'eps_eff_max': eps, 'iota_min': prof['iota_min'], 'well': prof['well'],
               'kappa_max': geo['kappa_max'], 'lgradb_min': coil['lgradb_min']}
    value, feasible, v = E.score(metrics)
    result = {'tag': TAG, 'metrics': metrics, 'violations': v, 'score': value,
              'feasible': feasible, 'f_alpha_groups': groups,
              'N_L': int(lost.sum()), 'N_U': int(unresolved.sum()),
              'exit_codes': {str(c): int((codes == c).sum()) for c in np.unique(codes)}}
    (OUT / 'result.json').write_text(json.dumps(result, indent=1))
    print('FINAL', json.dumps(result), flush=True)
else:
    print('INCOMPLETE: not all chunks finished', flush=True)
