# F1 live on the CT: the live trials (ticket #70, roadmap F1-21)

Date: 2026-12-05 to 2026-12-06 (UTC). CT 350, checkout `dev`. Decisions: D91 (this item's findings), within D51 and D52.

## Summary

- **Installed and running:** `astro-forecast.timer` (every 15 min), `astro-web` (nginx on port 8350), and the page published by `astro web deploy`. The first tick ran at 23:20 UTC on 2026-12-05.
- **Live trials:** GFS and IFS pass for both boxes (Kongsberg and Paranal). Paranal's first day store was written to `/data`.
  - **MEPS** failed its first three live runs on a check that was too strict. Fixed in PR #151 (D91 item 1). The first run on the fixed code, 2026-12-06 12z, processed all 49 steps. Its log notes the same one-step ground difference, 0.051 m.
  - **ICON-EU** cannot run: DWD closed the open-data tree our adapter reads after 30 Nov 2026. Its replacement serves only the native ICON grid, with no visibility field. Follow-up: ticket #152 (roadmap F1-24).
- **Alerts:** all five fired once and cleared once. The "run failed" alert came from the real MEPS failure and cleared when the fixed code processed MEPS. Riley confirmed that both the start and the clear of the four test alerts reached his phone.
- **Proxy host:** through Riley's Nginx Proxy Manager host, the page loads from the LAN and the tailnet, and is refused from outside.
- **ESO:** pending. The tick's first ESO fetch is due at 17:00 UTC on 2026-12-06, and §4 will be filled in on this PR when it runs.
- **Historical downloads:** unaffected. Their queue was empty, and the forecast doesn't use the CDS.

## 1. Install and deploy

Done on 2026-12-05 at 23:19 UTC, following `docs/ct_runbook.md` §8:

- nginx 1.31.10 (conda-forge) installed with `pixi global` into `/opt/astro-web/pixi`.
- `scripts/install_services.sh` installed `astro-web.service`, `astro-forecast.service` and `astro-forecast.timer`.
- `astro web deploy` copied the checkout's `web/` to `/staging/forecast/site`. `astro-web` and the timer were enabled.
- `astro-web` started without problems in the unprivileged CT, so there was no `226/NAMESPACE` failure.
- The page answers on port 8350 with `cache-control: no-cache` and an ETag on `latest.json`.
- The tick runs on at most two cores (`CPUQuota=200%`, normal priority). Its longest pass so far is 20 min 43 s (the IFS 00z tick), far below `TimeoutStartSec=3h`.

**`systemd-analyze security astro-web`: 8.1 "EXPOSED".**

- The unit has the sandbox D52 item 9 asks for:
  - a throwaway user (`DynamicUser`);
  - a read-only system with `/root` hidden;
  - `/staging` hidden, apart from the two served folders, which are mounted read-only;
  - no new privileges.
- systemd's score also counts settings the unit leaves unset, and these raise it: an empty capability set, a system-call filter, a socket-family list, a namespace ban and the kernel-protection switches.
- nginx on a high port needs none of what they block, so they could be added. Some may not work in an unprivileged LXC, so each must be tried on the CT.
- Follow-up: ticket #153 (roadmap F1-25, small, CT). The score isn't a failure of this item: the page is reachable only through Riley's proxy host, which limits access to the LAN and the tailnet.

## 2. Place heights

Already in `configs/forecast.yaml` (F1-5 reached AWS), so step 2 had nothing to do.

## 3. Live trials

### Ticks

| Tick | Wall time | Notes |
|---|---|---|
| First tick (2026-12-05 23:20) | 16 min 42 s | 3 min 13 s CPU, 5.1 GB peak memory; GFS, IFS 12z, MEPS (failed), both boxes |
| Ticks with nothing new | 34–78 s | Map layers only |
| Catch-up tick (2026-12-06 01:14) | 5 min 28 s | IFS 18z, both boxes |
| GFS 00z tick (2026-12-06 04:00) | 17 min 40 s | 59 s CPU, 389 MB peak; GFS 00z both boxes, downloads 577 s + 423 s one after the other. It overran the 04:15 timer start; systemd started the next tick at 04:18:17, right after it finished, so nothing was skipped. |
| IFS 00z tick (2026-12-06 07:45) | 20 min 43 s | 1 min 52 s CPU, 642 MB peak; IFS 00z both boxes, downloads 604 s + 527 s. The next tick started at 08:06:17, right after; nothing skipped. |
| GFS 06z tick (2026-12-06 09:45) | 11 min 47 s | 1 min 11 s CPU, 391 MB peak; GFS 06z both boxes |
| IFS 06z tick (2026-12-06 12:30) | 4 min 48 s | 1 min 53 s CPU, 645 MB peak; IFS 06z both boxes |
| MEPS 12z tick (2026-12-06 14:30) | 2 min 40 s | 1 min 17 s CPU, **8.5 GB peak memory**, the highest so far; MEPS is the largest download, 1.7 GB, and the CT has 24 GB |

GFS downloads are slow for their size. Each box is 98 requests to NOMADS's grib filter, which cuts each file to the box on the server, paced to at most 1 request a second (NOMADS's limit), so at least 98 s. Most GFS runs took about 280–325 s per box.

**The two 00z runs were slow, for both models:**

- GFS 00z took 423–577 s per box, fetched at 04:00.
- IFS 00z took 527–604 s per box, against 83–122 s for every other IFS run, fetched at 07:45.
- The 06z runs were also fetched in the first tick after they were published, and downloaded at the normal speed. So being first to a fresh run doesn't explain it.
- The cause is unknown. The servers' load at those hours, or Riley's line, are guesses that weren't checked. One night is too few to call it a pattern.
- Either way, a 15-minute tick can run past the next start. systemd then starts the next tick as soon as the long one ends, so no tick is lost.

Map layers: 160 × 160 cells, 13 files, 2,278 kB, built in 23–45 s per tick.

### Runs

| Run | Bytes downloaded | Download | Processing | Derived bytes | Files |
|---|---|---|---|---|---|
| GFS Kongsberg 18z | 23,490,289 | 276.3 s | 18.3 s | 723,716 | 98 |
| GFS Paranal 18z | 1,951,861 | 296.9 s | 16.3 s | 61,005 | 98 |
| IFS Kongsberg 12z | 465,957,886 | 82.9 s | 34.0 s | 254,257 | 17 |
| IFS Paranal 12z | 465,957,886 | 86.6 s | 35.2 s | 23,079 | 17 |
| IFS Kongsberg 18z | 466,982,458 | 122.3 s | 33.9 s | 254,911 | 17 |
| IFS Paranal 18z | 466,982,458 | 98.2 s | 33.4 s | 23,099 | 17 |
| GFS Kongsberg 2026-12-06 00z | 23,140,689 | 576.9 s | 14.2 s | 725,119 | 98 |
| GFS Paranal 2026-12-06 00z | 1,948,909 | 423.1 s | 11.4 s | 60,983 | 98 |
| GFS Kongsberg 2026-12-06 06z | 23,259,289 | 324.1 s | 14.5 s | 726,277 | 98 |
| GFS Paranal 2026-12-06 06z | 1,950,769 | 310.1 s | 10.9 s | 61,249 | 98 |
| IFS Kongsberg 2026-12-06 00z | 466,651,287 | 603.9 s | 35.0 s | 255,836 | 17 |
| IFS Paranal 2026-12-06 00z | 466,651,287 | 526.9 s | 32.7 s | 23,072 | 17 |
| IFS Kongsberg 2026-12-06 06z | 466,431,179 | 90.7 s | 33.6 s | 255,955 | 17 |
| IFS Paranal 2026-12-06 06z | 466,431,179 | 88.9 s | 33.7 s | 23,060 | 17 |
| MEPS Kongsberg 18z | 1,729,402,157 | 102.3 s | failed | — | 52 (raw kept) |
| MEPS Kongsberg 2026-12-06 00z | 1,729,402,157 | 110.7 s | failed (same check; the fixed code reads it) | — | raw kept |
| MEPS Kongsberg 2026-12-06 06z | 1,729,402,157 | 149.5 s | failed (same check) | — | raw kept |
| **MEPS Kongsberg 2026-12-06 12z (fixed code)** | 1,729,402,157 | 108.7 s | 13.5 s | 52,658 | 52 |

- Each processed run's raw files were verified, then deleted (GFS 98/98, IFS 17/17, MEPS 52/52 per the manifest's `forecast_files`).
- The three failed MEPS runs' raw files (5.2 GB on `/staging`) were deleted by the abandon rule (D51) at 14:32, once the newer 12z run was complete.
- **IFS downloads the same global files once per box.** ECMWF's open data has no area subsetting, so each box downloads all 466 MB again. That's about 3.7 GB a day for two boxes and four runs. There's no data cap, so it isn't a failure. Sharing one download across boxes is a possible improvement for F2's wider domain.

### Publishing delay

| Model | Run | First seen (UTC) | Previous tick that missed it | Delay | Settings' expected delay |
|---|---|---|---|---|---|
| MEPS | 2026-12-06 00z | 02:30:36 | 02:15:36 | 2 h 15 min to 2 h 30 min (failed on the old code; it was read without error by the fixed code from its kept files) | 4.1 h |
| MEPS | 2026-12-06 06z | 08:30:36 | 08:15:36 | 2 h 15 min to 2 h 30 min (failed on the old code) | 4.1 h |
| MEPS | 2026-12-06 12z | 14:30:36 | 14:15:36 | 2 h 15 min to 2 h 30 min (processed) | 4.1 h |
| GFS | 2026-12-06 00z | 04:00:36 | 03:45:18 | 3 h 45 min to 4 h | 3.6 h |
| GFS | 2026-12-06 06z | 09:45:36 | 09:30:36 | 3 h 30 min to 3 h 45 min | 3.6 h |
| IFS | 2026-12-06 00z | 07:45:36 | 07:30:35 | 7 h 30 min to 7 h 45 min | 7.6 h |
| IFS | 2026-12-06 06z | 12:30:36 | 12:15:36 | 6 h 15 min to 6 h 30 min | 7.6 h |

The settings' delay only sets when a run counts as expected and, with the late margin, when it's reported late. The tick looks for new runs on every pass, so MEPS was picked up before its 4.1 h.

Every delay is from `forecast_runs.first_seen_at − run_time`, at the timer's 15-minute resolution. The first tick's runs don't count: they were already out when the timer started. The IFS 18z time doesn't count either, because the timer was stopped for the no-tick alert test.

## 4. ESO fetch

Pending: the tick runs C8's fetcher at 17:00 UTC (`eso.fetch_time_utc`). The first fetch is for the night of Paranal's first stored day, 2026-12-05.

## 5. Proxy host

- Riley added the host in Nginx Proxy Manager, pointed at the CT on port 8350, using the wizard `/root/astro-npm-wizard.sh`.
  - The first try gave 502 Bad Gateway because the host pointed at port 81 (NPM's own admin port). It was fixed to 8350.
- **LAN:** the page loads (200, `cache-control: no-cache`, ETag). The access log shows requests arriving from NPM's address.
- **Tailnet:** with the phone's Wi-Fi off and Tailscale on, the page loads (Riley, 2026-12-06).
- **Outside:** with Wi-Fi off and Tailscale off, the page is refused (Riley, 2026-12-06). This was tested from one phone on mobile data only, not from a scan of the outside address.

## 6. Alerts

| Alert | How it was triggered | Started (UTC) | Cleared (UTC) |
|---|---|---|---|
| Disk low | A tick with a settings copy asking for 200 GB free on `/staging` | 2026-12-05 23:40:38 | 23:45:11 (next timer tick, normal settings) |
| Model stale (6 alerts, one per model and box) | A tick with a settings copy setting the stale limit to 0.1 h | 23:47:56 | 23:48:52 |
| Page not served | `astro-web` stopped during a tick | 23:48:51 | 2026-12-06 00:01:18 |
| No tick for 1 h | `astro-forecast.timer` stopped at 00:01:36 | 01:02:31 (watcher) | 01:22:32 (timer restarted 01:14:23) |
| Run failed | The real MEPS 18z failure | 2026-12-05 23:20:28 | 2026-12-06 14:33:14 (MEPS 12z passed on the fixed code) |

- **Riley's phone:** Riley confirmed (2026-12-06) that each test alert arrived when it started and again when it cleared. The run-failed alert (start 23:20:28, clear 14:33:14) is to be confirmed in the PR.
- **Cosmetic findings (no ticket):**
  - The stale message rounds a 0.1 h limit to "0 h".
  - The stale clear says "has a complete run again (none yet)" when only the limit changed back.
- **Coming:** ICON-EU's stale alert is real and will fire at the 24 h limit (about 23:20 UTC on 2026-12-06), and stay on until ticket #152 lands.

## 7. Historical downloads

- **Queue:** the historical download queue was already empty when F1 went live, after K2 finished (678 requests ingested, 180 cancelled, 1 measured). `astro-boxes` ran one pass at 23:19:59, found nothing to do, and exited normally.
- **CDS gate (D39):** the forecast never touches the CDS: no forecast module imports the CDS client. No CDS request was sent during the trials.
- **Workers:** the tick is one process, with no worker pool, capped at two cores by its unit. With `astro-boxes` idle, the total stayed well under the limit of 5 worker processes.
- **Uncertain:** this didn't test the two tracks running at full load together. The heaviest pass so far, the MEPS 12z tick, peaked at 8.5 GB of memory against the CT's 24 GB. A MEPS tick at the same time as a historical ingest is worth watching once the global downloads start.

## What is uncertain

- **Publishing delays are from one day.** Each is to 15 minutes, from one or three runs per model. F1-22's 28 nights will give the spread. The settings' delays (GFS 3.6 h, MEPS 4.1 h, IFS 7.6 h) agree with what was seen. MEPS came earlier, 2 h 15 min to 2 h 30 min, which only means it's never reported late too soon.
- **The slow 00z downloads** (GFS and IFS, 4–6 times the usual time for IFS) have no known cause. If they recur, a long tick delays the next by a few minutes but loses nothing.
- **ICON-EU is untested live.** It will be the first check after ticket #152.
- **The outside check** was one phone on mobile data, without Tailscale. It shows the access list refuses that path. It isn't a scan of every way in.
- **Memory:** the MEPS tick peaked at 8.5 GB. That's fine alone on 24 GB, but it hasn't been tried alongside a historical ingest.
- **The sandbox score** of 8.1 is left for ticket #153.
- **The ESO fetch** ran once, for one night. See §4 for what it shows and doesn't.
- **Cosmetic:** two alert-text slips (§6), no ticket.
