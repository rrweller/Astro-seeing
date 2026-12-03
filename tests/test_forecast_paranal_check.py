"""The Paranal step's own rules (ticket #69; D54 items 8 and 9, D90), at
``ParanalCheck.run``: when ESO is asked and how often, Nights that wait, Nights given up,
a NAS that does not answer, and the report on demand.

The Night is that of 1 December 2026 at Paranal (over at 16:41:37 UTC on the 2nd); its
first fetch is due at 17:00 UTC on the 2nd, its re-fetch at 17:00 UTC on the 5th, and it
is given up at 17:00 UTC on the 8th. The forecast side is hand-made stored runs; ESO is
the fake archive through the real fetcher. The tick itself is in
``test_forecast_paranal_tick.py``.
"""

from __future__ import annotations

import datetime as dt
import json

import pytest
from paranal_tick_world import CheckWorld
from paranal_world import DARK, EVENING, UTC

from astroseeing import cli
from astroseeing.forecast.paranal.check import set_files
from astroseeing.paths import StorageUnresponsive

ANSWER = {"dimm": dict.fromkeys(DARK, 1.0), "mass": dict.fromkeys(DARK, 0.7)}
PROVISIONAL = [{"night": "2026-12-01", "outcome": "provisional"}]


def at(day: int, hour: int, minute: int = 0, second: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, minute, second, tzinfo=UTC)


@pytest.fixture
def world(tmp_path, ephemeris):
    """GFS's 18z and IFS's 12z runs of 1 December stored before sunset, and the Night
    over; ESO has an answer for it."""
    w = CheckWorld(tmp_path, ephemeris, at(1, 19, 45))
    w.add_run("ifs", at(1, 12), at(1, 19, 45))
    w.add_run("gfs", at(1, 18), at(1, 21, 45))
    w.eso.answer(EVENING, **ANSWER)
    yield w
    w.close()


def asked(w, form: str | None = None) -> int:
    return sum(form in (None, f) for f, _ in w.eso.asked())


def test_eso_is_asked_from_the_fetch_time_on_and_once(world):
    assert world.at(at(2, 16, 59))["nights"] == [] and asked(world) == 0
    assert world.at(at(2, 17, 0))["nights"] == PROVISIONAL
    assert asked(world) == 2  # one query per table
    assert world.at(at(2, 17, 15))["nights"] == [] and asked(world) == 2
    assert world.state(EVENING) == "provisional"


def test_a_tick_that_missed_the_fetch_time_fetches_at_the_next_one(world):
    assert world.at(at(2, 19, 30))["nights"] == PROVISIONAL


def test_a_failed_fetch_is_tried_again_five_times_a_day_at_least_a_minute_apart(world):
    world.eso.fail("/", 503)
    out = world.at(at(2, 17, 0))
    assert out["nights"] == [] and len(out["errors"]) == 1
    assert asked(world) == 1  # ESO did not answer: the tick asked it nothing more
    world.at(at(2, 17, 0, 30))
    assert asked(world, "dimm_paranal") == 1  # less than a minute after its failed try
    assert asked(world, "mass_paranal") == 1  # each table has its own tries
    for k, minute in enumerate((15, 30, 45), start=2):
        world.at(at(2, 17, minute))
        assert asked(world, "dimm_paranal") == k
    world.at(at(2, 18, 0))
    assert asked(world, "dimm_paranal") == 5 and asked(world, "mass_paranal") == 1
    for minute in (15, 30, 45):  # DIMM is out of tries for today; MASS still has its own
        world.at(at(2, 18, minute))
    world.at(at(2, 19, 0))
    world.at(at(2, 19, 15))
    assert asked(world, "dimm_paranal") == 5 and asked(world, "mass_paranal") == 5
    world.at(at(2, 19, 30))
    world.at(at(3, 16, 45))
    assert asked(world) == 10 and world.state(EVENING) is None

    # the next day's fetch time opens five more tries; ESO answers again
    world.eso.restore()
    assert world.at(at(3, 17, 0))["nights"][0] == PROVISIONAL[0]
    assert world.eso.asked().count(("dimm_paranal", "2026-12-01")) == 6
    assert world.eso.asked().count(("mass_paranal", "2026-12-01")) == 6


def test_a_night_waits_until_both_tables_are_stored(world):
    world.eso.fail("/mass_paranal", 503)
    assert world.at(at(2, 17, 0))["nights"] == []
    assert not world.paths.paranal.nights.exists() or not list(world.paths.paranal.nights.iterdir())
    world.eso.restore()
    assert world.at(at(2, 17, 15))["nights"] == PROVISIONAL
    assert asked(world, "dimm_paranal") == 1  # the stored table is not asked for again
    assert asked(world, "mass_paranal") == 2


def test_a_night_with_no_final_record_three_days_after_its_refetch_is_closed(world):
    assert world.at(at(2, 17, 0))["nights"] == PROVISIONAL
    world.eso.fail("/", 503)
    world.at(at(5, 17, 0))  # the re-fetch fails
    assert world.state(EVENING) == "provisional"
    before = asked(world)
    out = world.at(at(8, 17, 0))
    assert {"night": "2026-12-01", "outcome": "closed"} in out["nights"]
    assert world.state(EVENING) == "closed"
    # still provisional on the SSD, nothing on /data, and never asked for again
    record = json.loads((world.paths.paranal.nights / "2026-12-01.json").read_text())
    assert record["status"] == "provisional"
    assert not (world.paths.paranal.data / "2026-12-01.zarr").exists()
    world.eso.restore()
    world.at(at(8, 17, 15))
    assert "2026-12-01" not in [night for _, night in world.eso.asked()[before:]]


def test_a_night_first_fetched_after_its_refetch_time_goes_straight_to_final(world):
    out = world.at(at(6, 9, 0))  # the service was down for days
    assert {"night": "2026-12-01", "outcome": "final"} in out["nights"]
    assert (world.paths.paranal.data / "2026-12-01.zarr").is_dir()
    assert (
        json.loads((world.paths.paranal.nights / "2026-12-01.json").read_text())["eso"][
            "paranal-dimm"
        ]["purpose"]
        == "paranal-check-refetch"
    )


def test_a_nas_that_does_not_answer_ends_the_step_and_the_next_tick_goes_on(world):
    world.nas_error = StorageUnresponsive("probe /data: no answer from the NAS within 30 s")
    out = world.at(at(2, 17, 0))
    assert out["nights"] == [] and "no answer from the NAS" in out["errors"][0]
    assert asked(world) == 0  # nothing is fetched that could not be stored
    world.nas_error = None
    assert world.at(at(2, 17, 15))["nights"] == PROVISIONAL


def test_final_nights_lost_from_the_ssd_come_back_from_data(world):
    world.at(at(2, 17, 0))
    world.at(at(5, 17, 0))
    on_ssd = world.paths.paranal.nights / "2026-12-01.json"
    final = json.loads(on_ssd.read_text())
    assert final["status"] == "final"
    on_ssd.unlink()
    world.paths.paranal.panel.unlink()
    out = world.at(at(5, 17, 15))
    assert json.loads(on_ssd.read_text()) == final
    assert out["panel"] and world.paths.paranal.panel.exists()


def test_a_provisional_night_lost_from_the_ssd_is_built_again_from_the_stored_fetch(world):
    world.at(at(2, 17, 0))
    on_ssd = world.paths.paranal.nights / "2026-12-01.json"
    provisional = json.loads(on_ssd.read_text())
    assert provisional["status"] == "provisional"
    on_ssd.unlink()
    assert world.at(at(2, 17, 15))["nights"] == PROVISIONAL
    assert json.loads(on_ssd.read_text()) == provisional
    assert asked(world) == 2  # from ESO's stored answer: nothing is asked again


def test_a_night_that_cannot_be_built_does_not_hold_the_other_nights_back(world):
    """ESO's stored answer for one Night has gone from /data: that Night is an error on
    every tick until it is closed, and the Night after it is still recorded."""
    world.at(at(2, 17, 0))
    (world.paths.paranal.nights / "2026-12-01.json").unlink()  # so it is built again
    for raw in (world.tmp / "data/validation/eso-asm").rglob("paranal-dimm_night-2026-12-01*"):
        raw.unlink()
    out = world.at(at(3, 17, 0))  # (ESO has no rows for the Night of the 2nd: recorded so)
    assert out["nights"] == [{"night": "2026-12-02", "outcome": "provisional"}]
    assert len(out["errors"]) == 1 and out["errors"][0].startswith("2026-12-01: ")
    assert out["panel"] and world.state(EVENING) == "provisional"


def test_the_checks_files_never_hold_a_product_set_back(world):
    """A panel file that cannot be read leaves the set without the check's files."""
    world.at(at(2, 17, 0))
    assert set(set_files(world.paths.paranal)) == {"paranal-check.json", "paranal-report.md"}
    world.paths.paranal.panel.unlink()
    world.paths.paranal.panel.mkdir()  # reading it fails
    assert set_files(world.paths.paranal) == {}


def test_without_an_eso_fetcher_nothing_is_fetched_or_recorded(world):
    out = world.at(at(2, 17, 0), fetcher=None)
    assert out == {"nights": [], "errors": [], "panel": False, "report": None}
    assert asked(world) == 0 and world.state(EVENING) is None


def test_the_weekly_report_is_written_once_a_week_from_mondays_fetch_time(world):
    reports = world.paths.paranal.reports
    assert world.at(at(2, 17, 0))["report"] == "paranal-check-2026-W49.md"
    assert world.at(at(2, 17, 15))["report"] is None  # this week's is written
    assert world.at(at(7, 16, 45))["report"] is None  # Monday, before the fetch time
    assert world.at(at(7, 17, 0))["report"] == "paranal-check-2026-W50.md"
    assert sorted(p.name for p in reports.iterdir()) == [
        "paranal-check-2026-W49.md",
        "paranal-check-2026-W50.md",
    ]
    # the copy for the product sets is the newest one, and the panel's file names it
    assert (
        world.paths.paranal.report.read_bytes()
        == (reports / "paranal-check-2026-W50.md").read_bytes()
    )
    panel = json.loads(world.paths.paranal.panel.read_text())
    assert panel["report"] == {
        "file": "paranal-report.md",
        "name": "paranal-check-2026-W50.md",
        "written_at": "2026-12-07T17:00:00Z",
    }


def test_a_report_already_on_data_is_kept_and_recorded(world):
    """The write got through but the tick died before recording it: the next tick keeps
    the file as it is."""
    reports = world.paths.paranal.reports
    reports.mkdir(parents=True)
    (reports / "paranal-check-2026-W49.md").write_text("# written by the tick that died\n")
    assert world.at(at(2, 17, 0))["report"] == "paranal-check-2026-W49.md"
    kept = (reports / "paranal-check-2026-W49.md").read_text()
    assert kept == "# written by the tick that died\n"
    assert world.paths.paranal.report.read_text() == kept
    assert world.at(at(2, 17, 15))["report"] is None


# -- astro forecast paranal-report ---------------------------------------------------------


@pytest.fixture
def ct(world, monkeypatch):
    monkeypatch.setenv("ASTRO_DATA_ROOT", str(world.tmp / "data"))
    monkeypatch.setenv("ASTRO_STAGING", str(world.tmp / "staging"))
    monkeypatch.setenv("ASTRO_STATE_DIR", str(world.tmp / "state"))
    return ["--settings", str(world.tmp / "config" / "forecast.yaml")]


def test_paranal_report_writes_a_report_now_and_the_panel_links_it(world, ct, capsys):
    world.at(at(2, 17, 0))
    code = cli.main(["forecast", "paranal-report", *ct, "--now", "2026-12-03T09:30:00Z"])
    out = capsys.readouterr().out.strip()
    path = world.paths.paranal.reports / "paranal-check-20261203T093000Z.md"
    assert code == 0 and out == str(path)
    text = path.read_text()
    assert text.startswith("# Paranal check: weekly report\n")
    assert "Written 2026-12-03T09:30:00Z" in text
    assert "n too small for intervals" in text and "uncalibrated" in text
    assert "## By lead time" in text and "## Counted hours and why some are not matched" in text
    assert "© ESO, CC BY 4.0" in text
    assert world.paths.paranal.report.read_text() == text
    panel = json.loads(world.paths.paranal.panel.read_text())
    assert panel["report"]["name"] == "paranal-check-20261203T093000Z.md"
    # asked again in the same second: the report on /data is never replaced
    assert cli.main(["forecast", "paranal-report", *ct, "--now", "2026-12-03T09:30:00Z"]) == 0
    assert path.read_text() == text


def test_paranal_report_says_so_when_no_night_is_recorded(world, ct, capsys):
    code = cli.main(["forecast", "paranal-report", *ct, "--now", "2026-12-02T09:30:00Z"])
    assert code == 1 and "no Night is recorded yet" in capsys.readouterr().err
    assert not world.paths.paranal.reports.exists()
