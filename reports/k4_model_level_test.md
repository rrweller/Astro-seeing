# The model-level test request: ERA5 complete over the Paranal box (K4, #16)

Ticket #16 asks whether a small model-level request on `reanalysis-era5-complete` works through the CDS, how long it takes, and what a month or a year for 3 boxes, and K11's Paranal 2023 download, would take. D128 wrote the request format; this is its first real submission. Decision: D137.

- **Requests:** two, run one after the other under the one-job gate (D39), as `docs/ct_runbook.md` §7.1 describes. Nothing else was queued: when the first was planned, no other request was planned or at the CDS.
  1. `ml/measure-paranal/2023-06-21` (manifest id 860): t, q, u, v on model levels 49–137, 13 night hours (00–11 and 23 UTC), 5 × 5 box N −24.25, W −71, S −25.25, E −70 at 0.25°. 4 × 89 × 13 = **4,628 fields**.
  2. `ml/measure-paranal-zlnsp/2023-06-21` (id 861): z and lnsp on model level 1, the same hours and box. 2 × 13 = **26 fields**. Planned only after request 1 ended `measured` (D128 item 2).
- **Where it ran:** the download loop (`scripts/run_boxes.sh`) ran from the session's worktree (`/root/wt-K4`, at `dev`), in tmux, not as `astro-boxes.service`. The service runs from the live checkout, which predates the model-level code (C26, PR #177) and must not be pulled until F1's run ends (D92 item 7). See D137 item 1.
- **Numbers:** from the live manifest, read-only (`mode=ro`), and the loop's log (`/root/wt-K4/logs/run_boxes_k4.log`, not in git). Times are the CDS's own job timestamps; `submitted_at` is the CT's clock.

## Summary

- **The licence is accepted and the request format works.** The CDS accepted D128's MARS-form request at once (no format key, `grid` and `area` as lists, `levelist` written out) and delivered GRIB. Both requests verified with no missing, extra or duplicated field and no NaN or missing value.
- **What came back:** GRIB edition 2 messages on level type `hybrid`, shortNames `t`, `q`, `u`, `v` (and `z`, `lnsp`, see §1), on a regular 5 × 5 grid at 0.25°, from −24.25 to −25.25 N and 289.0 to 290.0 E (that is, −71 to −70), 16-bit simple packing. So D128's open points are settled: u and v are served on model levels with `grid` set, and ecCodes reads the level type as `hybrid`.
- **Queue wait: 5 h 12 min** for request 1, then **2 min 0 s** of running; **3 h 40 min** for request 2, then **14 s**. That is about the wait pressure-level requests had in November (median 4.0 h for ~45,000-field requests, `reports/cds_throughput_one_job.md`), and at the short end of ECMWF's "several hours to several days" for tape requests. The estimates below use the longer 5.2 h.
- **Rate while running: 39 fields/s** (4,628 fields in 119.5 s), a little faster than pressure levels' ~29 fields/s. A whole tape month may run slower; this request read one day.
- **Size: 1,350 bytes per field** for a 5 × 5 box, fixed per message (the GRIB2 header; the 25 values take 50 bytes). Request 1 is 6.25 MB. D59 assumed ~153 bytes per box field; the real figure is **8.8 times larger**.
- **Cost limit: still unknown.** The CDS cost estimator answers HTTP 500 for this dataset, and a 4,628-field request is far below any limit seen on the other datasets. Request 2 (26 fields) adds nothing on this.
- **z and lnsp came back as D128 expected:** 26 messages, shortNames `z` and `lnsp`, level type `hybrid`, level 1. The surface heights from z (−63 to 2,248 m) and pressures from lnsp (778–1,022 hPa) are plausible for a box that runs from the Pacific coast inland towards Paranal.
- **Shared slot: not tested.** Testing it needs a second job queued at the same time, and the ticket allows only these requests. The gate keeps assuming that ERA5 complete shares the one-job slot (D128 item 8).
- **K11 (Paranal 2023, 23–11 UTC):** 1,698,710 fields, **2.29 GB** (D59 said 0.26 GB). At one month per request: 12 t, q, u, v requests of ~141,000 fields plus 1–12 small z, lnsp requests, **about 3–6 days** of the CDS slot if the queue wait stays near 5 h and a month runs at the measured rate. At half-months or thirds (if the limit is lower): about 11–16 days. At one day per request (the only size measured): 730 requests, **about 5 months**. So K11's real question is whether a month-sized request is accepted (§4).

## 1. The two requests

| | Request 1: t, q, u, v | Request 2: z, lnsp |
|---|---|---|
| Key (manifest id) | `ml/measure-paranal/2023-06-21` (860) | `ml/measure-paranal-zlnsp/2023-06-21` (861) |
| Fields | 4,628 | 26 |
| Submitted (CT) | 2026-12-10 21:13:47 | 2026-12-11 02:29:31 |
| CDS started | 2026-12-11 02:26:18 | 2026-12-11 06:09:21 |
| CDS finished | 2026-12-11 02:28:18 | 2026-12-11 06:09:36 |
| Queue wait | **5 h 12 min 31 s** | **3 h 39 min 50 s** |
| Run time | **1 min 59.5 s** | **14.2 s** |
| Fields/s while running | 38.7 | — |
| File size | 6,247,800 bytes (1,350 per message) | 35,100 bytes (1,350 per message) |
| Download from the CDS cache | 4.8 s | 1.5 s |
| Verify | passed: 4,628 messages, all `hybrid`, no NaN or missing | passed: 26 messages, z and lnsp, all `hybrid` level 1, no NaN or missing |
| Value ranges (warnings only) | t 200.6–293.3 K, q 0–0.0106 kg/kg, u −3.7 to 52.3 m/s, v −9.9 to 15.5 m/s: all inside the verify sanity ranges and plausible for a winter night over the Atacama | z −617 to 22,043 m²/s² (surface height −63 to 2,248 m: the box runs from the Pacific to the coastal range); lnsp 11.262–11.535 (surface pressure 778–1,022 hPa) |

- **No rejection, no retry, no lost job:** `attempts` is 0 for both, and the loop logged no backoff or pause.
- **Other jobs on the account:** the CDS job list for the account (`ecmwf.datastores` `get_jobs`) showed request 1 and no other job at 21:13 and at 01:14 UTC. It was only looked at those two times, so a short job in between (for example a time-series job) can't be ruled out.

## 2. What the run says about the tape

ECMWF says ERA5 complete requests take "several hours to several days" because they read MARS tape, and that "inefficient era5-complete requests may be cancelled without any notice" (Copernicus Knowledge Base, "How to download ERA5 from the Climate Data Store (CDS)", Option B; quoted in D128). This one waited as long as an ordinary ERA5 request and then ran for 2 minutes. Two readings fit, and one request can't tell them apart:

- the CDS queue, not the tape, set the wait, and 2023 data are on disk or quickly staged;
- or the tape read happened inside the queue wait, and a month (one tape, D128) costs about as much as a day.

Either way the measured wait per request is about 5 h, which is what sets the totals below. *[uncertain: one sample; a month's run time is not measured.]*

## 3. A month or a year for 3 boxes

Per box: t, q, u, v on 89 levels plus z, lnsp on level 1, 13 night hours, so 4,654 fields a day. Size at 1,350 bytes a field. Slot time per request = the measured 5.2 h of queue wait plus fields ÷ 38.7 fields/s of running. Each box is its own request, because boxes far apart share no `area`.

| Request size | Requests | Fields | Size | Slot time (5.2 h wait each) |
|---|---|---|---|---|
| **One month, 3 boxes**, one request per box-month (+ one z, lnsp each) | 6 | 424,700 | 0.57 GB | 31 h + 3.0 h running ≈ **1.4 days** |
| One month, 3 boxes, one request per box-day (the size measured) | 186 | 424,700 | 0.57 GB | ≈ **40 days** |
| **One year, 3 boxes**, one request per box-month (+ one z, lnsp per box-year) | 39 | 5,096,100 | 6.9 GB | 203 h + 36.6 h ≈ **10 days** |
| One year, 3 boxes, z, lnsp per box-month as well | 72 | 5,096,100 | 6.9 GB | 374 h + 36.6 h ≈ **17 days** |
| One year, 3 boxes, one request per box-day | 2,190 | 5,096,100 | 6.9 GB | ≈ **16 months** |

- A month of t, q, u, v for one box is 4,628 × 30–31 = 138,840–143,468 fields. Whether the CDS accepts that many in one request is unknown (the limit for pressure levels is 60,000, for single levels 121,000). If the limit is like pressure levels', each month takes 3 requests: the 3-box month then needs 12 requests instead of 6 (about 2.7 days), and the year 111 instead of 39 (about 26 days).
- z and lnsp for a whole year are 26 × 365 = 9,490 fields per box, small enough for one request if the CDS allows a year's date range; ECMWF's tape advice (one month per request) argues for one per month.

## 4. K11's size, recomputed (for Riley's decision)

K11 is D59 item 2: the Paranal 5 × 5 box, all of 2023, 23–11 UTC (13 hours), t, q, u, v on levels 49–137 plus z, lnsp on level 1.

- **Fields:** 365 × 13 × (4 × 89 + 2) = **1,698,710**, as D59 said (~1.70 M).
- **Size:** 1,698,710 × 1,350 bytes = **2.29 GB** of GRIB on `/staging`, not D59's 0.26 GB. Small either way: under 2% of `/staging`, and well under the 50 GB [ASK] line.
- **CDS time, by request size:**

| Plan | Requests | CDS slot time (5.2 h wait each) |
|---|---|---|
| One month of t, q, u, v + one month of z, lnsp per request | 24 | 125 h + 12.2 h ≈ **5.7 days** |
| One month of t, q, u, v + one year of z, lnsp | 13 | 68 h + 12.2 h ≈ **3.3 days** |
| Half-months (up to ~75,000 fields each; enough if the limit is at least that) | 48 | ≈ **11 days** |
| Thirds of a month (~47,000 fields; if the limit is like pressure levels' 60,000) | 72 | 374 h + 12.2 h ≈ **16 days** |
| Days (the only size measured) | 730 | ≈ **5.2 months** |

- **Why it is still an [ASK]:** D59 put K11 to Riley because it holds the one CDS slot for more than 24 h (AGENTS.md's [ASK] rule for downloads expected to exceed 50 GB or 24 h). Every plan above does, so it needs Riley's yes whichever size works.
- **Recommendation:** month-sized requests, planned so that the first one is itself the test of the size limit: if the CDS refuses it, stop and re-plan at half-months, rather than trying several sizes (each refusal costs an hour or more of backoff, D39). This needs `plan-area`-style planning for model levels, which D128 item 5 left out; K11 adds it.

## 5. What is uncertain

- **Two samples.** The two waits were 5.2 h and 3.7 h. Queue waits on this account ranged from under a minute to 6.75 h in November. 5.2 h is the figure used; the totals scale with it.
- **A month's run time.** Only one day was read. If each month has to be staged from tape, running could take much longer than fields ÷ 38.7 s. The estimates above take the measured rate.
- **The cost limit for ERA5 complete** is unknown (§3). The estimator still fails, and no request near a limit was sent.
- **Whether ERA5 complete shares the one-job slot** with pressure and single levels was not tested (§Summary).
- **Bytes per field** are for a 5 × 5 box. They are almost all header, so a bigger box costs only 2 bytes per extra grid point per field.

## 6. Reproduce

```bash
cd /root/wt-K4   # a worktree of dev
pixi run -q python - <<'PY'
import sqlite3
c = sqlite3.connect("file:/root/.local/state/astro/manifest.sqlite?mode=ro", uri=True)
for r in c.execute(
    "SELECT r.key, r.state, r.submitted_at, r.cds_started_at, r.cds_finished_at,"
    " f.size, f.download_seconds FROM requests r LEFT JOIN files f ON f.request_id = r.id"
    " WHERE r.key LIKE 'ml/measure-%'"
):
    print(r)
PY
```

The raw GRIB files are in `/staging/grib/ml__measure-paranal__2023-06-21.grib` and `ml__measure-paranal-zlnsp__2023-06-21.grib`, kept for now (measurement requests are never ingested, runbook §7).
