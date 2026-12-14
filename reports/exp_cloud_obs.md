# Cloud above Paranal's height versus total cloud, against the cloud flag (roadmap K10g, ticket #142)

**Result.** Against Kerber et al. (2014)'s nightly label (the main reference Riley chose, D122d), **C at Paranal's height beats ERA5's total cloud at both thresholds**, so **the switch rule is met** and the product's method stands. On 2021 and 2023 pooled (488 Nights, 173 of them cloudy), the Heidke skill score is **0.462 against 0.205 at c₀ = 0.1** and **0.422 against 0.396 at c₀ = 0.2**. Every sensitivity gives the same verdict: random and exponential-random overlap, total cloud at the nearest grid point alone, dark-only Nights, the hourly reference, and each radiometer's own hourly flag.

The margin at c₀ = 0.1 is large and its 90% interval excludes 0 (+0.257, [+0.163, +0.348]). **At c₀ = 0.2 the margin is small and its interval includes 0** (+0.026, [−0.045, +0.097]). In 2021 alone, total cloud scores slightly higher at c₀ = 0.2 (0.762 against 0.731). The rule is judged on the years pooled, and the interval informs without deciding (D69 item 9). Even so, "C beats total cloud" rests mostly on the stricter threshold.

Notebook: `notebooks/exp_cloud_obs.ipynb`. Every number: `reports/exp_cloud_obs.json`. Code: `astroseeing.experiments.cloudobs`. Choices: D126. Golden results: `tests/golden/exp_cloud_obs.json`. No CDS request was made, and nothing was written under `/data`.

## The metric and the switch rule, as fixed before the run

- **D59 item 7** (Riley, 2026-11-24): "on dark hours: score C(at Paranal's GLO-30 elevation) and `tcc` against the flag at c₀ = 0.1 and 0.2: hit rate, false-clear rate and Heidke skill score. Report the number of cloudy hours the score rests on." **Switch rule:** "if C(h) doesn't beat `tcc` on the Heidke score, that's an [ASK] before the global run."
- **D69 item 9:** "'beats' means a higher Heidke score at both thresholds on the three years pooled; a split result goes to Riley. A year whose flag covers under half of the dark hours is reported, not scored." The difference's 90% paired-bootstrap interval "informs and does not decide" (ticket #142).
- **The reference (D122d, Riley's option 1, 2026-12-14):** Kerber et al.'s nightly label (radiometer 1, 2021 and 2023; 2025 has none) as the main reference, and radiometer 1's hourly flag on the Nights where the two agree.
- **D126** (committed in `b208895`, before any model value was scored) applies the rule to that reference. The rule is judged on the nightly label. A model Night is clear when none of its 00–08 UTC hours is above c₀, the way the flag judges a Night. Coverage is counted in dark hours. The hourly scores are reported beside the verdict.

**Was the rule met? Yes.** C under maximum-random has a higher Heidke score than blended total cloud at c₀ = 0.1 and at c₀ = 0.2, on 2021 and 2023 pooled.

## Method

- **C:** the site model series (`calibration.site_model_series`, #134) with the `product` estimator. That is C above Paranal's GLO-30 height (2636.0 m; D121) in each of the four surrounding ERA5 cells, read from the Chile 2021, 2023 and 2025 pressure-level stores (23–11 UTC, 29 levels with cloud fraction), then blended in C with bilinear weights. The four cells' model grounds are 1040–2069 m, so the site is above all of them and no observer was clipped. Three overlap rules: maximum-random (the code's default, D6; the headline), random (the overlap check's winner, D123), and exponential-random at 2 km (informational).
- **Total cloud:** ERA5's `tcc` from the point-fetch stores (K10a, #136) at the same four grid points, blended with the same weights. As a sensitivity, the nearest grid point alone (W070.50_S24.75).
- **Clear:** a value ≤ c₀. Model hours are paired with flag hours on hh:00. A model Night's label uses its 00–08 UTC hours (D126 item 2). Dark means the Sun is below −18° at hh:00.
- **Intervals:** blocks of 7 Nights within a year, 1,000 resamples, 5th–95th percentile, seed 142 (`experiments.bootstrap`, D68). A block's year is its evening's year (D68), while a scored Night's year is that of its 00 UTC hours (D126 item 3), so the Night of 31 December 2020, scored in 2021, forms a block of its own.

## Coverage: dark hours, hours with a flag, hours scored, per year

| Reference | Year | Dark hours | Covered | Share | Scored | Rows scored |
|---|---|---|---|---|---|---|
| Nightly label (headline) | 2021 | 3,381 | 1,817 | 53.7% | yes | 191 Nights |
| | 2023 | 3,382 | 2,762 | 81.7% | yes | 297 Nights |
| | 2025 | 3,381 | 0 | 0% | no | – |
| Hourly reference | 2021 | 3,381 | 1,453 | 43.0% | **no** | – |
| | 2023 | 3,382 | 1,702 | 50.3% | yes | 1,702 hours |
| | 2025 | 3,381 | 0 | 0% | no | – |
| Radiometer 1's flag | 2021 / 2023 / 2025 | | | 80.7% / 75.4% / 44.5% | yes / yes / no | 2,728 / 2,550 / – |
| Radiometer 2's flag | 2021 / 2023 / 2025 | | | 9.1% / 87.3% / 49.5% | no / yes / no | – / 2,953 / – |
| Radiometer 3's flag | 2021 / 2023 / 2025 | | | 10.4% / 74.9% / 51.6% | no / yes / yes | – / 2,534 / 1,745 |
| Combined flag | 2021 / 2023 / 2025 | | | 83.8% / 87.0% / 80.6% | yes / yes / yes | 2,834 / 2,944 / 2,724 |

For the nightly label, a year's coverage counts the dark hours of the Nights that have a label (D126 item 3). Every Night in the scored years had a model label (no hour missing), so no Night was dropped on the model side. 2021's hourly reference falls under half, so the hourly reference is scored on 2023 only.

Labelled hours outside astronomical darkness (Sun between −18° and −12° at hh:00) are counted and not scored (D126 item 4): for the hourly reference, 38 (2021) and 53 (2023); for radiometer 1's flag, 280, 259 and 145 (2021, 2023, 2025); radiometer 2's 23, 285, 147; radiometer 3's 23, 213, 163; the combined flag 281, 295, 250.

## The 2×2 tables and scores, pooled over the scored years

Columns: both clear, false clear (model clear, flag cloudy), missed clear (model cloudy, flag clear), both cloudy. "Cloudy" is the number of flag-cloudy rows the score rests on.

**Nightly label, 2021 + 2023, 488 Nights (173 cloudy):**

| c₀ | Quantity | Both clear | False clear | Missed clear | Both cloudy | Hit rate | False-clear rate | Heidke |
|---|---|---|---|---|---|---|---|---|
| 0.1 | C, maximum-random | 289 | 85 | 26 | 88 | 0.917 | 0.491 | **0.462** |
| 0.1 | C, random | 286 | 82 | 29 | 91 | 0.908 | 0.474 | 0.466 |
| 0.1 | C, exp-random 2 km | 288 | 84 | 27 | 89 | 0.914 | 0.486 | 0.463 |
| 0.1 | Total cloud, blended | 172 | 55 | 143 | 118 | 0.546 | 0.318 | **0.205** |
| 0.1 | Total cloud, nearest point | 244 | 70 | 71 | 103 | 0.775 | 0.405 | 0.369 |
| 0.2 | C, maximum-random | 296 | 97 | 19 | 76 | 0.940 | 0.561 | **0.422** |
| 0.2 | C, random | 294 | 93 | 21 | 80 | 0.933 | 0.538 | 0.437 |
| 0.2 | C, exp-random 2 km | 295 | 95 | 20 | 78 | 0.937 | 0.549 | 0.429 |
| 0.2 | Total cloud, blended | 254 | 72 | 61 | 101 | 0.806 | 0.416 | **0.396** |
| 0.2 | Total cloud, nearest point | 262 | 76 | 53 | 97 | 0.832 | 0.439 | 0.405 |

**Hourly reference, 2023, 1,702 dark hours (233 cloudy):**

| c₀ | Quantity | Both clear | False clear | Missed clear | Both cloudy | Hit rate | False-clear rate | Heidke |
|---|---|---|---|---|---|---|---|---|
| 0.1 | C, maximum-random | 1,366 | 137 | 103 | 96 | 0.930 | 0.588 | 0.364 |
| 0.1 | Total cloud, blended | 1,125 | 119 | 344 | 114 | 0.766 | 0.511 | 0.181 |
| 0.2 | C, maximum-random | 1,395 | 151 | 74 | 82 | 0.950 | 0.648 | 0.350 |
| 0.2 | Total cloud, blended | 1,309 | 133 | 160 | 100 | 0.891 | 0.571 | 0.305 |

The other rules and the nearest point on the hourly reference, and every radiometer's tables, are in the notebook and the JSON.

**How the two differ.** Total cloud calls many Nights cloudy that the camera saw as clear (143 missed-clear Nights at c₀ = 0.1, against 26 for C). C calls many Nights clear that the camera saw as cloudy (false-clear rate 0.49 at c₀ = 0.1, against 0.32). So C is better at recognising clear Nights at the summit. Both miss a lot of the cloud the camera sees, and C misses more. See "What is uncertain".

## The Heidke difference (C − total cloud) with its 90% interval

Headline comparison (C under maximum-random against blended total cloud):

| Reference | c₀ | Pooled | 2021 | 2023 |
|---|---|---|---|---|
| Nightly label | 0.1 | **+0.257 [+0.163, +0.348]** | +0.240 [+0.124, +0.353] | +0.282 [+0.168, +0.399] |
| Nightly label | 0.2 | **+0.026 [−0.045, +0.097]** | −0.031 [−0.110, +0.052] | +0.066 [−0.029, +0.167] |
| Hourly reference | 0.1 | +0.183 [+0.108, +0.273] | not scored | +0.183 [+0.108, +0.273] |
| Hourly reference | 0.2 | +0.045 [−0.009, +0.118] | not scored | +0.045 [−0.009, +0.118] |

Per year, the Heidke scores themselves differ a lot. On the nightly label, C scores 0.789 (2021) and 0.265 (2023) at c₀ = 0.1, and total cloud 0.549 and −0.017. At c₀ = 0.2, C scores 0.731 and 0.240, total cloud 0.762 and 0.173. So in 2021 total cloud is slightly ahead at c₀ = 0.2, and 2023 is the harder year for both. The 2021 Nights are the ones radiometer 1 stared at zenith long enough for Kerber et al.'s method (191 of 365), so they are not a random sample of 2021.

## The switch rule on every sensitivity

Each is judged on its own scored years pooled. All give **"beats"**:

| Reference | C max-random vs total cloud blended | C random vs blended | C exp-random 2 km vs blended | C max-random vs nearest point |
|---|---|---|---|---|
| Nightly label | 0.462 / 0.205; 0.422 / 0.396 | 0.466 / 0.205; 0.437 / 0.396 | 0.463 / 0.205; 0.429 / 0.396 | 0.462 / 0.369; 0.422 / 0.405 |
| Nightly, dark hours only | 0.454 / 0.205; 0.426 / 0.396 | 0.463 / 0.205; 0.441 / 0.396 | 0.456 / 0.205; 0.433 / 0.396 | 0.454 / 0.368; 0.426 / 0.405 |
| Hourly reference (2023) | 0.364 / 0.181; 0.350 / 0.305 | 0.372 / 0.181; 0.359 / 0.305 | 0.361 / 0.181; 0.347 / 0.305 | 0.364 / 0.318; 0.350 / 0.310 |
| Radiometer 1 (2021, 2023) | 0.534 / 0.341; 0.524 / 0.472 | 0.544 / 0.341; 0.540 / 0.472 | 0.540 / 0.341; 0.534 / 0.472 | 0.534 / 0.456; 0.524 / 0.461 |
| Radiometer 2 (2023) | 0.547 / 0.282; 0.527 / 0.426 | 0.544 / 0.282; 0.547 / 0.426 | 0.544 / 0.282; 0.534 / 0.426 | 0.547 / 0.417; 0.527 / 0.430 |
| Radiometer 3 (2023, 2025) | 0.495 / 0.297; 0.473 / 0.414 | 0.498 / 0.297; 0.492 / 0.414 | 0.501 / 0.297; 0.480 / 0.414 | 0.495 / 0.401; 0.473 / 0.404 |
| Combined (2021, 2023, 2025) | 0.596 / 0.385; 0.589 / 0.525 | 0.605 / 0.385; 0.606 / 0.525 | 0.602 / 0.385; 0.599 / 0.525 | 0.596 / 0.501; 0.589 / 0.513 |

Each cell gives the Heidke score of C, then of total cloud, at c₀ = 0.1, then at c₀ = 0.2. The per-radiometer and combined flags failed the 50–70% check (D122), so they are sensitivities only. Total cloud at the nearest grid point alone (W070.50_S24.75, model ground 1,040 m) scores better than the four-point blend, but still below C at both thresholds on every reference. Why the blend does worse was not examined.

## C clear while total cloud is not (the case the method exists for)

Headline quantities (C under maximum-random, blended total cloud):

| Rows | c₀ | Rows with both values | C clear, total cloud not | Flag: clear | Flag: cloudy | Flag: none |
|---|---|---|---|---|---|---|
| Nights of 2021, 2023, 2025 (nightly label) | 0.1 | 1,095 | 368 (33.6%) | 117 | 30 | 221 |
| | 0.2 | 1,095 | 192 (17.5%) | 42 | 25 | 125 |
| Dark hours of 2021, 2023, 2025 (hourly reference) | 0.1 | 10,144 | 1,737 (17.1%) | 366 | 54 | 1,317 |
| | 0.2 | 10,144 | 922 (9.1%) | 126 | 56 | 740 |
| Dark hours of 2021, 2023, 2025 (radiometer 1's flag) | 0.1 | 10,144 | 1,737 (17.1%) | 999 | 152 | 586 |
| | 0.2 | 10,144 | 922 (9.1%) | 419 | 136 | 367 |

Where the flag has a label, it mostly agrees with C. At c₀ = 0.1, 117 of 147 such Nights (80%) and 999 of 1,151 such hours of radiometer 1 (87%) were clear. **The reverse never happened:** total cloud was never clear while C was not, at either threshold. That is what cloud above a summit at 2,636 m should do, since cloud lower down counts in total cloud and not in C.

## Overlap rule: evidence for the final choice (D6, D123)

Riley decides the final overlap rule after this experiment (D123). Random overlap scores higher than maximum-random on 13 of the 14 reference-and-threshold pairs; the exception is radiometer 2's flag at c₀ = 0.1 (0.544 against 0.547). The difference (maximum-random − random) on the nightly label is −0.005 [−0.025, +0.015] at c₀ = 0.1 and −0.015 [−0.035, +0.005] at c₀ = 0.2. On radiometer 1's flag it is −0.010 [−0.020, −0.000] and −0.016 [−0.033, −0.001], and on the combined flag −0.009 [−0.018, −0.000] and −0.017 [−0.031, −0.005].

Exponential-random at 2 km falls between the two on 10 of the 14 pairs. The exceptions:
- on the hourly reference it is below both (0.361 and 0.347, against maximum-random's 0.364 and 0.350);
- on radiometer 2's flag at c₀ = 0.1 it ties random (0.544), below maximum-random;
- on radiometer 3's flag at c₀ = 0.1 it is the highest of the three (0.501).

The differences between overlap rules are small (0.002–0.020 in Heidke). They point the same way as the overlap check, which picked random against ERA5's own total cloud (D123). At c₀ = 0.1 they are small beside C's lead over total cloud (0.005 against 0.257 on the nightly label). At c₀ = 0.2 they are of the same size (0.015 against 0.026): there, the choice of overlap rule moves the score about as much as the choice between C and total cloud, though C beats total cloud under every rule. Nothing in the code changes here: the default stays maximum-random until Riley decides.

## What is uncertain

- **The reference is one radiometer, two years and half the Nights.** Kerber et al.'s method scored 191 Nights of 2021 and 297 of 2023 (radiometer 1 must stare at zenith for 5 minutes or more), and none of 2025. The scored Nights are not a random sample. The 2021 Nights in particular come from the parts of the year when radiometer 1 stared, and that year's scores (C 0.789, total cloud 0.549 at c₀ = 0.1) are far above 2023's (0.265 and −0.017).
- **The c₀ = 0.2 result is narrow.** Pooled, C leads by 0.026 with an interval from −0.045 to +0.097, and total cloud leads in 2021 alone. The rule as fixed is met, but at that threshold the data can't tell the two apart with confidence.
- **What the camera calls cloud.** Kerber et al.'s method sees "very cold and very thin, even sub-visual, cirrus clouds" in the zenith sky temperature (their abstract). ERA5's cloud fraction may count such cloud as a small fraction or not at all. This is the likely cause of the high false-clear rates of both quantities (0.49 for C at c₀ = 0.1). So the scores measure agreement with a very sensitive detector at one point overhead, not the photometric quality of a Night.
- **A point against a cell.** The flag looks at the zenith above one platform. C and total cloud describe fractions of 31 km cells blended over four cells. Partial cloud elsewhere in a cell can make the model cloudy while the zenith is clear, and the reverse.
- **How a model Night is labelled was set here, not by Riley.** D59 item 1 has Riley fix each experiment's metric before it runs; D122d left the details of scoring on the nightly label to the agent, and D126 item 2 (committed before any model value was scored) set them: a model Night is cloudy when any of its nine 00–08 UTC hours is above c₀, twilight hours included, as the flag labels a Night. The dark-only version gives the same verdict (C ahead by 0.250 and 0.030), but at c₀ = 0.2 the margin is small enough that another reasonable definition could move it. Riley can ask for another definition.
- **A Night against an hour.** The headline compares one label per Night (00–08 UTC). A model Night is cloudy if any of its nine hours is above c₀, so one cloudy model hour decides it. The hourly reference covers only the Nights where the hourly flag and Kerber et al.'s label agree, a clear-leaning sample (73.6% of its even Nights are cloud-free, against 64.3% for the nightly label; `reports/cloud_flag_paranal.md`).
- **The flag's own limits** (`docs/research/paranal-cloud-flag.md`, `reports/cloud_flag_paranal.md`):
  - The paper's "about 60%" cloud-free Nights is a figure from its abstract for 2012–2014, with one radiometer.
  - Our clear Nights come out smoother (lower α) than the paper's, for reasons not known.
  - The hourly flag failed its own 50–70% check (77.4%), which is why it is a detail here.
  - ESO's licence for ambient data is inferred from the archive-wide policy (CC BY 4.0), not stated for this table.
- **Pressure levels.** C is built from 29 pressure levels and ERA5's total cloud from 137 model levels (D59 item 6; D123's residual). Part of C's lead could be that its levels miss some thin cloud, which would also explain its higher false-clear rate.
- **One site.** Paranal sits well above its model cells (1,040–2,069 m), where cloud above a height should help most. Mauna Kea is deferred to the post-gate check with CFHT SkyProbe (D59 item 7).

## Recommendation

- **Keep cloud above a pixel's height for the clear-night count** (AGENTS.md's decision stands). The switch rule is met, and every sensitivity agrees. No question about the method goes to Riley.
- **For the final overlap rule** (Riley's call, D6, D123): random overlap is the small but consistent winner here and in the overlap check. Changing the default is a separate decision, and this experiment changes nothing.
- **Gate 1 note:** quote the c₀ = 0.2 interval and the 2021 split with the verdict. This experiment does not pick the cloud threshold for the good-night rule; that is the good-night proposal's (AGENTS.md phase 1 step 6).

## Inputs and provenance

- **Commit** `aaecea33c759d9b5fe888b424f2222a058bac3b0` (clean). **Settings hash** `e87983da052850e756f0bd63dae17f1135498c73478a3e262f6f47fdeeb8b999` (`cloudobs.experiment_settings()`). Run on CT 350 on 2026-12-14 at 14:05 UTC, 183 s, one process. The first run (commit `8c76733`, before the review's fixes) gave the same numbers: every table, score, interval, coverage and disagreement count, and all 235 golden statistics, are identical. Only the settings changed (one key renamed).
- **Software:** Python 3.13.15, astroseeing 0.1.0, numpy 2.5.3, scipy 1.18.1, xarray 2026.7.0, zarr 3.4.0, numcodecs 0.16.5, eccodes 2.48.0 (library 2.49.0), cfgrib 0.9.15.1, skyfield 1.54.
- **Pressure-level stores** (`era5/pl/chile/`, manifest ingest ids): 2021-01 to 2021-12 ids 75–86 (requests 255–266); 2023-01 to 2023-12 ids 99–110 (requests 279–290); 2025-01 to 2025-12 ids 123–134 (requests 303–314). **Static store** `era5/static/chile/2023-01-01.zarr`, ingest id 70 (request 250). Each store's content SHA-256 equals the manifest's; every hash is listed under "Input store hashes" at the end, and in `reports/exp_cloud_obs.json` (`input_records.gridded`).
- **Total-cloud point stores** (`era5/sl_timeseries/chile/<point>/tcc_20210101-20251231.zarr`, manifest `ts_stores` ids; content SHA-256 equal to the manifest's):
  - W070.50_S24.50: id 57, `8d9509c6331ae354881e0da21c59f0df90a1c26122cefc083ceb57550687e393`
  - W070.25_S24.50: id 59, `50fd7f8c7fc39568a49ef3a128501c2008d77fe529cd2f856e0d7a75b740422f`
  - W070.50_S24.75: id 10, `75e9c523a923c64996bddd6174db470b1ea568fc5c8170cb5a80defc2b2d0d9c`
  - W070.25_S24.75: id 58, `659872607024744dba19443375750637a8217b5fb5840d930b923954ccbd1842`
- **Flag stores** (`validation/cloud-flag/`, written by K10c; not manifest rows, and their own provenance names the ESO inputs' manifest ids):
  - nightly `paranal-lhatpro-irt-1_dfa-nights_2021-2023-2025_v1.zarr`, `3139d2d51142e6fec74a66dff7f571bf1ddf37bcbd79c900033571f3004ea24a`
  - hourly `paranal-lhatpro_2021-2023-2025_v1.zarr`, `bf9844730688bdbbda8e3cb7e9971640a7b5a8651b65f39203c8ed36819bca0b`
  - both written at commit `b1a68c8` (marked dirty for report edits; D122d), config hash `cdbadfe5…`
- **Site height:** `configs/site_heights.yaml` (SHA-256 `df309bc3b5be6c398c7b9d53db51639d669aa567e6dfae7cec38c052579a0bf9`, last changed in #185), `haslebacher2022/paranal`, 2636.0247 m from GLO-30 tile `Copernicus_DSM_COG_10_S25_00_W071_00_DEM`.
- **QC counts** (per year and rule, in the JSON): no cloud fraction outside [0, 1], no non-finite level, no observer clipped. Levels below a cell's model ground were masked and counted (about 129,500 of 550,420 level-cell-hours a year, 29 levels × 4 cells × each stored hour; the two western cells' model ground is near 1,050 m).
- **Credit:** contains modified Copernicus Climate Change Service information (ERA5, CC BY 4.0). Copernicus DEM GLO-30 © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA. ESO ambient data, CC BY 4.0 (D28).

**Golden results:** 235 informational results in `tests/golden/exp_cloud_obs.json`. Before the review's fixes, two runs reproduced the file byte for byte, and this run's statistics equal theirs;  `tests/test_experiment_cloudobs.py::test_the_golden_file_recomputes_from_the_nas_stores` (`data`, `slow`) recomputes it.

## Input store hashes

The pressure-level and static stores (content SHA-256, equal to the manifest's):

| Store | Manifest | SHA-256 |
|---|---|---|
| `era5/pl/chile/2021-01.zarr` | ingest 75 | `f50996b2fd94be0eae043f124d2efe17ce0f9db230dba1132875c294d9a0f508` |
| `era5/pl/chile/2021-02.zarr` | ingest 76 | `766de859b9f59c078b60ed3c003385f96183e7717b903955af2bb35d2a17b65b` |
| `era5/pl/chile/2021-03.zarr` | ingest 77 | `0874ec11e43d8308af4aae85478168efe3e036e2951e1fe1964a339ec88d09c6` |
| `era5/pl/chile/2021-04.zarr` | ingest 78 | `c0f8899c76bdd2c621e0f1d845d70b34e5d39360ba9115f9aff2c8bcb3b0b47e` |
| `era5/pl/chile/2021-05.zarr` | ingest 79 | `7fad1225aaba171af2c4cc545f0946e4a09042df9c07092f6da484b9d83abddc` |
| `era5/pl/chile/2021-06.zarr` | ingest 80 | `17dccb858c9699e9f81df4cf520bf93f013bebfa99cb41d0170fb9f8d9c6a1e0` |
| `era5/pl/chile/2021-07.zarr` | ingest 81 | `d5b67f74d6441b5d5e3a0e80f454a5ae378d8ca1cde9a37d08b301f4442603ba` |
| `era5/pl/chile/2021-08.zarr` | ingest 82 | `af7b35f7ecad68d3161416260c4f2b64911e8f967e5396ce0ed01213b525cf05` |
| `era5/pl/chile/2021-09.zarr` | ingest 83 | `2880d5d46a7c38275a76bff55daa52f40d7b95f6e2f21debea9cc4f85fdaf3f2` |
| `era5/pl/chile/2021-10.zarr` | ingest 84 | `dc35f742da255b3f821d5bb985f73f7e88a5bfe971b73cfd2cee57ecd35669ec` |
| `era5/pl/chile/2021-11.zarr` | ingest 85 | `64fd87cef6b8ec5141c3c9611638d0a10993b55bb0dbe7952dbd62e5771cd4d8` |
| `era5/pl/chile/2021-12.zarr` | ingest 86 | `16e68907e2476feda523b1261afd0c5945b72ff6bc246b1b86a792ff313649fd` |
| `era5/static/chile/2023-01-01.zarr` | ingest 70 | `0620e539664b32c2510ed23af211cf08c1644e0e266e1c1c7af3403c9fd006c6` |
| `era5/pl/chile/2023-01.zarr` | ingest 99 | `3c089029d057d49236099d190c900ecb0d594288b63f745dd51b0d3b6c17bfdb` |
| `era5/pl/chile/2023-02.zarr` | ingest 100 | `2a79654b5cf2019f0bac9580427ae5a405d5c021bcb1261747f8b5beb012a988` |
| `era5/pl/chile/2023-03.zarr` | ingest 101 | `e4122ae12ecec038ae7963c4cd40eff54956bd1bff1a06af56e5a90d2f1fdcdb` |
| `era5/pl/chile/2023-04.zarr` | ingest 102 | `b3c78115ebec387e32749adc8977e357aec8bb0563c4a36d7c42e91fec715d6a` |
| `era5/pl/chile/2023-05.zarr` | ingest 103 | `cb873038b9c8ccc5530bec130582060ad007d72a54ba316f88cf00d8a5e3f3e7` |
| `era5/pl/chile/2023-06.zarr` | ingest 104 | `e20da3f207c292cd22f7fa83d432544408564a90dea1d8077ca3f25041da3b25` |
| `era5/pl/chile/2023-07.zarr` | ingest 105 | `588bb1eb77e08b1b31957205739ff834137d9a687ba7aebba87e6a8bdecf4656` |
| `era5/pl/chile/2023-08.zarr` | ingest 106 | `08c5355d6aff839f0f1f5e92cff3ea4657ecc958fee90d0e7888700244f8275c` |
| `era5/pl/chile/2023-09.zarr` | ingest 107 | `77704be6b4e368c642bbdc57e14703b24de99fefcbc4a5033b219bf86fe975ca` |
| `era5/pl/chile/2023-10.zarr` | ingest 108 | `e7621a529e371f3315972171cf528815c3fa8eeb3a9f31723f1105e4c4bc55d3` |
| `era5/pl/chile/2023-11.zarr` | ingest 109 | `0d6c079cafe1045970901ada8dc5b48fde49b5b81ff3a16e93886661a1fe2071` |
| `era5/pl/chile/2023-12.zarr` | ingest 110 | `4663181f3b43b200353522bb8c4ff47a3d28c48306920c369730806839527283` |
| `era5/pl/chile/2025-01.zarr` | ingest 123 | `f30d726d25e0e0243c5dbfc2c40d9d5cc51a9a12e93bb3a29f9d140fecac9223` |
| `era5/pl/chile/2025-02.zarr` | ingest 124 | `548e5718f90ff85e6b65bea61f10f39fb495e2a6490a64e88919cdf2471e9e1b` |
| `era5/pl/chile/2025-03.zarr` | ingest 125 | `978680bd961003bdbe55ed2106ec490e643b39d3b0a72abf1a6b13c45fa90220` |
| `era5/pl/chile/2025-04.zarr` | ingest 126 | `3f2d2be09ec81e49bd922cf4e878458beb49a6151021909f19aa516d21bd1117` |
| `era5/pl/chile/2025-05.zarr` | ingest 127 | `a9ff96f5c14c2c7b9c1aef51b92e7527cf66abb0111c1798970b91bc86d83153` |
| `era5/pl/chile/2025-06.zarr` | ingest 128 | `e37c9d3d6ef7a21e1fc6eb9d4fed2171ec803a682938eab25e19d715d66e5597` |
| `era5/pl/chile/2025-07.zarr` | ingest 129 | `19153421eee511dfe5029d6795c4caaa114452f90e6aac23adc91407a1192acb` |
| `era5/pl/chile/2025-08.zarr` | ingest 130 | `235bc201d779ebd39d22422ffeb552090cb6d9ed86a446f65054d431589c97d2` |
| `era5/pl/chile/2025-09.zarr` | ingest 131 | `3562cac3d0a99241addac234b49de986153f28d4e24e558efa663d0d460071d5` |
| `era5/pl/chile/2025-10.zarr` | ingest 132 | `380ef9203cb455dc7e90c637cbd9c5d008c27da4aad1cfac9d6b05bd8815c5a4` |
| `era5/pl/chile/2025-11.zarr` | ingest 133 | `eb118bb523f384064c23e960793fce75ea291b7aa67ea1f2201bb1eb12187b6c` |
| `era5/pl/chile/2025-12.zarr` | ingest 134 | `ce4b9855988ce89d27103360d12dab972768f3be8bace23465d7f76158bcc6ed` |
