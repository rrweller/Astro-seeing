"""The fetch budget through the whole tick (ticket #159, D132): a slow host can't hold
a tick past its 15 minutes.

Each tick starts a step only before two deadlines: ``run_rules.tick_fetch_budget_s``
from the tick's start and ``run_rules.model_fetch_budget_s`` from when it reaches the
model. A run is fetched over as many ticks as it needs and processed once, when every
step has had a try. The fake hosts' request counts are the fake clock: one second a
request, so "a slow host" needs no real waiting.
"""

from __future__ import annotations

import datetime as dt
import itertools
import json

import pytest

from astroseeing.forecast.settings import load_settings
from astroseeing.forecast.sources import Deadline, FetchResult, RunRef
from astroseeing.forecast.sources.gfs import FILTERS
from astroseeing.forecast.verify import ForecastRecords

from forecast_samples import SAMPLE_RUN, SAMPLES, retime_samples
from forecast_world import DAY, PUBLISHED, World
from icon_eu_samples import IconWorld

MIN = dt.timedelta(minutes=1)
TICK = 15 * MIN
START = PUBLISHED + 5 * MIN  # 09:45, the first tick after the 06z run is out


def slow_world(tmp_path, ephemeris, budget_s: float, **edits) -> World:
    """The GFS world with a host that takes one second a request (on the fake clock) and
    a per-model budget of ``budget_s``: each tick starts steps for ``budget_s`` seconds,
    two requests a step."""
    w = World(
        tmp_path, ephemeris, settings_edits={"run_rules.model_fetch_budget_s": budget_s, **edits}
    )
    w.fetch_clock = lambda: float(len(w.server.requests))
    return w


def gets(server) -> int:
    return sum(r.method == "GET" for r in server.requests)


def tries(w: World, hour: int = 6) -> dict[int, list]:
    return ForecastRecords(w.manifest).tries(w.run(hour)["id"])


def test_a_slow_run_is_fetched_over_several_ticks_and_processed_once(tmp_path, ephemeris):
    w = slow_world(tmp_path, ephemeris, budget_s=10)
    try:
        t, reports, per_tick = START, [], []
        while not reports or w.run(6)["state"] != "processed":
            before = gets(w.server)
            reports.append(w.at(t))
            per_tick.append(gets(w.server) - before)
            if len(reports) == 1:
                # five steps begun in the 10 s (two requests a step); the rest untouched:
                # no try recorded, nothing processed or shown yet
                assert per_tick[0] == 10 and sorted(tries(w)) == [0, 1, 2, 3, 4]
                assert w.run(6)["state"] == "fetching" and reports[0].runs == []
                assert "run_id" not in json.dumps(w.place_file()["hours"])
            t += TICK
            assert len(reports) < 20

        # 49 steps at five a tick: ten ticks, each within the budget plus one step
        assert len(reports) == 10 and per_tick == [10] * 9 + [8]
        assert all(r.skipped is None and r.set_id is not None for r in reports)
        # processed once, in the last tick
        assert [r["state"] for rep in reports for r in rep.runs] == ["processed"]
        run = w.run(6)
        assert run["attempts"] == 10  # one per tick that fetched (no new column, D132)
        assert {s: len(ts) for s, ts in tries(w).items()} == dict.fromkeys(range(49), 1)
        # the same files, bytes and seconds as a fetch in one tick: every file once
        files = w.manifest.conn.execute("SELECT * FROM forecast_files").fetchall()
        sample_bytes = sum(f.stat().st_size for f in w.folder.glob("*.grb2"))
        assert len(files) == len({f["path"] for f in files}) == 98
        assert run["bytes"] == sum(f["bytes"] for f in files) == sample_bytes
        assert run["download_seconds"] == pytest.approx(sum(f["seconds"] for f in files))
        assert all(f["raw_deleted_at"] for f in files)
        assert json.loads(run["steps_verified"]) == {str(s): "ok" for s in range(49)}
    finally:
        w.close()


def test_a_fast_host_still_fetches_a_gfs_run_in_one_tick(tmp_path, ephemeris):
    """The real budgets: 98 requests (one second each on this clock) fit in 240 s."""
    w = World(tmp_path, ephemeris)
    w.fetch_clock = lambda: float(len(w.server.requests))
    assert w.settings.run_rules.model_fetch_budget_s == 240
    try:
        report = w.at(START)
        run = w.run(6)
        assert run["state"] == "processed" and run["attempts"] == 1
        assert [r["state"] for r in report.runs] == ["processed"]
    finally:
        w.close()


def test_a_failing_step_still_gets_its_tries_and_the_run_is_processed_without_waiting(
    tmp_path, ephemeris
):
    """Step 2 always fails. Ticks every 20 s, 20 steps a tick: the run is processed as
    partial once every step has a try (the third tick, before step 2's second try is
    due), then step 2 is retried a minute apart, five times in all, as before."""
    w = slow_world(tmp_path, ephemeris, budget_s=40)
    w.server.fail(FILTERS["pgrb2"], status=503, contains="file=gfs.t06z.pgrb2.0p25.f002")
    every = dt.timedelta(seconds=20)
    try:
        for k in range(2):
            w.at(START + k * every)
            assert w.run(6)["state"] == "fetching"  # steps still untried: not processed
        report = w.at(START + 2 * every)
        assert [r["state"] for r in report.runs] == ["partial"]
        assert len(tries(w)[2]) == 1 and set(tries(w)) == set(range(49))
        verified = json.loads(w.run(6)["steps_verified"])
        assert verified["2"].startswith("not fetched: try 1 of 5 failed")
        assert sum(v == "ok" for v in verified.values()) == 48

        t = START + 3 * every
        while t <= START + 10 * MIN:
            w.at(t)
            t += every
        step2 = tries(w)[2]
        assert len(step2) == 5
        assert all((b.at - a.at) >= MIN for a, b in itertools.pairwise(step2))
        run = w.run(6)
        assert run["state"] == "partial"
        assert json.loads(run["steps_verified"])["2"].startswith("not fetched: 5 tries failed")
        assert not any(w.paths.root.rglob("*.grb2"))  # final: raw files deleted
    finally:
        w.close()


def test_a_run_given_up_part_way_through_its_slices_is_abandoned_as_before(tmp_path, ephemeris):
    """GFS under ICON-EU's settings (24 h online, no fallback): five steps come in at
    09:45, then the CT is off until 02:00 the next day, 4 h before the window ends."""
    icon = load_settings().models["icon_eu"]
    w = slow_world(
        tmp_path,
        ephemeris,
        budget_s=10,
        **{"models.gfs.online_window_h": icon.online_window_h, "models.gfs.hosts.fallback": None},
    )
    try:
        w.at(START)
        assert len(list(w.paths.root.rglob("*.grb2"))) == 10
        report = w.at(DAY + dt.timedelta(days=1, hours=2))
        why = "4 h before the end of the source's 24 h online window (2026-11-27T02:00Z)"
        assert [(r["state"], r["error"]) for r in report.runs] == [
            ("abandoned", f"abandoned: {why}")
        ]
        run = w.run(6)
        assert run["state"] == "abandoned" and run["last_error"] == f"abandoned: {why}"
        verified = json.loads(run["steps_verified"])
        assert verified["0"] == f"abandoned ({why}): fetched, not yet processed"
        assert verified["5"] == f"abandoned ({why}): not tried yet"
        assert not any(w.paths.root.rglob("*.grb2"))  # raw files deleted
        files = w.manifest.conn.execute("SELECT * FROM forecast_files").fetchall()
        assert len(files) == 10 and all(f["raw_deleted_at"] for f in files)
        # it stored nothing, so the page shows no GFS run, as for any such abandoned run
        assert "gfs" not in w.latest()["runs"]
    finally:
        w.close()


def test_the_shared_tick_budget_runs_from_the_ticks_start(tmp_path, ephemeris):
    """``tick_fetch_budget_s`` counts from the tick's start, so the publish check's two
    index requests (two seconds here) come off it: with both budgets at 10 s, steps
    start at 2, 4, 6 and 8 s, four steps instead of the five a model budget alone gives."""
    w = slow_world(tmp_path, ephemeris, budget_s=10, **{"run_rules.tick_fetch_budget_s": 10,
                   "run_rules.area_fetch_reserve_s": 0})  # fmt: skip
    try:
        w.at(START)
        assert sorted(tries(w)) == [0, 1, 2, 3]
        assert sum(r.method == "HEAD" for r in w.server.requests) == 2
    finally:
        w.close()


def test_a_tick_whose_budget_is_gone_records_no_attempt_and_no_try(tmp_path, ephemeris):
    """Ticket #159 item 2: the publish check alone uses up a 1 s budget, so the run is
    seen but nothing is fetched: no try, no attempt, and the next tick starts it."""
    w = slow_world(tmp_path, ephemeris, budget_s=1, **{"run_rules.tick_fetch_budget_s": 1,
                   "run_rules.area_fetch_reserve_s": 0})  # fmt: skip
    try:
        w.at(START)
        run = w.run(6)
        assert run["state"] == "seen" and run["attempts"] == 0 and tries(w) == {}
        assert gets(w.server) == 0
    finally:
        w.close()


class StartsNothing:
    """GFS whose fetch finds the deadline passed before its first step (as when ICON-EU's
    run files use up the budget): every step comes back not reached."""

    def __init__(self, gfs):
        self.gfs, self.model, self.credit = gfs, gfs.model, gfs.credit

    def latest_published(self, now):
        return self.gfs.latest_published(now)

    def on_fallback(self):
        return self.gfs.on_fallback()

    def fetch(self, run, area, steps_h, dest_dir, deadline=None, have=()):
        return FetchResult(run, area.id, dest_dir, (), tuple(steps_h), {}, tuple(steps_h))

    def read(self, fetched):
        return self.gfs.read(fetched)


def test_a_fetch_that_starts_no_step_counts_no_attempt(tmp_path, ephemeris):
    w = World(tmp_path, ephemeris)
    w.adapters = lambda: {"gfs": StartsNothing(w.gfs)}
    try:
        w.at(START)
        run = w.run(6)
        assert run["state"] == "seen" and run["attempts"] == 0 and tries(w) == {}
    finally:
        w.close()


def test_the_older_open_run_is_finished_first_so_neither_is_abandoned(tmp_path, ephemeris):
    """Ticket #163 item 4 (D133): a model's open runs are worked oldest first. The 00z run
    gets five steps at 03:45; from 09:45 the 06z run is out too, and the 00z run takes
    each tick's budget until it is processed; then the 06z run is fetched. Newest first
    (D132) left the old run waiting until the new one completed, then abandoned it, which
    restarts F1's 28-night count (D92 item 2.5; three such runs on 2026-12-09)."""
    run00 = RunRef("gfs", DAY)
    publish = [
        (DAY + dt.timedelta(hours=3, minutes=40), run00, retime_samples(tmp_path / "s00", 0)),
        (PUBLISHED, SAMPLE_RUN, SAMPLES / "box1deg"),
    ]
    w = World(tmp_path / "w", ephemeris, publish=publish,
              settings_edits={"run_rules.model_fetch_budget_s": 10})  # fmt: skip
    w.fetch_clock = lambda: float(len(w.server.requests))
    try:
        w.at(DAY + dt.timedelta(hours=3, minutes=45))
        assert sorted(tries(w, 0)) == [0, 1, 2, 3, 4]
        t, states = START, []
        for _ in range(30):
            states += [(r["run_time"][11:13], r["state"]) for r in w.at(t).runs]
            if w.run(6)["state"] == "processed":
                break
            if w.run(0)["state"] != "processed":
                assert tries(w, 6) == {}  # untouched while the 00z run is sliced
            t += TICK
        assert states == [("00", "processed"), ("06", "processed")]
        assert {s: len(ts) for s, ts in tries(w, 0).items()} == dict.fromkeys(range(49), 1)
    finally:
        w.close()


def test_a_run_whose_steps_all_failed_is_not_processed_after_each_retry_slice(tmp_path, ephemeris):
    """Ticket #163 item 2 (D133), the 2026-12-09 06z case: one tick tries every step and
    all fail (there, a timeout on a run file); the retries then come in slices of five
    steps a tick. The run is processed once, in the tick that reaches its last ready
    step, not as partial after every slice (22 times on 2026-12-09, ~1-2 min each)."""
    w = slow_world(tmp_path, ephemeris, budget_s=10)
    w.server.fail(FILTERS["pgrb2"], status=503)
    try:
        w.fetch_clock = lambda: 0.0  # the first tick: every step tried, all fail
        w.at(START)
        assert set(tries(w)) == set(range(49)) and all(ts[0].error for ts in tries(w).values())
        assert w.run(6)["state"] == "fetching"
        w.server.restore()
        w.fetch_clock = lambda: float(len(w.server.requests))
        t, states = START + TICK, []
        for _ in range(15):
            states += [r["state"] for r in w.at(t).runs]
            if w.run(6)["state"] == "processed":
                break
            assert w.run(6)["state"] == "fetching", states
            t += TICK
        assert states == ["processed"]
        assert json.loads(w.run(6)["steps_verified"]) == {str(s): "ok" for s in range(49)}
    finally:
        w.close()


def test_steps_fetched_in_earlier_slices_are_processed_when_the_last_slice_fails(
    tmp_path, ephemeris
):
    """Ticket #163 item 2 (D133), from review: every step fails once; the next tick
    fetches 48 of them and leaves step 48 for later; the tick after tries step 48 and it
    fails. The 48 steps fetched earlier are processed then, as partial, without waiting
    an hour for step 48's last try: processing goes by the steps fetched and not yet
    processed, not only by the steps fetched in this tick."""
    w = slow_world(tmp_path, ephemeris, budget_s=96)
    w.server.fail(FILTERS["pgrb2"], status=503)
    try:
        w.fetch_clock = lambda: 0.0
        w.at(START)
        w.server.restore()
        w.fetch_clock = lambda: float(len(w.server.requests))
        w.at(START + TICK)
        assert w.run(6)["state"] == "fetching" and len(tries(w)[48]) == 1
        w.server.fail(FILTERS["pgrb2"], status=503, contains="pgrb2.0p25.f048")
        report = w.at(START + 2 * TICK)
        assert [r["state"] for r in report.runs] == ["partial"]
        verified = json.loads(w.run(6)["steps_verified"])
        assert sum(v == "ok" for v in verified.values()) == 48
        assert verified["48"].startswith("not fetched: try 2 of 5 failed")
    finally:
        w.close()


@pytest.mark.parametrize(("reserve_s", "steps"), [(0, []), (6, [0])])
def test_an_area_gets_its_reserve_from_when_the_tick_reaches_it(
    tmp_path, ephemeris, reserve_s, steps
):
    """Ticket #163 item 3 (D133): the publish check (two requests, 2 s on this clock) uses
    up the whole 2 s shared budget, so alone the tick starts nothing. With a 6 s reserve
    the area may start downloads until 6 s after the tick reached it; the model's own 2 s
    budget from when it is reached (at 2 s) then lets one step start. On the CT this is
    what keeps Paranal, the last area, from being starved for a whole run (IFS paranal
    00z, 2026-12-09: 17 ticks with nothing, then abandoned)."""
    w = slow_world(tmp_path, ephemeris, budget_s=2, **{"run_rules.tick_fetch_budget_s": 2,
                   "run_rules.area_fetch_reserve_s": reserve_s})  # fmt: skip
    try:
        w.at(START)
        assert sorted(tries(w)) == steps
    finally:
        w.close()


def test_an_earlier_area_stops_early_to_leave_the_reserve_to_those_after_it():
    """Known answer for ``Deadline.for_area``: tick deadline at 480 s, reserve 120 s."""
    now = [10.0]
    tick = Deadline(480.0, lambda: now[0])
    assert tick.for_area(120, areas_after=1).at == 360.0  # Kongsberg, Paranal after it
    assert tick.for_area(120, areas_after=0).at == 480.0  # Paranal, last
    now[0] = 600.0  # Paranal reached after the shared budget is gone
    assert tick.for_area(120, areas_after=0).at == 720.0
    assert tick.for_area(0, areas_after=0).passed()  # no reserve: gone, as before (D132)


@pytest.mark.slow  # ~1 min: the 5197 files of an ICON-EU run from the fake DWD
def test_a_slow_icon_eu_run_takes_several_ticks_each_within_the_budget(tmp_path, ephemeris):
    """Ticket #159's case: ICON-EU at one second a file (DWD at 03:00 UTC served 0.79 s).
    Every tick stays within the budgets plus one step and publishes; the run is
    processed once, with the same files and bytes as a fetch in one tick."""
    w = IconWorld(tmp_path, ephemeris)
    w.fetch_clock = lambda: float(len(w.server.requests) + len(w.dwd.requests))
    rules = w.settings.run_rules
    try:
        t, reports, icon_files = START, [], []
        while not reports or w.runs()[-1]["state"] != "processed":
            before = len([r for r in w.dwd.requests if r.path.endswith(".grib2")])
            reports.append(w.at(t))
            icon_files.append(len([r for r in w.dwd.requests if r.path.endswith(".grib2")])
                              - before)  # fmt: skip
            t += TICK
            assert len(reports) < 40

        runs = {r["model"]: r for r in w.runs()}
        icon = runs["icon_eu"]
        assert icon["state"] == "processed" and icon["attempts"] == len(reports) > 1
        # the deadline is checked before each file (ticket #163): one file over, at most
        assert all(n <= rules.model_fetch_budget_s + 1 for n in icon_files), icon_files
        assert all(r.skipped is None and r.set_id is not None for r in reports)
        assert all(r.published for r in reports), [r.published for r in reports]
        states = [r["state"] for rep in reports for r in rep.runs if r["model"] == "icon_eu"]
        assert states == ["processed"]
        files = w.manifest.conn.execute(
            "SELECT * FROM forecast_files WHERE run_id = ?", (icon["id"],)
        ).fetchall()
        assert len(files) == len({f["path"] for f in files}) == sum(icon_files) == 3 + 49 * 106
        assert icon["bytes"] == sum(f["bytes"] for f in files)
        assert icon["download_seconds"] == pytest.approx(sum(f["seconds"] for f in files))
        assert not any(w.paths.root.rglob("*.grib2"))
    finally:
        w.close()
