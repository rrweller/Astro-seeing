"""The exponential-random overlap rule (ticket #131, D59 item 6, D69 item 7, D115).

Known answers are worked by hand in each test's comments; the properties are the
ones the ticket lists. Levels run bottom → top, as everywhere in ``physics.cloud``.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra import numpy as hnp

from astroseeing.physics import cloud

EXP = "exp-random"
L_DEFAULT = 2000.0


def total(cc, z, L=L_DEFAULT):
    """Cover of the whole column under exponential-random overlap."""
    return cloud.suffix_cover(
        np.asarray(cc, float), EXP, z_m=np.asarray(z, float), decorrelation_length_m=L
    )[..., 0]


# --- known answers ----------------------------------------------------------------


def test_two_half_levels_at_L_ln2_give_0625():
    # α = exp(−L·ln2 / L) = 1/2.
    # pair = ½·max(½, ½) + ½·(½ + ½ − ¼) = ¼ + 3/8 = 0.625.
    L = 2000.0
    assert total([0.5, 0.5], [0.0, L * math.log(2.0)], L) == pytest.approx(0.625, abs=1e-15)


def test_three_half_levels_at_L_ln2_spacing():
    # Top 0.5: clear = 0.5. Each pair below has α = ½ and pair cover 0.625,
    # so each multiplies clear by (1 − 0.625) / (1 − 0.5) = 0.75:
    # clear = 0.5 · 0.75 · 0.75 = 0.28125 → cover 0.71875.
    L = 1000.0
    d = L * math.log(2.0)
    assert total([0.5, 0.5, 0.5], [0.0, d, 2 * d], L) == pytest.approx(0.71875, abs=1e-15)


def test_clear_level_between_two_cloudy_ones_is_random_whatever_L():
    # Bottom 0.4, a clear level, top 0.6. Top: clear = 0.4.
    # Pair (0.6 above, 0 below): pair = 0.6 for any α, ratio (1 − 0.6)/(1 − 0.6) = 1.
    # Pair (0 above, 0.4 below): pair = 0.4 for any α, ratio (1 − 0.4)/1 = 0.6.
    # clear = 0.4 · 1 · 0.6 = 0.24 → cover 0.76, the random answer.
    for L in (1.0, 2000.0, 1e9):
        assert total([0.4, 0.0, 0.6], [0.0, 500.0, 1000.0], L) == pytest.approx(0.76, abs=1e-15)


def test_column_with_a_fully_cloudy_level():
    # Bottom → top 0.3, 1.0, 0.2 at 0, 1000, 2000 m, L = 2000 m.
    # Top: clear 0.8 (cover 0.2). Pair (0.2 above, 1.0 below): pair = 1 for any α,
    # so clear = 0.8 · (1 − 1)/(1 − 0.2) = 0 (cover 1). Below the overcast level the
    # clear fraction stays 0 (the "upper level overcast" branch): cover 1.
    out = cloud.suffix_cover(
        np.array([0.3, 1.0, 0.2]),
        EXP,
        z_m=np.array([0.0, 1000.0, 2000.0]),
        decorrelation_length_m=2000.0,
    )
    np.testing.assert_allclose(out, [1.0, 1.0, 0.2, 0.0], atol=1e-15)


def test_cloud_cover_above_uses_the_rule_and_its_length():
    # The 0.625 column through the public C(h) call: above the top level only 0.5,
    # above 3 km nothing.
    L = 2000.0
    z = np.array([1000.0, 1000.0 + L * math.log(2.0)])
    c = cloud.cloud_cover_above(
        np.array([0.0, 1500.0, 3000.0]), np.array([0.5, 0.5]), z, rule=EXP, decorrelation_length_m=L
    )
    np.testing.assert_allclose(c, [0.625, 0.5, 0.0], atol=1e-15)


def test_no_levels_give_no_cover_like_the_other_rules():
    empty = np.zeros((3, 0))
    out = cloud.suffix_cover(empty, EXP, z_m=empty, decorrelation_length_m=2000.0)
    np.testing.assert_array_equal(out, cloud.suffix_cover(empty, "max-random"))
    np.testing.assert_array_equal(out, np.zeros((3, 1)))


def test_default_length_is_2000_m():
    d = 2000.0 * math.log(2.0)
    c = cloud.cloud_cover_above(np.array([0.0]), np.array([0.5, 0.5]), np.array([0.0, d]), rule=EXP)
    assert cloud.DEFAULT_DECORRELATION_LENGTH_M == 2000.0
    assert c[0] == pytest.approx(0.625, abs=1e-15)


# --- refusals ---------------------------------------------------------------------


@pytest.mark.parametrize("L", [0.0, -1.0, -2000.0, math.nan, math.inf])
def test_non_positive_or_non_finite_length_raises(L):
    with pytest.raises(ValueError, match="decorrelation"):
        total([0.5, 0.5], [0.0, 1000.0], L)
    with pytest.raises(ValueError, match="decorrelation"):
        cloud.cloud_cover_above(
            np.array([0.0]),
            np.array([0.5, 0.5]),
            np.array([0.0, 1000.0]),
            rule=EXP,
            decorrelation_length_m=L,
        )


@pytest.mark.parametrize("rule", ["random", "maximum", "max-random"])
def test_length_with_another_rule_raises(rule):
    with pytest.raises(ValueError, match="decorrelation"):
        cloud.suffix_cover(np.array([0.5, 0.5]), rule, decorrelation_length_m=2000.0)
    with pytest.raises(ValueError, match="decorrelation"):
        cloud.cloud_cover_above(
            np.array([0.0]),
            np.array([0.5, 0.5]),
            np.array([0.0, 1000.0]),
            rule=rule,
            decorrelation_length_m=2000.0,
        )


def test_suffix_cover_needs_heights_for_the_rule():
    with pytest.raises(ValueError, match="height"):
        cloud.suffix_cover(np.array([0.5, 0.5]), EXP, decorrelation_length_m=2000.0)


def test_two_cloudy_neighbours_without_a_usable_height_difference_raise():
    with pytest.raises(ValueError, match="height"):
        total([0.5, 0.5], [0.0, math.nan])
    with pytest.raises(ValueError, match="height"):
        total([0.5, 0.5], [1000.0, 1000.0])  # Δz = 0
    with pytest.raises(ValueError, match="height"):
        total([0.5, 0.5], [1000.0, 500.0])  # heights not increasing


def test_a_clear_level_needs_no_height():
    # α drops out of a pair with a clear level, so its height may be missing.
    assert total([0.4, 0.0, 0.6], [0.0, math.nan, 1000.0]) == pytest.approx(0.76, abs=1e-15)


# --- properties -------------------------------------------------------------------


@st.composite
def columns(draw, max_lev: int = 15):
    """A cloud column (bottom → top) with strictly increasing heights."""
    n = draw(st.integers(1, max_lev))
    cc = draw(hnp.arrays(np.float64, n, elements=st.floats(0.0, 1.0)))
    dz = draw(hnp.arrays(np.float64, n, elements=st.floats(10.0, 3000.0)))
    z = draw(st.floats(-500.0, 3000.0)) + np.cumsum(dz)
    return cc, z


lengths = st.floats(1.0, 1e5)


@given(columns())
def test_long_length_is_maximum_random(col):
    cc, z = col
    mr = cloud.suffix_cover(cc, "max-random")
    ex = cloud.suffix_cover(cc, EXP, z_m=z, decorrelation_length_m=1e15)
    np.testing.assert_allclose(ex, mr, rtol=0, atol=1e-9)


@given(columns())
def test_short_length_is_random(col):
    cc, z = col
    rn = cloud.suffix_cover(cc, "random")
    ex = cloud.suffix_cover(cc, EXP, z_m=z, decorrelation_length_m=1e-6)
    np.testing.assert_allclose(ex, rn, rtol=0, atol=1e-12)


@given(columns(), lengths, lengths)
def test_cover_never_rises_with_L(col, a, b):
    cc, z = col
    lo, hi = sorted((a, b))
    assert total(cc, z, hi) <= total(cc, z, lo) + 1e-12


@given(columns(), lengths)
def test_between_maximum_random_and_random(col, L):
    cc, z = col
    mr = cloud.suffix_cover(cc, "max-random")
    rn = cloud.suffix_cover(cc, "random")
    ex = cloud.suffix_cover(cc, EXP, z_m=z, decorrelation_length_m=L)
    assert np.all(mr <= ex + 1e-12) and np.all(ex <= rn + 1e-12)


@given(
    columns(),
    lengths,
    hnp.arrays(np.float64, st.integers(1, 20), elements=st.floats(-1000.0, 40000.0)),
)
def test_cover_above_never_increases_with_height(col, L, h):
    cc, z = col
    c = cloud.cloud_cover_above(np.sort(h), cc, z, rule=EXP, decorrelation_length_m=L)
    assert np.all(np.diff(c) <= 1e-12)
    assert np.all((c >= 0) & (c <= 1))


@given(columns(), lengths, st.data())
def test_masking_a_level_equals_setting_it_clear(col, L, data):
    cc, z = col
    k = data.draw(st.integers(0, cc.size - 1))
    h = np.array([z[0] - 100.0, z[k], z[-1] + 1.0])
    valid = np.ones(cc.size, bool)
    valid[k] = False
    masked = cloud.cloud_cover_above(
        h, cc, z, level_valid=valid, rule=EXP, decorrelation_length_m=L
    )
    cleared = cc.copy()
    cleared[k] = 0.0
    clear = cloud.cloud_cover_above(h, cleared, z, rule=EXP, decorrelation_length_m=L)
    # Equal to rounding: a masked bottom level is skipped by the height lookup, a
    # cleared one multiplies the clear fraction by (1 − c)/(1 − c), which can differ
    # from 1 in the last bit.
    np.testing.assert_allclose(masked, clear, rtol=0, atol=1e-14)
    # The masked level's height is not needed either.
    z_nan = z.copy()
    z_nan[k] = np.nan
    no_height = cloud.suffix_cover(
        cloud.clean_cloud_fraction(cc, valid), EXP, z_m=z_nan, decorrelation_length_m=L
    )
    np.testing.assert_allclose(no_height[0], masked[0], rtol=0, atol=1e-14)


@given(columns(), lengths)
def test_columns_are_independent_along_leading_axes(col, L):
    # A batch of columns gives the same answer as each column alone.
    cc, z = col
    batch_cc = np.stack([cc, cc[::-1], np.zeros_like(cc)])
    out = cloud.suffix_cover(batch_cc, EXP, z_m=z, decorrelation_length_m=L)
    for i in range(3):
        one = cloud.suffix_cover(batch_cc[i], EXP, z_m=z, decorrelation_length_m=L)
        np.testing.assert_array_equal(out[i], one)
