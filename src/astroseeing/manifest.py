"""SQLite manifest: request → file → checksum → verification → ingest (AGENTS.md).

Lives on the local root disk (``~/.local/state/astro/manifest.sqlite``), never on
NFS; opening it on a network filesystem raises. A nightly export copies it to
``/data/astro/manifest-exports`` with the SQLite backup API (atomic rename).

States::

    planned → submitted → downloaded → verified → ingested → raw_deleted
         ↘        ↘            ↘            ↘ failed (with last_error; retry → planned)
                               ↘ measured (purpose "measure": verified, never ingested; #10)

Transitions are compare-and-set (``UPDATE … WHERE state IN (…)``) inside a
transaction, and every transition is appended to the ``events`` table.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from astroseeing.paths import assert_local_filesystem

STATES = (
    "planned",
    "held",  # planned but paused on purpose (astro hold / astro release); never submitted
    "submitted",
    "downloaded",
    "verified",
    "ingested",
    "raw_deleted",
    "failed",
    "cancelled",  # planned or held, then dropped on purpose (astro cancel); never submitted
    "refused",  # verified but not stored: no suitable mask (D18); astro requeue-refused
    "measured",  # a measurement-only request, downloaded and verified; never ingested (#10)
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id              INTEGER PRIMARY KEY,
    key             TEXT NOT NULL UNIQUE,
    dataset         TEXT NOT NULL,
    kind            TEXT NOT NULL,
    region          TEXT NOT NULL,
    period          TEXT NOT NULL,
    request_json    TEXT NOT NULL,
    request_hash    TEXT NOT NULL UNIQUE,
    expected_json   TEXT NOT NULL,
    state           TEXT NOT NULL,
    cds_request_id  TEXT,
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    submitted_at    TEXT,
    cds_started_at  TEXT,
    cds_finished_at TEXT,
    purpose         TEXT NOT NULL DEFAULT 'store'
);
CREATE INDEX IF NOT EXISTS requests_state ON requests(state);
CREATE TABLE IF NOT EXISTS files (
    id               INTEGER PRIMARY KEY,
    request_id       INTEGER NOT NULL REFERENCES requests(id),
    path             TEXT NOT NULL,
    size             INTEGER NOT NULL,
    sha256           TEXT NOT NULL,
    downloaded_at    TEXT NOT NULL,
    download_seconds REAL,
    deleted_at       TEXT
);
CREATE TABLE IF NOT EXISTS verifications (
    id          INTEGER PRIMARY KEY,
    file_id     INTEGER NOT NULL REFERENCES files(id),
    ok          INTEGER NOT NULL,
    report_json TEXT NOT NULL,
    verified_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ingests (
    id              INTEGER PRIMARY KEY,
    file_id         INTEGER NOT NULL REFERENCES files(id),
    store_path      TEXT NOT NULL,
    content_sha256  TEXT,
    ok              INTEGER NOT NULL,
    report_json     TEXT NOT NULL,
    provenance_json TEXT NOT NULL,
    ingested_at     TEXT NOT NULL
);
-- Every submission the CDS refused or failed, and every submit error (D39). The
-- downloader backs off and pauses from these rows, so the limits hold across restarts.
CREATE TABLE IF NOT EXISTS cds_rejections (
    id         INTEGER PRIMARY KEY,
    request_id INTEGER REFERENCES requests(id),
    at         TEXT NOT NULL,
    error      TEXT
);
-- One row: when CDS submissions were paused and why, and the last resume (D39).
CREATE TABLE IF NOT EXISTS cds_control (
    id           INTEGER PRIMARY KEY CHECK (id = 1),
    paused_at    TEXT,
    pause_reason TEXT,
    resumed_at   TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY,
    request_id INTEGER REFERENCES requests(id),
    at         TEXT NOT NULL,
    event      TEXT NOT NULL,
    detail     TEXT
);
"""


#: The forecast track's records (F1 spec Module 2, D51 item 6; ticket #51), kept apart
#: from the CDS tables: the CDS gate, ``run_boxes.sh`` and the download watcher never
#: read them. ``forecast.verify.ForecastRecords`` writes them. Created on every open, so
#: an older manifest gains these tables and nothing else changes. ``forecast_step_tries``
#: holds every try to fetch a run's step, ``forecast_hosts`` each model's host choice
#: (the run rules, ticket #58). ``forecast_alerts`` holds the forecast alerts now active
#: and ``forecast_heartbeat`` the last finished tick (``forecast.alerts``, ticket #61):
#: the heartbeat is the one forecast table the download watcher reads (D82).
#: ``forecast_place_days`` records each per-place daily store written to ``/data`` (D80).
#: ``forecast_paranal_nights`` holds each Night of the Paranal check (provisional, final
#: or closed), ``forecast_paranal_reports`` each report written to ``/data``, and
#: ``forecast_paranal_refused`` each ESO answer the reader refused that still stands: that
#: Night's table is not asked for again until ESO has answered properly (D90).
FORECAST_SCHEMA = """
CREATE TABLE IF NOT EXISTS forecast_runs (
    id                 INTEGER PRIMARY KEY,
    model              TEXT NOT NULL,
    area               TEXT NOT NULL,
    run_time           TEXT NOT NULL,
    first_seen_at      TEXT NOT NULL,
    state              TEXT NOT NULL,
    steps_expected     TEXT NOT NULL,
    steps_verified     TEXT,
    bytes              INTEGER,
    download_seconds   REAL,
    processing_seconds REAL,
    derived_bytes      INTEGER,
    attempts           INTEGER NOT NULL DEFAULT 0,
    last_error         TEXT,
    updated_at         TEXT NOT NULL,
    UNIQUE (model, area, run_time)
);
CREATE TABLE IF NOT EXISTS forecast_files (
    id             INTEGER PRIMARY KEY,
    run_id         INTEGER NOT NULL REFERENCES forecast_runs(id),
    url            TEXT NOT NULL,
    host           TEXT NOT NULL,
    path           TEXT NOT NULL,
    bytes          INTEGER NOT NULL,
    seconds        REAL NOT NULL,
    sha256         TEXT NOT NULL,
    fetched_at     TEXT NOT NULL,
    verified       INTEGER NOT NULL DEFAULT 0,
    raw_deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS forecast_step_tries (
    id     INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES forecast_runs(id),
    step   INTEGER NOT NULL,
    host   TEXT NOT NULL,
    at     TEXT NOT NULL,
    error  TEXT
);
CREATE TABLE IF NOT EXISTS forecast_hosts (
    model              TEXT PRIMARY KEY,
    current            TEXT NOT NULL,
    main_failing_since TEXT,
    switched_at        TEXT,
    updated_at         TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_alerts (
    key        TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    started_at TEXT NOT NULL,
    message    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_heartbeat (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    first_at   TEXT NOT NULL,
    last_at    TEXT NOT NULL,
    no_tick_h  REAL NOT NULL,
    health     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_place_days (
    place          TEXT NOT NULL,
    day            TEXT NOT NULL,
    outcome        TEXT NOT NULL,
    path           TEXT NOT NULL,
    bytes          INTEGER,
    content_sha256 TEXT NOT NULL,
    detail         TEXT,
    recorded_at    TEXT NOT NULL,
    PRIMARY KEY (place, day)
);
CREATE TABLE IF NOT EXISTS forecast_paranal_nights (
    night          TEXT PRIMARY KEY,
    state          TEXT NOT NULL,
    path           TEXT,
    bytes          INTEGER,
    content_sha256 TEXT,
    detail         TEXT,
    recorded_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_paranal_reports (
    id         INTEGER PRIMARY KEY,
    week       TEXT UNIQUE,
    path       TEXT NOT NULL UNIQUE,
    bytes      INTEGER NOT NULL,
    sha256     TEXT NOT NULL,
    written_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_paranal_refused (
    night      TEXT NOT NULL,
    table_key  TEXT NOT NULL,
    refused_at TEXT NOT NULL,
    error      TEXT NOT NULL,
    PRIMARY KEY (night, table_key)
);
"""


#: Point time series from the CDS time-series products (``download.timeseries``, D62).
#: Kept apart from ``requests`` like the forecast tables: those products have their own
#: CDS slot (D29), so the pressure-level downloader, its gate (D39), ``astro status``
#: and the notify watcher never read these. ``ts_stores`` records each per-site store
#: written to ``/data``. Created on every open; older manifests gain them unchanged.
TS_SCHEMA = """
CREATE TABLE IF NOT EXISTS ts_requests (
    id             INTEGER PRIMARY KEY,
    key            TEXT NOT NULL UNIQUE,
    dataset        TEXT NOT NULL,
    site_group     TEXT NOT NULL,
    site           TEXT NOT NULL,
    variable       TEXT NOT NULL,
    short_name     TEXT NOT NULL,
    units          TEXT NOT NULL,
    lon            REAL NOT NULL,
    lat            REAL NOT NULL,
    start_date     TEXT NOT NULL,
    end_date       TEXT NOT NULL,
    request_json   TEXT NOT NULL,
    request_hash   TEXT NOT NULL,
    state          TEXT NOT NULL,
    cds_request_id TEXT,
    attempts       INTEGER NOT NULL DEFAULT 0,
    last_error     TEXT,
    file_path      TEXT,
    file_size      INTEGER,
    file_sha256    TEXT,
    check_json     TEXT,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    submitted_at   TEXT,
    serves_json    TEXT,
    valid_range_json TEXT
);
CREATE INDEX IF NOT EXISTS ts_requests_state ON ts_requests(state);
CREATE TABLE IF NOT EXISTS ts_events (
    id            INTEGER PRIMARY KEY,
    ts_request_id INTEGER REFERENCES ts_requests(id),
    at            TEXT NOT NULL,
    event         TEXT NOT NULL,
    detail        TEXT
);
CREATE TABLE IF NOT EXISTS ts_stores (
    id             INTEGER PRIMARY KEY,
    site_group     TEXT NOT NULL,
    site           TEXT NOT NULL,
    short_name     TEXT NOT NULL,
    start_date     TEXT NOT NULL,
    end_date       TEXT NOT NULL,
    path           TEXT NOT NULL UNIQUE,
    content_sha256 TEXT NOT NULL,
    request_ids    TEXT NOT NULL,
    written_at     TEXT NOT NULL
);
"""


#: Raw GRIB copied to the write-once archive on the NAS (``rawarchive``, D55 item 7, D64).
#: One row per archived file: where it went, its size and SHA-256 (the manifest's own
#: checksum, which the copy was verified against), whether it was copied by this
#: command or found already there, and when the /staging copy was removed (NULL while
#: it is kept, e.g. a measurement file). Created on every open; older manifests gain
#: it unchanged.
ARCHIVE_SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_archives (
    id                 INTEGER PRIMARY KEY,
    request_id         INTEGER NOT NULL REFERENCES requests(id),
    file_id            INTEGER NOT NULL UNIQUE REFERENCES files(id),
    archive_path       TEXT NOT NULL UNIQUE,
    size               INTEGER NOT NULL,
    sha256             TEXT NOT NULL,
    outcome            TEXT NOT NULL,
    archived_at        TEXT NOT NULL,
    staging_deleted_at TEXT
);
"""


#: ESO ambient-conditions fetches (``download.eso``, D65): one ``eso_fetches`` row per
#: raw CSV written once under ``validation/eso-asm/`` (D54 item 8), and one
#: ``eso_fetch_tries`` row per failed try. Kept apart from the CDS tables: the CDS gate,
#: ``astro status`` and the download watcher never read them. Created on every open.
ESO_SCHEMA = """
CREATE TABLE IF NOT EXISTS eso_fetches (
    id          INTEGER PRIMARY KEY,
    table_key   TEXT NOT NULL,
    start_utc   TEXT NOT NULL,
    end_utc     TEXT NOT NULL,
    label       TEXT NOT NULL,
    purpose     TEXT NOT NULL,
    fetch_no    INTEGER NOT NULL,
    url         TEXT NOT NULL,
    path        TEXT NOT NULL UNIQUE,
    bytes       INTEGER NOT NULL,
    sha256      TEXT NOT NULL,
    counts_json TEXT NOT NULL,
    tries       INTEGER NOT NULL,
    fetched_at  TEXT NOT NULL,
    UNIQUE (table_key, start_utc, end_utc, fetch_no)
);
CREATE TABLE IF NOT EXISTS eso_fetch_tries (
    id        INTEGER PRIMARY KEY,
    table_key TEXT NOT NULL,
    start_utc TEXT NOT NULL,
    end_utc   TEXT NOT NULL,
    at        TEXT NOT NULL,
    error     TEXT NOT NULL
);
"""


#: GLO-30 tiles kept for the historical track's site heights (``terrain.sites``,
#: ticket #130, D114): one ``terrain_tiles`` row per tile written once under the NAS
#: terrain folder, and one ``terrain_tile_lists`` row per fetch of the bucket's
#: ``tileList.txt``. Created on every open; older manifests gain them unchanged.
TERRAIN_SCHEMA = """
CREATE TABLE IF NOT EXISTS terrain_tiles (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    url        TEXT NOT NULL,
    path       TEXT NOT NULL UNIQUE,
    bytes      INTEGER NOT NULL,
    etag       TEXT NOT NULL,
    sha256     TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS terrain_tile_lists (
    id         INTEGER PRIMARY KEY,
    url        TEXT NOT NULL,
    bytes      INTEGER NOT NULL,
    sha256     TEXT NOT NULL,
    tiles      INTEGER NOT NULL,
    fetched_at TEXT NOT NULL
);
"""


#: Event detail that marks a job the CDS lost (expired, deleted, HTTP 404).
LOST_PREFIX = "lost at the CDS"


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


class StateError(RuntimeError):
    """A transition was attempted from an unexpected state (lost a race or a bug)."""


@dataclass
class Request:
    id: int
    key: str
    dataset: str
    kind: str
    region: str
    period: str
    request: dict[str, Any]
    request_hash: str
    expected: dict[str, Any]
    state: str
    cds_request_id: str | None
    attempts: int
    last_error: str | None
    purpose: str = "store"

    @classmethod
    def from_row(cls, r: sqlite3.Row) -> Request:
        return cls(
            id=r["id"],
            key=r["key"],
            dataset=r["dataset"],
            kind=r["kind"],
            region=r["region"],
            period=r["period"],
            request=json.loads(r["request_json"]),
            request_hash=r["request_hash"],
            expected=json.loads(r["expected_json"]),
            state=r["state"],
            cds_request_id=r["cds_request_id"],
            attempts=r["attempts"],
            last_error=r["last_error"],
            purpose=r["purpose"],
        )


class Manifest:
    def __init__(self, path: Path, allow_network_fs: bool = False):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not allow_network_fs:
            assert_local_filesystem(path.parent)
        self.path = path
        self.conn = sqlite3.connect(path, timeout=60, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=60000")
        self.conn.executescript(
            SCHEMA + FORECAST_SCHEMA + TS_SCHEMA + ESO_SCHEMA + ARCHIVE_SCHEMA + TERRAIN_SCHEMA
        )
        self._upgrade()

    def _upgrade(self) -> None:
        """Add columns that manifests created by older versions lack (rows untouched).

        On the CT several services open the manifest at once, so the check and the
        ALTER run in one exclusive transaction: a second process waits, then finds the
        column already there.
        """
        with self.tx() as c:
            cols = {r["name"] for r in c.execute("PRAGMA table_info(requests)")}
            if "purpose" not in cols:  # measurement-only requests (#10)
                c.execute("ALTER TABLE requests ADD COLUMN purpose TEXT NOT NULL DEFAULT 'store'")
            # Point groups (D113): the sites a time-series point serves, and the range
            # outside which its values are counted. NULL on rows planned before them.
            ts_cols = {r["name"] for r in c.execute("PRAGMA table_info(ts_requests)")}
            for col in ("serves_json", "valid_range_json"):
                if col not in ts_cols:
                    c.execute(f"ALTER TABLE ts_requests ADD COLUMN {col} TEXT")

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        else:
            self.conn.execute("COMMIT")

    # --- requests ---------------------------------------------------------------
    def add_request(self, spec) -> int:
        """Insert a request (from ``download.requests.RequestSpec``); idempotent.

        Re-adding the identical request returns the existing id. Re-using a key for
        a *different* request raises instead of silently replacing it.
        """
        spec.check_cost_limit()  # never queue what the CDS would refuse (D23, D63)
        req = spec.cds_request()
        h = spec.request_hash()
        now = utcnow()
        with self.tx() as c:
            row = c.execute(
                "SELECT id, request_hash FROM requests WHERE key=?", (spec.key,)
            ).fetchone()
            if row is not None:
                if row["request_hash"] != h:
                    raise ValueError(f"key {spec.key} already used by a different request")
                return int(row["id"])
            cur = c.execute(
                "INSERT INTO requests (key, dataset, kind, region, period, request_json,"
                " request_hash, expected_json, state, created_at, updated_at, purpose)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    spec.key,
                    spec.dataset,
                    spec.kind,
                    spec.region,
                    spec.period_label,
                    json.dumps(req, sort_keys=True),
                    h,
                    json.dumps(spec.expected(), sort_keys=True),
                    "planned",
                    now,
                    now,
                    getattr(spec, "purpose", "store"),
                ),
            )
            rid = int(cur.lastrowid)
            c.execute(
                "INSERT INTO events (request_id, at, event) VALUES (?,?,?)", (rid, now, "planned")
            )
            return rid

    def overlapping_keys(self, spec) -> list[str]:
        """Keys of other live (not cancelled) requests of the same kind and region that
        already cover one of ``spec``'s dates (D63).

        Keys are unique, but a monthly and a three-month plan of one region would still put
        the same day in two stores; planning refuses that instead.
        """
        days = {d.isoformat() for d in spec.dates}
        rows = self.conn.execute(
            "SELECT key, expected_json FROM requests"
            " WHERE kind=? AND region=? AND key<>? AND state<>'cancelled' ORDER BY id",
            (spec.kind, spec.region, spec.key),
        ).fetchall()
        return [
            r["key"]
            for r in rows
            if days.intersection(t[:10] for t in json.loads(r["expected_json"])["times"])
        ]

    def get(self, request_id: int) -> Request:
        r = self.conn.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
        if r is None:
            raise KeyError(request_id)
        return Request.from_row(r)

    def by_state(self, *states: str, limit: int | None = None) -> list[Request]:
        q = f"SELECT * FROM requests WHERE state IN ({','.join('?' * len(states))}) ORDER BY id"
        if limit is not None:  # LIMIT 0 means none (an earlier `if limit:` made it "all")
            q += f" LIMIT {max(0, int(limit))}"
        return [Request.from_row(r) for r in self.conn.execute(q, states)]

    def counts(self) -> dict[str, int]:
        rows = self.conn.execute("SELECT state, COUNT(*) n FROM requests GROUP BY state")
        return {r["state"]: r["n"] for r in rows}

    def transition(
        self,
        request_id: int,
        from_states: Iterable[str],
        to_state: str,
        detail: str | None = None,
        increment_attempts: bool = False,
        **fields: Any,
    ) -> None:
        with self.tx() as c:
            self._transition(
                c, request_id, from_states, to_state, detail, increment_attempts, fields
            )

    def _transition(
        self,
        c: sqlite3.Connection,
        request_id: int,
        from_states: Iterable[str],
        to_state: str,
        detail: str | None,
        increment_attempts: bool,
        fields: dict[str, Any],
    ) -> None:
        """Compare-and-set state change plus event row; caller holds the transaction."""
        if to_state not in STATES:
            raise ValueError(to_state)
        from_states = tuple(from_states)
        now = utcnow()
        sets = "".join(f", {k}=?" for k in fields)
        if increment_attempts:
            sets += ", attempts = attempts + 1"
        placeholders = ",".join("?" * len(from_states))
        sql = (
            f"UPDATE requests SET state=?, updated_at=?{sets}"
            f" WHERE id=? AND state IN ({placeholders})"
        )
        cur = c.execute(sql, (to_state, now, *fields.values(), request_id, *from_states))
        if cur.rowcount != 1:
            state = c.execute("SELECT state FROM requests WHERE id=?", (request_id,)).fetchone()
            raise StateError(
                f"request {request_id}: expected {from_states}, found {state and state[0]}"
            )
        c.execute(
            "INSERT INTO events (request_id, at, event, detail) VALUES (?,?,?,?)",
            (request_id, now, to_state, detail),
        )

    def fail(self, request_id: int, from_states: Iterable[str], error: str) -> None:
        self.transition(
            request_id,
            from_states,
            "failed",
            detail=error,
            increment_attempts=True,
            last_error=error,
        )

    def hold(self, key_prefix: str) -> int:
        """Pause planned requests whose key starts with ``key_prefix``; returns how many.

        Held requests are never submitted until :meth:`release`d. Only ``planned``
        requests can be held, so nothing already at the CDS is affected.
        """
        n = 0
        for r in self.by_state("planned"):
            if r.key.startswith(key_prefix):
                self.transition(r.id, ["planned"], "held", detail=f"hold {key_prefix}")
                n += 1
        return n

    def release(self, key_prefix: str) -> int:
        """Move held requests whose key starts with ``key_prefix`` back to planned."""
        n = 0
        for r in self.by_state("held"):
            if r.key.startswith(key_prefix):
                self.transition(r.id, ["held"], "planned", detail=f"release {key_prefix}")
                n += 1
        return n

    def cancel(self, key_prefix: str, reason: str) -> int:
        """Drop planned or held requests whose key starts with ``key_prefix``."""
        n = 0
        for r in self.by_state("planned", "held"):
            if r.key.startswith(key_prefix):
                self.transition(r.id, ["planned", "held"], "cancelled", detail=reason)
                n += 1
        return n

    def requeue_refused(self, key_prefix: str) -> int:
        """Move refused requests back to verified (e.g. once a mask exists for them)."""
        n = 0
        for r in self.by_state("refused"):
            if r.key.startswith(key_prefix):
                self.transition(r.id, ["refused"], "verified", detail="requeued")
                n += 1
        return n

    def retry_failed(self, max_attempts: int = 5) -> int:
        """Move failed requests with attempts < max back to planned; returns how many."""
        n = 0
        for r in self.by_state("failed"):
            if r.attempts < max_attempts:
                self.transition(r.id, ["failed"], "planned", detail="retry", cds_request_id=None)
                n += 1
        return n

    def lost_count(self, request_id: int) -> int:
        """How many times the CDS lost this request's job (D34; bounded by D39)."""
        row = self.conn.execute(
            "SELECT COUNT(*) FROM events WHERE request_id=? AND detail LIKE ?",
            (request_id, f"{LOST_PREFIX}%"),
        ).fetchone()
        return int(row[0])

    # --- CDS rejections and pause (D39) ------------------------------------------
    def record_rejection(self, request_id: int | None, error: str, at: str | None = None) -> None:
        at = at or utcnow()
        with self.tx() as c:
            c.execute(
                "INSERT INTO cds_rejections (request_id, at, error) VALUES (?,?,?)",
                (request_id, at, error),
            )
            c.execute(
                "INSERT INTO events (request_id, at, event, detail) VALUES (?,?,?,?)",
                (request_id, at, "cds_rejection", error[:500]),
            )

    def rejections_since(self, since: str) -> list[str]:
        """Times (ISO, oldest first) of rejections after ``since`` and after the last resume."""
        resumed = self.cds_control().get("resumed_at") or ""
        rows = self.conn.execute(
            "SELECT at FROM cds_rejections WHERE at > ? AND at >= ? ORDER BY at",
            (since, resumed),
        )
        return [r["at"] for r in rows]

    def cds_control(self) -> dict[str, Any]:
        r = self.conn.execute("SELECT * FROM cds_control WHERE id=1").fetchone()
        return dict(r) if r else {}

    def pause_cds(self, reason: str, at: str | None = None) -> None:
        """Stop all CDS submissions until :meth:`resume_cds` (``astro cds-resume``)."""
        at = at or utcnow()
        with self.tx() as c:
            c.execute(
                "INSERT INTO cds_control (id, paused_at, pause_reason) VALUES (1,?,?)"
                " ON CONFLICT(id) DO UPDATE SET paused_at=excluded.paused_at,"
                " pause_reason=excluded.pause_reason",
                (at, reason),
            )
            c.execute(
                "INSERT INTO events (request_id, at, event, detail) VALUES (NULL,?,?,?)",
                (at, "cds_paused", reason),
            )

    def resume_cds(self, reason: str, at: str | None = None) -> None:
        """Allow submissions again; rejections before now no longer count (D39)."""
        at = at or utcnow()
        with self.tx() as c:
            c.execute(
                "INSERT INTO cds_control (id, resumed_at) VALUES (1,?)"
                " ON CONFLICT(id) DO UPDATE SET paused_at=NULL, pause_reason=NULL,"
                " resumed_at=excluded.resumed_at",
                (at,),
            )
            c.execute(
                "INSERT INTO events (request_id, at, event, detail) VALUES (NULL,?,?,?)",
                (at, "cds_resumed", reason),
            )

    # --- files, verification, ingest ---------------------------------------------
    def add_file(
        self, request_id: int, path: Path, size: int, sha256: str, seconds: float | None
    ) -> int:
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO files (request_id, path, size, sha256, downloaded_at,"
                " download_seconds) VALUES (?,?,?,?,?,?)",
                (request_id, str(path), size, sha256, utcnow(), seconds),
            )
            return int(cur.lastrowid)

    def current_file(self, request_id: int) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM files WHERE request_id=? AND deleted_at IS NULL"
            " ORDER BY id DESC LIMIT 1",
            (request_id,),
        ).fetchone()

    def add_verification(self, file_id: int, ok: bool, report: dict[str, Any]) -> int:
        cur = self.conn.execute(
            "INSERT INTO verifications (file_id, ok, report_json, verified_at) VALUES (?,?,?,?)",
            (file_id, int(ok), json.dumps(report, sort_keys=True, default=str), utcnow()),
        )
        return int(cur.lastrowid)

    def add_ingest(
        self,
        file_id: int,
        store_path: Path,
        ok: bool,
        report: dict,
        provenance: dict,
        content_sha256: str | None,
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO ingests (file_id, store_path, content_sha256, ok, report_json,"
            " provenance_json, ingested_at) VALUES (?,?,?,?,?,?,?)",
            (
                file_id,
                str(store_path),
                content_sha256,
                int(ok),
                json.dumps(report, sort_keys=True, default=str),
                json.dumps(provenance, sort_keys=True, default=str),
                utcnow(),
            ),
        )
        return int(cur.lastrowid)

    def mark_raw_deleted(self, request_id: int, file_id: int, detail: str) -> None:
        """Record a deleted raw file and move ingested → raw_deleted in one transaction."""
        with self.tx() as c:
            c.execute(
                "UPDATE files SET deleted_at=? WHERE id=? AND deleted_at IS NULL",
                (utcnow(), file_id),
            )
            self._transition(c, request_id, ("ingested",), "raw_deleted", detail, False, {})

    def latest_file(self, request_id: int) -> sqlite3.Row | None:
        """Most recent file row for a request, deleted or not."""
        return self.conn.execute(
            "SELECT * FROM files WHERE request_id=? ORDER BY id DESC LIMIT 1", (request_id,)
        ).fetchone()

    # --- raw GRIB archive (D64) ----------------------------------------------------
    def current_files(self) -> list[sqlite3.Row]:
        """Each request's newest file row that isn't marked deleted, with the request's
        key, kind, region, period and state (``rid``/``fid`` are the two ids)."""
        return self.conn.execute(
            "SELECT r.id rid, r.key, r.kind, r.region, r.period, r.state, f.id fid, f.path,"
            " f.size, f.sha256 FROM files f JOIN requests r ON r.id = f.request_id"
            " WHERE f.deleted_at IS NULL"
            " AND f.id = (SELECT MAX(id) FROM files WHERE request_id = r.id) ORDER BY r.id"
        ).fetchall()

    def raw_archive(self, file_id: int) -> sqlite3.Row | None:
        """The archive record of a file row, if it was archived."""
        return self.conn.execute(
            "SELECT * FROM raw_archives WHERE file_id=?", (file_id,)
        ).fetchone()

    def record_raw_archive(
        self, request_id: int, file_id: int, path: Path, size: int, sha256: str, outcome: str
    ) -> None:
        """Record a verified archive copy of a file (``copied`` or ``present``).

        Idempotent for the same file, path and checksum; anything else already recorded
        for that file or path raises instead of being replaced.
        """
        if outcome not in ("copied", "present"):
            raise ValueError(outcome)
        now = utcnow()
        with self.tx() as c:
            row = c.execute(
                "SELECT * FROM raw_archives WHERE file_id=? OR archive_path=?",
                (file_id, str(path)),
            ).fetchone()
            if row is not None:
                same = (row["file_id"], row["archive_path"], row["sha256"]) == (
                    file_id, str(path), sha256,
                )  # fmt: skip
                if not same:
                    raise ValueError(
                        f"file {file_id} -> {path}: conflicts with archive record {dict(row)}"
                    )
                return
            c.execute(
                "INSERT INTO raw_archives (request_id, file_id, archive_path, size, sha256,"
                " outcome, archived_at) VALUES (?,?,?,?,?,?,?)",
                (request_id, file_id, str(path), size, sha256, outcome, now),
            )
            c.execute(
                "INSERT INTO events (request_id, at, event, detail) VALUES (?,?,?,?)",
                (request_id, now, "raw_archived", f"{outcome}: {path}"),
            )

    def mark_staging_deleted_after_archive(
        self, request_id: int, file_id: int, detail: str
    ) -> None:
        """Record that a file's /staging copy is gone, its archive copy being verified.

        In one transaction: the file row is marked deleted, the archive record gets its
        ``staging_deleted_at``, and an ``ingested`` request moves to ``raw_deleted``
        (a ``measured`` request keeps its terminal state; the event still records it).
        """
        now = utcnow()
        with self.tx() as c:
            cur = c.execute(
                "UPDATE raw_archives SET staging_deleted_at=? WHERE file_id=?"
                " AND staging_deleted_at IS NULL",
                (now, file_id),
            )
            if cur.rowcount != 1:
                raise StateError(f"file {file_id}: no archive record awaiting deletion")
            c.execute(
                "UPDATE files SET deleted_at=? WHERE id=? AND deleted_at IS NULL", (now, file_id)
            )
            state = c.execute("SELECT state FROM requests WHERE id=?", (request_id,)).fetchone()
            if state and state[0] == "ingested":
                self._transition(c, request_id, ("ingested",), "raw_deleted", detail, False, {})
            else:
                c.execute(
                    "INSERT INTO events (request_id, at, event, detail) VALUES (?,?,?,?)",
                    (request_id, now, "staging_deleted", detail),
                )

    def archive_event(self, request_id: int, event: str, detail: str) -> None:
        """Log an archive problem (a refusal) against a request; no state change."""
        self.conn.execute(
            "INSERT INTO events (request_id, at, event, detail) VALUES (?,?,?,?)",
            (request_id, utcnow(), event, detail[:1000]),
        )

    # --- export ------------------------------------------------------------------
    def export(self, dest_dir: Path) -> Path:
        """Consistent copy via the SQLite backup API, written to a temp name then renamed.

        Never overwrites: each export gets a new timestamped name.
        """
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
        final = dest_dir / f"manifest-{stamp}.sqlite"
        if final.exists():
            raise FileExistsError(final)
        # Back up to the local state directory first so SQLite never takes locks on
        # the (possibly NFS) destination, then byte-copy, fsync and rename there.
        local = self.path.parent / f".export-{stamp}-{os.getpid()}.sqlite"
        dst = sqlite3.connect(local)
        try:
            self.conn.backup(dst)
        finally:
            dst.close()
        tmp = dest_dir / f".{final.name}.tmp-{os.getpid()}"
        try:
            shutil.copyfile(local, tmp)
            with open(tmp, "rb") as f:
                os.fsync(f.fileno())
            os.rename(tmp, final)
        finally:
            local.unlink(missing_ok=True)
        return final
