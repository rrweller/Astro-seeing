# K6: single-level cost check and the raw GRIB archive move (2026-12-10)

Roadmap item K6. Two parts: the CDS cost check for 3-month single-level requests
(D63, `docs/ct_runbook.md` §9), then moving the kept raw GRIB from `/staging` to the
write-once archive on the NAS (C7's `astro archive-raw`, D64, runbook §10).

## 1. Cost check: passed

Command (submits nothing, uses no CDS job slot; D63 item 8), run 2026-12-10 21:12 UTC:

```bash
pixi run astro cost-check global --kinds sl --start 2023-01-01 --end 2024-12-31 \
    --months 3 --out reports/cds_cost_check_multi_month.json
```

| request | real fields | named (product) | CDS cost | limit | CDS counts |
|---|---:|---:|---:|---:|---|
| sl/global/2023-01_2023-03 | 36,720 | 37,944 | 36,720 | 121,000 | real |
| sl/global/2023-04_2023-06 | 37,128 | 37,944 | 37,128 | 121,000 | real |
| sl/global/2023-07_2023-09 | 37,536 | 37,944 | 37,536 | 121,000 | real |
| sl/global/2023-10_2023-12 | 37,536 | 37,944 | 37,536 | 121,000 | real |
| sl/global/2024-01_2024-03 | 37,128 | 37,944 | 37,128 | 121,000 | real |
| sl/global/2024-04_2024-06 | 37,128 | 37,944 | 37,128 | 121,000 | real |
| sl/global/2024-07_2024-09 | 37,536 | 37,944 | 37,536 | 121,000 | real |
| sl/global/2024-10_2024-12 | 37,536 | 37,944 | 37,536 | 121,000 | real |

- Exit code 0 (from the console; the JSON doesn't store it, but none of the exit-1 conditions appears in it); every estimate read, in the `{id: size, cost, limit}` shape seen before.
- **Verdict: the CDS counts only the real dates.** Q1 2023 (90 days) costs 36,720 =
  17 × 24 × 90 and Q1 2024 (91 days, leap year) 37,128, not the 37,944 of the named
  93-day product. 30 and 31 February, 31 April etc. are not charged.
- That is a pass as D63 item 7 defines it, so `request.default_months_per_request.sl`
  is now 3 in `configs/era5.yaml` (Riley, 2026-11-27; D136). Planning still checks the
  limit against the named product (conservative by at most 3 days of fields); a 3-month
  request uses about 31 % of the 121,000 limit.
- The tool's planning estimate for these 8 requests: ~1.3 days of CDS time at one job
  at a time (1.1–1.8 with every queue wait at p10 or p90).

**Uncertain:** this is the cost estimator's answer, not a submitted 3-month request;
the first real one will confirm the job is billed and run the same way. The CDS can
change its costing, so re-run the check before a large campaign.

## 2. Raw GRIB archive move: done

`astro archive-raw`, the archive command built in roadmap C7 (decision D64, runbook §10). Run from the worktree `/root/wt-K6` in tmux
`k6-archive`, 2026-12-10 21:15:46 to 2026-12-11 06:42:01 UTC (**9 h 26 min**), one
process. Log: `/home/astro-seeing/logs/archive_raw.log`. **Exit code 0.**

Dry run before (2026-12-10 21:14 UTC):

| part | files | GB |
|---|---:|---:|
| 1. ingested: copy, verify, record, check the Zarr store, delete the `/staging` copy | 678 | 43.96 |
| 2. measured (`pl/measure-global`, the global-hour GRIB): copy and verify, `/staging` copy **kept** | 1 | 0.27 |
| 3. other states | 0 | 0 |
| 4. in `/staging/grib` but not in the manifest | 0 | 0 |

Result (the run's summary line):

- 679 copied (44.23 GB), each copy's SHA-256 checked against the manifest; 0 already there;
- 678 `/staging` copies deleted, each only after its Zarr store matched the arrays rebuilt
  from the GRIB bit for bit (D12); 0 recovered; 0 refused; 0 failed;
- 1 measurement kept on `/staging`: the global-hour GRIB (`pl__measure-global__2023-06-21.grib`,
  271 MB). It now has a verified copy in the archive too; deleting the `/staging` copy
  stays Riley's call (`--delete-measured`).
- The only log line matching "refus", "error" or "fail" is that summary line ("0 refused,
  0 failed").

After:

- `astro archive-raw --dry-run` (2026-12-11 ~07:00 UTC, exit 0):

  | part | files | GB |
  |---|---:|---:|
  | 1. ingested | **0** | 0.00 |
  | 2. measured | 3 | 0.28 |
  | 3. other states | 0 | 0.00 |
  | 4. not in the manifest | 0 | 0.00 |

  Part 2's 3 measurement files are the global-hour GRIB plus the two model-level test
  files of the model-level test request (roadmap K4)
  (`ml/measure-paranal`, 6.2 MB, and `ml/measure-paranal-zlnsp`, 35 kB, written to
  `/staging` during the run, after its plan was made). They weren't touched; archiving
  them is for a later run.
- `/staging` (`df -h`, GiB): 45G used before, **1.9G** at ~07:00 UTC after the run (of
  147G); `/staging/grib` holds only the 3 measurement files. Other sessions write there
  too, so later readings differ.
- `/data/astro/raw-archive`: 42 GiB (44.23 GB) in `era5/<kind>/<region>/<period>.grib`.
  Nothing on `/data` was overwritten or deleted (the directory was new).

**Speed** (the open question in runbook §10). The time between consecutive "copied"
lines covers one file's copy plus the previous file's store check, so these are rough:

| group | files | total | median per file |
|---|---:|---:|---:|
| pl/timau (every 4th day) | 240 | 3.15 h | 47 s |
| pl/chile (months, 67 MB) | 84 | 2.17 h | 107 s |
| pl/tibet (half-months, 390 MB) | 92 | 1.83 h | 80 s |
| pl/paranal (half-months, 8 MB) | 44 | 1.12 h | 93 s |
| pl TMT boxes (Mauna Kea, San Pedro Mártir) | 48 | 0.72 h | 53 s |
| everything else: all sl and static files, pl Haikou and Rongcheng, smoke tests, the measurement | 171 | 0.45 h | ≤ 41 s |

Re-decoding the GRIB for the store check dominates, and its cost follows the number of
GRIB messages, not the file size: an 8 MB Paranal half-month (52,200 messages) took
101 s to decode and 0.9 s to compare with its store (timed separately), and a 390 MB
Tibet half-month (44,544 messages) about 80 s (message counts from eccodes'
`codes_count_in_file` on the archived copies). The copy itself (~110 MB/s to the NAS)
is minor. As a planning figure: about **2 ms per GRIB message** checked.

**Uncertain:** the timings above are per-interval, not per-file instrumentation, and the
2 ms per message figure rests on one separately timed decode plus those intervals, so
treat it as ±30 %. The CT was shared during the run with other sessions (the model-level
test request K4, the ESO download K8, the Timau terrain work K10b) and the live
forecast.
