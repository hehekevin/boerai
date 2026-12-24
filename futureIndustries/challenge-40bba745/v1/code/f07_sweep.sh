#!/bin/bash
export PATH=/root/work/f07/bin:/usr/bin:/bin:/usr/local/bin
cd /root/work/f07/eval
PY=/root/work/f07/venv/bin/python
declare -A W=(
  [qhs_f67]=wp_qhs_f67/vmec_attempt1/wout_eq.nc
  [qaw_f75]=wd_qaw_f75/vmec_attempt1/wout_eq.nc
  [qaw_f80]=wd_qaw_f80/vmec_attempt1/wout_eq.nc
  [qhsG_m3a]=wp_qhsG_m3a/vmec_attempt1/wout_eq.nc
  [qhsG_m3b]=wp_qhsG_m3b/vmec_attempt1/wout_eq.nc
  [qhsE_h1]=wp_qhsE_h1/vmec_attempt1/wout_eq.nc
  [qhsA_f85]=wp_qhsA_f85/vmec_attempt1/wout_eq.nc
  [qhsA_f92_e2]=wp_qhsA_f92_e2/vmec_attempt1/wout_eq.nc
)
for tag in qhs_f67 qaw_f75 qaw_f80 qhsG_m3a qhsG_m3b qhsE_h1 qhsA_f85 qhsA_f92_e2; do
  $PY -I f07_cheap_metrics.py "$tag" "/root/work/f07/eval/${W[$tag]}" >> cheap_sweep.log 2>&1
done
echo SWEEPDONE >> cheap_sweep.log