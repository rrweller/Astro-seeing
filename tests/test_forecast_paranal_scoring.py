"""Paranal scoring (F1 spec Module 9, Testing seam 4; ticket #68; D54 items 5-7, D89).

Hand-made ESO answers go through the real ESO reader (``download.eso.parse_csv``, the
typed table C8's fetcher returns) and hand-made forecast nights through the three
public functions: ``hour_values``, ``match`` and ``score``. Every expected number is
worked out by hand in the test that uses it.

Medians of seeing are taken in J (Riley, 2026-12-03). Seeing is proportional to
J^(3/5), so the constant of the conversion cancels and two seeing values a and b
averaged in J give ((a^(5/3) + b^(5/3)) / 2)^(3/5); the hand values use that form.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import logging
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from astroseeing.download import eso
from astroseeing.forecast.paranal import (
    N_TOO_SMALL,
    SCORED_SERIES,
    CheckNight,
    EsoHours,
    ForecastHours,
    ForecastMissing,
    MatchedNight,
    hour_values,
    match,
    median_in_j,
    min_matched_hours,
    pair_statistics,
    quartiles_in_j,
    score,
)
from astroseeing.forecast.tonight import RunInfo, sun_track

UTC = dt.UTC
FIXTURES = Path(__file__).parent / "fixtures" / "eso"
NIGHT = dt.date(2026, 11, 13)
#: The Night of 13 November 2026 at Paranal starts at local mean solar noon, 16:41:36
#: UTC (longitude -70.40°), so its 24 hours are 17:00 UTC on the 13th to 16:00 on the 14th.
HOURS = tuple(dt.datetime(2026, 11, 13, 17, tzinfo=UTC) + dt.timedelta(hours=k) for k in range(24))
#: Dark time, hand-set: the hours 01:00 to 08:00 UTC on the 14th (8 counted hours).
DARK = tuple(t.day == 14 and 1 <= t.hour <= 8 for t in HOURS)
CHECK_NIGHT = CheckNight(NIGHT, HOURS, DARK)

DIMM_HEADER = 'Date time,DIMM Seeing ["],Airmass'
MASS_HEADER = (
    'Date time,Free Atmosphere Seeing ["],MASS Turb Altitude [m],'
    'MASS-DIMM Cn2 fraction at ground,MASS-DIMM Seeing ["]'
)
Samples = list[tuple[dt.datetime, str]]


def at(hour: int, minute: int = 0, second: int = 0) -> dt.datetime:
    """A UTC time in the Night: hours 17-23 are on the 13th, 0-16 on the 14th."""
    return dt.datetime(2026, 11, 13 if hour >= 17 else 14, hour, minute, second, tzinfo=UTC)


def stamp(t: dt.datetime) -> str:
    """A time as ESO writes it."""
    return f"{t:%Y-%m-%dT%H:%M:%S}"


def eso_answer(key: str, header: str, rows: list[str]) -> eso.EsoRows:
    """An ESO answer in ESO's layout (D65) with the data rows given, read by the real
    ESO reader."""
    footer = f"# A total of {len(rows)} records were found matching the provided criteria."
    return eso.parse_csv(eso.table(key), "\n".join(["", header, *rows, "", footer]) + "\n")


def dimm(samples: Samples) -> eso.EsoRows:
    """A Paranal DIMM answer; each sample is (time, the seeing field as ESO would write
    it). The airmass is 1.2 in every row."""
    rows = [f"{stamp(t)},{seeing},1.2" for t, seeing in samples]
    return eso_answer("paranal-dimm", DIMM_HEADER, rows)


def spread(hour: int, values: list[float | str]) -> Samples:
    """``values`` as samples one minute apart from hh-0:20 on."""
    start = at(hour) - dt.timedelta(minutes=20)
    return [(start + dt.timedelta(minutes=k), str(v)) for k, v in enumerate(values)]


# --- hour values ----------------------------------------------------------------------


def test_hour_value_is_the_median_with_count_and_quartiles_taken_in_j():
    # Ten samples 0.1 … 1.0″. The median averages the 5th and 6th, 0.5 and 0.6″, in J:
    # ((0.5^(5/3) + 0.6^(5/3)) / 2)^0.6 = ((0.31498 + 0.42682) / 2)^0.6 = 0.55151″
    # (0.55 as a mean of the seeing values). The quartiles (linear interpolation between
    # order statistics, in J) sit at positions 2.25 and 6.75 from zero:
    # (0.75 × 0.3^(5/3) + 0.25 × 0.4^(5/3))^0.6 = 0.32689″ (0.325 in seeing) and
    # (0.25 × 0.7^(5/3) + 0.75 × 0.8^(5/3))^0.6 = 0.77581″ (0.775 in seeing).
    values = [0.7, 0.1, 1.0, 0.4, 0.3, 0.9, 0.2, 0.6, 0.5, 0.8]

    hours = hour_values(dimm(spread(2, values)), CHECK_NIGHT)

    v = hours["seeing"].at(at(2))
    assert v.n == 10
    assert v.median == pytest.approx(0.5515142, abs=1e-7)
    assert v.q1 == pytest.approx(0.3268892, abs=1e-7)
    assert v.q3 == pytest.approx(0.7758122, abs=1e-7)
    assert v.reason is None
    assert hours.min_samples == 10  # the rule applied is on the record


def test_two_middle_samples_are_averaged_in_j_not_in_seeing():
    # Riley, 2026-12-03 (D54 item 5 as amended): middle samples 0.6 and 0.9″ give
    # ((0.6^(5/3) + 0.9^(5/3)) / 2)^0.6 = ((0.42682 + 0.83895) / 2)^0.6 = 0.760″; their
    # mean as seeing values would be 0.750″.
    even = [0.3, 0.4, 0.5, 0.55, 0.6, 0.9, 1.0, 1.1, 1.2, 1.3]
    # With an odd count the median is the middle sample itself, 0.6″ either way.
    odd = [0.3, 0.4, 0.5, 0.55, 0.58, 0.6, 0.9, 1.0, 1.1, 1.2, 1.3]

    seeing = hour_values(dimm(spread(2, even) + spread(3, odd)), CHECK_NIGHT)["seeing"]

    assert seeing.at(at(2)).median == pytest.approx(0.7599709, abs=1e-7)
    assert seeing.at(at(2)).median != pytest.approx(0.750, abs=1e-3)
    assert seeing.at(at(3)).median == pytest.approx(0.6)

    # The helper the nightly medians use, on D58 item 6's own example: 0.2, 0.2, 1.4 and
    # 1.4″ give ((0.2^(5/3) + 1.4^(5/3)) / 2)^0.6 = 0.945″ in J, 0.800″ in seeing.
    assert median_in_j([0.2, 1.4, 0.2, 1.4]) == pytest.approx(0.945125, abs=1e-6)
    assert quartiles_in_j([0.6, 0.9]) == pytest.approx(
        # a quarter, half and three quarters of the way from 0.42682 to 0.83895 in J
        (0.6831184, 0.7599709, 0.8319531),
        abs=1e-7,
    )
    assert median_in_j([0.0, 0.0, 0.5]) == 0.0  # a seeing of zero is J = 0
    for bad in ([], [0.5, -0.1], [0.5, float("nan")]):
        with pytest.raises(ValueError, match="zero or above"):
            median_in_j(bad)


def test_columns_that_are_not_seeing_keep_plain_medians():
    # The airmass (unit 1) and MASS's turbulence altitude (m) have no J. Ten altitudes
    # with middle values 3000 and 5000 m give 4000 m, the plain mean (the seeing rule
    # would give 4083 m); the quartiles sit at 1000 + 0.25 × 1000 and
    # 7000 + 0.75 × 1000. A value of zero there is a value, not a drop.
    altitudes = [0, 500, 1000, 2000, 3000, 5000, 6000, 7000, 8000, 9000]
    rows = [f"{stamp(t)},0.5,{altitude},0.3,1.0" for t, altitude in spread(2, altitudes)]

    mass = hour_values(eso_answer("paranal-mass", MASS_HEADER, rows), CHECK_NIGHT)

    altitude = mass["turbulence_altitude"]
    v = altitude.at(at(2))
    assert (v.n, v.median, v.q1, v.q3) == (10, 4000.0, 1250.0, 6750.0)
    assert (altitude.unit, altitude.nonpositive) == ("m", 0)
    assert mass["free_atmosphere_seeing"].unit == "arcsec"


def test_an_hour_with_nine_samples_has_no_value_and_ten_has_one():
    nine = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3]
    rows = dimm(spread(2, nine) + spread(3, [*nine, 1.4]))

    seeing = hour_values(rows, CHECK_NIGHT)["seeing"]

    short = seeing.at(at(2))
    assert (short.n, short.median, short.q1, short.q3) == (9, None, None, None)
    assert short.reason == "too_few_samples"
    full = seeing.at(at(3))
    assert (full.n, full.reason) == (10, None)
    # the 5th and 6th, 0.9 and 1.0″, averaged in J: ((0.83895 + 1) / 2)^0.6
    assert full.median == pytest.approx(0.9508770, abs=1e-7)
    with pytest.raises(ValueError, match="min_samples"):
        hour_values(rows, CHECK_NIGHT, min_samples=0)


def test_a_sample_at_half_past_belongs_to_the_next_hour():
    # [hh-0:30, hh+0:30): 01:30:00 is in the 02:00 hour, 02:30:00 in the 03:00 hour.
    edge = [(at(1, 30), "0.5"), (at(2, 29, 59), "0.6"), (at(2, 30), "0.7"), (at(1, 29, 59), "0.8")]

    seeing = hour_values(dimm(edge), CHECK_NIGHT)["seeing"]

    assert [seeing.at(at(h)).n for h in (1, 2, 3)] == [1, 2, 1]


def test_an_hour_without_rows_is_monitor_off_and_one_with_empty_values_is_too_few():
    # 02:00 has no row at all. 03:00 has 12 rows, but ESO left the seeing empty in all.
    rows = dimm(spread(3, [""] * 12))

    seeing = hour_values(rows, CHECK_NIGHT)["seeing"]

    off = seeing.at(at(2))
    assert (off.rows, off.n, off.median, off.reason) == (0, 0, None, "monitor_off")
    empty = seeing.at(at(3))
    assert (empty.rows, empty.n, empty.median, empty.reason) == (12, 0, None, "too_few_samples")


def test_rows_the_reader_left_out_cannot_be_placed_in_an_hour_and_stay_counted():
    # 02:00 holds only a row with a field too few and a row whose time cannot be read.
    # The ESO reader leaves both out, so no readable row is in the window: the hour is
    # "monitor_off", and the two rows are counted for the whole answer.
    rows = eso_answer(
        "paranal-dimm", DIMM_HEADER, [f"{stamp(at(2))},0.7", "2026-11-14 at two,0.7,1.2"]
    )

    hours = hour_values(rows, CHECK_NIGHT)

    v = hours["seeing"].at(at(2))
    assert (v.rows, v.n, v.reason) == (0, 0, "monitor_off")
    counts = hours.counts()
    assert (counts["rows"], counts["malformed_rows"], counts["bad_times"]) == (2, 1, 1)
    assert counts["columns"]["seeing"]["monitor_off"] == 24


def test_values_left_out_are_counted_and_nothing_is_clipped():
    # Fifteen rows in the 02:00 window: one empty, two non-numeric, a negative seeing
    # and a seeing of zero (neither has a J: left out and counted as "nonpositive"),
    # and ten usable numbers, of which one is huge. It stays: sorted, the ten are
    # 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 45.0, and the median averages 0.7
    # and 0.8″ in J: ((0.7^(5/3) + 0.8^(5/3)) / 2)^0.6 = 0.75111″.
    fields = ["0.6", "", "nan", "-0.2", "0.3", "n/a", "0", "0.4", "0.5", "0.7", "0.8", "0.9"]
    rows = dimm([*spread(2, [*fields, "1.0", "1.1", "45.0"]), (at(16, 35), "0.9")])

    hours = hour_values(rows, CHECK_NIGHT)

    v = hours["seeing"].at(at(2))
    assert (v.rows, v.n) == (15, 10)
    assert v.median == pytest.approx(0.7511107, abs=1e-7)
    # 16:35 on the 14th is after the last hour's window ([15:30, 16:30)): counted, not used.
    assert hours.counts() == {
        "rows": 16,
        "malformed_rows": 0,
        "bad_times": 0,
        "duplicate_times": 0,
        "out_of_order_times": 0,
        "rows_outside_night": 1,
        "columns": {
            "seeing": {
                "samples": 10,
                "samples_not_used": 0,
                "missing": 1,
                "nonnumeric": 2,
                "nonpositive": 2,
                "samples_outside_night": 1,
                "hours_with_value": 1,
                "monitor_off": 23,
                "too_few_samples": 0,
            },
            "airmass": {
                "samples": 15,
                "samples_not_used": 0,
                "missing": 0,
                "nonnumeric": 0,
                "nonpositive": 0,
                "samples_outside_night": 1,
                "hours_with_value": 1,
                "monitor_off": 23,
                "too_few_samples": 0,
            },
        },
    }


@given(
    rows=st.lists(
        st.tuples(
            st.integers(-3 * 3600, 27 * 3600),  # seconds from 17:00 UTC, past both ends
            st.sampled_from(["0.8", "1.3", "", "nan", "x", "0", "-0.4"]),
        ),
        max_size=60,
    )
)
def test_every_row_is_used_dropped_or_outside_the_night_and_counted(rows):
    answer = dimm([(HOURS[0] + dt.timedelta(seconds=s), field) for s, field in rows])

    hours = hour_values(answer, CHECK_NIGHT, min_samples=3)

    counts = hours.counts()
    seeing = counts["columns"]["seeing"]
    assert counts["rows"] == len(rows)
    assert len(rows) == (
        seeing["samples"]
        + seeing["samples_outside_night"]
        + seeing["missing"]
        + seeing["nonnumeric"]
        + seeing["nonpositive"]
    )
    assert seeing["nonpositive"] == sum(field in ("0", "-0.4") for _, field in rows)
    assert seeing["hours_with_value"] + seeing["monitor_off"] + seeing["too_few_samples"] == 24
    # The samples behind the hour values are those not in an hour with too few.
    used = sum(v.n for v in hours["seeing"].values if v.reason is None)
    assert used == seeing["samples"] - seeing["samples_not_used"]
    # the airmass is a number in every row, so its samples outside are the rows outside
    assert counts["rows_outside_night"] == counts["columns"]["airmass"]["samples_outside_night"]
    # Every hour value lies between the smallest and the largest usable sample.
    for v in hours["seeing"].values:
        if v.reason is None:
            assert 0.8 - 1e-9 <= v.q1 <= v.median <= v.q3 <= 1.3 + 1e-9


def test_real_eso_answers_give_hour_values_with_their_counts():
    # C8's saved answers (tests/fixtures/eso, CC BY 4.0, ESO): 8 rows each from
    # 00:00:13 to 00:09:36 UTC on 14 November 2026, all in the 00:00 hour's window.
    # Eight samples are fewer than ten, so neither table has an hour value there.
    for key, column in (("paranal-dimm", "seeing"), ("paranal-mass", "free_atmosphere_seeing")):
        rows = eso.parse_csv(eso.table(key), (FIXTURES / f"{key}.csv").read_text())

        hours = hour_values(rows, CHECK_NIGHT)

        assert hours.table == key
        v = hours[column].at(at(0))
        assert (v.rows, v.n, v.median, v.reason) == (8, 8, None, "too_few_samples")
        counts = hours.counts()["columns"][column]
        assert (counts["samples"], counts["too_few_samples"], counts["monitor_off"]) == (8, 1, 23)
        assert (counts["samples_not_used"], counts["nonpositive"]) == (8, 0)

    # With the rule relaxed to 8 samples, the DIMM median averages the 4th and 5th of
    # 0.746, 0.824, 0.828, 0.849, 0.866, 0.945, 0.993, 1.089 in J:
    # ((0.849^(5/3) + 0.866^(5/3)) / 2)^0.6 = 0.857528″ (0.857500 as a mean in seeing).
    dimm_rows = eso.parse_csv(
        eso.table("paranal-dimm"), (FIXTURES / "paranal-dimm.csv").read_text()
    )
    relaxed = hour_values(dimm_rows, CHECK_NIGHT, min_samples=8)
    assert relaxed.min_samples == 8
    assert relaxed["seeing"].at(at(0)).median == pytest.approx(0.8575281, abs=1e-7)


def test_a_check_night_counts_the_dark_hours_of_a_sun_track(ephemeris):
    # Paranal on 13 November 2026, by the project's Skyfield-based solar module: the Sun
    # stands at -12.4° at 00:00 UTC, -24.1° at 01:00, -22.5° at 08:00 and -10.7° at
    # 09:00, so the hours 01:00 to 08:00 are dark time: the eight counted hours.
    sun = sun_track(-24.62794830, -70.40479659, at(18), *ephemeris)
    assert sun.altitude_deg[HOURS.index(at(0))] == pytest.approx(-12.39, abs=0.01)
    assert sun.altitude_deg[HOURS.index(at(1))] == pytest.approx(-24.06, abs=0.01)

    night = CheckNight.from_sun(sun)

    assert night.night == NIGHT
    assert night.hours == HOURS
    assert night.counted_hours == tuple(at(h) for h in range(1, 9))
    assert night == CHECK_NIGHT


def test_a_night_must_be_24_consecutive_utc_hours():
    with pytest.raises(ValueError, match="24"):
        CheckNight(NIGHT, HOURS[:23], DARK[:23])
    with pytest.raises(ValueError, match="consecutive"):
        CheckNight(NIGHT, (*HOURS[:23], HOURS[23] + dt.timedelta(hours=1)), DARK)
    with pytest.raises(ValueError, match="hh:00"):
        CheckNight(NIGHT, tuple(t + dt.timedelta(minutes=5) for t in HOURS), DARK)
    with pytest.raises(ValueError, match="UTC"):
        CheckNight(NIGHT, tuple(t.replace(tzinfo=None) for t in HOURS), DARK)


# --- matched hours --------------------------------------------------------------------

RUN = RunInfo(run_id=41, run_time=dt.datetime(2026, 11, 13, 18, tzinfo=UTC))


def steady(hour: int, field: str, n: int = 10) -> Samples:
    """``n`` samples with the same field(s) in the hour's window: their median is the field."""
    return spread(hour, [field] * n)


def dimm_hours(
    by_hour: dict[int, float],
    night: CheckNight = CHECK_NIGHT,
    few: dict[int, int] | None = None,
) -> EsoHours:
    """DIMM hour values: ``by_hour[h]`` is the seeing hour value at hh:00, from ten equal
    samples (or ``few[h]`` of them)."""
    few = few or {}
    shift = night.hours[0] - HOURS[0]
    samples = [
        (t + shift, f) for h, v in by_hour.items() for t, f in steady(h, str(v), few.get(h, 10))
    ]
    return hour_values(dimm(samples), night)


def mass_hours(
    by_hour: dict[int, float | tuple[float, float, float]],
    night: CheckNight = CHECK_NIGHT,
    few: dict[int, int] | None = None,
) -> EsoHours:
    """MASS hour values: ``by_hour[h]`` is the free-atmosphere seeing at hh:00, or (that,
    the turbulence altitude in m, the ground fraction), from ten equal rows (or ``few[h]``)."""
    few = few or {}
    shift = night.hours[0] - HOURS[0]
    rows = []
    for h, v in by_hour.items():
        free, altitude, fraction = v if isinstance(v, tuple) else (v, 4000.0, 0.3)
        fields = f"{free},{altitude},{fraction},1.0"
        rows += [f"{stamp(t + shift)},{f}" for t, f in steady(h, fields, few.get(h, 10))]
    return hour_values(eso_answer("paranal-mass", MASS_HEADER, rows), night)


def forecast(
    by_hour: dict[int, dict[str, float | None] | str],
    *,
    default: dict[str, float | None] | str = "no_run",
    family: str = "gfs",
    cn2_model: str = "osborn_sarazin",
    step_h: int = 1,
    night: CheckNight = CHECK_NIGHT,
    run: RunInfo | None = RUN,
) -> ForecastHours:
    """One family's values for the Night: ``by_hour[h]`` is what it has at hh:00 UTC, as
    its series values or as the reason it has none; other hours get ``default``."""
    values = tuple(
        ForecastMissing(v) if isinstance(v := by_hour.get(t.hour, default), str) else v
        for t in night.hours
    )
    return ForecastHours(night, family, cn2_model, step_h, run, values)


def gfs_all_night() -> ForecastHours:
    """GFS with all three seeing series on every counted hour: free-atmosphere seeing
    0.40″ at 01:00 rising 0.05″ an hour to 0.75″ at 08:00; total 0.2″ above it; total
    with the relocation 0.5″ above it."""
    by_hour = {}
    for h in range(1, 9):
        free = 0.40 + 0.05 * (h - 1)
        by_hour[h] = {"free_atmosphere": free, "total": free + 0.2, "total_relocated": free + 0.5}
    return forecast(by_hour)


def test_only_hours_with_a_forecast_value_and_an_eso_hour_value_are_matched():
    # MASS has hour values at 02-05 UTC, DIMM at 01-05 UTC; the monitors were off after.
    mass = mass_hours({2: 0.50, 3: 0.60, 4: 0.40, 5: 0.70})
    dimm_ = dimm_hours({1: 0.9, 2: 1.0, 3: 0.8, 4: 1.1, 5: 1.2})

    night = match(gfs_all_night(), [dimm_, mass])

    assert (night.night, night.family, night.cn2_model, night.run) == (
        NIGHT,
        "gfs",
        "osborn_sarazin",
        RUN,
    )
    assert night.counted_hours == tuple(at(h) for h in range(1, 9))
    # The rule applied is on the record: an hourly model, so four matched hours.
    assert (night.step_h, night.min_matched_hours) == (1, 4)

    free = night["free_atmosphere"]
    assert (free.eso_table, free.eso_column) == ("paranal-mass", "free_atmosphere_seeing")
    assert [m.hour for m in free.matched] == [at(2), at(3), at(4), at(5)]
    assert [m.forecast for m in free.matched] == pytest.approx([0.45, 0.50, 0.55, 0.60])
    assert [m.eso for m in free.matched] == pytest.approx([0.50, 0.60, 0.40, 0.70])
    first = free.matched[0]
    assert (first.eso_n, first.eso_q1, first.eso_q3) == pytest.approx((10, 0.50, 0.50))
    assert (free.hours_with_eso, free.matched_hours) == (4, 4)
    assert [(u.hour, u.reason) for u in free.unmatched] == [
        (at(1), "monitor_off"),
        (at(6), "monitor_off"),
        (at(7), "monitor_off"),
        (at(8), "monitor_off"),
    ]
    # Both medians over the same four matched hours, each averaging its two middle
    # values in J: the forecast's 0.45, 0.50, 0.55, 0.60 give
    # ((0.50^(5/3) + 0.55^(5/3)) / 2)^0.6 = 0.52540″ (0.525 in seeing); ESO's 0.40,
    # 0.50, 0.60, 0.70 give ((0.5^(5/3) + 0.6^(5/3)) / 2)^0.6 = 0.55151″ (0.55).
    assert free.status == "scored"
    assert free.forecast_median == pytest.approx(0.5253968, abs=1e-7)
    assert free.eso_median == pytest.approx(0.5515142, abs=1e-7)

    total = night["total"]
    assert (total.eso_table, total.eso_column) == ("paranal-dimm", "seeing")
    assert [m.hour for m in total.matched] == [at(h) for h in range(1, 6)]
    # Five matched hours, so each median is the middle value itself. Forecast total
    # 0.60, 0.65, 0.70, 0.75, 0.80: 0.70. DIMM 0.8, 0.9, 1.0, 1.1, 1.2: 1.0.
    assert total.forecast_median == pytest.approx(0.70)
    assert total.eso_median == pytest.approx(1.0)

    relocated = night["total_relocated"]
    assert (relocated.eso_table, relocated.eso_column) == ("paranal-dimm", "seeing")
    assert relocated.forecast_median == pytest.approx(1.00)  # 0.90, 0.95, 1.00, 1.05, 1.10
    assert relocated.eso_median == pytest.approx(1.0)


def test_nightly_medians_are_taken_in_j_on_both_sides():
    # D58 item 6's example, now this check's rule too (Riley, 2026-12-03): four matched
    # hours at 0.2, 0.2, 1.4 and 1.4″ have the median
    # ((0.2^(5/3) + 1.4^(5/3)) / 2)^0.6 = ((0.06840 + 1.75207) / 2)^0.6 = 0.945″,
    # not the 0.800″ of a mean of the two middle seeing values. The same rule on both
    # sides: the forecast holds those four values, and so does ESO.
    values = {2: 0.2, 3: 1.4, 4: 0.2, 5: 1.4}
    fc = forecast({h: {"free_atmosphere": v} for h, v in values.items()}, default={})

    night = match(fc, [mass_hours(values), dimm_hours({})])

    free = night["free_atmosphere"]
    assert free.status == "scored"
    assert free.forecast_median == pytest.approx(0.945125, abs=1e-6)
    assert free.eso_median == pytest.approx(0.945125, abs=1e-6)
    assert free.forecast_median != pytest.approx(0.800, abs=1e-3)


SEEING = {"free_atmosphere": 0.5, "total": 0.8, "total_relocated": 1.1}


def test_every_unmatched_hour_gets_its_reason():
    # One counted hour for each reason, and 08:00 matched:
    #   01 no run reaches it        05 the column gave no free-atmosphere value
    #   02 IFS-style off-step       06 MASS has no row in the window
    #   03 the run was stale        07 MASS has 5 samples
    #   04 the run lacks the step
    fc = forecast(
        {
            1: "no_run",
            2: "off_step",
            3: "stale_run",
            4: "partial",
            5: {**SEEING, "free_atmosphere": None},
            6: SEEING,
            7: SEEING,
            8: SEEING,
        }
    )
    mass = mass_hours(dict.fromkeys((1, 2, 3, 4, 5, 7, 8), 0.6), few={7: 5})
    dimm_ = dimm_hours(dict.fromkeys(range(2, 9), 1.0))

    night = match(fc, [mass, dimm_])

    free = night["free_atmosphere"]
    assert [m.hour for m in free.matched] == [at(8)]
    assert [(u.hour.hour, u.reason) for u in free.unmatched] == [
        (1, "no_run"),
        (2, "off_step"),
        (3, "stale_run"),
        (4, "partial"),
        (5, "no_value"),
        (6, "monitor_off"),
        (7, "too_few_samples"),
    ]
    assert free.reason_counts() == {
        "no_run": 1,
        "stale_run": 1,
        "off_step": 1,
        "partial": 1,
        "no_value": 1,
        "monitor_off": 1,
        "too_few_samples": 1,
    }
    assert free.hours_with_eso == 6  # 01-05 and 08
    # One matched hour is fewer than four: the Night is not scored in this series.
    assert (free.status, free.scored, free.matched_hours) == ("too_few_matched_hours", False, 1)
    assert (free.forecast_median, free.eso_median) == (None, None)

    # Total seeing has a value at 05:00, so 05-08 are matched against DIMM: four hours.
    total = night["total"]
    assert [m.hour.hour for m in total.matched] == [5, 6, 7, 8]
    assert total.status == "scored"
    # At 01:00 both sides lack a value: the hour counts under the forecast's reason, and
    # the record keeps both.
    first = total.unmatched[0]
    assert (first.hour, first.reason) == (at(1), "no_run")
    assert (first.forecast_reason, first.eso_reason) == ("no_run", "monitor_off")
    second = total.unmatched[1]
    assert (second.forecast_reason, second.eso_reason) == ("off_step", None)


def test_a_night_of_an_hourly_model_needs_at_least_four_matched_hours():
    fc = forecast({}, default=SEEING)
    mass = mass_hours({2: 0.4, 3: 0.6, 4: 0.8})  # three matched hours
    dimm_ = dimm_hours({2: 0.9, 3: 1.0, 4: 1.3, 5: 1.1})  # four

    night = match(fc, [mass, dimm_])

    assert night.min_matched_hours == 4
    three = night["free_atmosphere"]
    assert (three.matched_hours, three.status) == (3, "too_few_matched_hours")
    assert (three.forecast_median, three.eso_median) == (None, None)
    four = night["total"]
    assert (four.matched_hours, four.status) == (4, "scored")
    assert four.forecast_median == pytest.approx(0.8)
    # 0.9, 1.0, 1.1, 1.3: 1.0 and 1.1″ averaged in J, ((1 + 1.1^(5/3)) / 2)^0.6
    assert four.eso_median == pytest.approx(1.0507935, abs=1e-7)


def ifs(hours_with_a_step: tuple[int, ...]) -> ForecastHours:
    """IFS, with a value every 3 hours: the given hours have one, the others are off-step."""
    return forecast(dict.fromkeys(hours_with_a_step, SEEING), default="off_step", step_h=3)


def test_a_night_of_a_three_hourly_model_needs_two_matched_hours():
    # Riley, 2026-12-03 (D54 item 6 as amended): in December and January Paranal's dark
    # time holds only two of IFS's hours, 03:00 and 06:00 UTC, so a 3-hourly model
    # needs 2 matched hours where an hourly one needs 4. Here MASS has hour values at
    # both (0.6 and 0.9″) and DIMM at 03:00 only.
    mass = mass_hours({3: 0.6, 6: 0.9})
    dimm_ = dimm_hours({3: 1.0})

    night = match(ifs((0, 3, 6, 9)), [mass, dimm_])

    assert (night.step_h, night.min_matched_hours) == (3, 2)
    two = night["free_atmosphere"]
    assert (two.matched_hours, two.status) == (2, "scored")
    assert [m.hour for m in two.matched] == [at(3), at(6)]
    assert two.forecast_median == pytest.approx(0.5)
    # ESO's 0.6 and 0.9″ averaged in J: ((0.6^(5/3) + 0.9^(5/3)) / 2)^0.6 = 0.760″.
    assert two.eso_median == pytest.approx(0.7599709, abs=1e-7)
    one = night["total"]
    assert (one.matched_hours, one.status) == (1, "too_few_matched_hours")
    assert (one.forecast_median, one.eso_median) == (None, None)
    # The six counted hours between IFS's steps are listed as off-step, as before.
    assert two.reason_counts()["off_step"] == 6

    # The same two matched hours from an hourly model are too few: it still needs four.
    hourly = match(forecast({3: SEEING, 6: SEEING}), [mass, dimm_])
    assert hourly.min_matched_hours == 4
    assert hourly["free_atmosphere"].status == "too_few_matched_hours"


def test_the_minimum_of_matched_hours_comes_from_the_step_interval():
    assert (min_matched_hours(1), min_matched_hours(3)) == (4, 2)
    # No minimum is decided for any other interval: it is refused, not guessed.
    for step_h in (0, 2, 6, 1.5, True, None):
        with pytest.raises(ValueError, match="no minimum of matched hours"):
            min_matched_hours(step_h)
    with pytest.raises(ValueError, match="every 6 h"):
        forecast({}, default=SEEING, step_h=6)


def test_hours_that_are_not_counted_are_never_matched_or_listed():
    # 00:00 (twilight: the Sun at -12°) and 09:00 have both a forecast value and ESO
    # hour values, but are not counted hours.
    fc = forecast({}, default=SEEING)
    hours = dict.fromkeys(range(0, 10), 0.7)

    night = match(fc, [mass_hours(hours), dimm_hours(hours)])

    for name in ("free_atmosphere", "total", "total_relocated"):
        s = night[name]
        assert [m.hour.hour for m in s.matched] == list(range(1, 9))
        assert s.unmatched == ()
        assert s.hours_with_eso == 8


def test_hbar_and_ground_fraction_are_carried_along_not_scored():
    values = {**SEEING, "hbar": 5200.0, "ground_fraction": 0.42}
    fc = forecast({}, default=values)
    mass = mass_hours(dict.fromkeys(range(1, 9), (0.6, 3900.0, 0.35)))

    night = match(fc, [mass, dimm_hours({})])

    hbar = night["hbar"]
    assert (hbar.eso_table, hbar.eso_column) == ("paranal-mass", "turbulence_altitude")
    assert [(m.forecast, m.eso) for m in hbar.matched] == [(5200.0, 3900.0)] * 8
    fraction = night["ground_fraction"]
    assert (fraction.eso_table, fraction.eso_column) == ("paranal-mass", "ground_fraction")
    assert [(m.forecast, m.eso) for m in fraction.matched] == [(0.42, 0.35)] * 8
    # Eight matched hours, but these series are never scored: no status but "carried",
    # no medians.
    for s in (hbar, fraction):
        assert (s.status, s.scored, s.forecast_median, s.eso_median) == (
            "carried",
            False,
            None,
            None,
        )


def test_match_refuses_inputs_that_do_not_belong_together():
    fc = forecast({}, default=SEEING)
    other = CheckNight(
        NIGHT + dt.timedelta(days=1), tuple(t + dt.timedelta(days=1) for t in HOURS), DARK
    )
    with pytest.raises(ValueError, match="another Night"):
        match(fc, [mass_hours({}), dimm_hours({}, night=other)])
    # the same hours with other counted hours are not the same Night either
    recount = CheckNight(NIGHT, HOURS, tuple(not c for c in DARK))
    with pytest.raises(ValueError, match="another Night"):
        match(fc, [mass_hours({}, night=recount), dimm_hours({})])
    with pytest.raises(ValueError, match="paranal-dimm"):
        match(fc, [mass_hours({})])
    with pytest.raises(ValueError, match="twice"):
        match(fc, [mass_hours({}), mass_hours({}), dimm_hours({})])
    # A column in another unit than the series it is compared with (here: MASS's
    # free-atmosphere seeing relabelled as metres) is refused, not compared.
    mass = mass_hours({})
    metres = dataclasses.replace(mass["free_atmosphere_seeing"], unit="m")
    relabelled = dataclasses.replace(
        mass, columns={**mass.columns, "free_atmosphere_seeing": metres}
    )
    with pytest.raises(ValueError, match="free_atmosphere is compared in 'arcsec'"):
        match(fc, [relabelled, dimm_hours({})])


def test_forecast_hours_refuse_values_that_cannot_be_scored():
    with pytest.raises(ValueError, match="unknown series"):
        forecast({}, default={"free_atmosfere": 0.5})
    with pytest.raises(ValueError, match="finite"):
        forecast({}, default={"total": float("nan")})
    with pytest.raises(ValueError, match="finite"):
        forecast({}, default={"total": True})  # a flag is not a seeing
    with pytest.raises(ValueError, match="cannot be negative"):
        forecast({}, default={"total": -0.1})
    with pytest.raises(ValueError, match="no run"):
        forecast({}, default=SEEING, run=None)
    with pytest.raises(ValueError, match="24"):
        ForecastHours(CHECK_NIGHT, "gfs", "tatarskii", 1, RUN, (ForecastMissing("no_run"),) * 23)
    with pytest.raises(ValueError, match="reason"):
        ForecastMissing("monitor_off")
    # numpy's numbers are numbers: a float32 or an integer straight from an array is taken
    fc = forecast({}, default={"total": np.float32(0.75), "hbar": np.int64(5200)})
    as_given = match(fc, [mass_hours({}), dimm_hours(dict.fromkeys(range(1, 9), 1.0))])
    assert as_given["total"].forecast_median == pytest.approx(0.75)
    # a family with no run at all is every hour unmatched, for that reason
    no_run = match(forecast({}, run=None), [mass_hours({}), dimm_hours({})])
    assert no_run.run is None
    assert no_run["total"].reason_counts()["no_run"] == 8


hour_strategy = st.one_of(
    st.sampled_from(["no_run", "stale_run", "off_step", "partial"]),
    st.fixed_dictionaries(
        {},
        optional={
            name: st.one_of(st.none(), st.floats(0.1, 3.0))
            for name in ("free_atmosphere", "total", "total_relocated", "hbar", "ground_fraction")
        },
    ),
)


@given(
    by_hour=st.lists(hour_strategy, min_size=24, max_size=24),
    mass_n=st.lists(st.integers(0, 12), min_size=24, max_size=24),
    dimm_n=st.lists(st.integers(0, 12), min_size=24, max_size=24),
    counted=st.lists(st.booleans(), min_size=24, max_size=24),
    step_h=st.sampled_from([1, 3]),
)
def test_counted_hours_are_the_matched_hours_plus_the_unmatched_ones(
    by_hour, mass_n, dimm_n, counted, step_h
):
    night = CheckNight(NIGHT, HOURS, tuple(counted))
    hours = [t.hour for t in HOURS]
    fc = forecast(dict(zip(hours, by_hour, strict=True)), night=night, step_h=step_h)
    eso_values = dict.fromkeys(hours, 0.7)
    mass = mass_hours(eso_values, night, few=dict(zip(hours, mass_n, strict=True)))
    dimm_ = dimm_hours(eso_values, night, few=dict(zip(hours, dimm_n, strict=True)))

    matched = match(fc, [mass, dimm_])

    assert len(matched.counted_hours) == sum(counted)
    needed = {1: 4, 3: 2}[step_h]
    assert matched.min_matched_hours == needed
    for s in matched.series.values():
        assert len(s.matched) + sum(s.reason_counts().values()) == sum(counted)
        assert len(s.matched) + len(s.unmatched) == sum(counted)
        assert len(s.matched) <= s.hours_with_eso <= sum(counted)
        assert {m.hour for m in s.matched}.isdisjoint(u.hour for u in s.unmatched)
        assert s.scored == (s.series in SCORED_SERIES and len(s.matched) >= needed)
        if s.scored:  # a median lies among the values it is the median of
            assert min(m.forecast for m in s.matched) - 1e-9 <= s.forecast_median
            assert s.forecast_median <= max(m.forecast for m in s.matched) + 1e-9


# --- statistics -----------------------------------------------------------------------

Pairs = list[tuple[float, float]]


def matched_night(
    day: int,
    pairs: Pairs,
    *,
    series: str = "free_atmosphere",
    family: str = "gfs",
    cn2_model: str = "osborn_sarazin",
) -> MatchedNight:
    """The Night ``day`` days after 13 November, through ``hour_values`` and ``match``:
    (forecast, ESO hour value) pairs at 01:00, 02:00, … UTC in one series. The forecast
    also has a value (9.9) at every other hour, where ESO's monitor is off."""
    shift = dt.timedelta(days=day)
    night = CheckNight(NIGHT + shift, tuple(t + shift for t in HOURS), DARK)
    by_hour = {h: {series: f} for h, (f, _) in enumerate(pairs, start=1)}
    fc = forecast(by_hour, default={series: 9.9}, night=night, family=family, cn2_model=cn2_model)
    measured = {h: e for h, (_, e) in enumerate(pairs, start=1)}
    if series == "free_atmosphere":
        return match(fc, [mass_hours(measured, night), dimm_hours({}, night)])
    return match(fc, [mass_hours({}, night), dimm_hours(measured, night)])


#: Four Nights with at least four matched hours and one (day 2) with three.
NIGHT_A: Pairs = [(0.5, 0.6), (0.7, 0.6), (0.9, 1.0), (1.1, 0.8)]
NIGHT_B: Pairs = [(0.6, 0.5), (0.8, 0.9), (1.0, 0.7), (1.2, 1.1)]
NIGHT_C: Pairs = [(0.5, 0.5), (0.6, 0.6), (0.7, 0.7)]
NIGHT_D: Pairs = [(0.4, 0.5), (0.5, 0.4), (0.6, 0.9), (0.7, 0.6), (0.8, 0.7)]
NIGHT_E: Pairs = [(1.0, 1.2), (1.0, 1.0), (1.2, 1.4), (1.4, 1.6)]
#: Their nightly medians. A, B and E have four matched hours, so each median averages
#: its two middle values in J, ((a^(5/3) + b^(5/3)) / 2)^0.6; D has five, so its medians
#: are its middle values.
#:   A: forecast 0.7 and 0.9 → 0.80416; ESO 0.6 and 0.8 → 0.70475
#:   B: forecast 0.8 and 1.0 → 0.90370; ESO 0.7 and 0.9 → 0.80416
#:   D: forecast 0.6; ESO 0.6
#:   E: forecast 1.0 and 1.2 → 1.10303; ESO 1.2 and 1.4 → 1.30256
A_MEDIANS = (0.8041619, 0.7047548)
B_MEDIANS = (0.9037003, 0.8041619)
D_MEDIANS = (0.6, 0.6)
E_MEDIANS = (1.1030285, 1.3025630)


def test_statistics_of_one_night_against_hand_computed_values():
    stats = score([matched_night(0, NIGHT_A)])

    s = stats.get("gfs", "osborn_sarazin", "free_atmosphere")
    assert (s.nights, s.scored_nights, s.unscored_nights) == (1, 1, 0)
    h = s.hourly
    assert h.n == 4
    # forecast - ESO: -0.1, 0.1, -0.1, 0.3. Bias 0.2 / 4 = 0.05; RMSE sqrt(0.12 / 4).
    assert h.bias.value == pytest.approx(0.05)
    assert h.rmse.value == pytest.approx(0.1732051)
    # Pearson: forecast deviations -0.3, -0.1, 0.1, 0.3 (mean 0.8); ESO deviations
    # -0.15, -0.15, 0.25, 0.05 (mean 0.75); r = 0.1 / sqrt(0.2 × 0.11).
    assert h.pearson_r.value == pytest.approx(0.6741999)
    # Spearman: forecast ranks 1, 2, 3, 4; ESO ranks 1.5, 1.5, 4, 3 (a tie shares the
    # mean rank); ρ = 3.5 / sqrt(5 × 4.5).
    assert h.spearman_rho.value == pytest.approx(0.7378648)
    # One Night: its medians, taken in J, are 0.80416 and 0.70475 (A_MEDIANS), so bias
    # and RMSE are their difference, 0.09941; a correlation needs two Nights.
    n = s.nightly
    assert n.n == 1
    assert n.bias.value == pytest.approx(0.0994071, abs=1e-7)
    assert n.rmse.value == pytest.approx(0.0994071, abs=1e-7)
    assert (n.pearson_r.value, n.spearman_rho.value) == (None, None)
    # No Night before it: no persistence baseline.
    assert (h.persistence_n, h.persistence_rmse.value) == (0, None)
    assert (n.persistence_n, n.persistence_rmse.value) == (0, None)


def five_nights() -> list[MatchedNight]:
    nights = (NIGHT_A, NIGHT_B, NIGHT_C, NIGHT_D, NIGHT_E)
    return [matched_night(day, pairs) for day, pairs in enumerate(nights)]


def test_nightly_median_statistics_and_persistence_against_hand_computed_values():
    s = score(five_nights()).get("gfs", "osborn_sarazin", "free_atmosphere")

    # Day 2 has three matched hours: not scored, and none of its hours are.
    assert (s.nights, s.scored_nights, s.unscored_nights) == (5, 4, 1)
    # Forecast - ESO of the nightly medians (A_MEDIANS … E_MEDIANS): A 0.09941,
    # B 0.09954, D 0, E -0.19953.
    n = s.nightly
    assert n.n == 4
    assert n.bias.value == pytest.approx(-0.0001472, abs=1e-7)  # their mean
    # sqrt((0.09941² + 0.09954² + 0 + 0.19953²) / 4)
    assert n.rmse.value == pytest.approx(0.1220694, abs=1e-7)
    # Deviations from the means (0.85372, 0.85387): forecast -0.04956, 0.04998,
    # -0.25372, 0.24930; ESO -0.14911, -0.04971, -0.25387, 0.44869;
    # r = 0.18116 / sqrt(0.13148 × 0.29048).
    assert n.pearson_r.value == pytest.approx(0.9270806, abs=1e-7)
    assert n.spearman_rho.value == pytest.approx(1.0)  # both rank D < A < B < E
    # Persistence forecasts a Night's ESO median with the Night before's. B follows A
    # (0.70475 for 0.80416); E follows D (0.6 for 1.30256). A has no Night before it,
    # and D follows the unscored day 2, so neither has a baseline: nothing is carried
    # forward.
    assert n.persistence_n == 2
    # sqrt((0.09941² + 0.70256²) / 2)
    assert n.persistence_rmse.value == pytest.approx(0.5017352, abs=1e-7)
    # The forecast on those same two Nights: 0.09954 and -0.19953.
    assert n.rmse_where_persistence.value == pytest.approx(0.1576736, abs=1e-7)


def test_hourly_statistics_pool_the_matched_hours_of_scored_nights():
    s = score(five_nights()).get("gfs", "osborn_sarazin", "free_atmosphere")

    h = s.hourly
    assert h.n == 17  # 4 + 4 + 5 + 4; day 2's three hours are left out
    # Sums of forecast - ESO: A 0.2, B 0.4, D -0.1, E -0.6: -0.1 over 17 hours.
    assert h.bias.value == pytest.approx(-0.1 / 17)
    # Sums of squares: A 0.12, B 0.12, D 0.13, E 0.12: 0.49 over 17 hours.
    assert h.rmse.value == pytest.approx(0.1697749)
    # The 17 pairs through scipy.stats.pearsonr and spearmanr, once, by hand.
    assert h.pearson_r.value == pytest.approx(0.8517171)
    assert h.spearman_rho.value == pytest.approx(0.8470590)
    # Persistence on B's hours (A's ESO median, 0.70475, for 0.5, 0.9, 0.7 and 1.1:
    # squares 0.23628) and E's (0.6 for 1.2, 1.0, 1.4, 1.6: squares 2.16):
    # sqrt(2.39628 / 8).
    assert h.persistence_n == 8
    assert h.persistence_rmse.value == pytest.approx(0.5472987, abs=1e-7)
    assert h.rmse_where_persistence.value == pytest.approx(0.1732051)  # sqrt(0.24 / 8)


def test_earlier_nights_can_be_given_only_as_a_persistence_baseline():
    # The window scored is days 1 to 4 (B, C, D, E). Without day 0 its first Night, B,
    # has no baseline, and only E (after D) has one.
    window = five_nights()[1:]
    day_0 = matched_night(0, NIGHT_A)

    alone = score(window).get("gfs", "osborn_sarazin", "free_atmosphere")
    with_day_0 = score(window, baseline_nights=[day_0]).get(
        "gfs", "osborn_sarazin", "free_atmosphere"
    )

    assert (alone.nightly.persistence_n, alone.hourly.persistence_n) == (1, 4)
    # sqrt of E alone: 0.6 for 1.30256
    assert alone.nightly.persistence_rmse.value == pytest.approx(0.7025630, abs=1e-7)
    # Day 0 gives B its baseline (A's ESO median), exactly as when all five are scored…
    assert (with_day_0.nightly.persistence_n, with_day_0.hourly.persistence_n) == (2, 8)
    assert with_day_0.nightly.persistence_rmse.value == pytest.approx(0.5017352, abs=1e-7)
    assert with_day_0.hourly.persistence_rmse.value == pytest.approx(0.5472987, abs=1e-7)
    # …but it is not scored or counted: everything else is the window's own.
    assert (with_day_0.nights, with_day_0.scored_nights, with_day_0.hourly.n) == (4, 3, 13)
    assert with_day_0.nightly.bias == alone.nightly.bias
    assert with_day_0.unmatched_reasons == alone.unmatched_reasons
    assert with_day_0.counted_hours == alone.counted_hours == 32

    # A baseline Night that is not scored itself (day 2, three matched hours) gives no
    # baseline, and a Night given both ways is refused.
    days_3_4 = five_nights()[3:]
    after_unscored = score(days_3_4, baseline_nights=[matched_night(2, NIGHT_C)])
    assert after_unscored.get("gfs", "osborn_sarazin", "free_atmosphere").nightly.persistence_n == 1
    with pytest.raises(ValueError, match="twice"):
        score(window, baseline_nights=[matched_night(1, NIGHT_B)])


def test_every_unscored_night_and_hour_is_counted_in_the_statistics():
    s = score(five_nights()).get("gfs", "osborn_sarazin", "free_atmosphere")

    assert s.counted_hours == 40  # 5 Nights of 8 counted hours
    assert s.hours_with_eso == 20  # 4 + 4 + 3 + 5 + 4
    assert (s.matched_hours, s.matched_hours_unscored) == (17, 3)
    assert s.unmatched_reasons == {
        "no_run": 0,
        "stale_run": 0,
        "off_step": 0,
        "partial": 0,
        "no_value": 0,
        "monitor_off": 20,
        "too_few_samples": 0,
    }

    # DIMM was off on all five Nights, so no Night is scored in the two total series:
    # they are still reported, with their counts and no statistics.
    total = score(five_nights()).get("gfs", "osborn_sarazin", "total")
    assert (total.nights, total.scored_nights, total.unscored_nights) == (5, 0, 5)
    assert (total.hourly.n, total.nightly.n) == (0, 0)
    assert total.hourly.bias.value is None and total.nightly.pearson_r.value is None
    assert total.unmatched_reasons["no_value"] == 40


def test_each_family_cn2_model_and_series_is_scored_on_its_own():
    nights = [
        matched_night(0, NIGHT_A),
        matched_night(0, NIGHT_B, family="ifs"),
        matched_night(0, NIGHT_D, cn2_model="tatarskii"),
        matched_night(1, NIGHT_E, series="total_relocated"),
    ]

    stats = score(nights)

    # Three groups of family and Cₙ² model, each with the three scored series; H̄ and the
    # ground fraction are never scored.
    assert [(s.family, s.cn2_model, s.series) for s in stats.series] == [
        (family, cn2_model, series)
        for family, cn2_model in (
            ("gfs", "osborn_sarazin"),
            ("gfs", "tatarskii"),
            ("ifs", "osborn_sarazin"),
        )
        for series in ("free_atmosphere", "total", "total_relocated")
    ]
    assert stats.get("ifs", "osborn_sarazin", "free_atmosphere").nightly.bias.value == (
        pytest.approx(B_MEDIANS[0] - B_MEDIANS[1], abs=1e-6)  # B alone: 0.09954
    )
    assert stats.get("gfs", "tatarskii", "free_atmosphere").nightly.bias.value == (
        pytest.approx(0.0)  # D alone: 0.6 - 0.6
    )
    # GFS with O&S has A in the free-atmosphere series and E in the relocation series.
    assert stats.get("gfs", "osborn_sarazin", "free_atmosphere").hourly.n == 4
    relocated = stats.get("gfs", "osborn_sarazin", "total_relocated")
    assert (relocated.nights, relocated.scored_nights) == (2, 1)
    assert relocated.nightly.bias.value == (
        pytest.approx(E_MEDIANS[0] - E_MEDIANS[1], abs=1e-6)  # E: -0.19953
    )
    with pytest.raises(KeyError):
        stats.get("gfs", "osborn_sarazin", "hbar")


def test_the_same_night_twice_is_refused():
    with pytest.raises(ValueError, match="twice"):
        score([matched_night(0, NIGHT_A), matched_night(0, NIGHT_B)])


def flat_night(day: int, forecast_value: float, eso_value: float) -> MatchedNight:
    """A scored Night whose four matched hours all hold the same pair."""
    return matched_night(day, [(forecast_value, eso_value)] * 4)


def test_intervals_start_at_exactly_twenty_scored_nights():
    nights = [flat_night(day, 0.7, 0.6 if day % 2 else 0.8) for day in range(20)]
    # A 21st Night with three matched hours is not a scored Night.
    unscored = matched_night(20, NIGHT_C)

    nineteen = score([*nights[:19], unscored]).get("gfs", "osborn_sarazin", "free_atmosphere")
    twenty = score(nights).get("gfs", "osborn_sarazin", "free_atmosphere")

    assert nineteen.scored_nights == 19
    assert nineteen.intervals == N_TOO_SMALL == "n too small for intervals"
    for kind in (nineteen.hourly, nineteen.nightly):
        assert kind.bias.value is not None
        for estimate in (kind.bias, kind.rmse, kind.pearson_r, kind.spearman_rho):
            assert (estimate.low, estimate.high) == (None, None)
    assert twenty.scored_nights == 20
    assert twenty.intervals == "bootstrap_by_night"
    for kind in (twenty.hourly, twenty.nightly):
        assert kind.bias.low <= kind.bias.value <= kind.bias.high
        assert kind.rmse.low is not None and kind.persistence_rmse.low is not None


def test_the_interval_settings_must_make_sense():
    nights = [matched_night(0, NIGHT_A)]
    with pytest.raises(ValueError, match="min_nights_for_intervals"):
        score(nights, min_nights_for_intervals=0)
    with pytest.raises(ValueError, match="resamples"):
        score(nights, resamples=0)
    # One resample of one Night is that Night: an interval of no width.
    one = score(nights, min_nights_for_intervals=1, resamples=1)
    bias = one.get("gfs", "osborn_sarazin", "free_atmosphere").hourly.bias
    assert (bias.low, bias.high) == pytest.approx((0.05, 0.05))


def test_bootstrap_by_night_interval_against_the_binomial_answer():
    # 24 Nights: twelve with forecast - ESO = +0.1 at every hour and twelve with -0.1.
    # A resample of 24 Nights with k of the first kind has bias 0.1 × (2k - 24) / 24, and
    # k is Binomial(24, 1/2): P(k ≤ 7) = 0.032 and P(k ≤ 8) = 0.076, so the 5th
    # percentile is k = 8, bias -1/30; by symmetry the 95th is k = 16, bias +1/30.
    nights = [flat_night(day, 0.7, 0.6 if day % 2 else 0.8) for day in range(24)]

    stats = score(nights)

    s = stats.get("gfs", "osborn_sarazin", "free_atmosphere")
    assert (stats.interval_level, stats.resamples, stats.seed) == (0.90, 1000, 20261116)
    for kind in (s.hourly, s.nightly):
        assert kind.bias.value == pytest.approx(0.0)
        assert (kind.bias.low, kind.bias.high) == pytest.approx((-1 / 30, 1 / 30))
        # Every hour is off by 0.1, in every resample: the RMSE has no spread.
        assert (kind.rmse.value, kind.rmse.low, kind.rmse.high) == pytest.approx((0.1, 0.1, 0.1))
        # The forecast never varies, so no resample has a correlation: all are counted
        # as undefined, and there is no interval.
        assert kind.pearson_r.value is None
        assert (kind.pearson_r.low, kind.pearson_r.high) == (None, None)
        assert kind.pearson_r.undefined_resamples == 1000
        assert kind.bias.undefined_resamples == 0


def varied_nights(count: int) -> list[MatchedNight]:
    """Scored Nights whose pairs differ from Night to Night (a fixed, hand-set pattern).
    Five matched hours each, so every nightly median is a middle value."""
    nights = []
    for day in range(count):
        base = 0.5 + 0.07 * ((day * 7) % 11)
        lift = 0.03 * ((day * 5) % 7) - 0.08
        pairs = [(base + 0.02 * k, base + lift + 0.05 * ((k * 3) % 4)) for k in range(5)]
        nights.append(matched_night(day, pairs))
    return nights


def test_bootstrap_intervals_are_reproducible_with_the_recorded_seed():
    nights = varied_nights(22)

    first = score(nights)
    again = score(list(reversed(nights)))
    other_seed = score(nights, seed=7)

    assert first == again  # the same seed, whatever the order of the Nights
    assert first.seed == 20261116 and other_seed.seed == 7
    s = first.get("gfs", "osborn_sarazin", "free_atmosphere")
    o = other_seed.get("gfs", "osborn_sarazin", "free_atmosphere")
    assert s.hourly.bias.value == o.hourly.bias.value
    assert (s.hourly.bias.low, s.hourly.bias.high) != (o.hourly.bias.low, o.hourly.bias.high)
    for kind in (s.hourly, s.nightly):
        for estimate in (kind.bias, kind.rmse, kind.pearson_r, kind.spearman_rho):
            assert estimate.low < estimate.value < estimate.high
            assert estimate.undefined_resamples == 0
        assert kind.persistence_rmse.low < kind.persistence_rmse.value < kind.persistence_rmse.high
    # A pin, not a hand value: the interval this seed gave when the test was written
    # (numpy 2.5). It changes only if the seed, the resampling or numpy's generator
    # does, and then the stored reports' intervals would no longer be reproduced.
    assert (s.nightly.bias.low, s.nightly.bias.high) == pytest.approx(
        (-0.03779545, 0.00590909), abs=1e-8
    )
    assert (s.hourly.pearson_r.low, s.hourly.pearson_r.high) == pytest.approx(
        (0.87411824, 0.93141735), abs=1e-8
    )


def test_pair_statistics_serve_the_lead_time_table():
    forecast_values, eso_values = zip(*NIGHT_A, strict=True)

    p = pair_statistics(forecast_values, eso_values)

    assert p.n == 4
    assert p.bias == pytest.approx(0.05)
    assert p.rmse == pytest.approx(0.1732051)
    assert p.pearson_r == pytest.approx(0.6741999)
    assert p.spearman_rho == pytest.approx(0.7378648)
    empty = pair_statistics([], [])
    assert (empty.n, empty.bias, empty.rmse, empty.pearson_r, empty.spearman_rho) == (
        0,
        None,
        None,
        None,
        None,
    )
    with pytest.raises(ValueError, match="pairs"):
        pair_statistics([0.5, 0.6], [0.5])


def test_pair_statistics_refuse_a_value_that_is_not_a_finite_number():
    # A NaN or an infinity on either side is refused: it is never counted in n with
    # every statistic left undefined, and never skipped.
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError, match="finite numbers; 1 of the 3 pairs"):
            pair_statistics([0.5, bad, 0.7], [0.6, 0.6, 0.8])
        with pytest.raises(ValueError, match="finite numbers; 1 of the 3 pairs"):
            pair_statistics([0.5, 0.6, 0.7], [0.6, 0.6, bad])


hundredths = st.integers(5, 500).map(lambda k: k / 100)  # seeing-like values, 0.05-5.00″


@given(
    pairs=st.lists(st.tuples(hundredths, hundredths), min_size=2, max_size=40),
    scale=st.sampled_from([0.5, 1.0, 2.0, 3.0]),
    shift=st.sampled_from([-0.25, 0.0, 0.5]),
)
def test_properties_of_the_pair_statistics(pairs, scale, shift):
    f, e = (list(side) for side in zip(*pairs, strict=True))

    p = pair_statistics(f, e)

    assert p.rmse >= abs(p.bias) - 1e-12
    for r in (p.pearson_r, p.spearman_rho):
        assert r is None or -1 - 1e-9 <= r <= 1 + 1e-9
    # Swapping the sides flips the bias and nothing else.
    swapped = pair_statistics(e, f)
    assert swapped.bias == pytest.approx(-p.bias, abs=1e-12)
    assert swapped.rmse == pytest.approx(p.rmse)
    assert swapped.pearson_r == pytest.approx(p.pearson_r, abs=1e-9)
    assert swapped.spearman_rho == pytest.approx(p.spearman_rho, abs=1e-9)
    # A forecast that equals ESO has no error, and correlates fully unless ESO is constant.
    same = pair_statistics(e, e)
    assert (same.bias, same.rmse) == (0.0, 0.0)
    assert same.pearson_r is None or same.pearson_r == pytest.approx(1.0)
    assert same.spearman_rho is None or same.spearman_rho == pytest.approx(1.0)
    # Stretching and shifting the forecast keeps its order, so both correlations stay.
    moved = pair_statistics([scale * x + shift for x in f], e)
    assert moved.pearson_r == pytest.approx(p.pearson_r, abs=1e-9)
    assert moved.spearman_rho == pytest.approx(p.spearman_rho, abs=1e-9)


@given(
    values=st.lists(hundredths, min_size=1, max_size=30),
    scale=st.sampled_from([0.5, 2.0, 3.0]),
)
def test_properties_of_the_median_in_j(values, scale):
    q1, median, q3 = quartiles_in_j(values)

    assert min(values) - 1e-9 <= q1 <= median <= q3 <= max(values) + 1e-9
    assert median == pytest.approx(median_in_j(list(reversed(values))))
    # Averaging in J never reads lower than averaging the seeing values (J is convex in
    # seeing), and equals it for an odd count, where no two values are averaged.
    plain = float(np.median(values))
    assert median >= plain - 1e-9
    if len(values) % 2:
        assert median == pytest.approx(plain)
    # Seeing is a power of J, so scaling every value scales the median.
    assert median_in_j([scale * v for v in values]) == pytest.approx(scale * median)


# --- what is logged (D54 item 5: counted and logged) ------------------------------------


def test_hours_without_a_value_and_what_is_left_out_are_logged(caplog):
    samples = [*spread(2, [0.5] * 9), *spread(3, [0.6] * 10), (at(16, 35), "0.9")]
    rows = dimm([*samples, (at(4), "0"), (at(4, 1), "-0.3")])

    with caplog.at_level(logging.INFO, logger="astroseeing.forecast.paranal"):
        hour_values(rows, CHECK_NIGHT)

    few = [r for r in caplog.records if "fewer than 10 samples" in r.getMessage()]
    assert len(few) == 1
    assert "paranal-dimm" in few[0].getMessage() and "2026-11-13" in few[0].getMessage()
    assert "02:00" in few[0].getMessage() and "03:00" not in few[0].getMessage()
    outside = [r for r in caplog.records if "outside" in r.getMessage()]
    assert [r.levelname for r in outside] == ["WARNING"]
    # Hours with no ESO row at all: 21 of the 24 (all but 02:00, 03:00 and 04:00), five
    # of them counted hours, which are named.
    off = [r.getMessage() for r in caplog.records if "monitor off" in r.getMessage()]
    assert len(off) == 1
    assert "21 of the Night's 24 hours" in off[0] and "5 of them are counted hours" in off[0]
    assert "['01:00', '05:00', '06:00', '07:00', '08:00']" in off[0]
    # The two seeing values of zero or below are left out, counted, and logged.
    dropped = [r for r in caplog.records if "zero or below" in r.getMessage()]
    assert [r.levelname for r in dropped] == ["WARNING"]
    assert "{'seeing': 2}" in dropped[0].getMessage()

    # A Night with rows in every hour and nothing left out logs nothing.
    caplog.clear()
    every_hour = [s for t in HOURS for s in spread(t.hour, [0.6] * 10)]
    with caplog.at_level(logging.INFO, logger="astroseeing.forecast.paranal"):
        hour_values(dimm(every_hour), CHECK_NIGHT)
    assert caplog.records == []


def test_a_night_that_is_not_scored_is_logged(caplog):
    fc = forecast({}, default=SEEING)

    with caplog.at_level(logging.INFO, logger="astroseeing.forecast.paranal.matching"):
        match(
            fc, [mass_hours({2: 0.4, 3: 0.6, 4: 0.8}), dimm_hours(dict.fromkeys(range(1, 9), 1.0))]
        )

    messages = [r.getMessage() for r in caplog.records if "not scored" in r.getMessage()]
    assert len(messages) == 1  # the free-atmosphere series; both total series are scored
    assert "free_atmosphere" in messages[0] and "gfs" in messages[0]
    assert "3 matched hour(s) of the 4" in messages[0] and "2026-11-13" in messages[0]
    assert "every 1 h" in messages[0]
