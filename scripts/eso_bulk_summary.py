"""Summarise ESO's 2021-2025 bulk fetch (roadmap K8, reports/eso_2021_2025.md). Reads only.

Usage:
    python -I scripts/eso_bulk_summary.py <manifest copy> <out.json>

Take the manifest copy first (no sqlite3 CLI on the CT):
    sqlite3.connect("file:<manifest>?mode=ro", uri=True).backup(sqlite3.connect(copy))

Per table it gives: files, bytes, rows, the reader's counts summed from the manifest's
`eso_fetches.counts_json`, months with no rows, each file's SHA-256 checked again against
the manifest, and for every raw column ESO sent: filled and empty fields, months where it
is wholly empty, values <= 0 per year, values above the limits in ABOVE per year, and per
year the median, minimum and maximum. Rows per month and per year, the median time step
between rows (gaps under 10 min) per year, the git commit and the manifest copy's path and
SHA-256 are recorded too.
"""

import csv
import hashlib
import io
import json
import sqlite3
import statistics
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# Values kept by the reader that the report counts (nothing is clipped): column -> limit.
ABOVE = {"MASS Turb Altitude [m]": 30000.0, "Airmass": 3.0}


def _rows(data: bytes) -> tuple[list[str], list[list[str]]]:
    lines = [ln for ln in data.decode("utf-8").splitlines() if ln and not ln.startswith("#")]
    if not lines:
        return [], []
    rd = csv.reader(io.StringIO("\n".join(lines)))
    return next(rd), list(rd)


def summarise(manifest: str) -> dict:
    db = sqlite3.connect(f"file:{manifest}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    recs = db.execute(
        "SELECT * FROM eso_fetches WHERE purpose='bulk' ORDER BY table_key, start_utc"
    ).fetchall()
    out: dict = {}
    for r in recs:
        t = out.setdefault(
            r["table_key"],
            {
                "fetch_ids": [],
                "files": 0,
                "bytes": 0,
                "rows": 0,
                "sha256_ok": 0,
                "sha256_bad": [],
                "fetches_not_first": [],
                "tries_not_one": [],
                "reader": defaultdict(int),
                "typed_columns": defaultdict(lambda: defaultdict(int)),
                "months_no_rows": [],
                "rows_per_month": {},
                "headers": [],
                "raw_columns": {},
                "_values": defaultdict(lambda: defaultdict(list)),
                "_steps": defaultdict(list),
            },
        )
        label = r["label"]
        c = json.loads(r["counts_json"])
        t["fetch_ids"].append(r["id"])
        t["files"] += 1
        t["bytes"] += r["bytes"]
        t["rows"] += c["rows"]
        t["rows_per_month"][label] = c["rows"]
        if c["rows"] == 0:
            t["months_no_rows"].append(label)
        if r["fetch_no"] != 1:
            t["fetches_not_first"].append([label, r["fetch_no"]])
        if r["tries"] != 1:
            t["tries_not_one"].append([label, r["tries"]])
        for k in ("malformed_rows", "bad_times", "duplicate_times", "out_of_order_times"):
            t["reader"][k] += c.get(k, 0)
        for col, cc in c["columns"].items():
            for k, v in cc.items():
                t["typed_columns"][col][k] += v
        data = Path(r["path"]).read_bytes()
        if len(data) == r["bytes"] and hashlib.sha256(data).hexdigest() == r["sha256"]:
            t["sha256_ok"] += 1
        else:
            t["sha256_bad"].append(label)
        header, rows = _rows(data)
        if not header:
            continue
        if header not in t["headers"]:
            t["headers"].append(header)
        year = label[:4]
        filled: dict[str, int] = defaultdict(int)
        prev = None
        for row in rows:
            tm = datetime.fromisoformat(row[0])
            if prev is not None and 0 < (tm - prev).total_seconds() < 600:
                t["_steps"][year].append((tm - prev).total_seconds())
            prev = tm
            for h, v in zip(header[1:], row[1:], strict=True):
                rc = t["raw_columns"].setdefault(
                    h,
                    {
                        "filled": 0,
                        "empty": 0,
                        "nonpositive": 0,
                        "nonpositive_per_year": defaultdict(int),
                        "above_limit_per_year": defaultdict(int),
                        "months_all_empty": [],
                    },
                )
                if v.strip() == "":
                    rc["empty"] += 1
                    continue
                rc["filled"] += 1
                filled[h] += 1
                x = float(v)
                if x <= 0:
                    rc["nonpositive"] += 1
                    rc["nonpositive_per_year"][year] += 1
                if h in ABOVE and x > ABOVE[h]:
                    rc["above_limit_per_year"][year] += 1
                t["_values"][h][year].append(x)
        for h in header[1:]:
            if rows and filled[h] == 0:
                t["raw_columns"][h]["months_all_empty"].append(label)
    for t in out.values():
        t["reader"] = dict(t["reader"])
        t["typed_columns"] = {k: dict(v) for k, v in t["typed_columns"].items()}
        t["always_empty_raw_columns"] = [
            h for h, rc in t["raw_columns"].items() if rc["filled"] == 0
        ]
        rows_per_year: dict[str, int] = defaultdict(int)
        for label, n in t["rows_per_month"].items():
            rows_per_year[label[:4]] += n
        t["rows_per_year"] = dict(rows_per_year)
        for h, rc in t["raw_columns"].items():
            rc["nonpositive_per_year"] = dict(rc["nonpositive_per_year"])
            rc["above_limit_per_year"] = dict(rc["above_limit_per_year"])
            if h in ABOVE:
                rc["above_limit"] = ABOVE[h]
        for h, by_year in t.pop("_values").items():
            t["raw_columns"][h]["per_year_median_min_max"] = {
                y: [statistics.median(v), min(v), max(v)] for y, v in sorted(by_year.items())
            }
        t["median_step_s_per_year"] = {
            y: statistics.median(v) for y, v in sorted(t.pop("_steps").items())
        }
    return out


if __name__ == "__main__":
    res = summarise(sys.argv[1])
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    doc = {
        "provenance": {
            "script": "scripts/eso_bulk_summary.py",
            "git_commit": commit,
            "manifest_copy": sys.argv[1],
            "manifest_copy_sha256": hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest(),
            "fetch_ids": "eso_fetches.id per table, purpose = 'bulk'",
        },
        "tables": res,
    }
    Path(sys.argv[2]).write_text(json.dumps(doc, indent=1) + "\n")
    for name, t in res.items():
        print(name, t["files"], t["rows"], t["bytes"], t["sha256_ok"], t["months_no_rows"])
