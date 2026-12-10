"""Ground-layer options (docs/RESEARCH.md §5 step 3, §4.7). All experimental until phase 1.

Osborn–Sarazin relocation
    O&S 2018 §5.4 take the model's turbulence from the grid altitude z_g to
    z_g + 1 km and add it into the levels at the observatory altitude. We
    generalise that to any observer height h as

        J(h) = I(max(h, z_g + D)) + [I(z_g) − I(z_g + D)],   I(x) = ∫_x^top Cₙ² dz

    with D = 1000 m. For h ≥ z_g + D this is exactly O&S (model profile above the
    site plus the relocated lowest km). For h ≤ z_g + D it is the full model column,
    so nothing is double-counted for valley pixels. J(h) is continuous and
    non-increasing in h. This generalisation is our choice (docs/decisions.md).

W71 / Monin–Obukhov similarity (as written in OTCliM; RESEARCH §4.7)
    C_T² = θ*² z^(−2/3) g(ζ),  θ* = −w′θ′/u*,  ζ = z/L,  L = −u*³ T / (κ g w′θ′)
    g(ζ) = 4.9 (1 − 6.1ζ)^(−2/3) for ζ < 0;  4.9 (1 + 2.2 ζ^(2/3)) for ζ ≥ 0
    Cₙ² = (A P/T²)² (1 + 0.03/β)² C_T²
    w′θ′ = −H/(ρ c_p) for H positive downward (ECMWF convention [check on data]).

``w71_integral`` integrates that Cₙ² over a layer; ``calibration.w71`` builds the
w71 option's unit series from it (ticket #135).
"""

from __future__ import annotations

import numpy as np

from astroseeing.constants import CP_DRY, G0, OS_SPLIT_HEIGHT, R_DRY, TATARSKII_A, VON_KARMAN
from astroseeing.physics.integrate import integral_above


def relocated_integral_above(
    h: np.ndarray,
    cn2: np.ndarray,
    z_bot: np.ndarray,
    z_top: np.ndarray,
    z_ground_model: np.ndarray,
    depth: float = OS_SPLIT_HEIGHT,
    valid: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """O&S relocation generalised to heights ``h``.

    Returns
    -------
    (J_free, J_gl)
        J_free(h) = I(max(h, z_g + D)), shape (..., nh); J_gl = I(z_g) − I(z_g + D),
        shape (...). Total J(h) = J_free + J_gl[..., None].
    """
    zg = np.asarray(z_ground_model, dtype=np.float64)
    hh = np.asarray(h, dtype=np.float64)
    h_eff = np.maximum(hh, (zg + depth)[..., None])
    j_free = integral_above(h_eff, cn2, z_bot, z_top, valid)
    ends = np.stack([zg, zg + depth], axis=-1)
    i_ends = integral_above(ends, cn2, z_bot, z_top, valid)
    j_gl = i_ends[..., 0] - i_ends[..., 1]
    return j_free, j_gl


def w71_g(zeta: np.ndarray) -> np.ndarray:
    """Similarity function g(ζ) for C_T² (Wyngaard, Izumi & Collins 1971 form)."""
    zeta = np.asarray(zeta, dtype=np.float64)
    with np.errstate(invalid="ignore"):
        unstable = 4.9 * (1.0 - 6.1 * np.minimum(zeta, 0.0)) ** (-2.0 / 3.0)
        stable = 4.9 * (1.0 + 2.2 * np.maximum(zeta, 0.0) ** (2.0 / 3.0))
    return np.where(zeta < 0, unstable, stable)


def kinematic_heat_flux(
    sensible_heat_flux: np.ndarray,
    p_hpa: np.ndarray,
    t_k: np.ndarray,
    *,
    positive_downward: bool,
) -> np.ndarray:
    """w′θ′ (K m s⁻¹, positive upward) from a sensible heat flux H (W m⁻²).

    ``positive_downward`` has no default (ticket #135, D119): ECMWF documents its
    vertical fluxes as positive downward, so an upward (daytime) flux would be negative
    H and w′θ′ = −H/(ρ c_p), but the sign must be checked on real data (RESEARCH §4.7).
    """
    rho = np.asarray(p_hpa, dtype=np.float64) * 100.0 / (R_DRY * np.asarray(t_k, dtype=np.float64))
    sign = -1.0 if positive_downward else 1.0
    return sign * np.asarray(sensible_heat_flux, dtype=np.float64) / (rho * CP_DRY)


def w71_cn2(
    z: np.ndarray,
    p_hpa: np.ndarray,
    t_k: np.ndarray,
    wtheta: np.ndarray,
    ustar: np.ndarray,
    bowen: np.ndarray | None = None,
    a: float = TATARSKII_A,
    kappa: float = VON_KARMAN,
    g: float = G0,
) -> np.ndarray:
    """Cₙ² (m^(−2/3)) at height ``z`` above ground (m) from surface-layer similarity.

    ``bowen=None`` omits the humidity correction (1 + 0.03/β)², i.e. β → ∞.
    """
    z = np.asarray(z, dtype=np.float64)
    t = np.asarray(t_k, dtype=np.float64)
    wt = np.asarray(wtheta, dtype=np.float64)
    us = np.asarray(ustar, dtype=np.float64)
    theta_star = -wt / us
    with np.errstate(divide="ignore", invalid="ignore"):
        obukhov = -(us**3) * t / (kappa * g * wt)
        zeta = np.where(wt == 0, 0.0, z / obukhov)
    ct2 = theta_star**2 * z ** (-2.0 / 3.0) * w71_g(zeta)
    humid = 1.0 if bowen is None else (1.0 + 0.03 / np.asarray(bowen, dtype=np.float64)) ** 2
    return (a * np.asarray(p_hpa, dtype=np.float64) / t**2) ** 2 * humid * ct2


#: Gauss–Legendre nodes for :func:`w71_integral`. In s = z^(1/3) the stable branch is a
#: quadratic in s (exact) and the unstable one is smooth; 48 nodes keep the unstable
#: branch within 1e-12 relative of the incomplete-beta closed form for Obukhov lengths
#: from −1 m to −10⁶ m over 1 m to 1 km (tests/test_ground_layer_w71.py).
W71_QUADRATURE_NODES = 48


def w71_integral(
    z_bottom: np.ndarray,
    z_top: np.ndarray,
    p_hpa: np.ndarray,
    t_k: np.ndarray,
    wtheta: np.ndarray,
    ustar: np.ndarray,
    nodes: int = W71_QUADRATURE_NODES,
) -> np.ndarray:
    """∫ Cₙ² dz (m^(1/3)) of :func:`w71_cn2` from ``z_bottom`` to ``z_top`` (m above the
    ground), with ``p_hpa`` and ``t_k`` held through the layer; 0 where
    ``z_top <= z_bottom``. Arguments broadcast; ``z_bottom`` must be > 0.

    Integrated by Gauss–Legendre in s = z^(1/3), where dz = 3 s² ds cancels the
    z^(−2/3) of C_T²: the integrand is then smooth on both branches of g(ζ). A zero
    friction velocity gives NaN (the formula divides by it); the caller counts it.
    """
    zb = np.asarray(z_bottom, dtype=np.float64)
    if np.any(zb <= 0):
        raise ValueError("z_bottom must be > 0 (C_T² ∝ z^(−2/3) diverges at the ground)")
    zt = np.maximum(np.asarray(z_top, dtype=np.float64), zb)
    x, w = np.polynomial.legendre.leggauss(nodes)
    s0, s1 = np.cbrt(zb)[..., None], np.cbrt(zt)[..., None]
    s = s0 + (s1 - s0) * (x + 1.0) / 2.0
    ex = (..., None)
    # A heat flux near zero can overflow L to ±inf, which gives ζ = 0: the neutral limit.
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        cn2 = w71_cn2(
            s**3,
            np.asarray(p_hpa, dtype=np.float64)[ex],
            np.asarray(t_k, dtype=np.float64)[ex],
            np.asarray(wtheta, dtype=np.float64)[ex],
            np.asarray(ustar, dtype=np.float64)[ex],
        )
        return (cn2 * 3.0 * s**2) @ w * (s1 - s0)[..., 0] / 2.0
