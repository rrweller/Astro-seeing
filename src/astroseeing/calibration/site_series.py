"""The site model series: the model's J at a site, the way the map computes it (#118).

Spec #108, Implementation Decision 1 (D58 item 7, D68, D105). One call,
:func:`site_model_series`, gives for one site, one Cₙ² model and a time range, per
stored hour:

* J above the observer, above observer + 0.5 km and above observer + 1 km;
* the relocation base (D7): J above max(observer, cell ground + 1 km), which replaces
  J above the observer under the ``relocation`` ground-layer option so the lowest
  kilometre above the cell ground is never counted twice;
* the unit ground-layer series: for ``relocation`` the model's J between the cell
  ground and 1 km above it (D7), for ``constant`` 1, and, when given
  :class:`~astroseeing.calibration.w71.W71Inputs`, for ``w71`` W71's J from the
  instrument height to min(boundary-layer height, 1 km) (ticket #135, D119);
* counts (masked levels, cells where the observer was clipped to the cell's model ground,
  unstable-layer firings), the input store ids and hashes, and its settings.

With the same cells, weights and clipping (ticket #134, spec #128 decision 5, D69
item 9, D117), and adding no physics:

* C, the cloud cover above the observer, for a named overlap rule
  (``physics.cloud``), each cell's C evaluated at its own observer height and blended
  in C; ``None`` with "no cloud fraction" stated where the stores hold no ``cc``;
* surface values asked for by name, per cell with its weight (``repro.read_surface``);
* a level subset for J and C alike, given as levels or as a forecast source's
  published set (``ifs``, ``meps``: 13 levels each between 1000 and 50 hPa).

Estimators (the site estimators of D59 item 4):

* ``product`` (E2, the default): for each of the four ERA5 cells around the site, the
  column from that cell's own orography up, the cell's height table, read at the
  site's elevation (below the cell's model ground the site sits on it, and is counted),
  then blended bilinearly in J, never in seeing. The unit series are blended alike.
* ``nearest-site`` (E1): the nearest cell, its table read at the site's elevation.
* ``nearest-surface`` (E0): the nearest cell, from its own surface (the observer is
  put at the cell's model ground; the site's elevation is not used).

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

from astroseeing.calibration.w71 import W71_SURFACE_VARIABLES, W71Inputs, w71_blend
from astroseeing.constants import OS_A, OS_SPLIT_HEIGHT
from astroseeing.physics.cloud import (
    DEFAULT_OVERLAP_RULE,
    OVERLAP_RULES,
    cloud_cover_above,
    resolve_decorrelation_length,
)
from astroseeing.physics.heighttable import (
    build_height_table,
    height_grid_settings,
    read_height_table,
)
from astroseeing.physics.profile import BI2023_MODEL, Cn2Model, compute_profile
from astroseeing.qc import QCCounts
from astroseeing.repro.reader import (
    HourGrid,
    SiteReadError,
    StoreRef,
    read_site,
    read_surface,
    site_stencil,
)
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
    orography_m: float  # the cell's model ground, static z/g₀
    observer_m: float  # the height its table was read at
    clipped: bool  # the site's elevation was below the cell's model ground

    def as_dict(self) -> dict[str, Any]:
        return {
            "lat": self.point[0],
            "lon": self.point[1],
            "weight": self.weight,
            "orography_m": self.orography_m,
            "observer_m": self.observer_m,
            "clipped": self.clipped,
        }


@dataclass(frozen=True)
class SurfaceValues:
    """One single-level variable at the cells a series used, each with its weight.

    Nothing is blended unless asked: :meth:`blended` gives the weighted sum, with the
    weights J and C were blended with.
    """

    points: tuple[tuple[float, float], ...]  # (lat, lon) per cell, as in ``cells``
    weights: np.ndarray  # (ncell,)
    values: np.ndarray  # (ncell, ntime), as stored

    def blended(self) -> np.ndarray:
        """The weighted sum over the cells, per hour (float64)."""
        return self.weights @ self.values.astype(np.float64)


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
    #: C, the cloud cover above the observer (0–1), blended in C over the same cells
    #: with the same weights and clipping as J; ``None`` when the stores hold no cloud
    #: fraction (``settings["cloud"]["status"]`` says so).
    cloud_above_observer: np.ndarray | None = None
    #: Surface values asked for by name (CDS names), per cell with its weight.
    surface: dict[str, SurfaceValues] = field(default_factory=dict)
    #: The ``w71`` option's unit series (m^(1/3)), blended like ``unit_relocation``;
    #: ``None`` unless :class:`W71Inputs` were given (``settings["w71"]`` says which).
    unit_w71: np.ndarray | None = None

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


def level_subset(levels: Sequence[float] | str | None) -> list[float] | None:
    """The pressure levels (hPa, bottom → top) a series keeps, or ``None`` for all stored.

    A string names a forecast source in the forecast settings (``configs/forecast.yaml``),
    whose published pressure levels are taken as they are, never retyped: ``"ifs"`` and
    ``"meps"`` are the two 13-level sets between 1000 and 50 hPa (D44 item 2). They are
    not the same 13: IFS publishes 600 hPa, MEPS 800 hPa (D117). Every level must be one
    the stores hold, which the site reader checks.
    """
    if levels is None:
        return None
    if isinstance(levels, str):
        from astroseeing.forecast.settings import load_settings

        models = load_settings().models
        if levels not in models:
            raise ValueError(
                f"no forecast source {levels!r} for a level preset; known: {sorted(models)}"
            )
        return [float(p) for p in models[levels].pressure_levels_hpa]
    return sorted((float(p) for p in levels), reverse=True)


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
    overlap: str | None = None,
    decorrelation_length_m: float | None = None,
    levels: Sequence[float] | str | None = None,
    surface: Sequence[str] = (),
    surface_stores: Sequence[Path] = (),
    data_root: Path | None = None,
    w71: W71Inputs | None = None,
) -> SiteModelSeries:
    """The model's J at the site over [start, end), hour by hour.

    ``stores``: pressure-level stores of one level set (either layout, any order),
    read through the reproductions' site reader with the hours ``expected`` declared:
    a missing, duplicate or unexpected hour raises naming the first one, and so does
    a store without one of the cells the estimator needs. ``static_store``: the
    area's static store (each cell's model ground, z/g₀, masks its underground levels).
    ``elevation_m``: the site's terrain height (m above mean sea level), no tower.
    ``cn2_model``: a key of :data:`CN2_MODELS`. ``unstable``: ``zero`` (D5, default)
    or ``abs``, Osborn–Sarazin only. ``estimator``: one of :data:`ESTIMATORS`.

    ``overlap``: the overlap rule for C, the cloud cover above the observer (one of
    ``physics.cloud.OVERLAP_RULES``), with ``decorrelation_length_m`` for
    ``exp-random`` (default 2 km). Left at ``None``, C is computed with the default
    rule (``max-random``, D6) when every store holds cloud fraction, and is ``None``
    with "no cloud fraction" stated in ``settings["cloud"]`` when not; a rule named
    explicitly makes C required, so stores without cloud fraction raise.

    ``levels``: keep only these stored pressure levels (hPa), for J and C alike, or a
    forecast source's published set by name (see :func:`level_subset`); ``None`` keeps
    every stored level, as before. A level the stores don't hold raises.

    ``surface``: single-level variables (CDS names: ``total_cloud_cover``,
    ``boundary_layer_height``, ``surface_pressure``, ``2m_temperature``,
    ``friction_velocity``, ``instantaneous_surface_sensible_heat_flux``, …) to return at
    the same cells and hours, read from ``surface_stores``: the area's single-level
    stores, point-fetch stores, or both (``repro.read_surface``). They are returned per
    cell with its weight in :attr:`SiteModelSeries.surface`. A variable no given store
    holds at a cell raises naming both; a missing or duplicate hour raises naming the
    first.

    ``w71``: the instrument height and heat-flux sign convention (both without a
    default) for the ``w71`` unit series, :attr:`SiteModelSeries.unit_w71`. Its five
    surface variables (``calibration.w71.W71_SURFACE_VARIABLES``) are then read from
    ``surface_stores`` like ``surface`` (and returned there too), W71's J is computed
    in each cell and blended with the cells' weights; the hours it cannot serve are
    counted in :attr:`SiteModelSeries.qc` (``calibration.w71``).

    Raises ``ValueError`` if a height read falls outside the table's grid (−500 m to
    9000 m), for example a site above 8000 m (its +1 km read would pass 9000 m).
    """
    model = _model(cn2_model, unstable)
    if estimator not in ESTIMATORS:
        raise ValueError(f"estimator must be one of {ESTIMATORS}, got {estimator!r}")
    if not np.isfinite(elevation_m):
        raise ValueError("elevation_m must be finite")
    cloud_rule = DEFAULT_OVERLAP_RULE if overlap is None else overlap
    if cloud_rule not in OVERLAP_RULES:
        raise ValueError(f"overlap must be one of {OVERLAP_RULES}, got {overlap!r}")
    cloud_length_m = resolve_decorrelation_length(cloud_rule, decorrelation_length_m)
    keep_levels = level_subset(levels)
    if w71 is not None:
        surface = tuple(dict.fromkeys([*surface, *W71_SURFACE_VARIABLES]))

    rule = Bilinear() if estimator == "product" else Nearest()
    stencil = site_stencil(stores, lat=lat, lon=lon, rule=rule, start=start, end=end)
    ny, nx = stencil.lat.size, stencil.dlon.size
    # Each point's weight, by the reader's own bilinear rule applied to unit vectors.
    weights = rule.combine(np.eye(ny * nx).reshape(ny * nx, ny, nx), stencil, lat)

    qc = QCCounts()
    inputs: list[StoreRef] = []
    cells: list[CellUse] = []
    surface_values: dict[str, list[np.ndarray]] = {v: [] for v in surface}
    totals: dict[str, np.ndarray] = {}
    cloud: np.ndarray | None = None
    has_cc = True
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
            levels=keep_levels,
            data_root=data_root,
        )
        if cols.points != (point,):  # the reader picked another cell: never silently
            raise SiteReadError(f"read the grid point {cols.points} for the cell at {point}")
        if times is None:
            times = cols.times
        elif not np.array_equal(times, cols.times):  # read_site checks every cell's hours
            raise SiteReadError(f"the cell at {point} gave other hours than the first cell")
        refs = list(cols.inputs)
        if surface:
            sv = read_surface(
                surface_stores,
                lat=point[0],
                lon=point[1],
                variables=surface,
                start=start,
                end=end,
                expected=expected,
                data_root=data_root,
            )
            if not np.array_equal(sv.times, times):  # both checked against ``expected``
                raise SiteReadError(f"the cell at {point} gave other surface hours than J's")
            for v in surface:
                surface_values[v].append(sv.values[v])
            refs += sv.inputs
        for ref in refs:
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
        # D7's ground-layer term, exact: I(z_g) − I(z_g + 1 km).
        ends = prof.j_above(np.array([zg, zg + RELOCATION_DEPTH_M]))
        unit_reloc = ends[:, 0] - ends[:, 1]
        if cols.cc is None:
            has_cc = False
            if overlap is not None:
                raise SiteReadError(
                    f"C was asked for (overlap {overlap!r}) but the stores read for the cell "
                    f"at {point} do not all hold cloud fraction (cc)"
                )
        else:
            cloud_here = cloud_cover_above(
                np.array([observer]),
                cols.cc,
                cols.z_m,
                level_valid=cols.level_valid,
                rule=cloud_rule,
                qc=qc,
                decorrelation_length_m=decorrelation_length_m,
            )[:, 0]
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
        if has_cc:
            cloud = (0.0 if cloud is None else cloud) + w * cloud_here

    assert times is not None
    weights_used = np.array([c.weight for c in cells])
    unit_w71 = (
        None
        if w71 is None
        else w71_blend(
            {v: np.stack(surface_values[v]) for v in W71_SURFACE_VARIABLES}, weights_used, w71, qc
        )
    )
    settings = {
        "estimator": estimator,
        "cn2_model": cn2_model,
        "cn2_constant": model.k if model.kind == "osborn_sarazin" else "as printed",
        "unstable": unstable if model.kind == "osborn_sarazin" else None,
        "site": {"lat": lat, "lon": lon, "elevation_m": float(elevation_m)},
        "start": _iso(start),
        "end": _iso(end),
        "expected_hours": expected.settings(),
        "height_grid_m": height_grid_settings(),
        "levels": {
            "preset": levels if isinstance(levels, str) else None,
            "levels_hpa": keep_levels,
        },
        "offsets_m": list(OFFSETS_M),
        "relocation_depth_m": RELOCATION_DEPTH_M,
        "cells": [c.as_dict() for c in cells],
        "surface": list(surface),
        "cloud": (
            {
                "status": "computed",
                "rule": cloud_rule,
                "decorrelation_length_m": cloud_length_m,
                "blend": "in C, with J's cells, weights and clipping",
            }
            if has_cc
            else {"status": "no cloud fraction", "rule": None, "decorrelation_length_m": None}
        ),
        "w71": {"status": "not asked"} if w71 is None else w71.settings(),
    }
    if not has_cc:
        log.info("site (%s, %s): no cloud fraction in the stores; no C", lat, lon)
    qc.log(log, context=f"site ({lat}, {lon}) {estimator} ")
    return SiteModelSeries(
        times=times,
        unit_constant=np.ones(times.shape),
        cells=tuple(cells),
        qc=qc,
        inputs=tuple(inputs),
        settings=settings,
        cloud_above_observer=cloud if has_cc else None,
        surface={
            v: SurfaceValues(
                points=tuple(c.point for c in cells),
                weights=weights_used,
                values=np.stack(surface_values[v]),
            )
            for v in surface
        },
        unit_w71=unit_w71,
        **totals,
    )
