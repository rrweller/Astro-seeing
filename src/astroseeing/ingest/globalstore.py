"""Global requests → land/night ``global-cells`` stores, in time slices (roadmap K7, D138).

A global request is far too big to decode at once: 16 days of hourly pressure levels
are 55,680 fields of 1,038,240 points, ~231 GB as float32 (24 GB of RAM on the CT).
So this path never holds more than one variable for one time slice:

1. **Index** the GRIB in one pass: each message's byte offset, length, variable, time
   and level. Every (variable, time, level) slot must be there exactly once.
2. **Masks.** The land + 1 km buffer cells come from the land-mask store (`astro
   build-landmask`, D20/D22), whose axes must equal the request grid. The night mask is
   the ingest rule (D8, D18): keep a cell's hour when the Sun is below −12° at any
   minute in [t − 30 min, t + 30 min). Both are counted in the store's ``qc``.
3. **Write** into a temp store next to the final path, variable by variable (sorted)
   and slice by slice (time order): read that slice's messages, keep the land cells, set
   night-dropped values to NaN, write, read the slice back and compare it bit for bit.
   The content hash is fed slice by slice; because time is the first axis, it is the
   same SHA-256 :meth:`~astroseeing.ingest.store.Prepared.content_sha256` would give for
   the whole arrays.
4. fsync, rename, then read the final store back slice by slice and check its hash.

Each data array is chunked (slice, all levels, ~4 MB of cells) and sharded one shard
per slice, so a slice is written as whole shards (no read-modify-write on NFS) and a
16-day request is 16 shard files per variable.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from astroseeing.config import load_config
from astroseeing.ingest.store import (
    TARGET_CHUNK_BYTES,
    TIME_UNITS,
    WriteResult,
    _fsync_tree,
    choose_chunks,
    choose_shards,
)
from astroseeing.qc import QCCounts

log = logging.getLogger(__name__)

LAYOUT = "global-cells"
#: Hours per slice: one day of one variable is ~1 GB at 29 levels (D138).
SLICE_HOURS = 24
#: The ingest night rule (D8): the Sun below this at any minute of the hour's window.
NIGHT_SUN_BELOW_DEG = -12.0
_MISSING = 1.0e20


def is_global(req) -> bool:
    """A request for the whole globe (region ``global``, no area)."""
    g = req.expected["grid"]
    whole = (
        g["lat_first"] == 90.0
        and g["lat_last"] == -90.0
        and g["lon_first"] == 0.0
        and abs(g["nlon"] * g["step"] - 360.0) < 1e-9
    )
    return req.region.split("@", 1)[0] == "global" and whole


# --- masks ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LandCells:
    """The grid points kept (land + buffer), in grid order (north → south, west → east)."""

    iy: np.ndarray
    ix: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    nlat: int
    nlon: int
    source: dict[str, Any]

    @property
    def index(self) -> np.ndarray:
        return (self.iy * self.nlon + self.ix).astype(np.int64)

    @property
    def n_grid(self) -> int:
        return self.nlat * self.nlon

    @classmethod
    def from_keep(cls, lat_axis, lon_axis, keep, source) -> LandCells:
        keep = np.asarray(keep, bool)
        iy, ix = np.nonzero(keep)
        lat, lon = np.asarray(lat_axis)[iy], np.asarray(lon_axis)[ix]
        return cls(iy, ix, lat, lon, keep.shape[0], keep.shape[1], source)


def grid_axes(expected: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """Latitudes (north → south) and longitudes (west → east) of a request's grid."""
    grid = expected["grid"]
    lat = np.linspace(grid["lat_first"], grid["lat_last"], grid["nlat"])
    lon = grid["lon_first"] + grid["step"] * np.arange(grid["nlon"])
    return lat, lon


def landmask_path(data_root: Path) -> Path:
    cfg = load_config("landmask")
    return Path(data_root) / cfg["store_dir"] / cfg["stores"]["era5_cells"]


def load_land_cells(data_root: Path, expected: dict[str, Any]) -> LandCells:
    """The land + buffer cells of the land-mask store, refusing a grid that differs."""
    import zarr

    path = landmask_path(data_root)
    g = zarr.open_group(str(path), mode="r", zarr_format=3)
    lat, lon, keep = g["latitude"][...], g["longitude"][...], g["keep"][...]
    want_lat, want_lon = grid_axes(expected)
    if (
        lat.shape != want_lat.shape
        or lon.shape != want_lon.shape
        or not np.allclose(lat, want_lat, atol=1e-6)
        or not np.allclose(np.mod(lon, 360.0), want_lon, atol=1e-6)
    ):
        raise ValueError(f"land mask {path} grid {lat.size}x{lon.size} differs from the request")
    digest = g.attrs.get("content_sha256")
    if not digest:  # provenance must name the exact input (AGENTS.md)
        raise ValueError(f"land mask {path} has no content_sha256 attribute")
    source = {"store": str(path), "content_sha256": digest}
    return LandCells.from_keep(want_lat, want_lon, keep, source)


def request_times(expected: dict[str, Any]) -> np.ndarray:
    return np.array([np.datetime64(t, "s") for t in expected["times"]], dtype="datetime64[s]")


def night_keep(lat: np.ndarray, lon: np.ndarray, times: np.ndarray, sun=None) -> np.ndarray:
    """(time, cell) True where the ingest night rule keeps the value."""
    from astroseeing.solar.darkness import night_hours_to_keep
    from astroseeing.solar.sun import SunTable, load_ephemeris

    unix = times.astype("datetime64[s]").astype(np.int64).astype(np.float64)
    if sun is None:
        eph, ts = load_ephemeris()
        start = dt.datetime.fromtimestamp(unix.min(), dt.UTC) - dt.timedelta(hours=2)
        end = dt.datetime.fromtimestamp(unix.max(), dt.UTC) + dt.timedelta(hours=2)
        sun = SunTable.build(start, end, eph, ts)
    out = np.empty((unix.size, lat.size), dtype=bool)
    for j, t in enumerate(unix):  # one hour at a time keeps the temporaries small
        out[j] = night_hours_to_keep(lat, lon, np.array([t]), sun, NIGHT_SUN_BELOW_DEG)[:, 0]
    return out


# --- GRIB index ----------------------------------------------------------------------


@dataclass(frozen=True)
class GribIndex:
    """``where[var][t, l] = (offset, length)`` of every message."""

    offsets: dict[str, np.ndarray]  # (time, level) int64
    lengths: dict[str, np.ndarray]


def index_grib(path: Path, expected: dict[str, Any]) -> GribIndex:
    import eccodes as ec

    short = list(expected["short_names"])
    levels = expected.get("levels") or [None]
    t_index = {t: i for i, t in enumerate(expected["times"])}
    l_index = {None if lv is None else int(lv): i for i, lv in enumerate(levels)}
    shape = (len(t_index), len(levels))
    offsets = {s: np.full(shape, -1, np.int64) for s in short}
    lengths = {s: np.zeros(shape, np.int64) for s in short}
    g = expected["grid"]
    with open(path, "rb") as f:
        while (h := ec.codes_grib_new_from_file(f)) is not None:
            try:
                if ec.codes_get(h, "iScansNegatively") or ec.codes_get(h, "jScansPositively"):
                    raise ValueError("unexpected GRIB scanning mode (expect N→S, W→E)")
                if ec.codes_get(h, "jPointsAreConsecutive"):
                    raise ValueError("unexpected GRIB point order")
                if (ec.codes_get(h, "Nj"), ec.codes_get(h, "Ni")) != (g["nlat"], g["nlon"]):
                    raise ValueError("unexpected GRIB grid size")
                first = (
                    ec.codes_get(h, "latitudeOfFirstGridPointInDegrees"),
                    ec.codes_get(h, "longitudeOfFirstGridPointInDegrees") % 360.0,
                )
                if abs(first[0] - g["lat_first"]) > 1e-6 or abs(first[1] - g["lon_first"]) > 1e-6:
                    raise ValueError(f"unexpected GRIB first grid point {first}")
                sn = ec.codes_get(h, "shortName")
                d, tt = ec.codes_get(h, "validityDate"), ec.codes_get(h, "validityTime")
                key = dt.datetime.strptime(f"{d:08d}{tt:04d}", "%Y%m%d%H%M").strftime(
                    "%Y-%m-%dT%H:%M"
                )
                lv = int(ec.codes_get(h, "level")) if levels != [None] else None
                if sn not in offsets or key not in t_index or lv not in l_index:
                    raise ValueError(f"unexpected GRIB message {sn} {key} level {lv}")
                ti, li = t_index[key], l_index[lv]
                if offsets[sn][ti, li] >= 0:
                    raise ValueError(f"duplicate GRIB message {sn} {key} level {lv}")
                offsets[sn][ti, li] = ec.codes_get_message_offset(h)
                lengths[sn][ti, li] = ec.codes_get_message_size(h)
            finally:
                ec.codes_release(h)
    for s in short:
        if (offsets[s] < 0).any():
            raise ValueError(f"{path}: {int((offsets[s] < 0).sum())} fields of {s} missing")
    return GribIndex(offsets, lengths)


def read_slice(f, idx: GribIndex, var: str, t0: int, t1: int, cells: LandCells, qc: QCCounts):
    """(t1 − t0, levels, cells) float32 of one variable, land cells only."""
    import eccodes as ec

    off, ln = idx.offsets[var][t0:t1], idx.lengths[var][t0:t1]
    out = np.empty((t1 - t0, off.shape[1], cells.iy.size), dtype=np.float32)
    flat = cells.index
    for ti in range(t1 - t0):
        for li in range(off.shape[1]):
            f.seek(int(off[ti, li]))
            h = ec.codes_new_from_message(f.read(int(ln[ti, li])))
            try:
                ec.codes_set(h, "missingValue", _MISSING)
                raw = ec.codes_get_values(h)
            finally:
                ec.codes_release(h)
            vals = raw[flat]
            miss = vals == _MISSING
            qc.add(f"grib_missing_values_{var}", int(miss.sum()), vals.size)
            out[ti, li] = np.where(miss, np.nan, vals).astype(np.float32)
    return out


def apply_night(block: np.ndarray, keep: np.ndarray, var: str, qc: QCCounts) -> np.ndarray:
    drop = np.broadcast_to(~keep[:, None, :], block.shape)
    qc.add(f"night_masked_values_{var}", int(drop.sum()), block.size)
    block[drop] = np.nan
    return block


# --- store ---------------------------------------------------------------------------


def _slices(n: int, step: int):
    for t0 in range(0, n, step):
        yield t0, min(n, t0 + step)


def _coords(expected, cells: LandCells) -> dict[str, tuple[tuple[str, ...], np.ndarray]]:
    times = request_times(expected).astype(np.int64)
    out: dict[str, tuple[tuple[str, ...], np.ndarray]] = {"time": (("time",), times)}
    if expected.get("levels"):
        out["level"] = (("level",), np.asarray(expected["levels"], dtype=np.float64))
    out["cell_lat"] = (("cell",), cells.lat.astype(np.float64))
    out["cell_lon"] = (("cell",), cells.lon.astype(np.float64))
    out["cell_index"] = (("cell",), cells.index)
    return out


def _hash_coords(h, coords) -> None:
    for name in sorted(coords):
        dims, arr = coords[name]
        h.update(name.encode())
        h.update(json.dumps(dims).encode())
        h.update(np.ascontiguousarray(arr).tobytes())


def write_global_store(
    final: Path,
    grib: Path,
    expected: dict[str, Any],
    cells: LandCells,
    attrs: dict[str, Any],
    slice_hours: int = SLICE_HOURS,
    sun=None,
) -> WriteResult:
    """Write ``grib`` as a ``global-cells`` store at ``final`` (atomic, never overwrites)."""
    import zarr
    from zarr.codecs import BloscCodec

    final = Path(final)
    if final.exists():
        problems = compare_global_store(final, grib, expected, slice_hours, sun)
        if problems:
            raise FileExistsError(
                f"{final} exists with different content; not overwriting "
                f"(ASK Riley): {problems[:3]}"
            )
        g = zarr.open_group(str(final), mode="r", zarr_format=3)
        return WriteResult(
            final,
            g.attrs["content_sha256"],
            True,
            QCCounts.from_dict(g.attrs["qc"]),
            g.attrs.get("provenance"),
        )
    stale = sorted(final.parent.glob(f".{final.name}.tmp-*")) if final.parent.exists() else []
    for p in stale:  # never deleted here: a person removes them once no run is active
        log.warning("stale temp store from an earlier run: %s", p)
    idx = index_grib(grib, expected)
    coords = _coords(expected, cells)
    times = request_times(expected)
    keep = night_keep(cells.lat, cells.lon, times, sun)
    qc = QCCounts()
    qc.add("cells_dropped_not_land", cells.n_grid - cells.iy.size, cells.n_grid)
    nl = len(expected.get("levels") or [None])
    shape = (times.size, nl, cells.iy.size)
    dims = ("time", "level", "cell")
    chunks = choose_chunks(
        (min(slice_hours, times.size), nl, cells.iy.size), dims, 4, TARGET_CHUNK_BYTES
    )
    shards = choose_shards((chunks[0], nl, cells.iy.size), chunks)
    h = hashlib.sha256()
    _hash_coords(h, coords)

    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.parent / f".{final.name}.tmp-{uuid.uuid4().hex[:12]}"
    try:
        g = zarr.open_group(str(tmp), mode="w-", zarr_format=3)
        for name, (cdims, arr) in coords.items():
            a = g.create_array(
                name,
                shape=arr.shape,
                dtype=arr.dtype,
                chunks=tuple(max(1, n) for n in arr.shape),
                dimension_names=cdims,
                attributes={"units": TIME_UNITS, "calendar": "proleptic_gregorian"}
                if name == "time"
                else {},
            )
            a[...] = arr
        comp = [BloscCodec(cname="zstd", clevel=5, shuffle="shuffle")]
        with open(grib, "rb") as f:
            for var in sorted(expected["short_names"]):
                a = g.create_array(
                    var,
                    shape=shape,
                    dtype=np.float32,
                    chunks=chunks,
                    shards=shards,
                    compressors=comp,
                    fill_value=np.nan,
                    dimension_names=dims,
                )
                h.update(var.encode())
                for t0, t1 in _slices(times.size, chunks[0]):
                    block = read_slice(f, idx, var, t0, t1, cells, qc)
                    block = apply_night(block, keep[t0:t1], var, qc)
                    a[t0:t1] = block
                    back = a[t0:t1]
                    if not np.array_equal(back, block, equal_nan=True):
                        raise OSError(f"read-back of {tmp} {var}[{t0}:{t1}] differs")
                    h.update(memoryview(np.ascontiguousarray(block)))
                    log.info("%s: %s hours %d-%d written and read back", final.name, var, t0, t1)
                    del block, back
        digest = h.hexdigest()
        g.attrs.update(
            {
                **attrs,
                "layout": LAYOUT,
                "content_sha256": digest,
                "qc": qc.as_dict(),
                "slice_hours": int(chunks[0]),
            }
        )
        _fsync_tree(tmp)
        os.rename(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)  # our own temp directory only
        raise
    fd = os.open(final.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    problems = self_check_global_store(final, digest)
    if problems:
        raise OSError(f"verification of {final} after rename failed: {problems}")
    return WriteResult(final, digest, False, qc, attrs.get("provenance"))


COORD_NAMES = ("time", "level", "cell_lat", "cell_lon", "cell_index")


def _store_parts(g) -> tuple[Any, list[str]]:
    """A hasher already fed the store's coordinates, and its data variable names."""
    names = {n for n, _ in g.arrays()}
    coords = {
        n: (tuple(g[n].metadata.dimension_names), g[n][...]) for n in COORD_NAMES if n in names
    }
    h = hashlib.sha256()
    _hash_coords(h, coords)
    return h, sorted(names - set(COORD_NAMES))


def _store_hash(path: Path) -> str:
    """The store's content hash, read one slice of one variable at a time."""
    import zarr

    g = zarr.open_group(str(path), mode="r", zarr_format=3)
    h, variables = _store_parts(g)
    step = int(g.attrs["slice_hours"])
    for var in variables:
        a = g[var]
        h.update(var.encode())
        for t0, t1 in _slices(a.shape[0], step):
            h.update(memoryview(np.ascontiguousarray(a[t0:t1])))
    return h.hexdigest()


def self_check_global_store(path: Path, expected_sha256: str) -> list[str]:
    """Check a store against a recorded content hash without the source GRIB."""
    import zarr

    problems = []
    digest = _store_hash(path)
    if digest != expected_sha256:
        problems.append(f"content sha256 {digest} != recorded {expected_sha256}")
    attr = zarr.open_group(str(path), mode="r", zarr_format=3).attrs.get("content_sha256")
    if attr != expected_sha256:
        problems.append("content_sha256 attribute differs from the recorded value")
    return problems


def compare_global_store(
    path: Path, grib: Path, expected: dict[str, Any], slice_hours: int | None = None, sun=None
) -> list[str]:
    """Bit-for-bit check of a store against its GRIB, one slice at a time.

    The cells are the store's own (``cell_index``); the night mask is recomputed from
    the rule. Returns the problems found (empty: the store matches).
    """
    import zarr

    g = zarr.open_group(str(path), mode="r", zarr_format=3)
    problems: list[str] = []
    if g.attrs.get("layout") != LAYOUT:
        return [f"{path} is not a {LAYOUT} store"]
    idx_flat = g["cell_index"][...]
    nlat, nlon = expected["grid"]["nlat"], expected["grid"]["nlon"]
    iy, ix = np.divmod(idx_flat, nlon)
    lat_axis, lon_axis = grid_axes(expected)
    keep_grid = np.zeros((nlat, nlon), bool)
    keep_grid[iy, ix] = True
    cells = LandCells.from_keep(lat_axis, lon_axis, keep_grid, {})
    if not np.array_equal(cells.index, idx_flat):
        return ["cell_index is not in grid order"]
    times = request_times(expected)
    if not np.array_equal(g["time"][...], times.astype(np.int64)):
        return ["time axis differs from the request"]
    if not np.array_equal(g["cell_lat"][...], cells.lat) or not np.array_equal(
        g["cell_lon"][...], cells.lon
    ):
        problems.append("cell coordinates differ from the grid")
    keep = night_keep(cells.lat, cells.lon, times, sun)
    step = int(slice_hours or g.attrs["slice_hours"])
    idx = index_grib(grib, expected)
    qc = QCCounts()
    h, variables = _store_parts(g)
    if variables != sorted(expected["short_names"]):
        return [*problems, f"variables {variables} != {sorted(expected['short_names'])}"]
    with open(grib, "rb") as f:
        for var in variables:
            a = g[var]
            h.update(var.encode())
            for t0, t1 in _slices(times.size, step):
                block = apply_night(
                    read_slice(f, idx, var, t0, t1, cells, qc), keep[t0:t1], var, qc
                )
                got = a[t0:t1]
                if not np.array_equal(got, block, equal_nan=True):
                    problems.append(f"{var}[{t0}:{t1}]: values differ")
                h.update(memoryview(np.ascontiguousarray(got)))
    if g.attrs.get("content_sha256") != h.hexdigest():
        problems.append("content_sha256 attribute mismatch")
    return problems
    with open(grib, "rb") as f:
        for var in sorted(expected["short_names"]):
            a = g[var]
            for t0, t1 in _slices(times.size, step):
                block = apply_night(
                    read_slice(f, idx, var, t0, t1, cells, qc), keep[t0:t1], var, qc
                )
                if not np.array_equal(a[t0:t1], block, equal_nan=True):
                    problems.append(f"{var}[{t0}:{t1}]: values differ")
    if g.attrs.get("content_sha256") != _store_hash(path):
        problems.append("content_sha256 attribute mismatch")
    return problems
