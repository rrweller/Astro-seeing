"""The paired block bootstrap of a difference between two methods (ticket #133, D68)."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pytest

from astroseeing.experiments.bootstrap import night_blocks, paired_bootstrap_difference


def nights(first: str, n: int) -> list[dt.date]:
    d0 = dt.date.fromisoformat(first)
    return [d0 + dt.timedelta(days=i) for i in range(n)]


def test_blocks_by_hand_across_a_new_year_and_two_sites():
    # Paranal: 28 Dec 2021 .. 10 Jan 2022 (14 Nights); Tolar: 2–9 Jan 2022 (8 Nights).
    ev = nights("2021-12-28", 14) + nights("2022-01-02", 8)
    sites = ["Paranal"] * 14 + ["Tolar"] * 8
    blocks = night_blocks(sites, ev)
    got = sorted((b.site, b.year, b.first, b.rows.size) for b in blocks)
    assert got == [
        ("Paranal", 2021, dt.date(2021, 12, 28), 4),  # 28–31 Dec: cut by the year's end
        ("Paranal", 2022, dt.date(2022, 1, 1), 7),  # 1–7 Jan, from the year's first Night
        ("Paranal", 2022, dt.date(2022, 1, 8), 3),
        ("Tolar", 2022, dt.date(2022, 1, 2), 7),  # counted from Tolar's own first Night
        ("Tolar", 2022, dt.date(2022, 1, 9), 1),
    ]


def test_hours_of_one_night_stay_in_one_block_and_gaps_drop_empty_blocks():
    ev = [dt.date(2023, 3, 1)] * 3 + [dt.date(2023, 3, 20)] * 2  # Nights 1 and 20
    blocks = night_blocks(["P"] * 5, ev)
    assert [(b.first, b.rows.tolist()) for b in blocks] == [
        (dt.date(2023, 3, 1), [0, 1, 2]),
        (dt.date(2023, 3, 15), [3, 4]),  # block 2 (days 14–20); blocks 1 has no Night
    ]


def _case(seed_data: int = 1):
    rng = np.random.default_rng(seed_data)
    ev = nights("2021-03-01", 60) + nights("2023-03-01", 60) + nights("2021-03-01", 60)
    sites = ["Paranal"] * 120 + ["Tolar"] * 60
    measured = rng.normal(size=180)
    a = measured + rng.normal(scale=0.5, size=180)
    b = measured + rng.normal(scale=1.0, size=180)
    return sites, ev, measured, a, b


def corr(x, y):
    return lambda idx: float(np.corrcoef(x[idx], y[idx])[0, 1])


def test_same_seed_same_interval_and_the_seed_is_recorded():
    sites, ev, m, a, b = _case()
    r1 = paired_bootstrap_difference(sites, ev, corr(a, m), corr(b, m), seed=2026)
    r2 = paired_bootstrap_difference(sites, ev, corr(a, m), corr(b, m), seed=2026)
    r3 = paired_bootstrap_difference(sites, ev, corr(a, m), corr(b, m), seed=7)
    assert (r1.low, r1.high) == (r2.low, r2.high)
    assert (r1.low, r1.high) != (r3.low, r3.high)
    assert r1.settings == {
        "seed": 2026,
        "resamples": 1000,
        "percentiles": (5.0, 95.0),
        "block_nights": 7,
    }
    assert r1.difference == pytest.approx(corr(a, m)(np.arange(180)) - corr(b, m)(np.arange(180)))
    assert r1.low < r1.difference < r1.high
    assert r1.n_blocks == {"Paranal": 18, "Tolar": 9}


def test_every_resample_is_whole_blocks_drawn_within_each_site():
    sites, ev, *_ = _case()
    block_of = np.empty(180, int)
    blocks = night_blocks(sites, ev)
    for k, blk in enumerate(blocks):
        block_of[blk.rows] = k
    seen: list[np.ndarray] = []

    def spy(idx):
        seen.append(np.asarray(idx))
        return 0.0

    paired_bootstrap_difference(sites, ev, spy, lambda idx: 0.0, seed=3, resamples=50)
    assert len(seen) == 51  # the full set, then 50 resamples
    site_arr = np.array(sites)
    for idx in seen[1:]:
        drawn = np.bincount(block_of[idx], minlength=len(blocks))
        for k, blk in enumerate(blocks):
            # a block is drawn whole: every row appears exactly as often as the block
            assert drawn[k] % blk.rows.size == 0
            assert set(np.bincount(idx, minlength=180)[blk.rows].tolist()) <= {
                drawn[k] // blk.rows.size
            }
        # each site keeps its own number of blocks
        for s, n in (("Paranal", 18), ("Tolar", 9)):
            assert (
                sum(
                    drawn[k] // blocks[k].rows.size
                    for k in range(len(blocks))
                    if blocks[k].site == s
                )
                == n
            )
            assert set(site_arr[idx[np.isin(idx, np.flatnonzero(site_arr == s))]]) <= {s}


def test_undefined_resamples_are_counted_and_an_undefined_estimate_has_no_interval():
    sites, ev, _m, a, _b = _case()
    calls = {"n": 0}

    def sometimes_undefined(idx):
        calls["n"] += 1
        return None if calls["n"] % 10 == 0 else float(np.mean(a[idx]))

    r = paired_bootstrap_difference(sites, ev, sometimes_undefined, lambda i: 0.0, seed=1)
    assert r.undefined_resamples == 100
    assert r.low is not None
    r0 = paired_bootstrap_difference(sites, ev, lambda i: None, lambda i: 0.0, seed=1)
    assert r0.difference is None and r0.low is None and r0.high is None


def test_rows_must_carry_a_site_and_a_night_each():
    with pytest.raises(ValueError, match="same length"):
        night_blocks(["P", "P"], [dt.date(2021, 1, 1)])
