"""Capture the ICON-EU test samples from DWD opendata's ``v1`` tree (tickets #55, #152;
run once, by hand).

Downloads every file the adapter's plan names for one run, steps 0-48 (whole-domain
uncompressed GRIB2 on DWD's native triangular grid, one field per file, ~4.5 GB in all), a
few at a time (``--workers``) with the generic User-Agent, and keeps only small cuts of
them, so the samples stay under about 6 MB:

- ``box1deg``: every field with real values only for the cells inside a region round the
  GFS samples' 1.1° box (59.2-60.3° N × 9.2-10.3° E) widened by the adapter's edge margin
  and some slack; every other cell is marked **missing** (a bitmap), so a read that
  touches a cell outside the region gets NaN and fails loudly. The messages keep DWD's
  grid (number 62, all 768 608 cells, the same grid ID), so the adapter's grid checks run
  on the samples as they do on live files. Each step's 106 cut messages are saved
  together as ``step_<SSS>.grib2.bz2``, the model ground as ``hsurf.grib2.bz2``;
  ``SOURCES.json`` names the DWD file each message came from (in order), with that file's
  size and SHA-256 as downloaded.
- ``whole-domain``: three files exactly as DWD served them: the cell centres ``CLAT`` and
  ``CLON`` (the adapter needs them whole) and the step-0 ``WW`` (the smallest field), so
  the adapter's own cut is tested on DWD's bytes.

eccodes re-packs the cut values (CCSDS, DWD's 16 bits per value), so a cut value can
differ from DWD's by up to one packing step of the region's range; integer codes such
as ``WW`` come out exactly.

    pixi run python scripts/capture_icon_eu_samples.py 2026-12-06T12 --work-dir /staging/tmp/icon

Writes ``tests/fixtures/forecast/icon_eu/<run>/`` and prints the run's total size.
"""

from __future__ import annotations

import argparse
import bz2
import datetime as dt
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from astroseeing.forecast.http import HttpClient, HttpUnavailable
from astroseeing.forecast.settings import Box, load_settings
from astroseeing.forecast.sources import RunRef
from astroseeing.forecast.sources.icon_eu import IconEuAdapter

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "forecast" / "icon_eu"

#: The GFS samples' box (``scripts/capture_gfs_samples.py``), and the region round it that
#: keeps real values: the box widened by the adapter's 0.15° margin (0.30° of longitude at
#: 60° N) plus slack.
BOX_1DEG = Box(west=9.2, east=10.3, south=59.2, north=60.3)
REGION = Box(west=8.75, east=10.75, south=58.95, north=60.55)
MISSING = 1e20


def region_mask(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    r = REGION
    return (lat >= r.south) & (lat <= r.north) & (lon >= r.west) & (lon <= r.east)


def read_values(path: Path) -> np.ndarray:
    import eccodes as ec

    h = ec.codes_new_from_message(path.read_bytes())
    try:
        return ec.codes_get_values(h)
    finally:
        ec.codes_release(h)


def cut_message(message: bytes, keep: np.ndarray) -> tuple[bytes, dict]:
    """The message with every cell outside ``keep`` marked missing (a bitmap), the others
    as they are; and its keys for the record."""
    import eccodes as ec

    h = ec.codes_new_from_message(message)
    try:
        keys = {
            k: ec.codes_get(h, k)
            for k in (
                "discipline", "parameterCategory", "parameterNumber", "typeOfFirstFixedSurface",
                "scaledValueOfFirstFixedSurface", "typeOfSecondFixedSurface", "stepType",
                "dataDate", "dataTime", "packingType", "bitsPerValue", "gridType",
                "numberOfGridUsed", "numberOfDataPoints", "uuidOfHGrid",
            )
        }  # fmt: skip
        assert keys["gridType"] == "unstructured_grid" and keys["numberOfDataPoints"] == keep.size
        values = ec.codes_get_values(h)
        out = ec.codes_clone(h)
        try:
            ec.codes_set(out, "bitmapPresent", 1)
            ec.codes_set(out, "missingValue", MISSING)
            ec.codes_set_values(out, np.where(keep, values, MISSING))
            return ec.codes_get_message(out), keys
        finally:
            ec.codes_release(out)
    finally:
        ec.codes_release(h)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", help="run time, e.g. 2026-12-06T12")
    ap.add_argument("--workers", type=int, default=6, help="parallel downloads (default 6)")
    ap.add_argument("--work-dir", required=True, help="where each file's cut is kept (resumable)")
    args = ap.parse_args(argv)
    settings = load_settings()
    model = settings.models["icon_eu"]
    run = RunRef("icon_eu", dt.datetime.strptime(args.run, "%Y-%m-%dT%H").replace(tzinfo=dt.UTC))
    http = HttpClient(timeout_s=300)
    adapter = IconEuAdapter(model, http, settings.areas)
    plan = adapter.file_plan(run, model.steps_h)
    dest = ROOT / run.label
    (dest / "box1deg").mkdir(parents=True, exist_ok=True)
    (dest / "whole-domain").mkdir(parents=True, exist_ok=True)
    work = Path(args.work_dir) / run.label  # each file's cut, kept so a rerun resumes
    work.mkdir(parents=True, exist_ok=True)

    def download(f) -> object:
        for attempt in range(5):
            try:
                return http.download(adapter.base_url + f.path, work / f.filename)
            except HttpUnavailable as e:
                print(f"retrying {f.filename}: {e}", file=sys.stderr)
                time.sleep(10 * (attempt + 1))
        raise RuntimeError(f"{f.filename}: no complete answer in 5 tries")

    # the cell centres first: they say which cells are in the region
    centres = {}
    for f in plan[1:3]:
        d = download(f)
        (dest / "whole-domain" / f"{f.field.name}.grib2").write_bytes(d.path.read_bytes())
        centres[f.field.name] = (read_values(d.path), d)
        d.path.unlink()
    lat, lon = centres["CLAT"][0], centres["CLON"][0]
    keep = region_mask(lat, lon)
    print(f"{int(keep.sum())} of {keep.size} cells in the region", file=sys.stderr)

    def one(f) -> None:
        """Download one file (up to 5 tries), cut it, and keep the cut and its record in
        ``work``; the downloaded file is deleted."""
        if (work / f"{f.filename}.json").exists():
            return
        d = download(f)
        try:
            raw = d.path.read_bytes()
            cut, keys = cut_message(raw, keep)
            if f.step == 0 and f.field.name == "WW":
                (dest / "whole-domain" / f"{f.field.name}_PT000H00M.grib2").write_bytes(raw)
        finally:
            d.path.unlink()
        (work / f"{f.filename}.cut").write_bytes(cut)
        record = {"file": f.filename, "url": d.url, "bytes": d.bytes, "sha256": d.sha256}
        (work / f"{f.filename}.json").write_text(json.dumps({**record, "keys": keys}))

    data = [plan[0], *plan[3:]]
    with ThreadPoolExecutor(args.workers) as pool:
        for n, _ in enumerate(pool.map(one, data)):
            if n % 106 == 0:
                print(f"{n + 1}/{len(data)} files", file=sys.stderr)
    bundles: dict[str, list[bytes]] = {}
    sources: dict[str, list[dict]] = {}
    total = sum(d.bytes for _, d in centres.values())
    seen_keys = {}
    for f in data:  # in plan order, so each bundle keeps the plan's field order
        record = json.loads((work / f"{f.filename}.json").read_text())
        keys = record.pop("keys")
        total += record["bytes"]
        seen_keys.setdefault(f.field.name, keys)
        bundle = "hsurf.grib2.bz2" if f.step is None else f"step_{f.step:03d}.grib2.bz2"
        bundles.setdefault(bundle, []).append((work / f"{f.filename}.cut").read_bytes())
        sources.setdefault(bundle, []).append(record)
    for name, messages in bundles.items():
        (dest / "box1deg" / name).write_bytes(bz2.compress(b"".join(messages), 9))
    doc = {
        "provider": "Deutscher Wetterdienst (DWD), ICON-EU, opendata.dwd.de (CC BY 4.0)",
        "fetched_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "run": run.run_time.isoformat(),
        "box": vars(BOX_1DEG),
        "region_with_values": vars(REGION),
        "region_cells": int(keep.sum()),
        "cells_in_grid": int(keep.size),
        "steps_h": list(model.steps_h),
        "run_bytes_downloaded": total,
        "cell_centre_files": {
            k: {"url": d.url, "bytes": d.bytes, "sha256": d.sha256} for k, (_, d) in centres.items()
        },
        "grib_keys_by_field": seen_keys,
        "bundles": sources,
    }
    (dest / "box1deg" / "SOURCES.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(f"{len(plan)} files, {total / 1e9:.3f} GB downloaded → {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
