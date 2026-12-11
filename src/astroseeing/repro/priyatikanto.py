"""Priyatikanto et al. 2026 at Timau: their ERA5 median seeing over a fixed variant grid.

Ticket #110 (roadmap K9b), spec #107, D19, D57 items 2 and 10, D61, D66 item 6, D98.

Their procedure, in their order (D57 item 10): not-a-knot cubic interpolation in
longitude, then latitude, then pressure, then linear interpolation onto 5 hPa steps
from 1000 to 10 hPa (``PriyatikantoCubic``); Tatarskii + HMNSP99 Cₙ² on that column;
ε = 0.98 λ/r₀ at zenith; the median over every stored hour (every 4th day, all 24 UTC
hours, 2002–2021).

Their printed equations are ambiguous in four ways and the cubic step in pressure in
one more, so the result is computed for every combination (:data:`VARIANT_GRID`, 48
variants, fully crossed) plus one nearest-cell sensitivity. The grid and its preference
order are data here, committed before the first real-data run (spec #107); the report
cites that commit. The gating variant is the first in the order whose median is within
0.79″ ± 0.03″, or the first in the order if none is (:func:`gating_index`). A pass means
"consistent with" their method, not proof of it (D57 item 7).
"""

from __future__ import annotations

import dataclasses
import itertools
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from astroseeing.constants import (
    BI_GAMMA,
    HMNSP99_STRATOSPHERE,
    HMNSP99_TROPOSPHERE,
    PRIYATIKANTO2026,
    TATARSKII_A,
    Hmnsp99Coefficients,
    SeeingConvention,
)
from astroseeing.paths import Paths
from astroseeing.physics.optics import seeing_with_convention
from astroseeing.physics.profile import Cn2Model, compute_profile
from astroseeing.qc import QCCounts
from astroseeing.repro.golden import GoldenResult, meets_target, summary_statistics
from astroseeing.repro.reader import HourGrid, SiteColumns, read_site
from astroseeing.repro.rules import Nearest, PriyatikantoCubic

log = logging.getLogger(__name__)

PAPER = "priyatikanto2026"

#: Their equation forms for M, each a pair of physics settings (``Cn2Model.m_form``,
#: ``Cn2Model.theta_p0_hpa``):
#:
#: * ``printed_1000``: their eq. 6 as printed, M = −7.9×10⁻⁵ (P/T²) ∂θ/∂h, with θ
#:   referenced to 1000 hPa (their eq. 7 read with the usual reference pressure);
#: * ``bi``: Bi et al.'s form, M = 7.9×10⁻⁵ (P/T²)(∂T/∂z + γ), γ = 9.8×10⁻³ K m⁻¹;
#: * ``printed_100``: eq. 6 with θ = T (100/P)^0.286, their eq. 7 as printed.
FORMS: dict[str, tuple[str, float]] = {
    "printed_1000": ("dtheta", 1000.0),
    "bi": ("dtdz", 1000.0),
    "printed_100": ("dtheta", 100.0),
}

#: Signs of the temperature-gradient term in the HMNSP99 exponent: ``research`` is
#: docs/RESEARCH.md §4.4 (a₃ = −192.347 troposphere, −57.784 stratosphere, entering
#: as + a₃·∂T/∂z); ``opposite`` is their eq. 4 as printed, "− a₃ dT/dh" with the same
#: negative a₃, i.e. +192.347·∂T/∂z and +57.784·∂T/∂z.
SIGNS: tuple[str, ...] = ("research", "opposite")
WAVELENGTHS_NM: tuple[int, ...] = (500, 550)
MASKS: tuple[bool, ...] = (True, False)
CUBIC_STEPS: tuple[str, ...] = ("native", "target")


@dataclass(frozen=True)
class Variant:
    """One combination of the grid's five axes."""

    sign: str
    form: str
    wavelength_nm: int
    mask: bool
    cubic_to: str

    def __post_init__(self) -> None:
        for axis, value, allowed in (
            ("sign", self.sign, SIGNS),
            ("form", self.form, tuple(FORMS)),
            ("wavelength_nm", self.wavelength_nm, WAVELENGTHS_NM),
            ("mask", self.mask, MASKS),
            ("cubic_to", self.cubic_to, CUBIC_STEPS),
        ):
            if value not in allowed:
                raise ValueError(f"{axis} must be one of {allowed}, got {value!r}")

    @property
    def name(self) -> str:
        return (
            f"sign={self.sign}/form={self.form}/lambda={self.wavelength_nm}"
            f"/mask={'on' if self.mask else 'off'}/cubic={self.cubic_to}"
        )


#: The 48 variants in the preference order, slowest-changing axis first: sign (§4.4,
#: then opposite), equation form (printed/1000 hPa, Bi's, printed/100 hPa),
#: wavelength (500, then 550 nm), mask (on, then off), cubic step (native, then
#: target). Fixed before the first real-data run (ticket #110).
VARIANT_GRID: tuple[Variant, ...] = tuple(
    Variant(sign, form, lam, mask, cubic)
    for sign, form, lam, mask, cubic in itertools.product(
        SIGNS, FORMS, WAVELENGTHS_NM, MASKS, CUBIC_STEPS
    )
)

#: Their printed ERA5 median at Timau, 2002–2021 (abstract, §III.4, Table 2), arcsec.
TARGET: dict[str, float] = {"median": 0.79}
#: D19: the median within 0.79″ ± 0.03″.
TOLERANCE: dict = {"abs": 0.03, "on": ["median"]}


def within_tolerance(median: float) -> bool:
    """Whether a median is within the D19 tolerance of their 0.79″ (``meets_target``'s test)."""
    probe = GoldenResult(site="", variant="", status="informational", settings={}, inputs=[],
                         statistics={"median": float(median)}, target=dict(TARGET),
                         tolerance=dict(TOLERANCE, on=list(TOLERANCE["on"])))  # fmt: skip
    return bool(meets_target(probe))


def gating_index(medians_in_order) -> int:
    """The gating variant's index: the first median (in the preference order) within
    the tolerance, or 0 (the first in the order) when none is."""
    for i, m in enumerate(medians_in_order):
        if within_tolerance(m):
            return i
    return 0


#: The nearest-cell sensitivity's variant name (D57 item 2): informational.
NEAREST_CELL = "nearest_cell"


# --- a variant's physics ------------------------------------------------------------------------


def _flip(c: Hmnsp99Coefficients) -> Hmnsp99Coefficients:
    return Hmnsp99Coefficients(c.a1, c.a2, -c.a3)


def variant_model(v: Variant) -> Cn2Model:
    """The Cₙ² settings a variant names: Tatarskii + HMNSP99 with their constants
    (A = 7.9×10⁻⁵, γ = 9.8×10⁻³ K m⁻¹, the WMO tropopause switch), the equation form's
    ``m_form`` and θ reference, and the sign of the gradient term in the exponent."""
    m_form, p0 = FORMS[v.form]
    tropo, strato = HMNSP99_TROPOSPHERE, HMNSP99_STRATOSPHERE
    if v.sign == "opposite":
        tropo, strato = _flip(tropo), _flip(strato)
    return Cn2Model(
        kind="tatarskii",
        a=TATARSKII_A,
        gamma=BI_GAMMA,
        m_form=m_form,
        theta_p0_hpa=p0,
        troposphere=tropo,
        stratosphere=strato,
    )


def variant_seeing(v: Variant) -> SeeingConvention:
    """ε = 0.98 λ/r₀ at zenith (their eq. 1) at the variant's wavelength."""
    return dataclasses.replace(
        PRIYATIKANTO2026,
        name=f"priyatikanto2026_{v.wavelength_nm}nm",
        wavelength=v.wavelength_nm * 1e-9,
    )


@dataclass(frozen=True)
class NearestThenLinear(Nearest):
    """The nearest-cell sensitivity: the nearest grid point's column (no horizontal
    interpolation), then the same linear step onto 5 hPa levels as the first variant."""

    vertical_step: PriyatikantoCubic = field(default_factory=PriyatikantoCubic)

    def settings(self) -> dict[str, Any]:
        vs = self.vertical_step
        return {
            "rule": "nearest",
            "vertical": "linear in pressure",
            "bottom_hpa": float(vs.bottom_hpa),
            "top_hpa": float(vs.top_hpa),
            "step_hpa": float(vs.step_hpa),
        }

    def vertical(self, p_hpa: np.ndarray, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return self.vertical_step.vertical(p_hpa, values)


# --- where it runs ------------------------------------------------------------------------------


@dataclass(frozen=True)
class SiteSetup:
    """A site, its stores and its period."""

    site: str
    lat: float
    lon: float
    region: str  # pressure-level stores: <data_root>/era5/pl/<region>/*.zarr
    static_region: str  # the one static store: <data_root>/era5/static/<static_region>/*.zarr
    first_month: str  # "YYYY-MM"
    last_month: str  # "YYYY-MM", included
    hours: HourGrid
    top_hpa: float = 10.0  # their column runs 10–1000 hPa

    def bounds(self) -> tuple[np.datetime64, np.datetime64]:
        a = np.datetime64(self.first_month, "M")
        b = np.datetime64(self.last_month, "M") + np.timedelta64(1, "M")
        if b <= a:
            raise ValueError(f"{self.last_month} is before {self.first_month}")
        return a.astype("datetime64[s]"), b.astype("datetime64[s]")

    def settings(self) -> dict[str, Any]:
        return {"region": self.region, "static_region": self.static_region}


#: Timau (their §II.1 and configs/sites.yaml: 123.9472° E, 9.5971° S), 2002–2021, every
#: 4th day (days 1, 5, … 29 of each month, D31), all 24 UTC hours, 37 levels.
TIMAU = SiteSetup(
    site="timau",
    lat=-9.5971,
    lon=123.9472,
    region="timau@every4d",
    static_region="timau",
    first_month="2002-01",
    last_month="2021-12",
    hours=HourGrid(day_step=4),
)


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


# --- the results --------------------------------------------------------------------------------

#: Hours per call of the physics (keeps memory bounded on 20 years of 199-level columns).
CHUNK_HOURS = 4096

#: The two every-8th-day halves of the stored days, for the sampling spread.
PHASES: dict[str, tuple[int, ...]] = {
    "median_days_1_9_17_25": (1, 9, 17, 25),
    "median_days_5_13_21_29": (5, 13, 21, 29),
}


@dataclass
class _Seeing:
    seeing: np.ndarray
    unstable_slabs: int
    qc: QCCounts


def _hourly_seeing(cols: SiteColumns, model: Cn2Model, conv: SeeingConvention) -> _Seeing:
    out = np.empty(cols.times.size)
    qc = QCCounts()
    unstable = 0
    for a in range(0, cols.times.size, CHUNK_HOURS):
        s = slice(a, a + CHUNK_HOURS)
        res = compute_profile(cols.z_m[s], cols.t_k[s], cols.u[s], cols.v[s], cols.p_hpa,
                              model, surface_height_m=cols.surface_height_m)  # fmt: skip
        qc.merge(res.qc)
        with np.errstate(invalid="ignore"):
            unstable += int((res.slabs.valid & (res.slabs.dthetadz <= 0)).sum())
        out[s] = seeing_with_convention(res.J, conv)
    return _Seeing(out, unstable, qc)


def _statistics(cols: SiteColumns, sv: _Seeing, context: str) -> dict[str, float | int]:
    ok = np.isfinite(sv.seeing)
    n_drop = int((~ok).sum())
    if n_drop:
        log.warning("%s: %d hours with non-finite seeing dropped", context, n_drop)
    sv.qc.log(log, context=f"{context}: ")
    eps, times = sv.seeing[ok], cols.times[ok]
    stats = summary_statistics(eps, masked_levels=cols.masked_levels)
    q = sv.qc.as_dict()
    stats.update(
        {
            "p95": float(np.percentile(eps, 95.0)),
            "hours_dropped_nonfinite": n_drop,
            "level_nonfinite": int(cols.qc.as_dict()["level_nonfinite"]["count"]),
            "unstable_slabs": sv.unstable_slabs,
            "invalid_slabs": int(q["slab_invalid"]["count"]),
            "tropopause_not_found": int(q["tropopause_not_found"]["count"]),
        }
    )
    d = times.astype("datetime64[D]")
    month = (times.astype("datetime64[M]").astype(np.int64) % 12) + 1
    day = (d - d.astype("datetime64[M]")).astype(np.int64) + 1
    for m in range(1, 13):
        sel = month == m
        if sel.any():
            stats[f"median_month_{m:02d}"] = float(np.median(eps[sel]))
    for name, days in PHASES.items():
        sel = np.isin(day, days)
        if sel.any():
            stats[name] = float(np.median(eps[sel]))
    return stats


def _result(
    setup: SiteSetup,
    name: str,
    cols: SiteColumns,
    model: Cn2Model,
    conv: SeeingConvention,
    variant: dict[str, Any],
) -> GoldenResult:
    clash = set(cols.settings) & set(setup.settings())
    if clash:
        raise ValueError(f"settings {sorted(clash)} given twice")
    return GoldenResult(
        site=setup.site,
        variant=name,
        status="informational",
        settings={
            **cols.settings,
            **setup.settings(),
            "statistic": "median over every stored hour",
            "model": asdict(model),
            "seeing": asdict(conv),
            "variant": variant,
        },
        inputs=[r.as_dict() for r in cols.inputs],
        statistics=_statistics(cols, _hourly_seeing(cols, model, conv), f"{setup.site} {name}"),
        target=dict(TARGET),
        tolerance=dict(TOLERANCE, on=list(TOLERANCE["on"])),
        note="",
    )


def paper_results(setup: SiteSetup = TIMAU, *, data_root: Path | None = None) -> list[GoldenResult]:
    """Every golden result: the 48 variants in the preference order, then the
    nearest-cell sensitivity. Exactly one variant is ``gating`` (:func:`gating_index`)."""
    data_root = Path(data_root) if data_root is not None else Paths.from_env().data_root
    pl, static = site_stores(setup, data_root)
    start, end = setup.bounds()

    def read(rule, mask: bool) -> SiteColumns:
        return read_site(pl, lat=setup.lat, lon=setup.lon, rule=rule, start=start, end=end,
                         static_store=static, expected=setup.hours, mask_underground=mask,
                         data_root=data_root)  # fmt: skip

    columns: dict[tuple[str, bool], SiteColumns] = {}
    out: list[GoldenResult] = []
    for v in VARIANT_GRID:
        key = (v.cubic_to, v.mask)
        if key not in columns:
            columns[key] = read(PriyatikantoCubic(cubic_to=v.cubic_to, top_hpa=setup.top_hpa),
                                v.mask)  # fmt: skip
        out.append(_result(setup, v.name, columns[key], variant_model(v), variant_seeing(v),
                           {**asdict(v), "name": v.name}))  # fmt: skip

    first = VARIANT_GRID[0]
    nearest_rule = NearestThenLinear(PriyatikantoCubic(cubic_to="native", top_hpa=setup.top_hpa))
    out.append(_result(setup, NEAREST_CELL, read(nearest_rule, first.mask), variant_model(first),
                       variant_seeing(first),
                       {**asdict(first), "name": NEAREST_CELL,
                        "rule": "nearest cell instead of the cubic rule"}))  # fmt: skip

    g = gating_index([r.statistics["median"] for r in out[: len(VARIANT_GRID)]])
    out[g] = dataclasses.replace(
        out[g],
        status="gating",
        note=(
            "The first variant in the preference order within 0.79″ ± 0.03″"
            if within_tolerance(out[g].statistics["median"])
            else "No variant is within 0.79″ ± 0.03″: the first in the preference order"
        ),
    )
    return out
