"""The overlap check's scoring and verdict (ticket #139, D59 item 6, D69 item 9, D123).

Seams (spec #128, "Testing Decisions"): pure functions on arrays for the scores, the
bins, the seasons and the verdict; for the per-cell cover, synthetic Zarr stores written
by the real ingest writer (``tests/repro_stores.py``), checked against the site model
series' ``nearest-surface`` estimator (#134) that the ticket names as the method.
Expected values are worked by hand in the comments.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astroseeing.calibration import site_model_series
from astroseeing.experiments.overlap import (
    CASES,
    TCC_BINS,
    VERDICT_CASES,
    BoxSpec,
    agreement_tables,
    bias_rmse,
    cell_cover,
    experiment_settings,
    golden_results,
    high_ground,
    manifest_records,
    overall_agreement,
    per_box_best,
    run_box,
    run_experiment,
    season_of,
    summarise_box,
    tcc_bin_of,
    verdict,
)
from astroseeing.repro import HourGrid, check_golden, load_golden, write_golden
from astroseeing.synthetic import ERA5_LEVELS_HPA

from repro_stores import axis, hourly, write_pl_store, write_sl_store, write_static_store

# --- the verdict ---------------------------------------------------------------------


def _agree(values):
    """{case: {box: {c0: agreement}}} from {case: (a, b, c, d, e, f)} over 3 boxes x 2 c0."""
    boxes = ("paranal", "tmt_spm", "tmt_mauna_kea")
    return {
        case: {b: {0.1: v[2 * i], 0.2: v[2 * i + 1]} for i, b in enumerate(boxes)}
        for case, v in values.items()
    }


def test_the_best_mean_agreement_wins_when_it_beats_max_random_by_more_than_1_pp():
    # Means: random 0.80, maximum 0.70, max-random 0.85, exp-random 2 km 0.87.
    # 0.87 − 0.85 = 2 pp > 1 pp, so exponential-random at 2 km wins.
    agreement = _agree(
        {
            "random": (0.8,) * 6,
            "maximum": (0.7,) * 6,
            "max-random": (0.85,) * 6,
            "exp-random/2km": (0.86, 0.88, 0.86, 0.88, 0.87, 0.87),
        }
    )
    v = verdict(agreement)
    assert v.best == "exp-random/2km"
    assert v.winner == "exp-random/2km"
    assert v.margin_pp == pytest.approx(2.0)
    assert v.means["exp-random/2km"] == pytest.approx(0.87)
    assert not v.kept_default


def test_max_random_is_kept_when_the_best_is_within_1_pp_of_it():
    # Means: max-random 0.850, exp-random 2 km 0.859: 0.9 pp, within 1 pp.
    agreement = _agree(
        {
            "random": (0.8,) * 6,
            "maximum": (0.7,) * 6,
            "max-random": (0.85,) * 6,
            "exp-random/2km": (0.859,) * 6,
        }
    )
    v = verdict(agreement)
    assert v.best == "exp-random/2km"
    assert v.winner == "max-random"
    assert v.margin_pp == pytest.approx(0.9)
    assert v.kept_default


def test_each_box_weighs_the_same_whatever_its_cell_hours():
    # Box means for random: (1.0, 0.4, 0.4) → 0.6; max-random: (0.5, 0.65, 0.65) → 0.6.
    # Pooling hours instead would weigh a big box more. A tie is within 1 pp: keep max-random.
    agreement = _agree(
        {
            "random": (1.0, 1.0, 0.4, 0.4, 0.4, 0.4),
            "maximum": (0.1,) * 6,
            "max-random": (0.5, 0.5, 0.65, 0.65, 0.65, 0.65),
            "exp-random/2km": (0.2,) * 6,
        }
    )
    v = verdict(agreement)
    assert v.means["random"] == pytest.approx(0.6)
    assert v.means["max-random"] == pytest.approx(0.6)
    assert v.winner == "max-random"


def test_the_verdict_needs_every_candidate_box_and_threshold():
    agreement = _agree({c: (0.8,) * 6 for c in VERDICT_CASES})
    del agreement["maximum"]["tmt_spm"][0.2]
    with pytest.raises(ValueError, match="maximum"):
        verdict(agreement)


def test_the_sensitivity_lengths_never_enter_the_verdict():
    agreement = _agree({c: (0.8,) * 6 for c in VERDICT_CASES})
    agreement["exp-random/1km"] = _agree({"x": (0.99,) * 6})["x"]
    v = verdict(agreement)
    assert "exp-random/1km" not in v.means
    assert v.winner == "max-random"


def test_the_six_cases_and_the_four_candidates():
    assert [c.label for c in CASES] == [
        "random",
        "maximum",
        "max-random",
        "exp-random/1km",
        "exp-random/2km",
        "exp-random/4km",
    ]
    assert VERDICT_CASES == ("random", "maximum", "max-random", "exp-random/2km")


def test_a_missing_max_random_raises_a_value_error():
    agreement = _agree({c: (0.8,) * 6 for c in VERDICT_CASES if c != "max-random"})
    with pytest.raises(ValueError, match="max-random"):
        verdict(agreement)


def test_overall_agreement_per_c0_weighs_boxes_equally_and_sums_cell_hours():
    # random at c0 = 0.1: boxes 1.0 (10 h), 0.4 (30 h), 0.4 (60 h) → 0.6, 100 cell-hours.
    summaries = {
        b: {"cell_hours": n, "cases": {"random": {"agreement": {
            "0.1": {"agreement": a1, "n": n}, "0.2": {"agreement": a2, "n": n}}}}}
        for b, n, a1, a2 in (("p", 10, 1.0, 0.5), ("s", 30, 0.4, 0.5), ("m", 60, 0.4, 0.8))
    }  # fmt: skip
    got = overall_agreement(summaries)
    assert got["random"]["0.1"]["agreement"] == pytest.approx(0.6)
    assert got["random"]["0.2"]["agreement"] == pytest.approx(0.6)
    assert got["random"]["0.1"]["cell_hours"] == 100


def test_per_box_best_names_where_a_single_box_and_threshold_would_pick_otherwise():
    agreement = _agree(
        {
            "random": (0.9, 0.9, 0.9, 0.9, 0.9, 0.80),
            "maximum": (0.5,) * 6,
            "max-random": (0.85,) * 6,
            "exp-random/2km": (0.88, 0.88, 0.88, 0.88, 0.88, 0.86),
        }
    )
    got = per_box_best(agreement)
    assert got["tmt_mauna_kea"]["0.2"] == {
        "best": "exp-random/2km",
        "margin_to_keep_pp": pytest.approx(1.0),
    }
    assert got["paranal"]["0.1"]["best"] == "random"


# --- scores, bins and seasons ---------------------------------------------------------


def test_agreement_takes_total_cloud_as_the_reference_label():
    # Pairs (C, tcc): (0, 0), (0.15, 0.3), (0.5, 0.05), (0.9, 1.0).
    # c0 = 0.1: clear/clear, cloudy/cloudy, cloudy/clear, cloudy/cloudy
    #   → a = 1, b = 0, c = 1, d = 2 → agreement 0.75.
    # c0 = 0.2: C 0.15 is now clear against a cloudy 0.3: false clear
    #   → a = 1, b = 1, c = 1, d = 1 → agreement 0.5.
    cover = np.array([0.0, 0.15, 0.5, 0.9])
    tcc = np.array([0.0, 0.3, 0.05, 1.0])
    t = agreement_tables(cover, tcc)
    assert set(t) == {0.1, 0.2}
    assert t[0.1].counts == {"both_clear": 1, "false_clear": 0, "missed_clear": 1, "both_cloudy": 2}
    assert t[0.1].scores()["agreement"] == pytest.approx(0.75)
    assert t[0.2].counts == {"both_clear": 1, "false_clear": 1, "missed_clear": 1, "both_cloudy": 1}
    assert t[0.2].scores()["agreement"] == pytest.approx(0.5)


def test_a_value_exactly_at_c0_is_clear():
    t = agreement_tables(np.array([0.1]), np.array([0.1]))
    assert t[0.1].both_clear == 1


def test_an_hour_without_total_cloud_is_counted_unpaired_not_scored():
    t = agreement_tables(np.array([0.0, 0.0]), np.array([0.0, np.nan]))
    assert t[0.1].n == 1
    assert t[0.1].unpaired["observed_missing"] == 1


def test_total_cloud_bins_are_closed_on_the_right_and_the_first_holds_zero():
    tcc = np.array([0.0, 0.05, 0.0500001, 0.1, 0.2, 0.5, 0.8, 0.81, 1.0, np.nan, 1.2, -0.1])
    assert tcc_bin_of(tcc).tolist() == [
        "0-0.05",
        "0-0.05",
        "0.05-0.1",
        "0.05-0.1",
        "0.1-0.2",
        "0.2-0.5",
        "0.5-0.8",
        "0.8-1",
        "0.8-1",
        "none",
        "none",
        "none",
    ]


def test_seasons_are_the_meteorological_three_month_groups():
    times = np.array(
        ["2016-12-31T23", "2017-01-15T00", "2017-03-01T00", "2017-06-30T00", "2017-11-30T23"],
        "datetime64[s]",
    )
    assert season_of(times).tolist() == ["DJF", "DJF", "MAM", "JJA", "SON"]


def test_bias_and_rmse_by_group_worked_by_hand():
    # Group A: differences +0.2, −0.4 → bias −0.1, RMSE sqrt((0.04 + 0.16) / 2) = 0.316228.
    # Group B: difference 0.0 → bias 0, RMSE 0. The NaN hour is counted, not used.
    cover = np.array([0.5, 0.1, 0.3, 0.2])
    tcc = np.array([0.3, 0.5, 0.3, np.nan])
    groups = np.array(["A", "A", "B", "B"])
    out = bias_rmse(cover, tcc, groups)
    assert out["A"]["n"] == 2
    assert out["A"]["mean_bias"] == pytest.approx(-0.1)
    assert out["A"]["rmse"] == pytest.approx(0.316228, abs=1e-6)
    assert out["B"] == {"n": 1, "mean_bias": 0.0, "rmse": 0.0, "nan_hours": 1}
    assert out["A"]["nan_hours"] == 0


finite = st.floats(0.0, 1.0, allow_nan=False)


@settings(max_examples=200, deadline=None)
@given(st.lists(st.tuples(finite, st.one_of(finite, st.just(float("nan"))), st.sampled_from("ab")),
                min_size=1, max_size=40))  # fmt: skip
def test_rmse_is_never_below_the_absolute_bias_and_every_hour_is_counted(rows):
    cover, tcc, groups = (np.array(x) for x in zip(*rows, strict=True))
    out = bias_rmse(cover, tcc, groups)
    for g, d in out.items():
        assert d["n"] + d["nan_hours"] == int((groups == g).sum())
        if d["n"]:
            assert d["rmse"] >= abs(d["mean_bias"]) - 1e-12


@settings(max_examples=200, deadline=None)
@given(finite)
def test_every_total_cloud_in_0_1_falls_in_exactly_one_bin_whose_edges_hold_it(x):
    (label,) = tcc_bin_of(np.array([x])).tolist()
    assert label in TCC_BINS
    lo, hi = (float(v) for v in label.split("-"))
    assert (lo < x <= hi) or (x == 0.0 and lo == 0.0)


def test_bias_and_rmse_without_groups_is_one_group_all():
    out = bias_rmse(np.array([0.2]), np.array([0.0]))
    assert out == {
        "all": {"n": 1, "mean_bias": pytest.approx(0.2), "rmse": pytest.approx(0.2), "nan_hours": 0}
    }


# --- C at each cell's own ground, on synthetic stores ---------------------------------

LAT = axis(-24.0, 3, -0.25)  # -24.00, -24.25, -24.50
LON = axis(-71.0, 3, 0.25)  # -71.00, -70.75, -70.50
START = dt.datetime(2023, 6, 1, tzinfo=dt.UTC)
END = START + dt.timedelta(hours=4)
TIMES = hourly("2023-06-01T00:00", 4)
Z_LEVELS = 20.0 + 500.0 * np.arange(ERA5_LEVELS_HPA.size)  # 20, 520, 1020, 1520, … m


def _z(t, p, la, lo):
    idx = np.searchsorted(-ERA5_LEVELS_HPA, -np.asarray(p))
    return np.broadcast_to(Z_LEVELS[idx], np.broadcast_shapes(t.shape, p.shape, la.shape, lo.shape))


def _cc(t, p, la, lo):
    # 520 m: 0.4 (a low cloud, underground where the ground is 1000 m);
    # 1520 m: 0.3 + 0.1 * hour; 2020 m: 0.5; clear elsewhere.
    z = _z(t, p, la, lo)
    hour = (t % 86400) / 3600.0
    return np.select(
        [np.isclose(z, 520.0), np.isclose(z, 1520.0), np.isclose(z, 2020.0)],
        [0.4 + 0.0 * z, 0.3 + 0.1 * hour + 0.0 * z, 0.5 + 0.0 * z],
        0.0,
    )


def _oro(la, lo):
    return np.where(np.isclose(lo, -70.75), 1000.0, 0.0)  # the middle column is high


@pytest.fixture
def stores(tmp_path):
    pl = write_pl_store(
        tmp_path / "pl.zarr", times=TIMES, lat=LAT, lon=LON, fields={"z": _z}, cc=_cc
    )
    sl = write_sl_store(
        tmp_path / "sl.zarr",
        times=TIMES,
        lat=LAT,
        lon=LON,
        fields={
            "tcc": lambda t, la, lo: 0.6 + 0.0 * (t + la + lo),
            "lcc": lambda t, la, lo: 0.4 + 0.0 * (t + la + lo),
        },
    )
    static = write_static_store(tmp_path / "static.zarr", lat=LAT, lon=LON, orography_m=_oro)
    return pl, sl, static


def _cell(stores, lat, lon):
    pl, sl, static = stores
    return cell_cover(
        [pl],
        static_store=static,
        sl_stores=[sl],
        lat=lat,
        lon=lon,
        start=START,
        end=END,
        expected=HourGrid(),
        data_root=static.parent,
    )


@pytest.mark.parametrize("cell", [(-24.25, -70.75), (-24.0, -71.0)])
def test_each_case_equals_the_site_series_nearest_surface_estimator(stores, cell):
    pl, _, static = stores
    got = _cell(stores, *cell)
    for case in CASES:
        series = site_model_series(
            [pl],
            static_store=static,
            lat=cell[0],
            lon=cell[1],
            elevation_m=0.0,  # not used by nearest-surface
            start=START,
            end=END,
            expected=HourGrid(),
            estimator="nearest-surface",
            overlap=case.rule,
            decorrelation_length_m=case.decorrelation_length_m,
            data_root=static.parent,
        )
        np.testing.assert_array_equal(got.cover[case.label], series.cloud_above_observer)
        assert got.orography_m == series.cells[0].orography_m


def test_hand_worked_cover_on_low_and_high_ground(stores):
    # Low ground (0 m), hour 0: levels 0.4 (520 m), 0.3 (1520 m), 0.5 (2020 m).
    #   maximum: 0.5. random: 1 − 0.6·0.7·0.5 = 0.79.
    #   max-random: the adjacent pair (0.3, 0.5) gives 0.5, joined at random with the
    #   separate 0.4: 1 − 0.5·0.6 = 0.7.
    # High ground (1000 m): the 520 m level is underground and masked: max-random 0.5.
    low = _cell(stores, -24.0, -71.0)
    assert low.cover["maximum"][0] == pytest.approx(0.5)
    assert low.cover["random"][0] == pytest.approx(0.79)
    assert low.cover["max-random"][0] == pytest.approx(0.7)
    high = _cell(stores, -24.0, -70.75)
    assert high.cover["max-random"][0] == pytest.approx(0.5)
    assert high.orography_m == pytest.approx(1000.0, abs=0.01)


def test_total_and_low_cloud_come_from_the_single_level_store(stores):
    got = _cell(stores, -24.25, -70.5)
    np.testing.assert_allclose(got.tcc, 0.6, rtol=1e-6)
    np.testing.assert_allclose(got.lcc, 0.4, rtol=1e-6)
    assert got.times.shape == (4,)


def test_masked_levels_are_counted_once_per_cell_not_once_per_case(stores):
    # High ground at 1000 m: the 20 m and 520 m levels are underground, 2 of 29 per hour.
    high = _cell(stores, -24.0, -70.75)
    assert high.qc["cc_level_masked"] == 2 * 4
    assert high.qc.totals["cc_level_masked"] == 29 * 4
    assert high.qc["level_below_orography"] == 2 * 4


def test_the_gap_to_the_lowest_level_above_the_ground(stores):
    # Low ground 0 m: lowest level 20 m → gap 20 m. High ground 1000 m: lowest valid
    # level 1020 m → gap 20 m (within float32 geopotential rounding).
    np.testing.assert_allclose(_cell(stores, -24.0, -71.0).lowest_level_gap_m, 20.0, atol=0.01)
    np.testing.assert_allclose(_cell(stores, -24.0, -70.75).lowest_level_gap_m, 20.0, atol=0.05)


def test_inputs_name_every_store_read(stores):
    got = _cell(stores, -24.0, -71.0)
    assert {r.store for r in got.inputs} == {"pl.zarr", "sl.zarr", "static.zarr"}


# --- a whole box, and its golden results ------------------------------------------------


def _box(stores):
    pl, sl, static = stores
    return BoxSpec(
        name="synthetic",
        pl_stores=(pl,),
        sl_stores=(sl,),
        static_store=static,
        lats=tuple(LAT),
        lons=tuple(LON),
        start=START,
        end=END,
        expected=HourGrid(),
    )


def test_a_box_pools_every_cell_hour(stores):
    static = stores[2]
    run = run_box(_box(stores), data_root=static.parent)
    assert run.cell_hours == 9 * 4
    summary = summarise_box(run)
    # Every cell has tcc 0.6 (cloudy at both c0); C is 0 nowhere (the 2020 m level of 0.5
    # is above every ground), so every cell-hour is cloudy/cloudy: agreement 1.
    for case in CASES:
        a = summary["cases"][case.label]["agreement"]
        assert a["0.1"]["n"] == 36
        assert a["0.1"]["agreement"] == pytest.approx(1.0)
        assert a["0.2"]["both_cloudy"] == 36
    # maximum: max(0.3 + 0.1·hour, 0.5) = 0.5, 0.5, 0.5, 0.6 against 0.6
    # → biases −0.1, −0.1, −0.1, 0 → mean −0.075 in every cell.
    by_cell = summary["cases"]["maximum"]["by_cell"]
    assert by_cell["-24.00,-71.00"]["mean_bias"] == pytest.approx(-0.075, abs=1e-6)
    assert set(summary["cases"]["maximum"]["by_season"]) == {"JJA"}
    # Every cell's lowest valid level is 20 m above its ground.
    assert set(summary["cases"]["maximum"]["by_lowest_level_gap"]) == {"gap <= 100 m"}
    assert summary["cell_hours"] == 36
    assert summary["qc"]["cc_level_masked"]["count"] == 3 * 2 * 4  # 3 high cells × 2 levels × 4 h


def test_golden_results_round_trip_through_the_reproductions_writer(stores, tmp_path):
    static = stores[2]
    summary = summarise_box(run_box(_box(stores), data_root=static.parent))
    results = golden_results({"synthetic": summary}, settings={"x": 1})
    labels = {r.variant for r in results if r.site == "synthetic"}
    assert labels == {c.label for c in CASES}
    assert all(r.status == "informational" for r in results)
    path = write_golden(tmp_path / "g.json", "exp_overlap", results)
    assert check_golden(path, results) == []


def test_high_ground_pools_the_cells_at_or_above_a_height():
    # Cells at 2000 m (n 2, bias +0.1, RMSE 0.1) and 1500 m (n 6, bias −0.1, RMSE 0.2);
    # the 100 m cell is left out. Pooled: bias (0.2 − 0.6) / 8 = −0.05;
    # RMSE sqrt((2·0.01 + 6·0.04) / 8) = sqrt(0.0325) = 0.180278.
    summary = {
        "cells": {"a": {"orography_m": 2000.0}, "b": {"orography_m": 1500.0},
                  "c": {"orography_m": 100.0}},
        "cases": {"random": {"by_cell": {
            "a": {"n": 2, "mean_bias": 0.1, "rmse": 0.1, "nan_hours": 0},
            "b": {"n": 6, "mean_bias": -0.1, "rmse": 0.2, "nan_hours": 0},
            "c": {"n": 9, "mean_bias": 0.5, "rmse": 0.5, "nan_hours": 0},
        }}},
    }  # fmt: skip
    got = high_ground(summary, 1500.0)
    assert got["cells"] == 2
    assert got["cases"]["random"]["n"] == 8
    assert got["cases"]["random"]["mean_bias"] == pytest.approx(-0.05)
    assert got["cases"]["random"]["rmse"] == pytest.approx(0.180278, abs=1e-6)


# --- the manifest's ids for the stores read ---------------------------------------------


def test_manifest_ids_are_read_read_only_and_hashes_compared(tmp_path):
    import sqlite3

    from astroseeing.manifest import Manifest

    path = tmp_path / "m.sqlite"
    Manifest(path).conn.close()
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys=OFF")
    con.execute(
        "INSERT INTO files (id, request_id, path, size, sha256, downloaded_at)"
        " VALUES (7, 3, 'x.grib', 1, 'f', 't')"
    )
    for i, (store, h, ok) in enumerate(
        [("era5/pl/a.zarr", "aa", 0), ("era5/pl/a.zarr", "aa", 1), ("era5/sl/b.zarr", "zz", 1)],
        start=10,
    ):
        con.execute(
            "INSERT INTO ingests (id, file_id, store_path, content_sha256, ok, report_json,"
            " provenance_json, ingested_at) VALUES (?, 7, ?, ?, ?, '{}', '{}', 't')",
            (i, str(tmp_path / "data" / store), h, ok),
        )
    con.commit()
    con.close()
    before = path.read_bytes()
    refs = [
        {"store": "era5/pl/a.zarr", "content_sha256": "aa"},
        {"store": "era5/sl/b.zarr", "content_sha256": "bb"},
        {"store": "era5/static/c.zarr", "content_sha256": "cc"},
    ]
    got = manifest_records(path, refs, data_root=tmp_path / "data")
    assert got == [
        {"store": "era5/pl/a.zarr", "content_sha256": "aa", "ingest_id": 11,
         "request_id": 3, "manifest_sha256_equal": True},
        {"store": "era5/sl/b.zarr", "content_sha256": "bb", "ingest_id": 12,
         "request_id": 3, "manifest_sha256_equal": False},
        {"store": "era5/static/c.zarr", "content_sha256": "cc", "ingest_id": None,
         "request_id": None, "manifest_sha256_equal": None},
    ]  # fmt: skip
    assert path.read_bytes() == before


# --- the golden file (CT only) ----------------------------------------------------------

GOLDEN = Path(__file__).parent / "golden" / "exp_overlap.json"


@pytest.mark.data
@pytest.mark.slow
def test_the_golden_file_recomputes_from_the_nas_stores():
    from astroseeing.paths import Paths

    paper, recorded = load_golden(GOLDEN)
    assert paper == "exp_overlap"
    assert {r.site for r in recorded} == {"paranal", "tmt_spm", "tmt_mauna_kea", "all"}
    assert all(r.status == "informational" for r in recorded)
    out = run_experiment(Paths.from_env().data_root)
    assert check_golden(GOLDEN, golden_results(out["boxes"], experiment_settings())) == []
