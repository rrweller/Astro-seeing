# Haslebacher et al. 2022: (a) their code vs ours, month by month; (b) Table 4's start levels; (c) what can't be reproduced

Roadmap items K9a (Paranal, ticket #109, D97), K9f (Mauna Kea and San Pedro Mártir, ticket #114, D102) and K9g (La Silla and Cerro Tololo, ticket #115, D103a); spec #107. Decisions: D19, D27, D28 (a), D57 item 9, D61.

**Sites run (part (a)):** Paranal, Mauna Kea, San Pedro Mártir, La Silla and Cerro Tololo: 118 gating months, all within 0.1 %. **Not run, no data:** La Palma, Siding Spring and Sutherland (D57 item 9); a full download would be a separate request for Riley. §1–§7 are the Paranal run; §8 adds the two TMT sites; §11 adds La Silla and Cerro Tololo, whose grid points the account (§10.3) found in our Chile stores.

**Part (b), Table 4's start levels:** roadmap item K9e, ticket #113. Decisions: D19, D28 (b), D57 item 4, D61, D101, D134. §9. **Outcome: passed**, 8 of 8 sites.

**Part (c), the written account:** roadmap item K9g, ticket #115, D103. §10 says what of the paper we reproduced, what we can't, and why. **Outcome: passed** (every D28 and D57 item has an outcome). Two findings correct earlier notes: their published La Palma seeing-model results appear to have been computed from 975 hPa, not Table 4's 1000 hPa (§10.4); and La Silla and Cerro Tololo are in stores we already hold (§10.3), so they were then run (§11, passed, 48 of 48 months).

**Outcome: passed.** In all 22 months, April 2016 to January 2018, our monthly mean seeing is within 0.1 % of their code's on the same input. Every month differs by −9.39 × 10⁻⁷ (relative), and no single hour differs by more. That number is exactly the ratio of the two codes' radian-to-arcsecond constants: they use 206265, we use the exact 206264.806. So the two codes agree to rounding, as the one-hour smoke test did (9.4 × 10⁻⁷, 2026-09-27), now over 16,104 hours.

"Passed" means our implementation of their method matches their code. It doesn't reproduce any number printed in their paper: their per-site calibration needs in-situ seeing that isn't published (D27). That account is part (c), §10.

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

![Monthly means and relative differences at Paranal](figures/haslebacher2022_monthly_paranal.png)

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
- `notebooks/haslebacher2022.py`: runs the module for every site (three at first, five since §11), writes the golden file, prints the tables and draws one figure per site (`reports/figures/haslebacher2022_monthly_<site>.png`; ~5 min on the CT).
- `tests/golden/haslebacher2022.json`: 236 results for part (a), 118 gating and 118 informational (Paranal 44, Mauna Kea 48, San Pedro Mártir 48, La Silla 48, Cerro Tololo 48; schema `astro-golden/1`).
- `tests/test_repro_haslebacher.py`:
  - the golden test (marked `data`, skips without `/data` or without their code). It recomputes every result from the NAS, and `check_golden` must report no differences;
  - synthetic-store tests: the arcsec constant as a known answer with their real code; the underground-hour count as a known answer (100 of 744 hours); a property test that masking never raises seeing and that higher ground hides no fewer hours; the target being their code's mean; the committed grids (Paranal, and the two TMT set-ups with their Table 1 coordinates and `era5_point`s); a store holding only a Night window, at an 800 hPa start, agreeing to the arcsec constant (#114); refusing modified code.
- The one-hour smoke-test notebook `notebooks/haslebacher2022_code_vs_code.py` is retired (one notebook per paper, AGENTS.md): this notebook replaces it, and it stays in git history. Its result, `reports/haslebacher2022_code_vs_code.json`, stays as the record of that first check.

## 8. Mauna Kea and San Pedro Mártir (ticket #114, roadmap K9f)

**Outcome: passed.** All 48 months (24 per site, January 2006 to December 2007) are within 0.1 %: every monthly mean differs by −9.39 × 10⁻⁷, and the largest hourly relative difference is 9.39 × 10⁻⁷ in every month, the same radian-to-arcsecond ratio as at Paranal (§3). Nothing else differs at that level. Over the 18,980 hours, 0 were dropped as non-finite.

### 8.1 Settings, and the commit that fixed them

- **Grid fixed in commit `e6a214a`** on branch `k9f-haslebacher`, pushed before the first real-data run (it stays readable from the pull request that closes #114 after the squash merge). It adds `MAUNA_KEA` and `SAN_PEDRO_MARTIR` to `SITES` in `src/astroseeing/repro/haslebacher.py`. The variant grid (`VARIANT_GRID`, §2) is unchanged, and so are the site reader, physics and constants. After that commit only the notebook, this report, D102, the figures and the golden file changed, plus one recording fix from the code review: each result's `statistic` text now names the hours it is taken over (it said "all hours" for the TMT sites too). The golden file was rewritten from `dev`'s copy after that fix; no number changed, and Paranal's 44 results are byte-identical.
- **Their code:** as §1, commit `1da37124f6dd41b9e4d1b24f4b289c02b4aaa760`, unmodified.
- **Sites:** Table 1 coordinates as in `configs/sites.yaml` (`haslebacher2022`): Mauna Kea 19.82, −155.47; San Pedro Mártir 31.04, −115.46. The nearest grid points are (19.75, −155.50) and (31.00, −115.50). Our `Nearest` rule picks them, which is the rule their code applies (`sel(…, method='nearest')`); a unit test checks that our pick equals the `era5_point`s in `configs/sites.yaml`. For Mauna Kea it is also the nearest point to TMT's 13N (19.833, −155.481).
- **Start levels (Table 4):** Mauna Kea 800 hPa (20 of their levels, 19 slabs); San Pedro Mártir 850 hPa (22 levels, 21 slabs); up to 50 hPa, no 70 hPa.
- **Input:** K2's TMT boxes, `era5/pl/tmt_mauna_kea/*.zarr` and `era5/pl/tmt_spm/*.zarr`, one store per month, 2006-01 … 2007-12; static stores `era5/static/tmt_mauna_kea/2023-01-01.zarr` and `era5/static/tmt_spm/2023-01-01.zarr` (ERA5's orography is time-invariant, so the static store's 2023 date doesn't matter for 2006–2007). Each month's ids and `content_sha256` are in the golden file; the full list is below.
- **Hours:** the TMT boxes' Night windows (D58): Mauna Kea 04–16 UTC, San Pedro Mártir 02–14 UTC, 13 hours a day, every day. The reader refuses a missing or duplicate hour; none was found. The golden file's `statistic` names the hours ("mean seeing over the stored UTC hours 04–16 of every day of the month").
- **Physics, k, statistic:** as §1 (k = 1 in both codes, their calibration divided out, monthly mean of hourly seeing).

### 8.2 The variant grid against target and tolerance

The grid is §2's: `code_vs_code` gating, `ours_masked` informational, both judged against their code's monthly mean on the same input, tolerance `{"rel": 0.001, "on": ["mean_seeing"]}`. `code_vs_code` is gating for the same reason as at Paranal.

**Not run:** a check that the Night window changes anything. Both codes see identical input, so which hours they see doesn't matter to a code-vs-code check; the all-hours comparison at Paranal (§2) already covers day and night. The means below are therefore Night-window means and are not comparable with Paranal's all-hour means.

**Mauna Kea** (UTC hours 4–16):

| Month | Hours | Theirs | Ours (gating) | Rel. diff | Start level underground (h) | Ours, masked | Rel. diff, masked |
|---|---|---|---|---|---|---|---|
| 2006-01 | 403 | 0.158902 | 0.158902 | -9.39e-07 | 403 | 0.154306 | -2.89 % |
| 2006-02 | 364 | 0.184335 | 0.184335 | -9.39e-07 | 364 | 0.182461 | -1.02 % |
| 2006-03 | 403 | 0.154092 | 0.154092 | -9.39e-07 | 403 | 0.152013 | -1.35 % |
| 2006-04 | 390 | 0.151218 | 0.151218 | -9.39e-07 | 390 | 0.147185 | -2.67 % |
| 2006-05 | 403 | 0.152106 | 0.152106 | -9.39e-07 | 403 | 0.149005 | -2.04 % |
| 2006-06 | 390 | 0.143790 | 0.143790 | -9.39e-07 | 390 | 0.138210 | -3.88 % |
| 2006-07 | 403 | 0.144483 | 0.144483 | -9.39e-07 | 403 | 0.138906 | -3.86 % |
| 2006-08 | 403 | 0.130164 | 0.130164 | -9.39e-07 | 403 | 0.125463 | -3.61 % |
| 2006-09 | 390 | 0.126222 | 0.126222 | -9.39e-07 | 390 | 0.122558 | -2.90 % |
| 2006-10 | 403 | 0.125373 | 0.125373 | -9.39e-07 | 403 | 0.123160 | -1.77 % |
| 2006-11 | 390 | 0.137626 | 0.137626 | -9.39e-07 | 390 | 0.133960 | -2.66 % |
| 2006-12 | 403 | 0.144723 | 0.144723 | -9.39e-07 | 403 | 0.138264 | -4.46 % |
| 2007-01 | 403 | 0.174885 | 0.174885 | -9.39e-07 | 403 | 0.171135 | -2.14 % |
| 2007-02 | 364 | 0.183151 | 0.183151 | -9.39e-07 | 364 | 0.179280 | -2.11 % |
| 2007-03 | 403 | 0.159927 | 0.159927 | -9.39e-07 | 403 | 0.157128 | -1.75 % |
| 2007-04 | 390 | 0.153732 | 0.153732 | -9.39e-07 | 390 | 0.149512 | -2.75 % |
| 2007-05 | 403 | 0.138563 | 0.138563 | -9.39e-07 | 403 | 0.134839 | -2.69 % |
| 2007-06 | 390 | 0.119269 | 0.119269 | -9.39e-07 | 390 | 0.114444 | -4.05 % |
| 2007-07 | 403 | 0.143089 | 0.143088 | -9.39e-07 | 403 | 0.137204 | -4.11 % |
| 2007-08 | 403 | 0.126074 | 0.126074 | -9.39e-07 | 403 | 0.121854 | -3.35 % |
| 2007-09 | 390 | 0.129409 | 0.129409 | -9.39e-07 | 390 | 0.125848 | -2.75 % |
| 2007-10 | 403 | 0.123923 | 0.123923 | -9.39e-07 | 403 | 0.119001 | -3.97 % |
| 2007-11 | 390 | 0.130968 | 0.130968 | -9.39e-07 | 390 | 0.127869 | -2.37 % |
| 2007-12 | 403 | 0.152793 | 0.152793 | -9.39e-07 | 403 | 0.147975 | -3.15 % |

**San Pedro Mártir** (UTC hours 2–14):

| Month | Hours | Theirs | Ours (gating) | Rel. diff | Start level underground (h) | Ours, masked | Rel. diff, masked |
|---|---|---|---|---|---|---|---|
| 2006-01 | 403 | 0.201200 | 0.201199 | -9.39e-07 | 301 | 0.194877 | -3.14 % |
| 2006-02 | 364 | 0.207631 | 0.207631 | -9.39e-07 | 312 | 0.202303 | -2.57 % |
| 2006-03 | 403 | 0.221601 | 0.221600 | -9.39e-07 | 392 | 0.214380 | -3.26 % |
| 2006-04 | 390 | 0.210530 | 0.210530 | -9.39e-07 | 390 | 0.203460 | -3.36 % |
| 2006-05 | 403 | 0.138011 | 0.138011 | -9.39e-07 | 402 | 0.129639 | -6.07 % |
| 2006-06 | 390 | 0.117113 | 0.117113 | -9.39e-07 | 361 | 0.110571 | -5.59 % |
| 2006-07 | 403 | 0.105057 | 0.105056 | -9.39e-07 | 337 | 0.100037 | -4.78 % |
| 2006-08 | 403 | 0.104902 | 0.104902 | -9.39e-07 | 385 | 0.099852 | -4.81 % |
| 2006-09 | 390 | 0.142139 | 0.142139 | -9.39e-07 | 343 | 0.137589 | -3.20 % |
| 2006-10 | 403 | 0.173768 | 0.173768 | -9.39e-07 | 375 | 0.168421 | -3.08 % |
| 2006-11 | 390 | 0.155008 | 0.155007 | -9.39e-07 | 309 | 0.148656 | -4.10 % |
| 2006-12 | 403 | 0.211362 | 0.211362 | -9.39e-07 | 202 | 0.207790 | -1.69 % |
| 2007-01 | 403 | 0.241596 | 0.241596 | -9.39e-07 | 338 | 0.235602 | -2.48 % |
| 2007-02 | 364 | 0.221292 | 0.221292 | -9.39e-07 | 259 | 0.214951 | -2.87 % |
| 2007-03 | 403 | 0.198427 | 0.198426 | -9.39e-07 | 344 | 0.192320 | -3.08 % |
| 2007-04 | 390 | 0.192779 | 0.192779 | -9.39e-07 | 389 | 0.181525 | -5.84 % |
| 2007-05 | 403 | 0.149918 | 0.149917 | -9.39e-07 | 403 | 0.141171 | -5.83 % |
| 2007-06 | 390 | 0.128879 | 0.128879 | -9.39e-07 | 362 | 0.122059 | -5.29 % |
| 2007-07 | 403 | 0.094985 | 0.094985 | -9.39e-07 | 383 | 0.088487 | -6.84 % |
| 2007-08 | 403 | 0.090296 | 0.090296 | -9.39e-07 | 392 | 0.084456 | -6.47 % |
| 2007-09 | 390 | 0.140261 | 0.140261 | -9.39e-07 | 390 | 0.134513 | -4.10 % |
| 2007-10 | 403 | 0.164997 | 0.164997 | -9.39e-07 | 296 | 0.158750 | -3.79 % |
| 2007-11 | 390 | 0.161241 | 0.161240 | -9.39e-07 | 373 | 0.155882 | -3.32 % |
| 2007-12 | 403 | 0.233005 | 0.233004 | -9.39e-07 | 306 | 0.226090 | -2.97 % |

- **Gating: 24 of 24 months within 0.1 % at each site** (48 of 48). The largest hourly relative difference is 9.39 × 10⁻⁷ in every month at both sites.
- **Masked (informational): 0 of 48 within 0.1 %.** Mauna Kea is 1.0–4.5 % lower each month (up to 18 % in a single hour), San Pedro Mártir 1.7–6.8 % lower (up to 31 % in one hour). As at Paranal, the mask removes the start-level slab in the hours when that level is underground (§8.3), and removing a slab can only lower J. Their method has no mask, so this variant judges nothing.

![Mauna Kea: monthly means and relative differences](figures/haslebacher2022_monthly_mauna_kea.png)

![San Pedro Mártir: monthly means and relative differences](figures/haslebacher2022_monthly_san_pedro_martir.png)

### 8.3 Counts

The counts are from the golden file. The model-ground heights and level-height ranges in the notes below are not stored there: they come from one `read_site` call per site over the 24 months, at the start level and the next one up, with the same stores and rule (run on 2026-12-10).

| Count | Mauna Kea, gating | Mauna Kea, masked | SPM, gating | SPM, masked |
|---|---|---|---|---|
| Hours used | 9,490 | 9,490 | 9,490 | 9,490 |
| Non-finite hours dropped | 0 | 0 | 0 | 0 |
| Hours with the start level at or below the cell's model ground | 9,490 (100 %) | 9,490 | 8,344 (87.9 %) | 8,344 |
| Masked level values | 0 | 9,490 (only ever the start level) | 0 | 8,344 (only ever 850 hPa) |
| Invalid slabs | 0 | 9,490 | 0 | 8,344 |
| Unstable slabs (Δθ ≤ 0; both codes use \|Δθ\|) | 46 | 46 | 317 | 317 |
| Non-finite level values (`level_nonfinite`) | 0 | 0 | 0 | 0 |

- **Mauna Kea's model ground** in the nearest cell is 2185.2 m (static z/g₀); the summit is at 4200 m. 800 hPa lies at 1981–2112 m (median 2051 m), so it is below the model ground in every hour. 775 hPa (2245–2378 m) never is. Table 4's 800 hPa still follows from their rule: the cell's 1979–2020 mean surface pressure is 787.74 hPa (K5, `reports/k5_haslebacher_sp_fetch.md`; part (b), #113, judges the levels), 12.3 hPa from 800 and 12.7 hPa from 775 (San Pedro Mártir: 847.22 hPa, so 850). Both views agree: the cell's ground lies above the 800 hPa surface and almost halfway to 775 hPa (134 m above 800 hPa's median height, 131 m below 775 hPa's), so their rule's pick is close to a tie.
- **San Pedro Mártir's model ground** is 1536.2 m; the observatory is at 2800 m. 850 hPa lies at 1392–1606 m (median 1507 m), below the ground in 87.9 % of hours; 825 hPa (1631–1859 m) never is.
- **Unstable slabs** are rare at Mauna Kea (46 of 180,310 slab-hours) and more common at San Pedro Mártir (317 of 199,290); San Pedro Mártir's cluster in June–September of both years (22–58 a month). Both codes take |Δθ|, so they agree on them.
- **D57 item 1's height-vs-pressure check** was run only at Paranal (§4), as D57 asks; it isn't repeated here.

  <details><summary>Mauna Kea: stores read</summary>

  | Store | content_sha256 |
  |---|---|
  | `era5/pl/tmt_mauna_kea/2006-01.zarr` | `aade47936dddeb643478eb1021c8b60954883b75c468b6c1b9c2063784941110` |
  | `era5/pl/tmt_mauna_kea/2006-02.zarr` | `3b998dc60c1ff804f221f6febc65a887f3f6ffed07cdde62ba3c8dde458a39a5` |
  | `era5/pl/tmt_mauna_kea/2006-03.zarr` | `0aa8992cc8a56aa6d9bbe0cc3eb190bf8ed338f668c88c51ee46591115c22d11` |
  | `era5/pl/tmt_mauna_kea/2006-04.zarr` | `df8e1361acda2173a97eced2ed3ca841471d08a0cd413bc66631cca08ca0b388` |
  | `era5/pl/tmt_mauna_kea/2006-05.zarr` | `7bea04cb1f3225ef6e0181893f5be047b3a162274927dc5604c4d5268eb59215` |
  | `era5/pl/tmt_mauna_kea/2006-06.zarr` | `ef3f8cf908d4237eee23ee86f185d1a8e248f085f336d6f7c848b91aefa47cd7` |
  | `era5/pl/tmt_mauna_kea/2006-07.zarr` | `d8e26f7fa105696014e325a45d3cc7811ce5ce2b1a2d979d6e0b224c385999e8` |
  | `era5/pl/tmt_mauna_kea/2006-08.zarr` | `c02f79cbe2a6adb68d5b50a7462d682492b8caa88c1b4a0f02814c69f9360b20` |
  | `era5/pl/tmt_mauna_kea/2006-09.zarr` | `a744ba5249ecb54e764b51acafda5d25344f6d21bde3546b6178d6d5b826bee8` |
  | `era5/pl/tmt_mauna_kea/2006-10.zarr` | `0e6546e5311b3c910813090658f8f3cb2ef50c1117e92109fdf4d748fd52c432` |
  | `era5/pl/tmt_mauna_kea/2006-11.zarr` | `594669a09ccaa1645de2538eb603d2399be0b8194e27d1734e92c451bbef1160` |
  | `era5/pl/tmt_mauna_kea/2006-12.zarr` | `df4137a637ff49a974de9efaf799cfdcae207d9870d223a9b87016560228f05e` |
  | `era5/pl/tmt_mauna_kea/2007-01.zarr` | `5b6d06b2d5e6f55dbc54ba267af155e97d503eb4def8b2598d4fda42891cc7f7` |
  | `era5/pl/tmt_mauna_kea/2007-02.zarr` | `b8e72cec2ddab307a1ebf1dd8af91ba72fce9c041807073021f582a67711c3da` |
  | `era5/pl/tmt_mauna_kea/2007-03.zarr` | `cafe6b2b60326c46c47c2eb74e9f394c0d4823f4646288faf8c5f1d51e1437eb` |
  | `era5/pl/tmt_mauna_kea/2007-04.zarr` | `719b24f37ff2dd7a29e8e73e7d89e258b8c3e56475d2e02dfbe1917cbf3c08dd` |
  | `era5/pl/tmt_mauna_kea/2007-05.zarr` | `c030ba45f1047b8b34568ab9b21b720223d33031e9a9cb37bc04827d7555d347` |
  | `era5/pl/tmt_mauna_kea/2007-06.zarr` | `7ccfe9003e85ea7c83835838f47c566a40a7c70f4bc34504cfc7ee64c4bd7fdc` |
  | `era5/pl/tmt_mauna_kea/2007-07.zarr` | `8ff60d537b6e0455b140b33f5fc8ff6833abbe7dc1c16c9337beff79286ddc05` |
  | `era5/pl/tmt_mauna_kea/2007-08.zarr` | `ad86fa253e43af0a30817a3a03ea05cfc2682ff06ef475821c6be0269d7987b7` |
  | `era5/pl/tmt_mauna_kea/2007-09.zarr` | `18e341594d904d9abb8712dfe64071f1aa7202740741f9d788dde2cc66b8adb2` |
  | `era5/pl/tmt_mauna_kea/2007-10.zarr` | `fb0a075ce37ec8a8bc069f2be6d890f24cc31fd4ad4749c101c06dc85f0d6d51` |
  | `era5/pl/tmt_mauna_kea/2007-11.zarr` | `75ed93925f397ee897cbdd066c42c4f1f03fb1766e84471cfc9cb652c1ae9e30` |
  | `era5/pl/tmt_mauna_kea/2007-12.zarr` | `1e6dd482da24a5695efb3a4ef62e145a2fe54dab1cb9fab071e0bef6d4358c3a` |
  | `era5/static/tmt_mauna_kea/2023-01-01.zarr` | `8e31f18a296f3b35f934475aa1bdb3192be8cffa979c545ea6baceab0796213f` |

  </details>

  <details><summary>San Pedro Mártir: stores read</summary>

  | Store | content_sha256 |
  |---|---|
  | `era5/pl/tmt_spm/2006-01.zarr` | `6def02febd2b53b281702b398b83ab16846dcec72d31e4b67b7be7d19d077637` |
  | `era5/pl/tmt_spm/2006-02.zarr` | `7b88c410da20e5f425d0e2733742e80af8b5195ce31e1a07e43aaa38477dd0bf` |
  | `era5/pl/tmt_spm/2006-03.zarr` | `f3d87158593f5ab376141a6ba45592460f2db1908365149b2ba346743bd1f33b` |
  | `era5/pl/tmt_spm/2006-04.zarr` | `c5ccb80e551ab1e41b1a9c04ce5fc685536d1429f2f0c611c4a529acefc0647e` |
  | `era5/pl/tmt_spm/2006-05.zarr` | `c2b1052f81e6400dabc9584a399b46c1e8fd70eac0cec56889be4c33d436e96b` |
  | `era5/pl/tmt_spm/2006-06.zarr` | `ccd45a25a76627b9cea5d3c2fbe8fb9a2317e1ab12d8e55d62f6a5a86518bf52` |
  | `era5/pl/tmt_spm/2006-07.zarr` | `57ce323197de338c60f8932e94c7726e23b541d5d3e6709b42c37a86ebea01a2` |
  | `era5/pl/tmt_spm/2006-08.zarr` | `df612fcbf6dd73fa722292c499ad8e5e057d4123c3a96f583172092c8d1af57b` |
  | `era5/pl/tmt_spm/2006-09.zarr` | `3af79c75a90ec065e1addb256dfe61bea6499ab15744e8f13695f18c22232432` |
  | `era5/pl/tmt_spm/2006-10.zarr` | `16b6774342683412ff6052cb84e620e1941742988b05465c73639cc74a73b414` |
  | `era5/pl/tmt_spm/2006-11.zarr` | `e7e7dffe20ba2464414ac4eec7a61435ae86150930065bc93b8b5179e0684917` |
  | `era5/pl/tmt_spm/2006-12.zarr` | `12367c2dc311e87ea76a5f28d95fd56cde920ebaab0dfb482ab678e37ff3832b` |
  | `era5/pl/tmt_spm/2007-01.zarr` | `4c30faae4f14337bfbfb62dafd412828aad13e0887839eb1b9f6c40973bc10e7` |
  | `era5/pl/tmt_spm/2007-02.zarr` | `4897d83bffa51d0dfd1c452520212d9129451558585f60032261df8d665a2bf4` |
  | `era5/pl/tmt_spm/2007-03.zarr` | `222ba9dcc942433836a4312a01644ee3a1ef53da7df6ebdb837a89c8548c1174` |
  | `era5/pl/tmt_spm/2007-04.zarr` | `afd09d1f83fec53229d1b8dde22b1ce8ec5ab13c7d75066fde0c8886841b2451` |
  | `era5/pl/tmt_spm/2007-05.zarr` | `07fdc5b7c4d951102bfb5b100c16ae5d2566a720d77a85fc0146600046b8aac4` |
  | `era5/pl/tmt_spm/2007-06.zarr` | `aa552779d9d0fbfd02b31357a72c287813030ff34e772a759411c55395ab996c` |
  | `era5/pl/tmt_spm/2007-07.zarr` | `f4824dcbdc0d751e5f9fa59f27b77e12069a8c0381fc8a3bbb980512319a3121` |
  | `era5/pl/tmt_spm/2007-08.zarr` | `9849023a6822d3306b2c4c7d0aa7493d7649e87692c2de1e12e07f8604e575b4` |
  | `era5/pl/tmt_spm/2007-09.zarr` | `5bd3265ecca5e5db4da9d9d30f8d2b1e8848bb9016ff3779f9d8d78302829896` |
  | `era5/pl/tmt_spm/2007-10.zarr` | `b990b346ea625f29b01b3392ec92e39a96ec10b712ef4c11fd26adcfc37bd3b5` |
  | `era5/pl/tmt_spm/2007-11.zarr` | `05f10d0343d4b2bcc89a3aa4773e6d740ace78249ce5277996f745f8c97109e0` |
  | `era5/pl/tmt_spm/2007-12.zarr` | `db102704d67aff770e7b8898328fd3ff4e1410ad7c0d90d7034ccfbdcebb8bdf` |
  | `era5/static/tmt_spm/2023-01-01.zarr` | `b79d82c4f1e4493be59ddbc360f6b230ec839db0db3a1c1e099c9befec46c9b6` |

  </details>


### 8.4 What the paper doesn't state, and how we read it

- **The period:** the paper compares ERA5 with in-situ seeing over each site's own period (their code: Mauna Kea 2010–2019, San Pedro Mártir 2005–2008). 2006–2007 is the period of our TMT stores (D57 item 9), not theirs. For a code-vs-code check the period only has to be the same for both codes.
- **Everything else** (grid point, levels, k, integration) is read as in §5.

### 8.5 What is uncertain

- As §6: the check covers their seeing function, not their NetCDF reader or calibration.
- **Night window only:** the TMT boxes hold a 13-hour Night window a day, so these monthly means aren't their code's monthly means over all hours. That doesn't affect the check (both codes see the same hours), but these numbers can't be set beside the paper's all-hour climatology.
- **The start level is underground at both sites** (always at Mauna Kea), as at Paranal. Their method integrates from it regardless; our product's mask would drop it. The masked variant shows the size of that choice here (1–7 % of the monthly mean), which is a question for our product's design, not for this check.

## 9. Part (b): Table 4's start levels from 1979–2020 ERA5 surface pressure

**Outcome: passed.** At all eight sites, the time-mean ERA5 surface pressure for 1979–2020 at the nearest grid point, put through their code's level rule, gives exactly Table 4's level. At La Palma the data support the paper's 1000 hPa, not the 975 hPa in their code's site table.

"Passed" means their published levels follow from ERA5 by the rule in their code. It says nothing about whether those levels are a good choice of ground layer: at Paranal, for example, 900 hPa lies below the model ground 9 hours in 10 (§4).

### 9.1 Settings, and the commit that fixed them

- **Grid, sites and rule fixed in commit `9f54e7b`** on branch `k9e-haslebacher`, before the first real-data run (`LEVEL_VARIANT_GRID`, `LEVEL_SITES`, `pick_level` in `src/astroseeing/repro/haslebacher.py`). Nothing in them changed afterwards.
- **Input:** K5's point stores (D134), one per site, every hour from 1979-01-01 00:00 to 2020-12-31 23:00 UTC (368,184 hours), from the CDS time-series product, at each site's `era5_point` in `configs/sites.yaml`:

  | Site | Grid point (lon, lat) | Store | content_sha256 |
  |---|---|---|---|
  | Mauna Kea | −155.50, 19.75 | `era5/sl_timeseries/haslebacher2022/mauna_kea/sp_19790101-20201231.zarr` | `562e41df2c2de0f47ee3aea3e013ab1d4bba777ecb7369d04ab4186b74f0b55d` |
  | Paranal | −70.50, −24.75 | `era5/sl_timeseries/haslebacher2022/paranal/sp_19790101-20201231.zarr` | `37225fe1199e2fdc66f6cf4d0b78073c6f1901c2be20cac47ba67337428eb062` |
  | La Silla | −70.75, −29.25 | `era5/sl_timeseries/haslebacher2022/la_silla/sp_19790101-20201231.zarr` | `65e80c2309d4831648b74777c6db5d117cbed2fcaccce697815cc11ac5585285` |
  | Cerro Tololo | −70.75, −30.25 | `era5/sl_timeseries/haslebacher2022/cerro_tololo/sp_19790101-20201231.zarr` | `3805df0821c62ad779b0bf819a831ed5df9841380c9f3f8230f8a8105a0f6dfe` |
  | La Palma | −18.00, 28.75 | `era5/sl_timeseries/haslebacher2022/la_palma/sp_19790101-20201231.zarr` | `280e8bbeb74ff8fc42269b81237cc02edbdef5373f1db74c4a89675b8b9cebff` |
  | Siding Spring | 149.00, −31.25 | `era5/sl_timeseries/haslebacher2022/siding_spring/sp_19790101-20201231.zarr` | `09a32a7f363842a41e6d1b67ea3c50eac79debe762c78448044a38200ae3d8c5` |
  | Sutherland | 20.75, −32.50 | `era5/sl_timeseries/haslebacher2022/sutherland/sp_19790101-20201231.zarr` | `5115e27a4a9d786b3d02dafc8f760a120775d311fd137332c6aac4df66bbf7bc` |
  | San Pedro Mártir | −115.50, 31.00 | `era5/sl_timeseries/haslebacher2022/san_pedro_martir/sp_19790101-20201231.zarr` | `180da68d65c1304c56477cb61a4cfebfdbf11035faf3e7dd9d8bd733c965c27b` |

  Only this one store per site is read, by name. Another fetch (K10a's check month, 2026-12-10) has since left shorter June 2017 stores in Paranal's directory; reading those too would count those hours twice, which the reader refuses (D101 item 7).

  The same ids and hashes are in every result of `tests/golden/haslebacher2022.json` and in `reports/k5_haslebacher_sp_fetch.md`.
- **The grid point is the one their code takes.** Their code selects `method='nearest'` at its own site-table coordinates, which differ slightly from Table 1 (for example La Palma −17.8851, 28.7572 against −17.89, 28.76). Both sets of coordinates give the same nearest 0.25° grid point at every site; a test checks this.
- **Statistic:** the mean of every hourly value in hPa (float64), then the level rule below.

### 9.2 Their level rule, and how it breaks a tie

Read in their `calc_model_seeing_values.py` at commit `1da37124f6dd41b9e4d1b24f4b289c02b4aaa760` (`external/haslebacher`, the ERA5 seeing loop; read, not run, and not copied):

1. It opens the site's ERA5 `surface_pressure` NetCDF files, all of them. Their download scripts fetch these over a box round the site, 1979–2020 at four sites and 1984–2020 at Mauna Kea (§9.3); the three Chilean sites read the Paranal box, and their Chile download script has no surface-pressure request at all, so the span of those files is unknown.
2. It selects the nearest grid point to the site table's coordinates and takes the mean over all times, divided by 100 (Pa → hPa).
3. It takes their 28-level list (`[50, 100, …, 975, 1000]`, no 70 hPa), reverses it so it runs from 1000 hPa up, and picks `min(list, key=|level − mean|)`.
4. The seeing integral then runs from that level up to 50 hPa.

**Ties:** Python's `min` returns the first of equally close items, and the list runs from 1000 hPa upwards. So an exact tie goes to **the higher pressure, the lower level**: a mean of 987.5 hPa picks 1000, not 975. `pick_level` does the same; five exact ties are known-answer tests, and a property test checks that a higher mean never picks a higher level. No site is anywhere near a tie (§9.3), so the tie rule doesn't decide any result here.

The paper doesn't describe this rule: its Table 4 lists the levels, and its note "(a) Median of individual model surface pressure values" covers only the PRIMAVERA column.

### 9.3 The variant grid against target and tolerance

| Variant | Status | Mean over | Target |
|---|---|---|---|
| `table4_level` | **gating** | every hour, 1979–2020 | Table 4's level |
| `table4_level_code_period` | informational | their seeing comparison period (`time_slice_var_seeing`); Sutherland has none | Table 4's level |
| `site_table_level` | informational | every hour, 1979–2020 | their code's site table (`ls_pr_level_seeing`), only where it differs from Table 4: La Palma, 975 hPa |

Tolerance `{"abs": 0, "on": ["level_hpa"]}`: the level, exactly (D19). `table4_level` is gating because the ticket gates one main run per site.

**Added after the fact** (outside the committed grid, informational, D101 item 6): `table4_level_their_sp_download_period`, the mean over the years their download script fetched surface pressure for, where that isn't 1979–2020. Reading their download scripts while writing §9.4, I found that Mauna Kea's (`Full_Download_script_MaunaKea.py`) fetches surface pressure for 1984–1995, 1996–2007 and 2008–2020 only, while those for La Palma, Siding Spring, Sutherland and San Pedro Mártir fetch 1979–2020. The Chile script has no surface-pressure request, so the Chilean files' span is unknown. Mauna Kea is the closest call, so this variant tests it. The helper their script calls isn't in their repository, so whole calendar years 1984–2020 are assumed.

| Site | Variant | Hours | Mean sp (hPa) | Picked (distance) | Runner-up (distance) | Margin (hPa) | Target | Match |
|---|---|---|---|---|---|---|---|---|
| Mauna Kea | **table4_level** | 368,184 | 787.74 | 800 (12.26) | 775 (12.74) | 0.48 | 800 | **yes** |
| Mauna Kea | code period 2010–2019 | 87,648 | 787.90 | 800 (12.10) | 775 (12.90) | 0.80 | 800 | yes |
| Mauna Kea | their download years 1984–2020, *added after the fact* | 324,360 | 787.79 | 800 (12.21) | 775 (12.79) | 0.58 | 800 | yes |
| Paranal | **table4_level** | 368,184 | 897.58 | 900 (2.42) | 875 (22.58) | 20.16 | 900 | **yes** |
| Paranal | code period 2000–2016 | 149,040 | 897.56 | 900 (2.44) | 875 (22.56) | 20.13 | 900 | yes |
| La Silla | **table4_level** | 368,184 | 835.95 | 825 (10.95) | 850 (14.05) | 3.10 | 825 | **yes** |
| La Silla | code period 2000–2019 | 175,320 | 835.96 | 825 (10.96) | 850 (14.04) | 3.08 | 825 | yes |
| Cerro Tololo | **table4_level** | 368,184 | 823.70 | 825 (1.30) | 800 (23.70) | 22.41 | 825 | **yes** |
| Cerro Tololo | code period 2004–2019 | 140,256 | 823.76 | 825 (1.24) | 800 (23.76) | 22.52 | 825 | yes |
| La Palma | **table4_level** | 368,184 | 999.16 | 1000 (0.84) | 975 (24.16) | 23.32 | 1000 | **yes** |
| La Palma | code period 2008–2019 | 105,192 | 999.19 | 1000 (0.81) | 975 (24.19) | 23.39 | 1000 | yes |
| La Palma | site table | 368,184 | 999.16 | 1000 (0.84) | 975 (24.16) | 23.32 | 975 | no |
| Siding Spring | **table4_level** | 368,184 | 959.49 | 950 (9.49) | 975 (15.51) | 6.02 | 950 | **yes** |
| Siding Spring | code period 1993–2019 | 236,664 | 959.76 | 950 (9.76) | 975 (15.24) | 5.48 | 950 | yes |
| Sutherland | **table4_level** | 368,184 | 854.86 | 850 (4.86) | 875 (20.14) | 15.28 | 850 | **yes** |
| San Pedro Mártir | **table4_level** | 368,184 | 847.22 | 850 (2.78) | 825 (22.22) | 19.44 | 850 | **yes** |
| San Pedro Mártir | code period 2005–2008 | 35,064 | 847.29 | 850 (2.71) | 825 (22.29) | 19.58 | 850 | yes |

The margin is how much closer the picked level is than the runner-up; a margin of 0 would be an exact tie.

- **Gating: 8 of 8 sites match Table 4.**
- **Comparison periods (informational): 7 of 7 match.** The means move by at most 0.27 hPa from the 42-year means (Siding Spring), so the period doesn't matter at any site.
- **La Palma:** the data support **1000 hPa** (the paper). 975 hPa is 24.16 hPa away, while 1000 is 0.84 hPa away. 975 would need a mean below 987.5 hPa; the 42-year mean is 999.16 and no single hour falls below 966.8. Their seeing loop computes the level from the data rather than reading it from the site table, so on our data that loop picks the paper's 1000 hPa. *Corrected in part (c), §10.4:* the site table's 975 is not just a stale entry. Their evaluation and trend scripts open La Palma's ERA5 seeing file by the site table's level (`…_975hPa.nc`), and their published La Palma outputs are labelled 975 hPa. So their published La Palma seeing-model numbers appear to come from a 975 hPa integration, although Table 4 says 1000. How that 975 hPa file was made can't be told from the repository. The result here doesn't change, because its target is the paper's Table 4.

![Mean surface pressure and Table 4's level](figures/haslebacher2022_levels.png)

### 9.4 Differences and their causes

None at the level. The closest call is **Mauna Kea**, with a margin of 0.48 hPa: the mean would have to move 0.24 hPa (0.03 %) towards 775 hPa to flip the level. What could move their mean relative to ours:

- **Arithmetic:** their xarray mean may have run in float32. Ours recomputed in float32 equals the float64 mean to better than 0.001 hPa at every site (`mean_sp_hpa_float32` in the golden file), and picks the same level.
- **Their files vs ours:** they used gridded ERA5 NetCDF from the old CDS (2020–21), probably packed as 16-bit integers (the old CDS's usual NetCDF conversion; not checked on their files); we use the time-series product (converted from GRIB in 2024). Packing rounds each value by at most half a step, about 0.25 Pa for a box spanning 330 hPa, so it moves a mean by under 0.003 hPa. D29 found the time-series product equal to our gridded data at Paranal to 0.06 Pa. I haven't checked whether ERA5's 1979–2020 surface pressure changed between their download and ours.
- **Period:** a different span moves the mean by about as much as the comparison periods move it here: up to 0.27 hPa (Siding Spring). That is the same size as Mauna Kea's 0.24 hPa, so it is the one difference that could in principle flip a level. Mauna Kea's own download script fetched 1984–2020, not 1979–2020; over those years the mean is 787.79 hPa, 0.05 hPa further from the midpoint, and still picks 800 (the variant added after the fact). Its 2010–2019 comparison period moves it +0.16 hPa, also away. The Chilean sites' span is unknown, but their margins are at least 3.1 hPa (La Silla), ten times the largest period effect seen.

The arithmetic and packing differences are about a hundred times smaller than Mauna Kea's 0.24 hPa; a different period is the only one of the same size, and the periods their code and scripts name all give Table 4's level.

### 9.5 What the paper doesn't state, and how we read it

- **How the ERA5 seeing level was chosen:** not stated for ERA5. We follow their code (§9.2).
- **Which grid point and period:** not stated. Their code takes the nearest grid point; their download scripts fetch 1979–2020 (the period we use) at four sites, 1984–2020 at Mauna Kea (tested after the fact, same level), and the Chile script has no surface-pressure request, so the Chilean span is unknown.
- **La Palma:** the paper (1000 hPa) and their site table (975 hPa) disagree. The paper is the target, as the ticket says, and the data agree with it. Their published La Palma outputs, though, were made at 975 hPa (§10.4).

### 9.6 What is uncertain

- **Their surface-pressure files** aren't published, so the means are ours, not theirs. The level depends only on which side of a midpoint the mean falls, and every site is at least 0.24 hPa from one (§9.4).
- **The rule was read, not run.** It is a few lines inside a script, not a function, so it can't be imported without running their whole loop (which needs their files). The tests pin the rule on known answers instead.
- **The grid point is itself a near-tie at two sites.** Sutherland's latitude (−32.376 in their site table) is 0.124° from −32.50 and 0.126° from −32.25; Paranal's (−24.63) is 0.12° from −24.75 and 0.13° from −24.50. Both are clear of a tie in exact arithmetic, and their code and ours pick the same points, but Sutherland is only 0.001° from the midpoint (Paranal 0.005°), so a coordinate rounding error of that size in their NetCDF files could have made them read the neighbouring point. That can't be checked without fetching it, which isn't needed: the level matches as it is.
- **The time-series product** is described by the CDS as experimental (D62); a later re-fetch could differ. The stores record which file was used (D134).

### 9.7 Counts

Per site, 368,184 hours read, 0 missing, 0 duplicate (the reader refuses either), 0 non-finite (refused if any). Part (b) reads no pressure levels, so there are no masked levels, unstable slabs or invalid slabs to count.

### 9.8 Files

- `src/astroseeing/repro/haslebacher.py`, section "(b)": `pick_level`, `LevelSite`, `LEVEL_SITES`, `LEVEL_VARIANT_GRID`, `level_results`. `paper_results()` returns (a) and (b) together.
- `notebooks/haslebacher2022.py`: its last section prints the table above and draws the figure (the whole notebook ~2.5 min on the CT).
- `tests/golden/haslebacher2022.json`: 17 results for part (b) (8 gating, 9 informational, one of them added after the fact), 157 in all at that point; the 140 of part (a) were unchanged. §11 adds 96 results for part (a) (La Silla 48, Cerro Tololo 48), 253 in all; the 157 before them are unchanged (checked result by result against the previous file).
- `tests/test_repro_haslebacher_levels.py`: known-answer, tie and property tests for the level pick; synthetic point-store tests for the results (three variants and when each appears; a missing hour and a non-finite value refused); the committed grid against `configs/sites.yaml`, the PDF's Table 4 and their site table's grid point; and a `data` golden test for (b) alone. The full golden file is checked by the golden test in `tests/test_repro_haslebacher.py`.

## 10. Part (c): what we reproduced, what we can't, and why

Roadmap item K9g, ticket #115; decisions D27, D28 (c), D57 items 4 and 9, D61, D103. No new computation and no golden file: this section is checked against their paper and their code, and against the stores we already hold.

**Outcome: passed.** Every item that D28 and D57 name has an outcome below, with the reason where it isn't "reproduced". Two findings correct earlier notes, and neither changes a recorded number:

- **La Palma:** their published ERA5 seeing-model results for La Palma appear to have been computed from **975 hPa**, not the 1000 hPa in their Table 4 (§10.4).
- **La Silla and Cerro Tololo:** their grid points are in our Chile stores, so "no data" was too strong for those two. Riley then asked for the run, and it passed (§11).

### 10.1 Sources, and how each claim was checked

| Source | What was read | Checked |
|---|---|---|
| Paper: Haslebacher, Demory, Demory, Sarazin & Vidale, "Impact of climate change on site characteristics of eight major astronomical observatories using high-resolution global climate projections until 2050", *A&A* 665, A149 (2022) | `papers/haslebacher2022.pdf`: the arXiv version, dated 10 August 2022, 53 pages. Read: §2.5, §4.1, §4.1.4, §4.2, §5.1, §5.2.3, §5.3, §6.1.6, §7.6; Tables 1, 2, 4, 5, A.6, A.7, A.8, A.13 and A.14 | Text extracted with `pypdf` on the CT on 2026-12-11; every number quoted below was found in that text. |
| Their code | `external/haslebacher`, branch `code`, commit `1da37124f6dd41b9e4d1b24f4b289c02b4aaa760` (2022-08-11). Read: `calc_model_seeing_values.py`; `climxa.py` (`read_ERA5_seeing_data`, `Cn2_func`, `epsilon`, `ERA5_seeing_calc`, `ERA5_seeing_wind`, the seeing-file loader, `ds_monthly_ERA5_to_csv`); `sites_lon_lat_dataframe.py`; `xarray_all_sites_DSCT_Seeing.py`; `R_Bayesian_Trends_ERA5.R`; `ERA5_download_scripts/` | Clean checkout (no tracked file modified). On 2026-12-11, `git ls-remote` showed the remote `code` branch still at this commit. |
| Their data branch | `origin/data`, commit `5b7af25d902a3ebc9bb516a86c3d37c4f9b23b0d` (2022-08-11) | Listed with `git ls-tree`: 611 files. |
| Links | https://arxiv.org/abs/2208.04918 · https://github.com/CarolineHaslebacher/Astroclimate-future-project · https://doi.org/10.1051/0004-6361/202142493 | Loaded on 2026-12-11. arXiv shows the title, the journal reference "A&A 665, A149 (2022)" and the journal DOI. GitHub shows the repository, its GPL-3.0 licence, and a README naming the `code` and `data` branches. The DOI resolves (HTTP 302) to aanda.org, whose article page refuses automated requests (HTTP 403), so the journal's own page was not read; the arXiv page gives the same reference. |

### 10.2 Each item and its outcome

| Item (decision) | Outcome | Where |
|---|---|---|
| (a) Their code vs ours on the same ERA5, Paranal, Apr 2016 – Jan 2018 (D28 (a), D57 item 9) | **Reproduced:** 22 of 22 months within 0.1 %; every month −9.39 × 10⁻⁷ | §1–§7 |
| (a) at Mauna Kea and San Pedro Mártir, 2006–2007 (D57 item 9) | **Reproduced:** 48 of 48 months within 0.1 %; every month −9.39 × 10⁻⁷ | §8 |
| D57 item 1's check: underground by height vs by surface pressure (Paranal) | **Done:** the two tests agree in 16,004 of 16,104 hours; the other 100 are within about 1 m of the ground | §4 |
| (b) Table 4's start levels from 1979–2020 surface pressure (D28 (b), D57 item 4) | **Reproduced:** 8 of 8 sites, La Palma 1000 hPa | §9 |
| La Palma, 975 (their site table) vs 1000 hPa (Table 4) | **Data support 1000; their published results appear to use 975** | §9.3, §10.4 |
| (a) at La Silla and Cerro Tololo, 2006–2007, on the Chile stores | **Reproduced** (run after the account, at Riley's request): 48 of 48 months within 0.1 %; every month −9.39 × 10⁻⁷ | §11 |
| (a) at La Palma, Siding Spring and Sutherland | **Not run, no data:** we hold no pressure-level store that contains these grid points | §10.3 |
| Skill scores (Tables A.6–A.7) and per-site calibration | **Not reproducible:** their in-situ seeing series aren't published | §10.4 |
| ERA5 seeing trends (Tables A.13–A.14) | **Not reproducible with what we hold:** they need 1979–2019 profiles we don't have (a download not requested, D27), and at 7 of 8 sites the unpublished calibration factor | §10.4 |
| 200-hPa-wind-speed seeing (their eq. 12) | **Not run:** outside D28's scope; every published number for it is calibrated the same way | §10.4 |
| Comparison periods in their code vs Table 2 | **Recorded:** three of seven sites differ | §10.4 |

### 10.3 What was reproduced

- **Their seeing function** (`climxa.ERA5_seeing_calc`, run unmodified) and ours agree at five sites, over 118 gating months and 54,064 hours (with §11). The only difference is the radian-to-arcsecond constant: 206265 in their code, 206264.806 in ours, a ratio of 9.39 × 10⁻⁷. The things this covers: the Osborn & Sarazin Cₙ² as their code writes it (paper eq. 13, with L from eq. 14 and θ from eq. 16 with P₀ = 1000 hPa and R/c_p = 0.286); T, P and θ taken at each slab's lower level; Δz = |z₀ − z₁|/g; |Δθ| in N²; J summed from the start level to 50 hPa over their 28 levels; and ε = 0.976 λ/r₀ at 500 nm (paper eqs. 5–6; `epsilon` in `climxa.py`).
- **Their start-level rule** (`calc_model_seeing_values.py`: the time-mean surface pressure at the nearest grid point, then the closest of their 28 levels) gives Table 4's level at all eight sites from 42 years of ERA5 surface pressure.
- **Sites** (grid points written as latitude, longitude): (a) ran where we hold pressure-level stores containing the site's grid point: Paranal (`era5/pl/paranal`), Mauna Kea (`era5/pl/tmt_mauna_kea`) and San Pedro Mártir (`era5/pl/tmt_spm`).
  - Our Chile stores (`era5/pl/chile`, 2006–2007 and 2021–2025, UTC hours 23–11, 29 levels) also contain the nearest grid points of La Silla (−29.25, −70.75) and Cerro Tololo (−30.25, −70.75); checked on 2026-12-11 against the 2006-01 store's cell list. D57 item 9 calls these sites "not run, no data", which isn't right for these two: the 2006–2007 stores even fall inside their comparison periods (La Silla 2000–2019, Cerro Tololo 2004–2019), although only in the night window. When the account was written they hadn't been run, because D57 item 9 limits (a) to Paranal and the TMT sites. Riley then asked for the run, since it needs no download, and it passed (§11). As expected, it shows nothing new about the code: every site runs the same function, and the 825 hPa start takes the same code path as 800, 850 and 900 hPa.
  - La Palma (28.75, −18.00), Siding Spring (−31.25, 149.00) and Sutherland (−32.50, 20.75) lie in no pressure-level store we hold.

### 10.4 What can't be reproduced, and why

**Skill scores and per-site calibration.** Their skill score (eq. 17, from Taylor 2001) compares monthly means of ERA5 seeing with monthly means of in-situ seeing. It uses the correlation and the model's standard deviation normalised by the in-situ one, so it needs the in-situ series.

- **The series aren't published.** The `data` branch holds 152 skill-score CSVs, 282 posterior-sample files from their trend fits, and 177 PRIMAVERA tracking-ID files: no in-situ series and no ERA5 time series.
- **Where their data came from.** Table 2 says the data without a web page "via private communication with the indicated observatory". That covers the seeing at Paranal, La Silla and Cerro Tololo. Table 2 names a public source for the seeing at Mauna Kea (MKWC), La Palma (ING RoboDIMM), Siding Spring (Brookfield et al. 2020) and San Pedro Mártir (TMT site testing). Even there, their processed series (hourly means, the 0–10″ filter of §4.1, the periods) aren't published.
- **How their code calibrates.** `ERA5_seeing_calc` multiplies seeing by `mean_insitu / mean(ε(J))`.
  - The ERA5 mean runs over every hour in the files loaded, all 24 hours a day. Their download scripts fetch the seeing profiles (u, v, t, z) for 1979–2020 at the five sites outside Chile (surface pressure differs at Mauna Kea, §9.3). The Chile script, as committed, holds year ranges that were edited between runs (1979–1997 in its seeing cell, whose comment says 2000–2017), so the Chilean span can't be read from it.
  - `mean_insitu` is the mean of the site's whole in-situ file, not of the comparison period. Exceptions: Siding Spring uses the mean of yearly values, and Sutherland a fixed 1.32″ (paper §5.2.3, citing Catala et al. 2013; `calc_model_seeing_values.py`).
  - The paper describes this as a calibration of k. Scaling seeing by c is the same as k = c^(5/3), because ε ∝ k^(3/5).
- **What the calibration changes.** Because the model's standard deviation scales with c, the skill score depends on the calibration as well as on the in-situ data. Only Sutherland's calibration target is published, and Sutherland has no in-situ seeing and so no skill score. Siding Spring has none either: its in-situ seeing is yearly, and Tables A.6 and A.7 print "..." for both sites.

**The ERA5 trends of Tables A.13 (seeing model) and A.14 (200-hPa-wind-speed seeing).**

- **How they're made.** They are Bayesian fits (`R_Bayesian_Trends_ERA5.R`: `map2stan`, μ = a + b·month + Amp·sin(2π/12·(month + x))) to monthly means of the *calibrated* hourly ERA5 seeing. Table A.8's caption gives the ERA5 trend period as 1979–2019. A calibrated trend is c times the uncalibrated one, so it is reproducible only up to c. Sutherland's c follows from the published 1.32″. Siding Spring's might follow from Brookfield et al. 2020, if that paper prints the yearly values their code averages; not checked. At the other six sites c is unknown.
- **The data we'd need.** We hold no 1979–2019 profiles at any of the eight sites, only the short boxes above. D27 estimated the download at roughly 35–50 GB and days to weeks of CDS time. It hasn't been requested, and would be Riley's call.
- **Precision.** The published values (−0.00 to +0.02″ per decade for the seeing model, −0.01 to +0.03″ for the 200-hPa-wind-speed seeing) are printed to 0.01″ per decade, with uncertainties of 0.00–0.02. So even with the data, a check would be coarse.
- **A note for anyone who attempts it.** The posterior samples on the `data` branch include the intercept a. a is the calibrated level at the start of the series, so the ratio of their a to ours would estimate c at each site. Not attempted: it needs the same download.

**Their 200-hPa-wind-speed seeing.** Their code puts u₂₀₀² + v₂₀₀² in place of J in the same `epsilon` function, then calibrates it the same way (`ERA5_seeing_wind`; the constant A of eq. 12 is absorbed into c). Not run: D28's scope is the seeing model. Uncalibrated, it is one line applied to the 200 hPa wind our stores already hold, so a code-vs-code check would test very little. Every number they publish for it (Table A.6 skill scores, Table A.14 trends) is calibrated, so it has the limits above.

**La Palma's level in their published results.**

- **Where the seeing loop writes.** The loop in `calc_model_seeing_values.py` picks the level from surface pressure and writes `ds_ERA5_seeing_hourly_nearest_<level>hPa.nc`. On our data that level is 1000 hPa (§9).
- **What their later scripts read.** Their evaluation (`xarray_all_sites_DSCT_Seeing.py` → the seeing-file loader in `climxa.py`) opens the file named by the site table's `ls_pr_level_seeing`, which is 975 at La Palma. Their trend script lists La Palma's ERA5 seeing-model series as `_975` (`R_Bayesian_Trends_ERA5.R`, `cpressure`). The `data` branch labels La Palma's ERA5 seeing-model skill row "ERA5 975" (skill 0.0172, shown as "Poor (0.02)", which is Table A.7's 0.02) and holds its trend posterior as `La_Palma_975_seeing_osborn_samples_from_posterior.csv`.
- **What follows.** Their published La Palma seeing-model skill score and ERA5 trend appear to come from a 975 hPa integration, while Table 4 prints 1000 hPa. The repository doesn't show how the 975 hPa file was produced: an earlier run, another grid point or other surface-pressure data are all guesses.
- **What it changes here.** Part (b)'s target stays the paper's Table 4, and its result is unchanged. Anyone comparing with their La Palma seeing numbers should integrate from 975 hPa.

**Comparison periods: their code vs their Table 2** (`time_slice_var_seeing` in `sites_lon_lat_dataframe.py`; Table 2's seeing rows):

| Site | Code | Table 2 | Same? |
|---|---|---|---|
| Mauna Kea | 2010–2019 | 2010–2019 | yes |
| Paranal | 2000–2016 | 2000–2019 | **no** |
| La Silla | 2000–2019 | 2000–2019 | yes |
| Cerro Tololo | 2004–2019 | 2004–2019 | yes |
| La Palma | 2008–2019 | 2004–2019 | **no** |
| Siding Spring | 1993–2019 (yearly values) | 1993–2019 (by semester) | years yes; the code reads yearly values |
| Sutherland | none (`0`) | no seeing row | — |
| San Pedro Mártir | 2005–2008, reading a file named `…_2005to2007.csv` | 10/2004 – 08/2008 | **no** |

None of this affects (a) or (b): (a) compares the two codes on the same input over our own periods, and (b) uses 1979–2020 and, informationally, these code periods (§9.3).

### 10.5 What the agreement means for our product

- **What it shows.** Our physics module, given their settings (`HASLEBACHER2022_MODEL`, `HASLEBACHER2022` convention), computes exactly what their code computes, to rounding, on identical columns. So our implementation of the Osborn & Sarazin Cₙ² path and the seeing conversion has no bug that their code lacks.
- **What it doesn't show.** It says nothing about how well ERA5 seeing matches measured seeing. Their own comparison found it poor: a mean skill of 0.28 for the seeing model and 0.20 for the 200-hPa-wind-speed seeing (§6.1.6, Tables A.6–A.7). Measuring that for our product is calibration's job, against ESO and TMT measurements on held-out data (D58).
- **Two of their choices our product doesn't share:**
  - Their start levels are often below the model ground: 89.9 % of hours at Paranal, 100 % at Mauna Kea, 87.9 % at San Pedro Mártir (§4, §8.3). Our product masks such levels (D57 item 1), which lowers the monthly means by 1–7 % at these sites.
  - Their calibration scales seeing per site from in-situ means over all hours. Ours fits one global factor in J on held-out-checked data (D58).

### 10.6 What is uncertain

- **Their real data may differ from ours.** Their ERA5 NetCDF files came from the old CDS in 2020–21. We can't check whether they differ from today's ERA5; the code-vs-code check is immune to that, and the start levels have margins of at least 0.48 hPa (§9.4).
- **The PDF is the arXiv version** (10 August 2022). The journal's own page couldn't be read here, so differences from the typeset *A&A* article aren't checked. The arXiv page gives the same journal reference.
- **The La Palma finding rests on file names and labels** in their code and `data` branch, not on their files, which aren't published. It's consistent across four places (site table, evaluation loader, trend script, data-branch outputs).
- **La Silla and Cerro Tololo** were run afterwards on the Chile stores (§11).

## 11. La Silla and Cerro Tololo (part (a), run after the account; D103a)

**Outcome: passed.** All 48 months (24 per site, January 2006 to December 2007) are within 0.1 %. Every monthly mean differs by −9.39 × 10⁻⁷, and so does the largest hourly difference in every month: the radian-to-arcsecond ratio of §3, nothing else. Over the 18,980 hours, 0 were dropped as non-finite. Riley asked for this run after the account (§10.3) found the two sites' grid points in our Chile stores: "if its quick to run and costs nothing, you might as well do it" (2026-12-11).

### 11.1 Settings, and the commit that fixed them

- **Grid fixed in commit `5eb8d3d`** on branch `k9g2-haslebacher-chile`, pushed before the first real-data run. It adds `LA_SILLA` and `CERRO_TOLOLO` to `SITES` in `src/astroseeing/repro/haslebacher.py`, plus a label for an hour window across midnight (`_statistic_label`, with a test). The variant grid (§2), the site reader, the physics and the constants are unchanged.
- **Their code:** as §1, commit `1da37124f6dd41b9e4d1b24f4b289c02b4aaa760`, unmodified.
- **Sites:** Table 1 coordinates (`configs/sites.yaml`, `haslebacher2022`): La Silla −29.25, −70.73; Cerro Tololo −30.17, −70.80. Their site table has the same values. The nearest grid points (latitude, longitude) are (−29.25, −70.75) and (−30.25, −70.75), the `era5_point`s in `configs/sites.yaml`; a unit test checks this.
- **Start level (Table 4):** 825 hPa at both: 21 of their levels, 20 slabs, up to 50 hPa, no 70 hPa.
- **Input:** the Chile box, `era5/pl/chile/2006-01.zarr` … `2007-12.zarr` (one store per month, the `cells` layout), and the static store `era5/static/chile/2023-01-01.zarr`. These are the same 24 months as the TMT sites. Each month's ids and `content_sha256` are in the golden file; the list is below.
- **Hours:** the Chile box's Night window (D58), UTC 23–11. Each monthly store holds hours 00–11 and 23 of every calendar day, 13 hours a day, so a month's mean covers the 00–11 hours of its first morning and the 23:00 hour of its last evening. The reader refuses a missing or duplicate hour; none was found. Both codes see the same hours.
- **Physics, k, statistic:** as §1.

### 11.2 The variant grid against target and tolerance

The grid is §2's: `code_vs_code` gating and `ours_masked` informational, both judged against their code's monthly mean on the same input, with tolerance `{"rel": 0.001, "on": ["mean_seeing"]}`.

**La Silla** (UTC hours 23–11):

| Month | Hours | Theirs | Ours (gating) | Rel. diff | Start level underground (h) | Ours, masked | Rel. diff, masked |
|---|---|---|---|---|---|---|---|
| 2006-01 | 403 | 0.122219 | 0.122219 | −9.39e-07 | 0 | 0.122219 | −9.39e-07 |
| 2006-02 | 364 | 0.135220 | 0.135220 | −9.39e-07 | 0 | 0.135220 | −9.39e-07 |
| 2006-03 | 403 | 0.145938 | 0.145938 | −9.39e-07 | 0 | 0.145938 | −9.39e-07 |
| 2006-04 | 390 | 0.145958 | 0.145958 | −9.39e-07 | 0 | 0.145958 | −9.39e-07 |
| 2006-05 | 403 | 0.145660 | 0.145660 | −9.39e-07 | 0 | 0.145660 | −9.39e-07 |
| 2006-06 | 390 | 0.178405 | 0.178405 | −9.39e-07 | 0 | 0.178405 | −9.39e-07 |
| 2006-07 | 403 | 0.193135 | 0.193135 | −9.39e-07 | 0 | 0.193135 | −9.39e-07 |
| 2006-08 | 403 | 0.192219 | 0.192218 | −9.39e-07 | 0 | 0.192218 | −9.39e-07 |
| 2006-09 | 390 | 0.184194 | 0.184194 | −9.39e-07 | 0 | 0.184194 | −9.39e-07 |
| 2006-10 | 403 | 0.187348 | 0.187348 | −9.39e-07 | 0 | 0.187348 | −9.39e-07 |
| 2006-11 | 390 | 0.176368 | 0.176368 | −9.39e-07 | 0 | 0.176368 | −9.39e-07 |
| 2006-12 | 403 | 0.155492 | 0.155491 | −9.39e-07 | 0 | 0.155491 | −9.39e-07 |
| 2007-01 | 403 | 0.147987 | 0.147986 | −9.39e-07 | 0 | 0.147986 | −9.39e-07 |
| 2007-02 | 364 | 0.162980 | 0.162980 | −9.39e-07 | 0 | 0.162980 | −9.39e-07 |
| 2007-03 | 403 | 0.162017 | 0.162016 | −9.39e-07 | 0 | 0.162016 | −9.39e-07 |
| 2007-04 | 390 | 0.166482 | 0.166482 | −9.39e-07 | 0 | 0.166482 | −9.39e-07 |
| 2007-05 | 403 | 0.195209 | 0.195209 | −9.39e-07 | 0 | 0.195209 | −9.39e-07 |
| 2007-06 | 390 | 0.225416 | 0.225416 | −9.39e-07 | 0 | 0.225416 | −9.39e-07 |
| 2007-07 | 403 | 0.189417 | 0.189417 | −9.39e-07 | 0 | 0.189417 | −9.39e-07 |
| 2007-08 | 403 | 0.216042 | 0.216042 | −9.39e-07 | 0 | 0.216042 | −9.39e-07 |
| 2007-09 | 390 | 0.194659 | 0.194659 | −9.39e-07 | 0 | 0.194659 | −9.39e-07 |
| 2007-10 | 403 | 0.178210 | 0.178210 | −9.39e-07 | 0 | 0.178210 | −9.39e-07 |
| 2007-11 | 390 | 0.165273 | 0.165273 | −9.39e-07 | 0 | 0.165273 | −9.39e-07 |
| 2007-12 | 403 | 0.164028 | 0.164028 | −9.39e-07 | 0 | 0.164028 | −9.39e-07 |

**Cerro Tololo** (UTC hours 23–11):

| Month | Hours | Theirs | Ours (gating) | Rel. diff | Start level underground (h) | Ours, masked | Rel. diff, masked |
|---|---|---|---|---|---|---|---|
| 2006-01 | 403 | 0.118163 | 0.118163 | −9.39e-07 | 403 | 0.116702 | −1.24 % |
| 2006-02 | 364 | 0.133622 | 0.133621 | −9.39e-07 | 364 | 0.132428 | −0.89 % |
| 2006-03 | 403 | 0.149332 | 0.149331 | −9.39e-07 | 403 | 0.148292 | −0.70 % |
| 2006-04 | 390 | 0.141626 | 0.141626 | −9.39e-07 | 385 | 0.140672 | −0.67 % |
| 2006-05 | 403 | 0.145642 | 0.145642 | −9.39e-07 | 403 | 0.144785 | −0.59 % |
| 2006-06 | 390 | 0.182056 | 0.182056 | −9.39e-07 | 380 | 0.180932 | −0.62 % |
| 2006-07 | 403 | 0.199837 | 0.199837 | −9.39e-07 | 390 | 0.198575 | −0.63 % |
| 2006-08 | 403 | 0.199771 | 0.199770 | −9.39e-07 | 400 | 0.198636 | −0.57 % |
| 2006-09 | 390 | 0.190736 | 0.190736 | −9.39e-07 | 383 | 0.189762 | −0.51 % |
| 2006-10 | 403 | 0.195082 | 0.195082 | −9.39e-07 | 403 | 0.193947 | −0.58 % |
| 2006-11 | 390 | 0.177879 | 0.177879 | −9.39e-07 | 390 | 0.176944 | −0.53 % |
| 2006-12 | 403 | 0.155175 | 0.155175 | −9.39e-07 | 403 | 0.153800 | −0.89 % |
| 2007-01 | 403 | 0.144202 | 0.144201 | −9.39e-07 | 403 | 0.142893 | −0.91 % |
| 2007-02 | 364 | 0.165011 | 0.165010 | −9.39e-07 | 364 | 0.163635 | −0.83 % |
| 2007-03 | 403 | 0.162981 | 0.162981 | −9.39e-07 | 403 | 0.161918 | −0.65 % |
| 2007-04 | 390 | 0.169143 | 0.169143 | −9.39e-07 | 387 | 0.167900 | −0.73 % |
| 2007-05 | 403 | 0.189508 | 0.189508 | −9.39e-07 | 403 | 0.188498 | −0.53 % |
| 2007-06 | 390 | 0.219653 | 0.219652 | −9.39e-07 | 382 | 0.218552 | −0.50 % |
| 2007-07 | 403 | 0.192708 | 0.192708 | −9.39e-07 | 361 | 0.191962 | −0.39 % |
| 2007-08 | 403 | 0.217568 | 0.217568 | −9.39e-07 | 381 | 0.216273 | −0.60 % |
| 2007-09 | 390 | 0.196873 | 0.196873 | −9.39e-07 | 390 | 0.195453 | −0.72 % |
| 2007-10 | 403 | 0.183472 | 0.183472 | −9.39e-07 | 400 | 0.182289 | −0.65 % |
| 2007-11 | 390 | 0.163759 | 0.163758 | −9.39e-07 | 390 | 0.162650 | −0.68 % |
| 2007-12 | 403 | 0.158744 | 0.158744 | −9.39e-07 | 399 | 0.157520 | −0.77 % |

- **Gating: 24 of 24 months within 0.1 % at each site** (48 of 48).
- **Masked (informational):**
  - **La Silla:** equal to the gating run in every month. 825 hPa is never below the cell's model ground there (1661.9 m), so the mask removes nothing. The masked variant therefore also meets the 0.1 % target (24 of 24). That says only that nothing was masked.
  - **Cerro Tololo:** 0.39–1.24 % lower each month. 825 hPa is below the cell's model ground (1782.0 m) in 9,370 of 9,490 hours (98.7 %).

![La Silla: monthly means and relative differences](figures/haslebacher2022_monthly_la_silla.png)

![Cerro Tololo: monthly means and relative differences](figures/haslebacher2022_monthly_cerro_tololo.png)

### 11.3 Counts

From the golden file. The model-ground heights are the static store's z/g₀ at each grid point.

| Count | La Silla, gating | La Silla, masked | Cerro Tololo, gating | Cerro Tololo, masked |
|---|---|---|---|---|
| Hours used | 9,490 | 9,490 | 9,490 | 9,490 |
| Non-finite hours dropped | 0 | 0 | 0 | 0 |
| Hours with the start level at or below the cell's model ground | 0 | 0 | 9,370 (98.7 %) | 9,370 |
| Masked level values | 0 | 0 | 0 | 9,370 |
| Invalid slabs | 0 | 0 | 0 | 9,370 |
| Unstable slabs (Δθ ≤ 0; both codes use \|Δθ\|) | 1,050 | 1,050 | 112 | 112 |
| Non-finite level values (`level_nonfinite`) | 0 | 0 | 0 | 0 |

- **La Silla's grid point and Cerro Tololo's lie one grid row apart** (0.25° of latitude). Table 4 gives both 825 hPa. La Silla's cell ground (1661.9 m) lies below the 825 hPa surface, Cerro Tololo's (1782.0 m) above it in almost every hour.
- **Unstable slabs** are more common at La Silla (1,050 of 189,800 slab-hours) than at Cerro Tololo (112). Both codes take |Δθ|, so they agree on them.

  <details><summary>Stores read (the same for both sites)</summary>

  | Store | content_sha256 |
  |---|---|
  | `era5/pl/chile/2006-01.zarr` | `f1f64f40f725364f9e34c2771f8921a321bed0b46d66dd3a29c9fe442244a71f` |
  | `era5/static/chile/2023-01-01.zarr` | `0620e539664b32c2510ed23af211cf08c1644e0e266e1c1c7af3403c9fd006c6` |
  | `era5/pl/chile/2006-02.zarr` | `0ef1b8dca8a7b4615d21240eedb1caac5c734dc19e1d1935485a6a75c4da8212` |
  | `era5/pl/chile/2006-03.zarr` | `e88c41027bb2d02717d615f725cecf1804c5dc4a9afc1f37a04900cadae1505d` |
  | `era5/pl/chile/2006-04.zarr` | `90ebcec632b5ce6b0c263c8396e496bc60429581c87cea6940d4444cff8551bc` |
  | `era5/pl/chile/2006-05.zarr` | `d4af3958a479e55ceeb9fbf6bac8012a97a7f3aba69c1a18011b30019284784a` |
  | `era5/pl/chile/2006-06.zarr` | `423b2ad441fee0e3c89f7700a820278b0e2ad8fdba45c48d4bb68269eb37c507` |
  | `era5/pl/chile/2006-07.zarr` | `7dce569eef27b0e0c897ff059afd1d27881c99b3cb0e9843c98656614d32b5fa` |
  | `era5/pl/chile/2006-08.zarr` | `0050c4b91d1d763ea3b1f1c2faf7f273ca6d1e9155e4d332faa0ae31d2d6b235` |
  | `era5/pl/chile/2006-09.zarr` | `1fd2825cc7de0768224177bf83debb7dff64766479156e4d39ad86778e3b31fc` |
  | `era5/pl/chile/2006-10.zarr` | `a770a8f5f936e4c388caca0a1b54bd844c9e478561fd5b8e752532b5aed05868` |
  | `era5/pl/chile/2006-11.zarr` | `498955b0fa68821775dbe449c1f475c80172184c773cfb0fff5eb6e7456edc18` |
  | `era5/pl/chile/2006-12.zarr` | `be0f99291179b00508021ae98fabfbbef21de002ad68ec65ae4e031aadbdb003` |
  | `era5/pl/chile/2007-01.zarr` | `d1e5feb2fa0cfc8cee604a7e94a67ff6cfc7ac7b05ea51939eeb4ea5ebaebd14` |
  | `era5/pl/chile/2007-02.zarr` | `a705a197983ea2ba23cf3d7a4f0090ed24389e97f04670957835fcc0d2918075` |
  | `era5/pl/chile/2007-03.zarr` | `02b69a1e99c371fe7db6bac1bebc453f91eaf9a956f7817ca6f17160257ea010` |
  | `era5/pl/chile/2007-04.zarr` | `466b5e1733781b7a16f01e628b25e0adfb29b2275f2981caad0c4dfbd3cdf1f4` |
  | `era5/pl/chile/2007-05.zarr` | `66de4156d5463322d67bd2acf31137cf1a5988a98a4bbee849f8f252e25a10d5` |
  | `era5/pl/chile/2007-06.zarr` | `a5726a1d35887cd9180e853cb4443be9f7a14b5a6b9e564b60b44c0510182d55` |
  | `era5/pl/chile/2007-07.zarr` | `a67290f646b90fd793acd368167dc87a11b012fdabfddd8bbf28c34a5b8179d7` |
  | `era5/pl/chile/2007-08.zarr` | `0f25747647304bc494526ffed71427fd17b6104c55ef37274e74cbd02685ec24` |
  | `era5/pl/chile/2007-09.zarr` | `ef272a1143cbaa7bb74e715724098808e7bb28682dcc4df2fce2feef54b040e2` |
  | `era5/pl/chile/2007-10.zarr` | `1e17ed366120a7c4d94423af05f96f55dd578cead592d253e4435c99a34d0538` |
  | `era5/pl/chile/2007-11.zarr` | `d5e2c70b5f278ac62ddc99e699b2266817036f71702b0060f2027505432826f6` |
  | `era5/pl/chile/2007-12.zarr` | `f9de92b7611d272d251547c5ab5d504f41c21b008c12b7e52e7c3f4d9112b25b` |

  </details>

### 11.4 What this adds, and what is uncertain

- **What it adds:** two more sites and a fourth start level (825 hPa), all agreeing to rounding. As §10.3 expected, it shows nothing new about the code: the function and the code path are the same at every site.
- **The period** is 2006–2007, inside their comparison periods (La Silla 2000–2019, Cerro Tololo 2004–2019), but only the night window. For a code-vs-code check, all that matters is that both codes get the same hours.
- **The same limits as §6:** the check covers their seeing function, not their NetCDF reader or calibration.
