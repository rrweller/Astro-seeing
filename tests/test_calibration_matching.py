"""Calibration matching (ticket #117, D58 item 6, D68, D104), through its public calls.

Seam 1 of spec #108: synthetic measured samples and a synthetic model J series, in
memory. Every expected number is worked by hand from the rule, not recomputed the way
the code does it.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from astroseeing.calibration.matching import (
    REASONS,
    MatchedSet,
    MeasuredSamples,
    ModelSeries,
    SitePosition,
    UnknownNight,
    build_matched_set,
    night_hours,
)
from astroseeing.physics.optics import j_from_seeing, seeing_arcsec

# Paranal (configs/sites.yaml, haslebacher2022); on the Night of 2023-06-15 its dark time runs from
# about 23:40 to 09:40 UTC, so 02:00–07:00 UTC are dark with hours to spare.
PARANAL = SitePosition("paranal", -24.63, -70.40)
NIGHT = dt.date(2023, 6, 15)
DARK = [dt.datetime(2023, 6, 16, h, tzinfo=dt.UTC) for h in (2, 3, 4, 5, 6, 7)]


def t64(t: dt.datetime) -> np.datetime64:
    return np.datetime64(t.replace(tzinfo=None), "s")


def samples_at(hours: dict[dt.datetime, float], n: int = 12) -> MeasuredSamples:
    """``n`` samples of one value in each given hour, spread inside its window."""
    times, values = [], []
    for hour, value in hours.items():
        for i in range(n):
            times.append(t64(hour) + np.timedelta64(-25 * 60 + i * 60, "s"))
            values.append(value)
    return MeasuredSamples(
        site="paranal",
        quantity="mass_seeing",
        source="synthetic",
        times=np.array(times, "datetime64[s]"),
        values=np.array(values, np.float64),
    )


def model_at(hours: dict[dt.datetime, float]) -> ModelSeries:
    """A model series storing the given hours, J given as seeing for readability."""
    return ModelSeries(
        site="paranal",
        times=np.array([t64(h) for h in hours], "datetime64[s]"),
        j=np.array([float(j_from_seeing(s)) for s in hours.values()], np.float64),
    )


def fit_role(site: str, night: dt.date) -> str:
    return "fit"


def build(samples, model, *, nights=(NIGHT,), roles=fit_role, role="fit", sun=None, **kw):
    return build_matched_set(
        samples, model, site=PARANAL, nights=nights, roles=roles, role=role, sun=sun, **kw
    )


@pytest.fixture(scope="module")
def sun(sun_table_2021_2025):
    return sun_table_2021_2025


def test_nightly_median_is_taken_in_j_known_answer(sun):
    """Hourly 0.2, 0.2, 1.4, 1.4″ give a nightly median of 0.945″ in J (0.800″ in
    seeing would be wrong): D58 item 6's own example."""
    values = dict(zip(DARK[:4], [0.2, 0.2, 1.4, 1.4], strict=True))
    result = build(samples_at(values), model_at(values), sun=sun)
    assert isinstance(result, MatchedSet)
    (night,) = result.nights
    assert night.status == "scored"
    assert night.measured_median == pytest.approx(0.9453, abs=5e-4)
    assert night.model_median == pytest.approx(0.9453, abs=5e-4)


# --- the hour window and the two minimums -------------------------------------------


def one_hour_samples(offsets_s: list[int], hour: dt.datetime, value: float = 0.8):
    times = np.array([t64(hour) + np.timedelta64(o, "s") for o in offsets_s], "datetime64[s]")
    return MeasuredSamples(
        "paranal", "mass_seeing", "synthetic", times, np.full(len(offsets_s), value)
    )


def matched_hours_of(result: MatchedSet) -> list[dt.datetime]:
    return [h.hour for n in result.nights for h in n.matched]


def test_window_edges(sun):
    """A sample at exactly hh-0:30 belongs to hh; one at exactly hh+0:30 to the next
    hour. Nine samples inside hh's window plus one on each edge: hh gets 10, hh+1 gets 1."""
    hh, nxt = DARK[1], DARK[2]
    offsets = [-1800, *range(-1500, 1200, 300), 1800]
    assert len([o for o in offsets if -1800 <= o < 1800]) == 10
    result = build(one_hour_samples(offsets, hh), model_at({hh: 1.0, nxt: 1.0}), sun=sun)
    (night,) = result.nights
    (m,) = night.matched
    assert m.hour == hh and m.measured_n == 10
    after = next(u for u in night.unmatched if u.hour == nxt)
    assert after.measured_n == 1 and after.reason == "too_few_samples"


def test_ten_sample_rule_at_nine_and_ten(sun):
    hour = DARK[0]
    model = model_at({hour: 1.0})
    nine = build(one_hour_samples(list(range(0, 540, 60)), hour), model, sun=sun)
    ten = build(one_hour_samples(list(range(0, 600, 60)), hour), model, sun=sun)
    assert matched_hours_of(nine) == []
    assert next(u for u in nine.nights[0].unmatched if u.hour == hour).reason == "too_few_samples"
    assert matched_hours_of(ten) == [hour]


def test_four_hour_rule_at_three_and_four(sun):
    three = dict.fromkeys(DARK[:3], 0.7)
    four = dict.fromkeys(DARK[:4], 0.7)
    (n3,) = build(samples_at(three), model_at(three), sun=sun).nights
    (n4,) = build(samples_at(four), model_at(four), sun=sun).nights
    assert (n3.status, n3.measured_median, n3.model_median) == ("too_few_matched_hours", None, None)
    assert n4.status == "scored"
    assert n4.measured_median == pytest.approx(0.7)


def test_both_nightly_medians_use_the_same_matched_hours(sun):
    """The model has values in six hours, the source in four of them: both medians are
    over those four only."""
    measured = dict(zip(DARK[:4], [0.5, 0.6, 0.7, 0.8], strict=True))
    model = {**dict.fromkeys(DARK[:4], 1.0), DARK[4]: 3.0, DARK[5]: 3.0}
    (night,) = build(samples_at(measured), model_at(model), sun=sun).nights
    assert [h.hour for h in night.matched] == DARK[:4]
    assert night.model_median == pytest.approx(1.0)


# --- reasons and counts --------------------------------------------------------------


def unmatched_at(result: MatchedSet, hour: dt.datetime):
    return next(u for n in result.nights for u in n.unmatched if u.hour == hour)


def test_no_samples(sun):
    result = build(samples_at({DARK[0]: 0.8}), model_at(dict.fromkeys(DARK[:2], 0.8)), sun=sun)
    u = unmatched_at(result, DARK[1])
    assert (u.reason, u.measured_reason, u.model_reason) == ("no_samples", "no_samples", None)


def test_too_few_samples(sun):
    result = build(samples_at({DARK[0]: 0.8}, n=3), model_at({DARK[0]: 0.8}), sun=sun)
    assert unmatched_at(result, DARK[0]).reason == "too_few_samples"


def test_not_stored(sun):
    result = build(samples_at({DARK[0]: 0.8}), model_at({DARK[1]: 0.8}), sun=sun)
    u = unmatched_at(result, DARK[0])
    assert (u.reason, u.model_reason, u.measured_reason) == ("not_stored", "not_stored", None)


def test_no_model_value(sun):
    model = ModelSeries("paranal", np.array([t64(DARK[0])], "datetime64[s]"), np.array([np.nan]))
    result = build(samples_at({DARK[0]: 0.8}), model, sun=sun)
    assert unmatched_at(result, DARK[0]).reason == "no_model_value"


def test_model_reason_wins_when_both_sides_lack_a_value(sun):
    result = build(samples_at({DARK[0]: 0.8}), model_at({DARK[0]: 0.8}), sun=sun)
    u = unmatched_at(result, DARK[1])
    assert (u.reason, u.model_reason, u.measured_reason) == (
        "not_stored",
        "not_stored",
        "no_samples",
    )


def test_source_invalid_is_left_out_and_counted_under_its_marker(sun):
    """Four usable samples and eight the source marks ``****``: the hour would have had
    its 10 but for the marker. The invalid values never reach the median."""
    hour = DARK[0]
    good = one_hour_samples([0, 60, 120, 180], hour)
    bad = np.array([t64(hour) + np.timedelta64(300 + 60 * i, "s") for i in range(8)])
    samples = MeasuredSamples(
        "paranal", "mass_seeing", "tmt", good.times, good.values, invalid={"****": bad}
    )
    result = build(samples, model_at({hour: 0.8}), sun=sun)
    u = unmatched_at(result, hour)
    assert (u.reason, u.measured_n, dict(u.invalid)) == ("source_invalid", 4, {"****": 8})
    assert result.counts()["samples"]["invalid"] == {"****": 8}
    assert result.nights[0].samples["invalid"] == {"****": 8}


def test_nonpositive_samples_are_left_out_and_counted_never_clipped(sun):
    """Ten samples of 0.8″ and two of 0″ and −0.1″: the hour value is 0.8″ from 10
    samples (a clip to a floor would have pulled it down), and 2 are counted."""
    hour = DARK[0]
    s = one_hour_samples(list(range(0, 720, 60)), hour)
    values = s.values.copy()
    values[:2] = [0.0, -0.1]
    samples = MeasuredSamples("paranal", "mass_seeing", "synthetic", s.times, values)
    result = build(samples, model_at({hour: 0.8}), sun=sun)
    (m,) = result.nights[0].matched
    assert m.measured_n == 10
    assert m.measured_seeing == pytest.approx(0.8)
    assert result.counts()["samples"]["nonpositive"] == 2
    assert result.nights[0].samples["nonpositive"] == 2


def test_nonpositive_samples_alone_give_too_few_samples_not_no_samples(sun):
    hour = DARK[0]
    s = one_hour_samples(list(range(0, 720, 60)), hour, value=0.0)
    result = build(s, model_at({hour: 0.8}), sun=sun)
    assert unmatched_at(result, hour).reason == "too_few_samples"


def test_counts_are_returned_in_the_result(sun):
    values = dict.fromkeys(DARK[:4], 0.8)
    samples = MeasuredSamples(
        "paranal",
        "mass_seeing",
        "eso",
        samples_at(values).times,
        samples_at(values).values,
        drops={"missing": 3},
    )
    c = build(samples, model_at(values), sun=sun).counts()
    assert c["nights"] == {"considered": 1, "scored": 1, "too_few_matched_hours": 0}
    assert c["hours"]["matched"] == 4
    assert c["hours"]["dark"] == 4 + sum(c["hours"]["reasons"].values())
    assert c["samples"]["given"] == 48
    assert c["samples"]["usable_in_dark_hours"] == 48
    assert c["samples"]["source_drops"] == {"missing": 3}


def test_too_few_matched_hours_is_counted_per_night(sun):
    values = dict.fromkeys(DARK[:2], 0.8)
    result = build(samples_at(values), model_at(values), sun=sun)
    assert result.nights[0].counts()["too_few_matched_hours"] == 1
    assert result.counts()["nights"]["too_few_matched_hours"] == 1


def test_to_dict_is_json_ready(sun):
    import json

    values = dict.fromkeys(DARK[:4], 0.8)
    d = build(samples_at(values), model_at(values), sun=sun).to_dict()
    again = json.loads(json.dumps(d, allow_nan=False))
    assert again["settings"]["min_samples"] == 10
    assert again["settings"]["min_matched_hours"] == 4
    assert again["nights"][0]["status"] == "scored"
    assert len(again["nights"][0]["matched"]) == 4


# --- every dark hour accounted for -----------------------------------------------------

NIGHTS = (dt.date(2023, 6, 15), dt.date(2023, 12, 20))  # a long and a short Night
ALL_HOURS = [h for n in NIGHTS for h in night_hours(n, PARANAL.lon_deg)]


@st.composite
def site_nights(draw):
    """Any mix, hour by hour over two whole Nights: 0–14 samples (some 0″ or below,
    some marked invalid), and a model hour that is stored, stored as NaN, or absent."""
    times, values, invalid, model_t, model_j = [], [], [], [], []
    for hour in ALL_HOURS:
        for _ in range(draw(st.integers(0, 14))):
            t = t64(hour) + np.timedelta64(draw(st.integers(-1800, 1799)), "s")
            kind = draw(st.sampled_from(["ok", "ok", "ok", "zero", "invalid"]))
            if kind == "invalid":
                invalid.append(t)
            else:
                times.append(t)
                bad = draw(st.sampled_from([0.0, -0.1]))
                values.append(draw(st.floats(0.2, 2.5)) if kind == "ok" else bad)
        stored = draw(st.sampled_from(["value", "value", "nan", "absent"]))
        if stored != "absent":
            model_t.append(t64(hour))
            model_j.append(np.nan if stored == "nan" else 1e-13)
    samples = MeasuredSamples(
        "paranal",
        "mass_seeing",
        "synthetic",
        np.array(times, "datetime64[s]"),
        np.array(values, np.float64),
        invalid={"x": np.array(invalid, "datetime64[s]")},
    )
    model = ModelSeries("paranal", np.array(model_t, "datetime64[s]"), np.array(model_j))
    return samples, model


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(data=site_nights())
def test_every_dark_hour_is_matched_or_has_one_reason(sun, data):
    samples, model = data
    result = build(samples, model, nights=NIGHTS, sun=sun)
    for night in result.nights:
        c = night.counts()
        assert c["dark_hours"] == c["matched_hours"] + sum(c["reasons"].values())
        listed = [h.hour for h in night.matched] + [u.hour for u in night.unmatched]
        assert sorted(listed) == list(night.dark_hours)
        assert night.scored == (len(night.matched) >= 4)
    s = result.counts()["samples"]
    assert s["given"] == s["usable_in_dark_hours"] + s["usable_elsewhere"] + s["nonpositive"]


def test_hours_outside_dark_time_never_appear(ephemeris, sun):
    """Samples and model values in all 24 hours of a Night with twilight on both sides:
    only the hours whose hh:00 has the Sun below −18° appear, checked against Skyfield
    directly (``solar.sun.sun_gha_dec``, not the interpolated table)."""
    from astroseeing.solar.sun import solar_altitude_deg, sun_gha_dec, to_unix

    night = dt.date(2023, 12, 20)  # the short Night: twilight hours either side of dark
    hours = night_hours(night, PARANAL.lon_deg)
    eph, ts = ephemeris
    gha, dec = sun_gha_dec(np.array([float(to_unix(h)) for h in hours]), eph, ts)
    alt = solar_altitude_deg(PARANAL.lat_deg, PARANAL.lon_deg, gha, dec)
    dark = [h for h, a in zip(hours, alt, strict=True) if a < -18.0]
    first, last = hours.index(dark[0]), hours.index(dark[-1])
    assert -18.0 < alt[first - 1] < 0 and -18.0 < alt[last + 1] < 0  # twilight both sides

    every = dict.fromkeys(hours, 0.8)
    (n,) = build(samples_at(every), model_at(every), nights=(night,), sun=sun).nights
    assert list(n.dark_hours) == dark
    assert [h.hour for h in n.matched] == dark
    assert n.unmatched == ()


# --- roles -------------------------------------------------------------------------------


def test_nights_of_another_role_are_never_returned(sun):
    roles = {dt.date(2023, 6, 15): "fit", dt.date(2023, 6, 16): "held_out"}
    values = dict.fromkeys(DARK[:4], 0.8)
    result = build(
        samples_at(values),
        model_at(values),
        nights=tuple(roles),
        roles=lambda site, night: roles.get(night),
        sun=sun,
    )
    assert [n.night for n in result.nights] == [dt.date(2023, 6, 15)]
    assert result.role == "fit"


@pytest.mark.parametrize("lookup", [lambda s, n: None, lambda s, n: {}[n]])
def test_an_unknown_night_raises_before_anything_is_computed(lookup):
    """No sun table is given: the error comes before one would be needed."""
    values = dict.fromkeys(DARK[:4], 0.8)
    with pytest.raises(UnknownNight, match="2023-06-15"):
        build(samples_at(values), model_at(values), roles=lookup)


def test_a_night_the_lookup_knows_only_partly_still_raises(sun):
    roles = {dt.date(2023, 6, 15): "fit"}
    values = dict.fromkeys(DARK[:4], 0.8)
    with pytest.raises(UnknownNight, match="2023-06-16"):
        build(
            samples_at(values),
            model_at(values),
            nights=(*roles, dt.date(2023, 6, 16)),
            roles=lambda site, night: roles.get(night),
            sun=sun,
        )


# --- the inputs refuse what would be silent -------------------------------------------------


def test_samples_refuse_non_finite_values():
    with pytest.raises(ValueError, match="finite"):
        MeasuredSamples("paranal", "mass_seeing", "x", np.array([t64(DARK[0])]), np.array([np.nan]))


def test_model_refuses_hours_not_at_hh00_and_negative_j():
    with pytest.raises(ValueError, match="hh:00"):
        ModelSeries("paranal", np.array([t64(DARK[0]) + np.timedelta64(60, "s")]), np.array([1.0]))
    with pytest.raises(ValueError, match="negative"):
        ModelSeries("paranal", np.array([t64(DARK[0])]), np.array([-1.0]))


def test_site_names_must_agree(sun):
    values = dict.fromkeys(DARK[:4], 0.8)
    other = ModelSeries("la_silla", model_at(values).times, model_at(values).j)
    with pytest.raises(ValueError, match="same site"):
        build(samples_at(values), other, sun=sun)


# --- seam 3: the saved ESO answers, through the real ESO reader -------------------------

ESO_FIXTURES = Path(__file__).parent / "fixtures" / "eso"


def eso_rows(table_key: str, name: str):
    from astroseeing.download.eso import parse_csv, table

    return parse_csv(table(table_key), (ESO_FIXTURES / name).read_text(encoding="utf-8"))


def test_saved_la_silla_answer_matched_end_to_end(sun):
    """La Silla's saved DIMM answer holds exactly 10 samples in the 00:00 UTC window of
    the Night of 2025-05-31, a dark hour: one matched hour, from 10 samples, whose value
    is the median in J of 0.51 and 0.54″ (the two middle samples): 0.5251″, not 0.525″.
    Every other dark hour has no samples, so the Night is not scored."""
    la_silla = SitePosition("la_silla", -29.25, -70.73)  # configs/sites.yaml
    night = dt.date(2025, 5, 31)
    samples = MeasuredSamples.from_eso(
        eso_rows("lasilla-dimm", "lasilla-dimm.csv"),
        "seeing",
        site="la_silla",
        quantity="dimm_total",
    )
    hours = night_hours(night, la_silla.lon_deg)
    model = ModelSeries(
        "la_silla",
        np.array([t64(h) for h in hours], "datetime64[s]"),
        np.full(24, float(j_from_seeing(0.6))),
    )
    result = build_matched_set(
        samples, model, site=la_silla, nights=(night,), roles=fit_role, role="fit", sun=sun
    )
    (n,) = result.nights
    (m,) = n.matched
    assert m.hour == dt.datetime(2025, 6, 1, 0, tzinfo=dt.UTC)
    assert m.measured_n == 10
    assert m.measured_seeing == pytest.approx(0.5251, abs=1e-4)
    assert n.status == "too_few_matched_hours"
    assert set(n.reason_counts()) == set(REASONS)
    assert n.reason_counts()["no_samples"] == len(n.dark_hours) - 1
    c = result.counts()
    assert result.source == "eso:lasilla-dimm.seeing"
    assert c["samples"]["given"] == 10 and c["samples"]["usable_in_dark_hours"] == 10
    assert c["samples"]["source_drops"] == {
        "missing": 0,
        "nonnumeric": 0,
        "malformed_rows": 0,
        "bad_times": 0,
    }


def test_saved_paranal_mass_answer_outside_dark_time_is_counted_not_used():
    """Paranal's saved MASS answer is from 00:00–00:09 UTC on 14 November 2026, in the
    Night of the 13th but before its dark time: its 8 samples are counted as usable
    outside the dark hours, and nothing is matched. The Sun's table is built from the
    ephemeris (``sun=None``)."""
    paranal_mass = SitePosition("paranal", -24.63, -70.40)
    rows = eso_rows("paranal-mass", "paranal-mass.csv")
    samples = MeasuredSamples.from_eso(
        rows, "free_atmosphere_seeing", site="paranal", quantity="mass_seeing"
    )
    night = dt.date(2026, 11, 13)
    hours = night_hours(night, paranal_mass.lon_deg)
    model = ModelSeries(
        "paranal", np.array([t64(h) for h in hours], "datetime64[s]"), np.full(24, 1e-13)
    )
    result = build_matched_set(
        samples, model, site=paranal_mass, nights=(night,), roles=fit_role, role="fit"
    )
    (n,) = result.nights
    assert dt.datetime(2026, 11, 14, 0, tzinfo=dt.UTC) not in n.dark_hours
    assert n.matched == ()
    assert result.counts()["samples"] == {
        "given": 8,
        "usable_in_dark_hours": 0,
        "usable_elsewhere": 8,
        "nonpositive": 0,
        "invalid": {},
        "duplicate_times": 0,
        "source_drops": {"missing": 0, "nonnumeric": 0, "malformed_rows": 0, "bad_times": 0},
    }


def test_from_eso_refuses_a_column_that_is_not_seeing():
    with pytest.raises(ValueError, match="not seeing"):
        MeasuredSamples.from_eso(
            eso_rows("paranal-mass", "paranal-mass.csv"),
            "turbulence_altitude",
            site="paranal",
            quantity="x",
        )


def test_combined_answers_add_up():
    a = samples_at({DARK[0]: 0.8}, n=2)
    b = samples_at({DARK[1]: 0.8}, n=2)
    a = MeasuredSamples(
        "paranal",
        "mass_seeing",
        "s",
        a.times,
        a.values,
        invalid={"****": a.times[:1]},
        drops={"missing": 2},
    )
    b = MeasuredSamples(
        "paranal", "mass_seeing", "s", b.times, b.values, drops={"missing": 1, "bad_times": 4}
    )
    both = MeasuredSamples.combine([b, a])
    assert both.values.size == 4
    assert {m: t.size for m, t in both.invalid.items()} == {"****": 1}
    assert dict(both.drops) == {"bad_times": 4, "missing": 3}


def test_combine_refuses_answers_that_overlap_in_time():
    """The same month file read twice would count its samples twice."""
    one = samples_at({DARK[0]: 0.8}, n=2)
    with pytest.raises(ValueError, match="overlap"):
        MeasuredSamples.combine([one, one])


def test_saved_paranal_dimm_answers_full_and_empty():
    """Paranal's saved DIMM answer (8 rows, before dark time) and its saved empty
    answer (daytime, no rows) both go through the real reader and matching; every dark
    hour of the Night then has no samples, and each sample is accounted for."""
    paranal = SitePosition("paranal", -24.63, -70.40)
    night = dt.date(2026, 11, 13)
    hours = night_hours(night, paranal.lon_deg)
    model = ModelSeries(
        "paranal", np.array([t64(h) for h in hours], "datetime64[s]"), np.full(24, 1e-13)
    )
    for name, rows in (("paranal-dimm.csv", 8), ("paranal-dimm-empty.csv", 0)):
        samples = MeasuredSamples.from_eso(
            eso_rows("paranal-dimm", name), "seeing", site="paranal", quantity="dimm_total"
        )
        result = build_matched_set(
            samples, model, site=paranal, nights=(night,), roles=fit_role, role="fit"
        )
        (n,) = result.nights
        assert n.reason_counts()["no_samples"] == len(n.dark_hours) > 0
        c = result.counts()["samples"]
        assert (c["given"], c["usable_elsewhere"], c["usable_in_dark_hours"]) == (rows, rows, 0)


def test_hours_with_samples_count_any_sample_even_unusable(sun):
    """An hour whose samples are all 0″ or marked invalid still had a monitor running:
    it counts as an hour with samples (the TMT 20% check needs that), not with a value."""
    zeros = one_hour_samples(list(range(0, 300, 60)), DARK[0], value=0.0)
    samples = MeasuredSamples(
        "paranal",
        "mass_seeing",
        "tmt",
        zeros.times,
        zeros.values,
        invalid={"99999": np.array([t64(DARK[1])])},
    )
    (n,) = build(samples, model_at(dict.fromkeys(DARK[:3], 0.8)), sun=sun).nights
    assert (n.hours_with_samples, n.hours_with_value) == (2, 0)


def test_repeated_sample_times_are_kept_and_counted(sun):
    s = samples_at({DARK[0]: 0.8}, n=10)
    times = np.concatenate([s.times, s.times[:3]])
    values = np.concatenate([s.values, s.values[:3]])
    samples = MeasuredSamples("paranal", "mass_seeing", "eso", times, values)
    result = build(samples, model_at({DARK[0]: 0.8}), sun=sun)
    assert result.counts()["samples"]["duplicate_times"] == 3
    assert result.nights[0].matched[0].measured_n == 13


def test_matched_hours_table_keeps_values_in_j(sun):
    """Hour 0.6, 0.6, …, 0.9″ (12 samples, 6 of each): quartiles and median in J."""
    hour = DARK[0]
    s = one_hour_samples(list(range(0, 720, 60)), hour)
    values = np.array([0.6] * 6 + [0.9] * 6)
    samples = MeasuredSamples("paranal", "mass_seeing", "x", s.times, values)
    t = build(samples, model_at({hour: 0.8}), sun=sun).matched_hours_table()
    assert list(t["hour"]) == [t64(hour)]
    assert float(seeing_arcsec(t["measured_j"][0])) == pytest.approx(0.760, abs=5e-4)
    assert t["measured_q1_j"][0] == pytest.approx(float(j_from_seeing(0.6)))
    assert t["measured_q3_j"][0] == pytest.approx(float(j_from_seeing(0.9)))
