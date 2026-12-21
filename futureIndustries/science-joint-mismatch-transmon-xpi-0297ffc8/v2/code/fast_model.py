"""Fast vectorized replica of the public three-level pulse model (F03).

Batched over (delta, tau) grid points with numpy; per-slice propagator via
eigendecomposition of the 3x3 Hermitian Hamiltonian (equivalent to the public
26-term Taylor expansion to machine precision for bounded H).
"""
from __future__ import annotations
import numpy as np

N = 24
DT = 1.0
ALPHA = -2 * np.pi * 0.21
COEFFICIENT_BOUNDS = np.array([
    (0.13, 0.29), (-0.12, 0.12), (-0.08, 0.08),
    (-0.08, 0.08), (-0.08, 0.08), (-0.05, 0.05)])
AMPLITUDE_MAX = 0.28
SLEW_MAX = 0.09
ENDPOINT_MAX = 0.015

_t = (np.arange(N) + 0.5) / N
_w = np.sin(np.pi * _t) ** 2
_BASIS_I = np.stack([_w, _w * np.cos(2 * np.pi * _t), _w * np.cos(4 * np.pi * _t)])
_BASIS_Q = np.stack([_w * np.sin(2 * np.pi * _t), _w * np.sin(2 * np.pi * _t),
                     _w * np.sin(4 * np.pi * _t)])
# correct Q basis: b0 multiplies w (constant), b1 sin(2pi t), b2 sin(4pi t)
_BASIS_Q = np.stack([_w, _w * np.sin(2 * np.pi * _t), _w * np.sin(4 * np.pi * _t)])


def waveform(coeffs):
    c = np.asarray(coeffs, dtype=float)
    return _BASIS_I.T @ c[:3] + 1j * (_BASIS_Q.T @ c[3:])


def feasible(coeffs, raw=None):
    c = np.asarray(coeffs, dtype=float)
    if np.any(c < COEFFICIENT_BOUNDS[:, 0]) or np.any(c > COEFFICIENT_BOUNDS[:, 1]):
        return False
    z = waveform(c) if raw is None else raw
    if np.max(np.abs(z)) > AMPLITUDE_MAX:
        return False
    if np.max(np.abs(np.diff(z))) > SLEW_MAX:
        return False
    if max(abs(z[0]), abs(z[-1])) > ENDPOINT_MAX:
        return False
    return True


def eval_grid(coeffs, deltas, taus):
    """Return (errors, leaks) arrays over the outer product grid deltas x taus.

    deltas: (D,)  taus: (T,)  -> outputs shaped (D, T)
    """
    raw = waveform(coeffs)
    D, T = len(deltas), len(taus)
    deltas = np.asarray(deltas, float)
    taus = np.asarray(taus, float)
    # filtered drive v_k for each tau: shape (T, N)
    r = np.exp(-DT / taus)[:, None]           # (T,1)
    v = np.zeros((T, N), dtype=complex)
    prev = np.zeros(T, dtype=complex)
    for k in range(N):
        prev = r[:, 0] * prev + (1 - r[:, 0]) * raw[k]
        v[:, k] = prev
    # broadcast to (D*T,) points
    dd = np.repeat(deltas, T)               # (P,)
    vv = np.tile(v, (D, 1))                 # (P,N)
    P = D * T
    U = np.zeros((P, 3, 3), dtype=complex)
    U[:, 0, 0] = U[:, 1, 1] = U[:, 2, 2] = 1.0
    sqrt2 = np.sqrt(2.0)
    for k in range(N):
        c = vv[:, k].conj() / 2             # coupling
        H = np.zeros((P, 3, 3), dtype=complex)
        H[:, 0, 1] = c
        H[:, 1, 0] = c.conj()
        H[:, 1, 1] = dd
        H[:, 1, 2] = sqrt2 * c
        H[:, 2, 1] = sqrt2 * c.conj()
        H[:, 2, 2] = 2 * dd + ALPHA
        w, V = np.linalg.eigh(H)
        # exp(-i H dt) = V diag(exp(-i w dt)) V^dagger
        phase = np.exp(-1j * w * DT)
        E = (V * phase[:, None, :]) @ V.conj().swapaxes(1, 2)
        U = E @ U
    overlap = U[:, 0, 1] + U[:, 1, 0]
    err = np.clip(1 - np.abs(overlap) ** 2 / 4, 0, 1)
    leak = np.clip((np.abs(U[:, 2, 0]) ** 2 + np.abs(U[:, 2, 1]) ** 2) / 2, 0, 1)
    return err.reshape(D, T), leak.reshape(D, T)


def scoring_grids():
    """Official grids: 31x31 nodes + 30x30 midpoints, plus nominal separately."""
    d31 = -0.03 + 0.002 * np.arange(31)
    t31 = 0.6 + (3.4 / 30) * np.arange(31)
    dm = d31[:-1] + 0.001
    tm = t31[:-1] + 3.4 / 60
    return (d31, t31), (dm, tm)


def metrics(coeffs):
    (d31, t31), (dm, tm) = scoring_grids()
    e1, l1 = eval_grid(coeffs, d31, t31)
    e2, l2 = eval_grid(coeffs, dm, tm)
    R = max(e1.max(), e2.max())
    Lmax = max(l1.max(), l2.max())
    e0, l0 = eval_grid(coeffs, [0.0], [1.2])
    return float(R), float(Lmax), float(e0[0, 0]), float(l0[0, 0])


def score(R, Lmax, E0, R_B, L_B, E0_B):
    a_R = 1.0 if R == 0 else min(1.0, R_B / R)
    a_E = 1.0 if E0 == 0 else min(1.0, E0_B / E0)
    a_L = 1.0 if Lmax == 0 else min(1.0, L_B / Lmax)
    g = 0.0 if R_B == 0 else max(0.0, R_B - R) / (max(0.0, R_B - R) + 0.0020)
    return 0.2 * min(a_R, a_E, a_L) + 0.8 * g * a_E * a_L


if __name__ == "__main__":
    # cross-check against the public scalar model on a small grid
    import model as pub
    rng = np.random.default_rng(0)
    c = [0.21, 0.0, 0.0, 0.0, 0.0, 0.0]
    pulse = pub.pulse_dict(c)
    ds = [-0.03, -0.01, 0.0, 0.017, 0.03]
    ts = [0.6, 1.2, 2.5, 4.0]
    ef, lf = eval_grid(c, ds, ts)
    worst = 0.0
    for i, d in enumerate(ds):
        for j, t in enumerate(ts):
            e, l = pub.simulate(pulse, d, t)
            worst = max(worst, abs(e - ef[i, j]), abs(l - lf[i, j]))
    print("max |fast - public| =", worst)
    assert worst < 1e-9, "fast model mismatch"
    print("OK")
