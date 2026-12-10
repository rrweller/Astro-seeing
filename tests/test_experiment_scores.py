"""Clear/cloudy scores and the site-to-site spread (ticket #133, D59 items 4 and 7)."""

from __future__ import annotations

import numpy as np
import pytest

from astroseeing.experiments.scores import (
    ClearCloudyTable,
    labels_from_cover,
    site_spread,
)


def table(a: int, b: int, c: int, d: int) -> ClearCloudyTable:
    """a both clear, b method clear and observed cloudy, c method cloudy and observed
    clear, d both cloudy: built from labels, as the experiments build it."""
    method = ["clear"] * a + ["clear"] * b + ["cloudy"] * c + ["cloudy"] * d
    observed = ["clear"] * a + ["cloudy"] * b + ["clear"] * c + ["cloudy"] * d
    return ClearCloudyTable.from_labels(method, observed)


def test_a_hand_worked_table():
    t = table(50, 10, 5, 35)
    assert t.counts == {"both_clear": 50, "false_clear": 10, "missed_clear": 5, "both_cloudy": 35}
    assert t.n == 100
    s = t.scores()
    assert s["agreement"] == pytest.approx(0.85)
    assert s["hit_rate"] == pytest.approx(50 / 55)
    assert s["false_clear_rate"] == pytest.approx(10 / 45)
    # By hand: expected correct by chance (60·55 + 40·45)/100 = 51, so (85 − 51)/(100 − 51).
    assert s["heidke"] == pytest.approx(34 / 49)


@pytest.mark.parametrize(
    "counts",
    [(40, 0, 0, 0), (30, 0, 5, 0)],  # no observed cloudy hour
    ids=["only-clear", "no-cloudy-observed"],
)
def test_no_cloudy_hour_makes_the_cloudy_scores_undefined(counts):
    s = table(*counts).scores()
    assert s["false_clear_rate"] is None
    if counts[2] == 0:  # neither series has a cloudy hour: no skill can be measured
        assert s["heidke"] is None


def test_no_clear_hour_makes_heidke_and_hit_rate_undefined():
    s = table(0, 0, 0, 25).scores()
    assert s["heidke"] is None
    assert s["hit_rate"] is None
    assert s["false_clear_rate"] == 0.0
    assert s["agreement"] == 1.0


def test_an_empty_table_is_undefined_everywhere():
    s = table(0, 0, 0, 0).scores()
    assert set(s.values()) == {None}


def test_hours_without_a_label_on_either_side_are_counted_not_scored():
    t = ClearCloudyTable.from_labels(
        ["clear", None, "cloudy", "clear"], ["clear", "clear", None, None]
    )
    assert t.n == 1
    assert t.unpaired == {"method_missing": 1, "observed_missing": 2}


def test_an_unknown_label_is_refused():
    with pytest.raises(ValueError, match="sunny"):
        ClearCloudyTable.from_labels(["sunny"], ["clear"])


def test_labels_from_cover_uses_c_at_or_below_c0_as_clear():
    labels = labels_from_cover(np.array([0.0, 0.1, 0.1000001, 0.9, np.nan]), c0=0.1)
    assert labels == ["clear", "clear", "cloudy", "cloudy", None]


def test_spread_of_three_sites_by_hand():
    # mean 0.1, deviations 0, −0.3, +0.3: sample variance 0.18 / 2, so SD 0.3.
    s = site_spread({"Paranal": 0.1, "Tolar": -0.2, "Armazones": 0.4})
    assert s.sd == pytest.approx(0.3)
    assert s.n_sites == 3


def test_spread_of_one_site_is_undefined():
    s = site_spread({"Paranal": 0.1})
    assert s.sd is None
    assert s.n_sites == 1


def test_spread_refuses_a_missing_bias():
    with pytest.raises(ValueError, match="Tolar"):
        site_spread({"Paranal": 0.1, "Tolar": float("nan")})
