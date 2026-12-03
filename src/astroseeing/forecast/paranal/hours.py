"""ESO hour values for one Night (D54 item 5): ``hour_values``.

One value per UTC hour and column of an ESO table: the **median** of the samples in
[hh-0:30, hh+0:30), kept with the sample count and the quartiles (the interquartile
range). An hour with fewer than 10 samples has no hour value; it is counted, with its
reason, and logged. Nothing is clipped and nothing is converted: the median is taken on
the values as ESO wrote them (D54 item 5, "the median needs no conversion").

**Differs from the glossary's "hour value"** (``CONTEXT.md``), which is the
calibration's and is taken in J (D58 item 6). The two agree for an odd number of
samples; for an even number they differ in how the two middle samples are averaged.
D58 says D54's wording leaves this open for the forecast track; it is built here as D54
and ticket #68 word it, and the question is with Riley (D89 item 2).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

import numpy as np

from astroseeing.download.eso import EsoRows
from astroseeing.forecast.tonight.rules import counted_basis
from astroseeing.forecast.tonight.shapes import HOURS_PER_NIGHT, SunTrack, check_utc

log = logging.getLogger(__name__)

#: D54 item 5: an hour with fewer samples than this is not scored.
MIN_SAMPLES = 10
_HALF_HOUR = np.timedelta64(30, "m")
_HOUR = dt.timedelta(hours=1)

#: Why an hour has no ESO hour value. ``monitor_off``: ESO has no row at all in the
#: hour's window; ``too_few_samples``: it has rows, but fewer than ``MIN_SAMPLES``
#: usable values of this column (down to none, when every value was missing).
EsoReason = Literal["monitor_off", "too_few_samples"]
ESO_REASONS: tuple[str, ...] = ("monitor_off", "too_few_samples")


@dataclass(frozen=True)
class CheckNight:
    """One Night of the Paranal check: its evening date, its 24 hh:00 UTC rows (from
    local mean solar noon on), and which rows are counted hours (D54 item 6)."""

    night: dt.date
    hours: tuple[dt.datetime, ...]
    counted: tuple[bool, ...]

    def __post_init__(self) -> None:
        if len(self.hours) != HOURS_PER_NIGHT or len(self.counted) != HOURS_PER_NIGHT:
            raise ValueError(f"a Night has {HOURS_PER_NIGHT} hourly rows, got "
                             f"{len(self.hours)} hours and {len(self.counted)} flags")  # fmt: skip
        for k, t in enumerate(self.hours):
            check_utc("a Night's row", t)
            if (t.minute, t.second, t.microsecond) != (0, 0, 0):
                raise ValueError(f"rows must be at hh:00 UTC, got {t.isoformat()}")
            if t != self.hours[0] + k * _HOUR:
                raise ValueError(f"rows must be consecutive hours, got {t.isoformat()}")

    @classmethod
    def from_sun(cls, sun: SunTrack) -> CheckNight:
        """The Night of a ``SunTrack`` with D48 item 2's counted hours over the whole
        Night (a finished Night has no past hours to leave out): its dark time or, if
        it has none, the rows with the Sun below -12°, then below the horizon."""
        _, limit = counted_basis(sun)
        return cls(sun.night, sun.hours, tuple(a < limit for a in sun.altitude_deg))

    @property
    def counted_hours(self) -> tuple[dt.datetime, ...]:
        return tuple(t for t, c in zip(self.hours, self.counted, strict=True) if c)


@dataclass(frozen=True)
class EsoHour:
    """One column's hour value at one row, or why it has none.

    ``median``, ``q1`` and ``q3`` are None unless the window holds at least
    ``MIN_SAMPLES`` samples (``reason`` then says why); ``n`` is the number of usable
    samples in the window and ``rows`` the number of ESO rows in it, whatever they held.
    """

    hour: dt.datetime
    n: int
    rows: int
    median: float | None
    q1: float | None
    q3: float | None
    reason: EsoReason | None


@dataclass(frozen=True)
class ColumnHours:
    """One ESO column's hour values over a Night's 24 rows."""

    name: str
    unit: str
    values: tuple[EsoHour, ...]
    missing: int  # empty fields in the whole answer (left out by the ESO reader)
    nonnumeric: int  # fields that are not a finite number (left out by the ESO reader)
    samples_outside_night: int  # usable samples in no row's window: not used

    def at(self, hour: dt.datetime) -> EsoHour:
        for v in self.values:
            if v.hour == hour:
                return v
        raise KeyError(f"{hour.isoformat()} is not a row of this Night")

    def counts(self) -> dict[str, int]:
        """Samples used, values left out, and the rows with and without an hour value."""
        return {
            "samples": sum(v.n for v in self.values),
            "missing": self.missing,
            "nonnumeric": self.nonnumeric,
            "samples_outside_night": self.samples_outside_night,
            "hours_with_value": sum(v.reason is None for v in self.values),
            **{r: sum(v.reason == r for v in self.values) for r in ESO_REASONS},
        }


@dataclass(frozen=True)
class EsoHours:
    """An ESO table's hour values for one Night; index by column name."""

    table: str
    night: CheckNight
    columns: Mapping[str, ColumnHours]
    rows: int  # data rows in ESO's answer
    malformed_rows: int  # left out by the ESO reader
    bad_times: int  # left out by the ESO reader
    duplicate_times: int  # kept (counted only)
    out_of_order_times: int  # kept (counted only)
    rows_outside_night: int  # rows in no row's window: not used

    def __getitem__(self, column: str) -> ColumnHours:
        return self.columns[column]

    def counts(self) -> dict[str, Any]:
        """Every count, of the ESO reader's and of this step's, for the record: nothing
        is dropped or left unscored without appearing here."""
        return {
            "rows": self.rows,
            "malformed_rows": self.malformed_rows,
            "bad_times": self.bad_times,
            "duplicate_times": self.duplicate_times,
            "out_of_order_times": self.out_of_order_times,
            "rows_outside_night": self.rows_outside_night,
            "columns": {name: c.counts() for name, c in self.columns.items()},
        }


def hour_index(times: np.ndarray, hours: Sequence[dt.datetime]) -> np.ndarray:
    """The row each sample belongs to: ``k`` when the time lies in
    [hours[k] - 0:30, hours[k] + 0:30), -1 when it lies in no row's window. ``times`` is
    ``datetime64[s]`` (UTC); ``hours`` are consecutive hh:00 UTC rows."""
    first = np.datetime64(hours[0].astimezone(dt.UTC).replace(tzinfo=None), "s") - _HALF_HOUR
    k = np.floor((times - first) / np.timedelta64(1, "h")).astype(np.int64)
    return np.where((k >= 0) & (k < len(hours)), k, -1)


def hour_values(
    eso_rows: EsoRows, night: CheckNight, *, min_samples: int = MIN_SAMPLES
) -> EsoHours:
    """The hour values of every column of ``eso_rows`` (the typed table of
    ``download.eso``) on the 24 rows of ``night``.

    A sample at exactly hh-0:30 belongs to hh, one at exactly hh+0:30 to the next hour.
    The quartiles are numpy's default (linear interpolation between order statistics);
    the median of an even count is the mean of its two middle samples. Only the values
    the ESO reader left out (empty or not a finite number) are missing from a window,
    and they are counted; a row outside every window of this Night is counted too.
    """
    row_hour = hour_index(eso_rows.times, night.hours)
    rows_per_hour = np.bincount(row_hour[row_hour >= 0], minlength=len(night.hours))
    rows_outside = int((row_hour < 0).sum())
    columns: dict[str, ColumnHours] = {}
    for name, series in eso_rows.series.items():
        k = hour_index(series.times, night.hours)
        values = tuple(
            _hour(hour, series.values[k == i], int(rows_per_hour[i]), min_samples)
            for i, hour in enumerate(night.hours)
        )
        columns[name] = ColumnHours(
            name, series.unit, values, series.missing, series.nonnumeric, int((k < 0).sum())
        )
    # D54 item 5: hours with too few samples are counted and logged. Hours with the
    # monitor off (every daytime hour) are counted only.
    few = {
        name: {f"{v.hour:%H:%M}": v.n for v in c.values if v.reason == "too_few_samples"}
        for name, c in columns.items()
    }
    if any(few.values()):
        log.info("%s, Night of %s: hours with fewer than %d samples have no hour value "
                 "(hour: samples): %s", eso_rows.table, night.night, min_samples, few)  # fmt: skip
    if rows_outside:
        log.warning("%s, Night of %s: %d row(s) outside every hour window of the Night, "
                    "not used", eso_rows.table, night.night, rows_outside)  # fmt: skip
    return EsoHours(
        table=eso_rows.table,
        night=night,
        columns=MappingProxyType(columns),
        rows=eso_rows.rows,
        malformed_rows=eso_rows.malformed_rows,
        bad_times=eso_rows.bad_times,
        duplicate_times=eso_rows.duplicate_times,
        out_of_order_times=eso_rows.out_of_order_times,
        rows_outside_night=rows_outside,
    )


def _hour(hour: dt.datetime, samples: np.ndarray, rows: int, min_samples: int) -> EsoHour:
    n = int(samples.size)
    if n < min_samples:
        reason: EsoReason = "too_few_samples" if rows else "monitor_off"
        return EsoHour(hour, n, rows, None, None, None, reason)
    q1, median, q3 = (float(q) for q in np.quantile(samples, [0.25, 0.5, 0.75]))
    return EsoHour(hour, n, rows, median, q1, q3, None)
