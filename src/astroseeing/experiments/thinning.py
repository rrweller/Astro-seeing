"""Thinning an hourly series to 3-hourly, then filling the hours between (D59 item 3).

Spec #128 item 6, ticket #133, D118. Of an hourly series, the hours whose UTC hour is
``offset`` modulo 3 are kept (offset 0 keeps 00, 03, …, 21 UTC). The hours between are
filled from the kept samples, either by linear interpolation in time or by the nearest
kept sample.

* The fill works within a **night window**: a run of consecutive hh:00 hours that a
  store holds, such as Chile's 23–11 UTC. It never reaches across a gap between two
  night windows.
* Hours before a window's first kept sample, or after its last, take the nearest kept
  sample, and are counted (``nearest_before_first``, ``nearest_after_last``).
* A window with no kept sample at all is left NaN and counted (``no_kept_sample``).
* A kept sample that is NaN stays NaN, and so does every hour filled from it: nothing is
  bridged over a missing value. Such hours are counted as ``nan_from_kept``, never as
  filled.

Only J (the turbulence integral, m^(1/3)) and C (cloud cover above a height, 0–1) may be
thinned: the one public function takes a :class:`JSeries` or a :class:`CloudSeries`
and refuses anything else, seeing included. Seeing is computed from the filled J
afterwards (AGENTS.md: interpolate J, then convert). Values may carry trailing axes
(J(h) and C(h) on a height grid); time is axis 0.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

log = logging.getLogger(__name__)

Fill = Literal["linear", "nearest"]
OFFSETS = (0, 1, 2)
STEP_HOURS = 3
COUNT_KEYS = (
    "kept",
    "interpolated",
    "nearest_between",
    "nearest_before_first",
    "nearest_after_last",
    "no_kept_sample",
    "nan_from_kept",
)


def _hourly_times(times: Any) -> np.ndarray:
    t = np.asarray(times)
    if t.ndim != 1 or not np.issubdtype(t.dtype, np.datetime64):
        raise TypeError(f"times must be a 1-D datetime64 array (UTC), got {t.dtype} {t.shape}")
    t = t.astype("datetime64[s]")
    secs = t.astype(np.int64)
    if (secs % 3600).any():
        raise ValueError("times must be at hh:00 UTC")
    if t.size > 1 and (np.diff(secs) <= 0).any():
        raise ValueError("times must be strictly increasing")
    return t


@dataclass(frozen=True)
class _Hourly:
    times: np.ndarray
    values: np.ndarray

    def __post_init__(self) -> None:
        times = _hourly_times(self.times)
        values = np.asarray(self.values, np.float64)
        if values.ndim < 1 or values.shape[0] != times.size:
            raise ValueError(f"{times.size} times but values of shape {values.shape}")
        object.__setattr__(self, "times", times)
        object.__setattr__(self, "values", values)


@dataclass(frozen=True)
class JSeries(_Hourly):
    """J (m^(1/3)) per hh:00 UTC hour, axis 0 time; trailing axes allowed (J(h))."""

    def __post_init__(self) -> None:
        super().__post_init__()
        if (self.values[np.isfinite(self.values)] < 0).any():
            raise ValueError("J cannot be negative")


@dataclass(frozen=True)
class CloudSeries(_Hourly):
    """Cloud cover C (fraction, 0–1) per hh:00 UTC hour, axis 0 time; trailing axes
    allowed (C(h)). Values are taken as given: nothing is clipped."""


@dataclass(frozen=True)
class Thinned:
    """The filled series (same times as the input), its counts and settings.

    ``kinds`` says, per hour, how it was filled: one of :data:`COUNT_KEYS`, so the
    counts are its tallies (a NaN kept sample is still ``kept``).
    """

    series: JSeries | CloudSeries
    counts: dict[str, int]
    settings: dict[str, Any]
    kinds: np.ndarray


def thin(series: JSeries | CloudSeries, *, offset: int, fill: Fill = "linear") -> Thinned:
    """Keep the hours with UTC hour ≡ ``offset`` (mod 3), fill the rest by ``fill``."""
    if not isinstance(series, JSeries | CloudSeries):
        raise TypeError(
            "only J (JSeries) or cloud cover (CloudSeries) may be thinned and filled, "
            f"got {type(series).__name__}: seeing is computed from the filled J, "
            "never interpolated"
        )
    if offset not in OFFSETS:
        raise ValueError(f"offset must be one of {OFFSETS} (UTC hour of the first kept sample)")
    if fill not in ("linear", "nearest"):
        raise ValueError(f"fill must be 'linear' or 'nearest', got {fill!r}")

    hours = series.times.astype(np.int64) // 3600
    kept = (hours % 24) % STEP_HOURS == offset
    out = np.full_like(series.values, np.nan)
    kinds = np.full(hours.size, "", dtype=object)
    breaks = np.flatnonzero(np.diff(hours) != 1) + 1
    for idx in np.split(np.arange(hours.size), breaks):
        _fill_window(idx, hours, kept, series.values, out, fill, kinds)
    counts = {k: int((kinds == k).sum()) for k in COUNT_KEYS}

    if counts["nan_from_kept"]:
        log.warning(
            "thinning: %d hour(s) left NaN by a missing kept sample", counts["nan_from_kept"]
        )
    if counts["no_kept_sample"]:
        log.warning(
            "thinning: %d hour(s) in windows with no kept sample left NaN", counts["no_kept_sample"]
        )
    edge = counts["nearest_before_first"] + counts["nearest_after_last"]
    if edge:
        log.info("thinning: %d hour(s) outside the kept samples took the nearest sample", edge)
    filled = type(series)(series.times, out)  # same type: J stays J, C stays C
    settings = {"offset": offset, "fill": fill, "step_hours": STEP_HOURS}
    return Thinned(series=filled, counts=counts, settings=settings, kinds=kinds.astype(str))


def _fill_window(
    idx: np.ndarray,
    hours: np.ndarray,
    kept: np.ndarray,
    values: np.ndarray,
    out: np.ndarray,
    fill: Fill,
    kinds: np.ndarray,
) -> None:
    k = idx[kept[idx]]
    if k.size == 0:
        kinds[idx] = "no_kept_sample"
        return
    kinds[k] = "kept"
    out[k] = values[k]
    for i in idx[~kept[idx]]:
        h = hours[i]
        if h < hours[k[0]]:
            out[i], how = values[k[0]], "nearest_before_first"
        elif h > hours[k[-1]]:
            out[i], how = values[k[-1]], "nearest_after_last"
        else:
            pos = np.searchsorted(hours[k], h)
            lo, hi = k[pos - 1], k[pos]
            w = (h - hours[lo]) / (hours[hi] - hours[lo])
            if fill == "linear":
                out[i], how = (1.0 - w) * values[lo] + w * values[hi], "interpolated"
            else:
                out[i], how = (values[lo] if w < 0.5 else values[hi]), "nearest_between"
        kinds[i] = "nan_from_kept" if np.isnan(out[i]).any() else how
