"""Hand-made pieces of a Paranal check (ticket #69): a December Night at Paranal, stored
runs in the place store's ``forecast-place-run/1`` shape, and ESO answers in ESO's own
CSV layout (``tests/fixtures/eso``), each with enough samples per hour for an hour value.
"""

from __future__ import annotations

import datetime as dt

from astroseeing.forecast.paranal import CheckNight
from astroseeing.forecast.paranal.runs import StoredRun

UTC = dt.UTC
EVENING = dt.date(2026, 12, 1)
#: Paranal's Night of 1 December: its 24 hours run from 17:00 UTC (local mean solar noon
#: is 16:41:37 UTC) and its dark time, the counted hours, is 01:00 to 08:00 UTC.
FIRST_HOUR = dt.datetime(2026, 12, 1, 17, tzinfo=UTC)
SUNSET = dt.datetime(2026, 12, 1, 23, 17, tzinfo=UTC)
DARK = tuple(dt.datetime(2026, 12, 2, h, tzinfo=UTC) for h in range(1, 9))


def check_night(evening: dt.date = EVENING) -> CheckNight:
    shift = evening - EVENING
    hours = tuple(FIRST_HOUR + shift + dt.timedelta(hours=k) for k in range(24))
    dark = {t + shift for t in DARK}
    return CheckNight(evening, hours, tuple(t in dark for t in hours))


def text(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def step_doc(run_time: dt.datetime, step: int, free: float = 0.6, total: float = 0.8) -> dict:
    """One stored step, with seeing values that say which run and step they are from."""

    def cn2(scale: float) -> dict:
        j_total, j_free = 4e-13 * scale, 3e-13 * scale
        return {
            "j_total": j_total,
            "j_free": j_free,
            "hbar_m": 5000.0 + step,
            "seeing_total_arcsec": total * scale,
            "seeing_free_arcsec": free * scale,
            "j_total_relocated": 5e-13 * scale,
            "seeing_total_relocated_arcsec": 1.1 * total * scale,
        }

    return {
        "step": step,
        "valid_time": text(run_time + dt.timedelta(hours=step)),
        "cn2": {"osborn_sarazin": cn2(1.0), "tatarskii": cn2(1.5)},
    }


def run_doc(
    model: str,
    run_time: dt.datetime,
    run_id: int,
    steps_expected: tuple[int, ...] = tuple(range(49)),
    stored: tuple[int, ...] | None = None,
    free: float = 0.6,
) -> dict:
    stored = steps_expected if stored is None else stored
    return {
        "schema": "forecast-place-run/1",
        "place": "paranal",
        "model": model,
        "run_id": run_id,
        "run_time": text(run_time),
        "meta": {
            "name": model.upper(),
            "family": model,
            "regional": False,
            "level_count": 33,
            "observer_height_m": 2636.0247,
            "model_ground_m": 2100.0,
            "relocation": {"osborn_sarazin": "os2018", "tatarskii": "our_extension"},
        },
        "steps_expected": list(steps_expected),
        "missing_steps": {},
        "steps": [step_doc(run_time, s, free=free) for s in stored],
    }


def stored_run(
    model: str,
    run_time: dt.datetime,
    run_id: int,
    fetched: dt.datetime | dict[int, dt.datetime],
    **kwargs,
) -> StoredRun:
    """A stored run whose steps were all fetched at ``fetched`` (or each at its own time)."""
    doc = run_doc(model, run_time, run_id, **kwargs)
    at = fetched if isinstance(fetched, dict) else {s["step"]: fetched for s in doc["steps"]}
    return StoredRun(doc, at)


# -- ESO's answers, in its CSV layout ------------------------------------------------------

DIMM_HEADER = 'Date time,DIMM Seeing ["],Airmass'
MASS_HEADER = (
    'Date time,Free Atmosphere Seeing ["],MASS Turb Altitude [m],'
    'MASS-DIMM Cn2 fraction at ground,MASS-DIMM Seeing ["]'
)


def eso_csv(
    table: str, hours: dict[dt.datetime, float], samples: int = 12, spread: float = 0.0
) -> bytes:
    """ESO's answer for one table: ``samples`` rows in each hour's window ([hh-0:30,
    hh+0:30)), with the seeing given for that hour (so its hour value is that number).
    With ``spread`` the samples run evenly from ``1 - spread`` to ``1 + spread`` times
    it, so the hour has quartiles of its own."""
    rows = []
    for hour, middle in sorted(hours.items()):
        for k in range(samples):
            t = hour - dt.timedelta(minutes=30) + dt.timedelta(minutes=k * (60 // samples))
            stamp = t.strftime("%Y-%m-%dT%H:%M:%S")
            seeing = middle * (1 + spread * (2 * k / (samples - 1) - 1))
            if table == "paranal-dimm":
                rows.append(f"{stamp},{seeing:.3f},1.1")
            else:
                rows.append(f"{stamp},{seeing:.3f},4200,0.4,{seeing + 0.2:.3f}")
    header = DIMM_HEADER if table == "paranal-dimm" else MASS_HEADER
    return ("\n" + "\n".join([header, *rows]) + "\n\n" + f"# A total of {len(rows)} records were"
            " found matching the provided criteria\n").encode()  # fmt: skip


def eso_fetched(
    table: str,
    hours: dict,
    fetch_no: int = 1,
    samples: int = 12,
    evening=EVENING,
    spread: float = 0.0,
):
    """One table's answer as the ESO fetcher returns it (never written anywhere)."""
    import hashlib
    from pathlib import Path

    from astroseeing.download import eso

    body = eso_csv(table, hours, samples, spread)
    rows = eso.parse_csv(eso.table(table), body.decode())
    start, end = eso.night_span(evening, eso.table(table).lon_deg)
    record = eso.FetchRecord(
        table=table,
        start=start,
        end=end,
        label=f"night-{evening}",
        purpose="nightly",
        fetch_no=fetch_no,
        url=f"https://eso.invalid/{table}/query",
        path=Path(f"/nowhere/{table}_night-{evening}_fetch{fetch_no}.csv"),
        bytes=len(body),
        sha256=hashlib.sha256(body).hexdigest(),
        counts=rows.counts(),
        tries=1,
        fetched_at=end + dt.timedelta(minutes=20) + dt.timedelta(days=3 * (fetch_no - 1)),
    )
    return eso.Fetched(record, rows)


# -- whole night records ---------------------------------------------------------------------

PROVENANCE = {"commit": "c" * 40, "config_hash": "e" * 64, "software": {"astroseeing": "0.1.0"}}


def night_record(
    evening: dt.date,
    place,
    ephemeris,
    *,
    status: str = "provisional",
    forecast: float = 0.6,
    measured: float = 0.7,
    spread: float = 0.0,
    mass_off: int = 0,
    ifs: bool = True,
    gfs_hours: tuple[int, ...] = (18, 24),
    gfs_arriving: bool = False,
) -> dict:
    """The record of the Night of ``evening`` as the Paranal step builds it. GFS's 18z
    run and IFS's 12z run of that evening are in before sunset (the primary runs) and
    GFS's 00z run comes after it. GFS's free-atmosphere seeing is ``forecast``; MASS
    measures ``measured`` at every dark hour but the last ``mass_off``, and DIMM 0.3″
    more. ``ifs=False``: IFS has no run. ``gfs_hours``: GFS's runs, in hours from 00 UTC
    of the evening date, each fetched 3.75 h later (the first has ``forecast``, the
    others 0.1″ less). ``gfs_arriving``: the first of them was still arriving at sunset,
    with steps 0-8 in and the rest a day later."""
    from astroseeing.forecast.paranal.nights import Family, build_night
    from astroseeing.forecast.tonight.sun import night_start, sun_track

    noon = night_start(evening, place.lon)
    sun = sun_track(place.lat, place.lon, noon + dt.timedelta(minutes=1), *ephemeris)
    dark = [t for t, a in zip(sun.hours, sun.altitude_deg, strict=True) if a < -18.0]
    day = dt.datetime.combine(evening, dt.time(tzinfo=UTC))
    ids = evening.toordinal() * 10

    def run(model, hour, k, fetched_h, **kw):
        run_time = day + dt.timedelta(hours=hour)
        fetched = day + dt.timedelta(hours=fetched_h)
        if model == "gfs" and k == 1 and gfs_arriving:
            fetched = {s: fetched + dt.timedelta(days=1 if s > 8 else 0) for s in range(49)}
        return stored_run(model, run_time, ids + k, fetched, **kw)

    runs = [
        run("gfs", hour, k, hour + 3.75, free=forecast - (0.1 if k > 1 else 0.0))
        for k, hour in enumerate(gfs_hours, start=1)
    ]
    if ifs:
        runs.append(run("ifs", 12, 3, 19.75, steps_expected=tuple(range(0, 49, 3)), free=forecast))
    mass_hours = dark[: len(dark) - mass_off]
    fetch_no = 2 if status == "final" else 1
    measurements = {
        "paranal-dimm": dict.fromkeys(dark, measured + 0.3),
        "paranal-mass": dict.fromkeys(mass_hours, measured),
    }
    return build_night(
        status=status,
        sun=sun,
        place=place,
        eso={
            table: eso_fetched(table, hours, fetch_no, evening=evening, spread=spread)
            for table, hours in measurements.items()
        },
        runs=runs,
        families={"gfs": Family("gfs", "GFS 0.25°", 1), "ifs": Family("ifs", "ECMWF IFS 0.25°", 3)},
        cn2_models=("osborn_sarazin", "tatarskii"),
        stale_after_h=24.0,
        flag_height_difference_m=50.0,
        provenance=PROVENANCE,
    )


def night_records(place, ephemeris, count: int, first: dt.date = EVENING, **kwargs) -> list[dict]:
    """``count`` consecutive Nights from ``first``, the newest provisional, with numbers
    that differ from Night to Night (so the statistics are not degenerate)."""
    out = []
    for k in range(count):
        out.append(
            night_record(
                first + dt.timedelta(days=k),
                place,
                ephemeris,
                status="provisional" if k == count - 1 else "final",
                forecast=0.5 + 0.04 * (k % 7),
                measured=0.6 + 0.05 * (k % 5),
                **kwargs,
            )
        )
    return out
