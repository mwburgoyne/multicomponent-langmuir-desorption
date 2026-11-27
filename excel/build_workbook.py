"""Build Multicomponent_Langmuir_Depletion.xlsx: the closed form as Excel-friendly
formulas (no VBA, no Solver, no Goal Seek, no circular references).

Each calculation sheet has:
  * inputs (yellow): Langmuir constants, initial composition, initial pressure;
  * a "state at a target pressure" block: 12 rows of Newton iteration on
    ln p vs ln u, written out as ordinary formulas (converges to machine
    precision well inside 12 rows for any physical input; tested on 45,000
    random 2-5 component cases);
  * a depletion table generated parametrically in u (no iteration at all);
  * a chart of free-gas composition vs pressure.

Run:  python build_workbook.py
"""

import os

from openpyxl import Workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L

BOLD = Font(bold=True)
YELLOW = PatternFill("solid", fgColor="FFF2AB")
GREEN = PatternFill("solid", fgColor="D9EAD3")
N_NEWTON = 12
N_TABLE = 200
U_FACTOR = 0.97


def build_sheet(wb, title, heading, names, vl, pl, comp, basis, p0, p_target, note):
    ws = wb.create_sheet(title)
    n = len(names)
    cols = [L(3 + j) for j in range(n)]          # component columns C, D, ...
    c0, c1 = cols[0], cols[-1]
    rng = lambda r: f"${c0}${r}:${c1}${r}"       # absolute row range over components

    ws["A1"] = heading
    ws["A1"].font = BOLD
    ws["A2"] = note

    # ---- inputs
    ws["A4"] = "Component"
    for j, nm in enumerate(names):
        ws[f"{cols[j]}4"] = nm
        ws[f"{cols[j]}4"].font = BOLD
    for r, lab, vals in ((5, "VL, Langmuir volume (scf/ton)", vl),
                         (6, "pL, Langmuir pressure (psia)", pl),
                         (7, "Initial composition (mole fraction)", comp)):
        ws[f"A{r}"] = lab
        for j, v in enumerate(vals):
            ws[f"{cols[j]}{r}"] = v
            ws[f"{cols[j]}{r}"].fill = YELLOW
    ws[f"{L(3 + n)}7"] = f"=SUM({c0}7:{c1}7)"
    ws[f"{L(4 + n)}7"] = "<- normalised automatically"
    ws["A8"] = 'Composition basis: "free" (gas at p0) or "sorbed" (canister)'
    ws["B8"] = basis
    ws["B8"].fill = YELLOW
    ws["A9"] = "p0, initial (saturation) pressure (psia)"
    ws["B9"] = p0
    ws["B9"].fill = YELLOW

    # ---- derived constants
    ws["A11"] = "alpha = pL/VL"
    ws["A12"] = "x0, initial sorbed fraction"
    ws["A13"] = "y0, initial free-gas fraction"
    ws["A14"] = "theta0, initial sorbed volume (scf/ton)"
    ws["A15"] = "e, power-law exponent (ref = most abundant sorbed)"
    ws["A16"] = "D0 = 1 + p0 * sum(y0/pL)"
    for c in cols:
        ws[f"{c}11"] = f"={c}6/{c}5"
        ws[f"{c}12"] = (f'=IF($B$8="sorbed",{c}7/SUM({rng(7)}),'
                        f'({c}7/{c}11)/SUMPRODUCT({rng(7)},1/{rng(11)}))')
        ws[f"{c}13"] = f"={c}11*{c}12/SUMPRODUCT({rng(11)},{rng(12)})"
        ws[f"{c}14"] = f"={c}5*{c}13*$B$9/{c}6/$B$16"
        ws[f"{c}15"] = f"={c}11/INDEX({rng(11)},MATCH(MAX({rng(14)}),{rng(14)},0))"
    ws["B16"] = f"=1+$B$9*SUMPRODUCT({rng(13)},1/{rng(6)})"

    # ---- state at a target pressure: Newton on ln p vs ln u, unrolled
    ws["A18"] = "STATE AT A TARGET PRESSURE"
    ws["A18"].font = BOLD
    ws["A19"] = "Target pressure (psia)"
    ws["B19"] = p_target
    ws["B19"].fill = YELLOW
    r0 = 21
    hdr = ["Newton row", "s = ln u"] + [f"theta {nm}" for nm in names] + \
          ["sum alpha*theta", "1 - sum theta/VL", "ln p", "d ln p / d ln u"]
    for j, h in enumerate(hdr):
        ws.cell(row=r0, column=1 + j, value=h).font = BOLD
    cN, cD, cLp, cS = (L(3 + n + k) for k in range(4))
    for k in range(N_NEWTON):
        r = r0 + 1 + k
        ws[f"A{r}"] = k
        if k == 0:
            ws[f"B{r}"] = 0
        else:
            q = r - 1
            ws[f"B{r}"] = f"=MIN(0,B{q}-({cLp}{q}-LN($B$19))/{cS}{q})"
        for c in cols:
            ws[f"{c}{r}"] = f"={c}$14*EXP({c}$15*$B{r})"
        tr = f"{c0}{r}:{c1}{r}"
        ws[f"{cN}{r}"] = f"=SUMPRODUCT({rng(11)},{tr})"
        ws[f"{cD}{r}"] = f"=1-SUMPRODUCT({tr},1/{rng(5)})"
        ws[f"{cLp}{r}"] = f"=LN({cN}{r}/{cD}{r})"
        ws[f"{cS}{r}"] = (f"=SUMPRODUCT({rng(11)},{rng(15)},{tr})/{cN}{r}"
                          f"+SUMPRODUCT({rng(15)},{tr},1/{rng(5)})/{cD}{r}")
    rl = r0 + N_NEWTON                           # last Newton row
    rr = rl + 2                                  # results block
    ws[f"A{rr}"] = "u (remaining fraction of reference component)"
    ws[f"B{rr}"] = f"=EXP(B{rl})"
    ws[f"A{rr+1}"] = "check: p(u) (psia)"
    ws[f"B{rr+1}"] = f"=EXP({cLp}{rl})"
    labels = [("Free-gas (flowing) composition y", lambda c: f"={c}11*{c}{rl}/{cN}{rl}"),
              ("Sorbed composition x", lambda c: f"={c}{rl}/SUM({c0}{rl}:{c1}{rl})"),
              ("Recovery factor RF = 1 - u^e", lambda c: f"=1-$B${rr}^{c}15"),
              ("Cumulative produced (scf/ton)", lambda c: f"={c}14-{c}{rl}"),
              ("Cumulative produced composition", None)]
    for k, (lab, f) in enumerate(labels):
        r = rr + 2 + k
        ws[f"A{r}"] = lab
        for c in cols:
            if f is not None:
                ws[f"{c}{r}"] = f(c)
            else:
                prod = rr + 5
                ws[f"{c}{r}"] = f"=IF(SUM({rng(prod)})>0,{c}{prod}/SUM({rng(prod)}),{c}12)"
            ws[f"{c}{r}"].fill = GREEN
    for j, nm in enumerate(names):
        ws[f"{cols[j]}{rr+1}"] = nm
        ws[f"{cols[j]}{rr+1}"].font = BOLD

    # ---- parametric depletion table (no iteration)
    t0 = rr + 9
    ws[f"A{t0-1}"] = (f"DEPLETION TABLE, generated directly in u (each row u = previous x "
                      f"{U_FACTOR}); no iteration")
    ws[f"A{t0-1}"].font = BOLD
    thc = [L(3 + 2 * n + j) for j in range(n)]   # theta columns
    rfc = [L(3 + 3 * n + j) for j in range(n)]   # recovery columns
    hdr = ["u", "p (psia)"] + [f"y {nm}" for nm in names] + [f"theta {nm}" for nm in names] + \
          [f"RF {nm}" for nm in names]
    for j, h in enumerate(hdr):
        ws.cell(row=t0, column=1 + j, value=h).font = BOLD
    for k in range(N_TABLE):
        r = t0 + 1 + k
        ws[f"A{r}"] = 1 if k == 0 else f"=A{r-1}*{U_FACTOR}"
        th = f"{thc[0]}{r}:{thc[-1]}{r}"
        for j in range(n):
            c = cols[j]
            ws[f"{thc[j]}{r}"] = f"={c}$14*$A{r}^{c}$15"
            ws[f"{rfc[j]}{r}"] = f"=1-$A{r}^{c}$15"
            ws[f"{c}{r}"] = f"={c}$11*{thc[j]}{r}/SUMPRODUCT({rng(11)},{th})"
        ws[f"B{r}"] = f"=SUMPRODUCT({rng(11)},{th})/(1-SUMPRODUCT({th},1/{rng(5)}))"

    ws.column_dimensions["A"].width = 48
    for j in range(2, 3 + 4 * n):
        ws.column_dimensions[L(j)].width = 13

    ch = ScatterChart()
    ch.title = "Free-gas composition during depletion"
    ch.x_axis.title = "Pressure (psia)"
    ch.y_axis.title = "Free-gas mole fraction"
    ch.x_axis.scaling.orientation = "maxMin"
    ch.x_axis.scaling.min = 0
    ch.height, ch.width = 9, 16
    xs = Reference(ws, min_col=2, min_row=t0 + 1, max_row=t0 + N_TABLE)
    for j, nm in enumerate(names):
        ys = Reference(ws, min_col=3 + j, min_row=t0 + 1, max_row=t0 + N_TABLE)
        s = Series(ys, xs, title=nm)
        s.marker.symbol = "none"
        ch.series.append(s)
    for ax in (ch.x_axis, ch.y_axis):
        ax.delete = False
        ax.majorTickMark = "out"
        ax.tickLblPos = "nextTo"
    ws.add_chart(ch, f"{L(6 + n)}3")
    return ws


def main():
    wb = Workbook()
    ws = wb.active
    ws.title = "ReadMe"
    lines = [
        ("Multicomponent extended-Langmuir desorption: closed form, Excel-friendly", BOLD),
        ("", None),
        ("For an extended-Langmuir coal depleting in sorption equilibrium, the remaining sorbed", None),
        ("volume of every component is a power of one number u (the remaining fraction of a", None),
        ("reference component):  theta_i = theta_i0 * u^e_i,  with e_i = alpha_i/alpha_ref and", None),
        ("alpha_i = pL_i/VL_i. Pressure is p(u) = sum(alpha*theta) / (1 - sum(theta/VL)).", None),
        ("Composition at any pressure depends only on that pressure and the initial state:", None),
        ("no pressure stepping, no step-size error, any number of components.", None),
        ("", None),
        ("Sheets", BOLD),
        ("  Binary (Seidle)  - Seidle (2011) ch.10 CH4/CO2 example, Greaves et al. isotherms.", None),
        ("  4-Component      - illustrative CH4/C2H6/N2/CO2 coal with canister composition.", None),
        ("", None),
        ("How to use", BOLD),
        ("  Edit the yellow cells. Green cells are the state at your target pressure.", None),
        ("  The target-pressure block solves for u with 12 rows of Newton iteration written as", None),
        ("  ordinary formulas (no Goal Seek, Solver, VBA or circular references).", None),
        ("  The depletion table needs no solve at all: it steps u and computes p from it.", None),
        ("  To add a component, insert a column inside the component block on a calculation", None),
        ("  sheet and copy the formulas across; all sums use SUMPRODUCT over the block.", None),
        ("  Units: scf/ton and psia as labelled; any consistent units work.", None),
        ("", None),
        ("Assumptions", BOLD),
        ("  Equilibrium tank, saturated at p0, cleat free-gas storage neglected, depletion only.", None),
        ("  Exact for the extended Langmuir MODEL; real coals can show separation factors that", None),
        ("  drift with composition, which no extended-Langmuir tool captures.", None),
        ("", None),
        ("Source and Python code: https://github.com/mwburgoyne/multicomponent-langmuir-desorption", None),
    ]
    for i, (t, f) in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=t)
        if f:
            c.font = f
    ws.column_dimensions["A"].width = 95

    build_sheet(wb, "Binary (Seidle)",
                "Seidle (2011) ch.10 worked example: Greaves et al. Sewickley CH4/CO2 isotherms "
                "(Seidle table 10-8)",
                ["CH4", "CO2"], [447.0, 705.0], [297.0, 151.0], [1 - 0.4473, 0.4473],
                "free", 1023.0, 100.0,
                "Initial free-gas CO2 fraction 0.4473 at 1023 psia. Closed form at 100 psia: "
                "y CO2 = 0.7116.")
    build_sheet(wb, "4-Component",
                "Four-component example (illustrative isotherms, not a specific coal)",
                ["CH4", "C2H6", "N2", "CO2"], [447.0, 379.95, 223.5, 894.0],
                [297.0, 148.5, 594.0, 148.5], [0.80, 0.04, 0.06, 0.10],
                "sorbed", 1000.0, 50.0,
                "Initial composition entered as canister (sorbed) fractions.")
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "Multicomponent_Langmuir_Depletion.xlsx")
    wb.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
