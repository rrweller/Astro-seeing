"""K10a's checks of the point time series against gridded stores (ticket #136)."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from astroseeing.experiments.pointchecks import (
    compare_hourly,
    count_total_below_layers,
    grid_point_series,
)

H = 3600
T0 = 1496275200  # 2017-06-01T00:00Z


def test_compare_hourly_gives_the_largest_difference_and_its_hour():
    pt = np.array([T0, T0 + H, T0 + 2 * H, T0 + 3 * H])
    pv = np.array([1.0, 2.0, 3.0, 4.0], np.float32)
    gt = np.array([T0 + H, T0 + 2 * H, T0 + 3 * H])  # the grid holds three of the hours
    gv = np.array([2.0, 3.5, 3.75], np.float32)
    c = compare_hourly(pt, pv, gt, gv)
    assert c.hours == 3
    assert c.max_abs_diff == pytest.approx(0.5)
    assert c.at == "2017-06-01T02:00Z"
    assert c.missing_in_point == 0
    assert c.nan_pairs == 0


def test_missing_point_hours_and_nan_pairs_are_counted_not_hidden():
    pt = np.array([T0, T0 + H, T0 + 2 * H])
    pv = np.array([1.0, np.nan, 3.0])
    gt = np.array([T0, T0 + H, T0 + 2 * H, T0 + 5 * H])  # 05 UTC is not in the point series
    gv = np.array([1.25, 2.0, np.nan, 9.0])
    c = compare_hourly(pt, pv, gt, gv)
    assert c.hours == 3
    assert c.missing_in_point == 1
    assert c.nan_pairs == 2
    assert c.max_abs_diff == pytest.approx(0.25)
    assert c.at == "2017-06-01T00:00Z"


def test_identical_series_differ_by_nothing():
    t = T0 + H * np.arange(720)
    v = np.linspace(0.0, 1.0, 720).astype(np.float32)
    c = compare_hourly(t, v, t, v.copy())
    assert (c.hours, c.max_abs_diff, c.missing_in_point, c.nan_pairs) == (720, 0.0, 0, 0)


def test_all_nan_gives_no_difference():
    c = compare_hourly([T0], [np.nan], [T0], [1.0])
    assert (c.hours, c.max_abs_diff, c.at, c.nan_pairs) == (1, None, None, 1)


def test_grid_point_series_from_a_box_store():
    lat = np.array([-24.25, -24.5, -24.75])  # ERA5 order, north to south
    lon = np.array([-70.75, -70.5, -70.25])
    v = np.arange(2 * 3 * 3, dtype=np.float32).reshape(2, 3, 3)  # (time, lat, lon)
    arrays = {"time": np.array([T0, T0 + H]), "latitude": lat, "longitude": lon, "sp": v}
    t, s = grid_point_series(arrays, "sp", lon=-70.5, lat=-24.75)
    assert t.tolist() == [T0, T0 + H]
    assert s.tolist() == [7.0, 16.0]  # row 2, column 1 of each hour


def test_grid_point_series_from_a_cells_store():
    arrays = {
        "time": np.array([T0, T0 + H]),
        "cell_lon": np.array([-70.5, -70.25, -70.5]),
        "cell_lat": np.array([-24.5, -24.75, -24.75]),
        "tcc": np.array([[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]], np.float32),
    }
    _, s = grid_point_series(arrays, "tcc", lon=-70.5, lat=-24.75)
    assert s.tolist() == pytest.approx([0.3, 0.6])


def test_grid_point_series_refuses_a_point_the_store_lacks():
    arrays = {"time": np.array([T0]), "cell_lon": np.array([-70.5]),
              "cell_lat": np.array([-24.5]), "tcc": np.array([[0.1]])}  # fmt: skip
    with pytest.raises(KeyError, match=r"-70\.25"):
        grid_point_series(arrays, "tcc", lon=-70.25, lat=-24.5)


def test_total_cloud_more_than_001_below_the_largest_layer_is_counted():
    tcc = np.array([0.50, 0.50, 0.48, 0.30, 0.0, np.nan], np.float64)
    lcc = np.array([0.50, 0.20, 0.10, 0.10, 0.0, 0.1])
    mcc = np.array([0.20, 0.505, 0.10, 0.25, 0.0, 0.1])
    hcc = np.array([0.10, 0.10, 0.495, 0.32, np.nan, 0.1])
    c = count_total_below_layers(tcc, lcc, mcc, hcc, margin=0.01)
    # By hand: hour 0 equal; hour 1 0.005 below (not more than 0.01); hour 2 0.015 below; hour 3
    # 0.02 below; hours 4 and 5 have a NaN and are counted apart.
    assert (c.hours, c.below, c.nan_hours) == (6, 2, 2)
    assert c.largest_shortfall == pytest.approx(0.02)
    assert c.first_below == 2


@given(
    st.lists(st.tuples(*[st.floats(0, 1, allow_nan=False, width=32)] * 4), min_size=1, max_size=50)
)
def test_total_at_least_the_largest_layer_is_never_counted(rows):
    lcc, mcc, hcc = (np.array([r[k] for r in rows]) for k in (1, 2, 3))
    tcc = np.array([r[0] for r in rows])
    c = count_total_below_layers(tcc, lcc, mcc, hcc)
    assert 0 <= c.below <= c.hours - c.nan_hours
    lifted = np.maximum(tcc, np.maximum.reduce([lcc, mcc, hcc]))
    assert count_total_below_layers(lifted, lcc, mcc, hcc).below == 0


def test_a_repeated_point_hour_is_refused_not_overwritten():
    with pytest.raises(ValueError, match="2017-06-01T01:00Z"):
        compare_hourly([T0, T0 + H, T0 + H], [1.0, 2.0, 3.0], [T0, T0 + H], [1.0, 2.0])


def test_grid_point_series_refuses_a_box_coordinate_given_twice():
    arrays = {"time": np.array([T0]), "latitude": np.array([-24.75, -24.75]),
              "longitude": np.array([-70.5]), "sp": np.zeros((1, 2, 1))}  # fmt: skip
    with pytest.raises(KeyError, match="2 latitudes"):
        grid_point_series(arrays, "sp", lon=-70.5, lat=-24.75)


finite = st.floats(-1e5, 1e5, allow_nan=False, width=32)


@given(st.lists(finite, min_size=1, max_size=48), st.randoms(use_true_random=False))
def test_the_comparison_ignores_the_grid_order_and_a_series_matches_itself(vals, rnd):
    t = T0 + H * np.arange(len(vals))
    v = np.array(vals, np.float32)
    assert compare_hourly(t, v, t, v).max_abs_diff == 0.0
    shifted = v + np.float32(1.0)
    order = list(range(len(vals)))
    rnd.shuffle(order)
    a = compare_hourly(t, v, t, shifted)
    b = compare_hourly(t, v, t[order], shifted[order])
    assert (a.hours, a.max_abs_diff, a.missing_in_point) == (b.hours, b.max_abs_diff, 0)


@given(st.integers(1, 5), st.integers(1, 5), st.data())
def test_grid_point_series_returns_the_asked_column_of_a_box(nlat, nlon, data):
    lat = -20.0 - 0.25 * np.arange(nlat)
    lon = -71.0 + 0.25 * np.arange(nlon)
    v = np.arange(3 * nlat * nlon, dtype=np.float32).reshape(3, nlat, nlon)
    i = data.draw(st.integers(0, nlat - 1))
    j = data.draw(st.integers(0, nlon - 1))
    arrays = {"time": T0 + H * np.arange(3), "latitude": lat, "longitude": lon, "sp": v}
    _, s = grid_point_series(arrays, "sp", lon=float(lon[j]), lat=float(lat[i]))
    assert s.tolist() == v[:, i, j].tolist()
