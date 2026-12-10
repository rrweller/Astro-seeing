"""The height table: build a cell's J table and read it at an elevation (#118, D68, D105).

These are the two public functions phase 2's map product must call, so what the
calibration fits is what the map shows (RESEARCH §5 steps 1–2).

The column used here has Cₙ² in one slab only, so J(h) is known by hand:
J(h) = c · (z_top − clamp(h, z_bot, z_top)).
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astroseeing.physics.heighttable import (
    HEIGHT_GRID_M,
    build_height_table,
    read_height_table,
)
from astroseeing.physics.profile import Cn2Model, compute_profile
from astroseeing.synthetic import ERA5_LEVELS_HPA, std_column

# Levels every 500 m from 20 m: each level sits 20 m inside a 50 m bin.
Z = 20.0 + 500.0 * np.arange(12)
P = 1000.0 * np.exp(-Z / 8000.0)
# Wind 0 up to 2020 m and 10 m/s from 2520 m: shear in the 2020–2520 m slab only.
U = np.where(Z <= 2020.0, 0.0, 10.0)
T = np.full_like(Z, 250.0)
OS_K1 = Cn2Model(kind="osborn_sarazin", k=1.0)


def _profile():
    prof = compute_profile(Z, T, U, np.zeros_like(Z), P, model=OS_K1)
    c = prof.cn2[4]
    assert c > 0 and np.count_nonzero(np.nan_to_num(prof.cn2)) == 1
    return prof, c


def test_the_grid_is_every_50_m_from_minus_500_to_9000():
    assert HEIGHT_GRID_M[0] == -500.0 and HEIGHT_GRID_M[-1] == 9000.0
    assert np.all(np.diff(HEIGHT_GRID_M) == 50.0)
    assert HEIGHT_GRID_M.size == 191


def test_on_a_grid_height_the_table_is_the_exact_integral():
    prof, c = _profile()
    table = build_height_table(prof)
    for h, want in [(2000.0, 500.0 * c), (2100.0, 420.0 * c), (2500.0, 20.0 * c), (3000.0, 0.0)]:
        got, clipped = read_height_table(table, h, surface_m=0.0)
        assert got == pytest.approx(want, rel=1e-12, abs=1e-30)
        assert not clipped
        assert got == pytest.approx(float(prof.j_above(np.array([h]))[0]), rel=1e-12, abs=1e-30)


def test_inside_a_bin_holding_a_level_the_table_differs_by_the_hand_worked_amount():
    # Bin [2000, 2050] holds the level at 2020 m. The table is linear in J between
    # 500c (at 2000) and 470c (at 2050): at 2020 it reads 500c − 0.4·30c = 488c,
    # where the exact integral is 500c. Difference −12c = −c·20·30/50.
    prof, c = _profile()
    table = build_height_table(prof)
    got, _ = read_height_table(table, 2020.0, surface_m=0.0)
    exact = float(prof.j_above(np.array([2020.0]))[0])
    assert exact == pytest.approx(500.0 * c, rel=1e-12)
    assert got - exact == pytest.approx(-12.0 * c, rel=1e-9)


def test_an_elevation_below_the_surface_reads_the_surface_and_says_so():
    prof, c = _profile()
    table = build_height_table(prof)
    got, clipped = read_height_table(table, 1000.0, surface_m=2100.0)
    assert clipped
    assert got == pytest.approx(420.0 * c, rel=1e-12)


def test_reads_broadcast_over_columns_and_elevations():
    _, c = _profile()
    both = compute_profile(
        np.stack([Z, Z]),
        np.stack([T, T]),
        np.stack([U, 2 * U]),
        np.zeros((2, Z.size)),
        P,
        model=OS_K1,
    )
    table = build_height_table(both)
    got, clipped = read_height_table(table, np.array([2100.0, 500.0]), surface_m=np.array([0, 600]))
    c2 = both.cn2[1, 4]
    np.testing.assert_allclose(got, [420.0 * c, 500.0 * c2], rtol=1e-12)
    np.testing.assert_array_equal(clipped, [False, True])


@pytest.mark.parametrize("h", [-600.0, 9000.5])
def test_heights_outside_the_grid_raise(h):
    prof, _ = _profile()
    table = build_height_table(prof)
    with pytest.raises(ValueError, match="outside the height grid"):
        read_height_table(table, h, surface_m=-1000.0)


# --- properties ------------------------------------------------------------------------


@settings(max_examples=200, deadline=None)
@given(
    a=st.floats(-500.0, 9000.0),
    b=st.floats(-500.0, 9000.0),
    surface=st.floats(-1000.0, 9000.0),
)
def test_j_read_from_the_table_never_increases_with_height(a, b, surface):
    z, t, u, v = std_column()
    prof = compute_profile(z, t, u, v, ERA5_LEVELS_HPA)
    table = build_height_table(prof)
    lo, hi = min(a, b), max(a, b)
    j_lo, _ = read_height_table(table, lo, surface_m=surface)
    j_hi, _ = read_height_table(table, hi, surface_m=surface)
    assert j_hi <= j_lo
    assert j_hi >= 0.0
