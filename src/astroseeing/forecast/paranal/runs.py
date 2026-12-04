"""The forecast side of the Paranal check (D54 item 4; ticket #69, D90): which run is
scored for a Night, and what it gives for each of the Night's hours.

- **Stored run** (:class:`StoredRun`): one run's stored values at Paranal (the place
  store's document) with the time each of its steps was fetched (the manifest's step
  tries: the time of the tick that fetched it).
- **Primary run** (:func:`primary_run`; Riley, 2026-12-04, D90 item 2): per forecast
  family, the newest run that was complete for the Night at its sunset at Paranal and
  not older than the stale limit. **Complete for the Night** (:meth:`StoredRun.complete_for`)
  means every one of the run's steps that falls on a counted hour of the Night was
  fetched by sunset (the run's later steps may still have been arriving), so a run still
  arriving never costs a Night. Only when there is no such run: the newest run, not
  older than the stale limit, that had at least one step on a counted hour by sunset,
  with only the steps it had by then (D90 item 2: a run with no hour of the Night has
  none to score). When no run has one either: the newest run with any step fetched by
  sunset; older than the stale limit, every hour is ``stale_run``. No run with a step by
  sunset: every hour is ``no_run``.
- **Hours** (:func:`forecast_hours`): the run's stored step at each of the Night's 24
  hours, by the place store's own rule (``store.run_step``), or the reason it has none.
  Nothing is filled, interpolated or taken from another run.
- **Series** (:func:`series_values`): the stored numbers under D54 item 1's names. The
  ground fraction is 1 - J free / J total of the series without a ground layer.
- **Lead time** (:func:`lead_bin`): hour minus run time, in bins of 6 h up to 48 h.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from itertools import pairwise

from astroseeing.forecast.paranal.hours import CheckNight
from astroseeing.forecast.paranal.matching import ForecastHours, ForecastMissing
from astroseeing.forecast.store import run_step
from astroseeing.forecast.tonight.shapes import RunInfo

#: The saved place the check is made at (``configs/forecast.yaml``), and ESO's tables
#: for it (``configs/eso.yaml``): the DIMM and the MASS at Paranal.
PLACE_ID = "paranal"
ESO_TABLES: tuple[str, ...] = ("paranal-dimm", "paranal-mass")

#: D54 item 4: the lead-time table bins every run 6 h at a time, up to 48 h.
LEAD_BIN_H = 6
LEAD_MAX_H = 48
LEAD_BINS = LEAD_MAX_H // LEAD_BIN_H

_HOUR = dt.timedelta(hours=1)


def utc_time(text: str) -> dt.datetime:
    """A stored UTC time (``2026-12-01T18:00:00Z``) as a datetime."""
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


def step_interval(steps_expected: Iterable[int]) -> int:
    """The hours between a forecast model's steps (1 for GFS, 3 for IFS). Steps that are
    not evenly spaced are refused: the rules know no such model."""
    steps = list(steps_expected)
    gaps = {b - a for a, b in pairwise(steps)}
    if len(gaps) != 1:
        raise ValueError(f"uneven or too few steps, so no step interval: {steps}")
    return gaps.pop()


@dataclass(frozen=True)
class StoredRun:
    """One run's stored values at Paranal (``forecast-place-run/1``) and when each of its
    steps was fetched."""

    doc: Mapping
    fetched_at: Mapping[int, dt.datetime]

    @property
    def run_id(self) -> int:
        return self.doc["run_id"]

    @property
    def model(self) -> str:
        return self.doc["model"]

    @property
    def family(self) -> str:
        return self.doc["meta"]["family"]

    @cached_property
    def run_time(self) -> dt.datetime:
        return utc_time(self.doc["run_time"])

    @cached_property
    def steps(self) -> Mapping[int, Mapping]:
        """The stored (verified) steps, by step number."""
        return {s["step"]: s for s in self.doc["steps"]}

    @property
    def step_h(self) -> int:
        return step_interval(self.doc["steps_expected"])

    @property
    def info(self) -> RunInfo:
        return RunInfo(self.run_id, self.run_time)

    def has_step_at(self, hours: Collection[dt.datetime]) -> bool:
        """Whether one of the run's stored steps is for one of ``hours``."""
        return any(utc_time(s["valid_time"]) in hours for s in self.steps.values())

    def steps_by(self, when: dt.datetime) -> frozenset[int]:
        """The stored steps that were fetched at or before ``when``."""
        return frozenset(
            s for s in self.steps if s in self.fetched_at and self.fetched_at[s] <= when
        )

    def steps_on(self, hours: Collection[dt.datetime], when: dt.datetime) -> frozenset[int]:
        """The steps fetched at or before ``when`` that fall on one of ``hours``."""
        return frozenset(s for s in self.steps_by(when) if self.run_time + s * _HOUR in hours)

    def complete_for(self, hours: Collection[dt.datetime], when: dt.datetime) -> bool:
        """Whether, by ``when``, the run had every one of its steps that falls on one of
        ``hours`` (the Night's counted hours). A step elsewhere may be missing: it could
        not add an hour to the Night. A run with no step on any of them is not complete."""
        needed = {s for s in self.doc["steps_expected"] if self.run_time + s * _HOUR in hours}
        return bool(needed) and needed <= self.steps_by(when)


@dataclass(frozen=True)
class Primary:
    """A family's primary run for one Night: the run (None: there was none), the steps
    it had at sunset, whether it was complete for the Night by then, and why it gives
    nothing at all (``no_run``, ``stale_run``)."""

    family: str
    step_h: int
    run: StoredRun | None
    steps: frozenset[int]
    reason: str | None
    complete: bool = False


def primary_run(
    family: str,
    step_h: int,
    runs: Sequence[StoredRun],
    night: CheckNight,
    sunset: dt.datetime,
    stale_after_h: float,
) -> Primary:
    """The family's primary run for ``night``, whose sunset is ``sunset``, among ``runs``
    (``step_h``: the hours between the family's steps, for a Night without a run)."""
    had = [r for r in runs if r.family == family and r.steps_by(sunset)]
    if not had:
        return Primary(family, step_h, None, frozenset(), "no_run")
    counted = frozenset(night.counted_hours)

    def stale(run: StoredRun) -> bool:
        return (sunset - run.run_time) / _HOUR > stale_after_h

    whole = [r for r in had if not stale(r) and r.complete_for(counted, sunset)]
    if whole:
        run = max(whole, key=lambda r: r.run_time)
        return Primary(family, step_h, run, run.steps_by(sunset), None, complete=True)
    # none complete: the newest fresh run with an hour of the Night; failing that, the
    # newest run as it stood
    some = [r for r in had if not stale(r) and r.steps_on(counted, sunset)]
    run = max(some or had, key=lambda r: r.run_time)
    return Primary(
        family,
        step_h,
        run,
        run.steps_by(sunset),
        "stale_run" if stale(run) else None,
        complete=run.complete_for(counted, sunset),
    )


def forecast_hours(night: CheckNight, cn2_model: str, primary: Primary) -> ForecastHours:
    """What the primary run gives under one Cₙ² model at each of the Night's hours."""
    run = primary.run
    if primary.reason is not None:
        values = (ForecastMissing(primary.reason),) * len(night.hours)
    else:
        values = run_hours(night, cn2_model, run, primary.steps)
    return ForecastHours(
        check_night=night,
        family=primary.family,
        cn2_model=cn2_model,
        step_h=primary.step_h,
        run=None if run is None else run.info,
        values=values,
    )


def run_hours(
    night: CheckNight, cn2_model: str, run: StoredRun, steps: frozenset[int] | None = None
) -> tuple[Mapping[str, float | None] | ForecastMissing, ...]:
    """One run's series values at each of the Night's hours, or why it has none
    (``steps``: the steps to use; default every stored step)."""
    have = run.steps if steps is None else steps
    out = []
    for hour in night.hours:
        step = run_step(run.run_time, run.doc["steps_expected"], have, hour)
        if isinstance(step, str):
            out.append(ForecastMissing(step))
        else:
            out.append(series_values(run.steps[step], cn2_model))
    return tuple(out)


def series_values(step: Mapping, cn2_model: str) -> dict[str, float | None]:
    """D54 item 1's series from one stored step (None where the column gave no value).

    ``ground_fraction`` is the share of the turbulence above the observer that lies in
    the first kilometre, 1 - J free / J total, from the series without a ground layer;
    it is undefined where the column has no turbulence.
    """
    c = step["cn2"][cn2_model]

    def number(key: str) -> float | None:
        x = c.get(key)
        return None if x is None else float(x)

    j_total, j_free = number("j_total"), number("j_free")
    fraction = None
    if j_total is not None and j_free is not None and j_total > 0:
        fraction = 1.0 - j_free / j_total
    return {
        "free_atmosphere": number("seeing_free_arcsec"),
        "total": number("seeing_total_arcsec"),
        "total_relocated": number("seeing_total_relocated_arcsec"),
        "hbar": number("hbar_m"),
        "ground_fraction": fraction,
    }


def lead_bin(lead_h: float) -> int | None:
    """The lead-time bin of a forecast ``lead_h`` hours after its run time: bin k holds
    [6k, 6k + 6) h, and a lead of exactly 48 h joins the last bin. None outside 0-48 h."""
    if not 0 <= lead_h <= LEAD_MAX_H:
        return None
    return min(int(lead_h // LEAD_BIN_H), LEAD_BINS - 1)
