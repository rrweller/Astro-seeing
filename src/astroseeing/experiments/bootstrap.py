"""The difference of a statistic between two methods on the same Nights, with a 90 %
paired block-bootstrap interval (spec #128 item 6, ticket #133, D69 item 9, D118).

The blocks are the calibration's (D68, ticket #119): **7 consecutive calendar Nights
within a site and year**, counted from the site's first Night of that year in the set.
A Night's year is the year of its evening date. Blocks are built from the rows
given, so a block with no row is dropped: **pass the rows of scored Nights only**,
and D68's "blocks with no scored Night are dropped" holds. Each resample draws, for
every site, as many blocks as that site has, with replacement, from that site's own
blocks: a block never crosses a site or a year, and
a site's weight never changes. 1,000 resamples, the 5th and 95th percentiles, and a
fixed seed that is recorded in the result.

**Paired:** both methods' statistics are computed on the same resampled rows, and the
interval is that of their difference (method A − method B).

Rows may be Nights or hours: each row names its site and its Night's evening date, and
every row of a Night lands in the same block. A statistic is a function of an array of
row indices (rows may repeat) returning a number, or None / NaN where it is undefined
(a Heidke score with no cloudy hour). Undefined resamples are counted and left out of
the percentiles; if the estimate on all rows is undefined, so is the interval.
"""

from __future__ import annotations

import datetime as dt
import logging
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

BLOCK_NIGHTS = 7
RESAMPLES = 1000
PERCENTILES = (5.0, 95.0)

Statistic = Callable[[np.ndarray], float | None]


@dataclass(frozen=True)
class NightBlock:
    """One block: its site, year, first calendar Night and the rows that fall in it."""

    site: str
    year: int
    first: dt.date
    rows: np.ndarray


def night_blocks(sites: Sequence[str], evenings: Sequence[dt.date]) -> list[NightBlock]:
    """The blocks of the rows, ordered by site, year and first Night."""
    if len(sites) != len(evenings):
        raise ValueError(f"{len(sites)} sites but {len(evenings)} Nights: need the same length")
    groups: dict[tuple[str, int, int], list[int]] = {}
    year_start: dict[tuple[str, int], dt.date] = {}
    for site, ev in zip(sites, evenings, strict=True):
        key = (str(site), ev.year)
        year_start[key] = min(ev, year_start.get(key, ev))
    for i, (site, ev) in enumerate(zip(sites, evenings, strict=True)):
        start = year_start[(str(site), ev.year)]
        groups.setdefault((str(site), ev.year, (ev - start).days // BLOCK_NIGHTS), []).append(i)
    return [
        NightBlock(
            site=site,
            year=year,
            first=year_start[(site, year)] + dt.timedelta(days=BLOCK_NIGHTS * k),
            rows=np.array(rows, np.int64),
        )
        for (site, year, k), rows in sorted(groups.items())
    ]


@dataclass(frozen=True)
class PairedDifference:
    """Statistic A − statistic B on all rows, with its paired block-bootstrap interval."""

    difference: float | None
    low: float | None
    high: float | None
    statistic_a: float | None
    statistic_b: float | None
    undefined_resamples: int
    n_rows: int
    n_blocks: dict[str, int]
    settings: dict[str, Any]


def _value(stat: Statistic, idx: np.ndarray) -> float | None:
    v = stat(idx)
    return None if v is None or not math.isfinite(float(v)) else float(v)


def paired_bootstrap_difference(
    sites: Sequence[str],
    evenings: Sequence[dt.date],
    statistic_a: Statistic,
    statistic_b: Statistic,
    *,
    seed: int,
    resamples: int = RESAMPLES,
) -> PairedDifference:
    """A − B on all rows, and the 5th–95th percentile of A − B over paired resamples."""
    if not len(sites):
        raise ValueError("no rows: the bootstrap needs at least one scored Night")
    blocks = night_blocks(sites, evenings)
    by_site: dict[str, list[np.ndarray]] = {}
    for b in blocks:
        by_site.setdefault(b.site, []).append(b.rows)
    settings = {
        "seed": seed,
        "resamples": resamples,
        "percentiles": PERCENTILES,
        "block_nights": BLOCK_NIGHTS,
    }
    n_blocks = {s: len(r) for s, r in by_site.items()}

    every = np.arange(len(sites))
    a, b = _value(statistic_a, every), _value(statistic_b, every)
    if a is None or b is None:
        log.warning("bootstrap: the statistic is undefined on all rows; no interval")
        return PairedDifference(None, None, None, a, b, 0, len(sites), n_blocks, settings)

    rng = np.random.default_rng(seed)
    diffs: list[float] = []
    undefined = 0
    for _ in range(resamples):
        drawn: list[np.ndarray] = []
        for site in sorted(by_site):
            site_blocks = by_site[site]
            for i in rng.integers(0, len(site_blocks), len(site_blocks)):
                drawn.append(site_blocks[i])
        idx = np.concatenate(drawn)
        ra, rb = _value(statistic_a, idx), _value(statistic_b, idx)
        if ra is None or rb is None:
            undefined += 1
        else:
            diffs.append(ra - rb)
    if undefined:
        log.warning("bootstrap: %d of %d resamples undefined, left out", undefined, resamples)
    low, high = (float(x) for x in np.percentile(diffs, PERCENTILES)) if diffs else (None, None)
    return PairedDifference(a - b, low, high, a, b, undefined, len(sites), n_blocks, settings)
