"""Matched hours of one Night (D54 items 1 and 6): ``match``.

For one forecast family and Cₙ² model, each series is paired hour by hour with the ESO
column it is compared with. Only **matched hours** are kept as pairs: counted hours
where the forecast has a value and ESO has an hour value. Every other counted hour is
listed with its reason; nothing is filled or carried forward. A Night is scored in a
series when it has at least 4 matched hours, and its forecast and ESO medians are then
taken over those same hours, both on the seeing values (D89 item 2). A Night that is
not scored is counted and logged.
"""

from __future__ import annotations

import datetime as dt
import logging
import math
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

import numpy as np

from astroseeing.forecast.paranal.hours import (
    ESO_REASONS,
    CheckNight,
    ColumnHours,
    EsoHours,
    EsoReason,
)
from astroseeing.forecast.tonight.shapes import HOURS_PER_NIGHT, RunInfo

log = logging.getLogger(__name__)

#: D54 item 6: a Night needs at least this many matched hours to be scored.
MIN_MATCHED_HOURS = 4


@dataclass(frozen=True)
class Series:
    """One compared quantity: our series and the ESO column it is set against."""

    name: str
    eso_table: str  # a table of ``configs/eso.yaml``
    eso_column: str  # our name for the column there
    scored: bool  # False: pairs are carried along, never scored (D54 item 1)


#: D54 item 1. ``free_atmosphere`` is the headline: seeing above the observer + 1 km
#: against MASS. ``total`` is D47's series without a ground layer and
#: ``total_relocated`` the one with O&S's relocation, both against DIMM. H̄ against
#: MASS Turb Altitude and the ground fraction are carried along, not scored.
SERIES: tuple[Series, ...] = (
    Series("free_atmosphere", "paranal-mass", "free_atmosphere_seeing", scored=True),
    Series("total", "paranal-dimm", "seeing", scored=True),
    Series("total_relocated", "paranal-dimm", "seeing", scored=True),
    Series("hbar", "paranal-mass", "turbulence_altitude", scored=False),
    Series("ground_fraction", "paranal-mass", "ground_fraction", scored=False),
)
SCORED_SERIES: tuple[str, ...] = tuple(s.name for s in SERIES if s.scored)
_SERIES_NAMES = frozenset(s.name for s in SERIES)

#: Why the forecast has no row for an hour. ``no_run``: no usable run reaches the hour;
#: ``stale_run``: the family's run was stale at sunset (D54 item 4); ``off_step``: the
#: model has no step at this hour (IFS's in-between hours); ``partial``: the run lacks
#: this step.
RowReason = Literal["no_run", "stale_run", "off_step", "partial"]
ROW_REASONS: tuple[str, ...] = ("no_run", "stale_run", "off_step", "partial")
#: Why the forecast has no value of a series for an hour: it has no row, or
#: (``no_value``) the run has the step but the column gave no value for this series.
ForecastReason = Literal["no_run", "stale_run", "off_step", "partial", "no_value"]
FORECAST_REASONS: tuple[str, ...] = (*ROW_REASONS, "no_value")
#: Every reason a counted hour can be unmatched for. When both sides lack a value the
#: hour is counted under the forecast's reason; ``MissingHour`` keeps both.
MissingReason = ForecastReason | EsoReason
MISSING_REASONS: tuple[str, ...] = (*FORECAST_REASONS, *ESO_REASONS)

NightStatus = Literal["scored", "too_few_matched_hours", "carried"]


@dataclass(frozen=True)
class ForecastMissing:
    """The forecast has no row for this hour, and why."""

    reason: RowReason

    def __post_init__(self) -> None:
        if self.reason not in ROW_REASONS:
            raise ValueError(f"unknown reason {self.reason!r} for an hour without a "
                             f"forecast row; known: {ROW_REASONS}")  # fmt: skip


@dataclass(frozen=True)
class ForecastHours:
    """One forecast family's values, under one Cₙ² model, on a Night's 24 rows, all
    from one run (the primary run, or one run of the lead-time table; D54 item 4).

    Each row is a mapping from series name (``SERIES``) to its value, or a
    ``ForecastMissing``. A series absent from a row, or ``None`` there, has no value
    for that hour. Seeing series are in arcsec (500 nm, zenith), ``hbar`` in metres
    above the observer and ``ground_fraction`` between 0 and 1.
    """

    night: CheckNight
    family: str
    cn2_model: str
    run: RunInfo | None
    values: tuple[Mapping[str, float | None] | ForecastMissing, ...]

    def __post_init__(self) -> None:
        if len(self.values) != HOURS_PER_NIGHT:
            raise ValueError(f"{self.family}: {len(self.values)} rows for {HOURS_PER_NIGHT} hours")
        for row in self.values:
            if isinstance(row, ForecastMissing):
                continue
            if self.run is None:
                raise ValueError(f"{self.family} has no run, so it can have no values")
            if unknown := set(row) - _SERIES_NAMES:
                raise ValueError(
                    f"unknown series {sorted(unknown)}; known: {sorted(_SERIES_NAMES)}"
                )
            for name, x in row.items():
                if x is not None and not (isinstance(x, (int, float)) and math.isfinite(x)):
                    raise ValueError(f"{name} must be a finite number or None, got {x!r}")


@dataclass(frozen=True)
class MatchedHour:
    """One matched hour: the forecast value and ESO's hour value, with its sample count
    and quartiles."""

    hour: dt.datetime
    forecast: float
    eso: float
    eso_n: int
    eso_q1: float
    eso_q3: float


@dataclass(frozen=True)
class MissingHour:
    """A counted hour that is not matched. ``reason`` is the forecast's reason when it
    has one, otherwise ESO's; both sides' reasons are kept."""

    hour: dt.datetime
    reason: MissingReason
    forecast_reason: ForecastReason | None
    eso_reason: EsoReason | None


@dataclass(frozen=True)
class SeriesNight:
    """One series of one Night: its matched hours, its missing hours with their reasons,
    and, when the Night is scored, both medians over the same matched hours."""

    series: str
    eso_table: str
    eso_column: str
    hours_with_eso: int  # counted hours with an ESO hour value
    matched: tuple[MatchedHour, ...]
    missing: tuple[MissingHour, ...]
    status: NightStatus
    forecast_median: float | None  # None unless ``status`` is "scored"
    eso_median: float | None

    @property
    def scored(self) -> bool:
        return self.status == "scored"

    def reason_counts(self) -> dict[str, int]:
        """Missing hours per reason (every reason listed, zero included)."""
        return {r: sum(m.reason == r for m in self.missing) for r in MISSING_REASONS}


@dataclass(frozen=True)
class MatchedNight:
    """One Night of one family and Cₙ² model; index by series name."""

    night: dt.date
    family: str
    cn2_model: str
    run: RunInfo | None
    counted_hours: tuple[dt.datetime, ...]
    series: Mapping[str, SeriesNight]

    def __getitem__(self, series: str) -> SeriesNight:
        return self.series[series]


def match(
    forecast_hours: ForecastHours,
    eso_hours: Iterable[EsoHours],
    *,
    min_matched_hours: int = MIN_MATCHED_HOURS,
) -> MatchedNight:
    """Pair one family's forecast with ESO's hour values over a Night's counted hours.

    ``eso_hours`` holds the hour values of every ESO table the series need (Paranal
    DIMM and MASS), each from ``hour_values`` on the same Night as the forecast.
    """
    night = forecast_hours.night
    tables: dict[str, EsoHours] = {}
    for e in eso_hours:
        if e.night != night:
            raise ValueError(f"{e.table} is for another Night or other counted hours "
                             f"than the forecast ({e.night.night} and {night.night})")  # fmt: skip
        if e.table in tables:
            raise ValueError(f"{e.table} given twice")
        tables[e.table] = e
    series = {}
    for s in SERIES:
        if s.eso_table not in tables:
            raise ValueError(f"no hour values of {s.eso_table}, which {s.name} is compared with")
        column = tables[s.eso_table][s.eso_column]
        series[s.name] = _series_night(s, forecast_hours, column, min_matched_hours)
    return MatchedNight(
        night=night.night,
        family=forecast_hours.family,
        cn2_model=forecast_hours.cn2_model,
        run=forecast_hours.run,
        counted_hours=night.counted_hours,
        series=MappingProxyType(series),
    )


def _series_night(
    s: Series, forecast: ForecastHours, column: ColumnHours, min_matched_hours: int
) -> SeriesNight:
    night = forecast.night
    matched, missing, with_eso = [], [], 0
    rows = zip(night.hours, night.counted, forecast.values, column.values, strict=True)
    for hour, counted, row, e in rows:
        if not counted:
            continue
        with_eso += e.reason is None
        value, forecast_reason = _forecast_value(row, s.name)
        if value is not None and e.reason is None:
            matched.append(MatchedHour(hour, value, e.median, e.n, e.q1, e.q3))
        else:
            reason = forecast_reason or e.reason
            missing.append(MissingHour(hour, reason, forecast_reason, e.reason))
    status: NightStatus = "carried"
    forecast_median = eso_median = None
    if s.scored:
        status = "scored" if len(matched) >= min_matched_hours else "too_few_matched_hours"
    if status == "scored":
        forecast_median = float(np.median([m.forecast for m in matched]))
        eso_median = float(np.median([m.eso for m in matched]))
    elif s.scored:
        log.info("%s %s, Night of %s: %s not scored, %d matched hour(s) of the %d a Night "
                 "needs; missing hours: %s", forecast.family, forecast.cn2_model, night.night,
                 s.name, len(matched), min_matched_hours,
                 dict(Counter(m.reason for m in missing)))  # fmt: skip
    return SeriesNight(
        series=s.name,
        eso_table=s.eso_table,
        eso_column=s.eso_column,
        hours_with_eso=with_eso,
        matched=tuple(matched),
        missing=tuple(missing),
        status=status,
        forecast_median=forecast_median,
        eso_median=eso_median,
    )


def _forecast_value(
    row: Mapping[str, float | None] | ForecastMissing, series: str
) -> tuple[float | None, ForecastReason | None]:
    if isinstance(row, ForecastMissing):
        return None, row.reason
    value = row.get(series)
    return (None, "no_value") if value is None else (float(value), None)
