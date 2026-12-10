"""Cross-validation inside the fit set and the ground-layer recommendation (ticket #120;
D58 items 4 and 5, D59 item 5, D68, D107)."""

from __future__ import annotations

import dataclasses
import datetime as dt

import numpy as np
import pytest
from calibration_world import evenings, night_of, planted

from astroseeing.calibration.crossval import (
    CrossValidation,
    cross_validate,
    recommend_ground_layer,
)
from astroseeing.calibration.fit import HeldOutNight
from astroseeing.calibration.matching import UnknownNight
from astroseeing.calibration.split import load_split

SPLIT = load_split()
J1 = 1e-13


def fit_set(rng, *, k, quantity, sites, x=0.0, ground=False, n=8):
    """Planted fit-role sets: Chile ESO sites in 2021, 2023, 2025; TMT in 2006, 2007."""
    made = []
    for s in sites:
        years = (2006, 2007) if s.startswith("cerro") else (2021, 2023, 2025)
        nights = [d for y in years for d in evenings(y, n)]
        unit = J1 * rng.uniform(0.05, 0.6, (len(nights), 6)) if ground else None
        made.append(
            planted(s, rng, k=k, x=x, unit=unit, nights=nights, quantity=quantity, j_unit=J1)
        )
    return [m for m, _ in made], {u.site: u for _, u in made if u is not None}


STAGE1_SITES = ("paranal", "cerro_armazones", "cerro_tolar", "cerro_tolonchar")
STAGE2_SITES = ("paranal", "la_silla", *STAGE1_SITES[1:])


def test_folds_are_each_site_and_each_year_and_hold_no_night_of_the_fold_left_out():
    sets, _ = fit_set(
        np.random.default_rng(1), k=3.0, quantity="mass_seeing_1km", sites=STAGE1_SITES
    )
    cv = cross_validate(sets, split=SPLIT)
    assert [(f.kind, f.left_out) for f in cv.folds] == [
        ("site", "paranal"),
        ("site", "cerro_armazones"),
        ("site", "cerro_tolar"),
        ("site", "cerro_tolonchar"),
        ("year", "2006"),
        ("year", "2007"),
        ("year", "2021"),
        ("year", "2023"),
        ("year", "2025"),
    ]
    every = {(ms.site.name, n.night) for ms in sets for n in ms.nights}
    for f in cv.folds:
        train = {(s, d) for s, ds in f.train.items() for d in ds}
        test = {(s, d) for s, ds in f.test.items() for d in ds}
        assert train and test and not train & test
        assert train | test == every
        if f.kind == "site":
            assert set(f.test) == {f.left_out}
            assert f.left_out not in f.train
        else:
            assert {d.year for _, d in test} == {int(f.left_out)}
            assert all(d.year != int(f.left_out) for _, d in train)


def test_planted_k_comes_back_in_every_fold_with_zero_bias():
    sets, _ = fit_set(
        np.random.default_rng(2), k=4.2, quantity="mass_seeing_1km", sites=STAGE1_SITES
    )
    cv = cross_validate(sets, split=SPLIT)
    for f in cv.folds:
        assert f.number == pytest.approx(4.2, rel=1e-6)
        assert abs(f.bias) < 1e-9
    assert cv.mean_abs_bias < 1e-9
    assert set(cv.mean_abs_bias_by_kind) == {"site", "year"}
    # the left-out Nights, scored with each fold's number, cover every scored Night once
    for kind in ("site", "year"):
        scored = {ms.site.name: len(ms.scored_nights) for ms in sets}
        assert {c.site: len(c.nights) for c in cv.calibrated[kind]} == scored


@pytest.mark.parametrize("option", ["none", "constant", "relocation"])
def test_stage_2_folds_refit_the_option_with_k_held(option):
    rng = np.random.default_rng(3)
    x = {"none": 0.0, "constant": 0.3 * J1, "relocation": 2.0}[option]
    sets, units = fit_set(
        rng,
        k=4.0,
        x=x,
        quantity="total_seeing",
        sites=STAGE2_SITES,
        ground=option == "relocation",
    )
    if option == "constant":  # g = 1: rebuild the measured side as K·b + G
        sets = [
            dataclasses.replace(
                ms,
                nights=tuple(
                    night_of(
                        n.night,
                        [h.model_j for h in n.matched],
                        [4.0 * h.model_j + x for h in n.matched],
                    )
                    for n in ms.nights
                ),
            )
            for ms in sets
        ]
    cv = cross_validate(sets, split=SPLIT, option=option, k=4.0, units=units or None)
    assert len(cv.folds) == 5 + 5  # five sites; 2006, 2007, 2021, 2023, 2025
    for f in cv.folds:
        assert f.number == pytest.approx(x, rel=1e-6, abs=1e-30)
        assert abs(f.bias) < 1e-9
    assert (cv.option, cv.k) == (option, 4.0)


def test_a_held_out_or_unlisted_night_still_raises_before_any_fold():
    sets, _ = fit_set(
        np.random.default_rng(4), k=3.0, quantity="mass_seeing_1km", sites=STAGE1_SITES
    )
    held = night_of(dt.date(2022, 7, 1), [J1] * 6, [J1] * 6)
    bad = [dataclasses.replace(sets[0], nights=(*sets[0].nights, held)), *sets[1:]]
    with pytest.raises(HeldOutNight, match=r"paranal.*2022-07-01"):
        cross_validate(bad, split=SPLIT)
    unlisted = night_of(dt.date(2019, 7, 1), [J1] * 6, [J1] * 6)
    bad = [dataclasses.replace(sets[0], nights=(*sets[0].nights, unlisted)), *sets[1:]]
    with pytest.raises(UnknownNight, match=r"paranal.*2019-07-01"):
        cross_validate(bad, split=SPLIT, option="none", k=3.0)


def test_one_site_has_no_site_fold_and_says_so():
    """The fallback fits Paranal alone: leave-one-site-out has nothing to fit on."""
    sets, _ = fit_set(
        np.random.default_rng(5), k=3.0, quantity="mass_seeing_1km", sites=("paranal",)
    )
    cv = cross_validate(sets, split=SPLIT)
    assert [(f.kind, f.left_out) for f in cv.folds] == [
        ("year", "2021"),
        ("year", "2023"),
        ("year", "2025"),
    ]
    assert cv.skipped == {"site:paranal": "no fit-set Night left to fit on"}


def test_the_result_is_json_ready():
    import json

    sets, _ = fit_set(
        np.random.default_rng(6), k=3.0, quantity="mass_seeing_1km", sites=STAGE1_SITES[:2]
    )
    d = cross_validate(sets, split=SPLIT).to_dict()
    json.dumps(d, allow_nan=False)
    assert d["split"]["sha256"] == SPLIT.sha256
    assert {"git", "config_hash", "software", "split_sha256"} <= set(d["provenance"])
    assert d["folds"][0]["kind"] == "site"


# --- the recommendation rule ------------------------------------------------------------


def test_a_clear_winner_is_recommended():
    r = recommend_ground_layer({"none": 0.20, "constant": 0.05, "relocation": 0.12, "w71": 0.15})
    assert r.option == "constant"
    assert r.applied is False


def test_a_more_complex_option_better_by_0_029_leaves_the_simpler_one():
    r = recommend_ground_layer({"none": 0.20, "constant": 0.100, "relocation": 0.071})
    assert r.option == "constant"


def test_a_more_complex_option_better_by_0_030_is_taken():
    r = recommend_ground_layer({"none": 0.20, "constant": 0.100, "relocation": 0.070})
    assert r.option == "relocation"


def test_a_tie_keeps_the_simpler_option():
    r = recommend_ground_layer({"none": 0.08, "constant": 0.08, "relocation": 0.08, "w71": 0.08})
    assert r.option == "none"


def test_the_simplest_option_no_more_complex_one_beats_by_0_03_wins():
    # relocation is lowest, but only 0.02 below constant; constant is 0.04 below none
    r = recommend_ground_layer({"none": 0.10, "constant": 0.08, "relocation": 0.06})
    assert r.option == "constant"
    assert r.lowest == "relocation"


def test_the_recommendation_reads_cross_validation_results():
    sets, _ = fit_set(
        np.random.default_rng(7), k=3.0, quantity="total_seeing", sites=STAGE2_SITES[:2]
    )
    none = cross_validate(sets, split=SPLIT, option="none", k=3.0)
    assert isinstance(none, CrossValidation)
    r = recommend_ground_layer({"none": none, "constant": 1.0})
    assert r.option == "none"
    assert r.scores["none"] == pytest.approx(none.mean_abs_bias)
    with pytest.raises(ValueError, match="option"):
        recommend_ground_layer({"something": 0.1})


def test_no_fold_at_all_or_a_k_given_to_stage_1_is_refused():
    one_year = planted(
        "paranal",
        np.random.default_rng(8),
        k=3.0,
        nights=evenings(2023, 6),
        quantity="mass_seeing_1km",
    )[0]
    with pytest.raises(ValueError, match="no cross-validation fold"):
        cross_validate([one_year], split=SPLIT)
    sets, _ = fit_set(
        np.random.default_rng(9), k=3.0, quantity="mass_seeing_1km", sites=STAGE1_SITES[:2]
    )
    with pytest.raises(ValueError, match="stage 1"):
        cross_validate(sets, split=SPLIT, k=3.0)
