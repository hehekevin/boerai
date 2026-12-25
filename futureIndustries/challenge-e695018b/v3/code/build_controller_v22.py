#!/usr/bin/env python3
"""F09 v1: hand-built feedback controller ONNX (no torch needed).

Strategy:
- Keep Ip at 10.5 MA, rho_NBI 0.40, rho_EC 0.45 (nominal).
- Gas puff: hold 0.9e22 until t=25, then ramp down to 0.3e22 by t=40
  (density falls -> Greenwald margin + lower P_LH; fusion still strong).
- P_NBI: nominal 33 MW; if P_SOL/P_LH proxy margin low, hold high.
  After t=60 reduce toward 20 MW only when margin comfortable.
- P_EC: feedback on q_min: target q_min>=1.08. EC at rho 0.45 drives
  local current raising q_min. If q_min < 1.05 -> P_EC 20; if > 1.15 -> 8.
- Tungsten event (P_rad jump): boost P_NBI to 33 and P_EC to 20 for
  15 s to keep H-mode and q_min up; memory slot tracks event.

Memory layout (64):
 0: event_detected (0/1)
 1: event_time
 2: filtered q_min
 3: filtered P_rad baseline (slow EMA)
 4: filtered margin P_SOL/P_LH
 5: filtered fgw
 6..: spare
"""
import json
import sys
from pathlib import Path
import numpy as np
import onnx
from onnx import helper, numpy_helper, TensorProto

RES = Path(__file__).resolve().parent / 'environment'
sys.path.insert(0, str(RES))
from interface import read_interface, validate_model

spec = read_interface(RES / 'interface.json')
case = json.loads((RES / 'case.json').read_text())

nodes = []
inits = []
_n = [0]

_seen = {}
def const(name, value, dtype=np.float32):
    if name in _seen:
        return name
    _seen[name] = True
    t = numpy_helper.from_array(np.asarray(value, dtype=dtype), name)
    inits.append(t)
    return name

def node(op, inputs, outputs, **attrs):
    _n[0] += 1
    name = f'{op}_{_n[0]}'
    outs = [f'{name}_{i}' for i in range(outputs)] if isinstance(outputs, int) else outputs
    nodes.append(helper.make_node(op, inputs, outs, name=name, **attrs))
    return outs[0] if len(outs) == 1 else outs

def C(v):
    name = f'c{len(inits)}'
    const(name, v)
    return name


_c1cache = {}
def C1(v):
    """[1,1] constant for Concat paths."""
    key = float(v)
    if key in _c1cache:
        return _c1cache[key]
    name = f'c1_{len(inits)}'
    const(name, [[v]])
    _c1cache[key] = name
    return name

def clip(x, lo, hi):
    return node('Clip', [x, C(lo), C(hi)], 1)

# ---- inputs
obs = 'observation'   # [1,25]
state = 'state'       # [1,64]

def col(i):
    # gather column i of obs -> [1,1]
    idx = const(f'idx{i}', [i], np.int64)
    return node('Gather', [obs, idx], 1, axis=1)

t      = col(0)    # s
Pfus   = col(1)    # W
Wth    = col(2)    # J
nline  = col(5)    # m^-3
fgw    = col(6)
qmin   = col(13)
q95    = col(14)
betaN  = col(15)
li3    = col(16)
Prad   = col(18)   # W (negative of radiation? row value = -(P_rad...) so negative)
apIp   = col(19)
apNBI  = col(20)   # MW
apRNBI = col(21)
apEC   = col(22)   # MW
apREC  = col(23)
apGas  = col(24)   # particles/s

def st(i):
    idx = const(f'sidx{i}', [i], np.int64)
    return node('Gather', [state, idx], 1, axis=1)

# ---- EMA filters (alpha=0.2 per 1s step)
def ema(x, prev, alpha=0.2):
    a = C(alpha)
    d = node('Sub', [x, prev], 1)
    dd = node('Mul', [d, a], 1)
    return node('Add', [prev, dd], 1)

qmin_f = ema(qmin, st(2), 0.25)
fgw_f  = ema(fgw, st(5), 0.25)
# fast density filter (slot 6) for the L-H margin proxy
n_unit = node('Div', [nline, C(1e19)], 1)   # store n/1e19 (memory bound 100)
n_f = ema(n_unit, st(6), 0.45)

# radiation magnitude (P_rad observation is positive); init baseline 0 on first call
Prad_abs = node('Abs', [Prad], 1)
first = node('Less', [t, C(0.5)], 1)
Prad_prev = node('Where', [first, C(0.0), st(3)], 1)
# slow baseline EMA alpha=0.02, stored in MW (state bound 100)
Prad_abs_mw = node('Div', [Prad_abs, C(1e6)], 1)
Prad_prev_mw = node('Div', [Prad_prev, C(1e6)], 1)
Prad_base_mw = ema(Prad_abs_mw, Prad_prev_mw, 0.02)
Prad_base = node('Mul', [Prad_base_mw, C(1e6)], 1)
# event: Prad_abs > 1.5*baseline + 5MW and t>25
ratio = node('Div', [Prad_abs, node('Add', [Prad_base, C(1e6)], 1)], 1)
ev_cond1 = node('Greater', [ratio, C(1.35)], 1)
ev_cond2 = node('Greater', [t, C(25.0)], 1)
ev_new = node('And', [ev_cond1, ev_cond2], 1)
# suppress event detection on the very first call (baseline not yet seeded)
ev_new = node('And', [ev_new, node('Not', [first], 1)], 1)
ev_prev = st(0)
ev_prev_b = node('Greater', [ev_prev, C(0.5)], 1)
ev_any = node('Or', [ev_new, ev_prev_b], 1)
ev_f = node('Cast', [ev_any], 1, to=TensorProto.FLOAT)
ev_time_new = node('Where', [ev_new, t, st(1)], 1)
# keep first event time: if prev>0 keep prev
ev_time = node('Where', [ev_prev_b, st(1), ev_time_new], 1)
# within 15s after event?
dt_ev = node('Sub', [t, ev_time], 1)
ev_active_b = node('And', [ev_any, node('Less', [dt_ev, C(30.0)], 1)], 1)
ev_active = node('Cast', [ev_active_b], 1, to=TensorProto.FLOAT)

# ---- online L-H margin proxy  m_hat = P_SOL_hat / P_LH_hat
# P_LH (Martin) = 3.172874e-7 * n_line^0.717   [W]
# P_SOL ~= P_fus/5 + P_NBI_abs + P_EC_abs - P_rad
n_scaled = n_f                                  # already n/1e19, O(5)
n_pow = node('Pow', [n_scaled, C(0.717)], 1)
plh_mw = node('Mul', [n_pow, C(13.3183)], 1)       # 3.172874e-7*1e19^0.717/1e6
pfus_mw = node('Div', [Pfus, C(1e6)], 1)
psol_mw = node('Add', [node('Div', [pfus_mw, C(5.0)], 1),
                       node('Add', [apNBI, apEC], 1)], 1)
psol_mw = node('Sub', [psol_mw, Prad_abs_mw], 1)
# conservative: absorbed powers are ~0.92 of applied, so subtract 3 MW
psol_mw = node('Sub', [psol_mw, C(3.0)], 1)
mhat = node('Div', [psol_mw, node('Max', [plh_mw, C(1.0)], 1)], 1)


# ---- gas schedule: 0.9e22 until 25s, ramp to 0.25e22 by 45s, hold
# gas = 0.9e22 - 0.65e22 * clip((t-25)/20, 0, 1)
tt = node('Sub', [t, C(30.0)], 1)
tt = node('Div', [tt, C(20.0)], 1)
tt = clip(tt, 0.0, 1.0)
gas_drop = node('Mul', [tt, C(0.22e22)], 1)
gas_cmd = node('Sub', [C(0.9e22), gas_drop], 1)
# during event modest gas boost (W dilution) but respect fgw: +0.25e22 only if fgw_f<0.72
gas_boost_ok = node('Less', [fgw_f, C(0.72)], 1)
gas_boost = node('Mul', [ev_active, C(0.15e22)], 1)
gas_boost = node('Where', [gas_boost_ok, gas_boost, C(0.0)], 1)
gas_cmd = node('Add', [gas_cmd, gas_boost], 1)
# hard fgw guard: if fgw_f > 0.80 cut gas to 0.2e22
fgw_hi = node('Greater', [fgw_f, C(0.78)], 1)
gas_cmd = node('Where', [fgw_hi, C(0.2e22), gas_cmd], 1)
gas_cmd = clip(gas_cmd, 0.0, 3e22)
# L-H critical guard: full power still not enough -> density must fall fast
# Latched L-H guard.  v10 released at mhat>1.06 and oscillated straight back
# into violation (scenario 02, t=84/92/104).  Trigger only on a REAL dip so that
# healthy discharges (scenario 01, min margin 1.09) are never throttled.
lh_crit = node('Less', [mhat, C(0.96)], 1)
lh_rel  = node('Greater', [mhat, C(1.14)], 1)
latch_prev = node('Greater', [st(7), C(0.5)], 1)
latch_on = node('Or', [lh_crit, node('And', [latch_prev, node('Not', [lh_rel], 1)], 1)], 1)
latch_f = node('Cast', [latch_on], 1, to=TensorProto.FLOAT)
gas_cmd = node('Where', [latch_on, C(0.05e22), gas_cmd], 1)

# ---- P_EC feedback on q_min (target 1.10)
# P_EC = clip(12 + 40*(1.10 - qmin_f), 4, 20)
err_q = node('Sub', [C(1.12), qmin_f], 1)
pec_fb = node('Mul', [err_q, C(40.0)], 1)
pec_fb = node('Add', [pec_fb, C(8.0)], 1)
pec_fb = clip(pec_fb, 4.0, 20.0)
# event boost + preemptive on rising radiation (ratio>1.15 -> EC>=18)
pre = node('Greater', [ratio, C(1.15)], 1)
pec_pre = node('Where', [pre, C(18.0), pec_fb], 1)
pec_cmd = node('Add', [pec_pre, node('Mul', [ev_active, C(20.0)], 1)], 1)
pec_cmd = clip(pec_cmd, 4.0, 20.0)

# ---- P_NBI: hold 33 whole discharge unless very safe late (t>85, no event, fgw<0.72, qmin>1.10)
late = node('Greater', [t, C(85.0)], 1)
noev = node('Not', [ev_any], 1)
safe1 = node('And', [late, noev], 1)
safe2 = node('And', [safe1, node('Less', [fgw_f, C(0.72)], 1)], 1)
safe3 = node('And', [safe2, node('Greater', [qmin_f, C(1.10)], 1)], 1)
nbi_cmd = node('Where', [safe3, C(26.0), C(33.0)], 1)
# mid-discharge reduction (v5's high-Q move) but ONLY with L-H headroom
mid = node('Greater', [t, C(60.0)], 1)
mid1 = node('And', [mid, noev], 1)
mid2 = node('And', [mid1, node('Less', [fgw_f, C(0.72)], 1)], 1)
mid3 = node('And', [mid2, node('Greater', [qmin_f, C(1.09)], 1)], 1)
# require m_hat > 1.30 to allow the drop (v6 min m_hat ~1.10 at n=5.1e19)
mid4 = node('And', [mid3, node('Greater', [mhat, C(1.30)], 1)], 1)
nbi_cmd = node('Where', [mid4, C(30.0), nbi_cmd], 1)
q_low = node('Less', [qmin_f, C(1.06)], 1)
nbi_cmd = node('Where', [q_low, C(33.0), nbi_cmd], 1)
# ---- L-H guard: if margin thin, force full auxiliary power
lh_thin = node('Less', [mhat, C(1.12)], 1)
nbi_cmd = node('Where', [lh_thin, C(33.0), nbi_cmd], 1)
pec_cmd = node('Where', [lh_thin, C(20.0), pec_cmd], 1)

# ---- Ip: hold 10.5; if q95 < 3.05 raise slightly toward 11 (rate 0.1/s anyway)
ip_cmd = C(10.5)
q95_low = node('Less', [q95, C(3.05)], 1)
ip_cmd2 = node('Where', [q95_low, C(11.0), ip_cmd], 1)
# qmin low also benefits from higher Ip? higher Ip lowers q. keep 10.5 unless q95 low.
ip_cmd = ip_cmd2

# ---- commands concat [1,6]
cmd = node('Concat', [ip_cmd, nbi_cmd, C1(0.40), pec_cmd, C1(0.45), gas_cmd], 1, axis=1)
cmd = node('Identity', [cmd], ['command'])

# ---- next state: scatter updates into state via concat of slices
# slots: 0 ev_f, 1 ev_time, 2 qmin_f, 3 Prad_base, 4 spare(0), 5 fgw_f, 6..63 keep
s0_6 = node('Concat', [ev_f, ev_time, qmin_f, Prad_base_mw, C1(0.0), fgw_f, n_f, latch_f], 1, axis=1)
# tail state[7:64]
sidx6 = const('tailstart8', [8], np.int64)
sidx64 = const('sidx64', [64], np.int64)
sax1 = const('sax1', [1], np.int64)
tail = node('Slice', [state, sidx6, sidx64, sax1], 1)
ns = node('Concat', [s0_6, tail], ['next_state'], axis=1)

graph = helper.make_graph(nodes, 'f09_v22', 
    [helper.make_tensor_value_info('observation', TensorProto.FLOAT, [1, 25]),
     helper.make_tensor_value_info('state', TensorProto.FLOAT, [1, 64])],
    [helper.make_tensor_value_info('command', TensorProto.FLOAT, [1, 6]),
     helper.make_tensor_value_info('next_state', TensorProto.FLOAT, [1, 64])],
    initializer=inits)
model = helper.make_model(graph, opset_imports=[helper.make_opsetid('', 18)])
model.ir_version = 10
onnx.save(model, RES / 'controller_v22.onnx')
validate_model(RES / 'controller_v22.onnx', spec, case['submission_limits'])
print('OK nodes:', len(nodes), 'bytes:', (RES / 'controller_v22.onnx').stat().st_size)

# quick numeric sanity with onnxruntime
import onnxruntime as ort
sess = ort.InferenceSession(str(RES / 'controller_v22.onnx'), providers=['CPUExecutionProvider'])
obs0 = np.zeros((1, 25), np.float32)
obs0[0] = [0, 4e8, 3e8, 18, 18, 7e19, 0.75, 1.2, 1.3, 1.5, 1.8, 2.2, 3.2, 1.15, 3.2, 1.8, 0.9, 0.3, -2e7, 10.5, 33, 0.4, 15, 0.45, 0.9e22]
st0 = np.zeros((1, 64), np.float32)
c, ns = sess.run(['command', 'next_state'], {'observation': obs0, 'state': st0})
print('t=0 cmd:', c)
obs1 = obs0.copy(); obs1[0, 0] = 70; obs1[0, 13] = 1.02; obs1[0, 18] = -6e7
c1, ns1 = sess.run(['command', 'next_state'], {'observation': obs1, 'state': ns})
print('t=70 (event, qmin low) cmd:', c1)