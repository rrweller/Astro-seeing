# Priyatikanto et al. 2026 at Timau: the 48-variant grid against the 0.79″ ERA5 median

Roadmap item K9b, ticket #110, spec #107. Decisions: D19, D57 items 2, 7 and 10, D61, D66 item 6, D98.

**Outcome: missed, explained** (Riley's choice, 2026-12-11, on #110). No variant of the committed grid reproduces their ERA5 median of 0.79″ within ±0.03″. The gating variant (the first in the preference order, because none passes) gives **0.741″** (−0.049″). The closest of the 48 gives 0.757″ (−0.033″: their printed equation with θ referenced to 1000 hPa, the §4.4 sign, 500 nm, no underground mask). The bug hunt (§6) found no bug: an independent re-implementation of their eqs. 1–7 agrees with ours to 1 × 10⁻⁹ on real data, and the reader's column agrees with SciPy's cubic interpolation. No concrete, sized difference between their inputs and ours explains the miss either, so it went to Riley (§8). He chose to close it as "missed, explained": our code matches their printed equations exactly, and the remaining gap sits in their unpublished implementation, which our product doesn't depend on. The authors are not being asked for their code.

The miss is not only in level. Their seeing follows the season (0.76″ in November to 0.85″ in July–August, with the 200 hPa wind) and is worst near sunset (~10 UT). Ours is flat through the year (0.735–0.749″) and is worst before dawn. Their spread is also about twice ours (their Q1–Q3 0.77–0.82″, ours 0.727–0.755″). That points at a difference in how they computed the turbulence, which the paper doesn't print, rather than at the sampling or the variants in the grid.

## 1. Settings, and the commit that fixed them

- **Grid and preference order fixed in commit `fbe28de`** (branch `k9b-priyatikanto`) before the first real-data run. They are data in `src/astroseeing/repro/priyatikanto.py` (`VARIANT_GRID`, `gating_index`, `TIMAU`) and didn't change afterwards. The first run on real data was the notebook run after that commit; its numbers are in `tests/golden/priyatikanto2026.json` (commit `6572d54`).
- **Input:** `era5/pl/timau@every4d/*.zarr`, 240 monthly stores (2002-01 to 2021-12), days 1, 5, 9, … 29 of every month, all 24 UTC hours, 37 levels (1000–1 hPa); static store `era5/static/timau/2023-01-01.zarr`. Every store id and its `content_sha256` is in the golden file. The ticket named the stores `era5/pl/timau/<period>.zarr`; on the NAS the region is `timau@every4d` and the stores are named by their first and last day (D98 item 6).
- **Hours:** 45,720 = 1,905 days × 24 (20 years × 95 days, plus 5 leap-year 29 Februaries). None dropped.
- **Site:** 123.9472° E, 9.5971° S (their §II.1; `configs/sites.yaml`). Nearest grid point (−9.50, 124.00).
- **Site column (D57 item 10, D66 item 6):** `PriyatikantoCubic`: not-a-knot cubic splines in longitude, then latitude, over the 5 × 5 box round the nearest point; then the cubic step in pressure (`native`: at the stored levels, a no-op; `target`: straight onto the 5 hPa steps); then linear in pressure onto 1000, 995, … 10 hPa (199 levels, 198 slabs). The column stops at 10 hPa (`top_hpa=10`), as theirs does.
- **Underground mask (mask on):** levels at or below the cubic-interpolated static orography at the site, **393.6 m** (Timau itself is at ~1300 m), are masked after interpolation; 7.3 of the 199 levels per hour on average.
- **Physics:** `compute_profile` with a Tatarskii + HMNSP99 `Cn2Model`: Cₙ² = 2.8 M² L₀^(4/3) (their eq. 3), A = 7.9 × 10⁻⁵ (eq. 6), HMNSP99 a₁, a₂, a₃ as their eq. 4 prints them, troposphere/stratosphere by the WMO lapse-rate tropopause (the paper doesn't say how it switches), T and P at each slab's midpoint (log-p for P), gradients by finite difference. ε = 0.98 λ/r₀ at zenith (eq. 1), r₀ from eq. 2. The physics, site reader and constants are unchanged.
- **Statistic:** the median of hourly seeing over all stored hours. The golden file also holds Q1, Q3, the 95th percentile, monthly medians, the two every-8th-day medians and the counts.

## 2. The variant grid against target and tolerance

Target 0.79″ (their abstract, §III.4 and Table 2); tolerance `{"abs": 0.03, "on": ["median"]}` (D19). The five axes, fully crossed (48), listed in the preference order (slowest-changing first):

1. **Sign** of the temperature-gradient term in the HMNSP99 exponent: `research` = RESEARCH §4.4 (+a₃·∂T/∂z with a₃ = −192.347 / −57.784); `opposite` = their eq. 4 as printed (−a₃·dT/dh with the same negative a₃, so +192.347·∂T/∂z).
2. **Form** of M: `printed_1000` = their eq. 6, −7.9 × 10⁻⁵ (P/T²) ∂θ/∂h, with θ referenced to 1000 hPa; `bi` = Bi et al.'s (P/T²)(∂T/∂z + γ), γ = 9.8 × 10⁻³ K m⁻¹; `printed_100` = eq. 6 with θ = T (100/P)^0.286, their eq. 7 as printed.
3. **Wavelength** in ε = 0.98 λ/r₀: 500, 550 nm.
4. **Mask:** on (above), off (from 1000 hPa).
5. **Cubic step in pressure:** `native`, `target`.

Plus the **nearest-cell sensitivity** (D57 item 2): the nearest grid point's own column and orography instead of the cubic rule, then the same linear step to 5 hPa, with the first variant's other settings. Informational.

| # | Sign | Form | λ (nm) | Mask | Cubic step | Status | Median″ | Q1″ | Q3″ | Hours | Masked levels | Slabs ∂θ/∂z ≤ 0 | Median − 0.79″ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | research | printed_1000 | 500 | on | native | **gating** | 0.741 | 0.727 | 0.755 | 45720 | 333386 | 20403 | -0.049 |
| 2 | research | printed_1000 | 500 | on | target | informational | 0.739 | 0.724 | 0.753 | 45720 | 334130 | 35028 | -0.051 |
| 3 | research | printed_1000 | 500 | off | native | informational | 0.757 | 0.743 | 0.771 | 45720 | 0 | 24803 | -0.033 |
| 4 | research | printed_1000 | 500 | off | target | informational | 0.755 | 0.740 | 0.771 | 45720 | 0 | 40800 | -0.035 |
| 5 | research | printed_1000 | 550 | on | native | informational | 0.727 | 0.713 | 0.741 | 45720 | 333386 | 20403 | -0.063 |
| 6 | research | printed_1000 | 550 | on | target | informational | 0.725 | 0.710 | 0.739 | 45720 | 334130 | 35028 | -0.065 |
| 7 | research | printed_1000 | 550 | off | native | informational | 0.742 | 0.729 | 0.756 | 45720 | 0 | 24803 | -0.048 |
| 8 | research | printed_1000 | 550 | off | target | informational | 0.741 | 0.726 | 0.756 | 45720 | 0 | 40800 | -0.049 |
| 9 | research | bi | 500 | on | native | informational | 0.572 | 0.560 | 0.584 | 45720 | 333386 | 20403 | -0.218 |
| 10 | research | bi | 500 | on | target | informational | 0.571 | 0.558 | 0.584 | 45720 | 334130 | 35028 | -0.219 |
| 11 | research | bi | 500 | off | native | informational | 0.590 | 0.577 | 0.602 | 45720 | 0 | 24803 | -0.200 |
| 12 | research | bi | 500 | off | target | informational | 0.590 | 0.576 | 0.603 | 45720 | 0 | 40800 | -0.200 |
| 13 | research | bi | 550 | on | native | informational | 0.561 | 0.549 | 0.573 | 45720 | 333386 | 20403 | -0.229 |
| 14 | research | bi | 550 | on | target | informational | 0.561 | 0.548 | 0.573 | 45720 | 334130 | 35028 | -0.229 |
| 15 | research | bi | 550 | off | native | informational | 0.579 | 0.566 | 0.591 | 45720 | 0 | 24803 | -0.211 |
| 16 | research | bi | 550 | off | target | informational | 0.579 | 0.565 | 0.592 | 45720 | 0 | 40800 | -0.211 |
| 17 | research | printed_100 | 500 | on | native | informational | 0.336 | 0.330 | 0.343 | 45720 | 333386 | 20403 | -0.454 |
| 18 | research | printed_100 | 500 | on | target | informational | 0.335 | 0.328 | 0.342 | 45720 | 334130 | 35028 | -0.455 |
| 19 | research | printed_100 | 500 | off | native | informational | 0.343 | 0.337 | 0.350 | 45720 | 0 | 24803 | -0.447 |
| 20 | research | printed_100 | 500 | off | target | informational | 0.343 | 0.336 | 0.350 | 45720 | 0 | 40800 | -0.447 |
| 21 | research | printed_100 | 550 | on | native | informational | 0.330 | 0.324 | 0.336 | 45720 | 333386 | 20403 | -0.460 |
| 22 | research | printed_100 | 550 | on | target | informational | 0.329 | 0.322 | 0.335 | 45720 | 334130 | 35028 | -0.461 |
| 23 | research | printed_100 | 550 | off | native | informational | 0.337 | 0.331 | 0.343 | 45720 | 0 | 24803 | -0.453 |
| 24 | research | printed_100 | 550 | off | target | informational | 0.336 | 0.329 | 0.343 | 45720 | 0 | 40800 | -0.454 |
| 25 | opposite | printed_1000 | 500 | on | native | informational | 0.387 | 0.365 | 0.416 | 45720 | 333386 | 20403 | -0.403 |
| 26 | opposite | printed_1000 | 500 | on | target | informational | 0.406 | 0.380 | 0.439 | 45720 | 334130 | 35028 | -0.384 |
| 27 | opposite | printed_1000 | 500 | off | native | informational | 0.388 | 0.365 | 0.416 | 45720 | 0 | 24803 | -0.402 |
| 28 | opposite | printed_1000 | 500 | off | target | informational | 0.407 | 0.381 | 0.439 | 45720 | 0 | 40800 | -0.383 |
| 29 | opposite | printed_1000 | 550 | on | native | informational | 0.380 | 0.358 | 0.408 | 45720 | 333386 | 20403 | -0.410 |
| 30 | opposite | printed_1000 | 550 | on | target | informational | 0.399 | 0.373 | 0.431 | 45720 | 334130 | 35028 | -0.391 |
| 31 | opposite | printed_1000 | 550 | off | native | informational | 0.380 | 0.358 | 0.408 | 45720 | 0 | 24803 | -0.410 |
| 32 | opposite | printed_1000 | 550 | off | target | informational | 0.399 | 0.373 | 0.431 | 45720 | 0 | 40800 | -0.391 |
| 33 | opposite | bi | 500 | on | native | informational | 0.162 | 0.151 | 0.177 | 45720 | 333386 | 20403 | -0.628 |
| 34 | opposite | bi | 500 | on | target | informational | 0.167 | 0.155 | 0.183 | 45720 | 334130 | 35028 | -0.623 |
| 35 | opposite | bi | 500 | off | native | informational | 0.162 | 0.151 | 0.177 | 45720 | 0 | 24803 | -0.628 |
| 36 | opposite | bi | 500 | off | target | informational | 0.167 | 0.155 | 0.184 | 45720 | 0 | 40800 | -0.623 |
| 37 | opposite | bi | 550 | on | native | informational | 0.159 | 0.148 | 0.173 | 45720 | 333386 | 20403 | -0.631 |
| 38 | opposite | bi | 550 | on | target | informational | 0.164 | 0.152 | 0.180 | 45720 | 334130 | 35028 | -0.626 |
| 39 | opposite | bi | 550 | off | native | informational | 0.159 | 0.148 | 0.174 | 45720 | 0 | 24803 | -0.631 |
| 40 | opposite | bi | 550 | off | target | informational | 0.164 | 0.152 | 0.180 | 45720 | 0 | 40800 | -0.626 |
| 41 | opposite | printed_100 | 500 | on | native | informational | 0.176 | 0.166 | 0.189 | 45720 | 333386 | 20403 | -0.614 |
| 42 | opposite | printed_100 | 500 | on | target | informational | 0.184 | 0.173 | 0.199 | 45720 | 334130 | 35028 | -0.606 |
| 43 | opposite | printed_100 | 500 | off | native | informational | 0.176 | 0.166 | 0.189 | 45720 | 0 | 24803 | -0.614 |
| 44 | opposite | printed_100 | 500 | off | target | informational | 0.184 | 0.173 | 0.199 | 45720 | 0 | 40800 | -0.606 |
| 45 | opposite | printed_100 | 550 | on | native | informational | 0.172 | 0.162 | 0.185 | 45720 | 333386 | 20403 | -0.618 |
| 46 | opposite | printed_100 | 550 | on | target | informational | 0.181 | 0.169 | 0.195 | 45720 | 334130 | 35028 | -0.609 |
| 47 | opposite | printed_100 | 550 | off | native | informational | 0.173 | 0.163 | 0.185 | 45720 | 0 | 24803 | -0.617 |
| 48 | opposite | printed_100 | 550 | off | target | informational | 0.181 | 0.169 | 0.196 | 45720 | 0 | 40800 | -0.609 |
| – | research | printed_1000 | 500 | on | nearest cell, then linear | informational | 0.743 | 0.730 | 0.757 | 45720 | 314817 | 14237 | -0.047 |

**Gating:** row 1, `sign=research/form=printed_1000/lambda=500/mask=on/cubic=native`, median **0.7410″** (Q1 0.7271″, Q3 0.7553″), because no variant is within the tolerance and row 1 is first in the order. The other 48 results are informational.

How each axis moves the median (from the table):
- **Mask off** adds 0.016″ (the 7.3 levels between 1000 hPa and the model ground) with the §4.4 sign; with the opposite sign, almost nothing.
- **550 nm** is 0.9811 × the 500 nm value, as ε ∝ λ^(−1/5) predicts (a synthetic-store test checks it).
- **Bi's form** is 0.17″ lower than the printed form: the printed form is larger by θ/T, which grows with height ((1000/P)^0.286: ×1.22 at 500 hPa, ×1.58 at 200 hPa).
- **θ referenced to 100 hPa** scales every hour by exactly 0.1^0.3432 = 0.4537 (a synthetic-store test checks it): 0.336″.
- **The opposite sign** roughly halves the seeing (0.16–0.41″): with temperature falling with height, it shrinks the outer scale in the troposphere.
- **The cubic step in pressure** moves the median by at most 0.02″ (`target` is a little lower with the §4.4 sign, a little higher with the opposite one).
- **The nearest cell** gives 0.743″, 0.002″ above the cubic rule.

So only the §4.4 sign with the printed form at 1000 hPa comes near their number (0.725–0.757″). Every other combination misses by about 0.2″ or more. A pass by this grid would only have meant "consistent with" their method (D57 item 7); there is no pass.

## 3. The seasonal pattern (judged by eye, not gated)

![Monthly medians against their Table 2](figures/priyatikanto2026_monthly.png)

| Month | Theirs (Table 2, Q1 / Q2 / Q3) | Ours, gating (median) |
|---|---|---|
| Jan | 0.77 / 0.79 / 0.81 | 0.748 |
| Feb | 0.77 / 0.79 / 0.81 | 0.749 |
| Mar | 0.76 / 0.78 / 0.79 | 0.743 |
| Apr | 0.77 / 0.78 / 0.80 | 0.740 |
| May | 0.78 / 0.80 / 0.83 | 0.739 |
| Jun | 0.80 / 0.83 / 0.87 | 0.735 |
| Jul | 0.81 / 0.85 / 0.90 | 0.735 |
| Aug | 0.81 / 0.85 / 0.91 | 0.737 |
| Sep | 0.78 / 0.81 / 0.84 | 0.743 |
| Oct | 0.75 / 0.77 / 0.80 | 0.746 |
| Nov | 0.74 / 0.76 / 0.78 | 0.740 |
| Dec | 0.75 / 0.77 / 0.79 | 0.737 |

**Is March and December the best? No.** Ours is flat within 0.015″ all year and is lowest in June–August, exactly when theirs is worst. Their own text is not consistent either: the abstract and conclusion say "March and December", §III.4 says "March and November", and Table 2's lowest months are November (0.76″), then October and December (0.77″), then March (0.78″). Their dry-season peak tracks the 200 hPa wind (their §III.1–III.3), which at Timau is strongest in June–August (ours, 2018–2019 medians: 10.3–12.9 m s⁻¹ in June–August against 6.3 in November–December). Our seeing hardly responds to it: in this Cₙ² model the wind enters only through the a₂·S term of the outer-scale exponent (16.7 × S, about +0.08 for a typical S of 0.005 s⁻¹), and our monthly J above 2 km varies by about 3 %.

The daily cycle disagrees the same way (2018–2019, first variant): ours is best at 03–05 UTC (local midday, 0.722″) and worst at 18–22 UTC (local early morning, 0.753″); theirs is worst "around 10:00 UT (18:00 local time)" and improves through the night (§III.4).

## 4. Sampling: every 4th day against every day

- **Sample:** 45,720 hours on 1,905 days. Theirs: every hour of 2002–2021, 175,320 hours on 7,305 days. Ours is a quarter of theirs, on one fixed set of days per month (days 1, 5, … 29).
- **The spread across the four 4-day phases can't be computed from our stores:** they hold only one phase (days 1, 5, 9, … of each month, restarting each month, D31). The other three phases (days 2, 6, …; 3, 7, …; 4, 8, …) were never downloaded.
- **A proxy that can be computed:** the stored days split into two every-8th-day halves (days 1, 9, 17, 25 and days 5, 13, 21, 29). For the gating variant their medians are 0.7412″ and 0.7408″, 0.0004″ apart; across all 49 results the halves differ by at most 0.0007″. With hourly values this stable over 20 years, sampling every 4th day can't plausibly account for a 0.05″ shift. This is a proxy, not the spread across the four phases.

## 5. Context only

- **×1.3 and 1.03″:** their radiosonde factor (ERA5 ≈ 76 % of the Eltari radiosonde seeing) applied to 0.79″. Our 0.741″ × 1.3 = 0.963″. Not gated, not used.
- **The Eltari radiosonde ratio** is out of scope (it needs BMKG's soundings).
- **The DIMM median, 0.93″ (July–August 2019)**, is an external check for calibration (D58 item 3), not part of this reproduction.

## 6. Bug hunt (spec #107 / D61 item 1; mattpocock-skills:diagnosing-bugs)

The feedback loop was a differential one: the paper module against a throwaway re-implementation of their eqs. 1–7 written from the paper text with plain NumPy (slabs between neighbouring 5 hPa levels, midpoint T and log-p P, its own WMO tropopause search), on one real year (2019, 2,280 hours) of the same columns.

| Check | How | Result |
|---|---|---|
| Physics against their printed equations | the independent re-implementation, 2019, first variant | medians 0.7479″ both; largest hourly relative difference 1.2 × 10⁻⁹ |
| Constants against the PDF | `papers/priyatikanto2026_timau.pdf` (text extracted with pypdf) and the saved arXiv HTML | 2.8; 7.9 × 10⁻⁵; a₁, a₂, a₃ for both layers; eq. 4's "− a₃"; θ = T(100/P)^0.286; 0.98 λ/r₀; "e.g. 500 nm"; 5 hPa steps 10–1000 hPa; cubic in lon, lat, p: all as coded. The PDF and HTML agree. |
| Units | the code path | P in hPa, T in K, heights in metres (geopotential height Φ/g₀), S in s⁻¹, ε in radians × 206 264.806 |
| Site column | SciPy `RegularGridInterpolator(method="cubic")` on the raw cells of one July 2019 store | T at 1000/850/200 hPa within 0.002 K (float32 rounding) |
| Inputs and store ids | the golden file's inputs | 240 pressure-level stores + 1 static, 45,720 hours = the expected every-4th-day grid; no missing, duplicate or extra hour (the reader checks) |
| Known-answer tests | `tests/test_physics_known_answers.py`, `test_physics_properties.py`, `test_repro_rules.py`, `test_repro_reader.py` | 109 passed |
| The reader's counts | golden statistics | non-finite levels 0; tropopause found in every hour; masked levels 333,386 (mask on, native) = the invalid slabs; no hour dropped |

**No bug found.** The throwaway scripts stay out of the repository (they were tagged `[DEBUG-k9b]`).

## 7. Differences and their causes: what was checked, and what wasn't found

**Added after the fact, informational only (D61 item 5):** diagnostics on 2018–2019 (4,560 hours, first variant, median 0.7444″), run after the grid missed, to size candidate explanations. They are not in the golden file, never gating, and none of them could become the pass; none was made a recorded variant (§8). Their median needs about 10 % more J than ours ((0.79/0.744)^(5/3) = 1.10).

| Candidate difference | Size, measured | Direction | Explains the miss? |
|---|---|---|---|
| Every 4th day instead of every day | halves within 0.001″ (§4) | – | No |
| Their "interval between pressure levels is 25 hPa" (coarser input levels) | the stored 32 levels to 10 hPa without the 5 hPa step: 0.736″; every 25 hPa of the 5 hPa column: 0.731″ | lower | No (wrong way) |
| Integration from 1000 hPa instead of the model ground | in the grid (mask off): +0.016″ | higher | Part, not enough (0.757″) |
| Integration only above Timau's real 1300 m | 0.700″ | lower | No (wrong way) |
| Troposphere/stratosphere switch (not stated) | troposphere coefficients everywhere: 0.698″; the stratosphere holds 12 % of J above a median tropopause of 16.6 km | lower | No |
| Size of their spline box (not stated) | nearest cell instead of the cubic: +0.002″ | – | No |

None of these is both concrete and large enough. The seasonal and daily shapes (§3) suggest their turbulence responds far more to the wind than the printed eqs. 3–6 allow, for example through a different shear or a different smoothing of the wind profile, but the paper gives no way to tell what. Their code and data are not published.

**Does our product depend on this?** Our product uses the same Tatarskii + HMNSP99 physics only for Bi et al.'s reproduction; the product's Cₙ² model and its calibration are separate decisions (D58). The next ticket in the chain (Bi et al., #111) tests the same Tatarskii physics against published medians at seven sites with Bi's own constants, which is a more direct check of the shared code than this paper, whose implementation details aren't printed.

## 8. What's uncertain, and Riley's decision

- **Unstated by the paper, and how we read it:** the wavelength (500 and 550 nm both run); the sign in eq. 4 and the 100 hPa in eq. 7 (both readings run); whether M is the printed form or Bi's (both run); the lower limit of the integral (the model ground and 1000 hPa run); the cubic step in pressure (both readings); the size of the spline box (5 × 5 here); the troposphere/stratosphere switch (WMO lapse-rate tropopause, our choice, as for Bi); the slab convention (midpoint T and log-p P, finite-difference gradients); the quantile method (NumPy linear); and which pressure levels they downloaded ("25 hPa").
- **Masked, non-finite and unstable-layer counts** are in the table above and in the golden file for every variant: no non-finite levels; slabs with ∂θ/∂z ≤ 0 are 20,403 of 9.05 million (mask on, native) up to 40,800 (mask off, target). The Tatarskii form squares M, so such slabs still count, with no special rule.
- **Riley's decision (2026-12-11, asked on #110 under D61 item 4):** close as **"missed, explained"**. The explanation: our implementation matches the paper's printed equations exactly (§6), and the remaining difference lies in their unpublished implementation, as the different seasonal and daily shapes and their wider spread suggest (§3, §7). Our product doesn't depend on that implementation. The other options offered were not taken: asking the authors for their code or settings, allowing after-the-fact informational variants, and downloading every day of 2002–2021 (which the sampling proxy shows wouldn't move the median).

The golden file is written either way (D61 item 7): `tests/golden/priyatikanto2026.json`, 49 results, exactly one gating. `tests/test_repro_priyatikanto.py::test_the_golden_file_recomputes_from_the_nas_stores` recomputes all 49 from the NAS stores (marked `data`; skipped without `/data`).
