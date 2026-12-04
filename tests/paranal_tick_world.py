"""One CT in miniature for the Paranal check end to end (ticket #69).

- **Forecast servers:** a fake NOMADS and a fake ECMWF portal serve the saved GFS and
  IFS samples (``box1deg``, 5 × 5 points) moved to a 1° box round Paranal and given new
  run times, to the real adapters. Only where and when the fields are is changed, never
  a value: the columns are Kongsberg's, read from 2636 m.
- **ESO:** a fake ESO archive serves answers in ESO's own CSV layout to the real ESO
  fetcher (``download.eso``, the one of ``astro eso``), which writes them under a temp
  ``/data``.
- **Clock:** the test's; the tick and the fetcher both read it.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import yaml
from paranal_world import eso_csv, run_doc

from astroseeing.download.eso import EsoFetcher
from astroseeing.download.eso import Settings as EsoSettings
from astroseeing.forecast.http import HttpClient
from astroseeing.forecast.paranal.check import ParanalCheck
from astroseeing.forecast.settings import default_settings_path, load_settings
from astroseeing.forecast.sources import RunRef
from astroseeing.forecast.sources.gfs import GfsAdapter, RatePacer
from astroseeing.forecast.sources.ifs import IfsAdapter, file_name
from astroseeing.forecast.store import PlaceStore
from astroseeing.forecast.store.days import DayStores, NasGuard
from astroseeing.forecast.tick import ForecastPaths, tick
from astroseeing.forecast.verify import ForecastRecords
from astroseeing.manifest import Manifest
from astroseeing.paths import Paths

import forecast_ifs_samples as ifs_samples
from fake_http import FakeHttpServer
from forecast_samples import _rewrite, copy_samples, serve_samples
from forecast_world import BUILD

UTC = dt.UTC


class EsoArchive(FakeHttpServer):
    """A fake ESO archive: each query is answered by the table and the Night it asks
    for, in ESO's CSV layout; a Night nothing was set for has no rows (monitor off)."""

    def __init__(self, clock):
        super().__init__(clock=clock)
        self.nights: dict[tuple[str, str], bytes] = {}
        self.notices: set[str] = set()  # forms answered with a page that is not ESO's CSV

    def notice(self, table: str, on: bool = True) -> None:
        """Answer every query for ``table`` with a web page instead of ESO's CSV (a
        changed layout, or a service notice sent as a normal answer), or stop doing so."""
        (self.notices.add if on else self.notices.discard)(ESO_FORMS[table])

    def answer(
        self, evening: dt.date, dimm: dict, mass: dict, samples: int = 12, spread: float = 0.0
    ) -> None:
        """What ESO answers for the Night of ``evening`` from now on (hour → seeing)."""
        for table, hours in (("paranal-dimm", dimm), ("paranal-mass", mass)):
            answer = eso_csv(table, hours, samples, spread)
            self.nights[ESO_FORMS[table], evening.isoformat()] = answer

    def _content(self, target: str, path: str) -> bytes | None:
        form = path.strip("/").split("/")[0]
        tables = {v: k for k, v in ESO_FORMS.items()}
        if form not in tables:
            return None
        if form in self.notices:
            return b"<html><body><h1>ESO Science Archive</h1>Service notice</body></html>\n"
        start = parse_qs(urlsplit(target).query)["start_date"][0]
        return self.nights.get((form, start[:10])) or eso_csv(tables[form], {})

    def asked(self) -> list[tuple[str, str]]:
        """Every query so far: (form, the evening date of the Night asked for)."""
        return [(r.path.split("/")[1], r.query["start_date"][0][:10]) for r in self.requests]


#: 5 × 5 points of the 0.25° grid, 25.25-24.25° S × 71-70° W; Paranal's nearest point is
#: 24.75° S 70.5° W.
BOX = {"west": -71.05, "east": -69.95, "south": -25.3, "north": -24.2}
ESO_FORMS = {"paranal-dimm": "dimm_paranal", "paranal-mass": "mass_paranal"}


def paranal_settings(folder: Path):
    """The real forecast settings with Paranal alone: its area cut to the sample box."""
    raw = yaml.safe_load(default_settings_path().read_text())
    raw["areas"] = {"paranal": {**raw["areas"]["paranal"], "box": dict(BOX)}}
    raw["places"] = {"paranal": raw["places"]["paranal"]}
    raw["default_place"] = "paranal"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "forecast.yaml"
    path.write_text(yaml.safe_dump(raw, sort_keys=False))
    return load_settings(path)


def _move(h, run_time: dt.datetime, north_first: bool) -> None:
    """Set a GRIB message's run time and put its 5 × 5 grid on the Paranal box."""
    import eccodes as ec

    ec.codes_set(h, "dataDate", int(run_time.strftime("%Y%m%d")))
    ec.codes_set(h, "dataTime", run_time.hour * 100)
    first, last = (-24.25, -25.25) if north_first else (-25.25, -24.25)
    ec.codes_set(h, "latitudeOfFirstGridPointInDegrees", first)
    ec.codes_set(h, "latitudeOfLastGridPointInDegrees", last)
    ec.codes_set(h, "longitudeOfFirstGridPointInDegrees", 289.0)
    ec.codes_set(h, "longitudeOfLastGridPointInDegrees", 290.0)


def gfs_samples_at(dest: Path, run_time: dt.datetime) -> Path:
    """The GFS samples as the run of ``run_time`` over the Paranal box."""
    import eccodes as ec

    copy_samples(dest)
    for f in sorted(dest.glob("gfs.t06z.*.grb2")):

        def change(h, keys):
            _move(h, run_time, north_first=False)
            return ec.codes_get_message(h), True

        _rewrite(f, change)
        f.rename(f.with_name(f.name.replace("t06z", f"t{run_time.hour:02d}z")))
    return dest


def ifs_samples_at(dest: Path, run_time: dt.datetime) -> Path:
    """The IFS samples as the run of ``run_time`` over the Paranal box."""
    import eccodes as ec

    ifs_samples.copy_samples(dest)
    run = RunRef("ifs", run_time)

    def edit(row, chunk):
        row = {**row, "date": run_time.strftime("%Y%m%d"), "time": run_time.strftime("%H%M")}
        if chunk[:4] != b"GRIB":  # filler for a field the adapter never asks for
            return row, chunk
        h = ec.codes_new_from_message(chunk)
        try:
            _move(h, run_time, north_first=True)
            return row, ec.codes_get_message(h)
        finally:
            ec.codes_release(h)

    for step in range(0, 49, 3):
        ifs_samples.rewrite_step(dest, step, edit)
        for ext in ("grib2", "index"):
            old = dest / file_name(ifs_samples.SAMPLE_RUN, step, ext)
            old.rename(dest / file_name(run, step, ext))
    return dest


def eso_fetcher(world, probe=lambda path: None) -> EsoFetcher:
    """The real ESO fetcher as the tick has it (one try per call), against the world's
    fake archive and clock, writing under its temp ``/data``."""
    return EsoFetcher(
        HttpClient(timeout_s=5),
        world.manifest,
        world.tmp / "data" / "validation" / "eso-asm",
        settings=EsoSettings(world.eso.url, "validation/eso-asm", 200000, 5.0, 0.001, 1, 60.0),
        now=lambda: world.now,
        sleep=lambda s: None,
        probe=probe,
    )


class CheckWorld:
    """The Paranal step alone (``ParanalCheck``), for its own rules: the real settings
    with Paranal alone, a temp manifest and place store holding hand-made runs, and the
    fake ESO archive through the real fetcher. No forecast server and no tick."""

    def __init__(self, tmp_path, ephemeris, start: dt.datetime):
        self.tmp = Path(tmp_path)
        self.settings = paranal_settings(self.tmp / "config")
        self.paths_ct = Paths(
            data_root=self.tmp / "data", staging=self.tmp / "staging", state_dir=self.tmp / "state"
        )
        self.paths = ForecastPaths.from_paths(self.paths_ct)
        self.manifest = Manifest(self.tmp / "state" / "manifest.sqlite")
        self.ephemeris = ephemeris
        self.now = start
        self.eso = EsoArchive(self.clock).__enter__()
        self.nas_error: Exception | None = None  # raised by the fetcher's NAS probe
        self.fetcher = eso_fetcher(self, probe=self._probe)
        self.guard = NasGuard(self.settings.place_stores.nas_timeout_s)
        self.store = PlaceStore(
            self.paths.places, days=DayStores(self.paths.place_days), guard=self.guard
        )
        self.records = ForecastRecords(self.manifest)

    def clock(self) -> float:
        return self.now.timestamp()

    def _probe(self, path) -> None:
        if self.nas_error is not None:
            raise self.nas_error

    def add_run(self, model: str, run_time: dt.datetime, fetched: dt.datetime) -> None:
        """A stored run of ``model`` whose steps were all fetched at ``fetched``."""
        steps = self.settings.models[model].steps_h
        run_id = self.records.seen(model, "paranal", run_time, steps, fetched)
        for step in steps:
            self.records.add_try(run_id, step, "fake", fetched, None)
        self.store.put_run(run_doc(model, run_time, run_id, steps_expected=tuple(steps)))

    def at(self, now: dt.datetime, fetcher="world") -> dict:
        """The step at ``now``; returns what it reports."""
        self.now = now
        return ParanalCheck(
            now,
            self.settings,
            self.manifest,
            self.store,
            self.paths.paranal,
            self.guard,
            fetcher=self.fetcher if fetcher == "world" else fetcher,
            ephemeris=self.ephemeris,
            build=BUILD,
        ).run()

    def state(self, night: dt.date) -> str | None:
        row = self.manifest.conn.execute(
            "SELECT state FROM forecast_paranal_nights WHERE night=?", (night.isoformat(),)
        ).fetchone()
        return None if row is None else row["state"]

    def close(self):
        self.manifest.close()
        self.eso.__exit__(None, None, None)


class ParanalWorld:
    """Settings with Paranal alone, fake forecast servers and a fake ESO archive, a temp
    manifest and temp folders. ``publish`` lists ``(time, model, run time)``: each run
    is on its fake server from that time."""

    def __init__(self, tmp_path, ephemeris, publish: list[tuple[dt.datetime, str, dt.datetime]]):
        self.tmp = Path(tmp_path)
        self.settings = paranal_settings(self.tmp / "config")
        self.paths_ct = Paths(
            data_root=self.tmp / "data", staging=self.tmp / "staging", state_dir=self.tmp / "state"
        )
        self.paths = ForecastPaths.from_paths(self.paths_ct)
        self.manifest = Manifest(self.tmp / "state" / "manifest.sqlite")
        self.ephemeris = ephemeris
        self.now = publish[0][0]
        self.nomads = FakeHttpServer(clock=self.clock).__enter__()
        self.portal = FakeHttpServer(clock=self.clock).__enter__()
        self.eso = EsoArchive(self.clock).__enter__()
        self.area = self.settings.areas["paranal"]
        self.gfs = GfsAdapter(
            self.settings.models["gfs"], HttpClient(timeout_s=5), self.settings.areas,
            base_url=self.nomads.url, pacer=RatePacer(None), fallback_url=self.nomads.url,
        )  # fmt: skip
        self.ifs = IfsAdapter(
            self.settings.models["ifs"], HttpClient(timeout_s=5), self.settings.areas,
            base_url=self.portal.url,
        )  # fmt: skip
        self.schedule = publish
        self.done: set[int] = set()
        self.fetcher = eso_fetcher(self)
        self.alerts: list[tuple[str, str, str]] = []  # (title, priority, message) sent

    def clock(self) -> float:
        return self.now.timestamp()

    def at(self, now: dt.datetime):
        self.now = now
        for k, (when, model, run_time) in enumerate(self.schedule):
            if now < when or k in self.done:
                continue
            folder = self.tmp / "samples" / f"{model}-{run_time:%Y%m%dT%HZ}"
            if model == "gfs":
                gfs_samples_at(folder, run_time)
                run = RunRef("gfs", run_time)
                serve_samples(self.nomads, self.gfs, self.area, self.gfs.model.steps_h,
                              folder=folder, run=run)  # fmt: skip
            else:
                ifs_samples_at(folder, run_time)
                run = RunRef("ifs", run_time)
                for step in self.ifs.model.steps_h:
                    for ext in ("grib2", "index"):
                        name = file_name(run, step, ext)
                        self.portal.route(
                            f"/forecasts/{run_time:%Y%m%d}/{run_time:%H}z/ifs/0p25/oper/{name}",
                            folder / name,
                        )
            self.done.add(k)
        return tick(
            now,
            self.settings,
            {"gfs": self.gfs, "ifs": self.ifs},
            self.manifest,
            self.paths,
            ephemeris=self.ephemeris,
            build=BUILD,
            eso=self.fetcher,
            notify=lambda message, title, priority: self.alerts.append((title, priority, message)),
        )

    def latest(self) -> dict:
        return json.loads(self.paths.latest.read_text())

    def set_file(self, name: str) -> bytes:
        return (self.paths.products / self.latest()["set_path"] / name).read_bytes()

    def panel(self) -> dict:
        return json.loads(self.set_file("paranal-check.json"))

    def close(self):
        self.manifest.close()
        for server in (self.nomads, self.portal, self.eso):
            server.__exit__(None, None, None)
