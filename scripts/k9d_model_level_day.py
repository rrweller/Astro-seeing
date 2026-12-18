"""K9d, added after the fact (spec #107 step 5, D100a): how much do 29 pressure levels
weaken O&S's emulated seeing against ERA5's own model levels, on the one model-level day
we hold?

Exploratory evidence for the miss, not a reproduction result: informational, not in the
golden file (its input lives only on /staging, which is not durable). Reads the K4 test
request (`ml/measure-paranal/2023-06-21`, model levels 49–137, t q u v, plus z and lnsp on
level 1; `reports/k4_model_level_test.md`) and the Chile pressure-level store for the same
hours, and runs both through the main run's settings: bilinear site value, eq. 7 with
k = 6.0, the 250 m grid with the layer from the model ground to 1 km above it moved up,
dark time on the nights beginning 2023-06-20 and 2023-06-21. Analyses on both sides (the
CDS serves ERA5 complete analyses at these hours), so this isolates the levels, not
forecasts against analyses. Writes nothing under /data.

Usage: pixi run python scripts/k9d_model_level_day.py [out.json]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from astroseeing.constants import G0, OS_SPLIT_HEIGHT, OSBORN_SARAZIN2018
from astroseeing.ingest.decode import decode_grib
from astroseeing.paths import Paths
from astroseeing.physics.modellevels import model_level_heights
from astroseeing.physics.optics import seeing_with_convention
from astroseeing.physics.profile import OS2018_MODEL, compute_profile
from astroseeing.provenance import git_state, software_versions
from astroseeing.repro import Bilinear, HourGrid, dark_time, read_site
from astroseeing.repro.osborn_sarazin import PARANAL, grid_j

ML = Path("/staging/grib/ml__measure-paranal__2023-06-21.grib")
ZL = Path("/staging/grib/ml__measure-paranal-zlnsp__2023-06-21.grib")
TIMES = [f"2023-06-21T{h:02d}:00" for h in (*range(12), 23)]
GRID = {"nlat": 5, "nlon": 5}
NIGHTS = ("2023-06-20", "2023-06-21")


def _pv(path: Path) -> np.ndarray:
    import eccodes as ec

    with open(path, "rb") as f:
        h = ec.codes_grib_new_from_file(f)
        try:
            return np.asarray(ec.codes_get_array(h, "pv"), dtype=np.float64)
        finally:
            ec.codes_release(h)


def _bilinear(a: np.ndarray, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """a[..., lat, lon] at Paranal, the four surrounding points, linear in degrees."""
    i0 = int(np.flatnonzero(lat >= PARANAL.lat)[-1])
    j0 = int(np.flatnonzero(lon <= PARANAL.lon)[-1])
    wy = (PARANAL.lat - lat[i0]) / (lat[i0 + 1] - lat[i0])
    wx = (PARANAL.lon - lon[j0]) / (lon[j0 + 1] - lon[j0])
    return ((1 - wy) * (1 - wx) * a[..., i0, j0] + (1 - wy) * wx * a[..., i0, j0 + 1]
            + wy * (1 - wx) * a[..., i0 + 1, j0] + wy * wx * a[..., i0 + 1, j0 + 1])  # fmt: skip


def _per_hour(name: str, levels: np.ndarray) -> dict[str, int]:
    n = levels.sum(axis=-1)
    return {f"{name}_min": int(n.min()), f"{name}_max": int(n.max())}


def _seeing(z, t, u, v, p_hpa, ground):
    site = PARANAL.altitude_m
    res = compute_profile(z, t, u, v, p_hpa, OS2018_MODEL, surface_height_m=ground)
    s = res.slabs
    split = grid_j(res.cn2, s.z_bot, s.z_top, s.valid, site_m=site,
                   z_g=np.full(z.shape[0], ground))  # fmt: skip
    conv = OSBORN_SARAZIN2018
    return {
        "total": seeing_with_convention(split.total, conv),
        "free_atmosphere": seeing_with_convention(split.free_atmosphere, conv),
        "ground_layer": seeing_with_convention(split.ground_layer, conv),
        "relocated_bins_below_column": int(split.relocated_bins_below_column.sum()),
        **_per_hour("levels_in_moved_up_layer", (z > ground) & (z <= ground + OS_SPLIT_HEIGHT)),
        **_per_hour("levels_in_observatory_km", (z > site) & (z <= site + OS_SPLIT_HEIGHT)),
    }


def main(out: Path | None) -> dict:
    levels = list(range(49, 138))
    ml = decode_grib(ML, {"short_names": ["t", "q", "u", "v"], "levels": levels,
                          "times": TIMES, "grid": GRID})  # fmt: skip
    zl = decode_grib(ZL, {"short_names": ["z", "lnsp"], "levels": [1], "times": TIMES,
                          "grid": GRID})  # fmt: skip
    pv = _pv(ML)
    n = pv.size // 2  # 138 half levels for L137
    a_half, b_half = pv[:n][48:], pv[n:][48:]  # half levels 48 … 137 (top → surface)
    sp = np.exp(zl.data["lnsp"][:, 0].astype(np.float64))  # (time, lat, lon), Pa
    zs = zl.data["z"][:, 0].astype(np.float64) / G0
    move = lambda x: np.moveaxis(np.asarray(x, np.float64), 1, -1)  # noqa: E731 (t, lat, lon, lev)
    z_full, _, p_half = model_level_heights(move(ml.data["t"]), move(ml.data["q"]), sp, zs,
                                            a_half, b_half)  # fmt: skip
    p_full = 0.5 * (p_half[..., :-1] + p_half[..., 1:]) / 100.0  # hPa
    lat, lon = ml.lat, (ml.lon + 180.0) % 360.0 - 180.0  # the GRIB gives 289–290° E

    def site(x):  # (t, lat, lon, lev) → (t, lev) bottom → top
        return _bilinear(np.moveaxis(x, -1, 1), lat, lon)[..., ::-1]

    zm, tm = site(z_full), site(move(ml.data["t"]))
    um, vm, pm = site(move(ml.data["u"])), site(move(ml.data["v"])), site(p_full)
    ground_ml = float(_bilinear(zs[0], lat, lon))

    times = np.array(TIMES, dtype="datetime64[s]")
    dark = dark_time(times, PARANAL.lat, PARANAL.lon, NIGHTS)

    root = Paths.from_env().data_root
    pl = sorted((root / "era5" / "pl" / "chile").glob("2023-06*.zarr"))
    static = sorted((root / "era5" / "static" / "chile").glob("*.zarr"))[0]
    cols = read_site(pl, lat=PARANAL.lat, lon=PARANAL.lon, rule=Bilinear(), start=TIMES[0],
                     end="2023-06-22T00:00", static_store=static, data_root=root,
                     expected=HourGrid(utc_hours=(*range(12), 23)))  # fmt: skip
    keep = np.isin(cols.times, times)
    cols = cols.select(keep)
    if not np.array_equal(cols.times, times):
        raise ValueError("the pressure-level store lacks some of the model-level hours")

    m = _seeing(zm[dark], tm[dark], um[dark], vm[dark], pm[dark], ground_ml)
    p = _seeing(cols.z_m[dark], cols.t_k[dark], cols.u[dark], cols.v[dark], cols.p_hpa,
                cols.orography_m)  # fmt: skip
    result = {
        "note": "added after the fact (D100a): exploratory, informational, not in the golden file",
        "inputs": {
            "model_levels": str(ML),
            "z_lnsp": str(ZL),
            "pressure_levels": [str(x) for x in pl],
            "static": str(static),
        },
        "git": git_state(),
        "software": software_versions(),
        "dark_hours": int(dark.sum()),
        "model_ground_m": {"model_levels": ground_ml, "pressure_levels": cols.orography_m},
        "median_seeing_arcsec": {},
        "ratio_j_model_over_pressure_median": {},
        "counts": {
            k: {"model_levels": m[k], "pressure_levels": p[k]}
            for k in m
            if k not in ("total", "free_atmosphere", "ground_layer")
        },
    }
    for c in ("total", "free_atmosphere", "ground_layer"):
        result["median_seeing_arcsec"][c] = {"model_levels": float(np.median(m[c])),
                                             "pressure_levels": float(np.median(p[c]))}  # fmt: skip
        result["ratio_j_model_over_pressure_median"][c] = float(
            np.median((m[c] / p[c]) ** (5.0 / 3.0))
        )
    text = json.dumps(result, indent=2)
    if out is not None:
        out.write_text(text + "\n")
    print(text)
    return result


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
