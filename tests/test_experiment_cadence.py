"""The cadence experiment: hourly against 3-hourly profiles (ticket #140, D59 item 3,
D69 item 9, D124).

Seams (spec #128, "Testing Decisions"): pure functions for the Nights a store covers,
the nights-a-year scaling, the comparison and the switch rule; ``thin_site_series``
(the call the held-out run uses) on a hand-built site model series; and a whole site on
synthetic Zarr stores written by the real ingest writer (``tests/repro_stores.py``).
Expected values are worked by hand in the comments.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pytest

from astroseeing.calibration.matching import SitePosition, dark_hours
from astroseeing.calibration.site_series import SiteModelSeries
from astroseeing.experiments.cadence import nights_a_year, stored_nights, thin_site_series
from astroseeing.qc import QCCounts
from astroseeing.repro import HourGrid
from astroseeing.solar.sun import SunTable

UTC = dt.UTC
PARANAL = SitePosition("paranal", -24.6279, -70.4048)
TIMAU = SitePosition("timau", -9.5971, 123.9472)
CHILE_HOURS = HourGrid(utc_hours=(23, *range(12)))


@pytest.fixture(scope="module")
def sun(ephemeris):
    eph, ts = ephemeris
    return SunTable.build(
        dt.datetime(2022, 12, 25, tzinfo=UTC), dt.datetime(2023, 7, 10, tzinfo=UTC), eph, ts
    )


def _hours(start: str, n: int) -> np.ndarray:
    return np.datetime64(start, "s") + np.arange(n) * np.timedelta64(3600, "s")


def _series(values: np.ndarray, cloud: np.ndarray | None) -> SiteModelSeries:
    t = _hours("2023-06-15T00:00", values.size)
    return SiteModelSeries(
        times=t,
        j_above_observer=values,
        j_above_observer_0_5km=values / 2,
        j_above_observer_1km=values / 4,
        relocation_base=values / 4,
        unit_relocation=values / 8,
        unit_constant=np.ones(values.size),
        cells=(),
        qc=QCCounts(),
        inputs=(),
        settings={"estimator": "product"},
        cloud_above_observer=cloud,
    )


def test_thinning_a_site_series_fills_every_j_and_c_linearly_and_never_seeing():
    # 00..06 UTC; offset 0 keeps 00, 03, 06. J = 4, 0, 0, 10, 0, 0, 1 → filled
    # 4, 6, 8, 10, 7, 4, 1 (each third of the way between kept samples).
    j = np.array([4.0, 0, 0, 10, 0, 0, 1])
    c = np.array([0.0, 1, 1, 0.3, 1, 1, 0.9])
    out = thin_site_series(_series(j, c), offset=0, fill="linear")
    s = out.series
    np.testing.assert_allclose(s.j_above_observer, [4, 6, 8, 10, 7, 4, 1])
    np.testing.assert_allclose(s.j_above_observer_0_5km, np.array([4, 6, 8, 10, 7, 4, 1]) / 2)
    np.testing.assert_allclose(s.j_above_observer_1km, np.array([4, 6, 8, 10, 7, 4, 1]) / 4)
    np.testing.assert_allclose(s.relocation_base, np.array([4, 6, 8, 10, 7, 4, 1]) / 4)
    np.testing.assert_allclose(s.unit_relocation, np.array([4, 6, 8, 10, 7, 4, 1]) / 8)
    np.testing.assert_allclose(s.cloud_above_observer, [0, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9])
    np.testing.assert_array_equal(s.unit_constant, 1.0)
    np.testing.assert_array_equal(s.times, _hours("2023-06-15T00:00", 7))
    assert s.settings["estimator"] == "product"
    assert s.settings["thinned"] == {"offset": 0, "fill": "linear", "step_hours": 3}
    assert out.counts["kept"] == 3 and out.counts["interpolated"] == 4
    assert out.kinds.tolist()[:2] == ["kept", "interpolated"]
    assert set(out.field_counts) == {
        "j_above_observer", "j_above_observer_0_5km", "j_above_observer_1km",
        "relocation_base", "unit_relocation", "cloud_above_observer",
    }  # fmt: skip


def test_a_nan_in_c_alone_is_counted_in_cs_own_fill_counts():
    # C is NaN at kept 03 UTC: 01, 02, 04, 05 are filled from it and stay NaN; J is whole.
    c = np.array([0.0, 0.1, 0.2, np.nan, 0.4, 0.5, 0.6])
    out = thin_site_series(_series(np.arange(7.0), c), offset=0)
    assert out.counts["nan_from_kept"] == 0
    assert out.field_counts["cloud_above_observer"]["nan_from_kept"] == 4


def test_thinning_a_site_series_without_cloud_keeps_c_none():
    out = thin_site_series(_series(np.arange(4.0), None), offset=1, fill="nearest")
    assert out.series.cloud_above_observer is None
    # offset 1 keeps 01 only: 00 before, 02 and 03 after, all from the 01 value.
    np.testing.assert_allclose(out.series.j_above_observer, [1, 1, 1, 1])


# --- the Nights a store covers ----------------------------------------------------------


def test_chile_nights_are_the_evenings_whose_dark_hours_the_store_holds(sun):
    # Stores from 2023-06-01 00 UTC to 2023-06-04 00 UTC at 23, 00..11 UTC. Paranal's
    # June dark hours run from 00 to 10 UTC after the evening (23 UTC is still twilight
    # mid-June, and dark at 23 would be stored anyway). Evening 06-01's hours on 06-02
    # are stored, and 06-02's on 06-03; evening 06-03's dark hours on 06-04 are not, so
    # it is dropped. Evening 05-31 is outside the period: not a candidate.
    start = dt.datetime(2023, 6, 1, tzinfo=UTC)
    end = dt.datetime(2023, 6, 4, tzinfo=UTC)
    nights, dropped = stored_nights(PARANAL, CHILE_HOURS, start, end, sun)
    assert nights == [dt.date(2023, 6, 1), dt.date(2023, 6, 2)]
    assert dropped == 1


def test_every_4th_day_stores_give_their_own_days_as_nights(sun):
    # Timau (UTC+8): a Night's dark hours lie within the evening's UTC day (about 11 to
    # 21 UTC), so with days 1, 5, 9 … stored, those evenings are the Nights; the 7 other
    # days of 1–10 January are dropped.
    for ev in (dt.date(2023, 1, 1), dt.date(2023, 1, 5)):
        assert all(h.date() == ev for h in dark_hours(TIMAU, ev, sun))
    start = dt.datetime(2023, 1, 1, tzinfo=UTC)
    end = dt.datetime(2023, 1, 11, tzinfo=UTC)
    nights, dropped = stored_nights(TIMAU, HourGrid(day_step=4), start, end, sun)
    assert nights == [dt.date(2023, 1, 1), dt.date(2023, 1, 5), dt.date(2023, 1, 9)]
    assert dropped == 7


def test_nights_a_year_scales_the_count_per_night_to_365_25_nights():
    # 30 good of 1461 Nights (four years) is 7.5 a year; 30 good of 365 Nights stored
    # every 4th day over four years is 30.0154… a year (the count per stored Night).
    assert nights_a_year(30, 1461) == pytest.approx(7.5)
    assert nights_a_year(30, 365) == pytest.approx(30 * 365.25 / 365)
    assert nights_a_year(0, 10) == 0.0
    with pytest.raises(ValueError, match="no Night"):
        nights_a_year(1, 0)


# --- the comparison and the switch rule --------------------------------------------------

from astroseeing.experiments.cadence import compare_counts, switch_rule  # noqa: E402
from astroseeing.experiments.goodnights import (  # noqa: E402
    GoodNightCounts,
    NightOutcome,
    ThresholdSet,
)
from astroseeing.physics.optics import j_from_seeing, seeing_arcsec  # noqa: E402

TS = ThresholdSet(1.0, 0.1, 2)


def _night(day, good, clear, seeing, status="scored"):
    return NightOutcome(
        evening=dt.date(2023, 1, 1) + dt.timedelta(days=day),
        dark_minutes=600,
        dark_hours=10,
        missing_dark_hours=0,
        status=status,
        median_j=None if seeing is None else float(j_from_seeing(seeing)),
        good_hours={TS: 0},
        good={TS: good},
        clear_dark_hours=None if clear is None else {TS: 0},
        clear=None if clear is None else {TS: clear},
    )


def _counts(nights, has_cloud=True):
    return GoodNightCounts(PARANAL, has_cloud, (TS,), tuple(nights))


def test_compare_counts_worked_by_hand():
    # Four Nights. Hourly: good on 0, 1, 2 (3 good), clear on 0, 1, 2, 3 (4 clear).
    # 3-hourly: good on 0, 1 (2 good), clear on 0, 1, 2 (3 clear).
    # Per year: 3 / 4 × 365.25 = 273.9375 and 2 / 4 × 365.25 = 182.625; Δ −91.3125,
    # −33.33 %. Clear fraction 1.0 → 0.75. Nightly medians 0.8, 0.9, 1.0, 1.1″ hourly and
    # 0.8, 1.0, 1.0, 1.4″ 3-hourly: median of the medians (in J) …
    hourly = _counts(
        [_night(0, True, True, 0.8), _night(1, True, True, 0.9), _night(2, True, True, 1.0),
         _night(3, False, True, 1.1)]
    )  # fmt: skip
    thinned = _counts(
        [_night(0, True, True, 0.8), _night(1, True, True, 1.0), _night(2, False, True, 1.0),
         _night(3, False, False, 1.4)]
    )  # fmt: skip
    got = compare_counts(hourly, thinned)
    row = got["threshold_sets"][0]
    assert row["threshold_set"] == TS.as_dict()
    assert row["nights"] == 4
    assert row["good_hourly"] == 3 and row["good_thinned"] == 2
    assert row["good_per_year_hourly"] == pytest.approx(273.9375)
    assert row["good_per_year_thinned"] == pytest.approx(182.625)
    assert row["delta_per_year"] == pytest.approx(-91.3125)
    assert row["delta_percent"] == pytest.approx(-100 / 3)
    assert row["clear_fraction_hourly"] == pytest.approx(1.0)
    assert row["clear_fraction_thinned"] == pytest.approx(0.75)
    assert row["delta_clear_fraction"] == pytest.approx(-0.25)
    assert got["label"] == "good nights"
    m = got["median_seeing"]
    # J is monotonic in seeing, so the median of 4 J values is the mean of the middle two
    # in J: hourly between 0.9 and 1.0″, 3-hourly exactly 1.0″.
    mid = float(seeing_arcsec((j_from_seeing(0.9) + j_from_seeing(1.0)) / 2))
    assert m["hourly"] == pytest.approx(mid)
    assert m["thinned"] == pytest.approx(1.0)
    assert m["delta"] == pytest.approx(1.0 - mid)
    # Paired per-Night differences 0, 0.1, 0, 0.3: median |Δ| 0.05, largest 0.3.
    assert m["median_abs_night_delta"] == pytest.approx(0.05)
    assert m["max_abs_night_delta"] == pytest.approx(0.3)
    assert m["paired_nights"] == 4


def test_compare_counts_without_cloud_is_dark_and_good_seeing_with_no_clear_fraction():
    hourly = _counts([_night(0, True, None, 0.8)], has_cloud=False)
    got = compare_counts(hourly, hourly)
    assert got["label"] == "dark and good seeing"
    row = got["threshold_sets"][0]
    assert row["clear_fraction_hourly"] is None and row["delta_clear_fraction"] is None
    assert row["delta_per_year"] == 0.0 and row["delta_percent"] == 0.0


def test_percent_change_is_undefined_when_hourly_has_no_good_night():
    none = _counts([_night(0, False, True, 2.0)])
    one = _counts([_night(0, True, True, 0.8)])
    assert compare_counts(none, one)["threshold_sets"][0]["delta_percent"] is None
    assert compare_counts(none, none)["threshold_sets"][0]["delta_percent"] == 0.0


def _row(site, hourly, delta, model="osborn_sarazin", ts=TS):
    return {"site": site, "cn2_model": model, "threshold_set": ts.as_dict(),
            "good_per_year_hourly": hourly, "delta_per_year": delta}  # fmt: skip


def test_switch_rule_recommends_3_hourly_when_every_change_is_within_5_percent_and_3_nights():
    # 100 → Δ 3 (3 %, 3 nights: both limits met exactly), 40 → Δ −2 (5 %), 0 → Δ 0.
    v = switch_rule([_row("a", 100.0, 3.0), _row("b", 40.0, -2.0), _row("c", 0.0, 0.0)])
    assert v["recommend"] == "3-hourly"
    assert v["met"] is True
    assert v["failing"] == 0
    # The case closest to its limit decides: a and b are both exactly at a limit
    # (ratio 1); the first in order is named.
    assert v["deciding"]["site"] == "a"
    assert v["deciding"]["ratio"] == pytest.approx(1.0)
    assert v["worst_nights"]["site"] == "a"
    assert v["worst_percent"]["site"] == "b"


def test_switch_rule_recommends_hourly_when_one_case_breaks_either_limit():
    # c: 200 → Δ 4 (2 % but 4 nights: ratio 4/3); d: 20 → Δ 1.5 (7.5 %: ratio 1.5);
    # e: 0 → Δ 0.25 (no hourly good Night, so any change breaks 5 %: ratio ∞).
    v = switch_rule([_row("c", 200.0, 4.0), _row("d", 20.0, 1.5), _row("ok", 50.0, 0.5)])
    assert v["recommend"] == "hourly"
    assert v["met"] is False
    assert v["failing"] == 2
    assert v["deciding"]["site"] == "d"
    assert v["deciding"]["ratio"] == pytest.approx(1.5)
    w = switch_rule([_row("e", 0.0, 0.25), _row("c", 200.0, 4.0)])
    assert w["deciding"]["site"] == "e"
    assert w["deciding"]["delta_percent"] is None
    assert w["worst_nights"]["site"] == "c"


# --- one site on synthetic stores --------------------------------------------------------

from astroseeing.calibration import site_model_series  # noqa: E402
from astroseeing.experiments.cadence import (  # noqa: E402
    COMPARISONS,
    AreaSpec,
    CadenceSite,
    run_site,
)
from astroseeing.experiments.goodnights import count_good_nights  # noqa: E402
from astroseeing.experiments.thinning import JSeries  # noqa: E402
from astroseeing.synthetic import jet_wind, std_atmosphere_height  # noqa: E402

from repro_stores import axis, write_pl_store, write_static_store  # noqa: E402

LAT = axis(-24.25, 4, -0.25)  # -24.25 … -25.0
LON = axis(-70.75, 4)  # -70.75 … -70.0
SITE = CadenceSite("test/paranal", -24.6279, -70.4048, 2600.0)
A_START = dt.datetime(2023, 6, 14, tzinfo=UTC)
A_END = dt.datetime(2023, 6, 17, tzinfo=UTC)


def _chile_times():
    return CHILE_HOURS.times(int(A_START.timestamp()), int(A_END.timestamp())).astype(
        "datetime64[s]"
    )


def _u_varying(t, p, la, lo):
    # The jet's wind scaled up through each UTC day, so J changes from hour to hour.
    z = std_atmosphere_height(np.broadcast_to(p, np.broadcast_shapes(t.shape, p.shape)))
    return jet_wind(z)[0] * (1.0 + 0.5 * ((t % 86400) / 86400.0) ** 2) + 0.0 * la + 0.0 * lo


def _area(tmp_path, *, varying=True, cloud=True):
    pl = write_pl_store(
        tmp_path / "pl.zarr",
        times=_chile_times(),
        lat=LAT,
        lon=LON,
        fields={"u": _u_varying} if varying else None,
        cc=(lambda t, p, la, lo: 0.0 * (t + p + la + lo)) if cloud else None,
    )
    static = write_static_store(tmp_path / "static.zarr", lat=LAT, lon=LON, orography_m=0.0)
    return AreaSpec("synthetic", (pl,), static, A_START, A_END, CHILE_HOURS)


def test_a_site_with_profiles_constant_in_time_changes_nothing(tmp_path, sun):
    area = _area(tmp_path, varying=False)
    out = run_site(SITE, area, sun, data_root=tmp_path)
    assert out["nights"] == 2 and out["dropped_nights"] == 1
    assert out["label"] == "good nights"
    for model in ("osborn_sarazin", "tatarskii_hmnsp99"):
        for comp in COMPARISONS:
            got = out["models"][model][comp.estimator]["comparisons"][comp.label]
            assert all(r["delta_per_year"] == 0.0 for r in got["threshold_sets"])
            assert got["median_seeing"]["max_abs_night_delta"] == pytest.approx(0.0, abs=1e-9)
    assert {r["store"] for r in out["inputs"]} == {"pl.zarr", "static.zarr"}


def test_osborn_sarazin_takes_its_published_constant_6(tmp_path, sun):
    # The site model series has O&S's constant at 1; J is linear in it, so the count
    # must see 6 × J. Recomputed here from the series and the good-night counter.
    area = _area(tmp_path)
    out = run_site(SITE, area, sun, cn2_models=("osborn_sarazin",), data_root=tmp_path)
    sms = site_model_series(
        area.pl_stores, static_store=area.static_store, lat=SITE.lat, lon=SITE.lon,
        elevation_m=SITE.height_m, start=A_START, end=A_END, expected=CHILE_HOURS,
        data_root=tmp_path,
    )  # fmt: skip
    nights = [dt.date(2023, 6, 14), dt.date(2023, 6, 15)]
    k1 = count_good_nights(SITE.position, JSeries(sms.times, sms.j_above_observer), None,
                           nights, sun=sun)  # fmt: skip
    m1 = np.median([n.median_j for n in k1.nights])
    got = out["models"]["osborn_sarazin"]["product"]["comparisons"]["headline"]
    assert got["median_seeing"]["hourly"] == pytest.approx(float(seeing_arcsec(6.0 * m1)))


def test_edge_dark_hours_count_the_dark_hours_filled_from_the_nearest_sample(tmp_path, sun):
    # Chile's window 23..11 UTC: offset 0 fills 23 from 00 (before) and 10, 11 from 09
    # (after); offset 1 fills 23 and 00 from 01, 11 from 10; offset 2 none.
    out = run_site(SITE, _area(tmp_path), sun, cn2_models=("tatarskii_hmnsp99",),
                   data_root=tmp_path)  # fmt: skip
    dark = [h.hour for ev in (dt.date(2023, 6, 14), dt.date(2023, 6, 15))
            for h in dark_hours(SITE.position, ev, sun)]  # fmt: skip
    expect = {
        "headline": (sum(h == 23 for h in dark), sum(h in (10, 11) for h in dark)),
        "offset-1": (sum(h in (23, 0) for h in dark), sum(h == 11 for h in dark)),
        "offset-2": (0, 0),
    }
    comps = out["models"]["tatarskii_hmnsp99"]["product"]["comparisons"]
    for label, (before, after) in expect.items():
        e = comps[label]["edge_dark_hours"]
        assert (e["nearest_before_first"], e["nearest_after_last"]) == (before, after), label
        assert comps[label]["dark_hours"] == len(dark)
    assert sum(h in (10, 11) for h in dark) > 0  # June: 10 UTC is dark at Paranal
    # Over every stored hour: 3 days of 13 hours, but the first day's window starts at
    # 00 UTC (no 23 UTC before it), so 3 windows: 00–11, 23–11, 23–11 (and a lone 23).
    assert comps["headline"]["fill_counts"]["nearest_after_last"] == 2 * 3
    # J varies, so the thinning changes the nightly medians somewhere.
    assert comps["headline"]["median_seeing"]["max_abs_night_delta"] > 0


def test_a_store_without_cloud_fraction_counts_dark_and_good_seeing(tmp_path, sun):
    out = run_site(SITE, _area(tmp_path, cloud=False), sun, cn2_models=("osborn_sarazin",),
                   data_root=tmp_path)  # fmt: skip
    assert out["label"] == "dark and good seeing"
    got = out["models"]["osborn_sarazin"]["product"]["comparisons"]["headline"]
    assert got["label"] == "dark and good seeing"
    assert got["threshold_sets"][0]["clear_fraction_hourly"] is None


# --- the experiment: sites, verdicts, golden results ------------------------------------

from astroseeing.experiments.cadence import (  # noqa: E402
    LABEL_NOTE,
    experiment_settings,
    experiment_sites,
    golden_results,
    summarise,
)
from astroseeing.repro import check_golden, load_golden, write_golden  # noqa: E402


def test_the_thirteen_sites_take_their_committed_glo30_heights_and_their_areas():
    sites = experiment_sites()
    assert len(sites) == 13
    by = {s.key: (area, s) for area, s in sites}
    area, paranal = by["haslebacher2022/paranal"]
    assert area == "chile"
    assert paranal.height_m == pytest.approx(2636.0247)  # configs/site_heights.yaml
    assert (paranal.lat, paranal.lon) == pytest.approx((-24.6279483, -70.40479659))
    assert {a for a, _ in sites} == {"chile", "tibet", "timau", "tmt_spm", "tmt_mauna_kea"}
    assert sum(a == "chile" for a, _ in sites) == 6
    assert sum(a == "tibet" for a, _ in sites) == 4
    assert by["tmt2009/mauna_kea_13n"][0] == "tmt_mauna_kea"


def _fake_site(key, area, label, deltas, hourly=100.0):
    """A run_site-shaped result: one threshold set per (hourly, Δ) for the headline."""
    rows = [{"threshold_set": TS.as_dict(), "nights": 365, "good_hourly": 0, "good_thinned": 0,
             "good_per_year_hourly": hourly, "good_per_year_thinned": hourly + d,
             "delta_per_year": d, "delta_percent": 100 * d / hourly,
             "clear_fraction_hourly": None, "clear_fraction_thinned": None,
             "delta_clear_fraction": None} for d in deltas]  # fmt: skip
    comp = {"label": label, "nights": 365, "threshold_sets": rows,
            "median_seeing": {"hourly": 1.0, "thinned": 1.01, "delta": 0.01, "paired_nights": 365,
                              "median_abs_night_delta": 0.02, "max_abs_night_delta": 0.1},
            "fill_counts": {"kept": 1}, "edge_dark_hours": {"nearest_before_first": 2,
                                                             "nearest_after_last": 3},
            "dark_hours": 50}  # fmt: skip
    comps = {c.label: comp for c in COMPARISONS}
    model = {"product": {"comparisons": comps}, "nearest-surface": {"comparisons": comps}}
    return {"site": key, "area": area, "label": label, "nights": 365, "dropped_nights": 0,
            "models": {"osborn_sarazin": model},
            "inputs": [{"store": "a", "content_sha256": "x"}]}  # fmt: skip


def test_summarise_judges_every_comparison_and_the_headline_decides():
    sites = [
        _fake_site("g/a", "chile", "good nights", [1.0]),
        _fake_site("g/b", "tibet", "dark and good seeing", [-4.0]),  # 4 nights: fails
    ]
    s = summarise(sites)
    assert s["verdict"]["recommend"] == "hourly"
    assert s["verdict"]["deciding"]["site"] == "g/b"
    assert s["verdict"]["deciding"]["label"] == "dark and good seeing"
    assert set(s["sensitivities"]) == {"nearest-sample", "offset-1", "offset-2", "nearest-surface"}
    # Edge fills per area: summed over the area's sites, headline comparison, one model.
    assert s["edge_dark_hours"]["chile"] == {"nearest_before_first": 2, "nearest_after_last": 3}
    assert LABEL_NOTE in s["labels_note"]


def test_golden_results_round_trip_and_carry_the_label(tmp_path):
    sites = [_fake_site("g/a", "chile", "good nights", [1.0]),
             _fake_site("g/b", "tibet", "dark and good seeing", [-1.0])]  # fmt: skip
    results = golden_results(sites, summarise(sites), {"x": 1})
    path = write_golden(tmp_path / "g.json", "exp_cadence", results)
    assert load_golden(path)[0] == "exp_cadence"
    assert check_golden(path, results) == []
    by = {r.key: r for r in results}
    b = by["g/b/osborn_sarazin/headline"]
    assert b.status == "informational"
    assert b.settings["label"] == "dark and good seeing"
    assert b.statistics["good_per_year_hourly_e1_c0.1_n2"] == pytest.approx(100.0)
    assert b.statistics["delta_per_year_e1_c0.1_n2"] == pytest.approx(-1.0)
    assert by["all/verdict/headline"].statistics["failing"] == 0
    assert by["all/verdict/headline"].statistics["deciding_delta_per_year"] == pytest.approx(1.0)
    assert experiment_settings()["switch_rule"]["limit_nights"] == 3.0


# --- the golden file (CT only) ----------------------------------------------------------

from pathlib import Path  # noqa: E402

GOLDEN = Path(__file__).parent / "golden" / "exp_cadence.json"


@pytest.mark.data
@pytest.mark.slow
def test_the_golden_file_recomputes_from_the_nas_stores():
    from astroseeing.experiments.cadence import run_experiment
    from astroseeing.paths import Paths

    paper, recorded = load_golden(GOLDEN)
    assert paper == "exp_cadence"
    assert all(r.status == "informational" for r in recorded)
    assert {r.site for r in recorded} == {s.key for _, s in experiment_sites()} | {"all"}
    for r in recorded:
        if r.site in ("bi2023/ali", "bi2023/daocheng", "bi2023/muztagh_ata", "bi2023/lenghu",
                      "priyatikanto2026/timau"):  # fmt: skip
            assert r.settings["label"] == "dark and good seeing"
    out = run_experiment(Paths.from_env().data_root)
    got = golden_results(out["sites"], out["summary"], experiment_settings())
    assert check_golden(GOLDEN, got) == []


# --- properties --------------------------------------------------------------------------

from hypothesis import given  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from astroseeing.experiments.cadence import LIMIT_NIGHTS, LIMIT_PERCENT  # noqa: E402
from astroseeing.experiments.thinning import COUNT_KEYS, thin  # noqa: E402

FINITE = st.floats(0.0, 400.0, allow_nan=False)


@given(hourly=FINITE, delta=st.floats(-400.0, 400.0, allow_nan=False))
def test_a_case_meets_the_rule_exactly_when_both_limits_hold(hourly, delta):
    v = switch_rule([_row("x", hourly, delta)])
    both = abs(delta) <= LIMIT_NIGHTS and abs(delta) <= LIMIT_PERCENT / 100 * hourly
    assert v["met"] == both or abs(abs(delta) - LIMIT_PERCENT / 100 * hourly) < 1e-9


@given(count=st.integers(0, 10_000), extra=st.integers(0, 10_000), nights=st.integers(1, 10_000))
def test_nights_a_year_is_linear_in_the_count(count, extra, nights):
    total = nights_a_year(count + extra, nights)
    assert total == pytest.approx(nights_a_year(count, nights) + nights_a_year(extra, nights))
    assert nights_a_year(nights, nights) == pytest.approx(365.25)


@given(
    start=st.integers(0, 23),
    n=st.integers(1, 60),
    offset=st.sampled_from((0, 1, 2)),
    fill=st.sampled_from(("linear", "nearest")),
    gaps=st.lists(st.integers(1, 58), max_size=3),
    nan_at=st.lists(st.integers(0, 59), max_size=3),
)
def test_the_fill_kinds_tally_to_the_counts_and_cover_every_hour(start, n, offset, fill, gaps,
                                                                  nan_at):  # fmt: skip
    t = _hours(f"2023-06-15T{start:02d}:00", n)
    keep = np.ones(n, bool)
    keep[[g for g in gaps if g < n]] = False  # gaps split the hours into night windows
    t = t[keep]
    v = np.arange(t.size, dtype=float)
    v[[i for i in nan_at if i < t.size]] = np.nan
    out = thin(JSeries(t, v), offset=offset, fill=fill)
    assert out.kinds.size == t.size
    assert set(out.kinds.tolist()) <= set(COUNT_KEYS)
    assert {k: int((out.kinds == k).sum()) for k in COUNT_KEYS} == out.counts
