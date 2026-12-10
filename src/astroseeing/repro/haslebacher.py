"""Haslebacher et al. 2022 (a): their code vs ours on identical ERA5, month by month.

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
from typing import Any, Protocol

import numpy as np

from astroseeing.constants import G0, HASLEBACHER2022
from astroseeing.paths import Paths
from astroseeing.physics.optics import seeing_with_convention
from astroseeing.physics.profile import HASLEBACHER2022_MODEL, compute_profile
from astroseeing.repro.golden import GoldenResult, summary_statistics
from astroseeing.repro.reader import HourGrid, SiteColumns, read_site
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

SITES: tuple[SiteSetup, ...] = (PARANAL, MAUNA_KEA, SAN_PEDRO_MARTIR)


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
    if h != list(range(h[0], h[-1] + 1)) or hours.day_step != 1:
        raise ValueError(f"no label for the hour grid {hours.settings()}")
    return f"mean seeing over the stored UTC hours {h[0]:02d}–{h[-1]:02d} of every day of the month"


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
) -> list[GoldenResult]:
    """Every golden result of this paper's code-vs-code check."""
    theirs = their_code if their_code is not None else climxa_their_code()
    return [r for s in sites for r in site_results(s, data_root=data_root, their_code=theirs)]


__all__ = [
    "MAUNA_KEA",
    "PAPER",
    "PARANAL",
    "SAN_PEDRO_MARTIR",
    "SITES",
    "THEIR_LEVELS_HPA",
    "TOLERANCE",
    "VARIANT_GRID",
    "ClimxaCode",
    "SiteSetup",
    "TheirCode",
    "Variant",
    "climxa_their_code",
    "default_their_code_dir",
    "month_list",
    "our_seeing",
    "paper_results",
    "site_results",
    "site_stores",
]
