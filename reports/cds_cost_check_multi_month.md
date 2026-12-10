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

ARCHIVE_SECTION
