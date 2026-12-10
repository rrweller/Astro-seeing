"""K10a (ticket #136, D120): verify the Chile point stores, compare the check month with
the gridded Paranal store, and run the total-cloud consistency check. Read only.

    pixi run python scripts/k10a_point_checks.py > reports/point_fetch_chile.json
"""

from __future__ import annotations

import json
import sqlite3
import sys

import numpy as np

from astroseeing.download.timeseries import PointFetchConfig, group_points, read_point_store
from astroseeing.experiments.pointchecks import (
    compare_hourly,
    count_total_below_layers,
    grid_point_series,
)
from astroseeing.ingest.store import read_store
from astroseeing.paths import Paths

PATHS = Paths.from_env()
TS = PATHS.data_root / "era5/sl_timeseries"
CHILE_SL = PATHS.data_root / "era5/sl/chile@vars-lcc-mcc-hcc-zust-ishf-tcwv"
PARANAL_SL = PATHS.data_root / "era5/sl/paranal/2017-06.zarr"
SETTINGS = {
    "sp": "chile_surface_pressure",
    "t2m": "chile_2m_temperature",
    "tcc": "chile_total_cloud",
    "blh": "chile_boundary_layer_height",
}
GRID_NAME = {"sp": "sp", "t2m": "2t", "tcc": "tcc", "blh": "blh"}  # gridded store names


def manifest_rows() -> dict[str, dict]:
    """``ts_stores`` and ``ts_requests`` from a read-only connection."""
    con = sqlite3.connect(f"file:{PATHS.manifest}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    stores = {r["path"]: dict(r) for r in con.execute("SELECT * FROM ts_stores")}
    reqs = [dict(r) for r in con.execute("SELECT * FROM ts_requests ORDER BY id")]
    return {"stores": stores, "requests": reqs}


def verify_stores(man: dict) -> list[dict]:
    out = []
    for short, setting in SETTINGS.items():
        cfg = PointFetchConfig.from_config(setting)
        t0 = np.datetime64(cfg.start.isoformat(), "s").astype(np.int64)
        t1 = np.datetime64(cfg.end.isoformat(), "s").astype(np.int64) + 86400
        want = np.arange(t0, t1, 3600, dtype=np.int64)
        for p in group_points(cfg):
            path = TS / p.group / p.site / f"{short}_{cfg.start:%Y%m%d}-{cfg.end:%Y%m%d}.zarr"
            t, v, a = read_point_store(path)
            rec = man["stores"].get(str(path))
            row = {
                "point": p.site,
                "short_name": short,
                "serves": list(p.serves),
                "path": str(path),
                "hours": int(t.size),
                "every_hour_once": bool(t.size == want.size and np.array_equal(t, want)),
                "nan": int(np.isnan(v).sum()),
                "units": a["units"],
                "content_sha256": a["content_sha256"],
                "manifest_sha256_equal": bool(rec and rec["content_sha256"] == a["content_sha256"]),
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


def check_month() -> dict:
    grid, _ = read_store(PARANAL_SL)
    out = {}
    for short, gname in GRID_NAME.items():
        path = TS / "haslebacher2022/paranal" / f"{short}_20170601-20170630.zarr"
        pt, pv, _ = read_point_store(path)
        gt, gv = grid_point_series(grid, gname, lon=-70.5, lat=-24.75)
        c = compare_hourly(pt, pv, gt, gv)
        out[short] = {"store": str(path), "grid_hours": int(gt.size), **c.__dict__}
    return out


def consistency() -> dict:
    cfg = PointFetchConfig.from_config("chile_total_cloud")
    months = sorted(CHILE_SL.glob("*.zarr"))
    stores = [read_store(m)[0] for m in months]
    per_point = {}
    for p in group_points(cfg):
        pt, pv, _ = read_point_store(TS / p.group / p.site / "tcc_20210101-20251231.zarr")
        idx = {int(x): i for i, x in enumerate(pt)}
        tcc, lmh, missing = [], {k: [] for k in ("lcc", "mcc", "hcc")}, 0
        for g in stores:
            gt, _ = grid_point_series(g, "lcc", lon=p.lon, lat=p.lat)
            have = np.array([int(x) in idx for x in gt])
            missing += int((~have).sum())
            sel = np.flatnonzero(have)
            tcc.append(pv[[idx[int(x)] for x in gt[sel]]])
            for k in lmh:
                lmh[k].append(grid_point_series(g, k, lon=p.lon, lat=p.lat)[1][sel])
        c = count_total_below_layers(
            np.concatenate(tcc), *(np.concatenate(lmh[k]) for k in ("lcc", "mcc", "hcc"))
        )
        per_point[p.site] = {"serves": list(p.serves), "missing_in_point": missing, **c.__dict__}
    per_site: dict[str, dict] = {}
    for name, r in per_point.items():
        for s in r["serves"]:
            d = per_site.setdefault(s, {"points": [], "hours": 0, "below": 0, "nan_hours": 0})
            d["points"].append(name)
            for k in ("hours", "below", "nan_hours"):
                d[k] += r[k]
    return {"months": len(months), "per_point": per_point, "per_site": per_site}


def main() -> int:
    man = manifest_rows()
    out = {
        "stores": verify_stores(man),
        "check_month": check_month(),
        "consistency": consistency(),
        "requests": [
            {
                k: r.get(k)
                for k in (
                    "id",
                    "key",
                    "state",
                    "attempts",
                    "cds_request_id",
                    "submitted_at",
                    "updated_at",
                    "created_at",
                )
            }
            for r in man["requests"]
        ],
    }
    json.dump(out, sys.stdout, indent=1, default=str)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
