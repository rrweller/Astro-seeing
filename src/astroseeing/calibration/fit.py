"""The fit: one calibration number per stage, on the fit set only (ticket #119;
D58 items 4 and 5, D68, D106; spec #108 Implementation Decision 5).

J_cal(t) = K · b(t) + x · g(t). For each matched hour, b is the model's J in the
matched set (above the observer + the source's split height for MASS seeing; above the
observer for DIMM total, or, for ``relocation``, above max(observer, cell ground +
1 km), D7), and g is the option's unit ground-layer series.

Two entry points, one per stage, plus the evaluation they share:

* :func:`fit_k`: stage 1, K against MASS seeing (no ground-layer term).
* :func:`fit_ground_layer`: stage 2, the one number x of ``constant`` (g = 1, x in
  m^(1/3)), ``relocation`` or ``w71`` (g given per site, x a multiplier), with K given.
* :func:`evaluate`: the bias at given numbers; ``none`` is evaluated, never fitted.
* :func:`zero_bias_number`: the criterion's zero alone, for cross-validation's refits
  (ticket #120).

:func:`check_against_split` (the refusal below) and :func:`unit_lookup` (g at a
matched hour) are shared with ``crossval`` and ``scoring`` (ticket #120).

**Criterion.** The number at which the equal-site-weight mean of the per-site mean
nightly-median biases (model − measured, arcsec) is zero. A Night's model median is
recomputed in J over its matched hours for each trial number, then converted to seeing;
the measured median is the matched set's. The bias never decreases as the number grows,
so the zero is found by 1-D root finding on a bracket from 0, widened until the bias
changes sign.

**Bound.** x ≥ 0: if the bias at x = 0 is already ≥ 0, x = 0, ``bound_binds`` is set,
the remaining bias is reported, and it is logged.

**Interval.** A block bootstrap: blocks of 7 consecutive calendar Nights within a site
and year, counted from the site's first Night of that year in the set; blocks with no
scored Night dropped; blocks resampled with replacement within each site; 1,000
resamples; the 5th and 95th percentiles; a fixed seed, recorded.

**Refusal.** Every entry point first checks every Night of every matched set against
the split: one held-out Night raises :class:`HeldOutNight`, one the split doesn't list
raises ``matching.UnknownNight``, each naming the Night, and nothing is computed.
"""

from __future__ import annotations

import datetime as dt
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal

import numpy as np
from scipy.optimize import brentq, minimize_scalar

from astroseeing.calibration.matching import MatchedSet, ModelSeries, UnknownNight
from astroseeing.calibration.split import Split
from astroseeing.physics.calibration import j_scale_for_seeing_ratio
from astroseeing.physics.optics import seeing_arcsec
from astroseeing.provenance import provenance

log = logging.getLogger(__name__)

#: The ground-layer options (D58 item 1), simplest first (D59 item 5's order).
OPTIONS = ("none", "constant", "relocation", "w71")
#: The options with a number to fit; ``none`` is only evaluated.
FITTED_OPTIONS = ("constant", "relocation", "w71")
#: Seasons by the Night's evening date (D68).
SEASONS = ("DJF", "MAM", "JJA", "SON")
DEFAULT_SEED = 119
_WIDEN = 200  # doublings of the bracket before the bias is declared out of reach
_LS_GRID = 201

Stage = Literal[1, 2]


class HeldOutNight(RuntimeError):
    """A held-out Night was passed to a fit: nothing is computed."""


class ZeroBiasOutOfReach(RuntimeError):
    """No number makes the bias reach zero (e.g. a unit series that is zero everywhere)."""


@dataclass(frozen=True)
class FitSettings:
    """The bootstrap's settings; every field is recorded in the result."""

    resamples: int = 1000
    percentiles: tuple[float, float] = (5.0, 95.0)
    block_nights: int = 7
    seed: int = DEFAULT_SEED

    def __post_init__(self) -> None:
        lo, hi = self.percentiles
        if self.resamples < 1 or self.block_nights < 1 or not 0 <= lo < hi <= 100:
            raise ValueError(f"bad fit settings: {self}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "resamples": self.resamples,
            "percentiles": list(self.percentiles),
            "block_nights": self.block_nights,
            "seed": self.seed,
            "blocks": "consecutive calendar Nights within a site and year, from the site's "
            "first Night of that year in the set; blocks with no scored Night dropped; "
            "resampled with replacement within each site",
            "criterion": "zero equal-site-weight mean of per-site mean nightly-median "
            "biases (model - measured, arcsec); model medians recomputed in J per trial",
        }


@dataclass(frozen=True)
class Block:
    """One bootstrap block: its site, year, first calendar Night and scored Nights."""

    site: str
    year: int
    start: dt.date
    nights: tuple[dt.date, ...]


@dataclass(frozen=True)
class Diagnostic:
    """A number refitted on part of the fit set (one site, season or year); reported,
    never used."""

    number: float
    bias: float
    bound_binds: bool
    interval: tuple[float, float]
    nights: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "bias": self.bias,
            "bound_binds": self.bound_binds,
            "interval": list(self.interval),
            "nights": self.nights,
        }


@dataclass(frozen=True)
class FitResult:
    """One fitted calibration number with everything needed to trace it.

    ``number``: K (stage 1) or x (stage 2); ``bias``: the criterion at it (arcsec);
    ``interval``: the bootstrap's percentiles; ``least_squares`` and
    ``ratio_of_medians``: comparison only; ``diagnostics``: per ``site``, ``season``
    and ``year``; ``split``: the split's path, SHA-256, plan and roles;
    ``provenance``: the git commit, settings hash and software versions (AGENTS.md).
    """

    stage: Stage
    quantity: str
    option: str | None
    k: float | None
    number: float
    bias: float
    bound_binds: bool
    interval: tuple[float, float]
    least_squares: float
    ratio_of_medians: float
    diagnostics: Mapping[str, Mapping[str, Diagnostic]]
    nights_per_site: Mapping[str, int]
    seed: int
    split: Mapping[str, Any]
    settings: Mapping[str, Any]
    provenance: Mapping[str, Any] = field(repr=False)
    blocks: tuple[Block, ...] = field(repr=False)

    def to_dict(self) -> dict[str, Any]:
        """Everything, JSON-ready."""
        return {
            "stage": self.stage,
            "quantity": self.quantity,
            "option": self.option,
            "k": self.k,
            "number": self.number,
            "bias": self.bias,
            "bound_binds": self.bound_binds,
            "interval": list(self.interval),
            "comparison": {
                "least_squares": self.least_squares,
                "ratio_of_medians": self.ratio_of_medians,
            },
            "diagnostics": {
                kind: {key: d.as_dict() for key, d in group.items()}
                for kind, group in self.diagnostics.items()
            },
            "nights_per_site": dict(self.nights_per_site),
            "seed": self.seed,
            "split": dict(self.split),
            "settings": dict(self.settings),
            "provenance": dict(self.provenance),
            "blocks": [
                {
                    "site": b.site,
                    "year": b.year,
                    "start": b.start.isoformat(),
                    "nights": [d.isoformat() for d in b.nights],
                }
                for b in self.blocks
            ],
        }


@dataclass(frozen=True)
class Evaluation:
    """The bias at given numbers: overall (equal site weight) and per site, arcsec."""

    bias: float
    site_bias: Mapping[str, float]
    nights_per_site: Mapping[str, int]
    split: Mapping[str, Any]


# --- entry points ---------------------------------------------------------------------


def fit_k(
    matched: Sequence[MatchedSet], *, split: Split, settings: FitSettings | None = None
) -> FitResult:
    """Stage 1: K, against MASS seeing. ``matched``: one fit-role matched set per fit
    site, all of one quantity, whose model J is the model's J above the observer plus
    that source's split height (D58 item 7)."""
    check_against_split(matched, split)
    data = _Nights.of(matched, base_factor=0.0, unit=None)  # J = K · b
    return _fit(data, matched, split, settings or FitSettings(), stage=1, option=None, k=None)


def fit_ground_layer(
    matched: Sequence[MatchedSet],
    *,
    option: str,
    k: float,
    split: Split,
    units: Mapping[str, ModelSeries] | None = None,
    settings: FitSettings | None = None,
) -> FitResult:
    """Stage 2: the number x of one ground-layer option, against DIMM total seeing,
    with K given. ``matched``: one fit-role matched set per fit site, whose model J is
    b (above the observer; for ``relocation``, the relocation base). ``units``: per
    site, the option's unit series g at the model's hours (``relocation``, ``w71``);
    none for ``constant`` (g = 1). ``none`` has no number: use :func:`evaluate`."""
    check_against_split(matched, split)
    if option not in FITTED_OPTIONS:
        raise ValueError(
            f"option must be one of {FITTED_OPTIONS}, got {option!r} ('none' is "
            "evaluated, never fitted: use evaluate)"
        )
    k = _check_k(k)
    data = _Nights.of(matched, base_factor=k, unit=unit_lookup(option, units, matched))
    return _fit(data, matched, split, settings or FitSettings(), stage=2, option=option, k=k)


def evaluate(
    matched: Sequence[MatchedSet],
    *,
    k: float,
    split: Split,
    option: str = "none",
    x: float = 0.0,
    units: Mapping[str, ModelSeries] | None = None,
) -> Evaluation:
    """The criterion's bias at K and the option's number x (``none``: x = 0), on
    fit-role matched sets: how the ``none`` option is evaluated."""
    check_against_split(matched, split)
    if option not in OPTIONS:
        raise ValueError(f"option must be one of {OPTIONS}, got {option!r}")
    if option == "none" and x != 0.0:
        raise ValueError("the 'none' option has no number: x must be 0")
    if not (math.isfinite(x) and x >= 0):
        raise ValueError(f"x must be finite and >= 0, got {x}")
    k = _check_k(k)
    if option == "none":
        if units is not None:
            raise ValueError("the 'none' option has no unit series: give no units")
        unit: UnitLookup = lambda site, hour: 0.0  # noqa: E731
    else:
        unit = unit_lookup(option, units, matched)
    data = _Nights.of(matched, base_factor=k, unit=unit)
    errors = data.model(x) - data.measured
    site_bias = data.site_means(errors, np.ones(data.n))
    return Evaluation(
        bias=data.equal_site_mean(errors),
        site_bias=MappingProxyType(site_bias),
        nights_per_site=MappingProxyType(data.nights_per_site()),
        split=_split_record(split),
    )


def zero_bias_number(
    matched: Sequence[MatchedSet],
    *,
    split: Split,
    option: str | None = None,
    k: float | None = None,
    units: Mapping[str, ModelSeries] | None = None,
) -> tuple[float, bool]:
    """The criterion's zero alone, with no interval, comparison or diagnostic: the
    refit inside each cross-validation fold (ticket #120). ``option`` None: stage 1's
    K; otherwise stage 2's x for that option, with ``k`` given. Returns the number and
    whether the bound binds. Refuses as the fits do, first."""
    check_against_split(matched, split)
    if option is None:
        if k is not None or units is not None:
            raise ValueError("stage 1 (option None) takes no K and no unit series")
        data = _Nights.of(matched, base_factor=0.0, unit=None)
    else:
        if option not in FITTED_OPTIONS:
            raise ValueError(f"option must be one of {FITTED_OPTIONS} or None, got {option!r}")
        if k is None:
            raise ValueError("stage 2 needs K")
        data = _Nights.of(
            matched, base_factor=_check_k(k), unit=unit_lookup(option, units, matched)
        )
    return _zero_from_0(lambda t: data.bias(t, np.ones(data.n)), data.guess())


# --- checks ---------------------------------------------------------------------------


def check_against_split(matched: Sequence[MatchedSet], split: Split) -> None:
    """Every Night of every set against the split, before anything else: a held-out
    Night raises ``HeldOutNight``, an unlisted one ``UnknownNight``. Then one set per
    site, one quantity, every set's role ``fit``."""
    for ms in matched:
        site = ms.site.name
        for night in ms.nights:
            role = split.role(site, night.night)
            if role is None:
                raise UnknownNight(
                    f"{site}'s Night of {night.night.isoformat()} is not in the split "
                    f"(plan {split.plan!r}): nothing is fitted"
                )
            if role != "fit":
                raise HeldOutNight(
                    f"{site}'s Night of {night.night.isoformat()} is {role} in the split "
                    f"(plan {split.plan!r}): nothing is fitted"
                )
    if not matched:
        raise ValueError("no matched sets")
    sites = [ms.site.name for ms in matched]
    for s in sites:
        if sites.count(s) > 1:
            raise ValueError(f"{s} is given twice: one matched set per site")
    quantities = {ms.quantity for ms in matched}
    if len(quantities) > 1:
        raise ValueError(f"the matched sets mix quantities: {sorted(quantities)}")
    for ms in matched:
        if ms.role != "fit":
            raise ValueError(f"{ms.site.name}'s matched set has role {ms.role!r}, not 'fit'")


def _check_k(k: float) -> float:
    k = float(k)
    if not (math.isfinite(k) and k >= 0):
        raise ValueError(f"K must be finite and >= 0, got {k}")
    return k


UnitLookup = Callable[[str, dt.datetime], float]


def unit_lookup(
    option: str, units: Mapping[str, ModelSeries] | None, matched: Sequence[MatchedSet]
) -> UnitLookup:
    """g at a site's matched hour, refusing any hour it lacks."""
    if option == "constant":
        if units is not None:
            raise ValueError("the 'constant' option's unit series is 1: give no units")
        return lambda site, hour: 1.0
    if units is None:
        raise ValueError(f"the {option!r} option needs each site's unit series (units)")
    tables: dict[str, dict[int, float]] = {}
    for ms in matched:
        site = ms.site.name
        if site not in units:
            raise ValueError(f"{site}: no unit series given for the {option!r} option")
        series = units[site]
        if series.site != site:
            raise ValueError(f"{site}: the unit series given is {series.site}'s")
        tables[site] = dict(
            zip(series.times.astype(np.int64).tolist(), series.j.tolist(), strict=True)
        )

    def lookup(site: str, hour: dt.datetime) -> float:
        g = tables[site].get(int(hour.timestamp()))
        if g is None or not math.isfinite(g):
            raise ValueError(f"{site}: the unit series has no value at the matched hour {hour}")
        return g

    return lookup


# --- the scored Nights as arrays ------------------------------------------------------


@dataclass(frozen=True)
class _Nights:
    """The scored Nights of every set, as arrays. Model J at trial number θ is
    ``base + θ · unit`` per matched hour; Nights are grouped by their number of matched
    hours so each group's medians are one call."""

    sites: tuple[str, ...]
    site: np.ndarray  # (n,) index into sites
    night: tuple[dt.date, ...]
    measured: np.ndarray  # (n,) measured nightly median, arcsec
    groups: tuple[tuple[np.ndarray, np.ndarray, np.ndarray], ...]  # rows, base, unit
    blocks: tuple[tuple[Block, np.ndarray], ...]  # each block and its rows

    @property
    def n(self) -> int:
        return int(self.site.size)

    @classmethod
    def of(
        cls, matched: Sequence[MatchedSet], *, base_factor: float, unit: UnitLookup | None
    ) -> _Nights:
        """``unit`` None: stage 1, J = θ · b. Otherwise J = base_factor · b + θ · g."""
        sites = tuple(ms.site.name for ms in matched)
        rows: list[tuple[int, dt.date, float, list[float], list[float]]] = []
        for s, ms in enumerate(matched):
            for night in ms.scored_nights:
                b = [h.model_j for h in night.matched]
                if unit is None:
                    base, g = [0.0] * len(b), b
                else:
                    base = [base_factor * v for v in b]
                    g = [unit(ms.site.name, h.hour) for h in night.matched]
                    if any(v < 0 for v in g):
                        raise ValueError(f"{ms.site.name}: a unit series value is negative")
                if night.measured_median is None:  # a scored Night always has one
                    raise ValueError(f"{ms.site.name}'s scored Night {night.night} has no median")
                rows.append((s, night.night, night.measured_median, base, g))
        if not rows:
            raise ValueError("no scored Night in the matched sets: nothing to fit")
        by_len: dict[int, list[int]] = {}
        for i, r in enumerate(rows):
            by_len.setdefault(len(r[3]), []).append(i)
        groups = tuple(
            (
                np.array(idx),
                np.array([rows[i][3] for i in idx], np.float64),
                np.array([rows[i][4] for i in idx], np.float64),
            )
            for idx in by_len.values()
        )
        return cls(
            sites=sites,
            site=np.array([r[0] for r in rows]),
            night=tuple(r[1] for r in rows),
            measured=np.array([r[2] for r in rows], np.float64),
            groups=groups,
            blocks=_blocks(matched, [(r[0], r[1]) for r in rows]),
        )

    def model(self, theta: float) -> np.ndarray:
        """Each Night's model median at θ, in J over its matched hours, as seeing."""
        j = np.empty(self.n)
        for idx, base, unit in self.groups:
            j[idx] = np.median(base + theta * unit, axis=1)
        return np.asarray(seeing_arcsec(j), np.float64)

    def site_means(self, values: np.ndarray, w: np.ndarray) -> dict[str, float]:
        """The weighted mean of ``values`` per site that has weight."""
        sums = np.bincount(self.site, weights=w * values, minlength=len(self.sites))
        counts = np.bincount(self.site, weights=w, minlength=len(self.sites))
        return {s: float(sums[i] / counts[i]) for i, s in enumerate(self.sites) if counts[i] > 0}

    def equal_site_mean(self, values: np.ndarray, w: np.ndarray | None = None) -> float:
        """The mean over sites of each site's weighted mean of ``values``."""
        means = self.site_means(values, np.ones(self.n) if w is None else w)
        return float(np.mean(list(means.values())))

    def bias(self, theta: float, w: np.ndarray) -> float:
        """The criterion: equal-site-weight mean of the per-site mean nightly biases."""
        return self.equal_site_mean(self.model(theta) - self.measured, w)

    def nights_per_site(self, w: np.ndarray | None = None) -> dict[str, int]:
        w = np.ones(self.n) if w is None else w
        counts = np.bincount(self.site, weights=(w > 0).astype(float), minlength=len(self.sites))
        return {s: int(counts[i]) for i, s in enumerate(self.sites)}

    def guess(self) -> float:
        """A starting scale for the bracket: the number that makes θ · g alone match
        the measured medians on average (stage 1: the closed form itself)."""
        model = self.equal_site_mean(self.model(1.0)) - self.equal_site_mean(self.model(0.0))
        measured = self.equal_site_mean(self.measured)
        if model > 0 and math.isfinite(model):
            return float(j_scale_for_seeing_ratio(measured / model))
        log.info("no scale from the model at 1 (%g): the bracket starts at 1", model)
        return 1.0


def _blocks(
    matched: Sequence[MatchedSet], rows: Sequence[tuple[int, dt.date]]
) -> tuple[tuple[Block, np.ndarray], ...]:
    """Bootstrap blocks from each set's Nights (scored or not), holding scored rows."""
    first: dict[tuple[int, int], dt.date] = {}
    for s, ms in enumerate(matched):
        for night in ms.nights:
            key = (s, night.night.year)
            first[key] = min(first.get(key, night.night), night.night)
    members: dict[tuple[int, int, int], list[int]] = {}
    for i, (s, night) in enumerate(rows):
        start = first[(s, night.year)]
        members.setdefault((s, night.year, (night - start).days // 7), []).append(i)
    out = []
    for (s, year, k), idx in sorted(members.items()):
        start = first[(s, year)] + dt.timedelta(days=7 * k)
        nights = tuple(rows[i][1] for i in idx)
        out.append((Block(matched[s].site.name, year, start, nights), np.array(idx)))
    return tuple(out)


# --- the fit --------------------------------------------------------------------------


def _zero_from_0(f: Callable[[float], float], guess: float) -> tuple[float, bool]:
    """The zero of a non-decreasing ``f`` on [0, ∞); (0, True) if f(0) >= 0."""
    if f(0.0) >= 0:
        return 0.0, True
    hi = guess if guess > 0 and math.isfinite(guess) else 1.0
    for _ in range(_WIDEN):
        if f(hi) >= 0:
            break
        hi *= 2.0
    else:
        raise ZeroBiasOutOfReach(f"the bias is still below zero at {hi:g}")
    if f(hi) == 0:
        return hi, False
    return float(brentq(f, 0.0, hi, xtol=1e-300, rtol=4 * np.finfo(float).eps, maxiter=500)), False


def _zero_bias_number(
    data: _Nights,
    w: np.ndarray,
    blocks: Sequence[np.ndarray],
    sites: np.ndarray,
    settings: FitSettings,
    guess: float,
) -> Diagnostic:
    """The zero-bias number on the Nights weighted ``w``, with its bootstrap interval
    over ``blocks`` (row arrays; ``sites``: each block's site)."""
    number, bound = _zero_from_0(lambda t: data.bias(t, w), guess)
    rng = np.random.default_rng(settings.seed)
    per_site = [np.flatnonzero(sites == s) for s in np.unique(sites)]
    rows_of = np.zeros((len(blocks), data.n))  # block -> its Nights' weights
    for i, rows in enumerate(blocks):
        rows_of[i, rows] = w[rows]
    draws = np.empty(settings.resamples)
    start = number if number > 0 else guess
    for r in range(settings.resamples):
        # within each site, as many blocks as it has, drawn with replacement
        picks = np.concatenate([m[rng.integers(0, m.size, m.size)] for m in per_site])
        weights = np.bincount(picks, minlength=len(blocks)) @ rows_of
        draws[r] = _zero_from_0(lambda t, weights=weights: data.bias(t, weights), start)[0]
    lo, hi = np.percentile(draws, settings.percentiles)
    return Diagnostic(
        number=number,
        bias=data.bias(number, w),
        bound_binds=bound,
        interval=(float(lo), float(hi)),
        nights=int((w > 0).sum()),
    )


def _least_squares(data: _Nights, guess: float, zero: float) -> float:
    """The number minimising the equal-site-weight mean of per-site mean squared
    nightly errors, on [0, ∞): a grid, widened while its minimum is at the top end,
    then refined between the grid points around the minimum."""

    def loss(t: float) -> float:
        return data.equal_site_mean((data.model(t) - data.measured) ** 2)

    top = 4.0 * max(zero, guess, 1e-300)
    for _ in range(20):
        grid = np.linspace(0.0, top, _LS_GRID)
        i = int(np.argmin([loss(t) for t in grid]))
        if i < _LS_GRID - 1:
            break
        top *= 4.0
    else:
        raise ZeroBiasOutOfReach(f"the least-squares loss still falls at {top:g}")
    lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, _LS_GRID - 1)]
    best = minimize_scalar(loss, bounds=(lo, hi), method="bounded", options={"xatol": 1e-12 * top})
    return float(best.x) if best.fun <= loss(grid[i]) else float(grid[i])


def _ratio_of_medians(data: _Nights, guess: float) -> float:
    """The number at which the equal-site-weight mean of per-site median model nightly
    medians equals that of the measured ones (stage 1: K = ratio^(5/3))."""
    measured = np.mean([np.median(data.measured[data.site == s]) for s in np.unique(data.site)])

    def f(t: float) -> float:
        model = data.model(t)
        return float(
            np.mean([np.median(model[data.site == s]) for s in np.unique(data.site)]) - measured
        )

    number, bound = _zero_from_0(f, guess)
    if bound:
        log.warning("the ratio-of-medians number is held at 0 by the bound (x >= 0)")
    return number


def _fit(
    data: _Nights,
    matched: Sequence[MatchedSet],
    split: Split,
    settings: FitSettings,
    *,
    stage: Stage,
    option: str | None,
    k: float | None,
) -> FitResult:
    ones = np.ones(data.n)
    rows = [r for _, r in data.blocks]
    block_sites = np.array([data.site[r[0]] for r in rows])
    guess = data.guess()
    main = _zero_bias_number(data, ones, rows, block_sites, settings, guess)
    label = f"stage {stage} {option or 'K'} on {matched[0].quantity}"
    if main.bound_binds:
        log.warning(
            "%s: the bound binds (x = 0): the bias at x = 0 is already %+.4f″, so this "
            "option can't reach zero bias",
            label,
            main.bias,
        )

    def diagnostic(mask: np.ndarray) -> Diagnostic:
        w = mask.astype(float)
        kept = [(r[mask[r]], s) for r, s in zip(rows, block_sites, strict=True) if mask[r].any()]
        return _zero_bias_number(
            data, w, [r for r, _ in kept], np.array([s for _, s in kept]), settings, guess
        )

    seasons = np.array([season_of(d) for d in data.night])
    years = np.array([d.year for d in data.night])
    diagnostics = {
        "site": {
            s: diagnostic(data.site == i)
            for i, s in enumerate(data.sites)
            if (data.site == i).any()
        },
        "season": {s: diagnostic(seasons == s) for s in SEASONS if (seasons == s).any()},
        "year": {str(y): diagnostic(years == y) for y in sorted(set(years.tolist()))},
    }
    nights = data.nights_per_site()
    for s, n in nights.items():
        if n == 0:
            log.warning("%s: %s has no scored Night and doesn't count in the mean", label, s)
    record = {
        **settings.as_dict(),
        "stage": stage,
        "option": option,
        "k": k,
        "form": "J_cal = K * b + x * g",
        "sources": {ms.site.name: ms.source for ms in matched},
        "matching": {ms.site.name: ms.settings.as_dict() for ms in matched},
    }
    result = FitResult(
        stage=stage,
        quantity=matched[0].quantity,
        option=option,
        k=k,
        number=main.number,
        bias=main.bias,
        bound_binds=main.bound_binds,
        interval=main.interval,
        least_squares=_least_squares(data, guess, main.number),
        ratio_of_medians=_ratio_of_medians(data, guess),
        diagnostics=MappingProxyType(
            {kind: MappingProxyType(g) for kind, g in diagnostics.items()}
        ),
        nights_per_site=MappingProxyType(nights),
        seed=settings.seed,
        split=_split_record(split),
        settings=MappingProxyType(record),
        provenance=MappingProxyType(provenance(record, extra={"split_sha256": split.sha256})),
        blocks=tuple(b for b, _ in data.blocks),
    )
    log.info(
        "%s: %.6g (interval %.6g–%.6g), bias %+.2e″, %s Nights per site, split %s (%s)",
        label,
        result.number,
        *result.interval,
        result.bias,
        dict(nights),
        split.sha256[:12],
        split.plan,
    )
    return result


def season_of(night: dt.date) -> str:
    """DJF, MAM, JJA or SON, by the Night's evening date (D68)."""
    return SEASONS[(night.month % 12) // 3]


def _split_record(split: Split) -> Mapping[str, Any]:
    """What a result records about the split: its path, SHA-256, plan and roles."""
    return MappingProxyType(split.as_dict())
