"""The tick's daily Paranal step (F1 spec Modules 8 and 9; D54 items 8-10; ticket #69,
D90): the ESO fetches, the night records, the panel's file and the weekly report.

Every tick calls :meth:`ParanalCheck.run`; it does something only when something is due:

- **First fetch.** From the first ``eso.fetch_time_utc`` (17:00 UTC) at or after a
  Night's end, the Night's DIMM and MASS rows are fetched through the shared ESO fetcher
  (``download.eso``; one query per table; raw CSVs written once under ``/data``). With
  both stored, the Night is scored and kept on the SSD as **provisional**.
- **Re-fetch.** ``eso.refetch_after_days`` (3) days after that time the Night is fetched
  again, as the fetcher's next, separately named file. With both tables stored again,
  the Night is scored from them and its **final** record written once to ``/data``; it
  takes the provisional one's place and never changes after that.
- **A fetch that fails** is tried again on later ticks: at most ``run_rules.file_retries``
  (5) failed tries per table and Night in a day (counted from the fetch time), at
  least ``retry_spacing_min`` apart (D51 item 7). The tick's fetcher makes one try per
  call, so a tick never waits between tries; and once ESO has not answered, the tick
  asks it nothing more. The Night waits until both tables are stored: it is never
  scored on one. A Night with no final record ``refetch_after_days`` after its re-fetch
  was due is **closed**: logged as an error, left as it is (provisional, or with no
  record) and not fetched again.
- **The forecast side** is read afresh from the place store both times (the SSD or, for
  days already moved, the daily stores on ``/data``), with each step's fetch time from
  the manifest, so the two records of a Night come from the same stored runs.
- **Nights taken up:** from the Night that holds the first forecast run ever seen for
  Paranal's area on; none before the service saw a run.
- **Records the SSD has lost** (or that can no longer be read there) come back: a final
  one from its store on ``/data``, a provisional one (of a closed Night too) built again
  from the stored first fetch, with no request to ESO.
- **The panel's file** is rebuilt when a record, the report or the list of Nights
  without a record changes, and kept on the SSD; the tick puts it in each product set.
  **The weekly report** is written once to ``/data`` by the first tick at or after
  Monday's fetch time that has a record (so the first week's comes with the first
  Night), and its copy on the SSD goes into the product sets for the panel's link.
  ``astro forecast paranal-report`` writes one now, the same way
  (:meth:`ParanalCheck.report_now`). A report is written only from every recorded
  Night: while a record is still missing on the SSD it waits.

Every call to ``/data`` has a timeout (``NasGuard``, which the ESO fetcher's write goes
through here too, and the fetcher's own probe): a NAS that does not answer ends the
step for this tick, and the next tick tries again.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from astroseeing.download import eso
from astroseeing.download.eso import EsoFetcher, Fetched, FetchRecord
from astroseeing.forecast.column import CN2_MODELS
from astroseeing.forecast.paranal.nights import (
    FINAL,
    PROVISIONAL,
    Family,
    NightConflict,
    NightStore,
    build_night,
    content_sha256,
)
from astroseeing.forecast.paranal.panel import (
    PANEL_FILE,
    REPORT_FILE,
    build_panel,
    listed_waiting,
)
from astroseeing.forecast.paranal.report import build_report, write_report
from astroseeing.forecast.paranal.runs import ESO_TABLES, PLACE_ID, StoredRun, step_interval
from astroseeing.forecast.schemas import validate
from astroseeing.forecast.settings import ForecastSettings, Place
from astroseeing.forecast.store import PlaceStore, utc_text, write_atomic
from astroseeing.forecast.store.days import NasGuard
from astroseeing.forecast.tonight.sun import night_start, sun_track
from astroseeing.forecast.verify import ForecastRecords
from astroseeing.manifest import Manifest
from astroseeing.paths import StorageUnresponsive

log = logging.getLogger(__name__)

#: The purposes the tick's fetches are recorded under in the ESO fetcher's manifest rows
#: (D65 item 12).
FIRST_PURPOSE = "nightly"
REFETCH_PURPOSE = "refetch"
#: Stored runs are read from this many UTC days before the Night's evening date on: a
#: run up to 48 h old can reach the Night, and an older one may be its stale primary run.
RUN_DAYS_BEFORE = 3
#: Final Nights put back on the SSD from ``/data`` per tick, after the SSD lost them.
RESTORE_PER_TICK = 40
CLOSED = "closed"
#: Why a Night that is over has no record, as the panel and the report say it.
WAITING = "waiting for ESO's answer"
NOT_IN_TIME = "no ESO answer was stored in time"
_DAY = dt.timedelta(days=1)
#: ``_night``'s answer for a closed Night whose record was built again (its state stays).
_REBUILT = "rebuilt"


class RecordsMissing(RuntimeError):
    """Some recorded Nights have no record on the SSD (lost, not put back yet): a report
    written now would leave them out, and a report is never replaced."""


@dataclass(frozen=True)
class CheckPaths:
    """Where the Paranal check keeps its files."""

    ssd: Path  # /staging/forecast/products/paranal-check (expiring; not served)
    data: Path  # /data/astro/forecast/paranal-check (only ever grows)

    @property
    def nights(self) -> Path:
        return self.ssd / "nights"

    @property
    def panel(self) -> Path:
        return self.ssd / PANEL_FILE

    @property
    def report(self) -> Path:
        """The newest weekly report's copy, for the product sets."""
        return self.ssd / REPORT_FILE

    @property
    def report_meta(self) -> Path:
        return self.ssd / "report.json"

    @property
    def reports(self) -> Path:
        return self.data / "reports"


def files_for_set(paths: CheckPaths) -> dict[str, bytes]:
    """The check's files for a product set, read from the SSD: the panel's file and,
    once there is one, the newest weekly report (nothing before the first Night is
    recorded)."""
    try:
        if not paths.panel.exists():
            return {}
        files = {PANEL_FILE: paths.panel.read_bytes()}
        if paths.report.exists():
            files[REPORT_FILE] = paths.report.read_bytes()
    except OSError:  # the check's files never hold the product set back
        log.exception("the Paranal check's files could not be read: the set goes without them")
        return {}
    return files


class CheckRows:
    """The manifest's rows for the check: each Night's state and each report written."""

    def __init__(self, manifest: Manifest):
        self.manifest = manifest

    def states(self) -> dict[dt.date, str]:
        rows = self.manifest.conn.execute("SELECT night, state FROM forecast_paranal_nights")
        return {dt.date.fromisoformat(r["night"]): r["state"] for r in rows}

    def set(
        self,
        night: dt.date,
        state: str,
        at: dt.datetime,
        *,
        path: Path | None = None,
        nbytes: int | None = None,
        sha256: str | None = None,
        detail: str | None = None,
    ) -> None:
        with self.manifest.tx() as c:
            c.execute(
                "INSERT INTO forecast_paranal_nights (night, state, path, bytes, content_sha256,"
                " detail, recorded_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT(night) DO UPDATE SET"
                " state=excluded.state, path=excluded.path, bytes=excluded.bytes,"
                " content_sha256=excluded.content_sha256, detail=excluded.detail,"
                " recorded_at=excluded.recorded_at",
                (night.isoformat(), state, None if path is None else str(path), nbytes, sha256,
                 detail, at.isoformat(timespec="seconds")),
            )  # fmt: skip

    def report_for(self, week: str) -> str | None:
        r = self.manifest.conn.execute(
            "SELECT path FROM forecast_paranal_reports WHERE week=?", (week,)
        ).fetchone()
        return None if r is None else r["path"]

    def has_report(self, path: Path) -> bool:
        r = self.manifest.conn.execute(
            "SELECT 1 FROM forecast_paranal_reports WHERE path=?", (str(path),)
        ).fetchone()
        return r is not None

    def newest_report(self) -> tuple[Path, dt.datetime] | None:
        """The report written last: its path on ``/data`` and when it was written."""
        r = self.manifest.conn.execute(
            "SELECT path, written_at FROM forecast_paranal_reports"
            " ORDER BY written_at DESC, id DESC LIMIT 1"
        ).fetchone()
        return None if r is None else (Path(r["path"]), dt.datetime.fromisoformat(r["written_at"]))

    def add_report(
        self, week: str | None, path: Path, nbytes: int, sha256: str, at: dt.datetime
    ) -> None:
        with self.manifest.tx() as c:
            c.execute(
                "INSERT INTO forecast_paranal_reports (week, path, bytes, sha256, written_at)"
                " VALUES (?,?,?,?,?)",
                (week, str(path), nbytes, sha256, at.isoformat(timespec="seconds")),
            )


def fetch_time(text: str) -> dt.time:
    """``eso.fetch_time_utc`` ("17:00") as a UTC time of day."""
    return dt.time.fromisoformat(text).replace(tzinfo=dt.UTC)


def first_at_or_after(t: dt.datetime, time_of_day: dt.time) -> dt.datetime:
    """The first moment at ``time_of_day`` (UTC) at or after ``t``."""
    at = dt.datetime.combine(t.astimezone(dt.UTC).date(), time_of_day)
    return at if at >= t else at + _DAY


def last_at_or_before(t: dt.datetime, time_of_day: dt.time) -> dt.datetime:
    """The last moment at ``time_of_day`` (UTC) at or before ``t``."""
    at = dt.datetime.combine(t.astimezone(dt.UTC).date(), time_of_day)
    return at if at <= t else at - _DAY


def night_of(t: dt.datetime, lon_deg: float) -> dt.date:
    """The evening date of the Night (local mean solar noon to the next) that holds ``t``."""
    evening = t.astimezone(dt.UTC).date()
    return evening if t >= night_start(evening, lon_deg) else evening - _DAY


@dataclass(frozen=True)
class NightTimes:
    """When a Night's steps are due (UTC)."""

    end: dt.datetime  # the Night is over (the ESO tables' own Night, whole seconds)
    first_due: dt.datetime
    refetch_due: dt.datetime
    give_up: dt.datetime


@dataclass(frozen=True)
class Scope:
    """The Nights the check covers now."""

    place: Place  # Paranal
    first: dt.date  # the first Night taken up
    last: dt.date  # the newest Night that is over


class ParanalCheck:
    """One tick's Paranal step; ``run`` returns what it did, for the tick's report.

    ``fetcher`` is the shared ESO fetcher (None: nothing is fetched and no Night is
    recorded); here its write to ``/data`` and its lock wait are bounded by ``guard``.
    ``ephemeris`` and ``build`` (the commit and software versions that go into each
    night record) are needed by ``run`` only, not by ``report_now``.
    """

    def __init__(
        self,
        now: dt.datetime,
        settings: ForecastSettings,
        manifest: Manifest,
        store: PlaceStore,
        paths: CheckPaths,
        guard: NasGuard,
        *,
        fetcher: EsoFetcher | None = None,
        ephemeris=None,
        build=None,
    ):
        self.now, self.settings = now, settings
        self.fetcher = None if fetcher is None else fetcher.bounded(guard.call, guard.timeout_s)
        self.manifest, self.store, self.paths = manifest, store, paths
        self.ephemeris, self.build, self.guard = ephemeris, build, guard
        self.rows = CheckRows(manifest)
        self.run_records = ForecastRecords(manifest)
        self.nights = NightStore(paths.nights, paths.data, guard)
        self.errors: list[str] = []
        self._eso_silent = False  # ESO did not answer in this tick: ask nothing more
        self._came_back = False  # a record or the report's copy was put back on the SSD

    # -- the step ---------------------------------------------------------------------
    def run(self) -> dict:
        out: dict[str, Any] = {"nights": [], "errors": self.errors, "panel": False, "report": None}
        scope = self._scope()
        if scope is None:
            return out  # no Paranal in the settings, or no forecast run seen for it yet
        states = self.rows.states()
        try:
            night = scope.first
            while night <= scope.last:
                outcome = self._night(night, states.get(night), scope.place)
                if outcome not in (None, _REBUILT):
                    out["nights"].append({"night": night.isoformat(), "outcome": outcome})
                    states[night] = outcome
                night += _DAY
            self._restore_lost(states)
            out["report"] = self._weekly_report(states, scope)
            self._restore_report_copy()
        except StorageUnresponsive as e:  # tried again next tick
            log.error("Paranal check: the NAS did not answer, the rest waits for the next "
                      "tick: %s", e)  # fmt: skip
            self.errors.append(str(e))
        except RecordsMissing as e:  # the report is written by a later tick
            log.warning("Paranal check: the weekly report waits: %s", e)
            self.errors.append(f"the weekly report waits: {e}")
        except Exception as e:  # restoring or reporting: the Nights' outcomes stand
            log.exception("Paranal check: restoring or reporting failed")
            self.errors.append(repr(e))
        try:
            waiting = self._waiting(states, scope)
            changed = out["nights"] or self._came_back or out["report"]
            if changed or self._panel_lists_other(waiting):
                out["panel"] = self._write_panel(waiting)
        except Exception as e:  # the panel is an extra: the set goes on with the old one
            log.exception("Paranal check: the panel's file was not written")
            self.errors.append(f"the panel's file was not written: {e!r}")
        self.errors += self.nights.set_aside
        return out

    def report_now(self, build) -> str | None:
        """Write a report now, named by the time, and make it the one the panel links
        (``astro forecast paranal-report``); None when no Night is recorded yet, and
        :class:`RecordsMissing` while a recorded Night is not on the SSD. ``build`` is
        the commit and software the report names as its writer. The caller holds the
        tick's lock."""
        scope = self._scope()
        if scope is None:
            return None
        states = self.rows.states()
        name = self._write_report(
            f"paranal-check-{self.now:%Y%m%dT%H%M%SZ}.md", None, states, scope, build
        )
        if name is not None:
            self._write_panel(self._waiting(states, scope))
        return name

    def _scope(self) -> Scope | None:
        """Paranal, the first Night taken up and the newest Night that is over."""
        place = self.settings.places.get(PLACE_ID)
        first = None if place is None else self._first_night(place)
        if place is None or first is None:
            return None
        return Scope(place, first, night_of(self.now, place.lon) - _DAY)

    def _times(self, night: dt.date) -> NightTimes:
        end = max(eso.night_span(night, eso.table(t).lon_deg)[1] for t in ESO_TABLES)
        first_due = first_at_or_after(end, fetch_time(self.settings.eso.fetch_time_utc))
        refetch_due = first_due + self.settings.eso.refetch_after_days * _DAY
        give_up = refetch_due + self.settings.eso.refetch_after_days * _DAY
        return NightTimes(end, first_due, refetch_due, give_up)

    def _first_night(self, place: Place) -> dt.date | None:
        """The Night that holds the first forecast run seen for the place's area."""
        r = self.manifest.conn.execute(
            "SELECT MIN(first_seen_at) AS t FROM forecast_runs WHERE area=?", (place.area,)
        ).fetchone()
        if r is None or r["t"] is None:
            return None
        return night_of(dt.datetime.fromisoformat(r["t"]), place.lon)

    def _night(self, night: dt.date, state: str | None, place: Place) -> str | None:
        """One Night's step, on its own: its new state (``_REBUILT`` for a closed Night
        whose record came back), or None if nothing changed. A failure is logged and
        listed, the other Nights go on, and this one is tried again next tick."""
        if state == FINAL:
            return None
        try:
            if state == CLOSED:
                return _REBUILT if self._rebuild_closed(night, place) else None
            return self._do_due(night, state, place)
        except StorageUnresponsive:
            raise
        except Exception as e:
            log.exception("Paranal check, Night of %s: failed", night)
            self.errors.append(f"{night}: {e!r}")
            return None

    def _do_due(self, night: dt.date, state: str | None, place: Place) -> str | None:
        """Do what is due for a Night that is not final or closed; returns its new state,
        or None if nothing changed (nothing due, or a fetch still to be tried again)."""
        times = self._times(night)
        if self.now < times.first_due:
            return None
        if self.now >= times.give_up:
            detail = (f"no final record by {utc_text(times.give_up)}: ESO's answers were not "
                      f"stored in time; left {state or 'without a record'}")  # fmt: skip
            log.error("Paranal check, Night of %s: closed, %s", night, detail)
            self.rows.set(night, CLOSED, self.now, detail=detail)
            return CLOSED
        final = self.now >= times.refetch_due
        if not final and state == PROVISIONAL and self.nights.ssd_path(night).exists():
            return None  # (a provisional record the SSD lost is built again, below)
        if self.fetcher is None:
            return None  # no ESO fetcher in this tick: nothing can be fetched or read
        fetches = {}
        for table in ESO_TABLES:
            rec = self._stored(table, night, times.refetch_due if final else None)
            if rec is None:
                rec = self._fetch(table, night, REFETCH_PURPOSE if final else FIRST_PURPOSE)
            if rec is not None:
                fetches[table] = rec
        if len(fetches) < len(ESO_TABLES):
            return None  # the Night waits for both tables
        record = self._build(night, place, fetches, FINAL if final else PROVISIONAL)
        if not final:
            self.nights.put_provisional(record)
            self.rows.set(night, PROVISIONAL, self.now, sha256=content_sha256(record))
            log.info("Paranal check, Night of %s: provisional record kept", night)
            return PROVISIONAL
        try:
            result = self.nights.put_final(record)
            detail = result.outcome
        except NightConflict as e:  # a store from an earlier try is there: it stands
            log.error("Paranal check, Night of %s: %s; the store on /data is kept", night, e)
            self.errors.append(str(e))
            result = self.nights.restore(night)
            if result is None:
                raise
            detail = "a store with another record was already there; kept"
        self.rows.set(night, FINAL, self.now, path=result.path, nbytes=result.bytes,
                      sha256=result.content_sha256, detail=detail)  # fmt: skip
        log.info("Paranal check, Night of %s: final record %s (%s)", night, detail, result.path)
        return FINAL

    def _rebuild_closed(self, night: dt.date, place: Place) -> bool:
        """Build a closed Night's provisional record again from the stored first fetches
        when the SSD no longer has it (a closed Night has no copy on ``/data``); False
        when it has one, or when ESO's answers were never both stored."""
        if self.fetcher is None or self.nights.ssd_path(night).exists():
            return False
        fetches = self._first_fetches(night)
        if fetches is None:
            return False
        self.nights.put_provisional(self._build(night, place, fetches, PROVISIONAL))
        self._came_back = True
        log.warning("Paranal check, Night of %s (closed): its provisional record was not on "
                    "the SSD; built again from the stored first fetch", night)  # fmt: skip
        return True

    # -- ESO --------------------------------------------------------------------------
    def _span(self, table: str, night: dt.date) -> tuple[dt.datetime, dt.datetime]:
        return eso.night_span(night, eso.table(table).lon_deg)

    def _stored(self, table: str, night: dt.date, since: dt.datetime | None) -> FetchRecord | None:
        """The Night's stored fetch to score from: its first one or, with ``since`` (the
        time the re-fetch was due), the first one made at or after that."""
        history = self.fetcher.history(table, *self._span(table, night))
        usable = [r for r in history if since is None or r.fetched_at >= since]
        return usable[0] if usable else None

    def _first_fetches(self, night: dt.date) -> dict[str, FetchRecord] | None:
        """Each table's first stored fetch of the Night, or None unless both are stored."""
        fetches = {table: self._stored(table, night, None) for table in ESO_TABLES}
        return None if None in fetches.values() else fetches

    def _fetch(self, table: str, night: dt.date, purpose: str) -> FetchRecord | None:
        """One try to fetch the Night's rows of a table, if the retry rule allows one
        now; None when it does not, or when the try fails (recorded by the fetcher)."""
        if self._eso_silent:
            return None
        rules = self.settings.run_rules
        window = last_at_or_before(self.now, fetch_time(self.settings.eso.fetch_time_utc))
        failed = [t for t, _ in self.fetcher.failed_tries(table, *self._span(table, night))]
        today = [t for t in failed if t >= window]
        if len(today) >= rules.file_retries:
            return None
        if today and self.now - today[-1] < dt.timedelta(minutes=rules.retry_spacing_min):
            return None
        try:
            return self.fetcher.fetch_night(table, night, purpose=purpose).record
        except eso.EsoLockBusy as e:  # another fetch (a manual one) holds the lock
            self._eso_silent = True
            log.error("Paranal check, Night of %s: %s not fetched: %s", night, table, e)
            self.errors.append(f"{table} {night}: {e}")
            return None
        except (eso.EsoFetchFailed, eso.EsoFormatError, eso.WriteOnceError) as e:
            self._eso_silent = isinstance(e, eso.EsoFetchFailed)
            left = rules.file_retries - len(today) - 1
            log.error("Paranal check, Night of %s: fetching %s failed (%d more tries today): "
                      "%s", night, table, left, e)  # fmt: skip
            self.errors.append(f"{table} {night}: {e}")
            return None

    # -- one Night's record -----------------------------------------------------------
    def _build(
        self, night: dt.date, place: Place, fetches: Mapping[str, FetchRecord], status: str
    ) -> dict:
        just_after_noon = night_start(night, place.lon) + dt.timedelta(minutes=1)
        sun = sun_track(place.lat, place.lon, just_after_noon, *self.ephemeris)
        if sun.night != night:
            raise RuntimeError(f"the Sun's track is for the Night of {sun.night}, not {night}")
        days = [night + k * _DAY for k in range(-RUN_DAYS_BEFORE, 2)]
        runs = [
            StoredRun(doc, self._fetched_at(doc["run_id"]))
            for doc in self.store.runs_on(place.id, days)
        ]
        answers = {
            table: Fetched(
                rec, self.guard.call(f"read {rec.path.name}", lambda rec=rec: eso.read_stored(rec))
            )
            for table, rec in fetches.items()
        }
        models = [self.settings.models[m] for m in self.settings.areas[place.area].models]
        return build_night(
            status=status,
            sun=sun,
            place=place,
            eso=answers,
            runs=runs,
            families={m.family: Family(m.id, m.name, step_interval(m.steps_h)) for m in models},
            cn2_models=tuple(CN2_MODELS),
            stale_after_h=self.settings.run_rules.stale_after_h,
            flag_height_difference_m=self.settings.place_heights.flag_published_difference_m,
            provenance={
                "commit": self.build.commit,
                "config_hash": self.settings.config_hash,
                "software": dict(self.build.software),
            },
        )

    def _fetched_at(self, run_id: int) -> dict[int, dt.datetime]:
        """When each step of a run was fetched: the time of its first successful try."""
        return {
            step: min(t.at for t in tries if t.error is None)
            for step, tries in self.run_records.tries(run_id).items()
            if any(t.error is None for t in tries)
        }

    # -- the SSD copies ---------------------------------------------------------------
    def _restore_lost(self, states: Mapping[dt.date, str]) -> None:
        """Put final Nights the SSD no longer has back from ``/data`` (newest first)."""
        have = set(self.nights.on_ssd())
        lost = sorted((d for d, s in states.items() if s == FINAL and d not in have), reverse=True)
        for night in lost[:RESTORE_PER_TICK]:
            if self.nights.restore(night) is not None:
                self._came_back = True
            else:
                log.error("Paranal check, Night of %s: recorded final, but /data has no "
                          "store for it", night)  # fmt: skip
                self.errors.append(f"{night}: recorded final, but /data has no store for it")

    def _restore_report_copy(self) -> None:
        """Put the newest report's copy back on the SSD from ``/data`` when it is not
        there (the SSD lost it, or the tick that wrote the report died before copying)."""
        if self.paths.report.exists() and self.paths.report_meta.exists():
            return
        newest = self.rows.newest_report()
        if newest is None:
            return
        path, written_at = newest
        data = self.guard.call(f"read report {path.name}", path.read_bytes)
        self._keep_report_copy(path.name, data, written_at)
        self._came_back = True

    def _keep_report_copy(self, name: str, data: bytes, written_at: dt.datetime) -> None:
        write_atomic(self.paths.report, data)
        meta = {"file": REPORT_FILE, "name": name, "written_at": utc_text(written_at)}
        write_atomic(self.paths.report_meta, (json.dumps(meta) + "\n").encode())

    def _loaded(self) -> list[dict]:
        """Every record on the SSD that can be read (one that cannot is set aside by the
        night store, and built again like a lost one)."""
        return [r for r in (self.nights.read(d) for d in self.nights.on_ssd()) if r is not None]

    def _missing(self, states: Mapping[dt.date, str]) -> list[dt.date]:
        """The Nights that should have a record on the SSD and have none: provisional
        and final ones, and closed ones whose first fetches are both stored."""
        have = set(self.nights.on_ssd())
        gone = [d for d, s in states.items() if s in (PROVISIONAL, FINAL) and d not in have]
        if self.fetcher is not None:
            gone += [
                d
                for d, s in states.items()
                if s == CLOSED and d not in have and self._first_fetches(d) is not None
            ]
        return sorted(gone)

    # -- the panel and the report --------------------------------------------------------
    def _waiting(self, states: Mapping[dt.date, str], scope: Scope) -> list[dict]:
        """Every Night that is over and has no record, oldest first, with the reason."""
        have = set(self.nights.on_ssd())
        out = []
        night = scope.first
        while night <= scope.last:
            if night not in have:
                closed = states.get(night) == CLOSED
                reason = NOT_IN_TIME if closed else WAITING
                out.append({"night": night.isoformat(), "reason": reason})
            night += _DAY
        return out

    def _panel_lists_other(self, waiting: list[dict]) -> bool:
        """Whether the panel's file on the SSD lists other Nights without a record than
        ``waiting`` (so it is rebuilt when ESO stays silent, too), or cannot be read."""
        try:
            panel = json.loads(self.paths.panel.read_text())
            return (panel["waiting"], panel["waiting_earlier"]) != listed_waiting(waiting)
        except (OSError, ValueError, KeyError):
            return True

    def _report_meta(self) -> dict | None:
        """What the panel says of the newest report's copy; None when there is none."""
        if not (self.paths.report_meta.exists() and self.paths.report.exists()):
            return None
        try:
            return json.loads(self.paths.report_meta.read_text())
        except (OSError, ValueError):
            log.exception("%s could not be read: the panel goes without the report's link",
                          self.paths.report_meta)  # fmt: skip
            return None

    def _write_panel(self, waiting: list[dict]) -> bool:
        records = self._loaded()
        if not records:
            return False
        doc = build_panel(
            records,
            cn2_models=tuple(CN2_MODELS),
            waiting=waiting,
            report=self._report_meta(),
            refetch_after_days=self.settings.eso.refetch_after_days,
        )
        validate(doc)
        data = (json.dumps(doc, indent=1, allow_nan=False) + "\n").encode()
        if not self.paths.panel.exists() or self.paths.panel.read_bytes() != data:
            write_atomic(self.paths.panel, data)
        return True

    def _weekly_report(self, states: Mapping[dt.date, str], scope: Scope) -> str | None:
        """Write this week's report if it is due and not written yet; returns its name."""
        monday = self.now.astimezone(dt.UTC).date()
        monday -= monday.weekday() * _DAY
        due = dt.datetime.combine(monday, fetch_time(self.settings.eso.fetch_time_utc))
        if self.now < due:
            return None
        iso = monday.isocalendar()
        week = f"{iso.year}-W{iso.week:02d}"
        if self.rows.report_for(week) is not None:
            return None
        return self._write_report(f"paranal-check-{week}.md", week, states, scope, self.build)

    def _write_report(
        self, name: str, week: str | None, states: Mapping[dt.date, str], scope: Scope, build
    ) -> str | None:
        """Write a report from every recorded Night once to ``/data`` under ``name``,
        keep its copy for the product sets, and only then record it; None when there is
        no record yet. :class:`RecordsMissing` while a recorded Night is not on the SSD."""
        records = self._loaded()
        if not records:
            return None
        missing = self._missing(states)
        if missing:
            raise RecordsMissing(
                f"{len(missing)} recorded Night(s), {missing[0]} to {missing[-1]}, have no "
                f"record on the SSD yet; the tick puts them back ({RESTORE_PER_TICK} final "
                "ones a tick), and a report is never replaced"
            )
        text = build_report(
            records,
            now=self.now,
            waiting=self._waiting(states, scope),
            written_by=build.commit,
            software=build.software,
            refetch_after_days=self.settings.eso.refetch_after_days,
        )
        data = text.encode()
        path = self.paths.reports / name
        try:
            write_report(data, path, self.guard)
        except eso.WriteOnceError:  # written by an earlier try that did not record it
            log.warning("Paranal report %s is already on /data: kept as it is", path)
            data = self.guard.call(f"read report {name}", path.read_bytes)
        self._keep_report_copy(name, data, self.now)
        if not self.rows.has_report(path):  # last: a try that died before this is redone
            self.rows.add_report(week, path, len(data), hashlib.sha256(data).hexdigest(),
                                 self.now)  # fmt: skip
        log.info("Paranal report written: %s", path)
        return name


__all__ = [
    "CLOSED",
    "FIRST_PURPOSE",
    "REFETCH_PURPOSE",
    "CheckPaths",
    "CheckRows",
    "ParanalCheck",
    "RecordsMissing",
    "files_for_set",
]
