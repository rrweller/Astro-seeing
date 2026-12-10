"""Surface values at a site's cells, on the site model series (#134, spec #128 decision 5,
D117).

The site model series reads surface values (total cloud, 2 m temperature, …) at the
same cells and hours as J, from the area's single-level stores (written by the real
ingest writer) or from the point-fetch stores (written by the point fetcher's own store
writer, against the fake CDS of ``tests/fakes.py``), and returns them per cell with
the cell's weight. Paranal (haslebacher2022) has four surrounding grid points.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pytest

from astroseeing.calibration import site_model_series
from astroseeing.download.timeseries import PointFetchConfig, PointFetcher, group_points
from astroseeing.manifest import Manifest
from astroseeing.repro import HourGrid

from fakes import TS_FAKE_FIELDS, FakeTimeseriesBackend
from repro_stores import axis, hourly, write_pl_store, write_sl_store, write_static_store

PARANAL = {"lat": -24.63, "lon": -70.40}
LAT = axis(-24.25, 4, -0.25)  # -24.25 … -25.00
LON = axis(-70.75, 4, 0.25)  # -70.75 … -70.00
START = dt.datetime(2021, 1, 1, tzinfo=dt.UTC)
END = START + dt.timedelta(days=3)
TIMES = hourly("2021-01-01T00:00", 72)
# North → south, then west → east, as the series lists its cells.
CELLS = [(-24.5, -70.5), (-24.5, -70.25), (-24.75, -70.5), (-24.75, -70.25)]
#: CDS name → the area store's short name (configs/era5.yaml) and the point setting.
VARS = {
    "total_cloud_cover": ("tcc", "chile_total_cloud"),
    "2m_temperature": ("2t", "chile_2m_temperature"),
}


def _fake_field(variable):
    """The fake CDS's daily cycle, the same at every point, as a field of (t, lat, lon)."""
    _, mean, amplitude = TS_FAKE_FIELDS[variable]
    t0 = TIMES[0].astype(np.int64)

    def f(t, la, lo):
        hours = (t - t0) / 3600.0
        return mean + amplitude * np.sin(2 * np.pi * hours / 24) + 0.0 * (la + lo)

    return f


def _pl(tmp_path):
    pl = write_pl_store(tmp_path / "pl.zarr", times=TIMES, lat=LAT, lon=LON)
    static = write_static_store(tmp_path / "static.zarr", lat=LAT, lon=LON)
    return pl, static


def _point_stores(tmp_path, variable, days=((1, 3),)):
    """Point-fetch stores of ``variable`` at Paranal's four points, one per period."""
    paths = []
    for i, (d0, d1) in enumerate(days):
        m = Manifest(tmp_path / f"state{i}" / "manifest.sqlite")
        f = PointFetcher(
            m, FakeTimeseriesBackend(), tmp_path / f"staging{i}", tmp_path / f"points{i}"
        )
        base = PointFetchConfig.from_config(VARS[variable][1])
        cfg = PointFetchConfig(
            **{**base.__dict__, "start": dt.date(2021, 1, d0), "end": dt.date(2021, 1, d1)}
        )
        pts = [p for p in group_points(cfg) if "haslebacher2022/paranal" in p.serves]
        assert len(pts) == 4
        f.plan(cfg, pts)
        assert f.run(poll_seconds=0).stored == 4
        paths += [r["path"] for r in f.rec.stores()]
    return [type(tmp_path)(p) for p in paths]


def _series(pl, static, *, surface_stores, surface, tmp_path, **kw):
    return site_model_series(
        [pl],
        static_store=static,
        **PARANAL,
        elevation_m=2635.0,
        start=START,
        end=END,
        expected=HourGrid(),
        surface=surface,
        surface_stores=surface_stores,
        data_root=tmp_path,
        **kw,
    )


@pytest.mark.parametrize("variable", list(VARS))
def test_a_point_store_value_equals_the_area_store_built_from_the_same_field(tmp_path, variable):
    pl, static = _pl(tmp_path)
    area = write_sl_store(
        tmp_path / "sl.zarr",
        times=TIMES,
        lat=LAT,
        lon=LON,
        fields={VARS[variable][0]: _fake_field(variable)},
    )
    points = _point_stores(tmp_path, variable)

    by_area = _series(pl, static, surface_stores=[area], surface=[variable], tmp_path=tmp_path)
    by_points = _series(pl, static, surface_stores=points, surface=[variable], tmp_path=tmp_path)

    a, p = by_area.surface[variable], by_points.surface[variable]
    np.testing.assert_array_equal(a.values, p.values)
    assert a.values.shape == (4, 72)
    assert list(a.points) == CELLS == [c.point for c in by_area.cells]
    np.testing.assert_array_equal(a.weights, [c.weight for c in by_area.cells])
    # Paranal by hand: -24.63 is 0.52 of the way from -24.5 to -24.75 (north weight
    # 0.48, south 0.52); -70.40 is 0.4 of the way from -70.5 to -70.25 (west 0.6).
    np.testing.assert_allclose(a.weights, [0.48 * 0.6, 0.48 * 0.4, 0.52 * 0.6, 0.52 * 0.4])
    np.testing.assert_allclose(p.blended(), a.weights @ a.values.astype(np.float64))
    # J is the same whatever surface values are asked for.
    plain = site_model_series(
        [pl],
        static_store=static,
        **PARANAL,
        elevation_m=2635.0,
        start=START,
        end=END,
        expected=HourGrid(),
        data_root=tmp_path,
    )
    np.testing.assert_array_equal(plain.j_above_observer, by_points.j_above_observer)
    assert plain.surface == {}


def test_surface_values_mix_area_and_point_stores_and_every_store_is_listed(tmp_path):
    import zarr

    pl, static = _pl(tmp_path)
    area = write_sl_store(
        tmp_path / "sl.zarr",
        times=TIMES,
        lat=LAT,
        lon=LON,
        fields={"zust": lambda t, la, lo: 0.3 + 0.0 * (t + la + lo)},
    )
    points = _point_stores(tmp_path, "total_cloud_cover")
    s = _series(
        pl,
        static,
        surface_stores=[area, *points],
        surface=["total_cloud_cover", "friction_velocity"],
        tmp_path=tmp_path,
    )
    np.testing.assert_allclose(s.surface["friction_velocity"].values, 0.3, rtol=1e-6)
    want = {
        (p.relative_to(tmp_path).as_posix(), zarr.open_group(str(p), mode="r").attrs[k])
        for p in (pl, static, area, *points)
        for k in ["content_sha256"]
    }
    assert {(r.store, r.content_sha256) for r in s.inputs} == want
    assert s.settings["surface"] == ["total_cloud_cover", "friction_velocity"]


def test_a_variable_no_store_holds_raises_naming_it_and_the_cell(tmp_path):
    pl, static = _pl(tmp_path)
    points = _point_stores(tmp_path, "total_cloud_cover")
    with pytest.raises(ValueError, match=r"'friction_velocity'.*\(-24\.5, -70\.5\)"):
        _series(pl, static, surface_stores=points, surface=["friction_velocity"], tmp_path=tmp_path)
    with pytest.raises(ValueError, match="not a single-level variable"):
        _series(pl, static, surface_stores=points, surface=["cloudiness"], tmp_path=tmp_path)


def _tcc(t, la, lo):
    return 0.5 + 0.0 * (t + la + lo)


def test_a_missing_or_duplicate_hour_in_an_area_store_raises_naming_the_first(tmp_path):
    pl, static = _pl(tmp_path)
    gappy = write_sl_store(
        tmp_path / "gap.zarr",
        times=np.delete(TIMES, [30, 40]),
        lat=LAT,
        lon=LON,
        fields={"tcc": _tcc},
    )
    with pytest.raises(
        ValueError, match=r"total_cloud_cover.*2 expected hours missing, first 2021-01-02T06:00:00Z"
    ):
        _series(
            pl, static, surface_stores=[gappy], surface=["total_cloud_cover"], tmp_path=tmp_path
        )
    a = write_sl_store(
        tmp_path / "a.zarr", times=TIMES[:50], lat=LAT, lon=LON, fields={"tcc": _tcc}
    )
    b = write_sl_store(
        tmp_path / "b.zarr", times=TIMES[48:], lat=LAT, lon=LON, fields={"tcc": _tcc}
    )
    with pytest.raises(ValueError, match=r"2 duplicate hours.*first 2021-01-03T00:00:00Z"):
        _series(pl, static, surface_stores=[a, b], surface=["total_cloud_cover"], tmp_path=tmp_path)


def test_a_missing_or_duplicate_hour_in_point_stores_raises_naming_the_first(tmp_path):
    pl, static = _pl(tmp_path)
    short = _point_stores(tmp_path / "short", "total_cloud_cover", days=((1, 2),))
    with pytest.raises(ValueError, match=r"24 expected hours missing, first 2021-01-03T00:00:00Z"):
        _series(pl, static, surface_stores=short, surface=["total_cloud_cover"], tmp_path=tmp_path)
    overlapping = _point_stores(tmp_path / "over", "total_cloud_cover", days=((1, 2), (2, 3)))
    with pytest.raises(ValueError, match=r"24 duplicate hours.*first 2021-01-02T00:00:00Z"):
        _series(
            pl,
            static,
            surface_stores=overlapping,
            surface=["total_cloud_cover"],
            tmp_path=tmp_path,
        )
