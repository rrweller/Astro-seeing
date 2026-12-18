"""Osborn & Sarazin 2018 at Paranal: the agreed emulation (ticket #112, roadmap K9d, D100).

The new maths (the 250 m grid integral and the moved-up ground layer) is tested on
synthetic columns with answers worked by hand, and by properties on synthetic stores
written by the real ingest writer (``tests/repro_stores.py``). The golden test
recomputes every result from the NAS stores.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astroseeing.physics.profile import OS2018_MODEL, compute_profile
from astroseeing.repro import Bilinear, check_golden, load_golden, read_site
from astroseeing.repro import HourGrid as _HourGrid
from astroseeing.repro.osborn_sarazin import (
    DIAGNOSTIC,
    NIGHT_LISTS,
    PARANAL,
    TARGETS,
    TOLERANCE,
    VARIANT_GRID,
    grid_j,
    native_j,
    paper_results,
)

from repro_stores import axis, hourly, write_pl_store, write_static_store


def _slabs(edges, cn2):
    """One column (shape (1, nslab)) of piecewise-constant Cₙ² between ``edges``."""
    e = np.asarray(edges, dtype=np.float64)
    c = np.asarray(cn2, dtype=np.float64)
    return c[None, :], e[None, :-1], e[None, 1:], np.ones((1, c.size), bool)


# --- the 250 m grid and the moved-up layer: known answers --------------------------------------


def test_a_constant_column_counts_the_grid_points_under_the_top_level():
    # Cₙ² = c from 0 to 20 000 m. Grid points 2635 + h, h = 0 … 25 000 m: those up to
    # 20 000 m are h = 0 … 17 250 (70 points), 31 lie above the top level. The ground
    # layer holds h = 0, 250, 500, 750 (4 × 250 m) plus the moved-up layer from
    # z_g = 926 m: 926, 1176, 1426, 1676 m, all inside the column (4 × 250 m more).
    c = 1e-17
    cn2, zb, zt, ok = _slabs([0.0, 5000.0, 12000.0, 20000.0], [c, c, c])
    r = grid_j(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([926.0]))
    assert r.free_atmosphere == pytest.approx([66 * 250.0 * c], rel=1e-12)
    assert r.ground_layer == pytest.approx([8 * 250.0 * c], rel=1e-12)
    assert r.total == pytest.approx([74 * 250.0 * c], rel=1e-12)
    assert r.bins_above_top.tolist() == [31]
    assert r.relocated_bins_below_column.tolist() == [0]


def test_the_profile_is_linear_between_slab_midpoints_and_the_moved_up_layer_is_added():
    # Two slabs: [2000, 3000) m at Cₙ² = 1 and [3000, 4000) m at 3 (×1e-17), midpoints at
    # 2500 and 3500 m. Observatory points 2635 … 3385 m: 1.27, 1.77, 2.27, 2.77 (linear);
    # 3635 and 3885 m: 3 (held to the top level); 4135 m and up: 0. Moved-up points from
    # z_g = 1900 m: 1900 (under the column: 0), 2150 and 2400 (held: 1), 2650 (1.3).
    u = 1e-17
    cn2, zb, zt, ok = _slabs([2000.0, 3000.0, 4000.0], [1 * u, 3 * u])
    r = grid_j(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([1900.0]))
    assert r.free_atmosphere == pytest.approx([(3 + 3) * 250.0 * u], rel=1e-12)
    assert r.ground_layer == pytest.approx([(1.27 + 1.77 + 2.27 + 2.77 + 3.3) * 250.0 * u])
    assert r.bins_above_top.tolist() == [95]
    assert r.relocated_bins_below_column.tolist() == [1]
    assert r.observatory_bins_below_column.tolist() == [0]
    assert r.top_level_m.tolist() == [4000.0]
    # Held down to z_g instead, the point at 1900 m takes the lowest slab's 1.
    e = grid_j(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([1900.0]), extend_to_ground=True)
    assert e.ground_layer - r.ground_layer == pytest.approx([1 * 250.0 * u])
    assert e.free_atmosphere == pytest.approx(r.free_atmosphere, rel=1e-15)


def test_an_invalid_slab_inside_the_column_counts_and_stands_at_zero():
    # Slabs [2000, 3000), [3000, 4000), [4000, 5000) at 2, (invalid), 2: midpoints 2500,
    # 3500 (0), 4500. The point at 3635 m reads 2·(135/1000) = 0.27.
    u = 1e-17
    cn2, zb, zt, ok = _slabs([2000.0, 3000.0, 4000.0, 5000.0], [2 * u, np.nan, 2 * u])
    r = grid_j(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([926.0]))
    assert r.interior_invalid_slabs.tolist() == [1]
    # FA points 3635, 3885, 4135, 4385, 4635, 4885: 0.27, 0.77, 1.27, 1.77, 2, 2.
    assert r.free_atmosphere == pytest.approx([(0.27 + 0.77 + 1.27 + 1.77 + 2 + 2) * 250.0 * u])
    # Everything of the moved-up layer (926–1676 m) is under the column.
    assert r.relocated_bins_below_column.tolist() == [4]


def test_the_moved_up_layer_of_a_constant_column_keeps_its_j_exactly():
    c = 2e-17
    cn2, zb, zt, ok = _slabs([0.0, 5000.0, 20000.0], [c, c])
    r = grid_j(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([1449.7]))
    n = native_j(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([1449.7]))
    assert r.relocated == pytest.approx([1000.0 * c], rel=1e-12)
    assert n.relocated == pytest.approx([1000.0 * c], rel=1e-12)
    # Native: the column above 2635 m, split at 3635 m.
    assert n.free_atmosphere == pytest.approx([(20000.0 - 3635.0) * c], rel=1e-12)
    assert n.ground_layer == pytest.approx([2000.0 * c], rel=1e-12)


def test_the_gap_under_the_column_and_the_overlap_with_the_observatory_are_measured():
    # Column from 2000 m; z_g = 1900 m: 100 m of the moved-up layer has no data, and its
    # top (2900 m) reaches 265 m above the observatory, counted twice. Both integrals.
    u = 1e-17
    cn2, zb, zt, ok = _slabs([2000.0, 3000.0, 4000.0], [1 * u, 3 * u])
    for f in (grid_j, native_j):
        r = f(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([1900.0]))
        assert r.relocated_gap_m.tolist() == [100.0]
        assert r.relocated_overlap_m.tolist() == [265.0]
        two = (np.repeat(x, 2, axis=0) for x in (cn2, zb, zt, ok))
        r = f(*two, site_m=2635.0, z_g=np.array([2100.0, 900.0]))
        assert r.relocated_gap_m.tolist() == [0.0, 1000.0]
        assert r.relocated_overlap_m.tolist() == [465.0, 0.0]


def test_an_hour_with_no_valid_slab_gets_nan_never_zero():
    u = 1e-17
    cn2, zb, zt, _ = _slabs([2000.0, 3000.0, 4000.0], [1 * u, 3 * u])
    cn2, zb, zt = (np.repeat(x, 2, axis=0) for x in (cn2, zb, zt))
    ok = np.array([[True, True], [False, False]])
    for f in (grid_j, native_j):
        r = f(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([1900.0, 1900.0]))
        for part in ("free_atmosphere", "ground_layer", "relocated", "top_level_m",
                     "relocated_gap_m"):  # fmt: skip
            got = getattr(r, part)
            assert np.isfinite(got[0]) and np.isnan(got[1]), (f.__name__, part)
    g = grid_j(cn2, zb, zt, ok, site_m=2635.0, z_g=np.array([1900.0, 1900.0]))
    assert (g.bins_above_top[1], g.observatory_bins_below_column[1]) == (101, 101)
    assert g.relocated_bins_below_column[1] == 4


# --- properties ---------------------------------------------------------------------------------


def _variation_bound(edges, cn2):
    """|grid − native| bound for any part: 250 m × the total variation of the point
    profile (left sums) plus Σ |jump| × the thicker neighbouring slab / 2 (linear between
    midpoints vs constant per slab)."""
    c = np.concatenate([[0.0], cn2, [0.0]])
    t = np.diff(edges)
    tv = np.abs(np.diff(c)).sum()
    lin = sum(abs(cn2[i + 1] - cn2[i]) * max(t[i], t[i + 1]) / 2 for i in range(len(cn2) - 1))
    return 250.0 * tv + lin


@settings(max_examples=200, deadline=None)
@given(
    bottom=st.floats(0.0, 2000.0),
    thick=st.lists(st.floats(100.0, 3000.0), min_size=2, max_size=25),
    vals=st.lists(st.floats(0.0, 1e-16), min_size=25, max_size=25),
    zg_off=st.floats(-300.0, 1500.0),
)
def test_the_grid_integral_equals_the_native_integral_within_the_discretisation_error(
    bottom, thick, vals, zg_off
):
    edges = bottom + np.concatenate([[0.0], np.cumsum(thick)])
    edges = edges[edges <= 27000.0]  # keep the column under the grid's top (27 635 m)
    if edges.size < 3:
        return
    c = np.asarray(vals[: edges.size - 1])
    cn2, zb, zt, ok = _slabs(edges, c)
    zg = np.array([bottom + zg_off])
    g = grid_j(cn2, zb, zt, ok, site_m=2635.0, z_g=zg)
    n = native_j(cn2, zb, zt, ok, site_m=2635.0, z_g=zg)
    bound = _variation_bound(edges, c) + 1e-30
    for part in ("free_atmosphere", "ground_layer", "relocated"):
        assert abs(getattr(g, part)[0] - getattr(n, part)[0]) <= bound, part
    # Free atmosphere plus ground layer is the total, in J.
    assert g.total[0] == pytest.approx(g.free_atmosphere[0] + g.ground_layer[0], rel=1e-15)
    assert g.ground_layer[0] >= g.relocated[0] >= 0.0


# --- the night lists and the grid, fixed before the first real-data run ------------------------


def test_the_night_lists_are_appendix_b_table_1_and_their_union():
    b, t1, union = (NIGHT_LISTS[k] for k in ("appendix_b", "table_1", "union"))
    assert (len(b), len(t1), len(union)) == (79, 87, 90)
    assert len(set(b) & set(t1)) == 76
    # In Appendix B, not Table 1 (the research note's item 5).
    assert sorted(set(b) - set(t1)) == ["2017-05-04", "2017-06-07", "2017-07-02"]
    assert sorted(set(t1) - set(b)) == [
        "2017-11-20", "2017-12-03", "2017-12-04", "2017-12-06", "2018-01-16", "2018-01-17",
        "2018-01-20", "2018-01-21", "2018-01-22", "2018-01-23", "2018-01-24",
    ]  # fmt: skip
    assert (b[0], b[-1], t1[0], t1[-1]) == ("2016-04-26", "2018-01-19", "2016-04-26", "2018-01-24")
    for nights in (b, t1, union):
        assert list(nights) == sorted(set(nights))


def test_the_grid_is_the_main_run_seven_sensitivities_and_the_cross_check():
    names = [v.name for v in VARIANT_GRID]
    assert names == [
        "main",
        "sensitivity:z_g_926m",
        "sensitivity:table_1_nights",
        "sensitivity:union_nights",
        "sensitivity:sun_below_-12",
        "sensitivity:nearest_cell",
        "sensitivity:unstable_abs",
        "sensitivity:no_underground_mask",
        "sensitivity:moved_up_layer_held_to_z_g",
        "cross_check:native_layers",
    ]
    main = VARIANT_GRID[0]
    assert (main.nights, main.sun_below_deg, main.rule, main.mask, main.unstable, main.z_g_m,
            main.integral, main.extend_to_ground) == (
        "appendix_b", -18.0, "bilinear", True, "zero", None, "grid_250m", False)  # fmt: skip
    # Each other variant differs from the main run in exactly one setting.
    for v in VARIANT_GRID[1:]:
        a, b = dataclasses.asdict(v), dataclasses.asdict(main)
        assert sum(a[k] != b[k] for k in a if k != "name") == 1, v.name
    assert TARGETS == {
        "total": {"q1": 0.52, "median": 0.62, "q3": 0.81},
        "free_atmosphere": {"q1": 0.31, "median": 0.41, "q3": 0.55},
        "ground_layer": {"q1": 0.33, "median": 0.45, "q3": 0.65},
    }
    assert TOLERANCE == {"abs": 0.1, "on": ["median"]}
    assert (PARANAL.lat, PARANAL.lon, PARANAL.altitude_m) == (-24.63, -70.40, 2635.0)
    assert (PARANAL.region, PARANAL.first_month, PARANAL.last_month) == (
        "paranal", "2016-04", "2018-01")  # fmt: skip


# --- on synthetic stores ------------------------------------------------------------------------

BOX_LAT = axis(-24.0, 7, -0.25)  # −24.00 … −25.50, holds −24.50 and −24.75
BOX_LON = axis(-71.0, 7, 0.25)  # −71.00 … −69.50, holds −70.50 and −70.25


def _orography(la, lo):
    """1000 m at −70.50° and 2000 m at −70.25°: bilinear at −70.40° gives 1400 m, the
    nearest cell (−24.75, −70.50) 1000 m."""
    return 1000.0 + 4000.0 * (lo + 70.5) + 0.0 * la


TEST_NIGHTS = {
    "appendix_b": ("2023-01-10", "2023-01-11"),
    "table_1": ("2023-01-10", "2023-01-11", "2023-01-12"),
    "union": ("2023-01-10", "2023-01-11", "2023-01-12"),
}
TEST_SETUP = dataclasses.replace(PARANAL, region="testbox", static_region="testbox",
                                 first_month="2023-01", last_month="2023-01")  # fmt: skip


def _write_box(root):
    times = hourly("2023-01-01T00:00", 31 * 24)
    write_pl_store(root / "era5" / "pl" / "testbox" / "2023-01.zarr", times=times,
                   lat=BOX_LAT, lon=BOX_LON)  # fmt: skip
    write_static_store(root / "era5" / "static" / "testbox" / "2023-01-01.zarr", lat=BOX_LAT,
                       lon=BOX_LON, orography_m=_orography)  # fmt: skip
    return root


@pytest.fixture(scope="module")
def box(tmp_path_factory):
    root = _write_box(tmp_path_factory.mktemp("os"))
    results = paper_results(TEST_SETUP, TEST_NIGHTS, data_root=root)
    return {r.variant: r for r in results}


def test_every_variant_gives_three_components_and_only_the_main_run_gates(box):
    want = {f"{v.name}/{c}" for v in VARIANT_GRID for c in TARGETS}
    want |= {f"{DIAGNOSTIC}/{c}" for c in TARGETS}
    assert set(box) == want
    assert sorted(k for k, r in box.items() if r.status == "gating") == [
        "main/free_atmosphere", "main/ground_layer", "main/total"]  # fmt: skip
    for key, r in box.items():
        assert r.site == "paranal"
        if key.startswith(DIAGNOSTIC):
            assert r.target is None and r.tolerance is None
            continue
        assert r.target == TARGETS[key.rsplit("/", 1)[1]]
        assert r.tolerance == {"abs": 0.1, "on": ["median"]}
        assert {"median", "q1", "q3", "hours", "masked_levels", "unstable_slabs",
                "level_nonfinite", "hours_dropped_nonfinite", "z_g_m", "bins_above_top_min",
                "bins_above_top_max", "relocated_bins_below_column",
                "observatory_bins_below_column", "interior_invalid_slabs", "top_level_m_min",
                "top_level_m_max", "relocated_j_median", "relocated_gap_m_min",
                "relocated_gap_m_max", "relocated_overlap_m_max",
                "empty_columns"} <= set(r.statistics)  # fmt: skip


def test_results_use_os_constants_and_record_the_variant(box):
    r = box["main/total"]
    m, s = r.settings["model"], r.settings["seeing"]
    assert (m["kind"], m["a"], m["k"], m["unstable"], m["theta_p0_hpa"]) == (
        "osborn_sarazin", 80e-6, 6.0, "zero", 1000.0)  # fmt: skip
    assert (s["coeff"], s["wavelength"], s["form"]) == (0.98, 500e-9, "fwhm")
    assert r.settings["rule"] == {"rule": "bilinear"}
    assert r.settings["variant"]["name"] == "main"
    assert r.settings["nights"] == list(TEST_NIGHTS["appendix_b"])
    assert box["sensitivity:unstable_abs/total"].settings["model"]["unstable"] == "abs"
    assert box["sensitivity:nearest_cell/total"].settings["rule"] == {"rule": "nearest"}


def test_dark_time_picks_the_hours_of_the_listed_nights(box):
    def hours(name):
        return box[f"{name}/total"].statistics["hours"]

    # Two January nights at Paranal: astronomical darkness lasts about 7.5 h a night.
    assert 12 <= hours("main") <= 18
    assert hours("sensitivity:sun_below_-12") > hours("main")
    assert hours("sensitivity:table_1_nights") > hours("main")
    assert hours("sensitivity:union_nights") == hours("sensitivity:table_1_nights")
    for c in TARGETS:
        assert box[f"main/{c}"].statistics["hours"] == hours("main")


def test_the_model_ground_is_the_rules_orography_or_926_m(box):
    def zg(name):
        return box[f"{name}/total"].statistics["z_g_m"]

    assert zg("main") == pytest.approx(1400.0, abs=0.01)
    assert zg("sensitivity:nearest_cell") == pytest.approx(1000.0, abs=0.01)
    assert zg("sensitivity:z_g_926m") == 926.0
    # The mask follows z_g: fewer levels under 926 m than under 1400 m; none unmasked.
    m = {n: box[f"{n}/total"].statistics["masked_levels"]
         for n in ("main", "sensitivity:z_g_926m", "sensitivity:no_underground_mask")}  # fmt: skip
    assert m["sensitivity:z_g_926m"] < m["main"] and m["sensitivity:no_underground_mask"] == 0


def test_the_model_ground_moves_only_the_ground_layer(box):
    fa = box["main/free_atmosphere"].statistics["median"]
    for name in ("sensitivity:z_g_926m", "sensitivity:no_underground_mask",
                 "sensitivity:moved_up_layer_held_to_z_g"):  # fmt: skip
        assert box[f"{name}/free_atmosphere"].statistics["median"] == pytest.approx(fa, rel=1e-12)
    gl = box["main/ground_layer"].statistics
    held = box["sensitivity:moved_up_layer_held_to_z_g/ground_layer"].statistics
    # z_g = 1400 m lies under the lowest valid level (850 hPa, ~1457 m): one moved-up point
    # per hour is under the column, 0 in the main run and the lowest slab's value when held.
    assert gl["relocated_bins_below_column"] == gl["hours"]
    assert held["median"] > gl["median"]


def test_the_diagnostic_k_brings_the_total_median_to_0_62(box):
    main = box["main/total"].statistics["median"]
    d = box[f"{DIAGNOSTIC}/total"].statistics
    assert d["k"] == pytest.approx(6.0 * (0.62 / main) ** (5.0 / 3.0), rel=1e-12)
    assert d["median"] == pytest.approx(0.62, rel=1e-9)
    # Every hour's J scales with k, so every component scales by (k/6)^(3/5).
    f = (d["k"] / 6.0) ** 0.6
    for c in TARGETS:
        assert box[f"{DIAGNOSTIC}/{c}"].statistics["median"] == pytest.approx(
            f * box[f"main/{c}"].statistics["median"], rel=1e-9)  # fmt: skip


def test_on_a_synthetic_store_the_grid_agrees_with_the_native_layers(tmp_path):
    # The standard atmosphere with the idealised jet, read through the real reader and
    # physics: per hour, |grid − native| stays within the discretisation bound and the
    # moved-up layer keeps its J.
    root = _write_box(tmp_path)
    cols = read_site(sorted((root / "era5" / "pl" / "testbox").glob("*.zarr")), lat=-24.63,
                     lon=-70.40, rule=Bilinear(), start="2023-01-10T00:00",
                     end="2023-01-10T06:00",
                     static_store=next((root / "era5" / "static" / "testbox").glob("*.zarr")),
                     expected=_HourGrid())  # fmt: skip
    res = compute_profile(cols.z_m, cols.t_k, cols.u, cols.v, cols.p_hpa, OS2018_MODEL,
                          surface_height_m=cols.orography_m)  # fmt: skip
    s = res.slabs
    zg = np.full(cols.times.size, 900.0)  # under the mask: compare the full moved-up layer
    g = grid_j(res.cn2, s.z_bot, s.z_top, s.valid, site_m=2635.0, z_g=zg + 600.0)
    n = native_j(res.cn2, s.z_bot, s.z_top, s.valid, site_m=2635.0, z_g=zg + 600.0)
    assert np.all(g.relocated > 0) and np.all(g.free_atmosphere > 0)
    for i in range(cols.times.size):
        ok = s.valid[i]
        edges = np.concatenate([s.z_bot[i][ok], s.z_top[i][ok][-1:]])
        bound = _variation_bound(edges, res.cn2[i][ok])
        for part in ("free_atmosphere", "ground_layer", "relocated"):
            assert abs(getattr(g, part)[i] - getattr(n, part)[i]) <= bound, part
        # The grid sum is a fair estimate: within 25 % of the native value here.
        assert g.total[i] == pytest.approx(n.total[i], rel=0.25)


def test_a_variant_outside_the_grid_is_refused():
    with pytest.raises(ValueError, match="nights"):
        dataclasses.replace(VARIANT_GRID[0], nights="appendix_a")
    with pytest.raises(ValueError, match="unstable"):
        dataclasses.replace(VARIANT_GRID[0], unstable="nan")


# --- the golden file ----------------------------------------------------------------------------

GOLDEN = Path(__file__).parent / "golden" / "osborn_sarazin2018.json"


@pytest.mark.data
def test_the_golden_file_recomputes_from_the_nas_stores():
    paper, recorded = load_golden(GOLDEN)
    assert paper == "osborn_sarazin2018"
    assert len(recorded) == (len(VARIANT_GRID) + 1) * 3
    gating = sorted(r.variant for r in recorded if r.status == "gating")
    assert gating == ["main/free_atmosphere", "main/ground_layer", "main/total"]
    assert check_golden(GOLDEN, paper_results()) == []
