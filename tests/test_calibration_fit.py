"""The fit: stage 1 (K on MASS seeing) and stage 2 (one ground-layer number on DIMM
total), through their public calls (ticket #119; D58 items 4 and 5, D68, D106).

Seam 1 of spec #108: matched sets in memory with K and the ground-layer number planted
(measured = K·b + x·g). Most sets are built straight from matching's public result
types, so that many Nights cost nothing; one test goes through ``build_matched_set``.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
from pathlib import Path

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from astroseeing.calibration.fit import (
    FitSettings,
    HeldOutNight,
    evaluate,
    fit_ground_layer,
    fit_k,
)
from astroseeing.calibration.matching import (
    MatchedHour,
    MatchedNight,
    MatchedSet,
    MatchSettings,
    MeasuredSamples,
    ModelSeries,
    SitePosition,
    UnknownNight,
    build_matched_set,
)
from astroseeing.calibration.split import SPLIT_FILE, load_split
from astroseeing.physics.calibration import j_scale_for_seeing_ratio
from astroseeing.physics.groundlayer import relocated_integral_above
from astroseeing.physics.integrate import integral_above
from astroseeing.physics.optics import j_from_seeing, seeing_arcsec

SPLIT = load_split()
FAST = FitSettings(resamples=50)
J1 = float(j_from_seeing(1.0))  # J of 1″ seeing, ~1e-13 m^(1/3)

POSITIONS = {
    "paranal": SitePosition("paranal", -24.63, -70.40),
    "la_silla": SitePosition("la_silla", -29.25, -70.73),
    "cerro_armazones": SitePosition("cerro_armazones", -24.58, -70.18),
    "cerro_tolar": SitePosition("cerro_tolar", -21.96, -70.10),
    "cerro_tolonchar": SitePosition("cerro_tolonchar", -23.93, -67.98),
}


def hours_of(night: dt.date, n: int) -> list[dt.datetime]:
    nxt = night + dt.timedelta(days=1)
    return [dt.datetime(nxt.year, nxt.month, nxt.day, 2 + i, tzinfo=dt.UTC) for i in range(n)]


def night_of(night: dt.date, model_j, measured_j, role: str = "fit") -> MatchedNight:
    """A Night from its matched hours' model and measured J; scored with 4 or more."""
    hours = hours_of(night, len(model_j))
    matched = tuple(
        MatchedHour(h, float(m), float(o), 12, float(o), float(o))
        for h, m, o in zip(hours, model_j, measured_j, strict=True)
    )
    scored = len(matched) >= 4
    return MatchedNight(
        night=night,
        role=role,
        dark_hours=tuple(hours),
        hours_with_samples=len(hours),
        hours_with_value=len(hours),
        matched=matched,
        unmatched=(),
        status="scored" if scored else "too_few_matched_hours",
        model_median_j=float(np.median(model_j)) if scored else None,
        measured_median_j=float(np.median(measured_j)) if scored else None,
        samples={"usable": 12 * len(hours), "nonpositive": 0, "invalid": {}},
    )


def matched_set(site: str, nights: list[MatchedNight], quantity: str = "q") -> MatchedSet:
    return MatchedSet(
        site=POSITIONS[site],
        quantity=quantity,
        source="synthetic",
        role="fit",
        settings=MatchSettings(),
        nights=tuple(nights),
        sample_counts={},
    )


def fit_nights(site: str, n: int = 20) -> list[dt.date]:
    """``n`` Nights of a site in its fit years (D58 item 4)."""
    years = {"cerro_armazones": 2006, "cerro_tolar": 2007, "cerro_tolonchar": 2006}
    start = dt.date(years.get(site, 2023), 3, 1)
    return [start + dt.timedelta(days=3 * i) for i in range(n)]


def planted(
    site: str,
    rng: np.random.Generator,
    *,
    k: float,
    x: float = 0.0,
    unit=None,
    n: int = 20,
    hours: int = 6,
    nights: list[dt.date] | None = None,
):
    """A fit-set matched set whose measured J is exactly K·b + x·g, with b in J and g
    from ``unit`` (an array of shape (n, hours); None: no ground-layer term). Returns
    the set and the unit series as a ``ModelSeries`` (None without one)."""
    nights = nights or fit_nights(site, n)
    b = J1 * rng.lognormal(0.0, 0.5, (len(nights), hours))
    g = np.zeros_like(b) if unit is None else unit
    ns = [night_of(d, b[i], k * b[i] + x * g[i]) for i, d in enumerate(nights)]
    units = None
    if unit is not None:
        times = [
            np.datetime64(h.replace(tzinfo=None), "s") for d in nights for h in hours_of(d, hours)
        ]
        units = ModelSeries(site, np.array(times, "datetime64[s]"), g.ravel())
    return matched_set(site, ns), units


def four_fit_sites(rng, **kw):
    return [
        planted(s, rng, **kw)[0]
        for s in ("paranal", "cerro_armazones", "cerro_tolar", "cerro_tolonchar")
    ]


# --- refusal -------------------------------------------------------------------------


def one_night_set(site: str, night: dt.date) -> MatchedSet:
    return matched_set(site, [night_of(night, [J1] * 6, [J1] * 6)])


@pytest.mark.parametrize(
    ("site", "night", "error"),
    [
        ("paranal", dt.date(2022, 7, 1), HeldOutNight),
        ("la_silla", dt.date(2024, 1, 31), HeldOutNight),
        ("paranal", dt.date(2019, 7, 1), UnknownNight),
        ("cerro_armazones", dt.date(2008, 1, 1), UnknownNight),
    ],
)
def test_one_refused_night_stops_both_stages_with_no_number(site, night, error):
    rng = np.random.default_rng(1)
    good = four_fit_sites(rng, k=3.0)
    bad = one_night_set(site, night)
    if site in {s.site.name for s in good}:  # the refused Night joins that site's set
        i = next(i for i, s in enumerate(good) if s.site.name == site)
        good[i] = dataclasses.replace(good[i], nights=(*good[i].nights, *bad.nights))
    else:
        good.append(bad)
    for call in (
        lambda: fit_k(good, split=SPLIT, settings=FAST),
        lambda: fit_ground_layer(good, option="constant", k=3.0, split=SPLIT, settings=FAST),
        # checked before anything else: the missing unit series is never looked at
        lambda: fit_ground_layer(good, option="relocation", k=3.0, split=SPLIT, settings=FAST),
        lambda: evaluate(good, k=3.0, split=SPLIT),
    ):
        with pytest.raises(error, match=rf"{site}.*{night.isoformat()}"):
            call()


def test_a_held_out_night_that_is_not_scored_is_refused_too():
    rng = np.random.default_rng(2)
    sets = four_fit_sites(rng, k=3.0)
    unscored = night_of(dt.date(2022, 7, 1), [J1] * 3, [J1] * 3)  # 3 hours: not scored
    sets[0] = dataclasses.replace(sets[0], nights=(*sets[0].nights, unscored))
    with pytest.raises(HeldOutNight):
        fit_k(sets, split=SPLIT, settings=FAST)


def with_plan(tmp_path: Path, plan: str) -> Path:
    path = tmp_path / "split.yaml"
    path.write_text(SPLIT_FILE.read_text().replace("\nin_force: full\n", f"\nin_force: {plan}\n"))
    return path


def test_switching_to_the_fallback_plan_changes_which_nights_are_refused(tmp_path):
    rng = np.random.default_rng(3)
    paranal, _ = planted("paranal", rng, k=3.0)
    may_2021 = [dt.date(2021, 5, 1) + dt.timedelta(days=i) for i in range(10)]
    la_silla_2021, _ = planted("la_silla", rng, k=3.0, nights=may_2021)
    fallback = load_split(with_plan(tmp_path, "no_tmt"))
    assert fit_k([paranal, la_silla_2021], split=SPLIT, settings=FAST).number == pytest.approx(3.0)
    with pytest.raises(HeldOutNight, match=r"la_silla.*2021-05-01"):
        fit_k([paranal, la_silla_2021], split=fallback, settings=FAST)
    armazones, _ = planted("cerro_armazones", rng, k=3.0)
    with pytest.raises(UnknownNight, match="cerro_armazones"):
        fit_k([paranal, armazones], split=fallback, settings=FAST)
    # and the result records the plan and the file's hash it was fitted under
    result = fit_k([paranal], split=fallback, settings=FAST)
    assert (result.split["plan"], result.split["sha256"]) == ("no_tmt", fallback.sha256)


# --- planted numbers -----------------------------------------------------------------


def test_planted_k_is_recovered_with_zero_bias():
    sets = four_fit_sites(np.random.default_rng(4), k=4.7)
    result = fit_k(sets, split=SPLIT, settings=FAST)
    assert result.number == pytest.approx(4.7, rel=1e-6)
    assert abs(result.bias) < 1e-9
    assert result.bound_binds is False
    assert result.interval == pytest.approx((4.7, 4.7), rel=1e-6)


@pytest.mark.parametrize("option", ["constant", "relocation", "w71"])
def test_planted_ground_layer_number_is_recovered_with_zero_bias(option):
    rng = np.random.default_rng(5)
    sites = ("paranal", "la_silla", "cerro_armazones", "cerro_tolar", "cerro_tolonchar")
    k = 4.7
    if option == "constant":
        x = 0.4 * J1  # G, in m^(1/3)
        made = [planted(s, rng, k=k, x=x, unit=np.ones((20, 6))) for s in sites]
        units = None
    else:
        x = 2.5  # a multiplier on the unit series
        made = [planted(s, rng, k=k, x=x, unit=J1 * rng.uniform(0.05, 0.6, (20, 6))) for s in sites]
        units = {u.site: u for _, u in made}
    sets = [m for m, _ in made]
    result = fit_ground_layer(sets, option=option, k=k, units=units, split=SPLIT, settings=FAST)
    assert result.number == pytest.approx(x, rel=1e-6)
    assert abs(result.bias) < 1e-9
    assert result.bound_binds is False
    assert (result.stage, result.option, result.k) == (2, option, k)


def test_relocation_is_fitted_on_its_own_base_series():
    """An observer 300 m above the cell ground. Measured = K × D7's total J. Fitted on
    the relocation base (J above max(observer, ground + 1 km)) with the unit series
    (J of the kilometre above the ground), x = K. Fitted on J above the observer, the
    kilometre's lower 300 m is counted twice and x comes out below K."""
    rng = np.random.default_rng(6)
    k, ground, observer = 3.0, 2000.0, 2300.0
    z_bot = np.arange(1500.0, 20000.0, 250.0)
    z_top = z_bot + 250.0
    nights = fit_nights("paranal", 12)
    cn2 = 1e-17 * rng.lognormal(0.0, 1.0, (len(nights), 6, z_bot.size))
    j_free, j_gl = relocated_integral_above(
        np.array([observer]), cn2, z_bot, z_top, np.full(cn2.shape[:2], ground)
    )
    base, unit = j_free[..., 0], j_gl
    above_observer = integral_above(np.array([observer]), cn2, z_bot, z_top)[..., 0]
    measured = k * (base + unit)  # K × D7's J(h)
    times = [np.datetime64(h.replace(tzinfo=None), "s") for d in nights for h in hours_of(d, 6)]
    units = {"paranal": ModelSeries("paranal", np.array(times, "datetime64[s]"), unit.ravel())}

    def fit_on(b):
        sets = [
            matched_set("paranal", [night_of(d, b[i], measured[i]) for i, d in enumerate(nights)])
        ]
        return fit_ground_layer(
            sets, option="relocation", k=k, units=units, split=SPLIT, settings=FAST
        )

    assert fit_on(base).number == pytest.approx(k, rel=1e-6)
    wrong = fit_on(above_observer).number
    assert wrong < k * 0.99


def test_stage_1_equals_its_closed_form():
    """K^(3/5) = (mean over sites of mean measured) ÷ (mean over sites of mean model at
    K = 1), with nightly medians in seeing; on data no K fits exactly."""
    rng = np.random.default_rng(7)
    sets = []
    for s, n in (
        ("paranal", 30),
        ("cerro_armazones", 8),
        ("cerro_tolar", 15),
        ("cerro_tolonchar", 4),
    ):
        nights = fit_nights(s, n)
        b = J1 * rng.lognormal(0, 0.5, (n, 5))
        o = J1 * rng.lognormal(0.7, 0.6, (n, 5))
        sets.append(matched_set(s, [night_of(d, b[i], o[i]) for i, d in enumerate(nights)]))
    measured = np.mean([np.mean([n.measured_median for n in m.nights]) for m in sets])
    model = np.mean([np.mean([n.model_median for n in m.nights]) for m in sets])
    result = fit_k(sets, split=SPLIT, settings=FAST)
    assert result.number == pytest.approx(j_scale_for_seeing_ratio(measured / model), rel=1e-9)
    assert abs(result.bias) < 1e-9


def test_doubling_one_sites_nights_leaves_the_number_unchanged():
    rng = np.random.default_rng(8)
    sets = []
    for s in ("paranal", "la_silla", "cerro_tolar"):
        nights = fit_nights(s, 12)
        b = J1 * rng.lognormal(0, 0.5, (12, 6))
        g = J1 * rng.uniform(0.0, 0.5, (12, 6))
        o = 3.0 * b + 0.8 * g + J1 * rng.uniform(0.0, 0.5, (12, 6))  # no exact fit
        sets.append(matched_set(s, [night_of(d, b[i], o[i]) for i, d in enumerate(nights)]))
    doubled = [dataclasses.replace(sets[0], nights=sets[0].nights * 2), *sets[1:]]
    assert fit_k(doubled, split=SPLIT, settings=FAST).number == pytest.approx(
        fit_k(sets, split=SPLIT, settings=FAST).number, rel=1e-12
    )
    gl = [
        fit_ground_layer(v, option="constant", k=2.0, split=SPLIT, settings=FAST).number
        for v in (sets, doubled)
    ]
    assert gl[0] == pytest.approx(gl[1], rel=1e-12)


def test_the_bound_holds_x_at_zero_and_reports_the_remaining_bias(caplog):
    """Measured below K·b alone: zero bias would need x < 0."""
    rng = np.random.default_rng(9)
    sets = [planted(s, rng, k=2.0)[0] for s in ("paranal", "la_silla")]
    result = fit_ground_layer(sets, option="constant", k=3.0, split=SPLIT, settings=FAST)
    assert result.number == 0.0
    assert result.bound_binds is True
    remaining = evaluate(sets, k=3.0, split=SPLIT).bias
    assert remaining > 0.05
    assert result.bias == pytest.approx(remaining, rel=1e-12)
    assert result.interval == (0.0, 0.0)
    assert "bound" in caplog.text


# --- the bias: monotonic, and the `none` option --------------------------------------


@st.composite
def small_sets(draw):
    sites = draw(
        st.sampled_from([("paranal",), ("paranal", "la_silla"), ("cerro_tolar", "la_silla")])
    )
    seed = draw(st.integers(0, 2**32 - 1))
    rng = np.random.default_rng(seed)
    out, units = [], {}
    for s in sites:
        n = draw(st.integers(1, 5))
        h = draw(st.integers(4, 7))
        nights = fit_nights(s, n)
        b = J1 * rng.lognormal(0, 1.0, (n, h))
        g = J1 * rng.uniform(0, 1.0, (n, h))
        o = J1 * rng.lognormal(0, 1.0, (n, h))
        out.append(matched_set(s, [night_of(d, b[i], o[i]) for i, d in enumerate(nights)]))
        times = [np.datetime64(t.replace(tzinfo=None), "s") for d in nights for t in hours_of(d, h)]
        units[s] = ModelSeries(s, np.array(times, "datetime64[s]"), g.ravel())
    return out, units


positive = st.floats(0.0, 50.0, allow_nan=False)


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(data=small_sets(), k=st.tuples(positive, positive), x=st.tuples(positive, positive))
def test_the_bias_never_decreases_as_k_or_x_grows(data, k, x):
    sets, units = data
    k1, k2 = sorted(k)
    x1, x2 = sorted(x)
    assert evaluate(sets, k=k1, split=SPLIT).bias <= evaluate(sets, k=k2, split=SPLIT).bias
    for option, scale, u in (
        ("constant", J1, None),
        ("relocation", 1.0, units),
        ("w71", 1.0, units),
    ):
        lo = evaluate(sets, k=k1, option=option, x=x1 * scale, units=u, split=SPLIT).bias
        hi = evaluate(sets, k=k1, option=option, x=x2 * scale, units=u, split=SPLIT).bias
        assert lo <= hi


def test_none_is_evaluated_by_hand():
    """Two sites; the bias is the mean over sites of each site's mean nightly bias."""
    a = matched_set(
        "paranal",
        [
            night_of(dt.date(2023, 3, 1), [J1] * 4, [float(j_from_seeing(0.5))] * 4),
            night_of(dt.date(2023, 3, 2), [J1] * 4, [float(j_from_seeing(0.7))] * 4),
        ],
    )
    b = matched_set(
        "la_silla", [night_of(dt.date(2023, 3, 1), [J1] * 4, [float(j_from_seeing(1.2))] * 4)]
    )
    e = evaluate([a, b], k=1.0, split=SPLIT)
    # paranal: (0.5 + 0.3) / 2 = 0.4; la_silla: -0.2; mean 0.1
    assert e.bias == pytest.approx(0.1, abs=1e-12)
    assert e.site_bias == pytest.approx({"paranal": 0.4, "la_silla": -0.2}, abs=1e-12)
    assert e.nights_per_site == {"paranal": 2, "la_silla": 1}
    with pytest.raises(ValueError, match="none"):
        fit_ground_layer([a, b], option="none", k=1.0, split=SPLIT)


def test_the_model_median_is_recomputed_in_j_for_each_trial_number():
    """g is large in one hour only: the nightly median of K·b + x·g moves to another
    hour as x grows, which a median of b plus x·median(g) would miss."""
    night = night_of(dt.date(2023, 3, 1), [J1, J1, J1, 3 * J1], [J1] * 4)
    times = np.array([np.datetime64(h.replace(tzinfo=None), "s") for h in hours_of(night.night, 4)])
    units = {"paranal": ModelSeries("paranal", times, np.array([0.0, 0.0, 2 * J1, 0.0]))}
    sets = [matched_set("paranal", [night])]
    # x = 1: hourly K·b + x·g = J1, J1, 3 J1, 3 J1 -> median 2 J1
    e = evaluate(sets, k=1.0, option="relocation", x=1.0, units=units, split=SPLIT)
    assert e.bias == pytest.approx(float(seeing_arcsec(2 * J1)) - 1.0, rel=1e-12)


def test_a_unit_series_without_a_matched_hour_is_refused():
    rng = np.random.default_rng(10)
    m, u = planted("paranal", rng, k=3.0, x=1.0, unit=J1 * np.ones((20, 6)))
    short = ModelSeries("paranal", u.times[1:], u.j[1:])
    with pytest.raises(ValueError, match=r"paranal.*unit series"):
        fit_ground_layer([m], option="relocation", k=3.0, units={"paranal": short}, split=SPLIT)
    with pytest.raises(ValueError, match="paranal: no unit series"):
        fit_ground_layer([m], option="relocation", k=3.0, units={"la_silla": u}, split=SPLIT)


# --- bootstrap, comparisons, diagnostics ----------------------------------------------


def noisy_sets(seed: int = 11):
    """Five fit sites, two years at Paranal, a modest correlation and a model narrower
    than measured: no number fits every Night."""
    rng = np.random.default_rng(seed)
    out = []
    for s in ("paranal", "la_silla", "cerro_armazones", "cerro_tolar", "cerro_tolonchar"):
        nights = fit_nights(s, 40)
        if s == "paranal":
            nights += [dt.date(2025, 2, 1) + dt.timedelta(days=i) for i in range(30)]
        n = len(nights)
        common = rng.normal(0, 1, n)
        # in seeing, the model's log spread is ~0.24 and the measured ~0.54 (J^(3/5))
        b = J1 * np.exp(0.4 * common[:, None] + rng.normal(0, 0.05, (n, 6)))
        o = J1 * np.exp(
            1.0
            + 0.15 * common[:, None]
            + 0.9 * rng.normal(0, 1, (n, 1))
            + rng.normal(0, 0.05, (n, 6))
        )
        out.append(matched_set(s, [night_of(d, b[i], o[i]) for i, d in enumerate(nights)]))
    return out


def test_the_bootstrap_gives_the_same_interval_from_the_same_seed():
    sets = noisy_sets()
    a = fit_k(sets, split=SPLIT, settings=FAST)
    b = fit_k(sets, split=SPLIT, settings=FAST)
    c = fit_k(sets, split=SPLIT, settings=dataclasses.replace(FAST, seed=FAST.seed + 1))
    assert a.interval == b.interval
    assert a.interval != c.interval
    assert a.interval[0] < a.number < a.interval[1]
    assert a.seed == FAST.seed and a.settings["resamples"] == 50
    assert FitSettings().resamples == 1000 and FitSettings().percentiles == (5.0, 95.0)


def test_no_block_crosses_a_site_or_a_year():
    """Blocks are 7 calendar Nights from each site's first Night of the year in the
    set, an unscored first Night included; blocks with no scored Night are dropped."""
    dec_2023 = [dt.date(2023, 12, d) for d in range(20, 32)]
    jan_2025 = [dt.date(2025, 1, d) for d in range(1, 13)]
    unscored = {dt.date(2023, 12, 20), *(dt.date(2023, 12, d) for d in range(27, 32))}
    ns = [
        night_of(d, [J1] * (3 if d in unscored else 5), [J1] * (3 if d in unscored else 5))
        for d in dec_2023 + jan_2025
    ]
    other = matched_set("la_silla", [night_of(dt.date(2023, 12, 25), [J1] * 5, [J1] * 5)])
    result = fit_k([matched_set("paranal", ns), other], split=SPLIT, settings=FAST)
    for block in result.blocks:
        assert len({(block.site, d.year) for d in block.nights}) == 1
        assert all(0 <= (d - block.start).days < 7 for d in block.nights)
        assert block.nights  # only scored Nights, and never an empty block
    paranal_2023 = sorted(
        (b.start, b.nights) for b in result.blocks if b.site == "paranal" and b.year == 2023
    )
    # 2023-12-20 (unscored) starts the year's blocks; the block of 12-27..12-31 holds
    # only unscored Nights and is dropped
    assert paranal_2023 == [
        (dt.date(2023, 12, 20), tuple(dt.date(2023, 12, d) for d in range(21, 27)))
    ]
    starts_2025 = sorted(b.start for b in result.blocks if b.site == "paranal" and b.year == 2025)
    assert starts_2025 == [dt.date(2025, 1, 1), dt.date(2025, 1, 8)]
    assert {(b.site, b.year) for b in result.blocks} == {
        ("paranal", 2023),
        ("paranal", 2025),
        ("la_silla", 2023),
    }


def test_blocks_restart_at_a_new_year_inside_the_fit_set():
    """Armazones' Nights run from 2006-12-20 to 2007-01-12, all fit Nights: the block
    that would hold 12-27..01-02 is cut at the year's end, and 2007 starts its own."""
    nights = [dt.date(2006, 12, 20) + dt.timedelta(days=i) for i in range(24)]
    sets = [matched_set("cerro_armazones", [night_of(d, [J1] * 5, [J1] * 5) for d in nights])]
    result = fit_k(sets, split=SPLIT, settings=FAST)
    got = sorted((b.year, b.start, len(b.nights)) for b in result.blocks)
    assert got == [
        (2006, dt.date(2006, 12, 20), 7),
        (2006, dt.date(2006, 12, 27), 5),
        (2007, dt.date(2007, 1, 1), 7),
        (2007, dt.date(2007, 1, 8), 5),
    ]


def test_blocks_are_resampled_within_each_site():
    """Within each site every Night is the same, but the two sites need different K,
    and La Silla has a single block among Paranal's 18. Within-site resampling always
    draws La Silla's block, so every resample gives the point number again; pooled
    resampling would miss it in about a third of resamples and widen the interval."""
    la_silla = [dt.date(2023, 3, 1) + dt.timedelta(days=i) for i in range(3)]
    sets = [
        matched_set(
            "paranal", [night_of(d, [J1] * 5, [2 * J1] * 5) for d in fit_nights("paranal", 40)]
        ),
        matched_set("la_silla", [night_of(d, [J1] * 5, [8 * J1] * 5) for d in la_silla]),
    ]
    assert sum(b.site == "la_silla" for b in fit_k(sets, split=SPLIT, settings=FAST).blocks) == 1
    result = fit_k(sets, split=SPLIT, settings=FitSettings(resamples=200))
    assert result.interval == pytest.approx((result.number, result.number), rel=1e-6)


def test_least_squares_and_ratio_of_medians_differ_from_zero_bias():
    sets = noisy_sets()
    result = fit_k(sets, split=SPLIT, settings=FAST)
    k, ls, rm = result.number, result.least_squares, result.ratio_of_medians
    assert ls < 0.97 * k  # reads low when r is modest and the model too narrow
    assert abs(rm - k) > 0.03 * k
    # K below its fit, so the ground term is needed but does not swamp the model
    gl = fit_ground_layer(sets, option="constant", k=0.7 * k, split=SPLIT, settings=FAST)
    assert gl.bound_binds is False
    assert abs(gl.least_squares - gl.number) > 0.03 * gl.number
    assert abs(gl.ratio_of_medians - gl.number) > 0.03 * gl.number


def test_diagnostics_refit_per_site_season_and_year_with_intervals():
    rng = np.random.default_rng(12)
    ks = {"paranal": 2.0, "la_silla": 5.0}
    sets = [planted(s, rng, k=kk, n=60)[0] for s, kk in ks.items()]  # March to August 2023
    result = fit_k(sets, split=SPLIT, settings=FAST)
    d = result.diagnostics
    assert set(d) == {"site", "season", "year"}
    for s, kk in ks.items():
        assert d["site"][s].number == pytest.approx(kk, rel=1e-6)
        assert d["site"][s].interval == pytest.approx((kk, kk), rel=1e-6)
        assert d["site"][s].nights == 60
    assert set(d["season"]) == {"MAM", "JJA"}
    assert set(d["year"]) == {"2023"}
    assert d["year"]["2023"].number == pytest.approx(result.number, rel=1e-9)
    assert result.nights_per_site == {"paranal": 60, "la_silla": 60}


def test_the_result_is_json_ready_and_carries_its_provenance():
    sets = noisy_sets()
    result = fit_k(sets, split=SPLIT, settings=FAST)
    d = json.loads(json.dumps(result.to_dict()))
    assert d["stage"] == 1 and d["quantity"] == "q"
    assert d["split"]["sha256"] == SPLIT.sha256 and d["split"]["plan"] == "full"
    assert d["seed"] == FAST.seed
    assert d["number"] == result.number and d["interval"] == list(result.interval)
    assert set(d["comparison"]) == {"least_squares", "ratio_of_medians"}
    assert d["nights_per_site"]["paranal"] == 70
    assert d["settings"]["block_nights"] == 7
    assert d["diagnostics"]["site"]["paranal"]["interval"] is not None


def test_sets_must_be_one_per_site_and_one_quantity():
    rng = np.random.default_rng(13)
    a, _ = planted("paranal", rng, k=3.0)
    b, _ = planted("la_silla", rng, k=3.0)
    with pytest.raises(ValueError, match=r"paranal.*twice"):
        fit_k([a, a], split=SPLIT, settings=FAST)
    with pytest.raises(ValueError, match="quantit"):
        fit_k([a, dataclasses.replace(b, quantity="other")], split=SPLIT, settings=FAST)


# --- through matching ----------------------------------------------------------------


def test_planted_k_through_build_matched_set(sun_table_2021_2025):
    """Measured samples made from K·J, matched by the real matching call against the
    split's own role lookup, then fitted: K comes back."""
    k = 5.5
    site = POSITIONS["paranal"]
    nights = [dt.date(2023, 6, 15) + dt.timedelta(days=i) for i in range(6)]
    rng = np.random.default_rng(14)
    times, js, s_times, s_values = [], [], [], []
    for d in nights:
        for h in hours_of(d, 6):
            t = np.datetime64(h.replace(tzinfo=None), "s")
            j = J1 * rng.lognormal(0, 0.4)
            times.append(t)
            js.append(j)
            for i in range(12):
                s_times.append(t + np.timedelta64(-25 * 60 + 60 * i, "s"))
                s_values.append(float(seeing_arcsec(k * j)))
    samples = MeasuredSamples(
        "paranal", "mass_seeing", "synthetic", np.array(s_times), np.array(s_values)
    )
    model = ModelSeries("paranal", np.array(times), np.array(js))
    matched = build_matched_set(
        samples,
        model,
        site=site,
        nights=nights,
        roles=SPLIT.role,
        role="fit",
        sun=sun_table_2021_2025,
    )
    assert len(matched.scored_nights) == 6
    result = fit_k([matched], split=SPLIT, settings=FAST)
    assert result.number == pytest.approx(k, rel=1e-6)
    assert abs(result.bias) < 1e-9
