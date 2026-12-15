"""Bi et al. 2023 at seven sites: the 32-variant grid (ticket #111, roadmap K9c, D99).

Every test goes through ``astroseeing.repro.bi`` on synthetic Zarr stores written by
the real ingest writer (``tests/repro_stores.py``), with the variant grid as committed
data. The golden test recomputes every result from the NAS stores.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from astroseeing.physics.cn2 import hmnsp99_l0_43
from astroseeing.physics.profile import BI2023_MODEL
from astroseeing.repro import HourGrid as _HourGrid
from astroseeing.repro import Nearest, check_golden, load_golden, read_site
from astroseeing.repro.bi import (
    AFTER_THE_FACT_MODEL,
    BOTTOMS,
    HAIKOU_PERIOD,
    NEAREST_CELL,
    SITES,
    VARIANT_GRID,
    after_the_fact_name,
    best_variant_index,
    column_j,
    gating_variant_index,
    paper_results,
)
from astroseeing.synthetic import std_atmosphere_height

from repro_stores import axis, hourly, write_pl_store, write_static_store

# --- the grid, fixed before the first real-data run -----------------------------------------


def test_the_grid_crosses_bottom_dimm_hours_and_balloon_hours_in_the_preference_order():
    assert len(VARIANT_GRID) == 4 * 2 * 4
    combos = {(v.bottom, v.dimm_hours, v.balloon_hours) for v in VARIANT_GRID}
    assert len(combos) == 32
    # Slowest-changing axis first: bottom, DIMM hours, balloon hours.
    assert [v.bottom for v in VARIANT_GRID[::8]] == ["main", "A", "B", "C"]
    assert [v.dimm_hours for v in VARIANT_GRID[:8:4]] == ["all", "night"]
    assert [v.balloon_hours for v in VARIANT_GRID[:4]] == [
        "all",
        "night",
        "lmst_19_23",
        "lmst_04_07",
    ]
    assert len({v.name for v in VARIANT_GRID}) == 32


def test_the_seven_sites_are_bis_listed_points_periods_altitudes_and_table_3():
    want = {
        # site: (kind, listed lon, listed lat, first, last month, altitude, median, q1, q3)
        "ali": ("dimm", 80.00, 32.25, "2017-03", "2019-02", 5100.0, 0.87, 0.79, 1.00),
        "daocheng": ("dimm", 100.00, 29.00, "2017-03", "2019-02", 4750.0, 0.96, 0.85, 1.10),
        "muztagh_ata": ("dimm", 75.00, 38.25, "2017-03", "2019-02", 4526.0, 0.85, 0.78, 0.92),
        "lenghu": ("dimm", 94.00, 38.50, "2018-10", "2020-12", 4200.0, 0.96, 0.88, 1.07),
        "da_qaidam": ("balloon", 95.25, 37.75, "2020-08", "2020-08", 3200.0, 0.88, 0.85, 0.93),
        "haikou": ("balloon", 110.25, 20.00, "2018-04", "2018-04", 15.0, 1.17, 1.15, 1.20),
        "rongcheng": ("balloon", 122.00, 36.50, "2018-11", "2018-11", 80.0, 1.23, 1.17, 1.30),
    }
    got = {
        s.site: (s.kind, s.lon, s.lat, s.first_month, s.last_month, s.altitude_m,
                 s.target["median"], s.target["q1"], s.target["q3"])
        for s in SITES
    }  # fmt: skip
    assert got == want
    haikou = next(s for s in SITES if s.site == "haikou")
    assert (haikou.alt_first_month, haikou.alt_last_month) == ("2018-03", "2018-04")
    # The printed site coordinates (Table 2), for the nearest-cell sensitivity.
    assert {s.site: (s.printed_lon, s.printed_lat) for s in SITES} == {
        "ali": (80.06, 32.31),
        "daocheng": (100.11, 29.11),
        "muztagh_ata": (74.90, 38.33),
        "lenghu": (93.89, 38.61),
        "da_qaidam": (95.35, 37.74),
        "haikou": (110.19, 20.05),
        "rongcheng": (122.11, 36.46),
    }


def test_a_variant_outside_the_grid_is_refused():
    with pytest.raises(ValueError, match="bottom"):
        dataclasses.replace(VARIANT_GRID[0], bottom="D")


# --- added after the fact: L0 = 0.1·10^Y raised to 4/3 (D99a, Riley's option 2 on #111) ------


def test_the_after_the_fact_reading_raises_the_whole_outer_scale_to_four_thirds():
    m = AFTER_THE_FACT_MODEL
    # Worked by hand from L0 = 0.1·10^Y with S = 0.005 s⁻¹: troposphere ∂T/∂z = −0.0065 K/m
    # gives Y = 1.69590, L0 = 4.96473 m, L0^(4/3) = 8.46956; stratosphere ∂T/∂z = +0.002 K/m
    # gives Y = 0.71053, L0 = 0.51348 m, L0^(4/3) = 0.41118. (As printed: 2.30442, 0.23834.)
    got = hmnsp99_l0_43(np.array([0.005, 0.005]), np.array([-0.0065, 0.002]),
                        np.array([False, True]), m.troposphere, m.stratosphere)  # fmt: skip
    assert got == pytest.approx([8.46956, 0.41118], rel=1e-5)
    # Everything else is Bi's model as printed.
    same = dataclasses.replace(m, troposphere=BI2023_MODEL.troposphere,
                               stratosphere=BI2023_MODEL.stratosphere)  # fmt: skip
    assert same == BI2023_MODEL


@given(
    shear=st.floats(0.0, 0.05),
    dtdz=st.floats(-0.012, 0.012),
    strat=st.booleans(),
)
def test_the_after_the_fact_reading_is_the_printed_outer_scale_times_ten_to_y_over_three(
    shear, dtdz, strat
):
    # As printed, L0^(4/3) = 0.1^(4/3)·10^Y; read the other way, (0.1·10^Y)^(4/3)
    # = 0.1^(4/3)·10^(4Y/3). So other / printed = 10^(Y/3) = (printed / 0.1^(4/3))^(1/3),
    # above 1 exactly where the printed L0 exceeds 0.1 m.
    m = AFTER_THE_FACT_MODEL
    args = (np.array([shear]), np.array([dtdz]), np.array([strat]))
    printed = hmnsp99_l0_43(*args, BI2023_MODEL.troposphere, BI2023_MODEL.stratosphere)[0]
    other = hmnsp99_l0_43(*args, m.troposphere, m.stratosphere)[0]
    assert other / printed == pytest.approx((printed / 0.1 ** (4.0 / 3.0)) ** (1.0 / 3.0), rel=1e-9)


# --- the bottom of the column: new maths (ticket #111) ---------------------------------------


COL_LAT = axis(33.0, 7, -0.25)  # 33.00 … 31.50, holds Ali's listed 32.25
COL_LON = axis(79.25, 7, 0.25)  # 79.25 … 80.75, holds 80.00


def _isothermal_still(tmp_path, orography_m=0.0):
    """An isothermal (250 K), windless column: M = A·P·γ/T² and L₀^(4/3) = 0.1^(4/3)·10^a₁
    below the tropopause, so each slab's Cₙ² is known by hand."""
    fields = {
        "t": lambda t, p, la, lo: 250.0 + 0.0 * (t + p + la + lo),
        "u": lambda t, p, la, lo: 0.0 * (t + p + la + lo),
        "v": lambda t, p, la, lo: 0.0 * (t + p + la + lo),
    }
    times = hourly("2023-01-01T00:00", 3)
    pl = write_pl_store(tmp_path / "pl.zarr", times=times, lat=COL_LAT, lon=COL_LON, fields=fields)
    st_ = write_static_store(tmp_path / "static.zarr", lat=COL_LAT, lon=COL_LON,
                             orography_m=orography_m)  # fmt: skip
    return read_site([pl], lat=32.25, lon=80.0, rule=Nearest(), start="2023-01-01T00:00",
                     end="2023-01-01T03:00", static_store=st_,
                     expected=_HourGrid(utc_hours=(0, 1, 2)))  # fmt: skip


def _hand_cn2(p_lo: float, p_hi: float) -> float:
    p_mid = np.sqrt(p_lo * p_hi)
    m = 79e-6 * p_mid / 250.0**2 * 9.8e-3
    return 2.8 * m**2 * 0.1 ** (4.0 / 3.0) * 10.0**0.362


def test_bottom_b_adds_the_partial_slab_under_the_first_level_above_the_site(tmp_path):
    cols = _isothermal_still(tmp_path)
    z850, z825 = std_atmosphere_height(np.array([850.0, 825.0]))
    h = z850 + 0.4 * (z825 - z850)  # a site 40% of the way up the 850–825 hPa slab
    b = column_j(cols, "B", h).J
    c = column_j(cols, "C", h).J
    want = _hand_cn2(850.0, 825.0) * (z825 - h)
    assert b - c == pytest.approx(np.full(3, want), rel=1e-5)


def test_bottom_b_is_the_hand_integral_above_the_site(tmp_path):
    # Isothermal: the WMO tropopause is the first level at or above 500 hPa, so slabs
    # from 500 hPa up take the stratosphere's a₁ = 0.757, those below the troposphere's 0.362.
    cols = _isothermal_still(tmp_path)
    p = cols.p_hpa
    z = std_atmosphere_height(p)
    h = z[list(p).index(850.0)] + 100.0
    want = 0.0
    for i in range(len(p) - 1):
        a1 = 0.757 if p[i] <= 500.0 else 0.362
        cn2 = _hand_cn2(p[i], p[i + 1]) * 10.0 ** (a1 - 0.362)
        want += cn2 * max(0.0, z[i + 1] - max(h, z[i]))
    assert pytest.approx(np.full(3, want), rel=1e-5) == column_j(cols, "B", h).J


def test_bottoms_b_and_c_agree_for_a_site_exactly_on_a_level(tmp_path):
    cols = _isothermal_still(tmp_path)
    z700 = float(np.asarray(cols.z_m)[0, list(cols.p_hpa).index(700.0)])
    assert pytest.approx(column_j(cols, "C", z700).J, rel=1e-12) == column_j(cols, "B", z700).J


def test_the_unmasked_bottom_adds_the_slabs_under_the_model_ground(tmp_path):
    cols = _isothermal_still(tmp_path, orography_m=1000.0)  # 1000–900 hPa underground
    main, a = column_j(cols, "main", 4000.0), column_j(cols, "A", 4000.0)
    z = std_atmosphere_height(cols.p_hpa)
    under = [i for i in range(len(z) - 1) if z[i] <= 1000.0]  # slabs from a masked level
    want = sum(_hand_cn2(cols.p_hpa[i], cols.p_hpa[i + 1]) * (z[i + 1] - z[i]) for i in under)
    assert pytest.approx(np.full(3, want), rel=1e-5) == a.J - main.J
    assert main.masked_levels == 3 * len(under) and a.masked_levels == 0


def test_a_site_below_the_model_ground_gives_bottom_b_and_c_the_main_column(tmp_path):
    cols = _isothermal_still(tmp_path, orography_m=1000.0)
    main = column_j(cols, "main", 15.0)
    for bottom in ("B", "C"):
        r = column_j(cols, bottom, 15.0)
        assert pytest.approx(main.J, rel=1e-12) == r.J
        assert r.masked_levels == main.masked_levels


@settings(
    max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(h=st.floats(0.0, 15000.0), rise=st.floats(0.0, 5000.0))
def test_j_above_the_site_never_increases_as_the_site_rises(tmp_path_factory, h, rise):
    cols = _std_columns(tmp_path_factory)
    for bottom in ("B", "C"):
        lo, hi = column_j(cols, bottom, h).J, column_j(cols, bottom, h + rise).J
        assert np.all(hi <= lo * (1 + 1e-12))
    b, c, m = (column_j(cols, x, h).J for x in ("B", "C", "main"))
    assert np.all(c <= b * (1 + 1e-12)) and np.all(b <= m * (1 + 1e-12))


_STD: dict = {}


def _std_columns(tmp_path_factory):
    """The standard atmosphere with the idealised jet, model ground at 300 m."""
    if "cols" not in _STD:
        root = tmp_path_factory.mktemp("std")
        times = hourly("2023-01-01T00:00", 4)
        pl = write_pl_store(root / "pl.zarr", times=times, lat=COL_LAT, lon=COL_LON)
        st_ = write_static_store(root / "static.zarr", lat=COL_LAT, lon=COL_LON, orography_m=300.0)
        _STD["cols"] = read_site([pl], lat=32.25, lon=80.0, rule=Nearest(),
                                 start="2023-01-01T00:00", end="2023-01-01T04:00",
                                 static_store=st_,
                                 expected=_HourGrid(utc_hours=(0, 1, 2, 3)))  # fmt: skip
    return _STD["cols"]


# --- the results on synthetic stores -------------------------------------------------------------


HOURS8 = _HourGrid(day_step=8)  # days 1, 9, 17, 25 of each month, all 24 UTC hours


def _test_sites():
    by = {s.site: s for s in SITES}
    common = dict(lat=32.25, lon=80.0, printed_lat=32.31, printed_lon=80.06, region="testbox",
                  static_region="testbox", hours=HOURS8)  # fmt: skip
    ali = dataclasses.replace(by["ali"], first_month="2023-01", last_month="2023-02", **common)
    haikou = dataclasses.replace(by["haikou"], first_month="2023-02", last_month="2023-02",
                                 alt_first_month="2023-01", alt_last_month="2023-02",
                                 **common)  # fmt: skip
    return (ali, haikou)


@pytest.fixture(scope="module")
def box(tmp_path_factory):
    root = tmp_path_factory.mktemp("bi")
    for month, n_days in (("2023-01", 31), ("2023-02", 28)):
        a = np.datetime64(f"{month}-01T00:00", "s")
        times = HOURS8.times(int(a.astype(np.int64)), int(a.astype(np.int64)) + n_days * 86400)
        write_pl_store(root / "era5" / "pl" / "testbox" / f"{month}.zarr",
                       times=times.astype("datetime64[s]"), lat=COL_LAT, lon=COL_LON)  # fmt: skip
    write_static_store(root / "era5" / "static" / "testbox" / "2023-01-01.zarr", lat=COL_LAT,
                       lon=COL_LON, orography_m=300.0)  # fmt: skip
    results = paper_results(_test_sites(), data_root=root)
    return {(r.site, r.variant): r for r in results}


def test_every_variant_at_every_site_and_the_sensitivities_give_one_result(box):
    want = {(s, v.name) for s in ("ali", "haikou") for v in VARIANT_GRID}
    want |= {("ali", NEAREST_CELL), ("haikou", NEAREST_CELL), ("haikou", HAIKOU_PERIOD)}
    want |= {(s, after_the_fact_name(b)) for s in ("ali", "haikou") for b in BOTTOMS}
    assert set(box) == want
    gating = [k for k, r in box.items() if r.status == "gating"]
    assert sorted(s for s, _ in gating) == ["ali", "haikou"]  # one per site …
    assert len({v for _, v in gating}) == 1  # … from one variant
    for (site, _), r in box.items():
        assert r.tolerance == {"abs": 0.05, "on": ["median", "q1", "q3"]}
        assert r.target == {s.site: s.target for s in SITES}[site]
        assert {"median", "q1", "q3", "hours", "masked_levels", "troposphere_slabs",
                "stratosphere_slabs", "unstable_slabs", "tropopause_not_found",
                "level_nonfinite", "hours_dropped_nonfinite"} <= set(r.statistics)  # fmt: skip


def test_results_use_bis_constants_and_record_the_variant(box):
    r = box[("ali", VARIANT_GRID[0].name)]
    model, seeing = r.settings["model"], r.settings["seeing"]
    assert (model["kind"], model["m_form"], model["a"], model["gamma"]) == (
        "tatarskii", "dtdz", 79e-6, 9.8e-3)  # fmt: skip
    assert (model["troposphere"]["a3"], model["stratosphere"]["a3"]) == (-192.347, -57.784)
    assert (seeing["form"], seeing["coeff"], seeing["wavelength"]) == ("bi", 5.25, 550e-9)
    assert r.settings["variant"]["bottom"] == "main"
    assert r.settings["hour_set"] == "all"
    assert r.settings["site_altitude_m"] == 5100.0
    assert r.settings["rule"] == {"rule": "nearest"}


def test_each_site_kind_takes_its_own_hour_set(box):
    # Two months × 4 kept days × 24 h at Ali; February's 4 days at Haikou.
    assert box[("ali", VARIANT_GRID[0].name)].statistics["hours"] == 8 * 24
    assert box[("haikou", VARIANT_GRID[0].name)].statistics["hours"] == 4 * 24

    # Local mean solar time at 80° E is UTC + 5 h 20 min: 19–23 h keeps 14–17 UTC (4 h a
    # day), 04–07 h keeps 23, 00 and 01 UTC (3 h a day).
    def hours(site, **axes):
        return box[(site, dataclasses.replace(VARIANT_GRID[0], **axes).name)].statistics["hours"]

    assert hours("haikou", balloon_hours="lmst_19_23") == 4 * 4
    assert hours("haikou", balloon_hours="lmst_04_07") == 4 * 3
    assert 0 < hours("haikou", balloon_hours="night") < 4 * 24
    assert 0 < hours("ali", dimm_hours="night") < 8 * 24
    # A DIMM site ignores the balloon axis, and a balloon site the DIMM axis.
    for v in VARIANT_GRID:
        base = dataclasses.replace(v, balloon_hours="all").name
        assert box[("ali", v.name)].statistics == box[("ali", base)].statistics
        base = dataclasses.replace(v, dimm_hours="all").name
        assert box[("haikou", v.name)].statistics == box[("haikou", base)].statistics


def test_the_bottoms_order_as_they_should(box):
    def med(site, bottom):
        return box[(site, dataclasses.replace(VARIANT_GRID[0], bottom=bottom).name)].statistics

    # Ali at 5100 m, far above the 300 m model ground: C ≤ B < main ≤ A (nothing underground).
    assert med("ali", "C")["median"] <= med("ali", "B")["median"] < med("ali", "main")["median"]
    assert med("ali", "A")["median"] >= med("ali", "main")["median"]
    # Haikou at 15 m, below the model ground: B and C fall back to the main column.
    for b in ("B", "C"):
        assert med("haikou", b) == med("haikou", "main")


def test_the_after_the_fact_reading_is_informational_labelled_and_larger(box):
    for site in ("ali", "haikou"):
        for bottom in BOTTOMS:
            r = box[(site, after_the_fact_name(bottom))]
            assert r.status == "informational"
            assert "added after the fact" in r.note and "never gating" in r.note
            assert r.settings["model"] == dataclasses.asdict(AFTER_THE_FACT_MODEL)
            assert r.settings["hour_set"] == "all"
            assert r.settings["variant"]["bottom"] == bottom
            printed = box[(site, dataclasses.replace(VARIANT_GRID[0], bottom=bottom).name)]
            assert r.statistics["hours"] == printed.statistics["hours"]
            # Y > 0 in the synthetic troposphere, so 10^(Y/3) > 1 raises every slab's Cₙ².
            for k in ("median", "q1", "q3"):
                assert r.statistics[k] > printed.statistics[k]
    # Adding it changes neither the gating variant nor its status.
    gating = {r.variant for r in box.values() if r.status == "gating"}
    assert gating == {VARIANT_GRID[0].name}


def test_the_haikou_period_sensitivity_spans_march_and_april_analogues(box):
    r = box[("haikou", HAIKOU_PERIOD)]
    assert r.statistics["hours"] == 8 * 24
    assert r.status == "informational"
    assert (r.settings["start"], r.settings["end"]) == (
        "2023-01-01T00:00:00Z",
        "2023-03-01T00:00:00Z",
    )


def test_the_nearest_cell_sensitivity_reads_the_printed_coordinates(box):
    r = box[("ali", NEAREST_CELL)]
    assert r.settings["site"] == {"lat": 32.31, "lon": 80.06}
    assert r.statistics["median"] == box[("ali", VARIANT_GRID[0].name)].statistics["median"]


def test_the_nearest_cell_sensitivity_moves_with_printed_coordinates_in_another_cell(tmp_path):
    # The synthetic wind grows with longitude, so the cell east of the listed point
    # (printed 80.20E snaps to 80.25E) has other seeing.
    root = tmp_path
    a = np.datetime64("2023-02-01T00:00", "s")
    times = HOURS8.times(int(a.astype(np.int64)), int(a.astype(np.int64)) + 28 * 86400)
    write_pl_store(root / "era5" / "pl" / "testbox" / "2023-02.zarr",
                   times=times.astype("datetime64[s]"), lat=COL_LAT, lon=COL_LON)  # fmt: skip
    write_static_store(root / "era5" / "static" / "testbox" / "2023-01-01.zarr", lat=COL_LAT,
                       lon=COL_LON, orography_m=300.0)  # fmt: skip
    site = dataclasses.replace(_test_sites()[0], first_month="2023-02", printed_lon=80.20)
    res = {r.variant: r for r in paper_results([site], data_root=root)}
    near, listed = res[NEAREST_CELL], res[VARIANT_GRID[0].name]
    assert near.settings["site"] == {"lat": 32.31, "lon": 80.2}
    assert near.statistics["median"] != listed.statistics["median"]


# --- the gating variant and each site's best -------------------------------------------------


@pytest.mark.parametrize(
    ("counts", "want"),
    [([3, 5, 5, 1], 1), ([0, 0, 0], 0), ([2, 1, 7], 2)],
)
def test_the_gating_variant_matches_the_most_sites_ties_by_the_order(counts, want):
    assert gating_variant_index(counts) == want


def test_a_sites_best_variant_has_the_smallest_worst_deviation_ties_by_the_order():
    target = {"median": 1.0, "q1": 0.9, "q3": 1.1}
    stats = [
        {"median": 1.04, "q1": 0.90, "q3": 1.20},  # worst 0.10
        {"median": 1.03, "q1": 0.93, "q3": 1.13},  # worst 0.03
        {"median": 0.97, "q1": 0.87, "q3": 1.07},  # worst 0.03, later
    ]
    assert best_variant_index(stats, target) == 1


# --- the golden file ------------------------------------------------------------------------------


GOLDEN = Path(__file__).parent / "golden" / "bi2023.json"


@pytest.mark.data
def test_the_golden_file_recomputes_from_the_nas_stores():
    paper, recorded = load_golden(GOLDEN)
    assert paper == "bi2023"
    # The grid, the nearest-cell sensitivity at each site, Haikou's period, and the reading
    # added after the fact at each site for each bottom (D99a).
    assert len(recorded) == (len(VARIANT_GRID) + 1 + len(BOTTOMS)) * len(SITES) + 1
    gating = [r for r in recorded if r.status == "gating"]
    assert sorted(r.site for r in gating) == sorted(s.site for s in SITES)
    assert len({r.variant for r in gating}) == 1
    assert check_golden(GOLDEN, paper_results()) == []
