"""ESO's ambient-conditions archive: Paranal DIMM and MASS, La Silla DIMM, and Paranal's
LHATPRO radiometers' averaged zenith sky temperature (D28, D54, D65, D69, D116).

One fetcher for both tracks: the forecast tick's daily Paranal step (D54 item 8), the
historical calibration's 2021–2025 bulk fetch (roadmap K8) and the cloud observations
(roadmap K10c, one table per radiometer).
"""

from __future__ import annotations

import copy
import csv
import datetime as dt
import fcntl
import hashlib
import json
import logging
import math
import re
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np

from astroseeing.config import load_config
from astroseeing.forecast.http import HttpError, HttpUnavailable, RatePacer
from astroseeing.forecast.store import (
    WriteOnceError as WriteOnceError,  # this module's own name for it
)
from astroseeing.forecast.store import write_once
from astroseeing.manifest import Manifest
from astroseeing.paths import StorageUnresponsive, probe_store

log = logging.getLogger(__name__)

TIME_HEADER = "Date time"
#: What a refused overwrite calls the files this module writes.
RAW_FILES = "raw ESO files"
_CUT = re.compile(r"^# A maximum of (\d+) records were found")
_TOTAL = re.compile(r"^# A total of (\d+) records were found")


class EsoFormatError(ValueError):
    """ESO's answer is not the CSV layout we know; nothing from it is stored."""


class EsoTruncated(EsoFormatError):
    """ESO stopped at ``max_rows_returned``: the answer is incomplete, so it is refused."""


@dataclass(frozen=True)
class Column:
    name: str  # our name in the typed table
    flag: str  # the query form's switch, e.g. "tab_fwhm"
    header: str  # the column name in ESO's CSV answer
    unit: str


@dataclass(frozen=True)
class Qualifier:
    """A fixed constraint sent with every request for a table (``field=value``), e.g. one
    radiometer's ID. ``flag`` switches on the column that carries it, and every row of the
    answer must have ``value`` in the column ``header``, or the answer is refused (D116).
    A ``value`` written ``lo..hi`` (ESO's range syntax) is a numeric range instead: every
    row's value must lie in [lo, hi] (D122)."""

    field: str  # the query form's field, e.g. "lhatpro_id"
    value: str
    flag: str  # the form's switch for the column, e.g. "tab_lhatpro_id"
    header: str  # that column's name in ESO's CSV answer

    @property
    def range(self) -> tuple[float, float] | None:
        if ".." not in self.value:
            return None
        lo, hi = (float(x) for x in self.value.split(".."))
        return lo, hi

    def holds(self, text: str) -> bool:
        """Whether a row's value in this column satisfies the qualifier."""
        rng = self.range
        if rng is None:
            return text.strip() == self.value
        try:
            v = float(text)
        except ValueError:
            return False
        return rng[0] <= v <= rng[1]


@dataclass(frozen=True)
class Table:
    """One ESO query form and the columns we take from it (``configs/eso.yaml``)."""

    key: str
    form: str
    lon_deg: float
    columns: tuple[Column, ...]
    qualifiers: tuple[Qualifier, ...] = ()


def table(key: str) -> Table:
    t = load_config("eso")["tables"][key]
    cols = tuple(
        Column(name, c["flag"], c["header"], c["unit"]) for name, c in t["columns"].items()
    )
    quals = tuple(
        Qualifier(name, str(q["value"]), q["flag"], q["header"])
        for name, q in (t.get("qualifiers") or {}).items()
    )
    return Table(key, t["form"], float(t["lon_deg"]), cols, quals)


def bulk_default() -> list[str]:
    """The tables ``astro eso bulk`` fetches when none are named: ``bulk_default`` in
    ``configs/eso.yaml``, each checked to be a configured table (D116)."""
    c = load_config("eso")
    keys = list(c["bulk_default"])
    unknown = [k for k in keys if k not in c["tables"]]
    if unknown:
        raise ValueError(f"configs/eso.yaml bulk_default names unknown table(s) {unknown}")
    return keys


@dataclass(frozen=True)
class Series:
    """One column's numeric samples; rows where it was missing or non-numeric are left
    out and counted."""

    name: str
    header: str
    unit: str
    times: np.ndarray  # datetime64[s], UTC
    values: np.ndarray  # float64, exactly as ESO wrote them (nothing clipped)
    missing: int
    nonnumeric: int


@dataclass(frozen=True)
class EsoRows:
    """A parsed ESO answer: one :class:`Series` per configured column."""

    table: str
    rows: int  # data rows in the answer
    times: np.ndarray  # datetime64[s] of every row with a readable time and field count
    series: Mapping[str, Series]
    malformed_rows: int  # wrong number of fields: dropped from every column
    bad_times: int  # unreadable time: dropped from every column

    @property
    def duplicate_times(self) -> int:
        """Rows whose time repeats an earlier row's (kept; counted only)."""
        return int(self.times.size - np.unique(self.times).size)

    @property
    def out_of_order_times(self) -> int:
        """Rows earlier than the row before them (kept; counted only)."""
        return int((np.diff(self.times) < np.timedelta64(0, "s")).sum())

    def dropped(self) -> int:
        """Values left out, over all columns (each malformed or bad-time row counts once
        per column)."""
        per_row = (self.malformed_rows + self.bad_times) * len(self.series)
        return per_row + sum(s.missing + s.nonnumeric for s in self.series.values())

    def counts(self) -> dict[str, Any]:
        """Every count, for the log and the manifest."""
        return {
            "rows": self.rows,
            "malformed_rows": self.malformed_rows,
            "bad_times": self.bad_times,
            "duplicate_times": self.duplicate_times,
            "out_of_order_times": self.out_of_order_times,
            "columns": {
                n: {"kept": int(s.values.size), "missing": s.missing, "nonnumeric": s.nonnumeric}
                for n, s in self.series.items()
            },
        }


def parse_csv(tbl: Table, text: str) -> EsoRows:
    """Parse one ESO CSV answer into a typed table.

    The layout is checked first: a ``# A total of N records`` footer, a header with a
    ``Date time`` column (first in most forms; LHATPRO's puts ``Platform`` before it)
    that names every configured column and every qualifier's column, exactly N rows, and
    each qualifier's value in every row. Anything else (an HTML error page, a cut answer,
    a renamed column, another radiometer's rows) raises :class:`EsoFormatError`, so
    nothing is stored from it.
    """
    expected = _record_count(tbl, text)
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    if not lines:
        if expected:
            raise EsoFormatError(f"{tbl.key}: footer says {expected} records but no rows")
        no_times = np.empty(0, "datetime64[s]")
        return EsoRows(tbl.key, 0, no_times, _series(tbl, no_times, [], []), 0, 0)
    reader = csv.reader(lines)
    header = next(reader)
    if TIME_HEADER not in header:
        raise EsoFormatError(f"{tbl.key}: answer has no {TIME_HEADER!r} column; has {header}")
    wanted = [c.header for c in tbl.columns] + [q.header for q in tbl.qualifiers]
    missing = [h for h in wanted if h not in header]
    if missing:
        raise EsoFormatError(f"{tbl.key}: answer lacks column(s) {missing}; has {header}")
    data = list(reader)
    if len(data) != expected:
        raise EsoFormatError(f"{tbl.key}: footer says {expected} records but {len(data)} rows")
    _check_qualifiers(tbl, header, data)
    it = header.index(TIME_HEADER)
    good, times, malformed, bad_times = [], [], 0, 0
    for r in data:
        if len(r) != len(header):
            malformed += 1
            continue
        try:
            t = dt.datetime.fromisoformat(r[it])
        except ValueError:
            bad_times += 1
            continue
        good.append(r)
        if t.tzinfo is not None:  # ESO writes naive UTC; convert any other zone
            t = t.astimezone(dt.UTC).replace(tzinfo=None)
        times.append(np.datetime64(t, "s"))
    t64 = np.array(times, "datetime64[s]")
    rows = EsoRows(tbl.key, len(data), t64, _series(tbl, t64, header, good), malformed, bad_times)
    if rows.dropped() or rows.duplicate_times or rows.out_of_order_times:
        log.warning("%s: values left out or times not in order: %s", tbl.key, rows.counts())
    return rows


def _check_qualifiers(tbl: Table, header: list[str], data: list[list[str]]) -> None:
    """Every row must carry each qualifier's value: an answer holding another radiometer's
    rows (ESO ignoring the qualifier, say) is never filed under this table. Rows with
    the wrong number of fields are not checked: they are dropped from every column and
    counted (``malformed_rows``), so none reaches the table."""
    for q in tbl.qualifiers:
        j = header.index(q.header)
        other = sum(1 for r in data if len(r) == len(header) and not q.holds(r[j]))
        if other:
            how = "outside" if q.range else "other than"
            raise EsoFormatError(
                f"{tbl.key}: {other} rows have {q.header} {how} {q.value!r} "
                f"(asked {q.field}={q.value}); the answer is not this table's alone"
            )


def _record_count(tbl: Table, text: str) -> int:
    for ln in text.splitlines():
        if _CUT.match(ln):
            raise EsoTruncated(f"{tbl.key}: {ln.lstrip('# ').strip()}")
        if m := _TOTAL.match(ln):
            return int(m.group(1))
    raise EsoFormatError(f"{tbl.key}: no '# A total of N records' record count in the answer")


class _Field(Enum):
    MISSING = "missing"  # an empty field
    NONNUMERIC = "nonnumeric"  # not a finite number: text, nan, inf


def _number(text: str) -> float | _Field:
    if not text.strip():
        return _Field.MISSING
    try:
        x = float(text)
    except ValueError:
        return _Field.NONNUMERIC
    return x if math.isfinite(x) else _Field.NONNUMERIC


def _series(tbl: Table, times: np.ndarray, header: list[str], data) -> dict[str, Series]:
    series = {}
    for c in tbl.columns:
        j = header.index(c.header) if data else 0
        keep, vals, missing, nonnumeric = [], [], 0, 0
        for i, r in enumerate(data):
            v = _number(r[j])
            if v is _Field.MISSING:
                missing += 1
            elif v is _Field.NONNUMERIC:
                nonnumeric += 1
            else:
                keep.append(i)
                vals.append(v)
        ts = times[np.array(keep, np.int64)] if keep else np.empty(0, "datetime64[s]")
        series[c.name] = Series(
            c.name, c.header, c.unit, ts, np.array(vals, np.float64), missing, nonnumeric
        )
    return series


# --- spans -------------------------------------------------------------------------


def night_span(evening: dt.date, lon_deg: float) -> tuple[dt.datetime, dt.datetime]:
    """The Night named by ``evening`` at longitude ``lon_deg`` (east-positive): local mean
    solar noon, 12:00 UTC - λ/15 h, to the next (``CONTEXT.md``), floored to whole
    seconds as ESO's times are."""
    noon = dt.datetime(evening.year, evening.month, evening.day, 12, tzinfo=dt.UTC)
    after_noon_s = round(-lon_deg * 240.0, 6)  # 3600 s / 15°; rounded off float noise
    start = noon + dt.timedelta(seconds=math.floor(after_noon_s))
    return start, start + dt.timedelta(days=1)


def month_spans(first: str, last: str) -> list[tuple[str, dt.datetime, dt.datetime]]:
    """(label ``YYYY-MM``, start, end) for each UTC calendar month from ``first`` to
    ``last`` (both ``YYYY-MM``, inclusive)."""
    y, m = (int(x) for x in first.split("-"))
    ly, lm = (int(x) for x in last.split("-"))
    out = []
    while (y, m) <= (ly, lm):
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        out.append(
            (
                f"{y:04d}-{m:02d}",
                dt.datetime(y, m, 1, tzinfo=dt.UTC),
                dt.datetime(ny, nm, 1, tzinfo=dt.UTC),
            )
        )
        y, m = ny, nm
    return out


# --- fetching and storing -----------------------------------------------------------


@dataclass(frozen=True)
class Settings:
    """``configs/eso.yaml``."""

    base_url: str
    store_dir: str
    max_rows: int
    timeout_s: float
    min_interval_s: float
    attempts: int
    spacing_s: float

    @classmethod
    def load(cls) -> Settings:
        c = load_config("eso")
        return cls(
            c["base_url"].rstrip("/"),
            c["store_dir"],
            int(c["max_rows"]),
            float(c["timeout_s"]),
            float(c["min_interval_s"]),
            int(c["retries"]["attempts"]),
            float(c["retries"]["spacing_s"]),
        )


@dataclass(frozen=True)
class FetchRecord:
    """One raw CSV written once, as the manifest records it."""

    table: str
    start: dt.datetime
    end: dt.datetime
    label: str
    purpose: str
    fetch_no: int  # 1 for the first fetch of this table and range, 2 for the next, ...
    url: str
    path: Path
    bytes: int
    sha256: str
    counts: dict
    tries: int
    fetched_at: dt.datetime


@dataclass(frozen=True)
class Fetched:
    """What :meth:`EsoFetcher.fetch` returns: the stored file and its typed table."""

    record: FetchRecord
    rows: EsoRows

    @property
    def path(self) -> Path:
        return self.record.path

    @property
    def sha256(self) -> str:
        return self.record.sha256


@dataclass
class BulkResult:
    fetched: list[FetchRecord]
    skipped: list[tuple[str, str]]  # (table, month) already stored before this run


def _stamp(t: dt.datetime) -> str:
    return t.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def _iso(t: dt.datetime) -> str:
    return t.astimezone(dt.UTC).isoformat(timespec="seconds")


class EsoFetcher:
    """Fetches ESO answers by UTC range and writes each one once under ``root``.

    ``client`` is a ``forecast.http.HttpClient`` (generic User-Agent, one attempt per
    call); ``now``, ``sleep`` and ``monotonic`` are injectable for tests.

    A caller that must never hang (the forecast tick) takes :meth:`bounded`'s copy: by
    default the raw file's write runs on the calling thread and the fetch lock is waited
    for without limit, which a NAS that drops after the probe can hold for ever. The
    bounded copy takes the lock before it asks ESO, so it never sends a request whose
    answer it could not store.
    """

    def __init__(
        self,
        client,
        manifest: Manifest,
        root: Path,
        *,
        settings: Settings | None = None,
        now: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC),
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        probe: Callable[[Path], None] | None = None,
    ):
        self.client = client
        self.manifest = manifest
        self.root = Path(root)
        self.settings = settings or Settings.load()
        self.now, self.sleep, self.monotonic = now, sleep, monotonic
        self.probe = probe or probe_store
        self.pacer = RatePacer(1.0 / self.settings.min_interval_s, monotonic, sleep)
        self.storage_call: Callable[[str, Callable[[], Any]], Any] | None = None
        self.lock_wait_s: float | None = None

    def bounded(
        self, storage_call: Callable[[str, Callable[[], Any]], Any], lock_wait_s: float
    ) -> EsoFetcher:
        """This fetcher with every wait on the store bounded: the raw file's write goes
        through ``storage_call(what, fn)`` (``NasGuard.call``: a NAS that hangs after the
        probe gives ``StorageUnresponsive`` after its timeout, with nothing recorded), and
        the fetch lock is waited for at most ``lock_wait_s`` (then :class:`EsoLockBusy`),
        and it is taken before ESO is asked: with the lock busy no request is sent, so no
        answer is thrown away and there is no try to record (D65 item 8).
        Manifest work stays on the calling thread; the client, the pacer and the manifest
        are shared with this fetcher, and what is written is the same."""
        other = copy.copy(self)
        other.storage_call, other.lock_wait_s = storage_call, lock_wait_s
        return other

    def fetch(
        self,
        table_key: str,
        start: dt.datetime,
        end: dt.datetime,
        *,
        label: str | None = None,
        purpose: str = "adhoc",
    ) -> Fetched:
        _check_span(start, end)
        if end > self.now():
            raise ValueError(
                f"{table_key}: range ends {_iso(end)}, not over yet; a fetch now "
                "would store a partial span"
            )
        tbl = table(table_key)
        self.probe(self.root)  # a dropped NAS hangs instead of failing (AGENTS.md)
        label = label or f"{_stamp(start)}-{_stamp(end)}"
        url = f"{self.settings.base_url}/{tbl.form}/query"
        # a bounded fetcher asks ESO only with the lock in hand (see ``bounded``)
        first = self.lock_wait_s is not None
        with self._lock() if first else nullcontext():
            resp, tries = self._get(tbl, url, self._params(tbl, start, end), start, end)
            fetched_at = self.now().astimezone(dt.UTC).replace(microsecond=0)
            try:
                rows = parse_csv(tbl, _decode(tbl, resp.body))
                _check_range(rows, start, end)
            except EsoFormatError as e:
                self._failed_try(tbl, start, end, f"try {tries}: {e}")
                raise
            self.probe(self.root)  # again: the tries may have taken minutes
            # the number and the manifest row are claimed together
            with nullcontext() if first else self._lock():
                fetch_no = len(self.history(table_key, start, end)) + 1
                name = f"{tbl.key}_{label}_fetch{fetch_no}_{_stamp(fetched_at)}.csv"
                dest = self.root / tbl.key / f"{start.astimezone(dt.UTC):%Y}" / name
                sha = self._write(dest, resp.body)
                rec = FetchRecord(
                    table=tbl.key,
                    start=start,
                    end=end,
                    label=label,
                    purpose=purpose,
                    fetch_no=fetch_no,
                    url=url,
                    path=dest,
                    bytes=len(resp.body),
                    sha256=sha,
                    counts=rows.counts(),
                    tries=tries,
                    fetched_at=fetched_at,
                )
                self._record(rec)
        return Fetched(rec, rows)

    def fetch_night(self, table_key: str, evening: dt.date, *, purpose: str) -> Fetched:
        """Fetch the Night named by ``evening`` at the table's site, labelled
        ``night-<evening>``. The one way to fetch a Night, so its first fetch and its
        re-fetch (D54 item 8) always share a range and number 1, 2, …"""
        start, end = night_span(evening, table(table_key).lon_deg)
        return self.fetch(table_key, start, end, label=f"night-{evening}", purpose=purpose)

    @contextmanager
    def _lock(self) -> Iterator[None]:
        """An exclusive lock beside the manifest (local disk), held while a fetch takes
        its number, writes its file and records it, so two runs (the tick and a manual
        command) can't take the same number."""
        path = Path(self.manifest.path).parent / "eso-fetch.lock"
        with open(path, "a") as f:
            self._take(f, path)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def _take(self, f, path: Path) -> None:
        """Take the fetch lock: waiting as long as it takes, or with ``lock_wait_s`` at
        most that long (another fetch may be hanging on the NAS with the lock held; a
        bounded fetcher takes the lock before its request, so ESO has not been asked)."""
        if self.lock_wait_s is None:
            fcntl.flock(f, fcntl.LOCK_EX)
            return
        deadline = self.monotonic() + self.lock_wait_s
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                if self.monotonic() >= deadline:
                    raise EsoLockBusy(
                        f"{path}: another ESO fetch has held the lock for "
                        f"{self.lock_wait_s:g} s; ESO was not asked"
                    ) from None
                self.sleep(0.1)

    def _write(self, dest: Path, body: bytes) -> str:
        """Write the raw file once; through ``storage_call`` when the fetcher is bounded."""
        if self.storage_call is None:
            return write_once(dest, body, RAW_FILES)
        try:
            return self.storage_call(
                f"write {dest.name}", lambda: write_once(dest, body, RAW_FILES)
            )
        except StorageUnresponsive:
            # the write is left to end on its own: if it does, the file has no manifest
            # row, is never read, and the next fetch takes a new name (its own time)
            log.error("%s: the NAS did not answer the write; the fetch is not recorded", dest)
            raise

    def bulk(self, table_keys: list[str], first: str, last: str) -> BulkResult:
        """Fetch every table for each UTC calendar month from ``first`` to ``last``
        (``YYYY-MM``), skipping a table-month already stored, so a rerun resumes.

        Requests start at least ``min_interval_s`` apart. The first failure stops the
        run (ESO down, or a changed format): what was stored stays recorded, and the
        error is raised for the caller to report.
        """
        spans = month_spans(first, last)
        unfinished = [label for label, _, end in spans if end > self.now()]
        if unfinished:
            raise ValueError(
                f"months not yet over, so their files would be incomplete: {unfinished}"
            )
        result = BulkResult([], [])
        for label, start, end in spans:
            for key in table_keys:
                if self.history(key, start, end):
                    result.skipped.append((key, label))
                    continue
                got = self.fetch(key, start, end, label=label, purpose="bulk")
                result.fetched.append(got.record)
                log.info("%s %s: %d rows -> %s", key, label, got.rows.rows, got.path)
        return result

    def history(self, table_key: str, start: dt.datetime, end: dt.datetime) -> list[FetchRecord]:
        """Every stored fetch of this table and range, oldest first."""
        cur = self.manifest.conn.execute(
            "SELECT * FROM eso_fetches WHERE table_key=? AND start_utc=? AND end_utc=? "
            "ORDER BY fetch_no",
            (table_key, _iso(start), _iso(end)),
        )
        return [_record_from_row(r) for r in cur]

    def last_fetch_at(self, table_key: str) -> dt.datetime | None:
        """When ESO's newest stored answer for this table, of any range, was fetched:
        the last time the reader accepted what ESO sent for it. None before the first."""
        r = self.manifest.conn.execute(
            "SELECT MAX(fetched_at) AS t FROM eso_fetches WHERE table_key=?", (table_key,)
        ).fetchone()
        return None if r["t"] is None else dt.datetime.fromisoformat(r["t"])

    def failed_tries(
        self, table_key: str, start: dt.datetime, end: dt.datetime
    ) -> list[tuple[dt.datetime, str]]:
        """Every failed try for this table and range: (when, error), oldest first."""
        cur = self.manifest.conn.execute(
            "SELECT at, error FROM eso_fetch_tries WHERE table_key=? AND start_utc=? "
            "AND end_utc=? ORDER BY id",
            (table_key, _iso(start), _iso(end)),
        )
        return [(dt.datetime.fromisoformat(r["at"]), r["error"]) for r in cur]

    def _get(
        self, tbl: Table, url: str, params: dict[str, str], start: dt.datetime, end: dt.datetime
    ):
        """GET with D51 item 7's retries: up to ``attempts`` tries, ``spacing_s`` apart,
        for no answer or HTTP 429/5xx. Any other HTTP error ends at once."""
        n = self.settings.attempts
        for attempt in range(1, n + 1):
            self.pacer.wait()
            try:
                return self.client.get(
                    url, params=params, timeout_s=self.settings.timeout_s
                ), attempt
            except HttpError as e:
                self._failed_try(tbl, start, end, f"try {attempt}/{n}: {e}")
                if not _transient(e):
                    raise EsoFetchFailed(f"{tbl.key}: {e} (not retried)") from e
                if attempt == n:
                    raise EsoFetchFailed(f"{tbl.key}: {n} tries failed; last: {e}") from e
                log.warning(
                    "%s: try %d/%d failed (%s); again in %.0f s",
                    tbl.key,
                    attempt,
                    n,
                    e,
                    self.settings.spacing_s,
                )
                self.sleep(self.settings.spacing_s)
        raise AssertionError("unreachable")

    def _failed_try(self, tbl: Table, start: dt.datetime, end: dt.datetime, error: str) -> None:
        with self.manifest.tx() as c:
            c.execute(
                "INSERT INTO eso_fetch_tries (table_key, start_utc, end_utc, at, error) "
                "VALUES (?,?,?,?,?)",
                (tbl.key, _iso(start), _iso(end), _iso(self.now()), error),
            )

    def _params(self, tbl: Table, start: dt.datetime, end: dt.datetime) -> dict[str, str]:
        last = end - dt.timedelta(seconds=1)  # ESO's A..B includes B
        fmt = "%Y-%m-%dT%H:%M:%S"
        p = {
            "wdbo": "csv",
            "start_date": f"{start.astimezone(dt.UTC):{fmt}}..{last.astimezone(dt.UTC):{fmt}}",
        }
        p |= {c.flag: "on" for c in tbl.columns}
        for q in tbl.qualifiers:
            p[q.flag] = "on"
            p[q.field] = q.value
        p["max_rows_returned"] = str(self.settings.max_rows)
        return p

    def _record(self, r: FetchRecord) -> None:
        with self.manifest.tx() as c:
            c.execute(
                "INSERT INTO eso_fetches (table_key, start_utc, end_utc, label, purpose, "
                "fetch_no, url, path, bytes, sha256, counts_json, tries, fetched_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    r.table,
                    _iso(r.start),
                    _iso(r.end),
                    r.label,
                    r.purpose,
                    r.fetch_no,
                    r.url,
                    str(r.path),
                    r.bytes,
                    r.sha256,
                    json.dumps(r.counts, sort_keys=True),
                    r.tries,
                    _iso(r.fetched_at),
                ),
            )


def _check_span(start: dt.datetime, end: dt.datetime) -> None:
    for t in (start, end):
        if t.tzinfo is None or t.utcoffset() is None:
            raise ValueError(f"{t} has no time zone; give UTC times")
        if t.microsecond:
            raise ValueError(f"{t} is not a whole second (ESO's times are)")
    if not start < end:
        raise ValueError(f"empty range: {start} to {end}")


def _check_range(rows: EsoRows, start: dt.datetime, end: dt.datetime) -> None:
    """Every row's time must lie in [start, end): otherwise ESO did not answer what was
    asked (a changed query syntax, say), and the answer must not be filed under it."""
    lo = np.datetime64(start.astimezone(dt.UTC).replace(tzinfo=None), "s")
    hi = np.datetime64(end.astimezone(dt.UTC).replace(tzinfo=None), "s")
    out = int(((rows.times < lo) | (rows.times >= hi)).sum())
    if out:
        raise EsoFormatError(
            f"{rows.table}: {out} rows outside the asked range [{_iso(start)}, {_iso(end)})"
        )


def _decode(tbl: Table, body: bytes) -> str:
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError as e:
        raise EsoFormatError(f"{tbl.key}: answer is not UTF-8 text ({e})") from e


class EsoFetchFailed(RuntimeError):
    """ESO did not answer usefully within the allowed tries; nothing was stored."""


class EsoLockBusy(RuntimeError):
    """Another ESO fetch held the fetch lock for the whole bounded wait: ESO was not
    asked (a later call asks)."""


def _transient(e: HttpError) -> bool:
    return isinstance(e, HttpUnavailable) or e.status == 429 or (e.status or 0) >= 500


def _record_from_row(r) -> FetchRecord:
    return FetchRecord(
        r["table_key"],
        dt.datetime.fromisoformat(r["start_utc"]),
        dt.datetime.fromisoformat(r["end_utc"]),
        r["label"],
        r["purpose"],
        r["fetch_no"],
        r["url"],
        Path(r["path"]),
        r["bytes"],
        r["sha256"],
        json.loads(r["counts_json"]),
        r["tries"],
        dt.datetime.fromisoformat(r["fetched_at"]),
    )


class StoredFileChanged(RuntimeError):
    """A stored raw file no longer has the SHA-256 the manifest recorded."""


def read_stored(rec: FetchRecord) -> EsoRows:
    """The typed table of a stored raw file, after checking it still has the SHA-256 the
    manifest recorded when it was written."""
    data = rec.path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if sha != rec.sha256:
        raise StoredFileChanged(f"{rec.path}: SHA-256 {sha} differs from the recorded {rec.sha256}")
    tbl = table(rec.table)
    return parse_csv(tbl, _decode(tbl, data))
