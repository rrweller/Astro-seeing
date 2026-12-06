"""Shared helpers for tests that use the saved ICON-EU samples (tickets #55 and #152).

The samples are real ICON-EU fields of the 2026-12-06 12 UTC run from DWD opendata's
``v1`` tree, on DWD's native triangular grid (Deutscher Wetterdienst, CC BY 4.0;
``tests/fixtures/forecast/icon_eu/README.md``):

- ``box1deg``: every field the adapter reads, every step 0-48, saved one bundle per step.
  The messages are DWD's own grid (number 62, 768 608 cells), but only the cells round
  Kongsberg hold values: the rest are marked missing, so a read of a cell outside that
  region gets NaN;
- ``whole-domain``: the cell centres ``CLAT`` and ``CLON``, and the step-0 ``WW``, exactly
  as DWD served them.

A fake DWD serves each message as its own file at DWD's path, as the real server does,
plus the listings ``latest_published`` reads.
"""

from __future__ import annotations

import datetime as dt
import functools
import json
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote, urlsplit

import numpy as np

from astroseeing.forecast.http import HttpClient
from astroseeing.forecast.sources import RunRef
from astroseeing.forecast.sources.gfs import RatePacer
from astroseeing.forecast.sources.icon_eu import DATA_DIR, IconEuAdapter

from fake_http import FakeHttpServer
from forecast_samples import SAMPLE_RUN as GFS_RUN
from forecast_world import PUBLISHED, World

ICON_SAMPLES = (
    Path(__file__).resolve().parent / "fixtures" / "forecast" / "icon_eu" / "20261206T12Z"
)
ICON_RUN = RunRef("icon_eu", dt.datetime(2026, 12, 6, 12, tzinfo=dt.UTC))
RUN_TEXT = "2026-12-06T12:00"


def _run_path(field: str, step: int = 0, level_hpa: float | None = None) -> str:
    where = "" if level_hpa is None else f"/lvt1/100/lv1/{round(level_hpa * 100)}"
    return f"{DATA_DIR}/{field}{where}/r/{run_folder(RUN_TEXT)}/s/PT{step:03d}H00M.grib2"


def sample_path(field: str, step: int = 0, level_hpa: float | None = None) -> str:
    """The URL path DWD serves a field of the sample run at (``T``, 7, 500)."""
    return _run_path(field, step, level_hpa)


def whole_domain_file(name: str) -> bytes:
    """A whole-domain sample exactly as DWD served it: ``CLAT``, ``CLON`` or ``WW_PT000H00M``."""
    return (ICON_SAMPLES / "whole-domain" / f"{name}.grib2").read_bytes()


def native_cell_centres() -> tuple[np.ndarray, np.ndarray]:
    """DWD's cell centres (degrees) of the sample run: every one of the 768 608 cells."""
    import eccodes as ec

    out = []
    for name in ("CLAT", "CLON"):
        h = ec.codes_new_from_message(whole_domain_file(name))
        try:
            out.append(ec.codes_get_values(h).astype(float))
        finally:
            ec.codes_release(h)
    return out[0], out[1]


def sample_messages(folder: Path = ICON_SAMPLES / "box1deg") -> dict[str, bytes]:
    """Every saved message of the run, keyed by the URL path DWD served it at: the region
    cut of every field, and the whole ``CLAT`` and ``CLON``. Read once, then kept."""
    return dict(_sample_messages(folder))


@functools.cache
def _sample_messages(folder: Path) -> dict[str, bytes]:
    import bz2

    import eccodes as ec

    sources = json.loads((folder / "SOURCES.json").read_text())
    out: dict[str, bytes] = {n: whole_domain_file(n) for n in ("CLAT", "CLON")}
    out = {sample_path(n): m for n, m in out.items()}
    for bundle, entries in sources["bundles"].items():
        data = bz2.decompress((folder / bundle).read_bytes())
        messages = []
        while data:
            h = ec.codes_new_from_message(data)
            try:
                msg = ec.codes_get_message(h)
            finally:
                ec.codes_release(h)
            messages.append(msg)
            data = data[len(msg) :]
        if len(messages) != len(entries):
            raise ValueError(f"{bundle}: {len(messages)} messages, SOURCES lists {len(entries)}")
        out.update({urlsplit(e["url"]).path: m for e, m in zip(entries, messages, strict=True)})
    return out


def relabelled(run: RunRef) -> dict[str, bytes]:
    """The samples as if they were the run ``run``: each message's run time and each path's
    run folder changed, nothing else. The tick tests use it to put ICON-EU's samples on the
    GFS samples' run (2026-11-26 06z), which their fake clock follows. Made once, then kept."""
    return dict(_relabelled(run))


@functools.cache
def _relabelled(run: RunRef) -> dict[str, bytes]:
    import eccodes as ec

    old, new = run_folder(RUN_TEXT), run_folder(f"{run.run_time:%Y-%m-%dT%H}:00")
    out = {}
    for path, message in _sample_messages(ICON_SAMPLES / "box1deg").items():
        h = ec.codes_new_from_message(message)
        try:
            ec.codes_set(h, "dataDate", int(f"{run.run_time:%Y%m%d}"))
            ec.codes_set(h, "dataTime", run.run_time.hour * 100)
            out[path.replace(old, new)] = ec.codes_get_message(h)
        finally:
            ec.codes_release(h)
    return out


def serve_icon_samples(server, messages: dict[str, bytes], raw: dict[str, bytes] | None = None,
                       listed: bool = True) -> None:  # fmt: skip
    """Serve each message at its DWD path (``raw`` entries replace them as given) and, if
    ``listed``, the listings ``latest_published`` reads for the steps they cover."""
    for path, msg in {**messages, **(raw or {})}.items():
        server.route(path, msg)
    if listed:
        runs: dict[str, list[int]] = {}
        for path in messages:
            if "/WW/r/" in path:
                run = unquote(path.split("/WW/r/")[1].split("/")[0])
                runs.setdefault(run, []).append(int(path.rsplit("PT", 1)[1][:3]))
        serve_run_listings(server, {r: sorted(v) for r, v in runs.items()})


def listing_html(folder: str, names: list[str]) -> bytes:
    """A directory listing in the form opendata.dwd.de serves (nginx autoindex): names
    ending in ``/`` are folders."""
    rows = "".join(
        f'<a href="{n}">{n[:50]}</a> 06-Dec-2026 14:41:32              '
        f"{'-' if n.endswith('/') else 620810}\n"
        for n in names
    )
    return (
        f"<html>\n<head><title>Index of {folder}</title></head>\n<body>\n"
        f'<h1>Index of {folder}</h1><hr><pre><a href="../">../</a>\n{rows}</pre><hr></body>\n'
        "</html>\n"
    ).encode()


def run_folder(run: str) -> str:
    """DWD's run folder name: the run time with its colon percent-encoded."""
    return run.replace(":", "%3A")


def serve_run_listings(server, steps_by_run: dict[str, Iterable[int]]) -> None:
    """Serve ``WW``'s listing of runs, and each run's listing of step files, as the real
    server does (the check ``latest_published`` reads): ``{"2026-12-06T12:00": range(49)}``."""
    base = f"{DATA_DIR}/WW/r/"
    server.route(base, listing_html(base, [f"{run_folder(r)}/" for r in sorted(steps_by_run)]))
    for run, steps in steps_by_run.items():
        path = f"{base}{run_folder(run)}/s/"
        server.route(path, listing_html(path, [f"PT{s:03d}H00M.grib2" for s in steps]))


def edit_message(message: bytes, **keys) -> bytes:
    """The message with GRIB keys changed (``level=400``, ``dataTime=1200``)."""
    import eccodes as ec

    h = ec.codes_new_from_message(message)
    try:
        for k, v in keys.items():
            ec.codes_set(h, k, v)
        return ec.codes_get_message(h)
    finally:
        ec.codes_release(h)


class IconWorld(World):
    """The tick test's CT in miniature with ICON-EU beside GFS in the Kongsberg area: a
    fake DWD opendata publishes the ICON-EU samples, relabelled as the GFS samples' 06z run,
    when the fake NOMADS publishes GFS's. The map grid is the 0.0625° one (D129)."""

    def __init__(self, tmp_path, ephemeris):
        super().__init__(
            tmp_path,
            ephemeris,
            settings_edits={
                "areas.kongsberg.models": ["gfs", "icon_eu"],
                "areas.kongsberg.map_grid_deg": 0.0625,
            },
        )
        self.dwd = FakeHttpServer()
        self.dwd.__enter__()
        self.icon_eu = IconEuAdapter(
            self.settings.models["icon_eu"],
            HttpClient(timeout_s=5),
            self.settings.areas,
            base_url=self.dwd.url,
            pacer=RatePacer(None),
        )
        self.icon_published = False

    def at(self, now: dt.datetime):
        if now >= PUBLISHED and not self.icon_published:
            serve_icon_samples(self.dwd, relabelled(GFS_RUN))
            self.icon_published = True
        return super().at(now)

    def adapters(self) -> dict:
        return {**super().adapters(), "icon_eu": self.icon_eu}

    def close(self):
        super().close()
        self.dwd.__exit__(None, None, None)
