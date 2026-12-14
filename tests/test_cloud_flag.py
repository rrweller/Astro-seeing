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


def test_one_row_is_no_data_and_two_rows_are_judged_on_level_alone():
    # Hour 0: two rows, 0.5 °C apart in excess (a spread over 1 °C SD would be cloudy
    # with three rows), median 0.25: clear. Hour 1: one row: no data.
    r = rows([-20, -5, 50], [-98.0, -97.0, -98.0])
    s = hour_stats(r, ENV, T0, 2)
    assert s.n_rows.tolist() == [2, 1]
    assert s.spread[0] == pytest.approx(np.sqrt(0.5))
    assert label_hours(s, Thresholds(level=3.0, spread=0.5)).tolist() == [CLEAR, NO_DATA]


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
        n_rows=np.array([5, 5, 5, 5, 2]),
        excess=np.array([0.0, 0.5, -0.5, 10.0, 0.0]),
        spread=np.array([0.1, 0.2, 0.4, 5.0, 3.0]),
        water_vapour=np.ones(5),
        liquid_water_path=np.zeros(5),
    )
    thr = thresholds_from(stats, sigma=1.0)
    assert thr.level == pytest.approx(3.0)  # 3 × sigma
    # Hours under the level with 3+ rows: log10 spreads -1, -0.699, -0.398 -> median
    # -0.69897, MAD 0.30103 (log10 2), robust SD 0.44631: 10^(-0.69897 + 3 × 0.44631).
    assert thr.spread == pytest.approx(10 ** (-0.69897 + 3 * 1.4826 * 0.30103), rel=1e-4)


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


def _baseline_rows(rng, nights, per_night, offset_of, cloudy_share=0.3):
    """Rows every few minutes of the given Nights' dark hours (02-08 UTC), clear on
    offset_of(night) + 2 w with 1 °C scatter, a share of them cloudy (+5 to +40 °C)."""
    t = []
    for n in nights:
        day = np.datetime64(n, "D") + np.timedelta64(1, "D")
        t.append(
            day
            + np.timedelta64(2, "h")
            + np.sort(rng.uniform(0, 6 * 3600, per_night)).astype("timedelta64[s]")
        )
    t = np.concatenate(t).astype("datetime64[s]")
    w = rng.uniform(0.5, 6.0, t.size)
    ev = (t - np.timedelta64(60096, "s")).astype("datetime64[D]")
    base = np.array([offset_of(e) for e in ev])
    temp = base + 2.0 * w + rng.normal(0.0, 1.0, t.size)
    cloudy = rng.uniform(size=t.size) < cloudy_share
    temp[cloudy] += rng.uniform(5.0, 40.0, cloudy.sum())
    return Rows(t, temp, w, np.zeros(t.size))


def test_the_baseline_follows_a_radiometer_step_with_one_slope():
    # As radiometer 1 in 2021: the clear sky reads -100 + 2 w until 30 June, then 12 °C
    # warmer. The slope is shared; each Night's offset follows its own side once its
    # ±7-Night window lies on one side.
    from astroseeing.experiments.cloudflag import fit_baseline

    rng = np.random.default_rng(4)
    nights = np.arange("2023-06-01", "2023-08-01", dtype="datetime64[D]")
    step = np.datetime64("2023-07-01")
    off = lambda n: -100.0 if n < step else -88.0  # noqa: E731
    r = _baseline_rows(rng, nights, 60, off)
    base = fit_baseline(r, nights, lon_deg=-70.40)
    assert base.b == pytest.approx(2.0, abs=0.05)
    assert base.sigma == pytest.approx(1.0, abs=0.1)
    far = np.abs((nights - step).astype(int)) > 8
    want = np.where(nights < step, -100.0, -88.0)
    assert np.abs(base.offset[far] - want[far]).max() < 0.4
    assert not base.suspect()[far].any()


def test_nights_without_enough_rows_in_their_window_have_no_baseline():
    from astroseeing.experiments.cloudflag import fit_baseline

    rng = np.random.default_rng(5)
    have = np.arange("2023-06-01", "2023-06-21", dtype="datetime64[D]")
    r = _baseline_rows(rng, have, 40, lambda n: -100.0)
    nights = np.arange("2023-06-01", "2023-07-21", dtype="datetime64[D]")
    base = fit_baseline(r, nights, lon_deg=-70.40, min_rows=50)
    # The last Nights with rows end on 20 June, 40 rows each: from 27 June on, a
    # ±7-Night window holds at most 40.
    late = nights >= np.datetime64("2023-06-27")
    assert np.isnan(base.offset[late]).all()
    assert base.suspect()[late].all()
    assert np.isfinite(base.offset[~late]).all()


def test_a_window_scattering_far_more_than_the_year_is_suspect():
    from astroseeing.experiments.cloudflag import fit_baseline

    # Clear rows scatter 1 °C, except from 15 July, when the radiometer reads anywhere
    # within ±15 °C (as radiometer 1 in August-October 2023).
    rng = np.random.default_rng(6)
    nights = np.arange("2023-05-01", "2023-08-01", dtype="datetime64[D]")
    r = _baseline_rows(rng, nights, 60, lambda n: -100.0)
    ev = (r.times - np.timedelta64(60096, "s")).astype("datetime64[D]")
    bad = ev >= np.datetime64("2023-07-15")
    temp = r.sky_temperature.copy()
    temp[bad] = -100.0 + 2.0 * r.water_vapour[bad] + rng.uniform(-15.0, 15.0, bad.sum())
    base = fit_baseline(Rows(r.times, temp, r.water_vapour, r.liquid_water_path), nights, -70.40)
    sus = base.suspect()
    assert sus[nights >= np.datetime64("2023-07-22")].all()
    assert not sus[nights < np.datetime64("2023-07-07")].any()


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
    assert f.baseline.b == pytest.approx(2.0, abs=0.05)
    assert f.baseline.sigma == pytest.approx(0.5, abs=0.05)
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


def test_the_envelope_ignores_a_block_of_rows_off_their_calibration():
    # As radiometer 1 in early 2021: a third of the rows read ~30 °C warm at every water
    # vapour (on top of 20% cloud). The clear line is still the coldest dense one.
    from astroseeing.experiments.cloudflag import fit_envelope

    rng = np.random.default_rng(2)
    n = 6000
    w = rng.uniform(0.5, 8.0, n)
    t = -100.0 + 2.3 * w + rng.normal(0.0, 1.0, n)
    t[:2000] += 30.0 + rng.normal(0.0, 3.0, 2000)
    t[2000:3200] += rng.uniform(5.0, 40.0, 1200)
    env = fit_envelope(w, t)
    assert env.a == pytest.approx(-100.0, abs=0.2)
    assert env.b == pytest.approx(2.3, abs=0.05)
    assert env.sigma == pytest.approx(1.0, abs=0.1)


# Riley's option 1 (2026-12-14, #138, D122d): Kerber et al.'s nightly label is the main
# reference; the hourly flag is kept only on Nights where it agrees with that label.


def _night_hours(evening_day, labs):
    """Hours 00-08 UTC of the morning after the evening 2023-06-<evening_day>."""
    day = np.datetime64(f"2023-06-{evening_day:02d}", "D") + np.timedelta64(1, "D")
    hours = day.astype("datetime64[s]") + np.arange(len(labs)) * H
    return hours, np.array(labs, np.int8)


def test_a_nights_dfa_label_is_clear_below_alpha_010_and_absent_without_alpha():
    from astroseeing.experiments.dfa import night_label

    assert night_label(0.05) == CLEAR
    assert night_label(0.0999) == CLEAR
    assert night_label(0.10) == CLOUDY  # the paper's "alpha < 0.10" (§3.5)
    assert night_label(0.6) == CLOUDY
    assert night_label(None) == NO_DATA


def test_the_hourly_reference_keeps_only_nights_where_flag_and_dfa_agree():
    from astroseeing.experiments.cloudflag import (
        REF_AGREE,
        REF_DISAGREE,
        REF_FLAG_UNDER_HALF,
        REF_NO_DFA,
        reference_hours,
    )

    c, k, n = CLEAR, CLOUDY, NO_DATA
    parts = [
        _night_hours(16, [c] * 9),  # flag clear, DFA clear: kept
        _night_hours(17, [c, c, k, c, c, c, n, c, c]),  # flag cloudy, DFA cloudy: kept
        _night_hours(18, [c] * 9),  # flag clear, DFA cloudy: dropped
        _night_hours(19, [c] * 9),  # no DFA label: dropped
        _night_hours(20, [c, c, c, c, n, n, n, n, n]),  # under half labelled: dropped
    ]
    # An evening hour (23 UTC, outside 00-08) of the agreeing Night of the 16th: dropped,
    # since the two methods were compared on 00-08 UTC only.
    late = np.array([np.datetime64("2023-06-16T23:00", "s")])
    hours = np.concatenate([p[0] for p in parts] + [late])
    labels = np.concatenate([p[1] for p in parts] + [np.array([c], np.int8)])
    ev = np.datetime64
    dfa = {
        ev("2023-06-16"): c,
        ev("2023-06-17"): k,
        ev("2023-06-18"): k,
        ev("2023-06-20"): c,
    }
    ref, status = reference_hours(hours, labels, dfa, lon_deg=-70.40)
    np.testing.assert_array_equal(ref[:9], [c] * 9)
    np.testing.assert_array_equal(ref[9:18], [c, c, k, c, c, c, n, c, c])
    assert (ref[18:] == NO_DATA).all()
    assert status == {
        ev("2023-06-16"): REF_AGREE,
        ev("2023-06-17"): REF_AGREE,
        ev("2023-06-18"): REF_DISAGREE,
        ev("2023-06-19"): REF_NO_DFA,
        ev("2023-06-20"): REF_FLAG_UNDER_HALF,
    }


def test_the_nightly_check_counts_labelled_nights_of_one_parity():
    from astroseeing.experiments.cloudflag import nightly_check

    ev = np.datetime64
    labels = {
        ev("2023-06-16"): CLEAR,
        ev("2023-06-18"): CLEAR,
        ev("2023-06-20"): CLOUDY,
        ev("2023-06-22"): NO_DATA,  # no alpha: left out, counted
        ev("2023-06-17"): CLOUDY,  # odd: not in the even check
    }
    even = nightly_check(labels, parity="even")
    assert (even.nights, even.clear_nights, even.under_half) == (3, 2, 1)
    odd = nightly_check(labels, parity="odd")
    assert (odd.nights, odd.clear_nights, odd.under_half) == (1, 0, 0)
    with pytest.raises(ValueError):
        nightly_check(labels, parity="all")


def test_rows_out_of_order_in_esos_answer_keep_their_own_values():
    from astroseeing.download import eso
    from astroseeing.experiments.cloudflag import rows_from_eso

    head = (
        "Platform,Date time,Integration time [s],LHATPRO ID,IR temperature [Celsius],"
        "Liquid water path [g/m**2],Precipitable Water Vapour [mm],Telescope Elevation [deg]"
    )
    body = [
        "B,2023-06-15T00:10:00,60,2,-80.0,1.0,1.0,90.00",
        "B,2023-06-15T00:00:00,60,2,-90.0,0.0,0.5,90.00",
        "B,2023-06-15T00:20:00,60,2,-70.0,2.0,2.0,90.00",
    ]
    text = "\n" + head + "\n" + "\n".join(body) + "\n# A total of 3 records were found.\n"
    r, _ = rows_from_eso(eso.parse_csv(eso.table("paranal-lhatpro-2"), text))
    assert r.times.astype(str).tolist() == [
        "2023-06-15T00:00:30",
        "2023-06-15T00:10:30",
        "2023-06-15T00:20:30",
    ]
    assert r.sky_temperature.tolist() == [-90.0, -80.0, -70.0]
    assert r.water_vapour.tolist() == [0.5, 1.0, 2.0]
    assert r.liquid_water_path.tolist() == [0.0, 1.0, 2.0]


def test_a_nan_alpha_has_no_label():
    from astroseeing.experiments.dfa import night_label

    assert night_label(float("nan")) == NO_DATA


def test_the_nightly_checks_counts_are_plain_integers():
    from astroseeing.experiments.cloudflag import nightly_check

    res = nightly_check({np.datetime64("2023-06-16"): CLEAR}, parity="even")
    assert type(res.nights) is int and type(res.clear_nights) is int
