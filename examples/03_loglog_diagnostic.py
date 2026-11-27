"""Log-log diagnostic for in-situ exponents from production data.

From RF_i = 1 - u**e_i, the remaining fraction of each species satisfies

    ln(1 - Q_i/G_i) = e_i * ln(1 - Q_r/G_r)

where Q_i is cumulative production of species i (metered gas x produced
composition, integrated) and G_i its gas in place (total GIP x canister sorbed
composition). Plotted this way, extended-Langmuir behaviour is a straight line
through the origin with slope e_i. No pressure, isotherm or time enters.
Curvature means the separation factor drifts with composition (the coal is not
behaving as extended Langmuir); an offset intercept suggests wrong G_i.

This script builds a synthetic history from the closed form, adds 2% noise
to each period's metered volumes, and recovers the exponents from the first 30% of methane recovery.
Saves the figure to figures/loglog_diagnostic.png.
"""

import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from multicomponent_langmuir import ExtendedLangmuirDepletion  # noqa: E402

names = ["CH4", "N2", "CO2"]
m = ExtendedLangmuirDepletion(vl=[300.0, 150.0, 600.0], pl=[400.0, 800.0, 200.0],
                              p0=1000.0, x0=[0.7, 0.1, 0.2], names=names, ref=0)
G = m.theta0                                     # per-species gas in place, scf/ton

rng = np.random.default_rng(1)
pp = np.geomspace(990.0, 30.0, 40)
Q = np.array([G - m.state_at_p(p)["theta"] for p in pp])     # cumulative by species
dQ = np.diff(Q, axis=0, prepend=0.0)
dQ *= 1 + 0.02 * rng.standard_normal(dQ.shape)               # 2% noise on each period's volumes
Q = np.cumsum(dQ, axis=0)

X = np.log(1 - Q[:, 0] / G[0])                               # CH4 (reference)
early = (1 - np.exp(X)) <= 0.30

if __name__ == "__main__":
    print(f"{'species':8s} {'true e':>8s} {'fitted e (first 30% of CH4)':>30s}")
    fits = {}
    for i, n in enumerate(names[1:], 1):
        rem = 1 - Q[:, i] / G[i]
        Yi = np.where(rem > 0.02, np.log(np.clip(rem, 1e-12, None)), np.nan)  # drop near-exhausted
        e_fit = np.sum(X[early] * Yi[early]) / np.sum(X[early] ** 2)   # line through origin
        fits[n] = (Yi, e_fit)
        print(f"{n:8s} {m.e[i]:8.3f} {e_fit:30.3f}")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 4.5))
    xx = np.linspace(X.min(), 0, 50)
    for (n, (Yi, e_fit)), c in zip(fits.items(), ["tab:green", "tab:red"]):
        ax.plot(X[early], Yi[early], "o", c=c, ms=5, label=f"{n} history (fit window)")
        ax.plot(X[~early], Yi[~early], "o", c=c, mfc="none", ms=5)
        ax.plot(xx, e_fit * xx, "-", c=c, lw=1, label=f"{n} fitted slope {e_fit:.3f}")
    ax.plot(xx, xx, "k:", lw=1, label="CH4 (slope 1)")
    ax.set_xlabel(r"$\ln(1 - Q_{CH_4}/G_{CH_4})$")
    ax.set_ylabel(r"$\ln(1 - Q_i/G_i)$")
    ax.set_title("Log-log diagnostic: straight lines through the origin")
    ax.grid(alpha=0.3)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "..", "figures", "loglog_diagnostic.png"), dpi=150)
    print("\nwrote figures/loglog_diagnostic.png")
