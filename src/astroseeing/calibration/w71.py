"""The W71 unit ground-layer series (ticket #135, spec #128 decision 7, D59 item 5, D119).

Calibration's stage 2 (#123) fits J_cal = K · J_model + x · g, one number x per
ground-layer option. For the ``w71`` option, g is, per stored hour, W71's Cₙ²
(RESEARCH §4.7, ``physics.groundlayer``) integrated from the instrument height above
the ground up to the lower of the boundary-layer height and 1 km
(:func:`w71_cell_series`). :func:`site_model_series` computes it in each cell it uses
and blends it with the cells' weights, like the ``relocation`` series
(:func:`w71_blend`), when given :class:`W71Inputs`.

* **Inputs** (ERA5 single-level fields, CDS names in :data:`W71_SURFACE_VARIABLES`):
  the instantaneous surface sensible heat flux H (W m⁻²), friction velocity u*
  (m s⁻¹), surface pressure (Pa), 2 m temperature (K) and boundary-layer height
  (m above the ground). Surface pressure and 2 m temperature stand for P and T through
  the whole layer (in ρ, in the Obukhov length and in (A P/T²)²).
* **The Bowen-ratio term** (1 + 0.03/β)² is 1: no store holds a moisture flux (D59
  item 5). The settings say so, and the log says it once per series.
* **The heat-flux sign convention** has no default: ``heat_flux_positive`` is
  ``"downward"`` (H > 0 is heat into the ground) or ``"upward"``. ECMWF's convention
  is thought to be downward-positive, but its ERA5 documentation page states that only
  for moisture fluxes (Guidelines, item 15; read 2026-12-10). RESEARCH §4.7 requires
  it to be checked on real data (daytime heating over land must come out as an upward
  w′θ′); stage 2 makes that check before it fits, and the series records the choice it
  was given.
* **Hours the formula cannot serve**, counted by reason in the series' QC counts and
  never filled: a boundary layer at or below the instrument gives 0
  (``w71_boundary_layer_at_or_below_instrument``); u* = 0, which the formula divides
  by, gives NaN (``w71_friction_velocity_zero``); a non-finite input gives NaN
  (``w71_input_not_finite``). A blended hour with any NaN cell is NaN
  (``w71_hours_missing``).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from astroseeing.physics.groundlayer import (
    W71_QUADRATURE_NODES,
    kinematic_heat_flux,
    w71_integral,
)
from astroseeing.qc import QCCounts

log = logging.getLogger(__name__)

#: The series' top: the lower of the boundary-layer height and 1 km above the ground
#: (D59 item 5).
W71_CEILING_M = 1000.0

#: The two sign conventions for the sensible heat flux H.
HEAT_FLUX_CONVENTIONS = ("downward", "upward")

#: CDS names of the single-level variables the series reads, per cell.
W71_SURFACE_VARIABLES = (
    "instantaneous_surface_sensible_heat_flux",
    "friction_velocity",
    "surface_pressure",
    "2m_temperature",
    "boundary_layer_height",
)

BOWEN_STATEMENT = "Bowen-ratio term = 1"


@dataclass(frozen=True, kw_only=True)
class W71Inputs:
    """What the W71 series needs beyond the stores: both have no default.

    ``instrument_height_m``: the instrument's height above the ground at the site
    (e.g. Paranal's DIMM, 7.5 m), 0 < z < 1 km. ``heat_flux_positive``: which way a
    positive stored H points, ``"downward"`` or ``"upward"``.
    """

    instrument_height_m: float
    heat_flux_positive: str

    def __post_init__(self) -> None:
        z = self.instrument_height_m
        if not (isinstance(z, int | float) and math.isfinite(z) and 0 < z < W71_CEILING_M):
            raise ValueError(
                f"instrument_height_m must be above the ground and below {W71_CEILING_M} m, "
                f"got {z!r}"
            )
        if self.heat_flux_positive not in HEAT_FLUX_CONVENTIONS:
            raise ValueError(
                f"heat_flux_positive must be one of {HEAT_FLUX_CONVENTIONS} (no default: "
                f"the sign is checked on real data first), got {self.heat_flux_positive!r}"
            )

    def settings(self) -> dict[str, Any]:
        return {
            "status": "computed",
            "instrument_height_m": float(self.instrument_height_m),
            "heat_flux_positive": self.heat_flux_positive,
            "heat_flux_sign": (
                "as given, not checked here: stage 2 checks it on real data (RESEARCH §4.7)"
            ),
            "bowen_ratio_term": 1.0,
            "bowen": f"{BOWEN_STATEMENT} (D59 item 5: no store holds a moisture flux)",
            "top": f"min(boundary-layer height, {W71_CEILING_M:g} m) above the ground",
            "ceiling_m": W71_CEILING_M,
            "pressure_temperature": "surface pressure and 2 m temperature, through the layer",
            "integration": f"Gauss–Legendre, {W71_QUADRATURE_NODES} nodes in z^(1/3)",
            "integration_rel_error": 1e-12,
            "blend": "per cell, then the cells' weights, as the relocation series",
        }


def w71_cell_series(
    *,
    sensible_heat_flux: np.ndarray,
    friction_velocity: np.ndarray,
    surface_pressure: np.ndarray,
    temperature_2m: np.ndarray,
    boundary_layer_height: np.ndarray,
    inputs: W71Inputs,
    qc: QCCounts,
) -> np.ndarray:
    """One cell's W71 unit series (m^(1/3)) per hour, from its ERA5 surface fields
    (H in W m⁻², u* in m s⁻¹, sp in Pa, 2 m temperature in K, boundary-layer height in
    m above the ground). Hours it cannot serve are counted in ``qc`` (module docstring)."""
    h, us, sp, t2, blh = (
        np.asarray(a, dtype=np.float64)
        for a in (
            sensible_heat_flux,
            friction_velocity,
            surface_pressure,
            temperature_2m,
            boundary_layer_height,
        )
    )
    finite = np.isfinite(h) & np.isfinite(us) & np.isfinite(sp) & np.isfinite(t2) & np.isfinite(blh)
    if np.any(finite & (us < 0)):
        raise ValueError(
            f"a negative friction velocity at hour index {int(np.argmax(finite & (us < 0)))}"
        )
    no_ustar = finite & (us == 0)
    z0 = inputs.instrument_height_m
    below = finite & ~no_ustar & (blh <= z0)
    qc.add("w71_input_not_finite", int((~finite).sum()), h.size)
    qc.add("w71_friction_velocity_zero", int(no_ustar.sum()), h.size)
    qc.add("w71_boundary_layer_at_or_below_instrument", int(below.sum()), h.size)

    ok = finite & ~no_ustar
    p_hpa = sp / 100.0
    wt = kinematic_heat_flux(
        h, p_hpa, t2, positive_downward=inputs.heat_flux_positive == "downward"
    )
    top = np.minimum(blh, W71_CEILING_M)
    with np.errstate(invalid="ignore"):
        j = w71_integral(z0, np.where(ok, top, z0), p_hpa, t2, wt, np.where(ok, us, 1.0))
    return np.where(ok, j, np.nan)


def w71_blend(
    values: Mapping[str, np.ndarray],
    weights: np.ndarray,
    inputs: W71Inputs,
    qc: QCCounts,
) -> np.ndarray:
    """The W71 unit series at a site: :func:`w71_cell_series` in each cell, then the
    weighted sum with the weights J was blended with. ``values``: per CDS name of
    :data:`W71_SURFACE_VARIABLES`, the cells' values (cells × hours)."""
    per_cell = np.stack(
        [
            w71_cell_series(
                sensible_heat_flux=values["instantaneous_surface_sensible_heat_flux"][k],
                friction_velocity=values["friction_velocity"][k],
                surface_pressure=values["surface_pressure"][k],
                temperature_2m=values["2m_temperature"][k],
                boundary_layer_height=values["boundary_layer_height"][k],
                inputs=inputs,
                qc=qc,
            )
            for k in range(len(weights))
        ]
    )
    blended = np.asarray(weights, dtype=np.float64) @ per_cell
    qc.add("w71_hours_missing", int(np.isnan(blended).sum()), blended.size)
    log.info(
        "W71 series: %s; heat flux positive %s (as given); instrument %.2f m",
        BOWEN_STATEMENT,
        inputs.heat_flux_positive,
        inputs.instrument_height_m,
    )
    return blended
