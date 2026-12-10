"""Calibration matching: measured samples and a model J series to scored Nights
(ticket #117; D58 item 6, D68, D104; spec #108 Implementation Decisions 2 and 3).

One call, ``build_matched_set``, for one site, one quantity (MASS seeing, or DIMM total
seeing) and one role of the split:

1. **Hours considered.** For each Night (local mean solar noon to the next, named by
   its evening), its 24 hh:00 UTC hours; of those, the ones whose hh:00 is in dark time
   (the Sun more than 18° below the horizon, from ``astroseeing.solar``).
2. **Hour values.** For each hour considered, the median of the measured samples in
   [hh-0:30, hh+0:30), taken in J, with the sample count and quartiles
   (``astroseeing.hourvalues``, the rule the Paranal check shares). Fewer than 10
   samples: no hour value.
3. **Matched hours.** An hour is matched when the model has a finite J at its hh:00
   and the source has an hour value. Every other hour considered gets exactly one
   reason (``REASONS``); both sides' reasons are kept on the hour.
4. **Nights.** A Night is scored with at least 4 matched hours. Its two nightly
   medians are taken over the same matched hours, both in J, then converted to seeing.

A measured sample of 0″ or below has no J: it is left out and counted
(``nonpositive``). A sample the source documents as invalid is left out and counted
under the source's marker. Nothing is clipped, filled or smoothed, and every count is
returned in the result (``MatchedSet.counts``), not only logged.

The split is not read here (ticket #119): the caller passes a role lookup and the role
it wants. Only Nights of that role are returned, and a Night the lookup doesn't know
stops the call before anything is computed.
"""

from __future__ import annotations

import datetime as dt
import itertools
import logging
import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal, get_args

import numpy as np

from astroseeing.constants import LAMBDA_REF, SEEING_COEFF
from astroseeing.download.eso import EsoRows
from astroseeing.hourvalues import (
    HALF_HOUR,
    HOUR_WINDOW,
    MIN_SAMPLES,
    SEEING_UNIT,
    hour_index,
    quartiles_j,
)
from astroseeing.physics.optics import seeing_arcsec
from astroseeing.solar.darkness import ASTRONOMICAL, night_start_unix
from astroseeing.solar.sun import SunTable, load_ephemeris, solar_altitude_deg, to_unix

log = logging.getLogger(__name__)

#: D58 item 6: the matched hours a Night needs to be scored.
MIN_MATCHED_HOURS = 4
HOURS_PER_NIGHT = 24

#: Why the model side has no value for an hour considered. ``not_stored``: the hour's
#: hh:00 is not in the model series (outside the store's UTC window; expected never,
#: and checked on the CT); ``no_model_value``: stored, but its J is not finite.
ModelReason = Literal["not_stored", "no_model_value"]
#: Why the measured side has no hour value. ``no_samples``: the window holds no sample
#: at all (the monitor wasn't observing); ``source_invalid``: it would hold enough but
#: for the samples the source marks invalid; ``too_few_samples``: anything else under 10.
MeasuredReason = Literal["no_samples", "source_invalid", "too_few_samples"]
Reason = Literal[ModelReason, MeasuredReason]
#: One per unscored hour. When both sides lack a value, the hour is counted under the
#: model's reason (the store-window check must never be hidden); both are kept.
REASONS: tuple[str, ...] = (*get_args(ModelReason), *get_args(MeasuredReason))
NightStatus = Literal["scored", "too_few_matched_hours"]

#: Role lookup: (site, Night's evening date) -> role, e.g. "fit" or "held_out". It
#: returns None, or raises ``KeyError``, for a Night it doesn't know.
RoleLookup = Callable[[str, dt.date], str | None]


class UnknownNight(LookupError):
    """The role lookup doesn't know a Night: nothing is computed."""


# --- inputs ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SitePosition:
    """Where a site is, for its Nights and its dark time (degrees, east-positive)."""

    name: str
    lat_deg: float
    lon_deg: float


def _seconds(times: Any, what: str) -> np.ndarray:
    """Times as ``datetime64[s]``. A finer time is floored to its second, which never
    moves it across a window edge (the edges are whole seconds)."""
    t = np.asarray(times)
    if t.ndim != 1 or not np.issubdtype(t.dtype, np.datetime64):
        raise TypeError(f"{what} must be a 1-D datetime64 array (UTC), got {t.dtype} {t.shape}")
    return t.astype("datetime64[s]")


@dataclass(frozen=True)
class MeasuredSamples:
    """One source's samples of one quantity at one site: the measured side's one shape
    (spec #108 item 2), for ESO and TMT alike.

    ``values`` are seeing in arcseconds at 500 nm and zenith, as the source gives them
    (nothing converted, nothing clipped). ``invalid`` holds, per marker the source
    documents (e.g. TMT's ``****``), the times of the samples it marks invalid; they are
    left out and counted. ``drops`` are the source's own counts of values it could not
    place in time at all (e.g. the ESO reader's empty fields), carried into the result.
    """

    site: str
    quantity: str
    source: str
    times: np.ndarray
    values: np.ndarray
    invalid: Mapping[str, np.ndarray] = field(default_factory=dict)
    drops: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        times = _seconds(self.times, "sample times")
        values = np.asarray(self.values, np.float64)
        if values.shape != times.shape:
            raise ValueError(f"{times.size} sample times but values of shape {values.shape}")
        if not np.isfinite(values).all():
            raise ValueError(
                "sample values must be finite numbers: a source's missing or "
                "non-numeric values are counted in drops, not passed"
            )
        invalid = {
            str(m): _seconds(t, f"times of invalid samples ({m})") for m, t in self.invalid.items()
        }
        for key, n in self.drops.items():
            if isinstance(n, bool) or not isinstance(n, int | np.integer) or n < 0:
                raise ValueError(f"drop count {key!r} must be a whole number >= 0, got {n!r}")
        object.__setattr__(self, "times", times)
        object.__setattr__(self, "values", values)
        object.__setattr__(self, "invalid", MappingProxyType(invalid))
        object.__setattr__(
            self, "drops", MappingProxyType({k: int(n) for k, n in self.drops.items()})
        )

    @classmethod
    def from_eso(cls, rows: EsoRows, column: str, *, site: str, quantity: str) -> MeasuredSamples:
        """The samples of one seeing column of an ESO answer (``download.eso``), as the
        reader typed them. The reader's left-out values are the drops; ESO documents no
        invalid marker for these columns."""
        series = rows.series[column]
        if series.unit != SEEING_UNIT:
            raise ValueError(f"{rows.table}.{column} is in {series.unit!r}, not seeing")
        return cls(
            site=site,
            quantity=quantity,
            source=f"eso:{rows.table}.{column}",
            times=series.times,
            values=series.values,
            drops={
                "missing": series.missing,
                "nonnumeric": series.nonnumeric,
                "malformed_rows": rows.malformed_rows,
                "bad_times": rows.bad_times,
            },
        )

    @classmethod
    def combine(cls, parts: Sequence[MeasuredSamples]) -> MeasuredSamples:
        """Several answers of one source (e.g. a month each) as one; counts add up."""
        if not parts:
            raise ValueError("nothing to combine")
        first = parts[0]
        for p in parts:
            if (p.site, p.quantity, p.source) != (first.site, first.quantity, first.source):
                raise ValueError(
                    f"cannot combine {p.site}/{p.quantity}/{p.source} with "
                    f"{first.site}/{first.quantity}/{first.source}"
                )
        spans = sorted(
            (p.times.min(), p.times.max(), i) for i, p in enumerate(parts) if p.times.size
        )
        for (_, end, i), (start, _, j) in itertools.pairwise(spans):
            if start <= end:
                raise ValueError(
                    f"parts {i} and {j} overlap in time ({start} <= {end}): the "
                    "same answer read twice would count its samples twice"
                )
        markers = sorted({m for p in parts for m in p.invalid})
        drops: Counter[str] = Counter()
        for p in parts:
            drops.update(p.drops)
        return cls(
            site=first.site,
            quantity=first.quantity,
            source=first.source,
            times=np.concatenate([p.times for p in parts]),
            values=np.concatenate([p.values for p in parts]),
            invalid={
                m: np.concatenate([p.invalid.get(m, np.empty(0, "datetime64[s]")) for p in parts])
                for m in markers
            },
            drops={k: drops[k] for k in sorted(set().union(*(p.drops for p in parts)))},
        )


@dataclass(frozen=True)
class ModelSeries:
    """The model's J (m^(1/3)) at one site, at the hh:00 UTC hours the store holds.

    J is the integral the quantity is compared with (e.g. above the observer + 1 km for
    ESO's MASS seeing); a non-finite J means the model has no value for that hour.
    """

    site: str
    times: np.ndarray
    j: np.ndarray

    def __post_init__(self) -> None:
        times = _seconds(self.times, "model times")
        j = np.asarray(self.j, np.float64)
        if j.shape != times.shape:
            raise ValueError(f"{times.size} model times but J of shape {j.shape}")
        if (times.astype(np.int64) % 3600).any():
            raise ValueError("model times must be at hh:00 UTC")
        if np.unique(times).size != times.size:
            raise ValueError("model times repeat")
        if (j[np.isfinite(j)] < 0).any():
            raise ValueError("J cannot be negative")
        object.__setattr__(self, "times", times)
        object.__setattr__(self, "j", j)


@dataclass(frozen=True)
class MatchSettings:
    """The rules applied; every field is recorded in the result."""

    min_samples: int = MIN_SAMPLES
    min_matched_hours: int = MIN_MATCHED_HOURS
    dark_limit_deg: float = ASTRONOMICAL

    def __post_init__(self) -> None:
        if self.min_samples < 1 or self.min_matched_hours < 1:
            raise ValueError(f"the minimums must be at least 1: {self}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "min_samples": self.min_samples,
            "min_matched_hours": self.min_matched_hours,
            "dark_limit_deg": self.dark_limit_deg,
            "hour_window": HOUR_WINDOW,
            "medians": "in J, hourly and nightly, on both sides",
            "seeing_from_j": {
                "wavelength_m": LAMBDA_REF,
                "zenith_deg": 0.0,
                "coefficient": SEEING_COEFF,
            },
        }


# --- the result -----------------------------------------------------------------------


@dataclass(frozen=True)
class MatchedHour:
    """A matched hour: the model's J and the measured hour value (its median in J, with
    its sample count and quartiles, also in J; all J in m^(1/3)). The ``*_seeing``
    properties give the same values as seeing (″, 500 nm, zenith)."""

    hour: dt.datetime
    model_j: float
    measured_j: float
    measured_n: int
    measured_q1_j: float
    measured_q3_j: float

    @property
    def model_seeing(self) -> float:
        return float(seeing_arcsec(self.model_j))

    @property
    def measured_seeing(self) -> float:
        return float(seeing_arcsec(self.measured_j))

    @property
    def measured_q1_seeing(self) -> float:
        return float(seeing_arcsec(self.measured_q1_j))

    @property
    def measured_q3_seeing(self) -> float:
        return float(seeing_arcsec(self.measured_q3_j))


@dataclass(frozen=True)
class UnmatchedHour:
    """An hour considered that is not matched: one ``reason`` (the model's if it has
    one, else the measured side's), both sides' reasons, the usable samples in its
    window and the samples the source marked invalid there, per marker."""

    hour: dt.datetime
    reason: Reason
    model_reason: ModelReason | None
    measured_reason: MeasuredReason | None
    measured_n: int
    invalid: Mapping[str, int]


@dataclass(frozen=True)
class MatchedNight:
    """One Night: its dark hours, matched hours, unmatched hours with reasons, sample
    counts, and both nightly medians when scored (in seeing, and in J)."""

    night: dt.date
    role: str
    dark_hours: tuple[dt.datetime, ...]
    hours_with_samples: int  # dark hours with any sample (usable, 0″ or below, or invalid)
    hours_with_value: int  # dark hours with a measured hour value
    matched: tuple[MatchedHour, ...]
    unmatched: tuple[UnmatchedHour, ...]
    status: NightStatus
    model_median_j: float | None
    measured_median_j: float | None
    samples: Mapping[str, Any]  # usable, nonpositive and invalid samples in its dark hours

    @property
    def scored(self) -> bool:
        return self.status == "scored"

    @property
    def model_median(self) -> float | None:
        return None if self.model_median_j is None else float(seeing_arcsec(self.model_median_j))

    @property
    def measured_median(self) -> float | None:
        j = self.measured_median_j
        return None if j is None else float(seeing_arcsec(j))

    def reason_counts(self) -> dict[str, int]:
        """Unmatched hours per reason, every reason listed (zero included)."""
        counts = Counter(u.reason for u in self.unmatched)
        return {r: counts[r] for r in REASONS}

    def counts(self) -> dict[str, Any]:
        return {
            "dark_hours": len(self.dark_hours),
            "hours_with_samples": self.hours_with_samples,
            "hours_with_value": self.hours_with_value,
            "matched_hours": len(self.matched),
            "reasons": self.reason_counts(),
            "too_few_matched_hours": int(self.status == "too_few_matched_hours"),
            "samples": dict(self.samples),
        }


@dataclass(frozen=True)
class MatchedSet:
    """The matched set of one site, quantity and role: hourly pairs, nightly medians,
    every count, and the settings, in a form the fit can use and the CT can store
    (``to_dict``)."""

    site: SitePosition
    quantity: str
    source: str
    role: str
    settings: MatchSettings
    nights: tuple[MatchedNight, ...]
    sample_counts: Mapping[str, Any]

    @property
    def scored_nights(self) -> tuple[MatchedNight, ...]:
        return tuple(n for n in self.nights if n.scored)

    def counts(self) -> dict[str, Any]:
        """Totals over the set: Nights, hours (dark = matched + every reason), samples."""
        reasons: Counter[str] = Counter()
        for n in self.nights:
            reasons.update(n.reason_counts())
        return {
            "nights": {
                "considered": len(self.nights),
                "scored": len(self.scored_nights),
                "too_few_matched_hours": sum(
                    n.status == "too_few_matched_hours" for n in self.nights
                ),
            },
            "hours": {
                "dark": sum(len(n.dark_hours) for n in self.nights),
                "with_samples": sum(n.hours_with_samples for n in self.nights),
                "with_value": sum(n.hours_with_value for n in self.nights),
                "matched": sum(len(n.matched) for n in self.nights),
                "reasons": {r: reasons[r] for r in REASONS},
            },
            "samples": dict(self.sample_counts),
        }

    def matched_hours_table(self) -> dict[str, np.ndarray]:
        """Every matched hour as columns (J in m^(1/3)), scored Night or not: what the
        CT stores, so a later rule can be recomputed without the raw files."""
        rows = [(n.night, h) for n in self.nights for h in n.matched]
        return {
            "night": np.array([np.datetime64(d, "D") for d, _ in rows], "datetime64[D]"),
            "hour": np.array([_t64(h.hour) for _, h in rows], "datetime64[s]"),
            "model_j": np.array([h.model_j for _, h in rows], np.float64),
            "measured_j": np.array([h.measured_j for _, h in rows], np.float64),
            "measured_n": np.array([h.measured_n for _, h in rows], np.int64),
            "measured_q1_j": np.array([h.measured_q1_j for _, h in rows], np.float64),
            "measured_q3_j": np.array([h.measured_q3_j for _, h in rows], np.float64),
        }

    def to_dict(self) -> dict[str, Any]:
        """Everything, JSON-ready: times as ISO strings, missing medians as None."""
        return {
            "site": {
                "name": self.site.name,
                "lat_deg": self.site.lat_deg,
                "lon_deg": self.site.lon_deg,
            },
            "quantity": self.quantity,
            "source": self.source,
            "role": self.role,
            "settings": self.settings.as_dict(),
            "counts": self.counts(),
            "nights": [
                {
                    "night": n.night.isoformat(),
                    "status": n.status,
                    "model_median": n.model_median,
                    "measured_median": n.measured_median,
                    "model_median_j": n.model_median_j,
                    "measured_median_j": n.measured_median_j,
                    **n.counts(),
                    "matched": [
                        {
                            "hour": h.hour.isoformat(),
                            "model_j": h.model_j,
                            "measured_j": h.measured_j,
                            "measured_n": h.measured_n,
                            "measured_q1_j": h.measured_q1_j,
                            "measured_q3_j": h.measured_q3_j,
                        }
                        for h in n.matched
                    ],
                    "unmatched": [
                        {
                            "hour": u.hour.isoformat(),
                            "reason": u.reason,
                            "model_reason": u.model_reason,
                            "measured_reason": u.measured_reason,
                            "measured_n": u.measured_n,
                            "invalid": dict(u.invalid),
                        }
                        for u in n.unmatched
                    ],
                }
                for n in self.nights
            ],
        }


# --- the call -------------------------------------------------------------------------


def night_hours(evening: dt.date, lon_deg: float) -> tuple[dt.datetime, ...]:
    """The 24 hh:00 UTC hours of the Night named by ``evening`` at ``lon_deg``: those
    in [local mean solar noon, the next one)."""
    start = float(night_start_unix(np.array([evening], "datetime64[D]"), np.array([lon_deg]))[0, 0])
    first = math.ceil(start / 3600.0) * 3600
    return tuple(
        dt.datetime.fromtimestamp(first + 3600 * i, dt.UTC) for i in range(HOURS_PER_NIGHT)
    )


def dark_hours(
    site: SitePosition, evening: dt.date, sun: SunTable, limit_deg: float = ASTRONOMICAL
) -> tuple[dt.datetime, ...]:
    """The hours of a Night whose hh:00 is in dark time: the Sun below ``limit_deg``."""
    hours = night_hours(evening, site.lon_deg)
    return tuple(h for h, d in zip(hours, _is_dark(site, hours, sun, limit_deg), strict=True) if d)


def _is_dark(
    site: SitePosition, hours: Sequence[dt.datetime], sun: SunTable, limit_deg: float
) -> np.ndarray:
    gha, dec = sun.at(np.array([float(to_unix(h)) for h in hours]))
    return solar_altitude_deg(site.lat_deg, site.lon_deg, gha, dec) < limit_deg


def build_matched_set(
    samples: MeasuredSamples,
    model: ModelSeries,
    *,
    site: SitePosition,
    nights: Sequence[dt.date],
    roles: RoleLookup,
    role: str,
    sun: SunTable | None = None,
    settings: MatchSettings | None = None,
) -> MatchedSet:
    """Match ``samples`` with ``model`` on the given Nights of role ``role``.

    Every Night is looked up first: one the lookup doesn't know raises
    ``UnknownNight`` and nothing is computed. Nights of another role are left out.
    ``sun`` must cover the Nights (``SunTable``); when None, one is built from the
    project's ephemeris.
    """
    settings = settings or MatchSettings()
    if not (samples.site == model.site == site.name):
        raise ValueError(
            f"samples ({samples.site}), model ({model.site}) and site "
            f"({site.name}) must be the same site"
        )
    if len(set(nights)) != len(nights):
        raise ValueError("a Night is listed twice")
    wanted = sorted(_nights_of_role(site.name, nights, roles, role))
    if wanted and sun is None:
        sun = sun_table_for_nights(wanted)
    prepared = _Prepared.of(samples)
    model_j = dict(zip(model.times.astype(np.int64).tolist(), model.j.tolist(), strict=True))
    matched_nights = tuple(
        _match_night(night, role, site, prepared, model_j, sun, settings) for night in wanted
    )
    used_in_dark = sum(n.samples["usable"] for n in matched_nights)
    sample_counts = {
        "given": int(samples.values.size),
        "usable_in_dark_hours": used_in_dark,
        "usable_elsewhere": int(prepared.usable.size) - used_in_dark,
        "nonpositive": int(prepared.nonpositive.size),
        "invalid": {m: int(t.size) for m, t in prepared.invalid.items()},
        # kept, as the ESO reader keeps them, and counted only
        "duplicate_times": int(samples.times.size - np.unique(samples.times).size),
        "source_drops": dict(samples.drops),
    }
    result = MatchedSet(
        site=site,
        quantity=samples.quantity,
        source=samples.source,
        role=role,
        settings=settings,
        nights=matched_nights,
        sample_counts=MappingProxyType(sample_counts),
    )
    _log(result)
    return result


def _nights_of_role(
    site: str, nights: Sequence[dt.date], roles: RoleLookup, role: str
) -> list[dt.date]:
    found: dict[dt.date, str] = {}
    for night in nights:
        try:
            r = roles(site, night)
        except KeyError:
            r = None
        if r is None:
            raise UnknownNight(
                f"the role lookup doesn't know {site}'s Night of {night}: nothing is matched"
            )
        found[night] = r
    return [n for n, r in found.items() if r == role]


def _t64(t: dt.datetime) -> np.datetime64:
    return np.datetime64(t.astimezone(dt.UTC).replace(tzinfo=None), "s")


def sun_table_for_nights(nights: Sequence[dt.date]) -> SunTable:
    """A ``SunTable`` covering the Nights, from the project's ephemeris."""
    eph, ts = load_ephemeris()
    first, last = min(nights), max(nights)
    start = dt.datetime(first.year, first.month, first.day, tzinfo=dt.UTC)
    end = dt.datetime(last.year, last.month, last.day, tzinfo=dt.UTC) + dt.timedelta(days=2)
    return SunTable.build(start, end, eph, ts)


@dataclass(frozen=True)
class _Prepared:
    """The samples split by use, each sorted by time."""

    usable: np.ndarray  # times of samples > 0
    usable_values: np.ndarray
    nonpositive: np.ndarray  # times of samples <= 0
    invalid: Mapping[str, np.ndarray]

    @classmethod
    def of(cls, s: MeasuredSamples) -> _Prepared:
        positive = s.values > 0
        order = np.argsort(s.times[positive], kind="stable")
        return cls(
            usable=s.times[positive][order],
            usable_values=s.values[positive][order],
            nonpositive=np.sort(s.times[~positive]),
            invalid={m: np.sort(t) for m, t in s.invalid.items()},
        )


def _in_hours(times: np.ndarray, hours: Sequence[dt.datetime]) -> tuple[slice, np.ndarray]:
    """The slice of sorted ``times`` that can fall in the hours' windows, and the hour
    index of each time in it (-1: in none)."""
    lo = _t64(hours[0]) - HALF_HOUR
    hi = _t64(hours[-1]) + HALF_HOUR
    sl = slice(int(np.searchsorted(times, lo, "left")), int(np.searchsorted(times, hi, "left")))
    return sl, hour_index(times[sl], hours)


def _model_reason(model_j: Mapping[int, float], key: int) -> ModelReason | None:
    if key not in model_j:
        return "not_stored"
    if not math.isfinite(model_j[key]):
        return "no_model_value"
    return None


def _measured_reason(
    n: int, n_nonpositive: int, n_invalid: int, min_samples: int
) -> MeasuredReason | None:
    if n >= min_samples:
        return None
    if n + n_nonpositive + n_invalid == 0:
        return "no_samples"
    if n + n_invalid >= min_samples:
        return "source_invalid"
    return "too_few_samples"


def _match_night(
    night: dt.date,
    role: str,
    site: SitePosition,
    s: _Prepared,
    model_j: Mapping[int, float],
    sun: SunTable,
    settings: MatchSettings,
) -> MatchedNight:
    hours = night_hours(night, site.lon_deg)
    dark = _is_dark(site, hours, sun, settings.dark_limit_deg)
    sl, k = _in_hours(s.usable, hours)
    values = s.usable_values[sl]
    _, k_nonpositive = _in_hours(s.nonpositive, hours)
    k_invalid = {m: _in_hours(t, hours)[1] for m, t in s.invalid.items()}

    matched, unmatched = [], []
    with_samples = with_value = usable = nonpositive = 0
    invalid_total: Counter[str] = Counter()
    for i in np.flatnonzero(dark):
        hour = hours[i]
        window = values[k == i]
        n = int(window.size)
        n_nonpositive = int((k_nonpositive == i).sum())
        invalid = {m: c for m, ki in k_invalid.items() if (c := int((ki == i).sum()))}
        n_invalid = sum(invalid.values())
        usable += n
        nonpositive += n_nonpositive
        invalid_total.update(invalid)
        with_samples += n + n_nonpositive + n_invalid > 0

        key = int(to_unix(hour))
        model_reason = _model_reason(model_j, key)
        measured_reason = _measured_reason(n, n_nonpositive, n_invalid, settings.min_samples)
        with_value += measured_reason is None
        if model_reason is not None:
            unmatched.append(
                UnmatchedHour(
                    hour, model_reason, model_reason, measured_reason, n, MappingProxyType(invalid)
                )
            )
        elif measured_reason is not None:
            unmatched.append(
                UnmatchedHour(
                    hour, measured_reason, None, measured_reason, n, MappingProxyType(invalid)
                )
            )
        else:
            q1, median, q3 = quartiles_j(window)
            matched.append(MatchedHour(hour, float(model_j[key]), median, n, q1, q3))

    status: NightStatus = (
        "scored" if len(matched) >= settings.min_matched_hours else "too_few_matched_hours"
    )
    model_median_j = measured_median_j = None
    if status == "scored":
        model_median_j = float(np.median([h.model_j for h in matched]))
        measured_median_j = float(np.median([h.measured_j for h in matched]))
    return MatchedNight(
        night=night,
        role=role,
        dark_hours=tuple(h for h, d in zip(hours, dark, strict=True) if d),
        hours_with_samples=with_samples,
        hours_with_value=with_value,
        matched=tuple(matched),
        unmatched=tuple(unmatched),
        status=status,
        model_median_j=model_median_j,
        measured_median_j=measured_median_j,
        samples=MappingProxyType(
            {"usable": usable, "nonpositive": nonpositive, "invalid": dict(invalid_total)}
        ),
    )


def _log(result: MatchedSet) -> None:
    """Counted and logged (AGENTS.md): unscored Nights, unscored hours by reason, and
    every sample not used, with why. The same numbers are in ``result.counts()``."""
    c = result.counts()
    name = f"{result.site.name} {result.quantity} ({result.source}, {result.role})"
    log.info(
        "%s: %d of %d Nights scored; %d of %d dark hours matched; unmatched by reason: %s",
        name,
        c["nights"]["scored"],
        c["nights"]["considered"],
        c["hours"]["matched"],
        c["hours"]["dark"],
        c["hours"]["reasons"],
    )
    short = [n.night.isoformat() for n in result.nights if not n.scored]
    if short:
        log.info(
            "%s: Nights with fewer than %d matched hours, not scored: %s",
            name,
            result.settings.min_matched_hours,
            short,
        )
    s = c["samples"]
    log.info(
        "%s: samples given %d: %d used in dark hours, %d usable outside the dark hours of "
        "these Nights (not used); dropped by the source before matching: %s",
        name,
        s["given"],
        s["usable_in_dark_hours"],
        s["usable_elsewhere"],
        s["source_drops"],
    )
    if s["nonpositive"] or any(s["invalid"].values()) or s["duplicate_times"]:
        log.warning(
            "%s: samples left out: %d of 0″ or below (no J); marked invalid by the source: "
            "%s. Samples at a repeated time (kept, counted only): %d",
            name,
            s["nonpositive"],
            s["invalid"],
            s["duplicate_times"],
        )
