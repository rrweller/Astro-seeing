"""The W71 ground-layer integral (ticket #135, spec #128 decision 7, D59 item 5, D119).

W71's Cₙ² (RESEARCH §4.7, ``physics.groundlayer.w71_cn2``) integrated over height,
from the instrument height above the ground up to a top height, with the surface
pressure and 2 m temperature held through the layer.

Known answers, worked by hand from the formula of RESEARCH §4.7:

* **Stable** (ζ ≥ 0): g = 4.9 (1 + 2.2 ζ^(2/3)), so
  ∫ z^(−2/3) g dz = 4.9 [3 (z₁^(1/3) − z₀^(1/3)) + 2.2 L^(−2/3) (z₁ − z₀)].
  With z₀ = 8 m, z₁ = 1000 m (cube roots 2 and 10) and L = 125 m (L^(2/3) = 25):
  4.9 (3 · 8 + 2.2 · 992 / 25) = 4.9 · 111.296 = 545.3504 m^(1/3).
* **Unstable** (ζ < 0): g = 4.9 (1 + a z)^(−2/3) with a = 6.1/|L|. With L = −6.1 m
  (a = 1 m⁻¹) the substitution u = z/(1 + z) gives
  ∫ z^(−2/3) (1 + z)^(−2/3) dz = B(u; 1/3, 1/3), the incomplete beta function, between
  u₀ = 8/9 and u₁ = 1000/1001; times 4.9.

Each is multiplied by θ*² (A P/T²)², θ* = −w′θ′/u*. The integration (Gauss–Legendre in
s = z^(1/3)) is exact for the stable branch (a quadratic in s) and within 1e-12
relative for the unstable branch at these inputs.
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.special import beta, betainc

from astroseeing import constants as K
from astroseeing.calibration.w71 import W71Inputs, w71_cell_series
from astroseeing.physics import groundlayer
from astroseeing.qc import QCCounts

P_HPA, T_K, USTAR = 750.0, 280.0, 0.5


def _wtheta_for(obukhov_m: float) -> float:
    """The kinematic heat flux (K m s⁻¹, positive upward) that gives Obukhov length L."""
    return -(USTAR**3) * T_K / (K.VON_KARMAN * K.G0 * obukhov_m)


def _scale(wtheta: float) -> float:
    theta_star = -wtheta / USTAR
    return theta_star**2 * (K.TATARSKII_A * P_HPA / T_K**2) ** 2


def test_stable_known_answer():
    wt = _wtheta_for(125.0)
    assert wt < 0  # downward heat flux: stable
    got = groundlayer.w71_integral(8.0, 1000.0, P_HPA, T_K, wt, USTAR)
    assert float(got) == pytest.approx(_scale(wt) * 545.3504, rel=1e-12)


def test_unstable_known_answer():
    wt = _wtheta_for(-6.1)
    assert wt > 0  # upward heat flux: unstable
    u0, u1 = 8.0 / 9.0, 1000.0 / 1001.0
    by_hand = 4.9 * beta(1 / 3, 1 / 3) * (betainc(1 / 3, 1 / 3, u1) - betainc(1 / 3, 1 / 3, u0))
    got = groundlayer.w71_integral(8.0, 1000.0, P_HPA, T_K, wt, USTAR)
    assert float(got) == pytest.approx(_scale(wt) * by_hand, rel=1e-12)


def test_neutral_hour_gives_zero():
    assert float(groundlayer.w71_integral(8.0, 1000.0, P_HPA, T_K, 0.0, USTAR)) == 0.0


@pytest.mark.parametrize("obukhov_m", [-1.0, -10.0, -100.0, -1e4, -1e6])
@pytest.mark.parametrize(("z0", "z1"), [(1.0, 1000.0), (7.5, 1000.0), (7.5, 30.0), (30.0, 300.0)])
def test_unstable_integration_accuracy(obukhov_m, z0, z1):
    """The stated accuracy: within 1e-12 of the closed form a^(−1/3) B(u; 1/3, 1/3),
    u = a z / (1 + a z), over the whole range the series meets."""
    wt = _wtheta_for(obukhov_m)
    a = 6.1 / abs(obukhov_m)
    u0, u1 = a * z0 / (1 + a * z0), a * z1 / (1 + a * z1)
    closed = (
        4.9
        * a ** (-1 / 3)
        * beta(1 / 3, 1 / 3)
        * (betainc(1 / 3, 1 / 3, u1) - betainc(1 / 3, 1 / 3, u0))
    )
    got = groundlayer.w71_integral(z0, z1, P_HPA, T_K, wt, USTAR)
    assert float(got) == pytest.approx(_scale(wt) * closed, rel=1e-12)


# --- the per-cell series from ERA5's surface fields (calibration.w71) -----------------


SP_PA = P_HPA * 100.0
RHO_CP = SP_PA / (K.R_DRY * T_K) * K.CP_DRY


def _cell(h_w_m2, blh_m, *, ustar=USTAR, sign="downward", z_instrument=8.0, qc=None):
    """One cell's series from ERA5-style inputs (H in W m⁻², sp in Pa), all hours alike
    except where an argument is an array."""
    n = max(np.size(h_w_m2), np.size(blh_m), np.size(ustar))
    full = lambda v: np.broadcast_to(np.asarray(v, float), (n,))  # noqa: E731
    return w71_cell_series(
        sensible_heat_flux=full(h_w_m2),
        friction_velocity=full(ustar),
        surface_pressure=full(SP_PA),
        temperature_2m=full(T_K),
        boundary_layer_height=full(blh_m),
        inputs=W71Inputs(instrument_height_m=z_instrument, heat_flux_positive=sign),
        qc=qc if qc is not None else QCCounts(),
    )


def _stable_h(sign="downward"):
    """H (W m⁻²) that, read with ``sign``, gives L = 125 m (stable)."""
    wt = _wtheta_for(125.0)  # < 0: heat going down
    return -wt * RHO_CP if sign == "downward" else wt * RHO_CP


def test_top_is_the_boundary_layer_below_1km_and_1km_above_it():
    wt = _wtheta_for(125.0)
    # z₀ = 8 m. blh = 343 m (cube root 7): 4.9 (3 · 5 + 2.2 · 335 / 25) = 217.952.
    # blh = 2500 m: the top is 1 km, 545.3504 as in the stable known answer.
    got = _cell(_stable_h(), np.array([343.0, 2500.0]))
    np.testing.assert_allclose(got, _scale(wt) * np.array([217.952, 545.3504]), rtol=1e-12)


def test_flipping_the_sign_input_turns_an_unstable_hour_stable():
    h = -100.0  # W m⁻²: upward if ECMWF's positive-downward convention holds
    wt = 100.0 / RHO_CP  # its kinematic size, K m s⁻¹
    down = _cell(h, 600.0, sign="downward")
    up = _cell(h, 600.0, sign="upward")
    # "downward": w′θ′ = −H/(ρ c_p) > 0, unstable; "upward": w′θ′ = H/(ρ c_p) < 0, stable.
    np.testing.assert_allclose(
        down, groundlayer.w71_integral(8.0, 600.0, P_HPA, T_K, wt, USTAR), rtol=1e-12
    )
    np.testing.assert_allclose(
        up, groundlayer.w71_integral(8.0, 600.0, P_HPA, T_K, -wt, USTAR), rtol=1e-12
    )
    # g(ζ) < 4.9 unstable, > 4.9 stable; the same |θ*|, so stable is larger here.
    assert up[0] > down[0] > 0


@pytest.mark.parametrize("sign", [None, "", "positive", "down"])
def test_the_sign_has_no_default_and_only_two_values(sign):
    with pytest.raises((TypeError, ValueError)):
        W71Inputs(instrument_height_m=7.5)  # type: ignore[call-arg]
    with pytest.raises(ValueError, match="heat_flux_positive"):
        W71Inputs(instrument_height_m=7.5, heat_flux_positive=sign)


@pytest.mark.parametrize("z", [0.0, -1.0, 1000.0, float("nan")])
def test_the_instrument_height_must_lie_inside_the_layer(z):
    with pytest.raises(ValueError, match="instrument_height_m"):
        W71Inputs(instrument_height_m=z, heat_flux_positive="downward")


def test_a_boundary_layer_at_or_below_the_instrument_gives_zero_and_is_counted():
    qc = QCCounts()
    got = _cell(_stable_h(), np.array([5.0, 8.0, 300.0]), qc=qc)
    assert got[0] == 0.0 and got[1] == 0.0 and got[2] > 0
    assert qc["w71_boundary_layer_at_or_below_instrument"] == 2
    assert qc.totals["w71_boundary_layer_at_or_below_instrument"] == 3


def test_a_zero_friction_velocity_is_missing_and_counted():
    qc = QCCounts()
    got = _cell(_stable_h(), 300.0, ustar=np.array([0.0, USTAR]), qc=qc)
    assert np.isnan(got[0]) and got[1] > 0
    assert qc["w71_friction_velocity_zero"] == 1
    assert qc.totals["w71_friction_velocity_zero"] == 2


_hours = st.fixed_dictionaries(
    {
        "h": st.floats(-600.0, 600.0),
        "ustar": st.floats(0.01, 2.0),
        "sp": st.floats(50_000.0, 105_000.0),
        "t": st.floats(220.0, 320.0),
        "blh": st.floats(1.0, 4000.0),
        "z0": st.floats(0.5, 50.0),
        "sign": st.sampled_from(["downward", "upward"]),
        "lower": st.floats(0.0, 1.0),
    }
)


def _cell_of(d, blh):
    return w71_cell_series(
        sensible_heat_flux=np.array([d["h"]]),
        friction_velocity=np.array([d["ustar"]]),
        surface_pressure=np.array([d["sp"]]),
        temperature_2m=np.array([d["t"]]),
        boundary_layer_height=np.array([blh]),
        inputs=W71Inputs(instrument_height_m=d["z0"], heat_flux_positive=d["sign"]),
        qc=QCCounts(),
    )[0]


@settings(max_examples=300, deadline=None)
@given(_hours)
def test_never_negative_and_never_larger_with_a_lower_top(d):
    """Never negative; a lower boundary layer never gives more."""
    high = _cell_of(d, d["blh"])
    low = _cell_of(d, d["blh"] * d["lower"])
    assert np.isfinite(high) and high >= 0
    assert np.isfinite(low) and 0 <= low <= high * (1 + 1e-12)
