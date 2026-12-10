"""The Paranal cloud flag: clear, cloudy or no data per hour, from ESO's LHATPRO zenith
sky temperature (ticket #138, D69 item 2, D122; note ``docs/research/paranal-cloud-flag.md``).

A clear sky is cold at 10.5 µm, and colder the drier the air; a cloud is warmer than the
clear sky behind it. Per radiometer and year:

1. **The clear-sky envelope.** ``T_clear(w) = a + b·w`` (°C, with ``w`` the precipitable
   water vapour in mm from the same rows), fitted to the cold edge of the rows by a
   one-sided clipped fit (``fit_envelope``): clouds only ever add warmth, so rows more
   than ``CLIP_SIGMA`` scatters above the line are left out and the fit repeated. The
   clear scatter ``sigma`` is taken from the rows *below* the line only.
2. **Each row's excess** is ``T − T_clear(w)``: its warmth above the clear sky at its own
   water vapour, so a clear night's drift with water vapour cancels.
3. **Each hour** hh:00 takes the rows whose mid-time (start + half the integration time,
   ESO's own plotting convention) lies in [hh−0:30, hh+0:30), the calibration's hour
   window (``astroseeing.hourvalues``). With fewer than ``min_rows`` rows it has no
   label. Otherwise it is **cloudy** when the median excess exceeds the level threshold
   or the excesses' sample SD exceeds the spread threshold, and **clear** otherwise.
4. **Thresholds** come from the data's own structure, on odd-numbered Nights only
   (``thresholds_from``): level = ``K_LEVEL`` × sigma; spread = the median plus
   ``K_SPREAD`` robust SDs of the spreads of hours whose level is clear.
5. **Suspect Nights** (``suspect_nights``): where even the coldest tenth of a
   radiometer's rows over the surrounding ``SUSPECT_HALF_WINDOW`` Nights each side lies
   above the level threshold, the radiometer is read as off its calibration, not as
   under cloud for two weeks, and its hours there get no label (counted).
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

#: An hour needs at least this many rows for a label (and an SD of its spread).
MIN_ROWS = 3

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


def hour_stats(rows: Rows, envelope: Envelope, first: np.datetime64, n: int) -> HourStats:
    """Per-hour statistics on the ``n`` hours from ``first`` (an hh:00, UTC)."""
    hours = hour_grid(first, n)
    k = np.floor((rows.times - (hours[0] - HALF_HOUR)) / _HOUR).astype(np.int64)
    inside = (k >= 0) & (k < n)
    k = k[inside]
    excess = (rows.sky_temperature - envelope.clear_sky(rows.water_vapour))[inside]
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


def label_hours(stats: HourStats, thresholds: Thresholds, min_rows: int = MIN_ROWS) -> np.ndarray:
    """``CLEAR``, ``CLOUDY`` or ``NO_DATA`` per hour (see the module's step 3)."""
    labelled = stats.n_rows >= max(min_rows, 2)
    cloudy = (stats.excess > thresholds.level) | (stats.spread > thresholds.spread)
    out = np.full(stats.n_rows.shape, NO_DATA, np.int8)
    out[labelled] = np.where(cloudy[labelled], CLOUDY, CLEAR)
    return out


#: Step 1: rows more than this many clear scatters above the line are left out of the fit.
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


def fit_envelope(
    water_vapour: np.ndarray, sky_temperature: np.ndarray, max_iter: int = 200
) -> Envelope:
    """The clear-sky line ``a + b·w`` under rows of (water vapour, sky temperature).

    Least squares on every row, then repeatedly: the scatter from the rows below the
    line, keep the rows less than ``CLIP_SIGMA`` scatters above it, fit again; until the
    kept rows stop changing. Raises ``ValueError`` with under 10 rows or no convergence.
    """
    w = np.asarray(water_vapour, float)
    t = np.asarray(sky_temperature, float)
    if w.size < 10:
        raise ValueError(f"an envelope needs at least 10 rows, got {w.size}")
    keep = np.ones(w.size, bool)
    for _ in range(max_iter):
        b, a = np.polyfit(w[keep], t[keep], 1)
        r = t - (a + b * w)
        sigma = _sigma_below(r[keep])
        new = r < CLIP_SIGMA * sigma
        if np.array_equal(new, keep):
            return Envelope(float(a), float(b), sigma, int(keep.sum()))
        keep = new
        if keep.sum() < 10:
            break
    raise ValueError("the clear-sky envelope did not converge")


def _robust(x: np.ndarray) -> tuple[float, float]:
    med = float(np.median(x))
    return med, float(MAD_TO_SD * np.median(np.abs(x - med)))


def thresholds_from(stats: HourStats, envelope: Envelope, min_rows: int = MIN_ROWS) -> Thresholds:
    """Step 4's thresholds. ``stats`` must hold only the hours the thresholds may be set
    on (odd-numbered Nights); the caller selects them."""
    level = K_LEVEL * envelope.sigma
    ok = (stats.n_rows >= max(min_rows, 2)) & (stats.excess <= level) & np.isfinite(stats.spread)
    if not ok.any():
        raise ValueError("no clear-level hour to set the spread threshold on")
    med, sd = _robust(stats.spread[ok])
    return Thresholds(level=level, spread=med + K_SPREAD * sd)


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


#: Step 5: the window each side of a Night, and the share of coldest rows tested.
SUSPECT_HALF_WINDOW = 7
SUSPECT_QUANTILE = 0.1
SUSPECT_MIN_ROWS = 50


def suspect_nights(
    row_evenings: np.ndarray,
    row_excess: np.ndarray,
    nights: np.ndarray,
    level: float,
    half_window: int = SUSPECT_HALF_WINDOW,
    min_rows: int = SUSPECT_MIN_ROWS,
) -> np.ndarray:
    """True for each Night in ``nights`` where the ``SUSPECT_QUANTILE`` of the excesses
    of the rows of the Nights within ``half_window`` each side exceeds ``level``. A
    window with fewer than ``min_rows`` rows is never suspect."""
    ev = np.asarray(row_evenings, "datetime64[D]").astype(np.int64)
    order = np.argsort(ev, kind="stable")
    ev, ex = ev[order], np.asarray(row_excess, float)[order]
    out = np.zeros(len(nights), bool)
    for i, n in enumerate(np.asarray(nights, "datetime64[D]").astype(np.int64)):
        lo, hi = np.searchsorted(ev, [n - half_window, n + half_window + 1])
        if hi - lo >= min_rows:
            out[i] = np.quantile(ex[lo:hi], SUSPECT_QUANTILE) > level
    return out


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


def night_check(
    hours: np.ndarray,
    labels: np.ndarray,
    lon_deg: float,
    parity: str = "even",
    utc_hours: tuple[int, ...] = CHECK_UTC_HOURS,
) -> CheckResult:
    """The share of Nights of ``parity`` ("even" or "odd") with no cloudy hour among
    ``utc_hours``, among those with at least half of ``utc_hours`` labelled. Hours
    absent from ``hours`` count as unlabelled."""
    if parity not in ("even", "odd"):
        raise ValueError(f"parity is 'even' or 'odd', got {parity!r}")
    hours = np.asarray(hours, "datetime64[s]")
    labels = np.asarray(labels, np.int8)
    hh = (hours.astype("datetime64[h]") - hours.astype("datetime64[D]")).astype(np.int64)
    ev = evening_of(hours, lon_deg)
    sel = np.isin(hh, utc_hours) & (odd_night(ev) == (parity == "odd"))
    nights = clear = under = 0
    for night in np.unique(ev[sel]):
        lab = labels[sel & (ev == night)]
        labelled = lab[lab != NO_DATA]
        if 2 * labelled.size < len(utc_hours):
            under += 1
            continue
        nights += 1
        clear += int(not (labelled == CLOUDY).any())
    return CheckResult(nights, clear, under)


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

    order = np.argsort(times, kind="stable")
    times = times[order]
    t, w, lwp, integ, elev = (
        col(n)[order]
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


def lwp_labels(stats: HourStats, threshold: float, min_rows: int = MIN_ROWS) -> np.ndarray:
    """Clear or cloudy by liquid water path alone (cloudy above ``threshold``)."""
    ok = (stats.n_rows >= max(min_rows, 2)) & np.isfinite(stats.liquid_water_path)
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
    """One radiometer's flag over a run of hours: the fitted envelope and thresholds
    (set on odd-numbered Nights), the hour statistics, the labels, the masks applied
    and the counts of every hour left without a label."""

    envelope: Envelope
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
    """Steps 1-5 for one radiometer (one year, as the caller runs it): the envelope from
    night rows of odd Nights, suspect Nights from it, the envelope again without them,
    suspect Nights again, then thresholds from odd Nights' night hours outside suspect
    Nights, and labels for every hour. ``row_sun_deg`` and ``hour_sun_deg`` are the
    Sun's altitude at each row's mid-time and at each hh:00."""
    row_ev = evening_of(rows.times, lon_deg)
    night_row = np.asarray(row_sun_deg) < NIGHT_SUN_DEG
    fit_rows = night_row & odd_night(row_ev)
    hours = hour_grid(first_hour, n_hours)
    nights = np.unique(evening_of(hours, lon_deg))

    def suspects(env: Envelope) -> np.ndarray:
        excess = rows.sky_temperature - env.clear_sky(rows.water_vapour)
        sus = suspect_nights(row_ev[night_row], excess[night_row], nights, K_LEVEL * env.sigma)
        return nights[sus]

    env = fit_envelope(rows.water_vapour[fit_rows], rows.sky_temperature[fit_rows])
    bad = suspects(env)
    keep = fit_rows & ~np.isin(row_ev, bad)
    env = fit_envelope(rows.water_vapour[keep], rows.sky_temperature[keep])
    bad = suspects(env)

    stats = hour_stats(rows, env, first_hour, n_hours)
    hour_ev = evening_of(hours, lon_deg)
    night = np.asarray(hour_sun_deg) < NIGHT_SUN_DEG
    suspect = np.isin(hour_ev, bad)
    odd = odd_night(hour_ev)
    setting = night & odd & ~suspect
    thr = thresholds_from(_take(stats, setting), env)
    raw = label_hours(stats, thr)
    labels = _masked(raw, night, suspect)
    lwp_thr = lwp_threshold_from(_take(stats, setting), labels[setting])
    lwp = _masked(lwp_labels(stats, lwp_thr), night, suspect)
    counts = {
        "hours": int(n_hours),
        "daylight_hours": int((~night).sum()),
        "night_hours": int(night.sum()),
        "suspect_nights": int(bad.size),
        "suspect_hours": int((night & suspect).sum()),
        "night_hours_too_few_rows": int((night & ~suspect & (raw == NO_DATA)).sum()),
        "clear_hours": int((labels == CLEAR).sum()),
        "cloudy_hours": int((labels == CLOUDY).sum()),
        "cloudy_by_level": int(((labels == CLOUDY) & (stats.excess > thr.level)).sum()),
        "cloudy_by_spread_only": int(
            ((labels == CLOUDY) & ~(stats.excess > thr.level) & (stats.spread > thr.spread)).sum()
        ),
    }
    return RadiometerFlag(env, thr, lwp_thr, stats, labels, lwp, night, suspect, odd, counts)
