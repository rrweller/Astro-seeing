"""The Paranal step's own rules (ticket #69; D54 items 8 and 9, D90), at
``ParanalCheck.run``: when ESO is asked and how often, Nights that wait, Nights closed,
a NAS that does not answer, and the report on demand.

The Night is that of 1 December 2026 at Paranal (over at 16:41:37 UTC on the 2nd); its
first fetch is due at 17:00 UTC on the 2nd and its re-fetch at 17:00 UTC on the 5th;
from 17:00 UTC on the 8th it is tried once a day, and it is closed at 17:00 UTC on
1 January. The forecast side is hand-made stored runs; ESO is the fake archive through
the real fetcher. The tick itself is in
``test_forecast_paranal_tick.py``.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import shutil
import threading
import time
from pathlib import Path

import pytest
from paranal_tick_world import CheckWorld
from paranal_world import DARK, EVENING, UTC

from astroseeing import cli
from astroseeing.download import eso
from astroseeing.forecast.paranal import check as check_module
from astroseeing.forecast.paranal.check import files_for_set
from astroseeing.forecast.paranal.nights import NightStore, content_sha256
from astroseeing.forecast.store.days import tree_bytes
from astroseeing.paths import StorageUnresponsive

ANSWER = {"dimm": dict.fromkeys(DARK, 1.0), "mass": dict.fromkeys(DARK, 0.7)}
PROVISIONAL = [{"night": "2026-12-01", "outcome": "provisional"}]


def at(day: int, hour: int, minute: int = 0, second: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, minute, second, tzinfo=UTC)


def jan(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2027, 1, day, hour, minute, tzinfo=UTC)


def asked_for(w, form: str, night: str = "2026-12-01") -> int:
    return w.eso.asked().count((form, night))


def behind(out: dict, night: str = "2026-12-01") -> list[str]:
    """What the step says is behind for one Night (the alert's condition)."""
    return [b["problem"] for b in out["behind"] if b["night"] == night]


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
    record = json.loads((world.paths.paranal.nights / "2026-12-01.json").read_text())
    assert {table["purpose"] for table in record["eso"].values()} == {"nightly"}  # D65 item 12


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


def test_a_night_with_no_final_record_30_days_after_its_first_fetch_time_is_closed(world):
    """The first fetch was due on 2 December at 17:00 UTC: the Night is kept open, and
    asked for, until 1 January at 17:00 UTC, then closed and never asked for again."""
    assert world.at(at(2, 17, 0))["nights"] == PROVISIONAL
    world.eso.fail("/", 503)
    world.at(at(5, 17, 0))  # the re-fetch fails
    assert world.at(at(8, 17, 0))["nights"] == []  # 6 days: not closed any more
    out = world.at(jan(1, 16, 45))
    assert out["nights"] == [] and world.state(EVENING) == "provisional"
    out = world.at(jan(1, 17, 0))
    assert {"night": "2026-12-01", "outcome": "closed"} in out["nights"]
    assert world.state(EVENING) == "closed"
    # still provisional on the SSD, nothing on /data, and never asked for again
    record = json.loads((world.paths.paranal.nights / "2026-12-01.json").read_text())
    assert record["status"] == "provisional"
    assert not (world.paths.paranal.data / "2026-12-01.zarr").exists()
    before = asked(world)
    world.eso.restore()
    world.at(jan(1, 17, 15))
    assert "2026-12-01" not in [night for _, night in world.eso.asked()[before:]]
    assert world.state(EVENING) == "closed"  # ESO has it again: it is not opened again


def test_after_six_days_a_night_is_tried_once_a_day_for_each_table(world):
    """ESO has not answered since the Night ended. From 8 December at 17:00 UTC, six
    days after the first fetch was due, each table is tried once a day, not five times."""
    world.eso.fail("/", 503)
    world.at(at(8, 16, 45))  # the sixth day's last tick (one try a tick while ESO is silent)
    forms = ("dimm_paranal", "mass_paranal")
    before = {form: asked_for(world, form) for form in forms}
    for day in (1, 2):  # every tick of two days, from 8 December 17:00 UTC
        for quarter in range(96):
            world.at(at(7 + day, 17, 0) + quarter * dt.timedelta(minutes=15))
        assert {form: asked_for(world, form) - before[form] for form in forms} == dict.fromkeys(
            forms, day
        )
    assert world.state(EVENING) is None


def test_a_service_down_until_the_8th_still_fetches_the_night_of_the_1st(world):
    """Nothing ran from the Night's end until 8 December at 18:00 UTC, six days and an
    hour after its first fetch was due: the Night is fetched and final, not closed."""
    out = world.at(at(8, 18, 0))
    assert {"night": "2026-12-01", "outcome": "final"} in out["nights"]
    assert world.state(EVENING) == "final"
    assert (world.paths.paranal.data / "2026-12-01.zarr").is_dir()
    assert behind(out) == []


def test_an_answer_the_reader_refuses_is_not_asked_for_again_until_eso_answers_properly(world):
    """ESO sends a web page for MASS, not its CSV: that Night's MASS is asked for once,
    not five times a day, and again only after ESO has given a MASS answer the reader
    accepts (the next Night's first fetch is the daily probe)."""
    world.eso.notice("paranal-mass")
    out = world.at(at(2, 17, 0))
    assert out["nights"] == [] and world.state(EVENING) is None
    (problem,) = behind(out)  # at once: the reader, not ESO's reach, is the trouble
    assert "paranal-mass" in problem and "no '# A total of N records'" in problem
    for quarter in range(1, 96):
        world.at(at(2, 17, 0) + quarter * dt.timedelta(minutes=15))
    assert asked_for(world, "mass_paranal") == 1 and asked_for(world, "dimm_paranal") == 1
    # 3 December: the Night of the 2nd is due and its MASS answer is refused too
    out = world.at(at(3, 17, 0))
    assert asked_for(world, "mass_paranal", "2026-12-02") == 1
    assert behind(out) and behind(out, "2026-12-02")
    world.at(at(3, 17, 15))
    assert asked_for(world, "mass_paranal") == 1  # nothing was accepted: still not asked
    # ESO's layout is back: the Night of the 3rd is the probe, then the others follow
    world.eso.notice("paranal-mass", on=False)
    out = world.at(at(4, 17, 0))
    assert {"night": "2026-12-03", "outcome": "provisional"} in out["nights"]
    out = world.at(at(4, 17, 15))
    assert {"night": "2026-12-01", "outcome": "provisional"} in out["nights"]
    assert asked_for(world, "mass_paranal") == 2 and asked_for(world, "dimm_paranal") == 1
    assert out["behind"] == []


def test_a_refusal_is_lifted_once_the_table_is_stored_whoever_fetched_it(world):
    """MASS is refused; ESO's layout comes back and a manual fetch stores the Night's
    MASS. The next tick scores the Night from the stored answers, and the refusal is
    gone: it is not named two days later."""
    world.eso.notice("paranal-mass")
    assert behind(world.at(at(2, 17, 0)))
    world.eso.notice("paranal-mass", on=False)
    world.now = at(2, 18, 0)
    world.fetcher.fetch_night("paranal-mass", EVENING, purpose="adhoc")
    out = world.at(at(2, 18, 15))
    assert out["nights"] == PROVISIONAL and out["behind"] == []
    assert world.manifest.conn.execute("SELECT * FROM forecast_paranal_refused").fetchall() == []
    assert asked_for(world, "mass_paranal") == 2  # the refused answer and the manual fetch
    assert world.at(at(4, 18, 0))["behind"] == []


def test_a_refusal_stands_for_a_provisional_night_too_until_eso_answers_for_that_table(world):
    """A refusal is behind for as long as its row stands, also while the Night's re-fetch
    is not due (the row F1-21 sets by hand to see the alert once); without the row it is
    not. Left standing, it is lifted by the tick after ESO's next accepted answer for
    that table (the next Night's first fetch), and costs the Night nothing."""
    assert world.at(at(2, 17, 0))["nights"] == PROVISIONAL
    refuse = (
        "INSERT INTO forecast_paranal_refused (night, table_key, refused_at, error) VALUES "
        "('2026-12-01', 'paranal-mass', '2026-12-02T17:05:00+00:00', 'set by hand')"
    )
    with world.manifest.tx() as c:
        c.execute(refuse)
    (problem,) = behind(world.at(at(2, 17, 15)))
    assert "paranal-mass" in problem and "set by hand" in problem
    with world.manifest.tx() as c:
        c.execute("DELETE FROM forecast_paranal_refused")
    assert world.at(at(2, 17, 30))["behind"] == []

    with world.manifest.tx() as c:
        c.execute(refuse)
    assert behind(world.at(at(3, 17, 0)))  # the Night of the 2nd is fetched: MASS answers
    assert world.at(at(3, 17, 15))["behind"] == []
    out = world.at(at(5, 17, 0))
    assert {"night": "2026-12-01", "outcome": "final"} in out["nights"] and behind(out) == []
    assert world.manifest.conn.execute("SELECT * FROM forecast_paranal_refused").fetchall() == []


def test_a_refusal_row_that_cannot_be_checked_stands_and_stops_nothing_else(world):
    """A refusal row set by hand with a time that has no time zone cannot be compared
    with ESO's fetch times: it is left standing and reported, the other rows are still
    lifted, and every Night is still looked at."""
    assert world.at(at(2, 17, 0))["nights"] == PROVISIONAL
    with world.manifest.tx() as c:
        c.execute(
            "INSERT INTO forecast_paranal_refused (night, table_key, refused_at, error) VALUES "
            "('2026-12-01', 'paranal-mass', '2026-12-02 17:05:00', 'no time zone'), "
            "('2026-12-01', 'paranal-dimm', '2026-12-02T17:05:00+00:00', 'set by hand')"
        )
    out = world.at(at(3, 17, 0))
    assert {"night": "2026-12-02", "outcome": "provisional"} in out["nights"]
    (error,) = out["errors"]
    assert error.startswith("paranal-mass 2026-12-01: its refused answer could not be checked")
    assert "stands" in error and "offset-naive" in error
    assert len(behind(out)) == 2  # both rows stand in this tick, and both are named
    out = world.at(at(3, 17, 15))  # DIMM has answered since (the Night of the 2nd): lifted
    rows = world.manifest.conn.execute("SELECT table_key, refused_at FROM forecast_paranal_refused")
    assert [tuple(r) for r in rows] == [("paranal-mass", "2026-12-02 17:05:00")]
    (problem,) = behind(out)
    assert "paranal-mass" in problem and "no time zone" in problem


def test_a_night_is_behind_once_its_eso_data_is_a_full_day_late(world):
    """ESO is down from the afternoon the Night is due: a few hours stay silent, a full
    day does not; and it clears when ESO's answer is in."""
    world.eso.fail("/", 503)
    assert world.at(at(2, 17, 0))["behind"] == []
    assert world.at(at(3, 16, 45))["behind"] == []
    out = world.at(at(3, 17, 0))
    (problem,) = behind(out)
    assert "no ESO data 24 h after its download was due (2026-12-02T17:00:00Z)" in problem
    assert "paranal-dimm" in problem and "paranal-mass" in problem and "503" in problem
    assert behind(out, "2026-12-02") == []  # due only now
    world.eso.restore()
    out = world.at(at(3, 17, 15))
    assert world.state(EVENING) == "provisional" and out["behind"] == []


def test_a_night_is_behind_once_its_refetch_is_a_full_day_late(world):
    assert world.at(at(2, 17, 0))["nights"] == PROVISIONAL
    world.eso.fail("/", 503)
    assert behind(world.at(at(5, 17, 0))) == []
    assert behind(world.at(at(6, 16, 45))) == []
    (problem,) = behind(world.at(at(6, 17, 0)))
    assert "still provisional 24 h after its re-fetch was due (2026-12-05T17:00:00Z)" in problem
    assert "paranal-dimm" in problem and "503" in problem


def test_a_closed_night_is_reported_for_a_day(world):
    world.eso.fail("/", 503)
    out = world.at(jan(1, 17, 0))  # nothing ran for a month: closed with no alert before it
    assert world.state(EVENING) == "closed"
    assert any("closed without a final record" in p for p in behind(out))
    assert any("closed" in p for p in behind(world.at(jan(2, 16, 45))))
    assert behind(world.at(jan(2, 17, 0))) == []


def test_a_final_record_that_cannot_be_written_is_behind_at_once(world, monkeypatch):
    world.at(at(2, 17, 0))
    put_final = NightStore.put_final

    def full(self, record):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(NightStore, "put_final", full)
    out = world.at(at(5, 17, 0))
    assert "2026-12-01" not in [n["night"] for n in out["nights"]]
    assert world.state(EVENING) == "provisional"
    (problem,) = behind(out)
    assert "could not be built, written or put back" in problem and "No space left" in problem
    monkeypatch.setattr(NightStore, "put_final", put_final)
    out = world.at(at(5, 17, 15))
    assert {"night": "2026-12-01", "outcome": "final"} in out["nights"] and out["behind"] == []


def test_a_recorded_night_that_cannot_be_put_back_is_behind_and_holds_the_report(world):
    """A final Night is on neither disk any more: it can never come back, every weekly
    report waits for it, and the step says so on every tick."""
    world.at(at(2, 17, 0))
    world.at(at(5, 17, 0))
    (world.paths.paranal.nights / "2026-12-01.json").unlink()
    shutil.rmtree(world.paths.paranal.data / "2026-12-01.zarr")
    for when in (at(5, 17, 15), at(7, 17, 0)):  # (7 December is a Monday: a report is due)
        out = world.at(when)
        (problem,) = behind(out)
        assert "could not be built, written or put back" in problem
        assert "no store on /data" in problem
    assert out["report"] is None and any("the weekly report waits" in e for e in out["errors"])


def test_a_nas_that_does_not_answer_says_nothing_about_what_is_behind(world):
    """The step could not look: the alert is left as it was, neither sent nor cleared."""
    world.nas_error = StorageUnresponsive("probe /data: no answer from the NAS within 30 s")
    assert world.at(at(2, 17, 0))["behind"] is None
    # but a Night a full day late is behind whatever the NAS does
    (problem,) = behind(world.at(at(3, 17, 0)))
    assert "no ESO data 24 h after its download was due" in problem


def test_a_night_first_fetched_after_its_refetch_time_goes_straight_to_final(world):
    out = world.at(at(6, 9, 0))  # the service was down for days
    assert {"night": "2026-12-01", "outcome": "final"} in out["nights"]
    assert (world.paths.paranal.data / "2026-12-01.zarr").is_dir()
    assert (
        json.loads((world.paths.paranal.nights / "2026-12-01.json").read_text())["eso"][
            "paranal-dimm"
        ]["purpose"]
        == "refetch"
    )


def test_a_nas_that_does_not_answer_ends_the_step_and_the_next_tick_goes_on(world):
    world.nas_error = StorageUnresponsive("probe /data: no answer from the NAS within 30 s")
    out = world.at(at(2, 17, 0))
    assert out["nights"] == [] and "no answer from the NAS" in out["errors"][0]
    assert asked(world) == 0  # nothing is fetched that could not be stored
    world.nas_error = None
    assert world.at(at(2, 17, 15))["nights"] == PROVISIONAL


def test_a_nas_that_hangs_while_esos_answer_is_written_ends_the_step(world, monkeypatch):
    """The NAS answers the fetcher's probe and then hangs in the write: the step gives
    up after the NAS timeout, nothing is recorded, and the next tick fetches again."""
    release = threading.Event()
    write_once = eso.write_once

    def hanging(dest, data, *args):
        release.wait(10)
        return write_once(dest, data, *args)

    monkeypatch.setattr(eso, "write_once", hanging)
    world.guard.timeout_s = 0.3
    started = time.monotonic()
    try:
        out = world.at(at(2, 17, 0))
        took = time.monotonic() - started
    finally:
        release.set()
    assert out["nights"] == [] and "no answer from the NAS within 0.3 s" in out["errors"][0]
    assert took < 5 and asked(world) == 1 and world.state(EVENING) is None
    assert world.manifest.conn.execute("SELECT COUNT(*) FROM eso_fetches").fetchone()[0] == 0
    world.guard._hanging[1].join(10)  # the write ends on its own: a file with no row
    monkeypatch.setattr(eso, "write_once", write_once)
    assert world.at(at(2, 17, 15))["nights"] == PROVISIONAL
    record = json.loads((world.paths.paranal.nights / "2026-12-01.json").read_text())
    assert record["eso"]["paranal-dimm"]["file"].endswith("_fetch1_20261202T171500Z.csv")


def test_a_fetch_lock_held_by_another_fetch_is_waited_for_no_longer_than_the_nas(world):
    """A manual fetch hangs on the NAS with the fetch lock held: the tick's step waits
    for the lock no longer than the NAS timeout, asks ESO nothing (an answer it could
    not store would be thrown away), says so, and tries again next tick."""
    world.guard.timeout_s = 0.3
    with open(world.tmp / "state" / "eso-fetch.lock", "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        free = threading.Timer(10, lambda: fcntl.flock(held, fcntl.LOCK_UN))
        free.start()
        started = time.monotonic()
        try:
            out = world.at(at(2, 17, 0))
            took = time.monotonic() - started
        finally:
            free.cancel()
            fcntl.flock(held, fcntl.LOCK_UN)
    assert out["nights"] == [] and len(out["errors"]) == 1
    assert "has held the lock for 0.3 s; ESO was not asked" in out["errors"][0]
    assert took < 5 and asked(world) == 0  # no request whose answer could not be stored
    tries = world.manifest.conn.execute("SELECT COUNT(*) FROM eso_fetch_tries").fetchone()[0]
    assert tries == 0  # nothing was tried, so there is no try to record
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


def test_a_provisional_record_lost_after_its_refetch_time_is_built_again(world):
    """The SSD loses the Night's record after its re-fetch was due, and the re-fetch
    keeps failing: the provisional record comes back from ESO's stored first answer,
    so the panel does not list the Night as waiting and the week's report is written."""
    assert world.at(at(2, 17, 0))["nights"] == PROVISIONAL
    world.eso.fail("/", 503)
    world.at(at(5, 17, 0))  # the re-fetch fails
    path = world.paths.paranal.nights / "2026-12-01.json"
    before = json.loads(path.read_text())
    path.unlink()
    world.at(at(5, 17, 15))
    assert json.loads(path.read_text()) == before and before["status"] == "provisional"
    assert world.state(EVENING) == "provisional"
    waiting = json.loads(world.paths.paranal.panel.read_text())["waiting"]
    assert "2026-12-01" not in [w["night"] for w in waiting]
    out = world.at(at(7, 17, 0))  # a Monday: the week's report is due
    assert out["report"] == "paranal-check-2026-W50.md"
    assert not [e for e in out["errors"] if "the weekly report waits" in e]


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


def test_a_closed_nights_provisional_record_lost_from_the_ssd_is_built_again(world):
    """A closed Night has no copy on /data: its record comes back from ESO's stored
    first answer, it stays closed, and ESO is not asked for it."""
    world.at(at(2, 17, 0))
    world.eso.fail("/", 503)
    world.at(at(5, 17, 0))
    world.at(jan(1, 17, 0))
    assert world.state(EVENING) == "closed"
    on_ssd = world.paths.paranal.nights / "2026-12-01.json"
    provisional = json.loads(on_ssd.read_text())
    on_ssd.unlink()
    before = world.eso.asked().count(("dimm_paranal", "2026-12-01"))
    out = world.at(jan(1, 17, 15))
    assert json.loads(on_ssd.read_text()) == provisional
    assert out["panel"] and world.state(EVENING) == "closed"
    assert world.eso.asked().count(("dimm_paranal", "2026-12-01")) == before
    panel = json.loads(world.paths.paranal.panel.read_text())
    assert {"night": "2026-12-01", "status": "provisional"} in panel["nights"]
    assert "2026-12-01" not in [w["night"] for w in panel["waiting"]]


def test_a_record_that_cannot_be_read_does_not_stop_the_step(world):
    """The SSD's copy of a Night is cut off: the step goes on and reports it, the file
    is set aside, and the next tick builds the record again."""
    world.at(at(2, 17, 0))
    on_ssd = world.paths.paranal.nights / "2026-12-01.json"
    good = json.loads(on_ssd.read_text())
    on_ssd.write_text(on_ssd.read_text()[:500])
    world.paths.paranal.panel.unlink()  # (so this tick reads the records for the panel)
    out = world.at(at(2, 17, 15))
    assert out["nights"] == [] and out["panel"] is False
    (error,) = out["errors"]
    assert error.startswith("2026-12-01: its record on the SSD could not be read")
    assert on_ssd.with_name("2026-12-01.json.unreadable").exists()
    out = world.at(at(2, 17, 30))
    assert out["nights"] == PROVISIONAL and out["panel"] and out["errors"] == []
    assert json.loads(on_ssd.read_text()) == good


def no_links_in(folder: Path, monkeypatch) -> None:
    """Hard links fail in ``folder`` (the ESO files' write-once uses links too)."""
    link = os.link

    def no_links_here(src, dst, **kw):
        if Path(src).parent != folder:
            return link(src, dst, **kw)
        raise PermissionError(1, "Operation not permitted", str(src))

    monkeypatch.setattr(os, "link", no_links_here)


def test_a_record_that_can_be_neither_read_nor_set_aside_is_reported_and_left(world, monkeypatch):
    """The SSD's copy of a Night is cut off and cannot be moved out of the way (no hard
    links here): it is left where it is, the Night is reported as behind, and the other
    Nights and the panel go on."""
    world.at(at(2, 17, 0))
    on_ssd = world.paths.paranal.nights / "2026-12-01.json"
    cut = on_ssd.read_text()[:500]
    on_ssd.write_text(cut)
    no_links_in(on_ssd.parent, monkeypatch)
    out = world.at(at(3, 17, 0))  # the Night of the 2nd is recorded: the panel is rebuilt
    assert {"night": "2026-12-02", "outcome": "provisional"} in out["nights"]
    assert out["panel"] is True
    panel = json.loads(world.paths.paranal.panel.read_text())
    assert panel["last_night"]["night"] == "2026-12-02"
    (error,) = out["errors"]
    assert error.startswith("2026-12-01: its record on the SSD could not be read")
    assert "could not be set aside" in error and "Operation not permitted" in error
    (problem,) = behind(out)
    assert "could not be set aside" in problem
    assert on_ssd.read_text() == cut  # left in place
    assert sorted(p.name for p in on_ssd.parent.iterdir()) == [
        "2026-12-01.json",
        "2026-12-02.json",
    ]
    out = world.at(at(5, 17, 0))  # the Night's final record is its next working copy
    assert {"night": "2026-12-01", "outcome": "final"} in out["nights"]
    assert json.loads(on_ssd.read_text())["status"] == "final"
    assert out["errors"] == [] and behind(out) == []


def test_a_report_waits_while_a_record_can_be_neither_read_nor_set_aside(world, monkeypatch):
    """A report is never replaced, so none is written without a Night whose record on
    the SSD cannot be read or moved out of the way; once the file is taken away, the
    Night is built again and the report follows."""
    for day in (2, 3, 5, 6):
        world.at(at(day, 17, 0))
    assert world.state(dt.date(2026, 12, 5)) == "provisional"
    on_ssd = world.paths.paranal.nights / "2026-12-05.json"
    on_ssd.write_text(on_ssd.read_text()[:500])
    no_links_in(on_ssd.parent, monkeypatch)
    reports = world.paths.paranal.reports
    out = world.at(at(7, 17, 0))  # Monday: the weekly report is due
    assert out["report"] is None and not (reports / "paranal-check-2026-W50.md").exists()
    (waits,) = [e for e in out["errors"] if e.startswith("the weekly report waits")]
    assert "2026-12-05" in waits and "neither be read nor set aside" in waits
    assert behind(out, "2026-12-05") != []
    on_ssd.unlink()  # taken away by hand
    out = world.at(at(7, 17, 15))
    assert {"night": "2026-12-05", "outcome": "provisional"} in out["nights"]
    assert out["report"] == "paranal-check-2026-W50.md"
    assert "| 2026-12-05 | provisional |" in (reports / "paranal-check-2026-W50.md").read_text()


def test_the_panel_lists_a_night_that_waits_while_eso_is_silent(world):
    world.at(at(2, 17, 0))
    world.eso.fail("/", 503)
    out = world.at(at(3, 17, 0))  # the Night of the 2nd is over, and ESO does not answer
    assert out["nights"] == [] and out["panel"]
    panel = json.loads(world.paths.paranal.panel.read_text())
    assert panel["waiting"] == [{"night": "2026-12-02", "reason": "waiting for ESO's answer"}]
    assert panel["waiting_earlier"] == 0
    assert world.at(at(3, 17, 15))["panel"] is False  # the same list: not built again


def test_a_final_store_with_another_record_is_kept_and_recorded_with_its_size_and_hash(world):
    """The tick died between writing a final store and recording it, and ESO's next
    answer differs: the store on /data stands, and the manifest says what it holds."""
    world.at(at(2, 17, 0))
    world.at(at(5, 17, 0))
    kept = json.loads((world.paths.paranal.nights / "2026-12-01.json").read_text())
    with world.manifest.tx() as c:
        c.execute("UPDATE forecast_paranal_nights SET state='provisional', path=NULL, bytes=NULL")
        c.execute("DELETE FROM eso_fetches WHERE fetch_no=2")
    world.eso.answer(EVENING, dimm=dict.fromkeys(DARK, 1.2), mass=dict.fromkeys(DARK, 0.9))
    out = world.at(at(5, 17, 15))
    assert out["nights"] == [{"night": "2026-12-01", "outcome": "final"}]
    assert "a final Night is never replaced" in out["errors"][0]
    row = world.manifest.conn.execute("SELECT * FROM forecast_paranal_nights").fetchone()
    store = world.paths.paranal.data / "2026-12-01.zarr"
    assert (row["state"], row["path"], row["bytes"]) == ("final", str(store), tree_bytes(store))
    assert row["content_sha256"] == content_sha256(kept) and "kept" in row["detail"]
    assert json.loads((world.paths.paranal.nights / "2026-12-01.json").read_text()) == kept
    # behind at once, for a day (nothing more is tried: the store that was there stands)
    (problem,) = behind(out)
    assert "its final store on /data held another record, which was kept" in problem
    assert behind(world.at(at(6, 17, 0))) != [] and behind(world.at(at(6, 17, 15))) == []


def test_the_checks_files_never_hold_a_product_set_back(world):
    """A panel file that cannot be read leaves the set without the check's files."""
    world.at(at(2, 17, 0))
    assert set(files_for_set(world.paths.paranal)) == {"paranal-check.json", "paranal-report.md"}
    world.paths.paranal.panel.unlink()
    world.paths.paranal.panel.mkdir()  # reading it fails
    assert files_for_set(world.paths.paranal) == {}


def test_without_an_eso_fetcher_nothing_is_fetched_or_recorded(world):
    out = world.at(at(2, 17, 0), fetcher=None)
    assert out == {"nights": [], "errors": [], "panel": False, "report": None, "behind": None}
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


def test_a_report_whose_copy_could_not_be_kept_is_written_again_not_lost(world, monkeypatch):
    """The report reaches /data, then the tick fails before its copy for the product
    sets is kept: the week is not marked done, and the next tick finishes it from the
    file on /data."""
    write_atomic, failed = check_module.write_atomic, []

    def failing_once(path, data):
        if path == world.paths.paranal.report and not failed:
            failed.append(path)
            raise OSError("No space left on device")
        return write_atomic(path, data)

    monkeypatch.setattr(check_module, "write_atomic", failing_once)
    out = world.at(at(2, 17, 0))
    assert out["nights"] == PROVISIONAL and out["report"] is None and out["panel"]
    assert "No space left on device" in out["errors"][0]
    on_data = world.paths.paranal.reports / "paranal-check-2026-W49.md"
    written = on_data.read_bytes()
    assert world.at(at(2, 17, 15))["report"] == "paranal-check-2026-W49.md"
    assert on_data.read_bytes() == written == world.paths.paranal.report.read_bytes()
    panel = json.loads(world.paths.paranal.panel.read_text())
    assert panel["report"]["name"] == "paranal-check-2026-W49.md"
    assert world.at(at(2, 17, 30))["report"] is None


def test_the_reports_copy_lost_from_the_ssd_comes_back_from_data(world):
    world.at(at(2, 17, 0))
    report = world.paths.paranal.report.read_bytes()
    world.paths.paranal.report.unlink()
    world.paths.paranal.report_meta.unlink()
    out = world.at(at(2, 17, 15))
    assert out["report"] is None and out["panel"]
    assert world.paths.paranal.report.read_bytes() == report
    panel = json.loads(world.paths.paranal.panel.read_text())
    assert panel["report"] == {
        "file": "paranal-report.md",
        "name": "paranal-check-2026-W49.md",
        "written_at": "2026-12-02T17:00:00Z",
    }


# -- astro forecast paranal-report ---------------------------------------------------------


@pytest.fixture
def ct(world, monkeypatch):
    """The command's arguments on the world's folders, in a clean checkout."""
    monkeypatch.setenv("ASTRO_DATA_ROOT", str(world.tmp / "data"))
    monkeypatch.setenv("ASTRO_STAGING", str(world.tmp / "staging"))
    monkeypatch.setenv("ASTRO_STATE_DIR", str(world.tmp / "state"))
    clean = {"commit": "b" * 40, "dirty": False}
    monkeypatch.setattr("astroseeing.forecast.tick.git_state", lambda: clean)
    return ["--settings", str(world.tmp / "config" / "forecast.yaml")]


def test_a_report_waits_until_every_recorded_night_is_back_on_the_ssd(
    world, ct, capsys, monkeypatch
):
    """The SSD lost its copies and the tick puts back one final Night a tick: neither
    the weekly report nor the command writes a report that leaves a Night out, because
    a report is never replaced."""
    monkeypatch.setattr(check_module, "RESTORE_PER_TICK", 1)
    for day in (2, 3, 5, 6):
        world.at(at(day, 17, 0))
    assert world.state(EVENING) == "final" and world.state(dt.date(2026, 12, 2)) == "final"
    for copy in world.paths.paranal.nights.glob("*.json"):
        copy.unlink()
    reports = world.paths.paranal.reports
    out = world.at(at(7, 17, 0))  # Monday: the weekly report is due
    assert out["report"] is None and not (reports / "paranal-check-2026-W50.md").exists()
    (waits,) = [e for e in out["errors"] if e.startswith("the weekly report waits")]
    assert "1 recorded Night(s), 2026-12-01 to 2026-12-01, have no record on the SSD" in waits
    code = cli.main(["forecast", "paranal-report", *ct, "--now", "2026-12-07T17:05:00Z"])
    assert code == 1 and "have no record on the SSD yet" in capsys.readouterr().err
    assert not (reports / "paranal-check-20261207T170500Z.md").exists()
    assert world.at(at(7, 17, 15))["report"] == "paranal-check-2026-W50.md"
    text = (reports / "paranal-check-2026-W50.md").read_text()
    assert "| 2026-12-01 | final |" in text and "| 2026-12-02 | final |" in text


def test_paranal_report_refuses_a_checkout_that_is_not_clean(world, ct, capsys, monkeypatch):
    """As the tick does: a report on /data is never replaced, so none names an unknown
    or changed writer."""
    world.at(at(2, 17, 0))
    for state in ({"commit": "b" * 40, "dirty": True}, {"commit": None, "dirty": None}):
        monkeypatch.setattr("astroseeing.forecast.tick.git_state", lambda state=state: state)
        code = cli.main(["forecast", "paranal-report", *ct, "--now", "2026-12-03T09:30:00Z"])
        assert code == 1 and "only from a clean git checkout" in capsys.readouterr().err
    assert [p.name for p in world.paths.paranal.reports.iterdir()] == ["paranal-check-2026-W49.md"]


def test_paranal_report_writes_a_report_now_and_the_panel_links_it(world, ct, capsys):
    world.at(at(2, 17, 0))
    code = cli.main(["forecast", "paranal-report", *ct, "--now", "2026-12-03T09:30:00Z"])
    out = capsys.readouterr().out.strip()
    path = world.paths.paranal.reports / "paranal-check-20261203T093000Z.md"
    assert code == 0 and out == str(path)
    text = path.read_text()
    assert text.startswith("# Paranal check: weekly report\n")
    assert "Written 2026-12-03T09:30:00Z" in text
    assert f"Written by commit `{'b' * 40}` (astroseeing " in text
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
