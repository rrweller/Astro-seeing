# The Paranal cloud flag (roadmap K10c, ticket #138)

**Result.** The reference the cloud experiment (K10g) scores against is **Kerber et al. (2014)'s nightly label**. That was Riley's choice on 2026-12-14 (option 1, D122d). Kerber et al.'s method (a fluctuation analysis of the once-a-second sky temperature) finds **64.3% of even-numbered Nights cloud-free** (151 of 235). That is inside the agreed 50–70% check, and moving the method's limit from 0.05 to 0.20 keeps it between 62% and 67%. The **hourly flag** from ESO's averaged rows fails the same check on its own (**77.4%**). It agrees with Kerber et al.'s label on 96% of the Nights both can score, but it leaves out mostly cloudy Nights. So it is kept only as an **hourly detail on the 375 Nights where the two agree** (2,738 clear and 508 cloudy hours, 00–08 UTC). **2025 has no reference:** Kerber et al.'s method can score none of its Nights.

Method and sources: `docs/research/paranal-cloud-flag.md`. Choices: D122 (hourly flag), D122a (once-a-second fetch), D122b (Kerber et al.'s method), D122c (the questions to Riley), D122d (the reference). Every number below is in `reports/cloud_flag_paranal_summary.json` (made by `scripts/cloud_flag_paranal.py --dfa`). No model cloud value was looked at.

## Data on the NAS

All of it was fetched anonymously from ESO's archive with a generic client name, written once and recorded in the manifest. Every request worked first time.

- **Averaged rows** (`lhatpro_paranal`, one table per radiometer, D116): 108 monthly files, 44 MB, `/data/astro/validation/eso-asm/paranal-lhatpro-{1,2,3}/`.
- **Once-a-second zenith rows of radiometer 1** (`lhatpro_irt_paranal`, D122a): 1095 Night files (22:00–11:00 UTC), 650 MB, `/data/astro/validation/eso-asm/paranal-lhatpro-irt-1/`.

Rows and empty fields per radiometer and year for the averaged rows. Per month, they are in the summary's `files`. "Kept" means usable for the flag (D122 item 3).

| Radiometer, year | Months | Rows | Kept | Empty sky temperature | Empty water vapour | Empty liquid water |
|---|---|---|---|---|---|---|
| 1, 2021 | 12 | 149,047 | 129,645 | 19,384 | 0 | 0 |
| 2, 2021 | 12 | 28,204 | 28,202 | 0 | 0 | 0 |
| 3, 2021 | 12 | 31,197 | 31,195 | 1 | 0 | 0 |
| 1, 2023 | 12 | 158,238 | 158,199 | 0 | 0 | 0 |
| 2, 2023 | 12 | 150,543 | 98,563 | 51,976 | 0 | 0 |
| 3, 2023 | 12 | 143,035 | 116,916 | 26,106 | 0 | 0 |
| 1, 2025 | 12 | 77,578 | 56,128 | 1 | 21,438 | 27,742 |
| 2, 2025 | 12 | 43,844 | 24,808 | 18,556 | 479 | 18,998 |
| 3, 2025 | 12 | 59,310 | 32,971 | 26,217 | 124 | 26,318 |

The once-a-second rows have no empty field and no box skipped for too few samples. The Nights are named by their evening, so one Night of each year spills into the year before or after:

| Year | Nights | Rows | Nights with an alpha |
|---|---|---|---|
| 2021 | 364 + 1 | 5,420,430 | 191 |
| 2023 | 364 + 1 | 9,502,869 | 297 |
| 2025 | 364 + 1 | 1,790,031 | 0 |

Per month, they are in the summary's `irt_files`.

## Coverage

Coverage is the share of Paranal's dark hours (Sun below −18° at hh:00; 3,381 a year) with at least one valid averaged row, and the share that got an hourly label.

| Year | Radiometer 1 | Radiometer 2 | Radiometer 3 |
|---|---|---|---|
| 2021, with a row | 94.5% | 11.7% | 13.1% |
| 2021, labelled | 80.7% | 9.1% | 10.4% |
| 2023, with a row | 96.4% | 96.6% | 90.2% |
| 2023, labelled | 75.4% | 87.3% | 74.9% |
| 2025, with a row | 57.2% | 61.7% | 83.0% |
| 2025, labelled | 44.5% | 49.5% | 51.6% |

## The hourly flag (D122)

The thresholds were set on odd-numbered Nights only, from the clear-sky baseline's own scatter, and committed before the check ran (`reports/figures/cloud_flag_baseline.png`):

| Radiometer, year | Slope b (°C/mm) | Clear scatter σ (°C) | Level (°C) | Spread (°C) | Suspect Nights |
|---|---|---|---|---|---|
| 1, 2021 | 1.50 | 0.99 | 2.97 | 1.98 | 53 |
| 2, 2021 | 1.77 | 0.68 | 2.05 | 0.67 | 305 |
| 3, 2021 | 1.72 | 1.23 | 3.69 | 1.97 | 307 |
| 1, 2023 | 1.97 | 1.49 | 4.46 | 4.59 | 78 |
| 2, 2023 | 1.58 | 1.27 | 3.80 | 2.60 | 32 |
| 3, 2023 | 1.62 | 1.37 | 4.10 | 1.38 | 65 |
| 1, 2025 | 1.64 | 1.10 | 3.30 | 1.64 | 149 |
| 2, 2025 | 1.33 | 1.20 | 3.61 | 0.91 | 157 |
| 3, 2025 | 1.28 | 0.97 | 2.91 | 1.05 | 94 |

**The check on even-numbered Nights (radiometers combined): 362 of 468 cloud-free, 77.4%. It fails the 50–70% band.** By year: 2021 70.7%, 2023 84.0%, 2025 77.2%. Moving the level threshold (`reports/figures/cloud_flag_check.png`):

| Level threshold moved by | −2 °C | −1 °C | 0 | +1 °C | +2 °C |
|---|---|---|---|---|---|
| Cloud-free Nights | 61.6% | 72.9% | 77.4% | 79.4% | 79.4% |

**Liquid water against the flag** (even Nights, hours both label): the two disagree on 9.4–18.5% of hours for the six radiometer-years with over 900 hours, and on 16.9–30.8% for the three with under 200 hours (radiometer 1 in 2025, radiometers 2 and 3 in 2021). Nearly every disagreement is "the flag says cloudy, liquid water says clear", which is what ice cloud looks like. On the hourly reference below, they disagree on **14.6%** of 1,573 hours: 226 where liquid water calls a cloudy reference hour clear, and 4 the other way round.

## Kerber et al.'s method (D122b)

- **Scored:** 488 of the 1095 Nights. The method needs unbroken zenith stares of at least 5 minutes, and radiometer 1 rarely stares that long in early 2021 or at any time in 2025.
- **Cloud-free:** 64.5% of all scored Nights; **even Nights 64.3% (151 of 235)**; odd Nights 64.8%. By year (even Nights): 2021 68.5% (92 Nights), 2023 61.5% (143 Nights).
- **Moving the limit (even Nights):**

  | Alpha limit | 0.05 | 0.075 | 0.10 (paper) | 0.15 | 0.20 |
  |---|---|---|---|---|---|
  | Cloud-free Nights | 61.7% | 63.0% | 64.3% | 66.0% | 67.2% |

- **Against the paper's Table 1:** our alpha percentiles (10/25/50/75/90) are 0.008/0.010/0.015/0.35/0.64; the paper's are 0.045/0.050/0.083/0.34/0.56. The cloudy end matches. Clear Nights come out smoother than in 2012–2014 (not explained; perhaps the instrument's noise). The 0.10 limit still sits in the empty gap between clear and cloudy Nights.
- **Against the hourly flag:** they agree on 96.4% of the 389 Nights both score with radiometer 1's flag, and 85.2% with the combined flag. Combining drops the hours where radiometers disagree, and those are mostly cloudy. Kerber et al.'s method calls only 30% of the Nights the hourly flag can't score cloud-free. That is why the flag's share is too high.

## The reference for K10g (D122d)

| Nights (all three years, 1095) | Count |
|---|---|
| Radiometer 1's hourly flag and Kerber et al.'s label agree (hours kept) | 375 |
| They disagree (dropped) | 14 |
| No alpha (dropped; all of 2025) | 607 |
| Kerber et al.'s label, but under half the flag's 00–08 UTC hours labelled (dropped) | 99 |

- **Nightly reference:** 488 Nights with a label (2021, 2023).
- **Hourly reference:** 3,246 hours (2,738 clear, 508 cloudy), 00–08 UTC of the 375 agreeing Nights.
- **A caution for K10g:** on even Nights, the hourly reference is 73.6% cloud-free (134 of 182 Nights), against 64.3% for the nightly label. Requiring both methods to label a Night keeps clear Nights more often than cloudy ones. **Score K10g first on the nightly label**, and treat hourly scores as a detail on a clear-leaning sample.

## Stores (written once, with provenance and ESO's credit, CC BY 4.0)

Both are under `/data/astro/validation/cloud-flag/`, written 2026-12-14 by `scripts/cloud_flag_paranal.py --dfa --write-store`. The write was allowed because Kerber et al.'s check passed.

- **Nightly:** `paranal-lhatpro-irt-1_dfa-nights_2021-2023-2025_v1.zarr` (556 KB; content SHA-256 `3139d2d5…`). For each of the 1095 Nights: alpha, label (315 clear, 173 cloudy, 607 none), samples, 300 s boxes and the reference reason.
- **Hourly:** `paranal-lhatpro_2021-2023-2025_v1.zarr` (2.0 MB; content SHA-256 `bf984473…`). For each of the 26,280 hours of 2021, 2023 and 2025:
  - per radiometer: the label, excess, spread, rows, water vapour, liquid water, liquid-water label, clear offset, suspect and night;
  - the combined label and its reason;
  - `reference_label` (2,738 clear, 508 cloudy).
- **Provenance:** git commit `b1a68c8`, marked "dirty" because this report and the research note were still being edited during the run. The code was exactly `b1a68c8`.

Each store's provenance records the git commit, the config hash (every threshold and Kerber et al.'s constants), and the SHA-256 of every input file and of the manifest copy. Its QC counts record the hours left out per radiometer and the Nights without an alpha.

## What is uncertain

- **Climate, not a night-by-night check.** The paper's 60% is for 2012–2014 (and is stated only in its abstract). Ours is for 2021 and 2023. ESO's own long-term "photometric + clear" share is a time fraction (76% for 2014–2026 on the page as loaded 2026-12-14), not a share of whole cloud-free Nights.
- **Thin cirrus.** Averaged rows hide it; Kerber et al.'s method sees it. That is the likely cause of most hourly "clear" Nights the method calls cloudy.
- **One radiometer and two years** in the reference. 2025 can be judged only by the hourly flag, which isn't the reference.
- **The smooth clear Nights** (low alpha percentiles) aren't explained.
- **Liquid water in 2025:** offsets below zero (the clear-hour liquid-water threshold is −3.9 g/m² for radiometer 1). The second signal is weaker there.
