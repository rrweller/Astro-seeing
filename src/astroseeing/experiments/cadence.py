"""The cadence experiment: hourly against 3-hourly profiles (#140).

D59 item 3 fixed the experiment and D69 item 9 made it precise; D124 records this
ticket's choices. Phase 3's download is three times smaller with 3-hourly profiles;
this measures how much the count of good Nights changes when the hourly stores are
thinned to 3-hourly.

* **Method:** J and C at each site's GLO-30 height from the site model series
  (``calibration.site_model_series``, ``product`` estimator, the default overlap rule),
  hourly; then the same series thinned to 00, 03, …, 21 UTC and filled back by linear
  interpolation in time (``experiments.thinning``). Seeing is computed from the
  filled J, never interpolated. Thinning the site's J is the same as thinning J(h) of
  each cell and then reading and blending: every step after the profile is linear in
  J (and C), so the order does not matter (D124).
* **Sensitivities:** the nearest kept sample instead of linear; the other two offsets
  (01, 04, … and 02, 05, …); the ``nearest-surface`` estimator.
* **Counts:** ``experiments.goodnights`` for D59's 16 threshold sets, both Cₙ² models
  with their published constants (no calibration). A store without cloud fraction
  gives "dark and good seeing", never good Nights.
* **Switch rule (D59 item 3):** recommend 3-hourly to gate 2 if the change in good
  Nights a year is ≤ 5 % and ≤ 3 Nights a year at every site, for every threshold set
  (and both Cₙ² models). Otherwise recommend hourly.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from astroseeing.calibration.matching import SitePosition, dark_hours, sun_table_for_nights
from astroseeing.calibration.site_series import SiteModelSeries, site_model_series
from astroseeing.constants import OS_K
from astroseeing.experiments.goodnights import (
    D59_THRESHOLD_SETS,
    GoodNightCounts,
    NightOutcome,
    count_good_nights,
)
from astroseeing.experiments.thinning import CloudSeries, Fill, JSeries, Thinned, thin
from astroseeing.physics.cloud import DEFAULT_OVERLAP_RULE
from astroseeing.physics.optics import seeing_arcsec
from astroseeing.repro.reader import HourGrid, StoreRef
from astroseeing.solar.sun import SunTable
from astroseeing.terrain.heights import load_terrain_settings

log = logging.getLogger(__name__)

#: The J arrays of a site model series that are thinned (each linear in the profile).
J_FIELDS = (
    "j_above_observer",
    "j_above_observer_0_5km",
    "j_above_observer_1km",
    "relocation_base",
    "unit_relocation",
    "unit_w71",
)


@dataclass(frozen=True)
class ThinnedSiteSeries:
    """A site model series thinned and filled back.

    ``counts`` and ``kinds`` (one label per hour, ``experiments.thinning.COUNT_KEYS``)
    are J above the observer's; ``field_counts`` holds every thinned field's counts
    (``cloud_above_observer`` included), so a NaN that reached one field only is still
    counted.
    """

    series: SiteModelSeries
    counts: dict[str, int]
    kinds: np.ndarray
    field_counts: dict[str, dict[str, int]]


def thin_site_series(
    series: SiteModelSeries, *, offset: int = 0, fill: Fill = "linear"
) -> ThinnedSiteSeries:
    """Every J of ``series`` and its C thinned to 3-hourly (UTC hour ≡ ``offset`` mod 3)
    and filled back by ``fill``; everything else unchanged.

    This is the call the held-out run (#126) uses for "the hourly K applied to 3-hourly
    input": K multiplies J, so thinning before or after K is the same. Seeing is never
    thinned: compute it from the filled J. ``settings["thinned"]`` records the fill.
    """
    fields: dict[str, Thinned] = {}
    for name in J_FIELDS:
        values = getattr(series, name)
        if values is not None:
            fields[name] = thin(JSeries(series.times, values), offset=offset, fill=fill)
    if series.cloud_above_observer is not None:
        fields["cloud_above_observer"] = thin(
            CloudSeries(series.times, series.cloud_above_observer), offset=offset, fill=fill
        )
    j = fields["j_above_observer"]
    changes: dict[str, Any] = {name: t.series.values for name, t in fields.items()}
    changes["settings"] = {**series.settings, "thinned": j.settings}
    return ThinnedSiteSeries(
        series=dataclasses.replace(series, **changes),
        counts=j.counts,
        kinds=j.kinds,
        field_counts={name: t.counts for name, t in fields.items()},
    )


# --- the Nights a store covers -----------------------------------------------------------

#: Days in a year, for the nights-a-year scaling (D124).
DAYS_PER_YEAR = 365.25


def stored_nights(
    site: SitePosition,
    grid: HourGrid,
    start: dt.datetime,
    end: dt.datetime,
    sun: SunTable,
) -> tuple[list[dt.date], int]:
    """The evenings in [start, end) whose every dark hour the stores hold, and how many
    candidate evenings were dropped because some dark hour is not stored.

    ``grid`` is the stores' hour set (``repro.HourGrid``) over [start, end); an evening
    with no dark hour at all is kept (it is a short-dark Night of its year).
    """
    stored = set(grid.times(int(start.timestamp()), int(end.timestamp())).tolist())
    nights, dropped = [], 0
    day = start.date()
    while day < end.date():
        keys = [int(h.timestamp()) for h in dark_hours(site, day, sun)]
        if all(k in stored for k in keys):
            nights.append(day)
        else:
            dropped += 1
        day += dt.timedelta(days=1)
    if dropped:
        log.info("%s: %d evening(s) dropped: a dark hour is not stored", site.name, dropped)
    return nights, dropped


def nights_a_year(count: int, nights: int) -> float:
    """A count over ``nights`` Nights scaled to a year: count / nights × 365.25.

    Every site's count is scaled this way, so a store holding every 4th day (Timau) or
    a part year (Tibet from March 2017) is comparable with full years (D69 item 9, D124).
    """
    if nights <= 0:
        raise ValueError("no Night to scale from")
    return count / nights * DAYS_PER_YEAR


# --- the comparison and the switch rule --------------------------------------------------

#: D59 item 3's limits on the change in good Nights a year.
LIMIT_PERCENT = 5.0
LIMIT_NIGHTS = 3.0
#: A ratio this close above 1 still meets the rule (float rounding at a limit).
RATIO_TOLERANCE = 1e-12


def _percent(delta: float, base: float) -> float | None:
    if base == 0:
        return 0.0 if delta == 0 else None
    return 100.0 * delta / base


def _median_seeing(nights: tuple[NightOutcome, ...]) -> float | None:
    js = [n.median_j for n in nights if n.median_j is not None]
    return float(seeing_arcsec(np.median(js))) if js else None


def compare_counts(hourly: GoodNightCounts, thinned: GoodNightCounts) -> dict[str, Any]:
    """Hourly against thinned counts over the same Nights, per threshold set.

    Per set: good Nights (counts and per year, :func:`nights_a_year` over every Night
    of the set), their difference in Nights a year and in percent of hourly (``None``
    when hourly has no good Night and the change is not 0), and the clear-night
    fraction (clear Nights / Nights; ``None`` without cloud). Once: the median of the
    nightly median seeing (taken in J), and the paired per-Night differences of the
    nightly median over the Nights scored in both.
    """
    if [n.evening for n in hourly.nights] != [n.evening for n in thinned.nights]:
        raise ValueError("hourly and thinned counts must cover the same Nights")
    if hourly.threshold_sets != thinned.threshold_sets or hourly.has_cloud != thinned.has_cloud:
        raise ValueError("hourly and thinned counts must use the same settings")
    n = len(hourly.nights)
    rows = []
    for ts in hourly.threshold_sets:
        g_h = sum(x.good[ts] for x in hourly.nights)
        g_t = sum(x.good[ts] for x in thinned.nights)
        y_h, y_t = nights_a_year(g_h, n), nights_a_year(g_t, n)
        if hourly.has_cloud:
            c_h = sum(bool(x.clear and x.clear[ts]) for x in hourly.nights) / n
            c_t = sum(bool(x.clear and x.clear[ts]) for x in thinned.nights) / n
            clear = {"clear_fraction_hourly": c_h, "clear_fraction_thinned": c_t,
                     "delta_clear_fraction": c_t - c_h}  # fmt: skip
        else:
            clear = dict.fromkeys(
                ("clear_fraction_hourly", "clear_fraction_thinned", "delta_clear_fraction")
            )
        rows.append(
            {
                "threshold_set": ts.as_dict(),
                "nights": n,
                "good_hourly": g_h,
                "good_thinned": g_t,
                "good_per_year_hourly": y_h,
                "good_per_year_thinned": y_t,
                "delta_per_year": y_t - y_h,
                "delta_percent": _percent(y_t - y_h, y_h),
                **clear,
            }
        )
    paired = [
        float(seeing_arcsec(b.median_j) - seeing_arcsec(a.median_j))
        for a, b in zip(hourly.nights, thinned.nights, strict=True)
        if a.median_j is not None and b.median_j is not None
    ]
    m_h, m_t = _median_seeing(hourly.nights), _median_seeing(thinned.nights)
    return {
        "label": hourly.label,
        "nights": n,
        "threshold_sets": rows,
        "median_seeing": {
            "hourly": m_h,
            "thinned": m_t,
            "delta": None if m_h is None or m_t is None else m_t - m_h,
            "paired_nights": len(paired),
            "median_abs_night_delta": float(np.median(np.abs(paired))) if paired else None,
            "max_abs_night_delta": float(np.max(np.abs(paired))) if paired else None,
        },
    }


def _ratio(hourly: float, delta: float) -> float:
    """How far a change is from its nearer limit: ≤ 1 meets both (∞ when hourly is 0 and
    the change is not)."""
    d = abs(delta)
    if d == 0:
        return 0.0
    limit = LIMIT_PERCENT / 100.0 * hourly
    pct = np.inf if limit == 0 else d / limit
    return float(max(d / LIMIT_NIGHTS, pct))


def switch_rule(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """D59 item 3's rule over every case (site, Cₙ² model, threshold set).

    A case meets it when |Δ good Nights a year| ≤ 3 and ≤ 5 % of hourly (so with no
    hourly good Night only Δ = 0 meets it). 3-hourly is recommended only if every case
    does. ``deciding`` is the case furthest past (or, if all meet it, closest to) its
    nearer limit, by ``ratio`` = max(|Δ| / 3, |Δ| / (5 % × hourly)); ``None`` stands for
    an unbounded ratio. ``worst_nights`` and ``worst_percent`` name the largest |Δ| and
    the largest defined |Δ %|.
    """
    if not rows:
        raise ValueError("no case to judge")
    cases = []
    for r in rows:
        ratio = _ratio(r["good_per_year_hourly"], r["delta_per_year"])
        case = {
            "site": r["site"],
            "cn2_model": r["cn2_model"],
            "threshold_set": r["threshold_set"],
            "good_per_year_hourly": r["good_per_year_hourly"],
            "delta_per_year": r["delta_per_year"],
            "delta_percent": _percent(r["delta_per_year"], r["good_per_year_hourly"]),
            "ratio": ratio if np.isfinite(ratio) else None,
        }
        cases.append((ratio, case))
    failing = sum(ratio > 1.0 + RATIO_TOLERANCE for ratio, _ in cases)
    deciding = max(cases, key=lambda x: x[0])[1]  # max keeps the first of equals
    worst_nights = max(cases, key=lambda x: abs(x[1]["delta_per_year"]))[1]
    defined = [c for _, c in cases if c["delta_percent"] is not None]
    worst_percent = max(defined, key=lambda c: abs(c["delta_percent"])) if defined else None
    return {
        "rule": f"|Δ good Nights a year| <= {LIMIT_PERCENT:g} % and <= {LIMIT_NIGHTS:g} "
        "Nights a year at every site for every threshold set (D59 item 3)",
        "cases": len(cases),
        "failing": failing,
        "met": failing == 0,
        "recommend": "3-hourly" if failing == 0 else "hourly",
        "deciding": deciding,
        "worst_nights": worst_nights,
        "worst_percent": worst_percent,
    }


# --- one site ---------------------------------------------------------------------------

#: Each Cₙ² model's published constant, applied to the site model series' J (which has
#: Osborn–Sarazin's constant set to 1; Tatarskii + HMNSP99 is as printed): no
#: calibration (ticket #140).
PUBLISHED_SCALE = {"osborn_sarazin": OS_K, "tatarskii_hmnsp99": 1.0}


@dataclass(frozen=True)
class Comparison:
    """Hourly against one thinning, both under ``estimator``."""

    label: str
    estimator: str
    offset: int
    fill: Fill

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


#: The headline (D59 item 3) and its three sensitivities (the nearest sample, the other
#: two offsets, the ``nearest-surface`` estimator).
HEADLINE = Comparison("headline", "product", 0, "linear")
COMPARISONS = (
    HEADLINE,
    Comparison("nearest-sample", "product", 0, "nearest"),
    Comparison("offset-1", "product", 1, "linear"),
    Comparison("offset-2", "product", 2, "linear"),
    Comparison("nearest-surface", "nearest-surface", 0, "linear"),
)
EDGE_KINDS = ("nearest_before_first", "nearest_after_last")


@dataclass(frozen=True)
class AreaSpec:
    """One stored area: its pressure-level stores, static store, period and hours."""

    name: str
    pl_stores: tuple[Path, ...]
    static_store: Path
    start: dt.datetime
    end: dt.datetime
    expected: HourGrid

    def settings(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "expected_hours": self.expected.settings(),
            "stores": len(self.pl_stores),
        }


@dataclass(frozen=True)
class CadenceSite:
    """A site: its key in ``configs/sites.yaml``, position and GLO-30 height (m)."""

    key: str
    lat: float
    lon: float
    height_m: float

    @property
    def name(self) -> str:
        return self.key.partition("/")[2] or self.key

    @property
    def position(self) -> SitePosition:
        return SitePosition(self.name, self.lat, self.lon)


def _counts(
    site: SitePosition,
    times: np.ndarray,
    j: np.ndarray,
    cloud: np.ndarray | None,
    nights: Sequence[dt.date],
    sun: SunTable,
) -> GoodNightCounts:
    return count_good_nights(
        site,
        JSeries(times, j),
        None if cloud is None else CloudSeries(times, cloud),
        nights,
        sun=sun,
    )


def run_site(
    site: CadenceSite,
    area: AreaSpec,
    sun: SunTable,
    *,
    cn2_models: Sequence[str] = tuple(PUBLISHED_SCALE),
    comparisons: Sequence[Comparison] = COMPARISONS,
    data_root: Path | None = None,
) -> dict[str, Any]:
    """Every comparison at one site, for each Cₙ² model.

    The site model series is read once per estimator and model (the default overlap
    rule for C), J scaled by the model's published constant; good Nights are counted
    hourly and after each thinning over the Nights whose dark hours the stores hold
    (:func:`stored_nights`). Per comparison it also gives the thinning's counts over
    every stored hour, and how many dark hours of those Nights took the nearest sample
    at the ends of a stored night window (``edge_dark_hours``).
    """
    pos = site.position
    nights, dropped = stored_nights(pos, area.expected, area.start, area.end, sun)
    dark_keys = {int(h.timestamp()) for ev in nights for h in dark_hours(pos, ev, sun)}
    out: dict[str, Any] = {
        "site": site.key,
        "area": area.name,
        "position": {"lat": site.lat, "lon": site.lon, "height_m": site.height_m},
        "nights": len(nights),
        "dropped_nights": dropped,
        "models": {},
    }
    inputs: list[StoreRef] = []
    label = None
    for model in cn2_models:
        scale = PUBLISHED_SCALE[model]
        per_model: dict[str, Any] = {}
        for estimator in dict.fromkeys(c.estimator for c in comparisons):
            sms = site_model_series(
                area.pl_stores,
                static_store=area.static_store,
                lat=site.lat,
                lon=site.lon,
                elevation_m=site.height_m,
                start=area.start,
                end=area.end,
                expected=area.expected,
                cn2_model=model,
                estimator=estimator,
                data_root=data_root,
            )
            inputs += [r for r in sms.inputs if r not in inputs]
            hourly = _counts(
                pos, sms.times, scale * sms.j_above_observer, sms.cloud_above_observer, nights, sun
            )
            label = hourly.label
            dark = np.isin(sms.times.astype(np.int64), list(dark_keys))
            entry: dict[str, Any] = {
                "qc": sms.qc.as_dict(),
                "cells": [c.as_dict() for c in sms.cells],
                "cloud": sms.settings["cloud"],
                "comparisons": {},
            }
            for comp in (c for c in comparisons if c.estimator == estimator):
                th = thin_site_series(sms, offset=comp.offset, fill=comp.fill)
                s = th.series
                thinned = _counts(
                    pos, s.times, scale * s.j_above_observer, s.cloud_above_observer, nights, sun
                )
                entry["comparisons"][comp.label] = {
                    **compare_counts(hourly, thinned),
                    "fill_counts": th.counts,
                    "cloud_fill_counts": th.field_counts.get("cloud_above_observer"),
                    "edge_dark_hours": {k: int((dark & (th.kinds == k)).sum()) for k in EDGE_KINDS},
                    "dark_hours": int(dark.sum()),
                }
            per_model[estimator] = entry
        out["models"][model] = per_model
    out["label"] = label
    out["inputs"] = [r.as_dict() for r in inputs]
    return out


# --- the experiment --------------------------------------------------------------------

#: The words every count from a store without cloud fraction carries (D69 item 9).
LABEL_NOTE = (
    'Sites without cloud fraction (Tibet, Timau) count "dark and good seeing": the cloud '
    "condition is left out, so their numbers are not good nights."
)

#: Each experiment site's area (ticket #140; the keys of ``configs/terrain.yaml``).
SITE_AREAS = {
    "haslebacher2022/paranal": "chile",
    "haslebacher2022/la_silla": "chile",
    "haslebacher2022/cerro_tololo": "chile",
    "tmt2009/cerro_armazones": "chile",
    "tmt2009/cerro_tolar": "chile",
    "tmt2009/cerro_tolonchar": "chile",
    "bi2023/ali": "tibet",
    "bi2023/daocheng": "tibet",
    "bi2023/muztagh_ata": "tibet",
    "bi2023/lenghu": "tibet",
    "priyatikanto2026/timau": "timau",
    "tmt2009/san_pedro_martir": "tmt_spm",
    "tmt2009/mauna_kea_13n": "tmt_mauna_kea",
}


def experiment_sites(settings_path: Path | None = None) -> list[tuple[str, CadenceSite]]:
    """(area, site) for the thirteen sites: positions from ``load_terrain_settings``
    (the observatory's own where given, D121), heights from the committed GLO-30 heights
    file, which must hold each site at that same position (D69 item 8)."""
    settings = load_terrain_settings(settings_path)
    heights = yaml.safe_load(settings.heights_file.read_text())["sites"]
    out = []
    for site in settings.sites:
        if site.key not in SITE_AREAS:
            raise ValueError(f"{site.key}: no area for the cadence experiment")
        entry = heights.get(site.key)
        if entry is None:
            raise ValueError(f"{site.key}: no committed GLO-30 height")
        pos = entry["site_position"]
        if abs(pos["lat"] - site.lat) > 1e-9 or abs(pos["lon"] - site.lon) > 1e-9:
            raise ValueError(f"{site.key}: the heights file was read at another position")
        height = float(entry["metres"])
        out.append((SITE_AREAS[site.key], CadenceSite(site.key, site.lat, site.lon, height)))
    return out


def _years(first: int, last: int) -> tuple[dt.datetime, dt.datetime]:
    return dt.datetime(first, 1, 1, tzinfo=dt.UTC), dt.datetime(last + 1, 1, 1, tzinfo=dt.UTC)


def experiment_areas(data_root: Path) -> dict[str, AreaSpec]:
    """The five stored areas (D59 item 3): Chile 2021–2025 (23–11 UTC, with cloud
    fraction), Tibet 2017-03 to 2020-12 (all hours, none), Timau 2002–2021 (every 4th day,
    all hours, none), San Pedro Mártir and Mauna Kea 2006–07 (their night windows, with)."""
    era5 = Path(data_root) / "era5"

    def pl(region: str, years: range | None = None) -> tuple[Path, ...]:
        stores = sorted((era5 / "pl" / region).glob("*.zarr"))
        if years is not None:
            stores = [p for p in stores if int(p.name[:4]) in years]
        if not stores:
            raise FileNotFoundError(f"no pressure-level stores for {region!r}")
        return tuple(stores)

    def static(region: str) -> Path:
        return era5 / "static" / region / "2023-01-01.zarr"

    utc = dt.UTC
    return {
        "chile": AreaSpec("chile", pl("chile", range(2021, 2026)), static("chile"),
                          *_years(2021, 2025), HourGrid(utc_hours=(23, *range(12)))),
        "tibet": AreaSpec("tibet", pl("tibet"), static("tibet"),
                          dt.datetime(2017, 3, 1, tzinfo=utc), _years(2020, 2020)[1], HourGrid()),
        "timau": AreaSpec("timau", pl("timau@every4d"), static("timau"), *_years(2002, 2021),
                          HourGrid(day_step=4)),
        "tmt_spm": AreaSpec("tmt_spm", pl("tmt_spm"), static("tmt_spm"), *_years(2006, 2007),
                            HourGrid(utc_hours=tuple(range(2, 15)))),
        "tmt_mauna_kea": AreaSpec("tmt_mauna_kea", pl("tmt_mauna_kea"), static("tmt_mauna_kea"),
                                  *_years(2006, 2007), HourGrid(utc_hours=tuple(range(4, 17)))),
    }  # fmt: skip


def experiment_settings() -> dict[str, Any]:
    """The settings every result of this experiment carries (hashed into the report)."""
    return {
        "experiment": "exp_cadence",
        "ticket": 140,
        "comparisons": [c.as_dict() for c in COMPARISONS],
        "headline": HEADLINE.label,
        "cn2_models": {m: {"published_scale": s} for m, s in PUBLISHED_SCALE.items()},
        "threshold_sets": [t.as_dict() for t in D59_THRESHOLD_SETS],
        "overlap": DEFAULT_OVERLAP_RULE,
        "j": "above the observer at the site's GLO-30 height; no ground-layer term",
        "seeing": "500 nm, zenith, 0.98 lambda/r0, from J (never interpolated)",
        "nights_a_year": f"count / Nights x {DAYS_PER_YEAR}",
        "switch_rule": {"limit_percent": LIMIT_PERCENT, "limit_nights": LIMIT_NIGHTS},
        "site_areas": SITE_AREAS,
    }


COMPARISON_BY_LABEL = {c.label: c for c in COMPARISONS}


def comparison_result(site: Mapping[str, Any], cn2_model: str, label: str) -> dict[str, Any]:
    """One comparison's numbers from a :func:`run_site` result, by Cₙ² model and label."""
    estimator = COMPARISON_BY_LABEL[label].estimator
    return site["models"][cn2_model][estimator]["comparisons"][label]


def _cases(sites: Sequence[Mapping[str, Any]], label: str) -> list[dict[str, Any]]:
    return [
        {"site": s["site"], "cn2_model": model, **r}
        for s in sites
        for model in s["models"]
        for r in comparison_result(s, model, label)["threshold_sets"]
    ]


def _worst(rows: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    defined = [r for r in rows if r.get(key) is not None]
    return max(defined, key=lambda r: abs(r[key])) if defined else None


def _judge(sites: Sequence[Mapping[str, Any]], label: str) -> dict[str, Any]:
    labels = {s["site"]: s["label"] for s in sites}
    rows = _cases(sites, label)
    v = switch_rule(rows)
    for k in ("deciding", "worst_nights", "worst_percent"):
        if v[k] is not None:
            v[k]["label"] = labels[v[k]["site"]]
    clear = _worst(rows, "delta_clear_fraction")
    v["worst_clear_fraction"] = None if clear is None else {
        "site": clear["site"], "cn2_model": clear["cn2_model"],
        "threshold_set": clear["threshold_set"],
        "delta_clear_fraction": clear["delta_clear_fraction"],
    }  # fmt: skip
    seeing = [
        {"site": s["site"], "label": s["label"], "cn2_model": model,
         **comparison_result(s, model, label)["median_seeing"]}
        for s in sites
        for model in s["models"]
    ]  # fmt: skip
    v["worst_median_seeing"] = _worst(seeing, "delta")
    return v


def summarise(sites: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The switch rule on the headline (which decides) and on each sensitivity, the
    largest changes in clear-night fraction and median seeing, and per area the dark
    hours filled from the nearest sample at the ends of stored night windows (headline,
    summed over the area's sites, first Cₙ² model: the fill does not depend on it)."""
    edge: dict[str, dict[str, int]] = {}
    for s in sites:
        e = comparison_result(s, next(iter(s["models"])), HEADLINE.label)["edge_dark_hours"]
        tot = edge.setdefault(s["area"], dict.fromkeys(EDGE_KINDS, 0))
        for k in EDGE_KINDS:
            tot[k] += int(e[k])
    return {
        "verdict": _judge(sites, HEADLINE.label),
        "sensitivities": {
            c.label: _judge(sites, c.label) for c in COMPARISONS if c is not HEADLINE
        },
        "edge_dark_hours": edge,
        "labels_note": LABEL_NOTE,
    }


def _tkey(ts: Mapping[str, Any]) -> str:
    return f"e{ts['seeing_arcsec']:g}_c{ts['cloud']:g}_n{ts['good_hours']}"


def golden_results(
    sites: Sequence[Mapping[str, Any]], summary: Mapping[str, Any], settings: Mapping[str, Any]
) -> list:
    """Headline numbers as informational golden results (``repro.golden``): per site,
    Cₙ² model and comparison, good Nights a year hourly and thinned and their difference
    per threshold set, the clear-night fraction (sites with cloud fraction) and the
    median seeing; per comparison (site ``all``), the switch rule's failing cases, its
    deciding case and largest changes. Each carries the site's label."""
    from astroseeing.repro.golden import GoldenResult

    results = []
    all_inputs: list[dict[str, str]] = []
    for s in sites:
        all_inputs += [r for r in s["inputs"] if r not in all_inputs]
        for model, per in s["models"].items():
            for comp in COMPARISONS:
                c = per[comp.estimator]["comparisons"][comp.label]
                stats: dict[str, float | int] = {"nights": int(c["nights"])}
                for r in c["threshold_sets"]:
                    k = _tkey(r["threshold_set"])
                    stats[f"good_per_year_hourly_{k}"] = r["good_per_year_hourly"]
                    stats[f"good_per_year_thinned_{k}"] = r["good_per_year_thinned"]
                    stats[f"delta_per_year_{k}"] = r["delta_per_year"]
                    if r["clear_fraction_hourly"] is not None:
                        stats[f"clear_fraction_hourly_{k}"] = r["clear_fraction_hourly"]
                        stats[f"clear_fraction_thinned_{k}"] = r["clear_fraction_thinned"]
                for k in ("hourly", "thinned"):
                    if c["median_seeing"][k] is not None:
                        stats[f"median_seeing_{k}"] = c["median_seeing"][k]
                results.append(
                    GoldenResult(
                        site=s["site"],
                        variant=f"{model}/{comp.label}",
                        status="informational",
                        settings={**settings, "label": s["label"], "area": s["area"]},
                        inputs=list(s["inputs"]),
                        statistics=stats,
                    )
                )
    for label, v in (("headline", summary["verdict"]), *summary["sensitivities"].items()):
        stats = {"cases": int(v["cases"]), "failing": int(v["failing"]),
                 "worst_abs_delta_per_year": abs(v["worst_nights"]["delta_per_year"]),
                 "deciding_good_per_year_hourly": v["deciding"]["good_per_year_hourly"],
                 "deciding_delta_per_year": v["deciding"]["delta_per_year"]}  # fmt: skip
        if v["worst_percent"] is not None:
            stats["worst_abs_delta_percent"] = abs(v["worst_percent"]["delta_percent"])
        results.append(
            GoldenResult(site="all", variant=f"verdict/{label}", status="informational",
                         settings=dict(settings), inputs=all_inputs, statistics=stats)
        )  # fmt: skip
    return results


def run_experiment(data_root: Path, sun: SunTable | None = None) -> dict[str, Any]:
    """Every site's comparisons and the summary (one process, site after site)."""
    areas = experiment_areas(data_root)
    sites = experiment_sites()
    if sun is None:
        first = min(a.start for a in areas.values()).date()
        last = max(a.end for a in areas.values()).date()
        sun = sun_table_for_nights([first, last])
    results = []
    for area, site in sites:
        log.info("cadence: %s (%s)", site.key, area)
        results.append(run_site(site, areas[area], sun, data_root=data_root))
    return {
        "settings": experiment_settings(),
        "areas": {k: a.settings() for k, a in areas.items()},
        "sites": results,
        "summary": summarise(results),
    }
