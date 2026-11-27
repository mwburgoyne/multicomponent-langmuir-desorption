# Exact multicomponent desorption for extended-Langmuir coals

If a coal's mixed-gas sorption is described by the extended Langmuir isotherm, the produced-gas composition during depletion doesn't need to be stepped out in pressure. It has a closed form. The remaining sorbed volume of every component is a power of one number, pressure follows from that number analytically, and the composition at any pressure depends only on that pressure and the initial state. That works for any number of components, with no step-size error, and it fits in a spreadsheet with no macros.

This repository has a short write-up, a small Python module, worked examples and an Excel workbook. It's a modest result. The ingredients are classical and the main gain is convenience and removing an avoidable error, but it removes a real annoyance for anyone forecasting CO2, N2 or heating value from a multicomponent CBM tank model.

## Background

Coal gas is rarely pure methane. CO2, N2 and ethane sorb with different strengths, so produced composition shifts over a well's life: weakly sorbed N2 comes off early, and strongly sorbed CO2 concentrates late. The usual equilibrium description is the extended Langmuir isotherm:

$$V_i = V_{L,i}\,\frac{y_i\,p/p_{L,i}}{1 + \sum_k y_k\,p/p_{L,k}}$$

That answers the static question (how much of each gas is sorbed at a given pressure and free-gas composition). The depletion question, what composition comes out as pressure falls, is normally answered by stepping. Seidle's textbook (2011, ch. 10) runs a cascade of equilibrium flash stages, and spreadsheets and tank models typically step pressure down and allocate each step's desorbed gas at the current composition. Either way the answer depends on the step size, and the error concentrates at low pressure, where most of the gas desorbs and where CO2 matters most.

## The result

Define $\alpha_i = p_{L,i}/V_{L,i}$ for each component. Under extended Langmuir the free and sorbed compositions are linked by $y_i = \alpha_i x_i / \sum_k \alpha_k x_k$, so the separation factor between any two components, $s_{ij} = \alpha_j/\alpha_i$, is constant. It doesn't vary with pressure or composition.

For an equilibrium tank where desorbed gas leaves at the free-gas composition and cleat free-gas storage is neglected, the depletion balance is $d\theta_i = y_i\,dV$, where $\theta_i$ is the sorbed volume of component $i$ remaining and $V$ is cumulative production. With constant separation factors this is the Rayleigh equation of batch distillation at constant relative volatility, and it integrates exactly. Pick a reference component $r$ and let $u = \theta_r/\theta_r^0$ be its remaining fraction. Then:

$$\theta_i = \theta_i^0\,u^{e_i}, \qquad e_i = \alpha_i/\alpha_r$$

The exponent is the inverse separation factor against the reference gas. Pressure follows analytically and is monotone in $u$:

$$p(u) = \frac{\sum_k \alpha_k\,\theta_k^0\,u^{e_k}}{1 - \sum_k (\theta_k^0/V_{L,k})\,u^{e_k}}$$

Everything else comes from these two equations:

- **Composition at any pressure:** solve $p(u) = p$ for the single scalar $u$ (a few Newton iterations on $\ln p$ vs $\ln u$, which is close to linear), then $y_i = \alpha_i\theta_i / \sum_k \alpha_k\theta_k$.
- **Per-species recovery:** $RF_i = 1 - u^{e_i}$.
- **Gas produced over any interval:** $\Delta\theta_i = \theta_i^0\,(u_1^{e_i} - u_2^{e_i})$. That's exact whether the interval is a month or ten years, so sales-gas quality and CO2 treating volumes carry no time-step error.
- **Any number of components:** one more component is one more term in each sum.

The choice of reference component doesn't change the answer. The code defaults to the most abundant sorbed component, which keeps $u$ well scaled when a trace gas is very weakly sorbed.

## Checks against Seidle's worked example

Seidle's chapter 10 example uses the Greaves et al. Sewickley CH4/CO2 isotherms ($V_L$ = 447/705 scf/ton, $p_L$ = 297/151 psia, $p_0$ = 1023 psia, initial free-gas CO2 fraction 0.4473). The CO2 exponent relative to CH4 is 0.3224, the number Seidle calls the selectivity factor. A reimplementation of his cascade reproduces his first stage (1023 to 881.2 psia, against his 881.3).

Each of Seidle's stages turns out to be an implicit-Euler step of the same balance $d\theta_i = y_i\,dV$, so the cascade converges to the closed form as stages shrink. At his physical cleat capacity (459 stages to 0.1 MPa, 14.5 psia) the maximum error in free-gas CO2 fraction is 0.0017. At one-tenth of that capacity (4,571 stages) it's 0.00018.

The practical problem is the coarser tables people actually build. Stepping in uniform pressure decrements down to 14.5 psia:

| Scheme | 10 steps | 20 steps | 50 steps |
|---|---|---|---|
| Explicit (vent each step's gas at start-of-step composition) | fails | fails | fails |
| Implicit (vent at end-of-step composition, a staged flash) | 0.136 | 0.089 | 0.045 |
| CO2 fraction at abandonment (closed form 0.972) | 0.836 | 0.883 | 0.927 |

The first two rows give the maximum absolute error in free-gas CO2 fraction. "Fails" means the explicit scheme drives the CH4 inventory negative before reaching abandonment. A well-chosen integrator (say RK4 in cumulative volume) avoids these errors, but the closed form makes the question go away.

![Seidle example](figures/seidle_binary.png)

## A diagnostic from production data

Since $RF_i = 1 - u^{e_i}$ for every species, plotting $\ln(1 - Q_i/G_i)$ against $\ln(1 - Q_r/G_r)$ should give straight lines through the origin, with slopes equal to the exponents. Here $Q_i$ is cumulative production of species $i$ and $G_i$ is its gas in place (total gas in place times canister composition). No pressure, isotherm or time enters. A straight line gives the in-situ exponent directly. Curvature means the separation factor is drifting with composition (the coal isn't behaving as extended Langmuir). An offset suggests the $G_i$ are wrong.

![Log-log diagnostic](figures/loglog_diagnostic.png)

Applied to the laboratory core desorption data of Connell et al. (2019), digitised from their figures and not redistributed here, the early slope was 0.36-0.37 in all three experiments, drifting later to 0.26-0.31. Neither extended Langmuir nor ideal adsorbed solution theory (IAST) reproduces that drift. So the plot is most useful exactly where the model is wrong. It also depends on canister composition: in a synthetic test a 10% overstatement of the core CO2 fraction wiped out the forecast improvement from fitting the slopes. I haven't tested it on field data.

## Limits

- **Exact for the model, not for coal.** Measured separation factors on real coals can drift with composition and moisture, and Connell et al. (2019) needed a modified extended Langmuir to fit their data. On the Seidle example, swapping extended Langmuir for IAST (Myers and Prausnitz, 1965) on the same pure-component isotherms moves the late-life CO2 fraction by up to 0.15. That's larger than any discretisation error, and it applies equally to every extended-Langmuir tool, stepped or not.
- **Cleat free-gas storage is neglected.** On the Seidle example, including it at his cleat capacity shifts the CO2 fraction by at most 0.0035.
- **Equilibrium tank.** In separate single-well compositional checks (code not included here), radial flow stayed within 0.005 of the tank result. Linear flow, with its large depleted zone next to the fracture face, departed by up to 0.08 in CO2 fraction by abandonment. There the fitted diagnostic slope becomes an effective exponent that includes transport.
- **Depletion only.** Enhanced recovery by injection involves re-adsorption fronts and needs displacement theory or simulation.

## Prior work

The power-law solution of the constant-separation-factor Rayleigh equation is textbook distillation and isotope-fractionation material (Rayleigh, 1902; Xu et al., 2023 for ternary systems). The constant separation factor of competitive Langmuir is classical in chromatography (Helfferich, 1967; Rhee et al., 1970). Pressure-swing adsorption theory has a power-law blowdown relation for binary mixtures on linear isotherms (Knaebel and Hill, 1985), extended to nonlinear uncoupled isotherms by Kayser and Knaebel (1989). I haven't been able to read those two in full. The equivalent single-component Langmuir reduction is in Upadhyay et al. (2024), who still solve the coupled balance numerically. I haven't found the combination presented here, applied to multicomponent CBM depletion with the analytic pressure closure, in the CBM literature, including Seidle's text. Given those neighbours, treat any novelty claim cautiously.

## Using it

**Python** (needs `numpy`; the examples and tests also use `scipy` and `matplotlib`):

```python
from multicomponent_langmuir import ExtendedLangmuirDepletion

m = ExtendedLangmuirDepletion(
    vl=[447.0, 379.95, 223.5, 894.0],     # scf/ton
    pl=[297.0, 148.5, 594.0, 148.5],      # psia
    p0=1000.0,
    x0=[0.80, 0.04, 0.06, 0.10],          # canister (sorbed) composition; or y0= free gas
    names=["CH4", "C2H6", "N2", "CO2"],
)
s = m.state_at_p(50.0)
s["y"], s["recovery"], s["cum_split"]     # flowing composition, RF_i, cumulative split
dv, frac = m.produced_between(400.0, 200.0)   # exact volumes and average composition
```

| File | What it does |
|---|---|
| `multicomponent_langmuir.py` | the method (about 100 lines) |
| `examples/01_seidle_binary.py` | Seidle example: closed form, pressure-step tables, cascade convergence |
| `examples/02_four_component.py` | CH4/C2H6/N2/CO2 depletion, recoveries, exact interval compositions |
| `examples/03_loglog_diagnostic.py` | the production-data diagnostic on a synthetic history |
| `tests/test_closed_form.py` | checks against direct ODE integration, Seidle's numbers and reference invariance (`pytest tests`) |
| `excel/Multicomponent_Langmuir_Depletion.xlsx` | the closed form in native Excel formulas |

**Excel.** The workbook has a binary sheet (the Seidle example) and a four-component sheet. Edit the yellow cells. A depletion table is generated directly in $u$, so it needs no iteration at all. A "state at target pressure" block solves for $u$ with 12 rows of Newton iteration written as ordinary formulas: no Goal Seek, Solver, VBA or circular references. Adding a component means adding a column. `excel/build_workbook.py` regenerates the workbook. Its results match the Python module to machine precision.

## References

- Connell, L.D., Pan, Z., Camilleri, M., 2019. The variation in produced gas composition from mixed gas coal seam reservoirs. Int. J. Coal Geol. 201, 62-75.
- Helfferich, F., 1967. Multicomponent ion exchange in fixed beds: generalized equilibrium theory for systems with constant separation factors. Ind. Eng. Chem. Fundam. 6, 362-364.
- Kayser, J.C., Knaebel, K.S., 1989. Pressure swing adsorption: development of an equilibrium theory for binary gas mixtures with nonlinear isotherms. Chem. Eng. Sci. 44, 1-8.
- Knaebel, K.S., Hill, F.B., 1985. Pressure swing adsorption: development of an equilibrium theory for gas separations. Chem. Eng. Sci. 40, 2351-2360.
- Myers, A.L., Prausnitz, J.M., 1965. Thermodynamics of mixed-gas adsorption. AIChE J. 11, 121-127.
- Rayleigh, Lord, 1902. On the distillation of binary mixtures. Philos. Mag. (Ser. 6) 4, 521-537.
- Rhee, H.-K., Aris, R., Amundson, N.R., 1970. On the theory of multicomponent chromatography. Philos. Trans. R. Soc. Lond. A 267, 419-455.
- Seidle, J., 2011. Fundamentals of Coalbed Methane Reservoir Engineering. PennWell, Tulsa.
- Upadhyay, R., Kagdi, I., Parida, B., 2024. A novel alternative method of compositional simulation: a semi-analytical approach for predicting and evaluating reservoir performance of a multicomponent coalbed methane (CBM) well. ACS Omega 9, 5637-5660.
- Xu, H., Xu, X., Cao, R., Liu, Y., Li, M., Li, W., 2023. Analytical expression and its application of Rayleigh fractionation for ternary mixtures. Chem. Eng. Sci. 268, 118411.

## Licence

MIT. Mark Burgoyne, 2026.
