"""The forecast side of the Paranal check (ticket #69; D54 item 4, D90): which run is the
primary run, what it gives for each hour, and the lead-time bins."""

from __future__ import annotations

import datetime as dt

import pytest
from paranal_world import DARK, SUNSET, UTC, check_night, stored_run

from astroseeing.forecast.paranal import ForecastMissing
from astroseeing.forecast.paranal.runs import (
    forecast_hours,
    lead_bin,
    primary_run,
    series_values,
    step_interval,
)

STALE_H = 24.0


def at(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def gfs(run_time, run_id, fetched, **kw):
    return stored_run("gfs", run_time, run_id, fetched, **kw)


def primary(family: str, step_h: int, runs, sunset: dt.datetime = SUNSET):
    return primary_run(family, step_h, runs, check_night(), sunset, STALE_H)


#: The 18z run still arriving at sunset: steps 0-8 were in, the rest came after it.
ARRIVING = {s: at(1, 22, 45) if s <= 8 else at(1, 23, 30) for s in range(49)}


def test_the_primary_run_is_the_newest_one_complete_by_sunset():
    # Sunset at Paranal is 23:17 UTC. The 12z and 18z runs were in before it; the 00z run
    # of the next day came after it and is not the primary run, though it is newer.
    runs = [
        gfs(at(1, 12), 1, at(1, 15, 45)),
        gfs(at(1, 18), 2, at(1, 21, 45)),
        gfs(at(2, 0), 3, at(2, 3, 45)),
    ]
    p = primary("gfs", 1, runs)
    assert p.reason is None and p.run.run_id == 2 and p.complete
    assert p.steps == frozenset(range(49))


def test_a_run_fetched_at_the_minute_of_sunset_counts_and_one_after_it_does_not():
    on_time = gfs(at(1, 18), 2, SUNSET)
    late = gfs(at(1, 18), 2, SUNSET + dt.timedelta(seconds=1))
    earlier = gfs(at(1, 12), 1, at(1, 15, 45))
    assert primary("gfs", 1, [earlier, on_time]).run.run_id == 2
    assert primary("gfs", 1, [earlier, late]).run.run_id == 1


def test_a_run_still_arriving_at_sunset_does_not_displace_a_complete_one():
    # 12z was in whole; 18z had steps 0-8 at sunset. The check scores 12z, with a value
    # at every counted hour, not 18z with two of them: an arriving run costs no Night.
    runs = [gfs(at(1, 12), 1, at(1, 15, 45)), gfs(at(1, 18), 2, ARRIVING)]
    p = primary("gfs", 1, runs)
    assert p.run.run_id == 1 and p.complete and p.reason is None
    assert p.steps == frozenset(range(49))
    hours = forecast_hours(check_night(), "osborn_sarazin", p)
    by_hour = dict(zip(check_night().hours, hours.values, strict=True))
    assert all(not isinstance(by_hour[t], ForecastMissing) for t in DARK)


def test_with_no_complete_run_the_newest_arriving_one_is_scored_on_the_steps_it_had():
    # Neither run was whole at sunset: 12z lacks step 16 (04:00 UTC, a counted hour) for
    # good, 18z was still arriving. The newest of them is used, with what it had.
    holed = gfs(at(1, 12), 1, at(1, 15, 45), stored=tuple(s for s in range(49) if s != 16))
    p = primary("gfs", 1, [holed, gfs(at(1, 18), 2, ARRIVING)])
    assert p.run.run_id == 2 and not p.complete and p.reason is None
    assert p.steps == frozenset(range(9))
    hours = forecast_hours(check_night(), "osborn_sarazin", p)
    by_hour = dict(zip(check_night().hours, hours.values, strict=True))
    assert by_hour[at(2, 2)]["free_atmosphere"] == 0.6  # step 8
    assert by_hour[at(2, 3)] == ForecastMissing("partial")  # step 9 came after sunset


def test_with_no_complete_run_one_with_no_hour_of_the_night_does_not_displace_one_that_has():
    # 12z lacks step 16 (04:00 UTC) for good: 7 of the 8 counted hours. 18z had steps 0-6
    # at sunset, none of them on a counted hour (its first is step 7, 01:00 UTC). The
    # check scores 12z on its 7 hours, not 18z on none.
    holed = gfs(at(1, 12), 1, at(1, 15, 45), stored=tuple(s for s in range(49) if s != 16))
    early = {s: at(1, 22, 45) if s <= 6 else at(1, 23, 30) for s in range(49)}
    p = primary("gfs", 1, [holed, gfs(at(1, 18), 2, early)])
    assert p.run.run_id == 1 and not p.complete and p.reason is None
    hours = forecast_hours(check_night(), "osborn_sarazin", p)
    by_hour = dict(zip(check_night().hours, hours.values, strict=True))
    assert sum(not isinstance(by_hour[t], ForecastMissing) for t in DARK) == 7
    # a run with an hour of the Night, but stale, does not come before a fresh one without
    old = gfs(at(1, 0) - dt.timedelta(hours=2), 1, at(1, 2), stored=tuple(range(40)))
    p = primary("gfs", 1, [old, gfs(at(1, 18), 2, early)])
    assert p.run.run_id == 2 and p.reason is None and p.steps == frozenset(range(7))
    # and when no run has an hour of the Night it is the newest one, as it stood
    p = primary("gfs", 1, [gfs(at(1, 12), 1, {0: at(1, 15, 45)}), gfs(at(1, 18), 2, early)])
    assert p.run.run_id == 2 and p.reason is None and p.steps == frozenset(range(7))


def test_a_complete_run_over_24_h_old_gives_way_to_a_newer_arriving_one():
    # 22:00 UTC the day before: whole, but 25 h 17 min old at sunset. The 18z run, still
    # arriving, is used with the steps it had; a stale run scores nothing either way.
    old = gfs(at(1, 0) - dt.timedelta(hours=2), 1, at(1, 2))
    p = primary("gfs", 1, [old, gfs(at(1, 18), 2, ARRIVING)])
    assert p.run.run_id == 2 and not p.complete and p.reason is None
    assert p.steps == frozenset(range(9))


def test_complete_means_every_step_at_a_counted_hour_of_the_night():
    # The Night's counted hours are 01:00-08:00 UTC: steps 7-14 of the 18z run.
    earlier = gfs(at(1, 12), 1, at(1, 15, 45))
    # a step far past the Night never came (step 40): the run is whole for this Night
    whole = gfs(at(1, 18), 2, at(1, 21, 45), stored=tuple(s for s in range(49) if s != 40))
    p = primary("gfs", 1, [earlier, whole])
    assert p.run.run_id == 2 and p.complete
    # a step at a counted hour never came (step 9, 03:00 UTC): it is not
    holed = gfs(at(1, 18), 2, at(1, 21, 45), stored=tuple(s for s in range(49) if s != 9))
    p = primary("gfs", 1, [earlier, holed])
    assert p.run.run_id == 1 and p.complete
    # nor is a run whose counted-hour step came after sunset
    late = dict.fromkeys(range(49), at(1, 21, 45)) | {14: at(1, 23, 30)}
    assert primary("gfs", 1, [earlier, gfs(at(1, 18), 2, late)]).run.run_id == 1
    # a 3-hourly run needs only its own steps: 15 and 18 of the 12z run (03:00, 06:00)
    three = tuple(range(0, 49, 3))
    ifs = stored_run("ifs", at(1, 12), 7, at(1, 19, 40), steps_expected=three)
    assert primary("ifs", 3, [ifs]).complete
    # a run that reaches none of the Night's counted hours is never complete for it
    short = stored_run("ifs", at(1, 12), 8, at(1, 19, 40), steps_expected=(0, 3, 6, 9, 12))
    assert not primary("ifs", 3, [short]).complete


def test_only_the_steps_fetched_by_sunset_are_the_primary_runs():
    p = primary("gfs", 1, [gfs(at(1, 18), 2, ARRIVING)])
    assert p.run.run_id == 2 and p.steps == frozenset(range(9)) and not p.complete
    hours = forecast_hours(check_night(), "osborn_sarazin", p)
    by_hour = dict(zip(check_night().hours, hours.values, strict=True))
    assert by_hour[at(2, 2)]["free_atmosphere"] == 0.6  # step 8
    assert by_hour[at(2, 3)] == ForecastMissing("partial")  # step 9 came after sunset


def test_no_run_fetched_by_sunset_gives_no_run_for_every_hour():
    p = primary("gfs", 1, [gfs(at(2, 0), 3, at(2, 3, 45))])
    assert p.run is None and p.reason == "no_run" and p.steps == frozenset()
    hours = forecast_hours(check_night(), "osborn_sarazin", p)
    assert hours.run is None
    assert set(hours.values) == {ForecastMissing("no_run")}


def test_a_primary_run_older_than_the_stale_limit_at_sunset_gives_stale_run():
    # 22:00 UTC the day before: 25 h 17 min old at sunset, over the 24 h limit
    old = gfs(at(1, 0) - dt.timedelta(hours=2), 1, at(1, 2))
    p = primary("gfs", 1, [old])
    assert p.run.run_id == 1 and p.reason == "stale_run"
    hours = forecast_hours(check_night(), "tatarskii", p)
    assert hours.run.run_id == 1
    assert set(hours.values) == {ForecastMissing("stale_run")}
    # exactly at the limit is not stale ("older than")
    edge = gfs(SUNSET.replace(minute=0) - dt.timedelta(hours=24), 4, at(1, 2))
    p = primary("gfs", 1, [edge, gfs(at(1, 18), 2, ARRIVING)], SUNSET.replace(minute=0))
    assert p.run.run_id == 4 and p.complete and p.reason is None


def test_a_3_hourly_runs_in_between_hours_are_off_step_and_hours_past_its_end_no_run():
    three = tuple(range(0, 49, 3))
    ifs = stored_run("ifs", at(1, 12), 7, at(1, 19, 40), steps_expected=three)
    p = primary("ifs", 3, [ifs])
    hours = forecast_hours(check_night(), "osborn_sarazin", p)
    by_hour = dict(zip(check_night().hours, hours.values, strict=True))
    assert hours.step_h == 3
    assert by_hour[at(2, 3)]["free_atmosphere"] == 0.6  # step 15
    assert by_hour[at(2, 4)] == ForecastMissing("off_step")
    assert by_hour[at(2, 6)]["hbar"] == 5018.0  # step 18
    short = stored_run("ifs", at(1, 12), 8, at(1, 19, 40), steps_expected=(0, 3, 6, 9, 12))
    p = primary("ifs", 3, [short])
    values = forecast_hours(check_night(), "osborn_sarazin", p).values
    by_hour = dict(zip(check_night().hours, values, strict=True))
    assert by_hour[at(2, 3)] == ForecastMissing("no_run")  # the run ends at 00:00


def test_series_values_come_from_the_stored_step_under_the_cn2_model():
    run = gfs(at(1, 18), 2, at(1, 21, 45))
    step = run.steps[7]
    v = series_values(step, "tatarskii")
    assert v == {
        "free_atmosphere": pytest.approx(0.9),
        "total": pytest.approx(1.2),
        "total_relocated": pytest.approx(1.32),
        "hbar": 5007.0,
        "ground_fraction": pytest.approx(0.25),  # 1 - J free / J total = 1 - 3/4
    }


def test_a_step_without_a_value_gives_none_for_that_series_only():
    run = gfs(at(1, 18), 2, at(1, 21, 45))
    step = {**run.steps[7]}
    cn2 = dict(step["cn2"]["osborn_sarazin"])
    cn2.update(j_total=0.0, j_free=0.0, hbar_m=None, seeing_total_arcsec=0.0)
    del cn2["seeing_total_relocated_arcsec"]  # a run stored before the relocation series
    step["cn2"] = {"osborn_sarazin": cn2}
    v = series_values(step, "osborn_sarazin")
    assert v["hbar"] is None and v["ground_fraction"] is None  # no turbulence: undefined
    assert v["total_relocated"] is None
    assert v["total"] == 0.0 and v["free_atmosphere"] == 0.6


@pytest.mark.parametrize(
    ("lead_h", "want"),
    [(0, 0), (5, 0), (6, 1), (11, 1), (42, 7), (47, 7), (48, 7), (49, None), (-1, None)],
)
def test_lead_bins_are_6_h_wide_up_to_48_h_and_48_h_joins_the_last(lead_h, want):
    assert lead_bin(lead_h) == want


def test_the_step_interval_is_read_from_the_runs_steps_and_must_be_even():
    assert step_interval(range(49)) == 1
    assert step_interval(range(0, 49, 3)) == 3
    with pytest.raises(ValueError, match="uneven"):
        step_interval((0, 1, 2, 3, 6, 9))


def test_every_counted_hour_of_the_december_night_has_a_step_of_the_18z_run():
    p = primary("gfs", 1, [gfs(at(1, 18), 2, at(1, 21, 45))])
    hours = forecast_hours(check_night(), "osborn_sarazin", p)
    by_hour = dict(zip(check_night().hours, hours.values, strict=True))
    assert all(not isinstance(by_hour[t], ForecastMissing) for t in DARK)
    # 17:00 UTC, the Night's first hour, is before the run: it does not reach it
    assert by_hour[at(1, 17)] == ForecastMissing("no_run")
