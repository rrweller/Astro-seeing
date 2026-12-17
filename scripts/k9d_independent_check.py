"""K9d bug hunt (spec #107 "Missed tolerances" step 1): an independent recomputation of
the O&S main run's hourly J, with no reader or physics code from this repo.

Reads the raw Zarr arrays of one Paranal half-month store, forms the bilinear site value
by hand, writes eq. 7 out literally (midpoint T, log-p midpoint P, θ, finite differences),
integrates the slabs by hand, and compares with the module's native-layer integral for
every dark hour of the Appendix B nights in that store. Prints the largest relative
differences. Reads only; writes nothing.

Usage: pixi run python scripts/k9d_independent_check.py [store-name]
"""

from __future__ import annotations

import sys

import numpy as np
import zarr

from astroseeing.paths import Paths
from astroseeing.physics.profile import OS2018_MODEL, compute_profile
from astroseeing.repro import Bilinear, dark_time, read_site
from astroseeing.repro.osborn_sarazin import NIGHTS_APPENDIX_B, PARANAL, native_j

G = 9.80665  # g₀, written out so nothing comes from the repo's constants


def main(name: str) -> None:
    root = Paths.from_env().data_root
    path = root / "era5" / "pl" / "paranal" / name
    static_path = sorted((root / "era5" / "static" / "paranal").glob("*.zarr"))[0]
    g = zarr.open_group(str(path), mode="r")
    st = zarr.open_group(str(static_path), mode="r")
    lat, lon = PARANAL.lat, PARANAL.lon

    def corners(la, lo):
        la, lo = list(la), list(lo)
        return la.index(-24.5), la.index(-24.75), lo.index(-70.5), lo.index(-70.25)

    wy, wx = (lat + 24.5) / -0.25, (lon + 70.5) / 0.25

    def bil(a, idx):  # a[..., lat, lon]
        i0, i1, j0, j1 = idx
        return ((1 - wy) * (1 - wx) * a[..., i0, j0] + (1 - wy) * wx * a[..., i0, j1]
                + wy * (1 - wx) * a[..., i1, j0] + wy * wx * a[..., i1, j1])  # fmt: skip

    times = g["time"][:].astype("datetime64[s]")
    dark = dark_time(times, lat, lon, NIGHTS_APPENDIX_B)
    idx = np.flatnonzero(dark)
    if idx.size == 0:
        raise SystemExit(f"{name}: no dark hour of the Appendix B nights")
    cg = corners(g["latitude"][:], g["longitude"][:])
    p = g["level"][:]
    z_all = bil(g["z"][idx].astype(np.float64), cg) / G
    t_all, u_all, v_all = (bil(g[k][idx].astype(np.float64), cg) for k in ("t", "u", "v"))
    oro = bil(st["z"][0].astype(np.float64), corners(st["latitude"][:], st["longitude"][:])) / G

    site, top = PARANAL.altitude_m, PARANAL.altitude_m + 1000.0
    col_j, gl_j = [], []
    for h in range(idx.size):
        ok = z_all[h] > oro
        z, t, u, v, pp = z_all[h][ok], t_all[h][ok], u_all[h][ok], v_all[h][ok], p[ok]
        pm = np.sqrt(pp[:-1] * pp[1:])
        tm = 0.5 * (t[:-1] + t[1:])
        th = tm * (1000.0 / pm) ** 0.286
        dz = np.diff(z)
        dth = np.diff(t * (1000.0 / pp) ** 0.286) / dz
        s2 = (np.diff(u) / dz) ** 2 + (np.diff(v) / dz) ** 2
        big_l = np.sqrt(2.0 * s2 / ((G / th) * dth))  # eq. 5, E = S²
        cn2 = 6.0 * (80e-6 * pm / (tm * th)) ** 2 * big_l ** (4.0 / 3.0) * dth**2  # eq. 7
        zb, zt = z[:-1], z[1:]

        def above(x, cn2=cn2, zb=zb, zt=zt):
            return float(np.sum(cn2 * np.clip(zt - np.maximum(x, zb), 0.0, None)))

        col_j.append(above(site))
        gl_j.append(above(site) - above(top) + above(oro) - above(oro + 1000.0))
    col_j, gl_j = np.array(col_j), np.array(gl_j)

    cols = read_site([path], lat=lat, lon=lon, rule=Bilinear(), start=str(times[0]),
                     end=str(times[-1] + np.timedelta64(1, "h")),
                     static_store=static_path, data_root=root).select(dark)  # fmt: skip
    res = compute_profile(cols.z_m, cols.t_k, cols.u, cols.v, cols.p_hpa, OS2018_MODEL,
                          surface_height_m=cols.orography_m)  # fmt: skip
    s = res.slabs
    n = native_j(res.cn2, s.z_bot, s.z_top, s.valid, site_m=site, z_g=cols.orography_m)
    print(f"{name}: {idx.size} dark hours, bilinear model ground {oro:.1f} m")
    print("largest relative difference, column above the site:",
          float(np.max(np.abs(n.total - n.relocated - col_j) / col_j)))  # fmt: skip
    print("largest relative difference, ground layer (moved-up layer included):",
          float(np.max(np.abs(n.ground_layer - gl_j) / gl_j)))  # fmt: skip


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2016-07-17_2016-07-31.zarr")
