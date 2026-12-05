# TMT ERA5 download (option A, D36): finished and surveyed (2026-12-05)

Roadmap item K2. This is the ERA5 data for the TMT site-testing comparison: 2006–2007 at the five TMT candidate sites, night hours only (D36 option A). It covers the Chile area (Tolar, Armazones and Tolonchar lie inside it), San Pedro Mártir and Mauna Kea 13N.

- **Data:** the live manifest, read-only, and `scripts/survey_stores.py` (read-only) on 2026-12-05 at ~20:40 UTC.
- **Nothing was written** under `/data` or `/staging`.

## Summary

- **All 143 requests are downloaded, verified and ingested:** 4.32 M fields, 2.11 GB of GRIB.
  - `astro-release-tmt.timer` released them on 4 Nov 05:00 UTC, after Chile's extra single levels finished.
  - The last one finished at the CDS on 5 Dec 04:54 UTC, 31 days later: 1.61 fields/s on average.
- **Every store passed the survey.** Each TMT store has all 730 days (2006-01-01 to 2007-12-31) at the 13 night hours requested. There are no duplicate or unsorted times and no requested day missing. The only empty values are cloud base height, where empty means no cloud (D17).
- **No trouble at the CDS:** 0 rejections, 0 lost jobs and 0 resubmissions in this campaign, and never two jobs at once (D39). The 29 `failed` events these requests carry date from 24 Oct, before the hold.
- **About 6 days later than the ~28–29 Nov estimate,** because the CDS queue got slower:
  - pressure-level requests submitted after 13 Nov waited a median of 5.4 h, against 4.0 h in the week before;
  - in the week of 23 Nov the median reached 6.7 h.
- **What it unblocks:** the items waiting on "the TMT stores verified" can now use them: the model-level test request (K4), Haslebacher at the TMT boxes (K9f), two experiments (K10d, K10e) and calibration stage 1 (K13).

## 1. What was downloaded

| Requests | Number | Fields | GRIB | Months | Queue wait, median | CDS run, median |
|---|---|---|---|---|---|---|
| `pl/chile` | 24 | 1,100,840 | 1,457.5 MB | 2006-01 to 2007-12 | 4.26 h | 26.4 min |
| `sl/chile` | 21 | 140,998 | 181.8 MB | 2006-01 to 2007-12 | 3.25 h | 7.2 min |
| `pl/tmt_spm` | 24 | 1,376,050 | 210.5 MB | 2006-01 to 2007-12 | 4.60 h | 32.6 min |
| `sl/tmt_spm` | 24 | 161,330 | 25.3 MB | 2006-01 to 2007-12 | 4.36 h | 7.3 min |
| `pl/tmt_mauna_kea` | 24 | 1,376,050 | 210.5 MB | 2006-01 to 2007-12 | 6.56 h | 35.6 min |
| `sl/tmt_mauna_kea` | 24 | 161,330 | 25.5 MB | 2006-01 to 2007-12 | 5.51 h | 7.2 min |
| `static/tmt_spm`, `static/tmt_mauna_kea` | 2 | 6 | ~0 | — | 3.2 and 4.9 h | under 10 s |
| **All** | **143** | **4,316,604** | **2,111.0 MB** | | | |

- **`sl/chile` has 21 requests here, not 24:** the other three months (2006-06 to 2006-08) were downloaded and ingested on 24 Oct, before the TMT requests were held.
- **The queue waits rose through the campaign.** The requests ran in the order of the table, so the later groups (Mauna Kea) met the longer waits. Weekly medians by submit date:

| Week (Monday) | Pressure levels | Single levels |
|---|---|---|
| 9 Nov | 4.47 h | — |
| 16 Nov | 4.81 h | 4.36 h |
| 23 Nov | 6.70 h | 4.86 h |
| 30 Nov | — | 5.56 h |

## 2. The survey

`pixi run python scripts/survey_stores.py`, read-only, 2026-12-05. These are the stores this download wrote to:

| Store | Zarr stores | Cells | Levels | Days | UTC hours | Duplicate times | Requested days missing | Empty values |
|---|---|---|---|---|---|---|---|---|
| `pl/chile` | 84 | 129 | 29 | 2,556 | 13 | 0 | 0 | none |
| `sl/chile` | 24 | 129 | — | 730 | 13 | 0 | 0 | cloud base height 679,055 |
| `pl/tmt_spm` | 24 | 25 | 29 | 730 | 13 | 0 | 0 | none |
| `sl/tmt_spm` | 24 | 25 | — | 730 | 13 | 0 | 0 | cloud base height 136,287 |
| `pl/tmt_mauna_kea` | 24 | 25 | 29 | 730 | 13 | 0 | 0 | none |
| `sl/tmt_mauna_kea` | 24 | 25 | — | 730 | 13 | 0 | 0 | cloud base height 7,660 |

- **`pl/chile`'s 2,556 days** are 2006–2007 (730, this download) plus 2021–2025 (1,826, option C).
- **Cloud base height is empty** in 55% of cell-hours for Chile, 57% for San Pedro Mártir and 3.2% for Mauna Kea.
  - Mauna Kea's box is mostly ocean, where trade-wind cloud sits somewhere in the column nearly all the time, so a low share is plausible.
  - I haven't checked it further.
- **The two static stores** (`era5/static/tmt_spm`, `era5/static/tmt_mauna_kea`; the survey script doesn't cover static stores, so they were read separately) each hold the land–sea mask, surface geopotential and sub-grid orography for 5 × 5 cells, with no empty values.
  - ERA5's smoothed surface is far below the summits: its highest cell is ~1,540 m in the San Pedro Mártir box (TMT site 2,830 m) and ~2,480 m in the Mauna Kea box (13N site 4,050 m; site heights from `configs/sites.yaml`).
  - That is expected for a 0.25° grid, and it is what the terrain-aware method (K10f) is for.
  - The Mauna Kea box has ocean cells (land–sea mask 0).
- **Every other store on the NAS also passed,** with 0 duplicate times and 0 missing days: Haikou, Paranal, Rongcheng, Tibet, Timau and Chile's extra single levels.

## 3. Checks along the way

- **Verification:** 143 of 143 passed: field counts, grid, levels and times as requested.
  - 69 carry warnings, all of them "cbh: N missing values (expected for this variable)".
- **Ingest:** 143 of 143 ok.
- **Raw GRIB:** all 143 files are still in `/staging/grib`, kept under the retention rule. Moving the kept validation GRIB to the NAS archive is K6 (D55 item 7, D64).

## 4. What's uncertain

- **The survey checks structure, not values:** days, times, duplicates and empty values. Whether the values are right is for the reproductions (Haslebacher at the TMT boxes, K9f) and the calibration (K13).
- **Mauna Kea's 3.2% empty cloud base:** plausible for a mostly-ocean box, not checked against anything.
- **The queue waits** in §1 are this month's; the next campaign may see different ones.
