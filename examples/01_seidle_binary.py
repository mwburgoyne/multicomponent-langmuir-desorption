"""Seidle's (2011, ch. 10) worked CH4/CO2 example: closed form vs stepped methods.

Greaves et al. Sewickley isotherms (Seidle table 10-8): VL = 447/705 scf/ton,
pL = 297/151 psia, p0 = 1023 psia, initial free-gas CO2 fraction 0.4473.
Abandonment at 0.1 MPa (14.5 psia).

Prints:
  1. the closed-form free-gas CO2 fraction and recoveries at a few pressures;
  2. composition tables built with uniform pressure steps (how they are usually
     built in a spreadsheet), explicit and implicit, against the closed form;
  3. Seidle's staged flash cascade at his cleat capacity E and at E/10,
     converging to the closed form.
Writes figures/seidle_binary.png.
"""

import os
import sys

import numpy as np
from scipy.optimize import brentq, fsolve

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from multicomponent_langmuir import ExtendedLangmuirDepletion  # noqa: E402

VL, PL = np.array([447.0, 705.0]), np.array([297.0, 151.0])
P0, Y0 = 1023.0, [1 - 0.4473, 0.4473]
P_END = 14.50377                      # 0.1 MPa
E_SEIDLE = 0.01289                    # cleat free-gas capacity, scf/ton/psia

m = ExtendedLangmuirDepletion(VL, PL, P0, y0=Y0, names=["CH4", "CO2"], ref=0)


def p_of_theta(th):
    return np.sum(m.alpha * th) / (1 - np.sum(th / VL))


def y_of_theta(th):
    a = m.alpha * th
    return a / a.sum()


def pressure_table(n, scheme):
    """n uniform pressure steps, zero cleat storage. 'explicit' vents each step's
    gas at the start-of-step composition, 'implicit' at the end-of-step composition.
    Returns (p, y_CO2) rows, or None if an inventory is exhausted before abandonment."""
    th = m.theta0.copy()
    rows = [(P0, y_of_theta(th)[1])]
    for pn in np.linspace(P0, P_END, n + 1)[1:]:
        if scheme == "explicit":
            y = y_of_theta(th)
            hi = np.min(th / y) * 0.999999
            f = lambda dv: p_of_theta(th - y * dv) - pn
            if f(hi) > 0:
                return None
            th = th - y * brentq(f, 0.0, hi)
        else:
            def r(v):
                t = v[:2]
                return list(t - th + y_of_theta(t) * v[2]) + [p_of_theta(t) - pn]
            th = fsolve(r, list(th * 0.9) + [th.sum() * 0.1], xtol=1e-12)[:2]
        rows.append((pn, y_of_theta(th)[1]))
    return np.array(rows)


def seidle_cascade(E):
    """Seidle's construction: vent all cleat gas, re-equilibrate, repeat.
    Each stage solves theta_i(p, y) + E p y_i = theta_i(previous)."""
    def sorbed(p, y2):
        y = np.array([1 - y2, y2])
        return VL * y * p / PL / (1 + np.sum(y * p / PL))
    p, y2 = P0, Y0[1]
    g = sorbed(p, y2)
    traj = [(p, y2)]
    while p > P_END:
        res = lambda v: sorbed(v[0], v[1]) + E * v[0] * np.array([1 - v[1], v[1]]) - g
        p, y2 = fsolve(res, [p * 0.95, y2], xtol=1e-12)
        g = sorbed(p, y2)
        traj.append((p, y2))
    return np.array(traj)


def max_err(rows):
    return max(abs(y - m.state_at_p(p)["y"][1]) for p, y in rows)


if __name__ == "__main__":
    print(f"Exponent of CO2 relative to CH4: e = {m.e[1]:.4f}  (separation factor {1/m.e[1]:.2f})\n")

    print("Closed form (one evaluation per pressure)")
    print(f"{'p psia':>8} {'y CO2':>8} {'RF CH4':>8} {'RF CO2':>8} {'cum CO2':>8}")
    for p in [800, 400, 200, 100, 50, P_END]:
        s = m.state_at_p(p)
        print(f"{p:8.1f} {s['y'][1]:8.4f} {s['recovery'][0]:8.3f} {s['recovery'][1]:8.3f} "
              f"{s['cum_split'][1]:8.3f}")

    print("\nUniform-pressure-step tables to 0.1 MPa: max |error| in free-gas CO2 fraction")
    print(f"closed form at abandonment: {m.state_at_p(P_END)['y'][1]:.3f}")
    tables = {}
    for scheme in ("explicit", "implicit"):
        line = []
        for n in (10, 20, 50):
            rows = pressure_table(n, scheme)
            tables[(scheme, n)] = rows
            line.append("fails" if rows is None else
                        f"{max_err(rows):.3f} (ends at {rows[-1, 1]:.3f})")
        print(f"  {scheme:9s}  10 steps: {line[0]:22s} 20: {line[1]:22s} 50: {line[2]}")

    print("\nSeidle staged cascade (implicit Euler in cumulative volume) converging:")
    casc = {}
    for label, E in (("E", E_SEIDLE), ("E/10", E_SEIDLE / 10)):
        tr = seidle_cascade(E)
        casc[label] = tr
        print(f"  {label:5s} {len(tr) - 1:6d} stages, max |error| {max_err(tr):.1e}")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pp = np.geomspace(P0, P_END, 300)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.plot(pp, [m.state_at_p(p)["y"][1] for p in pp], "k", lw=2.2, label="Closed form")
    for n, c in ((10, "tab:red"), (20, "tab:orange"), (50, "tab:blue")):
        r = tables[("implicit", n)]
        ax.plot(r[:, 0], r[:, 1], "o-", ms=3, lw=1, c=c, label=f"{n} uniform pressure steps")
    tr = casc["E"]
    ax.plot(tr[:, 0], tr[:, 1], ":", c="0.4", label=f"Seidle cascade ({len(tr) - 1} stages)")
    ax.set_xscale("log")
    ax.invert_xaxis()
    ax.set_xlabel("Pressure (psia)")
    ax.set_ylabel("Free-gas CO$_2$ mole fraction")
    ax.set_title("Seidle/Greaves CH$_4$-CO$_2$ example")
    ax.grid(alpha=0.3, which="both")
    ax.legend(frameon=False)
    fig.tight_layout()
    os.makedirs(os.path.join(HERE, "..", "figures"), exist_ok=True)
    fig.savefig(os.path.join(HERE, "..", "figures", "seidle_binary.png"), dpi=150)
    print("\nwrote figures/seidle_binary.png")
