"""The site model series: the model's J at a site, the way the map computes it (#118).

Spec #108, Implementation Decision 1 (D58 item 7, D68, D105). One call,
:func:`site_model_series`, gives for one site, one Cₙ² model and a time range, per
stored hour:

* J above the observer, above observer + 0.5 km and above observer + 1 km;
* the relocation base (D7): J above max(observer, cell ground + 1 km), which replaces
  J above the observer under the ``relocation`` ground-layer option so the lowest
  kilometre above the cell ground is never counted twice;
* the unit ground-layer series: for ``relocation`` the model's J between the cell
  ground and 1 km above it (D7), for ``constant`` 1;
* counts (masked levels, cells where the observer was clipped to the cell surface,
  unstable-layer firings), the input store ids and hashes, and its settings.

Estimators (the site estimators of D59 item 4):

* ``product`` (E2, the default): for each of the four ERA5 cells around the site, the
  column from that cell's own orography up, the cell's height table, read at the
  site's elevation (below the cell's surface the site sits on it, and is counted),
  then blended bilinearly in J, never in seeing. The unit series are blended alike.
* ``nearest-site`` (E1): the nearest cell, its table read at the site's elevation.
* ``nearest-surface`` (E0): the nearest cell, from its own surface (the observer is
  put at the cell's orography; the site's elevation is not used).

J is computed with the Cₙ² model's own constant set to 1 for Osborn–Sarazin, so a
fitted K compares directly with their 6.0; Tatarskii + HMNSP99 is as printed (D68
item 6). No tower height is added to the column (D54 item 3); the site elevation is
an input (the CT looks it up from GLO-30, D75).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from astroseeing.constants import OS_A, OS_SPLIT_HEIGHT
from astroseeing.physics.groundlayer import relocated_integral_above
from astroseeing.physics.heighttable import (
    HEIGHT_GRID_M,
    build_height_table,
    read_height_table,
)
from astroseeing.physics.profile import BI2023_MODEL, Cn2Model, compute_profile
from astroseeing.qc import QCCounts
from astroseeing.repro.reader import HourGrid, StoreRef, read_site, site_stencil
from astroseeing.repro.rules import COORD_DECIMALS, Bilinear, Nearest

log = logging.getLogger(__name__)

ESTIMATORS = ("product", "nearest-site", "nearest-surface")
UNSTABLE_RULES = ("zero", "abs")

#: The two Cₙ² models the calibration fits, with K's zero point (D68 item 6):
#: Osborn–Sarazin with its constant set to 1 (the fitted K then replaces their 6.0),
#: and Tatarskii + HMNSP99 as printed (Bi et al.'s constants, RESEARCH §4.4).
CN2_MODELS: dict[str, Cn2Model] = {
    "osborn_sarazin": Cn2Model(kind="osborn_sarazin", a=OS_A, k=1.0, unstable="zero"),
    "tatarskii_hmnsp99": BI2023_MODEL,
}

#: Above the observer: 0.5 km (TMT's MASS split) and 1 km (ESO's, and the free atmosphere).
OFFSETS_M = (500.0, 1000.0)
#: The relocation's depth: the lowest kilometre above the cell ground (D7).
RELOCATION_DEPTH_M = OS_SPLIT_HEIGHT


@dataclass(frozen=True)
class CellUse:
    """One ERA5 cell that went into the series."""

    point: tuple[float, float]  # (lat, lon), lon in −180..180
    weight: float  # its bilinear weight in J (1 for the nearest-cell estimators)
    orography_m: float  # the cell's surface, static z/g₀
    observer_m: float  # the height its table was read at
    clipped: bool  # the site's elevation was below the cell's surface

    def as_dict(self) -> dict[str, Any]:
        return {
            "lat": self.point[0],
            "lon": self.point[1],
            "weight": self.weight,
            "orography_m": self.orography_m,
            "observer_m": self.observer_m,
            "clipped": self.clipped,
        }


@dataclass
class SiteModelSeries:
    """The model's hourly J at a site (m^(1/3)); each array has one value per hour."""

    times: np.ndarray  # datetime64[s]
    j_above_observer: np.ndarray
    j_above_observer_0_5km: np.ndarray
    j_above_observer_1km: np.ndarray
    relocation_base: np.ndarray
    unit_relocation: np.ndarray
    unit_constant: np.ndarray
    cells: tuple[CellUse, ...]
    qc: QCCounts
    inputs: tuple[StoreRef, ...]
    settings: dict[str, Any] = field(default_factory=dict)

    @property
    def counts(self) -> dict[str, int]:
        """The three counts the calibration reports (all also in :attr:`qc`)."""
        return {
            "masked_levels": self.qc["level_below_orography"],
            "clipped_cells": self.qc["observer_clipped_to_cell_surface"],
            "unstable_layers": self.qc["os_unstable_layers"],
        }


def _iso(x: dt.datetime | np.datetime64 | str) -> str:
    if isinstance(x, dt.datetime):
        if x.tzinfo is None:
            raise ValueError("naive datetime; pass UTC-aware times")
        x = x.astimezone(dt.UTC).replace(tzinfo=None)
    return str(np.datetime64(x, "s")) + "Z"


def _model(cn2_model: str, unstable: str) -> Cn2Model:
    if cn2_model not in CN2_MODELS:
        raise ValueError(f"cn2_model must be one of {sorted(CN2_MODELS)}, got {cn2_model!r}")
    if unstable not in UNSTABLE_RULES:
        raise ValueError(f"unstable must be one of {UNSTABLE_RULES}, got {unstable!r}")
    model = CN2_MODELS[cn2_model]
    if model.kind == "osborn_sarazin":
        return replace(model, unstable=unstable)
    if unstable != "zero":
        raise ValueError("the unstable-layer rule applies to Osborn–Sarazin only")
    return model


def _round(x: float) -> float:
    return float(np.round(x, COORD_DECIMALS))


def _wrap(x: float) -> float:
    return (x + 180.0) % 360.0 - 180.0


def site_model_series(
    stores: Sequence[Path],
    *,
    static_store: Path,
    lat: float,
    lon: float,
    elevation_m: float,
    start: dt.datetime | np.datetime64 | str,
    end: dt.datetime | np.datetime64 | str,
    expected: HourGrid,
    cn2_model: str = "osborn_sarazin",
    unstable: str = "zero",
    estimator: str = "product",
    data_root: Path | None = None,
) -> SiteModelSeries:
    """The model's J at the site over [start, end), hour by hour.

    ``stores``: pressure-level stores of one level set (either layout, any order),
    read through the reproductions' site reader with the hours ``expected`` declared:
    a missing, duplicate or unexpected hour raises naming the first one, and so does
    a store without one of the cells the estimator needs. ``static_store``: the
    area's static store (each cell's orography masks its underground levels).
    ``elevation_m``: the site's terrain height (m above mean sea level), no tower.
    ``cn2_model``: a key of :data:`CN2_MODELS`. ``unstable``: ``zero`` (D5, default)
    or ``abs``, Osborn–Sarazin only. ``estimator``: one of :data:`ESTIMATORS`.

    Raises ``ValueError`` if a height read falls outside the table's grid (−500 m to
    9000 m), for example a site above 8000 m (its +1 km read would pass 9000 m).
    """
    model = _model(cn2_model, unstable)
    if estimator not in ESTIMATORS:
        raise ValueError(f"estimator must be one of {ESTIMATORS}, got {estimator!r}")
    if not np.isfinite(elevation_m):
        raise ValueError("elevation_m must be finite")

    rule = Bilinear() if estimator == "product" else Nearest()
    stencil = site_stencil(stores, lat=lat, lon=lon, rule=rule)
    ny, nx = stencil.lat.size, stencil.dlon.size
    # Each point's weight, by the reader's own bilinear rule applied to unit vectors.
    weights = rule.combine(np.eye(ny * nx).reshape(ny * nx, ny, nx), stencil, lat)

    qc = QCCounts()
    inputs: list[StoreRef] = []
    cells: list[CellUse] = []
    totals: dict[str, np.ndarray] = {}
    times: np.ndarray | None = None
    # North → south, then west → east, as the reader lists its points.
    for k in [iy * nx + ix for iy in reversed(range(ny)) for ix in range(nx)]:
        point = (_round(stencil.lat[k // nx]), _round(_wrap(lon + stencil.dlon[k % nx])))
        cols = read_site(
            stores,
            lat=point[0],
            lon=point[1],
            rule=Nearest(),
            start=start,
            end=end,
            static_store=static_store,
            expected=expected,
            data_root=data_root,
        )
        if cols.points != (point,):  # the reader picked another cell: never silently
            raise AssertionError(f"read {cols.points} for the cell at {point}")
        if times is None:
            times = cols.times
        elif not np.array_equal(times, cols.times):  # read_site checks every cell's hours
            raise AssertionError(f"the cell at {point} gave other hours")
        for ref in cols.inputs:
            if ref not in inputs:
                inputs.append(ref)

        prof = compute_profile(
            cols.z_m,
            cols.t_k,
            cols.u,
            cols.v,
            cols.p_hpa,
            model,
            surface_height_m=cols.orography_m,
        )
        qc.merge(prof.qc)
        zg = cols.orography_m
        table = build_height_table(prof)
        site_h = zg if estimator == "nearest-surface" else float(elevation_m)
        j_obs, clipped = read_height_table(table, site_h, surface_m=zg)
        observer = max(site_h, zg)
        j_05, _ = read_height_table(table, observer + OFFSETS_M[0], surface_m=zg)
        j_1, _ = read_height_table(table, observer + OFFSETS_M[1], surface_m=zg)
        base, _ = read_height_table(table, max(observer, zg + RELOCATION_DEPTH_M), surface_m=zg)
        s = prof.slabs
        _, unit_reloc = relocated_integral_above(
            np.array([observer]),
            prof.cn2,
            s.z_bot,
            s.z_top,
            np.full(cols.times.shape, zg),
            depth=RELOCATION_DEPTH_M,
            valid=s.valid,
        )
        clipped_here = bool(np.any(clipped))
        qc.add("observer_clipped_to_cell_surface", int(clipped_here), 1)
        w = float(weights[k])
        cells.append(CellUse(point, w, float(zg), float(observer), clipped_here))
        for name, values in (
            ("j_above_observer", j_obs),
            ("j_above_observer_0_5km", j_05),
            ("j_above_observer_1km", j_1),
            ("relocation_base", base),
            ("unit_relocation", unit_reloc),
        ):
            totals[name] = totals.get(name, 0.0) + w * np.asarray(values, dtype=np.float64)

    assert times is not None
    settings = {
        "estimator": estimator,
        "cn2_model": cn2_model,
        "cn2_constant": model.k if model.kind == "osborn_sarazin" else "as printed",
        "unstable": unstable if model.kind == "osborn_sarazin" else None,
        "site": {"lat": lat, "lon": lon, "elevation_m": float(elevation_m)},
        "start": _iso(start),
        "end": _iso(end),
        "expected_hours": expected.settings(),
        "height_grid_m": {
            "first": float(HEIGHT_GRID_M[0]),
            "last": float(HEIGHT_GRID_M[-1]),
            "step": float(HEIGHT_GRID_M[1] - HEIGHT_GRID_M[0]),
        },
        "offsets_m": list(OFFSETS_M),
        "relocation_depth_m": RELOCATION_DEPTH_M,
        "cells": [c.as_dict() for c in cells],
    }
    qc.log(log, context=f"site ({lat}, {lon}) {estimator} ")
    return SiteModelSeries(
        times=times,
        unit_constant=np.ones(times.shape),
        cells=tuple(cells),
        qc=qc,
        inputs=tuple(inputs),
        settings=settings,
        **totals,
    )
