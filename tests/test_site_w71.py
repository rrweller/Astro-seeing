"""The W71 unit series on the site model series (ticket #135, spec #128 decision 7, D119).

Stores are written by the real ingest writer (``tests/repro_stores.py``). Paranal
(-24.63, -70.40) has four surrounding grid points with weights 0.288, 0.192, 0.312 and
0.208 (north-west, north-east, south-west, south-east; worked by hand in
``tests/test_site_surface.py``). Every cell has the same stable hour (L = 125 m) and its
own boundary-layer height, chosen so each cell's value can be worked by hand from the
stable closed form (``tests/test_ground_layer_w71.py``) with an 8 m instrument:
4.9 [3 (blh^(1/3) − 2) + 2.2 (blh − 8)/25].
"""

from __future__ import annotations

import datetime as dt
import logging

import numpy as np
import pytest

from astroseeing import constants as K
from astroseeing.calibration import site_model_series
from astroseeing.calibration.w71 import W71Inputs
from astroseeing.repro import HourGrid
from astroseeing.repro.reader import SiteReadError

from repro_stores import axis, hourly, write_pl_store, write_sl_store, write_static_store

PARANAL = {"lat": -24.63, "lon": -70.40}
LAT = axis(-24.25, 4, -0.25)  # -24.25 … -25.00
LON = axis(-70.75, 4, 0.25)  # -70.75 … -70.00
START = dt.datetime(2021, 1, 1, tzinfo=dt.UTC)
END = START + dt.timedelta(days=1)
TIMES = hourly("2021-01-01T00:00", 24)
WEIGHTS = np.array([0.288, 0.192, 0.312, 0.208])

SP_PA, T_K, USTAR = 75_000.0, 280.0, 0.5
#: The H (W m⁻², positive downward) of a stable hour with L = 125 m.
WT = -(USTAR**3) * T_K / (K.VON_KARMAN * K.G0 * 125.0)
H = -WT * SP_PA / (K.R_DRY * T_K) * K.CP_DRY
#: Boundary-layer heights (m) of the cells; every other grid point has 2500 m.
BLH = {(-24.5, -70.5): 27.0, (-24.5, -70.25): 64.0, (-24.75, -70.5): 125.0, (-24.75, -70.25): 343.0}
#: By hand, 4.9 [3 (c − 2) + 2.2 (blh − 8)/25] with c = blh^(1/3) = 3, 4, 5, 7.
BY_HAND = 4.9 * np.array(
    [3 * 1 + 2.2 * 19 / 25, 3 * 2 + 2.2 * 56 / 25, 3 * 3 + 2.2 * 117 / 25, 3 * 5 + 2.2 * 335 / 25]
)
SCALE = (WT / USTAR) ** 2 * (K.TATARSKII_A * (SP_PA / 100.0) / T_K**2) ** 2
W71 = W71Inputs(instrument_height_m=8.0, heat_flux_positive="downward")


def _blh(t, la, lo):
    out = np.full(np.broadcast_shapes(t.shape, la.shape, lo.shape), 2500.0)
    for (a, b), v in BLH.items():
        out[np.broadcast_to(np.isclose(la, a) & np.isclose(lo, b), out.shape)] = v
    return out


FIELDS = {
    "ishf": lambda t, la, lo: H + 0.0 * (t + la + lo),
    "zust": lambda t, la, lo: USTAR + 0.0 * (t + la + lo),
    "sp": lambda t, la, lo: SP_PA + 0.0 * (t + la + lo),
    "2t": lambda t, la, lo: T_K + 0.0 * (t + la + lo),
    "blh": _blh,
}


def _stores(tmp_path, *, fields=FIELDS, times=TIMES):
    pl = write_pl_store(tmp_path / "pl.zarr", times=TIMES, lat=LAT, lon=LON)
    static = write_static_store(tmp_path / "static.zarr", lat=LAT, lon=LON)
    sl = write_sl_store(tmp_path / "sl.zarr", times=times, lat=LAT, lon=LON, fields=fields)
    return pl, static, sl


def _series(tmp_path, stores, **kw):
    pl, static, sl = stores
    return site_model_series(
        [pl],
        static_store=static,
        **PARANAL,
        elevation_m=2635.0,
        start=START,
        end=END,
        expected=HourGrid(),
        surface_stores=[sl],
        data_root=tmp_path,
        **kw,
    )


def test_the_product_blend_is_the_weighted_mean_of_the_four_cells(tmp_path):
    s = _series(tmp_path, _stores(tmp_path), w71=W71)
    assert [c.point for c in s.cells] == list(BLH)
    np.testing.assert_allclose([c.weight for c in s.cells], WEIGHTS)
    # 0.288 · 9.3912 + 0.192 · 16.7286 + 0.312 · 69.3384 + 0.208 · 152.9640 (× 4.9 inside)
    want = SCALE * float(WEIGHTS @ BY_HAND)
    assert s.unit_w71.shape == (24,)
    np.testing.assert_allclose(s.unit_w71, want, rtol=1e-6)  # inputs stored as float32
    assert s.qc["w71_hours_missing"] == 0
    assert s.qc.totals["w71_boundary_layer_at_or_below_instrument"] == 4 * 24


@pytest.mark.parametrize("estimator", ["nearest-site", "nearest-surface"])
def test_the_nearest_cell_estimators_take_the_nearest_cells_value(tmp_path, estimator):
    s = _series(tmp_path, _stores(tmp_path), w71=W71, estimator=estimator)
    (cell,) = s.cells
    assert cell.point == (-24.75, -70.5)  # 0.12° south, 0.10° west of Paranal
    np.testing.assert_allclose(s.unit_w71, SCALE * BY_HAND[2], rtol=1e-6)


def test_the_settings_state_bowen_sign_and_instrument_and_the_log_says_it_once(tmp_path, caplog):
    with caplog.at_level(logging.INFO):
        s = _series(tmp_path, _stores(tmp_path), w71=W71)
    w = s.settings["w71"]
    assert "Bowen-ratio term = 1" in w["bowen"] and w["bowen_ratio_term"] == 1.0
    assert w["heat_flux_positive"] == "downward"
    assert w["instrument_height_m"] == 8.0
    assert sum("Bowen-ratio term = 1" in r.getMessage() for r in caplog.records) == 1


def test_without_w71_inputs_there_is_no_w71_series(tmp_path):
    s = _series(tmp_path, _stores(tmp_path))
    assert s.unit_w71 is None
    assert s.settings["w71"] == {"status": "not asked"}


def test_a_missing_input_variable_raises_naming_it(tmp_path):
    fields = {k: v for k, v in FIELDS.items() if k != "blh"}
    with pytest.raises(SiteReadError, match="boundary_layer_height"):
        _series(tmp_path, _stores(tmp_path, fields=fields), w71=W71)


def test_a_missing_input_hour_raises_naming_the_first(tmp_path):
    times = np.delete(TIMES, [5, 9])
    with pytest.raises(SiteReadError, match="2021-01-01T05:00"):
        _series(tmp_path, _stores(tmp_path, times=times), w71=W71)
