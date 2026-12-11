"""Priyatikanto et al. 2026 at Timau: the 48-variant grid (ticket #110, roadmap K9b, D98).

Every test goes through ``astroseeing.repro.priyatikanto`` on synthetic Zarr stores
written by the real ingest writer (``tests/repro_stores.py``), with the variant grid
as committed data. The golden test recomputes every result from the NAS stores.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from astroseeing.repro import HourGrid, check_golden, load_golden
from astroseeing.repro.priyatikanto import (
    NEAREST_CELL,
    TIMAU,
    VARIANT_GRID,
    SiteSetup,
    gating_index,
    paper_results,
)

from repro_stores import axis, write_pl_store, write_static_store

# --- the grid, fixed before the first real-data run -----------------------------------------


def test_the_grid_is_48_variants_fully_crossed_in_the_tickets_preference_order():
    assert len(VARIANT_GRID) == 48
    combos = {(v.sign, v.form, v.wavelength_nm, v.mask, v.cubic_to) for v in VARIANT_GRID}
    assert len(combos) == 48
    first = VARIANT_GRID[0]
    assert (first.sign, first.form, first.wavelength_nm, first.mask, first.cubic_to) == (
        "research",
        "printed_1000",
        500,
        True,
        "native",
    )
    # Slowest-changing axis first: sign, form, wavelength, mask, cubic step.
    assert [v.cubic_to for v in VARIANT_GRID[:2]] == ["native", "target"]
    assert [v.mask for v in VARIANT_GRID[:4]] == [True, True, False, False]
    assert [v.wavelength_nm for v in VARIANT_GRID[:8:4]] == [500, 550]
    assert [v.form for v in VARIANT_GRID[:24:8]] == ["printed_1000", "bi", "printed_100"]
    assert [v.sign for v in VARIANT_GRID[::24]] == ["research", "opposite"]
    assert len({v.name for v in VARIANT_GRID}) == 48


# --- the gating variant ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("medians", "want"),
    [
        ([0.70, 0.75, 0.80, 0.79], 2),  # 0.75 misses by 0.04; 0.80 is the first within 0.03
        ([0.82, 0.79], 0),  # the boundary counts as within
        ([0.50, 0.60, 1.00], 0),  # none within: the first in the order
    ],
)
def test_the_gating_variant_is_the_first_in_the_order_within_tolerance(medians, want):
    assert gating_index(medians) == want


# --- the results on synthetic stores -------------------------------------------------------------

# fmt: off
LEVELS_37 = np.array([1000, 975, 950, 925, 900, 875, 850, 825, 800, 775, 750, 700, 650, 600,
                      550, 500, 450, 400, 350, 300, 250, 225, 200, 175, 150, 125, 100, 70, 50,
                      30, 20, 10, 7, 5, 3, 2, 1], dtype=float)
# fmt: on
LAT = axis(-9.0, 7, -0.25)  # -9.00 … -10.50: holds the 5 × 5 box round (-9.50, 124.00)
LON = axis(123.25, 7, 0.25)  # 123.25 … 124.75
HOURS = HourGrid(utc_hours=(0, 12), day_step=4)
#: Days 1, 5, … 29 of January (8) and 1, 5, … 25 of February 2023 (7), at 00 and 12 UTC.
N_HOURS = (8 + 7) * 2


def _setup(**kw) -> SiteSetup:
    return dataclasses.replace(
        TIMAU,
        region="testbox",
        static_region="testbox",
        first_month="2023-01",
        last_month="2023-02",
        hours=HOURS,
        **kw,
    )


def _write_box(root: Path, *, fields=None, orography_m=1300.0) -> Path:
    times = HOURS.times(
        int(np.datetime64("2023-01-01", "s").astype(np.int64)),
        int(np.datetime64("2023-03-01", "s").astype(np.int64)),
    ).astype("datetime64[s]")
    pl = root / "era5" / "pl" / "testbox"
    cut = np.datetime64("2023-02-01", "s")
    for name, sel in (("2023-01.zarr", times < cut), ("2023-02.zarr", times >= cut)):
        write_pl_store(pl / name, times=times[sel], lat=LAT, lon=LON, levels=LEVELS_37,
                       fields=fields)  # fmt: skip
    write_static_store(root / "era5" / "static" / "testbox" / "2023-01-01.zarr", lat=LAT,
                       lon=LON, orography_m=orography_m)  # fmt: skip
    return root


@pytest.fixture(scope="module")
def std_box(tmp_path_factory):
    root = _write_box(tmp_path_factory.mktemp("std"))
    return {r.variant: r for r in paper_results(_setup(), data_root=root)}


def _by_variant(results: dict, **axes):
    want = dataclasses.replace(VARIANT_GRID[0], **axes).name
    return results[want]


def test_every_variant_and_the_nearest_cell_sensitivity_give_one_result(std_box):
    assert sorted(std_box) == sorted([v.name for v in VARIANT_GRID] + [NEAREST_CELL])
    assert [r.status for r in std_box.values()].count("gating") == 1
    for r in std_box.values():
        assert r.site == "timau"
        assert r.target == {"median": 0.79}
        assert r.tolerance == {"abs": 0.03, "on": ["median"]}
        assert r.statistics["hours"] == N_HOURS
        assert {"median", "q1", "q3", "masked_levels"} <= set(r.statistics)
        # The seasonal pattern and the sampling spread come with every result.
        assert {"median_month_01", "median_month_02", "p95"} <= set(r.statistics)
        assert "median_month_03" not in r.statistics
        assert {"median_days_1_9_17_25", "median_days_5_13_21_29"} <= set(r.statistics)
        assert r.statistics["hours_dropped_nonfinite"] == 0


#: Each axis value and the physics settings it must map to, written out by hand.
FORM_SETTINGS = {
    "printed_1000": {"m_form": "dtheta", "theta_p0_hpa": 1000.0},
    "bi": {"m_form": "dtdz", "theta_p0_hpa": 1000.0},
    "printed_100": {"m_form": "dtheta", "theta_p0_hpa": 100.0},
}
SIGN_A3 = {"research": (-192.347, -57.784), "opposite": (192.347, 57.784)}


def test_each_variant_maps_onto_the_physics_settings_it_names(std_box):
    for v in VARIANT_GRID:
        s = std_box[v.name].settings
        model = s["model"]
        assert model["kind"] == "tatarskii"
        assert model["a"] == 79e-6
        assert model["gamma"] == 9.8e-3
        for key, value in FORM_SETTINGS[v.form].items():
            assert model[key] == value, (v.name, key)
        tropo, strato = SIGN_A3[v.sign]
        assert (model["troposphere"]["a3"], model["stratosphere"]["a3"]) == (tropo, strato)
        assert (model["troposphere"]["a1"], model["troposphere"]["a2"]) == (0.362, 16.728)
        assert (model["stratosphere"]["a1"], model["stratosphere"]["a2"]) == (0.757, 13.819)
        assert s["seeing"]["wavelength"] == pytest.approx({500: 5e-7, 550: 5.5e-7}[v.wavelength_nm])
        assert (s["seeing"]["form"], s["seeing"]["coeff"]) == ("fwhm", 0.98)
        assert s["mask_underground"] is v.mask
        assert s["rule"]["rule"] == "priyatikanto_cubic"
        assert s["rule"]["cubic_to"] == v.cubic_to
        assert (s["rule"]["bottom_hpa"], s["rule"]["top_hpa"], s["rule"]["step_hpa"]) == (
            1000.0,
            10.0,
            5.0,
        )
    nearest = std_box[NEAREST_CELL].settings
    assert nearest["rule"] == {
        "rule": "nearest",
        "vertical": "linear in pressure",
        "bottom_hpa": 1000.0,
        "top_hpa": 10.0,
        "step_hpa": 5.0,
    }
    assert nearest["mask_underground"] is True
    assert nearest["model"] == std_box[VARIANT_GRID[0].name].settings["model"]


def test_theta_referenced_to_100_hpa_scales_seeing_by_a_fixed_factor(std_box):
    # θ ∝ P₀^0.286, so ∂θ/∂h and M scale by 0.1^0.286 and Cₙ² by 0.1^0.572; seeing goes
    # as J^(3/5): every hour, and so the median, by 0.1^0.3432 = 0.453 73.
    for sign, lam, mask, cubic in [("research", 500, True, "native"),
                                   ("opposite", 550, False, "target")]:  # fmt: skip
        kw = dict(sign=sign, wavelength_nm=lam, mask=mask, cubic_to=cubic)
        a = _by_variant(std_box, form="printed_100", **kw).statistics["median"]
        b = _by_variant(std_box, form="printed_1000", **kw).statistics["median"]
        assert a / b == pytest.approx(0.453733, rel=1e-5)


def test_550_nm_seeing_is_0_9811_of_500_nm_seeing(std_box):
    a = _by_variant(std_box, wavelength_nm=550).statistics
    b = _by_variant(std_box, wavelength_nm=500).statistics
    for k in ("median", "q1", "q3"):
        assert a[k] / b[k] == pytest.approx(0.98112, rel=1e-5)


def test_levels_under_the_interpolated_model_ground_are_masked_and_counted(std_box):
    # 1300 m lies between 870 hPa (1267.6 m, masked) and 865 hPa (1315.0 m) on the 5 hPa
    # steps of the standard atmosphere: 27 levels masked in every hour.
    on = _by_variant(std_box, mask=True).statistics
    off = _by_variant(std_box, mask=False).statistics
    assert on["masked_levels"] == 27 * N_HOURS
    assert off["masked_levels"] == 0
    assert on["median"] <= off["median"]  # dropping slabs never adds turbulence


def test_the_sign_of_the_gradient_term_is_moot_in_an_isothermal_column(tmp_path):
    def isothermal(t, p, la, lo):
        return 250.0 + 0.0 * (t + p + la + lo)

    root = _write_box(tmp_path, fields={"t": isothermal})
    res = {r.variant: r for r in paper_results(_setup(), data_root=root)}
    for form in FORM_SETTINGS:
        a = _by_variant(res, form=form, sign="research").statistics
        b = _by_variant(res, form=form, sign="opposite").statistics
        assert a["median"] == pytest.approx(b["median"], rel=1e-12)


def test_the_printed_sign_shrinks_the_outer_scale_where_temperature_falls(tmp_path):
    # T falling 5 K/km all the way up: §4.4's −192.347·∂T/∂z raises the exponent by
    # 0.96 in the troposphere; the printed sign lowers it by as much, so every slab's
    # Cₙ² and the seeing come out smaller.
    def falling(t, p, la, lo):
        from astroseeing.synthetic import std_atmosphere_height

        return 300.0 - 0.005 * std_atmosphere_height(p) + 0.0 * (t + la + lo)

    root = _write_box(tmp_path, fields={"t": falling})
    res = {r.variant: r for r in paper_results(_setup(), data_root=root)}
    for form in FORM_SETTINGS:
        a = _by_variant(res, form=form, sign="research").statistics["median"]
        b = _by_variant(res, form=form, sign="opposite").statistics["median"]
        assert b < 0.5 * a


@settings(
    max_examples=4, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(low=st.floats(0.0, 1500.0), rise=st.floats(1.0, 1500.0))
def test_a_higher_model_ground_masks_no_fewer_levels_and_never_adds_seeing(tmp_path, low, rise):
    def medians_and_masked(oro, where):
        root = _write_box(tmp_path / where, orography_m=oro)
        r = _by_variant({x.variant: x for x in paper_results(_setup(), data_root=root)})
        return r.statistics["median"], r.statistics["masked_levels"]

    tag = f"{low:.3f}-{rise:.3f}"
    m_low, n_low = medians_and_masked(low, f"low-{tag}")
    m_high, n_high = medians_and_masked(low + rise, f"high-{tag}")
    assert n_high >= n_low
    assert m_high <= m_low + 1e-12


def test_a_variant_outside_the_grid_is_refused():
    with pytest.raises(ValueError, match="form"):
        dataclasses.replace(VARIANT_GRID[0], form="printed_10")


# --- the golden file ------------------------------------------------------------------------------

GOLDEN = Path(__file__).parent / "golden" / "priyatikanto2026.json"


@pytest.mark.data
def test_the_golden_file_recomputes_from_the_nas_stores():
    paper, recorded = load_golden(GOLDEN)
    assert paper == "priyatikanto2026"
    assert len(recorded) == 49
    assert [r.status for r in recorded].count("gating") == 1
    assert check_golden(GOLDEN, paper_results()) == []
