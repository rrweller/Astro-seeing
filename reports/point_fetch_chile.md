# K10a: surface pressure, 2 m temperature, total cloud and boundary-layer height at the Chile sites, 2021–2025

Roadmap item K10a, ticket #136 (spec #128, CT fetch 8). Inputs for the ground-layer experiment (#123, calibration stage 2) and the W71 unit series (#135). Decision D120. Machine-readable results: `reports/point_fetch_chile.json` (written by `scripts/k10a_point_checks.py`).

## What was run

`astro fetch-points <setting>` (#129's point fetcher, D62 and D113) on the CT on 2026-12-10, from the worktree `/root/wt-K10a` (commits `599ac0a` and `d193249`; see "Provenance" below). Dataset `reanalysis-era5-single-levels-timeseries` (DOI 10.24381/1cf1ad76), one variable per request, every hour from 2021-01-01 00:00 to 2025-12-31 23:00 UTC (43,824 hours), one request per grid point (`chunk_years: 5`).

Points: the grid points around each of the six Chile validation sites (`point_groups.chile` in `configs/timeseries.yaml`), 20 in all. Paranal and Cerro Armazones share the two points at −70.25°; La Silla's listed position lies on the −29.25° parallel, so it has two points.

| Site | Points |
|---|---|
| Paranal | W070.50_S24.75, W070.50_S24.50, W070.25_S24.75, W070.25_S24.50 |
| La Silla | W070.75_S29.25, W070.50_S29.25 |
| Cerro Tololo | W071.00_S30.25, W071.00_S30.00, W070.75_S30.25, W070.75_S30.00 |
| Cerro Armazones | W070.25_S24.75, W070.25_S24.50, W070.00_S24.75, W070.00_S24.50 |
| Cerro Tolar | W070.25_S22.00, W070.25_S21.75, W070.00_S22.00, W070.00_S21.75 |
| Cerro Tolonchar | W068.00_S24.00, W068.00_S23.75, W067.75_S24.00, W067.75_S23.75 |

**The slots.** The time-series jobs and the main slot were told apart on the live job list, as D62 and D134 have it. K4's main-slot job stayed at the CDS for the whole of this work. The fetcher submits only when `active_timeseries_jobs()` is empty, and a job the list didn't name by `processID` would have counted there (D62 item 2). So the 84 submissions, with K4's job listed throughout, show that the list named each job's dataset. The CDS names of the four variables were checked on the live request form on 2026-12-10 (D113); this work didn't re-read the form, and the requests it accepted used those names.

The main ERA5 slot was not used. Before the first request, `astro status` showed one main-slot job (K4's) and the time-series job list was empty. The manifest's `requests` table (the main slot) gained no row between 21:50 and the end of this work (its newest row is from 21:13 UTC, another session's).

## First requests, one at a time

Each was sent alone at Paranal's nearest point W070.50_S24.75, and its file opened by hand before anything else was queued. Surface pressure needed no first request: K5 confirmed `sp` in `Pa` from the same product on the same day (D134).

| Variable | Submitted (UTC) | Stored | NetCDF name | `units` | `GRIB_paramId` | Range over 2021–2025 |
|---|---|---|---|---|---|---|
| 2 m temperature | 21:51:57 | 21:52:21 | `t2m` | `K` | 167 | 278.9–299.4 K, mean 290.1 K |
| total cloud | 21:52:46 | 21:53:09 | `tcc` | `(0 - 1)` | 164 | 0–1, mean 0.128 |
| boundary-layer height | 21:53:12 | 21:53:41 | `blh` | `m` | 159 | 11.8–1395.6 m, mean 196.9 m |

Each file: a zip holding one NetCDF4 file (CF-1.7, converted from ERA5 GRIB by cfgrib; `GRIB_dataType an`, 0.25° regular grid); the variable on `valid_time` (int64 seconds since 1970-01-01), 43,824 values, no NaN; scalar `latitude = -24.75`, `longitude = -70.5`.

**Every name and units string equals the setting** (`configs/timeseries.yaml`, D113 item 3). No setting was corrected. The settings comment that called the units "not yet confirmed" now records this check.

## The four campaigns

`astro fetch-points chile_surface_pressure`, then `chile_2m_temperature`, `chile_total_cloud` and `chile_boundary_layer_height`, one after another. Each campaign kept one job at the CDS at a time. The three points fetched first were planned once and not fetched again.

| Campaign | Requests | First submitted | Last stored | Submit to verified: min / median / max (s) |
|---|---|---|---|---|
| sp | 20 | 21:53:50 | 22:03:08 | 17 / 24.5 / 76 |
| t2m | 20 (1 in the first requests) | 21:51:57 | 22:11:27 | 16 / 25 / 76 |
| tcc | 20 (1 in the first requests) | 21:52:46 | 22:18:09 | 16 / 22 / 29 |
| blh | 20 (1 in the first requests) | 21:53:12 | 22:26:07 | 17 / 25 / 56 |
| check month (4 variables, Paranal) | 4 | 22:26:34 | 22:29:38 | 22 / 41 / 68 |

"Submit to verified" covers the CDS queue, the run and the download (541 kB per 5-year file, 24 kB per check-month file). Verified to stored took about 1 s each.

**Queue and run times per request.** These come from the CDS job states in the command logs (`logs/k10a_*.log` on the CT). The fetcher polls every 5 s, so each time is good to about ±5 s.

| Requests | Queue: submitted to first seen `running` (s), min / median / max | Run: `running` to `successful` (s) | Submitted to `successful` (s) |
|---|---|---|---|
| 80 Chile | 11 / 15 / 66 (54 requests seen running) | 5 / 6 / 11 | 13 / 20 / 71 |
| 4 check month | 17 / 31.5 / 46 (2 seen running) | 6 / 6.5 / 7 | 19 / 38 / 65 |

The other requests went from `accepted` to `successful` between two polls. **84 requests in 37 min 41 s of wall time. There were no rejections, lost jobs, retries or failed checks** (`ts_events`: 84 each of planned, submitted, verified and stored; no failed or rejected event).

## Stores: every grid point and variable

80 stores, one per point and variable: `/data/astro/era5/sl_timeseries/chile/<point>/<short>_20210101-20251231.zarr`, 14 MB in all. Each one was read back on its own with `read_point_store` (`scripts/k10a_point_checks.py`):

- **43,824 hours**, equal to the expected hourly axis of 2021-01-01 00:00 to 2025-12-31 23:00 UTC, each once and in order, in all 80. The stores' own `qc` shows 0 missing, extra, duplicate or out-of-order hours.
- **NaN: 0** in all 80.
- **Total cloud below 0: 0; above 1: 0**, at all 20 points. It is stored as returned, and the fetcher counts these values without clipping them.
- **Units:** `Pa`, `K`, `(0 - 1)` and `m`.
- **Hashes:** the content SHA-256 in each store equals the manifest's (`ts_stores`).
- **Attribution and licence:** ERA5 attribution, CC-BY-4.0 and the dataset DOI are in every store.

The values are plausible for the points' model orography. Surface pressure has point means of 607.8–993.3 hPa; the lowest is at W067.75_S24.00 on the Puna, near Tolonchar. Total cloud has point means of 0.126 (W070.25_S24.75) to 0.429 (W070.25_S21.75, the coastal stratocumulus point by Tolar). Boundary-layer height has point maxima of 392 m (coastal, Tolar) to 4,866 m (the Puna). Per-store minimum, maximum and mean are in the JSON.

**Store ids** (`ts_stores.id`, equal to their `ts_requests` id), each with its content SHA-256 in `reports/point_fetch_chile.json` (`stores`) and in the manifest:

| Variable | Store ids |
|---|---|
| sp | 12–31 |
| t2m | 9 (W070.50_S24.75), 32–50 |
| tcc | 10 (W070.50_S24.75), 51–69 |
| blh | 11 (W070.50_S24.75), 70–88 |
| check month (Paranal, 2017-06): sp, t2m, tcc, blh | 89, 90, 91, 92 |

Content SHA-256, by point (sp / t2m / tcc / blh, first 12 hex digits; full values in the JSON and the manifest):

| Point | sp | t2m | tcc | blh |
|---|---|---|---|---|
| W071.00_S30.25 | `9f09bb95f845` | `eb2afc66e29b` | `f0a23c31c165` | `3ac77a35da54` |
| W071.00_S30.00 | `6253047d1077` | `64c9c36a7ded` | `a0c9939b20e5` | `586151072034` |
| W070.75_S30.25 | `e46a2fb2fb11` | `993fb7e8522d` | `f519b39584a5` | `67a5635b7b7a` |
| W070.75_S30.00 | `1cdec677cdad` | `d91b1d0e260f` | `b427f7ff6428` | `7f9352795302` |
| W070.75_S29.25 | `6446f1255694` | `d2a86f680119` | `1bd7b6bd0dbb` | `dc2a1a27bde3` |
| W070.50_S29.25 | `ca16129859dd` | `7c2973fa5553` | `1709d283fff9` | `a4ad2a5f27c4` |
| W070.50_S24.75 | `0300aeb63bd7` | `bd71226b97f9` | `75e9c523a923` | `7cab8e4ef41c` |
| W070.50_S24.50 | `6a459b130b1e` | `4957c2ae00e7` | `8d9509c6331a` | `2668ca64d01f` |
| W070.25_S24.75 | `fa458578a0ab` | `f5d04319d449` | `659872607024` | `b6d77c935e81` |
| W070.25_S24.50 | `149d34e2c63f` | `b884770d558c` | `50fd7f8c7fc3` | `911ccee4fba7` |
| W070.25_S22.00 | `fe4cdaf9cfaa` | `78e64c3e6dd3` | `94f2e0c0482b` | `1a3042ab2a03` |
| W070.25_S21.75 | `e89ac6b1bd18` | `0eb9a0360ca7` | `5aa54ddf8526` | `745c97ec6e70` |
| W070.00_S24.75 | `eeaf83b185ea` | `3db7e147982a` | `09ca594cf10c` | `43a3a7d9830a` |
| W070.00_S24.50 | `0d77ba853280` | `bd15b5d6b918` | `4874ac9a06f6` | `ea8c6ed8644c` |
| W070.00_S22.00 | `ad0857c2e702` | `010520262d99` | `d7b13b0ac796` | `675d27dbf161` |
| W070.00_S21.75 | `9ab2e4d1fa22` | `808039aa067f` | `2ad4096617de` | `ece9d5e77bd7` |
| W068.00_S24.00 | `639e2de67e6b` | `27fac4669805` | `72df87f7a7e7` | `a298bbfec2b5` |
| W068.00_S23.75 | `8925630bc14e` | `c97fc9ae639d` | `7468b4a3de27` | `8e05692739ad` |
| W067.75_S24.00 | `50d8a551d8e7` | `6e83dde55b8b` | `20e02292b466` | `542df88644ed` |
| W067.75_S23.75 | `5daf5297ccba` | `2abd88d78d4b` | `183b0dbe7462` | `bb2e71caeca6` |

**Raw files:** the 84 verified downloads stay on `/staging/timeseries/` (42 MB), as with K5 (D134): they are the evidence the stores were checked against. None failed, so there is no `.failed-*` file.

## Check month against the gridded store

Four more requests (settings `check_month_*`, run with `--sites paranal`) fetched 2017-06 at Paranal's nearest point W070.50_S24.75. They were compared hour by hour with the same point of the gridded Paranal single-level store `/data/astro/era5/sl/paranal/2017-06.zarr` (from our own GRIB downloads, all hours), using `experiments.pointchecks.compare_hourly`. All 720 hours were paired, with none missing and no NaN.

| Variable | Largest absolute difference | At (UTC) |
|---|---|---|
| surface pressure | 0.0625 Pa | 2017-06-02 03:00 |
| 2 m temperature | 1.22 × 10⁻⁴ K | 2017-06-01 06:00 |
| total cloud | 0 (identical) | — |
| boundary-layer height | 2.44 × 10⁻⁴ m | 2017-06-18 19:00 |

These match the 2026-09 test: surface pressure within 0.06 Pa, total cloud identical and 2 m temperature within 1e-4 K. Each of these is one or a few steps of float32 at the value's size, i.e. GRIB-packing and decoding differences, not different data. **Boundary-layer height, compared here for the first time, agrees to 0.25 mm.**

## Consistency check: total cloud against low, mid and high cloud

At the hours the Chile single-level stores hold (`/data/astro/era5/sl/chile@vars-lcc-mcc-hcc-zust-ishf-tcwv`, 60 monthly stores, 23–11 UTC: 23,738 hours per point), I counted the hours where the time-series total cloud is more than 0.01 below max(lcc, mcc, hcc) at the same grid point (`experiments.pointchecks.count_total_below_layers`). Every store hour was found in the point series, and there was no NaN.

| Site | Points | Hours judged | Hours with total cloud > 0.01 below the largest layer |
|---|---|---|---|
| Paranal | 4 | 94,952 | **0** |
| La Silla | 2 | 47,476 | **0** |
| Cerro Tololo | 4 | 94,952 | **0** |
| Cerro Armazones | 4 | 94,952 | **0** |
| Cerro Tolar | 4 | 94,952 | **0** |
| Cerro Tolonchar | 4 | 94,952 | **0** |

A site's count adds up the hours of all its surrounding points, so a point shared by Paranal and Armazones counts for both; the per-point counts are in the JSON (`consistency.per_point`). At every point, the largest shortfall max(lcc, mcc, hcc) − tcc over all hours is 0.0: total cloud is never below the largest layer, not even by rounding. The two shared points count for both Paranal and Armazones.

## Provenance

Every store records its git commit, `dirty` flag, settings hash, `ts_request_ids` and software versions.

- Of the 80 Chile stores, 12 were written at commit `599ac0a` (the claim commit: the code of `origin/dev` at `0cfd20c` plus the roadmap line) and 68 at `d193249` (the same code plus this branch's settings comment, new check-month settings and the new checks module). The 4 check-month stores were also written at `d193249`.
- **Four surface-pressure stores record `dirty: true`**: ids 17, 18, 19 and 20 (W070.50_S29.25, W070.50_S24.75, W070.50_S24.50 and W070.25_S24.75), written 21:55–21:57. I edited tracked files in the worktree that the campaign was running from. The edits were a comment in `configs/timeseries.yaml`, the new `check_month_*` settings and a new test, and they were committed at 21:57:00. The running process had already read its setting and code, and the stores' values come from raw files verified by SHA-256 like every other store. So the flag is accurate but has no effect on the data.
- The stores are write-once, so the flag stays. D120 item 4 records this; future runs should edit in a second worktree.

## What is uncertain

- **La Silla's points depend on its position.** Its listed position (−70.73, −29.25) lies exactly on a grid parallel, so it gets two points. K10b (PR #185) found La Silla's listed position about 340 m below the published elevation. It asked Riley whether to use the observatories' precise positions.
  - If La Silla moves off −29.25°, as precise positions south of the parallel would, its cell gains W070.75_S29.50 and W070.50_S29.50: 8 more requests and stores. The total would be 22 points, within the ticket's bound of 24.
  - The fetcher would plan only the new points (`astro fetch-points <setting>` after `configs/sites.yaml` changes), and nothing stored would be rewritten.
  - The other five sites' corrections (0.5–1.3 km) don't cross a grid line by the listed coordinates' margins (the nearest is Tolonchar, about 2.5 km from −68.0°). That is to be rechecked once the positions are settled.
- **The time-series product equals our gridded ERA5 in one month at one point** (2017-06, Paranal). The 2021–2025 series have no gridded sp, 2t, tcc or blh store to compare against; that gap is why they were fetched. The consistency check uses the 2021–2025 gridded lcc, mcc and hcc, and agrees.
- **The product's provenance note** says it was converted from GRIB in September 2024, and the product is described as experimental (D62). A later fetch could return a different file; the stores record which file was used.

## Addendum (2026-12-11): the check-month stores moved to the Chile tree (D120a)

The four check-month stores were first written to K5's folder `haslebacher2022/paranal/`, beside K5's 1979–2020 surface-pressure store. That happened because their settings used the `haslebacher2022` site group. K9e found that a glob of that folder then reads hours twice. Riley approved moving them on 2026-12-11.

**Old and new paths:**

| `ts_stores` id | Old path | New path |
|---|---|---|
| 89 | `/data/astro/era5/sl_timeseries/haslebacher2022/paranal/sp_20170601-20170630.zarr` | `/data/astro/era5/sl_timeseries/chile/W070.50_S24.75/sp_20170601-20170630.zarr` |
| 90 | `/data/astro/era5/sl_timeseries/haslebacher2022/paranal/t2m_20170601-20170630.zarr` | `/data/astro/era5/sl_timeseries/chile/W070.50_S24.75/t2m_20170601-20170630.zarr` |
| 91 | `/data/astro/era5/sl_timeseries/haslebacher2022/paranal/tcc_20170601-20170630.zarr` | `/data/astro/era5/sl_timeseries/chile/W070.50_S24.75/tcc_20170601-20170630.zarr` |
| 92 | `/data/astro/era5/sl_timeseries/haslebacher2022/paranal/blh_20170601-20170630.zarr` | `/data/astro/era5/sl_timeseries/chile/W070.50_S24.75/blh_20170601-20170630.zarr` |

**How it was done** (`/root/K10a-scratch/move.py`, 2026-12-11 09:26 UTC):

1. The manifest was backed up first (SQLite backup API) to `/root/.local/state/astro-backups/manifest-2026-12-11T092603+0000-before-K10a-D120a-move.sqlite`.
2. Each store was copied to a hidden temporary folder beside its new path. The copy's files were SHA-256-compared with the original, file by file, and its content hash checked against the manifest's (`self_check_store`). It was then renamed into place and checked again.
3. The manifest's `ts_stores` and `ts_requests` rows 89–92 were updated in one transaction:
   - `site_group` changed from `haslebacher2022` to `chile`;
   - `site` changed from `paranal` to `W070.50_S24.75`;
   - `path` changed, and the chunk key became `chile/W070.50_S24.75/<short>/20170601-20170630`.

   Each row gained a `store_moved` event in `ts_events`. The new rows were checked against the new folders.
4. Only then were the four old folders deleted.

`haslebacher2022/paranal/` now holds only K5's `sp_19790101-20201231.zarr`, whose content hash still checks. The content hashes are unchanged (89 `4c45fd22…`, 90 `4fdc7f3a…`, 91 `f4d23488…`, 92 `7061ac45…`).

**What still names the old place:** the stores' bytes were not rewritten. Their internal attributes still say where they were fetched as: `site_group` `haslebacher2022`, `site` `paranal`, and the chunk key in `chunk_files_sha256`. Their raw files on `/staging/timeseries/` keep their `haslebacher2022__paranal__…` names. The `store_moved` events record the mapping.

**The cause, fixed:**
- The `check_month_*` settings now use a point group `chile_check_month`. Its new kind, `points: nearest`, takes each site's `era5_point`, and its `store_group: chile` files the stores under `chile/<point>/`.
- A test runs the setting against the fake backend and checks that the store lands in `chile/W070.50_S24.75/` and that nothing is written under `haslebacher2022/`.
- `astro fetch-points check_month_* --plan-only` now plans nothing: each finds its moved store already recorded.
- The fetcher no longer confuses two periods of the same point and variable (the check month and 2021–2025 now share `chile/W070.50_S24.75/<short>`). Planning one doesn't conflict with, or with `--replan` cancel, the other's unfinished chunks, and each period is stored as its own store. Test: `test_two_periods_of_one_point_and_variable_are_planned_and_stored_apart`.

## Addendum (2026-12-11): La Silla's two more points at its observatory position (D120b)

K10b (D121) gave the Chile sites the observatories' own positions. La Silla's position is now (−70.7317, −29.2610), taken from ESO's 3.6 m telescope page (WGS84). That lies 1.2 km south of the −29.25° parallel, inside a cell, so its four surrounding points include **W070.75_S29.50** and **W070.50_S29.50**, which the first fetch didn't hold.

**The other five sites, checked at their observatory positions:**
- Their surrounding points are unchanged. Tolar has no observatory position and keeps its listed one.
- The distances from each position to the nearest grid line are Paranal 9.6 km, Tololo 5.4 km, Armazones 5.9 km, Tolar 4.0 km and Tolonchar 2.4 km.
- La Silla, at 1.2 km from the −29.25° parallel, is the only site that changes.

**The Chile point group now places its sites at their observatory positions.** A new option, `positions: observatory` in `configs/timeseries.yaml`, does this. It is 22 points now, all within the ticket's bound of 24.
- The 20 stored points are unchanged and were planned as already stored.
- The store attribute `sites` still gives the papers' coordinates (`configs/sites.yaml` `lon`/`lat`) for every point store, old and new. The observatory position used to choose the points is the one in `configs/sites.yaml` (D121).

**Fetch** (2026-12-11, 14:50:43–14:54:44 UTC, run from a separate worktree at commit `b75caad`):
- 8 requests, one at a time in the time-series slot, each 22–45 s from submission to stored (the JSON's `submitted_at` and `updated_at`).
- No rejection, lost job or retry.
- The main CDS slot (K7's) gained no request.

**Stores** (`ts_stores` and `ts_requests` ids 93–100), each 43,824 hours, every hour once, 0 NaN; content hash equal to the manifest's; `dirty: false`:

| Point | sp | t2m | tcc | blh |
|---|---|---|---|---|
| W070.75_S29.50 | 93 `5846bc2918bf` | 95 `3e18ce76164c` | 97 `d1647fdd762d` | 99 `da5c776cceb7` |
| W070.50_S29.50 | 94 `4f322e24b1ab` | 96 `88a5e7e6838c` | 98 `c7079a64d8a0` | 100 `1f47e2787f64` |

Point means:
- surface pressure 817.1 and 717.6 hPa;
- 2 m temperature 285.3 and 279.3 K;
- total cloud 0.180 and 0.199, with 0 values below 0 and 0 above 1;
- boundary-layer height 364.7 and 523.7 m.

**Consistency check, rerun on all 22 points:** 0 hours anywhere with total cloud more than 0.01 below the largest of low, mid and high cloud. La Silla now has 4 points and 94,952 hours judged, and every point's largest shortfall is 0.0. The check month is unchanged. The full results are in `reports/point_fetch_chile.json` (regenerated, 88 Chile stores).
