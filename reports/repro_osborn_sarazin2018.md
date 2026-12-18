# Osborn & Sarazin 2018 at Paranal: the agreed emulation against Table 3's ECMWF medians

Roadmap item K9d, ticket #112, spec #107. Decisions: D19, D57 items 3 and 8, D61, D66 item 7, D100, D100a.

**Outcome: missed, explained (Riley chose this on 2026-12-18).** The main run reproduces the free-atmosphere median within the tolerance and misses the total and the ground layer:

| Median (arcsec, 500 nm, zenith) | Ours, main run | Table 3, ECMWF | Difference | Within ±0.1″? |
|---|---|---|---|---|
| Total | 0.396 | 0.62 | −0.224 | no |
| Free atmosphere (h ≥ 1 km above the observatory) | 0.328 | 0.41 | −0.082 | **yes** |
| Ground layer (h < 1 km, moved-up layer included) | 0.163 | 0.45 | −0.287 | no |

The bug hunt (§5) found no bug: an independent recomputation from the raw stores, without our reader or physics, agrees with the module to 6 × 10⁻¹⁴, and the constants match the PDF. The miss is concentrated in the lowest kilometre: our ground-layer J is about 5.4 times smaller than the J that gives 0.45″, while our free-atmosphere J is 1.45 times smaller than the J for 0.41″. The k that would bring our total median to 0.62″ is **12.7** (O&S fitted 6.0). The concrete difference that fits is the vertical resolution near the ground: in the kilometre that is moved up, our 29 pressure levels hold 4 levels and ERA5's 137 model levels hold 20. On the one model-level night we already hold (2023-06-21, 11 dark hours, analyses on both sides; §6), model levels raise our total median by 0.11″, the free atmosphere by 0.07″ and the ground layer by 0.09″. That is about half of the total gap in J, not all of it, and our product uses the same pressure levels. So under the ticket's rules this miss couldn't be closed as "explained" by the agent (spec #107, "Missed tolerances" steps 3 and 4), and the forecast download it points to is an [ASK] (D57 item 8). The question went to Riley (§10, #112). On 2026-12-18 he chose option 1: "missed, explained". The golden results stand as they are, and the forecast download stays a gate-1 question (D57 item 8; D100 item 9).

## 1. Settings, and the commit that fixed them

- **The variant grid, the three night lists, the targets and the tolerance were fixed in commit `62255dc`** (branch `k9d-osborn-sarazin`), pushed before the first real-data run. They are data in `src/astroseeing/repro/osborn_sarazin.py` (`VARIANT_GRID`, `NIGHTS_APPENDIX_B`, `NIGHTS_TABLE_1`, `NIGHTS_UNION`, `TARGETS`, `TOLERANCE`) and didn't change afterwards. The first real-data run (2026-12-17, 66 s) wrote `tests/golden/osborn_sarazin2018.json`; `notebooks/osborn_sarazin2018.py` reruns it.
- **O&S's own constants** (AGENTS.md), checked against `papers/osborn_sarazin2018.pdf` on 2026-12-17: Cₙ² = k [80×10⁻⁶ P/(T θ)]² L^(4/3) (∂θ/∂z)² (eq. 7, P in hPa), θ = T (1000/P)^0.286 (eq. 3), L = √(2E / ((g/θ) ∂θ/∂z)) (eq. 5) with E = S² (eq. 6), k = 6.0 (§4). Code: `physics.profile.OS2018_MODEL`. The physics, the site reader and the constants are unchanged.
- **Conversion:** ε = 0.98 λ/r₀ at 500 nm, zenith (`constants.OSBORN_SARAZIN2018`; not printed in O&S, taken from the companion SCIDAR paper, D57 item 8).
- **Input:** `era5/pl/paranal/` (44 half-month stores, 2016-04-01 to 2018-01-31, all 24 UTC hours, 5 × 5 points at 0.25°, 29 levels 1000–50 hPa) and `era5/static/paranal/2023-01-01.zarr`. Every store id and `content_sha256` is in the golden file. The reader found no missing, duplicate or extra hour and no non-finite value.
- **Site:** −24.63, −70.40, 2635 m (`configs/sites.yaml`). Bilinear over (−24.50, −70.50), (−24.50, −70.25), (−24.75, −70.50), (−24.75, −70.25). **Our model ground z_g (bilinear orography) is 1449.7 m**, against O&S's 926 m; the nearest cell's is 1039.8 m.

**The main run (gating):** the 79 Appendix B nights; dark time (the Sun below −18° at the sample time, `dark_time`; nights run local mean noon to noon, keyed by the evening date); z, T, u, v bilinear; levels at or below z_g masked (6 per hour, 1000–875 hPa; the lowest valid level is 850 hPa, 1468–1563 m); unstable layers at zero; Cₙ² on the 250 m grid above 2635 m with the layer z_g to z_g + 1 km moved up (§2); split at 1 km above the observatory; Q1, median and Q3 pooled over the 727 selected hours.

## 2. The new maths: the 250 m grid and the moved-up layer

Our physics gives Cₙ² constant per slab between neighbouring levels. For O&S's grid (D100 items 1–3):

- each slab's Cₙ² stands at its midpoint height; the profile is linear between midpoints, holds the end slab's value out to the lowest valid level and the top level, and is 0 outside them (above the top level near 20.6 km, and below the lowest valid level);
- it is read at Z = 2635 m + h, h = 0, 250, … 25 000 m (101 points); each point stands for the 250 m above it, so J = Σ Cₙ² × 250 m, the free atmosphere over h ≥ 1000 m and the ground layer over h = 0, 250, 500, 750 m;
- at h < 1000 m the moved-up value Cₙ²(z_g + h) is added (O&S §5.4; CONTEXT.md calls this "the relocation"; here "the moved-up layer"). Points under the lowest valid level read 0 and are counted, and so are the metres of the moved-up layer under the column (`relocated_gap_m`) and any overlap of z_g + 1 km with the observatory's own kilometre (`relocated_overlap_m`, 0 at Paranal);
- an hour whose column has no valid slab gets no J (NaN, dropped and counted), never 0.

`grid_j` does this; `native_j` is the cross-check on the slabs themselves. Tests (`tests/test_repro_osborn_sarazin.py`): known answers worked by hand on synthetic columns (a constant column: 66 free-atmosphere and 8 ground-layer points of 250 m, 31 points above the top; a two-slab column with every grid value computed by hand; an invalid interior slab standing at 0; the moved-up layer of a constant column keeping its J exactly), and properties (200 random columns and the standard-atmosphere synthetic store read through the real reader and physics: grid and native integrals agree within a stated discretisation bound for the free atmosphere, the ground layer and the moved-up layer; free atmosphere + ground layer = total in J).

## 3. The variant grid against the target

Each variant changes one setting of the main run. All but the main run are informational. "✓" means within ±0.1″ of Table 3's median.

| Variant | Total″ median (Q1–Q3) | Free atmosphere″ | Ground layer″ | Hours |
|---|---|---|---|---|
| **main** (gating) | 0.396 (0.341–0.470) ✗ | 0.328 (0.276–0.389) ✓ | 0.163 (0.130–0.218) ✗ | 727 |
| z_g = 926 m (mask at 926 m too, D100 item 5) | 0.418 (0.360–0.483) ✗ | 0.328 ✓ | 0.195 (0.160–0.243) ✗ | 727 |
| Table 1's 87 nights | 0.395 (0.342–0.458) ✗ | 0.328 ✓ | 0.162 (0.131–0.217) ✗ | 780 |
| The 90-night union | 0.397 (0.341–0.459) ✗ | 0.329 ✓ | 0.163 (0.131–0.216) ✗ | 812 |
| Sun below −12° | 0.395 (0.340–0.470) ✗ | 0.327 ✓ | 0.163 (0.130–0.218) ✗ | 788 |
| Nearest cell (its own ground, 1039.8 m) | 0.468 (0.405–0.550) ✗ | 0.326 ✓ | 0.273 (0.215–0.341) ✗ | 727 |
| Unstable layers `abs` | 0.396 ✗ | 0.328 ✓ | 0.163 ✗ | 727 |
| No underground mask | 0.421 (0.359–0.486) ✗ | 0.328 ✓ | 0.201 (0.159–0.251) ✗ | 727 |
| Moved-up layer held down to z_g (added before the run, D100 item 4) | 0.411 (0.352–0.484) ✗ | 0.328 ✓ | 0.185 (0.143–0.245) ✗ | 727 |
| Cross-check: native-layer integral | 0.400 (0.343–0.474) ✗ | 0.322 (0.271–0.384) ✓ | 0.175 (0.139–0.234) ✗ | 727 |
| Diagnostic: k = 12.687 | 0.620 (0.535–0.737) | 0.514 (0.433–0.610) | 0.255 (0.203–0.342) | 727 |
| **Table 3, ECMWF** | **0.62 (0.52–0.81)** | **0.41 (0.31–0.55)** | **0.45 (0.33–0.65)** | — |
| Table 3, stereo-SCIDAR (for reference) | 0.61 (0.48–0.87) | 0.34 (0.30–0.44) | 0.42 (0.33–0.60) | — |

![Medians and quartiles per variant against Table 3](figures/osborn_sarazin2018_medians.png)

**What moves the medians:** only choices about the lowest kilometre of the model column. The night lists and the darkness threshold move every median by ≤ 0.002″, the unstable-layer rule by nothing (no slab had ∂θ/∂z ≤ 0 in any selected hour), and the grid against the native integral by ≤ 0.012″. The model ground moves the ground layer most: the nearest cell (+0.110″), no mask (+0.038″), z_g = 926 m (+0.032″) and holding the lowest slab down to z_g (+0.022″). No variant comes within 0.1″ of the total or the ground-layer target; every variant's free atmosphere does.

**The diagnostic k:** 6.0 × (0.62/0.396)^(5/3) = 12.69. With it the free atmosphere would be 0.51″ (0.10″ above O&S's ECMWF value) and the ground layer still only 0.26″, so one global factor can't match all three: the profile's shape differs, not just its strength. k changes nowhere else.

**Gating:** the main run's three results, as the ticket and D57 item 8 fix ("one main run is gated"). No preference order is involved.

## 4. Counts (nothing filled or clipped silently)

Main run, over 727 hours: masked levels 4,362 (6 per hour, at or below the 1449.7 m model ground); non-finite levels 0; valid slabs 15,994 (22 per hour); slabs with ∂θ/∂z ≤ 0: **0**; invalid slabs inside the column 0; hours dropped for non-finite seeing 0; observatory grid points below the column 0; **moved-up grid points below the column: 727, one per hour** (the point at z_g itself; the moved-up layer's first 18–113 m lie under the 850 hPa level; that point reads 0 in the main run and the lowest slab's value in the held variant). This is built into any masked pressure-level column, not a quirk of these hours: the mask removes every level at or below z_g, so the lowest valid level is always above z_g and the h = 0 moved-up point always falls in the gap; overlap of the moved-up layer with the observatory's kilometre: 0 m (z_g + 1 km = 2449.7 m); hours with an empty column: 0; grid points above the top level: 28–29 per hour (the top level, 50 hPa, lies at 20 537–20 718 m, so Cₙ² = 0 from about 18 km above the observatory to the grid's 25 km). The other variants' counts are in the notebook's second table and the golden file; the no-mask variant has 0 masked levels and no moved-up point under the column, z_g = 926 m has 2,908 masked levels (4 per hour), the nearest cell 3,571.

## 5. Bug hunt (spec #107 step 1)

| Check | How | Result |
|---|---|---|
| Units | P passed in hPa (the reader's `p_hpa`), Z = Φ/g₀ in m, T in K, S in s⁻¹; ε in arcsec from λ = 500×10⁻⁹ m | as eq. 7 expects |
| Constants against the PDF | eqs. 1–7 and §4 re-read in `papers/osborn_sarazin2018.pdf`: 80×10⁻⁶, P/(Tθ), P₀ = 1000 mbar, R/c_p = 0.286, L = √(2E/((g/θ)∂θ/∂z)), E = S², k = 6.0 | match `OS2018_MODEL`; the 0.98 λ/r₀ and 500 nm are not in O&S (an assumption, D57 item 8) |
| Targets against the PDF | Table 3 p. 7: ECMWF 0.52/0.62/0.81, 0.31/0.41/0.55, 0.33/0.45/0.65 | match `TARGETS` |
| Nights against the PDF | Table 1 p. 3 and the Appendix B captions (B1–B5) | match; 79 / 87 / 90 nights, 76 in both, as the research note found |
| Inputs and store ids | 44 Paranal stores plus the static store, ids and hashes in the golden file; reader QC: no missing, duplicate or extra hour, no non-finite value | correct region and period |
| Independent recomputation | `scripts/k9d_independent_check.py`: read the raw Zarr arrays of 2016-07-17 to 31, bilinear weights by hand, eq. 7 written out literally with midpoint T, P, θ, J by hand, against the module's native integral for the 55 dark hours | agree to 8 × 10⁻¹⁵ (column above the site) and 6 × 10⁻¹⁴ (ground layer with the moved-up layer) |
| Known-answer tests | `test_physics_known_answers.py` (RESEARCH §4.9's O&S state: N², Ri, L, Cₙ²; ε for J = 1e-13, 3e-13, 1e-12), `test_physics_properties.py`, the reader's and hours' tests, and this ticket's tests | all pass |
| Reader counts | masked 6 levels per hour, consistent with the 1449.7 m ground and 875 hPa at ~1264 m; 0 non-finite; 0 unstable | plausible |

No bug found. The grid was not re-run.

## 6. Differences and their causes (spec #107 step 3)

**Where the gap is.** In J, our free atmosphere is 1.45 times short of the J for 0.41″, our ground layer 5.4 times short of the J for 0.45″. Half of our ground-layer J comes from the moved-up layer (median 1.6 × 10⁻¹⁴ m^(1/3)) and half from the observatory's own kilometre.

**1. 29 pressure levels against 137 model levels (concrete, partly sized).** Between z_g and z_g + 1 km our column has 4 levels (850–775 hPa), and between 2635 and 3635 m one; ERA5's model levels have 20 and 7–8. O&S themselves "highlight the importance of considering more than 100 vertical levels". Coarse levels average the sharp near-surface gradients of θ and wind out, and Cₙ² ∝ (∂θ/∂z)^(4/3) S^(4/3) is non-linear in them, so it comes out weaker. **Evidence of size, added after the fact (D100a):** the one model-level day we hold (`ml/measure-paranal/2023-06-21`, the K4 test request, levels 49–137, 13 night hours, `reports/k4_model_level_test.md`) against the Chile pressure-level store at the same hours, both through the main run's settings (`scripts/k9d_model_level_day.py`, output `reports/repro_osborn_sarazin2018_model_level_day.json`). Both are analyses, so this isolates the levels:

| Night of 2023-06-20/21, 11 dark hours | Pressure levels | Model levels | J ratio (median of hourly) |
|---|---|---|---|
| Total median″ | 0.426 | 0.535 | 1.45 |
| Free atmosphere″ | 0.362 | 0.432 | 1.29 |
| Ground layer″ | 0.183 | 0.270 | 1.78 |

Applied to the main run, those ratios would give about 0.49″ total, 0.38″ free atmosphere and 0.23″ ground layer: the free atmosphere would stay within the tolerance, the total and the ground layer would still miss. One night, one season and a different year: it shows the direction and roughly the size, not the whole gap. *[uncertain: n = 11 hours]* The model-level surface height from the request's own z (1498.8 m bilinear) differs from the static store's 1449.7 m by 49 m; each column used its own.

**2. Forecasts against analyses (concrete, not sized).** O&S used ERA5 short forecasts from the 06 and 18 UT runs, up to 11 h after the run; we use the hourly analyses. Forecasts spin up boundary-layer structure (night-time stable layers, low-level jets) that the analyses smooth; the size can't be measured without the forecast download.

**3. Other differences, each small or unsized:**
- *Hours:* O&S compared only the on-the-hour times when the SCIDAR ran (about 4.8 h a night); we take every dark hour (9.2 h a night). The −12° and night-list variants move the medians by ≤ 0.002″, so the hour definition is unlikely to matter much, but the SCIDAR hours themselves are not published.
- *Grid altitude:* O&S's 926 m against our 1449.7 m (their 0.3° grid, interpolation unstated). The z_g = 926 m variant gives +0.032″ on the ground layer.
- *Top of the column:* our top near 20.6 km against their 25 km above the site (~27.6 km). Above 20 km Cₙ² is tiny; it can't explain 0.2″.
- *Wavelength and conversion:* not printed; at 550 nm all values would be 1.9% lower, which widens the gap.

**Does our product depend on these differences?** Yes for the first two: the product uses the same 29 pressure levels and the same analyses. Its absolute turbulence strength is meant to come from calibration against Paranal's and La Silla's measurements (D58), not from O&S's k, which is why the agent recommends accepting the miss (§10), but by step 3's wording a written explanation is not enough on its own.

## 7. What can't be emulated

- 06/18 UT forecasts against our analyses (§6 item 2); a closer emulation needs the ERA5-complete forecast download, an [ASK] (D57 item 8), not requested.
- 137 model levels against 29 pressure levels (§6 item 1).
- Our top near 20.6 km against their 25 km above the site.
- No SCIDAR timestamps: the hours behind Tables 2–3 are not published.

## 8. What the paper doesn't state, and how we read it

From the research note (branch `research/os2018-nights`), all still open in the PDF:

- **Dates:** which 83 of Table 1's 87 days count, whether "Days" are local evening or UT dates, and why Table 1 and the appendices disagree. Read: Appendix B's 79 "nights beginning" as evening dates (main), Table 1 and the union as sensitivities.
- **Hours** and the number of hourly pairs behind Table 3. Read: every dark hour (Sun below −18° at the sample), −12° as a sensitivity.
- **Whether Table 3's ECMWF column uses only the matched hours.** Read: our pooled hours.
- **Forecast steps; the 0.3° grid; which fields were interpolated horizontally; how model-level heights were made.** Read: analyses on our 0.25° grid, z, T, u, v bilinear, geopotential heights.
- **Gradients and the overbar on θ̄.** Read: our slab finite differences with midpoint T, P (log-p) and θ (D3).
- **Unstable layers.** Read: zero (D5), `abs` as a sensitivity; none occurred here.
- **The 250 m grid's interpolation, bin positions and integration.** Read: §2 (D100 items 1–2).
- **How the 926 m grid altitude was derived, and how the relocated layer was "interpolated".** Read: our bilinear orography; the moved-up layer read from the same point profile (D100 item 3).
- **How k was fitted** (statistic, random half), the value of g, the site coordinates, and the r₀→ε conversion and wavelength. Read: k = 6.0 as printed, g₀ = 9.80665, `configs/sites.yaml`, 0.98 λ/r₀ at 500 nm.

## 9. What is uncertain

- The levels effect is sized on one winter night of a different year (§6 item 1); a year of model-level analyses at Paranal (roadmap K11, then K10h's experiment) would size it properly. The forecast effect is not sized at all.
- The bilinear model ground (1449.7 m) sits 18–113 m under the first valid level, so the bottom moved-up point has no data; the held variant shows this is worth 0.022″ on the ground layer.
- Our free-atmosphere match (0.33″ against their ECMWF 0.41″) is within the tolerance but low; the SCIDAR's own free atmosphere was 0.34″.
- The z_g = 926 m sensitivity moves the model ground in both of its roles (the moved-up layer's base and the underground mask) through one setting (D100 item 5). Moving only the base would leave three of its four moved-up points under our 1449.7 m mask, so it would measure our mask rather than O&S's grid altitude. Riley may prefer the other reading; it would be an informational variant added after the fact.
- The model-level day (§6) is informational and not in the golden file: its input lives on `/staging` only, so it can't be recomputed once that is cleaned. Its JSON records the code commit and software versions.
- A match would only ever mean "consistent with" O&S's method (D57 item 7).

## 10. Question for Riley

**Answered:** Riley chose option 1 on 2026-12-18, relayed by the CT orchestrator and recorded on #112 and in D100 item 9. The question as it was posted on #112:

The Paranal turbulence check (Osborn & Sarazin's forecast model) matched their high-altitude seeing (0.33″ against 0.41″, inside the ±0.1″ allowed) but not the total (0.40″ against 0.62″) or the lowest kilometre (0.16″ against 0.45″). No bug was found. The likely cause is that our weather data has only 4 layers in the lowest kilometre where theirs had 20, plus they used forecasts rather than the smoothed "best estimate" analyses. A one-night test on data we already had shows the extra layers close about half of the gap. Our map uses the same coarse layers, which is why the rules say I can't close this as explained on my own.

- **Option 1 (recommended): accept it as "missed, explained" and merge.** The high-altitude part matches, the code was checked independently, and our map's absolute seeing level is set by the planned calibration against Paranal's and La Silla's measurements, not by this paper's constant. The forecast download stays a gate-1 question, as already decided.
- **Option 2: download ERA5 model-level forecasts for O&S's 79 nights now** to test the rest. Rough size from the K4 test: about 340,000 fields, 0.5 GB, and 3–6 days of our one CDS job slot at ~5 h queue per request (untested: forecast availability on the CDS, and the CDS refused month-sized model-level requests for K11).
- **Option 3: wait for the year of model-level analyses (K11) and its experiment (K10h)** to size the layers effect properly, then decide. K11 itself is waiting on you for a request size.
