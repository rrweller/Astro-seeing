# Haslebacher et al. 2022 (a): their code vs ours at Paranal, month by month

Roadmap item K9a, ticket #109, spec #107. Decisions: D19, D27, D28 (a), D57 item 9, D61, D97.

**Outcome: passed.** In all 22 months, April 2016 to January 2018, our monthly mean seeing is within 0.1 % of their code's on the same input. Every month differs by −9.39 × 10⁻⁷ (relative), and no single hour differs by more. That number is exactly the ratio of the two codes' radian-to-arcsecond constants: they use 206265, we use the exact 206264.806. So the two codes agree to rounding, as the one-hour smoke test did (9.4 × 10⁻⁷, 2026-09-27), now over 16,104 hours.

"Passed" means our implementation of their method matches their code. It doesn't reproduce any number printed in their paper: their per-site calibration needs in-situ seeing that isn't published (D27). That account belongs to part (c) (ticket #115).

## 1. Settings, and the commit that fixed them

- **Grid and month list fixed in commit `9716d7d`** on branch `k9a-haslebacher-paranal`, before the first real-data run; the commit stays readable from the pull request that closes #109 after the squash merge. The grid and month list live as data in `src/astroseeing/repro/haslebacher.py` (`VARIANT_GRID`, `PARANAL`) and didn't change after that commit. Later commits on the branch changed only how results are recorded: the site's coordinates kept under `settings.site`, which its name had overwritten; `netCDF4` dropped from the imports that may be stubbed; a non-finite level count added; the code-review fixes. The golden file was regenerated from scratch each time, before anything landed on `dev`, with the gated numbers unchanged.
- **Their code:** `climxa.ERA5_seeing_calc` from `external/haslebacher` (GPL-3.0), commit `1da37124f6dd41b9e4d1b24f4b289c02b4aaa760`. It is imported and called unmodified: the module refuses to run if any tracked file in their checkout is changed, and the commit goes into every golden result. Only the plotting packages `climxa.py` imports at module level and our environment lacks (seaborn, skill_metrics, webcolors, labellines, cartopy) are stand-ins during the import, and they are removed afterwards. `netCDF4` is real and must be installed; the smoke test stubbed it.
- **Input:** `era5/pl/paranal/*.zarr`, 44 half-month stores (two per month), all 24 UTC hours; static store `era5/static/paranal/2023-01-01.zarr`. Every id and its `content_sha256` is in `tests/golden/haslebacher2022.json`, per month.
- **Site value:** the nearest grid point to Paranal (−24.63, −70.40), which is (−24.75, −70.50). That is the point their code picks (`ds.sel(longitude=…, latitude=…, method='nearest')` with the same coordinates in their site table). Our reader makes the columns and both codes get the same ones. Their NetCDF reader isn't used, because our data are Zarr stores (D97 item 1).
- **Levels:** their 28 (the stored 29 without 70 hPa), from 900 hPa (Table 4) up to 50 hPa: 24 levels, 23 slabs.
- **Physics in both codes:** O&S eq. 13 with 80 × 10⁻⁶; T, P and θ at each slab's lower level; Δz = |z₁ − z₀|/g; |Δθ| in N²; J = Σ Cₙ²·Δz; ε = 0.976 λ/r₀ at λ = 500 nm. Ours is `compute_profile(…, HASLEBACHER2022_MODEL)` and `seeing_with_convention(J, HASLEBACHER2022)`. The physics, site reader and constants are unchanged.
- **k:** the same arbitrary k = 1 in both codes, which is their hard-coded `k_var`. Their per-site calibration (seeing × mean in-situ / mean model seeing) runs with `mean_insitu = 1.0` and is divided out again, so both sides report uncalibrated seeing (D97 item 2).
- **Statistic:** the mean of hourly seeing over all hours of each calendar month. The golden file also holds the median, quartiles and counts.

## 2. The variant grid against target and tolerance

| Variant | Status | Mask | What it is |
|---|---|---|---|
| `code_vs_code` | **gating** | off | Their settings above. Their code has no underground mask. |
| `ours_masked` | informational | on | Ours with D57 item 1's underground mask: levels at or below the cell's static orography are dropped. |

Target for both: their code's monthly mean on the same input. Tolerance `{"rel": 0.001, "on": ["mean_seeing"]}`. `code_vs_code` is gating because the ticket defines the check that way: one main run, at their settings, in both codes (spec #107). `ours_masked` is shown against the same target to show how far our product's masking rule moves the number.

Monthly means (uncalibrated, k = 1, arcsec):

| Month | Hours | Theirs | Ours (gating) | Rel. diff | Ours, masked | Rel. diff, masked |
|---|---|---|---|---|---|---|
| 2016-04 | 720 | 0.203581 | 0.203581 | −9.39e-07 | 0.198865 | −2.32 % |
| 2016-05 | 744 | 0.201089 | 0.201089 | −9.39e-07 | 0.196006 | −2.53 % |
| 2016-06 | 720 | 0.205028 | 0.205028 | −9.39e-07 | 0.201183 | −1.88 % |
| 2016-07 | 744 | 0.211331 | 0.211331 | −9.39e-07 | 0.206609 | −2.23 % |
| 2016-08 | 744 | 0.178580 | 0.178580 | −9.39e-07 | 0.171761 | −3.82 % |
| 2016-09 | 720 | 0.160919 | 0.160919 | −9.39e-07 | 0.154897 | −3.74 % |
| 2016-10 | 744 | 0.195136 | 0.195136 | −9.39e-07 | 0.189247 | −3.02 % |
| 2016-11 | 720 | 0.187161 | 0.187161 | −9.39e-07 | 0.182022 | −2.75 % |
| 2016-12 | 744 | 0.182982 | 0.182982 | −9.39e-07 | 0.178405 | −2.50 % |
| 2017-01 | 744 | 0.144933 | 0.144933 | −9.39e-07 | 0.140677 | −2.94 % |
| 2017-02 | 672 | 0.163693 | 0.163693 | −9.39e-07 | 0.159776 | −2.39 % |
| 2017-03 | 744 | 0.167525 | 0.167525 | −9.39e-07 | 0.162773 | −2.84 % |
| 2017-04 | 720 | 0.186264 | 0.186264 | −9.39e-07 | 0.181479 | −2.57 % |
| 2017-05 | 744 | 0.254793 | 0.254793 | −9.39e-07 | 0.249809 | −1.96 % |
| 2017-06 | 720 | 0.236895 | 0.236895 | −9.39e-07 | 0.231257 | −2.38 % |
| 2017-07 | 744 | 0.205387 | 0.205387 | −9.39e-07 | 0.199981 | −2.63 % |
| 2017-08 | 744 | 0.208193 | 0.208193 | −9.39e-07 | 0.203245 | −2.38 % |
| 2017-09 | 720 | 0.230539 | 0.230539 | −9.39e-07 | 0.224300 | −2.71 % |
| 2017-10 | 744 | 0.208552 | 0.208552 | −9.39e-07 | 0.202020 | −3.13 % |
| 2017-11 | 720 | 0.192627 | 0.192627 | −9.39e-07 | 0.186752 | −3.05 % |
| 2017-12 | 744 | 0.184760 | 0.184760 | −9.39e-07 | 0.179739 | −2.72 % |
| 2018-01 | 744 | 0.169908 | 0.169908 | −9.39e-07 | 0.164969 | −2.91 % |

- **Gating: 22 of 22 months within 0.1 %.** The largest hourly relative difference is 9.39 × 10⁻⁷ in every month.
- **Masked (informational): 0 of 22 within 0.1 %.** It is 1.9–3.8 % lower every month, and up to 18 % lower in a single hour. This is expected, not a fault: the mask removes the 900→875 hPa slab in the hours when 900 hPa is underground (§4), and Cₙ² is never negative, so removing a slab can only lower J. Their method has no mask, so this variant isn't a test of their code.

![Monthly means and relative differences](figures/haslebacher2022_monthly.png)

## 3. Differences and their causes

- **−9.39 × 10⁻⁷, every hour and every month:** the radian-to-arcsecond constant, 206265 (theirs) vs 180·3600/π = 206264.806 (ours). 206265/206264.806 − 1 = 9.39 × 10⁻⁷. Seeing is linear in the constant, so this ratio carries straight through, and nothing else differs at that level. A synthetic-store test pins this number (`tests/test_repro_haslebacher.py`).
- **Algebraic form:** ours evaluates eq. 13 as k[A P/(Tθ)]²(2θ/g)^(2/3) S^(4/3) |∂θ/∂z|^(4/3); theirs as written, (2E/N²)^(2/3)(∂θ/∂z)². They are identical for every finite slab. They would differ only where Δθ = 0 exactly (theirs NaN, ours 0). That happened in no hour (0 hours dropped as non-finite).
- **z round trip:** our reader gives z/g₀ and their code takes geopotential and divides by its g. Their input is our z × g₀, with g = g₀ = 9.80665 on both sides, so the round trip costs at most one floating-point rounding (~10⁻¹⁶). That is invisible next to the 10⁻⁶ above.

## 4. Counts

Over the 16,104 hours (22 months, all 24 UTC hours, 0 missing and 0 duplicate; the reader refuses either):

| Count | Gating (no mask) | Masked (informational) |
|---|---|---|
| Hours used | 16,104 | 16,104 |
| Non-finite hours dropped | 0 | 0 |
| Hours with 900 hPa at or below the cell's model ground | 14,485 (89.9 %) | 14,485 |
| Masked level values | 0 | 14,485 (only ever 900 hPa) |
| Invalid slabs | 0 | 14,485 |
| Unstable slabs (Δθ ≤ 0; both codes use \|Δθ\|) | 51 | 51 |
| Non-finite level values (`level_nonfinite`) | 0 | 0 |

- **The model ground** of the nearest cell is 1039.8 m (static z/g₀), while Paranal itself is at 2635 m. The 900 hPa surface lies at 957–1085 m (median 1020 m), so it is underground in 9 hours out of 10. 875 hPa (1198–1320 m) never is.
- **D57 item 1's check** ("on Paranal, which has both, the CT checks that this test and p > surface pressure agree"). It uses the nearest-point surface pressure in the 22 single-level stores `era5/sl/paranal/2016-04.zarr` … `2018-01.zarr` (ids and hashes below; the notebook prints them), aligned hour by hour with the pressure-level hours. "z(900) ≤ orography" holds in 14,485 hours and "900 hPa > surface pressure" in 14,387. The two tests agree in 16,004 of 16,104 hours (99.4 %). All 100 disagreements are borderline, with 900 hPa within about 1 m (0.14 hPa) of the ground by either test. In 99 of them, z(900) is 0.003–0.95 m below the orography while surface pressure is 900.00–900.14 hPa, so 900 hPa is just above ground by pressure. In the other one, surface pressure is 899.99 hPa and z(900) is 0.06 m above the orography. At ~10 m per hPa here, 0.1 hPa is about 1 m, so the two tests differ only within the precision of ERA5's own surface fields. **The height test agrees with the pressure test.**

  <details><summary>Single-level stores read for this check</summary>

  | Store | content_sha256 |
  |---|---|
  | `era5/sl/paranal/2016-04.zarr` | `154ebb533c262c3f82e9dd549bf214e1dd8868886aebb74dace705804ad026e8` |
  | `era5/sl/paranal/2016-05.zarr` | `1b35dee0079e2a22216e6e63aaa476ed27cc9883bd5e5f4ede7118ea05255cc2` |
  | `era5/sl/paranal/2016-06.zarr` | `69449fad25616a93682b52dad7e69045f1c6a9f1aafefea301865187f537c5b1` |
  | `era5/sl/paranal/2016-07.zarr` | `06fa9f24ee24a3a6d502f106a6a21755b6a6f27aaace1c892b887017c262e3ea` |
  | `era5/sl/paranal/2016-08.zarr` | `672ad9a292887548d3d45e3916fc29f659c8bddcfd1264b6c72ac28a2e476f11` |
  | `era5/sl/paranal/2016-09.zarr` | `2a573afd3ce6b2b1ec78fe5a72612fc990a7a05fc78448fd0358213e7b812f12` |
  | `era5/sl/paranal/2016-10.zarr` | `414bf2453025cd4f32d3b3dcc07752c908812ea41aaa279598d3a1ce56374b3f` |
  | `era5/sl/paranal/2016-11.zarr` | `eb4212cab53a315a1c2e1e4bade62f1edd096649d0b32bdac4b3ba22384fea31` |
  | `era5/sl/paranal/2016-12.zarr` | `faaaa66d1e3e451c50db8df83cd4140beb81e4f7a4a2f21eeb0bf790f68e8ea2` |
  | `era5/sl/paranal/2017-01.zarr` | `9a2cd16af61e6e3b1fd99bd0b84effa7f74470135abfa819cfc81d1332913da4` |
  | `era5/sl/paranal/2017-02.zarr` | `a67f086f31648ade1acbc56b9c4dd62faa42ccc101f633a1f12f30c285dcb7f7` |
  | `era5/sl/paranal/2017-03.zarr` | `b56e62a2f518aebb1619b6b98ba2ce435d3e465e8290b2eca26e358a9c49992e` |
  | `era5/sl/paranal/2017-04.zarr` | `ebab0d3d791b745e92235eb029bffd339b7f226d9bc8fb3bb456590069676046` |
  | `era5/sl/paranal/2017-05.zarr` | `2d5bd1a778b502835e03d2031d2dfe2647c8b1b7e84bb1f28733339827fffe25` |
  | `era5/sl/paranal/2017-06.zarr` | `e9d4bc5b2db091d32443d0500752b123976eb44eaeb69bbde99ae071faff68af` |
  | `era5/sl/paranal/2017-07.zarr` | `0296799daf87045f8c552b012498ae1995a34afbc9beeae14f69a77053d624ec` |
  | `era5/sl/paranal/2017-08.zarr` | `839f6fc16e7c13457de81970d8a6cc4b3b93dbf4cc2cdf5017fc23c649e7ef5a` |
  | `era5/sl/paranal/2017-09.zarr` | `f30a33d0a8aabb54f6fd55a1afd18aab8dae84a87b005c18e004a95ee17b8acf` |
  | `era5/sl/paranal/2017-10.zarr` | `495210809419e0139ff43a79a40da1ecb446d71e6040ca627551db1f91731756` |
  | `era5/sl/paranal/2017-11.zarr` | `fe66b78c8e8b50888ec6136f66262fdd901cbed6c78a68b6445636bcb832aa9b` |
  | `era5/sl/paranal/2017-12.zarr` | `fde97690cd6a0f4703abbf87cb2c8c00660e0e8a07d935829bc6d7a52209c4c5` |
  | `era5/sl/paranal/2018-01.zarr` | `32d614e79404b4064782c888e20dd9bdb0c2e4f01b2a876c520acde29df43137` |

  </details>

- **Sanity check on Table 4's level:** the mean nearest-point surface pressure over these 22 months is 898.0 hPa (range 891.3–904.9), so the closest of their levels is 900 hPa. That matches Table 4 for Paranal. The proper check is part (b), on 1979–2020 (ticket #113).

## 5. What the paper doesn't state, and how we read it

- **The calibration constant k:** Table 4 and §4.6 give the method, but the per-site k comes from unpublished in-situ means (D27). Their script hard-codes `k_var = 1` and scales seeing afterwards. We use k = 1 in both codes and divide their calibration out (D97 item 2). Any common k would give the same relative differences, because seeing scales as k^(3/5) on both sides.
- **The grid point:** the paper doesn't say which ERA5 point. Their code takes the nearest one to the observatory coordinates, and so do we.
- **The hours:** the paper compares monthly means of in-situ data. Their code loads every hour (day and night) for the ERA5 side, and so do we (D57 item 3).
- **The levels:** the paper says ERA5 has 37 pressure levels. Their code uses 28 (no 70 hPa; their Chile download also lacks 975 hPa, which doesn't matter above a 900 hPa start).
- **The integration:** "Euler forward" in the paper means, in the code, one slab per pair of neighbouring levels, with the state taken at the lower level. That is `state_at="lower"` in our model.

## 6. What is uncertain

- **The check covers their seeing function, not their whole pipeline.** Their NetCDF reader (`read_ERA5_seeing_data`), their start-level pick from surface pressure and their calibration step are not exercised here: we feed `ERA5_seeing_calc` the same columns as our code. The start level is checked in part (b). The calibration can't be checked without their in-situ data (D27).
- **Agreement is code vs code on our ERA5.** Their own ERA5 NetCDF files (packed differently, downloaded from the old CDS in 2020–21) may hold slightly different numbers at the 10⁻⁴–10⁻³ level. That would move both codes the same way and doesn't touch this check.
- **Masking:** the masked variant shows what D57 item 1 would do at a site where the model ground and the start level are within metres of each other. It is informational and judges nothing.

## 7. Files

- `src/astroseeing/repro/haslebacher.py`: the paper module (`site_results`, `paper_results`, `VARIANT_GRID`, `PARANAL`). It can be pointed at another site's region, static store, start level and months (`SiteSetup`). Ticket #114 reuses it for Mauna Kea and San Pedro Mártir.
- `notebooks/haslebacher2022.py`: runs the module, writes the golden file, prints the table above and draws the figure (~90 s on the CT).
- `tests/golden/haslebacher2022.json`: 44 results, 22 gating and 22 informational (schema `astro-golden/1`).
- `tests/test_repro_haslebacher.py`:
  - the golden test (marked `data`, skips without `/data` or without their code). It recomputes all 44 results from the NAS, and `check_golden` must report no differences;
  - synthetic-store tests: the arcsec constant as a known answer with their real code; the underground-hour count as a known answer (100 of 744 hours); a property test that masking never raises seeing and that higher ground hides no fewer hours; the target being their code's mean; the committed grid; refusing modified code.
- The one-hour smoke-test notebook `notebooks/haslebacher2022_code_vs_code.py` is retired (one notebook per paper, AGENTS.md): this notebook replaces it, and it stays in git history. Its result, `reports/haslebacher2022_code_vs_code.json`, stays as the record of that first check.
