"""ICON-EU from DWD opendata, on DWD's native triangular grid (F1 spec Module 1; tickets
#55 and #152).

DWD switched off the old tree on 2026-11-30 (D91 item 2). The new ``v1`` tree
(``/weather/nwp/v1/m/icon-eu/p/<FIELD>/...``) serves ICON-EU only on the model's own
grid (DWD's grid number 62: 768 608 triangle cells, CCSDS-packed, no regular lat-lon
version), one uncompressed GRIB2 file per field, level and step, each covering the
whole domain, with no server-side cut. ``CLAT`` and ``CLON`` give each run's cell
centres in degrees. A run is the model ground (``HSURF``) and the cell centres once,
then per step 5 fields × 20 pressure levels (``T``, ``U``, ``V``, ``FI``, ``CLC``) and
6 single-level fields; ``VIS`` left DWD's ICON chain after 30 November 2026, so the
only fog signal left is ``WW``.

``read`` keeps the cells whose centres lie inside the area's box (widened by
:data:`EDGE_MARGIN_DEG`, so every map block at the box's edge still finds its true
nearest cell) with their values as decoded: never averaged, interpolated or regridded
(D51 items 3 and 8). The cells are one row of N points, ``RunFields`` shape ``(1, N)``
(D129). DWD's opendata has no fallback host (D51 item 14).

``read`` identifies every message by its GRIB2 code numbers (discipline, category,
parameter) and both fixed surfaces with their values, not by eccodes' short names (DWD
codes low, mid and high cloud as one parameter between surfaces), and refuses anything
other than the expected content with :class:`FormatMismatch`: a missing or unexpected
file, another field, level, run, step or grid (grid number, cell count or grid ID), a
non-instantaneous value, or a grid that doesn't cover the area's box.
"""

from __future__ import annotations

import datetime as dt
import logging
import math
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

import numpy as np

from astroseeing.constants import G0
from astroseeing.forecast.grid import nearest_cells
from astroseeing.forecast.http import HttpClient, HttpError
from astroseeing.forecast.settings import Area, Model
from astroseeing.forecast.sources.gfs import RatePacer
from astroseeing.forecast.sources.interface import (
    Deadline,
    FetchedFile,
    FetchResult,
    FormatMismatch,
    RunFields,
    RunRef,
    stop_before,
)

log = logging.getLogger(__name__)

#: Credit beside ICON-EU's rows (D44 item 8): DWD's source note for modified data,
#: "Datenbasis: Deutscher Wetterdienst, eigene Elemente ergänzt"
#: (https://www.dwd.de/DE/service/rechtliche_hinweise/vorlagen_quellenangabe.html).
CREDIT = "ICON-EU: Datenbasis: Deutscher Wetterdienst, eigene Elemente ergänzt (CC BY 4.0)"

#: DWD's revised URL scheme (newsletter of 2026-09-02): ``p/<FIELD>[/lvt1/100/lv1/<Pa>]/r/
#: <run>/s/PT<step>H00M.grib2``, ``lvt1/100`` meaning isobaric surfaces.
DATA_DIR = "/weather/nwp/v1/m/icon-eu/p"

PRESSURE, SINGLE, PER_RUN = "pressure-level", "single-level", "per-run"

#: A GRIB2 fixed surface: its type and value (hPa on an isobaric surface, type 100;
#: as coded otherwise), ``None`` for a missing value. ``LEVEL`` stands for the level a
#: pressure-level file's name gives.
LEVEL = "level"
ISOBARIC, GROUND_SURFACE, MEAN_SEA_LEVEL, NO_SURFACE = 100, 1, 101, 255

#: How far beyond the area's box (degrees of latitude; longitude scaled by the box's
#: widest cos latitude) cells are kept. A map block's nearest cell is at most about
#: 6 km away (measured: 5.8 km over the Kongsberg box; a cell's circumradius), so every
#: block of the box finds its nearest cell of the whole grid among the cells kept. 0.15°
#: is 16.7 km of latitude.
EDGE_MARGIN_DEG = 0.15

#: Probe spacing (degrees) of the check that the cells cover the whole box.
_COVER_PROBE_DEG = 0.1


@dataclass(frozen=True)
class Field:
    """One ICON-EU field as DWD publishes it, and how its GRIB2 message is coded: the
    parameter's code numbers and its first and second fixed surfaces (``read`` checks
    every one; DWD codes its low, mid and high cloud as cloud cover between isobaric
    surfaces, so the parameter alone doesn't tell them apart)."""

    name: str  # DWD's name, as in the URL
    kind: str  # PRESSURE, SINGLE or PER_RUN (once per run: step 0's file)
    code: tuple[int, int, int]  # GRIB2 discipline, parameter category, parameter number
    surfaces: tuple  # (first type, first value, second type, second value)


_ON_LEVEL = (ISOBARIC, LEVEL, NO_SURFACE, None)
_AT_GROUND = (GROUND_SURFACE, 0.0, NO_SURFACE, None)

#: The pressure-level fields: temperature, wind and geopotential.
PROFILE_FIELDS = {
    "temperature_k": Field("T", PRESSURE, (0, 0, 0), _ON_LEVEL),
    "u_ms": Field("U", PRESSURE, (0, 2, 2), _ON_LEVEL),
    "v_ms": Field("V", PRESSURE, (0, 2, 3), _ON_LEVEL),
    "geopotential_height_m": Field("FI", PRESSURE, (0, 3, 4), _ON_LEVEL),  # Φ; ÷ g₀ below
}
LEVEL_CLOUD = Field("CLC", PRESSURE, (0, 6, 22), _ON_LEVEL)
#: Instantaneous total, low, mid and high cloud (D48 item 1), and surface pressure. Low
#: cloud is cloud cover from the ground up to 800 hPa, mid 800-400 hPa, high above 400.
SINGLE_FIELDS = {
    "total_cloud_pct": Field("CLCT", SINGLE, (0, 6, 1), _AT_GROUND),
    "low_cloud_pct": Field("CLCL", SINGLE, (0, 6, 22), (ISOBARIC, 800.0, GROUND_SURFACE, 0.0)),
    "mid_cloud_pct": Field("CLCM", SINGLE, (0, 6, 22), (ISOBARIC, 400.0, ISOBARIC, 800.0)),
    "high_cloud_pct": Field("CLCH", SINGLE, (0, 6, 22), (ISOBARIC, 0.0, ISOBARIC, 400.0)),
    "surface_pressure_hpa": Field("PS", SINGLE, (0, 3, 0), _AT_GROUND),  # Pa; ÷ 100 below
}
#: Fog signals ICON-EU has (D49 item 3), in RunFields' vocabulary. ``WW`` is kept as
#: the code DWD gives (45 and 48 are fog); the low cloud is ``low_cloud_pct``. ``VIS``
#: left DWD's ICON chain after 2026-11-30 (D129).
FOG_FIELDS = {
    "weather_code": Field("WW", SINGLE, (0, 19, 25), _AT_GROUND),
}
#: The model ground: geometric height of the ground above mean sea level (m).
GROUND = Field("HSURF", PER_RUN, (0, 3, 6), (GROUND_SURFACE, 0.0, MEAN_SEA_LEVEL, 0.0))
#: The cell centres of the run's grid, in degrees (DWD's local parameters, category 191).
CELL_LAT = Field("CLAT", PER_RUN, (0, 191, 1), _AT_GROUND)
CELL_LON = Field("CLON", PER_RUN, (0, 191, 2), _AT_GROUND)
#: DWD's field name → the RunFields name it fills.
_FIELD_NAMES = {
    f.name: name
    for name, f in {
        **PROFILE_FIELDS,
        "level_cloud_pct": LEVEL_CLOUD,
        **SINGLE_FIELDS,
        **FOG_FIELDS,
        "model_ground_m": GROUND,
    }.items()
}


@dataclass(frozen=True)
class IconFile:
    """One file of a run: a field at one level (pressure-level fields) and one step
    (``None`` for the per-run files: model ground and cell centres)."""

    field: Field
    step: int | None
    level_hpa: float | None
    path: str  # URL path on the host

    @property
    def filename(self) -> str:
        """The local file name: DWD names every file ``PT<step>H00M.grib2``, so it holds
        the field and level too."""
        level = "" if self.level_hpa is None else f"_{round(self.level_hpa * 100)}"
        return f"{self.field.name}{level}_{self.path.rsplit('/', 1)[1]}"

    @property
    def label(self) -> str:
        return self.field.name + ("" if self.level_hpa is None else f":{self.level_hpa:g} hPa")


class IconEuAdapter:
    """The ICON-EU source (``SourceAdapter``). ``areas`` are the settings' areas (``read``
    cuts to the fetched area's box); ``base_url`` replaces the configured main host (tests
    point it at a fake server); ``pacer`` paces every request to it."""

    credit = CREDIT

    def __init__(
        self,
        model: Model,
        http: HttpClient | None,
        areas: Mapping[str, Area],
        base_url: str | None = None,
        pacer: RatePacer | None = None,
    ):
        if model.grid.kind != "icon_native":
            raise ValueError(f"ICON-EU needs an icon_native grid, settings say {model.grid.kind}")
        unknown = sorted(set(model.fog_signals) - set(FOG_FIELDS))
        if unknown:
            raise ValueError(f"ICON-EU has no fog signal {unknown}; it has {sorted(FOG_FIELDS)}")
        self.model = model
        self.http = http
        self.areas = areas
        self.host = model.hosts.main
        self.base_url = (base_url or self.host.url).rstrip("/")
        self.pacer = pacer or RatePacer(self.host.max_requests_per_s)

    # -- the file plan -------------------------------------------------------------------
    def step_fields(self) -> list[tuple[Field, float | None]]:
        """Every (field, level) a step needs, in the order they are fetched."""
        levels = list(self.model.pressure_levels_hpa)
        profile = [*PROFILE_FIELDS.values(), *([LEVEL_CLOUD] if self.model.level_cloud else [])]
        out: list[tuple[Field, float | None]] = [(f, p) for f in profile for p in levels]
        out += [(f, None) for f in SINGLE_FIELDS.values()]
        out += [(FOG_FIELDS[name], None) for name in self.model.fog_signals]
        return out

    def file_plan(self, run: RunRef, steps_h: tuple[int, ...]) -> list[IconFile]:
        """Every file a fetch of these steps downloads, in order: the model ground and
        the cell centres first (:data:`RUN_FILES` of them), then each step's fields."""
        plan = [self._file(run, f, None, None) for f in (GROUND, CELL_LAT, CELL_LON)]
        for step in steps_h:
            plan += [self._file(run, f, step, p) for f, p in self.step_fields()]
        return plan

    def _file(self, run: RunRef, f: Field, step: int | None, level: float | None) -> IconFile:
        parts = [DATA_DIR, f.name]
        if level is not None:
            parts += ["lvt1", "100", "lv1", f"{round(level * 100)}"]
        parts += ["r", _run_folder(run), "s", f"PT{step or 0:03d}H00M.grib2"]
        return IconFile(f, step, level, "/".join(parts))

    # -- SourceAdapter --------------------------------------------------------------------
    def fetch(
        self,
        run: RunRef,
        area: Area,
        steps_h: tuple[int, ...],
        dest_dir: Path,
        deadline: Deadline | None = None,
        have: Collection[Path] = (),
    ) -> FetchResult:
        """Download the whole-domain files of these steps (the cut to ``area`` is
        ``read``'s). A failed file leaves its step missing with the reason, and the rest
        of that step isn't asked for; without the model ground or the cell centres no step
        is usable. A step is started only while ``deadline`` hasn't passed (the steps
        after it are ``not_reached``); the ground and cell centres in ``have`` and still on
        disk are not downloaded again (ticket #159)."""
        files: list[FetchedFile] = []
        missing: dict[int, str] = {}
        steps_h = tuple(steps_h)
        if deadline is not None and deadline.passed():
            return FetchResult(run, area.id, Path(dest_dir), (), steps_h, {}, steps_h)
        plan = self.file_plan(run, steps_h)
        held = {Path(p) for p in have}
        for f in plan[:RUN_FILES]:
            path = Path(dest_dir) / f.filename
            if path in held and path.is_file():
                continue  # fetched by an earlier tick of this run, and recorded there
            try:
                files.append(self._download(f, dest_dir))
            except HttpError as e:
                log.warning("ICON-EU %s %s: %s", run.label, f.label, e)
                missing = {s: f"{f.label}: {e}" for s in steps_h}
                # the run-level files already downloaded stay in the result, so the tick
                # records and deletes them and counts their bytes
                return FetchResult(run, area.id, Path(dest_dir), tuple(files), steps_h, missing)
        not_reached: list[int] = []
        started = None
        for f in plan[RUN_FILES:]:
            if f.step in not_reached:
                continue
            if f.step != started:  # the first file of a step: start it, or stop here
                if stop_before(deadline, f.step, not_reached):
                    continue
                started = f.step
            if f.step in missing:
                continue  # one of the step's files failed: the step is missing anyway
            try:
                files.append(self._download(f, dest_dir))
            except HttpError as e:
                missing[f.step] = f"{f.label}: {e}"
                log.warning("ICON-EU %s step %d %s: %s", run.label, f.step, f.label, e)
        if not_reached:
            log.info("ICON-EU %s: deadline reached; %d of %d steps left for a later tick",
                     run.label, len(not_reached), len(steps_h))  # fmt: skip
        return FetchResult(
            run, area.id, Path(dest_dir), tuple(files), steps_h, missing, tuple(not_reached)
        )

    def _download(self, f: IconFile, dest_dir: Path) -> FetchedFile:
        self.pacer.wait()
        d = self.http.download(self.base_url + f.path, Path(dest_dir) / f.filename)
        return FetchedFile(d.url, self.host.name, d.path, d.bytes, d.seconds, d.sha256)

    def latest_published(self, now: dt.datetime) -> RunRef | None:
        """The newest run of our cycles in the last 24 h whose last step is in DWD's
        listing: one GET of ``WW``'s list of runs, then one of a run's step listing per run
        tried, newest first (403 or 404 means not there).

        DWD lists a run's folder as soon as it starts writing it, and writes step by step;
        within a step the single-level files come first and the pressure-level files follow
        within about 20 s (listing times, 2026-11-26 12z, D76). ``fetch`` asks for the steps
        in order, so it reaches the last step minutes after its ``WW`` was listed; a file
        still missing then leaves its step missing, with the reason (D51 item 7).
        """
        last = f"PT{self.model.steps_h[-1]:03d}H00M.grib2"
        start = now.replace(minute=0, second=0, microsecond=0)
        listed = self._listing(f"{DATA_DIR}/{FOG_FIELDS['weather_code'].name}/r/")
        runs: list[dt.datetime] = []
        for name in listed:
            try:
                t = dt.datetime.strptime(name.rstrip("/"), "%Y-%m-%dT%H:%M").replace(tzinfo=dt.UTC)
            except ValueError:
                log.debug("icon_eu: %r in the run listing is not a run folder", name)
                continue
            if start - dt.timedelta(hours=24) <= t <= start and t.hour in self.model.runs_utc:
                runs.append(t)
        for t in sorted(runs, reverse=True):
            run = RunRef(self.model.id, t)
            folder = self._file(run, FOG_FIELDS["weather_code"], 0, None).path.rsplit("/", 1)[0]
            if last in self._listing(folder + "/"):
                return run
        return None

    def _listing(self, folder: str) -> set[str]:
        """The names (folders end in ``/``, percent-decoded) in DWD's listing of ``folder``."""
        self.pacer.wait()
        try:
            body = self.http.get(self.base_url + folder).body
        except HttpError as e:  # no answer at all (HttpUnavailable) is raised
            if e.status in (403, 404):
                return set()
            raise
        return {unquote(h) for h in re.findall(r'href="([^"]+)"', body.decode("utf-8", "replace"))
                if not h.startswith("..")}  # fmt: skip

    def read(self, fetched: FetchResult) -> RunFields:
        run, area_id = fetched.run, fetched.area
        if area_id not in self.areas:
            raise ValueError(f"unknown area {area_id!r}; known: {sorted(self.areas)}")
        area = self.areas[area_id]
        steps = fetched.fetched_steps
        if not steps:
            raise FormatMismatch(self.model.id, f"{run.label}: no step was fetched")
        have: dict[str, Path] = {}
        for f in fetched.files:
            name = Path(f.path).name
            if name in have:
                raise FormatMismatch(self.model.id, f"{name} twice in the fetch")
            have[name] = Path(f.path)
        plan = self.file_plan(run, steps)
        stray = sorted(set(have) - {f.filename for f in self.file_plan(run, fetched.steps_h)})
        if stray:
            raise FormatMismatch(self.model.id, f"unexpected file {stray[0]}")
        for f in plan[:RUN_FILES]:
            if f.filename not in have:
                raise FormatMismatch(self.model.id, f"missing {f.label}")
        grid_id: list[str] = []  # the grid's ID, set by the first file read (CLAT)
        lat = self._decode(have[plan[1].filename], plan[1], run, "run files", grid_id)
        lon = self._decode(have[plan[2].filename], plan[2], run, "run files", grid_id)
        for name, v in (("CLAT", lat), ("CLON", lon)):
            bad = int((~np.isfinite(v)).sum())
            if bad:  # a missing centre would drop its cell from the cut without a word
                raise FormatMismatch(
                    self.model.id, f"{run.label}: {name} has {bad} cell centre(s) with no value"
                )
        keep = self._cells_in(area, lat, lon)
        out = self._empty(len(steps), len(keep))
        slot = {s: k for k, s in enumerate(steps)}
        levels = {p: k for k, p in enumerate(self.model.pressure_levels_hpa)}
        for f in [plan[0], *plan[RUN_FILES:]]:
            where = "model ground" if f.step is None else f"step {f.step}"
            if f.filename not in have:
                raise FormatMismatch(self.model.id, f"{where}: missing {f.label}")
            cut = self._decode(have[f.filename], f, run, where, grid_id)[keep]
            target = out[_FIELD_NAMES[f.field.name]]
            if f.step is None:
                target[...] = cut
            elif f.level_hpa is None:
                target[slot[f.step], 0] = cut
            else:
                target[slot[f.step], 0, :, levels[f.level_hpa]] = cut
        out["geopotential_height_m"] /= G0  # Φ (m² s⁻²) → geopotential height (m)
        out["surface_pressure_hpa"] /= 100.0  # Pa → hPa
        t0 = np.datetime64(run.run_time.replace(tzinfo=None), "s")
        return RunFields(
            run=run,
            model=self.model,
            lat=lat[keep][None, :],
            lon=lon[keep][None, :],
            valid_times=t0 + np.array(steps, dtype="timedelta64[h]").astype("timedelta64[s]"),
            pressure_hpa=np.array(self.model.pressure_levels_hpa, dtype=float),
            level_cloud_pct=out.pop("level_cloud_pct", None),
            fog={name: out.pop(name) for name in self.model.fog_signals},
            **out,
        )

    def _cells_in(self, area: Area, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        """The indices (ascending) of the cells whose centres lie inside the area's box
        widened by :data:`EDGE_MARGIN_DEG`; the box must be covered by them."""
        box = area.box
        dlon = EDGE_MARGIN_DEG / max(math.cos(math.radians(max(abs(box.south), abs(box.north)))),
                                     0.05)  # fmt: skip
        inside = ((lat >= box.south - EDGE_MARGIN_DEG) & (lat <= box.north + EDGE_MARGIN_DEG)
                  & (lon >= box.west - dlon) & (lon <= box.east + dlon))  # fmt: skip
        keep = np.flatnonzero(inside)
        probe_lat = np.append(np.arange(box.south, box.north, _COVER_PROBE_DEG), box.north)
        probe_lon = np.append(np.arange(box.west, box.east, _COVER_PROBE_DEG), box.east)
        pl, po = np.meshgrid(probe_lat, probe_lon, indexing="ij")
        try:
            if keep.size < 3:
                raise ValueError("fewer than three cells")
            nearest_cells(lat[keep], lon[keep], pl.ravel(), po.ravel())
        except ValueError as e:
            raise FormatMismatch(
                self.model.id,
                f"the grid's cells ({lat.min():.2f}-{lat.max():.2f}° N × "
                f"{lon.min():.2f}-{lon.max():.2f}° E) do not cover area {area.id}: {e}",
            ) from e
        return keep

    def _empty(self, n_steps: int, n_cells: int) -> dict[str, np.ndarray]:
        """NaN-filled arrays for every field, filled file by file (so a run's fields are
        held once, not stacked from copies). The cells are one row: ``(steps, 1, N)``."""
        level_shape = (n_steps, 1, n_cells, len(self.model.pressure_levels_hpa))
        names = [*PROFILE_FIELDS, *(["level_cloud_pct"] if self.model.level_cloud else [])]
        out = {name: np.full(level_shape, np.nan) for name in names}
        for name in [*SINGLE_FIELDS, *self.model.fog_signals]:
            out[name] = np.full((n_steps, 1, n_cells), np.nan)
        out["model_ground_m"] = np.full((1, n_cells), np.nan)
        return out

    # -- decoding ---------------------------------------------------------------------
    def _decode(
        self, path: Path, f: IconFile, run: RunRef, where: str, grid_id: list[str]
    ) -> np.ndarray:
        """The one message of ``path``, checked against what ``f`` names: every cell's
        value (missing ones NaN). ``grid_id`` holds the grid's ID once a file has set it."""
        import eccodes as ec

        model = self.model.id
        where = f"{where} ({f.label}, {path.name})"
        data = path.read_bytes()
        if not data:
            raise FormatMismatch(model, f"{where}: no GRIB message")
        h = ec.codes_new_from_message(data)
        try:
            if ec.codes_get_long(h, "totalLength") != len(data):
                raise FormatMismatch(model, f"{where}: more than one GRIB message")
            code = tuple(
                ec.codes_get_long(h, k)
                for k in ("discipline", "parameterCategory", "parameterNumber")
            )
            got = _surfaces(h)
            want = tuple(f.level_hpa if v == LEVEL else v for v in f.field.surfaces)
            if code != f.field.code or (got[0], got[2]) != (want[0], want[2]):
                raise FormatMismatch(
                    model,
                    f"{where}: holds {code} on surfaces {got}, expected "
                    f"{f.field.code} on surfaces {want}",
                )
            if got != want:
                what = f"{f.field.name}:{got[1]:g} hPa" if f.level_hpa is not None else got
                raise FormatMismatch(model, f"{where}: holds {what}, expected {want}")
            step_type = str(ec.codes_get(h, "stepType"))
            if step_type != "instant":
                raise FormatMismatch(model, f"{where}: {step_type}, not instantaneous")
            _check_time(h, run, 0 if f.step is None else f.step, model, where)
            self._check_grid(h, model, where, grid_id)
            ec.codes_set(h, "missingValue", 1e20)
            vals = ec.codes_get_values(h).astype(np.float64)
            vals[vals == 1e20] = np.nan  # bitmap-missing cells stay NaN, counted by verify_run
            return vals
        finally:
            ec.codes_release(h)

    def _check_grid(self, h, model: str, where: str, grid_id: list[str]) -> None:
        """The message is on DWD's grid number and cell count the settings expect, and on
        the same grid (ID) as the run's first file."""
        import eccodes as ec

        g = self.model.grid
        kind = ec.codes_get(h, "gridType")
        if kind != "unstructured_grid":
            raise FormatMismatch(model, f"{where}: grid {kind}, expected unstructured_grid")
        number = int(ec.codes_get(h, "numberOfGridUsed"))
        if number != g.number:
            raise FormatMismatch(model, f"{where}: grid number {number}, expected {g.number}")
        points = int(ec.codes_get(h, "numberOfDataPoints"))
        if points != g.points:
            raise FormatMismatch(model, f"{where}: {points} cells, expected {g.points}")
        uuid = str(ec.codes_get(h, "uuidOfHGrid"))
        if not grid_id:
            grid_id.append(uuid)
        elif uuid != grid_id[0]:
            raise FormatMismatch(
                model, f"{where}: grid ID {uuid}, the run's other files {grid_id[0]}"
            )


#: The files every step needs, fetched first: the model ground and the two cell-centre
#: coordinates (``file_plan``'s first three).
RUN_FILES = 3


def _run_folder(run: RunRef) -> str:
    """DWD's run folder name: the run time, its colon percent-encoded."""
    return f"{run.run_time:%Y-%m-%dT%H}%3A00"


def _surfaces(h) -> tuple:
    """(first type, first value, second type, second value) of a message, values in hPa
    on isobaric surfaces and ``None`` where missing (as ``Field.surfaces``)."""
    import eccodes as ec

    out: list = []
    for which in ("First", "Second"):
        kind = ec.codes_get_long(h, f"typeOf{which}FixedSurface")
        value = None
        if kind != NO_SURFACE:
            scale = ec.codes_get_long(h, f"scaleFactorOf{which}FixedSurface")
            scaled = ec.codes_get_long(h, f"scaledValueOf{which}FixedSurface")
            value = float(scaled) * 10.0 ** (-scale)
            if kind == ISOBARIC:
                value = round(value / 100.0, 6)  # Pa → hPa
        out += [kind, value]
    return tuple(out)


def _check_time(h, run: RunRef, step: int, model: str, where: str) -> None:
    import eccodes as ec

    date, hhmm = int(ec.codes_get(h, "dataDate")), int(ec.codes_get(h, "dataTime"))
    t = dt.datetime.strptime(f"{date:08d}{hhmm:04d}", "%Y%m%d%H%M").replace(tzinfo=dt.UTC)
    if t != run.run_time:
        raise FormatMismatch(model, f"{where}: run time {t:%Y-%m-%dT%H}Z, expected {run.label}")
    ec.codes_set(h, "stepUnits", 1)
    got = int(ec.codes_get(h, "endStep"))
    if got != step:
        raise FormatMismatch(model, f"{where}: step {got} h, expected {step} h")
