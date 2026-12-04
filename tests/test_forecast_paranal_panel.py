"""The Paranal check panel's file and the report's text (ticket #69; D54 items 7 and 10,
D90), built from night records: ``build_panel`` and ``build_report``."""

from __future__ import annotations

import datetime as dt

import pytest
from paranal_world import EVENING, UTC, night_record, night_records

from astroseeing.forecast.paranal import panel as panel_module
from astroseeing.forecast.paranal import report as report_module
from astroseeing.forecast.paranal.nights import matched_nights
from astroseeing.forecast.paranal.panel import last_scored, listed_waiting
from astroseeing.forecast.schemas import validate
from astroseeing.forecast.settings import load_settings

CN2 = ("osborn_sarazin", "tatarskii")
NOW = dt.datetime(2027, 1, 4, 17, tzinfo=UTC)
COMMIT = "d" * 40  # the commit that writes the report
SOFTWARE = {"astroseeing": "0.2.0"}  # and its software


def build_panel(records, **kwargs):
    return panel_module.build_panel(records, refetch_after_days=3, **kwargs)


def build_report(records, **kwargs):
    return report_module.build_report(records, software=SOFTWARE, refetch_after_days=3, **kwargs)


@pytest.fixture(scope="module")
def paranal():
    return load_settings().places["paranal"]


@pytest.fixture(scope="module")
def records(paranal, ephemeris):
    """35 Nights from 1 December 2026: the newest provisional, MASS off for the last
    two dark hours of each."""
    return night_records(paranal, ephemeris, 35, spread=0.2, mass_off=2)


def row(doc_or_rows, family, cn2, series):
    rows = doc_or_rows["statistics"]["rows"] if isinstance(doc_or_rows, dict) else doc_or_rows
    (found,) = [
        r for r in rows if (r["family"], r["cn2_model"], r["series"]) == (family, cn2, series)
    ]
    return found


def provisional(record: dict) -> dict:
    return {**record, "status": "provisional"}


def test_the_panel_gives_last_nights_pairs_with_esos_quartiles(records):
    panel = build_panel([*records[:2], provisional(records[2])], cn2_models=CN2)
    validate(panel, "f1-paranal-check/1")
    last = panel["last_night"]
    assert (last["night"], last["status"]) == ("2026-12-03", "provisional")
    assert last["hours"] == [f"2026-12-04T0{h}:00:00Z" for h in range(1, 9)]  # dark time
    mass = last["eso"]["MASS"]["columns"]["free_atmosphere_seeing"]
    # the third Night's MASS is 0.70″, its 12 samples spread from 0.8 to 1.2 times that
    assert mass["n"] == [12] * 6 + [0, 0]
    assert mass["median"][0] == pytest.approx(0.70, abs=0.01)
    assert 0.56 < mass["q1"][0] < mass["median"][0] < mass["q3"][0] < 0.84
    assert mass["reason"] == [None] * 6 + ["monitor_off"] * 2
    gfs, ifs = last["families"]
    assert (gfs["family"], gfs["name"], gfs["run_time"]) == (
        "gfs", "GFS 0.25°", "2026-12-03T18:00:00Z",
    )  # fmt: skip
    assert (gfs["level_count"], gfs["step_h"], gfs["min_matched_hours"]) == (33, 1, 4)
    free = gfs["cn2"]["osborn_sarazin"]["series"]["free_atmosphere"]
    assert (free["eso"], free["eso_column"]) == ("MASS", "free_atmosphere_seeing")
    assert free["forecast"] == [pytest.approx(0.58)] * 8  # shown also where MASS is off
    assert free["reason"] == [None] * 6 + ["monitor_off"] * 2
    assert (free["status"], free["matched_hours"]) == ("scored", 6)
    assert gfs["cn2"]["tatarskii"]["relocation"] == "our_extension"
    assert gfs["cn2"]["osborn_sarazin"]["relocation"] == "os2018"
    # IFS has a value every 3 hours: two of the dark hours, the rest are between its steps
    total = ifs["cn2"]["osborn_sarazin"]["series"]["total"]
    assert (ifs["step_h"], ifs["min_matched_hours"]) == (3, 2)
    assert [x is not None for x in total["forecast"]] == [0, 0, 1, 0, 0, 1, 0, 0]
    assert total["reason"][0] == "off_step" and total["status"] == "scored"
    assert panel["labels"]["calibration"] == "uncalibrated"
    assert "ESO" in panel["credit"] and "CC BY 4.0" in panel["credit"]
    assert panel["nights"] == [
        {"night": "2026-12-01", "status": "final"},
        {"night": "2026-12-02", "status": "final"},
        {"night": "2026-12-03", "status": "provisional"},
    ]
    # provenance: what scored the Nights, and the last Night's stored runs and raw ESO file
    newest = records[2]
    assert panel["provenance"] == {
        "commits": ["c" * 40],
        "config_hashes": ["e" * 64],
        "software": {"astroseeing": ["0.1.0"]},
        "last_night_run_ids": newest["provenance"]["manifest_run_ids"],
    }
    # the numbers the page's sentences use come with the file
    assert panel["rules"] == {"min_samples": 10, "stale_after_h": 24.0, "refetch_after_days": 3}
    assert (gfs["run_reason"], gfs["steps_at_sunset"]) == (None, 49)
    assert gfs["run_complete_at_sunset"] is True
    assert len(newest["provenance"]["manifest_run_ids"]) == 3
    assert last["eso"]["MASS"]["sha256"] == newest["eso"]["paranal-mass"]["sha256"]


def test_the_panel_names_every_commit_and_configuration_that_scored_its_nights(records):
    other = {
        **records[1]["provenance"],
        "commit": "f" * 40,
        "config_hash": "1" * 64,
        "software": {"astroseeing": "0.2.0"},
    }
    panel = build_panel([records[0], {**records[1], "provenance": other}], cn2_models=CN2)
    validate(panel, "f1-paranal-check/1")
    assert panel["provenance"]["commits"] == ["c" * 40, "f" * 40]
    assert panel["provenance"]["config_hashes"] == ["1" * 64, "e" * 64]
    assert panel["provenance"]["software"] == {"astroseeing": ["0.1.0", "0.2.0"]}


def test_below_20_scored_nights_the_statistics_say_n_too_small_for_intervals(records):
    panel = build_panel([*records[:18], provisional(records[18])], cn2_models=CN2)
    validate(panel, "f1-paranal-check/1")
    r = row(panel, "gfs", "osborn_sarazin", "free_atmosphere")
    assert (r["nights"], r["scored_nights"], r["provisional_nights"]) == (19, 19, 1)
    assert r["intervals"] == "n too small for intervals"
    assert r["hourly"]["n"] == 19 * 6 and r["nightly"]["n"] == 19
    assert r["hourly"]["bias"]["value"] is not None
    assert r["hourly"]["bias"]["low"] is None and r["hourly"]["bias"]["high"] is None
    # coverage: 8 dark hours a Night, MASS measured 6 of them
    assert (r["counted_hours"], r["hours_with_eso"], r["matched_hours"]) == (152, 114, 114)
    assert r["unmatched_reasons"]["monitor_off"] == 38
    # the persistence baseline needs the Night before: 18 of the 19 nightly medians
    assert r["nightly"]["persistence_n"] == 18


def test_from_20_scored_nights_each_number_has_its_interval(records):
    panel = build_panel(records[:20], cn2_models=CN2)
    validate(panel, "f1-paranal-check/1")
    r = row(panel, "gfs", "osborn_sarazin", "free_atmosphere")
    assert r["intervals"] == "bootstrap_by_night"
    bias = r["hourly"]["bias"]
    assert bias["low"] < bias["value"] < bias["high"]
    assert panel["statistics"]["min_nights_for_intervals"] == 20


def test_the_statistics_cover_the_last_30_scored_nights(records):
    panel = build_panel(records, cn2_models=CN2)
    r = row(panel, "ifs", "tatarskii", "total_relocated")
    assert (r["nights"], r["scored_nights"]) == (30, 30)
    assert (r["first_night"], r["last_night"]) == ("2026-12-06", "2027-01-04")
    assert r["eso"] == "DIMM"
    assert len(panel["nights"]) == 35  # every recorded Night is still listed


def test_the_window_starts_at_the_30th_most_recent_scored_night(paranal, ephemeris):
    """Exactly as many scored Nights as the window holds, and an unscored one before
    them: the window starts at the first scored Night, not at the start of history."""
    nights = [
        night_record(EVENING + dt.timedelta(days=k), paranal, ephemeris, ifs=k != 0)
        for k in range(4)
    ]
    by_night = {
        m.night: m
        for r in nights
        for m in matched_nights(r)
        if (m.family, m.cn2_model) == ("ifs", "osborn_sarazin")
    }
    days = sorted(by_night)
    assert [by_night[d]["free_atmosphere"].scored for d in days] == [False, True, True, True]
    assert last_scored(by_night, "free_atmosphere", count=3) == days[1:]
    assert last_scored(by_night, "free_atmosphere", count=2) == days[2:]
    assert last_scored(by_night, "free_atmosphere", count=4) == days  # fewer than 4 scored


def test_the_panel_lists_the_newest_nights_without_a_record_and_counts_the_rest(records):
    waiting = [
        {"night": (EVENING + dt.timedelta(days=k)).isoformat(), "reason": "x"} for k in range(34)
    ]
    panel = build_panel(records[:1], cn2_models=CN2, waiting=waiting)
    validate(panel, "f1-paranal-check/1")
    assert (panel["waiting"], panel["waiting_earlier"]) == (waiting[4:], 4)
    assert listed_waiting(waiting[:3]) == (waiting[:3], 0)


def test_a_primary_run_that_was_still_arriving_is_named_with_the_steps_it_had(paranal, ephemeris):
    """No run was complete at sunset, so GFS's 18z run is scored on the 9 steps it had:
    the panel's file and the report's list of Nights say so."""
    record = night_record(EVENING, paranal, ephemeris, gfs_arriving=True)
    panel = build_panel([record], cn2_models=CN2)
    validate(panel, "f1-paranal-check/1")
    gfs = panel["last_night"]["families"][0]
    assert (gfs["run_time"], gfs["run_reason"]) == ("2026-12-01T18:00:00Z", None)
    assert (gfs["run_complete_at_sunset"], gfs["steps_at_sunset"]) == (False, 9)
    nights = build_report([record], now=NOW, written_by=COMMIT).split("## Nights\n")[1]
    assert (
        "2026-12-01T18:00:00Z (not complete for the Night at sunset: the 9 steps it had): "
        in nights
    )
    # a complete run is named by its time alone
    whole = night_record(EVENING, paranal, ephemeris)
    nights = build_report([whole], now=NOW, written_by=COMMIT).split("## Nights\n")[1]
    assert "| 2026-12-01T18:00:00Z: Osborn–Sarazin" in nights


def test_a_stale_primary_run_is_named_as_stale(paranal, ephemeris):
    """GFS's newest run at sunset is more than 24 h old: it keeps its run time and says
    why it gives nothing, in the panel's file and in the report's list of Nights."""
    record = night_record(EVENING, paranal, ephemeris, gfs_hours=(-12,))
    panel = build_panel([record], cn2_models=CN2)
    validate(panel, "f1-paranal-check/1")
    gfs = panel["last_night"]["families"][0]
    assert (gfs["run_time"], gfs["run_reason"]) == ("2026-11-30T12:00:00Z", "stale_run")
    text = build_report([record], now=NOW, written_by=COMMIT)
    nights = text.split("## Nights\n")[1].split("## Provenance")[0]
    assert "2026-11-30T12:00:00Z (stale at sunset, not used): Osborn–Sarazin 0 matched" in nights
    without = night_record(EVENING, paranal, ephemeris, gfs_hours=())
    assert "| no run by sunset: Osborn–Sarazin 0 matched" in build_report(
        [without], now=NOW, written_by=COMMIT
    )


def test_a_night_that_is_not_scored_is_counted_in_the_window_not_in_n(paranal, ephemeris):
    """IFS had no run on the middle Night: the window keeps the Night, with its hours
    under "no run"."""
    nights = [
        night_record(EVENING + dt.timedelta(days=k), paranal, ephemeris, ifs=k != 1)
        for k in range(3)
    ]
    panel = build_panel(nights, cn2_models=CN2)
    validate(panel, "f1-paranal-check/1")
    r = row(panel, "ifs", "osborn_sarazin", "free_atmosphere")
    assert (r["nights"], r["scored_nights"]) == (3, 2)
    assert r["unmatched_reasons"]["no_run"] == 8 and r["unmatched_reasons"]["off_step"] == 12
    assert r["hourly"]["n"] == 4


def test_the_report_has_every_table_the_labels_and_the_credit(records):
    text = build_report(
        records, now=NOW, waiting=[{"night": "2027-01-05", "reason": "x"}], written_by=COMMIT
    )
    assert text.startswith("# Paranal check: weekly report\n")
    assert "35 recorded, 1 of them provisional" in text
    for heading in (
        "## All Nights",
        "## Last 4 weeks (Nights from 2026-12-08)",
        "## By lead time (every stored run, all Nights)",
        "## Counted hours and why some are not matched (all Nights)",
        "## Nights",
        "## Nights without a record",
        "## Credits",
    ):
        assert heading in text
    assert "**uncalibrated**" in text and "33 pressure levels" in text
    assert "ESO measures only while its monitors are open" in text
    assert "| 90 % by Night |" in text and "| n too small for intervals |" not in text
    # provenance: who wrote the report, and what scored the Nights in it
    provenance = text.split("## Provenance")[1].split("## Credits")[0]
    assert f"Written by commit `{COMMIT}` (astroseeing 0.2.0)." in provenance
    assert (
        f"- commit `{'c' * 40}`, configuration `{'e' * 64}`, astroseeing 0.1.0: 35 Nights, "
        "2026-12-01 to 2027-01-04" in provenance
    )
    # the numbers in its sentences are the rules' own, and the list of Nights says whose
    # matched hours it shows
    assert "the re-fetch 3 days later makes a Night final" in text
    assert "of at least 10 samples" in text and "| fewer than 10 ESO samples |" in text
    assert "free-atmosphere hours matched, by Cₙ² model |" in text
    assert "2026-12-01T18:00:00Z: Osborn–Sarazin 6 matched, scored; Tatarskii + HMNSP99 6" in text


def test_the_reports_lead_time_table_bins_every_stored_run(records):
    """Three Nights with dark time from 01:00 to 08:00 UTC, MASS measuring until 06:00.
    GFS's 18z run is 7 to 12 h ahead of those six hours and its 00z run 1 to 6 h."""
    text = build_report(records[:3], now=NOW, written_by=COMMIT)
    lead = text.split("## By lead time")[1].split("## Counted")[0]
    gfs_free = [
        line for line in lead.splitlines()
        if line.startswith("| GFS 0.25° | Osborn–Sarazin | free atmosphere")
    ]  # fmt: skip
    cells = [[c.strip() for c in line.strip("|").split("|")] for line in gfs_free]
    assert [(c[3], c[4]) for c in cells] == [
        ("[0, 6)", "15"),  # the 00z runs, 1 to 5 h ahead
        ("[6, 12)", "18"),  # the 00z runs at 6 h and the 18z runs at 7 to 11 h
        ("[12, 18)", "3"),  # the 18z runs at 12 h
        ("[18, 24)", "0"),
        ("[24, 30)", "0"),
        ("[30, 36)", "0"),
        ("[36, 42)", "0"),
        ("[42, 48]", "0"),
    ]


def test_the_lead_time_tables_bias_rmse_and_r_are_those_of_its_pairs(paranal, ephemeris):
    """Worked by hand. On Night k (0, 1, 2) MASS measures 0.60 + 0.05 k at 01-06 UTC,
    GFS's 18z run gives 0.50 + 0.04 k and its 00z run 0.10 less. So the 00z run is
    0.20 + 0.01 k too low and the 18z run 0.10 + 0.01 k too low."""
    import numpy as np

    text = build_report(night_records(paranal, ephemeris, 3, mass_off=2), now=NOW,
                        written_by=COMMIT)  # fmt: skip
    lead = text.split("## By lead time")[1].split("## Counted")[0]
    cells = [
        [c.strip() for c in line.strip("|").split("|")]
        for line in lead.splitlines()
        if line.startswith("| GFS 0.25° | Osborn–Sarazin | free atmosphere")
    ]
    rows = {c[3]: (c[4], c[5], c[6], c[7]) for c in cells}
    # [0, 6): five hours of the 00z run each Night. Bias: the mean of -0.20, -0.21, -0.22.
    # RMSE: sqrt((0.0400 + 0.0441 + 0.0484) / 3) = 0.2102. Forecast and ESO both rise
    # in step from Night to Night, so r = 1.
    assert rows["[0, 6)"] == ("15", "-0.210", "0.210", "1.000")
    # [12, 18): the 18z run's 12th hour each Night: -0.10, -0.11, -0.12.
    # RMSE: sqrt((0.0100 + 0.0121 + 0.0144) / 3) = 0.1103.
    assert rows["[12, 18)"] == ("3", "-0.110", "0.110", "1.000")
    # [6, 12): each Night one hour of the 00z run and five of the 18z run.
    # Bias: (-0.20 - 0.21 - 0.22 + 5 x (-0.10 - 0.11 - 0.12)) / 18 = -2.28 / 18 = -0.1267.
    # RMSE: sqrt((0.0400 + 0.0441 + 0.0484 + 5 x (0.0100 + 0.0121 + 0.0144)) / 18)
    #     = sqrt(0.3150 / 18) = 0.1323. r from the 18 pairs themselves:
    forecast = [f for k in range(3) for f in [0.40 + 0.04 * k] + [0.50 + 0.04 * k] * 5]
    measured = [0.60 + 0.05 * k for k in range(3) for _ in range(6)]
    r = float(np.corrcoef(forecast, measured)[0, 1])
    assert 0.5 < r < 0.7
    assert rows["[6, 12)"] == ("18", "-0.127", "0.132", f"{r:.3f}")
    assert rows["[18, 24)"] == ("0", "–", "–", "–")


def test_a_report_of_few_nights_says_n_too_small_for_intervals(records):
    text = build_report(records[:3], now=NOW, written_by=COMMIT)
    assert "| n too small for intervals |" in text and "| 90 % by Night |" not in text
    assert "## Nights without a record" not in text
