"""The ICON-EU source adapter against saved DWD opendata samples (F1 spec Testing seam 3;
ticket #55).

The samples in ``tests/fixtures/forecast/icon_eu/`` are real ICON-EU fields from DWD's
opendata server (Deutscher Wetterdienst, CC BY 4.0), cut to a small box by us; see the
README there.
"""

from __future__ import annotations

import dataclasses
import datetime as dt

import numpy as np
import pytest

from astroseeing.forecast.grid import SourceGrid, map_grid, nearest_point, to_map_grid
from astroseeing.forecast.http import HttpClient
from astroseeing.forecast.settings import Area, Box, load_settings
from astroseeing.forecast.sources import Deadline, FormatMismatch, RunRef
from astroseeing.forecast.sources.gfs import RatePacer
from astroseeing.forecast.sources.icon_eu import IconEuAdapter
from astroseeing.forecast.tick import default_adapters

from fake_http import FakeHttpServer
from forecast_samples import small_box_settings
from icon_eu_samples import (
    ICON_RUN,
    edit_message,
    native_cell_centres,
    sample_messages,
    sample_path,
    serve_icon_samples,
    serve_run_listings,
    whole_domain_file,
)

SETTINGS = load_settings()
ICON = SETTINGS.models["icon_eu"]
KONGSBERG = SETTINGS.areas["kongsberg"]
RUN = RunRef("icon_eu", dt.datetime(2026, 12, 6, 12, tzinfo=dt.UTC))
PREFIX = "/weather/nwp/v1/m/icon-eu/p"
RUN_DIR = "2026-12-06T12%3A00"  # the run the samples come from, as DWD's folder is spelt


def test_file_plan_names_one_dwd_file_per_field_level_and_step():
    plan = IconEuAdapter(ICON, http=None, areas=SETTINGS.areas).file_plan(RUN, (0, 48))
    # the model ground and the cell centres once per run, then per step 5 fields × 20 levels
    # + 6 single levels (no VIS: DWD dropped it, D129)
    assert len(plan) == 3 + 2 * (5 * 20 + 6)
    assert [f.field.name for f in plan[:3]] == ["HSURF", "CLAT", "CLON"]
    assert all(f.step is None for f in plan[:3])
    assert plan[0].path == f"{PREFIX}/HSURF/r/{RUN_DIR}/s/PT000H00M.grib2"
    assert plan[1].path == f"{PREFIX}/CLAT/r/{RUN_DIR}/s/PT000H00M.grib2"
    paths = {f.path for f in plan}
    for name in (
        f"T/lvt1/100/lv1/100000/r/{RUN_DIR}/s/PT000H00M.grib2",
        f"FI/lvt1/100/lv1/5000/r/{RUN_DIR}/s/PT048H00M.grib2",
        f"CLC/lvt1/100/lv1/77500/r/{RUN_DIR}/s/PT048H00M.grib2",
        f"U/lvt1/100/lv1/20000/r/{RUN_DIR}/s/PT000H00M.grib2",
        f"V/lvt1/100/lv1/20000/r/{RUN_DIR}/s/PT000H00M.grib2",
        f"CLCT/r/{RUN_DIR}/s/PT000H00M.grib2",
        f"CLCL/r/{RUN_DIR}/s/PT048H00M.grib2",
        f"CLCM/r/{RUN_DIR}/s/PT048H00M.grib2",
        f"CLCH/r/{RUN_DIR}/s/PT048H00M.grib2",
        f"PS/r/{RUN_DIR}/s/PT048H00M.grib2",
        f"WW/r/{RUN_DIR}/s/PT048H00M.grib2",
    ):
        assert f"{PREFIX}/{name}" in paths
    # nothing else: no VIS, no model levels (lvt1/150), no 3-hourly steps
    assert {f.step for f in plan[3:]} == {0, 48}
    assert not any("/VIS/" in p or "lvt1/150" in p for p in paths)
    # one local file name each, though DWD names every file PT<step>H00M.grib2
    assert len({f.filename for f in plan}) == len(plan)


def test_the_tick_registers_icon_eu_for_the_kongsberg_box():
    adapters = default_adapters(SETTINGS, HttpClient())
    assert isinstance(adapters["icon_eu"], IconEuAdapter)
    assert "icon_eu" in KONGSBERG.models
    icon = adapters["icon_eu"]
    assert icon.base_url == "https://opendata.dwd.de" and ICON.hosts.fallback is None


# -- fetch ------------------------------------------------------------------------------


@pytest.fixture
def dwd():
    with FakeHttpServer() as s:
        yield s


def adapter_for(server, settings=SETTINGS) -> IconEuAdapter:
    return IconEuAdapter(
        settings.models["icon_eu"],
        HttpClient(timeout_s=5),
        settings.areas,
        base_url=server.url,
        pacer=RatePacer(None),
    )


def test_fetch_downloads_every_planned_file_and_records_each(dwd, tmp_path):
    icon = adapter_for(dwd)
    plan = icon.file_plan(RUN, (0, 1))
    for f in plan:
        dwd.route(f.path, f.path.encode())  # any bytes: fetch doesn't decode
    fetched = icon.fetch(RUN, KONGSBERG, (0, 1), tmp_path / "raw")
    assert not fetched.missing_steps and len(fetched.files) == len(plan) == 3 + 2 * 106
    assert [f.path.name for f in fetched.files] == [f.filename for f in plan]
    assert all(f.host == "dwd-opendata" and len(f.sha256) == 64 for f in fetched.files)
    assert fetched.bytes == sum(len(f.path.encode()) for f in plan)
    assert [r.path for r in dwd.requests] == [f.path for f in plan]


def test_a_failed_file_leaves_its_step_missing_and_skips_the_rest_of_it(dwd, tmp_path):
    icon = adapter_for(dwd)
    plan = icon.file_plan(RUN, (0, 1))
    broken = next(f for f in plan if f.step == 0 and f.field.name == "CLC")  # the 1000 hPa one
    for f in plan:
        if f is not broken:
            dwd.route(f.path, b"x")
    fetched = icon.fetch(RUN, KONGSBERG, (0, 1), tmp_path / "raw")
    assert set(fetched.missing_steps) == {0}
    assert "CLC:1000 hPa" in fetched.missing_steps[0] and "404" in fetched.missing_steps[0]
    asked = {r.path for r in dwd.requests}
    after = plan[plan.index(broken) + 1 :]
    assert not any(f.path in asked for f in after if f.step == 0)  # the step is lost anyway
    assert all(f.path in asked for f in plan if f.step == 1)


@pytest.mark.parametrize("lacking", ["HSURF", "CLAT", "CLON"])
def test_without_the_ground_or_the_cell_centres_no_step_is_fetched(dwd, tmp_path, lacking):
    """Every step needs the model ground and where the native cells are."""
    icon = adapter_for(dwd)
    for f in icon.file_plan(RUN, (0, 1)):
        if f.field.name != lacking:
            dwd.route(f.path, b"x")
    fetched = icon.fetch(RUN, KONGSBERG, (0, 1), tmp_path / "raw")
    assert set(fetched.missing_steps) == {0, 1}
    assert all(lacking in why for why in fetched.missing_steps.values())
    # what was downloaded before the failure stays in the result (the tick records and
    # deletes it): the files that come before the lacking one in the plan
    assert [f.path.name for f in fetched.files] == [
        f.filename for f in icon.file_plan(RUN, (0, 1))[: ("HSURF", "CLAT", "CLON").index(lacking)]
    ]


def test_a_step_cut_off_by_the_deadline_is_not_reached_and_resumes_next_time(dwd, tmp_path):
    """Ticket #163 (D133): the deadline is checked before each file, not each step, so a
    slow DWD can't hold a tick for a whole step (up to 21 min on 2026-12-09). The step cut
    off part-way and the steps after it are not reached, neither fetched nor missing; the
    files it got are in the result, and the next fetch, holding them, asks only for the
    rest: no file is downloaded twice."""
    icon = adapter_for(dwd)
    plan = icon.file_plan(RUN, (0, 1, 2))
    for f in plan:
        dwd.route(f.path, b"x")
    # one second a file on the fake clock: the deadline passes after the 50th request,
    # the 3 run files and 47 of step 0's 106
    deadline = Deadline(at=50, clock=lambda: float(len(dwd.requests)))
    first = icon.fetch(RUN, KONGSBERG, (0, 1, 2), tmp_path / "raw", deadline=deadline)
    assert first.not_reached == (0, 1, 2) and not first.missing_steps
    assert first.fetched_steps == ()
    assert [r.path for r in dwd.requests] == [f.path for f in plan[:50]]
    assert len(first.files) == 50

    held = frozenset(f.path for f in first.files)
    dwd.requests.clear()
    second = icon.fetch(RUN, KONGSBERG, (0, 1, 2), tmp_path / "raw", have=held)
    assert second.fetched_steps == (0, 1, 2) and not second.not_reached
    assert [r.path for r in dwd.requests] == [f.path for f in plan[50:]]
    assert len(second.files) == len(plan) - 50


def test_a_deadline_passing_between_steps_leaves_the_next_step_not_reached(dwd, tmp_path):
    """Ticket #163: a deadline at the end of step 0 leaves step 0 whole and step 1 not
    reached, as with the per-step check before (D132)."""
    icon = adapter_for(dwd)
    plan = icon.file_plan(RUN, (0, 1))
    for f in plan:
        dwd.route(f.path, b"x")
    deadline = Deadline(at=3 + 106, clock=lambda: float(len(dwd.requests)))
    fetched = icon.fetch(RUN, KONGSBERG, (0, 1), tmp_path / "raw", deadline=deadline)
    assert fetched.fetched_steps == (0,) and fetched.not_reached == (1,)
    assert len(fetched.files) == 3 + 106


def test_a_deadline_already_passed_reaches_no_step_and_asks_nothing(dwd, tmp_path):
    icon = adapter_for(dwd)
    fetched = icon.fetch(RUN, KONGSBERG, (0, 1), tmp_path / "raw",
                         deadline=Deadline(at=0, clock=lambda: 0.0))  # fmt: skip
    assert fetched.not_reached == (0, 1) and fetched.files == () and dwd.requests == []


def test_the_run_files_already_held_are_not_downloaded_again(dwd, tmp_path):
    """A run fetched over several ticks gets the model ground and the cell centres once
    (ticket #159 item 4): the files the tick already holds for the run are reused."""
    icon = adapter_for(dwd)
    for f in icon.file_plan(RUN, (0, 1)):
        dwd.route(f.path, b"x")
    first = icon.fetch(RUN, KONGSBERG, (0,), tmp_path / "raw")
    held = frozenset(f.path for f in first.files)
    dwd.requests.clear()
    second = icon.fetch(RUN, KONGSBERG, (1,), tmp_path / "raw", have=held)
    assert second.fetched_steps == (1,) and len(second.files) == 106
    assert not any(r.path.split("/p/")[1].split("/")[0] in ("HSURF", "CLAT", "CLON")
                   for r in dwd.requests)  # fmt: skip
    # a held file gone from the disk is downloaded again, never assumed
    (tmp_path / "raw" / icon.file_plan(RUN, (1,))[0].filename).unlink()
    dwd.requests.clear()
    third = icon.fetch(RUN, KONGSBERG, (1,), tmp_path / "raw", have=held)
    assert third.files[0].path.name == icon.file_plan(RUN, (1,))[0].filename
    assert len(third.files) == 1 + 106


# -- read, against the saved samples -----------------------------------------------------


@pytest.fixture(scope="module")
def messages():
    return sample_messages()


@pytest.fixture(scope="module")
def centres():
    """DWD's cell centres of the sample run (all 768 608), as served."""
    return native_cell_centres()


@pytest.fixture(scope="module")
def box_settings(tmp_path_factory):
    """The real settings with the Kongsberg area cut to the samples' box, GFS and ICON-EU."""
    return small_box_settings(
        tmp_path_factory.mktemp("config"), **{"areas.kongsberg.models": ["gfs", "icon_eu"]}
    )


def read_samples(tmp_path, settings, messages, steps=(0, 7), raw=None, area=None):
    """Fetch the samples from a fake DWD and read them for the Kongsberg area, or for
    ``area`` (an extra ``Area``) if given."""
    with FakeHttpServer() as server:
        serve_icon_samples(server, messages, raw)
        icon = adapter_for(server, settings)
        fetched = icon.fetch(ICON_RUN, settings.areas["kongsberg"], steps, tmp_path / "raw")
        assert not fetched.missing_steps
        if area is not None:
            icon.areas = {**icon.areas, area.id: area}
            fetched = dataclasses.replace(fetched, area=area.id)
        return icon.read(fetched)


def full_values(message: bytes) -> np.ndarray:
    """Every cell's value of a saved message, decoded on its own (missing cells NaN)."""
    import eccodes as ec

    h = ec.codes_new_from_message(message)
    try:
        ec.codes_set(h, "missingValue", 1e20)
        v = ec.codes_get_values(h).astype(float)
    finally:
        ec.codes_release(h)
    v[v == 1e20] = np.nan
    return v


def cell_ids(f, centres) -> np.ndarray:
    """The native cell index of each cell a read returned, found by its exact coordinates."""
    lat, lon = centres
    where = {(a, b): k for k, (a, b) in enumerate(zip(lat.tolist(), lon.tolist(), strict=True))}
    return np.array([where[(a, b)] for a, b in zip(f.lat[0].tolist(), f.lon[0].tolist(),
                                                    strict=True)])  # fmt: skip


@pytest.mark.slow  # ~10 s: all 5197 sample files
def test_reads_every_step_0_to_48_with_the_20_levels(tmp_path, box_settings, messages, centres):
    f = read_samples(tmp_path, box_settings, messages, steps=ICON.steps_h)
    assert f.n_steps == 49 and f.level_count == 20
    assert f.valid_times[0] == np.datetime64("2026-12-06T12:00:00")
    assert f.valid_times[-1] == np.datetime64("2026-12-08T12:00:00")
    assert list(f.pressure_hpa) == list(ICON.pressure_levels_hpa)  # bottom → top
    n = f.lat.shape[1]
    assert f.grid_shape == (1, n) and n > 300  # the native cells, as one row
    # no value is missing: every cell read lies in the region the samples hold values for
    for name in (
        "temperature_k",
        "geopotential_height_m",
        "u_ms",
        "v_ms",
        "level_cloud_pct",
        "total_cloud_pct",
        "low_cloud_pct",
        "surface_pressure_hpa",
        "model_ground_m",
    ):
        assert not np.isnan(getattr(f, name)).any(), name  # fmt: skip
    # heights from the geopotential rise with each level; temperatures and pressures are physical
    assert (np.diff(f.geopotential_height_m, axis=-1) > 0).all()
    assert f.temperature_k.min() > 180 and f.temperature_k.max() < 320
    assert f.surface_pressure_hpa.min() > 800 and f.surface_pressure_hpa.max() < 1060
    for c in (f.total_cloud_pct, f.low_cloud_pct, f.mid_cloud_pct, f.high_cloud_pct,
              f.level_cloud_pct):  # fmt: skip
        assert c.min() >= 0 and c.max() <= 100  # the cloud range rule (D95)
    assert set(np.unique(f.fog["weather_code"])) <= set(range(100))  # WMO 4677 codes
    # VIS left DWD's chain (D129), and the other models' signals aren't ICON-EU's: absent
    for absent in ("visibility_m", "fog_fraction_pct", "dewpoint_depression_2m_k"):
        assert f.fog[absent] is None
    # the values are the cells' own, as DWD's messages hold them: the 500 hPa temperature of
    # step 48 and the model ground, decoded from the saved messages on their own
    ids = cell_ids(f, centres)
    k500 = list(ICON.pressure_levels_hpa).index(500)
    np.testing.assert_array_equal(
        f.temperature_k[48, 0, :, k500], full_values(messages[sample_path("T", 48, 500)])[ids]
    )
    np.testing.assert_array_equal(
        f.model_ground_m[0], full_values(messages[sample_path("HSURF")])[ids]
    )


def test_the_cut_keeps_the_cells_in_the_box_and_a_margin_round_it(
    tmp_path, box_settings, messages, centres
):
    f = read_samples(tmp_path, box_settings, messages)
    box = box_settings.areas["kongsberg"].box  # 59.2-60.3° N × 9.2-10.3° E
    lat, lon = centres
    ids = cell_ids(f, centres)
    assert ids.size == len(set(ids.tolist()))  # each cell once, none averaged or repeated
    # every cell of DWD's grid whose centre is inside the box is kept ...
    inside = np.flatnonzero((lat >= box.south) & (lat <= box.north)
                            & (lon >= box.west) & (lon <= box.east))  # fmt: skip
    assert inside.size > 100 and set(inside.tolist()) <= set(ids.tolist())
    # ... and so are the ones just outside it, but nothing farther than the margin (0.15°
    # of latitude, 0.15° / cos 60.3° ≈ 0.30° of longitude)
    assert f.lat.min() < box.south and f.lat.max() > box.north
    assert f.lat.min() >= box.south - 0.15 and f.lat.max() <= box.north + 0.15
    assert f.lon.min() >= box.west - 0.31 and f.lon.max() <= box.east + 0.31
    # the map grid's 17 × 17 blocks all find their nearest cell of the WHOLE grid among them
    grid = map_grid(box_settings.areas["kongsberg"].__class__(
        "icon", box, ("icon_eu",), 0.0625))  # fmt: skip
    la, _ = np.meshgrid(grid.lats, grid.lons, indexing="ij")
    whole = to_map_grid(np.arange(lat.size, dtype=float)[None, None, :],
                        SourceGrid(lat, lon, cells=True), grid)[0]  # fmt: skip
    kept = to_map_grid(ids.astype(float)[None, None, :],
                       SourceGrid(f.lat[0], f.lon[0], cells=True), grid)[0]  # fmt: skip
    np.testing.assert_array_equal(kept, whole)
    assert la.shape == (17, 17)


def test_kongsbergs_cell_is_the_one_nearest_on_the_whole_grid(
    tmp_path, box_settings, messages, centres
):
    f = read_samples(tmp_path, box_settings, messages)
    lat, lon = centres
    # independent: great-circle distance to every one of DWD's 768 608 cells (haversine)
    p1, p2 = np.radians(59.669), np.radians(lat)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(
        np.radians(lon - 9.652) / 2) ** 2  # fmt: skip
    best = int(np.argmin(a))
    i, j = nearest_point(f.lat, f.lon, 59.669, 9.652)
    assert (f.lat[i, j], f.lon[i, j]) == (lat[best], lon[best])
    # the model's own ground there: 224 m. D47 read 347 m at the old regular grid's point
    # (59.6875° N 9.625° E, 2026-11-05), which DWD had interpolated from several cells; the
    # new value is one cell's, so Kongsberg (162 m) now lies 62 m below its model ground
    ground = full_values(messages[sample_path("HSURF")])[best]
    assert f.model_ground_m[i, j] == pytest.approx(ground) == pytest.approx(223.75, abs=0.5)


def test_dwds_own_whole_domain_ww_file_gives_the_same_codes(tmp_path, box_settings, messages):
    """The file exactly as DWD served it (every cell with a value) reads to the same codes
    as the saved cut: the adapter's own cut, no regridding."""
    served = {sample_path("WW", 0): whole_domain_file("WW_PT000H00M")}
    whole = read_samples(tmp_path / "a", box_settings, messages, steps=(0,), raw=served)
    cut = read_samples(tmp_path / "b", box_settings, messages, steps=(0,))
    np.testing.assert_array_equal(whole.lat, cut.lat)
    np.testing.assert_array_equal(whole.lon, cut.lon)
    np.testing.assert_array_equal(whole.fog["weather_code"], cut.fog["weather_code"])


def test_a_box_the_grid_does_not_cover_is_refused(tmp_path, box_settings, messages):
    # DWD's cells end at 71.64° N and 63.98° E: this box is half outside them
    edge = Area("edge", Box(west=60.0, east=70.0, south=65.0, north=75.0), ("icon_eu",), 0.0625)
    with pytest.raises(FormatMismatch, match=r"do not cover area edge") as e:
        read_samples(tmp_path, box_settings, messages, area=edge)
    assert e.value.model == "icon_eu"
    nowhere = Area(
        "nowhere", Box(west=9.0, east=10.0, south=80.0, north=81.0), ("icon_eu",), 0.0625
    )
    with pytest.raises(FormatMismatch, match=r"do not cover area nowhere"):
        read_samples(tmp_path / "x", box_settings, messages, area=nowhere)


def test_a_cell_centre_without_a_value_is_refused_not_dropped(tmp_path, box_settings, messages):
    """A bitmap-missing CLAT or CLON would read as NaN and silently leave its cell out of
    the cut, so a farther cell could serve its blocks without a word."""
    import eccodes as ec

    path = sample_path("CLAT", 0)
    h = ec.codes_new_from_message(messages[path])
    try:
        values = ec.codes_get_values(h)
        values[len(values) // 2] = 1e20
        ec.codes_set(h, "bitmapPresent", 1)
        ec.codes_set(h, "missingValue", 1e20)
        ec.codes_set_values(h, values)
        broken = ec.codes_get_message(h)
    finally:
        ec.codes_release(h)
    with pytest.raises(FormatMismatch, match=r"CLAT has 1 cell centre\(s\) with no value"):
        read_samples(tmp_path, box_settings, {**messages, path: broken}, steps=(0,))


def fetched_for(tmp_path, settings, messages):
    with FakeHttpServer() as server:
        serve_icon_samples(server, messages)
        icon = adapter_for(server, settings)
        return icon, icon.fetch(ICON_RUN, settings.areas["kongsberg"], (0, 7), tmp_path / "raw")


@pytest.mark.parametrize(
    ("gone", "named"),
    [("T_50000_PT007H00M.grib2", r"step 7: missing T:500 hPa"), ("CLAT_PT000H00M.grib2",
     r"missing CLAT"), ("HSURF_PT000H00M.grib2", r"missing HSURF")],
)  # fmt: skip
def test_a_fetch_without_one_of_its_files_raises_format_mismatch_naming_it(
    tmp_path, box_settings, messages, gone, named
):
    icon, fetched = fetched_for(tmp_path, box_settings, messages)
    fewer = dataclasses.replace(
        fetched, files=tuple(f for f in fetched.files if f.path.name != gone)
    )
    assert len(fewer.files) == len(fetched.files) - 1
    with pytest.raises(FormatMismatch, match=named):
        icon.read(fewer)


def test_a_file_the_plan_does_not_name_is_refused(tmp_path, box_settings, messages):
    icon, fetched = fetched_for(tmp_path, box_settings, messages)
    first = fetched.files[0]
    extra = dataclasses.replace(first, path=first.path.with_name("VIS_PT007H00M.grib2"))
    with pytest.raises(FormatMismatch, match=r"unexpected file VIS_PT007H00M.grib2"):
        icon.read(dataclasses.replace(fetched, files=(*fetched.files, extra)))


@pytest.mark.parametrize(
    ("field", "step", "level", "keys", "named"),
    [
        ("T", 7, 500, {"scaledValueOfFirstFixedSurface": 40000}, r"T:500 hPa.* holds T:400 hPa"),
        ("CLCT", 7, None, {"parameterNumber": 3}, r"CLCT.* holds \(0, 6, 3\)"),
        ("PS", 7, None, {"dataTime": 1800}, r"run time 2026-12-06T18Z"),
        ("WW", 7, None, {"stepUnits": 1, "step": 8}, r"step 8 h, expected 7 h"),
        # low and mid cloud share a parameter: the layer's pressures tell them apart
        ("CLCL", 7, None, {"scaledValueOfFirstFixedSurface": 40000},
         r"CLCL.* holds \(100, 400.0, 1, 0.0\)"),
        # the grid: another DWD grid number (a regridded or re-extended domain) ...
        ("T", 7, 500, {"numberOfGridUsed": 61}, r"T:500 hPa.* grid number 61, expected 62"),
        # ... and a message of the run that isn't on the run's grid
        ("U", 7, 500, {"uuidOfHGrid": "00000000000000000000000000000000"}, r"grid ID 0000"),
    ],
)  # fmt: skip
def test_a_file_holding_another_field_level_run_step_or_grid_raises_format_mismatch(
    tmp_path, box_settings, messages, field, step, level, keys, named
):
    path = sample_path(field, step, level)
    edited = {**messages, path: edit_message(messages[path], **keys)}
    with pytest.raises(FormatMismatch, match=named):
        read_samples(tmp_path, box_settings, edited)


def test_a_grid_of_another_size_than_the_settings_expect_is_refused(tmp_path, messages):
    other = small_box_settings(
        tmp_path / "cfg",
        **{"areas.kongsberg.models": ["gfs", "icon_eu"],
           "models.icon_eu.expected.grid.points": 768609},
    )  # fmt: skip
    with pytest.raises(FormatMismatch, match=r"768608 cells, expected 768609"):
        read_samples(tmp_path, other, messages)


def test_an_empty_file_raises_format_mismatch(tmp_path, box_settings, messages):
    with pytest.raises(FormatMismatch, match=r"WW.* no GRIB message"):
        read_samples(tmp_path, box_settings, messages, raw={sample_path("WW", 7): b""})


# -- latest_published ----------------------------------------------------------------------

LAST = ICON.steps_h[-1]
NOW = dt.datetime(2026, 12, 6, 20, 45, tzinfo=dt.UTC)


def folder(run: str) -> str:
    return f"{PREFIX}/WW/r/{run.replace(':', '%3A')}/s/"


def test_latest_published_is_the_newest_run_with_its_last_step_listed(dwd):
    icon = adapter_for(dwd)
    # DWD lists a run folder as soon as it starts writing it; the 3-hourly runs (15, 21)
    # are not ours, and the 18z run is still being written (steps 0-20 so far)
    serve_run_listings(dwd, {
        "2026-12-05T18:00": range(0, 49), "2026-12-06T12:00": range(0, 49),
        "2026-12-06T15:00": range(0, 31), "2026-12-06T18:00": range(0, 21),
    })  # fmt: skip
    assert icon.latest_published(NOW) == RUN
    # one cheap GET for the list of runs, then each of our cycles' step listing, newest first
    assert [r.path for r in dwd.requests] == [
        f"{PREFIX}/WW/r/",
        folder("2026-12-06T18:00"),
        folder("2026-12-06T12:00"),
    ]


def test_a_run_whose_last_step_is_not_listed_yet_is_not_published(dwd):
    icon = adapter_for(dwd)
    serve_run_listings(dwd, {"2026-12-06T12:00": range(0, LAST)})  # steps 0-47 only
    assert icon.latest_published(NOW) is None


def test_a_run_more_than_a_day_old_or_not_yet_started_is_not_considered(dwd):
    icon = adapter_for(dwd)
    serve_run_listings(dwd, {"2026-12-05T18:00": range(0, 49), "2026-12-05T12:00": range(0, 49)})
    assert icon.latest_published(NOW) is None  # 18z of the 5th is 26.75 h old
    assert icon.latest_published(dt.datetime(2026, 12, 5, 22, tzinfo=dt.UTC)) == RunRef(
        "icon_eu", dt.datetime(2026, 12, 5, 18, tzinfo=dt.UTC)
    )


def test_no_listing_at_all_means_no_run(dwd):
    assert adapter_for(dwd).latest_published(NOW) is None  # the server answers 404
