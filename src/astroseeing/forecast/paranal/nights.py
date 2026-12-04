"""Night records of the Paranal check (D54 items 6 and 9; ticket #69, D90).

One record per Night (``paranal-check-night/1``), a plain JSON-able mapping:

- the Night: its 24 hours, which are counted hours, sunset and sunrise, and the rules
  applied (samples an hour needs, matched hours a Night needs, the stale limit);
- **ESO's side**, per table: the raw file it came from (name, SHA-256, fetch number and
  time), the reader's and the hour step's counts, and each column's hour values (sample
  count, rows, median, quartiles, or the reason there is none);
- **the forecast side**: every stored run with a step at a counted hour, with each
  series' value at each hour under both Cₙ² models (the lead-time table's input), and
  each family's primary run (``runs.primary_run``);
- **the matched table**: for each family, Cₙ² model and series, the hourly pairs of the
  primary run against ESO's hour values, with the reason for every counted hour that is
  not matched, the Night's status and its two medians (``matching.match``);
- provenance: commit, config hash, software, manifest run ids and ESO checksums.

A record is **provisional** when it is scored from the first fetch, and **final** when
it is scored from the re-fetch. :class:`NightStore` keeps provisional records as JSON on
the SSD and writes each final record once to ``/data`` as a Zarr v3 store (temp folder →
read back and compare → rename; never replaced), then puts the final record in the
provisional one's place on the SSD, where the panel and the report read it.

Layout of a final store, ``<data>/forecast/paranal-check/<night>.zarr``: the array
``hour_values`` (quantity × hour, float64, NaN where there is no value) holds every
per-hour number of the record and ``hour_codes`` (quantity × hour) every per-hour
reason, as an index into the attribute ``codes`` (-1: none). The attributes ``values``
and ``code_rows`` name each row by its place in the record, and ``record`` holds the
rest of the record. ``content_sha256`` is of the whole record as canonical JSON, checked
on every read.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import logging
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np

from astroseeing.download.eso import Fetched
from astroseeing.forecast.paranal.hours import MIN_SAMPLES, CheckNight, EsoHours, hour_values
from astroseeing.forecast.paranal.matching import (
    MIN_MATCHED_HOURS_BY_STEP,
    SERIES,
    MatchedHour,
    MatchedNight,
    SeriesNight,
    UnmatchedHour,
    match,
)
from astroseeing.forecast.paranal.runs import (
    LEAD_BIN_H,
    LEAD_BINS,
    LEAD_MAX_H,
    Primary,
    StoredRun,
    forecast_hours,
    lead_bin,
    primary_run,
    run_hours,
    utc_time,
)
from astroseeing.forecast.settings import Place
from astroseeing.forecast.store import utc_text, write_atomic
from astroseeing.forecast.store.days import NasGuard, tree_bytes, write_store_once
from astroseeing.forecast.tonight.rules import counted_basis
from astroseeing.forecast.tonight.shapes import HOURS_PER_NIGHT, RunInfo, SunTrack
from astroseeing.provenance import canonical_json

log = logging.getLogger(__name__)

NIGHT_SCHEMA = "paranal-check-night/1"
PROVISIONAL, FINAL = "provisional", "final"
_HOUR = dt.timedelta(hours=1)


@dataclass(frozen=True)
class Family:
    """One forecast family at Paranal: its forecast model's id and name, and the hours
    between its steps."""

    model: str
    name: str
    step_h: int


def run_key(run: StoredRun) -> str:
    """``gfs-20261201T18Z``: a run's name in a night record (model and run time)."""
    return f"{run.model}-{run.run_time:%Y%m%dT%HZ}"


def build_night(
    *,
    status: str,
    sun: SunTrack,
    place: Place,
    eso: Mapping[str, Fetched],
    runs: Sequence[StoredRun],
    families: Mapping[str, Family],
    cn2_models: Sequence[str],
    stale_after_h: float,
    flag_height_difference_m: float,
    provenance: Mapping[str, Any],
) -> dict:
    """The record of one Night: ESO's answers matched with the stored runs.

    ``eso`` gives each ESO table's stored fetch and its rows; ``runs`` the stored runs
    at the place (the record keeps the primary runs and every run with a step at a
    counted hour); ``families`` the forecast families scored.
    """
    if status not in (PROVISIONAL, FINAL):
        raise ValueError(f"a night record is {PROVISIONAL} or {FINAL}, not {status!r}")
    night = CheckNight.from_sun(sun)
    eso_hours = {table: hour_values(f.rows, night) for table, f in eso.items()}
    primaries: dict[str, Primary] = {}
    matched: dict[str, dict] = {}
    for family, f in families.items():
        p = primaries[family] = primary_run(
            family, f.step_h, runs, night, sun.sunset, stale_after_h
        )
        matched[family] = {
            cn2: _matched_entry(match(forecast_hours(night, cn2, p), eso_hours.values()), night)
            for cn2 in cn2_models
        }
    counted = set(night.counted_hours)
    chosen = {id(p.run) for p in primaries.values()}
    used = sorted(
        (r for r in runs if id(r) in chosen or r.has_step_at(counted)),
        key=lambda r: (r.model, r.run_time),
    )
    basis, _limit = counted_basis(sun)
    height = place.height.metres
    difference = None if place.published_height_m is None else height - place.published_height_m
    flagged = difference is not None and abs(difference) > flag_height_difference_m
    if difference is not None:
        log.log(
            logging.WARNING if flagged else logging.INFO,
            "%s: the height used, %.1f m, is %+.1f m from the published %.0f m%s",
            place.id, height, difference, place.published_height_m,
            f": over the {flag_height_difference_m:g} m flag" if flagged else "",
        )  # fmt: skip
    return {
        "schema": NIGHT_SCHEMA,
        "night": night.night.isoformat(),
        "status": status,
        "place": {
            "id": place.id,
            "name": place.name,
            "lat": place.lat,
            "lon": place.lon,
            "height_m": height,
            "published_height_m": place.published_height_m,
            "height_difference_m": difference,
            "height_difference_flagged": flagged,
        },
        "sun": {
            "sunset": utc_text(sun.sunset),
            "sunrise": utc_text(sun.sunrise),
            "counted_basis": basis,
        },
        "hours": [utc_text(t) for t in night.hours],
        "counted": list(night.counted),
        "rules": {
            "min_samples": MIN_SAMPLES,
            "min_matched_hours_by_step_h": {
                str(step_h): hours for step_h, hours in MIN_MATCHED_HOURS_BY_STEP.items()
            },
            "stale_after_h": stale_after_h,
            "lead_bin_h": LEAD_BIN_H,
            "lead_max_h": LEAD_MAX_H,
        },
        "eso": {table: _eso_entry(eso[table], eso_hours[table]) for table in eso},
        "runs": {run_key(r): _run_entry(r, night, cn2_models, sun.sunset) for r in used},
        "primary": {family: _primary_entry(p, families[family]) for family, p in primaries.items()},
        "matched": matched,
        "provenance": {
            **provenance,
            "manifest_run_ids": sorted(r.run_id for r in used),
            "eso_sha256": {table: f.record.sha256 for table, f in eso.items()},
        },
    }


def _eso_entry(fetched: Fetched, hours: EsoHours) -> dict:
    rec = fetched.record
    return {
        "file": rec.path.name,
        "sha256": rec.sha256,
        "bytes": rec.bytes,
        "fetch_no": rec.fetch_no,
        "fetched_at": utc_text(rec.fetched_at),
        "purpose": rec.purpose,
        "url": rec.url,
        "counts": hours.counts(),
        "columns": {
            name: {
                "unit": c.unit,
                "n": [v.n for v in c.values],
                "rows": [v.rows for v in c.values],
                "median": [v.median for v in c.values],
                "q1": [v.q1 for v in c.values],
                "q3": [v.q3 for v in c.values],
                "reason": [v.reason for v in c.values],
            }
            for name, c in hours.columns.items()
        },
    }


def _run_entry(
    run: StoredRun, night: CheckNight, cn2_models: Sequence[str], sunset: dt.datetime
) -> dict:
    meta = run.doc["meta"]
    values: dict[str, dict[str, list]] = {}
    missing: list[str | None] = [None] * HOURS_PER_NIGHT
    for cn2 in cn2_models:
        by_series: dict[str, list] = {s.name: [None] * HOURS_PER_NIGHT for s in SERIES}
        for k, hour in enumerate(run_hours(night, cn2, run)):
            if isinstance(hour, Mapping):
                for name, x in hour.items():
                    by_series[name][k] = x
            else:
                missing[k] = hour.reason
        values[cn2] = by_series
    return {
        "run_id": run.run_id,
        "model": run.model,
        "name": meta.get("name", run.model),
        "family": run.family,
        "run_time": utc_text(run.run_time),
        "step_h": run.step_h,
        "level_count": meta.get("level_count"),
        "observer_height_m": meta.get("observer_height_m"),
        "model_ground_m": meta.get("model_ground_m"),
        "relocation": meta.get("relocation"),
        "steps_stored": len(run.steps),
        "steps_fetched_by_sunset": len(run.steps_by(sunset)),
        "missing": missing,
        "values": values,
    }


def _primary_entry(p: Primary, family: Family) -> dict:
    return {
        "model": family.model,
        "name": family.name,
        "step_h": p.step_h,
        "run": None if p.run is None else run_key(p.run),
        "run_id": None if p.run is None else p.run.run_id,
        "run_time": None if p.run is None else utc_text(p.run.run_time),
        "steps_at_sunset": len(p.steps),
        "complete_at_sunset": p.complete,
        "reason": p.reason,
    }


def _matched_entry(m: MatchedNight, night: CheckNight) -> dict:
    def column(by_hour: Mapping, field: str) -> list:
        return [getattr(by_hour[t], field) if t in by_hour else None for t in night.hours]

    series = {}
    for name, s in m.series.items():
        hit = {x.hour: x for x in s.matched}
        miss = {x.hour: x for x in s.unmatched}
        series[name] = {
            "eso_table": s.eso_table,
            "eso_column": s.eso_column,
            "status": s.status,
            "hours_with_eso": s.hours_with_eso,
            "forecast_median": s.forecast_median,
            "eso_median": s.eso_median,
            "forecast": column(hit, "forecast"),
            "eso": column(hit, "eso"),
            "eso_n": column(hit, "eso_n"),
            "eso_q1": column(hit, "eso_q1"),
            "eso_q3": column(hit, "eso_q3"),
            "reason": column(miss, "reason"),
            "forecast_reason": column(miss, "forecast_reason"),
            "eso_reason": column(miss, "eso_reason"),
        }
    return {"step_h": m.step_h, "min_matched_hours": m.min_matched_hours, "series": series}


# -- reading a record ---------------------------------------------------------------------


def record_hours(record: Mapping) -> tuple[dt.datetime, ...]:
    return tuple(utc_time(t) for t in record["hours"])


def matched_nights(record: Mapping) -> list[MatchedNight]:
    """The record's matched table as ``matching.MatchedNight``s, one per family and Cₙ²
    model: what ``scoring.score`` takes."""
    hours = record_hours(record)
    counted = tuple(t for t, c in zip(hours, record["counted"], strict=True) if c)
    out = []
    for family, by_cn2 in record["matched"].items():
        primary = record["primary"][family]
        run = None
        if primary["run_id"] is not None:
            run = RunInfo(primary["run_id"], utc_time(primary["run_time"]))
        for cn2, entry in by_cn2.items():
            out.append(
                MatchedNight(
                    night=dt.date.fromisoformat(record["night"]),
                    family=family,
                    cn2_model=cn2,
                    step_h=entry["step_h"],
                    min_matched_hours=entry["min_matched_hours"],
                    run=run,
                    counted_hours=counted,
                    series=MappingProxyType(
                        {name: _series_night(name, s, hours) for name, s in entry["series"].items()}
                    ),
                )
            )
    return out


def _series_night(name: str, s: Mapping, hours: Sequence[dt.datetime]) -> SeriesNight:
    matched = tuple(
        MatchedHour(t, s["forecast"][k], s["eso"][k], s["eso_n"][k], s["eso_q1"][k], s["eso_q3"][k])
        for k, t in enumerate(hours)
        if s["forecast"][k] is not None
    )
    unmatched = tuple(
        UnmatchedHour(t, s["reason"][k], s["forecast_reason"][k], s["eso_reason"][k])
        for k, t in enumerate(hours)
        if s["reason"][k] is not None
    )
    return SeriesNight(
        series=name,
        eso_table=s["eso_table"],
        eso_column=s["eso_column"],
        hours_with_eso=s["hours_with_eso"],
        matched=matched,
        unmatched=unmatched,
        status=s["status"],
        forecast_median=s["forecast_median"],
        eso_median=s["eso_median"],
    )


LeadKey = tuple[str, str, str]  # family, Cₙ² model, series


def lead_pairs(record: Mapping) -> dict[LeadKey, list[tuple[list[float], list[float]]]]:
    """The lead-time table's pairs from one Night (D54 item 4): for every stored run,
    each counted hour where the run has a value and ESO an hour value, by family, Cₙ²
    model and series, in bins of the hours from run time to the hour. Each bin is
    (forecast values, ESO hour values)."""
    hours = record_hours(record)
    out: dict[LeadKey, list[tuple[list[float], list[float]]]] = {}
    for run in record["runs"].values():
        run_time = utc_time(run["run_time"])
        for cn2, by_series in run["values"].items():
            for s in SERIES:
                eso = record["eso"][s.eso_table]["columns"][s.eso_column]["median"]
                bins = out.setdefault(
                    (run["family"], cn2, s.name), [([], []) for _ in range(LEAD_BINS)]
                )
                for k, t in enumerate(hours):
                    value = by_series[s.name][k]
                    if not record["counted"][k] or value is None or eso[k] is None:
                        continue
                    b = lead_bin((t - run_time) / _HOUR)
                    if b is not None:
                        bins[b][0].append(value)
                        bins[b][1].append(eso[k])
    return out


def content_sha256(record: Mapping) -> str:
    """SHA-256 of a record as canonical JSON."""
    return hashlib.sha256(canonical_json(record).encode()).hexdigest()


# -- storing ------------------------------------------------------------------------------


class NightConflict(RuntimeError):
    """A final store for this Night already exists with other content: never replaced."""


@dataclass(frozen=True)
class FinalResult:
    # "written" (new store), "exists" (the same record was already there) or "restored"
    # (the store's own record, put back on the SSD)
    outcome: str
    path: Path
    bytes: int
    content_sha256: str


class NightStore:
    """Night records: JSON under ``ssd`` (provisional ones, and a working copy of each
    final one) and the final Zarr stores under ``data`` (``/data``; every call there
    goes through ``guard``, since the NAS hangs instead of failing)."""

    def __init__(self, ssd: Path, data: Path, guard: NasGuard):
        self.ssd, self.data, self.guard = Path(ssd), Path(data), guard
        #: Records on the SSD that could not be read and were set aside (see ``read``).
        self.set_aside: list[str] = []
        #: Nights whose unreadable record could not be set aside either, and why: the
        #: file is left where it is, and the Night has no record until someone takes
        #: it away or the Night's next record is written in its place.
        self.stuck: dict[dt.date, str] = {}

    def ssd_path(self, night: dt.date) -> Path:
        return self.ssd / f"{night.isoformat()}.json"

    def final_path(self, night: dt.date) -> Path:
        return self.data / f"{night.isoformat()}.zarr"

    def on_ssd(self) -> list[dt.date]:
        """The Nights with a record on the SSD, oldest first."""
        out = []
        for p in self.ssd.glob("*.json"):
            try:
                out.append(dt.date.fromisoformat(p.stem))
            except ValueError:
                continue
        return sorted(out)

    def read(self, night: dt.date) -> dict | None:
        """The Night's record on the SSD (provisional or final), or None.

        A file that cannot be read as a record is no record: it is renamed to
        ``<night>.json.unreadable`` (kept to look at; the SSD copy is a working copy,
        never the only one; a later one of the same Night becomes ``.unreadable-2``, and
        so on, never replacing an earlier one), logged and listed in ``set_aside`` with
        how many the Night has, and the Night is then built again like any record the
        SSD has lost. If it cannot be set aside (no hard links on this disk, say), it
        is left where it is and the Night is named in ``stuck`` for the step to report;
        it is never moved onto a name that is taken."""
        path = self.ssd_path(night)
        if not path.exists():
            return None
        try:
            record = json.loads(path.read_text())
            if not isinstance(record, dict) or record.get("schema") != NIGHT_SCHEMA:
                raise ValueError(f"not a {NIGHT_SCHEMA} record")
        except (OSError, ValueError) as e:  # JSON errors are ValueErrors
            try:
                aside, count = self._set_aside(path)
            except OSError as failed:
                if night not in self.stuck:
                    log.error("%s could not be read (%s) and could not be set aside (%r): "
                              "left in place", path, e, failed)  # fmt: skip
                self.stuck[night] = ("its record on the SSD could not be read and could not "
                                     f"be set aside: {e}; {failed!r}")  # fmt: skip
                return None
            log.error("%s could not be read (%s): set aside as %s (%d set aside for this "
                      "Night)", path, e, aside.name, count)  # fmt: skip
            self.set_aside.append(f"{night}: its record on the SSD could not be read ({e}); "
                                  f"set aside as {aside.name} ({count} set aside)")  # fmt: skip
            return None
        return record

    @staticmethod
    def _set_aside(path: Path) -> tuple[Path, int]:
        """Move a file that is no record out of the way under a name no file has yet;
        returns the name and how many of this Night's are set aside now. The link fails
        on a name that exists, so an earlier file is never replaced."""
        count = 1
        while True:
            suffix = ".unreadable" if count == 1 else f".unreadable-{count}"
            aside = path.with_name(path.name + suffix)
            try:
                os.link(path, aside)
            except FileExistsError:
                count += 1
                continue
            os.unlink(path)
            return aside, count

    def put_provisional(self, record: Mapping) -> None:
        """Keep a provisional record on the SSD. A final record is never replaced by one."""
        night = dt.date.fromisoformat(record["night"])
        if record["status"] != PROVISIONAL:
            raise ValueError(f"the Night of {night} is {record['status']}, not provisional")
        have = self.read(night)
        if have is not None and have["status"] == FINAL:
            raise ValueError(f"the Night of {night} is final: it never changes after that")
        self._put_ssd(night, record)

    def put_final(self, record: Mapping) -> FinalResult:
        """Write the final record once to ``/data`` (temp folder → read back and compare
        → rename), then put it in the provisional one's place on the SSD. A store
        already there is never written again: the same record gives ``exists``, another
        raises :class:`NightConflict`."""
        night = dt.date.fromisoformat(record["night"])
        if record["status"] != FINAL:
            raise ValueError(f"the Night of {night} is {record['status']}, not final")
        result = self.guard.call(f"write final night {night}", lambda: self._write(night, record))
        self._put_ssd(night, record)
        return result

    def read_final(self, night: dt.date) -> dict | None:
        """The Night's final record from ``/data``, or None if it has no store."""
        path = self.final_path(night)

        def read() -> dict | None:
            return _read_store(path) if path.exists() else None

        return self.guard.call(f"read final night {night}", read)

    def restore(self, night: dt.date) -> FinalResult | None:
        """Put a final Night's record back on the SSD from ``/data`` (after the SSD lost
        it), and say what the store holds; None if ``/data`` has no store for it."""
        path = self.final_path(night)

        def read() -> tuple[dict, int] | None:
            return (_read_store(path), tree_bytes(path)) if path.exists() else None

        got = self.guard.call(f"read final night {night}", read)
        if got is None:
            return None
        record, nbytes = got
        self._put_ssd(night, record)
        return FinalResult("restored", path, nbytes, content_sha256(record))

    def _put_ssd(self, night: dt.date, record: Mapping) -> None:
        data = (json.dumps(record, indent=1, allow_nan=False) + "\n").encode()
        write_atomic(self.ssd_path(night), data)

    def _write(self, night: dt.date, record: Mapping) -> FinalResult:
        path = self.final_path(night)
        digest = content_sha256(record)
        if path.exists():
            have = _read_store(path)
            if have == _plain(record):
                return FinalResult("exists", path, tree_bytes(path), digest)
            raise NightConflict(
                f"{path} already exists with another record (sha256 {content_sha256(have)}, "
                f"this one {digest}); a final Night is never replaced"
            )

        def read_back(store: Path) -> None:
            if _read_store(store) != _plain(record):
                raise RuntimeError(f"{store} does not read back as written")

        # the day stores' own write-once steps (D80 item 4)
        write_store_once(path, lambda store: _write_store(store, record), read_back)
        return FinalResult("written", path, tree_bytes(path), digest)


def _plain(record: Mapping) -> dict:
    """The record as JSON gives it back (tuples as lists, keys as strings)."""
    return json.loads(json.dumps(record, allow_nan=False))


# -- the Zarr layout ----------------------------------------------------------------------


#: The parts of a record whose per-hour lists go into the store's arrays.
_TABLES = ("eso", "runs", "matched")


def _hour_lists(node: Any, path: tuple[str, ...], found: list[tuple[tuple[str, ...], list]]):
    """Every per-hour list of the record below ``node``, with its place in the record."""
    if isinstance(node, Mapping):
        for key, value in node.items():
            _hour_lists(value, (*path, key), found)
    elif isinstance(node, list) and len(node) == HOURS_PER_NIGHT:
        found.append((path, node))


def _get(record: Mapping, path: Sequence[str]) -> Any:
    node: Any = record
    for key in path:
        node = node[key]
    return node


def _set(record: dict, path: Sequence[str], value: Any) -> None:
    _get(record, path[:-1])[path[-1]] = value


def _write_store(path: Path, record: Mapping) -> None:
    import zarr
    from zarr.codecs import BloscCodec

    record = _plain(record)
    digest = content_sha256(record)
    found: list[tuple[tuple[str, ...], list]] = []
    for part in _TABLES:
        _hour_lists(record[part], (part,), found)
    values, codes_rows = [], []
    for where, items in found:
        kinds = {type(x) for x in items if x is not None}
        if kinds <= {str}:  # reasons; a list with no value at all reads back as it was
            codes_rows.append((where, items))
        elif kinds in ({int}, {float}):
            values.append((where, items, "int" if kinds == {int} else "float"))
        else:  # mixed kinds would not read back as written
            raise ValueError(f"{'/'.join(where)}: a per-hour list of mixed kinds {kinds}")
    codes = sorted({x for _, items in codes_rows for x in items if x is not None})
    skeleton = copy.deepcopy(record)
    for where, *_ in (*values, *codes_rows):
        _set(skeleton, where, None)
    root = zarr.open_group(str(path), mode="w-", zarr_format=3)
    comp = [BloscCodec(cname="zstd", clevel=5, shuffle="shuffle")]
    numbers = np.array(
        [[np.nan if x is None else float(x) for x in items] for _, items, _ in values], np.float64
    ).reshape(len(values), HOURS_PER_NIGHT)
    coded = np.array(
        [[-1 if x is None else codes.index(x) for x in items] for _, items in codes_rows], np.int16
    ).reshape(len(codes_rows), HOURS_PER_NIGHT)
    for name, arr, fill in (("hour_values", numbers, np.nan), ("hour_codes", coded, -1)):
        if not arr.size:
            continue
        a = root.create_array(name, shape=arr.shape, dtype=arr.dtype, chunks=arr.shape,
                              compressors=comp, fill_value=fill,
                              dimension_names=("quantity", "hour"))  # fmt: skip
        a[...] = arr
    root.attrs.update(
        {
            "schema": NIGHT_SCHEMA,
            "night": record["night"],
            "hours": record["hours"],
            "values": [{"row": list(where), "kind": kind} for where, _, kind in values],
            "code_rows": [list(where) for where, _ in codes_rows],
            "codes": codes,
            "record": skeleton,
            "content_sha256": digest,
        }
    )


def _read_store(path: Path) -> dict:
    import zarr

    root = zarr.open_group(str(path), mode="r", zarr_format=3)
    attrs = dict(root.attrs)
    if attrs.get("schema") != NIGHT_SCHEMA:
        raise ValueError(f"{path}: not a {NIGHT_SCHEMA} store")
    record = copy.deepcopy(attrs["record"])
    if attrs["values"]:
        numbers = root["hour_values"][...]
        for row, entry in zip(numbers, attrs["values"], strict=True):
            cast = int if entry["kind"] == "int" else float
            _set(record, entry["row"], [None if np.isnan(x) else cast(x) for x in row])
    if attrs["code_rows"]:
        coded = root["hour_codes"][...]
        codes = attrs["codes"]
        for row, where in zip(coded, attrs["code_rows"], strict=True):
            _set(record, where, [None if k < 0 else codes[int(k)] for k in row])
    if content_sha256(record) != attrs["content_sha256"]:
        raise ValueError(f"{path}: the record does not match its content_sha256")
    return record


__all__ = [
    "FINAL",
    "NIGHT_SCHEMA",
    "PROVISIONAL",
    "Family",
    "FinalResult",
    "NightConflict",
    "NightStore",
    "build_night",
    "content_sha256",
    "lead_pairs",
    "matched_nights",
    "record_hours",
    "run_key",
]
