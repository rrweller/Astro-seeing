"""The Paranal cloud flag from ESO's LHATPRO zenith rows (ticket #138, D122).

Known answers on small made-up rows: clear, cloudy by level, cloudy by spread, no data,
and radiometers that disagree.
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astroseeing.experiments.cloudflag import (
    CLEAR,
    CLOUDY,
    NO_DATA,
    Envelope,
    Rows,
    Thresholds,
    hour_stats,
    label_hours,
)

H = np.timedelta64(3600, "s")
T0 = np.datetime64("2023-06-15T02:00:00", "s")
#: Clear sky at PWV w: -100 + 2 w (°C); scatter 1 °C.
ENV = Envelope(a=-100.0, b=2.0, sigma=1.0, n_rows=1000)
THR = Thresholds(level=3.0, spread=1.0)


def rows(offsets_min, temps, pwv=1.0, lwp=0.0) -> Rows:
    n = len(temps)
    return Rows(
        times=T0 + np.array(offsets_min, "timedelta64[m]").astype("timedelta64[s]"),
        sky_temperature=np.array(temps, float),
        water_vapour=np.full(n, pwv, float),
        liquid_water_path=np.full(n, lwp, float),
    )


def test_a_clear_hour_sits_on_the_envelope():
    # PWV 1 mm: clear sky at -98 °C. Excess +0.2 (median), spread small.
    r = rows([-20, -5, 10, 25], [-98.0, -97.8, -97.7, -97.9])
    s = hour_stats(r, ENV, T0, 1)
    assert s.n_rows.tolist() == [4]
    assert s.excess[0] == pytest.approx(0.15)  # median of 0, 0.2, 0.3, 0.1
    assert label_hours(s, THR).tolist() == [CLEAR]


def test_a_warm_hour_is_cloudy_by_level():
    r = rows([-20, -5, 10], [-90.0, -90.2, -89.9])  # 8 °C above the clear sky
    s = hour_stats(r, ENV, T0, 1)
    assert s.excess[0] == pytest.approx(8.0)
    assert label_hours(s, THR).tolist() == [CLOUDY]


def test_a_cold_but_jumpy_hour_is_cloudy_by_spread():
    # Median excess 0.5 (under 3 °C), but the rows scatter by more than 1 °C.
    r = rows([-20, -5, 10, 25], [-98.0, -95.0, -98.5, -97.0])
    s = hour_stats(r, ENV, T0, 1)
    assert s.spread[0] > 1.0
    assert label_hours(s, THR).tolist() == [CLOUDY]


def test_too_few_rows_is_no_data():
    r = rows([-20, -5], [-98.0, -98.0])
    s = hour_stats(r, ENV, T0, 2)
    assert s.n_rows.tolist() == [2, 0]
    assert label_hours(s, THR, min_rows=3).tolist() == [NO_DATA, NO_DATA]


def test_rows_go_to_the_hour_whose_window_holds_them():
    # [hh-0:30, hh+0:30): -30 min belongs to hh, +30 min to the next hour.
    r = rows([-31, -30, 29, 30], [-98.0] * 4)
    s = hour_stats(r, ENV, T0, 2)
    assert s.n_rows.tolist() == [2, 1]


def test_the_envelope_is_found_under_the_clouds():
    # 3000 clear rows on -100 + 2.3 w with 1 °C scatter, and 2000 cloudy rows 5-40 °C
    # warmer: the fit finds the clear line and scatter, not the mean of everything.
    from astroseeing.experiments.cloudflag import fit_envelope

    rng = np.random.default_rng(1)
    w = rng.uniform(0.5, 8.0, 5000)
    t = -100.0 + 2.3 * w + rng.normal(0.0, 1.0, 5000)
    t[3000:] += rng.uniform(5.0, 40.0, 2000)
    env = fit_envelope(w, t)
    assert env.a == pytest.approx(-100.0, abs=0.2)
    assert env.b == pytest.approx(2.3, abs=0.05)
    assert env.sigma == pytest.approx(1.0, abs=0.1)
    assert 2700 < env.n_rows < 3300


def test_thresholds_come_from_the_scatter_and_the_clear_hours_spread():
    from astroseeing.experiments.cloudflag import HourStats, thresholds_from

    stats = HourStats(
        hours=np.zeros(5, "datetime64[s]"),
        n_rows=np.array([5, 5, 5, 5, 1]),
        excess=np.array([0.0, 0.5, -0.5, 10.0, 0.0]),
        spread=np.array([0.1, 0.2, 0.3, 5.0, np.nan]),
        water_vapour=np.ones(5),
        liquid_water_path=np.zeros(5),
    )
    thr = thresholds_from(stats, ENV)
    assert thr.level == pytest.approx(3.0)  # 3 × sigma
    # Hours under the level with enough rows: spreads 0.1, 0.2, 0.3 -> median 0.2,
    # MAD 0.1, robust SD 0.14826: 0.2 + 3 × 0.14826.
    assert thr.spread == pytest.approx(0.2 + 3 * 1.4826 * 0.1)


def test_radiometers_combine_where_they_agree_or_one_alone_has_data():
    from astroseeing.experiments.cloudflag import AGREE, DISAGREE, NONE, SINGLE, combine

    r1 = np.array([CLEAR, CLOUDY, CLEAR, NO_DATA, NO_DATA, CLEAR], np.int8)
    r2 = np.array([CLEAR, CLOUDY, CLOUDY, CLOUDY, NO_DATA, NO_DATA], np.int8)
    r3 = np.array([NO_DATA, CLOUDY, CLEAR, NO_DATA, NO_DATA, NO_DATA], np.int8)
    label, reason = combine(np.stack([r1, r2, r3]))
    assert label.tolist() == [CLEAR, CLOUDY, NO_DATA, CLOUDY, NO_DATA, CLEAR]
    assert reason.tolist() == [AGREE, AGREE, DISAGREE, SINGLE, NONE, SINGLE]


def test_a_night_is_named_by_its_evening_and_its_parity_by_that_date():
    from astroseeing.experiments.cloudflag import evening_of, odd_night

    # Paranal (70.4° W): local mean noon is 16:41:36 UTC. 03:00 UTC on 16 June is the
    # Night of 15 June (odd); 16:42 UTC on 16 June starts the Night of 16 June (even).
    t = np.array(["2023-06-16T03:00", "2023-06-16T16:41", "2023-06-16T16:42"], "datetime64[s]")
    ev = evening_of(t, -70.40)
    assert ev.astype(str).tolist() == ["2023-06-15", "2023-06-15", "2023-06-16"]
    assert odd_night(ev).tolist() == [True, True, False]


def test_the_check_counts_nights_with_no_cloudy_hour_among_half_labelled_nights():
    from astroseeing.experiments.cloudflag import night_check

    # Hours 00-08 UTC of 2023-06-17, -19, -21 and -23 (Nights of the 16th, 18th, 20th
    # and 22nd: even), and of 2023-06-18 (Night of the 17th: odd, never counted).
    hours = []
    labels = []

    def night(day, labs):
        for hh, lab in enumerate(labs):
            hours.append(np.datetime64(f"2023-06-{day:02d}T{hh:02d}:00", "s"))
            labels.append(lab)

    c, k, n = CLEAR, CLOUDY, NO_DATA
    night(17, [c, c, c, c, c, n, n, n, n])  # 5 of 9 labelled, all clear: counted, clear
    night(18, [k] * 9)  # odd Night: left out
    night(19, [c, c, c, k, c, c, c, c, c])  # one cloudy hour: counted, not clear
    night(21, [c, c, c, c, n, n, n, n, n])  # 4 of 9: under half, left out
    night(23, [c, c, c, c, c, c, c, c, c])  # counted, clear
    res = night_check(np.array(hours), np.array(labels, np.int8), lon_deg=-70.40)
    assert (res.nights, res.clear_nights, res.under_half) == (3, 2, 1)
    assert res.share == pytest.approx(2 / 3)


def test_suspect_nights_are_where_even_the_coldest_rows_sit_above_the_level():
    from astroseeing.experiments.cloudflag import suspect_nights

    nights = np.arange("2023-06-01", "2023-07-31", dtype="datetime64[D]")
    # 40 rows a Night; the 15 Nights from 1 July sit 20 °C above the clear sky in every
    # row (an instrument off its calibration), every other Night has 70% clear rows.
    ev = np.repeat(nights, 40)
    excess = np.tile(np.r_[np.zeros(28), np.full(12, 15.0)], nights.size)
    off = (ev >= np.datetime64("2023-07-01")) & (ev < np.datetime64("2023-07-16"))
    excess[off] = 20.0
    sus = suspect_nights(ev, excess, nights, level=3.0, half_window=7)
    got = nights[sus].astype(str).tolist()
    # Windows of ±7 Nights: the 10th percentile tops 3 °C once more than 90% of the
    # window's rows are off: with 13 or more off Nights of 15 (zero-excess rows then
    # 56 of 600 or fewer), i.e. the Nights of 6 to 10 July.
    assert got == ["2023-07-06", "2023-07-07", "2023-07-08", "2023-07-09", "2023-07-10"]


def test_rows_are_taken_from_esos_answer_with_every_dropped_row_counted():
    from astroseeing.download import eso
    from astroseeing.experiments.cloudflag import rows_from_eso

    head = (
        "Platform,Date time,Integration time [s],LHATPRO ID,IR temperature [Celsius],"
        "Liquid water path [g/m**2],Precipitable Water Vapour [mm],Telescope Elevation [deg]"
    )
    body = [
        "B,2023-06-15T00:00:00,120,2,-87.5,0.3,0.75,90.00",  # kept, mid-time 00:01:00
        "B,2023-06-15T00:05:00,60,2,,0.3,0.75,90.00",  # no sky temperature
        "B,2023-06-15T00:10:00,60,2,-87.5,0.3,,90.00",  # no water vapour
        "B,2023-06-15T00:15:00,4000,2,-87.5,0.3,0.75,90.00",  # longer than an hour
        "B,2023-06-15T00:20:00,60,2,-87.5,0.3,0.75,60.00",  # not at zenith
        "B,2023-06-15T00:25:00,60,2,-87.5,-8.9,0.75,90.00",  # kept, negative LWP kept
    ]
    text = "\n" + head + "\n" + "\n".join(body) + "\n# A total of 6 records were found.\n"
    parsed = eso.parse_csv(eso.table("paranal-lhatpro-2"), text)
    r, counts = rows_from_eso(parsed)
    assert r.times.astype(str).tolist() == ["2023-06-15T00:01:00", "2023-06-15T00:25:30"]
    assert r.liquid_water_path.tolist() == [0.3, -8.9]
    assert counts == {
        "rows": 6,
        "kept": 2,
        "no_sky_temperature": 1,
        "no_water_vapour": 1,
        "no_integration_time": 0,
        "integration_over_an_hour": 1,
        "not_at_zenith": 1,
    }


def test_liquid_water_gives_a_second_label_from_the_clear_hours_own_scatter():
    from astroseeing.experiments.cloudflag import HourStats, lwp_labels, lwp_threshold_from

    stats = HourStats(
        hours=np.zeros(6, "datetime64[s]"),
        n_rows=np.array([5, 5, 5, 5, 5, 1]),
        excess=np.zeros(6),
        spread=np.zeros(6),
        water_vapour=np.ones(6),
        liquid_water_path=np.array([-1.0, 0.0, 1.0, 50.0, 0.5, 80.0]),
    )
    flag = np.array([CLEAR, CLEAR, CLEAR, CLOUDY, CLOUDY, NO_DATA], np.int8)
    # Clear hours' LWP -1, 0, 1: median 0, MAD 1 -> 0 + 3 × 1.4826.
    thr = lwp_threshold_from(stats, flag)
    assert thr == pytest.approx(3 * 1.4826)
    assert lwp_labels(stats, thr).tolist() == [CLEAR, CLEAR, CLEAR, CLOUDY, CLEAR, NO_DATA]


@settings(max_examples=50, deadline=None)
@given(
    temps=st.lists(st.floats(-100, 0), min_size=3, max_size=20),
    raise_by=st.floats(0, 10),
)
def test_a_higher_threshold_never_makes_a_clear_hour_cloudy(temps, raise_by):
    r = rows(np.linspace(-29, 29, len(temps)), temps)
    s = hour_stats(r, ENV, T0, 1)
    low = label_hours(s, THR)
    high = label_hours(s, Thresholds(THR.level + raise_by, THR.spread + raise_by))
    assert not ((low == CLEAR) & (high == CLOUDY)).any()


@settings(max_examples=50, deadline=None)
@given(w=st.floats(0.1, 15), shift=st.floats(-5, 5))
def test_water_vapour_moves_the_clear_sky_and_cancels_in_the_excess(w, shift):
    # Rows on the envelope at any water vapour have zero excess.
    t = float(ENV.clear_sky(np.array([w]))[0])
    r = rows([-10, 0, 10], [t + shift] * 3, pwv=w)
    assert hour_stats(r, ENV, T0, 1).excess[0] == pytest.approx(shift, abs=1e-9)


def test_one_radiometer_flagged_end_to_end_on_made_up_nights():
    from astroseeing.experiments.cloudflag import flag_radiometer

    # 40 Nights of rows every 5 min, the Sun "down" 00-09 UTC. Clear sky on -100 + 2 w
    # with 0.5 °C scatter; the Nights of 10-12 June are overcast (+15 °C).
    rng = np.random.default_rng(3)
    t = np.arange("2023-06-01T00:00", "2023-07-11T00:00", 300, dtype="datetime64[s]")
    w = rng.uniform(0.5, 6.0, t.size)
    temp = -100.0 + 2.0 * w + rng.normal(0, 0.5, t.size)
    ev = (t - np.timedelta64(16 * 3600 + 2496, "s")).astype("datetime64[D]")
    overcast = (ev >= np.datetime64("2023-06-10")) & (ev <= np.datetime64("2023-06-12"))
    temp[overcast] += 15.0
    r = Rows(t, temp, w, np.zeros(t.size))
    hh = lambda x: (x.astype("datetime64[h]") - x.astype("datetime64[D]")).astype(int)  # noqa: E731
    sun = np.where(hh(t) < 10, -30.0, 10.0)
    hours = np.arange("2023-06-02T00", "2023-07-10T00", dtype="datetime64[h]").astype(
        "datetime64[s]"
    )
    hour_sun = np.where(hh(hours) < 10, -30.0, 10.0)
    f = flag_radiometer(r, sun, hours[0], hours.size, hour_sun, lon_deg=-70.40)
    assert f.envelope.b == pytest.approx(2.0, abs=0.05)
    assert f.envelope.sigma == pytest.approx(0.5, abs=0.05)
    night_hours = hour_sun < -12
    hev = (hours - np.timedelta64(16 * 3600 + 2496, "s")).astype("datetime64[D]")
    cloudy_n = (
        night_hours & (hev >= np.datetime64("2023-06-10")) & (hev <= np.datetime64("2023-06-12"))
    )
    assert (f.labels[~night_hours] == NO_DATA).all()
    assert (f.labels[cloudy_n] == CLOUDY).all()
    clear_share = (f.labels[night_hours & ~cloudy_n] == CLEAR).mean()
    assert clear_share > 0.97
    assert f.counts["daylight_hours"] == int((~night_hours).sum())
    assert f.counts["suspect_hours"] == 0
