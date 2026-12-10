"""The site model series: the product estimator at a site (#118, D58 item 7, D68, D105).

Every test goes through ``astroseeing.calibration.site_model_series`` on synthetic
Zarr stores written by the real ingest writer (``tests/repro_stores.py``), the
reproductions' seam (spec #108, testing seam 2).

The analytic field: levels every 500 m from 20 m (so each sits 20 m inside a 50 m
bin), isothermal 250 K, no v, and u = 0 up to 2020 m and U from 2520 m. Cₙ² is then
non-zero in the 2020–2520 m slab only, with a value c set by U at each cell, and
J above h is c · (2520 − clamp(h, 2020, 2520)), worked by hand.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astroseeing.calibration import site_model_series
from astroseeing.physics.groundlayer import relocated_integral_above
from astroseeing.physics.profile import Cn2Model, compute_profile
from astroseeing.repro import HourGrid, Nearest, read_site
from astroseeing.synthetic import ERA5_LEVELS_HPA

from repro_stores import axis, hourly, write_pl_store, write_static_store

LAT = axis(-24.0, 5, -0.25)  # -24.00 … -25.00, north → south
LON = axis(-71.0, 5, 0.25)  # -71.00 … -70.00
START = dt.datetime(2023, 6, 1, tzinfo=dt.UTC)
END = START + dt.timedelta(hours=6)
TIMES = hourly("2023-06-01T00:00", 6)
GRID = HourGrid()

Z_LEVELS = 20.0 + 500.0 * np.arange(ERA5_LEVELS_HPA.size)  # 20 … 14020 m


def _z_of_p(p):
    idx = np.searchsorted(-ERA5_LEVELS_HPA, -np.asarray(p))
    return Z_LEVELS[idx]


def _z(t, p, la, lo):
    return np.broadcast_to(_z_of_p(p), np.broadcast_shapes(t.shape, p.shape, la.shape, lo.shape))


def _t(t, p, la, lo):
    return 250.0 + 0.0 * (t + p + la + lo)


def _v(t, p, la, lo):
    return 0.0 * (t + p + la + lo)


def _u_of(speed):
    """u = 0 up to 2020 m and ``speed(t, lat, lon)`` from 2520 m."""

    def u(t, p, la, lo):
        return np.where(_z(t, p, la, lo) <= 2020.0, 0.0, speed(t, la, lo))

    return u


def _cell_speed(t, la, lo):
    # Distinct at every cell, varying with time too: 10 + 40·(lat + 25) + 8·(lon + 71) + hour.
    return 10.0 + 40.0 * (la + 25.0) + 8.0 * (lo + 71.0) + (t % 86400) / 3600.0


def _stores(tmp_path, speed=_cell_speed, orography=0.0, cells=None, times=TIMES, name="pl"):
    pl = write_pl_store(
        tmp_path / f"{name}.zarr",
        times=times,
        lat=LAT,
        lon=LON,
        fields={"z": _z, "t": _t, "u": _u_of(speed), "v": _v},
        cells=cells,
    )
    static = write_static_store(
        tmp_path / "static.zarr", lat=LAT, lon=LON, orography_m=orography, cells=cells
    )
    return pl, static


def _series(pl, static, *, lat, lon, elevation_m, **kw):
    return site_model_series(
        [pl] if not isinstance(pl, list) else pl,
        static_store=static,
        lat=lat,
        lon=lon,
        elevation_m=elevation_m,
        start=START,
        end=END,
        expected=GRID,
        data_root=static.parent,
        **kw,
    )


OS_K1 = Cn2Model(kind="osborn_sarazin", k=1.0)


def _slab_cn2(pl, static, lat, lon, model=OS_K1):
    """c at one grid cell, from the physics directly (not the code under test)."""
    cols = read_site(
        [pl], lat=lat, lon=lon, rule=Nearest(), start=START, end=END, static_store=static
    )
    prof = compute_profile(
        cols.z_m, cols.t_k, cols.u, cols.v, cols.p_hpa, model, surface_height_m=cols.orography_m
    )
    c = np.nan_to_num(prof.cn2)
    assert np.count_nonzero(c[0]) == 1
    return c.max(axis=-1)  # (ntime,)


# --- the blend ---------------------------------------------------------------------------


def test_product_blends_the_four_cells_bilinearly_in_j(tmp_path):
    pl, static = _stores(tmp_path)
    # The site is a quarter of the way from the north-west cell (-24.75, -70.50) to the
    # south-east one (-25.00, -70.25) in both directions. Weights by hand:
    # latitude: north 0.75, south 0.25; longitude: west 0.75, east 0.25.
    weights = {
        (-24.75, -70.50): 0.5625,
        (-24.75, -70.25): 0.1875,
        (-25.00, -70.50): 0.1875,
        (-25.00, -70.25): 0.0625,
    }
    s = _series(pl, static, lat=-24.8125, lon=-70.4375, elevation_m=2100.0)

    # At 2100 m (a grid height) each cell's J is c · (2520 − 2100) = 420 c.
    want = sum(w * 420.0 * _slab_cn2(pl, static, la, lo) for (la, lo), w in weights.items())
    np.testing.assert_allclose(s.j_above_observer, want, rtol=1e-6)
    np.testing.assert_array_equal(s.times, TIMES)
    assert {c.point: c.weight for c in s.cells} == weights


# --- clipping and the three estimators ------------------------------------------------

SITE = {"lat": -24.8125, "lon": -70.4375}  # nearest cell: (-24.75, -70.50), north-west
NW, NE, SW, SE = (-24.75, -70.50), (-24.75, -70.25), (-25.00, -70.50), (-25.00, -70.25)
W = {NW: 0.5625, NE: 0.1875, SW: 0.1875, SE: 0.0625}


def _one_cell_at(height, cell=NW):
    def oro(la, lo):
        return np.where(np.isclose(la, cell[0]) & np.isclose(lo, cell[1]), height, 0.0)

    return oro


def test_a_site_below_one_cells_surface_takes_that_surface_and_is_counted(tmp_path):
    # The north-west cell's ground is 2010 m, just under its 2020 m level, so its
    # turbulent slab survives; the site is at 2000 m, below it.
    pl, static = _stores(tmp_path, orography=_one_cell_at(2010.0))
    s = _series(pl, static, **SITE, elevation_m=2000.0)

    c = {p: _slab_cn2(pl, static, *p) for p in W}
    # The north-west cell is read at its surface, 2010 m, inside the 2000–2050 m bin
    # that holds the 2020 m level: linear in J from 500 c to 470 c, 500 c − 0.2·30 c =
    # 494 c. The others are read at 2000 m: 500 c.
    want = W[NW] * 494.0 * c[NW] + sum(W[p] * 500.0 * c[p] for p in (NE, SW, SE))
    np.testing.assert_allclose(s.j_above_observer, want, rtol=1e-6)
    assert s.counts["clipped_cells"] == 1
    assert [cell.clipped for cell in s.cells] == [True, False, False, False]
    assert s.cells[0].observer_m == pytest.approx(2010.0, abs=1e-3)
    # Its +0.5 km read starts from its surface too: 2510 m, inside the 2500–2550 m bin
    # holding the 2520 m level, 20 c − 0.2·20 c = 16 c; the others at 2500 m, 20 c.
    want_05 = W[NW] * 16.0 * c[NW] + sum(W[p] * 20.0 * c[p] for p in (NE, SW, SE))
    # The surface is stored as float32 geopotential, so it reads back a fraction of a
    # millimetre off 2010 m: 2e-6 of this small value.
    np.testing.assert_allclose(s.j_above_observer_0_5km, want_05, rtol=1e-5)
    np.testing.assert_allclose(s.j_above_observer_1km, 0.0, atol=0.0)


def test_the_three_estimators_give_their_known_different_values(tmp_path):
    # The nearest cell's surface is 1300 m; the site is at 2100 m.
    pl, static = _stores(tmp_path, orography=_one_cell_at(1300.0))
    c = {p: _slab_cn2(pl, static, *p) for p in W}

    e0 = _series(pl, static, **SITE, elevation_m=2100.0, estimator="nearest-surface")
    e1 = _series(pl, static, **SITE, elevation_m=2100.0, estimator="nearest-site")
    e2 = _series(pl, static, **SITE, elevation_m=2100.0, estimator="product")

    # E0: the whole column above the nearest cell's surface, 500 c.
    np.testing.assert_allclose(e0.j_above_observer, 500.0 * c[NW], rtol=1e-6)
    # E1: the nearest cell at 2100 m, 420 c.
    np.testing.assert_allclose(e1.j_above_observer, 420.0 * c[NW], rtol=1e-6)
    # E2: the four cells at 2100 m, blended.
    np.testing.assert_allclose(e2.j_above_observer, sum(W[p] * 420.0 * c[p] for p in W), rtol=1e-6)
    assert [cell.point for cell in e0.cells] == [NW] == [cell.point for cell in e1.cells]
    assert e0.cells[0].observer_m == pytest.approx(1300.0, abs=1e-3)
    assert all(
        e.settings["estimator"] == name
        for e, name in ((e0, "nearest-surface"), (e1, "nearest-site"), (e2, "product"))
    )
    assert np.all(e0.j_above_observer > e1.j_above_observer)
    assert np.all(np.abs(e2.j_above_observer - e1.j_above_observer) > 0.01 * e1.j_above_observer)


# --- the relocation (D7) --------------------------------------------------------------


def _uniform_speed(t, la, lo):
    return 10.0 + (t % 86400) / 3600.0 + 0.0 * (la + lo)


@pytest.mark.parametrize("elevation", [2000.0, 2400.0])
def test_relocation_base_plus_unit_is_the_existing_relocation_total(tmp_path, elevation):
    # Every cell's ground is 1300 m, so the lowest kilometre is 1300–2300 m and holds
    # the 2020–2300 m part of the turbulent slab: the unit series is 280 c by hand.
    pl, static = _stores(tmp_path, speed=_uniform_speed, orography=1300.0)
    s = _series(pl, static, **SITE, elevation_m=elevation)

    cols = read_site(
        [pl], lat=NW[0], lon=NW[1], rule=Nearest(), start=START, end=END, static_store=static
    )
    prof = compute_profile(
        cols.z_m,
        cols.t_k,
        cols.u,
        cols.v,
        cols.p_hpa,
        OS_K1,
        surface_height_m=cols.orography_m,
    )
    c = np.nan_to_num(prof.cn2).max(axis=-1)
    np.testing.assert_allclose(s.unit_relocation, 280.0 * c, rtol=1e-6)

    sl = prof.slabs
    j_free, j_gl = relocated_integral_above(
        np.array([elevation]),
        prof.cn2,
        sl.z_bot,
        sl.z_top,
        np.full(cols.times.shape, cols.orography_m),
        valid=sl.valid,
    )
    np.testing.assert_allclose(
        s.relocation_base + s.unit_relocation, j_free[:, 0] + j_gl, rtol=1e-9
    )
    if elevation < 2300.0:
        # Below ground + 1 km the base drops exactly the model's J between the observer
        # and 2300 m: 2000 → 2300 m holds 280 m of the slab.
        between = (
            prof.j_above(np.array([elevation]))[:, 0]
            - prof.j_above(np.array([cols.orography_m + 1000.0]))[:, 0]
        )
        np.testing.assert_allclose(s.j_above_observer - s.relocation_base, between, rtol=1e-9)
        np.testing.assert_allclose(between, 280.0 * c, rtol=1e-6)
    else:
        np.testing.assert_allclose(s.relocation_base, s.j_above_observer, rtol=0)
    np.testing.assert_array_equal(s.unit_constant, np.ones(TIMES.size))


# --- K's zero point -------------------------------------------------------------------


def test_osborn_sarazin_with_constant_1_is_one_sixth_of_the_papers_preset(tmp_path):
    from astroseeing.physics.profile import OS2018_MODEL

    pl, static = _stores(tmp_path)
    s = _series(
        pl,
        static,
        lat=NW[0],
        lon=NW[1],
        elevation_m=2100.0,
        estimator="nearest-site",
        cn2_model="osborn_sarazin",
    )
    cols = read_site(
        [pl], lat=NW[0], lon=NW[1], rule=Nearest(), start=START, end=END, static_store=static
    )
    paper = compute_profile(
        cols.z_m,
        cols.t_k,
        cols.u,
        cols.v,
        cols.p_hpa,
        OS2018_MODEL,
        surface_height_m=cols.orography_m,
    )
    assert OS2018_MODEL.k == 6.0
    np.testing.assert_allclose(
        6.0 * s.j_above_observer, paper.j_above(np.array([2100.0]))[:, 0], rtol=1e-12
    )
    assert s.settings["cn2_constant"] == 1.0


def test_tatarskii_is_computed_as_printed(tmp_path):
    from astroseeing.physics.profile import BI2023_MODEL

    pl, static = _stores(tmp_path)
    s = _series(
        pl,
        static,
        lat=NW[0],
        lon=NW[1],
        elevation_m=2100.0,
        estimator="nearest-site",
        cn2_model="tatarskii_hmnsp99",
    )
    cols = read_site(
        [pl], lat=NW[0], lon=NW[1], rule=Nearest(), start=START, end=END, static_store=static
    )
    printed = compute_profile(
        cols.z_m,
        cols.t_k,
        cols.u,
        cols.v,
        cols.p_hpa,
        BI2023_MODEL,
        surface_height_m=cols.orography_m,
    )
    np.testing.assert_allclose(
        s.j_above_observer, printed.j_above(np.array([2100.0]))[:, 0], rtol=1e-12
    )
    assert s.settings["cn2_constant"] == "as printed"


def test_unstable_layers_are_counted_and_abs_counts_them(tmp_path):
    # Cooling with height faster than dry-adiabatic makes θ fall: unstable everywhere.
    def t_unstable(t, p, la, lo):
        return 300.0 - 0.02 * _z(t, p, la, lo)

    pl = write_pl_store(
        tmp_path / "pl.zarr",
        times=TIMES,
        lat=LAT,
        lon=LON,
        fields={"z": _z, "t": t_unstable, "u": _u_of(_cell_speed), "v": _v},
    )
    static = write_static_store(tmp_path / "static.zarr", lat=LAT, lon=LON)
    zero = _series(pl, static, **SITE, elevation_m=0.0)
    absolute = _series(pl, static, **SITE, elevation_m=0.0, unstable="abs")
    # 28 slabs × 6 hours × 4 cells, all unstable.
    assert zero.counts["unstable_layers"] == absolute.counts["unstable_layers"] == 28 * 6 * 4
    np.testing.assert_array_equal(zero.j_above_observer, 0.0)
    assert np.all(absolute.j_above_observer > 0)
    assert absolute.settings["unstable"] == "abs"
    with pytest.raises(ValueError, match="Osborn–Sarazin only"):
        _series(pl, static, **SITE, elevation_m=0.0, cn2_model="tatarskii_hmnsp99", unstable="abs")


def test_masked_levels_are_counted(tmp_path):
    # Ground 1300 m everywhere: the levels at 20, 520 and 1020 m are underground,
    # 3 levels × 6 hours × 4 cells.
    pl, static = _stores(tmp_path, orography=1300.0)
    s = _series(pl, static, **SITE, elevation_m=2100.0)
    assert s.counts["masked_levels"] == 3 * 6 * 4
    assert s.counts["clipped_cells"] == 0


# --- reading: hours, cells, inputs ----------------------------------------------------


def test_a_missing_hour_raises_naming_it(tmp_path):
    times = np.delete(TIMES, [3, 5])  # two gaps: the first, 03:00, is named
    pl, static = _stores(tmp_path, times=times)
    with pytest.raises(ValueError, match=r"missing, first 2023-06-01T03:00:00Z"):
        _series(pl, static, **SITE, elevation_m=2100.0)


def test_a_duplicate_hour_raises_naming_it(tmp_path):
    a, static = _stores(tmp_path, times=TIMES[:5], name="a")
    b, _ = _stores(tmp_path, times=TIMES[3:], name="b")  # 03:00 and 04:00 twice
    with pytest.raises(ValueError, match=r"2 duplicate hours.*first 2023-06-01T03:00:00Z"):
        _series([a, b], static, **SITE, elevation_m=2100.0)


def _all_but(cell):
    la = LAT[:, None]
    lo = LON[None, :]
    return ~(np.isclose(la, cell[0]) & np.isclose(lo, cell[1]))


def test_a_store_without_one_of_the_four_cells_raises_naming_it(tmp_path):
    pl, static = _stores(tmp_path, cells=_all_but(SE))
    with pytest.raises(ValueError, match=r"pl\.zarr.*\(-25\.0, .*not among the stored cells"):
        _series(pl, static, **SITE, elevation_m=2100.0)


def test_a_store_without_a_whole_row_of_cells_raises_rather_than_widening(tmp_path):
    cells = np.broadcast_to(~np.isclose(LAT, -24.75)[:, None], (LAT.size, LON.size)).copy()
    pl, static = _stores(tmp_path, cells=cells)
    with pytest.raises(
        ValueError,
        match=r"pl\.zarr: the latitudes around the site .* not "
        r"neighbouring grid lines",
    ):
        _series(pl, static, **SITE, elevation_m=2100.0)


def test_store_ids_and_content_hashes_of_every_store_read_are_in_the_result(tmp_path):
    import zarr

    a, static = _stores(tmp_path, times=TIMES[:3], name="a")
    b, _ = _stores(tmp_path, times=TIMES[3:], name="b")
    s = _series([b, a], static, **SITE, elevation_m=2100.0)
    want = {
        (p.name, zarr.open_group(str(p), mode="r").attrs["content_sha256"]) for p in (a, b, static)
    }
    assert {(r.store, r.content_sha256) for r in s.inputs} == want
    assert len(s.inputs) == 3
    assert s.settings["site"] == {**SITE, "elevation_m": 2100.0}
    assert s.settings["expected_hours"] == GRID.settings()


def test_heights_beyond_the_table_raise(tmp_path):
    pl, static = _stores(tmp_path)
    with pytest.raises(ValueError, match="outside the height grid"):
        _series(pl, static, **SITE, elevation_m=8500.0)


@pytest.mark.parametrize(
    ("kw", "match"),
    [
        ({"estimator": "nearest"}, "estimator"),
        ({"cn2_model": "os"}, "cn2_model"),
        ({"unstable": "nan"}, "unstable"),
    ],
)
def test_unknown_settings_raise(tmp_path, kw, match):
    pl, static = _stores(tmp_path)
    with pytest.raises(ValueError, match=match):
        _series(pl, static, **SITE, elevation_m=2100.0, **kw)


# --- properties -----------------------------------------------------------------------


@pytest.fixture(scope="module")
def std_stores(tmp_path_factory):
    """The standard atmosphere and jet (turbulence at every level), with each cell's
    ground at its own height between 0 and 3600 m."""
    d = tmp_path_factory.mktemp("std")
    pl = write_pl_store(d / "pl.zarr", times=TIMES, lat=LAT, lon=LON)
    static = write_static_store(
        d / "static.zarr",
        lat=LAT,
        lon=LON,
        orography_m=lambda la, lo: 1800.0 + 1800.0 * np.sin(7.0 * la + 3.0 * lo),
    )
    return pl, static


@settings(max_examples=25, deadline=None)
@given(
    lat=st.floats(-24.99, -24.01),
    lon=st.floats(-70.99, -70.01),
    elevation=st.floats(0.0, 6000.0),
)
def test_j_falls_with_height_and_the_blend_lies_within_its_cells(std_stores, lat, lon, elevation):
    pl, static = std_stores
    s = _series(pl, static, lat=lat, lon=lon, elevation_m=elevation)
    assert np.all(s.j_above_observer_1km <= s.j_above_observer_0_5km)
    assert np.all(s.j_above_observer_0_5km <= s.j_above_observer)
    assert np.all(s.relocation_base <= s.j_above_observer)
    assert np.all(s.j_above_observer_1km >= 0)
    assert sum(c.weight for c in s.cells) == pytest.approx(1.0, abs=1e-12)

    # Each cell's own value: the nearest-site estimator at that cell's point.
    per_cell = np.stack(
        [
            _series(
                pl,
                static,
                lat=c.point[0],
                lon=c.point[1],
                elevation_m=elevation,
                estimator="nearest-site",
            ).j_above_observer
            for c in s.cells
        ]
    )
    tol = 1e-12 * per_cell.max()
    assert np.all(s.j_above_observer >= per_cell.min(axis=0) - tol)
    assert np.all(s.j_above_observer <= per_cell.max(axis=0) + tol)


def test_a_site_on_a_grid_line_uses_that_line_alone(tmp_path):
    # On the -24.75° line, a quarter of the way from -70.50° to -70.25°: two cells,
    # weights 0.75 and 0.25 by hand.
    pl, static = _stores(tmp_path)
    s = _series(pl, static, lat=-24.75, lon=-70.4375, elevation_m=2100.0)
    assert {c.point: c.weight for c in s.cells} == {NW: 0.75, NE: 0.25}
    want = 0.75 * 420.0 * _slab_cn2(pl, static, *NW) + 0.25 * 420.0 * _slab_cn2(pl, static, *NE)
    np.testing.assert_allclose(s.j_above_observer, want, rtol=1e-6)


def test_a_store_outside_the_time_range_is_not_consulted(tmp_path):
    # A store from another day that lacks the site's cells doesn't stop the read,
    # because the reader wouldn't read it either.
    pl, static = _stores(tmp_path)
    other_day = write_pl_store(
        tmp_path / "other.zarr",
        times=hourly("2023-06-02T00:00", 2),
        lat=LAT,
        lon=LON,
        fields={"z": _z, "t": _t, "u": _u_of(_cell_speed), "v": _v},
        cells=_all_but(NW),
    )
    s = _series([other_day, pl], static, **SITE, elevation_m=2100.0)
    assert {r.store for r in s.inputs} == {"pl.zarr", "static.zarr"}


def test_the_relocation_unit_series_is_blended_like_j(tmp_path):
    # Every cell's ground is 1300 m, the shear differs from cell to cell: each cell's
    # unit series is 280 c of its own, and the result is their blend by the weights.
    pl, static = _stores(tmp_path, orography=1300.0)
    s = _series(pl, static, **SITE, elevation_m=2400.0)
    want = sum(W[p] * 280.0 * _slab_cn2(pl, static, *p) for p in W)
    np.testing.assert_allclose(s.unit_relocation, want, rtol=1e-6)
    assert len({float(_slab_cn2(pl, static, *p)[0]) for p in W}) == 4
