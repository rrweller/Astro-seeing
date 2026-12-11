# %% [markdown]
# # Priyatikanto et al. 2026: Timau's ERA5 median seeing over the 48-variant grid
#
# Ticket #110 (roadmap K9b), spec #107, D19, D57 item 10, D66 item 6, D98. Report:
# `reports/repro_priyatikanto2026.md`.
#
# Their procedure, in their order: cubic interpolation in longitude, latitude and
# pressure, then linear onto 5 hPa steps from 1000 to 10 hPa; Tatarskii + HMNSP99;
# ε = 0.98 λ/r₀ at zenith; the median over every stored hour (every 4th day, all 24 UTC
# hours, 2002–2021). The 48 variants and their preference order were committed (fbe28de)
# before this first ran on real data. The calculation is in
# `astroseeing.repro.priyatikanto`; this notebook only runs it, writes the golden file
# and draws the seasonal plot.
#
# Run on the CT: `pixi run python notebooks/priyatikanto2026.py`

# %%
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from astroseeing.repro import meets_target, write_golden
from astroseeing.repro.priyatikanto import NEAREST_CELL, PAPER, VARIANT_GRID, paper_results

logging.basicConfig(level=logging.WARNING)

REPO = Path(__file__).resolve().parents[1]
GOLDEN = REPO / "tests" / "golden" / f"{PAPER}.json"
FIGURE = REPO / "reports" / "figures" / "priyatikanto2026_monthly.png"

#: Their Table 2, Timau-ERA5 monthly median (Q2), arcsec, Jan … Dec.
THEIR_MONTHLY = [0.79, 0.79, 0.78, 0.78, 0.80, 0.83, 0.85, 0.85, 0.81, 0.77, 0.76, 0.77]

# %%
results = paper_results()
write_golden(GOLDEN, PAPER, results)

# %%
print(
    "| # | variant | status | median″ | Q1″ | Q3″ | p95″ | hours | masked levels | in 0.79 ± 0.03 |"
)
print("|---|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(results, 1):
    s = r.statistics
    print(
        f"| {i if r.variant != NEAREST_CELL else '–'} | `{r.variant}` | {r.status} "
        f"| {s['median']:.3f} | {s['q1']:.3f} | {s['q3']:.3f} | {s['p95']:.3f} | {s['hours']} "
        f"| {s['masked_levels']} | {'yes' if meets_target(r) else 'no'} |"
    )

print(
    "\n| variant | non-finite levels | invalid slabs | slabs with ∂θ/∂z ≤ 0 "
    "| no tropopause (hours) | dropped hours | median days 1,9,17,25 | median days 5,13,21,29 |"
)
print("|---|---|---|---|---|---|---|---|")
for r in results:
    s = r.statistics
    print(
        f"| `{r.variant}` | {s['level_nonfinite']} | {s['invalid_slabs']} | {s['unstable_slabs']} "
        f"| {s['tropopause_not_found']} | {s['hours_dropped_nonfinite']} "
        f"| {s['median_days_1_9_17_25']:.3f} | {s['median_days_5_13_21_29']:.3f} |"
    )

gating = next(r for r in results if r.status == "gating")
inside = "within" if meets_target(gating) else "outside"
print(
    f"\ngating: {gating.variant}: median {gating.statistics['median']:.4f}″ ({inside} 0.79 ± 0.03″)"
)
print(gating.note)
passing = [r.variant for r in results[: len(VARIANT_GRID)] if meets_target(r)]
print(f"variants within the tolerance: {len(passing)} of {len(VARIANT_GRID)}")

# %% [markdown]
# ## The seasonal pattern (judged by eye, not gated)
#
# Monthly medians of the gating variant against their Table 2 (Timau-ERA5, Q2).

# %%
months = np.arange(1, 13)
ours = [gating.statistics[f"median_month_{m:02d}"] for m in months]
first = results[0]
fig, ax = plt.subplots(figsize=(7, 4))
ax.plot(months, THEIR_MONTHLY, "o-", color="k", label="Priyatikanto et al., Table 2")
ax.plot(months, ours, "s-", label=f"ours, gating: {gating.variant}")
if first is not gating:
    ax.plot(months, [first.statistics[f"median_month_{m:02d}"] for m in months], "^--",
            label=f"ours, first in order: {first.variant}")  # fmt: skip
ax.set_xticks(months, ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"])
ax.set_ylabel("median seeing (arcsec, zenith)")
ax.set_title("Timau, ERA5 2002–2021 (ours: every 4th day)")
ax.legend(fontsize=7)
fig.tight_layout()
FIGURE.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(FIGURE, dpi=120)
print("\n| month | theirs | ours (gating) |")
print("|---|---|---|")
for m, a, b in zip(months, THEIR_MONTHLY, ours, strict=True):
    print(f"| {m} | {a:.2f} | {b:.3f} |")
