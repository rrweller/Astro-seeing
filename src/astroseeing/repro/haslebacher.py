"""Haslebacher et al. 2022: (a) their code vs ours on identical ERA5, month by month;
(b) Table 4's start levels from 42 years of ERA5 surface pressure (section at the end).

Ticket #109 (roadmap K9a), spec #107, D19, D27, D28, D57 item 9, D61, D97.

Both codes get the same hourly columns at the site's nearest grid point, as their code
picks it: z, T, u, v on their 28 pressure levels (the stored 29 without 70 hPa), from
the site's Table 4 start level up to 50 hPa. Each calendar month gives one golden
result per variant: our monthly mean seeing, judged against their code's monthly mean
(the target) within 0.1 % (relative).

* **Theirs:** ``climxa.ERA5_seeing_calc`` from ``external/haslebacher`` (GPL-3.0),
  imported and called **unmodified**: nothing of it is copied here. Only the plotting
  packages ``climxa`` imports at module level, and that our environment lacks, are
  replaced by empty stand-ins while it is imported. Their seeing calibration
  (× mean in-situ / mean model seeing) is divided out again, so both codes report
  uncalibrated seeing with the same arbitrary k = 1 (their hard-coded ``k_var``; the
  per-site value needs unpublished in-situ seeing, D27).
* **Ours:** ``physics.compute_profile`` with ``HASLEBACHER2022_MODEL`` (O&S eq. 13,
  k = 1, T/P/θ at each slab's lower level, |∂θ/∂z|) and ε = 0.976 λ/r₀ at 500 nm.

The variant grid (:data:`VARIANT_GRID`) and the site set-ups (:data:`PARANAL`) are data,
fixed before the first real-data run (spec #107). :func:`site_results` can be pointed at
another site's stores, start level and period (ticket #114 reuses it for Mauna Kea and
San Pedro Mártir).
"""

from __future__ import annotations

import importlib.util
import logging
import subprocess
import sys
import types
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

import numpy as np

from astroseeing.constants import G0, HASLEBACHER2022
from astroseeing.paths import Paths
from astroseeing.physics.optics import seeing_with_convention
from astroseeing.physics.profile import HASLEBACHER2022_MODEL, compute_profile
from astroseeing.repro.golden import GoldenResult, summary_statistics
from astroseeing.repro.reader import HourGrid, SiteColumns, read_site, read_surface
from astroseeing.repro.rules import Nearest

log = logging.getLogger(__name__)

PAPER = "haslebacher2022"

#: Their ERA5 level list (``calc_model_seeing_values.py``, commit 1da3712): 28 levels,
#: no 70 hPa.
THEIR_LEVELS_HPA: tuple[float, ...] = (
    50, 100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500, 550,
    600, 650, 700, 750, 775, 800, 825, 850, 875, 900, 925, 950, 975, 1000,
)  # fmt: skip

#: Packages ``climxa.py`` imports at module level for plotting only; any of them missing
#: from our environment is replaced by an empty module while it is imported. (Its other
#: imports, netCDF4 included, must be installed.)
STUBBABLE_IMPORTS: tuple[str, ...] = (
    "seaborn",
    "skill_metrics",
    "webcolors",
    "labellines",
    "cartopy",
    "cartopy.crs",
    "cartopy.mpl",
    "cartopy.mpl.ticker",
)

#: Relative tolerance on each month's mean seeing (D19, D28 (a), D57 item 9).
TOLERANCE = {"rel": 0.001, "on": ["mean_seeing"]}


# --- the fixed grid ----------------------------------------------------------------------


@dataclass(frozen=True)
class Variant:
    """One way of running ours against their code."""

    name: str
    status: str  # "gating" or "informational"
    mask_underground: bool
    description: str


#: Fixed before the first real-data run (spec #107; the report cites the commit).
VARIANT_GRID: tuple[Variant, ...] = (
    Variant(
        "code_vs_code",
        "gating",
        mask_underground=False,
        description=(
            "their settings: nearest grid point, their 28 levels from the start level to "
            "50 hPa, 0.976 λ/r₀ at 500 nm, k = 1 in both codes, no underground mask "
            "(their code has none)"
        ),
    ),
    Variant(
        "ours_masked",
        "informational",
        mask_underground=True,
        description=(
            "ours with the underground mask on (D57 item 1: levels at or below the "
            "cell's static orography are dropped); target still their unmasked code"
        ),
    ),
)


@dataclass(frozen=True)
class SiteSetup:
    """Where to run: a site, its stores, its start level and its months."""

    site: str
    lat: float
    lon: float
    region: str  # pressure-level stores: <data_root>/era5/pl/<region>/*.zarr
    static_region: str  # the one static store: <data_root>/era5/static/<static_region>/*.zarr
    start_level_hpa: float  # their Table 4 level
    first_month: str  # "YYYY-MM"
    last_month: str  # "YYYY-MM", included
    hours: HourGrid

    @property
    def months(self) -> list[str]:
        return month_list(self.first_month, self.last_month)

    def levels_hpa(self) -> list[float]:
        """Their levels from the start level up to 50 hPa, bottom → top, as floats."""
        if self.start_level_hpa not in THEIR_LEVELS_HPA:
            raise ValueError(f"start level {self.start_level_hpa} hPa is not one of theirs")
        return sorted((float(p) for p in THEIR_LEVELS_HPA if p <= self.start_level_hpa),
                      reverse=True)  # fmt: skip

    def settings(self) -> dict[str, Any]:
        # The site's name is the result's ``site``; the reader's settings hold its
        # coordinates under "site".
        return {
            "region": self.region,
            "static_region": self.static_region,
            "start_level_hpa": self.start_level_hpa,
            "their_levels_hpa": [float(p) for p in THEIR_LEVELS_HPA],
        }


#: Paranal (Table 1: −24.63, −70.40; their site table uses the same), Table 4 start
#: level 900 hPa, every hour from April 2016 to January 2018 (22 months).
PARANAL = SiteSetup(
    site="paranal",
    lat=-24.63,
    lon=-70.40,
    region="paranal",
    static_region="paranal",
    start_level_hpa=900.0,
    first_month="2016-04",
    last_month="2018-01",
    hours=HourGrid(),
)

#: Mauna Kea (Table 1: 19.82, −155.47; nearest grid point (19.75, −155.50), the same as
#: TMT's 13N), Table 4 start level 800 hPa. San Pedro Mártir (Table 1: 31.04, −115.46;
#: nearest grid point (31.00, −115.50)), Table 4 start level 850 hPa. Both on K2's TMT
#: boxes, January 2006 to December 2007 (D57 item 9), on those boxes' Night windows
#: (MK 4–16, SPM 2–14 UTC, D58). Both codes get the same hours, so the hour set
#: doesn't matter for a code-vs-code check (ticket #114, D102).
MAUNA_KEA = SiteSetup(
    site="mauna_kea",
    lat=19.82,
    lon=-155.47,
    region="tmt_mauna_kea",
    static_region="tmt_mauna_kea",
    start_level_hpa=800.0,
    first_month="2006-01",
    last_month="2007-12",
    hours=HourGrid(utc_hours=tuple(range(4, 17))),
)

SAN_PEDRO_MARTIR = SiteSetup(
    site="san_pedro_martir",
    lat=31.04,
    lon=-115.46,
    region="tmt_spm",
    static_region="tmt_spm",
    start_level_hpa=850.0,
    first_month="2006-01",
    last_month="2007-12",
    hours=HourGrid(utc_hours=tuple(range(2, 15))),
)

#: La Silla (Table 1: −29.25, −70.73; nearest grid point (−29.25, −70.75)) and Cerro
#: Tololo (Table 1: −30.17, −70.80; nearest grid point (−30.25, −70.75)), Table 4 start
#: level 825 hPa at both. On the Chile box's stores (D31, D58), January 2006 to December
#: 2007, the period the TMT sites use, on that box's Night window: UTC 23–11, i.e. hours
#: 0–11 and 23 of every calendar day. Both codes get the same hours (ticket #115, D103a).
CHILE_HOURS = HourGrid(utc_hours=(*range(12), 23))

LA_SILLA = SiteSetup(
    site="la_silla",
    lat=-29.25,
    lon=-70.73,
    region="chile",
    static_region="chile",
    start_level_hpa=825.0,
    first_month="2006-01",
    last_month="2007-12",
    hours=CHILE_HOURS,
)

CERRO_TOLOLO = SiteSetup(
    site="cerro_tololo",
    lat=-30.17,
    lon=-70.80,
    region="chile",
    static_region="chile",
    start_level_hpa=825.0,
    first_month="2006-01",
    last_month="2007-12",
    hours=CHILE_HOURS,
)

SITES: tuple[SiteSetup, ...] = (
    PARANAL, MAUNA_KEA, SAN_PEDRO_MARTIR, LA_SILLA, CERRO_TOLOLO,
)  # fmt: skip


def month_list(first: str, last: str) -> list[str]:
    """Calendar months ``first`` … ``last`` inclusive, as ``YYYY-MM``."""
    a, b = np.datetime64(first, "M"), np.datetime64(last, "M")
    if b < a:
        raise ValueError(f"{last} is before {first}")
    return [str(m) for m in np.arange(a, b + np.timedelta64(1, "M"))]


# --- their code --------------------------------------------------------------------------


class TheirCode(Protocol):
    """Hourly uncalibrated seeing (arcsec) from their code for the given columns."""

    settings: dict[str, Any]

    def __call__(self, cols: SiteColumns, levels_desc: Sequence[int]) -> np.ndarray: ...


def default_their_code_dir() -> Path:
    """``external/haslebacher`` in this checkout (``src/astroseeing/repro`` → repo root)."""
    return Path(__file__).resolve().parents[3] / "external" / "haslebacher"


def their_code_commit(path: Path) -> str:
    """The commit of their checkout; refuses a checkout whose tracked files are changed
    (their code must run unmodified)."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(path), *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    commit = git("rev-parse", "HEAD")
    changed = git("status", "--porcelain", "--untracked-files=no")
    if changed:
        raise RuntimeError(f"{path}: their code is modified:\n{changed}")
    return commit


def import_climxa(path: Path) -> types.ModuleType:
    """Their ``climxa.py``, imported unmodified. Plotting-only imports we lack are
    stand-ins during the import and removed from ``sys.modules`` afterwards."""
    want = (Path(path) / "climxa.py").resolve()
    loaded = sys.modules.get("climxa")
    if loaded is not None:
        if Path(getattr(loaded, "__file__", "") or "").resolve() != want:
            raise RuntimeError(f"a different climxa is already imported: {loaded!r}, not {want}")
        return loaded
    stubbed: list[str] = []
    for name in STUBBABLE_IMPORTS:
        if name in sys.modules:
            continue
        parent = name.rpartition(".")[0]
        if (not parent or parent not in stubbed) and importlib.util.find_spec(name) is not None:
            continue
        mod = types.ModuleType(name)
        if name == "cartopy.mpl.ticker":
            mod.LongitudeFormatter = mod.LatitudeFormatter = object
        sys.modules[name] = mod
        stubbed.append(name)
        if parent in stubbed:  # only stand-ins get stand-in children; real modules untouched
            setattr(sys.modules[parent], name.rpartition(".")[2], mod)
    sys.path.insert(0, str(path))
    try:
        import climxa
    finally:
        sys.path.remove(str(path))
        for name in stubbed:
            sys.modules.pop(name, None)
    return climxa


@dataclass(frozen=True)
class ClimxaCode:
    """Their ``climxa.ERA5_seeing_calc`` as a :class:`TheirCode`; build it with
    :func:`climxa_their_code`."""

    climxa: types.ModuleType
    settings: dict[str, Any]

    def __call__(self, cols: SiteColumns, levels_desc: Sequence[int]) -> np.ndarray:
        import xarray as xr

        # Dims (level, time), as their reader builds them for one grid point; z back to
        # geopotential (m² s⁻²), which they divide by g = 9.80665 = our G0.
        coords = {"level": list(levels_desc)}

        def da(a: np.ndarray) -> xr.DataArray:
            return xr.DataArray(a.T, dims=("level", "time"), coords=coords)

        ds = xr.Dataset(
            {"t": da(cols.t_k), "u": da(cols.u), "v": da(cols.v), "z": da(cols.z_m * G0)}
        )
        seeing, _, calib = self.climxa.ERA5_seeing_calc(ds, 1.0, list(levels_desc))
        return np.asarray(seeing["seeing"], dtype=np.float64) / float(calib)


def climxa_their_code(path: Path | None = None) -> ClimxaCode:
    """Their code from ``path`` (default ``external/haslebacher``), checked unmodified."""
    path = Path(path) if path is not None else default_their_code_dir()
    commit = their_code_commit(path)
    return ClimxaCode(
        climxa=import_climxa(path),
        settings={
            "function": "climxa.ERA5_seeing_calc",
            "commit": commit,
            "mean_insitu": 1.0,
            "calibration": "divided out",
            "stubbable_imports": list(STUBBABLE_IMPORTS),
        },
    )


# --- ours ----------------------------------------------------------------------------------


@dataclass
class OurSeeing:
    """Our hourly seeing for some columns, and the physics' QC counts."""

    seeing: np.ndarray
    qc: dict[str, dict[str, int]]


def our_seeing(cols: SiteColumns) -> OurSeeing:
    """Hourly seeing (arcsec) from our physics, at Haslebacher's settings."""
    res = compute_profile(
        cols.z_m,
        cols.t_k,
        cols.u,
        cols.v,
        cols.p_hpa,
        HASLEBACHER2022_MODEL,
        surface_height_m=cols.surface_height_m,
    )
    return OurSeeing(seeing_with_convention(res.J, HASLEBACHER2022), res.qc.as_dict())


# --- the results ---------------------------------------------------------------------------


def _month_bounds(month: str) -> tuple[np.datetime64, np.datetime64]:
    m = np.datetime64(month, "M")
    return m.astype("datetime64[s]"), (m + np.timedelta64(1, "M")).astype("datetime64[s]")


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


def _disjoint(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    clash = set(a) & set(b)
    if clash:
        raise ValueError(f"settings {sorted(clash)} given twice")
    return {**a, **b}


def _statistic_label(hours: HourGrid) -> str:
    """What each month's mean is taken over, for the golden file."""
    if hours == HourGrid():
        return "mean seeing over all hours of the month"
    h = sorted(hours.utc_hours)
    if hours.day_step == 1 and h == list(range(h[0], h[-1] + 1)):
        span = f"{h[0]:02d}–{h[-1]:02d}"
        return f"mean seeing over the stored UTC hours {span} of every day of the month"
    # A window across midnight, e.g. 23–11: hours 0…b (b < 12) and a…23 (a ≥ 12), with
    # nothing between. Any other set (such as one starting before noon) gets no label.
    low = [x for x in h if x < 12]
    high = [x for x in h if x >= 12]
    if (hours.day_step == 1 and low and high and low == list(range(0, low[-1] + 1))
            and high == list(range(high[0], 24))):  # fmt: skip
        return (
            f"mean seeing over the stored UTC hours {high[0]:02d}–{low[-1]:02d}, across "
            "midnight, of every day of the month"
        )
    raise ValueError(f"no label for the hour grid {hours.settings()}")


def _count(qc: dict[str, dict[str, int]], name: str) -> int:
    return int(qc[name]["count"])


def _read(
    setup: SiteSetup,
    pl: list[Path],
    static: Path,
    levels: list[float],
    month: str,
    *,
    mask: bool,
    data_root: Path,
) -> SiteColumns:
    start, end = _month_bounds(month)
    return read_site(
        pl,
        lat=setup.lat,
        lon=setup.lon,
        rule=Nearest(),
        start=start,
        end=end,
        static_store=static,
        expected=setup.hours,
        levels=levels,
        mask_underground=mask,
        data_root=data_root,
    )


def site_results(
    setup: SiteSetup,
    *,
    data_root: Path | None = None,
    their_code: TheirCode | None = None,
) -> list[GoldenResult]:
    """One golden result per month and variant for ``setup``."""
    data_root = Path(data_root) if data_root is not None else Paths.from_env().data_root
    theirs = their_code if their_code is not None else climxa_their_code()
    pl, static = site_stores(setup, data_root)
    levels = setup.levels_hpa()

    out: list[GoldenResult] = []
    for month in setup.months:
        base = _read(setup, pl, static, levels, month, mask=False, data_root=data_root)
        # Their level labels come from the columns themselves, so they can't fall out of
        # step with the data: bottom → top (pressure descending), as their code wants.
        levels_desc = [int(p) for p in base.p_hpa]
        if levels_desc != sorted(levels_desc, reverse=True) or levels_desc != levels:
            raise ValueError(f"levels {levels_desc} are not {levels} bottom → top")
        eps_theirs = np.asarray(theirs(base, levels_desc), dtype=np.float64)
        if eps_theirs.shape != base.times.shape:
            raise ValueError(f"their code gave {eps_theirs.shape}, want {base.times.shape}")
        start_underground = int((base.z_m[:, 0] <= base.orography_m).sum())

        for variant in VARIANT_GRID:
            cols = (
                _read(setup, pl, static, levels, month, mask=True, data_root=data_root)
                if variant.mask_underground
                else base
            )
            ours = our_seeing(cols)
            ok = np.isfinite(ours.seeing) & np.isfinite(eps_theirs)
            n_drop = int((~ok).sum())
            if n_drop:
                log.warning("%s %s %s: %d non-finite hours dropped", setup.site, variant.name,
                            month, n_drop)  # fmt: skip
            a, b = ours.seeing[ok], eps_theirs[ok]
            rel = np.abs(a / b - 1.0)
            stats = summary_statistics(a, masked_levels=cols.masked_levels)
            stats.update(
                {
                    "mean_seeing": float(a.mean()),
                    "max_rel_diff_hourly": float(rel.max()),
                    "hours_dropped_nonfinite": n_drop,
                    "hours_start_level_underground": start_underground,
                    "unstable_layers": _count(ours.qc, "os_unstable_layers"),
                    "invalid_slabs": _count(ours.qc, "slab_invalid"),
                    "level_nonfinite": _count(cols.qc.as_dict(), "level_nonfinite"),
                }
            )
            out.append(
                GoldenResult(
                    site=setup.site,
                    variant=f"{variant.name}/{month}",
                    status=variant.status,
                    settings={
                        **_disjoint(cols.settings, setup.settings()),
                        "month": month,
                        "statistic": _statistic_label(setup.hours),
                        "model": asdict(HASLEBACHER2022_MODEL),
                        "seeing": asdict(HASLEBACHER2022),
                        "variant": asdict(variant),
                        "their_code": dict(theirs.settings),
                    },
                    inputs=[r.as_dict() for r in cols.inputs],
                    statistics=stats,
                    target={"mean_seeing": float(b.mean())},
                    tolerance=dict(TOLERANCE, on=list(TOLERANCE["on"])),
                    note=(
                        "The target is their code's monthly mean on the same input, not a "
                        "printed number."
                    ),
                )
            )
    return out


def paper_results(
    sites: Sequence[SiteSetup] = SITES,
    *,
    data_root: Path | None = None,
    their_code: TheirCode | None = None,
    level_sites: Sequence[LevelSite] | None = None,
) -> list[GoldenResult]:
    """Every golden result of this paper: (a) the code-vs-code check at ``sites`` and
    (b) Table 4's start levels at ``level_sites`` (default: the eight sites)."""
    theirs = their_code if their_code is not None else climxa_their_code()
    a = [r for s in sites for r in site_results(s, data_root=data_root, their_code=theirs)]
    b = level_results(LEVEL_SITES if level_sites is None else level_sites, data_root=data_root)
    return a + b


# --- (b): Table 4's start levels from ERA5 surface pressure -------------------------------
#
# Ticket #113 (roadmap K9e), spec #107, D19, D28 (b), D57 item 4, D101. Their
# ``calc_model_seeing_values.py`` (commit 1da3712) takes the time mean of the ERA5 surface
# pressure at the grid point nearest the site, in hPa, and starts the seeing integral at
# the closest of their 28 levels. It scans the list from 1000 hPa up to 50 hPa and keeps
# the first of equally close levels (Python's ``min`` with a key), so an exact tie goes to
# the higher pressure, the lower level. :func:`pick_level` applies that rule; nothing of
# their code is copied or run here.

#: Their code's commit, as read for the level rule (D101).
THEIR_CODE_COMMIT = "1da37124f6dd41b9e4d1b24f4b289c02b4aaa760"


@dataclass(frozen=True)
class LevelPick:
    """The level their rule picks for a mean surface pressure, and the runner-up."""

    level_hpa: float
    distance_hpa: float
    second_level_hpa: float
    second_distance_hpa: float

    @property
    def margin_hpa(self) -> float:
        """How much closer the picked level is than the runner-up (0 on an exact tie)."""
        return self.second_distance_hpa - self.distance_hpa


def pick_level(mean_hpa: float, levels_hpa: Sequence[float] = THEIR_LEVELS_HPA) -> LevelPick:
    """The level of ``levels_hpa`` closest to ``mean_hpa``, by their code's rule: levels
    taken from the highest pressure down, the first of equally close ones kept."""
    mean = float(mean_hpa)
    if not np.isfinite(mean):
        raise ValueError(f"mean surface pressure {mean_hpa!r} is not finite")
    bottom_up = sorted((float(p) for p in levels_hpa), reverse=True)
    if len(bottom_up) < 2:
        raise ValueError("need at least two levels")
    # A stable sort on distance keeps the bottom-up order among equal distances.
    ranked = sorted(bottom_up, key=lambda p: abs(p - mean))
    first, second = ranked[0], ranked[1]
    return LevelPick(first, abs(first - mean), second, abs(second - mean))


@dataclass(frozen=True)
class LevelSite:
    """One site of the start-level check: where, which levels to compare, which days."""

    site: str  # configs/sites.yaml haslebacher2022 key; also the store directory
    lon: float  # Table 1
    lat: float
    era5_point: tuple[float, float]  # (lon, lat), the nearest 0.25° grid point
    table4_level_hpa: float  # the paper's Table 4, seeing model, ERA5: the target
    site_table_level_hpa: float  # their code's site table (``ls_pr_level_seeing``)
    period: tuple[str, str]  # first and last day, included
    code_period: tuple[str, str] | None  # their ``time_slice_var_seeing``; None if none


@dataclass(frozen=True)
class LevelVariant:
    """One way of taking the mean and one level to judge it against."""

    name: str
    status: Literal["gating", "informational"]
    #: full: the site's whole period; code: their seeing comparison period; download:
    #: their surface-pressure download years (added after the fact).
    period: Literal["full", "code", "download"]
    target: Literal["table4", "site_table"]
    description: str

    def __post_init__(self) -> None:
        # Literal isn't checked at run time; a misspelt value would skip a variant quietly.
        for name, allowed in (
            ("status", ("gating", "informational")),
            ("period", ("full", "code", "download")),
            ("target", ("table4", "site_table")),
        ):
            if getattr(self, name) not in allowed:
                raise ValueError(f"{name} must be one of {allowed}, got {getattr(self, name)!r}")


#: Fixed before the first real-data run (spec #107; the report cites the commit).
LEVEL_VARIANT_GRID: tuple[LevelVariant, ...] = (
    LevelVariant(
        "table4_level", "gating", "full", "table4",
        "mean of every hour 1979–2020 at the nearest grid point, their level rule; "
        "target Table 4's level",
    ),
    LevelVariant(
        "table4_level_code_period", "informational", "code", "table4",
        "mean over the site's seeing comparison period in their code; target Table 4",
    ),
    LevelVariant(
        "site_table_level", "informational", "full", "site_table",
        "as the gating variant, judged against their code's site table where it differs "
        "from Table 4 (La Palma: 975 vs 1000 hPa)",
    ),
)  # fmt: skip

#: Added after the fact (2026-12-10, D101 item 6), so always informational and outside
#: the committed grid: the mean over the span their download script fetched, where it
#: differs from 1979–2020 (:data:`THEIR_SP_DOWNLOAD_PERIODS`).
LEVEL_VARIANTS_ADDED: tuple[LevelVariant, ...] = (
    LevelVariant(
        "table4_level_their_sp_download_period", "informational", "download", "table4",
        "added after the fact: mean over the years their download script fetched surface "
        "pressure for, where that is not 1979–2020; target Table 4",
    ),
)  # fmt: skip

#: Their download scripts' surface-pressure years where not 1979–2020: Mauna Kea's
#: ``Full_Download_script_MaunaKea.py`` fetches 1984–1995, 1996–2007 and 2008–2020 (the
#: helper it calls isn't in their repository, so the exact days are assumed whole years).
THEIR_SP_DOWNLOAD_PERIODS: dict[str, tuple[str, str]] = {
    "mauna_kea": ("1984-01-01", "2020-12-31"),
}

#: The 1979–2020 period of their surface-pressure downloads and of K5's stores (D134).
LEVEL_PERIOD = ("1979-01-01", "2020-12-31")

#: The eight sites: Table 1 coordinates and `era5_point` as in configs/sites.yaml,
#: Table 4's ERA5 seeing-model level (checked against the PDF), their site table's
#: level and their seeing comparison period (``sites_lon_lat_dataframe.py``, commit
#: 1da3712; Sutherland has none: its calibration uses a fixed 1.32″).
LEVEL_SITES: tuple[LevelSite, ...] = (
    LevelSite("mauna_kea", -155.47, 19.82, (-155.50, 19.75), 800.0, 800.0,
              LEVEL_PERIOD, ("2010-01-01", "2019-12-31")),
    LevelSite("paranal", -70.40, -24.63, (-70.50, -24.75), 900.0, 900.0,
              LEVEL_PERIOD, ("2000-01-01", "2016-12-31")),
    LevelSite("la_silla", -70.73, -29.25, (-70.75, -29.25), 825.0, 825.0,
              LEVEL_PERIOD, ("2000-01-01", "2019-12-31")),
    LevelSite("cerro_tololo", -70.80, -30.17, (-70.75, -30.25), 825.0, 825.0,
              LEVEL_PERIOD, ("2004-01-01", "2019-12-31")),
    LevelSite("la_palma", -17.89, 28.76, (-18.00, 28.75), 1000.0, 975.0,
              LEVEL_PERIOD, ("2008-01-01", "2019-12-31")),
    LevelSite("siding_spring", 149.07, -31.28, (149.00, -31.25), 950.0, 950.0,
              LEVEL_PERIOD, ("1993-01-01", "2019-12-31")),
    LevelSite("sutherland", 20.81, -32.38, (20.75, -32.50), 850.0, 850.0,
              LEVEL_PERIOD, None),
    LevelSite("san_pedro_martir", -115.46, 31.04, (-115.50, 31.00), 850.0, 850.0,
              LEVEL_PERIOD, ("2005-01-01", "2008-12-31")),
)  # fmt: skip

#: Their site table's coordinates (``lon_obs``, ``lat_obs``), used only to check that
#: their code's nearest grid point is ours.
THEIR_SITE_TABLE_COORDS: dict[str, tuple[float, float]] = {
    "mauna_kea": (-155.46806, 19.82083),
    "paranal": (-70.4, -24.63),
    "la_silla": (-70.73, -29.25),
    "cerro_tololo": (-70.80, -30.17),
    "la_palma": (-17.8851, 28.7572),
    "siding_spring": (149.067, -31.2754),
    "sutherland": (20.8107, -32.376),
    "san_pedro_martir": (-115.46, 31.04),
}

#: The level, exactly (D19: their published precision).
LEVEL_TOLERANCE = {"abs": 0, "on": ["level_hpa"]}

SP_GROUP = "haslebacher2022"  # era5/sl_timeseries/<group>/<site>/sp_*.zarr (D62)


def sp_stores(site: LevelSite, data_root: Path) -> list[Path]:
    """The site's one surface-pressure store for its whole period, named as the point
    fetch names it (``sp_<first>-<last>.zarr``, D62). Only that store is read: another
    fetch may leave shorter stores for some of the same hours in the directory."""
    first, last = (d.replace("-", "") for d in site.period)
    path = data_root / "era5" / "sl_timeseries" / SP_GROUP / site.site / f"sp_{first}-{last}.zarr"
    if not path.is_dir():
        raise FileNotFoundError(f"no surface-pressure store {path}")
    return [path]


def _days(first: str, last: str) -> tuple[np.datetime64, np.datetime64]:
    return np.datetime64(first, "s"), np.datetime64(last, "D") + np.timedelta64(1, "D")


def _level_statistics(sp_pa: np.ndarray) -> dict[str, float | int]:
    bad = int((~np.isfinite(sp_pa)).sum())
    if bad:
        raise ValueError(f"{bad} non-finite surface pressure values; nothing is dropped")
    hpa = sp_pa.astype(np.float64) / 100.0
    mean = float(hpa.mean())
    # Their mean may have been taken in float32 (xarray keeps the stored dtype); the
    # same in float32 shows whether that could move a near-tie.
    mean32 = float(np.mean(np.asarray(sp_pa, np.float32), dtype=np.float32)) / 100.0
    pick = pick_level(mean)
    return {
        "hours": int(hpa.size),
        "hours_nonfinite": bad,
        "mean_sp_hpa": mean,
        "sd_sp_hpa": float(hpa.std()),
        "min_sp_hpa": float(hpa.min()),
        "max_sp_hpa": float(hpa.max()),
        "level_hpa": pick.level_hpa,
        "distance_hpa": pick.distance_hpa,
        "second_level_hpa": pick.second_level_hpa,
        "second_distance_hpa": pick.second_distance_hpa,
        "margin_hpa": pick.margin_hpa,
        "mean_sp_hpa_float32": mean32,
        "level_hpa_from_float32_mean": pick_level(mean32).level_hpa,
    }


def level_results(
    sites: Sequence[LevelSite] = LEVEL_SITES,
    *,
    data_root: Path | None = None,
    added_periods: dict[str, tuple[str, str]] | None = None,
) -> list[GoldenResult]:
    """One gating result per site (Table 4's level from the 1979–2020 mean) and the
    informational ones (the code comparison period; their site table where it differs;
    after the fact, their download period where ``added_periods`` has the site)."""
    added = THEIR_SP_DOWNLOAD_PERIODS if added_periods is None else added_periods
    data_root = Path(data_root) if data_root is not None else Paths.from_env().data_root
    out: list[GoldenResult] = []
    for site in sites:
        lon, lat = site.era5_point
        first, after_last = _days(*site.period)
        series = read_surface(
            sp_stores(site, data_root),
            lat=lat,
            lon=lon,
            variables=["surface_pressure"],
            start=first,
            end=after_last,
            data_root=data_root,
        )
        sp = np.asarray(series.values["surface_pressure"])
        for variant in LEVEL_VARIANT_GRID + LEVEL_VARIANTS_ADDED:
            if (
                variant.target == "site_table"
                and site.site_table_level_hpa == site.table4_level_hpa
            ):
                continue
            days = {
                "full": site.period,
                "code": site.code_period,
                "download": added.get(site.site),
            }[variant.period]
            if days is None:
                continue  # no comparison period, or no different download period
            start, end = _days(*days)
            sel = (series.times >= start) & (series.times < end)
            target = (
                site.table4_level_hpa if variant.target == "table4" else site.site_table_level_hpa
            )
            out.append(
                GoldenResult(
                    site=site.site,
                    variant=variant.name,
                    status=variant.status,
                    settings={
                        "site_coords": {"lon": site.lon, "lat": site.lat},
                        "era5_point": {"lon": lon, "lat": lat},
                        "days": list(days),
                        "hours": "every UTC hour",
                        "variable": "surface_pressure",
                        "statistic": "time mean of surface pressure (hPa), then the closest "
                        "of their levels",
                        "their_levels_hpa": [float(p) for p in THEIR_LEVELS_HPA],
                        "tie_rule": "levels scanned from 1000 hPa up; the first of equally "
                        "close levels is kept (the higher pressure)",
                        "their_code": {
                            "file": "calc_model_seeing_values.py",
                            "commit": THEIR_CODE_COMMIT,
                            "run": False,
                        },
                        "variant": asdict(variant),
                    },
                    inputs=[r.as_dict() for r in series.inputs],
                    statistics=_level_statistics(sp[sel]),
                    target={"level_hpa": float(target)},
                    tolerance=dict(LEVEL_TOLERANCE, on=list(LEVEL_TOLERANCE["on"])),
                    note=(
                        "Target: Table 4 of the paper (seeing model, ERA5)."
                        if variant.target == "table4"
                        else "Target: their code's site table (ls_pr_level_seeing)."
                    )
                    + (
                        " Added after the fact (D101 item 6)."
                        if variant in LEVEL_VARIANTS_ADDED
                        else ""
                    ),
                )
            )
    return out


__all__ = [
    "CERRO_TOLOLO",
    "CHILE_HOURS",
    "LA_SILLA",
    "LEVEL_SITES",
    "LEVEL_TOLERANCE",
    "LEVEL_VARIANTS_ADDED",
    "LEVEL_VARIANT_GRID",
    "MAUNA_KEA",
    "PAPER",
    "PARANAL",
    "SAN_PEDRO_MARTIR",
    "SITES",
    "SP_GROUP",
    "THEIR_LEVELS_HPA",
    "TOLERANCE",
    "VARIANT_GRID",
    "ClimxaCode",
    "LevelPick",
    "LevelSite",
    "LevelVariant",
    "SiteSetup",
    "TheirCode",
    "Variant",
    "climxa_their_code",
    "default_their_code_dir",
    "level_results",
    "month_list",
    "our_seeing",
    "paper_results",
    "pick_level",
    "site_results",
    "site_stores",
]
