# CT runbook: commands to run on CT 350

These are the steps from phase 1 that need the real machine (`/data`, `/staging`,
CDS credentials). Claude Code on the CT runs them (see `docs/handoff_ct.md`);
only the credential steps need Riley. Run them in order, as the normal user, in
`tmux` for anything long. Every command is safe to re-run: nothing under `/data` is deleted or
overwritten.

Paths below assume the repo is cloned at `~/astro-seeing`. If it lives
elsewhere, change `WorkingDirectory=` in `scripts/systemd/*.service` too.

## 0. Get the code

The bootstrap is merged into `main`. Day-to-day work happens on the `dev`
branch; `main` only receives checkpoints that Riley approves.

```bash
git clone https://github.com/rrweller/Astro-seeing ~/astro-seeing
cd ~/astro-seeing
git switch dev 2>/dev/null || { git switch -c dev && git push -u origin dev; }
```

**Updating the CT's checkout** (`/home/astro-seeing`; the services run from it):

```bash
cd /home/astro-seeing
git status --porcelain                  # must be empty
git pull --ff-only origin dev
pixi --version                          # at least the version in .github/workflows/tests.yml (0.85.0 on 2026-12-05)
pixi install --locked                   # refuses if pixi.lock and pixi.toml disagree
git status --porcelain                  # still empty: pixi.lock unchanged
systemctl restart astro-notify
```

- **An older pixi than the one that wrote `pixi.lock`** doesn't accept the lockfile. Then `pixi run` re-solves the environment and rewrites `pixi.lock` without asking (seen on 2026-12-05 with 0.81.0 against a 0.85.0 lockfile). To recover: `git checkout -- pixi.lock`, `pixi self-update --version <the check's version>`, `pixi install --locked`.
- **If the pull changes `scripts/run_boxes.sh`,** stop `astro-boxes` first and start it after: bash reads a script while running it.
- **Running the tests on the CT:** `pixi run test --basetemp=/root/pytest-basetemp`, then `rm -rf /root/pytest-basetemp`. `/tmp` here is a 16 GB in-memory filesystem, under the 20 GB free that the forecast tick insists on before a run, so with pytest's default temp folder 22 forecast tests fail (2026-12-05). The full suite takes about 26 minutes on the CT.
- **Back up the manifest first** when the pull changes `src/astroseeing/manifest.py` (SQLite backup API into `~/.local/state/astro-backups/`), because the services upgrade its schema when they open it.

## 1. Bootstrap (about 5 minutes)

```bash
command -v pixi || { curl -fsSL https://pixi.sh/install.sh | sh; exec $SHELL -l; }
cd ~/astro-seeing
sudo mkdir -p /staging && sudo chown "$USER": /staging   # only if /staging isn't writable yet
bash scripts/ct_bootstrap.sh 2>&1 | tee logs/bootstrap.log
```

What it checks: `pixi install --locked`; creates any missing
`/data/astro/{static,terrain,era5/{pl,sl,static},validation,derived,products,manifest-exports}`,
`/staging/{grib,tmp}` and `~/.local/state/astro`; prints each path's
filesystem type and refuses a state directory on NFS; checks that `~/.cdsapirc`
exists with mode 600 (without printing it); downloads the DE440s ephemeris
(checksum-verified); runs `ruff` and the full test suite (97 tests, about 2 min).

**Expected:** `/data/astro` shows `nfs4`, `~/.local/state/astro` shows a local
filesystem, and the last lines say `97 passed`. Send me `logs/bootstrap.log` if
not.

## 2. Papers and Haslebacher's code (about 5 minutes)

```bash
pixi run python scripts/fetch_papers.py 2>&1 | tee logs/fetch_papers.log
bash scripts/clone_haslebacher.sh
```

`papers/INDEX.md` lists each file with its page count and SHA-256. The Bi et al.
PDF (MDPI) was blocked from the cloud container, so check that it downloaded
here; if MDPI refuses it again, save it from a browser as
`papers/bi2023_remotesensing.pdf` and re-run the script to index it. Add Racine
2005 and the García-Lorenzo corrigendum by hand if you can get them.

## 3. CDS smoke test (phase 1 step 2; minutes to hours, depending on the queue)

Prerequisites (only you can do these): `~/.cdsapirc` with
`url: https://cds.climate.copernicus.eu/api` and `key: <token>`, `chmod 600`,
and the licences accepted on the ERA5 pressure-levels, single-levels and
complete dataset pages.

```bash
tmux new -s smoke
cd ~/astro-seeing
pixi run astro cds-smoke-test 2>&1 | tee logs/cds_smoke_test.log
```

It requests **one hour** (2023-06-21 00 UTC) of pressure levels (29 levels × 5
variables) and single levels (17 variables) for a 5×5-point box at Paranal, in
GRIB, through the manifest. It records queue time, processing time, file size and
throughput, verifies both files, and asks the CDS what one *global day* of each
dataset would cost (no download). Output: `reports/cds_smoke_test.json`.

- Exit code 2 plus `"authentication": {"ok": false}` in the report means a token
  or licence problem: that's an [ASK] for me to raise with you.
- Commit the report (`git add reports/cds_smoke_test.json && git commit -m "CDS smoke test"`)
  or send it to me; the phase 1 plan's volume and time numbers get updated from it.

## 4. After the smoke test: a first validation box

Validation boxes use one request per month (decision D16; `plan-box` defaults to
`month`). Check the smoke test's cost estimates first. Example:

```bash
pixi run astro plan-box --region paranal --lat -24.63 --lon -70.40 \
    --start 2023-06-01 --end 2023-06-30 --kinds pl,sl,static
pixi run astro status
pixi run astro download                    # one CDS job at a time (D39); resumable; Ctrl-C is safe
pixi run astro verify
pixi run astro ingest
pixi run astro cleanup-raw                  # deletes staging GRIB only after re-verifying the store
```

## 5. Long runs as systemd user services (optional, for later)

```bash
mkdir -p ~/.config/systemd/user
cp scripts/systemd/*.service scripts/systemd/*.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now astro-manifest-export.timer    # nightly manifest copy to /data
systemctl --user start astro-download@download.service         # resumable download loop
journalctl --user -u astro-download@download -f
sudo loginctl enable-linger "$USER"   # keep user services running after logout
```

## 6. Validation areas, holds and notifications (added 2026-09-27)

On this CT everything runs as root from `/home/astro-seeing`; pixi and tmux are in
`/root/.pixi/bin` (add it to `PATH` in non-interactive shells).

```bash
# Plan downloads for an area in configs/validation_areas.yaml (prints fields and CDS time)
pixi run astro plan-area chile --start 2021-01-01 --end 2025-12-31 --kinds pl --hours night
pixi run astro plan-area timau --start 2002-01-01 --end 2021-12-31 --kinds pl \
    --variables z,t,u,v --levels 37 --day-step 4

# Pause, resume or drop planned requests by key prefix (kind/region/period)
pixi run astro hold pl/paranal/202
pixi run astro release pl/paranal/202
pixi run astro cancel pl/paranal/202 --reason "superseded by the Chile area"

# Long-running loops: on CT 350 these run as system services (D32):
#   bash scripts/install_services.sh; systemctl status astro-boxes astro-notify
# or by hand in tmux:
tmux new -d -s boxes  'bash scripts/run_boxes.sh 2>&1 | tee -a logs/run_boxes.log'
tmux new -d -s notify 'pixi run astro notify-watch 2>&1 | tee -a logs/notify_watch.log'
pixi run astro notify "test message"   # one-off; topic URL in ~/.config/astro/notify.env
```

The watcher sends ntfy messages on finish, on problems (failures, 3 h without
progress, the download loop stopped, NAS not answering) and a daily summary at
06:00 UTC. Its memory is `~/.local/state/astro/notify_state.json`.

## 7. A one-off CDS measurement (global hour; ticket #10, D50)

A measurement request is downloaded under the CDS gate (one job at a time, D39) and
verified like any request, then ends in the state `measured`. It is never ingested, so
it never raises a "refused" alert, and nothing is written under `/data`. Its timings
are in the manifest like any request's (`submitted_at`, `cds_started_at`,
`cds_finished_at`, and the file row's `size` and `download_seconds`). The raw GRIB stays
in `/staging/grib`; nothing deletes it automatically, because it has no ingest.

The downloader submits planned requests in the order they were added, so a new
measurement waits behind everything already planned. To give it its turn, hold the
other planned requests, then release exactly those afterwards (Riley, 2026-11-12: no
queue-order code). Holds are taken by request id with the download loop stopped,
and only those ids are released afterwards. The job already at the CDS, if any,
finishes first.

```bash
cd /home/astro-seeing && export PATH=/root/.pixi/bin:$PATH

# 1. Plan it: one global hour, 29 levels x z,t,u,v,cc = 145 fields (~300 MB)
pixi run astro plan-measure --kind pl --date 2023-06-21 --hours 0

# 2. The TMT release timer releases the TMT holds once no Chile subset request is
#    *planned*, so holding the Chile subset would trigger it. Stop it for the test.
systemctl is-active astro-release-tmt.timer && systemctl stop astro-release-tmt.timer

# 3. Stop the download loop and wait until no `astro download` runs. The downloader
#    submits to the CDS first and records the job after; a hold landing in between
#    would leave that job unrecorded (Copilot review of PR #32).
systemctl stop astro-boxes
while pgrep -f "astro download" >/dev/null; do sleep 10; done

# 4. Hold everything else that is planned, by request id, and save exactly those ids
pixi run -q python - <<'PY'
import json
from pathlib import Path

from astroseeing.manifest import Manifest
from astroseeing.paths import Paths

saved = Path("logs/held_for_measure.json")
if saved.exists():
    raise SystemExit(f"{saved} exists: release that earlier hold (step 6) first")
m = Manifest(Paths.from_env().manifest)
ids = [r.id for r in m.by_state("planned") if r.purpose != "measure"]
for i in ids:
    m.transition(i, ["planned"], "held", detail="held for a measurement (runbook 7)")
saved.write_text(json.dumps(ids))
print(f"held {len(ids)} requests; ids in {saved}")
PY

# 5. Start the loop: it submits the measurement next. Wait until `astro status`
#    shows it `measured`.
systemctl start astro-boxes
pixi run astro status

# 6. Release exactly the ids step 4 held (only those still held; other holds stay),
#    then make sure the loop runs and restart the timer if step 2 stopped it
pixi run -q python - <<'PY'
import datetime as dt
import json
from pathlib import Path

from astroseeing.manifest import Manifest
from astroseeing.paths import Paths

saved = Path("logs/held_for_measure.json")
m = Manifest(Paths.from_env().manifest)
n = 0
for i in json.loads(saved.read_text()):
    if m.get(i).state == "held":
        m.transition(i, ["held"], "planned", detail="released after a measurement (runbook 7)")
        n += 1
saved.rename(saved.with_name(f"held_for_measure.done-{dt.datetime.now(dt.UTC):%Y%m%dT%H%M%SZ}.json"))
print(f"released {n} requests")
PY
systemctl is-active --quiet astro-boxes || systemctl start astro-boxes
systemctl start astro-release-tmt.timer   # only if step 2 stopped it

# 7. Read the timings for ticket #11
pixi run -q python - <<'PY'
from astroseeing.manifest import Manifest
from astroseeing.paths import Paths

m = Manifest(Paths.from_env().manifest)
for r in m.conn.execute(
    "SELECT r.key, r.state, r.submitted_at, r.cds_started_at, r.cds_finished_at,"
    " f.size, f.download_seconds FROM requests r LEFT JOIN files f ON f.request_id = r.id"
    " WHERE r.purpose = 'measure'"
):
    print(dict(r))
PY
```

While only held requests remain, `run_boxes.sh` exits and the watcher may send
"Finished (N on hold)"; that is expected. Once the timings are recorded, the raw file
can be deleted by hand from `/staging/grib`.

### 7.1 The model-level test request (ERA5 complete; roadmap K4, ticket #16, D128)

The same steps 2–7, with step 1 replaced by the commands below. ERA5 complete comes from
ECMWF's MARS tape archive through the CDS API: ECMWF says to "expect several hours to
several days" per request. Its request is MARS-style (`param`, `levelist`, `date`,
`time`, `grid`, `area`), following ECMWF's example script for ERA5 complete; the CDS's
cost estimator fails for this dataset, so the first real submission is the test of the
format. If the CDS rejects it, stop and report on #16; don't try variants (each
rejection costs at least an hour's backoff under the one-job gate, D39).

z and lnsp exist on model level 1 only, so they are a second, small request. Plan it
only after the first one has ended `measured`, so a format problem costs one rejection,
not two.

```bash
# 1a. t, q, u, v on model levels 49-137 over the 5x5 Paranal box, the 13 night hours
#     of D59 (00-11 and 23 UTC): 4 x 89 x 13 = 4,628 fields
pixi run astro plan-measure --kind ml --date 2023-06-21 \
  --hours 0,1,2,3,4,5,6,7,8,9,10,11,23 --area=-24.25,-71,-25.25,-70 --label paranal

# 1b. Only once 1a is `measured`: z and lnsp on model level 1, the same hours (26 fields)
pixi run astro plan-measure --kind ml --date 2023-06-21 \
  --hours 0,1,2,3,4,5,6,7,8,9,10,11,23 --area=-24.25,-71,-25.25,-70 \
  --variables z,lnsp --levels 1 --label paranal-zlnsp
```

The box is the smoke test's `Area.around(-24.63, -70.40, 2)`. In step 7, the keys are
`ml/measure-paranal/2023-06-21` and `ml/measure-paranal-zlnsp/2023-06-21`. Also note
whether the job waited behind, or alongside, a pressure- or single-level job (whether
ERA5 complete shares the one-job slot is one of #16's questions; the gate assumes it
does).

**Ran on 2026-12-10/11 (D137, `reports/k4_model_level_test.md`):** both requests were
accepted and verified (waits 5 h 12 min and 3 h 40 min, runs 2 min (request 1a) and 14 s (1b),
1,350 bytes a field). Until the live checkout has C26's model-level verify (it can't be
pulled before F1's run ends, D92 item 7), run step 5's loop from a worktree of `dev`
instead of starting `astro-boxes` (a template; K4 used session `k4-boxes` and `logs/run_boxes_k4.log`):
`tmux new -d -s ml-boxes "cd <worktree> && bash scripts/run_boxes.sh >> <worktree>/logs/run_boxes_ml.log 2>&1"`.

### 7.1a The model-level download for the Paranal box, 2023 (roadmap K11, D139, D139a)

Bulk model-level requests are planned with `plan-box --kinds ml` (t, q, u, v on levels
49–137 by default; z and lnsp only with `--levels 1`, stored as `<region>@vars-z-lnsp`).
The CDS refused a whole month of the box (143,468 fields) and a half-month (74,048) at
submission ("cost limits exceeded"); a day (4,628, K4) was accepted. Riley approved
week-sized requests, so `request.max_fields.ml` is a 32,400-field planning cap that
splits each month into chunks of at most 7 days (7, 7, 7, 7, 3 for a 31-day month;
6 × 5 for a 30-day month; 4 × 7 for February): 59 requests of t, q, u, v for 2023, plus
12 of z and lnsp, a month each (806 fields for a 31-day month). No model-level request
crosses a month end (one tape a month). By hand, one chunk:

```bash
pixi run astro plan-box --region paranal --lat -24.63 --lon -70.40 --kinds ml \
  --hours 0,1,2,3,4,5,6,7,8,9,10,11,23 --start 2023-01-01 --end 2023-01-07
```

**The loop** is `scripts/k11_ml_paranal.sh`. It plans one request at a time, and only
when no K11 request is open: first the probe week (`ml/paranal/2023-01-01_2023-01-07`),
nothing more until the probe is ingested, then month by month z and lnsp for the month
and that month's weeks in date order: 71 requests. It stops at any K11 request that ends
anywhere but `ingested` or `raw_deleted` (a refusal is Riley's question, not something to
retry; it runs no `retry-failed`), runs `astro ingest` only while every
`verified` request in the manifest is K11's, and runs no `cleanup-raw`. It runs from a
clean worktree at the K11 code (until the live checkout has C26's model-level verify,
as in 7.1), in tmux, with the same manifest and the same gate:

```bash
export PATH=/root/.pixi/bin:$PATH
git -C /root/wt-K11-run status --short          # must be empty
tmux new -d -s k11-boxes "cd /root/wt-K11-run && bash scripts/k11_ml_paranal.sh \
  >> /root/wt-K11-run/logs/run_boxes_k11.log 2>&1"
```

- **Watch:** `tail -f /root/wt-K11-run/logs/run_boxes_k11.log` (one `k11:` line a round,
  with the counts so far, "of 71"); `pixi run astro status`; the ntfy alerts as usual.
- **Stop:** `tmux kill-session -t k11-boxes`. A request at the CDS stays there; the next
  start picks it up from the manifest.
- **Resume:** the same `tmux new` line; it carries on from the manifest.
- **After a reboot** the tmux loop is gone, and the enabled `astro-boxes.service` starts
  from the live checkout, which can't verify model-level fields. At most one K11 request
  is open at a time, so at most one is affected: if it was submitted or downloaded, the
  live loop downloads it, fails it at verify and retries it up to 5 times. Check
  `astro status` after a reboot; restart the K11 loop as above. If a K11 request is
  `failed` with a verify error about level types, it is that, not a CDS refusal: run
  `pixi run astro retry-failed --max-attempts 10` from `/root/wt-K11-run` once (only when
  no other request is failed), then start the loop.

Stores: `/data/astro/era5/ml/paranal/<period>.zarr`, one per request (grid layout, 5 × 5,
all 13 hours; `level` holds model-level numbers, 49 = the top of the set, 137 = the
lowest) and `/data/astro/era5/ml/paranal@vars-z-lnsp/<month>.zarr`. The raw GRIB
stays in `/staging/grib` (about 44 MB a week) until K11's final check.

### 7.2 A global request: the first pilot request (roadmap K7, D55 item 8, D138)

`plan-area` takes validation areas only, so the global pressure-level request for
2023-06-01 to 06-16 (55,680 fields, ~104 GB, under the 60,000 limit) was planned with the
library planner (`plan_requests("pl", "global", ..., area=None, granularity="month")`;
key `pl/global/2023-06-01_2023-06-16`). While the live checkout lags `dev` (D92 item 7),
run the loop from a worktree, as in 7.1.

Ingest stores a global request as a `global-cells` store
(`/data/astro/era5/pl/global/<period>.zarr`): only the land + 1 km buffer cells of
`static/landmask/era5_0p25_cells_v1.zarr` (366,604 of 1,038,240), with values NaN where the
night rule (Sun below −12° at some minute of the hour's window) drops them, every drop
counted in the store's `qc`. It reads, writes and reads back one variable for one day at a
time (~1 GB at 29 levels), so memory stays at a few GB. `astro cleanup-raw` compares the store
with the GRIB the same way, slice by slice, before deleting the raw file.

```bash
pixi run astro verify          # ~7 ms a global field to decode
pixi run astro ingest          # writes the store, checks every slice, renames, checks again
pixi run astro cleanup-raw     # re-checks the store against the GRIB, then deletes the GRIB
```

**Ran on 2026-12-11 (K7, `reports/k7_pilot_request.md`):** queue wait 1.0 h, run 1 h 27 min
(10.6 fields/s), download 2 h 29 min (11.6 MB/s) plus 15 min of checksum, verify 40 min,
ingest 1 h 16 min (peak 3.7 GB of memory), store 12.4 GB. `astro ingest` and `astro cleanup-raw` handle every
request in the state they look for, so while a global request waits for them, don't run either from another loop
by accident (for example a second `run_boxes.sh`).


## 8. Forecast page: web server, tick timer and deploy (F1-13, ticket #62; D52, D83)

The page is served by nginx (conda-forge) on LAN port 8350, as a throwaway systemd
user that can only read `/staging/forecast/site/` and `/staging/forecast/products/`.
The site is a copy of a commit's `web/` made by `astro web deploy`, never the checkout,
so switching branches here can't change the live page. The tick runs every 15 min from
`astro-forecast.timer`, on at most two cores at normal priority.

Install (as root, repo at `/home/astro-seeing`; F1-21 does this with the live checks):

```bash
cd /home/astro-seeing
# 1. nginx, outside /root so the web server's dynamic user can run it (D83)
PIXI_HOME=/opt/astro-web/pixi pixi global install "nginx==1.31.10"
/opt/astro-web/pixi/bin/nginx -v
# 2. Units (installed, not enabled), /etc/astro-web/nginx.conf, the two served folders
bash scripts/install_services.sh
# 3. Put the page live, then start the web server (it starts again at boot)
pixi run astro web deploy
systemctl enable --now astro-web.service
curl -sI http://127.0.0.1:8350/forecast/ | head -n 1        # HTTP/1.1 200 OK
curl -sI http://127.0.0.1:8350/data/latest.json | grep -i cache-control   # no-cache (after a tick)
# 4. The tick every 15 min, once the forecast is meant to run unattended
systemctl enable --now astro-forecast.timer
systemctl list-timers astro-forecast.timer
```

Day to day:

```bash
pixi run astro web deploy              # this checkout's committed web/ goes live
pixi run astro web deploy --rollback   # back to the commit before; again to go forward
cat /staging/forecast/site/deploys.jsonl                 # what was live when
journalctl -u astro-web -n 20; tail /var/log/astro-web/access.log
journalctl -u astro-forecast -n 20; tail logs/forecast_tick.log
```

**The 28-night run (F1-22, D92), nights of 2026-12-11 to 2027-01-07 (restarted, D92 item 6);
its rules hold until 18:00 UTC on 2027-01-12:** any manual step on the forecast restarts F1's count (D92 item 2).
Before fast-forwarding the live checkout, run the check in D92 item 2.3. If it says the
pull changes what the tick runs, ask Riley first, because the pull restarts the count. If
it doesn't, pull but skip the update steps' `systemctl restart astro-notify` and any `pixi
self-update`. Either way, log the pull as a comment on ticket #71. Don't restart or
redeploy anything in this section, edit `/staging/forecast/`, run a tick or an ESO fetch
by hand, or switch the checkout's branch. Read-only commands are fine: `astro forecast
status`, and `astro forecast size-report` with `--out` pointing into a worktree.
Until then, CT sessions work in their own `git worktree` of `origin/dev`, with `pixi install
--locked` there, and never check out, branch or commit in `/home/astro-seeing` (pull it only as above)
(D92 item 7: Riley chose the separate copy on 2026-12-10; the rest of this paragraph is the
agent's reading). That includes roadmap status commits: make them in the worktree and push
them from there. A worktree shares the manifest and `/staging`, but has its own `logs/`. So:
- don't run a tick, `astro web deploy` or a Paranal `astro eso fetch`/`eso night` from it.
  Anything D92 item 2 lists counts the same there;
- keep `/staging` well above the tick's 20 GB free-space guard (`staging_min_free_gb`);
- copy the worktree's `logs/` into the live `logs/` before removing the worktree;
- work that needs `astro-boxes` on newer code waits, because the unit runs the live checkout.

Live checks (F1-21): `astro-web` starts (if it fails with `226/NAMESPACE`, the
unprivileged CT can't set up the sandbox: see the next paragraph);
`systemd-analyze security astro-web` for the record; the page and `latest.json` load
through Nginx Proxy Manager; a tick's run time against the timer's 15 min and
`TimeoutStartSec=3h`.

**Sandbox score (F1-25, D130):** `systemd-analyze security astro-web` gives **1.1 OK**
(8.1 EXPOSED before, 2026-12-06). The unit adds no capabilities, a system-call allow
list (`@system-service` less `@privileged` and `@resources`), IPv4/IPv6/Unix sockets
only, no namespaces, its own user namespace, an empty `/dev`, the `ProtectKernel*`,
`ProtectClock`, `ProtectControlGroups` and `ProtectHostname` switches, a private
`/proc`, and `UMask=0077`. The CT refused none of them. `tests/test_service_units.py`
fails if the offline score goes above 2.0. Because of the system-call list, an
`nginx.conf` that adds `user`, `worker_rlimit_nofile`, `worker_priority` or
`worker_cpu_affinity` gets "Operation not permitted" errors in `journalctl -u
astro-web` (`SystemCallErrorNumber=EPERM`: the call fails, nginx isn't killed).
Change the unit's `SystemCallFilter` with it.

If the unit stops starting (a rebuilt CT, a new systemd or LXC version; `226/NAMESPACE`
and the like): a setting from this hardening list may be dropped, tried again as in
D130, and the drop recorded in the decision log. The base sandbox of D52 item 9
(`DynamicUser`, `ProtectSystem=strict`, `ProtectHome`, `NoNewPrivileges`, the hidden
`/staging`) is never loosened without asking Riley.

After changing the unit, without the full installer: `install -m 644
scripts/systemd/system/astro-web.service /etc/systemd/system/`, `systemctl
daemon-reload`, `systemctl restart astro-web`, then the two `curl` lines above.

**Riley's step: the Nginx Proxy Manager host** (D52 item 8):

- **Proxy host, Details:** Domain Names: a name in your local DNS scheme; Scheme:
  `http`; Forward Hostname / IP: CT 350's LAN address; Forward Port: `8350`; Cache
  Assets: off (nginx sets the caching itself); Block Common Exploits: on; Websockets
  Support: off.
- **SSL:** your usual certificate for that name; Force SSL: on; HTTP/2 Support: on.
- **Access list** (choose it on the proxy host's Details tab): a new list, e.g.
  "LAN + tailnet". Authorization: no users (no login). Access: Allow your LAN subnet
  (for example `192.168.1.0/24`), Allow `100.64.0.0/10` (the tailnet); NPM denies
  every other address after the Allow lines. Satisfy Any: off; Pass Auth to Upstream:
  off.

## 9. Pricing a plan without submitting it (cost check; D55 item 5, D63)

`astro cost-check` builds the same requests as `plan-area` and asks the CDS cost
estimator (`estimate_costs`) to price each one. It submits nothing, writes nothing to
the manifest and doesn't use the account's one CDS place (D39), so it can run while
the download loop is busy. The name is a validation area or `global` (the cost doesn't
depend on the area).

```bash
# Does the CDS count non-existent dates (30 February, 31 April) in a months x days
# request? 2023 and 2024 in 3-month single-level blocks: 8 estimates, the leap year
# included. Exit 0: every estimate read and under the limit; 1 otherwise.
pixi run astro cost-check global --kinds sl --start 2023-01-01 --end 2024-12-31 \
    --months 3 --out reports/cds_cost_check_multi_month.json
```

Each row shows our two counts next to the CDS's: `real fields` (the real dates, what
verification expects) and `named` (the whole year × month × day product, what planning
checks against the limit). The verdict line says which one the CDS charged.

If it exits 0 with the verdict "counts the non-existent dates" or "counts only the real
dates", the check has passed, and `request.default_months_per_request.sl` stays 3 in
`configs/era5.yaml` (Riley, 2026-11-27; D63 item 7). Any other result goes to Riley
first, and single levels go back to monthly (`--months 1`) until he answers.

**Done 2026-12-10 (K6, D136):** exit 0, "counts only the real dates"
(`reports/cds_cost_check_multi_month.md`). `plan-area` now plans single levels in
3-month blocks unless `--months` asks for fewer (at most
`request.max_months_per_request`: 3 for single levels, 1 for pressure levels). Re-run
the check before a large campaign if the CDS may have changed its costing.

## 10. Moving the kept raw GRIB to the NAS (C7/K6, ticket #100; D55 item 7, D64)

`astro archive-raw` copies the raw GRIB of `ingested` requests from `/staging` to
`/data/astro/raw-archive/era5/<kind>/<region>/<period>.grib`, checks each copy's
SHA-256 against the manifest, records it, checks the request's Zarr store against the
GRIB (as `cleanup-raw` does), and only then deletes the `/staging` copy. A store that
fails the check, or can't be checked, keeps its `/staging` copy (exit code 1). Decoding every GRIB once for
that check takes most of the run: about 2 ms per GRIB message (measured 2026-12-11;
`reports/cds_cost_check_multi_month.md` §2).
Measurement files (state `measured`) are copied too, but their `/staging` copy stays
unless you add `--delete-measured`. No file content on `/data` is ever overwritten or
deleted; the only name it removes there is its own temp name, right after the same
file got its final name by a hard link. It can be stopped (Ctrl-C) and run again at
any time; it carries on where it stopped.

```bash
cd /home/astro-seeing && export PATH=/root/.pixi/bin:$PATH
pixi run astro archive-raw --dry-run              # sizes and the plan; touches nothing
pixi run astro archive-raw --dry-run --files | less   # every file and where it goes
tmux new -s archive 'set -o pipefail; pixi run astro archive-raw 2>&1 | tee -a logs/archive_raw.log; echo "exit code $?"; read'
pixi run astro archive-raw --dry-run              # afterwards: part 1 shows 0 files
df -h /staging
```

Exit codes: 0 done; 1 a file was refused or failed (the log says which; its `/staging`
copy is kept); 2 refused (size limit, no room on the NAS, `/data/astro` missing,
another run active, or the NAS refuses hard links); 3 the NAS stopped answering (run
it again once it answers). The tmux window stays open with the exit code until you
press Enter.

More than 45 GB to copy (for example once the TMT requests are ingested) is refused
until you pass `--max-gb <N>`; the dry run shows the total.

Temp files beside a destination (`.<name>.tmp-<pid>-<random>`), left by a run that
died or hung or by a copy that failed its checksum, are listed on every run and never
deleted by the code. Remove them by hand once no run is active. If the final file
exists and has the same size, the temp name may be a second name of the same file
(a crash right after the hard link); removing it leaves the final file intact.


## 11. TMT site-testing login (K3, ticket #14)

TMT's DIMM/MASS database (sitedata.tmt.org) needs a free account; TMT assigns the
password. Only Riley types it, in his own terminal on the CT:

```bash
cd /home/astro-seeing && bash scripts/tmt_login_wizard.sh   # register, store, check
python3 scripts/tmt_login_check.py                           # check again later
```

The wizard writes `/root/.config/astro/tmt.env` (mode 600, both lines in one rename) as
raw `TMT_USER=` and `TMT_PASSWORD=` lines: everything after the first `=` is the value,
with no shell quoting, so read it with `read_env` in `scripts/tmt_login_check.py`, never
`source` it. The check makes one HTTP Basic-auth request to TMT's data page and prints
only the result and the HTTP status (exit 0 login accepted, 1 refused, 2 no usable file,
a network problem or an unexpected answer). It never follows a redirect, so the login is
only ever sent to that page. Nothing prints, logs or commits the values. Both run with the
system `python3` on purpose (standard library only, no pixi environment needed). Usage terms (D36, re-read 2026-12-11 on
sitedata.tmt.org/usage.html): cite Schöck et al. 2009, PASP 121, 384; emailing TMT about
publications is voluntary.
