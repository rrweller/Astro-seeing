# K11 interim report: the week probe on ERA5 complete, and the download now running

Roadmap K11 (D59 item 2; D139, D139a), CT session of 2026-12-18. Model levels (ERA5
complete) for the Paranal 5 × 5 box, 2023, 13 night hours (00–11 and 23 UTC): t, q, u, v
on model levels 49–137 and z and lnsp on level 1. This is an interim report: the download
runs unattended and K11 stays in progress until the whole year is ingested and the final
report merges.

Sources: the manifest (`~/.local/state/astro/manifest.sqlite`, request ids 863–866), the
loop's log (`/root/wt-K11-run/logs/run_boxes_k11.log`), the GRIB file
`/staging/grib/ml__paranal__2023-01-01_2023-01-07.grib`, the store
`/data/astro/era5/ml/paranal/2023-01-01_2023-01-07.zarr`, and ticket #16.

## 1. Request size: what the CDS refused and accepted

The CDS's cost estimator answers HTTP 500 for ERA5 complete (D29, D128), so the limit is
found only by submitting. Every refusal came at submission, as HTTP 403 "cost limits
exceeded / Your request is too large, please reduce your selection."

| Request | Fields | Submitted (UTC) | Result |
|---|---|---|---|
| K4: `ml/measure-paranal/2023-06-21` (id 860), 1 day | 4,628 | 2026-12-10 21:13:47 | accepted (D137) |
| `ml/paranal/2023-01` (id 863), a month | 143,468 | 2026-12-11 15:16:31 | refused, cancelled |
| `ml/paranal/2023-01-01_2023-01-16` (id 864), a half-month | 74,048 | 2026-12-11 16:22:27 | refused, cancelled |
| **`ml/paranal/2023-01-01_2023-01-07` (id 865), a week: the probe** | **32,396** | **2026-12-18 07:17:47** | **accepted, ingested** |

So the limit for this dataset lies between 32,396 and 74,048 fields. Riley approved week
sizes on #16 (comment 7833157903) and asked not to try other sizes; it hasn't been
narrowed further. Before the probe, the manifest held no CDS rejection in the last 24 h
(the last two were the refusals of 2026-12-11), so a refusal would have been 1 of the 3
that pause submissions (D39).

## 2. The probe: numbers

All times UTC, 2026-12-18, from the manifest's request, file, verification and ingest rows.

| Step | Time | Duration |
|---|---|---|
| planned, submitted | 07:17:45, 07:17:47 | |
| started at the CDS | 07:18:43.9 | queue wait **56 s** |
| finished at the CDS | 07:54:31.5 | run **35 min 48 s** (15.1 fields/s) |
| downloaded | 07:54:50 | 2.3 s for 43,734,600 bytes |
| verified | 07:56:24 | 1 min 34 s |
| ingested | 07:57:47 | 1 min 23 s |

- **Size:** 43,734,600 bytes = 32,396 messages × 1,350 bytes, as K4 found (D137). The
  year is then 1,698,710 × 1,350 = 2.29 GB of GRIB, as D137 item 3 said.
- **Verify:** 32,396 messages, level type `hybrid`, no missing or NaN values in t, q, u
  or v, nothing out of range, no warnings.
- **Store:** `/data/astro/era5/ml/paranal/2023-01-01_2023-01-07.zarr`, grid layout,
  2.4 MB on the NAS. Dimensions time 91 (7 days × 13 hours, 2023-01-01T00 to
  2023-01-07T23), level 89 (49 to 137), 5 × 5 points (−24.25 to −25.25, 289.0 to
  290.0 °E). No NaN. Ranges: t 191.9–295.5 K, q 2.2 × 10⁻⁶ – 0.0127 kg/kg, u −18.3 to
  40.2 m/s, v −17.6 to 23.5 m/s. These are plausible for the box in January (cold
  tropopause near level 49; the moist lowest levels; a subtropical jet).
- **The wait is not typical.** K4's two waits were 5 h 12 min and 3 h 40 min (D137),
  so 56 s is the short end, perhaps a quiet morning queue. It isn't evidence that waits
  are short now.
- **The run is long for its size.** K4's one day ran in 2 min (39 fields/s). The week
  ran 36 min (15 fields/s). That fits ECMWF's note that ERA5 complete comes from tape
  (D128), with a longer retrieval for 7 dates than for 1. One request doesn't say how
  the run time scales.

## 3. The plan for the rest of 2023 (D139a)

- **71 requests in all.** 59 of t, q, u, v, each at most 7 days and never across a month
  end (one tape a month). That is 7, 7, 7, 7, 3 days for a 31-day month, 6 × 5 for a
  30-day month and 4 × 7 for February, at most 32,396 fields (about 44 MB) each. Plus 12
  of z and lnsp, a month each (806 fields for 31 days), the size Riley approved on
  2026-12-11. The earlier session's draft had one request for a whole year of z and lnsp.
  This session's review found a year was never approved, so it was dropped before that
  request was planned.
- **One request at a time.** `scripts/k11_ml_paranal.sh` plans the next request only when
  no K11 request is open: the probe first, then month by month z and lnsp, then that
  month's weeks by date. It stops for a person at any K11 request that ends anywhere but
  `ingested` or `raw_deleted`. It ingests only while every verified request in the
  manifest is K11's.
- **Checked running:** the second request, `ml/paranal@vars-z-lnsp/2023-01` (806
  fields), was planned and submitted at 07:57:49–51, 4 s after the probe's ingest, and
  the CDS accepted it into the queue at 07:58:21.

## 4. Estimated finish

There are 70 requests left. Each costs its queue wait, plus its run (about 36 min for a
week, if the probe is typical; shorter for z and lnsp), plus about 3 min to verify and
ingest.

| Queue wait per request | CDS time for the 70 | Finish (if it runs without a stop) |
|---|---|---|
| ~1 min (like the probe) | ~2 days | ~2026-12-20 |
| 3.7 h (K4's shorter wait) | ~12.5 days | ~2026-12-31 |
| 5.2 h (K4's longer wait) | ~17 days | ~2027-01-04 |

My working estimate is **late December to the first days of January 2027**. Riley's "2–3
weeks" is the upper half of that range. Every stop (a reboot, a failure for a person)
adds its own delay until a session restarts the loop.

## 5. How to watch, stop and resume it

The loop runs in tmux session `k11-boxes`, from the detached worktree `/root/wt-K11-run`.
That worktree is at the K11 branch head, because the live checkout lacks the model-level
verify (D137 item 1). It logs to `/root/wt-K11-run/logs/run_boxes_k11.log`.
`docs/ct_runbook.md` §7.1a has the details.

- **Watch:** `tail -f /root/wt-K11-run/logs/run_boxes_k11.log` gives one `k11:` line a
  round, such as `k11={'ingested': 2, 'submitted': 1} of 71`. `pixi run astro status`
  also works, and the ntfy alerts come as usual from `astro-notify`.
- **Stop:** `export PATH=/root/.pixi/bin:$PATH; tmux kill-session -t k11-boxes`. A request
  already at the CDS stays there, and the next start picks it up from the manifest.
- **Resume:** check that `git -C /root/wt-K11-run status --short` is empty, then run
  `tmux new -d -s k11-boxes "cd /root/wt-K11-run && bash scripts/k11_ml_paranal.sh >> /root/wt-K11-run/logs/run_boxes_k11.log 2>&1"`.
  Once this branch has merged, the worktree can move to `origin/dev`
  (`git -C /root/wt-K11-run checkout --detach origin/dev`, then `pixi install --locked`).
- **When it stops by itself:** the log's last `k11:` line says why. It might be a failed
  or refused K11 request (read `astro status` and the request's `last_error`; a CDS
  refusal goes to Riley, not to `retry-failed`), or "plan-box did not add". At the end
  it prints "every K11 request is planned and finished".
- **After a reboot:** see §6, item 4.

## 6. What is uncertain

1. **The exact limit** is somewhere between 32,396 and 74,048 fields. Week-sized requests
   work, and nothing larger is planned.
2. **Queue waits** have ranged from 56 s to 5 h 12 min over three ERA5 complete requests,
   so the finish date is uncertain by about two weeks (§4).
3. **Run time per week:** one sample (36 min). If tape retrieval varies, so does the
   total.
4. **A reboot.** The enabled `astro-boxes.service` then starts from the live checkout,
   which can't verify model levels, while the tmux loop is gone. At most one K11 request
   is open at a time (D139a item 3), so at most one is affected. If it was at the CDS,
   the live loop downloads it, fails it at verify and resubmits it up to 5 times, each
   costing a queue wait. Nothing reaches `/data` that way. The runbook says how to
   recover. Disabling `astro-boxes.service` at boot until K11 ends would remove this
   risk, but it changes a live service, so it's Riley's call.
5. **NAS hangs:** `astro verify` and `astro ingest` have no timeout in the loop, as in
   `run_boxes.sh`. If `/data` hangs during an ingest, the loop waits until it returns.
6. **Whether ERA5 complete shares the one-job slot** is still untested (D137 item 5). The
   gate assumes it does, so the loop never has a second job queued.
7. **The planning estimate** in `configs/era5.yaml` (`request.planning.ml`) still holds
   K4's waits under labels meant for percentiles. With the probe's 56 s and 36 min it
   isn't representative. The final report should re-fit it from K11's 71 requests.

## 7. Still to do (later sessions)

- Let the loop finish. Then check the 71 stores: every 2023 night hour present once, the
  12 z and lnsp stores covering the same days, NaN counts and ranges.
- Delete the raw GRIB in `/staging/grib` (about 2.3 GB) only after that check. Note that
  `astro cleanup-raw` acts on every ingested request in the manifest, not only K11's.
- Write the final report (queue waits, run times and sizes over all 71 requests), and
  re-fit `request.planning.ml`. Its PR finishes K11 and unblocks the levels experiment
  (K10h).
