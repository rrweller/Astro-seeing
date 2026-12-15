# The first pilot request: 16 global days of pressure levels (K7, D55 item 8)

D55 item 8 makes the first half-month of the pilot year the test of the global campaign's request size: 2023-06-01 to 06-16, global, hourly, 29 pressure levels of z, t, u, v, cc. That is 55,680 fields, ~104 GB, approved by Riley on 2026-11-16. It measures what the small-request measurements of #11 couldn't:
- the run time of a large global request;
- the download of one huge result;
- verify and ingest time;
- how long the CDS keeps a finished result.

Decision: D138.

- **Request:** `pl/global/2023-06-01_2023-06-16` (manifest id 862, CDS job `6d112e57-…`), planned with the library planner (`plan-area` takes only validation areas; D138 item 1). Nothing else was queued: the manifest had no other planned or submitted request, and the time-series slot isn't involved.
- **Where it ran:** a download-and-verify loop (`/root/K7-scratch/k7_loop.sh`, tmux `k7-boxes`) from a clean worktree of `dev`, under the downloader's one-job gate (D39). `astro-boxes.service` stayed stopped, and the live checkout wasn't touched. The loop ran no `retry-failed` and no ingest (D138 item 2).
- **Ingest:** with the new global path (PR #194, D138 item 4), run once by hand from the same worktree after it was fast-forwarded to `dev` at 2890052 (`astro ingest`, tmux `k7-ingest`).
- **Numbers:** from the live manifest (read-only), the CDS job's own timestamps (snapshots every 10 min by a read-only watcher), the loop's and ingest's logs (`/root/wt-K7/logs/`, not in git) and `/usr/bin/time -v`.

## Summary

- **Stored on the NAS:** `/data/astro/era5/pl/global/2023-06-01_2023-06-16.zarr`.
  - **12.39 GB** in 96 files: 11.9 % of the raw GRIB. Layout `global-cells`: 384 hours × 29 levels × 366,604 land + buffer cells, 5 variables.
  - Ingest took **1 h 16 min 27 s**, with peak memory **3.7 GB** (3,630,944 KiB maximum resident set, `/usr/bin/time -v`; the 1 h 16 min 27 s is its wall-clock time too).
  - Every slice was read back and matched; the hash was re-checked after the rename.
  - Provenance: `dev` at 2890052, clean.
- **Masking, all counted in the store's `qc`:**
  - 671,636 of 1,038,240 grid points (64.7 %) are not land or buffer;
  - 56.0 % of the land values are outside the night rule (2,286,652,668 of 4,082,502,144 per variable) — June is short-night season over most land;
  - no GRIB missing values.
- **Cross-check with the Chile validation store** (`era5/pl/chile/2023-06.zarr`, downloaded separately as a sub-area in November), over the 208 shared hours and 113 shared cells:
  - u, v and cc are bit-identical;
  - z differs by at most 0.031 m²/s² (3 mm), t by at most 0.00024 K. That is GRIB packing: the CDS packs a sub-area with its own scale, so ~9 % of z and ~44 % of t values differ in the last bit.
  - 16 of the box's 129 cells are sea, so the global store drops them.
  - 31,088 values (4.6 %) that the Chile store keeps are dropped by the global night rule. The Chile store keeps whole UTC hours (23–11) for the area; the global rule is per cell and hour.
  - The global store keeps nothing that the Chile store lacks.

- **It worked first time.** The request was accepted, ran, downloaded in one piece, verified (55,680 messages; no missing, duplicated, NaN or missing-value field) and was stored. No rejection, retry, lost job or backoff. So D55 item 8's failure branch (drop to weekly requests) doesn't apply.
- **Queue wait: 1 h 0 min** (submitted 09:15:37, started 10:15:44 UTC). That's shorter than November's pressure-level median of 4.0 h, and shorter than K4's 5.2 h the day before. One data point: the wait didn't grow with the size.
- **Run at the CDS: 1 h 27 min 11 s, 10.6 fields/s.** That's well under the 28 fields/s that `request.planning` assumes for pressure levels (`configs/era5.yaml`, from small boxes). D55's assumption "run time … stays at ~28 fields/s for a large global request" is **not** confirmed: a global field took 2.6 times as long as a box field.
- **Download: 103,984,711,200 bytes** (1.868 MB a field, as the global hour predicted).
  - The transfer took **2 h 28 min 55 s at 11.6 MB/s** (CDS object store → `/staging`; 11:43:09 to 14:12:04).
  - Then **14 min 43 s** went on the downloader's SHA-256 and fsync, so the manifest's `download_seconds` is 9,819 s.
  - The November global hour came at ~18 MB/s. The link to the CDS cache probably set the pace, but `/staging`'s write speed wasn't measured, so that isn't shown.
- **Verify: 39 min 35 s.** That's a second SHA-256 of the whole file, then every message decoded once. It ran at one core.
- **Result retention: at least 2 h 29 min.** The job finished at 11:42:55 and our transfer of the result ended, complete, at 14:12:04. The downloader then deleted the job at the CDS itself (D39 courtesy; no "could not delete" warning, and the job answered "deleted" at 14:36). Whether the file would have stayed longer isn't known. The CDS gives no fixed time: "On the CDS, requests and relevant results are generally cached and the period depends on the user load on the CDS system. Thereafter, files are deleted starting from the oldest" (ECMWF, "Climate Data Store (CDS) documentation", https://confluence.ecmwf.int/display/CKB/Climate+Data+Store+%28CDS%29+documentation, read 2026-12-11). The job's JSON carries no expiry field.

## 1. Timeline (UTC, 2026-12-11)

| Step | From | To | Took |
|---|---|---|---|
| Queue wait at the CDS | 09:15:37 | 10:15:44 | 1 h 0 min 7 s |
| Run at the CDS | 10:15:44 | 11:42:55 | 1 h 27 min 11 s (10.6 fields/s) |
| Gap before our poll picked it up | 11:42:55 | 11:43:09 | 14 s |
| Transfer to `/staging` | 11:43:09 | 14:12:04 | 2 h 28 min 55 s (11.6 MB/s) |
| SHA-256 and fsync, rename | 14:12:04 | 14:26:47 | 14 min 43 s |
| Verify (SHA-256 again, decode every message) | 14:26:48 | 15:06:23 | 39 min 35 s |
| Ingest: GRIB index (one pass over 104 GB) | 15:07:09 | ~15:18 | ~11 min |
| Ingest: night mask (384 h × 366,604 cells, the Sun's altitude at each of the 60 minutes around each hour) | ~15:18 | ~15:26 | ~8 min |
| Ingest: 80 slices written and read back (5 variables × 16 days) | 15:26 | 16:08:30 | 42 min (25–35 s a slice) |
| Ingest: fsync, rename, final hash check over the NAS | 16:08:30 | 16:23:35 | 15 min |
| Store check against the GRIB (every slice, hash), then delete the raw file (`cleanup-raw`) | 16:24:10 | 17:16:18 | 52 min 8 s by the log's timestamps (52 min 7.7 s by `/usr/bin/time`; peak 4.6 GB, 4,488,864 KiB); `deleted: 1` |

## 2. What the measurements mean for the campaign

- **Per half-month request**, the stages after the CDS took about **5.6 h** of our time:
  - download 2.5 h;
  - checksum and verify 0.9 h;
  - ingest 1.3 h;
  - store check and delete 0.9 h.

  The CDS part (wait plus run) took 2.5 h this time; with November's waits (~4 h) plus this run it would be ~5.5 h. D55 item 6 lets the next request be submitted once a download has ended, so only verify, ingest and cleanup (~2.8 h) overlap the next request's CDS time. The next download can't start until the raw file is deleted. A cycle is then about 2.8 h (download and checksum) + max(CDS time, 2.8 h):
  - **~5.5 h** with today's queue: the 24 half-month pressure-level requests of the pilot year in **~5.5 days**;
  - **~8 h** with November's waits: **~8 days**.

  D55 item 9 said ~6 days.
  - With a short queue, **our side is now the slower half.** The download is the longest single step.
  - Three passes repeat work and could be cut later. These are code changes for the campaign spec, not made here:
    - verify recomputes the SHA-256 the downloader has just computed (~15 min);
    - ingest indexes the GRIB in its own pass (~11 min);
    - `cleanup-raw` decodes the whole GRIB again (52 min) after ingest already compared every slice.
  - D55's other assumption, that "a global ingest … finishes inside the next request's ~4 h queue wait", holds for ingest alone (1.3 h). It doesn't hold for download + verify + ingest + cleanup (5.6 h) if the queue stays as short as today's.
- **`request.planning.kinds.pl.run_fields_per_s` (28) is too high for global requests.** For a global request, 10.6 fields/s fits better. The planner's estimates for the global campaign should use it. That's a config change for the campaign spec, not made here; it changes no validated result.
- **Disk:** the raw file took 104 GB of `/staging`'s 147 GB, leaving 42 GB free, above the forecast's 20 GB guard. One half-month at a time fits, as D55 item 6 says; two would not.
- **NAS:** 12.39 GB for 16 days (land + buffer cells, night hours, compressed). Scaled by days, a pilot year of pressure levels is ~280 GB. It's probably more, because June keeps the fewest night hours over the mostly northern land. That's against D55's ~2.4 TB of raw GRIB, which is deleted after ingest. Five years: roughly 1.4–2 TB of the NAS's 3.4 TB, before single levels. Gate 2 should re-check this with a winter month.
- **Memory:** 3.7 GB peak (4.6 GB for `cleanup-raw`) for one variable × one day of slices (~1 GB of values plus the read-back, the hash and zarr's buffers). That's well inside the CT's 24 GB, which is shared.

## 3. What is uncertain

- **One request.** The wait (1.0 h), the run rate (10.6 fields/s) and the transfer rate (11.6 MB/s) are single samples. The run rate and the wait follow the CDS's load. The transfer rate may follow the load of the CDS cache.
- **Retention is a lower bound** (≥ 2 h 29 min). The CDS says it depends on load. Because the downloader fetches a result as soon as it is ready, retention only matters if a download is delayed, for example by a CT stop. A lost result is resubmitted at most twice (D39).
- **No watchdog around the NAS writes** (D138 "Not done"). The ingest was watched by hand. A NAS stop during the ingest would have hung it, not failed it.
- **The night mask** is the ingest rule (Sun below −12° in the hour's window, D8). It drops about half of the land values in June. The good-night rule (Sun below −18°) uses a subset of what is kept.
