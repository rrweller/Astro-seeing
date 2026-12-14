"""Kerber, Querel & Hanuschik (2014)'s cloud detection from the zenith sky temperature:
a detrended fluctuation analysis (DFA) of the once-a-second samples (ticket #138, D69
item 2's fallback, D122; ``papers/kerber2014_lhatpro_irt.pdf``, §2 and §3.5).

**The paper's reading of DFA.** "A data sequence, of length N, is subdivided into pieces
of equal length n. Each sub-unit of data is fit with a line … and then has that local
trend subtracted"; the mean square difference is averaged over the pieces, giving
F(n), and "the DFA function is expected to follow a power law": the slope of log F
against log n is alpha, "from the best-fit line over the τ-interval from 60–300
seconds". The paper also says "for Gaussian white noise, α = 0" and that α = 0.5 means
"the next step, increase or decrease, is equally probable" (a random walk). Those two
values hold when the line is fitted to the samples themselves, as the text describes,
not to their running sum (the textbook DFA of Peng et al., where white noise gives 0.5).
So the samples are detrended directly here; the tests check both values. "For cloudless
skies we find α ≤ 0.10" (§5; "α < 0.10" in §3.5), over 00:00-08:00 UT.

**Boxes and gaps.** Pieces are boxes of n seconds, laid end to end from the start of each
run of samples with no gap over ``MAX_GAP_S`` (the radiometer leaves the zenith for its
scans), and only boxes that end inside their run are used, so no box straddles a scan.
Every scale reads the same runs, those at least as long as the largest box, so that
small boxes in short runs (which only they fit) can't tilt the slope. The paper doesn't
say how it handled the scans. The scales are 60-300 s in steps
evenly spaced in log n (``KERBER_SCALES_S``). With fewer than ``MIN_BOXES`` boxes at
any scale, there is no alpha.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from astroseeing.experiments.cloudflag import CLEAR, CLOUDY, NO_DATA

#: Box lengths (s): 60-300 s, the paper's fit range, evenly spaced in log n.
KERBER_SCALES_S = (60, 75, 95, 120, 150, 190, 240, 300)
#: A run of samples ends at a gap longer than this (s).
MAX_GAP_S = 15
#: Boxes needed at every scale for an alpha (12 boxes of 300 s: an hour).
MIN_BOXES = 12
#: The paper's cloudless limit.
ALPHA_CLEAR = 0.10


@dataclass(frozen=True)
class Fluctuation:
    """F(n) (the samples' unit) over ``boxes`` boxes of n seconds; ``skipped`` boxes held
    under 3 samples and were left out (counted)."""

    value: float
    boxes: int
    skipped: int = 0


@dataclass(frozen=True)
class DfaResult:
    """Alpha (None without enough boxes), F(n) and the box count per scale."""

    alpha: float | None
    f: dict[int, float]
    boxes: dict[int, int]
    skipped: dict[int, int]


def _runs(seconds: np.ndarray) -> list[tuple[int, int]]:
    cut = np.flatnonzero(np.diff(seconds) > MAX_GAP_S) + 1
    edges = np.r_[0, cut, seconds.size]
    return [(int(a), int(b)) for a, b in pairwise(edges) if b > a]


def fluctuation(times: np.ndarray, values: np.ndarray, n: int, min_run_s: int = 0) -> Fluctuation:
    """F(n): the root of the mean, over boxes of ``n`` seconds, of each box's mean
    squared residual about its own least-squares line in time. Only runs lasting at
    least ``min_run_s`` seconds are read."""
    sec = np.asarray(times, "datetime64[s]").astype(np.int64)
    order = np.argsort(sec, kind="stable")
    sec, x = sec[order], np.asarray(values, float)[order]
    sq, boxes, skipped = 0.0, 0, 0
    for a, b in _runs(sec):
        s, v = sec[a:b], x[a:b]
        if s[-1] - s[0] + 1 < min_run_s:
            continue
        k = (s - s[0]) // n
        full = (s[-1] - s[0] + 1) // n  # boxes that end inside the run
        for j in range(int(full)):
            m = k == j
            if m.sum() < 3:
                skipped += 1
                continue
            tt = s[m] - s[m].mean()
            vv = v[m]
            slope = (tt * (vv - vv.mean())).sum() / (tt * tt).sum()
            resid = vv - vv.mean() - slope * tt
            sq += float((resid * resid).mean())
            boxes += 1
    return Fluctuation(float(np.sqrt(sq / boxes)) if boxes else float("nan"), boxes, skipped)


def dfa_alpha(
    times: np.ndarray, values: np.ndarray, scales: tuple[int, ...] = KERBER_SCALES_S
) -> DfaResult:
    """Alpha: the least-squares slope of log10 F(n) against log10 n over ``scales``,
    every scale read on the same runs: those long enough for the largest box."""
    fs = {n: fluctuation(times, values, n, min_run_s=max(scales)) for n in scales}
    boxes = {n: f.boxes for n, f in fs.items()}
    skipped = {n: f.skipped for n, f in fs.items()}
    values_f = {n: f.value for n, f in fs.items()}
    if min(boxes.values()) < MIN_BOXES or not all(v > 0 for v in values_f.values()):
        return DfaResult(None, values_f, boxes, skipped)
    slope = np.polyfit(np.log10(list(scales)), np.log10([values_f[n] for n in scales]), 1)[0]
    return DfaResult(float(slope), values_f, boxes, skipped)


def night_label(alpha: float | None) -> np.int8:
    """A Night's label from its alpha: ``CLEAR`` below ``ALPHA_CLEAR`` (the paper's
    "α < 0.10", §3.5), ``CLOUDY`` otherwise, ``NO_DATA`` without a finite alpha."""
    if alpha is None or not np.isfinite(alpha):
        return NO_DATA
    return CLEAR if alpha < ALPHA_CLEAR else CLOUDY
