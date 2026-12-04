"""The weekly Markdown report of the Paranal check (D54 item 10; ticket #69, D90).

:func:`build_report` writes the text from the night records: the statistics over every
recorded Night and over the last 4 weeks (hourly and nightly-median, with intervals
from 20 scored Nights, otherwise "n too small for intervals"), the lead-time table
(every stored run, 6 h bins up to 48 h: n, bias, RMSE and r), the counted hours with the
reason for each one that is not matched, and the list of Nights. It states what the
scores are conditional on (ESO measures only while its monitors are open), carries the
D47 labels, its provenance (the writing commit and software, and the commits, config
hashes and software that scored the Nights) and ESO's credit, and fits or changes no
constant. Every number in its sentences (samples an hour needs, days to the re-fetch,
the interval's level) comes from the records and the scoring's own constants.

:func:`write_report` writes it once under ``/data`` (never replaced).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from pathlib import Path

from astroseeing.forecast.column import RELOCATION_LABELS
from astroseeing.forecast.paranal.matching import SCORED_SERIES, UNMATCHED_REASONS
from astroseeing.forecast.paranal.nights import PROVISIONAL, lead_pairs
from astroseeing.forecast.paranal.panel import ESO_CREDIT, ESO_NOTE, Scorer
from astroseeing.forecast.paranal.runs import LEAD_BIN_H, LEAD_BINS
from astroseeing.forecast.paranal.scoring import (
    INTERVAL_LEVEL,
    MIN_NIGHTS_FOR_INTERVALS,
    N_TOO_SMALL,
    pair_statistics,
)
from astroseeing.forecast.store import utc_text, write_once
from astroseeing.forecast.store.days import NasGuard

#: D54 item 10: the report's second table covers the last 4 weeks.
RECENT_DAYS = 28

CN2_NAMES = {"osborn_sarazin": "Osborn–Sarazin", "tatarskii": "Tatarskii + HMNSP99"}
SERIES_NAMES = {
    "free_atmosphere": "free atmosphere (above 1 km) against MASS",
    "total": "total, no ground layer, against DIMM",
    "total_relocated": "total with O&S relocation against DIMM",
}
#: The free-atmosphere series, whose matched hours the list of Nights shows.
HEADLINE = "free_atmosphere"


def reason_names(min_samples: int) -> dict[str, str]:
    """Each reason a counted hour is not matched, in the report's words."""
    return {
        "no_run": "no run",
        "stale_run": "stale run",
        "off_step": "between the model's steps",
        "partial": "step missing from the run",
        "no_value": "no value in the column",
        "monitor_off": "ESO monitor off",
        "too_few_samples": f"fewer than {min_samples} ESO samples",
    }


def _num(x: float | None) -> str:
    return "–" if x is None else f"{x:.3f}"


def _signed(x: float | None) -> str:
    return "–" if x is None else f"{x:+.3f}"


def _est(e: Mapping, signed: bool = False) -> str:
    value = _signed(e["value"]) if signed else _num(e["value"])
    if e["low"] is None or e["high"] is None:
        return value
    low, high = (_signed if signed else _num)(e["low"]), (_signed if signed else _num)(e["high"])
    return f"{value} ({low} to {high})"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _row_names(row: Mapping, names: Mapping[str, str]) -> list[str]:
    """A row's forecast model, Cₙ² model and series, as the tables name them."""
    series = SERIES_NAMES[row["series"]]
    relocation = RELOCATION_LABELS.get(row["cn2_model"])
    if row["series"] == "total_relocated" and relocation == "our_extension":
        series += " (our extension of O&S)"
    return [names.get(row["family"], row["family"]), CN2_NAMES[row["cn2_model"]], series]


def _stats_tables(rows: Sequence[Mapping], names: Mapping[str, str]) -> list[str]:
    out = []
    for kind, title in (("hourly", "Hourly pairs"), ("nightly", "Nightly medians")):
        body = []
        for r in rows:
            s = r[kind]
            body.append(
                [
                    *_row_names(r, names),
                    f"{r['scored_nights']} of {r['nights']}",
                    s["n"],
                    _est(s["bias"], signed=True),
                    _est(s["rmse"]),
                    _est(s["pearson_r"]),
                    _est(s["spearman_rho"]),
                    f"{_est(s['persistence_rmse'])} (ours {_est(s['rmse_where_persistence'])}, "
                    f"n {s['persistence_n']})",
                    N_TOO_SMALL
                    if r["intervals"] == N_TOO_SMALL
                    else f"{INTERVAL_LEVEL * 100:.0f} % by Night",
                ]
            )
        out += ["", f"**{title}**", ""]
        out += _table(
            ["Forecast model", "Cₙ² model", "Series", "Nights scored", "n", "Bias (″)",
             "RMSE (″)", "Pearson r", "Spearman ρ", "Persistence RMSE (″)", "Intervals"],
            body,
        )  # fmt: skip
    return out


def _reason_table(rows: Sequence[Mapping], names: Mapping[str, str], min_samples: int) -> list[str]:
    reasons = reason_names(min_samples)
    body = [
        [
            *_row_names(r, names),
            r["counted_hours"],
            r["hours_with_eso"],
            r["matched_hours"],
            r["matched_hours_unscored"],
            *[r["unmatched_reasons"][reason] for reason in UNMATCHED_REASONS],
        ]
        for r in rows
    ]
    header = ["Forecast model", "Cₙ² model", "Series", "Counted hours", "Hours ESO measured",
              "Matched (scored)", "Matched, Night not scored"]  # fmt: skip
    return _table([*header, *[reasons[r] for r in UNMATCHED_REASONS]], body)


def _lead_table(records: Sequence[Mapping], names: Mapping[str, str]) -> list[str]:
    pooled: dict[tuple[str, str, str], list[tuple[list[float], list[float]]]] = {}
    for record in records:
        for key, bins in lead_pairs(record).items():
            mine = pooled.setdefault(key, [([], []) for _ in range(LEAD_BINS)])
            for (f, e), (pf, pe) in zip(bins, mine, strict=True):
                pf += f
                pe += e
    body = []
    for (family, cn2, series), bins in sorted(pooled.items()):
        if series not in SCORED_SERIES:
            continue
        who = _row_names({"family": family, "cn2_model": cn2, "series": series}, names)
        for k, (f, e) in enumerate(bins):
            s = pair_statistics(f, e)
            last = "]" if k == LEAD_BINS - 1 else ")"
            lead = f"[{k * LEAD_BIN_H}, {(k + 1) * LEAD_BIN_H}{last}"
            body.append([*who, lead, s.n, _signed(s.bias), _num(s.rmse), _num(s.pearson_r)])
    return _table(
        ["Forecast model", "Cₙ² model", "Series", "Lead (h)", "n", "Bias (″)", "RMSE (″)",
         "Pearson r"],
        body,
    )  # fmt: skip


def _published_height(place: Mapping) -> str:
    """The published height beside the one used (D54 item 3), where the place has one."""
    if place["published_height_m"] is None:
        return ""
    return (
        f"; the published height is {place['published_height_m']:g} m, a difference of "
        f"{place['height_difference_m']:+.1f} m"
        + (" (**flagged**)" if place["height_difference_flagged"] else "")
    )


def _software(versions: Mapping[str, str]) -> str:
    return ", ".join(f"{name} {version}" for name, version in sorted(versions.items()))


def _provenance(
    records: Sequence[Mapping], written_by: str, software: Mapping[str, str]
) -> list[str]:
    """Who wrote the report and what scored its Nights: one line per commit, config
    hash and software among the night records, with the Nights it scored."""
    scored: dict[tuple[str, str, str], list[str]] = {}
    for r in records:
        p = r["provenance"]
        key = (p["commit"], p["config_hash"], _software(p["software"]))
        scored.setdefault(key, []).append(r["night"])
    lines = [
        f"Written by commit `{written_by}` ({_software(software)}). The Nights were scored by:",
        "",
    ]
    for (commit, config_hash, versions), nights in sorted(scored.items(), key=lambda x: x[1][0]):
        count = f"{len(nights)} Night{'' if len(nights) == 1 else 's'}"
        lines.append(
            f"- commit `{commit}`, configuration `{config_hash}`, {versions}: {count}, "
            f"{nights[0]} to {nights[-1]}"
        )
    lines += [
        "",
        "Each Night's record holds the manifest ids of its forecast runs and the SHA-256 "
        "of ESO's raw files.",
    ]
    return lines


def build_report(
    records: Sequence[Mapping],
    *,
    now: dt.datetime,
    written_by: str,
    software: Mapping[str, str],
    refetch_after_days: int,
    waiting: Sequence[Mapping] = (),
) -> str:
    """The report's Markdown from the night records (at least one). ``written_by`` and
    ``software`` are the commit and the software versions of the code writing it;
    ``refetch_after_days`` the days from a Night's first ESO fetch to its re-fetch;
    ``waiting`` every Night that is over and has no record."""
    scorer = Scorer(records)
    recs = scorer.records
    min_samples = recs[-1]["rules"]["min_samples"]
    # each family's forecast model, by the name its newest record gives it
    names = {family: p["name"] for r in recs for family, p in r["primary"].items()}
    last = dt.date.fromisoformat(recs[-1]["night"])
    recent_from = last - dt.timedelta(days=RECENT_DAYS - 1)
    all_rows = scorer.rows(lambda by_night, series: list(by_night))
    recent_rows = scorer.rows(lambda by_night, series: [d for d in by_night if d >= recent_from])
    provisional = [r["night"] for r in recs if r["status"] == PROVISIONAL]
    place = recs[-1]["place"]
    levels = sorted(
        {
            f"{run['name']} {run['level_count']} pressure levels"
            for r in recs
            for run in r["runs"].values()
        }
    )
    lines = [
        "# Paranal check: weekly report",
        "",
        f"Written {utc_text(now)}. Nights {recs[0]['night']} to {recs[-1]['night']}: "
        f"{len(recs)} recorded, {len(provisional)} of them provisional (scored from the "
        f"first ESO fetch; the re-fetch {refetch_after_days} days later makes a Night final).",
        "",
        f"**What the numbers cover.** {ESO_NOTE} Only matched hours are scored: hours of "
        "dark time at Paranal where the forecast has a value and ESO has an hour value "
        f"(the median, taken in J, of at least {min_samples} samples). Nothing is filled "
        "or carried forward.",
        "",
        "**Labels.** The forecast seeing is **uncalibrated**: no constant is fitted or "
        "changed by this comparison. Seeing is at 500 nm and zenith. Observer height "
        f"{place['height_m']:.1f} m (Copernicus DEM GLO-30)"
        + _published_height(place)
        + ". "
        + ("; ".join(levels) + "." if levels else ""),
        "",
        f"**Intervals.** From {MIN_NIGHTS_FOR_INTERVALS} scored Nights on, each number has a "
        f"{INTERVAL_LEVEL:.0%} bootstrap-by-Night interval in brackets; below that the row "
        f'says "{N_TOO_SMALL}". Bias is forecast minus ESO. The persistence baseline '
        "uses the previous Night's ESO median as the forecast; our RMSE over the same "
        "pairs is beside it.",
        "",
        "## All Nights",
        *_stats_tables(all_rows, names),
        "",
        f"## Last 4 weeks (Nights from {recent_from.isoformat()})",
        *_stats_tables(recent_rows, names),
        "",
        "## By lead time (every stored run, all Nights)",
        "",
        "Lead is the hours from a run's time to the hour it forecasts. Every stored run "
        "with a step in the Night's dark time is paired with ESO's hour value, whatever "
        "run was the primary one.",
        "",
        *_lead_table(recs, names),
        "",
        "## Counted hours and why some are not matched (all Nights)",
        "",
        *_reason_table(all_rows, names, min_samples),
        "",
        "## Nights",
        "",
        *_nights_table(recs, names),
    ]
    if waiting:
        lines += ["", "## Nights without a record", ""]
        lines += [f"- {w['night']}: {w['reason']}" for w in waiting]
    lines += ["", "## Provenance", "", *_provenance(recs, written_by, software)]
    lines += ["", "## Credits", "", ESO_CREDIT, ""]
    return "\n".join(lines)


def _primary_run(primary: Mapping) -> str:
    """A Night's primary run as the list of Nights names it: its time (a run complete
    for the Night at sunset), "no run", its time marked stale (a stale run is named, and
    gives nothing), or its time with the steps it had (no run was complete for the
    Night at sunset)."""
    if primary["run_time"] is None:
        return "no run by sunset"
    if primary["reason"] == "stale_run":
        return f"{primary['run_time']} (stale at sunset, not used)"
    if not primary["complete_at_sunset"]:
        had = f"the {primary['steps_at_sunset']} steps it had"
        return f"{primary['run_time']} (not complete for the Night at sunset: {had})"
    return primary["run_time"]


def _nights_table(records: Sequence[Mapping], names: Mapping[str, str]) -> list[str]:
    """Every Night with each family's primary run and, per Cₙ² model, the matched hours
    and the status of the headline series (free atmosphere against MASS)."""
    families = sorted({f for r in records for f in r["primary"]})
    body = []
    for r in records:
        cells = []
        for family in families:
            primary = r["primary"].get(family)
            if primary is None:
                cells.append("–")
                continue
            per_model = []
            for cn2, entry in r["matched"][family].items():
                free = entry["series"][HEADLINE]
                matched = sum(x is not None for x in free["forecast"])
                status = free["status"].replace("_", " ")
                per_model.append(f"{CN2_NAMES.get(cn2, cn2)} {matched} matched, {status}")
            cells.append(f"{_primary_run(primary)}: {'; '.join(per_model)}")
        body.append([r["night"], r["status"], sum(r["counted"]), *cells])
    heads = [
        f"{names.get(f, f)}: primary run; free-atmosphere hours matched, by Cₙ² model"
        for f in families
    ]
    return _table(["Night", "Status", "Counted hours", *heads], body)


def write_report(data: bytes, path: Path, guard: NasGuard) -> str:
    """Write the report once as ``path`` on ``/data``; returns its SHA-256. A report
    already there under that name is never replaced (``WriteOnceError``)."""
    return guard.call(
        f"write report {path.name}", lambda: write_once(path, data, "Paranal reports")
    )


__all__ = ["RECENT_DAYS", "build_report", "write_report"]
