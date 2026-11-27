"""Four-component CH4/C2H6/N2/CO2 depletion, closed form.

Illustrative isotherms (not a specific coal): the CH4 isotherm from the Greaves
data, with the other species scaled by typical literature ratios. Initial sorbed
composition 80/4/6/10, as canister desorption would report it.

Shows: composition vs pressure, per-species recovery at abandonment, and the
exact average composition of the gas produced over each pressure interval
(what a sales-gas or CO2-treating forecast needs), which is independent of how
finely the interval is subdivided.
Writes figures/four_component.png.
"""

import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from multicomponent_langmuir import ExtendedLangmuirDepletion  # noqa: E402

names = ["CH4", "C2H6", "N2", "CO2"]


def fmt(v, d=4):
    return ", ".join(f"{n} {x:.{d}f}" for n, x in zip(names, v))


m = ExtendedLangmuirDepletion(
    vl=[447.0, 379.95, 223.5, 894.0],     # scf/ton
    pl=[297.0, 148.5, 594.0, 148.5],      # psia
    p0=1000.0,
    x0=[0.80, 0.04, 0.06, 0.10],          # sorbed (canister) composition
    names=names,
)

if __name__ == "__main__":
    print("Exponents e_i (CH4 reference):", fmt(m.e, 3))
    s0 = m.state_at_p(m.p0)
    print("Initial free-gas composition:  ", fmt(s0["y"]))

    s = m.state_at_p(50.0)
    print("\nAt 50 psia abandonment")
    print("  flowing composition:   ", fmt(s["y"], 4))
    print("  cumulative composition:", fmt(s["cum_split"], 4))
    print("  recovery factor:       ", fmt(s["recovery"], 3))

    print("\nAverage composition of gas produced over each interval (exact)")
    steps = [1000, 700, 400, 200, 100, 50]
    for p1, p2 in zip(steps[:-1], steps[1:]):
        dv, frac = m.produced_between(p1, p2)
        print(f"  {p1:5d} -> {p2:4d} psia: {dv.sum():6.1f} scf/ton, "
              + ", ".join(f"{n} {f:.3f}" for n, f in zip(names, frac)))
    # subdividing an interval changes nothing
    dv_a, _ = m.produced_between(400, 200)
    dv_b = sum(m.produced_between(a, b)[0] for a, b in zip(np.linspace(400, 200, 101)[:-1],
                                                           np.linspace(400, 200, 101)[1:]))
    print(f"  400 -> 200 in 1 step vs 100 steps, max difference: {np.max(np.abs(dv_a - dv_b)):.1e} scf/ton")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pp = np.geomspace(m.p0, 20.0, 300)
    t = m.table(pp)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for i, (n, c) in enumerate(zip(names, ["tab:blue", "tab:purple", "tab:green", "tab:red"])):
        ax.plot(pp, t["y"][:, i], c=c, lw=2, label=n)
    ax.set_xscale("log")
    ax.invert_xaxis()
    ax.set_yscale("log")
    ax.set_ylim(1e-3, 1.2)
    ax.set_xlabel("Pressure (psia)")
    ax.set_ylabel("Free-gas mole fraction")
    ax.set_title("Four-component depletion, closed form")
    ax.grid(alpha=0.3, which="both")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "..", "figures", "four_component.png"), dpi=150)
    print("\nwrote figures/four_component.png")
