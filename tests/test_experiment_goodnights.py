"""Good-night counts per threshold set (ticket #133, D59 item 3, D69 item 9, RESEARCH §5)."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pytest

from astroseeing.calibration.matching import SitePosition, dark_hours, night_hours
from astroseeing.experiments.goodnights import (
    D59_THRESHOLD_SETS,
    ThresholdSet,
    count_good_nights,
)
from astroseeing.experiments.thinning import CloudSeries, JSeries
from astroseeing.physics.optics import j_from_seeing
from astroseeing.solar.sun import SunTable

PARANAL = SitePosition("Paranal", -24.6272, -70.4044)
NIGHT = dt.date(2023, 6, 15)


@pytest.fixture(scope="module")
def sun(ephemeris):
    eph, ts = ephemeris
    return SunTable.build(
        dt.datetime(2023, 6, 1, tzinfo=dt.UTC), dt.datetime(2024, 7, 1, tzinfo=dt.UTC), eph, ts
    )


#: The first eight dark hours of the hand-worked Night: (seeing ″, cloud cover).
HAND = [
    (0.55, 0.05),
    (0.75, 0.05),
    (0.75, 0.15),
    (0.95, 0.05),
    (1.15, 0.15),
    (1.15, 0.05),
    (0.55, 0.15),
    (1.50, 0.05),
]
#: Good hours by hand, per (ε₀, c₀): see the table in the docstring of the test below.
GOOD_HOURS = {
    (0.6, 0.1): 1,
    (0.8, 0.1): 2,
    (1.0, 0.1): 3,
    (1.2, 0.1): 4,
    (0.6, 0.2): 2,
    (0.8, 0.2): 4,
    (1.0, 0.2): 5,
    (1.2, 0.2): 7,
}


def night_series(site, evening, sun, dark_values, other=(0.3, 0.0), rest=(2.0, 0.5)):
    """J and C over a Night's 24 hours: ``dark_values`` on its first dark hours, ``rest``
    on the remaining dark hours, ``other`` (excellent and clear) outside dark time."""
    hours = night_hours(evening, site.lon_deg)
    dark = dark_hours(site, evening, sun)
    seeing, cloud = [], []
    k = 0
    for h in hours:
        if h in dark:
            s, c = dark_values[k] if k < len(dark_values) else rest
            k += 1
        else:
            s, c = other
        seeing.append(s)
        cloud.append(c)
    t = np.array([np.datetime64(h.replace(tzinfo=None), "s") for h in hours])
    return JSeries(t, j_from_seeing(np.array(seeing))), CloudSeries(t, np.array(cloud)), dark


def test_the_d59_threshold_sets_are_the_sixteen_candidates():
    got = {(s.seeing_arcsec, s.cloud, s.good_hours) for s in D59_THRESHOLD_SETS}
    assert got == {(e, c, n) for e in (0.6, 0.8, 1.0, 1.2) for c in (0.1, 0.2) for n in (2, 4)}
    assert len(D59_THRESHOLD_SETS) == 16


def test_one_hand_worked_night_for_every_threshold_set(sun):
    """Good hours, by hand from HAND (an hour is good when dark, C ≤ c₀ and ε ≤ ε₀):

    c₀ 0.1 keeps hours 1 2 4 6 8 (ε 0.55 0.75 0.95 1.15 1.50): 1, 2, 3, 4 at ε₀ 0.6–1.2.
    c₀ 0.2 keeps hours 1–8: ε ≤ 0.6 → 2; ≤ 0.8 → 4; ≤ 1.0 → 5; ≤ 1.2 → 7.
    The Night is good when that count ≥ N₀ (so exactly N₀ counts: (0.8, 0.1, 2),
    (1.2, 0.1, 4), (0.6, 0.2, 2), (0.8, 0.2, 4)). Hours outside dark time are 0.3″ and
    clear, and must not count.
    """
    j, c, dark = night_series(PARANAL, NIGHT, sun, HAND)
    assert len(dark) >= 9  # a June Night at Paranal: about ten dark hours
    result = count_good_nights(PARANAL, j, c, [NIGHT], sun=sun)
    (night,) = result.nights
    assert night.status == "scored"
    assert night.dark_minutes >= 9 * 60
    for ts in D59_THRESHOLD_SETS:
        n_good = GOOD_HOURS[(ts.seeing_arcsec, ts.cloud)]
        assert night.good_hours[ts] == n_good, ts
        assert night.good[ts] is (n_good >= ts.good_hours), ts
        # clear hours: C ≤ c₀ only (the remaining dark hours are 0.5 cloud)
        assert night.clear[ts] is True
    assert night.clear_dark_hours[ThresholdSet(1.0, 0.1, 2)] == 5
    assert night.clear_dark_hours[ThresholdSet(1.0, 0.2, 2)] == 8


def test_exactly_n0_good_hours_is_a_good_night(sun):
    j, c, _ = night_series(PARANAL, NIGHT, sun, [(0.5, 0.0)] * 4)
    sets = [ThresholdSet(1.0, 0.1, 4), ThresholdSet(1.0, 0.1, 5)]
    (night,) = count_good_nights(PARANAL, j, c, [NIGHT], threshold_sets=sets, sun=sun).nights
    assert night.good == {sets[0]: True, sets[1]: False}


def test_under_two_hours_of_dark_time_is_never_good(sun):
    """At 48° N on the June solstice the Sun dips under −18° for well under 2 h."""
    site = SitePosition("North", 48.0, 0.0)
    evening = dt.date(2023, 6, 21)
    j, c, dark = night_series(site, evening, sun, [(0.3, 0.0)] * 24)
    assert dark, "this Night needs some dark time for the case to bite"
    (night,) = count_good_nights(site, j, c, [evening], sun=sun).nights
    assert 0 < night.dark_minutes < 120
    assert night.status == "short_dark"
    assert not any(night.good.values())
    assert not any(night.clear.values())
    assert night.median_seeing is None  # only scored Nights shape the year's median


def test_without_a_cloud_series_the_count_is_dark_and_good_seeing(sun):
    j, _, _ = night_series(PARANAL, NIGHT, sun, HAND)
    result = count_good_nights(PARANAL, j, None, [NIGHT], sun=sun)
    assert result.label == "dark and good seeing"
    (night,) = result.nights
    # seeing ≤ 0.8 on hours 1 2 3 7, whatever their cloud
    assert night.good_hours[ThresholdSet(0.8, 0.1, 4)] == 4
    assert night.good[ThresholdSet(0.8, 0.1, 4)] is True
    assert night.clear is None
    assert all(y.clear is None for y in result.by_year()[2023].values())
    with_cloud = count_good_nights(
        PARANAL, j, night_series(PARANAL, NIGHT, sun, HAND)[1], [NIGHT], sun=sun
    )
    assert with_cloud.label == "good nights"


def test_a_dark_hour_without_a_value_leaves_the_night_unscored_and_counted(sun):
    j, c, dark = night_series(PARANAL, NIGHT, sun, HAND)
    keep = j.times != np.datetime64(dark[3].replace(tzinfo=None), "s")
    result = count_good_nights(PARANAL, JSeries(j.times[keep], j.values[keep]), c, [NIGHT], sun=sun)
    (night,) = result.nights
    assert night.status == "incomplete"
    assert night.missing_dark_hours == 1
    y = result.by_year()[2023][D59_THRESHOLD_SETS[0]]
    assert (y.nights, y.scored, y.incomplete, y.good) == (1, 0, 1, 0)


def test_counts_by_year_with_the_median_taken_in_j(sun):
    """Three Nights in 2023, one in 2024 (a Night's year is its evening's)."""
    evenings = [
        dt.date(2023, 6, 15),
        dt.date(2023, 6, 16),
        dt.date(2023, 6, 17),
        dt.date(2024, 6, 15),
    ]
    parts = [
        night_series(PARANAL, evenings[0], sun, [(0.5, 0.0)] * 30),  # good, median 0.5
        night_series(PARANAL, evenings[1], sun, [(1.5, 0.0)] * 30),  # clear, bad seeing
        night_series(PARANAL, evenings[2], sun, [(0.7, 0.9)] * 30),  # cloudy
        night_series(PARANAL, evenings[3], sun, [(0.5, 0.0)] * 30),
    ]
    j = JSeries(
        np.concatenate([p[0].times for p in parts]), np.concatenate([p[0].values for p in parts])
    )
    c = CloudSeries(j.times, np.concatenate([p[1].values for p in parts]))
    ts = ThresholdSet(1.0, 0.1, 2)
    by_year = count_good_nights(PARANAL, j, c, evenings, threshold_sets=[ts], sun=sun).by_year()
    y23, y24 = by_year[2023][ts], by_year[2024][ts]
    assert (y23.nights, y23.scored, y23.good, y23.clear) == (3, 3, 1, 2)
    assert (y24.nights, y24.good, y24.clear) == (1, 1, 1)
    # nightly medians 0.5, 1.5, 0.7: the year's median is 0.7 in J or in seeing alike
    assert y23.median_seeing == pytest.approx(0.7)


def test_a_threshold_set_is_refused_when_out_of_range():
    with pytest.raises(ValueError):
        ThresholdSet(0.8, 1.5, 2)
    with pytest.raises(ValueError):
        ThresholdSet(-0.8, 0.1, 2)


def test_the_series_must_be_j_and_c():
    t = np.array(["2023-06-16T03:00"], "datetime64[s]")
    with pytest.raises(TypeError, match="JSeries"):
        count_good_nights(PARANAL, np.ones(1), None, [NIGHT])
    with pytest.raises(TypeError, match="CloudSeries"):
        count_good_nights(PARANAL, JSeries(t, [1e-13]), JSeries(t, [1e-13]), [NIGHT])
