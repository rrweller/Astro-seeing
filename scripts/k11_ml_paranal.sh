#!/usr/bin/env bash
# Roadmap K11 (D59 item 2, D139, D139a): download, verify and ingest the model-level
# (ERA5 complete) requests for the Paranal 5 x 5 box, 2023, 13 night hours, under the
# downloader's one-job gate (D39). Resumable: everything lives in the manifest, so it can
# be stopped (Ctrl-C, `tmux kill-session -t k11-boxes`) and started again at any point.
#
# It plans ONE request at a time, and only when no K11 request is open (planned, held,
# submitted, downloaded or verified), so at most one K11 request exists outside the
# finished states at any moment:
#   1. the probe: the first week, ml/paranal/2023-01-01_2023-01-07 (t, q, u, v, levels
#      49-137, 32,396 fields). Nothing else is planned until it is ingested;
#   2. then month by month: z and lnsp on level 1 for the month
#      (ml/paranal@vars-z-lnsp/2023-01, 806 fields), then that month's weeks in date order
#      (plan-box's chunks: at most 7 days, never across a month end): 71 requests in all.
# - Any K11 request that ends anywhere but ingested or raw_deleted (failed, refused, ...)
#   stops the loop for a person: a refusal of the size is Riley's question (#16), not
#   something to retry. It runs no `retry-failed`.
# - `astro ingest` runs only while every verified request in the manifest is K11's, so
#   another session's request is never ingested from here. No `cleanup-raw` here: the raw
#   GRIB stays in /staging/grib until the stores are checked.
# - Run it from a clean worktree at the K11 code, never as astro-boxes.service: the live
#   checkout lacks the model-level verify until it is pulled (D137 item 1, D92 item 7).
#   docs/ct_runbook.md §7.1a has the commands, and what to do after a reboot.
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH=/root/.pixi/bin:$PATH OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
HOURS=0,1,2,3,4,5,6,7,8,9,10,11,23
BOX=(--region paranal --lat -24.63 --lon -70.40 --kinds ml --hours "$HOURS")
ZLNSP=(--variables z,lnsp --levels 1)

k11() {  # k11 <what> [key]: read-only questions about K11's requests in the manifest
  pixi run -q python - "$HOURS" "$@" <<'PY'
import datetime as dt
import sys
from collections import Counter

from astroseeing.config import load_config
from astroseeing.download.requests import Area, plan_requests
from astroseeing.manifest import Manifest
from astroseeing.paths import Paths

hours = tuple(int(h) for h in sys.argv[1].split(","))
what = sys.argv[2]
PROBE = "ml/paranal/2023-01-01_2023-01-07"
OPEN = ("planned", "held", "submitted", "downloaded", "verified")
DONE = ("ingested", "raw_deleted")
m = Manifest(Paths.from_env().manifest)
rows = m.conn.execute(
    "SELECT key, state FROM requests WHERE (key LIKE 'ml/paranal/%' "
    "OR key LIKE 'ml/paranal@vars-z-lnsp/%') AND state <> 'cancelled' ORDER BY id"
).fetchall()
st = {r["key"]: r["state"] for r in rows}


def plan():
    """K11's requests in order, as `astro plan-box` makes them."""
    area = Area.around(-24.63, -70.40, 2, load_config("era5")["grid_deg"])
    year = (dt.date(2023, 1, 1), dt.date(2023, 12, 31))
    weeks = plan_requests("ml", "paranal", *year, area, granularity="month", hours=hours)
    zlnsp = plan_requests(
        "ml", "paranal@vars-z-lnsp", *year, area, granularity="month",
        variables=("geopotential", "logarithm_of_surface_pressure"), levels=(1,),
        hours=hours,
    )  # fmt: skip
    assert weeks[0].key == PROBE and len(zlnsp) == 12, (weeks[0].key, len(zlnsp))
    order = [(weeks[0], "tquv")]  # the probe first
    for z in zlnsp:  # then each month: z and lnsp, then its weeks
        order.append((z, "zlnsp"))
        order += [(w, "tquv") for w in weeks[1:] if w.dates[0].month == z.dates[0].month]
    assert len(order) == 71, len(order)
    return order


if what == "next":  # failed <keys> | wait <keys> | done | <key> <start> <end> <variant>
    failed = [f"{k}:{s}" for k, s in st.items() if s not in OPEN + DONE]
    open_ = [k for k, s in st.items() if s in OPEN]
    if failed:
        print("failed", *failed)
    elif open_:
        print("wait", *open_)
    else:
        todo = [(s, v) for s, v in plan() if s.key not in st]
        if not todo:
            print("done")
        else:
            s, v = todo[0]
            print(s.key, s.dates[0].isoformat(), s.dates[-1].isoformat(), v)
elif what == "has":
    print("yes" if sys.argv[3] in st else "no")
elif what == "ingest_safe":
    v = [r.key for r in m.by_state("verified")]
    print("yes" if v and all(k in st for k in v) else "no")
elif what == "summary":
    print(dict(Counter(st.values())), f"of {len(plan())}")
PY
}

echo "$(date -u +%FT%TZ) k11: started in $(pwd) at $(git rev-parse --short HEAD)"
while true; do
  t0=$(date +%s)
  read -r -a next <<<"$(k11 next)"
  case "${next[0]:-}" in
    failed)
      echo "$(date -u +%FT%TZ) k11: K11 request(s) not finished as expected: ${next[*]:1}; stopping for a person"
      break ;;
    done)
      echo "$(date -u +%FT%TZ) k11: every K11 request is planned and finished"
      break ;;
    wait) ;;
    ml/*)
      key=${next[0]} start=${next[1]:-} end=${next[2]:-} variant=${next[3]:-}
      extra=()
      [[ "$variant" == "zlnsp" ]] && extra=("${ZLNSP[@]}")
      echo "$(date -u +%FT%TZ) k11: planning $key ($start to $end)"
      pixi run astro plan-box "${BOX[@]}" --start "$start" --end "$end" "${extra[@]}"
      if [[ "$(k11 has "$key")" != "yes" ]]; then
        echo "$(date -u +%FT%TZ) k11: plan-box did not add $key; stopping for a person"
        break
      fi ;;
    *)
      echo "$(date -u +%FT%TZ) k11: could not read the manifest (${next[*]:-}); retrying" ;;
  esac
  pixi run astro download --poll 30 --max-hours 0.5; rc_d=$?
  pixi run astro verify; rc_v=$?
  rc_i=skipped
  if [[ "$(k11 ingest_safe)" == "yes" ]]; then
    pixi run astro ingest; rc_i=$?
  fi
  echo "$(date -u +%FT%TZ) k11: download=$rc_d verify=$rc_v ingest=$rc_i k11=$(k11 summary)"
  if (( $(date +%s) - t0 < 300 )); then sleep 600; fi
done
pixi run astro status
echo "$(date -u +%FT%TZ) k11: ended, k11=$(k11 summary)"
