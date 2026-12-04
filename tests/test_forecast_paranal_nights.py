"""Night records of the Paranal check (ticket #69; D54 items 6 and 9, D90): the record
built from ESO's answers and the stored runs, and where it is kept (provisional on the
SSD, final once on ``/data``, which is a temp folder here)."""

from __future__ import annotations

import datetime as dt
import os

import pytest
from paranal_world import DARK, EVENING, UTC, eso_fetched, stored_run

from astroseeing.forecast.paranal import score
from astroseeing.forecast.paranal.nights import (
    FINAL,
    PROVISIONAL,
    Family,
    NightConflict,
    NightStore,
    build_night,
    lead_pairs,
    matched_nights,
)
from astroseeing.forecast.settings import load_settings
from astroseeing.forecast.store.days import NasGuard
from astroseeing.forecast.tonight.sun import night_start, sun_track

PROVENANCE = {"commit": "c" * 40, "config_hash": "e" * 64, "software": {"astroseeing": "0.1.0"}}
FAMILIES = {"gfs": Family("gfs", "GFS", 1), "ifs": Family("ifs", "IFS", 3)}
CN2 = ("osborn_sarazin", "tatarskii")


def at(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=UTC)


@pytest.fixture(scope="module")
def paranal():
    return load_settings().places["paranal"]


@pytest.fixture(scope="module")
def sun(paranal, ephemeris):
    start = night_start(EVENING, paranal.lon)
    return sun_track(paranal.lat, paranal.lon, start + dt.timedelta(minutes=1), *ephemeris)


def runs():
    return [
        stored_run("gfs", at(1, 12), 1, at(1, 15, 45)),
        stored_run("gfs", at(1, 18), 2, at(1, 21, 45)),  # the primary run: in before sunset
        stored_run("gfs", at(2, 0), 3, at(2, 3, 45), free=0.5),  # after sunset: lead time only
        stored_run("ifs", at(1, 12), 4, at(1, 19, 40), steps_expected=tuple(range(0, 49, 3))),
    ]


def eso(mass_hours=DARK, fetch_no=1, mass=0.7):
    return {
        "paranal-dimm": eso_fetched("paranal-dimm", dict.fromkeys(DARK, 1.0), fetch_no),
        "paranal-mass": eso_fetched("paranal-mass", dict.fromkeys(mass_hours, mass), fetch_no),
    }


def record(sun, paranal, status=PROVISIONAL, **eso_kw):
    return build_night(
        status=status,
        sun=sun,
        place=paranal,
        eso=eso(**eso_kw),
        runs=runs(),
        families=FAMILIES,
        cn2_models=CN2,
        stale_after_h=24.0,
        flag_height_difference_m=50.0,
        provenance=PROVENANCE,
    )


def test_the_december_night_at_paranal_has_dark_time_from_01_to_08_utc(sun):
    # the real case the rules are checked against (Sun below -18° at hh:00)
    assert sun.night == EVENING
    assert at(1, 23, 17) < sun.sunset < at(1, 23, 18)
    dark = tuple(t for t, a in zip(sun.hours, sun.altitude_deg, strict=True) if a < -18.0)
    assert dark == DARK


def test_a_record_pairs_each_familys_primary_run_with_esos_hour_values(sun, paranal):
    r = record(sun, paranal)
    assert r["night"] == "2026-12-01" and r["status"] == "provisional"
    assert [t for t, c in zip(r["hours"], r["counted"], strict=True) if c] == [
        f"2026-12-02T0{h}:00:00Z" for h in range(1, 9)
    ]
    assert r["primary"]["gfs"] == {
        "model": "gfs", "name": "GFS", "step_h": 1, "run": "gfs-20261201T18Z", "run_id": 2,
        "run_time": "2026-12-01T18:00:00Z", "steps_at_sunset": 49, "complete_at_sunset": True,
        "reason": None,
    }  # fmt: skip
    free = r["matched"]["gfs"]["osborn_sarazin"]["series"]["free_atmosphere"]
    k = r["hours"].index("2026-12-02T03:00:00Z")
    assert free["status"] == "scored" and free["hours_with_eso"] == 8
    assert (free["forecast"][k], free["eso_n"][k]) == (0.6, 12)
    assert free["eso"][k] == pytest.approx(0.7, rel=1e-12)  # a median taken in J
    assert free["eso_q1"][k] == free["eso_q3"][k] == free["eso"][k]
    assert free["forecast_median"] == pytest.approx(0.6)
    assert free["eso_median"] == pytest.approx(0.7)
    assert free["reason"].count(None) == 24  # every counted hour matched
    assert free["forecast"][r["hours"].index("2026-12-02T00:00:00Z")] is None  # not counted
    # Tatarskii's values are its own, and the relocated total is against DIMM
    relocated = r["matched"]["gfs"]["tatarskii"]["series"]["total_relocated"]
    assert relocated["eso_table"] == "paranal-dimm"
    assert relocated["forecast"][k] == pytest.approx(1.1 * 0.8 * 1.5)
    assert relocated["eso"][k] == pytest.approx(1.0)


def test_ifs_is_scored_on_its_two_hours_and_its_other_hours_say_off_step(sun, paranal):
    r = record(sun, paranal)
    entry = r["matched"]["ifs"]["osborn_sarazin"]
    free = entry["series"]["free_atmosphere"]
    assert entry["step_h"] == 3 and entry["min_matched_hours"] == 2
    matched = [t[11:13] for t, f in zip(r["hours"], free["forecast"], strict=True) if f is not None]
    assert matched == ["03", "06"] and free["status"] == "scored"
    reasons = [x for x, c in zip(free["reason"], r["counted"], strict=True) if c]
    assert reasons.count("off_step") == 6 and reasons.count(None) == 2


def test_hours_esos_monitor_was_off_are_listed_with_that_reason(sun, paranal):
    r = record(sun, paranal, mass_hours=DARK[:3])  # MASS measured 01:00-03:00 only
    free = r["matched"]["gfs"]["osborn_sarazin"]["series"]["free_atmosphere"]
    assert free["status"] == "too_few_matched_hours" and free["forecast_median"] is None
    assert free["hours_with_eso"] == 3
    assert [x for x in free["reason"] if x] == ["monitor_off"] * 5
    mass = r["eso"]["paranal-mass"]["columns"]["free_atmosphere_seeing"]
    assert [x for x, c in zip(mass["reason"], r["counted"], strict=True) if c].count(None) == 3
    # DIMM ran all night, so the totals are still scored
    assert r["matched"]["gfs"]["osborn_sarazin"]["series"]["total"]["status"] == "scored"


def test_a_record_names_its_runs_esos_files_and_what_built_it(sun, paranal):
    r = record(sun, paranal)
    assert set(r["runs"]) == {
        "gfs-20261201T12Z", "gfs-20261201T18Z", "gfs-20261202T00Z", "ifs-20261201T12Z",
    }  # fmt: skip
    assert r["provenance"]["manifest_run_ids"] == [1, 2, 3, 4]
    assert r["provenance"]["commit"] == "c" * 40 and r["provenance"]["config_hash"] == "e" * 64
    for table in ("paranal-dimm", "paranal-mass"):
        e = r["eso"][table]
        assert r["provenance"]["eso_sha256"][table] == e["sha256"] and len(e["sha256"]) == 64
        assert e["file"] == f"{table}_night-2026-12-01_fetch1.csv" and e["fetch_no"] == 1
    assert r["place"]["height_m"] == 2636.0247 and r["place"]["published_height_m"] == 2635
    assert r["place"]["height_difference_m"] == pytest.approx(1.0247)
    assert r["place"]["height_difference_flagged"] is False
    assert r["rules"]["min_matched_hours_by_step_h"] == {"1": 4, "3": 2}


def test_the_statistics_can_be_taken_from_records_alone(sun, paranal):
    stats = score(matched_nights(record(sun, paranal)))
    s = stats.get("gfs", "osborn_sarazin", "free_atmosphere")
    assert (s.scored_nights, s.hourly.n) == (1, 8)
    assert s.hourly.bias.value == pytest.approx(0.6 - 0.7)
    assert s.unmatched_reasons["off_step"] == 0
    ifs = stats.get("ifs", "osborn_sarazin", "free_atmosphere")
    assert (ifs.hourly.n, ifs.unmatched_reasons["off_step"]) == (2, 6)


def test_lead_time_pairs_come_from_every_run_binned_6_h_at_a_time(sun, paranal):
    pairs = lead_pairs(record(sun, paranal))
    bins = pairs["gfs", "osborn_sarazin", "free_atmosphere"]
    assert len(bins) == 8
    # 00z of 2 Dec (after sunset, never the primary run): leads 1-5 h, then 6-8 h
    # 18z: leads 7-11 h, then 12-14 h.  12z: leads 13-17 h, then 18-20 h.
    assert [len(f) for f, _ in bins] == [5, 3 + 5, 3 + 5, 3, 0, 0, 0, 0]
    assert bins[0][0] == [0.5] * 5 and bins[0][1] == pytest.approx([0.7] * 5)
    ifs = pairs["ifs", "osborn_sarazin", "free_atmosphere"]
    assert [len(f) for f, _ in ifs] == [0, 0, 1, 1, 0, 0, 0, 0]  # 03:00 (15 h), 06:00 (18 h)


@pytest.fixture
def store(tmp_path):
    return NightStore(tmp_path / "ssd", tmp_path / "data", NasGuard(10))


def test_a_provisional_record_is_kept_on_the_ssd_only(sun, paranal, store):
    r = record(sun, paranal)
    store.put_provisional(r)
    assert store.on_ssd() == [EVENING]
    assert store.read(EVENING) == r
    assert not store.data.exists()


def test_the_final_record_is_written_once_to_data_and_replaces_the_provisional(sun, paranal, store):
    store.put_provisional(record(sun, paranal))
    final = record(sun, paranal, status=FINAL, fetch_no=2, mass=0.75)
    result = store.put_final(final)
    assert result.outcome == "written" and result.path == store.data / "2026-12-01.zarr"
    assert store.read(EVENING) == final  # the SSD copy is the final one now
    assert store.read_final(EVENING) == final  # and /data gives the same record back
    before = {p: p.stat().st_mtime_ns for p in result.path.rglob("*") if p.is_file()}
    again = store.put_final(final)
    assert again.outcome == "exists" and again.content_sha256 == result.content_sha256
    assert {p: p.stat().st_mtime_ns for p in result.path.rglob("*") if p.is_file()} == before
    assert not list(store.data.glob(".*"))  # no temp folder left


def test_a_final_night_never_changes(sun, paranal, store):
    final = record(sun, paranal, status=FINAL, fetch_no=2)
    store.put_final(final)
    other = record(sun, paranal, status=FINAL, fetch_no=2, mass=0.9)
    with pytest.raises(NightConflict, match="never replaced"):
        store.put_final(other)
    assert store.read_final(EVENING) == final
    with pytest.raises(ValueError, match="final"):
        store.put_provisional(record(sun, paranal))
    assert store.read(EVENING) == final


def test_the_final_store_is_plain_zarr_v3_with_the_hourly_numbers_in_named_rows(
    sun, paranal, store
):
    import zarr

    final = record(sun, paranal, status=FINAL, fetch_no=2)
    path = store.put_final(final).path
    root = zarr.open_group(str(path), mode="r", zarr_format=3)
    rows = [tuple(v["row"]) for v in root.attrs["values"]]
    k = rows.index(("matched", "gfs", "osborn_sarazin", "series", "free_atmosphere", "forecast"))
    hour = final["hours"].index("2026-12-02T03:00:00Z")
    values = root["hour_values"][...]
    assert values.shape == (len(rows), 24) and values[k, hour] == 0.6
    assert root["hour_values"].metadata.dimension_names == ("quantity", "hour")
    e = rows.index(("eso", "paranal-mass", "columns", "free_atmosphere_seeing", "median"))
    assert values[e, hour] == pytest.approx(0.7)
    reason = [tuple(r) for r in root.attrs["code_rows"]].index(
        ("matched", "ifs", "osborn_sarazin", "series", "free_atmosphere", "reason")
    )
    codes = root.attrs["codes"]
    assert codes[root["hour_codes"][reason, final["hours"].index("2026-12-02T04:00:00Z")]] == (
        "off_step"
    )
    assert root.attrs["record"]["provenance"]["eso_sha256"] == final["provenance"]["eso_sha256"]
    assert root.attrs["hours"] == final["hours"]


def test_a_final_night_lost_from_the_ssd_is_restored_from_data(sun, paranal, store):
    final = record(sun, paranal, status=FINAL, fetch_no=2)
    written = store.put_final(final)
    store.ssd_path(EVENING).unlink()
    assert store.read(EVENING) is None
    back = store.restore(EVENING)
    assert store.read(EVENING) == final
    # and it says what the store on /data holds, for the manifest's row
    assert (back.outcome, back.path) == ("restored", written.path)
    assert (back.bytes, back.content_sha256) == (written.bytes, written.content_sha256)
    assert store.restore(EVENING + dt.timedelta(days=1)) is None


@pytest.mark.parametrize("content", ['{"schema": "paranal-check-night/1", "night"', "[]", "{}"])
def test_a_record_on_the_ssd_that_cannot_be_read_is_set_aside_as_lost(sun, paranal, store, content):
    """A cut-off or foreign file is no record: it is kept under another name, and the
    Night then reads as one the SSD has lost."""
    store.put_provisional(record(sun, paranal))
    store.ssd_path(EVENING).write_text(content)
    assert store.read(EVENING) is None
    assert store.on_ssd() == []
    assert (store.ssd / "2026-12-01.json.unreadable").read_text() == content
    (aside,) = store.set_aside
    assert aside.startswith("2026-12-01: its record on the SSD could not be read")
    store.put_provisional(record(sun, paranal))  # built again, as for a lost record
    assert store.read(EVENING) == record(sun, paranal)


def test_a_second_unreadable_record_is_kept_beside_the_first(sun, paranal, store):
    """Each file set aside is kept under a name of its own, and named with its number."""
    for content in ("first", "second", "third"):
        store.put_provisional(record(sun, paranal))
        store.ssd_path(EVENING).write_text(content)
        assert store.read(EVENING) is None
    kept = {p.name: p.read_text() for p in store.ssd.iterdir()}
    assert kept == {
        "2026-12-01.json.unreadable": "first",
        "2026-12-01.json.unreadable-2": "second",
        "2026-12-01.json.unreadable-3": "third",
    }
    assert len(store.set_aside) == 3
    assert store.set_aside[2].endswith("set aside as 2026-12-01.json.unreadable-3 (3 set aside)")
    assert store.on_ssd() == []


def test_a_file_that_cannot_be_set_aside_is_left_in_place_and_named(
    sun, paranal, store, monkeypatch
):
    """Setting aside fails for another reason than a taken name: the file is no record,
    stays where it is, and the store says which Night is stuck and why."""
    store.put_provisional(record(sun, paranal))
    store.ssd_path(EVENING).write_text("cut off")

    def no_links(src, dst, **kw):
        raise PermissionError(1, "Operation not permitted", str(src))

    monkeypatch.setattr(os, "link", no_links)
    assert store.read(EVENING) is None
    assert store.read(EVENING) is None  # asked twice: still one entry
    assert [p.name for p in store.ssd.iterdir()] == ["2026-12-01.json"]
    assert store.ssd_path(EVENING).read_text() == "cut off"
    assert store.set_aside == []
    (stuck,) = store.stuck.items()
    assert stuck[0] == EVENING and "could not be set aside" in stuck[1]
    assert "Operation not permitted" in stuck[1]
