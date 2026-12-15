"""GLO-30 tiles for a list of sites, and the sites' heights (ticket #130, spec #128
Implementation Decision 2, D69 item 8, D114).

Runs against a fake bucket (``fake_http``) serving small synthetic tiles laid out like
the real ones (``glo30_tiles``) and its own ``tileList.txt``. Each synthetic tile spans
1° with 36 rows and 24 or 36 columns and holds ``offset + 1000 * row + col``, so a height
names its own tile and posting. Expected postings are worked out by hand in each test.
"""

from __future__ import annotations

import dataclasses
import hashlib
import logging
import platform
import sqlite3
from importlib import metadata
from pathlib import Path

import numpy as np
import pytest
import yaml

from astroseeing.config import config_dir
from astroseeing.forecast.http import HttpClient
from astroseeing.manifest import Manifest
from astroseeing.paths import StorageUnresponsive, probe_store
from astroseeing.provenance import DEM_ATTRIBUTION, git_state
from astroseeing.terrain.glo30 import TileFormatError, TileId, exact_decimal
from astroseeing.terrain.heights import load_terrain_settings, write_site_heights
from astroseeing.terrain.sites import (
    MissingTiles,
    Site,
    SiteTiles,
    StoredTileRefused,
    TerrainError,
    TileNotStored,
    require_none_missing,
)

from fake_http import FakeHttpServer
from glo30_tiles import md5_etag, tile_name, tile_path, write_tile


def _heights(rows: int, cols: int, offset: float = 0.0) -> np.ndarray:
    r, c = np.mgrid[0:rows, 0:cols]
    return (offset + 1000.0 * r + c).astype(np.float32)


class World:
    """A fake bucket, a NAS folder, a staging folder and a manifest."""

    def __init__(self, tmp_path: Path, server: FakeHttpServer):
        self.tmp = tmp_path
        self.bucket = server
        self.listed: list[str] = []
        self.root = tmp_path / "data" / "terrain" / "glo30"
        self.staging = tmp_path / "staging"
        self.manifest = Manifest(tmp_path / "state" / "manifest.sqlite")
        self.probed: list[Path] = []
        self.probe_error: Exception | None = None
        self.write_list()

    def put(self, south: int, west: int, cols: int = 24, offset: float = 0.0,
            listed: bool = True) -> bytes:  # fmt: skip
        """Serve a synthetic tile (and list it in ``tileList.txt`` unless told not to)."""
        path = self.bucket.root / tile_path(south, west).lstrip("/")
        data = write_tile(path, _heights(36, cols, offset), north=south + 1, west=west)
        if listed:
            self.list_tile(south, west)
        return data

    def list_tile(self, south: int, west: int) -> None:
        self.listed.append(tile_name(south, west))
        self.write_list()

    def write_list(self) -> None:
        # the real list ends each name with CRLF (read 2026-12-10)
        text = "".join(f"{n}\r\n" for n in self.listed)
        (self.bucket.root / "tileList.txt").write_bytes(text.encode())

    def probe(self, path: Path) -> None:
        self.probed.append(Path(path))
        if self.probe_error is not None:
            raise self.probe_error

    def tiles(self, http: HttpClient | None = None) -> SiteTiles:
        return SiteTiles(
            root=self.root,
            manifest=self.manifest,
            http=http or HttpClient(),
            dem_url=self.bucket.url,
            staging=self.staging,
            probe=self.probe,
        )

    def gets(self, path_end: str = ".tif") -> list[str]:
        return [r.path for r in self.bucket.requests
                if r.method == "GET" and r.path.endswith(path_end)]  # fmt: skip

    def rows(self, sql: str) -> list[sqlite3.Row]:
        return list(self.manifest.conn.execute(sql))


@pytest.fixture
def world(tmp_path):
    root = tmp_path / "bucket"
    root.mkdir()
    with FakeHttpServer(root) as server:
        w = World(tmp_path, server)
        yield w
        w.manifest.close()


KONGSBERG = Site("test/kongsberg", lat=59.669, lon=9.652, published_m=None)


def test_a_tile_is_fetched_checked_stored_and_recorded(world):
    data = world.put(59, 9)
    [out] = world.tiles().fetch([KONGSBERG])

    name = tile_name(59, 9)
    assert (out.tile, out.status, out.sites) == (name, "stored", ("test/kongsberg",))
    stored = world.root / f"{name}.tif"
    assert stored.read_bytes() == data
    assert out.sha256 == hashlib.sha256(data).hexdigest()
    [row] = world.rows("SELECT * FROM terrain_tiles")
    assert row["name"] == name
    assert row["url"] == f"{world.bucket.url}{tile_path(59, 9)}"
    assert row["bytes"] == len(data)
    assert row["etag"] == md5_etag(data)
    assert row["sha256"] == hashlib.sha256(data).hexdigest()
    assert row["path"] == str(stored)
    assert row["fetched_at"]
    assert not any(world.staging.rglob("*.tif"))  # nothing left in staging


def test_the_height_of_a_site_is_read_from_its_stored_tile(world):
    data = world.put(59, 9)
    tiles = world.tiles()
    tiles.fetch([KONGSBERG])
    n_requests = len(world.bucket.requests)

    h = tiles.height(KONGSBERG)
    # row (60 - 59.669) * 36 = 11.916 -> 12; col (9.652 - 9) * 24 = 15.648 -> 16
    assert h.metres == 12016.0
    assert h.tile == tile_name(59, 9)
    assert h.sha256 == hashlib.sha256(data).hexdigest()
    assert (h.row, h.col) == (12, 16)
    assert (h.lat, h.lon) == (pytest.approx(60 - 12 / 36), pytest.approx(9 + 16 / 24))
    assert len(world.bucket.requests) == n_requests  # reading never asks the bucket


def test_a_rerun_makes_no_download_request_for_a_stored_tile(world):
    world.put(59, 9)
    world.tiles().fetch([KONGSBERG])
    before = len(world.bucket.requests)

    [out] = world.tiles().fetch([KONGSBERG])
    assert out.status == "already stored"
    asked = [r.path for r in world.bucket.requests[before:]]
    assert asked == ["/tileList.txt"]  # the list is fetched each run; the tile is not
    assert len(world.rows("SELECT * FROM terrain_tiles")) == 1
    assert len(world.rows("SELECT * FROM terrain_tile_lists")) == 2


def test_the_tile_list_is_recorded_with_its_checksum(world):
    world.put(59, 9)
    world.put(-25, -71, cols=36)
    world.tiles().fetch([KONGSBERG])
    body = (world.bucket.root / "tileList.txt").read_bytes()
    [row] = world.rows("SELECT * FROM terrain_tile_lists")
    assert row["url"] == f"{world.bucket.url}/tileList.txt"
    assert (row["bytes"], row["sha256"], row["tiles"]) == (
        len(body), hashlib.sha256(body).hexdigest(), 2)  # fmt: skip
    assert row["fetched_at"]


def test_two_sites_in_one_tile_cause_one_download(world):
    world.put(59, 9)
    other = Site("test/kongsberg_north", lat=59.9, lon=9.1)
    [out] = world.tiles().fetch([KONGSBERG, other])
    assert out.sites == ("test/kongsberg", "test/kongsberg_north")
    assert world.gets() == [tile_path(59, 9)]


def _nothing_stored(world) -> None:
    assert not world.root.exists() or not any(world.root.iterdir())
    assert world.rows("SELECT * FROM terrain_tiles") == []
    assert not any(world.staging.rglob("*.tif"))


@pytest.mark.parametrize(
    ("etag", "why"),
    [
        ('"0123456789abcdef0123456789abcdef"', "MD5"),  # the bytes don't match the ETag
        ('"0123456789abcdef0123456789abcdef-4"', "ETag"),  # multipart: not an MD5
    ],
)
def test_a_wrong_checksum_is_refused_and_nothing_is_stored(world, etag, why):
    world.put(59, 9)
    world.bucket.header(tile_path(59, 9), "ETag", etag)
    with pytest.raises(TerrainError, match=why):
        world.tiles().fetch([KONGSBERG])
    _nothing_stored(world)


class ChangesAfterHead(HttpClient):
    """A client during whose HEAD the tile in the bucket is replaced."""

    def __init__(self, world):
        super().__init__()
        self.world = world

    def head(self, url, **kw):
        r = super().head(url, **kw)
        self.world.put(59, 9, offset=5.0, listed=False)  # new bytes, so a new ETag
        return r


def test_a_tile_that_changes_between_the_two_requests_is_refused(world):
    world.put(59, 9)
    with pytest.raises(TerrainError, match="412"):
        world.tiles(http=ChangesAfterHead(world)).fetch([KONGSBERG])
    [get] = [r for r in world.bucket.requests if r.method == "GET" and r.path.endswith(".tif")]
    assert get.status == 412 and get.headers["If-Match"].startswith('"')
    _nothing_stored(world)


def test_a_tile_laid_out_differently_from_glo30_is_refused_before_it_is_stored(world):
    path = world.bucket.root / tile_path(59, 9).lstrip("/")
    write_tile(path, _heights(36, 24), north=60.0, west=9.0, raster_type=1)
    world.list_tile(59, 9)
    with pytest.raises(TileFormatError, match="pixel is point"):
        world.tiles().fetch([KONGSBERG])
    _nothing_stored(world)


@pytest.mark.parametrize(
    "site",
    [
        Site("test/land", lat=59.669, lon=9.652),  # a land tile the bucket doesn't list
        Site("test/sea", lat=-24.5, lon=-71.5),  # S25 W072: ocean, no tile
    ],
    ids=["withheld", "at sea"],
)
def test_a_needed_tile_absent_from_the_list_is_named_with_its_site(world, site):
    world.put(59, 9, listed=False)  # served but not listed: never asked for
    world.put(-25, -71, cols=36)
    paranal = Site("test/paranal", lat=-24.6279483, lon=-70.40479659)
    outcomes = world.tiles().fetch([site, paranal])

    missing = TileId.containing(exact_decimal(site.lat), exact_decimal(site.lon)).name
    by_tile = {o.tile: o for o in outcomes}
    assert by_tile[missing].status == "missing"
    assert by_tile[missing].sites == (site.key,)
    assert by_tile[tile_name(-25, -71)].status == "stored"  # the others go on
    assert world.gets() == [tile_path(-25, -71)]
    with pytest.raises(MissingTiles) as err:
        require_none_missing(outcomes)
    message = str(err.value)
    assert site.key in message and missing in message
    assert "sea" in message and "withheld" in message and "GLO-90" in message
    with pytest.raises(TileNotStored, match=missing):  # so no height for that site
        world.tiles().height(site)


def test_a_needed_neighbour_tile_absent_from_the_list_is_missing_too(world):
    world.put(59, 9)  # N58 not served, not listed
    south = Site("test/south_edge", lat=59.01, lon=9.652)  # nearest posting is N58's row 0
    outcomes = world.tiles().fetch([south])
    assert [(o.tile, o.status) for o in outcomes] == [
        (tile_name(59, 9), "stored"), (tile_name(58, 9), "missing")]  # fmt: skip


def test_a_site_whose_nearest_posting_is_in_the_tile_below_reads_that_tile(world):
    world.put(59, 9, offset=0.0)
    world.put(58, 9, offset=500_000.0)
    south = Site("test/south_edge", lat=59.01, lon=9.652)
    tiles = world.tiles()
    outcomes = tiles.fetch([south])
    assert [o.tile for o in outcomes] == [tile_name(59, 9), tile_name(58, 9)]
    h = tiles.height(south)
    # row (60 - 59.01) * 36 = 35.64 -> 36: one past N59's last row, i.e. N58's row 0
    assert (h.tile, h.row, h.col, h.metres) == (tile_name(58, 9), 0, 16, 500_016.0)


def test_a_different_file_at_a_tiles_path_is_refused_and_left_unchanged(world):
    world.put(59, 9)
    world.root.mkdir(parents=True)
    stray = world.root / f"{tile_name(59, 9)}.tif"
    stray.write_bytes(b"not this tile")
    with pytest.raises(StoredTileRefused, match="no record"):
        world.tiles().fetch([KONGSBERG])
    assert stray.read_bytes() == b"not this tile"
    assert world.gets() == []  # refused before any download


def test_a_stored_tile_that_changed_on_disk_is_refused_and_left_unchanged(world):
    world.put(59, 9)
    world.tiles().fetch([KONGSBERG])
    stored = world.root / f"{tile_name(59, 9)}.tif"
    stored.write_bytes(b"changed")
    for call in (lambda t: t.fetch([KONGSBERG]), lambda t: t.height(KONGSBERG)):
        with pytest.raises(StoredTileRefused, match="not the recorded"):
            call(world.tiles())
        assert stored.read_bytes() == b"changed"


def test_a_hung_nas_probe_stops_the_run_before_anything_is_asked(world):
    world.put(59, 9)
    world.probe_error = StorageUnresponsive(f"{world.root} did not respond within 30 s")
    with pytest.raises(StorageUnresponsive, match="did not respond"):
        world.tiles().fetch([KONGSBERG])
    assert world.probed == [world.root]
    assert world.bucket.requests == []


def test_the_nas_is_probed_again_just_before_each_write(world):
    world.put(59, 9)
    tiles = world.tiles()
    real_get = tiles.http.download

    def download_then_hang(*a, **kw):
        got = real_get(*a, **kw)
        world.probe_error = StorageUnresponsive("hung after the download")
        return got

    tiles.http.download = download_then_hang
    with pytest.raises(StorageUnresponsive):
        tiles.fetch([KONGSBERG])
    assert len(world.probed) == 2
    _nothing_stored(world)


def test_the_real_probe_gives_up_on_a_path_that_does_not_answer(tmp_path, monkeypatch):
    # The default probe is paths.probe_store: a `stat` in a child process with a timeout.
    import subprocess

    def hang(*a, timeout=None, **kw):
        raise subprocess.TimeoutExpired(a[0], timeout)

    monkeypatch.setattr(subprocess, "run", hang)
    with pytest.raises(StorageUnresponsive, match="did not respond"):
        probe_store(tmp_path / "terrain" / "glo30", timeout_s=0.1)


# -- the settings and the heights file -----------------------------------------------


def test_the_committed_site_list_holds_the_experiment_sites():
    s = load_terrain_settings()
    assert [site.key for site in s.sites] == [
        "haslebacher2022/paranal", "haslebacher2022/la_silla", "haslebacher2022/cerro_tololo",
        "tmt2009/cerro_armazones", "tmt2009/cerro_tolar", "tmt2009/cerro_tolonchar",
        "tmt2009/san_pedro_martir", "tmt2009/mauna_kea_13n",
        "bi2023/ali", "bi2023/daocheng", "bi2023/muztagh_ata", "bi2023/lenghu",
        "priyatikanto2026/timau",
    ]  # fmt: skip
    paranal = s.sites[0]  # at ESO's VLTI array centre, not the paper's -24.63, -70.40
    assert (paranal.lat, paranal.lon, paranal.published_m) == (-24.6279483, -70.40479659,
                                                               2635.43)  # fmt: skip
    assert "vltistations" in paranal.position_source
    # Timau has no observatory position: the paper's stands
    assert (s.sites[-1].lat, s.sites[-1].position_source) == (-9.5971, None)
    assert s.dem_url == "https://copernicus-dem-30m.s3.amazonaws.com"
    assert s.tile_list_url == "https://copernicus-dem-30m.s3.amazonaws.com/tileList.txt"
    assert s.store_dir == "terrain/glo30"
    assert s.flag_published_difference_m == 50
    assert s.heights_file.name == "site_heights.yaml"


@pytest.fixture
def settings(tmp_path):
    """Terrain settings listing two test sites, writing into a temporary heights file."""
    s = load_terrain_settings()
    return dataclasses.replace(
        s,
        sites=(
            Site("test/kongsberg", lat=59.669, lon=9.652, published_m=12_000),
            Site("test/paranal", lat=-24.6279483, lon=-70.40479659, published_m=None),
        ),
        heights_file=tmp_path / "configs" / "site_heights.yaml",
    )


def _read(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def test_heights_are_written_with_their_provenance(world, settings):
    data = world.put(59, 9)
    world.put(-25, -71, cols=36)
    tiles = world.tiles()
    tiles.fetch(settings.sites)
    result = write_site_heights(settings, tiles)

    assert [r.height.site for r in result.written] == ["test/kongsberg", "test/paranal"]
    assert result.failed == {}
    entry = _read(settings.heights_file)["sites"]["test/kongsberg"]
    assert entry == {
        "metres": 12016.0,
        "source": "glo30",
        "tile": "Copernicus_DSM_COG_10_N59_00_E009_00_DEM",
        "sha256": hashlib.sha256(data).hexdigest(),
        "posting": {
            "row": 12,
            "col": 16,
            "lat": pytest.approx(60 - 12 / 36),
            "lon": pytest.approx(9 + 16 / 24),
        },
        "site_position": {"lat": 59.669, "lon": 9.652, "source": None},
        "published_m": 12000,
        "difference_m": 16.0,
        "attribution": DEM_ATTRIBUTION,
        "manifest": {"terrain_tiles_id": world.rows("SELECT id FROM terrain_tiles "
                                                    "WHERE name = 'Copernicus_DSM_COG_10_N59"
                                                    "_00_E009_00_DEM'")[0]["id"]},
        "written_by": {
            "git": git_state(),
            "config_hash": settings.hash(settings.sites[0]),
            "software": {"python": platform.python_version(),
                         "astroseeing": metadata.version("astroseeing"),
                         "numpy": np.__version__},
        },
    }  # fmt: skip
    # Paranal: row (-24 + 24.6279483) * 36 = 22.606 -> 23; col (-70.40479659 + 71) * 36
    # = 21.427 -> 21; no published elevation, so no difference
    paranal = _read(settings.heights_file)["sites"]["test/paranal"]
    assert (paranal["metres"], paranal["published_m"], paranal["difference_m"]) == (
        23021.0, None, None)  # fmt: skip


def test_heights_carry_float32s_shortest_decimal(world, settings):
    path = world.bucket.root / tile_path(59, 9).lstrip("/")
    h = _heights(36, 24)
    h[12, 16] = 162.28006  # Kongsberg's real height, as float32
    write_tile(path, h, north=60.0, west=9.0)
    world.list_tile(59, 9)
    tiles = world.tiles()
    tiles.fetch(settings.sites[:1])
    write_site_heights(dataclasses.replace(settings, sites=settings.sites[:1]), tiles)
    assert "metres: 162.28006\n" in settings.heights_file.read_text()


@pytest.mark.parametrize(("published", "flagged"), [(12_000, False), (11_950, True)])
def test_the_difference_from_the_published_elevation_is_logged_and_flagged_above_50_m(
    world, settings, caplog, published, flagged
):
    world.put(59, 9)
    site = dataclasses.replace(settings.sites[0], published_m=published)
    s = dataclasses.replace(settings, sites=(site,))
    tiles = world.tiles()
    tiles.fetch(s.sites)
    with caplog.at_level(logging.INFO, logger="astroseeing.terrain.heights"):
        [r] = write_site_heights(s, tiles).written
    assert r.difference_m == pytest.approx(12016.0 - published)
    assert r.flagged is flagged
    [msg] = [m for m in caplog.records if "published" in m.getMessage()]
    assert f"{12016.0 - published:+.1f} m" in msg.getMessage()
    assert (msg.levelno == logging.WARNING) is flagged
    assert ("FLAG" in msg.getMessage()) is flagged


def test_a_site_without_a_stored_tile_gets_no_height_and_the_others_do(world, settings):
    world.put(-25, -71, cols=36)  # Kongsberg's tile is neither listed nor stored
    tiles = world.tiles()
    tiles.fetch(settings.sites)
    result = write_site_heights(settings, tiles)
    assert [r.height.site for r in result.written] == ["test/paranal"]
    assert list(result.failed) == ["test/kongsberg"]
    assert tile_name(59, 9) in result.failed["test/kongsberg"]
    assert list(_read(settings.heights_file)["sites"]) == ["test/paranal"]


def test_rewriting_heights_keeps_other_entries_and_is_idempotent(world, settings):
    world.put(59, 9)
    world.put(-25, -71, cols=36)
    tiles = world.tiles()
    tiles.fetch(settings.sites)
    write_site_heights(settings, tiles)
    first = settings.heights_file.read_text()
    write_site_heights(dataclasses.replace(settings, sites=settings.sites[1:]), tiles)
    assert settings.heights_file.read_text() == first
    write_site_heights(settings, tiles)
    assert settings.heights_file.read_text() == first
    assert sorted(p.name for p in settings.heights_file.parent.iterdir()) == [
        "site_heights.yaml"
    ]  # no temp file left beside it


# -- the commands --------------------------------------------------------------------


@pytest.fixture
def ct(tmp_path, monkeypatch):
    for name in ("data", "staging", "state", "logs"):
        (tmp_path / "ct" / name).mkdir(parents=True)
    monkeypatch.setenv("ASTRO_DATA_ROOT", str(tmp_path / "ct" / "data"))
    monkeypatch.setenv("ASTRO_STAGING", str(tmp_path / "ct" / "staging"))
    monkeypatch.setenv("ASTRO_STATE_DIR", str(tmp_path / "ct" / "state"))
    monkeypatch.setenv("ASTRO_LOG_DIR", str(tmp_path / "ct" / "logs"))
    return tmp_path / "ct"


@pytest.fixture
def settings_file(tmp_path):
    """A copy of the committed terrain settings listing Paranal and Ali, with its
    heights file beside it."""
    raw = yaml.safe_load((Path(config_dir()) / "terrain.yaml").read_text())
    raw["sites"] = ["haslebacher2022/paranal", "bi2023/ali"]
    path = tmp_path / "cfg" / "terrain.yaml"
    path.parent.mkdir()
    path.write_text(yaml.safe_dump(raw))
    return path


def _astro(*args) -> int:
    from astroseeing import cli

    return cli.main(list(args))


def test_the_commands_fetch_the_tiles_and_write_the_heights(world, ct, settings_file, capsys):
    world.put(-25, -71, cols=36)
    world.put(32, 80, cols=36)
    flags = ["--settings", str(settings_file), "--dem-url", world.bucket.url]
    assert _astro("terrain", "fetch-tiles", *flags) == 0
    out = capsys.readouterr().out
    assert f"{tile_name(-25, -71)}: stored" in out and "haslebacher2022/paranal" in out
    assert (ct / "data" / "terrain" / "glo30" / f"{tile_name(-25, -71)}.tif").is_file()

    assert _astro("terrain", "fetch-tiles", *flags) == 0  # a rerun stores nothing new
    assert f"{tile_name(-25, -71)}: already stored" in capsys.readouterr().out

    assert _astro("terrain", "site-heights", "--settings", str(settings_file)) == 0
    heights = _read(settings_file.parent / "site_heights.yaml")["sites"]
    # Both at their observatory positions (D121). Paranal, ESO's VLTI centre
    # (-24.6279483, -70.40479659): row (-24 + 24.6279483) * 36 = 22.61 -> 23;
    # col (-70.40479659 + 71) * 36 = 21.43 -> 21. Ali, Hickson et al.'s Site A1
    # (32.32635, 80.02595): row (33 - 32.32635) * 36 = 24.25 -> 24; col 0.934 -> 1
    assert heights["haslebacher2022/paranal"]["metres"] == 23021.0
    assert heights["haslebacher2022/paranal"]["published_m"] == 2635.43
    assert heights["bi2023/ali"]["metres"] == 24001.0
    out = capsys.readouterr().out
    assert "haslebacher2022/paranal: 23021.0 m" in out and "FLAG" in out


def test_fetch_tiles_fails_naming_a_missing_tile(world, ct, settings_file, capsys):
    world.put(-25, -71, cols=36)  # Ali's N32 E080 is not listed
    code = _astro("terrain", "fetch-tiles", "--settings", str(settings_file),
                  "--dem-url", world.bucket.url)  # fmt: skip
    assert code == 1
    captured = capsys.readouterr()
    assert f"{tile_name(-25, -71)}: stored" in captured.out
    assert "bi2023/ali" in captured.err and tile_name(32, 80) in captured.err

    assert _astro("terrain", "site-heights", "--settings", str(settings_file)) == 1
    assert "bi2023/ali" in capsys.readouterr().err
    heights = _read(settings_file.parent / "site_heights.yaml")["sites"]
    assert list(heights) == ["haslebacher2022/paranal"]  # no height for Ali


def test_a_hung_nas_stops_the_command_with_a_clear_message(world, ct, settings_file, capsys,
                                                           monkeypatch):  # fmt: skip
    import astroseeing.terrain.sites as sites

    def hung(path, timeout_s=30.0):
        raise StorageUnresponsive(f"{path} did not respond within {timeout_s} s")

    monkeypatch.setattr(sites, "probe_store", hung)
    code = _astro("terrain", "fetch-tiles", "--settings", str(settings_file),
                  "--dem-url", world.bucket.url)  # fmt: skip
    assert code == 1
    assert "did not respond" in capsys.readouterr().err
    assert world.bucket.requests == []


def test_a_site_whose_height_now_fails_loses_its_earlier_entry(world, settings, caplog):
    world.put(59, 9)
    world.put(-25, -71, cols=36)
    tiles = world.tiles()
    tiles.fetch(settings.sites)
    write_site_heights(settings, tiles)
    (world.root / f"{tile_name(59, 9)}.tif").write_bytes(b"changed")  # now refused
    with caplog.at_level(logging.WARNING, logger="astroseeing.terrain.heights"):
        result = write_site_heights(settings, tiles)
    assert list(result.failed) == ["test/kongsberg"]
    assert list(_read(settings.heights_file)["sites"]) == ["test/paranal"]
    assert any("earlier entry removed" in r.getMessage() for r in caplog.records)


# -- observatory positions (D121: Riley, 2026-12-11) ----------------------------------


@pytest.fixture
def sites_config(tmp_path, monkeypatch):
    """Point the config folder at one holding the committed terrain settings and the
    given sites; ``load_config``'s cache is cleared before and after."""
    from astroseeing import config

    def make(sites: dict) -> Path:
        folder = tmp_path / "configs"
        folder.mkdir()
        raw = yaml.safe_load((Path(str(config_dir())) / "terrain.yaml").read_text())
        raw["sites"] = [f"{g}/{n}" for g, group in sites.items() for n in group]
        (folder / "terrain.yaml").write_text(yaml.safe_dump(raw))
        (folder / "sites.yaml").write_text(yaml.safe_dump(sites))
        monkeypatch.setenv("ASTRO_CONFIG_DIR", str(folder))
        config.load_config.cache_clear()
        return folder / "terrain.yaml"

    yield make
    config.load_config.cache_clear()


def test_a_sites_observatory_position_is_used_for_its_height(sites_config):
    path = sites_config({"paper": {
        "summit": {"lat": -24.63, "lon": -70.40, "elevation": 2635,
                   "observatory_position": {"lat": -24.6279483, "lon": -70.40479659,
                                            "elevation": 2635.43, "source": "ESO VLTI page"}},
        "plain": {"lat": -9.5971, "lon": 123.9472, "elevation": 1300},
    }})  # fmt: skip
    summit, plain = load_terrain_settings(path).sites
    assert summit == Site("paper/summit", -24.6279483, -70.40479659, 2635.43,
                          position_source="ESO VLTI page")  # fmt: skip
    # without one, the paper's own position and elevation stand
    assert plain == Site("paper/plain", -9.5971, 123.9472, 1300, position_source=None)


def test_an_observatory_position_without_a_source_is_refused(sites_config):
    path = sites_config({"paper": {"summit": {
        "lat": -24.63, "lon": -70.40, "elevation": 2635,
        "observatory_position": {"lat": -24.6279483, "lon": -70.40479659, "elevation": None},
    }}})  # fmt: skip
    with pytest.raises(TerrainError, match=r"paper/summit.*source"):
        load_terrain_settings(path)


def test_the_heights_file_names_the_position_source(world, settings):
    world.put(-25, -71, cols=36)
    site = dataclasses.replace(settings.sites[1], position_source="ESO VLTI page")
    s = dataclasses.replace(settings, sites=(site,))
    tiles = world.tiles()
    tiles.fetch(s.sites)
    write_site_heights(s, tiles)
    entry = _read(s.heights_file)["sites"]["test/paranal"]
    assert entry["site_position"] == {"lat": -24.6279483, "lon": -70.40479659,
                                      "source": "ESO VLTI page"}  # fmt: skip


def test_an_observatory_position_without_an_elevation_is_refused(sites_config):
    """No silent fallback to the paper's elevation, nor a silently missing flag."""
    path = sites_config({"paper": {"summit": {
        "lat": -24.63, "lon": -70.40, "elevation": 2635,
        "observatory_position": {"lat": -24.6279483, "lon": -70.40479659, "source": "ESO"},
    }}})  # fmt: skip
    with pytest.raises(TerrainError, match=r"paper/summit.*elevation"):
        load_terrain_settings(path)
