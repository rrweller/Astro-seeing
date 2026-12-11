# The overlap check: which overlap rule best reproduces ERA5's own total cloud

Roadmap item K10d, ticket #139, spec #128 experiment 11. Decisions: D6, D59 item 6, D69 items 7 and 9, D123 (this run's choices). Notebook: `notebooks/exp_overlap.ipynb`. Numbers: `reports/exp_overlap.json`. Golden results: `tests/golden/exp_overlap.json`. Code: `astroseeing.experiments.overlap`.

## In short

- **The question.** Our cloud above a height comes from ERA5's cloud fraction on 29 pressure levels, combined with an **overlap rule**: how cloud on separate levels lines up when seen from below. ERA5's own total cloud is built from 137 model levels with an exponential-random rule. Which of our rules, applied from each grid cell's own ground, gives back ERA5's total cloud most often?
- **By the switch rule fixed before the run, random overlap wins.** Its mean agreement on clear versus not clear is **93.46 %**, against 93.23 % for exponential-random at 2 km, **91.74 % for maximum-random** (the code's default) and 89.31 % for maximum. Random is **1.72 percentage points** above maximum-random, more than the 1 point that would have kept maximum-random.
- **Random and exponential-random at 2 km are 0.23 points apart**, and the order flips at Mauna Kea at c₀ = 0.2. Exponential-random at 1 km, a sensitivity that does not enter the verdict, scored 93.80 %, above both.
- **Every rule except random under-counts cloud** against ERA5 (mean bias −0.04 to −0.15). Random is nearly unbiased at Paranal and San Pedro Mártir (−0.03, −0.01) but **over-counts at Mauna Kea (+0.105)**, mostly in the low-lying trade-wind cells. On high ground (cells at or above 1500 m), random has the smallest bias and RMSE in all three boxes.
- **The default rule in the code is unchanged** (`max-random`, D6). The final rule is Riley's decision.

## What was fixed before the run (D59 item 6, D69 item 9)

Quoted from D59 item 6:

> **Rules:** D6's three, plus **exponential-random overlap**, which is ERA5's own kind. Decorrelation length 2 km, with 1 and 4 km as sensitivities.
> **Metric:** agreement on clear vs not clear at c₀ = 0.1 and 0.2; mean bias and RMSE of C − tcc, by tcc bin, site and season.
> **Rule:** the best clear/not-clear agreement wins. If two rules are within 1 percentage point, keep max-random. The residual is reported as a known limit of pressure levels, not as a failure of the rule. The final rule stays an [ASK] (D6).

and from D69 item 9:

> **Overlap check:** a rule's agreement is the mean over c₀ = 0.1 and 0.2 and over the three boxes, each box weighted equally; exponential-random enters at 2 km.

How this run read the rule (D123 item 4): "within 1 percentage point" is measured from maximum-random to the best of the four candidates (random, maximum, maximum-random, exponential-random at 2 km), and includes exactly 1 point. **The rule was met as written: the best candidate, random, is 1.72 points above maximum-random, so random wins.** The rule does not say what happens when two candidates other than maximum-random are within 1 point of each other, as random and exponential-random at 2 km are here (0.23 points). That is put to Riley below.

## Data and method

| Box | Cells | Period | Hours | Cell-hours | Stores read |
|---|---|---|---|---|---|
| Paranal | 25 (−24.25 to −25.25, −71.00 to −70.00) | 2016-04-01 to 2018-01-31 | all 24 UTC hours | 402,600 | 44 pressure-level, 22 single-level, 1 static |
| San Pedro Mártir (`tmt_spm`) | 25 (31.50 to 30.50, −116.00 to −115.00) | 2006-01-01 to 2007-12-31 | 02–14 UTC (the 13 night hours K2 stored) | 237,250 | 24, 24, 1 |
| Mauna Kea (`tmt_mauna_kea`) | 25 (20.25 to 19.25, −156.00 to −155.00) | 2006-01-01 to 2007-12-31 | 04–16 UTC (the 13 night hours K2 stored) | 237,250 | 24, 24, 1 |

- The TMT boxes' "night hours" are the fixed UTC hours K2 requested (`reports/tmt_era5_download.md`), not a darkness test per hour.
- **C** is the cloud cover above each cell's model ground (static z/g₀), from every valid pressure level above it, under each rule (`physics.cloud`). This is the site model series' `nearest-surface` estimator (#134) with every stored cell its own site; a test checks the two agree exactly for all six cases (D123 item 1). Levels at or below the ground are masked and counted.
- **Reference:** ERA5's `total_cloud_cover` at the same cell and hour, from the area's single-level stores. In the 2×2 tables total cloud is the "observed" side (D123 item 2). An hour is clear when its value is ≤ c₀.
- **Pooling:** within a box every cell-hour counts once; across boxes each box weighs the same (D123 item 3).
- **Bins and seasons:** total cloud [0, 0.05], (0.05, 0.1], (0.1, 0.2], (0.2, 0.5], (0.5, 0.8], (0.8, 1]; seasons are calendar-month groups (DJF, MAM, JJA, SON) in both hemispheres, so Paranal's DJF is its summer and the TMT boxes' DJF their winter (D123 items 5 and 6).
- One process, 8.9 minutes on the CT. No CDS request, no measurement, no calibration. Nothing was written under `/data`.

## Agreement per rule, box and threshold

Agreement with ERA5's total cloud on clear versus not clear (%). Each box pools its cell-hours (counts above); "overall" weighs the three boxes equally over 877,100 cell-hours.

| Case | Paranal 0.1 | Paranal 0.2 | SPM 0.1 | SPM 0.2 | Mauna Kea 0.1 | Mauna Kea 0.2 | Overall 0.1 | Overall 0.2 | Mean of six |
|---|---|---|---|---|---|---|---|---|---|
| random | **92.22** | **92.08** | **94.90** | **95.02** | **95.42** | 91.10 | **94.18** | 92.73 | **93.46** |
| maximum | 89.40 | 88.28 | 92.22 | 91.76 | 90.40 | 83.82 | 90.67 | 87.95 | 89.31 |
| max-random | 90.47 | 89.69 | 93.19 | 92.95 | 93.75 | 90.36 | 92.47 | 91.00 | 91.74 |
| exp-random 2 km | 91.21 | 90.86 | 94.18 | 94.26 | 95.39 | **93.47** | 93.60 | **92.86** | 93.23 |
| *exp-random 1 km (sensitivity)* | *91.72* | *91.56* | *94.62* | *94.82* | *95.91* | *94.19* | *94.08* | *93.52* | *93.80* |
| *exp-random 4 km (sensitivity)* | *90.83* | *90.32* | *93.78* | *93.71* | *94.79* | *92.34* | *93.13* | *92.13* | *92.63* |

Bold: the best of the four candidates in each column. The full 2×2 tables (both clear, false clear, missed clear, both cloudy) and Heidke skill scores are in the notebook and the JSON. For example, at Paranal and c₀ = 0.1, maximum-random calls 38,064 cell-hours clear that ERA5 calls cloudy, random 25,623.

![Agreement per case and box](figures/exp_overlap_agreement.png)

### The verdict, with its arithmetic

```
random:         (92.22 + 92.08 + 94.90 + 95.02 + 95.42 + 91.10) / 6 = 93.46 %
maximum:        (89.40 + 88.28 + 92.22 + 91.76 + 90.40 + 83.82) / 6 = 89.31 %
max-random:     (90.47 + 89.69 + 93.19 + 92.95 + 93.75 + 90.36) / 6 = 91.74 %
exp-random/2km: (91.21 + 90.86 + 94.18 + 94.26 + 95.39 + 93.47) / 6 = 93.23 %
best random, 1.72 pp above max-random: random wins
```

**Margin to maximum-random: +1.72 percentage points** (exponential-random at 2 km: +1.49).

**Where a single box or threshold picks differently:** five of the six box-and-threshold pairs pick random, each 1.67–2.39 points above maximum-random. Mauna Kea at c₀ = 0.2 picks exponential-random at 2 km, 3.11 points above maximum-random and 2.37 above random.

## Mean bias and RMSE of C − total cloud

| Case | Paranal bias / RMSE | SPM bias / RMSE | Mauna Kea bias / RMSE |
|---|---|---|---|
| random | −0.026 / 0.117 | −0.012 / 0.089 | +0.105 / 0.192 |
| maximum | −0.091 / 0.158 | −0.066 / 0.126 | −0.145 / 0.193 |
| max-random | −0.081 / 0.143 | −0.057 / 0.112 | −0.092 / 0.139 |
| exp-random 2 km | −0.070 / 0.132 | −0.044 / 0.096 | −0.047 / 0.113 |
| *exp-random 1 km* | *−0.062 / 0.126* | *−0.036 / 0.089* | *−0.017 / 0.110* |
| *exp-random 4 km* | *−0.075 / 0.137* | *−0.050 / 0.102* | *−0.067 / 0.122* |

By total-cloud bin (bias), the pattern is the same in every box: all rules are close to ERA5 in the clearest bin (|bias| ≤ 0.012), and the gap grows with cloud amount to the (0.5, 0.8] bin, where maximum-random is −0.23 (Paranal), −0.21 (SPM) and −0.14 (Mauna Kea). Random is −0.09, −0.05 and **+0.15** there. By season the biases barely move (Paranal random −0.025 to −0.026 in all four; Mauna Kea +0.098 to +0.114). Every bin, season, season-and-bin, cell and low-cloud group is in the JSON.

![Bias by total-cloud bin](figures/exp_overlap_bias_by_bin.png)

**On high ground** (cells whose model ground is at or above 1500 m: 8 at Paranal, 1 at SPM, 3 at Mauna Kea; an extra breakdown, D123 item 7):

| Case | Paranal | SPM | Mauna Kea |
|---|---|---|---|
| random | −0.032 / 0.087 | −0.022 / 0.087 | −0.025 / 0.169 |
| max-random | −0.052 / 0.110 | −0.057 / 0.117 | −0.120 / 0.193 |
| exp-random 2 km | −0.045 / 0.099 | −0.045 / 0.102 | −0.092 / 0.176 |

## The winner's residual: a limit of 29 pressure levels

The residual is reported as a known limit of pressure levels, not a failure of the rule (D59 item 6). For random:

- **Cloud amount.** It is largest at intermediate cover: RMSE 0.157–0.256 in the (0.2, 0.5] and (0.5, 0.8] bins, against ≤ 0.037 in the clearest bin. Partial cloud is where the way layers line up matters most, and where ERA5's 137 levels resolve layers that 29 pressure levels (25–50 hPa apart, roughly 250–1000 m) smear across neighbours.
- **Season.** No season stands out: Paranal's seasonal bias spans −0.025 to −0.026 and RMSE 0.110–0.122; SPM's bias −0.002 (DJF) to −0.025 (JJA); Mauna Kea's +0.098 to +0.114.
- **Low cloud below the lowest levels.** Not the main cause here. Each cell's lowest valid pressure level sits only 24–221 m (median per cell) above its model ground, and the residual does not grow with that gap: Paranal random bias −0.020 / −0.023 / −0.036 for gaps ≤ 100 m, 100–200 m and > 200 m. What matters more is **whether ERA5 has low cloud at all**: with low cloud > 0.1, the RMSE doubles (Paranal 0.169 against 0.079; SPM 0.174 against 0.068). The marine stratocumulus deck under the inversion is thinner than the level spacing, so the pressure levels catch it only partly. The coastal cells (ground 0–160 m) have the largest RMSE at Paranal (0.12–0.18).
- **Mauna Kea's over-count.** Random's +0.105 comes from the low-lying cells (ground 0–600 m, bias +0.09 to +0.21), where many partly cloudy trade-wind levels are combined as if independent. At the two summit cells (2185 m and 2477 m) random under-counts (−0.059, −0.085), as every rule does.

## Masked levels and clipped cloud fractions

Counted once per cell (the cleaning does not depend on the rule):

| Box | Levels at or below the ground (masked) | Not finite | Cloud fraction below 0 | Cloud fraction above 1 |
|---|---|---|---|---|
| Paranal | 1,575,163 of 11,675,400 (13.5 %) | 0 | 0 | 0 |
| SPM | 747,719 of 6,880,250 (10.9 %) | 0 | 0 | 0 |
| Mauna Kea | 672,196 of 6,880,250 (9.8 %) | 0 | 0 | 0 |

ERA5's total cloud: no value missing, none outside [0, 1], in any box.

## What is uncertain

- **The reference is ERA5 itself.** This check says which rule best reproduces ERA5's total cloud from ERA5's pressure levels, not which is closest to the real sky. The cloud-versus-observations experiment (#142, K10g) scores maximum-random and this check's winner against Paranal's infrared sky camera.
- **The two leading candidates are close and box-dependent.** Random leads exponential-random at 2 km by 0.23 points overall, by 0.7–1.2 points at Paranal and SPM, and trails it by 2.37 points at Mauna Kea at c₀ = 0.2. No interval was computed: the hours are strongly correlated in time and space, so the 877,100 cell-hours overstate the information, and the spec's block bootstrap is defined on nights at sites, not on cells.
- **Why random does well is a reading, not a test.** Pressure levels are coarser than ERA5's model levels; cloud fractions interpolated to them lose thin layers and spread others, and treating them as independent (random) recovers some of the cover maximum-type rules lose. That is consistent with the bias pattern (every rule but random under-counts, and shorter decorrelation lengths do better) but was not tested directly.
- **How CLDPP computes total cloud** (the decorrelation length it uses) is inferred from the IFS documentation, not stated there (D59, D115).
- **The high-ground and gap breakdowns** are extras (D123 item 7); the 1500 m threshold is a choice, and SPM has only one such cell.
- **Two of the three boxes are TMT boxes** that D59 item 1 keeps out of choices based on measurements. This check reads no measurement, and D59 item 6 and D69 item 9 name the three boxes for it (D123 item 8).

## The recommendation (for Riley)

Put to Riley in the PR, in plain language. Summary: random wins by the rule fixed before the run; the agent recommends taking random forward as the overlap check's winner into the cloud-versus-observations experiment beside maximum-random, and deciding the final rule after that experiment; the code's default stays maximum-random until then.

## Provenance

- **Commit:** `260229c8d9a391d9f45fed4cc3efa188c7ec95df` (clean: True); run 2026-12-11T01:31:04+00:00 on `astro-seeing`.
- **Settings hash** (SHA-256 of the canonical settings, `experiment_settings()`): `51da6b4df622283ac12f121af5c33051f49bf6bcc3fddb2e5c3c86cd8cc312be`.
- **Software:** python 3.13.15, astroseeing 0.1.0, numpy 2.5.3, scipy 1.18.1, xarray 2026.7.0, zarr 3.4.0, numcodecs 0.16.5, eccodes 2.48.0, cfgrib 0.9.15.1, skyfield 1.54, cdsapi 0.7.7, ecmwf-datastores-client 0.5.3, eccodes-library 2.49.0.
- **Inputs:** 165 stores. Every one has a successful ingest row in the manifest whose content hash equals the store's own (`manifest_sha256_equal`).

| Store | Content SHA-256 | Manifest ingest id | Request id |
|---|---|---|---|
| `era5/pl/paranal/2016-04-01_2016-04-15.zarr` | `6011634ce06fbc3bfcd963050b8267e633bed79e4f1ffb8d3db501ce2adacc01` | 3 | 3 |
| `era5/pl/paranal/2016-04-16_2016-04-30.zarr` | `18e2c671a0a850682d69d4349e36cf74ac19ddeaf1b63d4853c74c4d29713cd1` | 5 | 4 |
| `era5/pl/paranal/2016-05-01_2016-05-16.zarr` | `3a8e050e57193da3e5b67b617f14dc0f80f9b1ae27819999c8bed309bd38cfc6` | 4 | 5 |
| `era5/pl/paranal/2016-05-17_2016-05-31.zarr` | `08746b7d8bcbab4ab3a5e1ede28567f296bc245d0a55631994273df1c1f1ca74` | 7 | 6 |
| `era5/pl/paranal/2016-06-01_2016-06-15.zarr` | `6b27cee89cf4fb7cbe97c857f1ceb20dce9814ef7063a489e334e196a935fea8` | 9 | 7 |
| `era5/pl/paranal/2016-06-16_2016-06-30.zarr` | `5c8554b5b551c65280cd4d11d9b1a60f3369d19ad6f57c06f78fd1b1a356f18f` | 11 | 8 |
| `era5/pl/paranal/2016-07-01_2016-07-16.zarr` | `37c4c90ff9ad148b6a5e4cab45c7e12fe5a1c58a24684fa655d9eeaf8e786cde` | 10 | 9 |
| `era5/pl/paranal/2016-07-17_2016-07-31.zarr` | `bb91ef0a2f79f1c4e997724ae7833ead3a27ceb7784ff6aaefbe3e71548f924c` | 12 | 10 |
| `era5/pl/paranal/2016-08-01_2016-08-16.zarr` | `9c7643603a35a2a28b06e0b9f8b8db15afe84157023c25ded5c756dd5f06f3f3` | 13 | 11 |
| `era5/pl/paranal/2016-08-17_2016-08-31.zarr` | `8f2475ffd5a5f157f49b7ab2791ee6247225543589b4fc106f6db064ae033521` | 14 | 12 |
| `era5/pl/paranal/2016-09-01_2016-09-15.zarr` | `dd4d71d19559536ce978aabdd49d596e871ed4c822fffb354afeee4d5b59b7f2` | 15 | 13 |
| `era5/pl/paranal/2016-09-16_2016-09-30.zarr` | `61d2977340f0a9020f24d64644c4180e4a7b99562483f7a5e32eb5f1ab47ffee` | 16 | 14 |
| `era5/pl/paranal/2016-10-01_2016-10-16.zarr` | `102c866b03926c8ba5d61778cf1568450d4fc7292a2d4e58e7b0e926f12463ad` | 17 | 15 |
| `era5/pl/paranal/2016-10-17_2016-10-31.zarr` | `3ba5a487a860ded47be64ece7a7383def62f1e278fd7b060dabd1fef67dd235b` | 18 | 16 |
| `era5/pl/paranal/2016-11-01_2016-11-15.zarr` | `1430c0ec393ff6f31ade77eeda2af1c8e339036d3665adf898ba375703a294bb` | 19 | 17 |
| `era5/pl/paranal/2016-11-16_2016-11-30.zarr` | `5124b973ac0b7185c9848734fe0f5dcc2580db33d0ef35e8916eb8a3c310a057` | 20 | 18 |
| `era5/pl/paranal/2016-12-01_2016-12-16.zarr` | `292965080f87263d50b30904be8240f087f96c7146ba8650236641302e073f8a` | 21 | 19 |
| `era5/pl/paranal/2016-12-17_2016-12-31.zarr` | `5c036dc0c93a66eb2822a18cc44325e2fd809d3bd82e4c00742fd7375c404dac` | 22 | 20 |
| `era5/pl/paranal/2017-01-01_2017-01-16.zarr` | `24a6c799f3bde12d9fbf962e2f3447e99b693d5ea1aa04e4ac0e2ad30c4a1744` | 23 | 21 |
| `era5/pl/paranal/2017-01-17_2017-01-31.zarr` | `b5863101a6377dcbd6d4160814db56c77057544c7976b211afcc894180ff6247` | 24 | 22 |
| `era5/pl/paranal/2017-02-01_2017-02-14.zarr` | `4b99b1c6434d82d15b4ae2d3f32fc91f3e703dbce2bea846838dc558cf163626` | 25 | 23 |
| `era5/pl/paranal/2017-02-15_2017-02-28.zarr` | `7ee6341a1ca988d617c4b9242a17a1012f33b046d5e54402f0ef3ae62788b991` | 26 | 24 |
| `era5/pl/paranal/2017-03-01_2017-03-16.zarr` | `5ed2acb4e78d2f8f502e11bf61ed47cc017ef933b4404629aa2a0896961b80cf` | 27 | 25 |
| `era5/pl/paranal/2017-03-17_2017-03-31.zarr` | `2204e8421d5dac9f52ad1e9b515aac0827bda358373dc4d7b411e6ecf17df8ab` | 28 | 26 |
| `era5/pl/paranal/2017-04-01_2017-04-15.zarr` | `d7a11c92d5afa336800b0476cc99b5661abf92937d50c63cf70da4e3bea14785` | 29 | 27 |
| `era5/pl/paranal/2017-04-16_2017-04-30.zarr` | `dd9d9a95c26810f83fcee682c43912383b821d25869bba25bd8febee83dfe60c` | 30 | 28 |
| `era5/pl/paranal/2017-05-01_2017-05-16.zarr` | `385330589a5044693d83129a0d6ecb54b35591de5f56a0401130bb112c56cdc0` | 31 | 29 |
| `era5/pl/paranal/2017-05-17_2017-05-31.zarr` | `9b2c96c3cb226eb08f189c329b117755fcfa55e3153dde4da3bbb1e3b9233ef2` | 32 | 30 |
| `era5/pl/paranal/2017-06-01_2017-06-15.zarr` | `d2c397f0a67341ad3f32fd70dda0d3c4cb4ba40a43f053cdd305746258ca31c1` | 6 | 31 |
| `era5/pl/paranal/2017-06-16_2017-06-30.zarr` | `6ce14614e8595ec7c81a611685394cd58e361175b73df1f334f4b680dd0d64d5` | 33 | 32 |
| `era5/pl/paranal/2017-07-01_2017-07-16.zarr` | `211aaacd1b53890be35199555b34230d225503a5fb005710ca4da90594e28fbd` | 34 | 33 |
| `era5/pl/paranal/2017-07-17_2017-07-31.zarr` | `e27a578cacd9b903e7c27a923d3755373d43eb5fdcdc2122d9ca1272cd1788f7` | 35 | 34 |
| `era5/pl/paranal/2017-08-01_2017-08-16.zarr` | `f2377bff1ba8d265dd9f647adaa331db475db92c1ec113c2a031213c272dbeb4` | 36 | 35 |
| `era5/pl/paranal/2017-08-17_2017-08-31.zarr` | `737e6e5598b5023b8307f241f29af369183f885524a93b1b7a8e53f201d8693d` | 37 | 36 |
| `era5/pl/paranal/2017-09-01_2017-09-15.zarr` | `7abea762e631ffb6b24ffcb1e270be6d5606f67e381080c1b8c04f5c5e64ac2c` | 38 | 37 |
| `era5/pl/paranal/2017-09-16_2017-09-30.zarr` | `776887e019ca3ce3acf72a88fcaa27f94ab528f23304952332c635602354c835` | 39 | 38 |
| `era5/pl/paranal/2017-10-01_2017-10-16.zarr` | `2b0adefd9842ed0141aa5ccf3c5dcdef1664b143f093783c33ff3fb6d2482f80` | 40 | 39 |
| `era5/pl/paranal/2017-10-17_2017-10-31.zarr` | `4defaacbd9fd3c10f3c38ca9434daf49e13af34eae265ed8db132bfd127d43cb` | 41 | 40 |
| `era5/pl/paranal/2017-11-01_2017-11-15.zarr` | `fefdcd850f75738f73e00095dcd288f31340a552e3ca6e29e970323a93b53825` | 42 | 41 |
| `era5/pl/paranal/2017-11-16_2017-11-30.zarr` | `23ee2362352139b376bc5253a75852518e44ab7818ef47d8f2f900bc590f2d45` | 43 | 42 |
| `era5/pl/paranal/2017-12-01_2017-12-16.zarr` | `bd2dab44f9e22b181111019e58c41ac818b37a8ff6adc8541b3ad6ccf8b15cb2` | 44 | 43 |
| `era5/pl/paranal/2017-12-17_2017-12-31.zarr` | `47224ab996d015263f8539818c323372d1734e38e519f64d3d242d9ae0db4907` | 45 | 44 |
| `era5/pl/paranal/2018-01-01_2018-01-16.zarr` | `1d69809719e28a3648fb2559c54718236493ba4b2af9bfdc254316bcfc5042ea` | 46 | 45 |
| `era5/pl/paranal/2018-01-17_2018-01-31.zarr` | `446cad6e1f2863d687ec13df3c15e84cc69429377faf17812db5e780b92debed` | 47 | 46 |
| `era5/pl/tmt_mauna_kea/2006-01.zarr` | `aade47936dddeb643478eb1021c8b60954883b75c468b6c1b9c2063784941110` | 630 | 750 |
| `era5/pl/tmt_mauna_kea/2006-02.zarr` | `3b998dc60c1ff804f221f6febc65a887f3f6ffed07cdde62ba3c8dde458a39a5` | 631 | 751 |
| `era5/pl/tmt_mauna_kea/2006-03.zarr` | `0aa8992cc8a56aa6d9bbe0cc3eb190bf8ed338f668c88c51ee46591115c22d11` | 632 | 752 |
| `era5/pl/tmt_mauna_kea/2006-04.zarr` | `df8e1361acda2173a97eced2ed3ca841471d08a0cd413bc66631cca08ca0b388` | 633 | 753 |
| `era5/pl/tmt_mauna_kea/2006-05.zarr` | `7bea04cb1f3225ef6e0181893f5be047b3a162274927dc5604c4d5268eb59215` | 634 | 754 |
| `era5/pl/tmt_mauna_kea/2006-06.zarr` | `ef3f8cf908d4237eee23ee86f185d1a8e248f085f336d6f7c848b91aefa47cd7` | 635 | 755 |
| `era5/pl/tmt_mauna_kea/2006-07.zarr` | `d8e26f7fa105696014e325a45d3cc7811ce5ce2b1a2d979d6e0b224c385999e8` | 636 | 756 |
| `era5/pl/tmt_mauna_kea/2006-08.zarr` | `c02f79cbe2a6adb68d5b50a7462d682492b8caa88c1b4a0f02814c69f9360b20` | 637 | 757 |
| `era5/pl/tmt_mauna_kea/2006-09.zarr` | `a744ba5249ecb54e764b51acafda5d25344f6d21bde3546b6178d6d5b826bee8` | 638 | 758 |
| `era5/pl/tmt_mauna_kea/2006-10.zarr` | `0e6546e5311b3c910813090658f8f3cb2ef50c1117e92109fdf4d748fd52c432` | 639 | 759 |
| `era5/pl/tmt_mauna_kea/2006-11.zarr` | `594669a09ccaa1645de2538eb603d2399be0b8194e27d1734e92c451bbef1160` | 640 | 760 |
| `era5/pl/tmt_mauna_kea/2006-12.zarr` | `df4137a637ff49a974de9efaf799cfdcae207d9870d223a9b87016560228f05e` | 641 | 761 |
| `era5/pl/tmt_mauna_kea/2007-01.zarr` | `5b6d06b2d5e6f55dbc54ba267af155e97d503eb4def8b2598d4fda42891cc7f7` | 642 | 762 |
| `era5/pl/tmt_mauna_kea/2007-02.zarr` | `b8e72cec2ddab307a1ebf1dd8af91ba72fce9c041807073021f582a67711c3da` | 643 | 763 |
| `era5/pl/tmt_mauna_kea/2007-03.zarr` | `cafe6b2b60326c46c47c2eb74e9f394c0d4823f4646288faf8c5f1d51e1437eb` | 644 | 764 |
| `era5/pl/tmt_mauna_kea/2007-04.zarr` | `719b24f37ff2dd7a29e8e73e7d89e258b8c3e56475d2e02dfbe1917cbf3c08dd` | 645 | 765 |
| `era5/pl/tmt_mauna_kea/2007-05.zarr` | `c030ba45f1047b8b34568ab9b21b720223d33031e9a9cb37bc04827d7555d347` | 646 | 766 |
| `era5/pl/tmt_mauna_kea/2007-06.zarr` | `7ccfe9003e85ea7c83835838f47c566a40a7c70f4bc34504cfc7ee64c4bd7fdc` | 647 | 767 |
| `era5/pl/tmt_mauna_kea/2007-07.zarr` | `8ff60d537b6e0455b140b33f5fc8ff6833abbe7dc1c16c9337beff79286ddc05` | 648 | 768 |
| `era5/pl/tmt_mauna_kea/2007-08.zarr` | `ad86fa253e43af0a30817a3a03ea05cfc2682ff06ef475821c6be0269d7987b7` | 649 | 769 |
| `era5/pl/tmt_mauna_kea/2007-09.zarr` | `18e341594d904d9abb8712dfe64071f1aa7202740741f9d788dde2cc66b8adb2` | 650 | 770 |
| `era5/pl/tmt_mauna_kea/2007-10.zarr` | `fb0a075ce37ec8a8bc069f2be6d890f24cc31fd4ad4749c101c06dc85f0d6d51` | 651 | 771 |
| `era5/pl/tmt_mauna_kea/2007-11.zarr` | `75ed93925f397ee897cbdd066c42c4f1f03fb1766e84471cfc9cb652c1ae9e30` | 652 | 772 |
| `era5/pl/tmt_mauna_kea/2007-12.zarr` | `1e6dd482da24a5695efb3a4ef62e145a2fe54dab1cb9fab071e0bef6d4358c3a` | 653 | 773 |
| `era5/pl/tmt_spm/2006-01.zarr` | `6def02febd2b53b281702b398b83ab16846dcec72d31e4b67b7be7d19d077637` | 581 | 701 |
| `era5/pl/tmt_spm/2006-02.zarr` | `7b88c410da20e5f425d0e2733742e80af8b5195ce31e1a07e43aaa38477dd0bf` | 582 | 702 |
| `era5/pl/tmt_spm/2006-03.zarr` | `f3d87158593f5ab376141a6ba45592460f2db1908365149b2ba346743bd1f33b` | 583 | 703 |
| `era5/pl/tmt_spm/2006-04.zarr` | `c5ccb80e551ab1e41b1a9c04ce5fc685536d1429f2f0c611c4a529acefc0647e` | 584 | 704 |
| `era5/pl/tmt_spm/2006-05.zarr` | `c2b1052f81e6400dabc9584a399b46c1e8fd70eac0cec56889be4c33d436e96b` | 585 | 705 |
| `era5/pl/tmt_spm/2006-06.zarr` | `ccd45a25a76627b9cea5d3c2fbe8fb9a2317e1ab12d8e55d62f6a5a86518bf52` | 586 | 706 |
| `era5/pl/tmt_spm/2006-07.zarr` | `57ce323197de338c60f8932e94c7726e23b541d5d3e6709b42c37a86ebea01a2` | 587 | 707 |
| `era5/pl/tmt_spm/2006-08.zarr` | `df612fcbf6dd73fa722292c499ad8e5e057d4123c3a96f583172092c8d1af57b` | 588 | 708 |
| `era5/pl/tmt_spm/2006-09.zarr` | `3af79c75a90ec065e1addb256dfe61bea6499ab15744e8f13695f18c22232432` | 589 | 709 |
| `era5/pl/tmt_spm/2006-10.zarr` | `16b6774342683412ff6052cb84e620e1941742988b05465c73639cc74a73b414` | 590 | 710 |
| `era5/pl/tmt_spm/2006-11.zarr` | `e7e7dffe20ba2464414ac4eec7a61435ae86150930065bc93b8b5179e0684917` | 591 | 711 |
| `era5/pl/tmt_spm/2006-12.zarr` | `12367c2dc311e87ea76a5f28d95fd56cde920ebaab0dfb482ab678e37ff3832b` | 592 | 712 |
| `era5/pl/tmt_spm/2007-01.zarr` | `4c30faae4f14337bfbfb62dafd412828aad13e0887839eb1b9f6c40973bc10e7` | 593 | 713 |
| `era5/pl/tmt_spm/2007-02.zarr` | `4897d83bffa51d0dfd1c452520212d9129451558585f60032261df8d665a2bf4` | 594 | 714 |
| `era5/pl/tmt_spm/2007-03.zarr` | `222ba9dcc942433836a4312a01644ee3a1ef53da7df6ebdb837a89c8548c1174` | 595 | 715 |
| `era5/pl/tmt_spm/2007-04.zarr` | `afd09d1f83fec53229d1b8dde22b1ce8ec5ab13c7d75066fde0c8886841b2451` | 596 | 716 |
| `era5/pl/tmt_spm/2007-05.zarr` | `07fdc5b7c4d951102bfb5b100c16ae5d2566a720d77a85fc0146600046b8aac4` | 597 | 717 |
| `era5/pl/tmt_spm/2007-06.zarr` | `aa552779d9d0fbfd02b31357a72c287813030ff34e772a759411c55395ab996c` | 598 | 718 |
| `era5/pl/tmt_spm/2007-07.zarr` | `f4824dcbdc0d751e5f9fa59f27b77e12069a8c0381fc8a3bbb980512319a3121` | 599 | 719 |
| `era5/pl/tmt_spm/2007-08.zarr` | `9849023a6822d3306b2c4c7d0aa7493d7649e87692c2de1e12e07f8604e575b4` | 600 | 720 |
| `era5/pl/tmt_spm/2007-09.zarr` | `5bd3265ecca5e5db4da9d9d30f8d2b1e8848bb9016ff3779f9d8d78302829896` | 601 | 721 |
| `era5/pl/tmt_spm/2007-10.zarr` | `b990b346ea625f29b01b3392ec92e39a96ec10b712ef4c11fd26adcfc37bd3b5` | 602 | 722 |
| `era5/pl/tmt_spm/2007-11.zarr` | `05f10d0343d4b2bcc89a3aa4773e6d740ace78249ce5277996f745f8c97109e0` | 603 | 723 |
| `era5/pl/tmt_spm/2007-12.zarr` | `db102704d67aff770e7b8898328fd3ff4e1410ad7c0d90d7034ccfbdcebb8bdf` | 604 | 724 |
| `era5/sl/paranal/2016-04.zarr` | `154ebb533c262c3f82e9dd549bf214e1dd8868886aebb74dace705804ad026e8` | 8 | 47 |
| `era5/sl/paranal/2016-05.zarr` | `1b35dee0079e2a22216e6e63aaa476ed27cc9883bd5e5f4ede7118ea05255cc2` | 48 | 48 |
| `era5/sl/paranal/2016-06.zarr` | `69449fad25616a93682b52dad7e69045f1c6a9f1aafefea301865187f537c5b1` | 49 | 49 |
| `era5/sl/paranal/2016-07.zarr` | `06fa9f24ee24a3a6d502f106a6a21755b6a6f27aaace1c892b887017c262e3ea` | 50 | 50 |
| `era5/sl/paranal/2016-08.zarr` | `672ad9a292887548d3d45e3916fc29f659c8bddcfd1264b6c72ac28a2e476f11` | 51 | 51 |
| `era5/sl/paranal/2016-09.zarr` | `2a573afd3ce6b2b1ec78fe5a72612fc990a7a05fc78448fd0358213e7b812f12` | 52 | 52 |
| `era5/sl/paranal/2016-10.zarr` | `414bf2453025cd4f32d3b3dcc07752c908812ea41aaa279598d3a1ce56374b3f` | 53 | 53 |
| `era5/sl/paranal/2016-11.zarr` | `eb4212cab53a315a1c2e1e4bade62f1edd096649d0b32bdac4b3ba22384fea31` | 54 | 54 |
| `era5/sl/paranal/2016-12.zarr` | `faaaa66d1e3e451c50db8df83cd4140beb81e4f7a4a2f21eeb0bf790f68e8ea2` | 55 | 55 |
| `era5/sl/paranal/2017-01.zarr` | `9a2cd16af61e6e3b1fd99bd0b84effa7f74470135abfa819cfc81d1332913da4` | 56 | 56 |
| `era5/sl/paranal/2017-02.zarr` | `a67f086f31648ade1acbc56b9c4dd62faa42ccc101f633a1f12f30c285dcb7f7` | 57 | 57 |
| `era5/sl/paranal/2017-03.zarr` | `b56e62a2f518aebb1619b6b98ba2ce435d3e465e8290b2eca26e358a9c49992e` | 58 | 58 |
| `era5/sl/paranal/2017-04.zarr` | `ebab0d3d791b745e92235eb029bffd339b7f226d9bc8fb3bb456590069676046` | 59 | 59 |
| `era5/sl/paranal/2017-05.zarr` | `2d5bd1a778b502835e03d2031d2dfe2647c8b1b7e84bb1f28733339827fffe25` | 60 | 60 |
| `era5/sl/paranal/2017-06.zarr` | `e9d4bc5b2db091d32443d0500752b123976eb44eaeb69bbde99ae071faff68af` | 61 | 61 |
| `era5/sl/paranal/2017-07.zarr` | `0296799daf87045f8c552b012498ae1995a34afbc9beeae14f69a77053d624ec` | 62 | 62 |
| `era5/sl/paranal/2017-08.zarr` | `839f6fc16e7c13457de81970d8a6cc4b3b93dbf4cc2cdf5017fc23c649e7ef5a` | 63 | 63 |
| `era5/sl/paranal/2017-09.zarr` | `f30a33d0a8aabb54f6fd55a1afd18aab8dae84a87b005c18e004a95ee17b8acf` | 64 | 64 |
| `era5/sl/paranal/2017-10.zarr` | `495210809419e0139ff43a79a40da1ecb446d71e6040ca627551db1f91731756` | 65 | 65 |
| `era5/sl/paranal/2017-11.zarr` | `fe66b78c8e8b50888ec6136f66262fdd901cbed6c78a68b6445636bcb832aa9b` | 66 | 66 |
| `era5/sl/paranal/2017-12.zarr` | `fde97690cd6a0f4703abbf87cb2c8c00660e0e8a07d935829bc6d7a52209c4c5` | 67 | 67 |
| `era5/sl/paranal/2018-01.zarr` | `32d614e79404b4064782c888e20dd9bdb0c2e4f01b2a876c520acde29df43137` | 68 | 68 |
| `era5/sl/tmt_mauna_kea/2006-01.zarr` | `13da8feda844d4be7bbe929c11a0f5fad6283d71ac2669da32cc7ce7c64a59aa` | 654 | 774 |
| `era5/sl/tmt_mauna_kea/2006-02.zarr` | `6b58aa5ca0994314c8a14c035ab8272e2132db4f860a82bd2e6b240013f42a9c` | 655 | 775 |
| `era5/sl/tmt_mauna_kea/2006-03.zarr` | `6415c9419323c1cb790e8ef80556c29cc49bb18b3351dd0fd7c91195d40bd03c` | 656 | 776 |
| `era5/sl/tmt_mauna_kea/2006-04.zarr` | `109fe6f68e723de5a51a85c705d1516169431c3b0c4f810161d1f114cbcfc4b6` | 657 | 777 |
| `era5/sl/tmt_mauna_kea/2006-05.zarr` | `ec021f157c4b70485da0e58ab855d902486ae7b1f46f1a9a17859f16ef333ee3` | 658 | 778 |
| `era5/sl/tmt_mauna_kea/2006-06.zarr` | `07e66f2242f854b97db445697d05167c73c230c33981a5f695c868530424c958` | 659 | 779 |
| `era5/sl/tmt_mauna_kea/2006-07.zarr` | `9ff0904a0259eae0fa3142486679373119e11765817f85411145770991fa2bd5` | 660 | 780 |
| `era5/sl/tmt_mauna_kea/2006-08.zarr` | `e288ccd130710dead8eaae7a0ef67663f59bcb2702a6f39ca91b20fa2e793279` | 661 | 781 |
| `era5/sl/tmt_mauna_kea/2006-09.zarr` | `270c0ed9fd95fc18160ac8755946cab2a36541824b6034e89f1f86f439eb0e4e` | 662 | 782 |
| `era5/sl/tmt_mauna_kea/2006-10.zarr` | `2e7838dcb7a28eb47f87cd0fa98bda34b8444eabecc1f71fd5eaf06fe3bb24a9` | 663 | 783 |
| `era5/sl/tmt_mauna_kea/2006-11.zarr` | `e5e738e1dd9d0441afcc0a9309118f3d5106eda7fe7c286034d3bca9feefa8d5` | 664 | 784 |
| `era5/sl/tmt_mauna_kea/2006-12.zarr` | `f14302bb40950cdba5991a972166a32bc9943c530ad3d2589e3060632c3e1f36` | 665 | 785 |
| `era5/sl/tmt_mauna_kea/2007-01.zarr` | `b702a487310a6a9a896c188c2d30a067b9c6715ddfe678e1dae95290d0cf5e00` | 666 | 786 |
| `era5/sl/tmt_mauna_kea/2007-02.zarr` | `5ed19b15bebe4f64110db16c6c7604e07854e99caba4c22bb77fda01d9e19a98` | 667 | 787 |
| `era5/sl/tmt_mauna_kea/2007-03.zarr` | `62f6c02a9a6729686670095d943311839a1f185ac5e9ec9270f439cf88b62ecc` | 668 | 788 |
| `era5/sl/tmt_mauna_kea/2007-04.zarr` | `1195779a8c1853b6c2a150994975a1d03d36fa67d7a94b191d23c5e9da6c45a1` | 669 | 789 |
| `era5/sl/tmt_mauna_kea/2007-05.zarr` | `ba0112e6b797c8e3546ea9859f8edc520584db31ef585def5c1240813f781814` | 670 | 790 |
| `era5/sl/tmt_mauna_kea/2007-06.zarr` | `f656d920febe1d0cb163058ec184156185ad66bd42d04dcfdd130d695f9c2931` | 671 | 791 |
| `era5/sl/tmt_mauna_kea/2007-07.zarr` | `b97eec04d0a6790bfa6a13fb504571691b8ae72e52195f2737f2e190f63284ab` | 672 | 792 |
| `era5/sl/tmt_mauna_kea/2007-08.zarr` | `c49ecca6a90eda39083b2b794713342073c28308f4762ab78f19bb6644e5cbf2` | 673 | 793 |
| `era5/sl/tmt_mauna_kea/2007-09.zarr` | `a4a052bd6630d7edc93d9f6a7419c342168bcd0f681cfb68391ec52f79fc6d68` | 674 | 794 |
| `era5/sl/tmt_mauna_kea/2007-10.zarr` | `767ab7080cb0d11ab46d518947d128239bbf19d897f0b6b95726edf0d2e375c7` | 675 | 795 |
| `era5/sl/tmt_mauna_kea/2007-11.zarr` | `edc09a97780a935b26265416e8e2ccd28ffea016b719b5d4ea31a42f85c574c9` | 676 | 796 |
| `era5/sl/tmt_mauna_kea/2007-12.zarr` | `211e26c224ae16d31bc52ec92377543e7584e72a3b4a8d87e56c9949df5e5bcf` | 677 | 797 |
| `era5/sl/tmt_spm/2006-01.zarr` | `b8207805536aec4ecec4e5099dd37b1593571607ace7f9a6c4ace89345b8cf84` | 605 | 725 |
| `era5/sl/tmt_spm/2006-02.zarr` | `bccea12b81940a5a414e1ba4ae0470822e025eb8c160d594bc7a991564c1cc5d` | 606 | 726 |
| `era5/sl/tmt_spm/2006-03.zarr` | `30293db8fb61a84fe830ca398748d7671e90337d20878aee7738c0fa67b04baf` | 607 | 727 |
| `era5/sl/tmt_spm/2006-04.zarr` | `2645562389ddc9161be29a5f590ee414a6d63e59854bb73c72f3b91fe3526178` | 608 | 728 |
| `era5/sl/tmt_spm/2006-05.zarr` | `49a832a2b8805fe7bc6da345afcf35de81ba61711cead60dc5cb0830a098673c` | 609 | 729 |
| `era5/sl/tmt_spm/2006-06.zarr` | `11490952451ac2da816ff6809fa22798452028654d321922825efaf054ac294a` | 610 | 730 |
| `era5/sl/tmt_spm/2006-07.zarr` | `3a581224e3eefd38f8ea93912c925811e22873e44da5972d9fb900eeb53f1874` | 611 | 731 |
| `era5/sl/tmt_spm/2006-08.zarr` | `5abc9f78b6f189caa350e51d3c312079bfeabfc82f311baeea77e7609b3e3ee4` | 612 | 732 |
| `era5/sl/tmt_spm/2006-09.zarr` | `ee4a745e3f64244f6fa2ba678ba89a7a6fd2bf4d232e30334502c52297d4207f` | 613 | 733 |
| `era5/sl/tmt_spm/2006-10.zarr` | `a17a705b0e62eea564d2e04078f0a5af24f5a47c20729828450338462bb654fd` | 614 | 734 |
| `era5/sl/tmt_spm/2006-11.zarr` | `21ef9749e5daf1c9fad9c531d84a9c30ad3eb90e1430ee3ae824516769ed4f62` | 615 | 735 |
| `era5/sl/tmt_spm/2006-12.zarr` | `3b3375b7479902a7a463ac3e4d723fce43868e65d599141a9dcdacbe785f27a9` | 616 | 736 |
| `era5/sl/tmt_spm/2007-01.zarr` | `1b0b01ab542e1e02a4bb0274c864ee53231090caec88438d59b41f50740af0e9` | 617 | 737 |
| `era5/sl/tmt_spm/2007-02.zarr` | `93ff0716c8f3a38db6e116eb32ab3ed56eab6a896e6422bbcaf6a95eb74e4c9a` | 618 | 738 |
| `era5/sl/tmt_spm/2007-03.zarr` | `c81b2717149e672701a44352a46712144ea598326a266966654109b0e1651a10` | 619 | 739 |
| `era5/sl/tmt_spm/2007-04.zarr` | `82b9bca53d7ce1b67aed740296d43da3f78e6c4ec9190ae7ef0c904bcd49cc24` | 620 | 740 |
| `era5/sl/tmt_spm/2007-05.zarr` | `1fe3034c8747ce1f0d4df84d00395ed89e570fcc00ca52b28bbc566c2d4ce4cd` | 621 | 741 |
| `era5/sl/tmt_spm/2007-06.zarr` | `511e877e92bec3916f7035d208f383ece7a1998483f6baa7fa91419c580d81d0` | 622 | 742 |
| `era5/sl/tmt_spm/2007-07.zarr` | `ad4b4c6246bac0d616b267d5615671f2897bb24cef061c33d1ce8f3f0a13f637` | 623 | 743 |
| `era5/sl/tmt_spm/2007-08.zarr` | `76a10efd1b842676570b710180a36c0b5f7f52ff83915412b2c64c57c4f88f99` | 624 | 744 |
| `era5/sl/tmt_spm/2007-09.zarr` | `658a918732beed711d0dd44744a6c860de5b54731a0cf1675e1f03d1dd13b4d5` | 625 | 745 |
| `era5/sl/tmt_spm/2007-10.zarr` | `e97d5cc9980006bba480213c14bfc7ab61f556084d72f9c82836914a9ea2c76c` | 626 | 746 |
| `era5/sl/tmt_spm/2007-11.zarr` | `282ff34225cbc2cc2a47a49866064a8fcca4f27321ca5930f5759f78ce081439` | 627 | 747 |
| `era5/sl/tmt_spm/2007-12.zarr` | `a15dc9ee4fc052e6ff7972cb9b3f8545f4b0575f655e69c4d2cf921487abfe17` | 628 | 748 |
| `era5/static/paranal/2023-01-01.zarr` | `0a3232f941f55469f84b2f95fe6788aa6280b179572282faec61f1de1e40805c` | 69 | 69 |
| `era5/static/tmt_mauna_kea/2023-01-01.zarr` | `8e31f18a296f3b35f934475aa1bdb3192be8cffa979c545ea6baceab0796213f` | 678 | 798 |
| `era5/static/tmt_spm/2023-01-01.zarr` | `b79d82c4f1e4493be59ddbc360f6b230ec839db0db3a1c1e099c9befec46c9b6` | 629 | 749 |

Attribution: generated using Copernicus Climate Change Service information 2026 (ERA5 hourly data on pressure levels and on single levels, DOI 10.24381/cds.bd0915c6 and 10.24381/cds.adbb2d47). Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
