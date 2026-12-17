"""Osborn & Sarazin 2018 at Paranal: the agreed emulation of their ECMWF seeing.

Ticket #112 (roadmap K9d), spec #107, D19, D57 items 3 and 8, D61, D66 item 7, D100.

O&S (MNRAS 480, 1278) computed Cₙ² with their eq. 7 (k = 6.0, 80×10⁻⁶, P in hPa) from
ERA5 short forecasts on 137 model levels, bilinearly interpolated to Paranal, put it on
the stereo-SCIDAR 250 m grid from the observatory to 25 km above it, moved the model's
lowest km (926–1926 m) up to the observatory (2635–3635 m), and split the seeing at 1 km
above the observatory. Their Table 3 ECMWF medians are 0.62″ total, 0.41″ free
atmosphere, 0.45″ ground layer.

The main run emulates that with our hourly ERA5 analyses on 29 pressure levels
(D57 item 8): the 79 Appendix B nights, dark time (the Sun below −18° at the sample
time), z, T, u, v bilinear over the four surrounding points with underground levels
masked by the bilinear model ground (D66 item 7), eq. 7 as printed with unstable layers
at zero, the 250 m grid (:func:`grid_j`) with the layer from our own model ground z_g
to z_g + 1 km moved up, ε = 0.98 λ/r₀ at 500 nm, zenith, and Q1, median and Q3 pooled
over hours. The gate is each median within ±0.1″ (D19). Each sensitivity changes one
setting (:data:`VARIANT_GRID`, committed before the first real-data run); the
native-layer integral (:func:`native_j`) is a cross-check, and the k that would bring
the total median to 0.62″ a diagnostic only.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from astroseeing.constants import OS_K, OS_SPLIT_HEIGHT, OSBORN_SARAZIN2018
from astroseeing.paths import Paths
from astroseeing.physics.integrate import integral_above
from astroseeing.physics.optics import seeing_with_convention
from astroseeing.physics.profile import OS2018_MODEL, compute_profile
from astroseeing.repro.golden import GoldenResult, summary_statistics
from astroseeing.repro.hours import dark_time
from astroseeing.repro.reader import HourGrid, SiteColumns, read_site
from astroseeing.repro.rules import Bilinear, Nearest

log = logging.getLogger(__name__)

PAPER = "osborn_sarazin2018"

#: The stereo-SCIDAR altitude grid O&S put the model on (§5.2): 250 m steps "from the
#: observatory level to 25 km above the observatory level".
GRID_STEP_M = 250.0
GRID_TOP_M = 25_000.0


def grid_heights() -> np.ndarray:
    """h = 0, 250, … 25 000 m above the observatory (101 points)."""
    return np.arange(0.0, GRID_TOP_M + GRID_STEP_M / 2, GRID_STEP_M)


@dataclass(frozen=True)
class SplitJ:
    """J per hour split at 1 km above the observatory, with the counts behind it. An hour
    whose column has no valid slab gets NaN J (never 0, which would read as perfect seeing)."""

    free_atmosphere: np.ndarray  # (ntime,), m^(1/3)
    ground_layer: np.ndarray  # (ntime,), the moved-up layer included
    relocated: np.ndarray  # (ntime,) the moved-up layer's J (part of ``ground_layer``)
    #: (ntime,) grid points above the column's top level, where Cₙ² = 0 (0 for ``native_j``).
    bins_above_top: np.ndarray
    #: (ntime,) moved-up grid points below the column's lowest valid level, where Cₙ² = 0
    #: (or, with ``extend_to_ground``, the lowest slab's value); 0 for ``native_j``.
    relocated_bins_below_column: np.ndarray
    #: (ntime,) observatory grid points below the column's lowest valid level (Cₙ² = 0);
    #: 0 for ``native_j``.
    observatory_bins_below_column: np.ndarray
    #: (ntime,) invalid slabs inside the column, put in at Cₙ² = 0.
    interior_invalid_slabs: np.ndarray
    top_level_m: np.ndarray  # (ntime,) the top of the column (NaN for an empty column)
    #: (ntime,) metres of the moved-up layer [z_g, z_g + depth) under the column's lowest
    #: valid level, where the model has no Cₙ² (both integrals; NaN for an empty column).
    relocated_gap_m: np.ndarray
    #: (ntime,) metres by which z_g + depth reaches above the observatory, so that the
    #: same air is counted twice (both integrals; 0 at Paranal).
    relocated_overlap_m: np.ndarray

    @property
    def total(self) -> np.ndarray:
        return self.free_atmosphere + self.ground_layer


def _profile_at(z: np.ndarray, mids: np.ndarray, vals: np.ndarray, lo: float, hi: float):
    """The point profile at heights ``z``: linear between slab midpoints, the end slab's
    value from the midpoint out to the column's edge, 0 outside [lo, hi]."""
    out = np.interp(z, mids, vals, left=vals[0], right=vals[-1])
    return np.where((z < lo) | (z > hi), 0.0, out)


@dataclass(frozen=True)
class _Columns:
    """Slab arrays as (ntime, nslab) float64, the usable slabs, and each hour's column:
    its first and last usable slab, its bottom and top, and its interior invalid slabs."""

    cn2: np.ndarray
    zb: np.ndarray
    zt: np.ndarray
    ok: np.ndarray  # valid and finite Cₙ²
    zg: np.ndarray  # (ntime,)
    first: np.ndarray  # (ntime,) index of the lowest usable slab (0 for an empty column)
    last: np.ndarray
    empty: np.ndarray  # (ntime,) bool: no usable slab
    bottom_m: np.ndarray  # (ntime,) the lowest valid level (NaN for an empty column)
    top_m: np.ndarray
    interior_invalid: np.ndarray  # (ntime,) int

    @classmethod
    def of(cls, cn2, z_bot, z_top, valid, z_g) -> _Columns:
        c = np.atleast_2d(np.asarray(cn2, dtype=np.float64))
        zb = np.atleast_2d(np.asarray(z_bot, dtype=np.float64))
        zt = np.atleast_2d(np.asarray(z_top, dtype=np.float64))
        ok = np.atleast_2d(np.asarray(valid, bool)) & np.isfinite(c)
        nt, ns = c.shape
        zg = np.broadcast_to(np.asarray(z_g, dtype=np.float64), (nt,)).copy()
        empty = ~ok.any(axis=-1)
        first = np.argmax(ok, axis=-1)
        last = ns - 1 - np.argmax(ok[:, ::-1], axis=-1)
        rows = np.arange(nt)
        bottom = np.where(empty, np.nan, zb[rows, first])
        top = np.where(empty, np.nan, zt[rows, last])
        span = np.arange(ns)[None, :]
        inside = (span >= first[:, None]) & (span <= last[:, None]) & ~empty[:, None]
        return cls(c, zb, zt, ok, zg, first, last, empty, bottom, top,
                   (inside & ~ok).sum(axis=-1))  # fmt: skip

    def gap_and_overlap(self, site_m: float, depth: float) -> tuple[np.ndarray, np.ndarray]:
        gap = np.clip(self.bottom_m - self.zg, 0.0, depth)
        overlap = np.maximum(self.zg + depth - site_m, 0.0)
        return gap, overlap


def grid_j(
    cn2: np.ndarray,
    z_bot: np.ndarray,
    z_top: np.ndarray,
    valid: np.ndarray,
    *,
    site_m: float,
    z_g: np.ndarray,
    depth: float = OS_SPLIT_HEIGHT,
    extend_to_ground: bool = False,
) -> SplitJ:
    """J on O&S's 250 m grid above ``site_m``, with the model's layer from ``z_g`` to
    ``z_g + depth`` moved up to the observatory (O&S §5.2, §5.4; CONTEXT.md's relocation).

    Each slab's Cₙ² stands at the slab's midpoint height; the profile is linear between
    midpoints, holds the end slab's value out to the column's lowest valid level and
    top level, and is 0 outside them. It is read at Z = ``site_m`` + h for h = 0, 250, …
    25 000 m; at h < ``depth`` the moved-up value at Z = ``z_g`` + h is added. Each point
    stands for the 250 m above it: J = Σ Cₙ² × 250 m, the free atmosphere over
    h ≥ ``depth``, the ground layer over h < ``depth``. ``extend_to_ground`` holds the
    lowest slab's value down to ``z_g`` for the moved-up points instead of 0.
    Slab arrays are (ntime, nslab), bottom → top; ``z_g`` is (ntime,) or scalar.
    """
    col = _Columns.of(cn2, z_bot, z_top, valid, z_g)
    nt = col.cn2.shape[0]
    h = grid_heights()
    in_gl = h < depth
    fa_j, gl_j, rel_j = np.full(nt, np.nan), np.full(nt, np.nan), np.full(nt, np.nan)
    above = np.full(nt, h.size, np.int64)
    below_obs = np.full(nt, h.size, np.int64)
    below_rel = np.full(nt, int(in_gl.sum()), np.int64)
    z_obs = site_m + h
    for i in np.flatnonzero(~col.empty):
        a, b = col.first[i], col.last[i]
        vals = np.where(col.ok[i, a : b + 1], col.cn2[i, a : b + 1], 0.0)
        mids = 0.5 * (col.zb[i, a : b + 1] + col.zt[i, a : b + 1])
        lo, hi = col.bottom_m[i], col.top_m[i]
        obs = _profile_at(z_obs, mids, vals, lo, hi)
        z_rel = col.zg[i] + h[in_gl]
        rel = _profile_at(z_rel, mids, vals, min(lo, col.zg[i]) if extend_to_ground else lo, hi)
        above[i] = int((z_obs > hi).sum())
        below_obs[i] = int((z_obs < lo).sum())
        below_rel[i] = int((z_rel < lo).sum())
        fa_j[i] = GRID_STEP_M * obs[~in_gl].sum()
        rel_j[i] = GRID_STEP_M * rel.sum()
        gl_j[i] = GRID_STEP_M * obs[in_gl].sum() + rel_j[i]
    gap, overlap = col.gap_and_overlap(site_m, depth)
    return SplitJ(fa_j, gl_j, rel_j, above, below_rel, below_obs, col.interior_invalid,
                  col.top_m, gap, overlap)  # fmt: skip


def native_j(
    cn2: np.ndarray,
    z_bot: np.ndarray,
    z_top: np.ndarray,
    valid: np.ndarray,
    *,
    site_m: float,
    z_g: np.ndarray,
    depth: float = OS_SPLIT_HEIGHT,
) -> SplitJ:
    """The cross-check: the same split from our standard native-layer integral (Cₙ²
    constant per slab, exact partial slabs), I(x) = ∫_x^top Cₙ² dz:
    free atmosphere I(site + depth); ground layer I(site) − I(site + depth) plus the
    moved-up layer I(z_g) − I(z_g + depth). The grid-point counts are 0; the gap and
    overlap are measured as for ``grid_j``."""
    col = _Columns.of(cn2, z_bot, z_top, valid, z_g)
    nt = col.cn2.shape[0]
    hts = np.stack([np.full(nt, site_m), np.full(nt, site_m + depth), col.zg, col.zg + depth],
                   axis=-1)  # fmt: skip
    i_site, i_split, i_g, i_gd = np.moveaxis(
        integral_above(hts, col.cn2, col.zb, col.zt, col.ok), -1, 0
    )
    nan = np.where(col.empty, np.nan, 0.0)
    rel = i_g - i_gd + nan
    zero = np.zeros(nt, np.int64)
    gap, overlap = col.gap_and_overlap(site_m, depth)
    return SplitJ(i_split + nan, i_site - i_split + rel, rel, zero, zero, zero,
                  col.interior_invalid, col.top_m, gap, overlap)  # fmt: skip


# --- the nights (O&S Appendix B and Table 1, checked against the PDF, D100) ---------------------


def _days(month: str, *spans: tuple[int, int]) -> tuple[str, ...]:
    """Evening dates ``month``-d for every d in the inclusive ``spans``."""
    return tuple(f"{month}-{d:02d}" for a, b in spans for d in range(a, b + 1))


#: The 79 "nights beginning" of Appendix B (Figs B1–B5), evening dates: the main run's
#: nights (D57 item 8). Transcribed from the O&S nights research note (branch
#: ``research/os2018-nights``) and checked against ``papers/osborn_sarazin2018.pdf``.
NIGHTS_APPENDIX_B: tuple[str, ...] = (
    _days("2016-04", (26, 29)) + _days("2016-07", (22, 26)) + _days("2016-10", (30, 31))
    + _days("2016-11", (1, 2)) + _days("2016-12", (10, 12))  # B1
    + _days("2017-03", (7, 9)) + _days("2017-04", (12, 18)) + _days("2017-05", (4, 9))
    + _days("2017-06", (7, 10))  # B2
    + _days("2017-07", (2, 9)) + _days("2017-08", (3, 8)) + _days("2017-11", (4, 9))  # B3
    + _days("2017-11", (18, 19), (29, 30)) + _days("2017-12", (1, 2), (5, 5), (8, 18))  # B4
    + _days("2018-01", (13, 15), (18, 19))  # B5
)  # fmt: skip

#: Table 1's day ranges read as nights beginning: 87 days (the table's total says 83).
NIGHTS_TABLE_1: tuple[str, ...] = (
    _days("2016-04", (26, 29)) + _days("2016-07", (22, 26)) + _days("2016-10", (30, 31))
    + _days("2016-11", (1, 2)) + _days("2016-12", (10, 12))
    + _days("2017-03", (7, 9)) + _days("2017-04", (12, 18)) + _days("2017-05", (5, 9))
    + _days("2017-06", (8, 10)) + _days("2017-07", (3, 9)) + _days("2017-08", (3, 8))
    + _days("2017-11", (4, 9), (18, 20), (29, 30)) + _days("2017-12", (1, 6), (8, 18))
    + _days("2018-01", (13, 24))
)  # fmt: skip

#: Every night of Table 1 and Appendix B (Appendix A's are in both): 90.
NIGHTS_UNION: tuple[str, ...] = tuple(sorted(set(NIGHTS_APPENDIX_B) | set(NIGHTS_TABLE_1)))

NIGHT_LISTS: dict[str, tuple[str, ...]] = {
    "appendix_b": NIGHTS_APPENDIX_B,
    "table_1": NIGHTS_TABLE_1,
    "union": NIGHTS_UNION,
}


# --- the variant grid (fixed before the first real-data run, D100) -----------------------------

RULES: tuple[str, ...] = ("bilinear", "nearest")
INTEGRALS: tuple[str, ...] = ("grid_250m", "native_layers")


@dataclass(frozen=True)
class Variant:
    """One run: the main run's settings unless named otherwise."""

    name: str
    nights: str = "appendix_b"  # a key of NIGHT_LISTS
    sun_below_deg: float = -18.0  # dark time: the Sun below this at the sample time
    rule: str = "bilinear"  # the site value: four-point bilinear, or the nearest cell
    mask: bool = True  # underground levels (Z <= the model ground) left out
    unstable: str = "zero"  # Cₙ² where ∂θ/∂z <= 0 (``Cn2Model.unstable``)
    #: The model ground z_g, for the moved-up layer and the mask: ``None`` is the rule's
    #: model ground (the bilinear or the nearest cell's orography).
    z_g_m: float | None = None
    integral: str = "grid_250m"  # the 250 m grid, or the native-layer cross-check
    extend_to_ground: bool = False  # moved-up points under the column: 0, or the lowest slab

    def __post_init__(self) -> None:
        for axis, value, allowed in (
            ("nights", self.nights, tuple(NIGHT_LISTS)),
            ("rule", self.rule, RULES),
            ("unstable", self.unstable, ("zero", "abs")),
            ("integral", self.integral, INTEGRALS),
        ):
            if value not in allowed:
                raise ValueError(f"{axis} must be one of {allowed}, got {value!r}")


MAIN = Variant("main")

#: The main run, the seven informational sensitivities of the ticket, the one added
#: before the first run (D100: the moved-up layer held down to z_g), and the
#: native-layer cross-check. Each changes one setting of the main run.
VARIANT_GRID: tuple[Variant, ...] = (
    MAIN,
    Variant("sensitivity:z_g_926m", z_g_m=926.0),
    Variant("sensitivity:table_1_nights", nights="table_1"),
    Variant("sensitivity:union_nights", nights="union"),
    Variant("sensitivity:sun_below_-12", sun_below_deg=-12.0),
    Variant("sensitivity:nearest_cell", rule="nearest"),
    Variant("sensitivity:unstable_abs", unstable="abs"),
    Variant("sensitivity:no_underground_mask", mask=False),
    Variant("sensitivity:moved_up_layer_held_to_z_g", extend_to_ground=True),
    Variant("cross_check:native_layers", integral="native_layers"),
)

#: Table 3's ECMWF column (p. 7), arcsec: Q1, median, Q3.
TARGETS: dict[str, dict[str, float]] = {
    "total": {"q1": 0.52, "median": 0.62, "q3": 0.81},
    "free_atmosphere": {"q1": 0.31, "median": 0.41, "q3": 0.55},
    "ground_layer": {"q1": 0.33, "median": 0.45, "q3": 0.65},
}
COMPONENTS: tuple[str, ...] = tuple(TARGETS)
#: D19: each median within ±0.1″, judged on the main run.
TOLERANCE: dict = {"abs": 0.1, "on": ["median"]}


@dataclass(frozen=True)
class SiteSetup:
    """The site, its stores, its period and its hours."""

    site: str
    lat: float
    lon: float
    altitude_m: float  # the observatory: the 250 m grid starts here
    region: str  # pressure-level stores: <data_root>/era5/pl/<region>/*.zarr
    static_region: str  # the one static store: <data_root>/era5/static/<static_region>/*.zarr
    first_month: str  # "YYYY-MM"
    last_month: str  # "YYYY-MM", included
    hours: HourGrid = field(default_factory=HourGrid)


#: Paranal (configs/sites.yaml), the Paranal box, April 2016 to January 2018, all hours.
PARANAL = SiteSetup("paranal", -24.63, -70.40, 2635.0, "paranal", "paranal",
                    "2016-04", "2018-01")  # fmt: skip


# --- the results --------------------------------------------------------------------------------

#: The diagnostic (never gating, never used elsewhere): the k that brings the main run's
#: total median to Table 3's 0.62″. J ∝ k, so seeing ∝ k^(3/5).
DIAGNOSTIC = "diagnostic:k_for_total_median_0.62"
DIAGNOSTIC_TOTAL_MEDIAN = 0.62


def site_stores(setup: SiteSetup, data_root: Path) -> tuple[list[Path], Path]:
    """The set-up's pressure-level stores and its one static store."""
    pl = sorted((data_root / "era5" / "pl" / setup.region).glob("*.zarr"))
    if not pl:
        raise FileNotFoundError(f"no pressure-level stores for region {setup.region!r}")
    static = sorted((data_root / "era5" / "static" / setup.static_region).glob("*.zarr"))
    if len(static) != 1:
        raise FileNotFoundError(
            f"expected one static store for {setup.static_region!r}, found {len(static)}"
        )
    return pl, static[0]


def _months(first: str, last: str) -> tuple[np.datetime64, np.datetime64]:
    a = np.datetime64(first, "M")
    b = np.datetime64(last, "M") + np.timedelta64(1, "M")
    if b <= a:
        raise ValueError(f"{last} is before {first}")
    return a.astype("datetime64[s]"), b.astype("datetime64[s]")


@dataclass
class _Run:
    """One variant's hourly seeing per component and the counts behind them."""

    seeing: dict[str, np.ndarray]
    counts: dict[str, float | int]


def _run(cols: SiteColumns, v: Variant, setup: SiteSetup, k: float) -> _Run:
    ground = float(cols.orography_m) if v.z_g_m is None else float(v.z_g_m)
    surface = ground if v.mask else None
    model = dataclasses.replace(OS2018_MODEL, unstable=v.unstable, k=k)
    res = compute_profile(cols.z_m, cols.t_k, cols.u, cols.v, cols.p_hpa, model,
                          surface_height_m=surface)  # fmt: skip
    s = res.slabs
    zg = np.full(cols.times.size, ground)
    if v.integral == "grid_250m":
        split = grid_j(res.cn2, s.z_bot, s.z_top, s.valid, site_m=setup.altitude_m, z_g=zg,
                       extend_to_ground=v.extend_to_ground)  # fmt: skip
    else:
        split = native_j(res.cn2, s.z_bot, s.z_top, s.valid, site_m=setup.altitude_m, z_g=zg)
    finite = np.ones(cols.z_m.shape, bool)
    for a in (cols.z_m, cols.t_k, cols.u, cols.v):
        finite &= np.isfinite(a)
    masked = 0 if surface is None else int((finite & (cols.z_m <= surface)).sum())
    with np.errstate(invalid="ignore"):
        unstable = int((s.valid & (s.dthetadz <= 0)).sum())
    lowest = np.where(s.valid.any(axis=-1), np.where(s.valid, s.z_bot, np.inf).min(axis=-1),
                      np.nan)  # fmt: skip
    conv = OSBORN_SARAZIN2018
    seeing = {
        "total": seeing_with_convention(split.total, conv),
        "free_atmosphere": seeing_with_convention(split.free_atmosphere, conv),
        "ground_layer": seeing_with_convention(split.ground_layer, conv),
    }
    counts: dict[str, float | int] = {
        "masked_levels": masked,
        "level_nonfinite": int((~finite).sum()),
        "unstable_slabs": unstable,
        "valid_slabs": int(s.valid.sum()),
        "z_g_m": ground,
        "lowest_valid_level_m_min": float(np.nanmin(lowest)),
        "lowest_valid_level_m_max": float(np.nanmax(lowest)),
        "top_level_m_min": float(np.nanmin(split.top_level_m)),
        "top_level_m_max": float(np.nanmax(split.top_level_m)),
        "bins_above_top_min": int(split.bins_above_top.min()),
        "bins_above_top_max": int(split.bins_above_top.max()),
        "relocated_bins_below_column": int(split.relocated_bins_below_column.sum()),
        "observatory_bins_below_column": int(split.observatory_bins_below_column.sum()),
        "interior_invalid_slabs": int(split.interior_invalid_slabs.sum()),
        "relocated_j_median": float(np.nanmedian(split.relocated)),
        "relocated_gap_m_min": float(np.nanmin(split.relocated_gap_m)),
        "relocated_gap_m_max": float(np.nanmax(split.relocated_gap_m)),
        "relocated_overlap_m_max": float(split.relocated_overlap_m.max()),
        "empty_columns": int(np.isnan(split.top_level_m).sum()),
    }
    return _Run(seeing, counts)


def _component_results(setup: SiteSetup, cols: SiteColumns, v: Variant, nights: Sequence[str],
                       run: _Run, *, name: str, k: float, diagnostic: bool = False,
                       ) -> list[GoldenResult]:  # fmt: skip
    model = dataclasses.replace(OS2018_MODEL, unstable=v.unstable, k=k)
    out = []
    for c in COMPONENTS:
        eps = run.seeing[c]
        ok = np.isfinite(eps)
        n_drop = int((~ok).sum())
        context = f"{setup.site} {name}/{c}"
        if n_drop:
            log.warning("%s: %d hours with non-finite seeing dropped", context, n_drop)
        stats = summary_statistics(eps[ok])
        stats.update(run.counts)
        stats["hours_dropped_nonfinite"] = n_drop
        if diagnostic:
            stats["k"] = float(k)
        log.info("%s: %s", context, stats)
        out.append(
            GoldenResult(
                site=setup.site,
                variant=f"{name}/{c}",
                status="informational",
                settings={
                    **cols.settings,
                    "region": setup.region,
                    "static_region": setup.static_region,
                    "site_altitude_m": setup.altitude_m,
                    "nights_list": v.nights,
                    "nights": list(nights),
                    "hours": f"dark time: the Sun below {v.sun_below_deg} deg at the sample time",
                    "model_ground": (
                        "the rule's model ground (bilinear or nearest-cell static orography)"
                        if v.z_g_m is None
                        else v.z_g_m
                    ),
                    "underground_mask": "levels with Z <= the model ground" if v.mask else "none",
                    "integral": INTEGRAL_TEXT[v.integral],
                    "split_m": OS_SPLIT_HEIGHT,
                    "component": c,
                    "statistic": "Q1, median and Q3 pooled over the selected hours",
                    "model": asdict(model),
                    "seeing": asdict(OSBORN_SARAZIN2018),
                    "variant": asdict(v),
                },
                inputs=[r.as_dict() for r in cols.inputs],
                statistics=stats,
                target=None if diagnostic else dict(TARGETS[c]),
                tolerance=None if diagnostic else dict(TOLERANCE, on=list(TOLERANCE["on"])),
                note="",
            )
        )
    return out


#: What each integral means, recorded in every result's settings.
INTEGRAL_TEXT: dict[str, str] = {
    "grid_250m": (
        "Cn2 linear between slab midpoints onto h = 0, 250, ... 25000 m above the observatory "
        "(0 above the top level); the layer z_g to z_g + 1 km added at h < 1 km; "
        "J = sum of Cn2 x 250 m"
    ),
    "native_layers": (
        "Cn2 constant per slab, exact partial slabs: FA = I(site + 1 km), "
        "GL = I(site) - I(site + 1 km) + I(z_g) - I(z_g + 1 km)"
    ),
}


def paper_results(
    setup: SiteSetup = PARANAL,
    night_lists: dict[str, Sequence[str]] = NIGHT_LISTS,
    *,
    data_root: Path | None = None,
) -> list[GoldenResult]:
    """Every golden result: each variant of :data:`VARIANT_GRID` for the total, free
    atmosphere and ground layer, then the diagnostic k. The main run's three results are
    ``gating``; everything else is ``informational``."""
    data_root = Path(data_root) if data_root is not None else Paths.from_env().data_root
    pl, static = site_stores(setup, data_root)
    start, end = _months(setup.first_month, setup.last_month)

    columns: dict[tuple[str, bool], SiteColumns] = {}
    hour_masks: dict[tuple[str, float], np.ndarray] = {}

    def selected(v: Variant) -> SiteColumns:
        key = (v.rule, v.mask)
        if key not in columns:
            rule = Bilinear() if v.rule == "bilinear" else Nearest()
            columns[key] = read_site(pl, lat=setup.lat, lon=setup.lon, rule=rule, start=start,
                                     end=end, static_store=static, expected=setup.hours,
                                     mask_underground=v.mask, data_root=data_root)  # fmt: skip
        cols = columns[key]
        hk = (v.nights, v.sun_below_deg)
        if hk not in hour_masks:
            hour_masks[hk] = dark_time(cols.times, setup.lat, setup.lon, night_lists[v.nights],
                                       threshold_deg=v.sun_below_deg)  # fmt: skip
        return cols.select(hour_masks[hk])

    out: list[GoldenResult] = []
    main_total = None
    for v in VARIANT_GRID:
        cols = selected(v)
        run = _run(cols, v, setup, OS_K)
        if v == MAIN:
            main_total = float(np.median(run.seeing["total"][np.isfinite(run.seeing["total"])]))
        out += _component_results(setup, cols, v, night_lists[v.nights], run, name=v.name,
                                  k=OS_K)  # fmt: skip

    if main_total is None:
        raise ValueError("the grid has no main run")
    k_diag = OS_K * (DIAGNOSTIC_TOTAL_MEDIAN / main_total) ** (5.0 / 3.0)
    cols = selected(MAIN)
    out += _component_results(setup, cols, MAIN, night_lists[MAIN.nights],
                              _run(cols, MAIN, setup, k_diag), name=DIAGNOSTIC, k=k_diag,
                              diagnostic=True)  # fmt: skip

    note = "Gating (D57 item 8): the main run, each median within ±0.1″ of Table 3's ECMWF value"
    return [
        dataclasses.replace(r, status="gating", note=note) if r.variant.startswith("main/") else r
        for r in out
    ]
