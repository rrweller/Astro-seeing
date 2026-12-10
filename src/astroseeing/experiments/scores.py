"""Clear/cloudy scores and the site-to-site spread (spec #128 item 6, ticket #133, D118).

**The 2×2 table.** One method's clear/cloudy label per hour against an observed label
(the cloud flag, or ERA5's own total cloud in the overlap check). "Clear" is the event:

=====================  =================  ==================
                       observed clear     observed cloudy
=====================  =================  ==================
method clear           a  both_clear      b  false_clear
method cloudy          c  missed_clear    d  both_cloudy
=====================  =================  ==================

with N = a + b + c + d, and:

* agreement           = (a + d) / N
* hit rate            = a / (a + c): the share of observed-clear hours the method calls clear
* false-clear rate    = b / (b + d): the share of observed-cloudy hours the method calls clear
* Heidke skill score  = 2(ad − bc) / [(a + c)(c + d) + (a + b)(b + d)], which equals
  (correct − expected correct by chance) / (N − expected correct by chance).

A score whose denominator is 0 is **undefined** (``None``), never 0: a table with no
cloudy hour on either side, or no clear hour on either side, has no Heidke score. An
hour with no label on one side (no data) is not scored; it is counted in ``unpaired``.

**Site-to-site spread.** The sample standard deviation (n − 1) of the per-site biases,
with the number of sites; undefined for one site (D59 item 4's terrain metric).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

CLEAR = "clear"
CLOUDY = "cloudy"
Label = str | None


def labels_from_cover(cover: Sequence[float] | np.ndarray, c0: float) -> list[Label]:
    """``clear`` where C ≤ c₀, ``cloudy`` where C > c₀, ``None`` where C is not finite."""
    c = np.asarray(cover, np.float64)
    return [None if not math.isfinite(x) else CLEAR if x <= c0 else CLOUDY for x in c.tolist()]


def _ratio(num: float, den: float) -> float | None:
    return None if den == 0 else num / den


@dataclass(frozen=True)
class ClearCloudyTable:
    """The four counts of a method's clear/cloudy labels against observed labels."""

    both_clear: int
    false_clear: int
    missed_clear: int
    both_cloudy: int
    unpaired: Mapping[str, int]

    @classmethod
    def from_labels(cls, method: Sequence[Label], observed: Sequence[Label]) -> ClearCloudyTable:
        """Pair two label series hour by hour (``"clear"``, ``"cloudy"`` or None)."""
        if len(method) != len(observed):
            raise ValueError(f"{len(method)} method labels but {len(observed)} observed labels")
        for lab in (*method, *observed):
            if lab not in (CLEAR, CLOUDY, None):
                raise ValueError(f"unknown label {lab!r}: expected 'clear', 'cloudy' or None")
        cell = {
            (CLEAR, CLEAR): "both_clear",
            (CLEAR, CLOUDY): "false_clear",
            (CLOUDY, CLEAR): "missed_clear",
            (CLOUDY, CLOUDY): "both_cloudy",
        }
        n = dict.fromkeys(cell.values(), 0)
        unpaired = {"method_missing": 0, "observed_missing": 0}
        for m, o in zip(method, observed, strict=True):
            if m is None:
                unpaired["method_missing"] += 1
            elif o is None:
                unpaired["observed_missing"] += 1
            else:
                n[cell[(m, o)]] += 1
        return cls(**n, unpaired=unpaired)

    @property
    def counts(self) -> dict[str, int]:
        return {
            "both_clear": self.both_clear,
            "false_clear": self.false_clear,
            "missed_clear": self.missed_clear,
            "both_cloudy": self.both_cloudy,
        }

    @property
    def n(self) -> int:
        return self.both_clear + self.false_clear + self.missed_clear + self.both_cloudy

    def scores(self) -> dict[str, float | None]:
        """Agreement, hit rate, false-clear rate and Heidke skill score; None if undefined."""
        a, b, c, d = self.both_clear, self.false_clear, self.missed_clear, self.both_cloudy
        return {
            "agreement": _ratio(a + d, self.n),
            "hit_rate": _ratio(a, a + c),
            "false_clear_rate": _ratio(b, b + d),
            "heidke": _ratio(2.0 * (a * d - b * c), (a + c) * (c + d) + (a + b) * (b + d)),
        }

    def to_dict(self) -> dict[str, object]:
        return {**self.counts, "n": self.n, "unpaired": dict(self.unpaired), **self.scores()}


@dataclass(frozen=True)
class SiteSpread:
    """The sample SD (n − 1) of per-site biases; ``sd`` is None for fewer than two sites."""

    sd: float | None
    n_sites: int
    biases: Mapping[str, float]


def site_spread(biases: Mapping[str, float]) -> SiteSpread:
    """Site-to-site spread of the per-site bias (one value per site)."""
    bad = [s for s, b in biases.items() if not math.isfinite(b)]
    if bad:
        raise ValueError(f"no finite bias for site(s) {bad}: the spread needs every site's bias")
    values = np.array(list(biases.values()), np.float64)
    sd = float(values.std(ddof=1)) if values.size >= 2 else None
    return SiteSpread(sd=sd, n_sites=int(values.size), biases=dict(biases))
