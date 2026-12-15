"""Bi et al. 2023 at seven sites: their ERA5 median and quartiles over a fixed variant grid.

Ticket #111 (roadmap K9c), spec #107, D19, D35, D57 items 1, 3 and 7, D61, D66, D99.

Bi's own constants (AGENTS.md: each paper with its own constants first): Tatarskii +
HMNSP99 with A = 79×10⁻⁶ K hPa⁻¹, γ = 9.8×10⁻³ K m⁻¹ (``BI2023_MODEL``), and
ε = 5.25 λ^(−1/5) J^(3/5) at λ = 550 nm, zenith (``BI2023``); the column at Bi's listed
ERA5 grid point (``Nearest`` on the listed point); the troposphere/stratosphere switch
is ours (the WMO lapse-rate tropopause, docs/RESEARCH.md §4.4), since Bi don't state one.

The paper doesn't say which hours went into its Table 3 nor where its integral starts,
so the result is computed for every combination of three axes (:data:`VARIANT_GRID`,
32 variants) at all seven sites:

* the bottom of the column: ``main``, the lowest valid level above the cell's model
  ground (D57 item 1); ``A``, unmasked from 1000 hPa; ``B``, only the part of the
  masked column above the real site altitude, including the partial slab; ``C``, from
  the first stored level above the real site altitude, whole slabs only (added before
  the grid was committed, from Bi et al.'s Lenghu *MNRAS* paper, which integrates
  "between about 600 hPa (∼4.2 km a.s.l.) and about 10 hPa", above the 3.2 km grid
  point; D99);
* the DIMM-site hour set: all hours, or the night mask (Sun below −12°, D8);
* the balloon-site hour set: all hours, the night mask, local mean solar time 19–23 h
  or 04–07 h (D57 item 3).

The pass is judged on one variant across all seven sites (D61 item 3): the gating
variant is the one whose median, Q1 and Q3 are within ±0.05″ of Bi's ERA5 column at
the most sites, ties broken by the preference order (the grid's order). A match means
"consistent with" Bi's method, never proof (D57 item 7).
"""

from __future__ import annotations

import dataclasses
import itertools
import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from astroseeing.constants import BI2023, Hmnsp99Coefficients
from astroseeing.paths import Paths
from astroseeing.physics.optics import seeing_with_convention
from astroseeing.physics.profile import BI2023_MODEL, Cn2Model, compute_profile
from astroseeing.physics.tropopause import stratosphere_mask
from astroseeing.repro.golden import GoldenResult, meets_target, summary_statistics
from astroseeing.repro.hours import all_hours, night_mask, solar_time_window
from astroseeing.repro.reader import HourGrid, SiteColumns, read_site
from astroseeing.repro.rules import Nearest

log = logging.getLogger(__name__)

PAPER = "bi2023"

#: The bottoms of the column, in the preference order (see the module docstring).
BOTTOMS: tuple[str, ...] = ("main", "A", "B", "C")
#: Hour sets for the four DIMM sites.
DIMM_HOURS: tuple[str, ...] = ("all", "night")
#: Hour sets for the three balloon sites (local mean solar time windows, both ends included).
BALLOON_HOURS: tuple[str, ...] = ("all", "night", "lmst_19_23", "lmst_04_07")


@dataclass(frozen=True)
class Variant:
    """One combination of the grid's three axes."""

    bottom: str
    dimm_hours: str
    balloon_hours: str

    def __post_init__(self) -> None:
        for axis, value, allowed in (
            ("bottom", self.bottom, BOTTOMS),
            ("dimm_hours", self.dimm_hours, DIMM_HOURS),
            ("balloon_hours", self.balloon_hours, BALLOON_HOURS),
        ):
            if value not in allowed:
                raise ValueError(f"{axis} must be one of {allowed}, got {value!r}")

    @property
    def name(self) -> str:
        return f"bottom={self.bottom}/dimm={self.dimm_hours}/balloon={self.balloon_hours}"

    def hours_for(self, kind: str) -> str:
        """The hour set this variant uses at a site of ``kind`` (``dimm`` or ``balloon``)."""
        return {"dimm": self.dimm_hours, "balloon": self.balloon_hours}[kind]


#: The 32 variants in the preference order, slowest-changing axis first: bottom (main,
#: A, B, C), DIMM hours (all, night), balloon hours (all, night, 19–23 h, 04–07 h).
#: Fixed before the first real-data run (ticket #111).
VARIANT_GRID: tuple[Variant, ...] = tuple(
    Variant(b, d, h) for b, d, h in itertools.product(BOTTOMS, DIMM_HOURS, BALLOON_HOURS)
)

#: D19: median, Q1 and Q3 each within ±0.05″ of Bi's ERA5 column.
TOLERANCE: dict = {"abs": 0.05, "on": ["median", "q1", "q3"]}


def _four_thirds(c: Hmnsp99Coefficients) -> Hmnsp99Coefficients:
    return Hmnsp99Coefficients(*(4.0 / 3.0 * x for x in (c.a1, c.a2, c.a3)))


#: Added after the fact (spec #107 "Missed tolerances" step 5, D99a; Riley chose it on
#: #111, 2026-12-15), outside the grid and never gating: eq. 5 read as L0 = 0.1·10^Y,
#: then raised to 4/3, that is (0.1·10^Y)^(4/3) = 0.1^(4/3)·10^(4Y/3), so every HMNSP99
#: coefficient × 4/3. A guess at Bi's implementation, not what they print; everything
#: else is Bi's model as printed.
AFTER_THE_FACT_MODEL: Cn2Model = dataclasses.replace(
    BI2023_MODEL,
    troposphere=_four_thirds(BI2023_MODEL.troposphere),
    stratosphere=_four_thirds(BI2023_MODEL.stratosphere),
)


@dataclass(frozen=True)
class BiSite:
    """A site of Bi's Tables 2–3: its listed ERA5 point, period, altitude and target."""

    site: str
    kind: str  # "dimm" or "balloon"
    lat: float  # Bi's listed ERA5 grid point
    lon: float
    printed_lat: float  # the site coordinates printed in Table 2
    printed_lon: float
    region: str  # pressure-level stores: <data_root>/era5/pl/<region>/*.zarr
    static_region: str
    first_month: str  # "YYYY-MM"
    last_month: str  # "YYYY-MM", included
    altitude_m: float  # the real site altitude, for bottoms B and C
    target: dict[str, float]  # Bi's Table 3 ERA5 median, Q1, Q3 (550 nm)
    hours: HourGrid = field(default_factory=HourGrid)
    alt_first_month: str | None = None  # a period sensitivity (Haikou: the text's Mar–Apr)
    alt_last_month: str | None = None


def _t(median: float, q1: float, q3: float) -> dict[str, float]:
    return {"median": median, "q1": q1, "q3": q3}


#: The seven sites (docs/RESEARCH.md §6.1, checked against the PDF, D35). Altitudes: the
#: DIMM sites from the Bi altitudes research note (branch ``research/bi2023-altitudes``:
#: Feng et al. 2020 Table 2, Deng et al. 2021); the balloon sites from the paper.
SITES: tuple[BiSite, ...] = (
    BiSite("ali", "dimm", 32.25, 80.00, 32.31, 80.06, "tibet", "tibet",
           "2017-03", "2019-02", 5100.0, _t(0.87, 0.79, 1.00)),
    BiSite("daocheng", "dimm", 29.00, 100.00, 29.11, 100.11, "tibet", "tibet",
           "2017-03", "2019-02", 4750.0, _t(0.96, 0.85, 1.10)),
    BiSite("muztagh_ata", "dimm", 38.25, 75.00, 38.33, 74.90, "tibet", "tibet",
           "2017-03", "2019-02", 4526.0, _t(0.85, 0.78, 0.92)),
    BiSite("lenghu", "dimm", 38.50, 94.00, 38.61, 93.89, "tibet", "tibet",
           "2018-10", "2020-12", 4200.0, _t(0.96, 0.88, 1.07)),
    BiSite("da_qaidam", "balloon", 37.75, 95.25, 37.74, 95.35, "tibet", "tibet",
           "2020-08", "2020-08", 3200.0, _t(0.88, 0.85, 0.93)),
    BiSite("haikou", "balloon", 20.00, 110.25, 20.05, 110.19, "haikou", "haikou",
           "2018-04", "2018-04", 15.0, _t(1.17, 1.15, 1.20),
           alt_first_month="2018-03", alt_last_month="2018-04"),
    BiSite("rongcheng", "balloon", 36.50, 122.00, 36.46, 122.11, "rongcheng", "rongcheng",
           "2018-11", "2018-11", 80.0, _t(1.23, 1.17, 1.30)),
)  # fmt: skip


# --- the bottom of the column -------------------------------------------------------------------


@dataclass(frozen=True)
class BottomJ:
    """J per hour for one bottom of the column, with per-hour counts of what was left out
    or how each slab was treated (all counted, nothing filled)."""

    J: np.ndarray  # (ntime,), m^(1/3)
    #: (ntime,) levels left out wholly: at or below the model ground (main, B), at or
    #: below the higher of the model ground and the site (C), none (A). Under B the
    #: levels between the model ground and the site still bound the partial slab, so they
    #: aren't counted as masked.
    masked: np.ndarray
    nonfinite: np.ndarray  # (ntime,) levels with a non-finite z, T, u or v
    troposphere_slabs: np.ndarray  # (ntime,) contributing slabs on the troposphere formula
    stratosphere_slabs: np.ndarray  # (ntime,) contributing slabs on the stratosphere formula
    unstable_slabs: np.ndarray  # (ntime,) contributing slabs with ∂θ/∂z ≤ 0
    no_tropopause: np.ndarray  # (ntime,) bool: no WMO tropopause found

    @property
    def masked_levels(self) -> int:
        return int(self.masked.sum())

    def select(self, hours: np.ndarray) -> BottomJ:
        m = np.asarray(hours, dtype=bool)
        return BottomJ(*(getattr(self, f)[m] for f in self.__dataclass_fields__))


def column_j(
    cols: SiteColumns, bottom: str, altitude_m: float, model: Cn2Model = BI2023_MODEL
) -> BottomJ:
    """J for each hour of ``cols`` with the column starting at ``bottom``.

    * ``main``: levels at or below the cell's model ground (``cols.orography_m``) left
      out (D57 item 1);
    * ``A``: nothing left out, from 1000 hPa;
    * ``B``: the ``main`` column integrated only above ``altitude_m`` (the real site
      altitude), the slab holding it counted from ``altitude_m`` up (the partial slab);
    * ``C``: levels at or below ``altitude_m`` left out too, so the column starts at the
      first stored level above the site, whole slabs only.

    A site below the model ground gets the ``main`` column under ``B`` and ``C``.
    """
    if bottom not in BOTTOMS:
        raise ValueError(f"bottom must be one of {BOTTOMS}, got {bottom!r}")
    oro = float(cols.orography_m)
    if bottom == "A":
        ground: float | None = None
    elif bottom == "C":
        ground = max(oro, float(altitude_m))
    else:
        ground = oro
    res = compute_profile(cols.z_m, cols.t_k, cols.u, cols.v, cols.p_hpa, model,
                          surface_height_m=ground)  # fmt: skip
    s = res.slabs
    contributing = s.valid & np.isfinite(res.cn2) & (res.cn2 != 0)
    if bottom == "B":
        J = res.j_above(np.array([float(altitude_m)]))[..., 0]
        contributing &= s.z_top > float(altitude_m)
    else:
        J = res.J
    finite = np.ones(cols.z_m.shape, bool)
    for a in (cols.z_m, cols.t_k, cols.u, cols.v):
        finite &= np.isfinite(a)
    masked = np.zeros(cols.z_m.shape, bool) if ground is None else finite & (cols.z_m <= ground)
    strat = stratosphere_mask(s.z_bot, res.tropopause_m)
    with np.errstate(invalid="ignore"):
        unstable = contributing & (s.dthetadz <= 0)
    return BottomJ(
        J=np.asarray(J, dtype=np.float64),
        masked=masked.sum(axis=-1),
        nonfinite=(~finite).sum(axis=-1),
        troposphere_slabs=(contributing & ~strat).sum(axis=-1),
        stratosphere_slabs=(contributing & strat).sum(axis=-1),
        unstable_slabs=unstable.sum(axis=-1),
        no_tropopause=np.isnan(res.tropopause_m),
    )


# --- the gating variant ---------------------------------------------------------------------------


def gating_variant_index(match_counts_in_order: Sequence[int]) -> int:
    """The gating variant: the most sites matched, ties to the first in the preference order."""
    counts = list(match_counts_in_order)
    return counts.index(max(counts))


def best_variant_index(statistics_in_order: Sequence[dict], target: dict[str, float]) -> int:
    """A site's best variant (informational): the smallest worst deviation from Bi's median,
    Q1 and Q3, ties to the first in the preference order."""
    worst = [max(abs(float(st[k]) - float(target[k])) for k in TOLERANCE["on"])
             for st in statistics_in_order]  # fmt: skip
    best = min(worst)
    return next(i for i, w in enumerate(worst) if w <= best + 1e-12)


# --- the results ----------------------------------------------------------------------------------

#: The nearest-cell sensitivity (D57 item 2): the grid point nearest the printed site
#: coordinates, with the first variant's other settings. Informational.
NEAREST_CELL = "sensitivity:nearest_cell"
#: Haikou over March–April 2018 (the text) instead of April (Table 2). Informational.
HAIKOU_PERIOD = "sensitivity:haikou_march_april"
#: The reading added after the fact (:data:`AFTER_THE_FACT_MODEL`), all hours, each bottom.
AFTER_THE_FACT = "after_the_fact:l0_whole_power"
AFTER_THE_FACT_NOTE = (
    "Reading added after the fact (spec #107 step 5, D99a): eq. 5 as L0 = 0.1*10^Y, then raised "
    "to 4/3 (every HMNSP99 coefficient x 4/3). A guess at Bi's implementation, not what "
    "they print. Informational, never gating."
)


def after_the_fact_name(bottom: str) -> str:
    """The variant name of the reading added after the fact, with the column from ``bottom``."""
    if bottom not in BOTTOMS:
        raise ValueError(f"bottom must be one of {BOTTOMS}, got {bottom!r}")
    return f"{AFTER_THE_FACT}/bottom={bottom}/dimm=all/balloon=all"


#: What each bottom means, recorded in every result's settings.
BOTTOM_TEXT: dict[str, str] = {
    "main": "lowest valid level above the cell's model ground (levels with Z <= orography masked)",
    "A": "unmasked, from 1000 hPa",
    "B": "the main column above the real site altitude, partial slab included",
    "C": "from the first stored level above the real site altitude, whole slabs only",
}


def _months(first: str, last: str) -> tuple[np.datetime64, np.datetime64]:
    a = np.datetime64(first, "M")
    b = np.datetime64(last, "M") + np.timedelta64(1, "M")
    if b <= a:
        raise ValueError(f"{last} is before {first}")
    return a.astype("datetime64[s]"), b.astype("datetime64[s]")


def site_stores(site: BiSite, data_root: Path) -> tuple[list[Path], Path]:
    """The site's region's pressure-level stores and its one static store."""
    pl = sorted((data_root / "era5" / "pl" / site.region).glob("*.zarr"))
    if not pl:
        raise FileNotFoundError(f"no pressure-level stores for region {site.region!r}")
    static = sorted((data_root / "era5" / "static" / site.static_region).glob("*.zarr"))
    if len(static) != 1:
        raise FileNotFoundError(
            f"expected one static store for {site.static_region!r}, found {len(static)}"
        )
    return pl, static[0]


def hour_mask(hour_set: str, cols: SiteColumns, lat: float, lon: float) -> np.ndarray:
    """The hours an hour set keeps, at the column's grid point (``lat``, ``lon``)."""
    if hour_set == "all":
        return all_hours(cols.times)
    if hour_set == "night":
        return night_mask(cols.times, lat, lon)
    if hour_set == "lmst_19_23":
        return solar_time_window(cols.times, lon, 19.0, 23.0)
    if hour_set == "lmst_04_07":
        return solar_time_window(cols.times, lon, 4.0, 7.0)
    raise ValueError(f"unknown hour set {hour_set!r}")


def _statistics(bj: BottomJ, context: str) -> dict[str, float | int]:
    seeing = seeing_with_convention(bj.J, BI2023)
    ok = np.isfinite(seeing)
    n_drop = int((~ok).sum())
    if n_drop:
        log.warning("%s: %d hours with non-finite seeing dropped", context, n_drop)
    stats = summary_statistics(seeing[ok], masked_levels=bj.masked_levels)
    stats.update(
        {
            "hours_dropped_nonfinite": n_drop,
            "level_nonfinite": int(bj.nonfinite.sum()),
            "troposphere_slabs": int(bj.troposphere_slabs.sum()),
            "stratosphere_slabs": int(bj.stratosphere_slabs.sum()),
            "unstable_slabs": int(bj.unstable_slabs.sum()),
            "tropopause_not_found": int(bj.no_tropopause.sum()),
        }
    )
    log.info("%s: %s", context, stats)
    return stats


def _result(site: BiSite, name: str, cols: SiteColumns, bottom: str, hour_set: str,
            stats: dict, variant: dict[str, Any], model: Cn2Model = BI2023_MODEL,
            note: str = "") -> GoldenResult:  # fmt: skip
    return GoldenResult(
        site=site.site,
        variant=name,
        status="informational",
        settings={
            **cols.settings,
            "mask_underground": bottom != "A",
            "region": site.region,
            "static_region": site.static_region,
            "kind": site.kind,
            "site_altitude_m": site.altitude_m,
            "bottom": BOTTOM_TEXT[bottom],
            "hour_set": hour_set,
            "statistic": "median and quartiles over the hour set's hours",
            "model": asdict(model),
            "seeing": asdict(BI2023),
            "variant": variant,
        },
        inputs=[r.as_dict() for r in cols.inputs],
        statistics=stats,
        target=dict(site.target),
        tolerance=dict(TOLERANCE, on=list(TOLERANCE["on"])),
        note=note,
    )


class _SiteRun:
    """One site's columns, read once, with J per (model, bottom) and statistics per hour set
    cached."""

    def __init__(self, site: BiSite, cols: SiteColumns, lat: float, lon: float) -> None:
        self.site, self.cols, self.lat, self.lon = site, cols, lat, lon
        self._j: dict[tuple[Cn2Model, str], BottomJ] = {}
        self._masks: dict[str, np.ndarray] = {}
        self._stats: dict[tuple[Cn2Model, str, str], dict] = {}

    def statistics(self, bottom: str, hour_set: str, model: Cn2Model = BI2023_MODEL) -> dict:
        key = (model, bottom, hour_set)
        if key not in self._stats:
            if (model, bottom) not in self._j:
                self._j[(model, bottom)] = column_j(self.cols, bottom, self.site.altitude_m, model)
            if hour_set not in self._masks:
                self._masks[hour_set] = hour_mask(hour_set, self.cols, self.lat, self.lon)
            bj = self._j[(model, bottom)].select(self._masks[hour_set])
            tag = "" if model == BI2023_MODEL else " (after the fact)"
            context = f"{self.site.site} bottom={bottom} hours={hour_set}{tag}"
            self._stats[key] = _statistics(bj, context)
        return dict(self._stats[key])


def paper_results(
    sites: Sequence[BiSite] = SITES, *, data_root: Path | None = None
) -> list[GoldenResult]:
    """Every golden result: each variant at each site (in the preference order, sites in
    ``sites`` order), then the sensitivities, then the reading added after the fact at each
    site for each bottom (all hours). The gating variant's results are ``gating`` (one per
    site); every other result is ``informational``."""
    data_root = Path(data_root) if data_root is not None else Paths.from_env().data_root

    def read(site: BiSite, lat: float, lon: float, first: str, last: str) -> SiteColumns:
        pl, static = site_stores(site, data_root)
        start, end = _months(first, last)
        return read_site(pl, lat=lat, lon=lon, rule=Nearest(), start=start, end=end,
                         static_store=static, expected=site.hours, mask_underground=True,
                         data_root=data_root)  # fmt: skip

    runs = {s.site: _SiteRun(s, read(s, s.lat, s.lon, s.first_month, s.last_month), s.lat, s.lon)
            for s in sites}  # fmt: skip

    out: list[GoldenResult] = []
    for v in VARIANT_GRID:
        for s in sites:
            hs = v.hours_for(s.kind)
            out.append(_result(s, v.name, runs[s.site].cols, v.bottom, hs,
                               runs[s.site].statistics(v.bottom, hs),
                               {**asdict(v), "name": v.name}))  # fmt: skip

    first = VARIANT_GRID[0]

    def add_sensitivity(s: BiSite, name: str, cols: SiteColumns, lat: float, lon: float,
                        **extra: str) -> None:  # fmt: skip
        hs = first.hours_for(s.kind)
        stats = _SiteRun(s, cols, lat, lon).statistics(first.bottom, hs)
        variant = {**asdict(first), "name": name, **extra}
        out.append(_result(s, name, cols, first.bottom, hs, stats, variant))

    for s in sites:
        cols = read(s, s.printed_lat, s.printed_lon, s.first_month, s.last_month)
        add_sensitivity(s, NEAREST_CELL, cols, *cols.points[0],
                        rule="the grid point nearest the printed coordinates")  # fmt: skip
        if s.alt_first_month is not None:
            last = s.alt_last_month or s.last_month
            cols = read(s, s.lat, s.lon, s.alt_first_month, last)
            add_sensitivity(s, HAIKOU_PERIOD, cols, s.lat, s.lon,
                            period=f"{s.alt_first_month} to {last}")  # fmt: skip

    for s in sites:
        for bottom in BOTTOMS:
            name = after_the_fact_name(bottom)
            v = Variant(bottom, "all", "all")
            stats = runs[s.site].statistics(bottom, "all", AFTER_THE_FACT_MODEL)
            out.append(_result(s, name, runs[s.site].cols, bottom, "all", stats,
                               {**asdict(v), "name": name}, AFTER_THE_FACT_MODEL,
                               AFTER_THE_FACT_NOTE))  # fmt: skip

    counts = match_counts(out)
    g = gating_variant_index(counts)
    n = len(sites)
    note = f"The gating variant: {counts[g]} of {n} sites matched, the most of any variant" + (
        " (ties broken by the preference order)" if counts.count(counts[g]) > 1 else ""
    )
    gating = VARIANT_GRID[g].name
    return [
        dataclasses.replace(r, status="gating", note=note) if r.variant == gating else r
        for r in out
    ]


def match_counts(results: Sequence[GoldenResult]) -> list[int]:
    """Sites matched per variant of the grid, in the preference order (sensitivities and the
    results added after the fact ignored)."""
    matched: dict[str, int] = {v.name: 0 for v in VARIANT_GRID}
    for r in results:
        if r.variant in matched and meets_target(r):
            matched[r.variant] += 1
    return [matched[v.name] for v in VARIANT_GRID]
