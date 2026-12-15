"""Build the Paranal cloud flag from ESO's stored LHATPRO rows (roadmap K10c, ticket #138,
D122; method in docs/research/paranal-cloud-flag.md, code in astroseeing.experiments.cloudflag).

Usage:
    python -I scripts/cloud_flag_paranal.py <manifest copy> <out.json> [--figures DIR]
        [--write-store]

Take the manifest copy first (no sqlite3 CLI on the CT):
    sqlite3.connect("file:<manifest>?mode=ro", uri=True).backup(sqlite3.connect(copy))

Reads the three radiometer tables' bulk fetches for 2021, 2023 and 2025 (each file's
SHA-256 checked against the manifest by ``eso.read_stored``), flags every hour per
radiometer and year, combines the radiometers, and runs the check on even-numbered
Nights. With ``--dfa`` it also runs Kerber et al.'s method on radiometer 1's
once-a-second rows and builds the reference Riley chose (option 1, D122d). Writes the
JSON summary (and figures). With ``--write-store`` (needs ``--dfa``) it also writes the
nightly and the hourly store once under $ASTRO_DATA_ROOT/validation/cloud-flag/, and
refuses to unless Kerber et al.'s nightly check on even Nights lies in 50-70% (outside
it, Riley decides).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import logging
import sqlite3
import sys
from pathlib import Path

import numpy as np

from astroseeing.download.eso import _record_from_row, read_stored
from astroseeing.experiments import cloudflag as cf
from astroseeing.experiments.scores import ClearCloudyTable
from astroseeing.solar.sun import SunTable, load_ephemeris, solar_altitude_deg

log = logging.getLogger("cloud_flag_paranal")

YEARS = (2021, 2023, 2025)
RADIOMETERS = (1, 2, 3)
LAT, LON = -24.63, -70.40  # configs/sites.yaml haslebacher2022.paranal; configs/eso.yaml
DARK_DEG = -18.0
CHECK_BAND = (0.50, 0.70)
SHIFTS = (-2.0, -1.0, 0.0, 1.0, 2.0)
STORE_NAME = "paranal-lhatpro_2021-2023-2025_v1.zarr"
ESO_CREDIT = (
    "Sky temperature, water vapour and liquid water path: ESO (European Southern "
    "Observatory) ambient-conditions database, LHATPRO radiometers at Paranal, ESO Science "
    "Archive Facility; © ESO, CC BY 4.0. The hourly clear/cloudy flag is computed by this "
    "project from ESO's rows."
)


def _records(db: sqlite3.Connection, radiometer: int, year: int):
    db.row_factory = sqlite3.Row
    return [
        _record_from_row(r)
        for r in db.execute(
            "SELECT * FROM eso_fetches WHERE table_key=? AND purpose='bulk' "
            "AND start_utc >= ? AND start_utc < ? ORDER BY start_utc, fetch_no",
            (f"paranal-lhatpro-{radiometer}", f"{year}-01-01", f"{year + 1}-01-01"),
        )
    ]


def _sun(table: SunTable, times: np.ndarray) -> np.ndarray:
    unix = np.asarray(times, "datetime64[s]").astype(np.int64).astype(float)
    gha, dec = table.at(unix)
    return solar_altitude_deg(LAT, LON, gha, dec)


def _check(hours, labels, **kw) -> dict:
    r = cf.night_check(hours, labels, lon_deg=LON, **kw)
    return {
        "nights": r.nights,
        "clear_nights": r.clear_nights,
        "under_half": r.under_half,
        "share": r.share,
    }


def _concat(rows: list[cf.Rows]) -> cf.Rows:
    return cf.Rows(
        *(np.concatenate([getattr(r, f) for r in rows]) for f in cf.Rows.__dataclass_fields__)
    )


def run(
    manifest: Path, out: Path, figures: Path | None, write_store: bool, dfa: bool = False
) -> int:
    db = sqlite3.connect(f"file:{manifest}?mode=ro", uri=True)
    eph, ts = load_ephemeris()
    summary: dict = {"inputs": {}, "files": {}, "radiometer_years": {}, "coverage": {}, "check": {}}
    flags: dict[tuple[int, int], cf.RadiometerFlag] = {}
    hours_by_year: dict[int, np.ndarray] = {}
    rows_by: dict[tuple[int, int], tuple[cf.Rows, np.ndarray]] = {}  # rows, Sun
    for year in YEARS:
        sun = SunTable.build(
            dt.datetime(year - 1, 12, 31, tzinfo=dt.UTC),
            dt.datetime(year + 1, 1, 2, tzinfo=dt.UTC),
            eph,
            ts,
        )
        hours = np.arange(f"{year}-01-01T00", f"{year + 1}-01-01T00", dtype="datetime64[h]")
        hours = hours.astype("datetime64[s]")
        hours_by_year[year] = hours
        hour_sun = _sun(sun, hours)
        dark = hour_sun < DARK_DEG
        for rid in RADIOMETERS:
            key = f"R{rid}-{year}"
            parts, month_counts = [], {}
            for rec in _records(db, rid, year):
                parsed = read_stored(rec)
                r, counts = cf.rows_from_eso(parsed)
                parts.append(r)
                month = rec.start.strftime("%Y-%m")
                cols = rec.counts.get("columns", {})
                month_counts[month] = {
                    "fetch_id_sha256": rec.sha256,
                    "rows": rec.counts.get("rows"),
                    "empty": {c: v.get("missing", 0) for c, v in cols.items()},
                    "flag_rows": counts,
                }
                summary["inputs"].setdefault(f"paranal-lhatpro-{rid}", []).append(
                    {
                        "path": str(rec.path),
                        "sha256": rec.sha256,
                        "fetch_no": rec.fetch_no,
                        "month": month,
                    }
                )
            summary["files"][key] = month_counts
            rows = _concat(parts) if parts else None
            cov_rows = 0
            if rows is not None and rows.times.size:
                k = np.floor((rows.times - (hours[0] - cf.HALF_HOUR)) / np.timedelta64(3600, "s"))
                k = k.astype(np.int64)
                k = k[(k >= 0) & (k < hours.size)]
                has = np.zeros(hours.size, bool)
                has[k] = True
                cov_rows = int((has & dark).sum())
            summary["coverage"][key] = {
                "dark_hours": int(dark.sum()),
                "dark_hours_with_a_row": cov_rows,
                "share": cov_rows / int(dark.sum()),
            }
            if rows is None or rows.times.size < 1000:
                summary["radiometer_years"][key] = {
                    "flagged": False,
                    "rows": 0 if rows is None else int(rows.times.size),
                }
                continue
            try:
                row_sun = _sun(sun, rows.times)
                rows_by[(rid, year)] = (rows, row_sun)
                f = cf.flag_radiometer(rows, row_sun, hours[0], hours.size, hour_sun, LON)
            except ValueError as e:
                log.warning("%s: no flag: %s", key, e)
                summary["radiometer_years"][key] = {"flagged": False, "error": str(e)}
                continue
            flags[(rid, year)] = f
            labelled_dark = int(((f.labels != cf.NO_DATA) & dark).sum())
            summary["coverage"][key]["dark_hours_labelled"] = labelled_dark
            summary["coverage"][key]["labelled_share"] = labelled_dark / int(dark.sum())
            summary["radiometer_years"][key] = {
                "flagged": True,
                "rows": int(rows.times.size),
                "baseline": {
                    "b_degC_per_mm": f.baseline.b,
                    "sigma_degC": f.baseline.sigma,
                    "nights": int(f.baseline.nights.size),
                    "nights_with_offset": int(np.isfinite(f.baseline.offset).sum()),
                    "offset_degC_min_median_max": [
                        float(np.nanmin(f.baseline.offset)),
                        float(np.nanmedian(f.baseline.offset)),
                        float(np.nanmax(f.baseline.offset)),
                    ],
                },
                "thresholds": {
                    "level_degC": f.thresholds.level,
                    "spread_degC": f.thresholds.spread,
                    "lwp_g_m2": f.lwp_threshold,
                },
                "counts": f.counts,
            }
        summary["coverage"][f"year-{year}"] = {"dark_hours": int(dark.sum())}

    # Combined flag per year, and the check on even-numbered Nights.
    combined: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for year in YEARS:
        hours = hours_by_year[year]
        stack = [
            flags[(r, year)].labels
            if (r, year) in flags
            else np.full(hours.size, cf.NO_DATA, np.int8)
            for r in RADIOMETERS
        ]
        combined[year] = cf.combine(np.stack(stack))
    all_hours = np.concatenate([hours_by_year[y] for y in YEARS])
    all_label = np.concatenate([combined[y][0] for y in YEARS])
    all_reason = np.concatenate([combined[y][1] for y in YEARS])
    names = {
        int(cf.NONE): "none",
        int(cf.AGREE): "agree",
        int(cf.SINGLE): "single",
        int(cf.DISAGREE): "disagree",
    }
    summary["combine_reasons"] = {
        str(y): {names[k]: int((combined[y][1] == k).sum()) for k in names} for y in YEARS
    }
    summary["combine_reasons_night_hours"] = {}
    for y in YEARS:
        night = np.zeros(hours_by_year[y].size, bool)
        for r in RADIOMETERS:
            if (r, y) in flags:
                night |= flags[(r, y)].night
        summary["combine_reasons_night_hours"][str(y)] = {
            names[k]: int(((combined[y][1] == k) & night).sum()) for k in names
        }

    def shifted(shift: float) -> np.ndarray:
        out = []
        for y in YEARS:
            hours = hours_by_year[y]
            stack = [
                flags[(r, y)].labels_at(shift)
                if (r, y) in flags
                else np.full(hours.size, cf.NO_DATA, np.int8)
                for r in RADIOMETERS
            ]
            out.append(cf.combine(np.stack(stack))[0])
        return np.concatenate(out)

    check = summary["check"]
    check["combined_even"] = _check(all_hours, all_label)
    check["combined_even_hours_00_07"] = _check(all_hours, all_label, utc_hours=tuple(range(8)))
    check["combined_even_by_year"] = {
        str(y): _check(hours_by_year[y], combined[y][0]) for y in YEARS
    }
    check["combined_even_shift_degC"] = {f"{s:+.0f}": _check(all_hours, shifted(s)) for s in SHIFTS}
    check["per_radiometer_even"] = {
        f"R{r}-{y}": _check(hours_by_year[y], flags[(r, y)].labels) for (r, y) in sorted(flags)
    }
    share = check["combined_even"]["share"]
    check["band"] = list(CHECK_BAND)
    check["passed"] = share is not None and CHECK_BAND[0] <= share <= CHECK_BAND[1]

    # Liquid water as a second signal: disagreement with the flag on even Nights.
    lwp = {}
    for (r, y), f in sorted(flags.items()):
        even = ~f.odd
        t = ClearCloudyTable.from_labels(cf.as_text(f.lwp[even]), cf.as_text(f.labels[even]))
        both = t.n
        lwp[f"R{r}-{y}"] = {
            "table": t.counts,
            "hours_both_labelled": both,
            "disagreement_rate": (t.counts["false_clear"] + t.counts["missed_clear"]) / both
            if both
            else None,
        }
    summary["lwp_vs_flag_even"] = lwp

    dfa_nights = None
    if dfa:
        dfa_nights = _dfa_nights(db)
        r1 = {
            y: flags[(1, y)].labels
            if (1, y) in flags
            else np.full(hours_by_year[y].size, cf.NO_DATA)
            for y in YEARS
        }
        r1_all = np.concatenate([r1[y] for y in YEARS])
        summary["dfa"] = _dfa_summary(dfa_nights, all_hours, all_label, r1_all)
        reference = _reference(dfa_nights, all_hours, r1_all)
        summary["reference"] = reference["summary"]
        r1_lwp = np.concatenate(
            [
                flags[(1, y)].lwp
                if (1, y) in flags
                else np.full(hours_by_year[y].size, cf.NO_DATA, np.int8)
                for y in YEARS
            ]
        )
        even = ~cf.odd_night(cf.evening_of(all_hours, LON))
        t = ClearCloudyTable.from_labels(
            cf.as_text(r1_lwp[even]), cf.as_text(reference["hourly"][even])
        )
        summary["reference"]["lwp_vs_reference_even"] = {
            "table": t.counts,
            "hours_both_labelled": t.n,
            "disagreement_rate": (t.counts["false_clear"] + t.counts["missed_clear"]) / t.n
            if t.n
            else None,
        }
        summary["irt_files"] = _irt_monthly(dfa_nights)
    out.write_text(json.dumps(summary, indent=1, default=float))
    log.info("check (even Nights, combined): %s", check["combined_even"])
    if figures is not None:
        _figures(figures, flags, rows_by, hours_by_year, combined, check)
    if write_store:
        # Riley's option 1 (2026-12-14, #138, D122d): the main reference is Kerber et
        # al.'s nightly label, so its check gates the store; the hourly flag's own check
        # (failed, 77%) is reported, not gating.
        if not dfa:
            log.error("--write-store needs --dfa: the stores hold Kerber et al.'s labels")
            return 1
        if not summary["reference"]["nightly_check_even"]["passed"]:
            log.error("nightly check outside %s: no store written (Riley decides)", CHECK_BAND)
            return 1
        _write_store(
            flags,
            hours_by_year,
            all_hours,
            all_label,
            all_reason,
            summary,
            manifest,
            dfa_nights,
            reference,
        )
    return 0


#: Kerber et al.'s alpha limit moved for the nightly check's sensitivity (theirs: 0.10).
ALPHA_SHIFTS = (0.05, 0.075, 0.10, 0.15, 0.20)
#: Night reasons as stored (nightly store's ``reference_reason``).
REASON_CODES = {
    "outside": 0,  # no check hour of the Night in the flag's hours
    cf.REF_AGREE: 1,
    cf.REF_DISAGREE: 2,
    cf.REF_NO_DFA: 3,
    cf.REF_FLAG_UNDER_HALF: 4,
}


def _nightly(r: cf.CheckResult) -> dict:
    return {
        "nights": r.nights,
        "clear_nights": r.clear_nights,
        "no_alpha": r.under_half,
        "share": r.share,
        "passed": bool(r.share is not None and CHECK_BAND[0] <= r.share <= CHECK_BAND[1]),
    }


def _reference(dfa_nights: dict, all_hours, r1_all) -> dict:
    """Option 1 (D122d): Kerber et al.'s label per Night, its check on even Nights (with
    the alpha limit moved), and the hourly reference: radiometer 1's flag at 00-08 UTC
    of the Nights where its status agrees with that label."""
    from astroseeing.experiments.dfa import night_label

    labels = {n: night_label(v["alpha"]) for n, v in dfa_nights.items()}
    ref, reason = cf.reference_hours(all_hours, r1_all, labels, LON)
    morning_year = {n: (n + np.timedelta64(1, "D")).astype(object).year for n in labels}
    out: dict = {
        "hourly_flag": "radiometer 1",
        "nightly_check_even": _nightly(cf.nightly_check(labels, "even")),
        "nightly_check_odd": _nightly(cf.nightly_check(labels, "odd")),
        "nightly_check_even_by_year": {
            str(y): _nightly(
                cf.nightly_check({n: v for n, v in labels.items() if morning_year[n] == y})
            )
            for y in YEARS
        },
        "nightly_check_even_alpha_limit": {},
        "night_reasons": {r: sum(v == r for v in reason.values()) for r in REASON_CODES},
        "night_reasons_even": {
            r: sum(v == r for n, v in reason.items() if not cf.odd_night(np.array([n]))[0])
            for r in REASON_CODES
        },
        "hours": {
            "clear": int((ref == cf.CLEAR).sum()),
            "cloudy": int((ref == cf.CLOUDY).sum()),
        },
        "hourly_reference_check_even": _check(all_hours, ref),
    }
    for limit in ALPHA_SHIFTS:
        moved = {
            n: cf.NO_DATA if v["alpha"] is None else (cf.CLEAR if v["alpha"] < limit else cf.CLOUDY)
            for n, v in dfa_nights.items()
        }
        out["nightly_check_even_alpha_limit"][f"{limit:.3f}"] = _nightly(
            cf.nightly_check(moved, "even")
        )
    return {"summary": out, "labels": labels, "hourly": ref, "reason": reason}


IRT_TABLE = "paranal-lhatpro-irt-1"
#: Kerber et al.'s window: 00:00-08:00 UT of the date after the evening.
DFA_WINDOW_H = (0, 8)


def _dfa_nights(db: sqlite3.Connection) -> dict:
    """Per Night (evening, ``datetime64[D]``): alpha over 00:00-08:00 UTC of radiometer 1's
    once-a-second zenith rows, with the samples used and the 300 s box count."""
    from astroseeing.experiments.dfa import KERBER_SCALES_S, dfa_alpha

    db.row_factory = sqlite3.Row
    recs = [
        _record_from_row(r)
        for r in db.execute(
            "SELECT * FROM eso_fetches WHERE table_key=? AND purpose='k10c' "
            "ORDER BY start_utc, fetch_no",
            (IRT_TABLE,),
        )
    ]
    out = {}
    for rec in recs:
        evening = np.datetime64(rec.start.date(), "D")
        if evening in out:
            raise ValueError(f"{IRT_TABLE}: Night {evening} fetched twice; which one is meant?")
        day = (evening + np.timedelta64(1, "D")).astype("datetime64[s]")
        lo, hi = (
            day + np.timedelta64(DFA_WINDOW_H[0], "h"),
            day + np.timedelta64(DFA_WINDOW_H[1], "h"),
        )
        s = read_stored(rec).series["sky_temperature"]
        m = (s.times >= lo) & (s.times < hi)
        res = dfa_alpha(s.times[m], s.values[m])
        cols = rec.counts.get("columns", {})
        out[evening] = {
            "alpha": res.alpha,
            "samples": int(m.sum()),
            "boxes_300s": res.boxes[KERBER_SCALES_S[-1]],
            "skipped_boxes": int(sum(res.skipped.values())),
            "rows": rec.counts.get("rows"),
            "empty": {c: v.get("missing", 0) for c, v in cols.items()},
            "path": str(rec.path),
            "sha256": rec.sha256,
            "fetch_no": rec.fetch_no,
        }
    return out


def _irt_monthly(dfa_nights: dict) -> dict:
    """Per month of evenings: Nights fetched, rows, empty fields per column, Nights with
    an alpha, samples in 00-08 UTC, and boxes skipped (under 3 samples)."""
    out: dict = {}
    for n, v in sorted(dfa_nights.items()):
        m = out.setdefault(
            str(n.astype("datetime64[M]")),
            {"nights": 0, "rows": 0, "empty": {}, "nights_with_alpha": 0, "samples_00_08": 0},
        )
        m["nights"] += 1
        m["rows"] += v["rows"] or 0
        for c, k in v["empty"].items():
            m["empty"][c] = m["empty"].get(c, 0) + k
        m["nights_with_alpha"] += v["alpha"] is not None
        m["samples_00_08"] += v["samples"]
        m["skipped_boxes"] = m.get("skipped_boxes", 0) + v["skipped_boxes"]
    return out


def _dfa_config() -> dict:
    from astroseeing.experiments import dfa

    return {
        "dfa_scales_s": dfa.KERBER_SCALES_S,
        "dfa_max_gap_s": dfa.MAX_GAP_S,
        "dfa_min_boxes": dfa.MIN_BOXES,
        "dfa_alpha_clear": dfa.ALPHA_CLEAR,
        "dfa_window_utc_h": DFA_WINDOW_H,
    }


def _dfa_inputs(dfa_nights: dict) -> list[dict]:
    return [
        {"evening": str(n), "path": v["path"], "sha256": v["sha256"], "fetch_no": v["fetch_no"]}
        for n, v in sorted(dfa_nights.items())
    ]


def _table(pairs) -> dict:
    """2×2 counts of (DFA clear?, flag clear?) over Nights where both have a value."""
    keys = {
        (True, True): "both_clear",
        (True, False): "dfa_clear_flag_cloudy",
        (False, True): "dfa_cloudy_flag_clear",
        (False, False): "both_cloudy",
    }
    out = dict.fromkeys(keys.values(), 0)
    for d, f in pairs:
        out[keys[(d, f)]] += 1
    n = sum(out.values())
    out["nights"] = n
    out["agreement"] = (out["both_clear"] + out["both_cloudy"]) / n if n else None
    return out


def _dfa_summary(dfa_nights: dict, hours, combined, r1) -> dict:
    from astroseeing.experiments.dfa import ALPHA_CLEAR

    flag_c = cf.night_status(hours, combined, LON)
    flag_1 = cf.night_status(hours, r1, LON)
    alphas = {n: v["alpha"] for n, v in dfa_nights.items() if v["alpha"] is not None}
    out: dict = {"nights_fetched": len(dfa_nights), "nights_with_alpha": len(alphas)}
    for name, sel in (
        ("all", lambda n: True),
        ("even", lambda n: not cf.odd_night(np.array([n]))[0]),
    ):
        a = np.array([v for n, v in alphas.items() if sel(n)])
        by_year = {}
        for y in YEARS:
            ay = np.array(
                [
                    v
                    for n, v in alphas.items()
                    if sel(n) and (n + np.timedelta64(1, "D")).astype(object).year == y
                ]
            )
            by_year[str(y)] = {
                "nights": int(ay.size),
                "share_clear": float((ay < ALPHA_CLEAR).mean()) if ay.size else None,
            }
        out[name] = {
            "nights": int(a.size),
            "share_clear": float((a < ALPHA_CLEAR).mean()) if a.size else None,
            "alpha_percentiles_10_25_50_75_90": np.percentile(a, [10, 25, 50, 75, 90]).tolist()
            if a.size
            else None,
            "by_year_of_the_morning": by_year,
            "vs_combined_flag": _table(
                (alphas[n] < ALPHA_CLEAR, flag_c[n])
                for n in alphas
                if sel(n) and flag_c.get(n) is not None
            ),
            "vs_radiometer1_flag": _table(
                (alphas[n] < ALPHA_CLEAR, flag_1[n])
                for n in alphas
                if sel(n) and flag_1.get(n) is not None
            ),
        }
    out["kerber_table1_percentiles_10_25_50_75_90"] = [0.045, 0.050, 0.083, 0.338, 0.561]
    return out


def _write_store(
    flags, hours_by_year, all_hours, all_label, all_reason, summary, manifest, dfa_nights, reference
) -> None:
    from astroseeing.experiments.dfa import ALPHA_CLEAR
    from astroseeing.ingest.store import Prepared, write_store_atomic
    from astroseeing.paths import Paths
    from astroseeing.provenance import provenance
    from astroseeing.qc import QCCounts

    data: dict[str, np.ndarray] = {
        "label": all_label,
        "combine_reason": all_reason,
        "reference_label": reference["hourly"],
    }
    for r in RADIOMETERS:
        cols = {
            "label": [],
            "excess": [],
            "spread": [],
            "n_rows": [],
            "water_vapour": [],
            "liquid_water_path": [],
            "lwp_label": [],
            "clear_offset": [],
            "suspect": [],
            "night": [],
        }
        for y in YEARS:
            m = hours_by_year[y].size
            f = flags.get((r, y))
            if f is None:
                cols["label"].append(np.full(m, cf.NO_DATA, np.int8))
                cols["lwp_label"].append(np.full(m, cf.NO_DATA, np.int8))
                for c in ("excess", "spread", "water_vapour", "liquid_water_path", "clear_offset"):
                    cols[c].append(np.full(m, np.nan, np.float32))
                cols["n_rows"].append(np.zeros(m, np.int32))
                cols["suspect"].append(np.zeros(m, np.int8))
                cols["night"].append(np.zeros(m, np.int8))
                continue
            s = f.stats
            cols["label"].append(f.labels)
            cols["lwp_label"].append(f.lwp)
            cols["excess"].append(s.excess.astype(np.float32))
            cols["spread"].append(s.spread.astype(np.float32))
            cols["water_vapour"].append(s.water_vapour.astype(np.float32))
            cols["liquid_water_path"].append(s.liquid_water_path.astype(np.float32))
            cols["n_rows"].append(s.n_rows.astype(np.int32))
            i = np.searchsorted(f.baseline.nights, cf.evening_of(hours_by_year[y], LON))
            cols["clear_offset"].append(f.baseline.offset[i].astype(np.float32))
            cols["suspect"].append(f.suspect.astype(np.int8))
            cols["night"].append(f.night.astype(np.int8))
        for c, parts in cols.items():
            data[f"{c}_r{r}"] = np.concatenate(parts)
    times = all_hours.astype("datetime64[s]").astype(np.int64)
    qc = QCCounts()
    for (r, _y), f in sorted(flags.items()):
        for name in ("suspect_hours", "night_hours_too_few_rows", "daylight_hours"):
            qc.add(f"r{r}_{name}", f.counts[name], f.counts["hours"])
    qc.add_mask("reference_hours_unlabelled", reference["hourly"] == cf.NO_DATA)
    prep = Prepared(dims=("time",), coords={"time": (("time",), times)}, data=data, qc=qc)
    sha = hashlib.sha256(Path(manifest).read_bytes()).hexdigest()
    attrs = {
        "title": "Paranal hourly cloud flag from ESO LHATPRO zenith sky temperature",
        "labels": {"clear": 0, "cloudy": 1, "no_data": -1},
        "combine_reason": {"none": 0, "agree": 1, "single": 2, "disagree": 3},
        "hour_window": "[hh-0:30, hh+0:30) UTC, row mid-times",
        "method": "docs/research/paranal-cloud-flag.md; D122",
        "units": {
            "excess": "degC",
            "spread": "degC",
            "clear_offset": "degC; the clear sky is clear_offset + b·w, b per radiometer-year",
            "water_vapour": "mm",
            "liquid_water_path": "g/m2",
        },
        "radiometer_years": summary["radiometer_years"],
        "check": summary["check"],
        "dfa_alpha_by_night": {str(k): v["alpha"] for k, v in sorted((dfa_nights or {}).items())},
        "credit": ESO_CREDIT,
        "licence": "CC-BY-4.0 (ESO data)",
        "provenance": provenance(
            {
                "years": YEARS,
                "radiometers": RADIOMETERS,
                "lat": LAT,
                "lon": LON,
                "min_rows": cf.MIN_ROWS,
                "min_rows_spread": cf.MIN_ROWS_SPREAD,
                "k_level": cf.K_LEVEL,
                "k_spread": cf.K_SPREAD,
                "clip_sigma": cf.CLIP_SIGMA,
                "night_sun_deg": cf.NIGHT_SUN_DEG,
                "baseline_half_window": cf.BASELINE_HALF_WINDOW,
                "baseline_min_rows": cf.BASELINE_MIN_ROWS,
                "k_suspect": cf.K_SUSPECT,
                "line_tol_degC": cf._LINE_TOL,
                **_dfa_config(),
            },
            manifest_ids={
                "eso_inputs": summary["inputs"],
                "eso_irt_inputs": {IRT_TABLE: _dfa_inputs(dfa_nights)},
                "manifest_copy_sha256": sha,
            },
        ),
    }
    attrs["reference_label"] = (
        "Riley's option 1 (2026-12-14, #138, D122d): radiometer 1's label at 00-08 UTC of "
        "the Nights where its status agrees with Kerber et al.'s nightly label; -1 elsewhere. "
        "The main reference is the nightly store " + NIGHT_STORE_NAME
    )
    attrs["reference"] = summary["reference"]
    folder = Paths.from_env().data_root / "validation" / "cloud-flag"
    # The nightly store first: the hourly store's reference_label points to it.
    results = [
        write_store_atomic(
            folder / NIGHT_STORE_NAME,
            _night_prepared(dfa_nights, reference),
            {
                **{k: attrs[k] for k in ("credit", "licence", "provenance", "labels")},
                "title": "Paranal nightly cloud label: Kerber et al. (2014)'s DFA, LHATPRO 1",
                "night": "evening date of the Night (00:00 UTC of it), seconds since 1970",
                "method": "alpha over 00:00-08:00 UTC of radiometer 1's once-a-second "
                f"zenith rows; clear if alpha < {ALPHA_CLEAR} "
                "(docs/research/paranal-cloud-flag.md; D122b)",
                "reference_reason": REASON_CODES,
                "hourly_store": STORE_NAME,
                "reference": summary["reference"],
            },
        )
    ]
    results.append(write_store_atomic(folder / STORE_NAME, prep, attrs))
    for res in results:
        log.info(
            "store %s (sha %s, existed: %s)", res.path, res.content_sha256, res.already_present
        )
        print(
            json.dumps(
                {
                    "store": str(res.path),
                    "content_sha256": res.content_sha256,
                    "existed": res.already_present,
                }
            )
        )


NIGHT_STORE_NAME = "paranal-lhatpro-irt-1_dfa-nights_2021-2023-2025_v1.zarr"


def _night_prepared(dfa_nights: dict, reference: dict):
    from astroseeing.ingest.store import Prepared
    from astroseeing.qc import QCCounts

    nights = np.array(sorted(dfa_nights), "datetime64[D]")
    alpha = np.array(
        [np.nan if dfa_nights[n]["alpha"] is None else dfa_nights[n]["alpha"] for n in nights]
    )
    data = {
        "alpha": alpha,
        "label": np.array([reference["labels"][n] for n in nights], np.int8),
        "samples": np.array([dfa_nights[n]["samples"] for n in nights], np.int32),
        "boxes_300s": np.array([dfa_nights[n]["boxes_300s"] for n in nights], np.int32),
        "reference_reason": np.array(
            [REASON_CODES[reference["reason"].get(n, "outside")] for n in nights], np.int8
        ),
    }
    coords = {"night": (("night",), nights.astype("datetime64[s]").astype(np.int64))}
    qc = QCCounts()
    qc.add_mask("nights_without_alpha", ~np.isfinite(alpha))
    qc.add("boxes_skipped_under_3_samples", sum(v["skipped_boxes"] for v in dfa_nights.values()))
    return Prepared(dims=("night",), coords=coords, data=data, qc=qc)


def _figures(fig_dir: Path, flags, rows_by, hours_by_year, combined, check) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_dir.mkdir(parents=True, exist_ok=True)
    # 1. The baseline: each Night's offset over the odd-Night rows it is set on.
    fig, axes = plt.subplots(9, 1, figsize=(13, 26))
    k = 0
    for r in RADIOMETERS:
        for y in YEARS:
            ax = axes[k]
            k += 1
            got, f = rows_by.get((r, y)), flags.get((r, y))
            if got is None or f is None:
                ax.set_title(f"radiometer {r}, {y}: no flag", fontsize=10)
                continue
            rows, row_sun = got
            b = f.baseline
            m = (row_sun < cf.NIGHT_SUN_DEG) & cf.odd_night(cf.evening_of(rows.times, LON))
            ax.scatter(
                rows.times[m],
                (rows.sky_temperature - b.b * rows.water_vapour)[m],
                s=1,
                c="0.65",
                label="odd-Night rows: T − b·w",
            )
            mid = b.nights.astype("datetime64[s]") + np.timedelta64(86400, "s")
            ax.plot(mid, b.offset, color="#1f77b4", lw=1.2, label="Night offset")
            ax.plot(mid, b.offset + f.thresholds.level, color="#d62728", lw=0.7, label="level")
            sus = b.suspect()
            ax.scatter(
                mid[sus],
                np.full(sus.sum(), -107.0),
                c="#9467bd",
                s=6,
                marker="|",
                label="suspect Night",
            )
            ax.set_ylim(-110, -30)
            ax.set_ylabel("°C")
            ax.set_title(
                f"radiometer {r}, {y}: b {b.b:.2f} °C/mm, σ {b.sigma:.2f} °C, "
                f"level {f.thresholds.level:.2f} °C, spread {f.thresholds.spread:.2f} °C",
                fontsize=10,
            )
    axes[0].legend(fontsize=7, loc="upper right", markerscale=4)
    fig.tight_layout()
    fig.savefig(fig_dir / "cloud_flag_baseline.png", dpi=80)
    plt.close(fig)
    # 2. Monthly share of labelled night hours that are clear, per radiometer and combined.
    fig, ax = plt.subplots(figsize=(12, 4))
    for r in RADIOMETERS:
        xs, ys = [], []
        for y in YEARS:
            f = flags.get((r, y))
            if f is None:
                continue
            months = hours_by_year[y].astype("datetime64[M]")
            for mth in np.unique(months):
                sel = (months == mth) & (f.labels != cf.NO_DATA)
                if sel.sum() >= 50:
                    xs.append(mth.astype("datetime64[D]").astype(dt.date))
                    ys.append((f.labels[sel] == cf.CLEAR).mean())
        ax.plot(xs, ys, ".", label=f"radiometer {r}")
    ax.set_ylabel("clear share of labelled night hours")
    ax.set_ylim(0, 1)
    ax.legend(fontsize=8)
    ax.set_title("Monthly clear-hour share (months with ≥ 50 labelled hours)")
    fig.tight_layout()
    fig.savefig(fig_dir / "cloud_flag_monthly.png", dpi=90)
    plt.close(fig)
    # 3. The check and its sensitivity to the level threshold.
    fig, ax = plt.subplots(figsize=(6, 4))
    sh = check["combined_even_shift_degC"]
    xs = [float(k) for k in sh]
    ax.plot(xs, [100 * sh[k]["share"] for k in sh], "o-", color="#1f77b4")
    ax.axhspan(50, 70, color="#2ca02c", alpha=0.15, label="required 50–70%")
    ax.axhline(60, color="#2ca02c", lw=0.8, ls=":")
    ax.set_xlabel("level threshold moved by (°C)")
    ax.set_ylabel("cloud-free Nights (%)")
    ax.set_title("Even-numbered Nights, 00–08 UTC, combined flag")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(fig_dir / "cloud_flag_check.png", dpi=90)
    plt.close(fig)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("manifest", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--figures", type=Path)
    p.add_argument("--write-store", action="store_true")
    p.add_argument(
        "--dfa",
        action="store_true",
        help="also run Kerber et al.'s method on radiometer 1's"
        " once-a-second rows (purpose 'k10c') and compare",
    )
    a = p.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)sZ %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("astroseeing.download.eso").setLevel(logging.ERROR)
    return run(a.manifest, a.out, a.figures, a.write_store, a.dfa)


if __name__ == "__main__":
    sys.exit(main())
