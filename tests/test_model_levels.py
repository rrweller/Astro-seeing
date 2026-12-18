"""Model-level (ERA5 complete) requests, ticket #149 (D128): planning, field counting,
verification and a measurement end to end with the fake CDS backend."""

from __future__ import annotations

import datetime as dt

import pytest

from astroseeing.download.requests import Area, measurement_request
from astroseeing.notify import request_fields

PARANAL_BOX = Area.around(-24.63, -70.40, 2)  # the smoke test's 5 x 5 box
DAY = dt.date(2023, 6, 21)
NIGHT_HOURS = (*range(12), 23)

NIGHT = "00:00:00/01:00:00/02:00:00/03:00:00/04:00:00/05:00:00/06:00:00/07:00:00/08:00:00/09:00:00/10:00:00/11:00:00/23:00:00"  # noqa: E501


@pytest.mark.parametrize(
    ("request_", "fields"),
    [
        # t, u, v, q on levels 49 to 137 (89 levels), one hour, one day
        (
            {"param": "130/131/132/133", "levelist": "49/to/137", "date": "2023-06-21",
             "time": "00:00:00"},
            4 * 89,
        ),
        # z and lnsp on level 1 at 13 hours
        ({"param": "129/152", "levelist": "1", "date": "2023-06-21", "time": NIGHT}, 2 * 13),
        # MARS ranges with a step, and a date range across a month end
        (
            {"param": "130", "levelist": "1/to/137/by/2", "date": "2023-01-30/to/2023-02-02",
             "time": "00:00:00/to/23:00:00/by/6"},
            69 * 4 * 4,
        ),
        # lists, as the CDS API also takes them
        (
            {"param": ["130", "133"], "levelist": ["1", "2", "3"], "date": ["2023-06-21"],
             "time": ["00:00:00", "12:00:00"]},
            2 * 3 * 2,
        ),
        # a MARS request with no levelist (a surface field)
        ({"param": "152", "date": "2023-06-21/2023-06-22", "time": "00:00:00"}, 2),
    ],
)  # fmt: skip
def test_request_fields_counts_mars_style_requests(request_, fields):
    assert request_fields(request_) == fields


def test_request_fields_still_counts_cds_form_requests():
    form = {"variable": ["geopotential", "temperature"], "pressure_level": ["500", "250"],
            "year": ["2023"], "month": ["06"], "day": ["21", "22"], "time": ["00:00"]}  # fmt: skip
    assert request_fields(form) == 2 * 2 * 2


# --- the request (configs/era5.yaml datasets.ml; D128) ------------------------------


def test_a_model_level_measurement_is_t_q_u_v_on_levels_49_to_137_in_mars_syntax():
    spec = measurement_request("ml", DAY, (0,), area=PARANAL_BOX, label="paranal")
    assert spec.key == "ml/measure-paranal/2023-06-21"
    assert spec.dataset == "reanalysis-era5-complete"
    assert spec.n_fields == 4 * 89  # t, q, u, v x levels 49..137 x 1 hour
    req = spec.cds_request()
    # The keys and value forms of ECMWF's ERA5-complete CDS API example (D128)
    assert req == {
        "class": "ea",
        "expver": "1",
        "stream": "oper",
        "type": "an",
        "levtype": "ml",
        "param": "130/133/131/132",
        "levelist": "/".join(str(lv) for lv in range(49, 138)),
        "date": "2023-06-21",
        "time": "00:00:00",
        "grid": [0.25, 0.25],
        "area": [-24.25, -71.0, -25.25, -70.0],  # around (-24.75, -70.5)
    }
    assert request_fields(req) == spec.n_fields == spec.cds_cost


def test_the_expected_file_is_hybrid_levels_on_the_boxs_grid():
    spec = measurement_request("ml", DAY, NIGHT_HOURS, area=PARANAL_BOX)
    exp = spec.expected()
    assert exp["level_type"] == "hybrid"
    assert exp["levels"] == list(range(49, 138))
    assert exp["short_names"] == ["t", "q", "u", "v"]
    assert exp["times"][0] == "2023-06-21T00:00" and exp["times"][-1] == "2023-06-21T23:00"
    assert len(exp["times"]) == 13
    assert (exp["grid"]["nlat"], exp["grid"]["nlon"]) == (5, 5)
    assert spec.n_fields == 4 * 89 * 13 == 4628


def test_z_and_lnsp_are_a_request_of_their_own_on_level_1():
    spec = measurement_request("ml", DAY, NIGHT_HOURS, area=PARANAL_BOX,
                               variables=("geopotential", "logarithm_of_surface_pressure"),
                               levels=(1,), label="paranal-zlnsp")  # fmt: skip
    req = spec.cds_request()
    assert (req["param"], req["levelist"]) == ("129/152", "1")
    assert req["time"] == NIGHT
    assert spec.n_fields == 2 * 13
    assert spec.expected()["short_names"] == ["z", "lnsp"]


def test_z_or_lnsp_on_any_level_but_1_is_refused():
    # MARS crosses every param with every level; z and lnsp exist on level 1 only
    with pytest.raises(ValueError, match="level 1"):
        measurement_request("ml", DAY, (0,), variables=("temperature", "geopotential"))
    with pytest.raises(ValueError, match="level 1"):
        measurement_request("ml", DAY, (0,), variables=("logarithm_of_surface_pressure",),
                            levels=(1, 49))  # fmt: skip


def test_model_levels_must_be_1_to_137():
    with pytest.raises(ValueError, match="137"):
        measurement_request("ml", DAY, (0,), levels=(0, 49))
    with pytest.raises(ValueError, match="137"):
        measurement_request("ml", DAY, (0,), levels=(138,))
    with pytest.raises(ValueError, match="repeat"):
        measurement_request("ml", DAY, (0,), levels=(49, 50, 49))  # never deduplicated silently


def _grib(path, expected):
    from astroseeing.synthetic import write_synthetic_grib

    from fakes import era5_param_ids

    write_synthetic_grib(path, expected, era5_param_ids())
    return path


def test_a_model_level_file_with_every_field_verifies(tmp_path):
    from astroseeing.verify.grib import verify_grib

    for variables, levels in (
        (None, None),
        (("geopotential", "logarithm_of_surface_pressure"), (1,)),
    ):
        spec = measurement_request("ml", DAY, (0, 23), area=PARANAL_BOX, variables=variables,
                                   levels=levels)  # fmt: skip
        rep = verify_grib(_grib(tmp_path / "f.grib", spec.expected()), spec.expected())
        assert rep.ok, rep.problems
        assert rep.n_messages == spec.n_fields


@pytest.mark.parametrize("missing", ["level", "parameter"])
def test_a_model_level_file_missing_a_level_or_a_parameter_fails(tmp_path, missing):
    from astroseeing.verify.grib import verify_grib

    spec = measurement_request("ml", DAY, (0,), area=PARANAL_BOX)
    written = dict(spec.expected())
    if missing == "level":
        written["levels"] = written["levels"][:-1]  # no level 137
    else:
        written["short_names"] = written["short_names"][:-1]  # no v
    rep = verify_grib(_grib(tmp_path / "f.grib", written), spec.expected())
    assert not rep.ok
    assert any("absent" in p for p in rep.problems)


def test_pressure_levels_numbered_like_model_levels_fail(tmp_path):
    from astroseeing.verify.grib import verify_grib

    spec = measurement_request("ml", DAY, (0,), area=PARANAL_BOX)
    as_pressure = {k: v for k, v in spec.expected().items() if k != "level_type"}
    rep = verify_grib(_grib(tmp_path / "f.grib", as_pressure), spec.expected())
    assert not rep.ok
    assert any("isobaricInhPa" in p for p in rep.problems)


# --- plan-measure --kind ml, end to end with the fake CDS backend ---------------------


@pytest.fixture
def ct(tmp_path, monkeypatch):
    for name in ("data", "staging", "state"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("ASTRO_DATA_ROOT", str(tmp_path / "data"))
    monkeypatch.setenv("ASTRO_STAGING", str(tmp_path / "staging"))
    monkeypatch.setenv("ASTRO_STATE_DIR", str(tmp_path / "state"))
    return tmp_path


def _box_arg() -> str:
    b = PARANAL_BOX
    return f"--area={b.north},{b.west},{b.south},{b.east}"


def _fake(manifest_path, behaviour: str | None = None):
    import json

    from astroseeing.manifest import Manifest

    from fakes import FakeCdsBackend

    m = Manifest(manifest_path)
    rows = m.conn.execute("SELECT request_json, expected_json FROM requests").fetchall()
    m.close()
    exp = {FakeCdsBackend.req_key(json.loads(r[0])): json.loads(r[1]) for r in rows}
    fake = FakeCdsBackend(exp, polls_to_finish=1)
    if behaviour:
        fake.behaviour = dict.fromkeys(exp, behaviour)
    return fake


def _plan_k4(label="paranal", extra=()):
    from astroseeing import cli

    hours = ",".join(str(h) for h in NIGHT_HOURS)
    return cli.main(["plan-measure", "--kind", "ml", "--date", "2023-06-21", "--hours", hours,
                     _box_arg(), "--label", label, *extra])  # fmt: skip


def test_plan_measure_ml_plans_one_mars_style_measurement(ct):
    import json

    from astroseeing.manifest import Manifest

    assert _plan_k4() == 0
    m = Manifest(ct / "state" / "manifest.sqlite")
    (row,) = m.conn.execute("SELECT * FROM requests").fetchall()
    assert row["key"] == "ml/measure-paranal/2023-06-21"
    assert row["purpose"] == "measure" and row["state"] == "planned"
    assert row["dataset"] == "reanalysis-era5-complete"
    req = json.loads(row["request_json"])
    assert req["levtype"] == "ml" and req["param"] == "130/133/131/132"
    assert request_fields(req) == 4 * 89 * 13


def test_plan_measure_ml_plans_z_and_lnsp_on_level_1_and_refuses_them_elsewhere(ct):
    import json

    from astroseeing.manifest import Manifest

    with pytest.raises(SystemExit, match="level 1"):
        _plan_k4("bad", ["--variables", "z,lnsp"])
    assert _plan_k4("paranal-zlnsp", ["--variables", "z,lnsp", "--levels", "1"]) == 0
    m = Manifest(ct / "state" / "manifest.sqlite")
    (row,) = m.conn.execute("SELECT * FROM requests").fetchall()
    req = json.loads(row["request_json"])
    assert (req["param"], req["levelist"]) == ("129/152", "1")
    assert request_fields(req) == 2 * 13


def test_plan_measure_ml_takes_a_level_range(ct):
    import json

    from astroseeing.manifest import Manifest

    assert _plan_k4("top", ["--levels", "1-10"]) == 0
    m = Manifest(ct / "state" / "manifest.sqlite")
    (row,) = m.conn.execute("SELECT request_json FROM requests").fetchall()
    assert json.loads(row[0])["levelist"] == "1/2/3/4/5/6/7/8/9/10"


def test_a_model_level_measurement_is_downloaded_under_the_gate_and_ends_measured(ct, monkeypatch):
    from astroseeing import cli
    from astroseeing.manifest import Manifest

    assert _plan_k4() == 0
    manifest = ct / "state" / "manifest.sqlite"
    fake = _fake(manifest)
    monkeypatch.setattr(cli, "_backend", lambda: fake)
    assert cli.main(["download", "--poll", "0"]) == 0
    assert cli.main(["verify"]) == 0
    assert cli.main(["ingest"]) == 0

    assert fake.submits == 1 and fake.max_in_flight == 1
    m = Manifest(manifest)
    assert m.counts() == {"measured": 1}
    (ver,) = m.conn.execute("SELECT ok FROM verifications").fetchall()
    assert ver["ok"] == 1
    assert not list((ct / "data").rglob("*.zarr"))  # never stored


def test_a_model_level_file_missing_a_field_fails_verification(ct, monkeypatch):
    from astroseeing import cli
    from astroseeing.manifest import Manifest

    assert _plan_k4() == 0
    manifest = ct / "state" / "manifest.sqlite"
    fake = _fake(manifest, behaviour="drop")  # the last field (v, level 137, 23 UTC) missing
    monkeypatch.setattr(cli, "_backend", lambda: fake)
    cli.main(["download", "--poll", "0"])
    cli.main(["verify"])
    m = Manifest(manifest)
    assert m.counts() == {"failed": 1}
    (ver,) = m.conn.execute("SELECT ok FROM verifications").fetchall()
    assert ver["ok"] == 0


def test_cost_check_never_prices_model_levels(ct, monkeypatch):
    """The CDS estimator answers HTTP 500 for ERA5 complete and retries for minutes (#149):
    cost-check refuses model levels before asking it anything."""
    from astroseeing import cli

    def no_backend():
        raise AssertionError("cost-check must not reach the CDS for model levels")

    monkeypatch.setattr(cli, "_backend", no_backend)
    with pytest.raises(SystemExit, match="plan-measure"):
        cli.main(["cost-check", "global", "--kinds", "ml", "--start", "2023-06-21",
                  "--end", "2023-06-21"])  # fmt: skip


# --- bulk planning and ingest (roadmap K11, D139) --------------------------------------


def test_bulk_model_level_plans_are_at_most_a_week():
    """A month (143,468 fields) and a half-month (74,048) of the box were refused at
    submission; Riley approved week-sized requests (#16), so the planning cap
    (configs/era5.yaml request.max_fields.ml) splits each month into chunks of at most
    7 days, the remainder last (D139a)."""
    from astroseeing.download.requests import plan_requests

    specs = plan_requests("ml", "paranal", dt.date(2023, 1, 1), dt.date(2023, 4, 30),
                          PARANAL_BOX, granularity="month", hours=NIGHT_HOURS)  # fmt: skip
    assert [s.key for s in specs] == [
        "ml/paranal/2023-01-01_2023-01-07", "ml/paranal/2023-01-08_2023-01-14",
        "ml/paranal/2023-01-15_2023-01-21", "ml/paranal/2023-01-22_2023-01-28",
        "ml/paranal/2023-01-29_2023-01-31",
        "ml/paranal/2023-02-01_2023-02-07", "ml/paranal/2023-02-08_2023-02-14",
        "ml/paranal/2023-02-15_2023-02-21", "ml/paranal/2023-02-22_2023-02-28",
        "ml/paranal/2023-03-01_2023-03-07", "ml/paranal/2023-03-08_2023-03-14",
        "ml/paranal/2023-03-15_2023-03-21", "ml/paranal/2023-03-22_2023-03-28",
        "ml/paranal/2023-03-29_2023-03-31",
        "ml/paranal/2023-04-01_2023-04-06", "ml/paranal/2023-04-07_2023-04-12",
        "ml/paranal/2023-04-13_2023-04-18", "ml/paranal/2023-04-19_2023-04-24",
        "ml/paranal/2023-04-25_2023-04-30",
    ]  # fmt: skip
    per_day = 4 * 89 * 13
    assert [s.n_fields for s in specs[:5]] == [per_day * n for n in (7, 7, 7, 7, 3)]
    first = specs[0].cds_request()
    assert first["date"] == "2023-01-01/to/2023-01-07"
    assert (first["param"], first["levelist"].split("/")[0], first["levelist"].split("/")[-1]) == (
        "130/133/131/132", "49", "137")  # fmt: skip
    assert request_fields(first) == specs[0].n_fields == specs[0].cds_cost == 32_396
    assert specs[0].expected()["level_type"] == "hybrid"


def test_a_year_of_the_box_is_59_week_sized_requests():
    from astroseeing.download.requests import plan_requests

    specs = plan_requests("ml", "paranal", dt.date(2023, 1, 1), dt.date(2023, 12, 31),
                          PARANAL_BOX, granularity="month", hours=NIGHT_HOURS)  # fmt: skip
    assert len(specs) == 59  # 5 for each 30- or 31-day month, 4 for February
    assert sum(len(s.dates) for s in specs) == 365
    assert max(s.n_fields for s in specs) == 32_396
    assert sum(s.n_fields for s in specs) == 4 * 89 * 13 * 365


def test_bulk_z_and_lnsp_take_level_1_a_month_per_request():
    """z and lnsp are a request of their own on level 1 (D128), a month each: the size
    Riley approved on 2026-12-11; a year was never approved (D139a)."""
    from astroseeing.download.requests import plan_requests

    with pytest.raises(ValueError, match="level 1"):
        plan_requests("ml", "paranal", DAY, DAY, PARANAL_BOX,
                      variables=("geopotential", "logarithm_of_surface_pressure"))  # fmt: skip
    specs = plan_requests(
        "ml", "paranal@vars-z-lnsp", dt.date(2023, 1, 1), dt.date(2023, 12, 31), PARANAL_BOX,
        granularity="month", variables=("geopotential", "logarithm_of_surface_pressure"),
        levels=(1,), hours=NIGHT_HOURS,
    )  # fmt: skip
    assert [s.key for s in specs[:2]] == [
        "ml/paranal@vars-z-lnsp/2023-01", "ml/paranal@vars-z-lnsp/2023-02"]  # fmt: skip
    assert len(specs) == 12
    assert specs[0].cds_request()["date"] == "2023-01-01/to/2023-01-31"
    assert specs[0].n_fields == 2 * 13 * 31 == 806
    assert sum(s.n_fields for s in specs) == 2 * 13 * 365


def test_model_level_requests_never_span_two_months():
    """ECMWF keeps one month of one level type on one tape (D128, D139)."""
    from astroseeing.download.requests import plan_requests

    with pytest.raises(ValueError, match="at most 1"):
        plan_requests("ml", "paranal", DAY, DAY, PARANAL_BOX, granularity="month",
                      months_per_request=2)  # fmt: skip


def test_plan_box_has_no_months_option(ct):
    from astroseeing import cli

    with pytest.raises(SystemExit) as e:  # argparse: unrecognized arguments
        cli.main(["plan-box", "--region", "paranal", "--lat", "-24.63", "--lon", "-70.40",
                  "--kinds", "ml", "--start", "2023-01-01", "--end", "2023-12-31",
                  "--months", "12"])  # fmt: skip
    assert e.value.code == 2


ZLNSP = ("--variables", "z,lnsp", "--levels", "1")


def _plan_box_ml(*extra):
    from astroseeing import cli

    hours = ",".join(str(h) for h in NIGHT_HOURS)
    return cli.main(["plan-box", "--region", "paranal", "--lat", "-24.63", "--lon", "-70.40",
                     "--kinds", "ml", "--hours", hours, *extra])  # fmt: skip


def test_plan_box_ml_plans_k11s_requests(ct):
    import json

    from astroseeing.manifest import Manifest

    assert _plan_box_ml("--start", "2023-01-01", "--end", "2023-01-07") == 0  # the probe
    assert _plan_box_ml("--start", "2023-01-01", "--end", "2023-01-31") == 0  # adds 4
    assert _plan_box_ml("--start", "2023-01-01", "--end", "2023-01-31", *ZLNSP) == 0
    m = Manifest(ct / "state" / "manifest.sqlite")
    rows = m.conn.execute("SELECT key, request_json, purpose FROM requests ORDER BY id").fetchall()
    assert [r["key"] for r in rows] == [
        "ml/paranal/2023-01-01_2023-01-07",
        "ml/paranal/2023-01-08_2023-01-14",
        "ml/paranal/2023-01-15_2023-01-21",
        "ml/paranal/2023-01-22_2023-01-28",
        "ml/paranal/2023-01-29_2023-01-31",
        "ml/paranal@vars-z-lnsp/2023-01",
    ]
    assert {r["purpose"] for r in rows} == {"store"}
    req = json.loads(rows[0]["request_json"])
    assert req["area"] == [-24.25, -71.0, -25.25, -70.0]  # K4's box
    assert request_fields(req) == 4 * 89 * 13 * 7
    # re-planning the same requests adds nothing; a day in two stores is refused
    assert _plan_box_ml("--start", "2023-01-01", "--end", "2023-01-31") == 0
    with pytest.raises(SystemExit, match="two stores"):
        _plan_box_ml("--start", "2023-01-10", "--end", "2023-01-20")
    assert m.conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 6


def test_plan_box_ml_options_are_for_model_levels_alone(ct):
    from astroseeing import cli

    with pytest.raises(SystemExit, match="ml alone"):
        cli.main(["plan-box", "--region", "x", "--lat", "0", "--lon", "0", "--start",
                  "2023-01-01", "--end", "2023-01-01", "--kinds", "pl",
                  "--levels", "1"])  # fmt: skip


def test_a_model_level_box_is_downloaded_verified_ingested_and_cleaned(ct, monkeypatch):
    """K11's path end to end: grid-layout validation-box stores under era5/ml/, levels
    as model-level numbers (49 = top of the set), checked before the raw GRIB goes."""
    import xarray as xr

    from astroseeing import cli
    from astroseeing.manifest import Manifest

    assert _plan_box_ml("--start", "2023-01-31", "--end", "2023-02-01") == 0
    assert _plan_box_ml("--start", "2023-01-31", "--end", "2023-02-01", *ZLNSP) == 0
    manifest = ct / "state" / "manifest.sqlite"
    fake = _fake(manifest)
    monkeypatch.setattr(cli, "_backend", lambda: fake)
    assert cli.main(["download", "--poll", "0"]) == 0
    assert cli.main(["verify"]) == 0
    assert cli.main(["ingest"]) == 0
    assert fake.max_in_flight == 1
    m = Manifest(manifest)
    assert m.counts() == {"ingested": 4}  # never across a month end
    jan = xr.open_zarr(
        ct / "data" / "era5" / "ml" / "paranal" / "2023-01-31.zarr", consolidated=False
    )
    assert jan["t"].dims == ("time", "level", "latitude", "longitude")
    assert jan["t"].shape == (13, 89, 5, 5)
    assert list(jan["level"].values[[0, -1]]) == [49, 137]
    assert set(jan.data_vars) == {"t", "q", "u", "v"}
    zl = xr.open_zarr(
        ct / "data" / "era5" / "ml" / "paranal@vars-z-lnsp" / "2023-02-01.zarr", consolidated=False
    )
    assert zl["lnsp"].shape == (13, 1, 5, 5) and list(zl["level"].values) == [1]
    assert cli.main(["cleanup-raw"]) == 0
    assert m.counts() == {"raw_deleted": 4}
    assert not list((ct / "staging").rglob("*.grib"))
