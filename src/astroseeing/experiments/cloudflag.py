"""The Paranal cloud flag: clear, cloudy or no data per hour, from ESO's LHATPRO zenith
sky temperature (ticket #138, D69 item 2, D122; note ``docs/research/paranal-cloud-flag.md``).

A clear sky is cold at 10.5 µm, and colder the drier the air; a cloud is warmer than the
clear sky behind it. Per radiometer and year:

1. **The clear-sky baseline** (``fit_baseline``). ``T_clear = a_N + b·w`` (°C, with ``w``
   the precipitable water vapour in mm from the same rows): one slope ``b`` for the
   year, and an offset ``a_N`` for each Night N from the rows of the odd-numbered Nights
   within ``BASELINE_HALF_WINDOW`` Nights of it. The offset is the centre of the
   densest group of those rows (their half-sample mode, refined by the mean within
   ``CLIP_SIGMA`` scatters): the clear sky is Paranal's most common state, and cloud
   only adds warmth. A local offset follows the radiometers' own steps and the clear
   sky's seasonal drift, which water vapour alone doesn't explain (both seen in the
   2021 rows). The clear scatter ``sigma`` is taken from the rows *below* the baseline.
2. **Each row's excess** is ``T − T_clear``: its warmth above the clear sky at its own
   water vapour, so a clear night's drift with water vapour cancels.
3. **Each hour** hh:00 takes the rows whose mid-time (start + half the integration time,
   ESO's own plotting convention) lies in [hh−0:30, hh+0:30), the calibration's hour
   window (``astroseeing.hourvalues``). With fewer than ``MIN_ROWS`` rows it has no
   label. Otherwise it is **cloudy** when the median excess exceeds the level threshold,
   or, with at least ``MIN_ROWS_SPREAD`` rows, when the excesses' sample SD exceeds the
   spread threshold; **clear** otherwise.
4. **Thresholds** come from the data's own structure, on odd-numbered Nights only
   (``thresholds_from``): level = ``K_LEVEL`` × sigma; spread = the median plus
   ``K_SPREAD`` robust SDs of log10 of the spreads of hours whose level is clear (the
   clear spreads are skewed and close to log-normal).
5. **Suspect Nights** (``Baseline.suspect``): Nights with no offset (under
   ``BASELINE_MIN_ROWS`` rows in the window), or whose window's own scatter is over
   ``K_SUSPECT`` times the year's: the radiometer's clear sky isn't defined there (a
   radiometer off its calibration, a step inside the window), and its hours get no
   label (counted).
6. **Radiometers combined** (``combine``): one label where all radiometers with a label
   agree or only one has one; hours where they disagree get none and are counted.

Labels are ``int8``: ``CLEAR`` 0, ``CLOUDY`` 1, ``NO_DATA`` −1. Temperatures are ESO's
°C throughout (differences in °C equal differences in K). Nothing is clipped or filled:
every row and hour left out is counted by the caller's report.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from astroseeing.hourvalues import HALF_HOUR

CLEAR = np.int8(0)
CLOUDY = np.int8(1)
NO_DATA = np.int8(-1)

#: An hour needs at least this many rows for a label, and this many for its spread test.
MIN_ROWS = 2
MIN_ROWS_SPREAD = 3

_HOUR = np.timedelta64(3600, "s")


@dataclass(frozen=True)
class Rows:
    """One radiometer's usable rows, sorted by time: mid-times (``datetime64[s]``, UTC),
    sky temperature (°C), precipitable water vapour (mm), liquid water path (g/m²)."""

    times: np.ndarray
    sky_temperature: np.ndarray
    water_vapour: np.ndarray
    liquid_water_path: np.ndarray


@dataclass(frozen=True)
class Envelope:
    """The clear sky's temperature at water vapour w: ``a + b·w`` (°C), with the clear
    rows' scatter ``sigma`` (°C) and the rows the fit kept."""

    a: float
    b: float
    sigma: float
    n_rows: int

    def clear_sky(self, water_vapour: np.ndarray) -> np.ndarray:
        return self.a + self.b * np.asarray(water_vapour, float)

    def clear_sky_at(self, rows: Rows) -> np.ndarray:
        return self.clear_sky(rows.water_vapour)


@dataclass(frozen=True)
class Thresholds:
    """An hour is cloudy above ``level`` (median excess, °C) or ``spread`` (SD, °C)."""

    level: float
    spread: float


@dataclass(frozen=True)
class HourStats:
    """Per hour hh:00 of a regular grid: rows used, median excess (°C), the excesses'
    sample SD (°C; NaN under 2 rows), median water vapour (mm) and liquid water path."""

    hours: np.ndarray
    n_rows: np.ndarray
    excess: np.ndarray
    spread: np.ndarray
    water_vapour: np.ndarray
    liquid_water_path: np.ndarray


def hour_grid(first: np.datetime64, n: int) -> np.ndarray:
    return np.datetime64(first, "s") + np.arange(n) * _HOUR


def hour_stats(rows: Rows, clear_sky, first: np.datetime64, n: int) -> HourStats:
    """Per-hour statistics on the ``n`` hours from ``first`` (an hh:00, UTC).
    ``clear_sky`` is an ``Envelope`` or a ``Baseline``; rows it gives no clear sky for
    (a Night without an offset) are left out of every hour."""
    hours = hour_grid(first, n)
    k = np.floor((rows.times - (hours[0] - HALF_HOUR)) / _HOUR).astype(np.int64)
    full_excess = rows.sky_temperature - clear_sky.clear_sky_at(rows)
    inside = (k >= 0) & (k < n) & np.isfinite(full_excess)
    k = k[inside]
    excess = full_excess[inside]
    w = rows.water_vapour[inside]
    lwp = rows.liquid_water_path[inside]
    n_rows = np.bincount(k, minlength=n).astype(np.int32)
    out = {name: np.full(n, np.nan) for name in ("excess", "spread", "w", "lwp")}
    order = np.argsort(k, kind="stable")
    bounds = np.searchsorted(k[order], np.arange(n + 1))
    for h in np.flatnonzero(n_rows):
        idx = order[bounds[h] : bounds[h + 1]]
        e = excess[idx]
        out["excess"][h] = np.median(e)
        out["spread"][h] = np.std(e, ddof=1) if e.size > 1 else np.nan
        out["w"][h] = np.median(w[idx])
        out["lwp"][h] = np.median(lwp[idx])
    return HourStats(hours, n_rows, out["excess"], out["spread"], out["w"], out["lwp"])


def label_hours(stats: HourStats, thresholds: Thresholds) -> np.ndarray:
    """``CLEAR``, ``CLOUDY`` or ``NO_DATA`` per hour (see the module's step 3)."""
    labelled = stats.n_rows >= MIN_ROWS
    by_spread = (stats.n_rows >= MIN_ROWS_SPREAD) & (stats.spread > thresholds.spread)
    cloudy = (stats.excess > thresholds.level) | by_spread
    out = np.full(stats.n_rows.shape, NO_DATA, np.int8)
    out[labelled] = np.where(cloudy[labelled], CLOUDY, CLEAR)
    return out


#: Step 1: the fit keeps rows within this many clear scatters of the clear group.
CLIP_SIGMA = 2.0
#: Step 4: level threshold in clear scatters; spread threshold in robust SDs.
K_LEVEL = 3.0
K_SPREAD = 3.0
#: 1.4826 × MAD estimates a normal SD.
MAD_TO_SD = 1.4826


def _sigma_below(residual: np.ndarray) -> float:
    """The clear scatter from the rows below the line only: 1.4826 × their median
    distance under it (a normal SD); clouds, always above, can't widen it."""
    below = -residual[residual < 0]
    return float(MAD_TO_SD * np.median(below)) if below.size else float("nan")


def _half_sample_mode(x: np.ndarray) -> float:
    """The half-sample mode (Bickel & Frühwirth 2006): repeatedly keep the shortest run
    holding half of the sorted values, down to three or fewer, and take their median.
    It finds the densest group of values, whatever lies on either side."""
    x = np.sort(np.asarray(x, float))
    while x.size > 3:
        h = (x.size + 1) // 2
        i = int(np.argmin(x[h - 1 :] - x[: x.size - h + 1]))
        x = x[i : i + h]
    return float(np.median(x))


def _clear_group(residual: np.ndarray) -> tuple[float, float]:
    """The centre (half-sample mode) and scatter (``_sigma_below`` about it) of the
    densest group of residuals. At Paranal that is the clear sky, the most common state;
    cloud and a radiometer off its calibration lie above it."""
    m = _half_sample_mode(residual)
    return m, _sigma_below(residual - m)


#: The fit has converged when the line moves less than this (°C) over 0-20 mm: a
#: twentieth of a degree, far under the clear scatter (1-2 °C). The rows kept can swap
#: a few back and forth for ever (cycles of 0.01-0.04 °C were seen on the 2025 rows).
_LINE_TOL = 0.05


def fit_envelope(
    water_vapour: np.ndarray, sky_temperature: np.ndarray, max_iter: int = 200
) -> Envelope:
    """The clear-sky line ``a + b·w`` under rows of (water vapour, sky temperature).

    Least squares on every row; then the residuals' densest group (``_clear_group``)
    and a least-squares fit to the rows within ``CLIP_SIGMA`` scatters of it; then
    repeatedly: the scatter from the rows below the line, the rows within
    ``CLIP_SIGMA`` scatters of the line on either side, and the fit again, until the
    line moves less than ``_LINE_TOL``. The symmetric cut about the clear group keeps
    its centre unbiased. Raises ``ValueError`` with under 10 rows, or if the fit
    doesn't settle.
    """
    w = np.asarray(water_vapour, float)
    t = np.asarray(sky_temperature, float)
    if w.size < 10:
        raise ValueError(f"an envelope needs at least 10 rows, got {w.size}")
    b, a = np.polyfit(w, t, 1)
    r = t - (a + b * w)
    m, s = _clear_group(r)
    keep = np.abs(r - m) < CLIP_SIGMA * s
    probe = np.array([0.0, 20.0])
    for _ in range(max_iter):
        if keep.sum() < 10:
            break
        b_new, a_new = np.polyfit(w[keep], t[keep], 1)
        moved = np.abs((a_new + b_new * probe) - (a + b * probe)).max()
        a, b = a_new, b_new
        r = t - (a + b * w)
        s = _sigma_below(r)
        keep = np.abs(r) < CLIP_SIGMA * s
        if moved < _LINE_TOL:
            return Envelope(float(a), float(b), s, int(keep.sum()))
    raise ValueError("the clear-sky envelope did not converge")


def _robust(x: np.ndarray) -> tuple[float, float]:
    med = float(np.median(x))
    return med, float(MAD_TO_SD * np.median(np.abs(x - med)))


def thresholds_from(stats: HourStats, sigma: float) -> Thresholds:
    """Step 4's thresholds from the clear scatter ``sigma`` (°C) and the hours' spreads.
    ``stats`` must hold only the hours the thresholds may be set on (odd-numbered
    Nights); the caller selects them."""
    level = K_LEVEL * sigma
    ok = (
        (stats.n_rows >= MIN_ROWS_SPREAD)
        & (stats.excess <= level)
        & np.isfinite(stats.spread)
        & (stats.spread > 0)
    )
    if not ok.any():
        raise ValueError("no clear-level hour to set the spread threshold on")
    med, sd = _robust(np.log10(stats.spread[ok]))
    return Thresholds(level=level, spread=float(10 ** (med + K_SPREAD * sd)))


@dataclass(frozen=True)
class Baseline:
    """Step 1's clear sky: ``offset[N] + b·w`` for a row of Night N (°C), the year's
    clear scatter ``sigma``, and per Night the window's own scatter and row count."""

    lon_deg: float
    b: float
    sigma: float
    nights: np.ndarray  # datetime64[D], sorted
    offset: np.ndarray  # NaN: too few rows in the window
    local_sigma: np.ndarray
    window_rows: np.ndarray

    def _night_index(self, evenings: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        i = np.searchsorted(self.nights, evenings)
        i = np.clip(i, 0, self.nights.size - 1)
        return i, self.nights[i] == evenings

    def clear_sky_at(self, rows: Rows) -> np.ndarray:
        i, known = self._night_index(evening_of(rows.times, self.lon_deg))
        a = np.where(known, self.offset[i], np.nan)
        return a + self.b * rows.water_vapour

    def suspect(self) -> np.ndarray:
        """Per Night: no offset, or a window scatter over ``K_SUSPECT`` × sigma."""
        return ~np.isfinite(self.offset) | (self.local_sigma > K_SUSPECT * self.sigma)


#: Step 1: Nights each side whose odd-Night rows set a Night's offset; the rows needed.
BASELINE_HALF_WINDOW = 7
BASELINE_MIN_ROWS = 50
#: The slope has converged when it moves the line less than ``_LINE_TOL`` over 20 mm.
_SLOPE_TOL = _LINE_TOL / 20.0
#: Step 5: a window scattering more than this many times the year's sigma is suspect.
K_SUSPECT = 2.0


def _offsets(ev: np.ndarray, r: np.ndarray, nights: np.ndarray, half_window: int, min_rows: int):
    """Per Night: the clear group's centre of ``r`` over the rows within ``half_window``
    Nights, its scatter from below, and the window's row count (``ev`` sorted)."""
    day = ev.astype(np.int64)
    off = np.full(nights.size, np.nan)
    loc = np.full(nights.size, np.nan)
    cnt = np.zeros(nights.size, np.int64)
    for j, n in enumerate(nights.astype(np.int64)):
        lo, hi = np.searchsorted(day, [n - half_window, n + half_window + 1])
        cnt[j] = hi - lo
        if hi - lo < min_rows:
            continue
        x = r[lo:hi]
        m, sd = _clear_group(x)
        near = np.abs(x - m) < CLIP_SIGMA * sd
        if near.any():
            m = float(x[near].mean())
        off[j] = m
        loc[j] = _sigma_below(x - m)
    return off, loc, cnt


def fit_baseline(
    rows: Rows,
    nights: np.ndarray,
    lon_deg: float,
    half_window: int = BASELINE_HALF_WINDOW,
    min_rows: int = BASELINE_MIN_ROWS,
    max_iter: int = 50,
) -> Baseline:
    """Step 1 from ``rows``, which must be only the rows the baseline may be set on
    (night rows of odd-numbered Nights; the caller selects them), for each of
    ``nights``. The slope starts from ``fit_envelope`` and is refitted to the rows
    within ``CLIP_SIGMA`` scatters of their Night's offset until it moves less than
    ``_SLOPE_TOL``."""
    nights = np.unique(np.asarray(nights, "datetime64[D]"))
    ev = evening_of(rows.times, lon_deg)
    order = np.argsort(ev, kind="stable")
    ev = ev[order]
    w = rows.water_vapour[order]
    t = rows.sky_temperature[order]
    b = fit_envelope(w, t).b
    for _ in range(max_iter):
        r = t - b * w
        off, loc, cnt = _offsets(ev, r, nights, half_window, min_rows)
        i = np.clip(np.searchsorted(nights, ev), 0, nights.size - 1)
        res = r - np.where(nights[i] == ev, off[i], np.nan)
        ok = np.isfinite(res)
        sigma = _sigma_below(res[ok])
        keep = ok & (np.abs(np.where(ok, res, 0.0)) < CLIP_SIGMA * sigma)
        if keep.sum() < 10:
            raise ValueError("too few rows near the clear-sky baseline")
        db = float(np.polyfit(w[keep], res[keep], 1)[0])
        b += db
        if abs(db) < _SLOPE_TOL:
            r = t - b * w
            off, loc, cnt = _offsets(ev, r, nights, half_window, min_rows)
            res = r - np.where(nights[i] == ev, off[i], np.nan)
            sigma = _sigma_below(res[np.isfinite(res)])
            return Baseline(lon_deg, b, sigma, nights, off, loc, cnt)
    raise ValueError("the clear-sky baseline did not converge")


#: Step 6: why an hour has its combined label.
NONE = np.int8(0)  # no radiometer has a label
AGREE = np.int8(1)  # two or more have one, all the same
SINGLE = np.int8(2)  # exactly one has one
DISAGREE = np.int8(3)  # they differ: no label


def combine(labels: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """One label per hour from ``labels`` of shape (radiometers, hours), and the reason
    (``NONE``, ``AGREE``, ``SINGLE``, ``DISAGREE``) per hour."""
    labels = np.asarray(labels, np.int8)
    has = labels != NO_DATA
    n = has.sum(axis=0)
    n_cloudy = (labels == CLOUDY).sum(axis=0)
    n_clear = (labels == CLEAR).sum(axis=0)
    agree = (n > 0) & ((n_cloudy == n) | (n_clear == n))
    label = np.where(agree, np.where(n_cloudy > 0, CLOUDY, CLEAR), NO_DATA).astype(np.int8)
    reason = np.select(
        [n == 0, agree & (n == 1), agree], [NONE, SINGLE, AGREE], default=DISAGREE
    ).astype(np.int8)
    return label, reason


def evening_of(times: np.ndarray, lon_deg: float) -> np.ndarray:
    """The Night (``CONTEXT.md``: local mean solar noon to the next, named by its
    evening) holding each UTC time, as ``datetime64[D]``."""
    shift = np.timedelta64(round(lon_deg / 15.0 * 3600.0), "s") - np.timedelta64(12, "h")
    return (np.asarray(times, "datetime64[s]") + shift).astype("datetime64[D]")


def odd_night(evenings: np.ndarray) -> np.ndarray:
    """True where the Night's evening date is an odd day of the month."""
    ev = np.asarray(evenings, "datetime64[D]")
    day = (ev - ev.astype("datetime64[M]").astype("datetime64[D]")).astype(np.int64) + 1
    return day % 2 == 1


#: The check (step 5 of ticket #138): hours 00-08 UTC, Kerber et al.'s 00:00-08:00 UT.
CHECK_UTC_HOURS = tuple(range(9))


@dataclass(frozen=True)
class CheckResult:
    """Nights counted (at least half their check hours labelled), those with no cloudy
    hour, and the Nights of the asked parity left out for under half labelled."""

    nights: int
    clear_nights: int
    under_half: int

    @property
    def share(self) -> float | None:
        return self.clear_nights / self.nights if self.nights else None


def night_status(
    hours: np.ndarray,
    labels: np.ndarray,
    lon_deg: float,
    utc_hours: tuple[int, ...] = CHECK_UTC_HOURS,
) -> dict[np.datetime64, bool | None]:
    """Per Night (by its evening): True when it has no cloudy hour among ``utc_hours``,
    False when it has one, None when under half of ``utc_hours`` are labelled. Hours
    absent from ``hours`` count as unlabelled."""
    hours = np.asarray(hours, "datetime64[s]")
    labels = np.asarray(labels, np.int8)
    hh = (hours.astype("datetime64[h]") - hours.astype("datetime64[D]")).astype(np.int64)
    ev = evening_of(hours, lon_deg)
    sel = np.isin(hh, utc_hours)
    out: dict[np.datetime64, bool | None] = {}
    for night in np.unique(ev[sel]):
        lab = labels[sel & (ev == night)]
        labelled = lab[lab != NO_DATA]
        out[night] = None if 2 * labelled.size < len(utc_hours) else not (labelled == CLOUDY).any()
    return out


def night_check(
    hours: np.ndarray,
    labels: np.ndarray,
    lon_deg: float,
    parity: str = "even",
    utc_hours: tuple[int, ...] = CHECK_UTC_HOURS,
) -> CheckResult:
    """The share of Nights of ``parity`` ("even" or "odd") with no cloudy hour among
    ``utc_hours``, among those with at least half of ``utc_hours`` labelled
    (``night_status``)."""
    if parity not in ("even", "odd"):
        raise ValueError(f"parity is 'even' or 'odd', got {parity!r}")
    status = night_status(hours, labels, lon_deg, utc_hours)
    picked = [
        v for n, v in status.items() if bool(odd_night(np.array([n]))[0]) == (parity == "odd")
    ]
    nights = sum(v is not None for v in picked)
    clear = sum(v is True for v in picked)
    return CheckResult(nights, clear, len(picked) - nights)


def nightly_check(labels: dict, parity: str = "even") -> CheckResult:
    """The check on one label per Night (Kerber et al.'s, ``dfa.night_label``): the
    share of Nights of ``parity`` labelled ``CLEAR`` among those with a label; Nights of
    that parity without one are counted in ``under_half``."""
    if parity not in ("even", "odd"):
        raise ValueError(f"parity is 'even' or 'odd', got {parity!r}")
    picked = [
        int(v) for n, v in labels.items() if bool(odd_night(np.array([n]))[0]) == (parity == "odd")
    ]
    labelled = [v for v in picked if v != NO_DATA]
    clear = sum(v == int(CLEAR) for v in labelled)
    return CheckResult(len(labelled), int(clear), len(picked) - len(labelled))


#: Option 1 (Riley, 2026-12-14; D122d): why a Night's hours are or aren't in the hourly
#: reference.
REF_AGREE = "agree"  # the flag's Night status and Kerber et al.'s label agree: kept
REF_DISAGREE = "disagree"  # they differ: dropped
REF_NO_DFA = "no_dfa"  # Kerber et al.'s method has no alpha for the Night: dropped
REF_FLAG_UNDER_HALF = "flag_under_half"  # under half the check hours labelled: dropped


def reference_hours(
    hours: np.ndarray,
    labels: np.ndarray,
    night_labels: dict,
    lon_deg: float,
    utc_hours: tuple[int, ...] = CHECK_UTC_HOURS,
) -> tuple[np.ndarray, dict]:
    """The hourly reference (option 1): ``labels`` kept at the ``utc_hours`` of Nights
    where the flag's status (``night_status``) agrees with the Night's label in
    ``night_labels`` (evening -> ``CLEAR``/``CLOUDY``/``NO_DATA``), ``NO_DATA``
    everywhere else; and each Night's reason (``REF_*``). Hours outside ``utc_hours``
    are dropped because the two methods are compared on those hours only."""
    hours = np.asarray(hours, "datetime64[s]")
    labels = np.asarray(labels, np.int8)
    status = night_status(hours, labels, lon_deg, utc_hours)
    reason: dict = {}
    for night, flag_clear in status.items():
        dfa = night_labels.get(night, NO_DATA)
        if dfa == NO_DATA:
            reason[night] = REF_NO_DFA
        elif flag_clear is None:
            reason[night] = REF_FLAG_UNDER_HALF
        elif flag_clear == (dfa == CLEAR):
            reason[night] = REF_AGREE
        else:
            reason[night] = REF_DISAGREE
    hh = (hours.astype("datetime64[h]") - hours.astype("datetime64[D]")).astype(np.int64)
    agreed = np.array([n for n, r in reason.items() if r == REF_AGREE], "datetime64[D]")
    keep = np.isin(hh, utc_hours) & np.isin(evening_of(hours, lon_deg), agreed)
    return np.where(keep, labels, NO_DATA).astype(np.int8), reason


def rows_from_eso(rows) -> tuple[Rows, dict[str, int]]:
    """The usable rows of one radiometer's parsed ESO answer (``download.eso.EsoRows``),
    with mid-times, and a count for every row left out (step 3; D116's columns).

    Left out, in this order: no sky temperature; no water vapour; no integration time;
    an integration time over an hour (it would straddle several hours); an elevation
    given and not 90° (not zenith). Negative liquid water paths are kept as ESO wrote
    them; a missing one is NaN."""
    times = rows.times
    if np.unique(times).size != times.size:
        raise ValueError(f"{rows.table}: repeated times; rows can't be aligned")

    def col(name: str) -> np.ndarray:
        s = rows.series[name]
        v = np.full(times.size, np.nan)
        v[np.searchsorted(times, s.times)] = s.values
        return v

    times = np.sort(times, kind="stable")  # ``col`` places each value by its own time
    t, w, lwp, integ, elev = (
        col(n)
        for n in (
            "sky_temperature",
            "water_vapour",
            "liquid_water_path",
            "integration_time",
            "elevation",
        )
    )
    counts = {"rows": int(times.size)}
    left = np.ones(times.size, bool)
    for name, bad in (
        ("no_sky_temperature", ~np.isfinite(t)),
        ("no_water_vapour", ~np.isfinite(w)),
        ("no_integration_time", ~np.isfinite(integ)),
        ("integration_over_an_hour", integ > 3600.0),
        ("not_at_zenith", np.isfinite(elev) & (elev != 90.0)),
    ):
        hit = left & bad
        counts[name] = int(hit.sum())
        left &= ~hit
    counts["kept"] = int(left.sum())
    counts = {
        k: counts[k] for k in ("rows", "kept", *[k for k in counts if k not in ("rows", "kept")])
    }
    mid = times[left] + np.round(integ[left] / 2.0).astype(np.int64).astype("timedelta64[s]")
    return Rows(mid, t[left], w[left], lwp[left]), counts


def lwp_threshold_from(stats: HourStats, flag: np.ndarray) -> float:
    """The liquid-water second signal's threshold (g/m²): the median plus ``K_SPREAD``
    robust SDs of the hourly median liquid water path of hours the flag calls clear.
    The caller passes odd-numbered Nights only."""
    x = stats.liquid_water_path[(np.asarray(flag) == CLEAR) & np.isfinite(stats.liquid_water_path)]
    if not x.size:
        raise ValueError("no clear hour with a liquid water path")
    med, sd = _robust(x)
    return med + K_SPREAD * sd


def lwp_labels(stats: HourStats, threshold: float) -> np.ndarray:
    """Clear or cloudy by liquid water path alone (cloudy above ``threshold``)."""
    ok = (stats.n_rows >= MIN_ROWS) & np.isfinite(stats.liquid_water_path)
    out = np.full(stats.n_rows.shape, NO_DATA, np.int8)
    out[ok] = np.where(stats.liquid_water_path[ok] > threshold, CLOUDY, CLEAR)
    return out


def as_text(labels: np.ndarray) -> list[str | None]:
    """Labels as ``experiments.scores`` takes them: "clear", "cloudy" or None."""
    names = {int(CLEAR): "clear", int(CLOUDY): "cloudy", int(NO_DATA): None}
    return [names[int(v)] for v in np.asarray(labels)]


#: Hours (by their hh:00) and rows with the Sun at or above this get no label and don't
#: shape the fit (AGENTS.md's night hours; dark time, −18°, lies inside).
NIGHT_SUN_DEG = -12.0


def _take(stats: HourStats, mask: np.ndarray) -> HourStats:
    return HourStats(*(getattr(stats, f)[mask] for f in HourStats.__dataclass_fields__))


@dataclass(frozen=True)
class RadiometerFlag:
    """One radiometer's flag over a run of hours: the baseline and thresholds (set on
    odd-numbered Nights), the hour statistics, the labels, the masks applied and the
    counts of every hour left without a label."""

    baseline: Baseline
    thresholds: Thresholds
    lwp_threshold: float
    stats: HourStats
    labels: np.ndarray
    lwp: np.ndarray
    night: np.ndarray  # hh:00 with the Sun below NIGHT_SUN_DEG
    suspect: np.ndarray  # in a suspect Night (step 5)
    odd: np.ndarray  # in an odd-numbered Night
    counts: dict[str, int]

    def labels_at(self, level_shift: float) -> np.ndarray:
        """The labels with the level threshold moved by ``level_shift`` °C (the check's
        sensitivity); the spread threshold and the masks unchanged."""
        thr = Thresholds(self.thresholds.level + level_shift, self.thresholds.spread)
        return _masked(label_hours(self.stats, thr), self.night, self.suspect)


def _masked(labels: np.ndarray, night: np.ndarray, suspect: np.ndarray) -> np.ndarray:
    out = labels.copy()
    out[~night | suspect] = NO_DATA
    return out


def flag_radiometer(
    rows: Rows,
    row_sun_deg: np.ndarray,
    first_hour: np.datetime64,
    n_hours: int,
    hour_sun_deg: np.ndarray,
    lon_deg: float,
) -> RadiometerFlag:
    """Steps 1-5 for one radiometer (one year, as the caller runs it): the baseline from
    the night rows of odd Nights, thresholds from odd Nights' night hours outside
    suspect Nights, and labels for every hour. ``row_sun_deg`` and ``hour_sun_deg`` are
    the Sun's altitude at each row's mid-time and at each hh:00."""
    row_ev = evening_of(rows.times, lon_deg)
    setting_rows = (np.asarray(row_sun_deg) < NIGHT_SUN_DEG) & odd_night(row_ev)
    hours = hour_grid(first_hour, n_hours)
    hour_ev = evening_of(hours, lon_deg)
    nights = np.unique(hour_ev)
    base = fit_baseline(_take_rows(rows, setting_rows), nights, lon_deg)

    stats = hour_stats(rows, base, first_hour, n_hours)
    night = np.asarray(hour_sun_deg) < NIGHT_SUN_DEG
    suspect = np.isin(hour_ev, nights[base.suspect()])
    odd = odd_night(hour_ev)
    setting = night & odd & ~suspect
    thr = thresholds_from(_take(stats, setting), base.sigma)
    raw = label_hours(stats, thr)
    labels = _masked(raw, night, suspect)
    lwp_thr = lwp_threshold_from(_take(stats, setting), labels[setting])
    lwp = _masked(lwp_labels(stats, lwp_thr), night, suspect)
    by_level = stats.excess > thr.level
    counts = {
        "hours": int(n_hours),
        "daylight_hours": int((~night).sum()),
        "night_hours": int(night.sum()),
        "suspect_nights": int(base.suspect().sum()),
        "suspect_hours": int((night & suspect).sum()),
        "night_hours_too_few_rows": int((night & ~suspect & (raw == NO_DATA)).sum()),
        "clear_hours": int((labels == CLEAR).sum()),
        "cloudy_hours": int((labels == CLOUDY).sum()),
        "cloudy_by_level": int(((labels == CLOUDY) & by_level).sum()),
        "cloudy_by_spread_only": int(((labels == CLOUDY) & ~by_level).sum()),
    }
    return RadiometerFlag(base, thr, lwp_thr, stats, labels, lwp, night, suspect, odd, counts)


def _take_rows(rows: Rows, mask: np.ndarray) -> Rows:
    return Rows(*(getattr(rows, f)[mask] for f in Rows.__dataclass_fields__))
