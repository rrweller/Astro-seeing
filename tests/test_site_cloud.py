"""Cloud at a site, on the site model series (#134, spec #128 decision 5, D69 item 9, D117).

Every test goes through ``astroseeing.calibration.site_model_series`` on synthetic Zarr
stores written by the real ingest writer (``tests/repro_stores.py``) and, for the
point-fetch stores, by the point fetcher's own store writer against the fake CDS
(``tests/fakes.py``): the same seams as #118's tests.

The analytic cloud field: levels every 500 m from 20 m (as in ``test_site_series``),
clear except three levels:

* 1520 m (925 hPa): c₀ = 0.3 everywhere, a low cloud with a clear level (2020 m) above;
* 2520 m (875 hPa): c₁ = 0.2 + 0.4·(lat + 25) + 0.2·(lon + 71) + 0.01·hour, by cell;
* 3020 m (850 hPa): c₂ = 0.5 − 0.2·(lat + 25).

So above 2100 m only the adjacent pair (c₁, c₂) counts: max-random gives max(c₁, c₂),
exponential-random gives their pair cover α·max + (1 − α)(c₁ + c₂ − c₁c₂) with
α = exp(−500 m / L). Below 1520 m the low cloud joins at random: 1 − (1 − C₁₂)(1 − c₀).
"""

from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pytest

from astroseeing.calibration import site_model_series
from astroseeing.repro import HourGrid
from astroseeing.synthetic import ERA5_LEVELS_HPA

from repro_stores import axis, hourly, write_pl_store, write_static_store

LAT = axis(-24.0, 5, -0.25)  # -24.00 … -25.00, north → south
LON = axis(-71.0, 5, 0.25)  # -71.00 … -70.00
START = dt.datetime(2023, 6, 1, tzinfo=dt.UTC)
END = START + dt.timedelta(hours=6)
TIMES = hourly("2023-06-01T00:00", 6)
HOURS = np.arange(6.0)
GRID = HourGrid()
Z_LEVELS = 20.0 + 500.0 * np.arange(ERA5_LEVELS_HPA.size)  # 20 … 14020 m

SITE = {"lat": -24.8125, "lon": -70.4375}  # nearest cell: (-24.75, -70.50), north-west
NW, NE, SW, SE = (-24.75, -70.50), (-24.75, -70.25), (-25.00, -70.50), (-25.00, -70.25)
W = {NW: 0.5625, NE: 0.1875, SW: 0.1875, SE: 0.0625}


def _z(t, p, la, lo):
    idx = np.searchsorted(-ERA5_LEVELS_HPA, -np.asarray(p))
    return np.broadcast_to(Z_LEVELS[idx], np.broadcast_shapes(t.shape, p.shape, la.shape, lo.shape))


def _t(t, p, la, lo):
    return 250.0 + 0.0 * (t + p + la + lo)


def _u(t, p, la, lo):
    return np.where(_z(t, p, la, lo) <= 2020.0, 0.0, 20.0)


def _v(t, p, la, lo):
    return 0.0 * (t + p + la + lo)


def c1(lat, lon, hour):
    return 0.2 + 0.4 * (lat + 25.0) + 0.2 * (lon + 71.0) + 0.01 * hour


def c2(lat):
    return 0.5 - 0.2 * (lat + 25.0)


C0 = 0.3


def _cc(t, p, la, lo):
    z = _z(t, p, la, lo)
    hour = (t % 86400) / 3600.0
    return np.select(
        [np.isclose(z, 1520.0), np.isclose(z, 2520.0), np.isclose(z, 3020.0)],
        [C0 + 0.0 * z, c1(la, lo, hour) + 0.0 * z, c2(la) + 0.0 * z],
        0.0,
    )


FIELDS = {"z": _z, "t": _t, "u": _u, "v": _v}


def _stores(tmp_path, orography=0.0, cc=_cc, name="pl"):
    pl = write_pl_store(
        tmp_path / f"{name}.zarr", times=TIMES, lat=LAT, lon=LON, fields=FIELDS, cc=cc
    )
    static = write_static_store(tmp_path / "static.zarr", lat=LAT, lon=LON, orography_m=orography)
    return pl, static


def _series(pl, static, *, elevation_m, **kw):
    site = {**SITE, **{k: kw.pop(k) for k in ("lat", "lon") if k in kw}}
    return site_model_series(
        [pl] if not isinstance(pl, list) else pl,
        static_store=static,
        **site,
        elevation_m=elevation_m,
        start=START,
        end=END,
        expected=GRID,
        data_root=static.parent,
        **kw,
    )


def _one_cell_at(height, cell=NW):
    def oro(la, lo):
        return np.where(np.isclose(la, cell[0]) & np.isclose(lo, cell[1]), height, 0.0)

    return oro


def pair_max_random(a, b):
    return np.maximum(a, b)


def pair_exp_random(a, b, length_m=2000.0):
    alpha = math.exp(-500.0 / length_m)
    return alpha * np.maximum(a, b) + (1.0 - alpha) * (a + b - a * b)


def with_low_cloud(c12):
    return 1.0 - (1.0 - c12) * (1.0 - C0)


RULES = {
    "max-random": (dict(overlap="max-random"), pair_max_random),
    "exp-random 2 km": (dict(overlap="exp-random"), pair_exp_random),
    "exp-random 1 km": (
        dict(overlap="exp-random", decorrelation_length_m=1000.0),
        lambda a, b: pair_exp_random(a, b, 1000.0),
    ),
}


# --- C under the three estimators ---------------------------------------------------------


@pytest.mark.parametrize("rule", list(RULES))
def test_cloud_under_each_estimator_matches_the_hand_worked_value(tmp_path, rule):
    kw, pair = RULES[rule]
    # The nearest cell's ground is 1300 m: E0 reads it there, below the low cloud.
    pl, static = _stores(tmp_path, orography=_one_cell_at(1300.0))
    e0 = _series(pl, static, elevation_m=2100.0, estimator="nearest-surface", **kw)
    e1 = _series(pl, static, elevation_m=2100.0, estimator="nearest-site", **kw)
    e2 = _series(pl, static, elevation_m=2100.0, estimator="product", **kw)

    def at(cell):
        return pair(c1(*cell, HOURS), c2(cell[0]))

    np.testing.assert_allclose(e0.cloud_above_observer, with_low_cloud(at(NW)), rtol=1e-6)
    np.testing.assert_allclose(e1.cloud_above_observer, at(NW), rtol=1e-6)
    np.testing.assert_allclose(
        e2.cloud_above_observer, sum(w * at(p) for p, w in W.items()), rtol=1e-6
    )
    for s in (e0, e1, e2):
        assert s.settings["cloud"]["rule"] == kw["overlap"]
    if kw["overlap"] == "exp-random":
        want_l = kw.get("decorrelation_length_m", 2000.0)
        assert e2.settings["cloud"]["decorrelation_length_m"] == want_l


# --- the blend and the clip -----------------------------------------------------------------


def test_a_site_below_one_cells_surface_takes_that_surface_and_the_blend_stays_within(tmp_path):
    # The north-west cell's ground is 2600 m, above its 2520 m level (masked as
    # underground), so read at its ground it sees c₂ alone; the site is at 2100 m.
    pl, static = _stores(tmp_path, orography=_one_cell_at(2600.0))
    s = _series(pl, static, elevation_m=2100.0, overlap="max-random")

    per_cell = {p: np.maximum(c1(*p, HOURS), c2(p[0])) for p in (NE, SW, SE)}
    per_cell[NW] = np.full(HOURS.shape, c2(NW[0]))
    np.testing.assert_allclose(
        s.cloud_above_observer, sum(W[p] * per_cell[p] for p in W), rtol=1e-6
    )
    assert s.counts["clipped_cells"] == 1
    assert [cell.clipped for cell in s.cells] == [True, False, False, False]
    lo = np.min([per_cell[p] for p in W], axis=0)
    hi = np.max([per_cell[p] for p in W], axis=0)
    assert np.all((lo - 1e-12 <= s.cloud_above_observer) & (s.cloud_above_observer <= hi + 1e-12))


@pytest.mark.parametrize("estimator", ["product", "nearest-site", "nearest-surface"])
@pytest.mark.parametrize("overlap", ["random", "maximum", "max-random", "exp-random"])
def test_cloud_never_rises_with_the_sites_height(tmp_path, estimator, overlap):
    # Uneven ground, so cells are clipped at the lower heights and not at the higher.
    def oro(la, lo):
        return 400.0 * (la + 25.0) + 1600.0 * (lo + 71.0)

    pl, static = _stores(tmp_path, orography=oro)
    heights = [0.0, 1000.0, 1510.0, 1530.0, 2100.0, 2530.0, 3030.0, 6000.0]
    c = [
        _series(
            pl, static, elevation_m=h, estimator=estimator, overlap=overlap
        ).cloud_above_observer
        for h in heights
    ]
    assert np.all(np.diff(np.array(c), axis=0) <= 1e-12)
    if estimator != "nearest-surface":
        assert np.all(c[0] > c[-1])  # the cloud is all below 6000 m


# --- stores without cloud fraction -----------------------------------------------------------


def test_a_store_without_cloud_fraction_gives_j_and_says_so_unless_c_is_asked_for(tmp_path):
    pl, static = _stores(tmp_path, cc=None)
    s = _series(pl, static, elevation_m=2100.0)
    assert s.cloud_above_observer is None
    assert s.settings["cloud"]["status"] == "no cloud fraction"
    assert np.all(s.j_above_observer > 0)
    with pytest.raises(ValueError, match=r"C was asked for.*cloud fraction"):
        _series(pl, static, elevation_m=2100.0, overlap="max-random")


def test_j_is_the_same_with_and_without_cloud_fraction(tmp_path):
    with_cc, static = _stores(tmp_path, name="with")
    without, _ = _stores(tmp_path, cc=None, name="without")
    a = _series(with_cc, static, elevation_m=2100.0)
    b = _series(without, static, elevation_m=2100.0)
    for name in ("j_above_observer", "j_above_observer_1km", "relocation_base"):
        np.testing.assert_array_equal(getattr(a, name), getattr(b, name))
    assert a.settings["cloud"]["rule"] == "max-random"  # the default rule (D6)


def test_a_bad_rule_or_length_is_refused_before_anything_is_read(tmp_path):
    with pytest.raises(ValueError, match="overlap must be one of"):
        _series(tmp_path / "absent.zarr", tmp_path / "s.zarr", elevation_m=0.0, overlap="x")
    with pytest.raises(ValueError, match="only to rule 'exp-random'"):
        _series(
            tmp_path / "absent.zarr",
            tmp_path / "s.zarr",
            elevation_m=0.0,
            decorrelation_length_m=1000.0,
        )


# --- the level subset -------------------------------------------------------------------------

IFS_13 = [1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100, 50]


def _os_slab_cn2(p_bot, p_top, z_bot, z_top, du, t=250.0):
    """O&S eq. 7 (constant 1) for one slab of an isothermal column, by hand: T, P and θ
    at the slab's middle (P geometric mean), ∂θ/∂z and S from the two levels."""
    from astroseeing.constants import KAPPA, OS_A
    from astroseeing.physics.cn2 import osborn_sarazin_cn2_literal

    def theta(p):
        return t * (1000.0 / p) ** KAPPA

    dz = z_top - z_bot
    p_mid = math.sqrt(p_bot * p_top)
    return osborn_sarazin_cn2_literal(
        p_mid, t, theta(p_mid), (theta(p_top) - theta(p_bot)) / dz, (du / dz) ** 2, k=1.0, a=OS_A
    )


def _levels_cc(t, p, la, lo):
    # 775 hPa (4520 m) is not among the 13 levels; 500 hPa (7520 m) is. Neither touches
    # another cloudy level, so max-random combines them at random.
    z = _z(t, p, la, lo)
    return np.select([np.isclose(z, 4520.0), np.isclose(z, 7520.0)], [0.4 + 0 * z, 0.2 + 0 * z])


def test_the_13_level_preset_changes_j_and_c_by_the_hand_worked_amount(tmp_path):
    pl, static = _stores(tmp_path, cc=_levels_cc)
    kw = dict(lat=NW[0], lon=NW[1], elevation_m=1000.0, estimator="nearest-site")
    full = _series(pl, static, **kw)
    sub = _series(pl, static, levels="ifs", **kw)

    # All 29 levels: u jumps 0 → 20 m/s between 900 hPa (2020 m) and 875 hPa (2520 m),
    # the one turbulent slab, 500 m of it above 1000 m. The 13 levels keep neither:
    # the jump falls in the 925 hPa (1520 m) to 850 hPa (3020 m) slab, 1500 m thick.
    c_full = _os_slab_cn2(900.0, 875.0, 2020.0, 2520.0, 20.0)
    c_sub = _os_slab_cn2(925.0, 850.0, 1520.0, 3020.0, 20.0)
    np.testing.assert_allclose(full.j_above_observer, 500.0 * c_full, rtol=1e-5)
    np.testing.assert_allclose(sub.j_above_observer, 1500.0 * c_sub, rtol=1e-5)
    # C: 1 − 0.6·0.8 = 0.52 with both clouds, 0.2 with the 500 hPa one alone.
    np.testing.assert_allclose(full.cloud_above_observer, 0.52, rtol=1e-6)
    np.testing.assert_allclose(sub.cloud_above_observer, 0.2, rtol=1e-6)
    assert sub.settings["levels"] == {"preset": "ifs", "levels_hpa": IFS_13}
    assert full.settings["levels"] == {"preset": None, "levels_hpa": None}


def test_the_presets_are_the_forecast_sources_own_levels():
    from astroseeing.calibration.site_series import level_subset
    from astroseeing.forecast.settings import load_settings

    models = load_settings().models
    for name in ("ifs", "meps"):
        assert level_subset(name) == list(models[name].pressure_levels_hpa)
        assert len(level_subset(name)) == 13
    assert level_subset("ifs") == IFS_13
    assert level_subset([850, 1000]) == [1000.0, 850.0]
    assert level_subset(None) is None


def test_an_unknown_level_or_preset_raises(tmp_path):
    pl, static = _stores(tmp_path)
    with pytest.raises(ValueError, match=r"levels \[333\.0\] hPa are not stored"):
        _series(pl, static, elevation_m=2100.0, levels=[1000, 333])
    with pytest.raises(ValueError, match="no forecast source 'nope'"):
        _series(pl, static, elevation_m=2100.0, levels="nope")
