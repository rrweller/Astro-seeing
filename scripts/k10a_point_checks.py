"""K10a (ticket #136, D120): verify the Chile point stores, compare the check month with
the gridded Paranal store, and run the total-cloud consistency check. Read only: the
manifest is opened read-only (``mode=ro``), the stores are only read.

    pixi run python scripts/k10a_point_checks.py > reports/point_fetch_chile.json
"""

from __future__ import annotations

import dataclasses
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np

from astroseeing.download.timeseries import PointFetchConfig, group_points, read_point_store
from astroseeing.experiments.pointchecks import (
    compare_hourly,
    count_total_below_layers,
    grid_point_series,
)
from astroseeing.ingest.store import read_store
from astroseeing.paths import Paths
from astroseeing.provenance import provenance

PATHS = Paths.from_env()
CHILE_SL = PATHS.data_root / "era5/sl/chile@vars-lcc-mcc-hcc-zust-ishf-tcwv"
PARANAL_SL = PATHS.data_root / "era5/sl/paranal/2017-06.zarr"
#: Per short name: the Chile setting, the check-month setting, the gridded store's name.
VARIABLES = {
    "sp": ("chile_surface_pressure", "check_month_surface_pressure", "sp"),
    "t2m": ("chile_2m_temperature", "check_month_2m_temperature", "2t"),
    "tcc": ("chile_total_cloud", "check_month_total_cloud", "tcc"),
    "blh": ("chile_boundary_layer_height", "check_month_boundary_layer_height", "blh"),
}
FIRST_K10A_REQUEST = 9  # ts_requests 1-8 are K5's (D134)


class Stores:
    """The manifest's ``ts_stores`` and ``ts_requests``, read once without writing.

    The fetcher's ``TimeseriesRecords`` needs a ``Manifest``, which opens the database
    for writing (it creates and upgrades tables); this script must not."""

    def __init__(self, manifest: Path):
        con = sqlite3.connect(f"file:{manifest}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        self.stores = [dict(r) for r in con.execute("SELECT * FROM ts_stores ORDER BY id")]
        q = "SELECT * FROM ts_requests WHERE id >= ? ORDER BY id"
        self.requests = [dict(r) for r in con.execute(q, (FIRST_K10A_REQUEST,))]

    def find(self, group: str, site: str, short: str, cfg: PointFetchConfig) -> dict:
        want = (group, site, short, cfg.start.isoformat(), cfg.end.isoformat())
        cols = ("site_group", "site", "short_name", "start_date", "end_date")
        (row,) = [s for s in self.stores if tuple(s[c] for c in cols) == want]
        return row


def verify_stores(stores: Stores) -> list[dict]:
    out = []
    for short, (setting, _, _) in VARIABLES.items():
        cfg = PointFetchConfig.from_config(setting)
        t0 = np.datetime64(cfg.start.isoformat(), "s").astype(np.int64)
        t1 = np.datetime64(cfg.end.isoformat(), "s").astype(np.int64) + 86400
        want = np.arange(t0, t1, 3600, dtype=np.int64)
        for p in group_points(cfg):
            rec = stores.find(p.group, p.site, short, cfg)
            t, v, a = read_point_store(Path(rec["path"]))
            row = {
                "store_id": rec["id"],
                "point": p.site,
                "short_name": short,
                "serves": list(p.serves),
                "path": rec["path"],
                "hours": int(t.size),
                "every_hour_once": bool(t.size == want.size and np.array_equal(t, want)),
                "nan": int(np.isnan(v).sum()),
                "units": a["units"],
                "content_sha256": a["content_sha256"],
                "manifest_sha256_equal": rec["content_sha256"] == a["content_sha256"],
                "git": a["provenance"]["git"],
                "min": float(np.nanmin(v)),
                "max": float(np.nanmax(v)),
                "mean": float(np.nanmean(v.astype(np.float64))),
            }
            if short == "tcc":
                row["below_0"] = int((v < 0).sum())
                row["above_1"] = int((v > 1).sum())
            out.append(row)
    return out


def check_month(stores: Stores) -> dict:
    grid, _ = read_store(PARANAL_SL)
    out = {}
    for short, (_, setting, grid_name) in VARIABLES.items():
        cfg = PointFetchConfig.from_config(setting)
        (p,) = [q for q in group_points(cfg) if q.site == "paranal"]
        rec = stores.find(p.group, p.site, short, cfg)
        pt, pv, _ = read_point_store(Path(rec["path"]))
        gt, gv = grid_point_series(grid, grid_name, lon=p.lon, lat=p.lat)
        c = compare_hourly(pt, pv, gt, gv)
        out[short] = {
            "store_id": rec["id"],
            "store": rec["path"],
            "point": [p.lon, p.lat],
            "grid_hours": int(gt.size),
            **dataclasses.asdict(c),
        }
    return out


def consistency(stores: Stores) -> dict:
    """Per point, then per site: a site's count adds up all its surrounding points (a
    point shared by two sites counts for both)."""
    cfg = PointFetchConfig.from_config("chile_total_cloud")
    months = sorted(CHILE_SL.glob("*.zarr"))
    grids = [read_store(m)[0] for m in months]
    per_point = {}
    for p in group_points(cfg):
        rec = stores.find(p.group, p.site, "tcc", cfg)
        pt, pv, _ = read_point_store(Path(rec["path"]))
        idx = {int(x): i for i, x in enumerate(pt)}
        tcc, layers, missing = [], {k: [] for k in ("lcc", "mcc", "hcc")}, 0
        for g in grids:
            gt, _ = grid_point_series(g, "lcc", lon=p.lon, lat=p.lat)
            have = np.array([int(x) in idx for x in gt])
            missing += int((~have).sum())
            sel = np.flatnonzero(have)
            tcc.append(pv[[idx[int(x)] for x in gt[sel]]])
            for k in layers:
                layers[k].append(grid_point_series(g, k, lon=p.lon, lat=p.lat)[1][sel])
        lmh = [np.concatenate(layers[k]) for k in ("lcc", "mcc", "hcc")]
        c = count_total_below_layers(np.concatenate(tcc), *lmh)
        per_point[p.site] = {
            "store_id": rec["id"],
            "serves": list(p.serves),
            "missing_in_point": missing,
            **dataclasses.asdict(c),
        }
    per_site: dict[str, dict] = {}
    for name, r in per_point.items():
        for s in r["serves"]:
            d = per_site.setdefault(s, {"points": [], "hours": 0, "below": 0, "nan_hours": 0})
            d["points"].append(name)
            for k in ("hours", "below", "nan_hours"):
                d[k] += r[k]
    return {"months": [m.name for m in months], "per_point": per_point, "per_site": per_site}


def main() -> int:
    stores = Stores(PATHS.manifest)
    inputs = {
        "chile_sl": str(CHILE_SL),
        "paranal_sl": str(PARANAL_SL),
        "settings": {k: list(v) for k, v in VARIABLES.items()},
    }
    keep = ("id", "key", "state", "attempts", "cds_request_id", "created_at",
            "submitted_at", "updated_at")  # fmt: skip
    out = {
        "provenance": provenance(inputs, {"ts_requests": [r["id"] for r in stores.requests]}),
        "stores": verify_stores(stores),
        "check_month": check_month(stores),
        "consistency": consistency(stores),
        "requests": [{k: r[k] for k in keep} for r in stores.requests],
    }
    json.dump(out, sys.stdout, indent=1, default=str)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
