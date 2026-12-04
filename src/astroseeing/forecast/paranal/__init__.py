"""The Paranal check (F1 spec Module 9, D54): hour values from ESO's DIMM and MASS (via
the shared ESO fetcher, ``download.eso``, D65), matched hours, statistics and the weekly
report. No constant is ever fitted or changed.

The scoring is three pure functions with no I/O (ticket #68, D89):

- ``hour_values(eso_rows, night) -> EsoHours``: one ESO table's hour values on a Night's
  24 hours, from the typed table the ESO fetcher returns (``hours``);
- ``match(forecast_hours, eso_hours) -> MatchedNight``: one family and Cₙ² model
  against DIMM and MASS, series by series, over the Night's counted hours, with a
  reason for every hour that is not matched (``matching``);
- ``score(matched_nights) -> Stats``: per family × Cₙ² model × series, hourly and
  nightly-median statistics, with intervals from 20 scored Nights (``scoring``);
  ``pair_statistics`` gives the plain numbers for any pairs (the lead-time table).

``CheckNight`` is the Night they share (``CheckNight.from_sun`` builds it from a
``SunTrack``); ``ForecastHours`` is the forecast side, filled by the caller from one run.

Every median of seeing, hourly and nightly, on both sides, is taken in J
(``median_in_j``, ``quartiles_in_j``). A Night needs 4 matched hours from a forecast
model with a value every hour and 2 from one with a value every 3 hours
(``min_matched_hours``). Both are Riley's decisions of 2026-12-03 (D54 as amended, D89).

Around them, the daily step of the forecast tick (ticket #69, D90), in modules that are
imported by name and not re-exported here:

- ``runs``: the forecast side. A family's primary run for a Night (the newest that was
  complete for the Night at Paranal's sunset and under 24 h old; with none, the newest
  under 24 h old with a step on one of the Night's counted hours by then; failing that,
  the newest with any step by then, which may be stale), its value at each hour or the
  reason it has none, and the lead-time bins;
- ``nights``: the night record (ESO's hour values, every stored run, the matched
  table, provenance), kept on the SSD while provisional and written once to ``/data``
  as a Zarr store when final;
- ``check``: ``ParanalCheck``, the tick's step. The ESO fetch at 17:00 UTC and the
  re-fetch 3 days later through the shared fetcher, the retries (a Night is kept open
  for 30 days), provisional → final, and what is behind, for the tick's alert;
- ``panel``: the panel's file in each product set (``f1-paranal-check/1``);
- ``report``: the weekly Markdown report, written once to ``/data``.
"""

from astroseeing.forecast.paranal.hours import (
    ESO_REASONS,
    MIN_SAMPLES,
    SEEING_UNIT,
    CheckNight,
    ColumnHours,
    EsoHour,
    EsoHours,
    hour_index,
    hour_values,
    median_in_j,
    quartiles_in_j,
)
from astroseeing.forecast.paranal.matching import (
    FORECAST_REASONS,
    MIN_MATCHED_HOURS_BY_STEP,
    SCORED_SERIES,
    SERIES,
    UNMATCHED_REASONS,
    ComparedSeries,
    ForecastHours,
    ForecastMissing,
    MatchedHour,
    MatchedNight,
    SeriesNight,
    UnmatchedHour,
    match,
    min_matched_hours,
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
    "MIN_MATCHED_HOURS_BY_STEP",
    "MIN_NIGHTS_FOR_INTERVALS",
    "MIN_SAMPLES",
    "N_TOO_SMALL",
    "SCORED_SERIES",
    "SEEING_UNIT",
    "SERIES",
    "UNMATCHED_REASONS",
    "CheckNight",
    "ColumnHours",
    "ComparedSeries",
    "EsoHour",
    "EsoHours",
    "Estimate",
    "ForecastHours",
    "ForecastMissing",
    "MatchedHour",
    "MatchedNight",
    "PairStatistics",
    "ScoreSet",
    "SeriesNight",
    "SeriesStats",
    "Stats",
    "UnmatchedHour",
    "hour_index",
    "hour_values",
    "match",
    "median_in_j",
    "min_matched_hours",
    "pair_statistics",
    "quartiles_in_j",
    "score",
]
