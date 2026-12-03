"""The Paranal check (F1 spec Module 9, D54): hour values from ESO's DIMM and MASS (via
the shared ESO fetcher, ``download.eso``, D65), matched hours, statistics and the weekly
report. No constant is ever fitted or changed.

The scoring is three pure functions with no I/O (ticket #68, D89):

- ``hour_values(eso_rows, night) -> EsoHours``: one ESO table's hour values on a Night's
  24 rows, from the typed table the ESO fetcher returns (``hours``);
- ``match(forecast_hours, eso_hours) -> MatchedNight``: one family and Cₙ² model
  against DIMM and MASS, series by series, over the Night's counted hours, with a
  reason for every hour that is not matched (``matching``);
- ``score(matched_nights) -> Stats``: per family × Cₙ² model × series, hourly and
  nightly-median statistics, with intervals from 20 scored Nights (``scoring``);
  ``pair_statistics`` gives the plain numbers for any pairs (the lead-time table).

``CheckNight`` is the Night they share (``CheckNight.from_sun`` builds it from a
``SunTrack``); ``ForecastHours`` is the forecast side, filled by the caller from one run.
"""

from astroseeing.forecast.paranal.hours import (
    ESO_REASONS,
    MIN_SAMPLES,
    CheckNight,
    ColumnHours,
    EsoHour,
    EsoHours,
    hour_index,
    hour_values,
)
from astroseeing.forecast.paranal.matching import (
    FORECAST_REASONS,
    MIN_MATCHED_HOURS,
    MISSING_REASONS,
    SCORED_SERIES,
    SERIES,
    ForecastHours,
    ForecastMissing,
    MatchedHour,
    MatchedNight,
    MissingHour,
    Series,
    SeriesNight,
    match,
)
from astroseeing.forecast.paranal.scoring import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    INTERVAL_LEVEL,
    MIN_NIGHTS_FOR_INTERVALS,
    N_TOO_SMALL,
    Estimate,
    PairStatistics,
    ScoreSet,
    SeriesStats,
    Stats,
    pair_statistics,
    score,
)

__all__ = [
    "BOOTSTRAP_RESAMPLES",
    "BOOTSTRAP_SEED",
    "ESO_REASONS",
    "FORECAST_REASONS",
    "INTERVAL_LEVEL",
    "MIN_MATCHED_HOURS",
    "MIN_NIGHTS_FOR_INTERVALS",
    "MIN_SAMPLES",
    "MISSING_REASONS",
    "N_TOO_SMALL",
    "SCORED_SERIES",
    "SERIES",
    "CheckNight",
    "ColumnHours",
    "EsoHour",
    "EsoHours",
    "Estimate",
    "ForecastHours",
    "ForecastMissing",
    "MatchedHour",
    "MatchedNight",
    "MissingHour",
    "PairStatistics",
    "ScoreSet",
    "Series",
    "SeriesNight",
    "SeriesStats",
    "Stats",
    "hour_index",
    "hour_values",
    "match",
    "pair_statistics",
    "score",
]
