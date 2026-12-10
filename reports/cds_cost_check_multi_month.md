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

## 2. Raw GRIB archive move

**Status: running** (started 2026-12-10 21:15 UTC in tmux session `k6-archive`, run from
the worktree `/root/wt-K6`, log `/home/astro-seeing/logs/archive_raw.log`, exit code
written to `/root/k6-archive.exit`). The numbers below are from the dry run and the
first 1.5 hours; a follow-up report PR fills in the final counts.

Dry run (`astro archive-raw --dry-run`, 2026-12-10 21:14 UTC), exit 0:

| part | files | GB |
|---|---:|---:|
| 1. ingested: copy, verify, record, check the Zarr store, delete the `/staging` copy | 678 | 43.96 |
| 2. measured (`pl/measure-global`, the global-hour GRIB): copy and verify, `/staging` copy **kept** | 1 | 0.27 |
| 3. other states | 0 | 0 |
| 4. in `/staging/grib` but not in the manifest | 0 | 0 |

- 44.23 GB to copy, under the 45 GB default limit, so no `--max-gb`. Largest file
  0.41 GB (Tibet half-months). `/data/astro/raw-archive` didn't exist before; nothing on
  `/data` is overwritten (write-once, hard-link publish; D64).
- The global-hour measurement GRIB is copied to the archive but its `/staging` copy stays
  (no `--delete-measured`): deleting it is still Riley's call.
- `/staging` before: 45 GB used of 147 GB.

**Speed (measured, the open question in runbook §10):** the run is dominated by
re-decoding each GRIB for the store check (D12), not by the copy. One Paranal
half-month (8 MB) took 101 s to decode and 0.9 s to compare with its store (timed
separately); in the run, Paranal files take ~80–100 s each and Chile months (67 MB)
~130 s each. After 1 h 35 min: 84 of 679 files done, no refusals or failures. The
Tibet half-months (92 files, 0.39 GB each, 35.7 GB in all) and Timau's 240 small files
are still to come, so the whole run should take roughly a day; how long the Tibet files
take is the main unknown.

**Uncertain:** total run time (above); whether any store fails the bit-for-bit check
(none so far; a failure keeps that file's `/staging` copy and makes the exit code 1).
