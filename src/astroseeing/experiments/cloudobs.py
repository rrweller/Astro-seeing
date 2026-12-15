"""Cloud above Paranal's height versus total cloud, against the cloud flag (#142).

D59 item 7 fixed the experiment, D69 item 9 made "beats" precise, D122d (Riley's
option 1) fixed the reference, and D126 records this ticket's choices.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from astroseeing.calibration.matching import SitePosition
from astroseeing.calibration.site_series import CellUse, site_model_series
from astroseeing.experiments import cloudflag
from astroseeing.experiments.bootstrap import RESAMPLES, paired_bootstrap_difference
from astroseeing.experiments.cloudflag import CHECK_UTC_HOURS, evening_of
from astroseeing.experiments.overlap import OverlapCase
from astroseeing.experiments.scores import CLEAR, CLOUDY, ClearCloudyTable, Label
from astroseeing.repro.reader import HourGrid, SiteReadError, StoreRef, read_surface, store_id
from astroseeing.solar.darkness import ASTRONOMICAL
from astroseeing.solar.sun import SunTable, solar_altitude_deg

if TYPE_CHECKING:
    from astroseeing.experiments.cadence import CadenceSite

#: Kerber et al.'s window, 00:00-08:00 UT, as the hh:00 hours 00 to 08 (the flag's own).
WINDOW_UTC_HOURS = CHECK_UTC_HOURS


def _add_new(into: list[StoreRef], refs: Sequence[StoreRef]) -> None:
    """Append the store refs not yet in ``into``, in order."""
    into += [r for r in refs if r not in into]


def _utc_hour(times: np.ndarray) -> np.ndarray:
    t = np.asarray(times, "datetime64[s]")
    return (t.astype("datetime64[h]") - t.astype("datetime64[D]")).astype(np.int64)


def model_night_labels(
    times: np.ndarray,
    cover: np.ndarray,
    c0: float,
    lon_deg: float,
    *,
    keep: np.ndarray | None = None,
) -> dict[np.datetime64, Label]:
    """Each Night's label from a model's hourly cloud, as the flag labels a Night
    (``cloudflag.night_status``): ``clear`` when none of its 00-08 UTC hours is above
    ``c0``, ``cloudy`` when one is.

    A Night with any of those hours absent from ``times`` gets ``None``, and so does one
    with a judged hour not finite (an unseen hour could be the cloudy one). ``keep``
    (one bool per hour) judges each Night on its kept window hours only (the dark-only
    sensitivity, D126); a Night with no kept window hour gets ``None``.
    """
    t = np.asarray(times, "datetime64[s]")
    c = np.asarray(cover, np.float64)
    if c.shape != t.shape:
        raise ValueError(f"{t.size} hours but {c.size} cloud values")
    ev = evening_of(t, lon_deg)
    win = np.isin(_utc_hour(t), WINDOW_UTC_HOURS)
    kept = np.ones(t.shape, bool) if keep is None else np.asarray(keep, bool)
    if kept.shape != t.shape:
        raise ValueError(f"{t.size} hours but {kept.size} keep flags")
    out: dict[np.datetime64, Label] = {}
    for night in np.unique(ev[win]):
        here = win & (ev == night)
        if np.unique(_utc_hour(t[here])).size != len(WINDOW_UTC_HOURS):
            out[night] = None
            continue
        vals = c[here & kept]
        if vals.size == 0 or not np.isfinite(vals).all():
            out[night] = None
        else:
            out[night] = CLOUDY if (vals > c0).any() else CLEAR
    return out


# --- coverage --------------------------------------------------------------------------

#: A year (or radiometer-year) is scored when its flag covers at least this share of its
#: dark hours (D69 item 9: "under half ... is reported, not scored").
MIN_COVERAGE = 0.5


def night_year(evenings: np.ndarray) -> np.ndarray:
    """The flag's year of each Night: the year of its 00-08 UTC hours, i.e. of the day
    after its evening (D122a: the Night of 31 December belongs to the next year)."""
    ev = np.asarray(evenings, "datetime64[D]") + np.timedelta64(1, "D")
    return ev.astype("datetime64[Y]").astype(np.int64) + 1970


def coverage(
    years: np.ndarray,
    dark: np.ndarray,
    covered: np.ndarray,
    *,
    report_years: Sequence[int] = (),
) -> dict[int, dict]:
    """Per year: its dark hours, those the flag covers, the share, and whether the year
    is scored (share ≥ :data:`MIN_COVERAGE`). One value per hour in each array; each of
    ``report_years`` is reported even with no hour (no dark hour, not scored)."""
    y = np.asarray(years, np.int64)
    d = np.asarray(dark, bool)
    c = np.asarray(covered, bool)
    if not (y.shape == d.shape == c.shape):
        raise ValueError("years, dark and covered need one value per hour each")
    out: dict[int, dict] = {}
    for year in sorted(set(np.unique(y).tolist()) | {int(r) for r in report_years}):
        n = int((d & (y == year)).sum())
        k = int((d & c & (y == year)).sum())
        share = k / n if n else None
        out[int(year)] = {
            "dark_hours": n,
            "covered_dark_hours": k,
            "share": share,
            "scored": share is not None and share >= MIN_COVERAGE,
        }
    return out


# --- scores ------------------------------------------------------------------------------

#: Label codes as the flag stores hold them (``cloudflag``).
CODE_CLEAR, CODE_CLOUDY, CODE_NONE = (int(x) for x in (cloudflag.CLEAR, cloudflag.CLOUDY,
                                                        cloudflag.NO_DATA))  # fmt: skip
#: A code's label (``scores``: "clear", "cloudy", None) and back.
_TEXT: dict[int, Label] = {CODE_CLEAR: CLEAR, CODE_CLOUDY: CLOUDY, CODE_NONE: None}
_CODE = {text: code for code, text in _TEXT.items()}


def heidke(method: np.ndarray, observed: np.ndarray) -> float | None:
    """The Heidke skill score of ``method``'s codes against ``observed``'s, over rows
    where both have a label; ``None`` where its denominator is 0. The same formula as
    ``scores.ClearCloudyTable`` (D118 item 7), on arrays, for the bootstrap."""
    m = np.asarray(method)
    o = np.asarray(observed)
    both = (m != CODE_NONE) & (o != CODE_NONE)
    mc, oc = m[both] == CODE_CLEAR, o[both] == CODE_CLEAR
    a = int((mc & oc).sum())
    b = int((mc & ~oc).sum())
    c = int((~mc & oc).sum())
    d = int((~mc & ~oc).sum())
    den = (a + c) * (c + d) + (a + b) * (b + d)
    return None if den == 0 else 2.0 * (a * d - b * c) / den


def _table(method: np.ndarray, observed: np.ndarray) -> dict[str, Any]:
    t = ClearCloudyTable.from_labels(
        [_TEXT[int(x)] for x in method], [_TEXT[int(x)] for x in observed]
    )
    return t.to_dict()


def compare(
    evenings: np.ndarray,
    method_a: np.ndarray,
    method_b: np.ndarray,
    observed: np.ndarray,
    *,
    seed: int,
    site: str = "paranal",
    resamples: int = RESAMPLES,
) -> dict[str, Any]:
    """Two methods' label codes against ``observed``'s on the same rows (Nights or
    hours, each with its Night's evening): each one's 2×2 table and scores, and the
    Heidke difference A − B with its 90 % paired block-bootstrap interval (D69 item 9,
    ``experiments.bootstrap``; it informs, never decides).

    A row is scored when ``observed`` and both methods have a label; the others are
    counted (``observed_missing`` first, then ``method_missing``), never scored by one
    method alone.
    """
    ev = np.asarray(evenings, "datetime64[D]")
    a, b, o = (np.asarray(x, np.int8) for x in (method_a, method_b, observed))
    if not (ev.shape == a.shape == b.shape == o.shape):
        raise ValueError("evenings and the three label arrays need one value per row each")
    has_obs = o != CODE_NONE
    scored = has_obs & (a != CODE_NONE) & (b != CODE_NONE)
    ev, a, b, o = ev[scored], a[scored], b[scored], o[scored]
    out: dict[str, Any] = {
        "rows": int(scored.sum()),
        "unscored": {
            "observed_missing": int((~has_obs).sum()),
            "method_missing": int((has_obs & ~scored).sum()),
        },
        "a": _table(a, o),
        "b": _table(b, o),
        "heidke_difference": None,
    }
    if out["rows"]:
        diff = paired_bootstrap_difference(
            [site] * out["rows"],
            ev.astype(object).tolist(),
            lambda idx: heidke(a[idx], o[idx]),
            lambda idx: heidke(b[idx], o[idx]),
            seed=seed,
            resamples=resamples,
        )
        out["heidke_difference"] = dataclasses.asdict(diff)
    return out


# --- the switch rule ---------------------------------------------------------------------

#: The two thresholds (D59 item 7): an hour or Night is clear when its value is ≤ c₀.
C0S = (0.1, 0.2)

SWITCH_RULE = (
    "C at the site's height beats total cloud when its Heidke score is higher at both "
    "c0 = 0.1 and 0.2 on the scored years pooled (D59 item 7, D69 item 9). One threshold "
    "each way, a tie or an undefined score counts as not beating, and goes to Riley."
)


def switch_rule(
    heidke_c: dict[float, float | None], heidke_tcc: dict[float, float | None]
) -> dict[str, Any]:
    """D69 item 9's rule on the pooled Heidke scores per c₀ (:data:`C0S`)."""
    per = {}
    for c0 in C0S:
        hc, ht = heidke_c[c0], heidke_tcc[c0]
        higher = hc is not None and ht is not None and hc > ht
        per[f"{c0:g}"] = {"c": hc, "total_cloud": ht, "c_higher": higher}
    n = sum(p["c_higher"] for p in per.values())
    outcome = "beats" if n == len(C0S) else "does not beat" if n == 0 else "split"
    return {
        "rule": SWITCH_RULE,
        "per_c0": per,
        "beats": outcome == "beats",
        "outcome": outcome,
        "ask_riley": outcome != "beats",
    }


# --- where the two disagree ---------------------------------------------------------------


def _one_way(rows: np.ndarray, n: int, observed: np.ndarray) -> dict[str, Any]:
    o = observed[rows]
    return {
        "rows": int(rows.sum()),
        "share": int(rows.sum()) / n if n else None,
        "flag": {
            "clear": int((o == CODE_CLEAR).sum()),
            "cloudy": int((o == CODE_CLOUDY).sum()),
            "none": int((o == CODE_NONE).sum()),
        },
    }


def disagreements(c: np.ndarray, tcc: np.ndarray, observed: np.ndarray) -> dict[str, Any]:
    """Over the rows where both C and total cloud have a label: how often C is clear and
    total cloud is not (the case cloud above a height exists for: a summit above a cloud
    deck), how often the reverse, and the flag's labels on each (``none``: no label)."""
    c, t, o = (np.asarray(x, np.int8) for x in (c, tcc, observed))
    both = (c != CODE_NONE) & (t != CODE_NONE)
    n = int(both.sum())
    return {
        "rows": n,
        "c_clear_tcc_cloudy": _one_way(both & (c == CODE_CLEAR) & (t == CODE_CLOUDY), n, o),
        "tcc_clear_c_cloudy": _one_way(both & (t == CODE_CLEAR) & (c == CODE_CLOUDY), n, o),
    }


# --- the model's cloud at the site --------------------------------------------------------

#: C's overlap rules (ticket #142 and its comment of 2026-12-11, D123): maximum-random
#: (the code's default, D6, the headline), random (the overlap check's winner) and
#: exponential-random at 2 km (informational).
CLOUD_CASES = (
    OverlapCase("max-random"),
    OverlapCase("random"),
    OverlapCase("exp-random", 2000.0),
)
TCC_BLEND, TCC_NEAREST = "blend", "nearest"


@dataclass(frozen=True)
class ModelCloud:
    """The model's hourly cloud at a site: C at the site's height per overlap case
    (``CLOUD_CASES`` labels), and total cloud blended over C's cells with C's weights
    (``blend``) or at the nearest grid point alone (``nearest``)."""

    times: np.ndarray  # datetime64[s]
    c: dict[str, np.ndarray]
    tcc: dict[str, np.ndarray]
    cells: tuple[CellUse, ...]
    nearest_point: tuple[float, float]
    inputs: tuple[StoreRef, ...]
    qc: dict[str, dict[str, Any]]


def _nearest(points: Sequence[tuple[float, float]], lat: float, lon: float) -> tuple[float, float]:
    """The nearest of ``points`` in latitude and in longitude separately (the reader's
    ``Nearest`` rule); a site halfway between two is an error, not a silent pick."""
    pick = []
    for axis, x in ((0, lat), (1, lon)):
        vals = sorted({p[axis] for p in points})
        dist = [abs(v - x) for v in vals]
        best = min(dist)
        if sum(np.isclose(d, best, rtol=0.0, atol=1e-9) for d in dist) > 1:
            raise SiteReadError(f"the site lies halfway between grid points on axis {axis}")
        pick.append(vals[dist.index(best)])
    return (pick[0], pick[1])


def model_cloud(
    stores: Sequence[Path],
    *,
    static_store: Path,
    point_stores: Sequence[Path],
    lat: float,
    lon: float,
    elevation_m: float,
    start: dt.datetime,
    end: dt.datetime,
    expected: HourGrid,
    cases: Sequence[OverlapCase] = CLOUD_CASES,
    data_root: Path | None = None,
) -> ModelCloud:
    """C at the site's height (``product`` estimator, ``calibration.site_model_series``)
    under each overlap case, and ERA5's total cloud from the point-fetch stores at the
    same cells, over the hours of the pressure-level stores (``expected``).

    The point stores hold every hour; they are read with every hour expected over
    [start, end) and then cut to C's hours, which must all be there.
    """
    c: dict[str, np.ndarray] = {}
    qc: dict[str, dict[str, Any]] = {}
    inputs: list[StoreRef] = []
    times = cells = None
    for case in cases:
        sms = site_model_series(
            stores, static_store=static_store, lat=lat, lon=lon, elevation_m=elevation_m,
            start=start, end=end, expected=expected, estimator="product", overlap=case.rule,
            decorrelation_length_m=case.decorrelation_length_m, data_root=data_root,
        )  # fmt: skip
        if times is None:
            times, cells = sms.times, sms.cells
        elif not np.array_equal(times, sms.times) or cells != sms.cells:
            raise SiteReadError(f"overlap case {case.label} read other hours or cells")
        if sms.cloud_above_observer is None:
            raise SiteReadError(f"overlap case {case.label} gave no cloud above the site")
        c[case.label] = sms.cloud_above_observer
        qc[case.label] = sms.qc.as_dict()
        _add_new(inputs, sms.inputs)
    if times is None or cells is None:
        raise ValueError("model_cloud needs at least one overlap case")

    per_cell = []
    for cell in cells:
        sv = read_surface(
            point_stores, lat=cell.point[0], lon=cell.point[1],
            variables=["total_cloud_cover"], start=start, end=end, expected=HourGrid(),
            data_root=data_root,
        )  # fmt: skip
        take = np.isin(sv.times, times)
        if not np.array_equal(sv.times[take], times):
            raise SiteReadError(f"total cloud at {cell.point} lacks some of C's hours")
        per_cell.append(np.asarray(sv.values["total_cloud_cover"], np.float64)[take])
        _add_new(inputs, sv.inputs)
    weights = np.array([cell.weight for cell in cells])
    values = np.stack(per_cell)
    near = _nearest([cell.point for cell in cells], lat, lon)
    k = [cell.point for cell in cells].index(near)
    return ModelCloud(
        times=times,
        c=c,
        tcc={TCC_BLEND: weights @ values, TCC_NEAREST: values[k]},
        cells=cells,
        nearest_point=near,
        inputs=tuple(inputs),
        qc=qc,
    )


# --- the flag stores ----------------------------------------------------------------------

#: The label coding the flag stores must carry (``cloudflag``: CLEAR, CLOUDY, NO_DATA).
FLAG_CODING = {"clear": CODE_CLEAR, "cloudy": CODE_CLOUDY, "no_data": CODE_NONE}
#: The hourly flags, by the name used here, and their arrays in the hourly store.
HOURLY_FLAGS = {
    "reference": "reference_label",  # radiometer 1 on agreeing Nights (D122d item 3)
    "r1": "label_r1",
    "r2": "label_r2",
    "r3": "label_r3",
    "combined": "label",  # the radiometers combined (D122 item 5)
}


@dataclass(frozen=True)
class FlagReference:
    """Kerber et al.'s nightly label (the main reference, D122d item 1) and the hourly
    flags (``HOURLY_FLAGS``), as codes 0 clear, 1 cloudy, -1 no label."""

    nights: np.ndarray  # datetime64[D], the evening
    night_label: np.ndarray  # int8
    hours: np.ndarray  # datetime64[s]
    hourly: dict[str, np.ndarray]
    inputs: tuple[StoreRef, ...]


def _open_flag(path: Path) -> Any:
    import zarr

    g = zarr.open_group(str(path), mode="r", zarr_format=3)
    coding = dict(g.attrs.get("labels") or {})
    if coding != FLAG_CODING:
        raise ValueError(f"{path}: label coding {coding}, expected {FLAG_CODING}")
    if not g.attrs.get("content_sha256"):
        raise SiteReadError(f"{path}: no content_sha256 attribute")
    return g


def read_flag(
    nightly_store: Path, hourly_store: Path, *, data_root: Path | None = None
) -> FlagReference:
    """The flag stores of ticket #138 (``/data/astro/validation/cloud-flag/``)."""
    n = _open_flag(nightly_store)
    h = _open_flag(hourly_store)
    nights = np.asarray(n["night"][...], np.int64).astype("datetime64[s]").astype("datetime64[D]")
    hours = np.asarray(h["time"][...], np.int64).astype("datetime64[s]")
    return FlagReference(
        nights=nights,
        night_label=np.asarray(n["label"][...], np.int8),
        hours=hours,
        hourly={k: np.asarray(h[v][...], np.int8) for k, v in HOURLY_FLAGS.items()},
        inputs=tuple(
            StoreRef(store_id(Path(p), data_root), str(g.attrs["content_sha256"]))
            for p, g in ((nightly_store, n), (hourly_store, h))
        ),
    )


# --- scoring the experiment -----------------------------------------------------------------

#: The bootstrap's seed for every comparison (D126 item 6).
SEED = 142
#: The references (D126 item 5): Kerber et al.'s nightly label (headline), the same with
#: dark-only model Nights, and each hourly flag.
NIGHTLY, NIGHTLY_DARK = "nightly", "nightly-dark"
HOURLY_REFERENCES = {f"hourly-{k}": k for k in HOURLY_FLAGS}
REFERENCES = (NIGHTLY, NIGHTLY_DARK, *HOURLY_REFERENCES)
#: The comparisons, method A against method B (D126 item 5); the first is the headline.
TCC_KEYS = {TCC_BLEND: "tcc-blend", TCC_NEAREST: "tcc-nearest"}
#: Each case of C against blended total cloud, then the headline case against the nearest
#: point alone, then maximum-random against random.
COMPARISONS = (
    *((case.label, TCC_KEYS[TCC_BLEND]) for case in CLOUD_CASES),
    (CLOUD_CASES[0].label, TCC_KEYS[TCC_NEAREST]),
    (CLOUD_CASES[0].label, CLOUD_CASES[1].label),
)
#: The references whose disagreements are counted: the nightly label and two hourly flags.
DISAGREEMENT_REFERENCES = (NIGHTLY, *(f"hourly-{k}" for k in ("reference", "r1")))


def comparison_key(a: str, b: str) -> str:
    return f"{a}_vs_{b}"


HEADLINE = comparison_key(*COMPARISONS[0])


def _codes(values: np.ndarray, c0: float) -> np.ndarray:
    v = np.asarray(values, np.float64)
    out = np.where(v <= c0, CODE_CLEAR, CODE_CLOUDY).astype(np.int8)
    out[~np.isfinite(v)] = CODE_NONE
    return out


def _at(times: np.ndarray, flag_hours: np.ndarray, codes: np.ndarray) -> np.ndarray:
    """The flag's codes at ``times`` (no label where the flag has no such hour). The
    flag's hours must be strictly increasing."""
    if flag_hours.size == 0:
        return np.full(times.shape, CODE_NONE, np.int8)
    if not (np.diff(flag_hours) > np.timedelta64(0, "s")).all():
        raise ValueError("the flag's hours are not strictly increasing")
    i = np.clip(np.searchsorted(flag_hours, times), 0, flag_hours.size - 1)
    return np.where(flag_hours[i] == times, codes[i], CODE_NONE).astype(np.int8)


def _compare_years(
    ev: np.ndarray,
    years: np.ndarray,
    scored: list[int],
    a: np.ndarray,
    b: np.ndarray,
    obs: np.ndarray,
    seed: int,
    resamples: int,
) -> dict[str, Any]:
    def one(sel: np.ndarray) -> dict[str, Any]:
        return compare(ev[sel], a[sel], b[sel], obs[sel], seed=seed, resamples=resamples)

    return {
        "pooled": one(np.isin(years, scored)) if scored else None,
        "per_year": {str(y): one(years == y) for y in scored},
    }


def score_experiment(
    model: ModelCloud,
    flag: FlagReference,
    *,
    site: SitePosition,
    sun: SunTable,
    years: Sequence[int] | None = None,
    seed: int = SEED,
    resamples: int = RESAMPLES,
) -> dict[str, Any]:
    """Every reference, threshold and comparison (D126), the coverage, the switch rule
    on each comparison against total cloud, the verdict (nightly label, headline) and
    the disagreements. ``years``: the flag's years to look at (default: every year the
    model's hours fall in)."""
    t = np.asarray(model.times, "datetime64[s]")
    gha, dec = sun.at(t.astype(np.int64).astype(np.float64))
    dark = solar_altitude_deg(site.lat_deg, site.lon_deg, gha, dec) < ASTRONOMICAL
    ev_h = evening_of(t, site.lon_deg)
    yr_h = night_year(ev_h)
    years = sorted({int(y) for y in yr_h}) if years is None else sorted(years)
    in_years = np.isin(yr_h, years)
    hourly_flags = {
        name: _at(t, np.asarray(flag.hours, "datetime64[s]"), flag.hourly[k])
        for name, k in HOURLY_REFERENCES.items()
    }
    labelled = flag.nights[flag.night_label != CODE_NONE]
    covered = {NIGHTLY: np.isin(ev_h, labelled)}
    covered[NIGHTLY_DARK] = covered[NIGHTLY]
    covered.update({name: codes != CODE_NONE for name, codes in hourly_flags.items()})
    cov = {
        ref: coverage(yr_h[in_years], dark[in_years], covered[ref][in_years], report_years=years)
        for ref in REFERENCES
    }
    twilight = {
        name: {y: int((in_years & ~dark & (codes != CODE_NONE) & (yr_h == y)).sum()) for y in years}
        for name, codes in hourly_flags.items()
    }
    scored = {ref: [y for y in years if cov[ref][y]["scored"]] for ref in REFERENCES}

    quantity = {**model.c, **{TCC_KEYS[k]: v for k, v in model.tcc.items()}}
    night_ev = np.asarray(flag.nights, "datetime64[D]")
    night_yr = night_year(night_ev)
    night_rows = np.isin(night_yr, years)
    references: dict[str, dict] = {}
    disagree: dict[str, dict] = {ref: {} for ref in DISAGREEMENT_REFERENCES}
    for c0 in C0S:
        key = f"{c0:g}"
        nightly_codes: dict[str, dict[str, np.ndarray]] = {NIGHTLY: {}, NIGHTLY_DARK: {}}
        for q, v in quantity.items():
            for ref, keep in ((NIGHTLY, None), (NIGHTLY_DARK, dark)):
                lab = model_night_labels(t, v, c0, site.lon_deg, keep=keep)
                nightly_codes[ref][q] = np.array([_CODE[lab.get(n)] for n in night_ev], np.int8)
        hourly_codes = {q: _codes(v, c0) for q, v in quantity.items()}
        for ref in REFERENCES:
            per: dict[str, Any] = {}
            for a, b in COMPARISONS:
                if ref in nightly_codes:
                    rows = night_rows
                    ev, yr, obs = night_ev[rows], night_yr[rows], flag.night_label[rows]
                    ma, mb = nightly_codes[ref][a][rows], nightly_codes[ref][b][rows]
                else:
                    rows = in_years & dark
                    ev, yr, obs = ev_h[rows], yr_h[rows], hourly_flags[ref][rows]
                    ma, mb = hourly_codes[a][rows], hourly_codes[b][rows]
                per[comparison_key(a, b)] = _compare_years(
                    ev, yr, scored[ref], ma, mb, obs, seed, resamples
                )
            references.setdefault(ref, {})[key] = per
        head_a, head_b = COMPARISONS[0]
        disagree[NIGHTLY][key] = disagreements(
            nightly_codes[NIGHTLY][head_a][night_rows],
            nightly_codes[NIGHTLY][head_b][night_rows],
            flag.night_label[night_rows],
        )
        rows = in_years & dark
        for ref in DISAGREEMENT_REFERENCES[1:]:
            disagree[ref][key] = disagreements(
                hourly_codes[head_a][rows], hourly_codes[head_b][rows], hourly_flags[ref][rows]
            )

    switch: dict[str, dict] = {}
    for ref in REFERENCES:
        for a, b in COMPARISONS:
            if b not in TCC_KEYS.values():
                continue
            k = comparison_key(a, b)
            pooled = {c0: references[ref][f"{c0:g}"][k]["pooled"] for c0 in C0S}
            if any(p is None for p in pooled.values()):
                switch.setdefault(ref, {})[k] = None
                continue
            switch.setdefault(ref, {})[k] = switch_rule(
                {c0: p["a"]["heidke"] for c0, p in pooled.items()},
                {c0: p["b"]["heidke"] for c0, p in pooled.items()},
            )
    return {
        "years": years,
        "scored_years": scored,
        "coverage": cov,
        "labelled_twilight_hours": twilight,
        "references": references,
        "switch": switch,
        "verdict": switch[NIGHTLY][HEADLINE],
        "disagreements": disagree,
    }


# --- the experiment on the NAS stores -------------------------------------------------------

#: The flag's years (D59 item 7); only years the coverage rule passes are scored.
YEARS = (2021, 2023, 2025)
SITE_KEY = "haslebacher2022/paranal"
#: The Chile stores' hours (23-11 UTC, D59).
CHILE_HOURS = HourGrid(utc_hours=(23, *range(12)))
FLAG_DIR = Path("validation") / "cloud-flag"
FLAG_NIGHTLY = FLAG_DIR / "paranal-lhatpro-irt-1_dfa-nights_2021-2023-2025_v1.zarr"
FLAG_HOURLY = FLAG_DIR / "paranal-lhatpro_2021-2023-2025_v1.zarr"


def experiment_settings() -> dict[str, Any]:
    """The settings every result of this experiment carries (hashed into the report)."""
    return {
        "experiment": "exp_cloud_obs",
        "ticket": 142,
        "site": SITE_KEY,
        "years": list(YEARS),
        "estimator": "product (four cells, blended in C, at the site's GLO-30 height)",
        "cloud_cases": [c.label for c in CLOUD_CASES],
        "total_cloud": "point-fetch stores at C's cells: blended with C's weights; nearest alone",
        "c0": list(C0S),
        "clear": "value <= c0",
        "night_label_utc_hours": list(WINDOW_UTC_HOURS),
        "dark": f"Sun below {ASTRONOMICAL:g} deg at hh:00",
        "min_coverage": MIN_COVERAGE,
        "references": list(REFERENCES),
        "comparisons": [comparison_key(a, b) for a, b in COMPARISONS],
        "headline": {"reference": NIGHTLY, "comparison": HEADLINE},
        "bootstrap": {"seed": SEED, "resamples": RESAMPLES, "block_nights": 7},
        "switch_rule": SWITCH_RULE,
        "flag_stores": [FLAG_NIGHTLY.as_posix(), FLAG_HOURLY.as_posix()],
    }


def _site() -> CadenceSite:
    """Paranal, at its committed GLO-30 height (the cadence experiment's site list)."""
    from astroseeing.experiments.cadence import experiment_sites

    for _, s in experiment_sites():
        if s.key == SITE_KEY:
            return s
    raise ValueError(f"{SITE_KEY}: not among the experiment sites")


def read_model(data_root: Path, years: Sequence[int] = YEARS) -> ModelCloud:
    """C and total cloud at Paranal's GLO-30 height for each year, laid end to end."""
    site = _site()
    era5 = Path(data_root) / "era5"
    points = sorted((era5 / "sl_timeseries" / "chile").glob("*/tcc_20210101-20251231.zarr"))
    if not points:
        raise FileNotFoundError("no total-cloud point-fetch stores for Chile 2021-2025")
    parts = []
    for y in years:
        stores = sorted((era5 / "pl" / "chile").glob(f"{y}-*.zarr"))
        if len(stores) != 12:
            raise FileNotFoundError(f"{len(stores)} Chile pressure-level stores for {y}, not 12")
        parts.append(
            model_cloud(
                stores,
                static_store=era5 / "static" / "chile" / "2023-01-01.zarr",
                point_stores=points,
                lat=site.lat,
                lon=site.lon,
                elevation_m=site.height_m,
                start=dt.datetime(y, 1, 1, tzinfo=dt.UTC),
                end=dt.datetime(y + 1, 1, 1, tzinfo=dt.UTC),
                expected=CHILE_HOURS,
                data_root=data_root,
            )
        )
    first = parts[0]
    for p in parts[1:]:
        if p.cells != first.cells or p.nearest_point != first.nearest_point:
            raise SiteReadError("the years read different cells")
    inputs: list[StoreRef] = []
    for p in parts:
        _add_new(inputs, p.inputs)
    return ModelCloud(
        times=np.concatenate([p.times for p in parts]),
        c={k: np.concatenate([p.c[k] for p in parts]) for k in first.c},
        tcc={k: np.concatenate([p.tcc[k] for p in parts]) for k in first.tcc},
        cells=first.cells,
        nearest_point=first.nearest_point,
        inputs=tuple(inputs),
        qc={str(y): p.qc for y, p in zip(years, parts, strict=True)},
    )


def run_experiment(data_root: Path, sun: SunTable | None = None) -> dict[str, Any]:
    """The whole experiment: read the model and the flag, score everything (D126)."""
    from astroseeing.calibration.matching import sun_table_for_nights

    site = _site()
    model = read_model(data_root)
    flag = read_flag(data_root / FLAG_NIGHTLY, data_root / FLAG_HOURLY, data_root=data_root)
    if sun is None:
        sun = sun_table_for_nights([dt.date(YEARS[0] - 1, 12, 30), dt.date(YEARS[-1], 12, 31)])
    pos = SitePosition(site.name, site.lat, site.lon)
    out = score_experiment(model, flag, site=pos, sun=sun, years=YEARS)
    return {
        "settings": experiment_settings(),
        "site": {"key": SITE_KEY, "lat": site.lat, "lon": site.lon, "height_m": site.height_m},
        "model": {
            "hours": int(model.times.size),
            "cells": [c.as_dict() for c in model.cells],
            "nearest_point": list(model.nearest_point),
            "qc": model.qc,
        },
        "inputs": [r.as_dict() for r in (*model.inputs, *flag.inputs)],
        **out,
    }


def _stats(prefix: str, table: dict[str, Any]) -> dict[str, float | int]:
    keys = ("both_clear", "false_clear", "missed_clear", "both_cloudy", "hit_rate",
            "false_clear_rate", "heidke")  # fmt: skip
    return {f"{prefix}{k}": table[k] for k in keys if table[k] is not None}


def golden_results(out: dict[str, Any], settings: dict[str, Any]) -> list:
    """Headline numbers as informational golden results (``repro.golden``): per
    reference, c₀ and comparison, the pooled tables and scores of both methods and the
    Heidke difference with its interval; the switch rule per reference and comparison;
    the coverage per reference and year."""
    from astroseeing.repro.golden import GoldenResult

    inputs = list(out.get("inputs", []))
    site = out.get("site", {}).get("key", SITE_KEY)
    results = []

    def add(variant: str, stats: dict[str, float | int]) -> None:
        results.append(
            GoldenResult(
                site=site,
                variant=variant,
                status="informational",
                settings=dict(settings),
                inputs=inputs,
                statistics=stats,
            )
        )

    for ref, per_c0 in out["references"].items():
        for c0, per in per_c0.items():
            for comp, res in per.items():
                for label, r in (("pooled", res["pooled"]), *res["per_year"].items()):
                    if r is None:
                        continue
                    stats: dict[str, float | int] = {"rows": r["rows"]}
                    stats |= _stats("a_", r["a"]) | _stats("b_", r["b"])
                    d = r["heidke_difference"] or {}
                    for k in ("difference", "low", "high", "undefined_resamples"):
                        if d.get(k) is not None:
                            stats[f"heidke_{k}"] = d[k]
                    add(f"{ref}/c{c0}/{comp}/{label}", stats)
    for ref, per in out["switch"].items():
        for comp, v in per.items():
            if v is not None:
                stats = {"beats": int(v["beats"])}
                stats |= {f"c_higher_c{k}": int(p["c_higher"]) for k, p in v["per_c0"].items()}
                add(f"verdict/{ref}/{comp}", stats)
    for ref, years in out["coverage"].items():
        stats = {}
        for y, c in years.items():
            stats[f"dark_hours_{y}"] = c["dark_hours"]
            stats[f"covered_dark_hours_{y}"] = c["covered_dark_hours"]
        add(f"coverage/{ref}", stats)
    return results
