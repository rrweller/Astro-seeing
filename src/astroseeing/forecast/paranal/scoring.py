"""The statistics of the Paranal check (D54 item 7): ``score``.

For each forecast family × Cₙ² model × scored series, over the Nights given:

- **hourly:** every matched hour of the scored Nights, forecast against ESO's hour value;
- **nightly-median:** each scored Night's forecast median against its ESO median, both
  over that Night's matched hours.

Each has n, the bias (forecast - ESO), the RMSE, Pearson r, Spearman ρ, and the RMSE of
a persistence baseline: the previous Night's ESO median in the same series, used as
the forecast. From 20 scored Nights on, each number also has a bootstrap-by-night 90 %
interval, drawn with a fixed, recorded seed; below that the statistics say
"n too small for intervals". Nothing here fits or changes a constant (D54 item 7).
"""

from __future__ import annotations

import datetime as dt
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, NamedTuple

import numpy as np
from scipy.stats import rankdata

from astroseeing.forecast.paranal.matching import (
    MISSING_REASONS,
    SCORED_SERIES,
    MatchedNight,
    SeriesNight,
)

#: D54 item 7: intervals are given from this many scored Nights on.
MIN_NIGHTS_FOR_INTERVALS = 20
#: D54 item 7: the bootstrap interval's level (the 5th to the 95th percentile).
INTERVAL_LEVEL = 0.90
#: Resamples of the bootstrap by Night (D89 item 9; D58 item 5 uses the same number).
BOOTSTRAP_RESAMPLES = 1000
#: The bootstrap's seed (D89 item 9): fixed, and recorded in every ``Stats``.
BOOTSTRAP_SEED = 20261116
#: What the statistics say in place of intervals below ``MIN_NIGHTS_FOR_INTERVALS``.
N_TOO_SMALL = "n too small for intervals"

Intervals = Literal["bootstrap_by_night", "n too small for intervals"]
_DAY = dt.timedelta(days=1)


class PairStatistics(NamedTuple):
    """The plain statistics of forecast against ESO over some pairs; ``None`` where one
    is undefined (no pair; fewer than two pairs or a constant side, for r and ρ)."""

    n: int
    bias: float | None  # mean of forecast - ESO
    rmse: float | None
    pearson_r: float | None
    spearman_rho: float | None


@dataclass(frozen=True)
class Estimate:
    """One statistic: its value and, when intervals are given, the bootstrap-by-night
    interval. ``value`` is None where the statistic is undefined; a resample in which it
    is undefined is left out of the interval and counted in ``undefined_resamples``."""

    value: float | None
    low: float | None
    high: float | None
    undefined_resamples: int


@dataclass(frozen=True)
class ScoreSet:
    """The statistics of one kind of pair: hourly, or nightly-median.

    ``persistence_rmse`` is the baseline's RMSE over the ``persistence_n`` pairs whose
    Night has a scored Night right before it; ``rmse_where_persistence`` is the
    forecast's own RMSE over those same pairs, so the two can be compared.
    """

    n: int
    bias: Estimate
    rmse: Estimate
    pearson_r: Estimate
    spearman_rho: Estimate
    persistence_n: int
    persistence_rmse: Estimate
    rmse_where_persistence: Estimate


@dataclass(frozen=True)
class SeriesStats:
    """One family × Cₙ² model × series, with every count of what was not scored."""

    family: str
    cn2_model: str
    series: str
    nights: int  # Nights given
    scored_nights: int
    unscored_nights: int  # fewer matched hours than a scored Night needs
    counted_hours: int  # over all Nights given
    hours_with_eso: int  # counted hours with an ESO hour value
    matched_hours: int  # in scored Nights: the hourly n
    matched_hours_unscored: int  # matched hours of unscored Nights: not scored
    missing_reasons: Mapping[str, int]  # counted hours not matched, by reason
    intervals: Intervals
    hourly: ScoreSet
    nightly: ScoreSet


@dataclass(frozen=True)
class Stats:
    """``score``'s result: one ``SeriesStats`` per family, Cₙ² model and scored series,
    and the settings of the intervals."""

    series: tuple[SeriesStats, ...]
    min_nights_for_intervals: int
    interval_level: float
    resamples: int
    seed: int

    def get(self, family: str, cn2_model: str, series: str) -> SeriesStats:
        for s in self.series:
            if (s.family, s.cn2_model, s.series) == (family, cn2_model, series):
                return s
        raise KeyError((family, cn2_model, series))


def pair_statistics(forecast: Sequence[float], eso: Sequence[float]) -> PairStatistics:
    """n, bias, RMSE, Pearson r and Spearman ρ of forecast against ESO values, paired in
    order. Also what the lead-time table computes per bin (D54 item 4)."""
    f, e = np.asarray(forecast, np.float64), np.asarray(eso, np.float64)
    if f.shape != e.shape or f.ndim != 1:
        raise ValueError(f"forecast and ESO values must come in pairs, got {f.shape}, {e.shape}")
    bias, rmse, r, rho = (None if math.isnan(x) else x for x in _plain(f, e))
    return PairStatistics(int(f.size), bias, rmse, r, rho)


def score(
    matched_nights: Iterable[MatchedNight],
    *,
    min_nights_for_intervals: int = MIN_NIGHTS_FOR_INTERVALS,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> Stats:
    """The statistics of every family × Cₙ² model × scored series over ``matched_nights``.

    The caller chooses the Nights (the last 30 scored, the last 4 weeks, all). The
    previous Night of the persistence baseline is the calendar Night before, in the same
    family, Cₙ² model and series, and it must be among the Nights given and scored.
    """
    groups: dict[tuple[str, str], dict[dt.date, MatchedNight]] = {}
    for night in matched_nights:
        group = groups.setdefault((night.family, night.cn2_model), {})
        if night.night in group:
            raise ValueError(f"the Night of {night.night} is given twice for "
                             f"{night.family}, {night.cn2_model}")  # fmt: skip
        group[night.night] = night
    bootstrap = _Bootstrap(min_nights_for_intervals, resamples, seed)
    series = tuple(
        _series_stats(family, cn2_model, name, {d: by_date[d][name] for d in by_date}, bootstrap)
        for (family, cn2_model), by_date in sorted(groups.items())
        for name in SCORED_SERIES
    )
    return Stats(series, min_nights_for_intervals, INTERVAL_LEVEL, resamples, seed)


class _Bootstrap(NamedTuple):
    """The settings of the bootstrap by Night."""

    min_nights: int
    resamples: int
    seed: int

    def draws(self, scored_nights: int) -> np.ndarray | None:
        """One row of Night indices per resample, each as many scored Nights as there
        are, drawn with replacement; None below ``min_nights`` (no intervals). Every
        series starts from the same seed, so its intervals do not depend on which
        other series are scored with it."""
        if scored_nights < max(self.min_nights, 1):
            return None
        rng = np.random.default_rng(self.seed)
        return rng.integers(0, scored_nights, (self.resamples, scored_nights))


@dataclass(frozen=True, eq=False)
class _Night:
    """A scored Night's pairs: hourly values, medians, and the persistence baseline (the
    ESO median of the scored Night right before it; NaN when there is none)."""

    forecast: np.ndarray
    eso: np.ndarray
    forecast_median: float
    eso_median: float
    baseline: float


def _series_stats(
    family: str,
    cn2_model: str,
    name: str,
    by_date: Mapping[dt.date, SeriesNight],
    bootstrap: _Bootstrap,
) -> SeriesStats:
    nights = list(by_date.values())
    medians = {d: n.eso_median for d, n in by_date.items() if n.scored}
    scored = [
        _Night(
            np.array([m.forecast for m in n.matched]),
            np.array([m.eso for m in n.matched]),
            n.forecast_median,
            n.eso_median,
            medians.get(d - _DAY, math.nan),
        )
        for d, n in sorted(by_date.items())
        if n.scored
    ]
    # A resample takes each drawn Night whole: all its hours, and its baseline.
    draws = bootstrap.draws(len(scored))
    reasons: Counter[str] = Counter()
    for n in nights:
        reasons.update(n.reason_counts())
    return SeriesStats(
        family=family,
        cn2_model=cn2_model,
        series=name,
        nights=len(nights),
        scored_nights=len(scored),
        unscored_nights=len(nights) - len(scored),
        counted_hours=sum(len(n.matched) + len(n.missing) for n in nights),
        hours_with_eso=sum(n.hours_with_eso for n in nights),
        matched_hours=sum(len(n.matched) for n in nights if n.scored),
        matched_hours_unscored=sum(len(n.matched) for n in nights if not n.scored),
        missing_reasons=MappingProxyType({r: reasons[r] for r in MISSING_REASONS}),
        intervals=N_TOO_SMALL if draws is None else "bootstrap_by_night",
        hourly=_score_set(_hourly(scored), draws),
        nightly=_score_set(_nightly(scored), draws),
    )


#: One Night's pairs for a ``ScoreSet``: forecast, ESO, and the persistence baseline for
#: each pair (NaN where the Night has none).
_Pairs = tuple[np.ndarray, np.ndarray, np.ndarray]


def _hourly(scored: list[_Night]) -> list[_Pairs]:
    return [(n.forecast, n.eso, np.full(n.eso.size, n.baseline)) for n in scored]


def _nightly(scored: list[_Night]) -> list[_Pairs]:
    return [
        (np.array([n.forecast_median]), np.array([n.eso_median]), np.array([n.baseline]))
        for n in scored
    ]


def _score_set(nights: list[_Pairs], draws: np.ndarray | None) -> ScoreSet:
    """The six statistics over the Nights' pairs and, with ``draws`` (rows of Night
    indices, one row per resample), their intervals."""
    values = _six(nights, range(len(nights)))
    if draws is None:
        intervals = [(None, None, 0)] * len(values)
    else:
        resampled = np.array([_six(nights, row) for row in draws])
        intervals = [_interval(column) for column in resampled.T]
    estimates = [
        Estimate(None if math.isnan(v) else v, low, high, undefined)
        for v, (low, high, undefined) in zip(values, intervals, strict=True)
    ]
    bias, rmse, r, rho, persistence_rmse, rmse_where_persistence = estimates
    n = sum(f.size for f, _, _ in nights)
    persistence_n = sum(int((~np.isnan(b)).sum()) for _, _, b in nights)
    return ScoreSet(n, bias, rmse, r, rho, persistence_n, persistence_rmse, rmse_where_persistence)


def _interval(resampled: np.ndarray) -> tuple[float | None, float | None, int]:
    """The percentile interval of one statistic over the resamples (low, high), and the
    number of resamples in which it was undefined: those are left out, and counted."""
    defined = resampled[~np.isnan(resampled)]
    undefined = int(resampled.size - defined.size)
    if not defined.size:
        return None, None, undefined
    tail = 100.0 * (1.0 - INTERVAL_LEVEL) / 2.0
    low, high = np.percentile(defined, [tail, 100.0 - tail])
    return float(low), float(high), undefined


def _six(nights: list[_Pairs], chosen: Iterable[int]) -> tuple[float, ...]:
    """Bias, RMSE, r, ρ, the persistence RMSE and the forecast's RMSE on the pairs with
    a baseline, over the pairs of the chosen Nights (NaN where undefined)."""
    picked = [nights[i] for i in chosen]
    if not picked:
        return (math.nan,) * 6
    f, e, b = (np.concatenate(part) for part in zip(*picked, strict=True))
    has = ~np.isnan(b)
    return (*_plain(f, e), _rmse(b[has] - e[has]), _rmse(f[has] - e[has]))


def _plain(f: np.ndarray, e: np.ndarray) -> tuple[float, float, float, float]:
    """Bias, RMSE, Pearson r and Spearman ρ (ties share their mean rank); NaN where
    undefined."""
    if f.size == 0:
        return (math.nan,) * 4
    d = f - e
    return float(d.mean()), _rmse(d), _pearson(f, e), _pearson(rankdata(f), rankdata(e))


def _rmse(d: np.ndarray) -> float:
    return float(np.sqrt(np.mean(d * d))) if d.size else math.nan


def _pearson(x: np.ndarray, y: np.ndarray) -> float:
    if x.size < 2 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return math.nan  # a constant side has no correlation
    dx, dy = x - x.mean(), y - y.mean()
    return float((dx * dy).sum() / math.sqrt((dx * dx).sum() * (dy * dy).sum()))
