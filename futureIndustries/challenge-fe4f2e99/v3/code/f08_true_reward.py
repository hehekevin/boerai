"""F08 official-aligned reward, with the calibration corrected against real data.

The optimisers fix8/fix9/fix10 used three WRONG constants:

    nominal_e = emax * 1.018        (wrong)
    peak      = pk0  + 0.164        (wrong)
    base      = atan2(3, 5700*emax) (wrong: missing 2/pi, wrong J proxy)

Ground truth from the official evaluator run res_fix8chk2/details.json, paired
with fix8's own local measurements at the same geometry (emax=0.001123,
pk0=21.357):

    nominal_e_upper = 0.0010425985735495642   ->  K_E  = 0.928405
    peak_field_T    = 21.339305296033885      ->  K_PK = -0.0177
    J_mT            = 7.451775584526152       ->  K_J  = 6635.6

With all three corrected, this module reproduces the official fix8 reward
0.041698767830429376 to 0.000% (see self_test below).

Why it matters: emax ~ 0.001077 maps to nominal_e ~ 0.0009991, i.e. just BELOW
the 0.001 threshold, so v_e collapses from 0.426 to 0.  The wrong 1.018 factor
placed that same point above the threshold and made a +62% improvement look
like a regression.  There is a threshold cliff near emax = 0.001/K_E = 0.0010771.
"""
import math

K_E = 0.0010425985735495642 / 0.001123      # 0.928405
K_PK = 21.339305296033885 - 21.357          # -0.0177
K_J = 7.451775584526152 / 0.001123          # 6635.6

E_THRESH = 0.001
E_SCALE = 1e-4
PK_THRESH = 20.0
PK_SCALE = 1.0
SCALE_MT = 3.0

# emax at which nominal_e crosses the threshold: the cliff worth targeting.
E_CLIFF = E_THRESH / K_E                    # ~0.0010771


def parts(emax, pk0):
    """Return (reward, base, v_e, v_pk, J_mT, nominal_e, peak) in official units."""
    ne = emax * K_E
    pk = pk0 + K_PK
    J = emax * K_J
    ve = max(0.0, ne - E_THRESH) / E_SCALE
    vp = max(0.0, pk - PK_THRESH) / PK_SCALE
    base = (2.0 / math.pi) * math.atan2(SCALE_MT, J)
    return base * math.exp(-ve - vp), base, ve, vp, J, ne, pk


def reward(emax, pk0):
    return parts(emax, pk0)[0]


def self_test():
    r, b, ve, vp, J, ne, pk = parts(0.001123, 21.357)
    official = 0.041698767830429376
    print('K_E=%.6f K_PK=%+.4f K_J=%.1f  E_CLIFF=%.7f' % (K_E, K_PK, K_J, E_CLIFF))
    print('fix8 replay : reward=%.9f base=%.6f v_e=%.4f v_pk=%.4f' % (r, b, ve, vp))
    print('official    : reward=%.9f' % official)
    print('relative err: %+.4f%%' % ((r / official - 1) * 100))
    for tag, em, pk in [('fix8 (submitted v2)', 0.001123, 21.357),
                        ('fix9 final', 0.001077, 21.335),
                        ('fix10 it1', 0.001076, 21.333)]:
        rr, bb, vve, vvp, JJ, nne, ppp = parts(em, pk)
        print('%-20s emax=%.6f ne=%.7f J=%.4f v_e=%.4f v_pk=%.4f reward=%.6f (%+.1f%%)'
              % (tag, em, nne, JJ, vve, vvp, rr, (rr / r - 1) * 100))


if __name__ == '__main__':
    self_test()