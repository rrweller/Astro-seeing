# %% [markdown]
# # Haslebacher et al. 2022: (a) their code vs ours at Paranal; (b) Table 4's start levels
#
# (a): ticket #109 (roadmap K9a), spec #107, D19, D28 (a), D57 item 9, D97.
# (b): ticket #113 (roadmap K9e), D28 (b), D57 item 4, D101; section at the end.
# Report: `reports/repro_haslebacher2022.md`.
#
# Their `climxa.ERA5_seeing_calc` (GPL-3.0, `external/haslebacher`, unmodified) and our
# physics run on identical hourly columns at Paranal's nearest grid point (−24.75, −70.50),
# April 2016 – January 2018, all 24 UTC hours, on their 28 levels from 900 hPa to 50 hPa,
# with k = 1 in both and their seeing calibration divided out. The calculation is in
# `astroseeing.repro.haslebacher`; this notebook only runs it, writes the golden file and
# draws the plot.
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
from astroseeing.repro.haslebacher import PAPER, paper_results

REPO = Path(__file__).resolve().parents[1]
GOLDEN = REPO / "tests" / "golden" / f"{PAPER}.json"
FIGURE = REPO / "reports" / "figures" / "haslebacher2022_monthly.png"

# %%
results = paper_results()
write_golden(GOLDEN, PAPER, results)

# %%
rows = []
for r in results:
    if "month" not in r.settings:
        continue  # (b)'s results are tabled at the end
    s, t = r.statistics, r.target["mean_seeing"]
    ok = meets_target(r)
    rows.append((r.variant, r.status, s, t, s["mean_seeing"] / t - 1.0, ok, r.settings["month"]))

print(
    "| variant | status | hours | ours mean″ | theirs mean″ | rel. diff | max hourly | in 0.1 % |"
)
print("|---|---|---|---|---|---|---|---|")
for v, status, s, t, rel, ok, _ in rows:
    print(
        f"| {v} | {status} | {s['hours']} | {s['mean_seeing']:.6f} | {t:.6f} | {rel:+.3e} "
        f"| {s['max_rel_diff_hourly']:.3e} | {'yes' if ok else 'no'} |"
    )

gating = [x for x in rows if x[1] == "gating"]
print(f"\ngating months: {len(gating)}, within tolerance: {sum(x[5] for x in gating)}")
for key in ("hours", "hours_dropped_nonfinite", "hours_start_level_underground",
            "masked_levels", "unstable_layers", "invalid_slabs", "level_nonfinite"):  # fmt: skip
    for status in ("gating", "informational"):
        tot = sum(int(x[2][key]) for x in rows if x[1] == status)
        print(f"total {key} ({status}): {tot}")

# %%
months = [x[6] for x in gating]
masked = {x[6]: x for x in rows if x[1] == "informational"}
x = np.arange(len(months))
fig, (ax0, ax1) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
ax0.plot(x, [g[3] for g in gating], "o-", label="their code")
ax0.plot(x, [g[2]["mean_seeing"] for g in gating], "x--", label="ours (their settings)")
ax0.plot(x, [masked[m][2]["mean_seeing"] for m in months], "s:", label="ours, masked (info)")
ax0.set_ylabel("monthly mean seeing, k = 1 (″)")
ax0.legend()
ax1.plot(x, [abs(g[4]) for g in gating], "o-", label="|monthly mean diff| (gating)")
ax1.plot(x, [g[2]["max_rel_diff_hourly"] for g in gating], "x--", label="max hourly diff")
ax1.axhline(1e-3, color="r", lw=1, label="tolerance 0.1 %")
ax1.set_yscale("log")
ax1.set_ylabel("relative difference")
ax1.set_xticks(x, months, rotation=60, fontsize=8)
ax1.legend(fontsize=8)
fig.suptitle("Haslebacher et al. 2022 at Paranal: their code vs ours, Apr 2016 – Jan 2018")
fig.tight_layout()
FIGURE.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(FIGURE, dpi=120)
print(f"wrote {GOLDEN.relative_to(REPO)} and {FIGURE.relative_to(REPO)}", file=sys.stderr)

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

# %% [markdown]
# ## (b) Table 4's start levels from 1979–2020 ERA5 surface pressure
#
# The time-mean surface pressure at each site's nearest grid point (K5's point stores,
# D134), and the closest of their 28 levels by their code's rule (scanned from 1000 hPa
# up, first of equally close kept). Gated per site on Table 4's level, exactly.

# %%
from astroseeing.repro.haslebacher import LEVEL_VARIANT_GRID, LEVEL_VARIANTS_ADDED

level_names = {v.name for v in LEVEL_VARIANT_GRID + LEVEL_VARIANTS_ADDED}
levels = [r for r in results if r.variant in level_names]
print("| site | variant | status | hours | mean sp (hPa) | picked | 2nd | margin (hPa) "
      "| target | match |")  # fmt: skip
print("|---|---|---|---|---|---|---|---|---|---|")
for r in levels:
    s = r.statistics
    print(
        f"| {r.site} | {r.variant} | {r.status} | {s['hours']} | {s['mean_sp_hpa']:.2f} "
        f"| {s['level_hpa']:.0f} ({s['distance_hpa']:.2f}) "
        f"| {s['second_level_hpa']:.0f} ({s['second_distance_hpa']:.2f}) "
        f"| {s['margin_hpa']:.2f} | {r.target['level_hpa']:.0f} "
        f"| {'yes' if meets_target(r) else 'no'} |"
    )
gate_b = [r for r in levels if r.status == "gating"]
print(f"\ngating sites: {len(gate_b)}, matching Table 4: {sum(meets_target(r) for r in gate_b)}")
for r in levels:
    print(f"inputs {r.site}/{r.variant}: {r.inputs}")

# %%
FIG_B = REPO / "reports" / "figures" / "haslebacher2022_levels.png"
fig, ax = plt.subplots(figsize=(9, 4.5))
xs = np.arange(len(gate_b))
for i, r in enumerate(gate_b):
    s = r.statistics
    ax.vlines(i, s["min_sp_hpa"], s["max_sp_hpa"], color="0.75", lw=6)
    ax.plot(i, s["mean_sp_hpa"], "ko", label="mean sp 1979–2020" if i == 0 else None)
    ax.plot(i, r.target["level_hpa"], "r_", ms=22, mew=2,
            label="Table 4 level" if i == 0 else None)  # fmt: skip
for p in (750, 775, 800, 825, 850, 875, 900, 925, 950, 975, 1000):
    ax.axhline(p, color="0.9", lw=0.8, zorder=0)
ax.set_xticks(xs, [r.site for r in gate_b], rotation=30, fontsize=8)
ax.set_ylabel("surface pressure (hPa); grey: hourly range")
ax.invert_yaxis()
ax.legend(fontsize=8)
ax.set_title("Haslebacher et al. 2022 (b): mean ERA5 surface pressure and Table 4's level")
fig.tight_layout()
fig.savefig(FIG_B, dpi=120)
print(f"wrote {FIG_B.relative_to(REPO)}", file=sys.stderr)
