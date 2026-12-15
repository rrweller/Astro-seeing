# %% [markdown]
# # Bi et al. 2023: ERA5 median and quartiles at seven sites over the 32-variant grid
#
# Ticket #111 (roadmap K9c), spec #107, D19, D35, D57 items 1, 3 and 7, D61, D99. Report:
# `reports/repro_bi2023.md`.
#
# Bi's constants: Tatarskii + HMNSP99, A = 79×10⁻⁶, γ = 9.8×10⁻³ K/m, ε = 5.25 λ^(−1/5)
# J^(3/5) at 550 nm, zenith, at Bi's listed grid points. The 32 variants (bottom of the
# column × DIMM-site hours × balloon-site hours) and their preference order were committed
# (00d7e13) before this first ran on real data. The calculation is in
# `astroseeing.repro.bi`; this notebook only runs it, writes the golden file and draws the
# comparison plot.
#
# Run on the CT: `pixi run python notebooks/bi2023.py`

# %%
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from astroseeing.repro import meets_target, write_golden
from astroseeing.repro.bi import (
    BOTTOMS,
    HAIKOU_PERIOD,
    NEAREST_CELL,
    PAPER,
    SITES,
    VARIANT_GRID,
    after_the_fact_name,
    best_variant_index,
    match_counts,
    paper_results,
)

logging.basicConfig(level=logging.WARNING)

REPO = Path(__file__).resolve().parents[1]
GOLDEN = REPO / "tests" / "golden" / f"{PAPER}.json"
FIGURE = REPO / "reports" / "figures" / "bi2023_sites.png"

# %%
results = paper_results()
write_golden(GOLDEN, PAPER, results)
n = len(SITES)
grid = results[: len(VARIANT_GRID) * n]
by = {(r.site, r.variant): r for r in results}

# %% [markdown]
# ## Sites matched per variant

# %%
counts = match_counts(results)
print("| # | variant | sites matched | " + " | ".join(s.site for s in SITES) + " |")
print("|---|---|---|" + "---|" * n)
for i, v in enumerate(VARIANT_GRID):
    cells = []
    for s in SITES:
        r = by[(s.site, v.name)]
        st = r.statistics
        mark = "✓" if meets_target(r) else ""
        cells.append(f"{st['median']:.2f} [{st['q1']:.2f}, {st['q3']:.2f}]{mark}")
    status = "**gating**" if by[(SITES[0].site, v.name)].status == "gating" else ""
    print(f"| {i + 1} | `{v.name}` {status} | {counts[i]} | " + " | ".join(cells) + " |")

gating = [r for r in results if r.status == "gating"]
print(f"\ngating: {gating[0].variant}: {gating[0].note}")

# %% [markdown]
# ## Each site: the gating variant, the best variant, the sensitivities, the counts

# %%
print(
    "| site | Bi ERA5 | gating | Δmedian | best variant | best | Δ (worst of 3) "
    "| nearest cell | hours (gating) | masked levels |"
)
print("|---|---|---|---|---|---|---|---|---|---|")
for s in SITES:
    rs = [by[(s.site, v.name)] for v in VARIANT_GRID]
    b = best_variant_index([r.statistics for r in rs], s.target)
    g = by[(s.site, gating[0].variant)].statistics
    bst = rs[b].statistics
    worst = max(abs(bst[k] - s.target[k]) for k in ("median", "q1", "q3"))
    near = by[(s.site, NEAREST_CELL)].statistics
    t = s.target
    print(
        f"| {s.site} | {t['median']:.2f} [{t['q1']:.2f}, {t['q3']:.2f}] "
        f"| {g['median']:.3f} [{g['q1']:.3f}, {g['q3']:.3f}] | {g['median'] - t['median']:+.3f} "
        f"| `{VARIANT_GRID[b].name}` | {bst['median']:.3f} [{bst['q1']:.3f}, {bst['q3']:.3f}] "
        f"| {worst:.3f} | {near['median']:.3f} | {g['hours']} | {g['masked_levels']} |"
    )
hk = by[("haikou", HAIKOU_PERIOD)].statistics
print(
    f"\nHaikou March–April 2018: {hk['median']:.3f} [{hk['q1']:.3f}, {hk['q3']:.3f}], "
    f"{hk['hours']} h"
)

print(
    "\n| site | bottom | hours | median | troposphere slabs | stratosphere slabs | strat. share "
    "| ∂θ/∂z ≤ 0 slabs | no tropopause | non-finite levels | dropped hours |"
)
print("|---|---|---|---|---|---|---|---|---|---|---|")
for s in SITES:
    for v in VARIANT_GRID[:: len(VARIANT_GRID) // 4]:
        st = by[(s.site, v.name)].statistics
        share = st["stratosphere_slabs"] / (st["troposphere_slabs"] + st["stratosphere_slabs"])
        print(
            f"| {s.site} | {v.bottom} | {st['hours']} | {st['median']:.3f} "
            f"| {st['troposphere_slabs']} | {st['stratosphere_slabs']} | {share:.3f} "
            f"| {st['unstable_slabs']} | {st['tropopause_not_found']} | {st['level_nonfinite']} "
            f"| {st['hours_dropped_nonfinite']} |"
        )

# %% [markdown]
# ## Added after the fact (D99a): eq. 5 read as L0 = 0.1·10^Y, then raised to 4/3
#
# Riley chose to keep this reading as labelled, informational results (option 2 on #111).
# It is outside the grid and never gating.

# %%
print("| site | Bi ERA5 | " + " | ".join(f"bottom {b}" for b in BOTTOMS) + " |")
print("|---|---|" + "---|" * len(BOTTOMS))
for s in SITES:
    t = s.target
    cells = []
    for b in BOTTOMS:
        r = by[(s.site, after_the_fact_name(b))]
        st = r.statistics
        mark = " ✓" if meets_target(r) else ""
        cells.append(f"{st['median']:.3f} [{st['q1']:.3f}, {st['q3']:.3f}]{mark}")
    print(f"| {s.site} | {t['median']:.2f} [{t['q1']:.2f}, {t['q3']:.2f}] | " + " | ".join(cells)
          + " |")  # fmt: skip

print("\n| site | bottom | hours | masked levels | troposphere slabs | stratosphere slabs "
      "| ∂θ/∂z ≤ 0 slabs | no tropopause | non-finite levels | dropped hours |")  # fmt: skip
print("|---|---|---|---|---|---|---|---|---|---|")
for s in SITES:
    for b in BOTTOMS:
        st = by[(s.site, after_the_fact_name(b))].statistics
        print(
            f"| {s.site} | {b} | {st['hours']} | {st['masked_levels']} "
            f"| {st['troposphere_slabs']} | {st['stratosphere_slabs']} | {st['unstable_slabs']} "
            f"| {st['tropopause_not_found']} | {st['level_nonfinite']} "
            f"| {st['hours_dropped_nonfinite']} |"
        )

# %% [markdown]
# ## Plot: Bi's ERA5 column against the four bottoms (all hours)

# %%
fig, ax = plt.subplots(figsize=(8, 4.5))
x = range(n)
ax.errorbar(x, [s.target["median"] for s in SITES],
            yerr=[[s.target["median"] - s.target["q1"] for s in SITES],
                  [s.target["q3"] - s.target["median"] for s in SITES]],
            fmt="o", color="k", capsize=4, label="Bi et al., Table 3 (ERA5)")  # fmt: skip
for k, bottom in enumerate(("main", "A", "B", "C")):
    v = next(v for v in VARIANT_GRID if v.bottom == bottom)
    st = [by[(s.site, v.name)].statistics for s in SITES]
    xs = [i + 0.12 * (k + 1) for i in x]
    ax.errorbar(xs, [a["median"] for a in st],
                yerr=[[a["median"] - a["q1"] for a in st], [a["q3"] - a["median"] for a in st]],
                fmt="s", capsize=3, label=f"ours, bottom {bottom}, all hours")  # fmt: skip
ax.set_xticks(list(x), [s.site for s in SITES], rotation=20)
ax.set_ylabel("seeing, 550 nm, zenith (arcsec)")
ax.set_title("Median and quartiles of hourly ERA5 seeing")
ax.legend(fontsize=7)
fig.tight_layout()
FIGURE.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(FIGURE, dpi=120)
print(f"\nwrote {FIGURE}")
