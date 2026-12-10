"""Synthetic matched sets for the calibration tests (spec #108 seam 1): Nights built
straight from matching's public result types, so many Nights cost nothing."""

from __future__ import annotations

import datetime as dt

import numpy as np

from astroseeing.calibration.matching import (
    MatchedHour,
    MatchedNight,
    MatchedSet,
    MatchSettings,
    ModelSeries,
    SitePosition,
)

POSITIONS = {
    "paranal": SitePosition("paranal", -24.63, -70.40),
    "la_silla": SitePosition("la_silla", -29.25, -70.73),
    "cerro_armazones": SitePosition("cerro_armazones", -24.58, -70.18),
    "cerro_tolar": SitePosition("cerro_tolar", -21.96, -70.10),
    "cerro_tolonchar": SitePosition("cerro_tolonchar", -23.93, -67.98),
    "san_pedro_martir": SitePosition("san_pedro_martir", 31.04, -115.46),
    "mauna_kea_13n": SitePosition("mauna_kea_13n", 19.83, -155.47),
}


def hours_of(night: dt.date, n: int) -> list[dt.datetime]:
    """``n`` hours from 02:00 UTC after the evening ``night`` (dark in Chile)."""
    nxt = night + dt.timedelta(days=1)
    return [dt.datetime(nxt.year, nxt.month, nxt.day, 2 + i, tzinfo=dt.UTC) for i in range(n)]


def night_of(night: dt.date, model_j, measured_j, role: str = "fit") -> MatchedNight:
    """A Night from its matched hours' model and measured J; scored with 4 or more."""
    hours = hours_of(night, len(model_j))
    matched = tuple(
        MatchedHour(h, float(m), float(o), 12, float(o), float(o))
        for h, m, o in zip(hours, model_j, measured_j, strict=True)
    )
    scored = len(matched) >= 4
    return MatchedNight(
        night=night,
        role=role,
        dark_hours=tuple(hours),
        hours_with_samples=len(hours),
        hours_with_value=len(hours),
        matched=matched,
        unmatched=(),
        status="scored" if scored else "too_few_matched_hours",
        model_median_j=float(np.median(model_j)) if scored else None,
        measured_median_j=float(np.median(measured_j)) if scored else None,
        samples={"usable": 12 * len(hours), "nonpositive": 0, "invalid": {}},
    )


def matched_set(
    site: str, nights: list[MatchedNight], quantity: str = "q", role: str = "fit"
) -> MatchedSet:
    return MatchedSet(
        site=POSITIONS[site],
        quantity=quantity,
        source="synthetic",
        role=role,
        settings=MatchSettings(),
        nights=tuple(nights),
        sample_counts={},
    )


def planted(
    site: str,
    rng: np.random.Generator,
    *,
    k: float,
    nights: list[dt.date],
    x: float = 0.0,
    unit: np.ndarray | None = None,
    hours: int = 6,
    quantity: str = "q",
    role: str = "fit",
    j_unit: float = 1e-13,
) -> tuple[MatchedSet, ModelSeries | None]:
    """A matched set whose measured J is exactly K·b + x·g, with b lognormal around
    ``j_unit`` and g from ``unit`` (shape (Nights, hours); None: no ground-layer term).
    Returns the set and the unit series (None without one)."""
    b = j_unit * rng.lognormal(0.0, 0.5, (len(nights), hours))
    g = np.zeros_like(b) if unit is None else unit
    ns = [night_of(d, b[i], k * b[i] + x * g[i], role=role) for i, d in enumerate(nights)]
    units = None
    if unit is not None:
        times = [
            np.datetime64(h.replace(tzinfo=None), "s") for d in nights for h in hours_of(d, hours)
        ]
        units = ModelSeries(site, np.array(times, "datetime64[s]"), g.ravel())
    return matched_set(site, ns, quantity, role), units


def evenings(year: int, n: int, *, month: int = 3, step: int = 3) -> list[dt.date]:
    """``n`` evenings of ``year``, ``step`` days apart from the 1st of ``month``."""
    start = dt.date(year, month, 1)
    return [start + dt.timedelta(days=step * i) for i in range(n)]
