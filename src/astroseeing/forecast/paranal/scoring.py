"""The statistics of the Paranal check (D54 item 7): ``score``.

For each forecast family × Cₙ² model × scored series, over the Nights given:

- **hourly:** every matched hour of the scored Nights, forecast against ESO's hour value;
- **nightly-median:** each scored Night's forecast median against its ESO median, both
  over that Night's matched hours and both taken in J (``matching``).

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
    SCORED_SERIES,
    UNMATCHED_REASONS,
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
    Night has a baseline (a scored Night right before it); ``rmse_where_persistence`` is
    the forecast's own RMSE over those same pairs, so the two can be compared.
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
    nights: int  # Nights given to be scored (baseline-only Nights are not among them)
    scored_nights: int
    unscored_nights: int  # fewer matched hours than a scored Night needs
    counted_hours: int  # over all Nights given
    hours_with_eso: int  # counted hours with an ESO hour value
    matched_hours: int  # in scored Nights: the hourly n
    matched_hours_unscored: int  # matched hours of unscored Nights: not scored
    unmatched_reasons: Mapping[str, int]  # counted hours not matched, by reason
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
    order. Also what the lead-time table computes per bin (D54 item 4). Every value must
    be a finite number: a pair that is not one is refused, never counted in ``n`` or
    skipped."""
    f, e = np.asarray(forecast, np.float64), np.asarray(eso, np.float64)
    if f.shape != e.shape or f.ndim != 1:
        raise ValueError(f"forecast and ESO values must come in pairs, got {f.shape}, {e.shape}")
    if not (np.isfinite(f).all() and np.isfinite(e).all()):
        bad = int((~(np.isfinite(f) & np.isfinite(e))).sum())
        raise ValueError(f"forecast and ESO values must be finite numbers; {bad} of the "
                         f"{f.size} pairs are not")  # fmt: skip
    plain = _plain(f, e)
    return PairStatistics(
        n=int(f.size),
        bias=_none_if_nan(plain.bias),
        rmse=_none_if_nan(plain.rmse),
        pearson_r=_none_if_nan(plain.pearson_r),
        spearman_rho=_none_if_nan(plain.spearman_rho),
    )


_Group = tuple[str, str]  # forecast family, Cₙ² model: what a set of Nights is scored for


def score(
    matched_nights: Iterable[MatchedNight],
    *,
    baseline_nights: Iterable[MatchedNight] = (),
    min_nights_for_intervals: int = MIN_NIGHTS_FOR_INTERVALS,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> Stats:
    """The statistics of every family × Cₙ² model × scored series over ``matched_nights``.

    The caller chooses the Nights (the last 30 scored, the last 4 weeks, all). The
    persistence baseline of a Night is the ESO median of the calendar Night before it,
    in the same family, Cₙ² model and series, when that Night is scored in the series.
    It is looked up among ``matched_nights`` and ``baseline_nights``: earlier Nights
    given only for that, which are not scored or counted here. Without them the first
    Night of any window has no baseline.
    """
    if min_nights_for_intervals < 1:
        raise ValueError("intervals need at least one scored Night, got "
                         f"min_nights_for_intervals={min_nights_for_intervals}")  # fmt: skip
    if resamples < 1:
        raise ValueError(f"the bootstrap needs at least one resample, got resamples={resamples}")
    groups = _by_group(matched_nights, {})
    # ``given`` adds the baseline-only Nights; a Night in both sets is refused as well.
    given = _by_group(baseline_nights, {g: dict(by_night) for g, by_night in groups.items()})
    bootstrap = _Bootstrap(min_nights_for_intervals, resamples, seed)
    series = tuple(
        _series_stats(
            group,
            name,
            {d: night[name] for d, night in by_night.items()},
            {d: night[name].eso_median for d, night in given[group].items() if night[name].scored},
            bootstrap,
        )
        for group, by_night in sorted(groups.items())
        for name in SCORED_SERIES
    )
    return Stats(series, min_nights_for_intervals, INTERVAL_LEVEL, resamples, seed)


def _by_group(
    nights: Iterable[MatchedNight], groups: dict[_Group, dict[dt.date, MatchedNight]]
) -> dict[_Group, dict[dt.date, MatchedNight]]:
    """``nights`` added to ``groups``: per family and Cₙ² model, each Night by the date
    of its evening. A Night already there is refused."""
    for night in nights:
        by_night = groups.setdefault((night.family, night.cn2_model), {})
        if night.night in by_night:
            raise ValueError(f"the Night of {night.night} is given twice for "
                             f"{night.family}, {night.cn2_model}")  # fmt: skip
        by_night[night.night] = night
    return groups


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
        if scored_nights < self.min_nights:
            return None
        rng = np.random.default_rng(self.seed)
        return rng.integers(0, scored_nights, (self.resamples, scored_nights))


@dataclass(frozen=True, eq=False)
class _Night:
    """A scored Night's pairs: hourly values, medians, and the persistence baseline (the
    ESO median of the scored Night right before it; None when there is none)."""

    forecast: np.ndarray
    eso: np.ndarray
    forecast_median: float
    eso_median: float
    baseline: float | None


def _series_stats(
    group: _Group,
    name: str,
    by_night: Mapping[dt.date, SeriesNight],
    eso_medians: Mapping[dt.date, float],
    bootstrap: _Bootstrap,
) -> SeriesStats:
    """One series' statistics. ``by_night`` holds the Nights to score; ``eso_medians``
    the ESO median of every Night given that is scored in this series, baseline-only
    Nights included."""
    family, cn2_model = group
    nights = list(by_night.values())
    scored = [
        _Night(
            np.array([m.forecast for m in n.matched]),
            np.array([m.eso for m in n.matched]),
            n.forecast_median,
            n.eso_median,
            eso_medians.get(d - _DAY),
        )
        for d, n in sorted(by_night.items())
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
        counted_hours=sum(len(n.matched) + len(n.unmatched) for n in nights),
        hours_with_eso=sum(n.hours_with_eso for n in nights),
        matched_hours=sum(len(n.matched) for n in nights if n.scored),
        matched_hours_unscored=sum(len(n.matched) for n in nights if not n.scored),
        unmatched_reasons=MappingProxyType({r: reasons[r] for r in UNMATCHED_REASONS}),
        intervals=N_TOO_SMALL if draws is None else "bootstrap_by_night",
        hourly=_score_set(_hourly(scored), draws),
        nightly=_score_set(_nightly(scored), draws),
    )


class _Pairs(NamedTuple):
    """One Night's pairs for a ``ScoreSet``, as arrays of one length: forecast, ESO, and
    the persistence baseline for each pair (NaN where the Night has none: an array
    cannot hold None)."""

    forecast: np.ndarray
    eso: np.ndarray
    baseline: np.ndarray


def _hourly(scored: list[_Night]) -> list[_Pairs]:
    return [
        _Pairs(n.forecast, n.eso, np.full(n.eso.size, _nan_if_none(n.baseline))) for n in scored
    ]


def _nightly(scored: list[_Night]) -> list[_Pairs]:
    return [
        _Pairs(
            np.array([n.forecast_median]),
            np.array([n.eso_median]),
            np.array([_nan_if_none(n.baseline)]),
        )
        for n in scored
    ]


class _Plain(NamedTuple):
    """Bias, RMSE, Pearson r and Spearman ρ over some pairs; NaN where undefined."""

    bias: float
    rmse: float
    pearson_r: float
    spearman_rho: float


class _Six(NamedTuple):
    """The statistics of a ``ScoreSet``, under its field names; NaN where undefined."""

    bias: float
    rmse: float
    pearson_r: float
    spearman_rho: float
    persistence_rmse: float
    rmse_where_persistence: float


def _score_set(nights: list[_Pairs], draws: np.ndarray | None) -> ScoreSet:
    """The six statistics over the Nights' pairs and, with ``draws`` (rows of Night
    indices, one row per resample), their intervals."""
    values = _six(nights, range(len(nights)))
    if draws is None:
        intervals = dict.fromkeys(_Six._fields, (None, None, 0))
    else:
        resampled = np.array([_six(nights, row) for row in draws])
        intervals = {
            name: _interval(column) for name, column in zip(_Six._fields, resampled.T, strict=True)
        }
    estimates = {
        name: Estimate(_none_if_nan(value), *intervals[name])
        for name, value in values._asdict().items()
    }
    return ScoreSet(
        n=sum(p.forecast.size for p in nights),
        persistence_n=sum(int((~np.isnan(p.baseline)).sum()) for p in nights),
        **estimates,
    )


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


def _six(nights: list[_Pairs], chosen: Iterable[int]) -> _Six:
    """The statistics over the pairs of the chosen Nights."""
    picked = [nights[i] for i in chosen]
    if not picked:
        return _Six(*(math.nan,) * len(_Six._fields))
    f = np.concatenate([p.forecast for p in picked])
    e = np.concatenate([p.eso for p in picked])
    b = np.concatenate([p.baseline for p in picked])
    has = ~np.isnan(b)
    return _Six(
        *_plain(f, e),
        persistence_rmse=_rmse(b[has] - e[has]),
        rmse_where_persistence=_rmse(f[has] - e[has]),
    )


def _plain(f: np.ndarray, e: np.ndarray) -> _Plain:
    """The plain statistics of finite pairs (ties share their mean rank in ρ)."""
    if f.size == 0:
        return _Plain(math.nan, math.nan, math.nan, math.nan)
    d = f - e
    return _Plain(
        bias=float(d.mean()),
        rmse=_rmse(d),
        pearson_r=_pearson(f, e),
        spearman_rho=_pearson(rankdata(f), rankdata(e)),
    )


def _rmse(d: np.ndarray) -> float:
    return float(np.sqrt(np.mean(d * d))) if d.size else math.nan


def _pearson(x: np.ndarray, y: np.ndarray) -> float:
    if x.size < 2 or np.ptp(x) == 0 or np.ptp(y) == 0:
        return math.nan  # a constant side has no correlation
    dx, dy = x - x.mean(), y - y.mean()
    return float((dx * dy).sum() / math.sqrt((dx * dx).sum() * (dy * dy).sum()))


def _none_if_nan(x: float) -> float | None:
    return None if math.isnan(x) else x


def _nan_if_none(x: float | None) -> float:
    return math.nan if x is None else x
