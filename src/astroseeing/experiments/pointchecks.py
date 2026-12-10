"""Checks of the point time series against our gridded ERA5 stores (ticket #136, D120).

**Check month.** :func:`compare_hourly` pairs a point series with the same grid point's
series from a gridded store, hour by hour, and gives the largest absolute difference and
its hour. Every hour the grid holds must be in the point series; a missing one is
counted, never skipped silently, and so is a pair with a NaN on either side.

**Grid points.** :func:`grid_point_series` takes one grid point's series out of a
gridded store's arrays, in either layout (``cells``, or a latitude × longitude box).

**Total cloud against its layers.** :func:`count_total_below_layers` counts the hours
where total cloud lies more than a margin below the largest of low, mid and high cloud
at the same point; hours with a NaN are counted apart, not judged.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from astroseeing.download.timeseries import _iso_hour


@dataclass(frozen=True)
class HourlyComparison:
    hours: int  # grid hours paired with a point hour, NaN pairs included
    max_abs_diff: float | None  # over the pairs with no NaN; None if there are none
    at: str | None  # the first hour with that difference
    missing_in_point: int  # grid hours absent from the point series
    nan_pairs: int  # pairs with a NaN on either side (not in max_abs_diff)


def compare_hourly(point_times, point_values, grid_times, grid_values) -> HourlyComparison:
    """The point series against a grid series, at every hour the grid holds. A point
    series that holds an hour twice is refused (its pairing would be ambiguous)."""
    pt = np.asarray(point_times, np.int64)
    gt = np.asarray(grid_times, np.int64)
    uniq, n = np.unique(pt, return_counts=True)
    if (n > 1).any():
        raise ValueError(f"point series holds {_iso_hour(uniq[n > 1][0])} more than once")
    idx = {int(t): i for i, t in enumerate(pt)}
    pairs = [(idx[int(t)], j) for j, t in enumerate(gt) if int(t) in idx]
    missing = gt.size - len(pairs)
    pi = np.array([p for p, _ in pairs], np.int64)
    gj = np.array([g for _, g in pairs], np.int64)
    a = np.asarray(point_values, np.float64)[pi]
    b = np.asarray(grid_values, np.float64)[gj]
    ok = ~(np.isnan(a) | np.isnan(b))
    if not ok.any():
        return HourlyComparison(len(pairs), None, None, missing, int((~ok).sum()))
    d = np.where(ok, np.abs(a - b), -np.inf)
    k = int(np.argmax(d))
    return HourlyComparison(len(pairs), float(d[k]), _iso_hour(gt[gj[k]]), missing,
                            int((~ok).sum()))  # fmt: skip


#: How close a store's coordinate must be to the asked grid point, in degrees.
COORD_TOLERANCE_DEG = 1e-6


def _index(coord, want: float, name: str) -> np.ndarray:
    hit = np.flatnonzero(np.abs(np.asarray(coord, np.float64) - want) < COORD_TOLERANCE_DEG)
    if hit.size == 0:
        raise KeyError(f"no {name} {want} in the store")
    return hit


def _one(coord, want: float, name: str) -> int:
    hit = _index(coord, want, name)
    if hit.size != 1:
        raise KeyError(f"{hit.size} {name}s {want} in the store")
    return int(hit[0])


def grid_point_series(arrays: dict, var: str, *, lon: float, lat: float):
    """(times, values) of ``var`` at one grid point of a gridded store's arrays
    (``ingest.store.read_store``): the ``cells`` layout or a (time, lat, lon) box."""
    if "cell_lon" in arrays:
        lon_hit = set(_index(arrays["cell_lon"], lon, "cell longitude").tolist())
        both = [i for i in _index(arrays["cell_lat"], lat, "cell latitude") if i in lon_hit]
        if len(both) != 1:
            raise KeyError(f"{len(both)} cells at ({lon}, {lat}) in the store")
        return np.asarray(arrays["time"]), np.asarray(arrays[var])[:, both[0]]
    i = _one(arrays["latitude"], lat, "latitude")
    j = _one(arrays["longitude"], lon, "longitude")
    return np.asarray(arrays["time"]), np.asarray(arrays[var])[:, i, j]


@dataclass(frozen=True)
class LayerConsistency:
    hours: int  # every hour given, NaN hours included
    below: int  # hours where total cloud is more than ``margin`` below max(low, mid, high)
    nan_hours: int  # hours with a NaN in any of the four (not judged)
    #: max(low, mid, high) − total, largest over the judged hours; negative when total
    #: cloud exceeds every layer at every hour. None when no hour is judged.
    largest_shortfall: float | None
    first_below: int | None  # index of the first counted hour


def count_total_below_layers(tcc, lcc, mcc, hcc, margin: float = 0.01) -> LayerConsistency:
    """Total cloud should be at least the largest of low, mid and high cloud at the same
    point and hour; count the hours where it is more than ``margin`` below it (D120)."""
    t = np.asarray(tcc, np.float64)
    top = np.maximum.reduce([np.asarray(x, np.float64) for x in (lcc, mcc, hcc)])
    nan = np.isnan(t) | np.isnan(top)
    short = np.where(nan, -np.inf, top - t)
    hit = np.flatnonzero(short > margin)
    judged = ~nan
    return LayerConsistency(
        hours=int(t.size),
        below=int(hit.size),
        nan_hours=int(nan.sum()),
        largest_shortfall=float(short[judged].max()) if judged.any() else None,
        first_below=int(hit[0]) if hit.size else None,
    )
