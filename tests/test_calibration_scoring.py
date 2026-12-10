"""Scoring and the gated checks (ticket #120; D58 item 8, D68, D107; spec #108
Implementation Decision 6).

Each statistic is checked against values worked by hand on a four-Night case; the gated
checks at, just under and just over their limits; the seven-check and three-check sets.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import pytest
from calibration_world import matched_set, night_of

from astroseeing.calibration.scoring import (
    CheckResult,
    GatedCheck,
    calibrate,
    compare,
    fraction_below,
    gate,
    gated_checks,
    iqr_ratio,
    judge,
    quartiles,
    score_set,
)
from astroseeing.physics.optics import j_from_seeing, seeing_arcsec

# --- each statistic by hand ------------------------------------------------------------

MODEL = [1.0, 2.0, 2.0, 4.0]
MEASURED = [1.0, 1.0, 3.0, 2.0]


def test_bias_rmse_and_pearson_by_hand():
    c = compare(MODEL, MEASURED)
    assert c["n"] == 4
    assert c["bias"] == pytest.approx(0.5)  # mean of 0, 1, -1, 2
    assert c["rmse"] == pytest.approx(1.5**0.5)  # (0 + 1 + 1 + 4) / 4
    # deviations (-1.25, -.25, -.25, 1.75) and (-.75, -.75, 1.25, .25):
    # 1.25 / sqrt(4.75 * 2.75)
    assert c["pearson"] == pytest.approx(1.25 / (4.75 * 2.75) ** 0.5)


def test_spearman_with_ties_uses_average_ranks():
    # ranks (1, 2.5, 2.5, 4) and (1.5, 1.5, 4, 3): 2.25 / sqrt(4.5 * 4.5) = 0.5
    assert compare(MODEL, MEASURED)["spearman"] == pytest.approx(0.5)


def test_the_constant_baseline_rmse_is_of_the_constant_against_measured():
    # (0.5² + 0.5² + 1.5² + 0.5²) / 4 = 0.75
    assert compare(MODEL, MEASURED, baseline=1.5)["baseline_rmse"] == pytest.approx(0.75**0.5)
    assert compare(MODEL, MEASURED)["baseline_rmse"] is None


def test_correlations_are_undefined_not_zero_without_spread():
    c = compare([1.0, 1.0, 1.0], [0.5, 0.9, 1.2])
    assert c["pearson"] is None and c["spearman"] is None
    assert compare([1.0], [2.0])["pearson"] is None
    empty = compare([], [])
    assert empty["n"] == 0 and empty["bias"] is None and empty["rmse"] is None


def test_quartiles_and_the_iqr_ratio_by_hand():
    # numpy's linear rule: [1, 2, 2, 4] -> 1.75, 2, 2.5; [1, 1, 2, 3] -> 1, 1.5, 2.25
    assert quartiles(MODEL) == pytest.approx((1.75, 2.0, 2.5))
    assert quartiles(MEASURED) == pytest.approx((1.0, 1.5, 2.25))
    assert iqr_ratio(MODEL, MEASURED) == pytest.approx(0.75 / 1.25)
    assert iqr_ratio(MODEL, [2.0, 2.0, 2.0, 2.0]) is None  # measured IQR 0


def test_fraction_below_each_threshold_is_strict():
    assert fraction_below([0.5, 0.7, 0.8, 1.2]) == {"0.6": 0.25, "0.8": 0.5, "1.0": 0.75}
    assert fraction_below([]) == {"0.6": None, "0.8": None, "1.0": None}


# --- calibrated sets and a whole site's score ------------------------------------------

J1 = float(j_from_seeing(1.0))


def test_calibrate_applies_k_and_the_ground_layer_term_in_j():
    """J_cal = K·b + x·g per hour, the nightly median taken in J, then seeing."""
    b = [J1, J1, 2 * J1, 2 * J1]
    ms = matched_set("paranal", [night_of(dt.date(2023, 3, 1), b, b)], quantity="total_seeing")
    cs = calibrate(ms, k=2.0, option="constant", x=0.5 * J1)
    expected_j = np.median([2.5 * J1, 2.5 * J1, 4.5 * J1, 4.5 * J1])
    assert cs.model[0] == pytest.approx(float(seeing_arcsec(expected_j)))
    assert cs.hourly_model == pytest.approx(seeing_arcsec(np.array([2.5, 2.5, 4.5, 4.5]) * J1))
    # MASS seeing never takes a ground-layer term
    mass = matched_set("paranal", [night_of(dt.date(2023, 3, 1), b, b)], "mass_seeing_1km")
    with pytest.raises(ValueError, match="ground-layer"):
        calibrate(mass, k=2.0, option="constant", x=0.5 * J1)


def test_score_set_reports_nights_hours_coverage_and_bias_by_season_and_year():
    nights = [dt.date(2023, 1, 10), dt.date(2023, 7, 10), dt.date(2025, 7, 10)]
    # model 1″ every hour; measured 0.7″, 1.1″ and 1.3″ Nights: biases 0.3, -0.1, -0.3
    sets = [
        night_of(d, [J1] * 5, [float(j_from_seeing(s))] * 5)
        for d, s in zip(nights, (0.7, 1.1, 1.3), strict=True)
    ]
    cs = calibrate(matched_set("paranal", sets, "total_seeing"), k=1.0)
    s = score_set(cs, baseline=1.0)
    assert (s["nights"], s["hours"]) == (3, 15)
    assert s["coverage"]["hours"]["matched"] == 15
    assert s["nightly"]["bias"] == pytest.approx(-0.1 / 3)
    assert s["nightly"]["baseline_rmse"] == pytest.approx((0.19 / 3) ** 0.5)
    assert s["hourly"]["n"] == 15
    assert s["hourly"]["bias"] == pytest.approx(-0.1 / 3)
    assert s["bias_by_season"] == pytest.approx({"DJF": 0.3, "JJA": -0.2})
    assert s["bias_by_year"] == pytest.approx({"2023": 0.1, "2025": -0.3})
    assert s["model"]["quartiles"] == pytest.approx((1.0, 1.0, 1.0))
    assert s["measured"]["quartiles"] == pytest.approx((0.9, 1.1, 1.2))
    assert s["iqr_ratio"] == pytest.approx(0.0, abs=1e-9)
    assert s["measured"]["fraction_below"] == pytest.approx(
        {"0.6": 0.0, "0.8": 1 / 3, "1.0": 1 / 3}
    )


# --- the gated checks -------------------------------------------------------------------


def test_the_full_plan_has_seven_checks_and_the_fallback_three_provisional():
    full = gated_checks("full")
    assert [(c.site, c.kind, c.limit) for c in full.checks] == [
        ("paranal", "mass", 0.10),
        ("san_pedro_martir", "mass", 0.10),
        ("mauna_kea_13n", "mass", 0.10),
        ("paranal", "total", 0.15),
        ("la_silla", "total", 0.15),
        ("san_pedro_martir", "total", 0.15),
        ("mauna_kea_13n", "total", 0.15),
    ]
    assert full.provisional is False
    fallback = gated_checks("no_tmt")
    assert [(c.site, c.kind, c.limit) for c in fallback.checks] == [
        ("paranal", "mass", 0.10),
        ("paranal", "total", 0.15),
        ("la_silla", "total", 0.15),
    ]
    assert fallback.provisional is True
    with pytest.raises(ValueError):
        gated_checks("another")


@pytest.mark.parametrize(
    ("kind", "limit"),
    [("mass", 0.10), ("total", 0.15)],
)
@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_each_check_at_just_under_and_just_over_its_limit(kind, limit, sign):
    check = GatedCheck("paranal", kind, limit)
    assert judge(check, sign * limit, (sign * limit, sign * limit), nights=10).passed
    assert judge(check, sign * (limit - 1e-6), (0.0, 0.0), nights=10).passed
    assert not judge(check, sign * (limit + 1e-6), (0.0, 0.0), nights=10).passed


def test_interval_crosses_the_limit_is_said_where_it_does():
    check = GatedCheck("paranal", "total", 0.15)
    assert judge(check, 0.12, (0.08, 0.17), nights=10).crosses_limit
    assert judge(check, -0.12, (-0.17, -0.08), nights=10).crosses_limit
    assert judge(check, 0.20, (0.14, 0.25), nights=10).crosses_limit  # a fail too
    assert not judge(check, 0.05, (-0.02, 0.11), nights=10).crosses_limit
    assert not judge(check, 0.05, (0.0, 0.15), nights=10).crosses_limit  # touches only


def test_a_check_with_no_scored_night_fails_with_no_data():
    r = judge(GatedCheck("la_silla", "total", 0.15), None, None, nights=0)
    assert r == CheckResult(
        check=GatedCheck("la_silla", "total", 0.15),
        nights=0,
        bias=None,
        interval=None,
        passed=False,
        crosses_limit=False,
        status="no_scored_nights",
    )


def held_out_set(site, quantity, bias, n=21, year=2022):
    """A held-out calibrated set whose every Night is off by ``bias`` arcsec."""
    nights = [dt.date(year, 3, 1) + dt.timedelta(days=i) for i in range(n)]
    ns = [
        night_of(d, [float(j_from_seeing(1.0 + bias))] * 4, [J1] * 4, role="held_out")
        for d in nights
    ]
    return calibrate(matched_set(site, ns, quantity, role="held_out"), k=1.0)


SOURCES = {
    "paranal": "eso",
    "la_silla": "eso",
    "san_pedro_martir": "tmt",
    "mauna_kea_13n": "tmt",
}


def test_all_seven_must_pass_and_mass_seeing_is_read_at_each_sources_split():
    sets = [
        held_out_set("paranal", "mass_seeing_1km", 0.05),
        held_out_set("paranal", "mass_seeing_0.5km", 0.5),  # a sensitivity, not gated
        held_out_set("san_pedro_martir", "mass_seeing_0.5km", -0.09, year=2006),
        held_out_set("mauna_kea_13n", "mass_seeing_0.5km", 0.02, year=2007),
        held_out_set("paranal", "total_seeing", 0.1),
        held_out_set("la_silla", "total_seeing", -0.14),
        held_out_set("san_pedro_martir", "total_seeing", 0.0, year=2006),
        held_out_set("mauna_kea_13n", "total_seeing", 0.149, year=2007),
    ]
    g = gate(sets, plan="full", sources=SOURCES, resamples=50)
    assert [r.passed for r in g.results] == [True] * 7
    assert g.passed and not g.provisional
    assert g.results[0].bias == pytest.approx(0.05, abs=1e-9)
    # one fail anywhere fails the gate
    sets[5] = held_out_set("la_silla", "total_seeing", -0.16)
    g = gate(sets, plan="full", sources=SOURCES, resamples=50)
    assert [r.passed for r in g.results] == [True] * 4 + [False] + [True] * 2
    assert not g.passed


def test_the_fallback_gate_is_three_checks_and_provisional():
    sets = [
        held_out_set("paranal", "mass_seeing_1km", 0.05),
        held_out_set("paranal", "total_seeing", 0.1),
        held_out_set("la_silla", "total_seeing", 0.0, year=2021),
    ]
    g = gate(sets, plan="no_tmt", sources=SOURCES, resamples=50)
    assert len(g.results) == 3 and g.passed and g.provisional
    # a missing site fails its check instead of vanishing
    g = gate(sets[:2], plan="no_tmt", sources=SOURCES, resamples=50)
    assert [r.status for r in g.results] == ["judged", "judged", "no_scored_nights"]
    assert not g.passed


def test_the_gate_interval_is_a_block_bootstrap_of_the_mean_bias():
    rng = np.random.default_rng(3)
    nights = [dt.date(2022, 1, 1) + dt.timedelta(days=i) for i in range(70)]
    biases = rng.normal(0.05, 0.2, len(nights))
    ns = [
        night_of(d, [float(j_from_seeing(1.0 + b))] * 4, [J1] * 4, role="held_out")
        for d, b in zip(nights, biases, strict=True)
    ]
    cs = calibrate(matched_set("paranal", ns, "total_seeing", role="held_out"), k=1.0)
    a = gate([cs], plan="no_tmt", sources=SOURCES, resamples=200, seed=7).results[1]
    b = gate([cs], plan="no_tmt", sources=SOURCES, resamples=200, seed=7).results[1]
    assert a.interval == b.interval
    lo, hi = a.interval
    assert lo < a.bias < hi
    assert a.bias == pytest.approx(float(np.mean(biases)), abs=1e-9)
