"""GLO-30 tiles for a list of sites, kept on the NAS, and each site's height (ticket #130;
spec #128 Implementation Decision 2; D59 item 4, D69 item 8; choices in D114).

- :meth:`SiteTiles.fetch` ("fetch the tiles these sites need") fetches every tile the
  sites' nearest postings lie in, checks it against the bucket's checksum and its
  layout, writes it once under the NAS terrain folder and records it in the manifest.
  It answers per tile: ``stored``, ``already stored`` or ``missing`` (not in the
  bucket's ``tileList.txt``, which is fetched, checked and recorded on every run).
- :meth:`SiteTiles.height` ("height of this site") reads the height at the posting
  nearest a site from its stored, recorded tile, after checking the file's SHA-256
  against the manifest. It never downloads.

Both use the forecast's checked download and tile reader (``terrain.glo30``, D75), so
a height read here equals the forecast's place lookup at the same coordinates.
"""

from __future__ import annotations

import hashlib
import logging
import re
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from astroseeing.forecast.http import HttpClient, HttpError
from astroseeing.forecast.store import WriteOnceError, write_once
from astroseeing.manifest import Manifest, utcnow
from astroseeing.paths import probe_store
from astroseeing.terrain.glo30 import (
    Tile,
    TileFetchError,
    TileId,
    fetch_checked,
    read_height,
)
from astroseeing.terrain.landmask import sha256_file

log = logging.getLogger(__name__)

_NAME = re.compile(r"Copernicus_DSM_COG_10_[NS]\d{2}_00_[EW]\d{3}_00_DEM")


class TerrainError(RuntimeError):
    """A tile or a site height could not be fetched, stored or read; what was already
    stored and recorded stays as it was."""


class MissingTiles(TerrainError):
    """Needed tiles that are not in the bucket's tile list (``outcomes`` names them)."""

    def __init__(self, outcomes: list[TileOutcome]):
        self.outcomes = outcomes
        super().__init__("\n".join(o.message or o.tile for o in outcomes))


class TileNotStored(TerrainError):
    """A site's tile has not been fetched and recorded, so its height can't be read."""


class StoredTileRefused(TerrainError):
    """The file at a tile's path is not the one recorded (or has no record); it is left
    exactly as it is."""


@dataclass(frozen=True)
class Site:
    """A site: its key (``<group>/<site>`` in ``configs/sites.yaml``), position and the
    published elevation, if there is one."""

    key: str
    lat: float
    lon: float
    published_m: float | None = None
    #: Where the position comes from when it is the observatory's own, not the paper's
    #: (``observatory_position`` in ``configs/sites.yaml``, D121); None for the paper's.
    position_source: str | None = None


@dataclass
class TileOutcome:
    """What :meth:`SiteTiles.fetch` did for one tile."""

    tile: str  # the tile's name
    status: str  # "stored", "already stored" or "missing"
    sites: tuple[str, ...]  # the sites that need it
    sha256: str | None = None  # of the stored file; None when missing
    message: str | None = None  # for a missing tile: what it can mean


@dataclass(frozen=True)
class SiteHeight:
    """One site's GLO-30 height and exactly where it was read."""

    site: str
    metres: float  # above the EGM2008 geoid; GLO-30 is a surface model
    tile: str
    sha256: str  # of the stored tile file, as recorded
    row: int  # the posting read, in its tile
    col: int
    lat: float  # the posting's position
    lon: float
    record_id: int  # the tile's row in the manifest's ``terrain_tiles``


@dataclass
class _Run:
    """One fetch run's tiles, so two sites in one tile cost one download."""

    listed: frozenset[str]
    outcomes: dict[str, TileOutcome] = field(default_factory=dict)


class _NotListed(Exception):
    def __init__(self, tile: TileId):
        self.tile = tile


class SiteTiles:
    """The GLO-30 tiles the sites need, written once under ``root`` (on the NAS).

    ``probe(path)`` checks the NAS answers (default :func:`astroseeing.paths.probe_store`,
    a ``stat`` in a child process with a timeout): it runs before anything is fetched
    or read and again before each write, so a hung NAS stops the run with
    ``StorageUnresponsive`` instead of hanging it. Downloads go to a temporary folder
    under ``staging`` (local disk) and are removed.
    """

    def __init__(
        self,
        *,
        root: Path,
        manifest: Manifest,
        http: HttpClient,
        dem_url: str,
        staging: Path,
        tile_list_url: str | None = None,
        probe: Callable[[Path], None] | None = None,
        now: Callable[[], str] = utcnow,
    ):
        self.root = Path(root)
        self.manifest = manifest
        self.http = http
        self.dem_url = dem_url.rstrip("/")
        self.tile_list_url = tile_list_url or f"{self.dem_url}/tileList.txt"
        self.staging = Path(staging)
        self.probe = probe or probe_store
        self.now = now

    # -- fetching ------------------------------------------------------------------
    def fetch(self, sites: Iterable[Site]) -> list[TileOutcome]:
        """Fetch the tiles ``sites`` need; one outcome per tile, in the order first
        needed. Tiles already stored are checked against the manifest and not asked for
        again. A tile missing from the bucket's list is reported, not fetched."""
        self.probe(self.root)
        run = _Run(self._tile_list())
        self.staging.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.staging, prefix="glo30-") as tmp:
            for site in sites:
                try:
                    read_height(site.lat, site.lon,
                                lambda t, s=site: self._need(run, t, s, Path(tmp)))  # fmt: skip
                except _NotListed as e:
                    self._missing(run, e.tile, site)
        return list(run.outcomes.values())

    def _need(self, run: _Run, tile: TileId, site: Site, tmp: Path) -> Path:
        name = tile.name
        if name not in run.listed:
            raise _NotListed(tile)
        if name not in run.outcomes:
            sha, status = self._ensure(tile, tmp)
            run.outcomes[name] = TileOutcome(name, status, (), sha)
        out = run.outcomes[name]
        if site.key not in out.sites:
            out.sites += (site.key,)
        return self._path(tile)

    def _missing(self, run: _Run, tile: TileId, site: Site) -> None:
        out = run.outcomes.setdefault(tile.name, TileOutcome(tile.name, "missing", ()))
        out.sites += (site.key,)
        out.message = (
            f"site {', '.join(out.sites)}: tile {tile.name} is not in the bucket's tile list "
            f"({self.tile_list_url}). Either the site's position ({site.lat}, {site.lon}) "
            "lies in the sea, where GLO-30 has no tiles, or the tile is withheld from this "
            "release (RESEARCH §7: Armenia's and Azerbaijan's are). The fallbacks (a newer "
            "release, GLO-90) are Riley's call; no height of 0 is assumed."
        )
        log.error("%s", out.message)

    def _ensure(self, tile: TileId, tmp: Path) -> tuple[str, str]:
        """(SHA-256, status) of the tile, storing it if it isn't stored yet."""
        path = self._path(tile)
        if self._record(tile) is not None:
            return self._check_stored(tile), "already stored"
        if path.exists():
            raise StoredTileRefused(
                f"{path} exists but the manifest has no record of it (another file, or an "
                "earlier run stopped between writing and recording it); it is left as it is. "
                "Check it by hand: AGENTS.md asks before anything under /data is replaced."
            )
        try:
            got = fetch_checked(self.http, self.dem_url, tile, tmp)
        except TileFetchError as e:
            raise TerrainError(str(e)) from e
        try:
            Tile(got.path, tile)  # the layout is checked before anything is kept
            data = got.path.read_bytes()
        finally:
            got.path.unlink(missing_ok=True)
        if hashlib.sha256(data).hexdigest() != got.sha256:
            raise TerrainError(f"tile {tile.name}: the staging copy changed after download")
        self.probe(self.root)  # again: a download can take minutes
        try:
            sha = write_once(path, data, "GLO-30 tiles")
        except WriteOnceError as e:
            raise StoredTileRefused(f"{e}; it is left as it is") from e
        with self.manifest.tx() as c:
            c.execute(
                "INSERT INTO terrain_tiles (name, url, path, bytes, etag, sha256, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (tile.name, got.url, str(path), got.bytes, got.etag, sha, self.now()),
            )
        log.info("stored %s: %d bytes, sha256 %s", path, got.bytes, sha)
        return sha, "stored"

    def _tile_list(self) -> frozenset[str]:
        """The bucket's ``tileList.txt``: fetched, checked and recorded on every run."""
        try:
            body = self.http.get(self.tile_list_url).body
        except HttpError as e:
            raise TerrainError(f"the tile list could not be fetched: {e}") from e
        names = [line.strip() for line in body.decode("ascii", "replace").splitlines()]
        names = [n for n in names if n]
        bad = [n for n in names if not _NAME.fullmatch(n)]
        if not names or bad:
            raise TerrainError(f"{self.tile_list_url} is not a list of GLO-30 tile names "
                               f"({len(names)} lines, {len(bad)} not tile names, e.g. "
                               f"{bad[:3]})")  # fmt: skip
        sha = hashlib.sha256(body).hexdigest()
        with self.manifest.tx() as c:
            c.execute(
                "INSERT INTO terrain_tile_lists (url, bytes, sha256, tiles, fetched_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (self.tile_list_url, len(body), sha, len(names), self.now()),
            )
        log.info("tile list %s: %d tiles, sha256 %s", self.tile_list_url, len(names), sha)
        return frozenset(names)

    # -- reading -------------------------------------------------------------------
    def height(self, site: Site) -> SiteHeight:
        """The height at the posting nearest ``site``, read from its stored tile."""
        self.probe(self.root)
        sha: dict[str, str] = {}

        def tile_file(tile: TileId) -> Path:
            if (rec := self._record(tile)) is None:
                raise TileNotStored(f"site {site.key}: tile {tile.name} is not stored; run "
                                    "`astro terrain fetch-tiles` first")  # fmt: skip
            sha[tile.name], ids[tile.name] = self._check_stored(tile), rec["id"]
            return self._path(tile)

        ids: dict[str, int] = {}
        r = read_height(site.lat, site.lon, tile_file)
        return SiteHeight(site.key, r.metres, r.tile.name, sha[r.tile.name], r.row, r.col,
                          r.lat, r.lon, ids[r.tile.name])  # fmt: skip

    # -- the store -----------------------------------------------------------------
    def _path(self, tile: TileId) -> Path:
        return self.root / f"{tile.name}.tif"

    def _record(self, tile: TileId):
        return self.manifest.conn.execute(
            "SELECT * FROM terrain_tiles WHERE name = ?", (tile.name,)
        ).fetchone()

    def _check_stored(self, tile: TileId) -> str:
        """The stored file's SHA-256, refused unless it is the one recorded."""
        rec, path = self._record(tile), self._path(tile)
        if not path.is_file():
            raise StoredTileRefused(f"{path} is recorded in the manifest but missing")
        sha = sha256_file(path)
        if sha != rec["sha256"]:
            raise StoredTileRefused(f"{path}: SHA-256 {sha} is not the recorded "
                                    f"{rec['sha256']}; it is left as it is")  # fmt: skip
        return sha


def require_none_missing(outcomes: list[TileOutcome]) -> None:
    """Raise :class:`MissingTiles` if any needed tile is missing from the bucket."""
    missing = [o for o in outcomes if o.status == "missing"]
    if missing:
        raise MissingTiles(missing)
