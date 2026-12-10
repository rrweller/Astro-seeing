"""Cross-validation inside the fit set, and the ground-layer recommendation (ticket
#120; D58 items 4 and 5, D59 item 5, D68, D107).

**Folds.** Leave-one-site-out (one fold per site in the sets) and leave-one-year-out
(one per calendar year present, by the Night's evening date; D68). Each fold refits
the number on the other Nights (stage 1: K; stage 2: the option's x with K held; the
``none`` option fits nothing) and scores the Nights left out with it. A fold's bias is
the criterion on the Nights left out: the equal-site-weight mean of the per-site mean
nightly-median biases (model − measured, arcsec). A fold with nothing left to fit on,
or no scored Night left out, is skipped and said so (``CrossValidation.skipped``): with
one fit site (the fallback plan) there is no site fold.

**Refusal first.** Every Night of every set is checked against the split before any
fold, as the fit does: a held-out or unlisted Night raises and nothing is computed.

**The recommendation** (D59 item 5): the mean cross-validated |bias| on DIMM total,
over every fold of both kinds pooled; the simplest option (order ``none``,
``constant``, ``relocation``, ``w71``) that no more complex option beats by 0.03″ or
more. It is evidence for Riley's ground-layer [ASK] and applies nothing.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

import numpy as np

from astroseeing.calibration.fit import OPTIONS, check_against_split, zero_bias_number
from astroseeing.calibration.matching import MatchedSet, ModelSeries
from astroseeing.calibration.scoring import CalibratedSet, calibrate
from astroseeing.calibration.split import Split
from astroseeing.provenance import provenance

log = logging.getLogger(__name__)

#: D59 item 5: a more complex option must beat a simpler one by at least this (arcsec).
MARGIN = 0.03
#: Float slack on the margin, so that 0.100 − 0.070 counts as 0.030.
_SLACK = 1e-12
KINDS = ("site", "year")


@dataclass(frozen=True)
class Fold:
    """One fold: what was left out, the Nights fitted on and scored (per site), the
    refitted number, and the bias on the Nights left out (overall and per site)."""

    kind: str
    left_out: str
    train: Mapping[str, tuple[dt.date, ...]]
    test: Mapping[str, tuple[dt.date, ...]]
    number: float
    bound_binds: bool
    bias: float
    site_bias: Mapping[str, float]
    calibrated: tuple[CalibratedSet, ...] = field(repr=False)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "left_out": self.left_out,
            "number": self.number,
            "bound_binds": self.bound_binds,
            "bias": self.bias,
            "site_bias": dict(self.site_bias),
            "train_nights": {s: len(d) for s, d in self.train.items()},
            "test_nights": {s: len(d) for s, d in self.test.items()},
        }


@dataclass(frozen=True)
class CrossValidation:
    """Every fold of both kinds; the mean |bias| over them, pooled and per kind; per
    kind, each site's left-out Nights scored with their folds' numbers (one entry per
    scored Night, for the report's cross-validation statistics)."""

    quantity: str
    option: str | None
    k: float | None
    folds: tuple[Fold, ...]
    skipped: Mapping[str, str]
    calibrated: Mapping[str, tuple[CalibratedSet, ...]] = field(repr=False)
    split: Mapping[str, Any]
    provenance: Mapping[str, Any] = field(repr=False)

    @property
    def mean_abs_bias(self) -> float:
        return float(np.mean([abs(f.bias) for f in self.folds]))

    @property
    def mean_abs_bias_by_kind(self) -> dict[str, float]:
        return {
            kind: float(np.mean([abs(f.bias) for f in self.folds if f.kind == kind]))
            for kind in KINDS
            if any(f.kind == kind for f in self.folds)
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "quantity": self.quantity,
            "option": self.option,
            "k": self.k,
            "mean_abs_bias": self.mean_abs_bias,
            "mean_abs_bias_by_kind": self.mean_abs_bias_by_kind,
            "folds": [f.as_dict() for f in self.folds],
            "skipped": dict(self.skipped),
            "split": dict(self.split),
            "provenance": dict(self.provenance),
        }


def _only(ms: MatchedSet, keep: set[dt.date]) -> MatchedSet:
    return dataclasses.replace(ms, nights=tuple(n for n in ms.nights if n.night in keep))


def cross_validate(
    matched: Sequence[MatchedSet],
    *,
    split: Split,
    option: str | None = None,
    k: float | None = None,
    units: Mapping[str, ModelSeries] | None = None,
) -> CrossValidation:
    """Leave-one-site-out and leave-one-year-out folds on fit-role matched sets.

    ``option`` None: stage 1 (K refitted per fold, MASS seeing). Otherwise stage 2:
    ``k`` held, the option's x refitted per fold (``none``: x = 0, nothing fitted);
    ``units`` per site as the fit takes them (``relocation``, ``w71``)."""
    check_against_split(matched, split)
    if option is not None and option not in OPTIONS:
        raise ValueError(f"option must be one of {OPTIONS} or None, got {option!r}")
    if option is not None and k is None:
        raise ValueError("stage 2 needs K")
    if option is None and (k is not None or units is not None):
        raise ValueError("stage 1 (option None) refits K: give no K and no unit series")
    years = sorted({n.night.year for ms in matched for n in ms.nights})
    plans: list[tuple[str, str, Any]] = [("site", ms.site.name, ms.site.name) for ms in matched]
    plans += [("year", str(y), y) for y in years]
    folds, skipped = [], {}
    for kind, name, value in plans:

        def left_out(night: dt.date, site: str, kind: str = kind, value: Any = value) -> bool:
            return site == value if kind == "site" else night.year == value

        train = [
            _only(ms, {n.night for n in ms.nights if not left_out(n.night, ms.site.name)})
            for ms in matched
        ]
        test = [
            _only(ms, {n.night for n in ms.nights if left_out(n.night, ms.site.name)})
            for ms in matched
        ]
        train = [ms for ms in train if ms.scored_nights]
        test = [ms for ms in test if ms.scored_nights]
        if not train:
            skipped[f"{kind}:{name}"] = "no fit-set Night left to fit on"
            continue
        if not test:
            skipped[f"{kind}:{name}"] = "no scored Night left out"
            continue
        folds.append(_fold(kind, name, train, test, split, option, k, units))
    if not folds:
        raise ValueError(f"no cross-validation fold could be formed: {skipped}")
    for key, why in skipped.items():
        log.info("cross-validation (%s): fold %s skipped: %s", option or "K", key, why)
    calibrated = {kind: _per_site([f for f in folds if f.kind == kind], matched) for kind in KINDS}
    result = CrossValidation(
        quantity=matched[0].quantity,
        option=option,
        k=None if k is None else float(k),
        folds=tuple(folds),
        skipped=MappingProxyType(skipped),
        calibrated=MappingProxyType(calibrated),
        split=MappingProxyType(split.as_dict()),
        provenance=MappingProxyType(
            provenance(
                {"option": option, "k": k, "quantity": matched[0].quantity, "margin": MARGIN},
                extra={"split_sha256": split.sha256},
            )
        ),
    )
    log.info(
        "cross-validation (%s) on %s: mean |bias| %.4f″ over %d folds %s",
        option or "K",
        result.quantity,
        result.mean_abs_bias,
        len(folds),
        result.mean_abs_bias_by_kind,
    )
    return result


def _fold(
    kind: str,
    name: str,
    train: list[MatchedSet],
    test: list[MatchedSet],
    split: Split,
    option: str | None,
    k: float | None,
    units: Mapping[str, ModelSeries] | None,
) -> Fold:
    if option is None:
        number, bound = zero_bias_number(train, split=split)
        numbers = [dict(k=number) for _ in test]
    elif option == "none":
        number, bound = 0.0, False
        numbers = [dict(k=k) for _ in test]
    else:
        number, bound = zero_bias_number(train, split=split, option=option, k=k, units=units)
        unit = (lambda s: None) if option == "constant" else (lambda s: (units or {})[s])
        numbers = [dict(k=k, option=option, x=number, unit=unit(ms.site.name)) for ms in test]
    calibrated = tuple(calibrate(ms, **n) for ms, n in zip(test, numbers, strict=True))
    site_bias = {c.site: float((c.model - c.measured).mean()) for c in calibrated}
    return Fold(
        kind=kind,
        left_out=name,
        train=MappingProxyType({ms.site.name: tuple(n.night for n in ms.nights) for ms in train}),
        test=MappingProxyType({ms.site.name: tuple(n.night for n in ms.nights) for ms in test}),
        number=float(number),
        bound_binds=bool(bound),
        bias=float(np.mean(list(site_bias.values()))),
        site_bias=MappingProxyType(site_bias),
        calibrated=calibrated,
    )


def _per_site(folds: Sequence[Fold], matched: Sequence[MatchedSet]) -> tuple[CalibratedSet, ...]:
    out = []
    for ms in matched:
        parts = [c for f in folds for c in f.calibrated if c.site == ms.site.name]
        if parts:
            out.append(CalibratedSet.concat(parts, counts=ms.counts()))
    return tuple(out)


@dataclass(frozen=True)
class Recommendation:
    """The rule's pick for Riley's [ASK], with its evidence. Never applied by itself."""

    option: str
    lowest: str
    scores: Mapping[str, float]
    margin: float = MARGIN
    applied: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "option": self.option,
            "lowest": self.lowest,
            "scores": dict(self.scores),
            "margin": self.margin,
            "applied": self.applied,
            "rule": "lowest mean cross-validated |bias| on DIMM total over both kinds of "
            "fold; the simpler option (none, constant, relocation, w71) unless a more "
            f"complex one is better by >= {self.margin}″ (D59 item 5)",
        }


def recommend_ground_layer(
    cross_validated: Mapping[str, CrossValidation | float],
) -> Recommendation:
    """D59 item 5's rule on each option's mean cross-validated |bias| (a
    ``CrossValidation`` or the number itself)."""
    if not cross_validated:
        raise ValueError("no option to recommend from")
    unknown = sorted(set(cross_validated) - set(OPTIONS))
    if unknown:
        raise ValueError(f"unknown ground-layer option(s) {unknown}; options are {OPTIONS}")
    scores = {
        o: float(v.mean_abs_bias if isinstance(v, CrossValidation) else v)
        for o, v in cross_validated.items()
    }
    order = [o for o in OPTIONS if o in scores]
    pick = order[-1]
    for i, simple in enumerate(order):
        beaten = any(scores[simple] - scores[c] >= MARGIN - _SLACK for c in order[i + 1 :])
        if not beaten:
            pick = simple
            break
    lowest = min(order, key=lambda o: (scores[o], order.index(o)))
    rec = Recommendation(option=pick, lowest=lowest, scores=MappingProxyType(scores))
    log.info("ground-layer recommendation (for Riley, not applied): %s; scores %s", pick, scores)
    return rec
