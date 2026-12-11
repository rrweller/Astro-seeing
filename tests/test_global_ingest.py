"""Global requests: land + 1 km buffer cells, night hours only, read and written in time
slices so a 104 GB request never has to fit in memory (roadmap K7, D138)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pytest

from astroseeing.download.requests import RequestSpec
from astroseeing.ingest.decode import decode_grib
from astroseeing.ingest.pipeline import (
    cleanup_raw,
    ingest_pending,
    store_path,
    store_problems,
    verify_pending,
)
from astroseeing.ingest.store import read_store
from astroseeing.manifest import Manifest
from astroseeing.solar.darkness import night_hours_to_keep
from astroseeing.solar.sun import SunTable, to_unix
from astroseeing.synthetic import write_synthetic_grib

from fakes import era5_param_ids

GRID = 30.0  # 7 × 12 points: a whole globe, small enough for a test
HOURS = (0, 6, 12, 18)
DATES = (dt.date(2023, 6, 20), dt.date(2023, 6, 21))


def global_spec(**kw) -> RequestSpec:
    args = dict(
        kind="pl",
        region="global",
        dates=DATES,
        area=None,
        variables=("geopotential", "temperature", "fraction_of_cloud_cover"),
        levels=(1000, 500, 50),
        hours=HOURS,
        grid=GRID,
    )
    args.update(kw)
    return RequestSpec(**args)


def write_landmask(data_root: Path, keep: np.ndarray, grid: float = GRID) -> None:
    """A land-mask store laid out like `astro build-landmask`'s ERA5-cells store."""
    import zarr

    nlat, nlon = keep.shape
    p = data_root / "static" / "landmask" / "era5_0p25_cells_v1.zarr"
    g = zarr.open_group(str(p), mode="w", zarr_format=3)
    g.create_array("latitude", data=np.linspace(90.0, -90.0, nlat))
    g.create_array("longitude", data=np.arange(nlon) * grid)
    g.create_array("keep", data=keep)
    g.attrs["content_sha256"] = "test-landmask"


def land_keep() -> np.ndarray:
    keep = np.zeros((7, 12), bool)
    keep[2:5, 0:6] = True  # 18 "land" cells, 30°N..30°S, 0..150°E
    keep[6, :] = True  # and the South Pole row
    return keep


@pytest.fixture
def world(tmp_path):
    m = Manifest(tmp_path / "state" / "manifest.sqlite")
    data_root = tmp_path / "data"
    data_root.mkdir()
    write_landmask(data_root, land_keep())
    spec = global_spec()
    rid = m.add_request(spec)
    grib = tmp_path / "staging" / "grib" / "global.grib"
    grib.parent.mkdir(parents=True)
    write_synthetic_grib(grib, spec.expected(), era5_param_ids())
    m.transition(rid, ["planned"], "submitted", cds_request_id="job")
    from astroseeing.download.downloader import sha256_file

    m.add_file(rid, grib, grib.stat().st_size, sha256_file(grib), 1.0)
    m.transition(rid, ["submitted"], "downloaded")
    assert verify_pending(m) == {"verified": 1, "failed": 0}
    yield {"m": m, "rid": rid, "grib": grib, "data_root": data_root, "spec": spec, "tmp": tmp_path}
    m.close()


def expected_night(spec: RequestSpec, ephemeris, lat, lon) -> np.ndarray:
    eph, ts = ephemeris
    times = [dt.datetime.fromisoformat(t + "+00:00") for t in spec.expected()["times"]]
    sun = SunTable.build(
        times[0] - dt.timedelta(hours=2), times[-1] + dt.timedelta(hours=2), eph, ts
    )
    unix = np.array([float(to_unix(t)) for t in times])
    return night_hours_to_keep(lat, lon, unix, sun, -12.0).T  # (time, cell)


def test_a_global_request_stores_land_cells_at_night_and_matches_the_grib(world, ephemeris):
    m, rid, data_root = world["m"], world["rid"], world["data_root"]
    out = ingest_pending(m, data_root, {"test": True})
    assert out["ingested"] == 1 and out["refused_unmasked"] == 0
    req = m.get(rid)
    arrays, attrs = read_store(store_path(data_root, req))
    assert attrs["layout"] == "global-cells"
    iy, ix = np.nonzero(land_keep())
    np.testing.assert_array_equal(arrays["cell_index"], iy * 12 + ix)
    lat = np.linspace(90.0, -90.0, 7)[iy]
    lon = (np.arange(12) * GRID)[ix]
    np.testing.assert_array_equal(arrays["cell_lat"], lat)
    np.testing.assert_array_equal(arrays["cell_lon"], lon)

    night = expected_night(world["spec"], ephemeris, lat, lon)
    # Independent spot checks: 2023-06-20 12 UTC is noon on the equator at 0° (day) and
    # midnight at 180°; the South Pole is in polar night in June.
    t12 = 2  # times are 20th 00, 06, 12, 18, 21st 00, ...
    eq0 = int(np.nonzero((lat == 0) & (lon == 0))[0][0])
    pole = np.nonzero(lat == -90)[0]
    assert not night[t12, eq0] and night[:, pole].all()

    dec = decode_grib(world["grib"], req.expected)
    for var in ("z", "t", "cc"):
        want = dec.data[var][..., iy, ix]
        want = np.where(night[:, None, :], want, np.float32(np.nan))
        np.testing.assert_array_equal(arrays[var], want)
    n_dropped = int((~night).sum()) * 3  # three levels
    assert attrs["qc"]["night_masked_values_t"] == {"count": n_dropped, "total": night.size * 3}
    assert attrs["qc"]["cells_dropped_not_land"]["count"] == 84 - land_keep().sum()
    assert attrs["night_mask"]["sun_below_deg"] == -12.0
    assert attrs["land_mask"]["content_sha256"] == "test-landmask"
    assert attrs["provenance"]["manifest"]["request_id"] == rid


def test_cleanup_deletes_the_raw_grib_only_after_the_store_matches_it(world):
    m, rid, data_root, tmp = world["m"], world["rid"], world["data_root"], world["tmp"]
    ingest_pending(m, data_root, {})
    f = m.current_file(rid)
    assert store_problems(m, rid, f["id"], world["grib"], None) == []
    assert cleanup_raw(m, tmp / "staging") == {
        "deleted": 1,
        "recovered": 0,
        "skipped": 0,
        "failed": 0,
    }
    assert not world["grib"].exists()
    # once the GRIB is gone, the store is checked against its recorded content hash
    assert store_problems(m, rid, f["id"], None, None) == []


def test_cleanup_keeps_the_raw_grib_when_the_store_was_changed(world):
    import zarr

    m, rid, data_root, tmp = world["m"], world["rid"], world["data_root"], world["tmp"]
    ingest_pending(m, data_root, {})
    g = zarr.open_group(str(store_path(data_root, m.get(rid))), mode="r+", zarr_format=3)
    night = np.argwhere(np.isfinite(g["t"][...]))[0]
    g["t"][tuple(night)] = g["t"][tuple(night)] + 1.0
    f = m.current_file(rid)
    assert any("t[" in p for p in store_problems(m, rid, f["id"], world["grib"], None))
    assert store_problems(m, rid, f["id"], None, None)  # the hash no longer matches
    assert cleanup_raw(m, tmp / "staging")["skipped"] == 1
    assert world["grib"].exists()


def test_the_slice_length_changes_neither_the_values_nor_the_content_hash(world):
    from astroseeing.ingest.globalstore import load_land_cells, write_global_store

    req = world["m"].get(world["rid"])
    cells = load_land_cells(world["data_root"], req.expected)
    out = world["tmp"] / "out"
    whole = write_global_store(out / "a.zarr", world["grib"], req.expected, cells, {})
    sliced = write_global_store(
        out / "b.zarr", world["grib"], req.expected, cells, {}, slice_hours=3
    )
    assert whole.content_sha256 == sliced.content_sha256
    a, attrs_a = read_store(whole.path)
    b, attrs_b = read_store(sliced.path)
    for k in a:
        np.testing.assert_array_equal(a[k], b[k])
    assert attrs_a["qc"] == attrs_b["qc"] and attrs_b["slice_hours"] == 3
    assert not [p for p in out.iterdir() if ".tmp-" in p.name]


def test_an_existing_store_is_never_overwritten(world):
    import zarr

    m, rid, data_root = world["m"], world["rid"], world["data_root"]
    from astroseeing.ingest.globalstore import load_land_cells, write_global_store

    req = m.get(rid)
    cells = load_land_cells(data_root, req.expected)
    final = world["tmp"] / "out" / "s.zarr"
    first = write_global_store(final, world["grib"], req.expected, cells, {"run": 1})
    again = write_global_store(final, world["grib"], req.expected, cells, {"run": 2})
    assert again.already_present and again.content_sha256 == first.content_sha256
    g = zarr.open_group(str(final), mode="r+", zarr_format=3)
    g["z"][0, 0, 0] = g["z"][0, 0, 0] + 1.0
    with pytest.raises(FileExistsError):
        write_global_store(final, world["grib"], req.expected, cells, {})


def test_a_land_mask_on_another_grid_fails_the_ingest_and_writes_nothing(world):
    m, rid, data_root = world["m"], world["rid"], world["data_root"]
    import shutil

    shutil.rmtree(data_root / "static")
    write_landmask(data_root, np.ones((13, 24), bool), grid=15.0)
    out = ingest_pending(m, data_root, {})
    assert out["failed"] == 1
    assert "differs from the request" in m.get(rid).last_error
    assert not (data_root / "era5").exists() or not any((data_root / "era5").rglob("*.zarr"))


def test_a_missing_message_fails_the_ingest_and_leaves_no_temp(world):
    data_root, spec = world["data_root"], world["spec"]
    from astroseeing.ingest.globalstore import load_land_cells, write_global_store

    short = world["tmp"] / "short.grib"
    write_synthetic_grib(short, spec.expected(), era5_param_ids(), drop=1)
    cells = load_land_cells(data_root, spec.expected())
    final = world["tmp"] / "out" / "s.zarr"
    with pytest.raises(ValueError, match="missing"):
        write_global_store(final, short, spec.expected(), cells, {})
    assert not final.exists()
    assert not final.parent.exists() or not list(final.parent.iterdir())


def test_the_content_hash_is_the_same_as_the_whole_array_cells_layout_hash(world, ephemeris):
    """Hashing slice by slice gives the hash `prepare` gives for the whole arrays."""
    from astroseeing.ingest.store import prepare

    m, rid, data_root = world["m"], world["rid"], world["data_root"]
    ingest_pending(m, data_root, {})
    req = m.get(rid)
    _, attrs = read_store(store_path(data_root, req))
    iy, ix = np.nonzero(land_keep())
    lat, lon = np.linspace(90.0, -90.0, 7)[iy], (np.arange(12) * GRID)[ix]
    night = expected_night(world["spec"], ephemeris, lat, lon)
    whole = prepare(decode_grib(world["grib"], req.expected), land_keep(), night)
    assert attrs["content_sha256"] == whole.content_sha256()


def test_a_land_mask_without_a_content_hash_is_refused(world):
    import zarr

    m, rid, data_root = world["m"], world["rid"], world["data_root"]
    from astroseeing.ingest.globalstore import landmask_path

    g = zarr.open_group(str(landmask_path(data_root)), mode="r+", zarr_format=3)
    del g.attrs["content_sha256"]
    assert ingest_pending(m, data_root, {})["failed"] == 1
    assert "content_sha256" in m.get(rid).last_error
