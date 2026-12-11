# %% [markdown]
# # Haslebacher et al. 2022 (a): their code vs ours, month by month
#
# Paranal: ticket #109 (roadmap K9a), D97. Mauna Kea and San Pedro Mártir: ticket #114
# (roadmap K9f), D102. Spec #107, D19, D28 (a), D57 item 9. Report:
# `reports/repro_haslebacher2022.md`.
#
# Their `climxa.ERA5_seeing_calc` (GPL-3.0, `external/haslebacher`, unmodified) and our
# physics run on identical hourly columns at each site's nearest grid point, on their 28
# levels from the site's Table 4 level up to 50 hPa, with k = 1 in both and their seeing
# calibration divided out:
#
# * Paranal (−24.75, −70.50), 900 hPa, April 2016 – January 2018, all 24 UTC hours;
# * Mauna Kea (19.75, −155.50), 800 hPa, 2006–2007, the TMT box's Night window, 04–16 UTC;
# * San Pedro Mártir (31.00, −115.50), 850 hPa, 2006–2007, the TMT box's Night window, 02–14 UTC.
#
# The calculation is in `astroseeing.repro.haslebacher`; this notebook only runs it,
# writes the golden file and draws the plots.
#
# Run on the CT: `pixi run python notebooks/haslebacher2022.py`

# %%
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from astroseeing.repro import meets_target, write_golden
from astroseeing.repro.haslebacher import PAPER, SITES, paper_results

REPO = Path(__file__).resolve().parents[1]
GOLDEN = REPO / "tests" / "golden" / f"{PAPER}.json"
FIGURES = REPO / "reports" / "figures"

# %%
results = paper_results()
write_golden(GOLDEN, PAPER, results)

# %%
rows = []
for r in results:
    s, t = r.statistics, r.target["mean_seeing"]
    ok = meets_target(r)
    rows.append(
        (r.site, r.variant, r.status, s, t, s["mean_seeing"] / t - 1.0, ok, r.settings["month"])
    )

print(
    "| site | variant | status | hours | ours mean″ | theirs mean″ | rel. diff | max hourly "
    "| in 0.1 % |"
)
print("|---|---|---|---|---|---|---|---|---|")
for site, v, status, s, t, rel, ok, _ in rows:
    print(
        f"| {site} | {v} | {status} | {s['hours']} | {s['mean_seeing']:.6f} | {t:.6f} "
        f"| {rel:+.3e} | {s['max_rel_diff_hourly']:.3e} | {'yes' if ok else 'no'} |"
    )

for setup in SITES:
    mine = [x for x in rows if x[0] == setup.site]
    gating = [x for x in mine if x[2] == "gating"]
    print(f"\n{setup.site}: gating months {len(gating)}, within tolerance "
          f"{sum(x[6] for x in gating)}")  # fmt: skip
    for key in ("hours", "hours_dropped_nonfinite", "hours_start_level_underground",
                "masked_levels", "unstable_layers", "invalid_slabs", "level_nonfinite"):  # fmt: skip
        for status in ("gating", "informational"):
            tot = sum(int(x[3][key]) for x in mine if x[2] == status)
            print(f"  total {key} ({status}): {tot}")

# %%
for setup in SITES:
    gating = [x for x in rows if x[0] == setup.site and x[2] == "gating"]
    masked = {x[7]: x for x in rows if x[0] == setup.site and x[2] == "informational"}
    months = [g[7] for g in gating]
    x = np.arange(len(months))
    fig, (ax0, ax1) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    ax0.plot(x, [g[4] for g in gating], "o-", label="their code")
    ax0.plot(x, [g[3]["mean_seeing"] for g in gating], "x--", label="ours (their settings)")
    ax0.plot(x, [masked[m][3]["mean_seeing"] for m in months], "s:",
             label="ours, masked (info)")  # fmt: skip
    ax0.set_ylabel("monthly mean seeing, k = 1 (″)")
    ax0.legend()
    ax1.plot(x, [abs(g[5]) for g in gating], "o-", label="|monthly mean diff| (gating)")
    ax1.plot(x, [g[3]["max_rel_diff_hourly"] for g in gating], "x--", label="max hourly diff")
    ax1.axhline(1e-3, color="r", lw=1, label="tolerance 0.1 %")
    ax1.set_yscale("log")
    ax1.set_ylabel("relative difference")
    ax1.set_xticks(x, months, rotation=60, fontsize=8)
    ax1.legend(fontsize=8)
    fig.suptitle(
        f"Haslebacher et al. 2022 at {setup.site}: their code vs ours, "
        f"{months[0]} – {months[-1]}, {setup.start_level_hpa:.0f} hPa start"
    )
    fig.tight_layout()
    figure = FIGURES / f"haslebacher2022_monthly_{setup.site}.png"
    figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(figure, dpi=120)
    plt.close(fig)
    print(f"wrote {figure.relative_to(REPO)}", file=sys.stderr)
print(f"wrote {GOLDEN.relative_to(REPO)}", file=sys.stderr)

# %% [markdown]
# ## D57 item 1's check: "z at or below the orography" vs "p above surface pressure"
#
# Paranal's single-level stores hold surface pressure, so both underground tests can be
# compared at the start level, hour by hour, at the same nearest grid point.

# %%
import zarr

from astroseeing.paths import Paths
from astroseeing.repro import Nearest, read_site
from astroseeing.repro.haslebacher import PARANAL, site_stores
from astroseeing.repro.reader import store_id
from astroseeing.repro.rules import COORD_DECIMALS

root = Paths.from_env().data_root
pl, static = site_stores(PARANAL, root)
cols = read_site(
    pl, lat=PARANAL.lat, lon=PARANAL.lon, rule=Nearest(),
    start=PARANAL.months[0], end=np.datetime64(PARANAL.months[-1], "M") + np.timedelta64(1, "M"),
    static_store=static, levels=[PARANAL.start_level_hpa],
)  # fmt: skip
((pt_lat, pt_lon),) = cols.points
sp_t, sp_v = [], []
for path in sorted((root / "era5/sl/paranal").glob("*.zarr")):
    g = zarr.open_group(str(path), mode="r")
    print(f"input {store_id(path, root)} {g.attrs['content_sha256']}")
    lat = np.round(g["latitude"][...], COORD_DECIMALS)
    lon = np.round((g["longitude"][...] + 180.0) % 360.0 - 180.0, COORD_DECIMALS)
    iy, ix = int(np.flatnonzero(lat == pt_lat)[0]), int(np.flatnonzero(lon == pt_lon)[0])
    sp_t.append(g["time"][...])
    sp_v.append(g["sp"][:, iy, ix] / 100.0)
order = np.argsort(np.concatenate(sp_t))
sp_hpa = np.concatenate(sp_v)[order]
assert np.array_equal(np.concatenate(sp_t)[order].astype(np.int64), cols.times.astype(np.int64))
by_height = cols.z_m[:, 0] <= cols.orography_m
by_pressure = PARANAL.start_level_hpa > sp_hpa
off = by_height != by_pressure
dz = cols.z_m[off, 0] - cols.orography_m
print(f"hours {off.size}, z<=orography {by_height.sum()}, p>sp {by_pressure.sum()}")
print(f"disagree {off.sum()}: sp {sp_hpa[off].min():.3f}–{sp_hpa[off].max():.3f} hPa,")
print(f"z−orography {dz.min():.3f}–{dz.max():.3f} m; mean sp {sp_hpa.mean():.2f} hPa")
