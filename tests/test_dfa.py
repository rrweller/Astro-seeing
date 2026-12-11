"""Kerber et al. 2014's detrended fluctuation analysis of the zenith sky temperature
(ticket #138, D122): the paper's own reading, in which white noise has alpha 0 and a
random walk (each step equally likely up or down) alpha 0.5."""

from __future__ import annotations

import numpy as np
import pytest

from astroseeing.experiments.dfa import KERBER_SCALES_S, dfa_alpha, fluctuation


def _series(values, start="2023-06-15T00:00:00"):
    t = np.datetime64(start, "s") + np.arange(len(values)).astype("timedelta64[s]")
    return t, np.asarray(values, float)


def test_white_noise_has_alpha_zero():
    rng = np.random.default_rng(1)
    t, x = _series(rng.normal(0.0, 0.3, 8 * 3600))
    res = dfa_alpha(t, x)
    assert res.alpha == pytest.approx(0.0, abs=0.03)


def test_a_random_walk_has_alpha_one_half():
    rng = np.random.default_rng(2)
    t, x = _series(np.cumsum(rng.normal(0.0, 0.05, 8 * 3600)))
    res = dfa_alpha(t, x)
    assert res.alpha == pytest.approx(0.5, abs=0.05)


def test_a_straight_trend_leaves_nothing_in_any_box():
    # A clear night's slow drift with water vapour: every box's line takes it out.
    t, x = _series(-95.0 + 1e-4 * np.arange(3600))
    f = fluctuation(t, x, 60)
    assert f.boxes == 60
    assert f.value == pytest.approx(0.0, abs=1e-9)


def test_boxes_never_straddle_a_gap():
    # 200 s, a 30 s gap (a scan), 200 s: 60-s boxes fit 3 + 3, never one across the gap.
    t1, _ = _series(np.zeros(200))
    t2 = t1[-1] + np.timedelta64(31, "s") + np.arange(200).astype("timedelta64[s]")
    t = np.concatenate([t1, t2])
    x = np.concatenate([np.zeros(200), np.full(200, 10.0)])
    f = fluctuation(t, x, 60)
    assert f.boxes == 6
    assert f.value == pytest.approx(0.0)


def test_too_little_data_gives_no_alpha():
    rng = np.random.default_rng(3)
    t, x = _series(rng.normal(0, 1, 1000))  # under the boxes the 300 s scale needs
    res = dfa_alpha(t, x)
    assert res.alpha is None
    assert res.boxes[KERBER_SCALES_S[-1]] == 3


def test_every_scale_reads_the_same_runs_those_long_enough_for_the_largest_box():
    # A quiet hour-long run, then 40 short noisy runs of 100 s (gaps of 60 s). The short
    # runs fit 60-s boxes but no 300-s box: counted at no scale, so alpha is the quiet
    # run's alone (white noise: 0), not dragged down by noisy small boxes.
    rng = np.random.default_rng(7)
    t, x = _series(rng.normal(0, 0.1, 3600))
    parts_t, parts_x = [t], [x]
    last = t[-1]
    for _ in range(40):
        tt = last + np.timedelta64(61, "s") + np.arange(100).astype("timedelta64[s]")
        parts_t.append(tt)
        parts_x.append(rng.normal(0, 5.0, 100))
        last = tt[-1]
    res = dfa_alpha(np.concatenate(parts_t), np.concatenate(parts_x))
    assert res.boxes[60] == 60
    assert res.alpha == pytest.approx(0.0, abs=0.05)
