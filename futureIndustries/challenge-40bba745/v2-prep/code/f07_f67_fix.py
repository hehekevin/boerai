"""F07 qhs_f67: the compact QH candidate (A=4.4977, already inside the 4.5 gate).

Two blockers, solved in order:
  1. Boozer transform not resolved (e_B=5.9e-4 > BOOZ_VALID=1e-4) because the
     stock resolution MPOL=13/NTOR=12 gives mboz=26/nboz=24, too coarse for this
     strongly shaped boundary.  Raise MPOL/NTOR (and the quadrature grid with it)
     until e_B drops below tolerance.
  2. well = -0.170 (deep anti-well).  Only worth attacking AFTER f_alpha is
     confirmed, because the m2_160 lesson was that a great cheap score with
     f_alpha=0.22 is worth less than the already-submitted 0.027776.

So this script: high-res VMEC -> Boozer -> NEO (eps) -> a SHORT SIMPLE probe
(128 orbits) to measure f_alpha early.  Full 2048 only if the probe passes.
"""
import sys, json, time, math, shutil, os, subprocess
from pathlib import Path
import numpy as np

sys.path.insert(0, '/root/work/f07/eval')
import eval as E

EV = Path('/root/work/f07/eval')
CFG = EV / 'ref/qhs_f67.json'


def vmec_input_hires(b, attempt, mpol, ntor, ntheta):
    """Same as E.vmec_input but with an explicit poloidal/toroidal resolution."""
    txt = E.vmec_input(b, attempt)
    txt = txt.replace(f'MPOL = {E.vmec_resolution(b)[0]}, NTOR = {E.vmec_resolution(b)[1]}',
                      f'MPOL = {mpol}, NTOR = {ntor}')
    txt = txt.replace(f'NTHETA = {E.VMEC_NTHETA}, NZETA = {E.VMEC_NZETA}',
                      f'NTHETA = {ntheta}, NZETA = {ntheta}')
    return txt


def run_vmec_hires(b, wd, budget, mpol, ntor, ntheta):
    """E.run_vmec with the resolution knobs overridden (monkey-patch, restored)."""
    old_res, old_grid = E.vmec_resolution, (E.VMEC_NTHETA, E.VMEC_NZETA)
    E.vmec_resolution = lambda bb: (mpol, ntor)
    E.VMEC_NTHETA = E.VMEC_NZETA = ntheta
    try:
        return E.run_vmec(b, wd, shutil.which('xvmec2000'), budget)
    finally:
        E.vmec_resolution = old_res
        E.VMEC_NTHETA, E.VMEC_NZETA = old_grid


def boozer_hires(wout, nfp, wd, mboz, nboz):
    """E.run_boozer with an explicit Boozer truncation (default is 2*mpol)."""
    import booz_xform as bx
    b = bx.Booz_xform()
    b.verbose = 0
    b.read_wout(str(wout))
    ns = b.ns_in + 1
    neo = E.neo_surfaces(ns)
    surfs = sorted(set([0, 1] + neo))
    b.compute_surfs = surfs
    b.mboz, b.nboz = mboz, nboz
    t0 = time.time()
    b.run()
    i00 = int(np.flatnonzero((np.asarray(b.xm_b) == 0) & (np.asarray(b.xn_b) == 0))[0])
    b00 = np.asarray(b.bmnc_b)[i00]
    s = (np.asarray(surfs) + 0.5) / (ns - 1)
    b00_axis = float(b00[0] - s[0] * (b00[1] - b00[0]) / (s[1] - s[0]))
    e_b = max(E.boozer_error(b, jb, js, nfp, 4 * mboz) for jb, js in enumerate(surfs)) / b00_axis
    path = wd / 'boozmn_eq.nc'
    b.write_boozmn(str(path))
    return {'boozmn': path, 'B00_axis': b00_axis, 'e_B': e_b,
            'mboz': mboz, 'nboz': nboz, 'seconds': time.time() - t0,
            'neo_js': [j + 2 for j in neo]}


def simple_probe(wout, booz, nfp, wd, tag, nrows=128):
    """Short SIMPLE run: enough rows to see whether f_alpha is near 0.05 or 0.22."""
    b = E.read_boundary(CFG)
    sub = E.geometry(b)
    b = b.scaled(E.MINOR_RADIUS / sub['minor_radius'])
    w = E._wout(wout)
    field_scale = E.AXIS_FIELD / booz['B00_axis']
    starts = E.alpha_starts(w, b.nfp)
    d = wd / f'probe_{tag}'
    d.mkdir(exist_ok=True)
    inp = E.simple_input(field_scale).replace(f'ntestpart = {E.N_ALPHA}', f'ntestpart = {nrows}')
    (d / 'simple.in').write_text(inp)
    np.savetxt(d / 'start.dat', starts[:nrows], fmt='%.17e')
    link = d / 'wout.nc'
    if not link.exists():
        link.symlink_to(Path(wout).resolve())
    env = dict(os.environ, OMP_NUM_THREADS='12', GFORTRAN_UNBUFFERED_PRECONNECTED='y')
    t0 = time.time()
    with open(d / 'log.txt', 'w') as log:
        subprocess.run(['/root/work/f07/bin/simple.x', 'simple.in'], cwd=d,
                       stdout=log, stderr=subprocess.STDOUT, env=env, timeout=5400)
    f = d / 'orbit_exit_code.dat'
    if not f.exists():
        return {'error': 'no orbit_exit_code.dat', 'seconds': time.time() - t0}
    # Official semantics (eval.py:688-704): col0 = 1-based orbit index,
    # col1 = exit code, col2 = exit time.  lost = code in {1,2} AND t <= ALPHA_TIME;
    # confined = code 0; everything else is unresolved and ALSO counts against us.
    a = np.loadtxt(f, ndmin=2)
    codes = a[:, 1].astype(int)
    lost = np.isin(codes, (1, 2)) & (a[:, 2] <= E.ALPHA_TIME)
    confined = codes == 0
    unresolved = ~(lost | confined)
    n = a.shape[0]
    bad = int(lost.sum() + unresolved.sum())
    return {'rows': int(n), 'N_L': int(lost.sum()), 'N_U': int(unresolved.sum()),
            'bad': bad, 'f_alpha': bad / n,
            'exit_codes': {str(c): int((codes == c).sum()) for c in np.unique(codes)},
            'field_scale': field_scale, 'seconds': time.time() - t0}


def main():
    b0 = E.read_boundary(CFG)
    g = E.geometry(b0)
    print(json.dumps({'tag': 'qhs_f67', 'A': g['aspect_ratio'],
                      'minor': g['minor_radius'], 'kappa': g['kappa_max']}), flush=True)
    b = b0.scaled(E.MINOR_RADIUS / g['minor_radius'])

    # Resolution ladder: stock (13,12) failed at e_B=5.9e-4.  Escalate.
    LADDER = [(18, 16, 128), (24, 20, 160)]
    for mpol, ntor, ntheta in LADDER:
        tag = f'm{mpol}n{ntor}'
        wd = EV / f'f67_{tag}'
        wd.mkdir(exist_ok=True)
        rec = {'tag': tag, 'mpol': mpol, 'ntor': ntor, 'ntheta': ntheta,
               'A': g['aspect_ratio']}
        try:
            t0 = time.time()
            v = run_vmec_hires(b, wd, 2400, mpol, ntor, ntheta)
            wout = wd / 'wout_eq.nc'
            if Path(v['wout']) != wout:
                shutil.copy(v['wout'], wout)
            p = E.profile_metrics(v['wout_data'])
            rec.update(ns=v.get('ns'), well=p['well'], iota_min=p['iota_min'],
                       vmec_s=time.time() - t0)
            bz = boozer_hires(wout, b.nfp, wd, 2 * mpol, 2 * ntor)
            rec.update(e_B=bz['e_B'], B00_axis=bz['B00_axis'], booz_s=bz['seconds'])
            if bz['e_B'] > E.BOOZ_VALID:
                rec['error'] = 'Boozer still unresolved'
                print(json.dumps(rec), flush=True)
                json.dump(rec, open(EV / f'f67_{tag}.json', 'w'))
                continue
            neo = E.run_neo(bz, wd, '/root/work/f07/bin/xneo', 3600)
            rec['eps_eff_max'] = neo['eps_eff_max']
            pr = simple_probe(wout, bz, b.nfp, wd, tag)
            rec['probe'] = pr
            if 'f_alpha' in pr:
                fa = pr['f_alpha']
                z = rec['A'] - 4.5
                compact = 1 / (1 + math.exp(z)) if z <= 0 else math.exp(-z) / (1 + math.exp(-z))
                veps = math.log(max(rec['eps_eff_max'], 0.01) / 0.01) / math.log(1.2)
                vwell = max(0, -rec['well']) / 0.01
                viota = max(0, 0.30 - rec['iota_min']) / 0.03
                vfa = max(0, fa - 0.05) / 0.01
                rec['score_now'] = compact / (1 + veps + vwell + viota + vfa)
                rec['score_if_well_fixed'] = compact / (1 + veps + viota + vfa)
                rec['v'] = {'eps': veps, 'well': vwell, 'iota': viota, 'fa': vfa}
        except Exception as ex:
            rec['error'] = str(ex)[:300]
        print(json.dumps(rec), flush=True)
        json.dump(rec, open(EV / f'f67_{tag}.json', 'w'))
        if 'probe' in rec and rec['probe'].get('f_alpha', 1) < 0.10:
            print('F_ALPHA_OK_STOP_LADDER', flush=True)
            break
    print('F67FIXDONE', flush=True)


if __name__ == '__main__':
    main()