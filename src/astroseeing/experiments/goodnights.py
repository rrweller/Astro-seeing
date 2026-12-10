"""Good Nights, clear Nights and nightly median seeing for a threshold set
(spec #128 item 6, ticket #133, D59 item 3, D69 item 9, RESEARCH §5, D118).

RESEARCH §5's placeholder rule; **no threshold here is a chosen one**:

* an hour is **good** when it lies in dark time, C ≤ c₀ and seeing ≤ ε₀;
* a Night is **good** when it has at least 2 h of dark time and at least N₀ good hours;
* a Night is **clear** by the same rule without the seeing condition.

Dark time comes from the solar module: a Night's dark minutes are counted at 1-minute
resolution (``solar.darkness.dark_minutes``), and an hour lies in dark time when its
hh:00 does (the Sun more than 18° below the horizon), the calibration's own hours
(``calibration.matching.dark_hours``, D58 item 6).

Seeing is computed from J (500 nm, zenith, our product's 0.98; ``physics.optics``), never
read in. Nightly and yearly medians are taken in J and converted, as the calibration
takes them (D58 item 6).

Without a cloud series (a store with no cloud fraction: Tibet, Timau, Chile 2006–07)
the cloud condition is left out, there are no clear Nights, and the result is labelled
**"dark and good seeing"**, never "good nights".

A Night is one of:

* ``scored``: at least 2 h of dark time and a value for every dark hour;
* ``short_dark``: under 2 h of dark time; neither good nor clear, whatever its values;
* ``incomplete``: a dark hour has no J (or no C, when cloud is used): not stored, or not
  finite. Left out of the good and clear counts and counted, never guessed.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from astroseeing.calibration.matching import SitePosition, dark_hours
from astroseeing.experiments.thinning import CloudSeries, JSeries
from astroseeing.physics.optics import seeing_arcsec
from astroseeing.solar.darkness import dark_minutes
from astroseeing.solar.sun import SunTable, load_ephemeris

log = logging.getLogger(__name__)

#: RESEARCH §5: a Night needs at least 2 h of dark time.
MIN_DARK_MINUTES = 120
LABEL_GOOD = "good nights"
LABEL_NO_CLOUD = "dark and good seeing"
NightStatus = Literal["scored", "short_dark", "incomplete"]


@dataclass(frozen=True)
class ThresholdSet:
    """One trial (ε₀ arcsec, c₀ fraction, N₀ hours); a setting, never a chosen threshold."""

    seeing_arcsec: float
    cloud: float
    good_hours: int

    def __post_init__(self) -> None:
        if not self.seeing_arcsec > 0:
            raise ValueError(f"ε₀ must be > 0 arcsec, got {self.seeing_arcsec}")
        if not 0 <= self.cloud <= 1:
            raise ValueError(f"c₀ must be within 0–1, got {self.cloud}")
        if self.good_hours < 1:
            raise ValueError(f"N₀ must be at least 1 hour, got {self.good_hours}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "seeing_arcsec": self.seeing_arcsec,
            "cloud": self.cloud,
            "good_hours": self.good_hours,
        }


#: D59 item 3's candidate grid: ε₀ 0.6, 0.8, 1.0, 1.2″ × c₀ 0.1, 0.2 × N₀ 2, 4.
D59_THRESHOLD_SETS: tuple[ThresholdSet, ...] = tuple(
    ThresholdSet(e, c, n) for e in (0.6, 0.8, 1.0, 1.2) for c in (0.1, 0.2) for n in (2, 4)
)


@dataclass(frozen=True)
class NightOutcome:
    """One Night: its dark time, status, and per threshold set its counts and verdicts.

    ``clear`` and ``clear_hours`` are None without a cloud series. ``median_seeing`` is
    the median over the dark hours, taken in J (None for an incomplete Night or one with
    no dark hour).
    """

    evening: dt.date
    dark_minutes: int
    dark_hours: int
    missing_dark_hours: int
    status: NightStatus
    median_j: float | None
    good_hours: dict[ThresholdSet, int]
    good: dict[ThresholdSet, bool]
    clear_hours: dict[ThresholdSet, int] | None
    clear: dict[ThresholdSet, bool] | None

    @property
    def median_seeing(self) -> float | None:
        return None if self.median_j is None else float(seeing_arcsec(self.median_j))


@dataclass(frozen=True)
class YearCount:
    """One site, year and threshold set. ``nights`` = scored + short_dark + incomplete."""

    nights: int
    scored: int
    short_dark: int
    incomplete: int
    good: int
    clear: int | None
    median_seeing: float | None  # median of the nightly medians, in J


@dataclass(frozen=True)
class GoodNightCounts:
    site: SitePosition
    label: str
    threshold_sets: tuple[ThresholdSet, ...]
    nights: tuple[NightOutcome, ...]

    def by_year(self) -> dict[int, dict[ThresholdSet, YearCount]]:
        """Per year of the evening date, per threshold set."""
        out: dict[int, dict[ThresholdSet, YearCount]] = {}
        for year in sorted({n.evening.year for n in self.nights}):
            ns = [n for n in self.nights if n.evening.year == year]
            medians = [n.median_j for n in ns if n.median_j is not None]
            median = float(seeing_arcsec(np.median(medians))) if medians else None
            status = {
                s: sum(n.status == s for n in ns) for s in ("scored", "short_dark", "incomplete")
            }
            out[year] = {
                ts: YearCount(
                    nights=len(ns),
                    scored=status["scored"],
                    short_dark=status["short_dark"],
                    incomplete=status["incomplete"],
                    good=sum(n.good[ts] for n in ns),
                    clear=None
                    if self.label == LABEL_NO_CLOUD
                    else sum(bool(n.clear and n.clear[ts]) for n in ns),
                    median_seeing=median,
                )
                for ts in self.threshold_sets
            }
        return out


def count_good_nights(
    site: SitePosition,
    j: JSeries,
    cloud: CloudSeries | None,
    nights: Sequence[dt.date],
    *,
    threshold_sets: Sequence[ThresholdSet] = D59_THRESHOLD_SETS,
    sun: SunTable | None = None,
) -> GoodNightCounts:
    """Count good and clear Nights at ``site`` from hourly J (total, above the observer)
    and, if given, hourly C above the site's height. ``sun`` must cover the Nights; when
    None, one is built from the project's ephemeris."""
    if not isinstance(j, JSeries):
        raise TypeError(f"j must be a JSeries (J in m^(1/3)), got {type(j).__name__}")
    if cloud is not None and not isinstance(cloud, CloudSeries):
        raise TypeError(f"cloud must be a CloudSeries or None, got {type(cloud).__name__}")
    for name, s in (("j", j), ("cloud", cloud)):
        if s is not None and s.values.ndim != 1:
            raise ValueError(f"{name} must be one value per hour at the site")
    sets = tuple(threshold_sets)
    if sun is None and nights:
        sun = _sun_for(nights)
    j_at = dict(zip(j.times.astype(np.int64).tolist(), j.values.tolist(), strict=True))
    c_at = (
        None
        if cloud is None
        else dict(zip(cloud.times.astype(np.int64).tolist(), cloud.values.tolist(), strict=True))
    )
    minutes = dark_minutes(
        np.array([site.lat_deg]), np.array([site.lon_deg]), np.array(nights, "datetime64[D]"), sun
    )[0]
    outcomes = tuple(
        _night(site, ev, int(m), j_at, c_at, sets, sun)
        for ev, m in zip(nights, minutes.tolist(), strict=True)
    )
    result = GoodNightCounts(
        site=site,
        label=LABEL_NO_CLOUD if cloud is None else LABEL_GOOD,
        threshold_sets=sets,
        nights=outcomes,
    )
    for status in ("short_dark", "incomplete"):
        n = sum(o.status == status for o in outcomes)
        if n:
            log.info("%s: %d of %d Nights %s", site.name, n, len(outcomes), status)
    return result


def _night(
    site: SitePosition,
    evening: dt.date,
    minutes: int,
    j_at: dict[int, float],
    c_at: dict[int, float] | None,
    sets: tuple[ThresholdSet, ...],
    sun: SunTable,
) -> NightOutcome:
    keys = [int(h.timestamp()) for h in dark_hours(site, evening, sun)]
    js = np.array([j_at.get(k, np.nan) for k in keys], np.float64)
    cs = None if c_at is None else np.array([c_at.get(k, np.nan) for k in keys], np.float64)
    have = np.isfinite(js) & (np.ones_like(js, bool) if cs is None else np.isfinite(cs))
    missing = int((~have).sum())
    if minutes < MIN_DARK_MINUTES:
        status: NightStatus = "short_dark"
    elif missing:
        status = "incomplete"
    else:
        status = "scored"
    median_j = float(np.median(js)) if keys and not missing else None

    seeing = seeing_arcsec(np.where(have, js, np.inf))
    counts_good, counts_clear = {}, {}
    for ts in sets:
        cloud_ok = have if cs is None else have & (np.where(have, cs, np.inf) <= ts.cloud)
        counts_good[ts] = int((cloud_ok & (seeing <= ts.seeing_arcsec)).sum())
        counts_clear[ts] = int(cloud_ok.sum())
    scored = status == "scored"
    return NightOutcome(
        evening=evening,
        dark_minutes=minutes,
        dark_hours=len(keys),
        missing_dark_hours=missing,
        status=status,
        median_j=median_j,
        good_hours=counts_good,
        good={ts: scored and counts_good[ts] >= ts.good_hours for ts in sets},
        clear_hours=None if cs is None else counts_clear,
        clear=None
        if cs is None
        else {ts: scored and counts_clear[ts] >= ts.good_hours for ts in sets},
    )


def _sun_for(nights: Sequence[dt.date]) -> SunTable:
    eph, ts = load_ephemeris()
    first, last = min(nights), max(nights)
    start = dt.datetime(first.year, first.month, first.day, tzinfo=dt.UTC)
    end = dt.datetime(last.year, last.month, last.day, tzinfo=dt.UTC) + dt.timedelta(days=2)
    return SunTable.build(start, end, eph, ts)
