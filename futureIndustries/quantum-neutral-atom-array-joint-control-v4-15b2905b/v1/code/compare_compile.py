"""Compare reference vs fast compiler CPU + RF bytes on identical plans."""
import os
for _v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_v]='1'
import sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_api.conditions import sample_condition
from prepare_api.detection import load_detector, detect
from prepare_api.baseline import plan
from prepare_api.waveforms import prepare_segments, generate_samples
from prepare_api.waveform_events import split_segments, compile_events
import fast_policy as fp

ROOT=Path(__file__).resolve().parent
det=load_detector(ROOT/'detector')

def get_plan(n=8, group=0, seed=20261221):
    rng=np.random.default_rng(seed)
    cond=sample_condition(group, rng, holdout=True, side=n)
    # simulate an initial occupancy estimate: use load_probability fill
    est=(rng.random((n,n))<cond.load_probability).astype(np.uint8)
    res=plan(est, cond.target, {'method':'H'})
    return res['sequence'], n

def time_ref(seq, n):
    t0=time.process_time()
    segs=list(prepare_segments(seq, n))
    cpu=time.process_time()-t0
    nbytes=sum(s['buffer'].nbytes for s in segs)
    play=sum(s['playback_seconds'] for s in segs)
    return cpu, nbytes, play, len(seq)

def time_fast(seq, n):
    from prepare_api.waveform_events import MAX_SEGMENT_BYTES
    t0=time.process_time()
    whole=fp._fast_compile(seq, n)
    buf=generate_samples(whole)
    cpu=time.process_time()-t0
    return cpu, buf.nbytes, whole['playback_seconds'], len(seq)

if __name__=='__main__':
    for n in (4,6,8,10):
        seq,_=get_plan(n=n)
        rc,rb,rp,nf=time_ref(seq,n)
        fc,fb,fp_,_=time_fast(seq,n)
        print(f"n={n} frames={nf:3d} | ref cpu={rc:.3f}s bytes={rb/1e6:.1f}MB play={rp*1e3:.2f}ms | fast cpu={fc:.3f}s bytes={fb/1e6:.1f}MB play={fp_*1e3:.2f}ms")