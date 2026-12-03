"""ESO hour values for one Night (D54 item 5 as amended, D89 item 2): ``hour_values``.

One value per UTC hour and column of an ESO table: the **median** of the samples in
[hh-0:30, hh+0:30), kept with the sample count and the quartiles (the interquartile
range). An hour with fewer than 10 samples has no hour value; it is counted, with its
reason, and logged. Nothing is clipped.

**Seeing is averaged in J** (Riley, 2026-12-03): the median and the quartiles of a
seeing column are taken on the turbulence integral J, with the project's exact 500 nm
zenith conversion (``physics.optics``), and converted back to seeing. This is the
glossary's hour value (``CONTEXT.md``) and the calibration's rule (D58 item 6). It
differs from a median of the seeing values only where two samples are averaged: the two
middle samples of an even count, and the two samples a quartile lies between. A seeing
sample of zero or below has no J: it is dropped, counted (``nonpositive``) and logged.
The other columns (airmass, turbulence altitude, ground fraction) have no J; their
medians and quartiles are taken on the values as ESO wrote them, and none is dropped.

"Row" here always means a row of ESO's answer; a Night has 24 hours.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal, get_args

import numpy as np

from astroseeing.download.eso import EsoRows
from astroseeing.forecast.tonight.rules import counted_basis
from astroseeing.forecast.tonight.shapes import HOURS_PER_NIGHT, SunTrack, check_utc
from astroseeing.physics.optics import j_from_seeing, seeing_arcsec

log = logging.getLogger(__name__)

#: D54 item 5: an hour with fewer samples than this is not scored.
MIN_SAMPLES = 10
#: The unit of a seeing column (``configs/eso.yaml``): its medians are taken in J.
SEEING_UNIT = "arcsec"
_HALF_HOUR = np.timedelta64(30, "m")
_HOUR = dt.timedelta(hours=1)

#: Why an hour has no ESO hour value. ``monitor_off``: ESO's answer has no readable row
#: in the hour's window (a row the ESO reader left out as malformed or for its time
#: cannot be placed in an hour; it is counted for the whole answer); ``too_few_samples``:
#: it has rows, but fewer than ``MIN_SAMPLES`` usable values of this column (down to
#: none, when every value was missing).
EsoReason = Literal["monitor_off", "too_few_samples"]
ESO_REASONS: tuple[str, ...] = get_args(EsoReason)


@dataclass(frozen=True)
class CheckNight:
    """One Night of the Paranal check: the date of its evening, its 24 hh:00 UTC hours
    (from local mean solar noon on), and which of them are counted hours (D54 item 6)."""

    night: dt.date
    hours: tuple[dt.datetime, ...]
    counted: tuple[bool, ...]

    def __post_init__(self) -> None:
        if len(self.hours) != HOURS_PER_NIGHT or len(self.counted) != HOURS_PER_NIGHT:
            raise ValueError(f"a Night has {HOURS_PER_NIGHT} hours, got "
                             f"{len(self.hours)} hours and {len(self.counted)} flags")  # fmt: skip
        for k, t in enumerate(self.hours):
            check_utc("a Night's hour", t)
            if (t.minute, t.second, t.microsecond) != (0, 0, 0):
                raise ValueError(f"a Night's hours must be at hh:00 UTC, got {t.isoformat()}")
            if t != self.hours[0] + k * _HOUR:
                raise ValueError(f"a Night's hours must be consecutive, got {t.isoformat()}")

    @classmethod
    def from_sun(cls, sun: SunTrack) -> CheckNight:
        """The Night of a ``SunTrack`` with D48 item 2's counted hours over the whole
        Night (a finished Night has no past hours to leave out): its dark time or, if
        it has none, the hours with the Sun below -12°, then below the horizon."""
        _, limit = counted_basis(sun)
        return cls(sun.night, sun.hours, tuple(a < limit for a in sun.altitude_deg))

    @property
    def counted_hours(self) -> tuple[dt.datetime, ...]:
        return tuple(t for t, c in zip(self.hours, self.counted, strict=True) if c)


@dataclass(frozen=True)
class EsoHour:
    """One column's hour value at one hour, or why it has none.

    ``median``, ``q1`` and ``q3`` are None unless the window holds enough samples
    (``reason`` then says why); ``n`` is the number of usable samples in the window and
    ``rows`` the number of ESO rows in it, whatever they held.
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
    """One ESO column's hour values over a Night's 24 hours."""

    name: str
    unit: str
    values: tuple[EsoHour, ...]
    missing: int  # empty fields in the whole answer (left out by the ESO reader)
    nonnumeric: int  # fields that are not a finite number (left out by the ESO reader)
    nonpositive: int  # seeing of zero or below in the whole answer: no J, left out here
    samples_outside_night: int  # usable samples in no hour's window: not used

    def at(self, hour: dt.datetime) -> EsoHour:
        for v in self.values:
            if v.hour == hour:
                return v
        raise KeyError(f"{hour.isoformat()} is not an hour of this Night")

    def counts(self) -> dict[str, int]:
        """Usable samples in the Night's windows (``samples``) and how many of them sit
        in hours with too few for an hour value (``samples_not_used``); the values left
        out; and the hours with and without an hour value."""
        return {
            "samples": sum(v.n for v in self.values),
            "samples_not_used": sum(v.n for v in self.values if v.reason is not None),
            "missing": self.missing,
            "nonnumeric": self.nonnumeric,
            "nonpositive": self.nonpositive,
            "samples_outside_night": self.samples_outside_night,
            "hours_with_value": sum(v.reason is None for v in self.values),
            **{r: sum(v.reason == r for v in self.values) for r in ESO_REASONS},
        }


@dataclass(frozen=True)
class EsoHours:
    """An ESO table's hour values for one Night; index by column name."""

    table: str
    check_night: CheckNight
    columns: Mapping[str, ColumnHours]
    min_samples: int  # the rule applied: samples an hour needed for an hour value
    #: The ESO reader's own counts for the whole answer: ``rows``, ``malformed_rows``
    #: and ``bad_times`` (left out by the reader), ``duplicate_times`` and
    #: ``out_of_order_times`` (kept; counted only).
    reader_counts: Mapping[str, int]
    rows_outside_night: int  # rows in no hour's window: not used

    def __getitem__(self, column: str) -> ColumnHours:
        return self.columns[column]

    def counts(self) -> dict[str, Any]:
        """Every count, of the ESO reader's and of this step's, for the record: nothing
        is dropped or left unscored without appearing here."""
        return {
            **self.reader_counts,
            "rows_outside_night": self.rows_outside_night,
            "columns": {name: c.counts() for name, c in self.columns.items()},
        }


def quartiles_in_j(seeing: Sequence[float] | np.ndarray) -> tuple[float, float, float]:
    """Q1, the median and Q3 of seeing values (arcsec, 500 nm, zenith), taken in J.

    The values are converted to J with the exact form of ``physics.optics``, the
    quartiles are numpy's default there (linear interpolation between order statistics,
    so the median of an even count is the mean of its two middle J's), and the results
    are converted back to seeing. Middle values 0.6 and 0.9″ give 0.760″, not 0.750″.
    """
    values = np.asarray(seeing, np.float64)
    if values.ndim != 1 or values.size == 0 or not (np.isfinite(values) & (values >= 0)).all():
        raise ValueError(f"a median in J needs seeing values of zero or above, got {seeing!r}")
    in_j = np.quantile(j_from_seeing(values), [0.25, 0.5, 0.75])
    q1, median, q3 = (float(q) for q in seeing_arcsec(in_j))
    return q1, median, q3


def median_in_j(seeing: Sequence[float] | np.ndarray) -> float:
    """The median of seeing values, taken in J (see ``quartiles_in_j``)."""
    return quartiles_in_j(seeing)[1]


def hour_index(times: np.ndarray, hours: Sequence[dt.datetime]) -> np.ndarray:
    """The hour each sample belongs to: ``k`` when the time lies in
    [hours[k] - 0:30, hours[k] + 0:30), -1 when it lies in no hour's window. ``times``
    is ``datetime64[s]`` (UTC); ``hours`` are consecutive hh:00 UTC hours."""
    first = np.datetime64(hours[0].astimezone(dt.UTC).replace(tzinfo=None), "s") - _HALF_HOUR
    k = np.floor((times - first) / np.timedelta64(1, "h")).astype(np.int64)
    return np.where((k >= 0) & (k < len(hours)), k, -1)


def hour_values(
    eso_rows: EsoRows, night: CheckNight, *, min_samples: int = MIN_SAMPLES
) -> EsoHours:
    """The hour values of every column of ``eso_rows`` (the typed table of
    ``download.eso``) on the 24 hours of ``night``.

    A sample at exactly hh-0:30 belongs to hh, one at exactly hh+0:30 to the next hour.
    Seeing columns are averaged in J and lose their samples of zero or below
    (``quartiles_in_j``); other columns use numpy's default quartiles on the values.
    Besides those, only the values the ESO reader left out (empty, or not a finite
    number) are missing from a window. All are counted, and so is a row outside every
    window of this Night.
    """
    if min_samples < 1:
        raise ValueError(f"an hour value needs at least one sample, got min_samples={min_samples}")
    row_hour = hour_index(eso_rows.times, night.hours)
    rows_per_hour = np.bincount(row_hour[row_hour >= 0], minlength=len(night.hours))
    rows_outside = int((row_hour < 0).sum())
    columns: dict[str, ColumnHours] = {}
    for name, series in eso_rows.series.items():
        in_j = series.unit == SEEING_UNIT
        usable = series.values > 0 if in_j else np.ones(series.values.size, bool)
        k = hour_index(series.times[usable], night.hours)
        samples = series.values[usable]
        values = tuple(
            _hour(hour, samples[k == i], int(rows_per_hour[i]), min_samples, in_j)
            for i, hour in enumerate(night.hours)
        )
        columns[name] = ColumnHours(
            name=name,
            unit=series.unit,
            values=values,
            missing=series.missing,
            nonnumeric=series.nonnumeric,
            nonpositive=int((~usable).sum()),
            samples_outside_night=int((k < 0).sum()),
        )
    _log_what_is_not_used(eso_rows.table, night, columns, rows_per_hour, rows_outside, min_samples)
    reader_counts = {key: n for key, n in eso_rows.counts().items() if key != "columns"}
    return EsoHours(
        table=eso_rows.table,
        check_night=night,
        columns=MappingProxyType(columns),
        min_samples=min_samples,
        reader_counts=MappingProxyType(reader_counts),
        rows_outside_night=rows_outside,
    )


def _hour(
    hour: dt.datetime, samples: np.ndarray, rows: int, min_samples: int, in_j: bool
) -> EsoHour:
    n = int(samples.size)
    if n < min_samples:
        reason: EsoReason = "too_few_samples" if rows else "monitor_off"
        return EsoHour(hour, n, rows, None, None, None, reason)
    if in_j:
        q1, median, q3 = quartiles_in_j(samples)
    else:
        q1, median, q3 = (float(q) for q in np.quantile(samples, [0.25, 0.5, 0.75]))
    return EsoHour(hour, n, rows, median, q1, q3, None)


def _log_what_is_not_used(
    table: str,
    night: CheckNight,
    columns: Mapping[str, ColumnHours],
    rows_per_hour: np.ndarray,
    rows_outside: int,
    min_samples: int,
) -> None:
    """D54 item 5, "counted and logged": every hour without an hour value and every
    sample or row that is not used, one line per kind."""
    few = {
        name: {f"{v.hour:%H:%M}": v.n for v in c.values if v.reason == "too_few_samples"}
        for name, c in columns.items()
    }
    if any(few.values()):
        log.info("%s, Night of %s: hours with fewer than %d samples have no hour value "
                 "(hour: samples): %s", table, night.night, min_samples, few)  # fmt: skip
    off = [night.hours[i] for i in np.flatnonzero(rows_per_hour == 0)]
    if off:
        counted = set(night.counted_hours)
        off_counted = [f"{hour:%H:%M}" for hour in off if hour in counted]
        log.info("%s, Night of %s: no ESO row (monitor off) in %d of the Night's %d hours; "
                 "%d of them are counted hours: %s", table, night.night, len(off),
                 len(night.hours), len(off_counted), off_counted)  # fmt: skip
    nonpositive = {name: c.nonpositive for name, c in columns.items() if c.nonpositive}
    if nonpositive:
        log.warning("%s, Night of %s: seeing values of zero or below have no J and are "
                    "left out (column: values): %s", table, night.night, nonpositive)  # fmt: skip
    if rows_outside:
        log.warning("%s, Night of %s: %d row(s) outside every hour window of the Night, "
                    "not used", table, night.night, rows_outside)  # fmt: skip
