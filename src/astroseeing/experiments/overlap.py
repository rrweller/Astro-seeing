"""The overlap check: which overlap rule best reproduces ERA5's own total cloud (#139).

D59 item 6 fixed the experiment and D69 item 9 made it precise; D123 records this
ticket's choices. Cloud above a height comes from the 29 pressure levels' cloud
fraction with an overlap rule (``physics.cloud``); ERA5 builds its total cloud on 137
model levels with its own exponential-random kind of rule. Here C is taken from each
cell's own model ground (the ``nearest-surface`` estimator, #134, with every stored cell
its own site) and compared with ERA5's total cloud at the same cell and hour.

* **Cases:** random, maximum, maximum-random and exponential-random at a decorrelation
  length of 1, 2 and 4 km. Only 2 km enters the verdict; 1 and 4 km are sensitivities.
* **Metric:** agreement on clear (≤ c₀) versus not clear at c₀ = 0.1 and 0.2, with
  ERA5's total cloud as the reference label (``experiments.scores``); mean bias and
  RMSE of C − total cloud by total-cloud bin, box and season.
* **Verdict (switch rule):** a rule's agreement is the mean over the two c₀ and the
  three boxes, each box weighted equally. The best mean wins, unless it is within
  1 percentage point of maximum-random, which is then kept. The final rule is Riley's.
"""

from __future__ import annotations

import datetime as dt
import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from astroseeing.calibration.fit import SEASONS
from astroseeing.experiments.scores import ClearCloudyTable, labels_from_cover
from astroseeing.physics.cloud import cloud_cover_above
from astroseeing.qc import QCCounts
from astroseeing.repro.reader import HourGrid, StoreRef, read_site, read_surface
from astroseeing.repro.rules import Nearest

#: Clear/not-clear thresholds (D59 item 6).
C0S = (0.1, 0.2)
#: The rule kept unless another beats it by more than ``WITHIN_PP`` (D59 item 6).
KEEP_RULE = "max-random"
WITHIN_PP = 1.0
#: Total-cloud bins for bias and RMSE: [0, 0.05], then (lo, hi]; c₀ = 0.1 and 0.2 are edges.
TCC_BIN_EDGES = (0.0, 0.05, 0.1, 0.2, 0.5, 0.8, 1.0)
#: Total cloud that is not finite or lies outside [0, 1] falls in no bin.
NO_BIN = "none"
#: Gaps from a cell's ground to its lowest valid pressure level, for the residual (m).
GAP_EDGES_M = (100.0, 200.0)
#: Cells at or above this model ground are pooled as high ground (D123 item 7).
HIGH_GROUND_M = 1500.0


@dataclass(frozen=True)
class OverlapCase:
    """One overlap rule, with its decorrelation length for ``exp-random``."""

    rule: str
    decorrelation_length_m: float | None = None

    @property
    def label(self) -> str:
        if self.decorrelation_length_m is None:
            return self.rule
        return f"{self.rule}/{self.decorrelation_length_m / 1000:g}km"


CASES = (
    OverlapCase("random"),
    OverlapCase("maximum"),
    OverlapCase("max-random"),
    OverlapCase("exp-random", 1000.0),
    OverlapCase("exp-random", 2000.0),
    OverlapCase("exp-random", 4000.0),
)
#: The four rules the verdict chooses between: exponential-random enters at 2 km (D69 item 9).
VERDICT_CASES = tuple(
    c.label for c in CASES if c.decorrelation_length_m in (None, 2000.0)
)  # random, maximum, max-random, exp-random/2km


@dataclass(frozen=True)
class Verdict:
    """The switch rule's outcome, with the numbers it rests on."""

    means: dict[str, float]  # per candidate: mean agreement over boxes and c₀
    best: str  # the candidate with the highest mean
    winner: str  # ``best``, or ``KEEP_RULE`` when ``best`` is within WITHIN_PP of it
    margin_pp: float  # best's mean − KEEP_RULE's mean, in percentage points
    kept_default: bool
    arithmetic: str

    def as_dict(self) -> dict[str, object]:
        return {
            "means": self.means,
            "best": self.best,
            "winner": self.winner,
            "margin_pp": self.margin_pp,
            "kept_default": self.kept_default,
            "within_pp": WITHIN_PP,
            "keep_rule": KEEP_RULE,
            "arithmetic": self.arithmetic,
        }


def verdict(
    agreement: Mapping[str, Mapping[str, Mapping[float, float]]],
    boxes: tuple[str, ...] | None = None,
) -> Verdict:
    """The switch rule on ``agreement[case][box][c0]`` (agreement as a fraction).

    Each candidate's mean is over every box and both c₀ values, boxes weighted equally
    (each box has both c₀, so a plain mean of the six numbers). Cases other than the
    four candidates (the 1 and 4 km sensitivities) are ignored. A candidate missing a
    box or a threshold raises.
    """
    if boxes is None:
        if KEEP_RULE not in agreement:
            raise ValueError(f"{KEEP_RULE}: no agreement at all")
        boxes = tuple(sorted(agreement[KEEP_RULE]))
    means: dict[str, float] = {}
    lines = []
    for case in VERDICT_CASES:
        per = agreement.get(case, {})
        try:
            vals = [float(per[b][c0]) for b in boxes for c0 in C0S]
        except KeyError as e:
            raise ValueError(f"{case}: no agreement for {e.args[0]!r}") from None
        means[case] = sum(vals) / len(vals)
        lines.append(
            f"{case}: ({' + '.join(f'{100 * v:.2f}' for v in vals)}) / {len(vals)} "
            f"= {100 * means[case]:.2f} %"
        )
    best = max(VERDICT_CASES, key=lambda c: means[c])
    margin_pp = 100.0 * (means[best] - means[KEEP_RULE])
    kept = best == KEEP_RULE or margin_pp <= WITHIN_PP + 1e-9
    winner = KEEP_RULE if kept else best
    lines.append(
        f"best {best}, {margin_pp:.2f} pp above {KEEP_RULE}: "
        + (f"within {WITHIN_PP:g} pp, keep {KEEP_RULE}" if kept else f"{best} wins")
    )
    return Verdict(means, best, winner, margin_pp, kept, "\n".join(lines))


# --- scores ---------------------------------------------------------------------------


def agreement_tables(
    cover: np.ndarray, tcc: np.ndarray, c0s: tuple[float, ...] = C0S
) -> dict[float, ClearCloudyTable]:
    """Per c₀, the 2×2 table of C's clear/not-clear label against total cloud's.

    Total cloud is the reference ("observed") side; an hour without a finite value on
    one side is counted in the table's ``unpaired``, never scored.
    """
    return {
        c0: ClearCloudyTable.from_labels(labels_from_cover(cover, c0), labels_from_cover(tcc, c0))
        for c0 in c0s
    }


def _bin_label(lo: float, hi: float) -> str:
    return f"{lo:g}-{hi:g}"


TCC_BINS = tuple(_bin_label(a, b) for a, b in itertools.pairwise(TCC_BIN_EDGES))


def tcc_bin_of(tcc: np.ndarray) -> np.ndarray:
    """Each hour's total-cloud bin label (``TCC_BINS``), or ``NO_BIN``."""
    x = np.asarray(tcc, np.float64)
    edges = np.asarray(TCC_BIN_EDGES)
    idx = np.searchsorted(edges, x, side="left") - 1  # (lo, hi] → index of lo
    idx = np.where(x == edges[0], 0, idx)
    ok = np.isfinite(x) & (x >= edges[0]) & (x <= edges[-1])
    labels = np.array([*TCC_BINS, NO_BIN], dtype=object)
    return labels[np.where(ok, np.clip(idx, 0, len(TCC_BINS) - 1), len(TCC_BINS))].astype(str)


def season_of(times: np.ndarray) -> np.ndarray:
    """Meteorological season (DJF, MAM, JJA, SON) of each UTC time, by calendar month."""
    t = np.asarray(times, "datetime64[s]")
    month = (t.astype("datetime64[M]").astype(np.int64) % 12) + 1
    return np.array(SEASONS, dtype=str)[(month % 12) // 3]


def bias_rmse(
    cover: np.ndarray, tcc: np.ndarray, groups: np.ndarray | None = None
) -> dict[str, dict[str, float | int | None]]:
    """Mean bias and RMSE of C − total cloud per group (one group ``all`` by default).

    An hour where either value is not finite is not used; it is counted in
    ``nan_hours``. A group with no usable hour has no bias or RMSE (``None``).
    """
    c = np.asarray(cover, np.float64)
    t = np.asarray(tcc, np.float64)
    g = np.full(c.shape, "all") if groups is None else np.asarray(groups).astype(str)
    if not (c.shape == t.shape == g.shape):
        raise ValueError(f"shapes differ: cover {c.shape}, tcc {t.shape}, groups {g.shape}")
    ok = np.isfinite(c) & np.isfinite(t)
    d = c - t
    out: dict[str, dict[str, float | int | None]] = {}
    for name in sorted(set(g.tolist())):
        here = g == name
        use = here & ok
        n = int(use.sum())
        out[name] = {
            "n": n,
            "mean_bias": float(d[use].mean()) if n else None,
            "rmse": float(np.sqrt(np.mean(d[use] ** 2))) if n else None,
            "nan_hours": int((here & ~ok).sum()),
        }
    return out


# --- C at each cell's own ground --------------------------------------------------------


@dataclass
class CellCover:
    """One ERA5 cell's hourly C from its own ground under each case, beside ERA5's cloud."""

    point: tuple[float, float]  # (lat, lon)
    times: np.ndarray  # datetime64[s]
    orography_m: float  # the cell's model ground, static z/g₀
    cover: dict[str, np.ndarray]  # case label → C at the cell's ground, per hour
    tcc: np.ndarray  # ERA5 total cloud, as stored
    lcc: np.ndarray  # ERA5 low cloud (p > 0.8 ps), as stored
    #: Per hour: height of the lowest valid pressure level above the cell's ground (m);
    #: cloud below it reaches ERA5's total cloud but not C. NaN when no level is valid.
    lowest_level_gap_m: np.ndarray
    qc: QCCounts
    inputs: tuple[StoreRef, ...]


def cell_cover(
    pl_stores: Sequence[Path],
    *,
    static_store: Path,
    sl_stores: Sequence[Path],
    lat: float,
    lon: float,
    start: dt.datetime | np.datetime64 | str,
    end: dt.datetime | np.datetime64 | str,
    expected: HourGrid,
    cases: Sequence[OverlapCase] = CASES,
    data_root: Path | None = None,
) -> CellCover:
    """C at the cell (``lat``, ``lon``) from its model ground, under every case.

    This is the site model series' ``nearest-surface`` estimator (#134) with the cell
    as its own site: the observer sits on the cell's model ground, so C is the cover of
    every valid level above it. The columns are read once for all cases (the series
    would read them once per case); a test checks that every case gives the series'
    C exactly. Cloud fractions are cleaned, and their masked and clipped values
    counted, once per cell (the cleaning does not depend on the rule).
    """
    cols = read_site(
        pl_stores,
        lat=lat,
        lon=lon,
        rule=Nearest(),
        start=start,
        end=end,
        static_store=static_store,
        expected=expected,
        data_root=data_root,
    )
    if cols.cc is None:
        raise ValueError(f"cell ({lat}, {lon}): the stores hold no cloud fraction (cc)")
    zg = cols.orography_m
    qc = cols.qc
    cover: dict[str, np.ndarray] = {}
    for i, case in enumerate(cases):
        cover[case.label] = cloud_cover_above(
            np.array([zg]),
            cols.cc,
            cols.z_m,
            level_valid=cols.level_valid,
            rule=case.rule,
            qc=qc if i == 0 else None,
            decorrelation_length_m=case.decorrelation_length_m,
        )[:, 0]
    sv = read_surface(
        sl_stores,
        lat=lat,
        lon=lon,
        variables=("total_cloud_cover", "low_cloud_cover"),
        start=start,
        end=end,
        expected=expected,
        data_root=data_root,
    )
    if not np.array_equal(sv.times, cols.times):
        raise ValueError(f"cell ({lat}, {lon}): total cloud and cc have different hours")
    valid = cols.level_valid
    lowest = np.where(valid, cols.z_m, np.inf).min(axis=-1)
    gap = np.where(np.isfinite(lowest), lowest - zg, np.nan)
    inputs = list(cols.inputs)
    for ref in sv.inputs:
        if ref not in inputs:
            inputs.append(ref)
    return CellCover(
        point=cols.points[0],
        times=cols.times,
        orography_m=zg,
        cover=cover,
        tcc=sv.values["total_cloud_cover"],
        lcc=sv.values["low_cloud_cover"],
        lowest_level_gap_m=gap,
        qc=qc,
        inputs=tuple(inputs),
    )


# --- a whole box ------------------------------------------------------------------------


@dataclass(frozen=True)
class BoxSpec:
    """One stored box: its stores, its cells (every one its own site) and its hours."""

    name: str
    pl_stores: tuple[Path, ...]
    sl_stores: tuple[Path, ...]
    static_store: Path
    lats: tuple[float, ...]
    lons: tuple[float, ...]
    start: dt.datetime
    end: dt.datetime
    expected: HourGrid

    def settings(self) -> dict[str, object]:
        return {
            "lats": list(self.lats),
            "lons": list(self.lons),
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "expected_hours": self.expected.settings(),
        }


def cell_key(point: tuple[float, float]) -> str:
    return f"{point[0]:.2f},{point[1]:.2f}"


@dataclass
class BoxRun:
    """Every cell-hour of a box, the cells' arrays laid end to end."""

    box: BoxSpec
    cells: list[CellCover]

    @property
    def cell_hours(self) -> int:
        return sum(c.times.size for c in self.cells)

    def stacked(self, name: str) -> np.ndarray:
        return np.concatenate([getattr(c, name) for c in self.cells])

    def cover(self, label: str) -> np.ndarray:
        return np.concatenate([c.cover[label] for c in self.cells])

    def cell_of_hour(self) -> np.ndarray:
        return np.concatenate([np.full(c.times.size, cell_key(c.point)) for c in self.cells])


def run_box(
    box: BoxSpec, cases: Sequence[OverlapCase] = CASES, data_root: Path | None = None
) -> BoxRun:
    """C under every case and ERA5's cloud at every cell of the box (one read per cell)."""
    cells = [
        cell_cover(
            box.pl_stores,
            static_store=box.static_store,
            sl_stores=box.sl_stores,
            lat=la,
            lon=lo,
            start=box.start,
            end=box.end,
            expected=box.expected,
            cases=cases,
            data_root=data_root,
        )
        for la in box.lats
        for lo in box.lons
    ]
    return BoxRun(box, cells)


#: Low cloud above this counts as "low cloud present" in the residual breakdown.
LOW_CLOUD_PRESENT = 0.1


def summarise_box(run: BoxRun, cases: Sequence[OverlapCase] = CASES) -> dict[str, object]:
    """The box's numbers: per case the agreement tables at each c₀ (all cell-hours
    pooled), and bias and RMSE of C − total cloud overall and by total-cloud bin,
    season, season and bin, low cloud present or not, and cell."""
    tcc = run.stacked("tcc")
    lcc = run.stacked("lcc")
    times = run.stacked("times")
    season = season_of(times)
    tbin = tcc_bin_of(tcc)
    low = np.where(
        ~np.isfinite(lcc), "low cloud unknown",
        np.where(lcc > LOW_CLOUD_PRESENT, f"low cloud > {LOW_CLOUD_PRESENT:g}",
                 f"low cloud <= {LOW_CLOUD_PRESENT:g}"),
    )  # fmt: skip
    cell = run.cell_of_hour()
    gap = run.stacked("lowest_level_gap_m")
    lo_gap, hi_gap = GAP_EDGES_M
    gap_group = np.select(
        [~np.isfinite(gap), gap <= lo_gap, gap <= hi_gap],
        ["no valid level", f"gap <= {lo_gap:g} m", f"gap {lo_gap:g}-{hi_gap:g} m"],
        f"gap > {hi_gap:g} m",
    )
    qc = QCCounts()
    inputs: list[StoreRef] = []
    for c in run.cells:
        qc.merge(c.qc)
        inputs += [r for r in c.inputs if r not in inputs]
    out_cases: dict[str, object] = {}
    for case in cases:
        cov = run.cover(case.label)
        out_cases[case.label] = {
            "agreement": {f"{c0:g}": t.to_dict() for c0, t in agreement_tables(cov, tcc).items()},
            "overall": bias_rmse(cov, tcc)["all"],
            "by_tcc_bin": bias_rmse(cov, tcc, tbin),
            "by_season": bias_rmse(cov, tcc, season),
            "by_season_tcc_bin": bias_rmse(cov, tcc, np.char.add(np.char.add(season, " "), tbin)),
            "by_low_cloud": bias_rmse(cov, tcc, low),
            "by_lowest_level_gap": bias_rmse(cov, tcc, gap_group),
            "by_cell": bias_rmse(cov, tcc, cell),
        }
    tcc_out = np.isfinite(tcc) & ((tcc < 0) | (tcc > 1))
    return {
        "box": run.box.name,
        "box_settings": run.box.settings(),
        "cells": {
            cell_key(c.point): {
                "orography_m": c.orography_m,
                "hours": int(c.times.size),
                "median_lowest_level_gap_m": (
                    float(np.nanmedian(c.lowest_level_gap_m))
                    if np.isfinite(c.lowest_level_gap_m).any()
                    else None
                ),
                "hours_with_no_valid_level": int((~np.isfinite(c.lowest_level_gap_m)).sum()),
            }
            for c in run.cells
        },
        "cell_hours": run.cell_hours,
        "tcc_hours_by_bin": {
            str(k): int(v) for k, v in zip(*np.unique(tbin, return_counts=True), strict=True)
        },
        "tcc_nonfinite": int((~np.isfinite(tcc)).sum()),
        "tcc_outside_0_1": int(tcc_out.sum()),
        "qc": qc.as_dict(),
        "inputs": [r.as_dict() for r in inputs],
        "cases": out_cases,
    }


def high_ground(summary: Mapping, min_orography_m: float) -> dict[str, object]:
    """Bias and RMSE of C − total cloud per case, pooled over the box's cells whose model
    ground is at or above ``min_orography_m`` (observatories sit on high ground), from
    the per-cell numbers: bias weighted by hours, RMSE as the root of the weighted mean
    square."""
    keys = [k for k, c in summary["cells"].items() if c["orography_m"] >= min_orography_m]
    cases = {}
    for label, d in summary["cases"].items():
        cells = [d["by_cell"][k] for k in keys if d["by_cell"][k]["n"]]
        n = sum(c["n"] for c in cells)
        cases[label] = {
            "n": n,
            "mean_bias": sum(c["n"] * c["mean_bias"] for c in cells) / n if n else None,
            "rmse": float(np.sqrt(sum(c["n"] * c["rmse"] ** 2 for c in cells) / n)) if n else None,
        }
    return {"min_orography_m": min_orography_m, "cells": len(keys), "cases": cases}


def box_agreement(summaries: Mapping[str, Mapping]) -> dict[str, dict[str, dict[float, float]]]:
    """``agreement[case][box][c0]`` from box summaries, the verdict's input."""
    out: dict[str, dict[str, dict[float, float]]] = {}
    for box, s in summaries.items():
        for label, c in s["cases"].items():
            out.setdefault(label, {})[box] = {
                c0: c["agreement"][f"{c0:g}"]["agreement"] for c0 in C0S
            }
    return out


def overall_agreement(summaries: Mapping[str, Mapping]) -> dict[str, dict[str, dict]]:
    """Per case and c₀: the agreement over all boxes, each box weighted equally (D69
    item 9), with the cell-hours behind it."""
    out: dict[str, dict[str, dict]] = {}
    labels = next(iter(summaries.values()))["cases"]
    for label in labels:
        out[label] = {}
        for c0 in C0S:
            k = f"{c0:g}"
            per = [s["cases"][label]["agreement"][k] for s in summaries.values()]
            out[label][k] = {
                "agreement": sum(t["agreement"] for t in per) / len(per),
                "cell_hours": sum(int(t["n"]) for t in per),
            }
    return out


def per_box_best(
    agreement: Mapping[str, Mapping[str, Mapping[float, float]]],
) -> dict[str, dict[str, dict[str, object]]]:
    """Per box and c₀, the candidate the switch rule would pick on that box and
    threshold alone, and its margin to ``KEEP_RULE`` in percentage points."""
    out: dict[str, dict[str, dict[str, object]]] = {}
    for box in agreement[KEEP_RULE]:
        out[box] = {}
        for c0 in C0S:
            best = max(VERDICT_CASES, key=lambda c: agreement[c][box][c0])
            margin = 100.0 * (agreement[best][box][c0] - agreement[KEEP_RULE][box][c0])
            out[box][f"{c0:g}"] = {"best": best, "margin_to_keep_pp": margin}
    return out


def golden_results(summaries: Mapping[str, Mapping], settings: Mapping[str, object]) -> list:
    """Headline numbers as informational golden results (``repro.golden``): per box and
    case the agreement at each c₀, the cell-hours, the mean bias and the RMSE; per
    verdict candidate (site ``all``) the mean agreement the switch rule uses."""
    from astroseeing.repro.golden import GoldenResult

    results = []
    all_inputs: list[dict[str, str]] = []
    for box, s in summaries.items():
        all_inputs += [r for r in s["inputs"] if r not in all_inputs]
        for label, c in s["cases"].items():
            stats: dict[str, float | int] = {
                f"agreement_c0_{c0:g}": c["agreement"][f"{c0:g}"]["agreement"] for c0 in C0S
            }
            stats["cell_hours"] = int(s["cell_hours"])
            stats["mean_bias"] = c["overall"]["mean_bias"]
            stats["rmse"] = c["overall"]["rmse"]
            results.append(
                GoldenResult(
                    site=box,
                    variant=label,
                    status="informational",
                    settings={**settings, "box": s["box_settings"]},
                    inputs=list(s["inputs"]),
                    statistics=stats,
                )
            )
    v = verdict(box_agreement(summaries), boxes=tuple(summaries))
    overall = overall_agreement(summaries)
    for label, mean in v.means.items():
        results.append(
            GoldenResult(
                site="all",
                variant=label,
                status="informational",
                settings=dict(settings),
                inputs=all_inputs,
                statistics={
                    "mean_agreement": mean,
                    **{f"agreement_c0_{k}": x["agreement"] for k, x in overall[label].items()},
                    "cell_hours": overall[label][f"{C0S[0]:g}"]["cell_hours"],
                },
            )
        )
    return results


# --- the three boxes on the NAS (D59 item 6) --------------------------------------------


def _axis(first: float, step: float, n: int = 5) -> tuple[float, ...]:
    return tuple(round(first + step * i, 2) for i in range(n))


def experiment_boxes(data_root: Path) -> list[BoxSpec]:
    """The Paranal box (2016-04 to 2018-01, all hours) and the two TMT boxes (2006–07,
    the 13 night hours K2 stored), each 5 × 5 cells, all stored cells used."""
    era5 = Path(data_root) / "era5"

    def spec(name, area, lat0, lon0, start, end, hours):
        return BoxSpec(
            name=name,
            pl_stores=tuple(sorted((era5 / "pl" / area).glob("*.zarr"))),
            sl_stores=tuple(sorted((era5 / "sl" / area).glob("*.zarr"))),
            static_store=era5 / "static" / area / "2023-01-01.zarr",
            lats=_axis(lat0, -0.25),
            lons=_axis(lon0, 0.25),
            start=start,
            end=end,
            expected=HourGrid(utc_hours=hours),
        )

    utc = dt.UTC
    return [
        spec("paranal", "paranal", -24.25, -71.0, dt.datetime(2016, 4, 1, tzinfo=utc),
             dt.datetime(2018, 2, 1, tzinfo=utc), tuple(range(24))),
        spec("tmt_spm", "tmt_spm", 31.5, -116.0, dt.datetime(2006, 1, 1, tzinfo=utc),
             dt.datetime(2008, 1, 1, tzinfo=utc), tuple(range(2, 15))),
        spec("tmt_mauna_kea", "tmt_mauna_kea", 20.25, -156.0, dt.datetime(2006, 1, 1, tzinfo=utc),
             dt.datetime(2008, 1, 1, tzinfo=utc), tuple(range(4, 17))),
    ]  # fmt: skip


def experiment_settings() -> dict[str, object]:
    """The settings every result of this experiment carries (hashed into the report)."""
    return {
        "experiment": "exp_overlap",
        "ticket": 139,
        "estimator": "nearest-surface (each stored cell its own site)",
        "cases": [
            {"label": c.label, "rule": c.rule, "decorrelation_length_m": c.decorrelation_length_m}
            for c in CASES
        ],
        "verdict_cases": list(VERDICT_CASES),
        "c0": list(C0S),
        "keep_rule": KEEP_RULE,
        "within_pp": WITHIN_PP,
        "tcc_bin_edges": list(TCC_BIN_EDGES),
        "low_cloud_present": LOW_CLOUD_PRESENT,
        "lowest_level_gap_edges_m": list(GAP_EDGES_M),
        "high_ground_m": HIGH_GROUND_M,
        "reference": "ERA5 total_cloud_cover at the same cell and hour",
    }


def run_experiment(data_root: Path) -> dict[str, object]:
    """Every box's summary and the verdict (D69 item 9's mean, D59 item 6's rule)."""
    summaries = {
        b.name: summarise_box(run_box(b, data_root=data_root)) for b in experiment_boxes(data_root)
    }
    agreement = box_agreement(summaries)
    v = verdict(agreement, boxes=tuple(summaries))
    return {
        "settings": experiment_settings(),
        "boxes": summaries,
        "overall_agreement": overall_agreement(summaries),
        "per_box_best": per_box_best(agreement),
        "high_ground": {b: high_ground(s, HIGH_GROUND_M) for b, s in summaries.items()},
        "verdict": v.as_dict(),
    }


def manifest_records(
    manifest: Path, refs: Sequence[Mapping[str, str]], data_root: Path
) -> list[dict[str, object]]:
    """Each store's manifest ingest id and request id, its hash compared with the
    manifest's; the manifest is opened read-only. A store without a successful ingest
    row gets ``None`` (reported, never guessed). The latest successful ingest wins."""
    import sqlite3

    con = sqlite3.connect(f"file:{Path(manifest)}?mode=ro", uri=True)
    try:
        out = []
        for ref in refs:
            row = con.execute(
                "SELECT i.id, f.request_id, i.content_sha256 FROM ingests i"
                " LEFT JOIN files f ON f.id = i.file_id"
                " WHERE i.store_path = ? AND i.ok = 1 ORDER BY i.id DESC LIMIT 1",
                (str(Path(data_root) / ref["store"]),),
            ).fetchone()
            out.append(
                {
                    "store": ref["store"],
                    "content_sha256": ref["content_sha256"],
                    "ingest_id": None if row is None else int(row[0]),
                    "request_id": None if row is None or row[1] is None else int(row[1]),
                    "manifest_sha256_equal": None
                    if row is None
                    else row[2] == ref["content_sha256"],
                }
            )
        return out
    finally:
        con.close()
