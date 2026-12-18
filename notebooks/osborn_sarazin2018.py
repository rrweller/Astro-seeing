# %% [markdown]
# # Osborn & Sarazin 2018 at Paranal: the agreed emulation of their ECMWF seeing
#
# Ticket #112 (roadmap K9d), spec #107, D19, D57 item 8, D66 item 7, D100. Report:
# `reports/repro_osborn_sarazin2018.md`.
#
# The main run: the 79 Appendix B nights, dark time (Sun below −18°), z, T, u, v bilinear
# over the four surrounding points with underground levels masked by the bilinear model
# ground, eq. 7 as printed (k = 6.0, 80×10⁻⁶), Cₙ² on the 250 m grid above 2635 m with
# the layer from our model ground to 1 km above it moved up to the observatory, the split
# at 1 km above the observatory, ε = 0.98 λ/r₀ at 500 nm, zenith. Gated on Table 3's
# ECMWF medians 0.62″ / 0.41″ / 0.45″ within ±0.1″. The grid and night lists were
# committed (62255dc) before this first ran on real data. The calculation is in
# `astroseeing.repro.osborn_sarazin`; this notebook only runs it, writes the golden
# file, prints the tables and draws the figure.
#
# Run on the CT: `pixi run python notebooks/osborn_sarazin2018.py`

# %%
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from astroseeing.repro import meets_target, write_golden
from astroseeing.repro.osborn_sarazin import (
    COMPONENTS,
    DIAGNOSTIC,
    PAPER,
    TARGETS,
    TOLERANCE,
    VARIANT_GRID,
    paper_results,
)

logging.basicConfig(level=logging.WARNING)

REPO = Path(__file__).resolve().parents[1]
GOLDEN = REPO / "tests" / "golden" / f"{PAPER}.json"
FIGURE = REPO / "reports" / "figures" / "osborn_sarazin2018_medians.png"

# %%
results = paper_results()
write_golden(GOLDEN, PAPER, results)
by = {r.variant: r for r in results}

# %%
print(
    "| variant | status | total″ (Q1–Q3) | free atmosphere″ (Q1–Q3) | ground layer″ (Q1–Q3) | hours |"
)
print("|---|---|---|---|---|---|")
for v in [x.name for x in VARIANT_GRID] + [DIAGNOSTIC]:
    cells = []
    for c in COMPONENTS:
        r = by[f"{v}/{c}"]
        s = r.statistics
        ok = meets_target(r)
        mark = "" if ok is None else (" ✓" if ok else " ✗")
        cells.append(f"{s['median']:.3f} ({s['q1']:.3f}–{s['q3']:.3f}){mark}")
    r = by[f"{v}/total"]
    print(f"| `{v}` | {r.status} | {' | '.join(cells)} | {r.statistics['hours']} |")
print("| Table 3, ECMWF | target | "
      + " | ".join(f"{TARGETS[c]['median']:.2f} ({TARGETS[c]['q1']:.2f}–{TARGETS[c]['q3']:.2f})"
                   for c in COMPONENTS) + " | |")  # fmt: skip

print(
    "\n| variant | z_g (m) | masked levels | non-finite levels | slabs ∂θ/∂z ≤ 0 "
    "| moved-up points under the column | grid points above the top | top level (m) |"
)
print("|---|---|---|---|---|---|---|---|")
for v in [x.name for x in VARIANT_GRID]:
    s = by[f"{v}/total"].statistics
    print(f"| `{v}` | {s['z_g_m']:.1f} | {s['masked_levels']} | {s['level_nonfinite']} "
          f"| {s['unstable_slabs']} | {s['relocated_bins_below_column']} "
          f"| {s['bins_above_top_min']}–{s['bins_above_top_max']} "
          f"| {s['top_level_m_min']:.0f}–{s['top_level_m_max']:.0f} |")  # fmt: skip
print(f"\ndiagnostic k for a 0.62″ total median: {by[DIAGNOSTIC + '/total'].statistics['k']:.3f}")

# %% [markdown]
# One panel per component: each variant's median (dot) and interquartile range (line),
# Table 3's ECMWF median (dark line) and the ±0.1″ tolerance (grey band).

# %%
names = [x.name for x in VARIANT_GRID]
fig, axes = plt.subplots(1, 3, figsize=(12, 4.6), sharey=True)
for ax, c in zip(axes, COMPONENTS, strict=True):
    t = TARGETS[c]["median"]
    ax.axvspan(t - TOLERANCE["abs"], t + TOLERANCE["abs"], color="#e6e6e6", lw=0)
    ax.axvline(t, color="#191919", lw=1.2)
    for i, v in enumerate(names):
        s = by[f"{v}/{c}"].statistics
        ax.plot([s["q1"], s["q3"]], [i, i], color="#257de0", lw=2, solid_capstyle="round")
        ax.plot(s["median"], i, "o", ms=8, color="#257de0", mec="white", mew=2)
    ax.set_title(c.replace("_", " "), color="#191919")
    ax.set_xlabel("seeing at 500 nm, zenith (arcsec)", color="#666666")
    ax.set_xlim(0.0, 0.9)
    ax.grid(axis="x", color="#eeeeee", lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.text(t, -0.9, f"Table 3: {t:.2f}″", ha="center", va="center", fontsize=8,
            color="#191919")  # fmt: skip
axes[0].set_yticks(range(len(names)), [n.split(":")[-1] for n in names])
axes[0].set_ylim(len(names) - 0.5, -1.3)  # first variant on top, room for the labels
fig.suptitle("O&S 2018 emulation at Paranal: our medians and quartiles against Table 3 (ECMWF)",
             color="#191919")  # fmt: skip
fig.tight_layout()
fig.savefig(FIGURE, dpi=130)
print(f"wrote {FIGURE}")
