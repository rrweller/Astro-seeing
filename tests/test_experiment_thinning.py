"""Thinning hourly J(h) and C(h) to 3-hourly and filling back (ticket #133, D59 item 3)."""

from __future__ import annotations

import numpy as np
import pytest

from astroseeing.experiments.thinning import CloudSeries, JSeries, thin


def hours(start: str, n: int) -> np.ndarray:
    return np.datetime64(start, "s") + np.arange(n) * np.timedelta64(3600, "s")


def test_linear_fill_reproduces_a_series_linear_in_time_exactly():
    t = hours("2023-06-15T00:00", 10)  # 00..09 UTC, kept 00, 03, 06, 09
    j = 1e-13 + 2e-15 * np.arange(10)
    out = thin(JSeries(t, j), offset=0, fill="linear")
    np.testing.assert_array_equal(out.series.times, t)
    np.testing.assert_allclose(out.series.values, j, rtol=0, atol=1e-28)
    assert out.counts == {
        "kept": 4,
        "interpolated": 6,
        "nearest_between": 0,
        "nearest_before_first": 0,
        "nearest_after_last": 0,
        "no_kept_sample": 0,
        "nan_from_kept": 0,
    }


# Hand-worked: Chile's window 23..11 UTC (13 hours), values 23→0, 0→1, ..., 11→12.
CHILE = hours("2023-06-14T23:00", 13)
V = np.arange(13, dtype=float)  # value = index; UTC hour = (23 + i) % 24


@pytest.mark.parametrize(
    ("offset", "linear", "nearest", "before", "after"),
    [
        # offset 0 keeps 00 03 06 09 (indices 1 4 7 10): 23 UTC before, 10 and 11 after.
        (
            0,
            [1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 10, 10],
            [1, 1, 1, 4, 4, 4, 7, 7, 7, 10, 10, 10, 10],
            1,
            2,
        ),
        # offset 1 keeps 01 04 07 10 (indices 2 5 8 11): 23 and 00 before, 11 after.
        (
            1,
            [2, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 11],
            [2, 2, 2, 2, 5, 5, 5, 8, 8, 8, 11, 11, 11],
            2,
            1,
        ),
        # offset 2 keeps 23 02 05 08 11 (indices 0 3 6 9 12): nothing outside.
        (
            2,
            list(range(13)),
            [0, 0, 3, 3, 3, 6, 6, 6, 9, 9, 9, 12, 12],
            0,
            0,
        ),
    ],
)
def test_each_offset_by_hand(offset, linear, nearest, before, after):
    lin = thin(CloudSeries(CHILE, V / 20), offset=offset, fill="linear")
    near = thin(CloudSeries(CHILE, V / 20), offset=offset, fill="nearest")
    np.testing.assert_allclose(lin.series.values, np.array(linear) / 20, atol=1e-15)
    np.testing.assert_array_equal(near.series.values, np.array(nearest) / 20)
    for out in (lin, near):
        assert out.counts["nearest_before_first"] == before
        assert out.counts["nearest_after_last"] == after
        assert sum(out.counts.values()) == 13
    assert near.counts["interpolated"] == 0
    assert lin.counts["nearest_between"] == 0


def test_hours_past_the_last_kept_sample_take_it_and_are_counted():
    out = thin(JSeries(CHILE, V * 1e-14), offset=0)
    assert out.series.values[-1] == out.series.values[-2] == out.series.values[-3] == 10e-14
    assert out.counts["nearest_after_last"] == 2


def test_the_fill_never_crosses_a_gap_between_windows():
    t = np.concatenate([hours("2023-06-14T23:00", 13), hours("2023-06-15T23:00", 13)])
    v = np.concatenate([np.zeros(13), np.ones(13)])
    out = thin(CloudSeries(t, v), offset=0)
    np.testing.assert_array_equal(out.series.values, v)
    assert out.counts["nearest_after_last"] == 4  # 10 and 11 UTC in each window


def test_a_window_with_no_kept_sample_stays_nan_and_is_counted():
    t = hours("2023-06-15T01:00", 2)  # 01, 02: nothing kept at offset 0
    out = thin(CloudSeries(t, [0.1, 0.2]), offset=0)
    assert np.isnan(out.series.values).all()
    assert out.counts["no_kept_sample"] == 2


def test_a_missing_kept_sample_is_never_bridged():
    v = np.arange(10, dtype=float)
    v[3] = np.nan
    out = thin(CloudSeries(hours("2023-06-15T00:00", 10), v), offset=0)
    assert np.isnan(out.series.values[1:6]).all()  # 01 02 (03) 04 05
    assert np.isfinite(out.series.values[[0, 6, 7, 8, 9]]).all()
    assert out.counts["nan_from_kept"] == 4  # 01 02 04 05 were not filled
    assert out.counts["interpolated"] == 2  # 07 08


def test_height_axes_are_filled_hour_by_hour():
    t = hours("2023-06-15T00:00", 4)
    j = np.array([[4.0, 2.0], [0, 0], [0, 0], [1.0, 2.0]]) * 1e-14
    out = thin(JSeries(t, j), offset=0)
    np.testing.assert_allclose(out.series.values[1], [3e-14, 2e-14])
    np.testing.assert_allclose(out.series.values[2], [2e-14, 2e-14])


@pytest.mark.parametrize("not_j_or_c", [np.ones(4), [0.8, 0.9], object()])
def test_anything_but_j_or_c_is_refused_by_type(not_j_or_c):
    with pytest.raises(TypeError, match="never interpolated"):
        thin(not_j_or_c, offset=0)


def test_no_public_function_takes_seeing():
    """The module's public surface: thin() and the two series types, nothing that takes
    seeing (AGENTS.md: interpolate J, then convert)."""
    import inspect

    import astroseeing.experiments.thinning as mod

    public = {
        n
        for n, o in vars(mod).items()
        if inspect.isfunction(o) and o.__module__ == mod.__name__ and not n.startswith("_")
    }
    assert public == {"thin"}
    hints = inspect.signature(thin).parameters["series"].annotation
    assert "seeing" not in str(hints).lower()


def test_negative_j_is_refused():
    with pytest.raises(ValueError, match="negative"):
        JSeries(hours("2023-06-15T00:00", 1), [-1.0])


def test_each_hour_says_how_it_was_filled():
    # Chile's window 23..11 UTC, offset 0 keeps 00 03 06 09 (D124): 23 UTC is before the
    # first kept sample, 10 and 11 UTC after the last; the per-hour kinds add up to the
    # counts.
    out = thin(JSeries(CHILE, V), offset=0, fill="linear")
    assert out.kinds.tolist() == [
        "nearest_before_first",
        "kept", "interpolated", "interpolated",
        "kept", "interpolated", "interpolated",
        "kept", "interpolated", "interpolated",
        "kept",
        "nearest_after_last", "nearest_after_last",
    ]  # fmt: skip
    kinds, n = np.unique(out.kinds, return_counts=True)
    assert {k: v for k, v in out.counts.items() if v} == dict(
        zip(kinds.tolist(), n.tolist(), strict=True)
    )


def test_hours_left_nan_say_why():
    t = hours("2023-06-15T00:00", 4)  # kept 00 (NaN) and 03: 01 and 02 can't be filled
    j = np.array([np.nan, 1.0, 2.0, 3.0])
    out = thin(JSeries(t, j), offset=0, fill="linear")
    assert out.kinds.tolist() == ["kept", "nan_from_kept", "nan_from_kept", "kept"]
    lone = thin(JSeries(hours("2023-06-15T01:00", 2), [1.0, 2.0]), offset=0)
    assert lone.kinds.tolist() == ["no_kept_sample", "no_kept_sample"]
