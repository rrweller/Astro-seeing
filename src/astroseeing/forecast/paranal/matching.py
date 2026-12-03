"""Matched hours of one Night (D54 items 1 and 6 as amended, D89): ``match``.

For one forecast family and Cₙ² model, each series is paired hour by hour with the ESO
column it is compared with. Only **matched hours** are kept as pairs: counted hours
where the forecast has a value and ESO has an hour value. Every other counted hour is
listed with its reason; nothing is filled or carried forward.

A Night is scored in a series when it has enough matched hours: 4 for a forecast model
with a value every hour, 2 for one with a value every 3 hours (Riley, 2026-12-03;
``min_matched_hours``). Its forecast and ESO medians are then taken over those same
hours, both in J (``hours.median_in_j``). A Night that is not scored is counted and
logged.
"""

from __future__ import annotations

import datetime as dt
import logging
import math
import numbers
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, get_args

from astroseeing.forecast.paranal.hours import (
    ESO_REASONS,
    SEEING_UNIT,
    CheckNight,
    ColumnHours,
    EsoHours,
    EsoReason,
    median_in_j,
)
from astroseeing.forecast.tonight.shapes import HOURS_PER_NIGHT, RunInfo

log = logging.getLogger(__name__)

#: D54 item 6 as amended (Riley, 2026-12-03; D89 item 7): the matched hours a Night
#: needs to be scored, by the forecast model's step interval in hours
#: (``configs/forecast.yaml`` ``steps.every_h``). Hourly models need 4. A 3-hourly one
#: (IFS) needs 2: from mid-November to the end of January Paranal's dark time holds only
#: two of its hours (03:00 and 06:00 UTC), so 4 could never be met then.
MIN_MATCHED_HOURS_BY_STEP: Mapping[int, int] = MappingProxyType({1: 4, 3: 2})


def min_matched_hours(step_h: int) -> int:
    """The matched hours a Night needs to be scored, for a forecast model with a value
    every ``step_h`` hours. Any interval without a decided minimum is refused: none is
    guessed."""
    if step_h not in MIN_MATCHED_HOURS_BY_STEP or isinstance(step_h, bool):
        raise ValueError(f"no minimum of matched hours is decided for a forecast model with a "
                         f"value every {step_h!r} h; decided: {dict(MIN_MATCHED_HOURS_BY_STEP)} "
                         "(step interval in h: matched hours)")  # fmt: skip
    return MIN_MATCHED_HOURS_BY_STEP[step_h]


@dataclass(frozen=True)
class ComparedSeries:
    """One compared quantity: our series and the ESO column it is set against."""

    name: str
    eso_table: str  # a table of ``configs/eso.yaml``
    eso_column: str  # our name for the column there
    unit: str  # of both sides; the ESO column's unit in ``configs/eso.yaml``
    scored: bool  # False: pairs are carried along, never scored (D54 item 1)

    def __post_init__(self) -> None:
        if self.scored and self.unit != SEEING_UNIT:
            raise ValueError(f"{self.name}: only seeing is scored (its medians are taken in "
                             f"J), not a series in {self.unit!r}")  # fmt: skip


#: D54 item 1. ``free_atmosphere`` is the headline: seeing above the observer + 1 km
#: against MASS. ``total`` is D47's series without a ground layer and
#: ``total_relocated`` the one with O&S's relocation, both against DIMM. H̄ against
#: MASS Turb Altitude and the ground fraction are carried along, not scored.
SERIES: tuple[ComparedSeries, ...] = (
    ComparedSeries("free_atmosphere", "paranal-mass", "free_atmosphere_seeing", "arcsec", True),
    ComparedSeries("total", "paranal-dimm", "seeing", "arcsec", True),
    ComparedSeries("total_relocated", "paranal-dimm", "seeing", "arcsec", True),
    ComparedSeries("hbar", "paranal-mass", "turbulence_altitude", "m", False),
    ComparedSeries("ground_fraction", "paranal-mass", "ground_fraction", "1", False),
)
SCORED_SERIES: tuple[str, ...] = tuple(s.name for s in SERIES if s.scored)
_SERIES_BY_NAME = MappingProxyType({s.name: s for s in SERIES})

#: Why the run gives nothing at all for an hour. ``no_run``: no usable run reaches the
#: hour; ``stale_run``: the family's run was stale at sunset (D54 item 4);
#: ``off_step``: the forecast model has no step at this hour (IFS's in-between hours);
#: ``partial``: the run lacks this step.
RunReason = Literal["no_run", "stale_run", "off_step", "partial"]
RUN_REASONS: tuple[str, ...] = get_args(RunReason)
#: Why the forecast has no value of a series for an hour: the run gives nothing for the
#: hour, or (``no_value``) it has the step but the column gave no value for this series.
ForecastReason = Literal[RunReason, "no_value"]
FORECAST_REASONS: tuple[str, ...] = get_args(ForecastReason)
#: Every reason a counted hour can be unmatched for. When both sides lack a value the
#: hour is counted under the forecast's reason; ``UnmatchedHour`` keeps both.
UnmatchedReason = Literal[ForecastReason, EsoReason]
UNMATCHED_REASONS: tuple[str, ...] = (*FORECAST_REASONS, *ESO_REASONS)

NightStatus = Literal["scored", "too_few_matched_hours", "carried"]


@dataclass(frozen=True)
class ForecastMissing:
    """The run gives nothing for this hour, and why."""

    reason: RunReason

    def __post_init__(self) -> None:
        if self.reason not in RUN_REASONS:
            raise ValueError(f"unknown reason {self.reason!r} for an hour the run gives "
                             f"nothing for; known: {RUN_REASONS}")  # fmt: skip


@dataclass(frozen=True)
class ForecastHours:
    """One forecast family's values, under one Cₙ² model, on a Night's 24 hours, all
    from one run (the primary run, or one run of the lead-time table; D54 item 4).

    ``step_h`` is the forecast model's step interval in hours (``steps.every_h`` of
    ``configs/forecast.yaml``): it sets how many matched hours a Night needs
    (``min_matched_hours``). Each entry of ``values`` is one hour: a mapping from series
    name (``SERIES``) to its value, or a ``ForecastMissing``. A series absent from an
    hour, or ``None`` there, has no value for that hour. Seeing series are in arcsec
    (500 nm, zenith) and cannot be negative; ``hbar`` is in metres above the observer
    and ``ground_fraction`` between 0 and 1.
    """

    check_night: CheckNight
    family: str
    cn2_model: str
    step_h: int
    run: RunInfo | None
    values: tuple[Mapping[str, float | None] | ForecastMissing, ...]

    def __post_init__(self) -> None:
        min_matched_hours(self.step_h)  # refuses an interval without a decided minimum
        if len(self.values) != HOURS_PER_NIGHT:
            raise ValueError(
                f"{self.family}: {len(self.values)} values for {HOURS_PER_NIGHT} hours"
            )
        for hour in self.values:
            if isinstance(hour, ForecastMissing):
                continue
            if self.run is None:
                raise ValueError(f"{self.family} has no run, so it can have no values")
            if unknown := set(hour) - set(_SERIES_BY_NAME):
                raise ValueError(
                    f"unknown series {sorted(unknown)}; known: {sorted(_SERIES_BY_NAME)}"
                )
            for name, x in hour.items():
                if x is not None:
                    _check_value(_SERIES_BY_NAME[name], x)


def _check_value(series: ComparedSeries, x: object) -> None:
    number = isinstance(x, numbers.Real) and not isinstance(x, bool)
    if not (number and math.isfinite(x)):
        raise ValueError(f"{series.name} must be a finite number or None, got {x!r}")
    if series.unit == SEEING_UNIT and x < 0:
        raise ValueError(f"{series.name} is a seeing and cannot be negative, got {x!r}")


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
class UnmatchedHour:
    """A counted hour that is not matched. ``reason`` is the forecast's reason when it
    has one, otherwise ESO's; both sides' reasons are kept."""

    hour: dt.datetime
    reason: UnmatchedReason
    forecast_reason: ForecastReason | None
    eso_reason: EsoReason | None


@dataclass(frozen=True)
class SeriesNight:
    """One series of one Night: its matched hours, its unmatched hours with their
    reasons, and, when the Night is scored, both medians over the same matched hours
    (taken in J)."""

    series: str
    eso_table: str
    eso_column: str
    hours_with_eso: int  # counted hours with an ESO hour value
    matched: tuple[MatchedHour, ...]
    unmatched: tuple[UnmatchedHour, ...]
    status: NightStatus
    forecast_median: float | None  # None unless ``status`` is "scored"
    eso_median: float | None

    @property
    def scored(self) -> bool:
        return self.status == "scored"

    @property
    def matched_hours(self) -> int:
        """The number of matched hours, to set beside the Night's ``min_matched_hours``."""
        return len(self.matched)

    def reason_counts(self) -> dict[str, int]:
        """Unmatched hours per reason (every reason listed, zero included)."""
        return {r: sum(u.reason == r for u in self.unmatched) for r in UNMATCHED_REASONS}


@dataclass(frozen=True)
class MatchedNight:
    """One Night of one family and Cₙ² model; index by series name."""

    night: dt.date
    family: str
    cn2_model: str
    step_h: int  # the forecast model's step interval, as given in ``ForecastHours``
    min_matched_hours: int  # the rule applied: matched hours a series needed to be scored
    run: RunInfo | None
    counted_hours: tuple[dt.datetime, ...]
    series: Mapping[str, SeriesNight]

    def __getitem__(self, series: str) -> SeriesNight:
        return self.series[series]


def match(forecast_hours: ForecastHours, eso_hours: Iterable[EsoHours]) -> MatchedNight:
    """Pair one family's forecast with ESO's hour values over a Night's counted hours.

    ``eso_hours`` holds the hour values of every ESO table the series need (Paranal
    DIMM and MASS), each from ``hour_values`` on the same Night as the forecast. A table
    that is not given is refused: a Night whose fetch failed has no reason of its own
    here, so the caller decides whether to wait for it.
    """
    night = forecast_hours.check_night
    tables: dict[str, EsoHours] = {}
    for e in eso_hours:
        if e.check_night != night:
            raise ValueError(f"{e.table} is for another Night or other counted hours than "
                             f"the forecast ({e.check_night.night} and {night.night})")  # fmt: skip
        if e.table in tables:
            raise ValueError(f"{e.table} given twice")
        tables[e.table] = e
    needed = min_matched_hours(forecast_hours.step_h)
    series = {}
    for s in SERIES:
        if s.eso_table not in tables:
            raise ValueError(f"no hour values of {s.eso_table}, which {s.name} is compared with")
        column = tables[s.eso_table][s.eso_column]
        if column.unit != s.unit:
            raise ValueError(f"{s.eso_table}.{s.eso_column} is in {column.unit!r}, but "
                             f"{s.name} is compared in {s.unit!r}")  # fmt: skip
        series[s.name] = _series_night(s, forecast_hours, column, needed)
    return MatchedNight(
        night=night.night,
        family=forecast_hours.family,
        cn2_model=forecast_hours.cn2_model,
        step_h=forecast_hours.step_h,
        min_matched_hours=needed,
        run=forecast_hours.run,
        counted_hours=night.counted_hours,
        series=MappingProxyType(series),
    )


def _series_night(
    s: ComparedSeries, forecast: ForecastHours, column: ColumnHours, needed: int
) -> SeriesNight:
    night = forecast.check_night
    matched, unmatched, with_eso = [], [], 0
    hours = zip(night.hours, night.counted, forecast.values, column.values, strict=True)
    for hour, counted, values, e in hours:
        if not counted:
            continue
        with_eso += e.reason is None
        value, forecast_reason = _forecast_value(values, s.name)
        if value is not None and e.reason is None:
            matched.append(MatchedHour(hour, value, e.median, e.n, e.q1, e.q3))
        else:
            reason = forecast_reason or e.reason
            unmatched.append(UnmatchedHour(hour, reason, forecast_reason, e.reason))
    status: NightStatus = "carried"
    forecast_median = eso_median = None
    if s.scored:
        status = "scored" if len(matched) >= needed else "too_few_matched_hours"
    if status == "scored":
        forecast_median = median_in_j([m.forecast for m in matched])
        eso_median = median_in_j([m.eso for m in matched])
    elif s.scored:
        log.info("%s %s, Night of %s: %s not scored, %d matched hour(s) of the %d a Night "
                 "needs with a value every %d h; unmatched hours: %s", forecast.family,
                 forecast.cn2_model, night.night, s.name, len(matched), needed,
                 forecast.step_h, dict(Counter(u.reason for u in unmatched)))  # fmt: skip
    return SeriesNight(
        series=s.name,
        eso_table=s.eso_table,
        eso_column=s.eso_column,
        hours_with_eso=with_eso,
        matched=tuple(matched),
        unmatched=tuple(unmatched),
        status=status,
        forecast_median=forecast_median,
        eso_median=eso_median,
    )


def _forecast_value(
    values: Mapping[str, float | None] | ForecastMissing, series: str
) -> tuple[float | None, ForecastReason | None]:
    if isinstance(values, ForecastMissing):
        return None, values.reason
    value = values.get(series)
    return (None, "no_value") if value is None else (float(value), None)
