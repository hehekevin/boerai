"""Verify FastDetector matches reference detect() bit-for-bit on calibration images."""
import os
for _v in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[_v]='1'
import sys, json
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_api.detection import load_detector, detect
import fast_policy as fp

ROOT=Path(__file__).resolve().parent
det=load_detector(ROOT/'detector')
fd=fp.FastDetector(det)

# load a few calibration C-split images and compare
cal=ROOT/'calibration'
manifest=json.loads((cal/'manifest.json').read_text())
cases=[c for c in manifest['cases'] if c['split']=='C'][:40]
mismatch=0; total=0
for c in cases:
    with np.load(cal/(c['id']+'.npz')) as d:
        pix=d['pixels']; n=c['n']; sec=c['exposure_ms']/1000
    ref=detect(pix,n,sec,det)
    fast=fd.detect(pix,n,sec)
    total+=1
    if not np.array_equal(ref,fast):
        mismatch+=1
        print(f"MISMATCH {c['id']} n={n} sec={sec}: diff={int(np.sum(ref!=fast))}")
print(f"checked {total} images, mismatches={mismatch}")