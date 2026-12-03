"""Stores (F1 spec Module 6): per-place daily Zarr stores on ``/data`` (written once,
atomically, never touched again; D51 item 12) and the expiring products on the SSD
(D51 item 10).

This module holds the SSD part (ticket #51): each run's hourly values at each saved
place, one JSON file per place and run, under
``/staging/forecast/products/places/<place>/<run's UTC day>/<model>-<run>.json``. The
daily stores on ``/data`` and ``finalise_days`` (ticket #59) are in :mod:`.days`.

- :func:`run_document` turns one run's column products at a place into the stored
  values: every verified step, unrounded, with J, H̄ and seeing for both Cₙ² models,
  the cloud layers and class, the 200 hPa wind, the fog signals (or ``"absent"``), the
  observer height, raise, gap and level count, the QC counts and provenance.
- :meth:`PlaceStore.put_run` writes it atomically (temp file, fsync, rename) and
  world-readable; :meth:`PlaceStore.read_run` reads it back for the check that comes
  before any raw file is deleted.
- :meth:`PlaceStore.hours_for` gives each model's values for a list of UTC hours from
  its newest stored run that can reach them, and the reason for every hour it has none
  (never filled). It reads the SSD and, for a day no longer there, ``/data``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import math
import os
import tempfile
from collections.abc import Container, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from astroseeing.forecast.column import ColumnProducts, cloud_class
from astroseeing.forecast.settings import CloudClasses, Model, Place
from astroseeing.forecast.sources.interface import RunFields
from astroseeing.forecast.store.days import DayStores, NasGuard
from astroseeing.paths import StorageUnresponsive

log = logging.getLogger(__name__)

STORE_SCHEMA = "forecast-place-run/1"
_CLOUD = {
    "total_pct": "total_cloud_pct",
    "low_pct": "low_cloud_pct",
    "mid_pct": "mid_cloud_pct",
    "high_pct": "high_cloud_pct",
}


def utc_text(t: dt.datetime | np.datetime64) -> str:
    """``2026-11-26T06:00:00Z``: the one time format of the stored and published files."""
    if isinstance(t, np.datetime64):
        t = t.astype("datetime64[s]").item().replace(tzinfo=dt.UTC)
    if t.tzinfo is None:
        raise ValueError(f"naive datetime {t!r}")
    return t.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _num(x: Any) -> float | None:
    """A finite float, or None for NaN (JSON has no NaN; a NaN is never a value)."""
    x = float(x)
    return None if math.isnan(x) else x


@dataclass(frozen=True)
class StoredFile:
    path: Path
    bytes: int
    sha256: str


def _cn2_values(c, k: int, i: int, j: int) -> dict:
    """One Cn2 model's stored values at a step; the relocation series only where it was
    computed (the Paranal check, D54 item 5)."""
    values = {
        "j_total": _num(c.j_total[k, i, j]),
        "j_free": _num(c.j_free[k, i, j]),
        "hbar_m": _num(c.hbar_m[k, i, j]),
        "seeing_total_arcsec": _num(c.seeing_total_arcsec[k, i, j]),
        "seeing_free_arcsec": _num(c.seeing_free_arcsec[k, i, j]),
    }
    if c.relocation is not None:
        values["j_total_relocated"] = _num(c.j_total_relocated[k, i, j])
        values["seeing_total_relocated_arcsec"] = _num(c.seeing_total_relocated_arcsec[k, i, j])
    return values


def run_document(
    place: Place,
    fields: RunFields,
    point: tuple[int, int],
    products: ColumnProducts,
    verified_steps: Sequence[int],
    missing_steps: Mapping[int, str],
    run_id: int,
    credit: str,
    cloud_classes: CloudClasses,
    provenance: Mapping[str, Any],
) -> dict:
    """The stored values of one run at one place (``fields`` and ``products`` on the
    place's grid point ``point``; only ``verified_steps`` are kept)."""
    i, j = point
    run_t0 = np.datetime64(fields.run.run_time.replace(tzinfo=None), "s")
    step_of = ((fields.valid_times - run_t0) // np.timedelta64(1, "h")).astype(int).tolist()
    steps = []
    for k, step in enumerate(step_of):
        if step not in verified_steps:
            continue
        total = float(fields.total_cloud_pct[k, i, j])
        steps.append(
            {
                "step": step,
                "valid_time": utc_text(fields.valid_times[k]),
                "cloud": {
                    key: float(getattr(fields, name)[k, i, j]) for key, name in _CLOUD.items()
                },
                "cloud_class": cloud_class(total, cloud_classes),
                "cn2": {name: _cn2_values(c, k, i, j) for name, c in products.models.items()},
                "wind_200hpa_ms": float(products.wind_200hpa_ms[k, i, j]),
                "fog": {
                    name: "absent" if v is None else float(v[k, i, j])
                    for name, v in fields.fog.items()
                },
                "gap_to_first_level_m": _num(products.gap_to_first_level_m[k, i, j]),
                "valid_levels": int(products.valid_levels[k, i, j]),
            }
        )
    model = fields.model
    relocation = {
        name: c.relocation for name, c in products.models.items() if c.relocation is not None
    }
    return {
        "schema": STORE_SCHEMA,
        "place": place.id,
        "model": model.id,
        "run_id": run_id,
        "run_time": utc_text(fields.run.run_time),
        "meta": {
            "name": model.name,
            "family": model.family,
            "regional": model.regional,
            "level_count": products.level_count,
            "credit": credit,
            "grid_point": {"lat": float(fields.lat[i, j]), "lon": float(fields.lon[i, j])},
            "place_height_m": place.height.metres if place.height else None,
            "model_ground_m": float(products.model_ground_m[i, j]),
            "observer_height_m": float(products.observer_height_m[i, j]),
            "raise_m": float(products.raise_m[i, j]),
            **({"relocation": relocation} if relocation else {}),
        },
        "steps_expected": list(model.steps_h),
        "missing_steps": {str(s): why for s, why in sorted(missing_steps.items())},
        "steps": steps,
        "qc": {
            "cloud_range": fields.qc.as_dict(),
            "column": products.qc.as_dict(),
            **{name: c.qc.as_dict() for name, c in products.models.items()},
        },
        "provenance": dict(provenance),
    }


@dataclass(frozen=True)
class PlaceHours:
    """Each model's values for a list of UTC hours (``values[model][k]`` is the stored step
    for ``hours[k]``, or ``{"missing": reason}``); ``runs[model]`` is the run's stored
    document without its steps, or None when the model has no stored run."""

    hours: tuple[dt.datetime, ...]
    runs: Mapping[str, dict | None]
    values: Mapping[str, tuple[dict, ...]]


class PlaceStore:
    """Each saved place's stored runs: the SSD files under ``root`` and, with ``days``
    and ``guard``, the daily stores on ``/data`` that finalised days move to."""

    def __init__(self, root: Path, days: DayStores | None = None, guard: NasGuard | None = None):
        if days is not None and guard is None:
            raise ValueError("day stores on /data need a NasGuard (the NAS hangs, not fails)")
        self.root = Path(root)
        self.days = days
        self.guard = guard

    def path_for(self, place_id: str, model_id: str, run_time: dt.datetime) -> Path:
        return (
            self.root
            / place_id
            / run_time.strftime("%Y-%m-%d")
            / f"{model_id}-{run_time.strftime('%Y%m%dT%HZ')}.json"
        )

    def put_run(self, doc: dict) -> StoredFile:
        """Write one run's values for one place, atomically and world-readable."""
        run_time = dt.datetime.fromisoformat(doc["run_time"].replace("Z", "+00:00"))
        path = self.path_for(doc["place"], doc["model"], run_time)
        data = (json.dumps(doc, indent=1, allow_nan=False) + "\n").encode()
        write_atomic(path, data)
        return StoredFile(path, len(data), hashlib.sha256(data).hexdigest())

    def remove_run(self, place_id: str, model_id: str, run_time: dt.datetime) -> bool:
        """Remove one run's stored values (an SSD file, never ``/data``), when the run
        has failed after storing some steps; True if there was a file."""
        path = self.path_for(place_id, model_id, run_time)
        if not path.exists():
            return False
        path.unlink()
        return True

    @staticmethod
    def read_run(path: Path) -> dict:
        doc = json.loads(Path(path).read_text())
        if doc.get("schema") != STORE_SCHEMA:
            raise ValueError(f"{path}: not a {STORE_SCHEMA} file")
        return doc

    # -- UTC days on the SSD (ticket #59) ---------------------------------------------
    def ssd_days(self, place_id: str) -> list[dt.date]:
        """The UTC days with stored runs on the SSD, oldest first."""
        folder = self.root / place_id
        if not folder.is_dir():
            return []
        days = []
        for p in folder.iterdir():
            try:
                day = dt.date.fromisoformat(p.name)
            except ValueError:
                continue
            if p.is_dir() and any(p.glob("*.json")):
                days.append(day)
        return sorted(days)

    def day_docs(self, place_id: str, day: dt.date) -> list[dict]:
        """Every run stored on the SSD for a UTC day, by file name (model, run time)."""
        folder = self.root / place_id / day.isoformat()
        return [self.read_run(p) for p in sorted(folder.glob("*.json"))]

    def remove_ssd_day(self, place_id: str, day: dt.date) -> int:
        """Remove a UTC day's SSD run files, then its folder if empty (the caller has
        checked the day is safe on ``/data``); returns the number of files removed."""
        folder = self.root / place_id / day.isoformat()
        files = sorted(folder.glob("*.json"))
        for p in files:
            p.unlink()
        try:
            folder.rmdir()
        except OSError:
            log.warning("%s left in place: it holds other files", folder)
        return len(files)

    def runs_on(self, place_id: str, days: Sequence[dt.date]) -> list[dict]:
        """Every stored run of the given UTC days: from the SSD or, for a day no longer
        there, from its store on ``/data``. Unlike :meth:`hours_for`, a NAS that does not
        answer is not passed over: ``StorageUnresponsive`` is raised, because the caller
        (the Paranal check) needs every run or none."""
        on_ssd = set(self.ssd_days(place_id))
        docs: list[dict] = []
        for day in days:
            if day in on_ssd:
                docs += self.day_docs(place_id, day)
            elif self.days is not None:
                what = f"read day store {place_id} {day}"
                content = self.guard.call(what, lambda day=day: self.days.read(place_id, day))
                docs += [] if content is None else list(content.runs)
        return docs

    # -- reading ----------------------------------------------------------------------
    def hours_for(
        self, place_id: str, models: Sequence[Model], hours: Sequence[dt.datetime]
    ) -> PlaceHours:
        """Each model's values for ``hours`` from its newest stored run that can reach
        them (run time no earlier than the first hour less the model's last step), read
        from the SSD or, for a day no longer there, from its store on ``/data``."""
        runs, values = {}, {}
        on_nas: dict[dt.date, tuple[dict, ...]] = {}
        for model in models:
            doc = self._newest_run(place_id, model, hours, on_nas)
            runs[model.id] = None if doc is None else {k: v for k, v in doc.items() if k != "steps"}
            values[model.id] = tuple(_hour_value(doc, model, t) for t in hours)
        return PlaceHours(tuple(hours), runs, values)

    def _newest_run(
        self,
        place_id: str,
        model: Model,
        hours: Sequence[dt.datetime],
        on_nas: dict[dt.date, tuple[dict, ...]],
    ) -> dict | None:
        earliest = hours[0] - dt.timedelta(hours=model.steps_h[-1])
        found = []
        for p in (self.root / place_id).glob(f"*/{model.id}-*.json"):
            stamp = p.name[len(model.id) + 1 : -len(".json")]
            run_time = dt.datetime.strptime(stamp, "%Y%m%dT%HZ").replace(tzinfo=dt.UTC)
            if reaches(run_time, model.steps_h[-1], hours[0]):
                found.append((run_time, p))
        if found:
            return self.read_run(max(found)[1])
        if self.days is None:
            return None
        # Every day only on /data is older than every day still on the SSD (D80), so
        # /data is asked only for a model with no reachable run on the SSD.
        ssd = set(self.ssd_days(place_id))
        day = hours[-1].date()
        while day >= earliest.date():
            if day not in ssd:
                docs = [
                    d
                    for d in self._nas_day(place_id, day, on_nas)
                    if d["model"] == model.id and _run_time(d) >= earliest
                ]
                if docs:
                    return max(docs, key=_run_time)
            day -= dt.timedelta(days=1)
        return None

    def _nas_day(
        self, place_id: str, day: dt.date, on_nas: dict[dt.date, tuple[dict, ...]]
    ) -> tuple[dict, ...]:
        """A day's runs from its store on ``/data`` (none if it has no store, or if the
        NAS does not answer: logged)."""
        if day not in on_nas:
            what = f"read day store {place_id} {day}"
            try:
                content = self.guard.call(what, lambda: self.days.read(place_id, day))
            except StorageUnresponsive as e:
                log.error("%s: its runs are left out this time: %s", what, e)
                content = None
            on_nas[day] = () if content is None else content.runs
        return on_nas[day]


def _run_time(doc: Mapping) -> dt.datetime:
    return dt.datetime.fromisoformat(doc["run_time"].replace("Z", "+00:00"))


def run_step(
    run_time: dt.datetime, steps_expected: Sequence[int], have: Container[int], t: dt.datetime
) -> int | str:
    """The step of a run that holds hour ``t``, or why it has none (F1-1's three
    reasons): ``no_run`` when the run doesn't reach the hour, ``off_step`` between a
    3-hourly model's steps, ``partial`` when the run lacks the step (not fetched or not
    verified; ``have`` holds the steps it has). The one rule the place store and the map
    layers (ticket #65) read a run's hours by."""
    step = (t - run_time) / dt.timedelta(hours=1)
    if not step.is_integer() or not steps_expected[0] <= step <= steps_expected[-1]:
        return "no_run"
    if int(step) not in steps_expected:
        return "off_step"
    return int(step) if int(step) in have else "partial"


def reaches(run_time: dt.datetime, last_step_h: int, first_hour: dt.datetime) -> bool:
    """Whether a run can reach the hours from ``first_hour`` on (its last step is no
    earlier): only such a run is used for them (``PlaceStore.hours_for``)."""
    return run_time >= first_hour - dt.timedelta(hours=last_step_h)


def _hour_value(doc: dict | None, model: Model, t: dt.datetime) -> dict:
    """The stored step for hour ``t``, or why there is none."""
    if doc is None:
        return {"missing": "no_run"}
    by_step = {s["step"]: s for s in doc["steps"]}
    step = run_step(_run_time(doc), doc["steps_expected"], by_step, t)
    return {"missing": step} if isinstance(step, str) else by_step[step]


def write_atomic(path: Path, data: bytes, mode: int = 0o644) -> None:
    """Write ``data`` to ``path``: temp file in the same folder, fsync, chmod, rename,
    then fsync the folder. Nothing is left beside ``path`` on failure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    fsync_dir(path.parent)


class WriteOnceError(FileExistsError):
    """The destination already exists; a file written once is never overwritten."""


def write_once(dest: Path, data: bytes, what: str = "files written once") -> str:
    """Write ``data`` to ``dest`` atomically, refusing to replace anything, and return
    its SHA-256 (``what``: the kind of file, for the refusal's message).

    The bytes go to a temp file in the same folder (fsync, mode 0644 so no reader
    depends on its owner), are read back and checked, and the temp file is then
    hard-linked to ``dest``: ``link`` fails if ``dest`` exists, so even a race can't
    overwrite a file. The folder is fsynced so the new name is durable.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise WriteOnceError(f"{dest} already exists; {what} are never overwritten")
    want = hashlib.sha256(data).hexdigest()
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        got = hashlib.sha256(Path(tmp).read_bytes()).hexdigest()
        if got != want:
            raise OSError(f"{tmp}: read back SHA-256 {got}, wrote {want}")
        try:
            os.link(tmp, dest)
        except FileExistsError as e:
            raise WriteOnceError(f"{dest} already exists; {what} are never overwritten") from e
    finally:
        Path(tmp).unlink(missing_ok=True)
    fsync_dir(dest.parent)
    return want


def fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


__all__ = [
    "PlaceHours",
    "PlaceStore",
    "StoredFile",
    "WriteOnceError",
    "reaches",
    "run_document",
    "run_step",
    "utc_text",
    "write_atomic",
    "write_once",
]
