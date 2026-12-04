"""The Paranal check end to end (F1 spec Module 9; ticket #69; D54, D90): the tick with
a fake clock, a fake ESO archive through the shared ESO fetcher, and fake forecast
servers. ``/data`` and the SSD are temp folders.

The Night is that of 1 December 2026 at Paranal: sunset 23:17 UTC, dark time 01:00 to
08:00 UTC, the Night over at 16:41:37 UTC on the 2nd. GFS's 18z run and IFS's 12z run
are in before sunset; GFS's 00z run of the 2nd comes after it.
"""

from __future__ import annotations

import datetime as dt
import json

import pytest
from paranal_tick_world import ParanalWorld
from paranal_world import DARK, EVENING, UTC

from astroseeing.forecast.schemas import validate


def at(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=UTC)


PUBLISH = [
    (at(1, 19, 45), "ifs", at(1, 12)),
    (at(1, 21, 45), "gfs", at(1, 18)),
    (at(2, 3, 45), "gfs", at(2, 0)),
]
FIRST = {"dimm": dict.fromkeys(DARK, 1.0), "mass": dict.fromkeys(DARK, 0.7)}
#: Three days later ESO's answer has changed a little (and MASS has lost an hour).
AGAIN = {"dimm": dict.fromkeys(DARK, 1.05), "mass": dict.fromkeys(DARK[:-1], 0.75)}


def tree(path) -> dict:
    return {
        str(p.relative_to(path)): (p.stat().st_mtime_ns, p.stat().st_size)
        for p in sorted(path.rglob("*"))
        if p.is_file()
    }


@pytest.fixture(scope="module")
def world(tmp_path_factory, ephemeris):
    """The forecast runs fetched and the Night over: every test below starts from the
    tick before the first ESO fetch is due."""
    w = ParanalWorld(tmp_path_factory.mktemp("paranal"), ephemeris, PUBLISH)
    for when in (at(1, 19, 45), at(1, 21, 45), at(2, 3, 45), at(2, 16, 45)):
        report = w.at(when)
        assert report.skipped is None, report.skipped
    yield w
    w.close()


def test_the_night_goes_from_provisional_to_a_final_table_written_once(world):
    w = world
    data = w.paths.data / "paranal-check"
    nights = w.paths.products / "paranal-check" / "nights"

    # -- before 17:00 UTC nothing is asked of ESO, though the Night ended at 16:41
    assert w.eso.asked() == [] and "paranal_check" not in w.latest()
    run_file = next((w.paths.places / "paranal").glob("*/gfs-20261201T18Z.json"))
    stored = json.loads(run_file.read_text())
    cn2 = stored["steps"][9]["cn2"]
    assert cn2["osborn_sarazin"]["seeing_total_relocated_arcsec"] > 0  # the relocation series
    assert stored["meta"]["relocation"] == {
        "osborn_sarazin": "os2018",
        "tatarskii": "our_extension",
    }

    # -- 17:00 UTC, the morning after: one query per table, the Night provisional on the SSD
    w.eso.answer(EVENING, **FIRST)
    report = w.at(at(2, 17, 0))
    assert sorted(w.eso.asked()) == [
        ("dimm_paranal", "2026-12-01"),
        ("mass_paranal", "2026-12-01"),
    ]
    assert report.paranal["nights"] == [{"night": "2026-12-01", "outcome": "provisional"}]
    record = json.loads((nights / "2026-12-01.json").read_text())
    assert record["status"] == "provisional"
    assert list(data.glob("*.zarr")) == []  # no table on /data yet
    raw = sorted(p.name for p in (w.tmp / "data/validation/eso-asm").rglob("*.csv"))
    assert raw == [
        "paranal-dimm_night-2026-12-01_fetch1_20261202T170000Z.csv",
        "paranal-mass_night-2026-12-01_fetch1_20261202T170000Z.csv",
    ]
    # the primary runs: the newest of each family in before sunset, never the 00z run
    assert record["primary"]["gfs"]["run_time"] == "2026-12-01T18:00:00Z"
    assert record["primary"]["ifs"]["run_time"] == "2026-12-01T12:00:00Z"
    assert set(record["runs"]) == {"gfs-20261201T18Z", "gfs-20261202T00Z", "ifs-20261201T12Z"}
    free = record["matched"]["gfs"]["osborn_sarazin"]["series"]["free_atmosphere"]
    assert free["status"] == "scored" and sum(x is not None for x in free["forecast"]) == 8
    ifs = record["matched"]["ifs"]["tatarskii"]["series"]["total_relocated"]
    assert ifs["status"] == "scored" and sum(x is not None for x in ifs["forecast"]) == 2

    # -- the next tick's product set carries the panel's file, and says provisional
    assert w.at(at(2, 17, 15)).published
    assert w.latest()["paranal_check"] == {"file": "paranal-check.json"}
    validate(w.latest(), "f1-latest/1")
    panel = w.panel()
    validate(panel, "f1-paranal-check/1")
    assert panel["last_night"]["night"] == "2026-12-01"
    assert panel["last_night"]["status"] == "provisional"
    assert {row["intervals"] for row in panel["statistics"]["rows"]} == {
        "n too small for intervals"
    }
    # the week's report was written with the first record, and the panel links its copy
    assert report.paranal["report"] == "paranal-check-2026-W49.md"
    on_data = (data / "reports" / "paranal-check-2026-W49.md").read_bytes()
    assert panel["report"]["file"] == "paranal-report.md"
    assert w.set_file("paranal-report.md") == on_data
    assert b"# Paranal check: weekly report" in on_data and b"uncalibrated" in on_data
    assert len(w.eso.asked()) == 2  # asked once: a later tick does not ask again

    # -- two days later: the Night stays provisional and ESO is not asked for it again;
    #    the Nights after it get their own first fetch (ESO has no rows for them here)
    report = w.at(at(4, 17, 0))
    assert report.paranal["nights"] == [
        {"night": "2026-12-02", "outcome": "provisional"},
        {"night": "2026-12-03", "outcome": "provisional"},
    ]
    assert [night for _, night in w.eso.asked()].count("2026-12-01") == 2
    assert json.loads((nights / "2026-12-01.json").read_text()) == record
    assert not (data / "2026-12-01.zarr").exists()

    # -- three days after the first fetch: the re-fetch, as a second, separately named file.
    #    By now the runs' UTC days have moved from the SSD to their stores on /data
    assert not (w.paths.places / "paranal" / "2026-12-01").exists()
    assert (w.paths.place_days / "paranal" / "2026-12-01.zarr").is_dir()
    w.eso.answer(EVENING, **AGAIN)
    report = w.at(at(5, 17, 0))
    assert [night for _, night in w.eso.asked()].count("2026-12-01") == 4
    assert {"night": "2026-12-01", "outcome": "final"} in report.paranal["nights"]
    eso_files = (w.tmp / "data/validation/eso-asm").rglob("*night-2026-12-01*")
    raw = sorted(p.name for p in eso_files)
    assert raw == [
        "paranal-dimm_night-2026-12-01_fetch1_20261202T170000Z.csv",
        "paranal-dimm_night-2026-12-01_fetch2_20261205T170000Z.csv",
        "paranal-mass_night-2026-12-01_fetch1_20261202T170000Z.csv",
        "paranal-mass_night-2026-12-01_fetch2_20261205T170000Z.csv",
    ]
    store = data / "2026-12-01.zarr"
    assert store.is_dir()
    final = json.loads((nights / "2026-12-01.json").read_text())  # replaced the provisional one
    assert final["status"] == "final"
    assert final["eso"]["paranal-mass"]["fetch_no"] == 2
    assert final["eso"]["paranal-mass"]["file"].endswith("fetch2_20261205T170000Z.csv")
    free = final["matched"]["gfs"]["osborn_sarazin"]["series"]["free_atmosphere"]
    k = final["hours"].index("2026-12-02T03:00:00Z")
    assert free["eso"][k] == pytest.approx(0.75)  # the re-fetched value
    assert sum(x is not None for x in free["forecast"]) == 7  # MASS lost 08:00
    assert free["reason"][final["hours"].index("2026-12-02T08:00:00Z")] == "monitor_off"
    # the forecast side is the same runs as the provisional record's, value for value
    assert final["primary"] == record["primary"]
    assert final["runs"] == record["runs"]
    assert final["provenance"]["commit"] == "a" * 40
    assert final["provenance"]["config_hash"] == w.settings.config_hash
    assert set(final["provenance"]["eso_sha256"]) == {"paranal-dimm", "paranal-mass"}
    row = w.manifest.conn.execute(
        "SELECT * FROM forecast_paranal_nights WHERE night='2026-12-01'"
    ).fetchone()
    assert row["state"] == "final" and row["path"] == str(store)

    # -- the next set's panel has the Night as final
    w.at(at(5, 17, 15))
    by_night = {n["night"]: n["status"] for n in w.panel()["nights"]}
    assert by_night["2026-12-01"] == "final" and by_night["2026-12-04"] == "provisional"

    # -- a second run changes nothing: no request, no write on /data or the SSD, and
    #    the same panel file in the next set
    asked, panel = len(w.eso.asked()), w.set_file("paranal-check.json")
    on_data, on_ssd = tree(w.tmp / "data"), tree(w.paths.products / "paranal-check")
    report = w.at(at(5, 17, 30))
    assert len(w.eso.asked()) == asked
    assert tree(w.tmp / "data") == on_data
    assert tree(w.paths.products / "paranal-check") == on_ssd
    assert w.set_file("paranal-check.json") == panel
    assert report.paranal == {
        "nights": [], "errors": [], "panel": False, "report": None, "behind": [],
    }  # fmt: skip


def paranal_alerts(world) -> list[tuple[str, str]]:
    return [(title, priority) for title, priority, _ in world.alerts if "Paranal" in title]


def test_the_paranal_check_alerts_once_when_it_is_a_day_behind_and_once_when_it_clears(
    tmp_path, ephemeris
):
    """ESO is down from the afternoon the Night is due. A few hours are silent; a full
    day later one alert goes to the phone, however many ticks it lasts; when ESO's
    answer is in, one clear (D90 item 15; the sixth alert, D54 item 11)."""
    w = ParanalWorld(tmp_path, ephemeris, PUBLISH[:2])
    try:
        for when in (at(1, 19, 45), at(1, 21, 45), at(2, 16, 45)):
            assert w.at(when).skipped is None
        w.eso.answer(EVENING, **FIRST)
        w.eso.fail("/", 503)
        for when in (at(2, 17, 0), at(2, 21, 0), at(3, 16, 45)):
            assert w.at(when).paranal["behind"] == []
        assert paranal_alerts(w) == []
        report = w.at(at(3, 17, 0))
        assert [b["night"] for b in report.paranal["behind"]] == ["2026-12-01"]
        w.at(at(3, 17, 15))
        assert paranal_alerts(w) == [("astro-seeing: Paranal check behind", "high")]
        message = next(m for title, _, m in w.alerts if "Paranal" in title)
        assert "Night of 2026-12-01: no ESO data 24 h after its download was due" in message
        assert "paranal-dimm" in message and "503" in message
        w.eso.restore()
        report = w.at(at(3, 17, 30))
        assert {"night": "2026-12-01", "outcome": "provisional"} in report.paranal["nights"]
        w.at(at(3, 17, 45))
        assert paranal_alerts(w) == [
            ("astro-seeing: Paranal check behind", "high"),
            ("astro-seeing: Paranal check behind cleared", "default"),
        ]
    finally:
        w.close()
