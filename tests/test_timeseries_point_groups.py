"""Four variables at the grid points around each Chile site (ticket #129, D69 item 4, D113).

Seams, all existing: the settings and point groups read from configs/timeseries.yaml;
the fetcher (plan, run, stores) against the fake backend in tests/fakes.py; the
``astro fetch-points`` command. The surface-pressure fetcher's own tests
(tests/test_timeseries_points.py) are the prior art and stay as they are.
"""

from __future__ import annotations

import datetime as dt
import json

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from astroseeing.download.timeseries import (
    PointFetchConfig,
    PointFetcher,
    group_points,
    read_point_store,
    setting_names,
    surrounding_grid_points,
)
from astroseeing.manifest import Manifest

from fakes import FakeTimeseriesBackend

CHILE = {
    "chile_surface_pressure": ("surface_pressure", "sp", "Pa"),
    "chile_2m_temperature": ("2m_temperature", "t2m", "K"),
    "chile_total_cloud": ("total_cloud_cover", "tcc", "(0 - 1)"),
    "chile_boundary_layer_height": ("boundary_layer_height", "blh", "m"),
}
DOI = "10.24381/1cf1ad76"

# --- the surrounding grid points ----------------------------------------------------------


def test_a_site_inside_a_cell_has_four_surrounding_points():
    # Paranal (-70.40, -24.63): between -70.50 and -70.25, and -24.75 and -24.50.
    assert surrounding_grid_points(-70.40, -24.63) == [
        (-70.5, -24.75), (-70.5, -24.5), (-70.25, -24.75), (-70.25, -24.5)
    ]  # fmt: skip


def test_a_site_on_a_grid_line_has_two_and_on_a_grid_node_one():
    # La Silla (-70.73, -29.25) lies on the -29.25 parallel.
    assert surrounding_grid_points(-70.73, -29.25) == [(-70.75, -29.25), (-70.5, -29.25)]
    assert surrounding_grid_points(-70.75, -29.3) == [(-70.75, -29.5), (-70.75, -29.25)]
    assert surrounding_grid_points(-70.75, -29.25) == [(-70.75, -29.25)]
    assert surrounding_grid_points(0.0, 0.0) == [(0.0, 0.0)]


@given(st.floats(-179.9, 179.9), st.floats(-89.9, 89.9))
def test_surrounding_points_are_the_corners_of_the_cell_holding_the_site(lon, lat):
    pts = surrounding_grid_points(lon, lat)
    assert len(pts) in (1, 2, 4) and len(set(pts)) == len(pts)
    for glon, glat in pts:
        assert (glon / 0.25).is_integer() and (glat / 0.25).is_integer()
        assert abs(glon - lon) < 0.25 and abs(glat - lat) < 0.25
    lons, lats = [p[0] for p in pts], [p[1] for p in pts]
    assert min(lons) - 1e-9 <= lon <= max(lons) + 1e-9
    assert min(lats) - 1e-9 <= lat <= max(lats) + 1e-9


# --- the settings and the Chile point group -------------------------------------------------


def test_four_chile_settings_one_variable_each_and_the_old_setting_kept():
    names = setting_names()
    assert "surface_pressure_points" in names and "point_groups" not in names
    for name, (variable, short, units) in CHILE.items():
        c = PointFetchConfig.from_config(name)
        assert (c.variable, c.short_name, c.units) == (variable, short, units)
        assert c.point_group == "chile" and c.sites is None
        assert (c.start, c.end) == (dt.date(2021, 1, 1), dt.date(2025, 12, 31))
        assert c.dataset == "reanalysis-era5-single-levels-timeseries"
    assert PointFetchConfig.from_config("chile_total_cloud").valid_range == (0.0, 1.0)
    assert PointFetchConfig.from_config("chile_2m_temperature").valid_range is None
    old = PointFetchConfig.from_config()
    assert (old.sites, old.point_group, old.variable) == ("haslebacher2022", None,
                                                          "surface_pressure")  # fmt: skip


def test_a_setting_with_a_list_of_variables_is_refused():
    base = PointFetchConfig.from_config("chile_2m_temperature")
    with pytest.raises(ValueError, match="one variable"):
        PointFetchConfig(**{**base.__dict__, "variable": ["2m_temperature", "surface_pressure"]})


def test_the_chile_group_has_twenty_two_points_and_shared_ones_name_both_sites():
    """At the observatory positions (D121, D120b) La Silla (-70.7317, -29.2610) lies
    inside a cell, south of the -29.25 parallel, so it has four points, not two."""
    pts = group_points(PointFetchConfig.from_config("chile_total_cloud"))
    assert len(pts) == 22  # 4 x 6 sites, less 2 shared by Paranal and Armazones
    by_coord = {(p.lon, p.lat): p for p in pts}
    assert len(by_coord) == 22 and all(p.group == "chile" for p in pts)
    for shared in ((-70.25, -24.75), (-70.25, -24.5)):  # Paranal's and Armazones's cells
        assert by_coord[shared].serves == ("haslebacher2022/paranal",
                                           "tmt2009/cerro_armazones")  # fmt: skip
    la_silla = [p for p in pts if "haslebacher2022/la_silla" in p.serves]
    assert sorted((p.lon, p.lat) for p in la_silla) == [
        (-70.75, -29.5), (-70.75, -29.25), (-70.5, -29.5), (-70.5, -29.25)]  # fmt: skip
    assert by_coord[(-70.5, -24.75)].site == "W070.50_S24.75"
    # The points carry the observatory position of the first site they serve.
    assert (la_silla[0].site_lon, la_silla[0].site_lat) == (-70.7316944, -29.2609722)


def test_a_group_on_paper_positions_keeps_la_silla_on_its_grid_line():
    from astroseeing.download.timeseries import points_for_group

    spec = {"sites": ["haslebacher2022/la_silla"], "points": "surrounding"}
    assert [p.site for p in points_for_group("g", spec)] == ["W070.75_S29.25", "W070.50_S29.25"]
    obs = points_for_group("g", {**spec, "positions": "observatory"})
    assert [p.site for p in obs] == ["W070.75_S29.50", "W070.75_S29.25", "W070.50_S29.50",
                                     "W070.50_S29.25"]  # fmt: skip
    # A site with no observatory_position (Tolar) keeps its paper position.
    tolar = points_for_group("g", {"sites": ["tmt2009/cerro_tolar"], "points": "surrounding",
                                   "positions": "observatory"})  # fmt: skip
    assert (tolar[0].site_lon, tolar[0].site_lat) == (-70.0997, -21.9639)
    with pytest.raises(ValueError, match="unknown positions 'gps'"):
        points_for_group("g", {**spec, "positions": "gps"})


# --- the fetcher, against the fake backend --------------------------------------------------

DAYS = dict(start=dt.date(2021, 1, 1), end=dt.date(2021, 1, 3))  # 72 hours: fast tests


def setting(name: str, **kw) -> PointFetchConfig:
    base = PointFetchConfig.from_config(name)
    return PointFetchConfig(**{**base.__dict__, **DAYS, **kw})


def points_of(cfg: PointFetchConfig, *sites: str):
    return [p for p in group_points(cfg) if any(s.split("/")[1] in sites for s in p.serves)]


def make(tmp_path, polls_to_finish: int = 2):
    m = Manifest(tmp_path / "state" / "manifest.sqlite")
    fake = FakeTimeseriesBackend(polls_to_finish)
    return m, fake, PointFetcher(m, fake, tmp_path / "staging", tmp_path / "data")


@pytest.mark.parametrize("name", list(CHILE))
def test_each_variable_runs_end_to_end_and_its_store_reads_back(tmp_path, name):
    variable, short, units = CHILE[name]
    _, fake, f = make(tmp_path)
    cfg = setting(name)
    f.plan(cfg, points_of(cfg, "la_silla"))  # four points at the observatory position
    s = f.run(poll_seconds=0)
    assert (s.stored, s.failed) == (4, 0) and len(fake.submitted) == 4
    store = tmp_path / f"data/chile/W070.75_S29.25/{short}_20210101-20210103.zarr"
    times, values, attrs = read_point_store(store)
    assert times.size == 72 and times[0] == np.datetime64("2021-01-01T00", "s").astype(int)
    assert np.all(np.diff(times) == 3600) and not np.isnan(values).any()
    assert (attrs["variable"], attrs["short_name"], attrs["units"]) == (variable, short, units)
    assert attrs["point"] == {"lon": -70.75, "lat": -29.25}
    # The store names the paper's position (configs/sites.yaml lon/lat), as every point
    # store does; the points were chosen at the observatory position (D120b).
    assert attrs["sites"] == [{"site": "haslebacher2022/la_silla", "lon": -70.73, "lat": -29.25}]
    assert attrs["qc"]["nan"] == {"count": 0, "total": 72}
    assert attrs["qc"]["duplicate_hours"]["count"] == 0
    assert attrs["provenance"]["manifest"]["ts_request_ids"]
    assert DOI in attrs["citation"] and attrs["licence"] == "CC-BY-4.0"
    assert "Copernicus" in attrs["attribution"]


def test_a_point_shared_by_two_sites_is_requested_once_and_its_store_names_both(tmp_path):
    _, fake, f = make(tmp_path)
    cfg = setting("chile_2m_temperature")
    f.plan(cfg, points_of(cfg, "paranal", "cerro_armazones"))
    assert f.run(poll_seconds=0).stored == 6
    locations = [json.dumps(r["location"], sort_keys=True) for _, r in fake.submitted]
    assert len(locations) == 6 == len(set(locations))
    _, _, attrs = read_point_store(
        tmp_path / "data/chile/W070.25_S24.75/t2m_20210101-20210103.zarr"
    )
    assert [s["site"] for s in attrs["sites"]] == ["haslebacher2022/paranal",
                                                   "tmt2009/cerro_armazones"]  # fmt: skip
    assert len(f.rec.stores()) == 6


@pytest.mark.parametrize(
    ("behaviour", "offender"),
    [
        ("wrong_units", "units 'wrong-units', expected 'K'"),
        ("wrong_name", "no variable 't2m' (found ['wrong_name'])"),
        ("gap", "1 of 72 hours missing (first 2021-01-02T04:00Z)"),  # hour 100 % 72 = 28
        ("duplicate", "1 duplicate hours (first 2021-01-02T06:00Z)"),
        ("nan", "3 NaN values in t2m (first 2021-01-01T05:00Z)"),
    ],
)
def test_a_bad_file_is_refused_naming_the_first_offender_and_nothing_is_stored(
    tmp_path, behaviour, offender
):
    _, fake, f = make(tmp_path)
    cfg = setting("chile_2m_temperature")
    f.plan(cfg, points_of(cfg, "la_silla")[:1])
    (r,) = f.rec.by_state("planned")
    fake.behaviour[FakeTimeseriesBackend.req_key(r.request)] = behaviour
    s = f.run(poll_seconds=0)
    assert s.verification_failed == 1 and s.stored == 0
    (failed,) = f.rec.by_state("failed")
    assert offender in failed.last_error, failed.last_error
    assert not (tmp_path / "data").exists() and f.rec.stores() == []


def test_total_cloud_above_one_is_stored_as_returned_and_counted(tmp_path):
    _, fake, f = make(tmp_path)
    cfg = setting("chile_total_cloud")
    f.plan(cfg, points_of(cfg, "la_silla")[:1])
    (r,) = f.rec.by_state("planned")
    fake.behaviour[FakeTimeseriesBackend.req_key(r.request)] = "over_one"
    s = f.run(poll_seconds=0)
    assert s.stored == 1 and s.failed == 0
    _, values, attrs = read_point_store(f.rec.stores()[0]["path"])
    assert values[7] == np.float32(1.0002)  # never clipped
    assert attrs["qc"]["above_valid_range"] == {"count": 1, "total": 72}
    assert attrs["qc"]["below_valid_range"] == {"count": 0, "total": 72}
    assert attrs["valid_range"] == [0.0, 1.0]


def test_two_settings_never_have_two_jobs_at_the_cds_and_each_request_has_one_variable(
    tmp_path,
):
    m, fake, f = make(tmp_path)
    t2m, tcc = setting("chile_2m_temperature"), setting("chile_total_cloud")
    f.plan(t2m, points_of(t2m, "la_silla"))
    f.plan(tcc, points_of(tcc, "la_silla"))
    # A second command run on the same manifest at the same time sees the job in flight.
    g = PointFetcher(m, fake, tmp_path / "staging", tmp_path / "data")
    assert f.step().submitted == 1
    assert g.step().submitted == 0
    f.run(poll_seconds=0)
    assert fake.max_in_flight == 1 and len(fake.submitted) == 8
    assert all(len(r["variable"]) == 1 for _, r in fake.submitted)
    assert {r["variable"][0] for _, r in fake.submitted} == {"2m_temperature",
                                                            "total_cloud_cover"}  # fmt: skip


def test_an_existing_point_store_is_never_rewritten(tmp_path):
    import zarr

    _, _, f = make(tmp_path)
    cfg = setting("chile_boundary_layer_height")
    f.plan(cfg, points_of(cfg, "la_silla")[:1])
    path = tmp_path / "data/chile/W070.75_S29.50/blh_20210101-20210103.zarr"
    path.mkdir(parents=True)
    zarr.open_group(str(path), mode="w", zarr_format=3).attrs["content_sha256"] = "other"
    s = f.run(poll_seconds=0)
    assert s.stored == 0 and "not overwriting" in s.store_errors[0]
    assert zarr.open_group(str(path), mode="r").attrs["content_sha256"] == "other"


def test_the_surface_pressure_store_carries_the_doi_too(tmp_path):
    _, _, f = make(tmp_path)
    old = PointFetchConfig.from_config()
    old = PointFetchConfig(**{**old.__dict__, "start": dt.date(1979, 1, 1),
                              "end": dt.date(1979, 1, 2)})  # fmt: skip
    f.plan(old, [p for p in group_points(old) if p.site == "paranal"])
    f.run(poll_seconds=0)
    _, _, attrs = read_point_store(f.rec.stores()[0]["path"])
    assert DOI in attrs["citation"]
    assert (attrs["site_group"], attrs["site"]) == ("haslebacher2022", "paranal")
    assert attrs["site_coords"] == {"lon": -70.40, "lat": -24.63}


# --- the command -----------------------------------------------------------------------------


@pytest.fixture
def ct(tmp_path, monkeypatch):
    for name in ("data", "staging", "state"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("ASTRO_DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.setenv("ASTRO_STAGING", str(tmp_path / "staging"))
    monkeypatch.setenv("ASTRO_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ASTRO_LOG_DIR", str(tmp_path / "logs"))
    return tmp_path


def test_fetch_points_runs_a_settings_campaign_and_a_rerun_submits_nothing(ct, monkeypatch,
                                                                          capsys):  # fmt: skip
    from astroseeing import cli

    fake = FakeTimeseriesBackend(polls_to_finish=1)
    monkeypatch.setattr(cli, "_backend", lambda: fake)
    args = ["fetch-points", "chile_total_cloud", "--sites", "la_silla", "--poll", "0"]
    assert cli.main(args) == 0
    assert [r["date"] for _, r in fake.submitted] == [["2021-01-01/2025-12-31"]] * 4
    capsys.readouterr()
    assert cli.main(["fetch-points", "chile_total_cloud", "--status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["counts"] == {"stored": 4}
    path = sorted(s["path"] for s in status["stores"])[0]
    assert path.endswith("data/era5/sl_timeseries/chile/W070.50_S29.25/"
                         "tcc_20210101-20251231.zarr")  # fmt: skip
    times, _, _ = read_point_store(path)
    assert times.size == 43824  # 1826 days (5 x 365 + 1 leap day) x 24 h
    assert cli.main(args) == 0  # a rerun after a finished campaign
    assert len(fake.submitted) == 4


def test_fetch_points_refuses_an_unknown_setting_or_site(ct, monkeypatch):
    from astroseeing import cli

    monkeypatch.setattr(cli, "_backend", lambda: FakeTimeseriesBackend())
    assert cli.main(["fetch-points", "nowhere"]) == 2
    assert cli.main(["fetch-points", "point_groups"]) == 2
    assert cli.main(["fetch-points", "chile_total_cloud", "--sites", "mauna_kea"]) == 2


# --- after review --------------------------------------------------------------------------


def test_an_out_of_order_duplicate_hour_is_counted_and_named_not_a_crash(tmp_path):
    import xarray as xr

    from astroseeing.download.timeseries import PointExpectation, verify_point_file

    from fakes import write_point_netcdf

    f = tmp_path / "chunk.nc"
    write_point_netcdf(f, short_name="t2m", lon=-70.75, lat=-29.25, units="K", zipped=False,
                       **DAYS)  # fmt: skip
    ds = xr.load_dataset(f, engine="netcdf4")
    ds = ds.isel(valid_time=np.r_[0:10, 3, 10:72])  # hour 3 again, out of order
    g = tmp_path / "bad.nc"
    ds.to_netcdf(g, engine="netcdf4")
    check = verify_point_file(g, PointExpectation("t2m", "K", -70.75, -29.25, **DAYS))
    assert not check.ok and check.counts["duplicate_hours"] == 1
    assert any("first 2021-01-01T03:00Z" in p for p in check.problems)


def test_a_manifest_from_before_point_groups_gains_the_columns_and_its_rows_still_read(
    tmp_path,
):
    import sqlite3

    from astroseeing.download.timeseries import TimeseriesRecords

    path = tmp_path / "state" / "manifest.sqlite"
    Manifest(path).close()
    conn = sqlite3.connect(path)  # make it look like a D62 manifest with one chunk
    conn.execute("ALTER TABLE ts_requests DROP COLUMN serves_json")
    conn.execute("ALTER TABLE ts_requests DROP COLUMN valid_range_json")
    conn.execute(
        "INSERT INTO ts_requests (key, dataset, site_group, site, variable, short_name, units,"
        " lon, lat, start_date, end_date, request_json, request_hash, state, created_at,"
        " updated_at) VALUES ('k','d','haslebacher2022','paranal','surface_pressure','sp',"
        "'Pa',-70.5,-24.75,'1979-01-01','1979-01-02','{}','h','planned','t','t')"
    )
    conn.commit()
    conn.close()
    (r,) = TimeseriesRecords(Manifest(path)).by_state("planned")
    assert r.serves is None and r.valid_range is None
    assert r.expectation().valid_range is None


def test_a_point_whose_sites_changed_since_planning_is_refused(tmp_path):
    from dataclasses import replace

    from astroseeing.download.timeseries import PlanConflict

    _, _, f = make(tmp_path)
    cfg = setting("chile_total_cloud")
    (p,) = points_of(cfg, "la_silla")[:1]
    f.plan(cfg, [p])
    with pytest.raises(PlanConflict, match="serves_json"):
        f.plan(cfg, [replace(p, serves=(*p.serves, "tmt2009/cerro_tolar"))])
    with pytest.raises(PlanConflict, match="valid_range_json"):
        f.plan(setting("chile_total_cloud", valid_range=(0.0, 2.0)), [p])


def test_total_cloud_below_zero_is_counted_and_kept(tmp_path):
    import xarray as xr

    from astroseeing.download.timeseries import PointExpectation, verify_point_file

    from fakes import write_point_netcdf

    f = tmp_path / "chunk.nc"
    write_point_netcdf(f, short_name="tcc", lon=-70.75, lat=-29.25, units="(0 - 1)",
                       zipped=False, mean=0.5, amplitude=0.4, **DAYS)  # fmt: skip
    ds = xr.load_dataset(f, engine="netcdf4")
    ds["tcc"][[4, 9]] = -0.001
    g = tmp_path / "neg.nc"
    ds.to_netcdf(g, engine="netcdf4")
    want = PointExpectation("tcc", "(0 - 1)", -70.75, -29.25, **DAYS, valid_range=(0.0, 1.0))
    check = verify_point_file(g, want)
    assert check.ok and check.counts["below_valid_range"] == 2
    assert check.values[4] == np.float32(-0.001)


def test_a_file_without_a_units_attribute_is_counted_in_the_checks(tmp_path):
    import xarray as xr

    from astroseeing.download.timeseries import PointExpectation, verify_point_file

    from fakes import write_point_netcdf

    f = tmp_path / "chunk.nc"
    write_point_netcdf(f, short_name="blh", lon=-70.75, lat=-29.25, units="m", zipped=False,
                       **DAYS)  # fmt: skip
    ds = xr.load_dataset(f, engine="netcdf4")
    del ds["blh"].attrs["units"]
    g = tmp_path / "nounits.nc"
    ds.to_netcdf(g, engine="netcdf4")
    check = verify_point_file(g, PointExpectation("blh", "m", -70.75, -29.25, **DAYS))
    assert check.counts["units_missing"] == 1


def test_the_check_month_settings_match_the_chile_ones_for_june_2017_at_paranal():
    """K10a's check month (ticket #136 step 3, D120): the four Chile variables, as the
    Chile settings fetch them, for 2017-06 at Paranal's nearest grid point."""
    for name, (variable, short, units) in CHILE.items():
        chile = PointFetchConfig.from_config(name)
        c = PointFetchConfig.from_config(name.replace("chile_", "check_month_"))
        assert (c.dataset, c.variable, c.short_name, c.units, c.valid_range) == (
            chile.dataset, variable, short, units, chile.valid_range)  # fmt: skip
        assert (c.start, c.end) == (dt.date(2017, 6, 1), dt.date(2017, 6, 30))
        # One point, filed in the Chile tree beside the 2021-2025 stores (D120a), not in
        # K5's Haslebacher folder, whose readers glob it.
        (p,) = group_points(c)
        assert (p.group, p.site, p.lon, p.lat) == ("chile", "W070.50_S24.75", -70.5, -24.75)
        assert p.serves == ("haslebacher2022/paranal",)


def test_a_nearest_point_group_takes_each_sites_era5_point_and_files_under_its_store_group(
    tmp_path,
):
    """D120a: a check-month run with no --sites fetches only Paranal's nearest point and
    writes it to chile/<point>/, never to the Haslebacher site folder."""
    _, fake, f = make(tmp_path)
    cfg = setting("check_month_2m_temperature")
    f.plan(cfg, group_points(cfg))
    assert f.run(poll_seconds=0).stored == 1 and len(fake.submitted) == 1
    assert [r["location"] for _, r in fake.submitted] == [{"longitude": -70.5, "latitude": -24.75}]
    _, _, attrs = read_point_store(
        tmp_path / "data/chile/W070.50_S24.75/t2m_20210101-20210103.zarr"
    )
    assert attrs["sites"][0]["site"] == "haslebacher2022/paranal"
    assert not (tmp_path / "data/haslebacher2022").exists()


def test_an_unknown_point_group_kind_is_refused():
    from astroseeing.download.timeseries import points_for_group

    with pytest.raises(ValueError, match="unknown points 'corners'"):
        points_for_group("g", {"sites": ["haslebacher2022/paranal"], "points": "corners"})


def test_two_periods_of_one_point_and_variable_are_planned_and_stored_apart(tmp_path):
    """D120a: the check month and the 2021-2025 series share (chile, W070.50_S24.75,
    t2m). Planning one while the other is unfinished neither conflicts with it nor, with
    --replan, cancels it; each is stored as its own store."""
    _, _, f = make(tmp_path)
    chile = setting("chile_2m_temperature", chunk_years=1,
                    start=dt.date(2021, 1, 1), end=dt.date(2022, 12, 31))  # fmt: skip
    point = [p for p in group_points(chile) if p.site == "W070.50_S24.75"]
    f.plan(chile, point)  # two unfinished yearly chunks
    check = setting("check_month_2m_temperature", start=dt.date(2017, 6, 1),
                    end=dt.date(2017, 6, 3))  # fmt: skip
    assert f.plan(check, group_points(check)).cancelled == 0
    assert f.plan(check, group_points(check), replan=True).cancelled == 0
    assert f.rec.counts() == {"planned": 3}
    s = f.run(poll_seconds=0)
    assert (s.stored, s.store_errors) == (2, [])
    base = tmp_path / "data/chile/W070.50_S24.75"
    assert read_point_store(base / "t2m_20170601-20170603.zarr")[0].size == 72
    assert read_point_store(base / "t2m_20210101-20221231.zarr")[0].size == 730 * 24


def test_a_nearest_group_uses_era5_point_else_the_nearest_and_names_both_sites_of_a_shared_point():
    from astroseeing.download.timeseries import points_for_group

    spec = {"sites": ["tmt2009/san_pedro_martir", "haslebacher2022/san_pedro_martir",
                      "tmt2009/cerro_armazones"], "points": "nearest"}  # fmt: skip
    pts = points_for_group("g", spec)
    # Armazones has no era5_point: its nearest point (-70.1833, -24.58) is (-70.25, -24.5).
    # San Pedro Martir: TMT's has none, nearest (-115.4691, 31.0456) -> (-115.5, 31.0),
    # which is Haslebacher's era5_point too, so one point serves both.
    assert [(p.group, p.site, p.serves) for p in pts] == [
        ("g", "W115.50_N31.00", ("tmt2009/san_pedro_martir", "haslebacher2022/san_pedro_martir")),
        ("g", "W070.25_S24.50", ("tmt2009/cerro_armazones",)),
    ]
    assert points_for_group("g", {**spec, "store_group": "chile"})[0].group == "chile"


def test_positions_is_refused_where_it_would_be_ignored_or_unknown():
    """No silent fixes: ``positions`` on a ``nearest`` group would do nothing, so it is
    refused, and an unknown value is refused even for a group with no sites."""
    from astroseeing.download.timeseries import points_for_group

    nearest = {"sites": ["haslebacher2022/paranal"], "points": "nearest"}
    with pytest.raises(ValueError, match="surrounding groups only"):
        points_for_group("g", {**nearest, "positions": "paper"})
    with pytest.raises(ValueError, match="unknown positions 'gps'"):
        points_for_group("g", {"sites": [], "points": "surrounding", "positions": "gps"})
    assert len(points_for_group("g", nearest)) == 1
