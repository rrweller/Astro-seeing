"""Cloud above Paranal's height versus total cloud, against the cloud flag (ticket #142,
D59 item 7, D69 item 9, D122d, D126).

Seams (spec #128, "Testing Decisions"; no new seam): pure functions on arrays (a model
Night's label, coverage, the scores and their paired difference, the switch rule, the
disagreement counts), and stores on disk written by the real ingest writer (the model's
C and total cloud at the site, the flag stores). Expected values are worked by hand in
the comments.
"""

from __future__ import annotations

import dataclasses
import datetime as dt

import numpy as np
import pytest

from astroseeing.experiments.cloudobs import (
    compare,
    coverage,
    disagreements,
    heidke,
    model_cloud,
    model_night_labels,
    night_year,
    read_flag,
    score_experiment,
    switch_rule,
)

PARANAL_LON = -70.4048


def _hours(start: str, n: int) -> np.ndarray:
    return np.datetime64(start, "s") + np.arange(n) * np.timedelta64(3600, "s")


# --- a model Night's label ---------------------------------------------------------------


def test_a_model_night_is_clear_when_no_hour_of_00_to_08_utc_is_above_c0():
    # Paranal is at UTC-4.69 h in mean solar time, so 00-08 UTC of 16 June belong to the
    # Night of 15 June. 23 UTC on the 15th is in that Night too, but outside the window,
    # so its 0.9 counts for nothing. 03 UTC is 0.15: cloudy at c0 = 0.1, clear at 0.2.
    t = _hours("2023-06-15T23:00", 10)  # 23, 00, 01, ... 08
    c = np.array([0.9, 0.05, 0.0, 0.1, 0.15, 0.0, 0.0, 0.0, 0.0, 0.2])
    night = np.datetime64("2023-06-15")
    assert model_night_labels(t, c, 0.1, PARANAL_LON) == {night: "cloudy"}
    assert model_night_labels(t, c, 0.2, PARANAL_LON) == {night: "clear"}


def test_a_model_night_missing_a_window_hour_or_with_a_nan_has_no_label():
    # Night of 15 June: 04 UTC is absent. Night of 16 June: 02 UTC is NaN. Neither is
    # judged on the rest (an unseen hour could be the cloudy one).
    t = np.concatenate([_hours("2023-06-16T00:00", 4), _hours("2023-06-16T05:00", 4),
                        _hours("2023-06-17T00:00", 9)])  # fmt: skip
    c = np.zeros(t.size)
    c[8 + 2] = np.nan
    got = model_night_labels(t, c, 0.1, PARANAL_LON)
    assert got == {np.datetime64("2023-06-15"): None, np.datetime64("2023-06-16"): None}


def test_the_dark_only_sensitivity_judges_a_night_on_its_kept_window_hours():
    # 00 and 01 UTC are twilight in this made-up mask, and the only cloudy hours: the
    # Night is cloudy on the whole window, clear on its dark hours. A Night with no
    # kept window hour has no label.
    t = _hours("2023-01-16T00:00", 9)
    c = np.array([0.5, 0.5, 0, 0, 0, 0, 0, 0, 0.0])
    keep = np.array([False, False] + [True] * 7)
    night = np.datetime64("2023-01-15")
    assert model_night_labels(t, c, 0.1, PARANAL_LON) == {night: "cloudy"}
    assert model_night_labels(t, c, 0.1, PARANAL_LON, keep=keep) == {night: "clear"}
    assert model_night_labels(t, c, 0.1, PARANAL_LON, keep=np.zeros(9, bool)) == {night: None}


# --- coverage ----------------------------------------------------------------------------


def test_a_nights_year_is_that_of_its_00_utc_hours():
    # The flag's years run over the Nights whose 00-08 UTC hours fall in the year
    # (D122a), so the Night of 31 December 2020 is 2021's.
    ev = np.array(["2020-12-30", "2020-12-31", "2021-12-30", "2021-12-31"], "datetime64[D]")
    assert night_year(ev).tolist() == [2020, 2021, 2021, 2022]


def test_a_year_is_scored_when_the_flag_covers_at_least_half_its_dark_hours():
    # 2021: 4 dark hours, 2 covered -> 50 %, scored (only *under* half is not). A covered
    # hour that isn't dark doesn't count. 2023: 3 dark, 1 covered -> 33 %, reported only.
    # 2025: no covered dark hour -> 0 %, reported only.
    years = np.array([2021] * 6 + [2023] * 3 + [2025] * 2)
    dark = np.array([1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1], bool)
    covered = np.array([1, 0, 1, 0, 1, 1, 0, 1, 0, 0, 0], bool)
    got = coverage(years, dark, covered)
    assert got == {
        2021: {"dark_hours": 4, "covered_dark_hours": 2, "share": 0.5, "scored": True},
        2023: {"dark_hours": 3, "covered_dark_hours": 1, "share": 1 / 3, "scored": False},
        2025: {"dark_hours": 2, "covered_dark_hours": 0, "share": 0.0, "scored": False},
    }


# --- scores ------------------------------------------------------------------------------

# Codes as the flag stores hold them: 0 clear, 1 cloudy, -1 no label.
_A, _B, _C, _D = ([0], [0]), ([0], [1]), ([1], [0]), ([1], [1])


def _rows(*cells_and_counts):
    m, o = [], []
    for (mm, oo), k in cells_and_counts:
        m += mm * k
        o += oo * k
    return np.array(m, np.int8), np.array(o, np.int8)


def test_heidke_on_label_codes_worked_by_hand():
    # a = 3 both clear, b = 1 false clear, c = 2 missed clear, d = 4 both cloudy:
    # 2(ad - bc) / [(a + c)(c + d) + (a + b)(b + d)] = 2(12 - 2) / (5*6 + 4*5) = 0.4.
    m, o = _rows((_A, 3), (_B, 1), (_C, 2), (_D, 4))
    assert heidke(m, o) == pytest.approx(0.4)
    # Rows without a label on either side are not scored.
    assert heidke(np.append(m, [-1, 0]), np.append(o, [0, -1])) == pytest.approx(0.4)
    # No cloudy row on either side: undefined, never 0.
    assert heidke(np.zeros(5, np.int8), np.zeros(5, np.int8)) is None


def test_compare_scores_both_methods_on_the_same_rows_with_the_paired_difference():
    # 28 Nights; the observed label alternates clear/cloudy, Night 27 has none. Method A
    # matches every observed label (Heidke 1). Method B calls Nights 0 and 1 wrong and
    # has no label on Night 26, so Night 26 is scored for neither method.
    ev = np.datetime64("2023-03-01") + np.arange(28)
    obs = np.array([i % 2 for i in range(28)], np.int8)
    obs[27] = -1
    a = obs.copy()
    a[27] = 0
    b = obs.copy()
    b[0], b[1], b[26], b[27] = 1, 0, -1, 0
    got = compare(ev, a, b, obs, seed=1)
    assert got["rows"] == 26
    assert got["unscored"] == {"observed_missing": 1, "method_missing": 1}
    # B on the 26 scored rows: a = 12, b = 1, c = 1, d = 12 -> 2(144 - 1) / (13*13*2).
    hb = 2 * (144 - 1) / (13 * 13 * 2)
    assert got["a"]["heidke"] == 1.0 and got["b"]["heidke"] == pytest.approx(hb)
    assert (got["a"]["both_clear"], got["b"]["false_clear"]) == (13, 1)
    d = got["heidke_difference"]
    assert d["difference"] == pytest.approx(1.0 - hb)
    assert 0.0 <= d["low"] <= d["difference"] <= d["high"]
    assert d["n_rows"] == 26 and d["settings"]["seed"] == 1
    assert compare(ev, a, b, obs, seed=1) == got  # reproducible from its seed


# --- the switch rule ---------------------------------------------------------------------


def test_c_beats_total_cloud_only_with_a_higher_heidke_score_at_both_thresholds():
    v = switch_rule({0.1: 0.30, 0.2: 0.40}, {0.1: 0.25, 0.2: 0.35})
    assert v["outcome"] == "beats" and v["beats"] and not v["ask_riley"]
    assert v["per_c0"]["0.1"] == {"c": 0.30, "total_cloud": 0.25, "c_higher": True}


def test_a_tie_or_a_split_or_an_undefined_score_does_not_beat_and_goes_to_riley():
    tie = switch_rule({0.1: 0.30, 0.2: 0.30}, {0.1: 0.25, 0.2: 0.30})
    assert tie["outcome"] == "split" and tie["ask_riley"]
    undefined = switch_rule({0.1: None, 0.2: 0.40}, {0.1: 0.25, 0.2: 0.35})
    assert undefined["outcome"] == "split" and not undefined["beats"]
    worse = switch_rule({0.1: 0.20, 0.2: 0.30}, {0.1: 0.25, 0.2: 0.35})
    assert worse["outcome"] == "does not beat" and worse["ask_riley"]


# --- where the two disagree ---------------------------------------------------------------


def test_disagreements_count_c_clear_with_total_cloud_not_and_what_the_flag_said():
    # 8 rows. C clear, total cloud cloudy: rows 0-3; the flag says clear, clear, cloudy and
    # nothing. Total cloud clear, C cloudy: row 4 (flag cloudy). Rows 5-6 agree. Row 7 has
    # no total cloud, so it is not counted at all.
    c = np.array([0, 0, 0, 0, 1, 0, 1, 0], np.int8)
    tcc = np.array([1, 1, 1, 1, 0, 0, 1, -1], np.int8)
    obs = np.array([0, 0, 1, -1, 1, 0, 1, 0], np.int8)
    got = disagreements(c, tcc, obs)
    assert got == {
        "rows": 7,
        "c_clear_tcc_cloudy": {"rows": 4, "share": 4 / 7,
                               "flag": {"clear": 2, "cloudy": 1, "none": 1}},
        "tcc_clear_c_cloudy": {"rows": 1, "share": 1 / 7,
                               "flag": {"clear": 0, "cloudy": 1, "none": 0}},
    }  # fmt: skip


# --- the model's cloud at the site (synthetic stores, real writer) ------------------------

from astroseeing.repro import HourGrid  # noqa: E402
from astroseeing.synthetic import ERA5_LEVELS_HPA  # noqa: E402

from repro_stores import (  # noqa: E402
    axis,
    hourly,
    write_pl_store,
    write_point_store,
    write_static_store,
)

LAT = axis(-24.0, 5, -0.25)  # -24.00 ... -25.00
LON = axis(-71.0, 5, 0.25)  # -71.00 ... -70.00
PARANAL = (-24.6279483, -70.40479659)
Z_LEVELS = 20.0 + 500.0 * np.arange(ERA5_LEVELS_HPA.size)  # 20 ... 14020 m
DAY = dt.datetime(2023, 6, 1, tzinfo=dt.UTC)
SIX = HourGrid(utc_hours=tuple(range(6)))


def _z(t, p, la, lo):
    idx = np.searchsorted(-ERA5_LEVELS_HPA, -np.asarray(p))
    return np.broadcast_to(Z_LEVELS[idx], np.broadcast_shapes(t.shape, p.shape, la.shape, lo.shape))


def _cc(t, p, la, lo):
    # Two touching cloudy levels everywhere: 875 hPa (2520 m) 0.3, 850 hPa (3020 m) 0.5.
    z = _z(t, p, la, lo)
    return np.select([np.isclose(z, 2520.0), np.isclose(z, 3020.0)], [0.3 + 0 * z, 0.5 + 0 * z])


#: Total cloud at Paranal's four grid points (lat, lon): a base value, plus 0.01 an hour.
TCC = {(-24.5, -70.5): 0.1, (-24.5, -70.25): 0.2, (-24.75, -70.5): 0.3, (-24.75, -70.25): 0.4}


def _cloud_stores(tmp_path):
    pl = write_pl_store(tmp_path / "pl.zarr", times=hourly("2023-06-01T00:00", 6), lat=LAT,
                        lon=LON, fields={"z": _z}, cc=_cc)  # fmt: skip
    static = write_static_store(tmp_path / "static.zarr", lat=LAT, lon=LON, orography_m=0.0)
    day = hourly("2023-06-01T00:00", 24)  # point stores hold every hour
    points = [
        write_point_store(
            tmp_path / f"tcc_{i}.zarr",
            times=day,
            point=(lon, lat),
            values=base + 0.01 * np.arange(24),
            variable="total_cloud_cover",
            short_name="tcc",
            units="(0 - 1)",
        )
        for i, ((lat, lon), base) in enumerate(TCC.items())
    ]
    return pl, static, points


def test_model_cloud_gives_c_per_overlap_rule_and_total_cloud_blended_with_cs_weights(tmp_path):
    pl, static, points = _cloud_stores(tmp_path)
    got = model_cloud([pl], static_store=static, point_stores=points, lat=PARANAL[0],
                      lon=PARANAL[1], elevation_m=1000.0, start=DAY,
                      end=DAY + dt.timedelta(days=1), expected=SIX, data_root=tmp_path)  # fmt: skip
    assert got.times.tolist() == hourly("2023-06-01T00:00", 6).tolist()
    # Touching levels overlap fully under max-random (0.5), at random 1 - 0.7*0.5 = 0.65,
    # and at 2 km, alpha = exp(-500/2000): alpha*0.5 + (1 - alpha)*0.65 (ecRad's pair rule).
    alpha = np.exp(-0.25)
    np.testing.assert_allclose(got.c["max-random"], 0.5, rtol=1e-6)
    np.testing.assert_allclose(got.c["random"], 0.65, rtol=1e-6)
    np.testing.assert_allclose(got.c["exp-random/2km"], alpha * 0.5 + (1 - alpha) * 0.65,
                               rtol=1e-6)  # fmt: skip
    # Bilinear: fx = (-70.40479659 + 70.5)/0.25 east, fy = (24.6279483 - 24.5)/0.25 south;
    # total cloud is linear in both, so the blend is 0.1 + 0.1 fx + 0.2 fy (+ 0.01 h).
    fx, fy = (-70.40479659 + 70.5) / 0.25, (24.6279483 - 24.5) / 0.25
    h = np.arange(6)
    np.testing.assert_allclose(got.tcc["blend"], 0.1 + 0.1 * fx + 0.2 * fy + 0.01 * h, rtol=1e-6)
    # Nearest in latitude (-24.75 is 0.122 away, -24.5 0.128) and longitude (-70.5).
    assert got.nearest_point == (-24.75, -70.5)
    np.testing.assert_allclose(got.tcc["nearest"], 0.3 + 0.01 * h, rtol=1e-6)
    assert {r.store for r in got.inputs} == {"pl.zarr", "static.zarr"} | {
        f"tcc_{i}.zarr" for i in range(4)
    }


# --- the flag stores (synthetic stores, real writer) -------------------------------------


def _flag_stores(tmp_path, labels=None):
    from astroseeing.ingest.store import Prepared, write_store_atomic
    from astroseeing.qc import QCCounts

    labels = labels or {"clear": 0, "cloudy": 1, "no_data": -1}
    nights = np.array(["2023-06-14", "2023-06-15"], "datetime64[D]")
    nightly = Prepared(
        dims=("night",),
        coords={"night": (("night",), nights.astype("datetime64[s]").astype(np.int64))},
        data={"label": np.array([1, 0], np.int8), "alpha": np.array([0.4, 0.02])},
        qc=QCCounts(),
    )
    hours = hourly("2023-06-15T00:00", 3)
    data = {k: np.array(v, np.int8) for k, v in {
        "reference_label": [0, -1, 1], "label_r1": [0, 0, 1], "label_r2": [-1, -1, 1],
        "label_r3": [1, -1, -1], "label": [-1, 0, 1]}.items()}  # fmt: skip
    hourly_prep = Prepared(
        dims=("time",),
        coords={"time": (("time",), hours.astype("datetime64[s]").astype(np.int64))},
        data=data,
        qc=QCCounts(),
    )
    a = write_store_atomic(tmp_path / "nights.zarr", nightly, {"labels": labels}).path
    b = write_store_atomic(tmp_path / "hours.zarr", hourly_prep, {"labels": labels}).path
    return a, b


def test_read_flag_gives_the_nightly_label_and_every_hourly_flag_with_their_hashes(tmp_path):
    nights, hours = _flag_stores(tmp_path)
    got = read_flag(nights, hours, data_root=tmp_path)
    assert got.nights.tolist() == np.array(["2023-06-14", "2023-06-15"], "datetime64[D]").tolist()
    assert got.night_label.tolist() == [1, 0]
    assert got.hours.tolist() == hourly("2023-06-15T00:00", 3).tolist()
    assert {k: v.tolist() for k, v in got.hourly.items()} == {
        "reference": [0, -1, 1], "r1": [0, 0, 1], "r2": [-1, -1, 1], "r3": [1, -1, -1],
        "combined": [-1, 0, 1],
    }  # fmt: skip
    assert [r.store for r in got.inputs] == ["nights.zarr", "hours.zarr"]
    assert all(len(r.content_sha256) == 64 for r in got.inputs)


def test_read_flag_refuses_a_store_with_another_label_coding(tmp_path):
    nights, hours = _flag_stores(tmp_path, labels={"clear": 1, "cloudy": 0, "no_data": -1})
    with pytest.raises(ValueError, match="label coding"):
        read_flag(nights, hours, data_root=tmp_path)


# --- scoring the experiment (hand-built model and flag) -----------------------------------


@pytest.fixture(scope="module")
def sun(ephemeris):
    from astroseeing.solar.sun import SunTable

    eph, ts = ephemeris
    return SunTable.build(
        dt.datetime(2023, 6, 1, tzinfo=dt.UTC), dt.datetime(2023, 7, 1, tzinfo=dt.UTC), eph, ts
    )


def _experiment_inputs():
    from astroseeing.experiments.cloudobs import FlagReference, ModelCloud

    # 14 Nights (evenings 14-27 June 2023) of Chile-store hours, 23-11 UTC. C is 0 on
    # Nights with an even evening and 0.5 on odd ones; total cloud is 0.5 everywhere;
    # max-random, random and exp-random alike. Kerber et al.'s label equals C's Night
    # label on all 14 Nights. The hourly reference labels every hour as C would.
    evenings = np.datetime64("2023-06-14") + np.arange(14)
    t = np.concatenate([np.datetime64(f"{e}T23:00", "s") + np.arange(13) * np.timedelta64(3600, "s")
                        for e in evenings])  # fmt: skip
    from astroseeing.experiments.cloudflag import evening_of

    ev = evening_of(t, PARANAL[1])
    odd = (ev - np.datetime64("2023-06-01")).astype(int) % 2 == 0  # 15, 17, ... June
    c = np.where(odd, 0.5, 0.0)
    model = ModelCloud(
        times=t, c={"max-random": c, "random": c, "exp-random/2km": c},
        tcc={"blend": np.full(t.size, 0.5), "nearest": np.full(t.size, 0.5)},
        cells=(), nearest_point=(-24.75, -70.5), inputs=(), qc={},
    )  # fmt: skip
    codes = np.where(odd, 1, 0).astype(np.int8)
    flag = FlagReference(
        nights=evenings, night_label=np.where((evenings - np.datetime64("2023-06-01")).astype(int)
                                              % 2 == 0, 1, 0).astype(np.int8),
        hours=t, hourly={k: codes for k in ("reference", "r1", "r2", "r3", "combined")},
        inputs=(),
    )  # fmt: skip
    return model, flag


def test_score_experiment_judges_the_switch_rule_on_the_nightly_label(sun):
    from astroseeing.calibration.matching import SitePosition

    model, flag = _experiment_inputs()
    site = SitePosition("paranal", *PARANAL)
    got = score_experiment(model, flag, site=site, sun=sun, resamples=50)
    # Every dark hour lies on a labelled Night: 2023 is covered and scored.
    assert got["coverage"]["nightly"][2023]["share"] == 1.0
    assert got["coverage"]["nightly"][2023]["scored"]
    head = got["references"]["nightly"]["0.1"]["max-random_vs_tcc-blend"]["pooled"]
    # C gets all 14 Nights right; total cloud calls every Night cloudy:
    # a = 0, b = 0, c = 7, d = 7 -> Heidke 2(0 - 0)/(7*14 + 0) = 0.
    assert head["rows"] == 14 and head["a"]["heidke"] == 1.0 and head["b"]["heidke"] == 0.0
    assert head["b"]["missed_clear"] == 7 and head["b"]["both_cloudy"] == 7
    assert got["verdict"]["outcome"] == "beats" and not got["verdict"]["ask_riley"]
    # C clear while total cloud is not: the 7 even Nights, all clear by the label.
    case = got["disagreements"]["nightly"]["0.1"]["c_clear_tcc_cloudy"]
    assert case["rows"] == 7 and case["flag"] == {"clear": 7, "cloudy": 0, "none": 0}
    # The overlap rules head to head: identical, so no difference.
    rules = got["references"]["nightly"]["0.2"]["max-random_vs_random"]["pooled"]
    assert rules["heidke_difference"]["difference"] == 0.0


def test_labelled_hours_outside_darkness_are_counted_not_scored(sun):
    from astroseeing.calibration.matching import SitePosition

    model, flag = _experiment_inputs()
    got = score_experiment(model, flag, site=SitePosition("paranal", *PARANAL), sun=sun,
                           resamples=20)  # fmt: skip
    # The flag labels all 14 x 13 = 182 hours; in June the first and last of each Night's
    # 23-11 UTC hours are twilight. Every labelled hour is scored (dark) or counted here.
    twilight = got["labelled_twilight_hours"]["hourly-reference"][2023]
    scored = got["references"]["hourly-reference"]["0.1"]["max-random_vs_tcc-blend"]["pooled"]
    assert twilight > 0 and scored["rows"] + twilight == 182


def test_a_flag_with_no_hourly_labels_scores_no_hourly_reference(sun):
    from astroseeing.calibration.matching import SitePosition

    model, flag = _experiment_inputs()
    empty = np.array([], np.int8)
    flag = dataclasses.replace(flag, hours=np.array([], "datetime64[s]"),
                               hourly={k: empty for k in flag.hourly})  # fmt: skip
    got = score_experiment(model, flag, site=SitePosition("paranal", *PARANAL), sun=sun,
                           resamples=20)  # fmt: skip
    assert got["scored_years"]["hourly-reference"] == []
    assert got["references"]["hourly-reference"]["0.1"]["max-random_vs_tcc-blend"]["pooled"] is None
    assert got["verdict"]["outcome"] == "beats"


def test_flag_hours_out_of_order_are_refused(sun):
    from astroseeing.calibration.matching import SitePosition

    model, flag = _experiment_inputs()
    flag = dataclasses.replace(flag, hours=flag.hours[::-1])
    with pytest.raises(ValueError, match="increasing"):
        score_experiment(model, flag, site=SitePosition("paranal", *PARANAL), sun=sun,
                         resamples=20)  # fmt: skip


def test_a_year_without_model_hours_is_reported_with_no_dark_hours_and_not_scored(sun):
    from astroseeing.calibration.matching import SitePosition

    model, flag = _experiment_inputs()
    got = score_experiment(model, flag, site=SitePosition("paranal", *PARANAL), sun=sun,
                           years=(2021, 2023), resamples=20)  # fmt: skip
    assert got["coverage"]["nightly"][2021] == {
        "dark_hours": 0, "covered_dark_hours": 0, "share": None, "scored": False
    }  # fmt: skip
    assert got["scored_years"]["nightly"] == [2023]


def test_golden_results_round_trip(sun, tmp_path):
    from astroseeing.calibration.matching import SitePosition
    from astroseeing.experiments.cloudobs import experiment_settings, golden_results
    from astroseeing.repro import check_golden, load_golden, write_golden

    model, flag = _experiment_inputs()
    out = score_experiment(model, flag, site=SitePosition("paranal", *PARANAL), sun=sun,
                           resamples=20)  # fmt: skip
    results = golden_results(out, experiment_settings())
    path = write_golden(tmp_path / "g.json", "exp_cloud_obs", results)
    assert load_golden(path)[0] == "exp_cloud_obs"
    assert check_golden(path, results) == []
    keys = {r.variant for r in results}
    assert "verdict/nightly/max-random_vs_tcc-blend" in keys
    assert "nightly/c0.1/max-random_vs_tcc-blend/pooled" in keys
    assert all(r.status == "informational" for r in results)


# --- properties ---------------------------------------------------------------------------

from hypothesis import given  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from astroseeing.experiments.scores import ClearCloudyTable  # noqa: E402

CODES = st.lists(st.tuples(st.sampled_from([-1, 0, 1]), st.sampled_from([-1, 0, 1])), max_size=60)
TEXT = {-1: None, 0: "clear", 1: "cloudy"}


@given(pairs=CODES)
def test_heidke_on_codes_equals_the_tested_2x2_tables_heidke(pairs):
    m = np.array([a for a, _ in pairs], np.int8)
    o = np.array([b for _, b in pairs], np.int8)
    table = ClearCloudyTable.from_labels(
        [TEXT[x] for x in m.tolist()], [TEXT[x] for x in o.tolist()]
    )
    want = table.scores()["heidke"]
    got = heidke(m, o)
    assert (got is None) == (want is None)
    if want is not None:
        assert got == pytest.approx(want, abs=1e-12)


@given(
    values=st.lists(st.floats(0.0, 1.0), min_size=9, max_size=9),
    c0s=st.tuples(st.floats(0.0, 1.0), st.floats(0.0, 1.0)),
)
def test_a_looser_c0_never_turns_a_clear_model_night_cloudy(values, c0s):
    t = _hours("2023-06-16T00:00", 9)
    lo, hi = sorted(c0s)
    night = np.datetime64("2023-06-15")
    strict = model_night_labels(t, np.array(values), lo, PARANAL_LON)[night]
    loose = model_night_labels(t, np.array(values), hi, PARANAL_LON)[night]
    assert not (strict == "clear" and loose == "cloudy")
    assert strict == ("clear" if max(values) <= lo else "cloudy")


@given(rows=st.lists(st.tuples(st.sampled_from([2021, 2023]), st.booleans(), st.booleans()),
                     max_size=50))  # fmt: skip
def test_coverage_counts_only_dark_hours_and_its_share_lies_in_0_1(rows):
    years = np.array([r[0] for r in rows], np.int64)
    dark = np.array([r[1] for r in rows], bool)
    covered = np.array([r[2] for r in rows], bool)
    for y, c in coverage(years, dark, covered).items():
        assert c["covered_dark_hours"] <= c["dark_hours"] == int((dark & (years == y)).sum())
        assert c["share"] is None or 0.0 <= c["share"] <= 1.0
        assert c["scored"] == (c["share"] is not None and c["share"] >= 0.5)


SCORE = st.one_of(st.none(), st.floats(-1.0, 1.0))


@given(c=st.tuples(SCORE, SCORE), t=st.tuples(SCORE, SCORE))
def test_c_beats_exactly_when_its_heidke_is_defined_and_higher_at_both_thresholds(c, t):
    v = switch_rule({0.1: c[0], 0.2: c[1]}, {0.1: t[0], 0.2: t[1]})
    higher = [a is not None and b is not None and a > b for a, b in zip(c, t, strict=True)]
    assert v["beats"] == all(higher) and v["ask_riley"] == (not all(higher))
    assert v["outcome"] == ("beats" if all(higher) else "split" if any(higher) else "does not beat")


@given(pairs=st.lists(st.tuples(st.sampled_from([-1, 0, 1]), st.sampled_from([-1, 0, 1]),
                                st.sampled_from([-1, 0, 1])), max_size=60))  # fmt: skip
def test_the_two_disagreements_are_disjoint_and_the_flag_counts_add_up(pairs):
    c, t, o = (np.array([p[i] for p in pairs], np.int8) for i in range(3))
    d = disagreements(c, t, o)
    a, b = d["c_clear_tcc_cloudy"], d["tcc_clear_c_cloudy"]
    assert a["rows"] + b["rows"] <= d["rows"] == int(((c != -1) & (t != -1)).sum())
    for x in (a, b):
        assert sum(x["flag"].values()) == x["rows"]


# --- the golden file (CT only) ----------------------------------------------------------

from pathlib import Path  # noqa: E402

GOLDEN = Path(__file__).parent / "golden" / "exp_cloud_obs.json"


@pytest.mark.data
@pytest.mark.slow
def test_the_golden_file_recomputes_from_the_nas_stores():
    from astroseeing.experiments.cloudobs import experiment_settings, golden_results, run_experiment
    from astroseeing.paths import Paths
    from astroseeing.repro import check_golden, load_golden

    paper, recorded = load_golden(GOLDEN)
    assert paper == "exp_cloud_obs"
    assert all(r.status == "informational" for r in recorded)
    out = run_experiment(Paths.from_env().data_root)
    got = golden_results(out, experiment_settings())
    assert check_golden(GOLDEN, got) == []
