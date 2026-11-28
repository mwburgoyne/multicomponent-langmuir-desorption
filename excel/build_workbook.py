"""Build Multicomponent_Langmuir_Depletion.xlsx: the closed form in Excel, no VBA.

Each example sheet has:
  * inputs (yellow): Langmuir constants, initial composition, initial pressure;
  * Table 1, explicit in u: u is stepped down geometrically and pressure follows
    from p(u) in closed form (no solve, works in any spreadsheet);
  * Table 2, explicit in pressure: the user lists pressures and U_FROM_P, a named
    LAMBDA (Excel 365 / 2024), returns u at each; composition, recovery and the
    gas produced over each pressure step follow;
  * a chart with Table 1 as lines and Table 2 as markers.

Run:  python build_workbook.py
"""

import os

from openpyxl import Workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.formula import ArrayFormula

BOLD = Font(bold=True)
YELLOW = PatternFill("solid", fgColor="FFF2AB")
N_TABLE = 100
U_FACTOR = 0.95
T0 = 21                                          # header row of both tables


def write_inputs(wb, title, heading, names, vl, pl, comp, basis, p0, note):
    """Rows 1-16: inputs and derived constants (alpha, x0, y0, theta0, e, D0)."""
    ws = wb.create_sheet(title)
    n = len(names)
    cols = [L(3 + j) for j in range(n)]          # component columns C, D, ...
    c0, c1 = cols[0], cols[-1]
    rng = lambda r: f"${c0}${r}:${c1}${r}"       # absolute row range over components

    ws["A1"] = heading
    ws["A1"].font = BOLD
    ws["A2"] = note

    # ---- inputs
    ws["A3"] = "INPUTS (edit the yellow cells)"
    ws["A3"].font = BOLD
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
    ws["A10"] = "CALCULATED CONSTANTS (no need to edit)"
    ws["A10"].font = BOLD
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
    return ws, n, cols, c0, c1, rng


# U_FROM_P: workbook-scoped LAMBDA (Excel 365 / 2024). Safeguarded Newton on ln p vs ln u: s = ln u starts at 0, each step clamped to s <= 0 (so p >= p0 gives u = 1),
# 20 iterations (12 already reach machine precision on 20,000 random 2-5 component cases).
U_FROM_P = (
    "_xlfn.LAMBDA(_xlpm.press,_xlpm.vlang,_xlpm.plang,_xlpm.theta0,_xlpm.expo,"
    "IF(_xlpm.press<=0,0,"
    "_xlfn.LET(_xlpm.alpha,_xlpm.plang/_xlpm.vlang,_xlpm.target,LN(_xlpm.press),"
    "EXP(_xlfn.REDUCE(0,_xlfn.SEQUENCE(20),"
    "_xlfn.LAMBDA(_xlpm.s,_xlpm.k,"
    "_xlfn.LET(_xlpm.theta,_xlpm.theta0*EXP(_xlpm.expo*_xlpm.s),"
    "_xlpm.num,SUM(_xlpm.alpha*_xlpm.theta),"
    "_xlpm.den,1-SUM(_xlpm.theta/_xlpm.vlang),"
    "MIN(0,_xlpm.s-(LN(_xlpm.num/_xlpm.den)-_xlpm.target)/"
    "(SUM(_xlpm.alpha*_xlpm.expo*_xlpm.theta)/_xlpm.num"
    "+SUM(_xlpm.expo*_xlpm.theta/_xlpm.vlang)/_xlpm.den)))))))))"
)
U_FROM_P_HELP = ("U_FROM_P(p, VL, pL, theta0, e): remaining fraction u of the reference "
                 "component at pressure p. Ranges are the component rows VL, pL, theta0, e.")
N_STEPS = 40
COLOURS = ["1F77B4", "D62728", "2CA02C", "FF7F0E", "9467BD", "8C564B"]


def add_u_from_p(wb):
    wb.defined_names["U_FROM_P"] = DefinedName("U_FROM_P", attr_text=U_FROM_P,
                                               comment=U_FROM_P_HELP)


def build_sheet(wb, title, heading, names, vl, pl, comp, basis, p0, pressures, note):
    ws, n, cols, c0, c1, rng = write_inputs(wb, title, heading, names, vl, pl, comp,
                                            basis, p0, note)
    t0 = T0
    # remaining sorbed volumes at u in cell ref: theta_i = theta0_i * u^e_i
    th_all = lambda u: f"{rng(14)}*{u}^{rng(15)}"

    # ---- Table 1: explicit in u
    ws[f"A{t0-2}"] = "TABLE 1: choose u, calculate p"
    ws[f"A{t0-2}"].font = BOLD
    ws[f"A{t0-1}"] = f"u steps down by x{U_FACTOR} each row; p = p(u) directly, no solve."
    rfc = [L(3 + n + j) for j in range(n)]
    hdr = ["u", "p (psia)"] + [f"y {nm}" for nm in names] + [f"RF {nm}" for nm in names]
    for j, h in enumerate(hdr):
        ws.cell(row=t0, column=1 + j, value=h).font = BOLD
    for k in range(N_TABLE):
        r = t0 + 1 + k
        u = f"$A{r}"
        ws[f"A{r}"] = 1 if k == 0 else f"=A{r-1}*{U_FACTOR}"
        ws[f"B{r}"] = (f"=SUMPRODUCT({rng(11)},{th_all(u)})"
                       f"/(1-SUMPRODUCT({th_all(u)}/{rng(5)}))")
        for j in range(n):
            c = cols[j]
            ws[f"{c}{r}"] = f"={c}$11*{c}$14*{u}^{c}$15/SUMPRODUCT({rng(11)},{th_all(u)})"
            ws[f"{rfc[j]}{r}"] = f"=1-{u}^{c}$15"
        ws[f"A{r}"].number_format = "0.0000"
        ws[f"B{r}"].number_format = "0.0"
        for c in cols + rfc:
            ws[f"{c}{r}"].number_format = "0.0000"

    # ---- Table 2: explicit in pressure
    P = 4 + 2 * n                                 # one blank column after Table 1
    cP, cU = L(P), L(P + 1)
    yc = [L(P + 2 + j) for j in range(n)]
    rc = [L(P + 2 + n + j) for j in range(n)]
    dc = [L(P + 2 + 2 * n + j) for j in range(n)]
    ws[f"{cP}{t0-2}"] = "TABLE 2: choose p, calculate u with U_FROM_P"
    ws[f"{cP}{t0-2}"].font = BOLD
    ws[f"{cP}{t0-1}"] = ("Enter pressures in yellow (decreasing, no gaps). "
                         "Produced = scf/ton desorbed since the previous row (p0 for the first).")
    hdr = (["p (psia)", "u"] + [f"y {nm}" for nm in names] + [f"RF {nm}" for nm in names]
           + [f"produced {nm}" for nm in names])
    for j, h in enumerate(hdr):
        ws.cell(row=t0, column=P + j, value=h).font = BOLD
    for k in range(N_STEPS):
        r = t0 + 1 + k
        u = f"${cU}{r}"
        g = lambda body: f'=IF(${cP}{r}="","",{body})'
        ws[f"{cP}{r}"] = pressures[k] if k < len(pressures) else None
        ws[f"{cP}{r}"].fill = YELLOW
        ws[f"{cU}{r}"] = ArrayFormula(
            f"{cU}{r}", g(f"U_FROM_P(${cP}{r},{rng(5)},{rng(6)},{rng(14)},{rng(15)})"))
        for j in range(n):
            c = cols[j]
            ws[f"{yc[j]}{r}"] = g(f"{c}$11*{c}$14*{u}^{c}$15/SUMPRODUCT({rng(11)},{th_all(u)})")
            ws[f"{rc[j]}{r}"] = g(f"1-{u}^{c}$15")
            u_prev = "1" if k == 0 else f"${cU}{r-1}"
            ws[f"{dc[j]}{r}"] = g(f"{c}$14*({u_prev}^{c}$15-{u}^{c}$15)")
        ws[f"{cP}{r}"].number_format = "0.0"
        ws[f"{cU}{r}"].number_format = "0.0000"
        for c in yc + rc:
            ws[f"{c}{r}"].number_format = "0.0000"
        for c in dc:
            ws[f"{c}{r}"].number_format = "0.00"

    ws.column_dimensions["A"].width = 48
    for j in range(2, P + 2 + 3 * n):
        ws.column_dimensions[L(j)].width = 12
    for r in range(11, 17):
        for c in cols + ["B"]:
            ws[f"{c}{r}"].number_format = "0.0000"

    # ---- chart: Table 1 lines, Table 2 markers
    ch = ScatterChart()
    ch.title = "Free-gas composition: Table 1 (lines), Table 2 (markers)"
    ch.style = 13
    ch.x_axis.title = "Pressure (psia)"
    ch.y_axis.title = "Free-gas mole fraction"
    ch.x_axis.scaling.orientation = "maxMin"
    ch.x_axis.scaling.min = 0
    ch.height, ch.width = 8.5, 16
    xs1 = Reference(ws, min_col=2, min_row=t0 + 1, max_row=t0 + N_TABLE)
    last = t0 + len(pressures)
    xs2 = Reference(ws, min_col=P, min_row=t0 + 1, max_row=last)
    for j, nm in enumerate(names):
        col = COLOURS[j % len(COLOURS)]
        s1 = Series(Reference(ws, min_col=3 + j, min_row=t0 + 1, max_row=t0 + N_TABLE), xs1,
                    title=f"{nm} (Table 1)")
        s1.marker.symbol = "none"
        s1.graphicalProperties.line.solidFill = col
        s1.smooth = False
        s2 = Series(Reference(ws, min_col=P + 2 + j, min_row=t0 + 1, max_row=last), xs2,
                    title=f"{nm} (Table 2)")
        s2.marker.symbol = "circle"
        s2.marker.size = 6
        s2.marker.graphicalProperties.solidFill = col
        s2.marker.graphicalProperties.line.solidFill = col
        s2.graphicalProperties.line.noFill = True
        ch.series += [s1, s2]
    for ax in (ch.x_axis, ch.y_axis):
        ax.delete = False
        ax.majorTickMark = "out"
        ax.tickLblPos = "nextTo"
    ws.add_chart(ch, f"{L(6 + n)}2")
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
        ("  Edit the yellow cells. Each sheet has two tables from row 21:", None),
        ("  Table 1 (left) is explicit in u: u steps down and p is calculated from p(u).", None),
        ("    No solve; works in any Excel version or LibreOffice.", None),
        ("  Table 2 (right) is explicit in pressure: list the pressures you want (decreasing,", None),
        ("    no gaps, up to 40) and U_FROM_P returns u at each. Composition, recovery and the", None),
        ("    exact gas produced between consecutive pressures (scf/ton) follow.", None),
        ("  To add a component, insert a column inside the component block and copy the formulas", None),
        ("  across; all sums use SUMPRODUCT over the block.", None),
        ("  Units: scf/ton and psia as labelled; any consistent units work.", None),
        ("", None),
        ("U_FROM_P (user-defined function)", BOLD),
        ("  =U_FROM_P(p, VL, pL, theta0, e) returns u at pressure p. VL, pL, theta0 and e are the", None),
        ("  component rows of the sheet (rows 5, 6, 14, 15). It is a named LAMBDA (Formulas >", None),
        ("  Name Manager), not VBA, so the workbook stays macro-free. It needs Excel 365 or", None),
        ("  Excel 2024; older Excel and LibreOffice show #NAME? in Table 2 only. It runs 20", None),
        ("  safeguarded Newton steps on ln p vs ln u, which converge to machine precision.", None),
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
                "free", 1023.0,
                [1023, 900, 800, 700, 600, 500, 400, 300, 250, 200, 150, 100, 75, 50, 25, 14.5],
                "Initial free-gas CO2 fraction 0.4473 at 1023 psia. Closed form at 100 psia: "
                "y CO2 = 0.7116.")
    build_sheet(wb, "4-Component",
                "Four-component example (illustrative isotherms, not a specific coal)",
                ["CH4", "C2H6", "N2", "CO2"], [447.0, 379.95, 223.5, 894.0],
                [297.0, 148.5, 594.0, 148.5], [0.80, 0.04, 0.06, 0.10],
                "sorbed", 1000.0,
                [1000, 900, 800, 700, 600, 500, 400, 300, 250, 200, 150, 100, 75, 50, 25, 14.7],
                "Initial composition entered as canister (sorbed) fractions.")
    add_u_from_p(wb)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "Multicomponent_Langmuir_Depletion.xlsx")
    wb.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
