"""Closed-form multicomponent extended-Langmuir desorption.

The extended Langmuir isotherm has constant separation factors, so the
open-system (Rayleigh) desorption balance d(theta_i) = y_i dV integrates
exactly:

    theta_i(u) = theta_i0 * u**e_i,    e_i = alpha_i / alpha_ref,  alpha_i = pL_i / VL_i

where u is the remaining sorbed fraction of a reference component. Pressure
follows analytically:

    p(u) = sum(alpha_k theta_k) / (1 - sum(theta_k / VL_k))

and is monotone in u, so the state at any pressure needs one scalar solve.
Free-gas composition is y_i = alpha_i theta_i / sum(alpha_k theta_k) and the
cumulative recovery of each species is RF_i = 1 - u**e_i.

Assumptions: equilibrium tank (no transport or kinetic lag), free-gas holdup
in the cleats neglected, saturated at the initial pressure, depletion only
(no injection). Units only need to be consistent (e.g. scf/ton + psia, or
m3/t + MPa).

Requires numpy only.
"""

import numpy as np

__all__ = ["ExtendedLangmuirDepletion"]


class ExtendedLangmuirDepletion:
    """Exact depletion path of a multicomponent extended-Langmuir coal.

    Parameters
    ----------
    vl, pl : array-like
        Pure-component Langmuir volumes and pressures.
    p0 : float
        Initial (saturation) pressure.
    y0 : array-like, optional
        Initial free-gas mole fractions at p0.
    x0 : array-like, optional
        Initial sorbed-phase mole fractions (e.g. canister desorption
        composition). Give exactly one of y0 or x0.
    names : list of str, optional
    ref : int, optional
        Index of the reference component. The depletion path is identical
        for any choice; the default (most abundant sorbed component) keeps u
        well scaled when a trace component is very weakly sorbed.
    """

    def __init__(self, vl, pl, p0, y0=None, x0=None, names=None, ref=None):
        self.vl = np.asarray(vl, float)
        self.pl = np.asarray(pl, float)
        self.p0 = float(p0)
        self.alpha = self.pl / self.vl
        n = len(self.vl)
        self.names = list(names) if names is not None else [f"C{i+1}" for i in range(n)]
        if (y0 is None) == (x0 is None):
            raise ValueError("give exactly one of y0 (free gas) or x0 (sorbed)")
        if x0 is not None:
            x0 = np.asarray(x0, float) / np.sum(x0)
            y0 = self.alpha * x0 / np.sum(self.alpha * x0)
        y0 = np.asarray(y0, float) / np.sum(y0)
        d = 1.0 + np.sum(y0 * self.p0 / self.pl)
        self.theta0 = self.vl * y0 * self.p0 / self.pl / d      # initial sorbed volumes
        self.ref = int(np.argmax(self.theta0)) if ref is None else int(ref)
        self.e = self.alpha / self.alpha[self.ref]              # power-law exponents

    # ---------------------------------------------------------------- core
    def theta_at_u(self, u):
        return self.theta0 * u ** self.e

    def p_at_u(self, u):
        t = self.theta_at_u(u)
        return np.sum(self.alpha * t) / (1.0 - np.sum(t / self.vl))

    def _lnp_and_slope(self, s):
        """ln p and d(ln p)/d(ln u) at ln u = s."""
        t = self.theta0 * np.exp(self.e * s)
        num = np.sum(self.alpha * t)
        den = 1.0 - np.sum(t / self.vl)
        slope = np.sum(self.alpha * self.e * t) / num + np.sum(self.e * t / self.vl) / den
        return np.log(num / den), slope

    def u_at_p(self, p, tol=1e-12):
        """Invert p(u). Newton on ln p vs ln u (near-linear at depletion),
        safeguarded by bisection. Returns 1 for p >= p0."""
        if p >= self.p0:
            return 1.0
        if p <= 0:
            return 0.0
        target = np.log(p)
        hi = 0.0                                   # g(hi) >= 0
        lnp, k = self._lnp_and_slope(0.0)
        s = (target - lnp) / k                     # first Newton step from u = 1
        lo = s
        while self._lnp_and_slope(lo)[0] > target:  # bracket from below
            lo *= 2.0
        for _ in range(100):
            g, k = self._lnp_and_slope(s)
            g -= target
            if g > 0:
                hi = s
            else:
                lo = s
            if abs(g) < tol:
                break
            s_new = s - g / k
            s = s_new if lo < s_new < hi else 0.5 * (lo + hi)
        return float(np.exp(s))

    # ------------------------------------------------------------ outputs
    def state_at_u(self, u):
        t = self.theta_at_u(u)
        at = self.alpha * t
        produced = self.theta0 - t
        tot = produced.sum()
        return {
            "u": u,
            "p": self.p_at_u(u),
            "theta": t,                                  # remaining sorbed volumes
            "x": t / t.sum() if t.sum() > 0 else t,      # sorbed composition
            "y": at / at.sum() if at.sum() > 0 else at,  # free / flowing gas composition
            "recovery": 1.0 - u ** self.e,               # RF_i
            "cum_split": produced / tot if tot > 0 else self.theta0 / self.theta0.sum(),
        }

    def state_at_p(self, p):
        """Full state at pressure p, from the initial state alone (no path)."""
        return self.state_at_u(self.u_at_p(p))

    def produced_between(self, p1, p2):
        """Exact volumes of each species produced as pressure falls p1 -> p2,
        and their mole fractions (the average composition sold over the step)."""
        u1, u2 = self.u_at_p(p1), self.u_at_p(p2)
        dv = self.theta0 * (u1 ** self.e - u2 ** self.e)
        return dv, dv / dv.sum()

    def table(self, pressures):
        """Free-gas composition and recoveries at a list of pressures."""
        rows = [self.state_at_p(p) for p in pressures]
        return {
            "p": np.array(pressures, float),
            "u": np.array([r["u"] for r in rows]),
            "y": np.array([r["y"] for r in rows]),
            "recovery": np.array([r["recovery"] for r in rows]),
            "cum_split": np.array([r["cum_split"] for r in rows]),
        }
