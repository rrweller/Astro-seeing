"""Copernicus DEM GLO-30 tiles: names, their grid, the checked download, and the height
at the posting nearest a place. Shared by the forecast's place heights (D75) and the
historical track's site heights (ticket #130, D69 item 8, D114).

GLO-30's Cloud-Optimised GeoTIFFs on AWS (``copernicus-dem-30m``) are 1° × 1° tiles
named after their south-west corner. Checked on two real tiles (N59 E009 and
S25 W071, 2026-11-26) and against the tiles' own metadata XML (cell geometry
"point"):

- classic little-endian TIFF, one float32 band, internal 1024 × 1024 blocks, DEFLATE
  with the floating-point predictor (3);
- ``GTRasterTypeGeoKey`` = 2, *pixel is point*: each value is the height at a grid
  posting, and the tiepoint puts the posting of pixel (0, 0) exactly on the tile's
  north-west corner (e.g. 60° N, 9° E for N59 E009);
- 3600 rows, 1″ apart, so row 3599 sits 1″ north of the tile's south edge (the south
  edge's postings are row 0 of the tile below); columns are 1″ × a factor that grows
  with latitude (2400 columns of 1.5″ at N59), and likewise stop one spacing short of
  the east edge.

This module reads exactly that and refuses anything else (another registration,
compression, data type, a grid that doesn't span its 1°, no-data), so a format change
fails loudly rather than shifting a height by a pixel.

- :func:`fetch_checked` downloads one tile and checks it against the bucket's ETag.
- :func:`read_height` picks the posting nearest a place, stepping into the tile below
  or to the east when that posting lies on a tile's south or east edge (D75 items 1–2).
  Where the tile files come from is the caller's: a temporary download (forecast) or
  the stored, recorded copy (historical track), so both read heights the same way.
"""

from __future__ import annotations

import hashlib
import math
import re
import struct
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import numpy as np

from astroseeing.forecast.http import HttpClient, HttpError

#: GLO-30's no-data value (``valueInvalidPixels`` in the tiles' metadata XML).
NODATA = -32767.0

_TYPES = {1: "B", 2: "s", 3: "H", 4: "I", 11: "f", 12: "d", 16: "Q"}  # TIFF field types
_SIZES = {"B": 1, "s": 1, "H": 2, "I": 4, "f": 4, "d": 8, "Q": 8}
_PIXEL_IS_POINT = 2


class TileFormatError(ValueError):
    """The file is not laid out as a GLO-30 tile is expected to be."""


class TileFetchError(RuntimeError):
    """A tile could not be downloaded, or its download could not be confirmed against
    the bucket's checksum; nothing downloaded is left behind."""


@dataclass(frozen=True)
class TileId:
    """A GLO-30 tile, named by its south-west corner in whole degrees."""

    south: int
    west: int

    @classmethod
    def containing(cls, lat: Fraction, lon: Fraction) -> TileId:
        return cls(math.floor(lat), math.floor(lon))

    @property
    def name(self) -> str:
        ns = f"{'N' if self.south >= 0 else 'S'}{abs(self.south):02d}"
        ew = f"{'E' if self.west >= 0 else 'W'}{abs(self.west):03d}"
        return f"Copernicus_DSM_COG_10_{ns}_00_{ew}_00_DEM"

    @property
    def key(self) -> str:
        """The tile's object key in the bucket."""
        return f"{self.name}/{self.name}.tif"

    def south_neighbour(self) -> TileId:
        return TileId(self.south - 1, self.west)

    def east_neighbour(self) -> TileId:
        west = self.west + 1
        return TileId(self.south, -180 if west == 180 else west)


@dataclass(frozen=True)
class Grid:
    """A tile's postings: row 0 at latitude ``north``, column 0 at ``west``."""

    rows: int
    cols: int
    north: Fraction
    west: Fraction
    dlat: Fraction
    dlon: Fraction

    def nearest(self, lat: Fraction, lon: Fraction) -> tuple[int, int]:
        """The posting nearest (lat, lon), as (row, col), in exact arithmetic.

        A place exactly halfway between postings takes the one to its south-west (the
        F1 spec's tie rule for the map grid). The result can be ``rows`` or ``cols``: the
        nearest posting is then on the south or east edge, which belongs to the next
        tile.
        """
        r = (self.north - lat) / self.dlat
        c = (lon - self.west) / self.dlon
        return math.floor(r + Fraction(1, 2)), math.ceil(c - Fraction(1, 2))

    def centre(self, row: int, col: int) -> tuple[float, float]:
        return float(self.north - row * self.dlat), float(self.west + col * self.dlon)


class Tile:
    """One GLO-30 tile file, read lazily: the header now, one block per ``height``."""

    def __init__(self, path: Path, tile: TileId):
        self.path = Path(path)
        with open(self.path, "rb") as f:
            self._head = f.read(1 << 16)
        self._tags = self._read_ifd()
        self.grid = self._read_grid(tile)

    def height(self, row: int, col: int) -> float:
        """The height (m above the EGM2008 geoid) at posting (row, col)."""
        g = self.grid
        if not (0 <= row < g.rows and 0 <= col < g.cols):
            raise IndexError(f"posting ({row}, {col}) is outside the {g.rows} × {g.cols} tile")
        tw, tl = self._one(322), self._one(323)
        across = -(-g.cols // tw)
        index = (row // tl) * across + col // tw
        offset, size = self._tags[324][index], self._tags[325][index]
        with open(self.path, "rb") as f:
            f.seek(offset)
            raw = f.read(size)
        if len(raw) != size:
            raise TileFormatError(f"{self.path.name}: block {index} is cut short")
        try:
            data = zlib.decompress(raw)
        except zlib.error as e:
            raise TileFormatError(f"{self.path.name}: block {index} won't inflate: {e}") from e
        if len(data) != tw * tl * 4:
            raise TileFormatError(f"{self.path.name}: block {index} has {len(data)} bytes, "
                                  f"expected {tw * tl * 4}")  # fmt: skip
        value = float(_undo_float_predictor(data, tw, tl)[row % tl, col % tw])
        if not math.isfinite(value) or value == NODATA:
            raise TileFormatError(f"{self.path.name}: posting ({row}, {col}) holds no data "
                                  f"({value})")  # fmt: skip
        return value

    # -- header ----------------------------------------------------------------------
    def _read_ifd(self) -> dict[int, tuple]:
        head = self._head
        if head[:4] != b"II*\0":
            raise TileFormatError(f"{self.path.name}: not a classic little-endian TIFF")
        (ifd,) = struct.unpack_from("<I", head, 4)
        (count,) = self._unpack("<H", ifd)
        tags = {}
        for i in range(count):
            tag, typ, n, value_or_offset = self._unpack("<HHII", ifd + 2 + 12 * i)
            if typ not in _TYPES:
                continue  # a field type this reader never needs
            fmt = _TYPES[typ]
            size = _SIZES[fmt] * n
            at = ifd + 2 + 12 * i + 8 if size <= 4 else value_or_offset
            tags[tag] = self._unpack(f"<{n}{fmt}", at)
        return tags

    def _unpack(self, fmt: str, at: int) -> tuple:
        size = struct.calcsize(fmt)
        if at + size > len(self._head):
            with open(self.path, "rb") as f:
                f.seek(at)
                raw = f.read(size)
            if len(raw) != size:
                raise TileFormatError(f"{self.path.name}: header points past the end")
            return struct.unpack(fmt, raw)
        return struct.unpack_from(fmt, self._head, at)

    def _one(self, tag: int) -> int:
        if tag not in self._tags or len(self._tags[tag]) != 1:
            raise TileFormatError(f"{self.path.name}: TIFF tag {tag} missing or not single")
        return self._tags[tag][0]

    def _read_grid(self, tile: TileId) -> Grid:
        name = self.path.name
        expect = {258: 32, 259: 8, 277: 1, 284: 1, 317: 3, 339: 3}
        got = {tag: self._one(tag) for tag in expect}
        if got != expect:
            raise TileFormatError(f"{name}: expected float32, DEFLATE, floating-point "
                                  f"predictor, one band (tags {expect}), got {got}")  # fmt: skip
        if 322 not in self._tags or 324 not in self._tags or 325 not in self._tags:
            raise TileFormatError(f"{name}: not internally tiled")
        if self._geokey(1025) != _PIXEL_IS_POINT:
            raise TileFormatError(f"{name}: GTRasterTypeGeoKey is {self._geokey(1025)}, not 2 "
                                  f"(pixel is point) as GLO-30 is")  # fmt: skip
        if self._geokey(2048) != 4326:
            raise TileFormatError(f"{name}: not on WGS 84 latitude/longitude (EPSG:4326)")
        scale, tie = self._tags.get(33550), self._tags.get(33922)
        if not scale or not tie or len(tie) != 6 or tie[:3] != (0.0, 0.0, 0.0):
            raise TileFormatError(f"{name}: no single tiepoint at pixel (0, 0) and scale")
        rows, cols = self._one(257), self._one(256)
        dlon, dlat = _header_fraction(scale[0], name), _header_fraction(scale[1], name)
        west, north = _header_fraction(tie[3], name), _header_fraction(tie[4], name)
        if (north, west) != (tile.south + 1, tile.west):
            raise TileFormatError(f"{name}: pixel (0, 0) is at ({float(north)}, {float(west)}), "
                                  f"not the tile's north-west corner")  # fmt: skip
        if rows * dlat != 1 or cols * dlon != 1:
            raise TileFormatError(f"{name}: {rows} × {cols} postings don't span 1°")
        n_blocks = -(-rows // self._one(323)) * -(-cols // self._one(322))
        if len(self._tags[324]) != n_blocks or len(self._tags[325]) != n_blocks:
            raise TileFormatError(f"{name}: expected {n_blocks} blocks")
        return Grid(rows, cols, north, west, dlat, dlon)

    def _geokey(self, key: int) -> int | None:
        keys = self._tags.get(34735, ())
        for i in range(4, len(keys) - 3, 4):
            if keys[i] == key and keys[i + 1] == 0 and keys[i + 2] == 1:
                return keys[i + 3]
        return None


def _header_fraction(value: float, name: str) -> Fraction:
    """A header number as the fraction it stands for (1/3600, 1/2400, 60, …).

    Real tiles don't always hold the nearest double: N59 E009's column spacing is
    0.00041666666666666664, one rounding step below 1/2400. So a value counts as the
    fraction within a relative 1e-12, far below any real spacing difference."""
    frac = Fraction(value).limit_denominator(1_000_000)
    if not math.isclose(float(frac), value, rel_tol=1e-12, abs_tol=0.0):
        raise TileFormatError(f"{name}: header value {value!r} is not a simple fraction")
    return frac


def _undo_float_predictor(data: bytes, width: int, length: int) -> np.ndarray:
    """Undo TIFF's floating-point predictor (Adobe TIFF Technical Note 3): bytes are
    differenced along each row, laid out as byte planes, most significant first."""
    planes = np.frombuffer(data, dtype=np.uint8).reshape(length, 4 * width)
    planes = np.cumsum(planes, axis=1, dtype=np.uint8)  # wraps mod 256, as encoded
    return planes.reshape(length, 4, width).transpose(0, 2, 1).copy().view(">f4")[..., 0]


def exact_decimal(x: float) -> Fraction:
    """A coordinate as the decimal written in a settings file, exactly (59.669 is
    59669/1000, not the nearest binary float), so halfway cases are decided exactly."""
    return Fraction(repr(float(x)))


@dataclass(frozen=True)
class FetchedTile:
    """One tile downloaded by :func:`fetch_checked` and confirmed against its ETag."""

    tile: TileId
    url: str
    path: Path
    bytes: int
    etag: str  # the bucket's ETag, quotes included: the MD5 of the bytes
    sha256: str


def fetch_checked(http: HttpClient, dem_url: str, tile: TileId, folder: Path) -> FetchedTile:
    """Download one tile into ``folder`` and check it against the bucket's checksum.

    The bucket publishes no checksum file, but S3 gives an object uploaded in one part
    an ETag that is the MD5 of its bytes (checked on the two real tiles, 2026-11-26).
    A tile whose ETag isn't such an MD5 (a multipart upload) can't be checked, so it is
    refused rather than trusted. ``If-Match`` makes S3 refuse the download if the object
    changed after the HEAD. Raises :class:`TileFetchError`; on any failure nothing is
    left in ``folder``.
    """
    url = f"{dem_url}/{tile.key}"
    try:
        etag = http.head(url).headers.get("ETag")
        if not etag or not re.fullmatch(r'"[0-9a-f]{32}"', etag):
            raise TileFetchError(f"tile {tile.name}: the bucket's ETag {etag!r} is not a "
                                 f"plain MD5, so the download can't be checked")  # fmt: skip
        dl = http.download(url, Path(folder) / f"{tile.name}.tif", headers={"If-Match": etag})
    except HttpError as e:
        raise TileFetchError(f"tile {tile.name} could not be fetched from {url}: {e}") from e
    md5 = hashlib.md5()
    with open(dl.path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            md5.update(chunk)
    if f'"{md5.hexdigest()}"' != etag:
        dl.path.unlink()
        raise TileFetchError(f"tile {tile.name}: MD5 {md5.hexdigest()} of the download "
                             f"doesn't match the bucket's ETag {etag}")  # fmt: skip
    return FetchedTile(tile, url, dl.path, dl.bytes, etag, dl.sha256)


@dataclass(frozen=True)
class Reading:
    """The height at the posting nearest a place, and exactly where it was read."""

    metres: float  # above the EGM2008 geoid; GLO-30 is a surface model
    tile: TileId  # the tile holding the posting (maybe the floor tile's neighbour)
    path: Path  # the file it was read from
    row: int
    col: int
    lat: float  # the posting's position
    lon: float


def read_height(lat: float, lon: float, tile_file: Callable[[TileId], Path]) -> Reading:
    """The height at the GLO-30 posting nearest (``lat``, ``lon``) (D75 items 1–2).

    ``tile_file(tile)`` gives a local, checked copy of a tile; it is asked for the tile
    named by the floor of the coordinates first. A tile's postings stop one spacing
    short of its south and east edges, so the nearest posting can be row 0 or column 0
    of the tile below or to the east: that tile is then asked for and read instead (at
    most one step each way). Raises :class:`TileFormatError` naming the tile, and lets
    ``tile_file``'s own errors through.
    """
    plat, plon = exact_decimal(lat), exact_decimal(lon)
    tile = TileId.containing(plat, plon)
    for _ in range(3):
        path = tile_file(tile)
        try:
            t = Tile(path, tile)
            row, col = t.grid.nearest(plat, plon)
            if row == t.grid.rows:
                tile = tile.south_neighbour()
            elif col == t.grid.cols:
                tile = tile.east_neighbour()
            else:
                return Reading(t.height(row, col), tile, Path(path), row, col,
                               *t.grid.centre(row, col))  # fmt: skip
        except TileFormatError as e:
            raise TileFormatError(f"tile {tile.name}: {e}") from e
    # unreachable: after one step south and one east the posting is inside
    raise TileFormatError(f"no tile holds the posting nearest ({lat}, {lon})")
