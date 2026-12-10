# K5: ERA5 surface pressure at the 8 Haslebacher sites, 1979–2020

Roadmap item K5, ticket #181. Input for K9e (#113, Haslebacher (b): Table 4 starting levels). Decision D134.

## What was run

`astro fetch-sp` (C5's fetcher, D62) on the CT on 2026-12-10, from a worktree at commit `e408cef` (clean; recorded in every store's provenance). Dataset `reanalysis-era5-single-levels-timeseries` (DOI 10.24381/1cf1ad76), variable `surface_pressure`, every hour from 1979-01-01 00:00 to 2020-12-31 23:00 UTC, at each site's `era5_point` in `configs/sites.yaml` (the nearest 0.25° grid point to Haslebacher et al.'s Table 1 coordinates, D62 item 5). One 42-year request per site (`chunk_years: 42`, the configured default).

The main ERA5 slot was not used. The account's job list was empty before the first request.

## Order and checks

1. **Job list (read only).** While the first request was queued, the CDS job list showed it as `processID: reanalysis-era5-single-levels-timeseries`, and `active_jobs()` (the main-slot gate) returned nothing while `active_timeseries_jobs()` returned the job. So D62's assumption that the list names each job's dataset holds, and the two slots are told apart as designed.
2. **First request alone (Paranal).** Submitted 21:13:30, finished at the CDS by 21:13:53, verified and stored by 21:14:03 UTC. I opened the returned file myself before queuing the rest:
   - a zip holding one NetCDF4 file (`reanalysis-era5-single-levels-timeseries-sfc….nc`, CF-1.7, converted by cfgrib from ERA5 GRIB);
   - `sp(valid_time)` float32, `units: Pa`, `GRIB_paramId 134`, `GRIB_dataType an`, `_FillValue NaN`;
   - scalar `latitude = -24.75`, `longitude = -70.5` (longitudes in −180…180 for this point, as requested);
   - `valid_time` int64, "seconds since 1970-01-01", 368,184 values: every hour of 1979–2020 once;
   - range 890.2–905.2 hPa, mean 897.6 hPa, which is plausible for a grid point whose model orography is below Paranal's 2635 m summit.
3. **The other 7 sites,** one job at the CDS at a time, 21:14:19–21:17:06 UTC. No rejection, no lost job, no retry.

**Timing:** 8 requests in 3 min 37 s of wall time, about 25 s each from submission to stored (queue plus run at the CDS ~20 s, download of 4.4 MB a few seconds). So 42 hourly years in one request is accepted, and fast.

## Results

`astro fetch-sp --status`: 8 stored, 0 failed. Every store was read back independently (with `read_point_store`) and compared with its raw file on `/staging/timeseries/`:

- 368,184 hours, equal to the expected hourly axis, in order;
- 0 NaN, 0 missing, extra, duplicate or out-of-order hours (the store's `qc`);
- times and values identical to the raw NetCDF; the raw file's SHA-256 equals the store's `chunk_files_sha256` and the manifest's;
- the returned point equals the configured `era5_point`;
- units `Pa`; ERA5 attribution, CC-BY-4.0 licence and the dataset DOI in `citation`.

| Site | Grid point (lon, lat) | Mean sp 1979–2020 (hPa) | SD (hPa) | Min (hPa) | Max (hPa) | `ts_requests` id |
|---|---|---|---|---|---|---|
| Mauna Kea | −155.50, 19.75 | 787.74 | 1.85 | 773.6 | 794.1 | 2 |
| Paranal | −70.50, −24.75 | 897.58 | 1.63 | 890.2 | 905.2 | 1 |
| La Silla | −70.75, −29.25 | 835.95 | 1.51 | 826.9 | 843.3 | 3 |
| Cerro Tololo | −70.75, −30.25 | 823.70 | 1.55 | 812.3 | 830.8 | 4 |
| La Palma | −18.00, 28.75 | 999.16 | 3.86 | 966.8 | 1015.6 | 5 |
| Siding Spring | 149.00, −31.25 | 959.49 | 5.42 | 936.2 | 978.3 | 6 |
| Sutherland | 20.75, −32.50 | 854.86 | 3.72 | 832.8 | 871.1 | 7 |
| San Pedro Mártir | −115.50, 31.00 | 847.22 | 2.98 | 823.7 | 858.2 | 8 |

Means are of every hour (float64 sum of the float32 values). Picking Table 4's level from them, with their code's rule and tie-breaking, is K9e's job (#113), not done here.

**Stores:** `/data/astro/era5/sl_timeseries/haslebacher2022/<site>/sp_19790101-20201231.zarr`, about 1.45 MB each, 11.6 MB in all. **Raw files:** `/staging/timeseries/haslebacher2022__<site>__sp__19790101-20201231.download`, 4,433,908 bytes each (35.5 MB in all), kept: the fetcher leaves verified files on staging, nothing needs the space, and they are the evidence the stores were checked against.

Hashes: the raw file's SHA-256 (also in each store's `chunk_files_sha256` and the manifest's `ts_requests`) and the store's content SHA-256 (`ts_stores`, `astro fetch-sp --status`):

| Site | Raw file SHA-256 | Store content SHA-256 |
|---|---|---|
| Paranal | `2d18282901bcaeb0310f45d4e7238c410c9103e1b96f9cdf3c4a812e7856dafa` | `37225fe1199e2fdc66f6cf4d0b78073c6f1901c2be20cac47ba67337428eb062` |
| Mauna Kea | `8265eb4ee40faeaef92bd98aab2c8f5044956d8849791286a73d40d14b257d44` | `562e41df2c2de0f47ee3aea3e013ab1d4bba777ecb7369d04ab4186b74f0b55d` |
| La Silla | `d4e146b1e5dbb4d024c058a781a1b34661aaf6cb3aecf4a16d8f518d0c828de0` | `65e80c2309d4831648b74777c6db5d117cbed2fcaccce697815cc11ac5585285` |
| Cerro Tololo | `481624ca457c71d337f4c2e360a1870e91441616266781ee1b35991b067b1fe4` | `3805df0821c62ad779b0bf819a831ed5df9841380c9f3f8230f8a8105a0f6dfe` |
| La Palma | `d96766e8d644e77b7711bbe1a4e082035d23b5c1cfae6fe2c3eb2edc3423e095` | `280e8bbeb74ff8fc42269b81237cc02edbdef5373f1db74c4a89675b8b9cebff` |
| Siding Spring | `f6b874c91e43e86407f9c5fd1591c24169c46bd62e41beb4ab048009e6b2b058` | `09a32a7f363842a41e6d1b67ea3c50eac79debe762c78448044a38200ae3d8c5` |
| Sutherland | `8c6bcdfc8540928f421f7353a4ceb0ff01bec37f5ec9e2654e13231a62a78855` | `5115e27a4a9d786b3d02dafc8f760a120775d311fd137332c6aac4df66bbf7bc` |
| San Pedro Mártir | `cdafe2708c29f2c359f034f5c759b57adff95f7f9d22e88fad37831a8ad2047d` | `180da68d65c1304c56477cb61a4cfebfdbf11035faf3e7dd9d8bd733c965c27b` |

## Requests

Times are the manifest's (`ts_requests.submitted_at`, and `updated_at` when the store was recorded), UTC on 2026-12-10.

| `ts_requests` id | Site | CDS job id | Submitted | Stored |
|---|---|---|---|---|
| 1 | Paranal | `8159a2f7-b104-4851-9289-eb3e88333b37` | 21:13:30 | 21:14:03 |
| 2 | Mauna Kea | `9b5ae292-0e3d-4a2a-8a71-9863d917edd7` | 21:14:19 | 21:14:56 |
| 3 | La Silla | `828cc756-3a0f-4a60-8b98-2b5186bcd26c` | 21:14:47 | 21:15:17 |
| 4 | Cerro Tololo | `aee0db45-0540-4e00-913d-f5808984d707` | 21:15:09 | 21:15:36 |
| 5 | La Palma | `8b6f767d-4c37-45f4-ba91-0ea87405ef5b` | 21:15:28 | 21:15:53 |
| 6 | Siding Spring | `a3eb877e-4a86-4e54-a114-33ad85321915` | 21:15:48 | 21:16:19 |
| 7 | Sutherland | `d973f21b-bb59-4aab-8a21-d6767b09b0c6` | 21:16:14 | 21:16:39 |
| 8 | San Pedro Mártir | `b0f7732a-2c4b-4209-b34d-737fe3741a3e` | 21:16:31 | 21:17:06 |

The next site was submitted as soon as the previous job had finished at the CDS, while its file was still downloading and being checked; only one job was at the CDS at a time.

## What is uncertain

- **Equality with gridded ERA5 not re-checked here.** D29 (RESEARCH §7, D62) found the time-series product matching our gridded data in a 22-month, 3-variable Paranal test in September 2026. Our gridded stores don't cover 1979–2020, so there is no overlap to re-check this fetch against. The file's GRIB metadata (`paramId 134`, analysis, 0.25° regular grid) is consistent with ERA5 `sp`.
- **The product's provenance note** says it was converted from GRIB in September 2024 (`history` attribute). ERA5 for 1979–2020 is final, so later ERA5 updates should not differ, but the product is described as experimental (D62's sources), and a later re-fetch could return a different file. The stores record which file was used.
- **Whether these means match Haslebacher et al.'s inputs** depends on their ERA5 grid point and period; that is K9e's comparison. Their code's level list and tie rule are not looked at here.
