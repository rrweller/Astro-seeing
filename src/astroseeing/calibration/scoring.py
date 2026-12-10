"""Scoring and the gated checks (ticket #120; D58 item 8, D68, D107; spec #108
Implementation Decision 6).

**Calibrated sets.** :func:`calibrate` applies a Cₙ² model's numbers to one matched
set: per matched hour J_cal = K · b + x · g (D58 item 1), each scored Night's model
median taken in J over its matched hours and converted to seeing (D58 item 6). MASS
seeing takes K alone: a ground-layer term near the ground is below what MASS sees.

**Statistics** (reported, not gated), per Cₙ² model × ground-layer option × site ×
quantity, by :func:`score_set`: Nights and hours; the matched set's coverage and
reasons; bias (model − measured), RMSE, Pearson r and Spearman ρ (average ranks for
ties), nightly and hourly; the RMSE of the constant baseline; Q1, median, Q3 of nightly
medians (numpy's linear rule) on both sides and the model ÷ measured IQR ratio; the
fraction of Nights strictly below 0.6, 0.8 and 1.0″ on both sides; bias by season (DJF,
MAM, JJA, SON by evening date) and by year. A statistic with nothing to compute it on
(no pair, no spread) is ``None``, never 0.

**The constant baseline** (D68): one constant per quantity, the equal-site-weight mean
of the fit sites' medians of measured nightly medians (:func:`baseline_constants`).
MASS seeing at a 1 km and at a 0.5 km split are separate quantities.

**The gated checks** (D19, D58 item 8): |bias| ≤ 0.10″ for MASS seeing and ≤ 0.15″
for total seeing, each site on its own, judged on the point estimate (the site's mean
nightly-median bias over its held-out Nights). Each check prints its 90% interval
from the block bootstrap (7-Night blocks within a site and year, 1,000 resamples) and
says "interval crosses the limit" when the limit, or minus the limit, lies strictly
inside it. MASS seeing is judged at each source's stated split: 1 km above the site
for ESO, 0.5 km for TMT. A check with no scored Night fails.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal

import numpy as np
from scipy.stats import rankdata

from astroseeing.calibration.fit import DEFAULT_SEED, OPTIONS, SEASONS, unit_lookup
from astroseeing.calibration.matching import MatchedSet, ModelSeries
from astroseeing.experiments.bootstrap import night_blocks
from astroseeing.physics.optics import seeing_arcsec

#: The quantities scored, and their kind: what a gated check calls them.
QUANTITIES: Mapping[str, str] = MappingProxyType(
    {"mass_seeing_1km": "mass", "mass_seeing_0.5km": "mass", "total_seeing": "total"}
)
#: The MASS-seeing quantity each source states (D58 item 7): ESO's MASS sees above
#: 1 km, TMT's above 0.5 km. The other split is a sensitivity, never gated.
STATED_MASS: Mapping[str, str] = MappingProxyType(
    {"eso": "mass_seeing_1km", "tmt": "mass_seeing_0.5km"}
)
TOTAL = "total_seeing"
#: Candidate good-night limits (arcsec): evidence only, not chosen limits (D58 item 8).
THRESHOLDS = (0.6, 0.8, 1.0)
#: D19's limits on |bias| (arcsec), by kind.
LIMITS: Mapping[str, float] = MappingProxyType({"mass": 0.10, "total": 0.15})
PERCENTILES = (5.0, 95.0)
RESAMPLES = 1000

Kind = Literal["mass", "total"]


def quantity_kind(quantity: str) -> str:
    if quantity not in QUANTITIES:
        raise ValueError(f"quantity must be one of {sorted(QUANTITIES)}, got {quantity!r}")
    return QUANTITIES[quantity]


# --- the statistics ---------------------------------------------------------------------


def _finite(values: Sequence[float] | np.ndarray) -> np.ndarray:
    a = np.asarray(values, np.float64)
    if not np.isfinite(a).all():
        raise ValueError("a scored value is not finite")
    return a


def _pearson(a: np.ndarray, b: np.ndarray) -> float | None:
    if a.size < 2 or a.std() == 0 or b.std() == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def compare(
    model: Sequence[float] | np.ndarray,
    measured: Sequence[float] | np.ndarray,
    *,
    baseline: float | None = None,
) -> dict[str, Any]:
    """Pairs of model and measured seeing (arcsec): n, bias (model − measured), RMSE,
    Pearson r, Spearman ρ (average ranks for ties), and the RMSE of the constant
    ``baseline`` against the measured values (None without one)."""
    m, o = _finite(model), _finite(measured)
    if m.shape != o.shape or m.ndim != 1:
        raise ValueError(f"model {m.shape} and measured {o.shape} must be 1-D and alike")
    n = int(m.size)
    if n == 0:
        return {
            "n": 0,
            "bias": None,
            "rmse": None,
            "pearson": None,
            "spearman": None,
            "baseline_rmse": None,
        }
    d = m - o
    return {
        "n": n,
        "bias": float(d.mean()),
        "rmse": float(np.sqrt((d**2).mean())),
        "pearson": _pearson(m, o),
        "spearman": _pearson(rankdata(m), rankdata(o)),
        "baseline_rmse": None
        if baseline is None
        else float(np.sqrt(((float(baseline) - o) ** 2).mean())),
    }


def quartiles(values: Sequence[float] | np.ndarray) -> tuple[float | None, ...]:
    """Q1, median and Q3 (numpy's linear rule); Nones for no value."""
    v = _finite(values)
    if v.size == 0:
        return (None, None, None)
    return tuple(float(q) for q in np.percentile(v, [25.0, 50.0, 75.0]))


def iqr_ratio(
    model: Sequence[float] | np.ndarray, measured: Sequence[float] | np.ndarray
) -> float | None:
    """Model IQR ÷ measured IQR; None when either is empty or the measured IQR is 0."""
    qm, qo = quartiles(model), quartiles(measured)
    if qm[0] is None or qo[0] is None:
        return None
    iqr_o = qo[2] - qo[0]
    return None if iqr_o == 0 else float((qm[2] - qm[0]) / iqr_o)


def _key(t: float) -> str:
    return f"{t:.1f}"


def fraction_below(
    values: Sequence[float] | np.ndarray, thresholds: Sequence[float] = THRESHOLDS
) -> dict[str, float | None]:
    """The fraction of values strictly below each threshold; None for no value."""
    v = _finite(values)
    return {_key(t): None if v.size == 0 else float((v < t).mean()) for t in thresholds}


# --- calibrated sets --------------------------------------------------------------------


@dataclass(frozen=True)
class CalibratedSet:
    """One matched set with a Cₙ² model's numbers applied: per scored Night, the model
    and measured nightly medians (arcsec); per matched hour of a scored Night, both
    hourly values and its Night's index; the matched set's counts; the numbers."""

    site: str
    quantity: str
    source: str
    role: str
    nights: tuple[dt.date, ...]
    model: np.ndarray
    measured: np.ndarray
    hourly_night: np.ndarray
    hourly_model: np.ndarray
    hourly_measured: np.ndarray
    counts: Mapping[str, Any] = field(repr=False)
    numbers: Mapping[str, Any]

    @classmethod
    def concat(cls, parts: Sequence[CalibratedSet], counts: Mapping[str, Any]) -> CalibratedSet:
        """One site's parts (e.g. cross-validation folds) as one set, Nights in date
        order; ``counts`` are the whole matched set's. The numbers differ by part, so
        they are recorded per part."""
        if not parts:
            raise ValueError("nothing to join")
        first = parts[0]
        for p in parts:
            if (p.site, p.quantity, p.role) != (first.site, first.quantity, first.role):
                raise ValueError("parts of different sites, quantities or roles")
        nights = [d for p in parts for d in p.nights]
        if len(set(nights)) != len(nights):
            raise ValueError("a Night is in two parts")
        offsets = np.cumsum([0, *(len(p.nights) for p in parts)])
        model = np.concatenate([p.model for p in parts])
        measured = np.concatenate([p.measured for p in parts])
        h_night = np.concatenate(
            [p.hourly_night + off for p, off in zip(parts, offsets, strict=False)]
        )
        order = np.argsort(np.array(nights, "datetime64[D]"), kind="stable")
        rank = np.empty_like(order)
        rank[order] = np.arange(order.size)
        h_order = np.argsort(rank[h_night], kind="stable")
        return cls(
            site=first.site,
            quantity=first.quantity,
            source=first.source,
            role=first.role,
            nights=tuple(nights[i] for i in order),
            model=model[order],
            measured=measured[order],
            hourly_night=rank[h_night][h_order],
            hourly_model=np.concatenate([p.hourly_model for p in parts])[h_order],
            hourly_measured=np.concatenate([p.hourly_measured for p in parts])[h_order],
            counts=MappingProxyType(dict(counts)),
            numbers=MappingProxyType(_common_numbers(parts)),
        )


def _common_numbers(parts: Sequence[CalibratedSet]) -> dict[str, Any]:
    """The numbers every part shares (e.g. K and the option), and each part's own."""
    first = parts[0].numbers
    common = {k: v for k, v in first.items() if all(p.numbers.get(k) == v for p in parts)}
    return {**common, "parts": [dict(p.numbers) for p in parts]}


def calibrate(
    ms: MatchedSet,
    *,
    k: float,
    option: str = "none",
    x: float = 0.0,
    unit: ModelSeries | None = None,
) -> CalibratedSet:
    """``ms`` with K (and, for total seeing, the option's number x on its unit series
    g) applied: J_cal = K · b + x · g per matched hour, medians in J."""
    kind = quantity_kind(ms.quantity)
    k, x = float(k), float(x)
    if not (math.isfinite(k) and k >= 0 and math.isfinite(x) and x >= 0):
        raise ValueError(f"K and x must be finite and >= 0, got {k}, {x}")
    if option not in OPTIONS:
        raise ValueError(f"option must be one of {OPTIONS}, got {option!r}")
    if kind == "mass" and (option != "none" or x != 0 or unit is not None):
        raise ValueError(
            f"{ms.site.name} {ms.quantity}: MASS seeing takes K alone, no ground-layer term"
        )
    if option == "none":
        if x != 0 or unit is not None:
            raise ValueError("the 'none' option has no number and no unit series")

        def g(site: str, hour: dt.datetime) -> float:
            return 0.0
    else:
        g = unit_lookup(option, None if unit is None else {ms.site.name: unit}, [ms])
    nights, model, measured = [], [], []
    h_night, h_model, h_measured = [], [], []
    for night in ms.scored_nights:
        j = np.array([k * h.model_j + x * g(ms.site.name, h.hour) for h in night.matched])
        if night.measured_median is None:  # a scored Night always has one
            raise ValueError(f"{ms.site.name}'s scored Night {night.night} has no median")
        i = len(nights)
        nights.append(night.night)
        model.append(float(seeing_arcsec(float(np.median(j)))))
        measured.append(night.measured_median)
        h_night.extend([i] * j.size)
        h_model.extend(np.asarray(seeing_arcsec(j), np.float64).tolist())
        h_measured.extend(h.measured_seeing for h in night.matched)
    return CalibratedSet(
        site=ms.site.name,
        quantity=ms.quantity,
        source=ms.source,
        role=ms.role,
        nights=tuple(nights),
        model=np.array(model, np.float64),
        measured=np.array(measured, np.float64),
        hourly_night=np.array(h_night, np.int64),
        hourly_model=np.array(h_model, np.float64),
        hourly_measured=np.array(h_measured, np.float64),
        counts=MappingProxyType(ms.counts()),
        numbers=MappingProxyType({"k": k, "option": option, "x": x}),
    )


def _season(night: dt.date) -> str:
    return SEASONS[(night.month % 12) // 3]


def _bias_by(cs: CalibratedSet, keys: Sequence[str], order: Sequence[str]) -> dict[str, float]:
    d = cs.model - cs.measured
    k = np.array(keys)
    return {key: float(d[k == key].mean()) for key in order if (k == key).any()}


def score_set(cs: CalibratedSet, *, baseline: float | None) -> dict[str, Any]:
    """Every reported statistic of one calibrated set (module docstring), JSON-ready."""
    years = sorted({str(d.year) for d in cs.nights})
    return {
        "site": cs.site,
        "quantity": cs.quantity,
        "source": cs.source,
        "role": cs.role,
        "numbers": dict(cs.numbers),
        "nights": len(cs.nights),
        "hours": int(cs.hourly_model.size),
        "coverage": dict(cs.counts),
        "baseline": baseline,
        "nightly": compare(cs.model, cs.measured, baseline=baseline),
        "hourly": compare(cs.hourly_model, cs.hourly_measured, baseline=baseline),
        "model": {"quartiles": quartiles(cs.model), "fraction_below": fraction_below(cs.model)},
        "measured": {
            "quartiles": quartiles(cs.measured),
            "fraction_below": fraction_below(cs.measured),
        },
        "iqr_ratio": iqr_ratio(cs.model, cs.measured),
        "bias_by_season": _bias_by(cs, [_season(d) for d in cs.nights], SEASONS),
        "bias_by_year": _bias_by(cs, [str(d.year) for d in cs.nights], years),
    }


def baseline_constants(fit_sets: Sequence[MatchedSet]) -> dict[str, float]:
    """Per quantity, the equal-site-weight mean of the fit sites' medians of measured
    nightly medians (D68). Fit-role sets only; a site with no scored Night is left out."""
    per: dict[str, dict[str, float]] = {}
    for ms in fit_sets:
        quantity_kind(ms.quantity)
        if ms.role != "fit":
            raise ValueError(f"{ms.site.name}'s set has role {ms.role!r}: the baseline is fit-only")
        values = [n.measured_median for n in ms.scored_nights]
        if not values:
            continue
        sites = per.setdefault(ms.quantity, {})
        if ms.site.name in sites:
            raise ValueError(f"{ms.site.name} {ms.quantity} is given twice")
        sites[ms.site.name] = float(np.median(values))
    return {q: float(np.mean(list(s.values()))) for q, s in sorted(per.items())}


# --- the gated checks -------------------------------------------------------------------


@dataclass(frozen=True)
class GatedCheck:
    """One check: a site, a kind (``mass`` or ``total``) and its limit on |bias|."""

    site: str
    kind: str
    limit: float


@dataclass(frozen=True)
class CheckSet:
    plan: str
    checks: tuple[GatedCheck, ...]
    provisional: bool


_FULL = (
    ("paranal", "mass"),
    ("san_pedro_martir", "mass"),
    ("mauna_kea_13n", "mass"),
    ("paranal", "total"),
    ("la_silla", "total"),
    ("san_pedro_martir", "total"),
    ("mauna_kea_13n", "total"),
)
_FALLBACK = (("paranal", "mass"), ("paranal", "total"), ("la_silla", "total"))
_PLANS = {"full": (_FULL, False), "no_tmt": (_FALLBACK, True)}


def gated_checks(plan: str) -> CheckSet:
    """D58 item 8's checks under the split's plan: seven under ``full``; three under the
    no-TMT fallback ``no_tmt``, whose result is provisional."""
    if plan not in _PLANS:
        raise ValueError(f"no gated checks are defined for the plan {plan!r}")
    pairs, provisional = _PLANS[plan]
    return CheckSet(
        plan=plan,
        checks=tuple(GatedCheck(s, k, LIMITS[k]) for s, k in pairs),
        provisional=provisional,
    )


@dataclass(frozen=True)
class CheckResult:
    check: GatedCheck
    nights: int
    bias: float | None
    interval: tuple[float, float] | None
    passed: bool
    crosses_limit: bool
    status: str  # "judged" or "no_scored_nights"

    def as_dict(self) -> dict[str, Any]:
        return {
            "site": self.check.site,
            "kind": self.check.kind,
            "limit": self.check.limit,
            "nights": self.nights,
            "bias": self.bias,
            "interval": None if self.interval is None else list(self.interval),
            "passed": self.passed,
            "crosses_limit": self.crosses_limit,
            "status": self.status,
        }


def judge(
    check: GatedCheck,
    bias: float | None,
    interval: tuple[float, float] | None,
    *,
    nights: int,
) -> CheckResult:
    """Pass when |bias| ≤ the limit (the point estimate decides; the limit passes). The
    interval crosses the limit when +limit or −limit lies strictly inside it."""
    if bias is None:
        return CheckResult(check, nights, None, None, False, False, "no_scored_nights")
    lo, hi = interval if interval is not None else (bias, bias)
    crosses = any(lo < edge < hi for edge in (check.limit, -check.limit))
    return CheckResult(
        check=check,
        nights=nights,
        bias=float(bias),
        interval=None if interval is None else (float(lo), float(hi)),
        passed=abs(bias) <= check.limit,
        crosses_limit=crosses,
        status="judged",
    )


def bias_interval(
    cs: CalibratedSet, *, resamples: int = RESAMPLES, seed: int = DEFAULT_SEED
) -> tuple[float, float]:
    """The 5th–95th percentile of a site's mean nightly-median bias over block-bootstrap
    resamples of its Nights (7-Night blocks within a year, drawn with replacement)."""
    if not cs.nights:
        raise ValueError(f"{cs.site} {cs.quantity}: no scored Night")
    d = cs.model - cs.measured
    blocks = [b.rows for b in night_blocks([cs.site] * len(cs.nights), list(cs.nights))]
    rng = np.random.default_rng(seed)
    draws = np.empty(resamples)
    for r in range(resamples):
        idx = np.concatenate([blocks[i] for i in rng.integers(0, len(blocks), len(blocks))])
        draws[r] = d[idx].mean()
    lo, hi = np.percentile(draws, PERCENTILES)
    return float(lo), float(hi)


@dataclass(frozen=True)
class GateResult:
    plan: str
    provisional: bool
    results: tuple[CheckResult, ...]
    settings: Mapping[str, Any]

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results)

    def as_dict(self) -> dict[str, Any]:
        return {
            "plan": self.plan,
            "provisional": self.provisional,
            "passed": self.passed,
            "checks": [r.as_dict() for r in self.results],
            "settings": dict(self.settings),
        }


def gate(
    sets: Sequence[CalibratedSet],
    *,
    plan: str,
    sources: Mapping[str, str],
    resamples: int = RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> GateResult:
    """The plan's gated checks on calibrated sets (held-out ones, in the real run)."""
    checks = gated_checks(plan)
    by_key: dict[tuple[str, str], CalibratedSet] = {}
    for cs in sets:
        key = (cs.site, cs.quantity)
        if key in by_key:
            raise ValueError(f"{cs.site} {cs.quantity} is given twice")
        by_key[key] = cs
    results = []
    for check in checks.checks:
        if check.kind == "mass":
            if check.site not in sources:
                raise ValueError(f"no source is given for {check.site}")
            quantity = STATED_MASS[sources[check.site]]
        else:
            quantity = TOTAL
        cs = by_key.get((check.site, quantity))
        if cs is None or not cs.nights:
            results.append(judge(check, None, None, nights=0))
            continue
        bias = float((cs.model - cs.measured).mean())
        interval = bias_interval(cs, resamples=resamples, seed=seed)
        results.append(judge(check, bias, interval, nights=len(cs.nights)))
    return GateResult(
        plan=plan,
        provisional=checks.provisional,
        results=tuple(results),
        settings=MappingProxyType(
            {
                "resamples": resamples,
                "seed": seed,
                "percentiles": list(PERCENTILES),
                "block_nights": 7,
                "judged_on": "the point estimate: the site's mean nightly-median bias",
                "mass_quantity": dict(STATED_MASS),
            }
        ),
    )
