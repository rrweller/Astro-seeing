"""The Paranal check panel's file (D54 item 10; ticket #69, D90): ``paranal-check.json``,
schema ``f1-paranal-check/1``, built from the night records and put in every product set.

- **Last night:** the newest recorded Night: its counted hours, ESO's hour values with
  their quartiles (the interquartile range) and sample counts, and each family's primary
  run with its value at each hour under both Cₙ² models, or the reason there is none.
  ``status`` says ``provisional`` until the re-fetch has replaced the Night.
- **Statistics:** per family × Cₙ² model × scored series, over the Nights from the 30th
  most recent scored Night of that series on (Nights in between that are not scored are
  counted, so the coverage is honest; every Night while fewer than 30 are scored): n,
  bias, RMSE, Pearson r, Spearman ρ and the
  persistence baseline, hourly and nightly-median (``scoring.score``), with the counted
  hours, the hours ESO measured, the matched hours and the reasons for the rest.
  Provisional Nights are scored too and counted.
- **Labels and credits:** the D47 labels (uncalibrated, Cₙ² model, level count, observer
  height) and ESO's credit line.
- **Rules:** the numbers the page's sentences need (samples an hour needs, the stale
  limit, the days to the re-fetch), so the page writes none of its own.
- **Provenance:** the commits, config hashes and software versions the Nights were
  scored with, the last Night's manifest run ids and the SHA-256 of ESO's raw files.
  (The set's ``latest.json`` names the commit that published it.)

The page derives nothing from this file: every number and every label is given.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Mapping, Sequence

from astroseeing.forecast.paranal.matching import (
    SCORED_SERIES,
    SERIES,
    UNMATCHED_REASONS,
    ComparedSeries,
    MatchedNight,
)
from astroseeing.forecast.paranal.nights import PROVISIONAL, matched_nights
from astroseeing.forecast.paranal.scoring import (
    INTERVAL_LEVEL,
    MIN_NIGHTS_FOR_INTERVALS,
    N_TOO_SMALL,
    Estimate,
    ScoreSet,
    SeriesStats,
    Stats,
    score,
)

PANEL_SCHEMA = "f1-paranal-check/1"
PANEL_FILE = "paranal-check.json"
#: The newest weekly report, as the panel links it inside a product set.
REPORT_FILE = "paranal-report.md"
#: D54 item 10: the statistics cover the last 30 scored Nights.
STATS_NIGHTS = 30
#: Nights without a record that the panel lists by name (the newest ones); the earlier
#: ones are counted (``waiting_earlier``).
WAITING_LISTED = 30

#: ESO's licence asks for credit to the ESO provenance of the data (D65's evidence: the
#: ESO data access policy, read 2026-11-27).
ESO_CREDIT = (
    "Seeing measurements: ESO (European Southern Observatory) ambient-conditions database, "
    "ESO Science Archive Facility; © ESO, CC BY 4.0. The hourly medians and quartiles "
    "shown are computed by this site from ESO's samples."
)
#: D54 item 6: the report (and the panel) say what the scores are conditional on.
ESO_NOTE = (
    "ESO measures only while its monitors are open, so every number here covers only the "
    "hours they measured."
)
_ESO_SHORT = {"paranal-mass": "MASS", "paranal-dimm": "DIMM"}
_SERIES = {s.name: s for s in SERIES}
_DAY = dt.timedelta(days=1)


def _night(record: Mapping) -> dt.date:
    return dt.date.fromisoformat(record["night"])


def estimate(e: Estimate) -> dict:
    return {"value": e.value, "low": e.low, "high": e.high}


def score_set(s: ScoreSet) -> dict:
    return {
        "n": s.n,
        "bias": estimate(s.bias),
        "rmse": estimate(s.rmse),
        "pearson_r": estimate(s.pearson_r),
        "spearman_rho": estimate(s.spearman_rho),
        "persistence_n": s.persistence_n,
        "persistence_rmse": estimate(s.persistence_rmse),
        "rmse_where_persistence": estimate(s.rmse_where_persistence),
    }


def stats_row(s: SeriesStats, nights: Sequence[dt.date], provisional: int) -> dict:
    """One family × Cₙ² model × series of a statistics table, as the files give it."""
    series = _SERIES[s.series]
    return {
        "family": s.family,
        "cn2_model": s.cn2_model,
        "series": s.series,
        "eso": _ESO_SHORT[series.eso_table],
        "first_night": nights[0].isoformat() if nights else None,
        "last_night": nights[-1].isoformat() if nights else None,
        "nights": s.nights,
        "scored_nights": s.scored_nights,
        "provisional_nights": provisional,
        "counted_hours": s.counted_hours,
        "hours_with_eso": s.hours_with_eso,
        "matched_hours": s.matched_hours,
        "matched_hours_unscored": s.matched_hours_unscored,
        "unmatched_reasons": dict(s.unmatched_reasons),
        "intervals": s.intervals,
        "hourly": score_set(s.hourly),
        "nightly": score_set(s.nightly),
    }


class Scorer:
    """Statistics tables from night records. The records' matched tables are read once,
    and a set of Nights is scored once per family and Cₙ² model however many series
    share it (the bootstrap is the cost)."""

    def __init__(self, records: Sequence[Mapping]):
        self.records = sorted(records, key=_night)
        self.provisional = {_night(r) for r in self.records if r["status"] == PROVISIONAL}
        self.by_group: dict[tuple[str, str], dict[dt.date, MatchedNight]] = {}
        for r in self.records:
            for m in matched_nights(r):
                self.by_group.setdefault((m.family, m.cn2_model), {})[m.night] = m
        self._scored: dict[tuple, Stats | None] = {}

    def groups(self) -> list[tuple[str, str]]:
        return sorted(self.by_group)

    def rows(self, nights_for) -> list[dict]:
        """One row per family, Cₙ² model and scored series; ``nights_for(by_night,
        series)`` picks the Nights of that row."""
        out = []
        for group in self.groups():
            by_night = self.by_group[group]
            for series in SCORED_SERIES:
                nights = sorted(nights_for(by_night, series))
                scored = self._score(group, tuple(nights))
                stats = _no_nights(*group, series) if scored is None else scored.get(*group, series)
                provisional = sum(d in self.provisional for d in nights)
                out.append(stats_row(stats, nights, provisional))
        return out

    def _score(self, group: tuple[str, str], nights: tuple[dt.date, ...]) -> Stats | None:
        """The statistics of a group over ``nights``; None when there are no Nights."""
        key = (group, nights)
        if key not in self._scored:
            by_night = self.by_group[group]
            # the Night before the first one is given only as its persistence baseline
            before = by_night.get(nights[0] - _DAY) if nights else None
            self._scored[key] = (
                score(
                    [by_night[d] for d in nights],
                    baseline_nights=[] if before is None else [before],
                )
                if nights
                else None
            )
        return self._scored[key]


def _no_nights(family: str, cn2_model: str, series: str) -> SeriesStats:
    """The statistics of a series over no Night at all: every count zero, no number."""
    nothing = Estimate(None, None, None, 0)
    empty = ScoreSet(0, nothing, nothing, nothing, nothing, 0, nothing, nothing)
    return SeriesStats(
        family=family,
        cn2_model=cn2_model,
        series=series,
        nights=0,
        scored_nights=0,
        unscored_nights=0,
        counted_hours=0,
        hours_with_eso=0,
        matched_hours=0,
        matched_hours_unscored=0,
        unmatched_reasons=dict.fromkeys(UNMATCHED_REASONS, 0),
        intervals=N_TOO_SMALL,
        hourly=empty,
        nightly=empty,
    )


def last_scored(
    by_night: Mapping[dt.date, MatchedNight], series: str, count: int = STATS_NIGHTS
) -> list[dt.date]:
    """The Nights from the ``count``-th most recent Night scored in ``series`` on (every
    Night, while fewer than ``count`` are scored): the window of "the last 30 scored
    Nights"."""
    nights = sorted(by_night)
    scored = [d for d in nights if by_night[d][series].scored]
    if len(scored) < count:
        return nights
    return [d for d in nights if d >= scored[-count]]


def listed_waiting(waiting: Sequence[Mapping]) -> tuple[list[dict], int]:
    """The panel's part of the Nights without a record (oldest first): the newest
    ``WAITING_LISTED`` by name, and how many earlier ones there are."""
    listed = [dict(w) for w in waiting[-WAITING_LISTED:]]
    return listed, len(waiting) - len(listed)


def build_panel(
    records: Sequence[Mapping],
    *,
    cn2_models: Sequence[str],
    refetch_after_days: int,
    waiting: Sequence[Mapping] = (),
    report: Mapping | None = None,
) -> dict:
    """The panel's file from the night records on the SSD (at least one).

    ``waiting`` lists every Night that is over but has no record, oldest first, each
    with the reason (ESO's answer still waited for, or the Night closed without one);
    ``report`` names the newest weekly report's copy in the product set, or None before
    the first one;
    ``refetch_after_days`` is the days from a Night's first ESO fetch to its re-fetch.
    """
    scorer = Scorer(records)
    newest = scorer.records[-1]
    listed, earlier = listed_waiting(waiting)
    return {
        "schema": PANEL_SCHEMA,
        "place": newest["place"]["id"],
        "credit": ESO_CREDIT,
        "note": ESO_NOTE,
        "labels": {
            "calibration": "uncalibrated",
            "seeing": "500 nm, zenith",
            "observer_height_m": newest["place"]["height_m"],
            "published_height_m": newest["place"]["published_height_m"],
            "height_difference_m": newest["place"]["height_difference_m"],
            "height_difference_flagged": newest["place"]["height_difference_flagged"],
        },
        "rules": {
            "min_samples": newest["rules"]["min_samples"],
            "stale_after_h": newest["rules"]["stale_after_h"],
            "refetch_after_days": refetch_after_days,
        },
        "last_night": _last_night(newest, cn2_models),
        "statistics": {
            "window_scored_nights": STATS_NIGHTS,
            "min_nights_for_intervals": MIN_NIGHTS_FOR_INTERVALS,
            "interval_level": INTERVAL_LEVEL,
            "rows": scorer.rows(lambda by_night, series: last_scored(by_night, series)),
        },
        "nights": [{"night": r["night"], "status": r["status"]} for r in scorer.records],
        "waiting": listed,
        "waiting_earlier": earlier,
        "report": None if report is None else dict(report),
        "provenance": {
            "commits": scored_with(scorer.records, "commit"),
            "config_hashes": scored_with(scorer.records, "config_hash"),
            "software": software_versions(scorer.records),
            "last_night_run_ids": list(newest["provenance"]["manifest_run_ids"]),
        },
    }


def scored_with(records: Sequence[Mapping], key: str) -> list[str]:
    """Every distinct value of one provenance entry (``commit``, ``config_hash``) among
    the night records: what scored the Nights a file is built from."""
    return sorted({r["provenance"][key] for r in records})


def software_versions(records: Sequence[Mapping]) -> dict[str, list[str]]:
    """Every version of each piece of software among the night records' provenance."""
    versions: dict[str, set[str]] = {}
    for r in records:
        for name, version in r["provenance"]["software"].items():
            versions.setdefault(name, set()).add(str(version))
    return {name: sorted(v) for name, v in sorted(versions.items())}


def _last_night(record: Mapping, cn2_models: Sequence[str]) -> dict:
    counted = [k for k, c in enumerate(record["counted"]) if c]

    def at_counted(values: Sequence) -> list:
        return [values[k] for k in counted]

    eso = {}
    for table, entry in record["eso"].items():
        eso[_ESO_SHORT[table]] = {
            "table": table,
            "file": entry["file"],
            "sha256": entry["sha256"],
            "fetched_at": entry["fetched_at"],
            "fetch_no": entry["fetch_no"],
            "columns": {
                name: {
                    "unit": c["unit"],
                    **{key: at_counted(c[key]) for key in ("median", "q1", "q3", "n", "reason")},
                }
                for name, c in entry["columns"].items()
            },
        }
    families = []
    for family, primary in record["primary"].items():
        run = record["runs"].get(primary["run"]) if primary["run"] else None
        cn2 = {}
        for name in cn2_models:
            entry = record["matched"][family][name]
            relocation = (run or {}).get("relocation") or {}
            cn2[name] = {
                "relocation": relocation.get(name),
                "series": {
                    s.name: _series(entry["series"][s.name], s, run, name, at_counted)
                    for s in SERIES
                },
            }
        families.append(
            {
                "family": family,
                "model": primary["model"],
                "name": primary["name"],
                "run_time": primary["run_time"],
                "run_reason": primary["reason"],
                "steps_at_sunset": primary["steps_at_sunset"],
                "run_complete_at_sunset": primary["complete_at_sunset"],
                "step_h": primary["step_h"],
                "min_matched_hours": record["matched"][family][cn2_models[0]]["min_matched_hours"],
                "level_count": None if run is None else run["level_count"],
                "model_ground_m": None if run is None else run["model_ground_m"],
                "cn2": cn2,
            }
        )
    return {
        "night": record["night"],
        "status": record["status"],
        "sunset": record["sun"]["sunset"],
        "sunrise": record["sun"]["sunrise"],
        "hours": at_counted(record["hours"]),
        "eso": eso,
        "families": families,
    }


def _series(
    entry: Mapping, s: ComparedSeries, run: Mapping | None, cn2: str, at_counted: Callable
) -> dict:
    """One series of the last Night at each counted hour: the primary run's value, and
    why the hour is not matched. An hour the forecast has a value for is shown also
    where ESO has none (``forecast_reason`` is then empty)."""
    forecast = list(entry["forecast"])
    for k, reason in enumerate(entry["reason"]):
        if reason is not None and entry["forecast_reason"][k] is None and run is not None:
            forecast[k] = run["values"][cn2][s.name][k]
    return {
        "eso": _ESO_SHORT[s.eso_table],
        "eso_column": s.eso_column,
        "unit": s.unit,
        "scored": s.scored,
        "status": entry["status"],
        "matched_hours": sum(x is not None for x in entry["forecast"]),
        "hours_with_eso": entry["hours_with_eso"],
        "forecast_median": entry["forecast_median"],
        "eso_median": entry["eso_median"],
        "forecast": at_counted(forecast),
        "reason": at_counted(entry["reason"]),
    }


__all__ = [
    "ESO_CREDIT",
    "ESO_NOTE",
    "PANEL_FILE",
    "PANEL_SCHEMA",
    "REPORT_FILE",
    "STATS_NIGHTS",
    "WAITING_LISTED",
    "Scorer",
    "build_panel",
    "last_scored",
    "listed_waiting",
    "software_versions",
    "stats_row",
]
