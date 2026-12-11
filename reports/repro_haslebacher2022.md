# Haslebacher et al. 2022: (a) their code vs ours at Paranal, month by month; (b) Table 4's start levels

Part (a): roadmap item K9a, ticket #109, spec #107. Decisions: D19, D27, D28 (a), D57 item 9, D61, D97. Sections 1–7.

Part (b): roadmap item K9e, ticket #113. Decisions: D19, D28 (b), D57 item 4, D61, D101, D134. Section 8. **Outcome of (b): passed**, 8 of 8 sites.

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

## 8. Part (b): Table 4's start levels from 1979–2020 ERA5 surface pressure

**Outcome: passed.** At all eight sites, the time-mean ERA5 surface pressure for 1979–2020 at the nearest grid point, put through their code's level rule, gives exactly Table 4's level. At La Palma the data support the paper's 1000 hPa, not the 975 hPa in their code's site table.

"Passed" means their published levels follow from ERA5 by the rule in their code. It says nothing about whether those levels are a good choice of ground layer: at Paranal, for example, 900 hPa lies below the model ground 9 hours in 10 (§4).

### 8.1 Settings, and the commit that fixed them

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

### 8.2 Their level rule, and how it breaks a tie

Read in their `calc_model_seeing_values.py` at commit `1da37124f6dd41b9e4d1b24f4b289c02b4aaa760` (`external/haslebacher`, the ERA5 seeing loop; read, not run, and not copied):

1. It opens the site's ERA5 `surface_pressure` NetCDF files, all of them. Their download scripts fetch these over a box round the site, 1979–2020 at four sites and 1984–2020 at Mauna Kea (§8.3); the three Chilean sites read the Paranal box, and their Chile download script has no surface-pressure request at all, so the span of those files is unknown.
2. It selects the nearest grid point to the site table's coordinates and takes the mean over all times, divided by 100 (Pa → hPa).
3. It takes their 28-level list (`[50, 100, …, 975, 1000]`, no 70 hPa), reverses it so it runs from 1000 hPa up, and picks `min(list, key=|level − mean|)`.
4. The seeing integral then runs from that level up to 50 hPa.

**Ties:** Python's `min` returns the first of equally close items, and the list runs from 1000 hPa upwards. So an exact tie goes to **the higher pressure, the lower level**: a mean of 987.5 hPa picks 1000, not 975. `pick_level` does the same; five exact ties are known-answer tests, and a property test checks that a higher mean never picks a higher level. No site is anywhere near a tie (§8.3), so the tie rule doesn't decide any result here.

The paper doesn't describe this rule: its Table 4 lists the levels, and its note "(a) Median of individual model surface pressure values" covers only the PRIMAVERA column.

### 8.3 The variant grid against target and tolerance

| Variant | Status | Mean over | Target |
|---|---|---|---|
| `table4_level` | **gating** | every hour, 1979–2020 | Table 4's level |
| `table4_level_code_period` | informational | their seeing comparison period (`time_slice_var_seeing`); Sutherland has none | Table 4's level |
| `site_table_level` | informational | every hour, 1979–2020 | their code's site table (`ls_pr_level_seeing`), only where it differs from Table 4: La Palma, 975 hPa |

Tolerance `{"abs": 0, "on": ["level_hpa"]}`: the level, exactly (D19). `table4_level` is gating because the ticket gates one main run per site.

**Added after the fact** (outside the committed grid, informational, D101 item 6): `table4_level_their_sp_download_period`, the mean over the years their download script fetched surface pressure for, where that isn't 1979–2020. Reading their download scripts while writing §8.4, I found that Mauna Kea's (`Full_Download_script_MaunaKea.py`) fetches surface pressure for 1984–1995, 1996–2007 and 2008–2020 only, while those for La Palma, Siding Spring, Sutherland and San Pedro Mártir fetch 1979–2020. The Chile script has no surface-pressure request, so the Chilean files' span is unknown. Mauna Kea is the closest call, so this variant tests it. The helper their script calls isn't in their repository, so whole calendar years 1984–2020 are assumed.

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
- **La Palma:** the data support **1000 hPa** (the paper). 975 hPa is 24.16 hPa away, while 1000 is 0.84 hPa away. 975 would need a mean below 987.5 hPa; the 42-year mean is 999.16 and no single hour falls below 966.8. Their seeing loop computes the level from the data rather than reading it from the site table, so the paper's 1000 hPa is what their code would have used, and the site table's 975 looks like a stale entry. We can't tell where it came from (an earlier grid point or rule are guesses), and the result doesn't depend on it.

![Mean surface pressure and Table 4's level](figures/haslebacher2022_levels.png)

### 8.4 Differences and their causes

None at the level. The closest call is **Mauna Kea**, with a margin of 0.48 hPa: the mean would have to move 0.24 hPa (0.03 %) towards 775 hPa to flip the level. What could move their mean relative to ours:

- **Arithmetic:** their xarray mean may have run in float32. Ours recomputed in float32 equals the float64 mean to better than 0.001 hPa at every site (`mean_sp_hpa_float32` in the golden file), and picks the same level.
- **Their files vs ours:** they used gridded ERA5 NetCDF from the old CDS (2020–21), probably packed as 16-bit integers (the old CDS's usual NetCDF conversion; not checked on their files); we use the time-series product (converted from GRIB in 2024). Packing rounds each value by at most half a step, about 0.25 Pa for a box spanning 330 hPa, so it moves a mean by under 0.003 hPa. D29 found the time-series product equal to our gridded data at Paranal to 0.06 Pa. I haven't checked whether ERA5's 1979–2020 surface pressure changed between their download and ours.
- **Period:** a different span moves the mean by about as much as the comparison periods move it here: up to 0.27 hPa (Siding Spring). That is the same size as Mauna Kea's 0.24 hPa, so it is the one difference that could in principle flip a level. Mauna Kea's own download script fetched 1984–2020, not 1979–2020; over those years the mean is 787.79 hPa, 0.05 hPa further from the midpoint, and still picks 800 (the variant added after the fact). Its 2010–2019 comparison period moves it +0.16 hPa, also away. The Chilean sites' span is unknown, but their margins are at least 3.1 hPa (La Silla), ten times the largest period effect seen.

The arithmetic and packing differences are about a hundred times smaller than Mauna Kea's 0.24 hPa; a different period is the only one of the same size, and the periods their code and scripts name all give Table 4's level.

### 8.5 What the paper doesn't state, and how we read it

- **How the ERA5 seeing level was chosen:** not stated for ERA5. We follow their code (§8.2).
- **Which grid point and period:** not stated. Their code takes the nearest grid point; their download scripts fetch 1979–2020 (the period we use) at four sites, 1984–2020 at Mauna Kea (tested after the fact, same level), and the Chile script has no surface-pressure request, so the Chilean span is unknown.
- **La Palma:** the paper (1000 hPa) and their site table (975 hPa) disagree; the paper is the target, as the ticket says, and the data agree with it.

### 8.6 What is uncertain

- **Their surface-pressure files** aren't published, so the means are ours, not theirs. The level depends only on which side of a midpoint the mean falls, and every site is at least 0.24 hPa from one (§8.4).
- **The rule was read, not run.** It is a few lines inside a script, not a function, so it can't be imported without running their whole loop (which needs their files). The tests pin the rule on known answers instead.
- **The grid point is itself a near-tie at two sites.** Sutherland's latitude (−32.376 in their site table) is 0.124° from −32.50 and 0.126° from −32.25; Paranal's (−24.63) is 0.12° from −24.75 and 0.13° from −24.50. Both are clear of a tie in exact arithmetic, and their code and ours pick the same points, but Sutherland is only 0.001° from the midpoint (Paranal 0.005°), so a coordinate rounding error of that size in their NetCDF files could have made them read the neighbouring point. That can't be checked without fetching it, which isn't needed: the level matches as it is.
- **The time-series product** is described by the CDS as experimental (D62); a later re-fetch could differ. The stores record which file was used (D134).

### 8.7 Counts

Per site, 368,184 hours read, 0 missing, 0 duplicate (the reader refuses either), 0 non-finite (refused if any). Part (b) reads no pressure levels, so there are no masked levels, unstable slabs or invalid slabs to count.

### 8.8 Files

- `src/astroseeing/repro/haslebacher.py`, section "(b)": `pick_level`, `LevelSite`, `LEVEL_SITES`, `LEVEL_VARIANT_GRID`, `level_results`. `paper_results()` returns (a) and (b) together.
- `notebooks/haslebacher2022.py`: its last section prints the table above and draws the figure (the whole notebook ~2.5 min on the CT).
- `tests/golden/haslebacher2022.json`: 17 more results (8 gating, 9 informational, one of them added after the fact), 61 in all; the 44 of part (a) are unchanged.
- `tests/test_repro_haslebacher_levels.py`: known-answer, tie and property tests for the level pick; synthetic point-store tests for the results (three variants and when each appears; a missing hour and a non-finite value refused); the committed grid against `configs/sites.yaml`, the PDF's Table 4 and their site table's grid point; and a `data` golden test for (b) alone. The full golden file is checked by the golden test in `tests/test_repro_haslebacher.py`.
