"""Checks: closed form vs direct ODE integration, reference invariance, and
Seidle's (2011) worked CH4/CO2 example (Greaves et al. Sewickley isotherms)."""

import os
import sys

import numpy as np
from scipy.integrate import solve_ivp

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from multicomponent_langmuir import ExtendedLangmuirDepletion as ELD  # noqa: E402

PSI_PER_MPA = 145.0377
SEIDLE = dict(vl=[447.0, 705.0], pl=[297.0, 151.0], p0=1023.0, y0=[1 - 0.4473, 0.4473])
TERNARY = dict(vl=[300.0, 600.0, 150.0], pl=[400.0, 200.0, 800.0], p0=1000.0, x0=[0.7, 0.2, 0.1])


def test_seidle_exponent_and_values():
    m = ELD(**SEIDLE, ref=0)                      # CH4 reference
    assert abs(m.e[1] - 0.3224) < 1e-4            # Seidle's "selectivity factor"
    # free-gas CO2 fraction at fixed pressures (MPa), manuscript Table 3
    for p_mpa, y_ref in [(5.0, 0.4660), (2.5, 0.5227), (1.0, 0.6467),
                         (0.5, 0.7706), (0.25, 0.8867), (0.1, 0.9721)]:
        y = m.state_at_p(p_mpa * PSI_PER_MPA)["y"][1]
        assert abs(y - y_ref) < 6e-5, (p_mpa, y)


def test_seidle_recovery():
    m = ELD(**SEIDLE)
    s = m.state_at_p(15.0)
    assert abs(s["recovery"][0] - 0.996) < 5e-4 and abs(s["recovery"][1] - 0.828) < 5e-4
    assert abs(s["cum_split"][1] - 0.676) < 5e-4


def test_reference_invariance():
    a, b, c = (ELD(**TERNARY, ref=r) for r in range(3))
    for p in [900.0, 400.0, 100.0, 20.0]:
        ya, yb, yc = (m.state_at_p(p)["y"] for m in (a, b, c))
        assert np.allclose(ya, yb, atol=1e-10) and np.allclose(ya, yc, atol=1e-10)


def test_against_ode():
    """Integrate d(theta_i)/dV = -y_i(theta) directly; compare at the ODE's own pressure."""
    m = ELD(**TERNARY)

    def rhs(_, th):
        at = m.alpha * th
        return -at / at.sum()

    sol = solve_ivp(rhs, [0, 0.9 * m.theta0.sum()], m.theta0, rtol=1e-12, atol=1e-12,
                    dense_output=True, method="DOP853")
    for V in np.linspace(0.05, 0.85, 9) * m.theta0.sum():
        th = sol.sol(V)
        p = np.sum(m.alpha * th) / (1 - np.sum(th / m.vl))
        y_ode = m.alpha * th / np.sum(m.alpha * th)
        assert np.allclose(m.state_at_p(p)["y"], y_ode, atol=1e-8)


def test_mass_balance_and_increments():
    m = ELD(**TERNARY)
    dv1, _ = m.produced_between(1000.0, 500.0)
    dv2, _ = m.produced_between(500.0, 50.0)
    dv, _ = m.produced_between(1000.0, 50.0)
    assert np.allclose(dv1 + dv2, dv, rtol=1e-12)
    s = m.state_at_p(50.0)
    assert np.allclose(s["theta"] + dv, m.theta0, rtol=1e-12)


def test_inversion_robust():
    m = ELD(vl=[300, 600, 150, 400], pl=[400, 200, 800, 150], p0=2000.0,
            x0=[0.001, 0.2, 0.0005, 0.7985])
    for p in np.geomspace(1999.0, 0.5, 60):
        assert abs(m.p_at_u(m.u_at_p(p)) / p - 1) < 1e-9
