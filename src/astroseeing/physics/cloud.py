"""Cloud cover above a height from pressure-level cloud fractions (docs/RESEARCH.md §5 step 5).

C(h) combines the cloud fractions ``cc`` of all valid levels with Z ≥ h under an
overlap rule:

* ``random``:      1 − C = Π (1 − cᵢ)
* ``maximum``:     C = max cᵢ
* ``max-random``:  Geleyn & Hollingsworth (1979): adjacent cloudy levels overlap
  maximally, cloud blocks separated by a clear level overlap randomly:
  1 − C = (1 − c_top) Π_{i below top} (1 − max(cᵢ, cᵢ₊₁)) / (1 − cᵢ₊₁)
* ``exp-random``:  exponential-random overlap with a decorrelation length L (m),
  ERA5's own kind of rule. Working down from the top, the pair cover of
  neighbouring levels cᵢ₊₁ (upper) and cᵢ is

      pairᵢ = α·max(cᵢ, cᵢ₊₁) + (1 − α)·(cᵢ + cᵢ₊₁ − cᵢcᵢ₊₁),  α = exp(−Δz / L),

  with Δz = Zᵢ₊₁ − Zᵢ, and 1 − C = (1 − c_top) Π_{i below top} (1 − pairᵢ) / (1 − cᵢ₊₁),
  the factor being 0 once an upper level is overcast. α = 1 is ``max-random`` and
  α = 0 is ``random``. Sources:

  - ECMWF ecRad, ``radiation/radiation_cloud_cover.F90``, routine
    ``cum_cloud_cover_exp_ran`` (the pair cover and the product above), and
    ``radiation/radiation_cloud.F90``, ``set_overlap_param_fix`` (α = exp(−Δz/L)),
    https://github.com/ecmwf-ifs/ecrad, master; read 2026-12-03 (D69) and again
    2026-12-10 (D115).
  - IFS Documentation Cy41r2, Part IV: Physical Processes (ECMWF 2016), read
    2026-12-10: §2.4 (p. 20) gives the McRad radiation scheme "a generalized overlap
    with decorrelation lengths of 2 km for cloud cover"; routine CLDPP (p. 110)
    computes total cloud with "a generalised cloud overlap assumption between
    maximum and random (Hogan and Illingworth, 2000 …)", "the same as used in the
    IFS McICA radiation scheme". It prints no formula, and no length for CLDPP
    itself, so the 2 km default (D59 item 6) is inferred, not stated (D115).

All four are non-increasing as h rises (removing the lowest level never adds
cover). The rule is chosen in phase 1 by checking C(surface) against ERA5's own
total cloud cover; ``max-random`` stays the default until Riley decides (D6).

Cloud fractions outside [0, 1] are clipped **and counted** (``cc_below_0``,
``cc_above_1``); non-finite and underground levels are treated as clear and
counted (``cc_level_masked``).
"""

from __future__ import annotations

import math

import numpy as np

from astroseeing.qc import QCCounts

OVERLAP_RULES = ("random", "maximum", "max-random", "exp-random")

#: The rule used when none is named; it stays ``max-random`` until Riley decides (D6).
DEFAULT_OVERLAP_RULE = "max-random"

#: Decorrelation length (m) of ``exp-random`` when none is given (D59 item 6, D69 item 7).
DEFAULT_DECORRELATION_LENGTH_M = 2000.0


def resolve_decorrelation_length(rule: str, decorrelation_length_m: float | None) -> float | None:
    """The length ``exp-random`` uses (default 2 km); refuse one given to another rule."""
    if rule != "exp-random":
        if decorrelation_length_m is not None:
            raise ValueError(
                f"a decorrelation length applies only to rule 'exp-random', not {rule!r}"
            )
        return None
    if decorrelation_length_m is None:
        return DEFAULT_DECORRELATION_LENGTH_M
    L = float(decorrelation_length_m)
    if not (math.isfinite(L) and L > 0.0):
        raise ValueError(f"decorrelation length must be finite and > 0 m, got {L!r}")
    return L


def clean_cloud_fraction(
    cc: np.ndarray, level_valid: np.ndarray | None = None, qc: QCCounts | None = None
) -> np.ndarray:
    """Clip to [0, 1] and zero out invalid levels, recording every change in ``qc``."""
    cc = np.asarray(cc, dtype=np.float64)
    finite = np.isfinite(cc)
    valid = finite if level_valid is None else finite & np.asarray(level_valid, bool)
    if qc is not None:
        qc.add("cc_level_masked", int((~valid).sum()), cc.size)
        qc.add("cc_below_0", int((valid & (cc < 0)).sum()), int(valid.sum()))
        qc.add("cc_above_1", int((valid & (cc > 1)).sum()), int(valid.sum()))
    return np.where(valid, np.clip(np.where(finite, cc, 0.0), 0.0, 1.0), 0.0)


def suffix_cover(
    cc: np.ndarray,
    rule: str = DEFAULT_OVERLAP_RULE,
    z_m: np.ndarray | None = None,
    decorrelation_length_m: float | None = None,
) -> np.ndarray:
    """Cover of levels k..top for every k, shape (..., nlev + 1); last entry is 0.

    ``cc`` must already be cleaned (in [0, 1], level axis last, bottom → top).
    ``z_m`` (level heights, m, broadcastable to ``cc``) and ``decorrelation_length_m``
    are used by ``exp-random`` only: the other rules ignore ``z_m`` (``cloud_cover_above``
    always passes it), and a length given with another rule raises.
    """
    if rule not in OVERLAP_RULES:
        raise ValueError(f"rule must be one of {OVERLAP_RULES}, got {rule!r}")
    L = resolve_decorrelation_length(rule, decorrelation_length_m)
    cc = np.asarray(cc, dtype=np.float64)
    if rule == "exp-random":
        if z_m is None:
            raise ValueError("rule 'exp-random' needs the level heights z_m")
        return _suffix_cover_exp_random(cc, np.asarray(z_m, dtype=np.float64), L)
    nlev = cc.shape[-1]
    out = np.zeros((*cc.shape[:-1], nlev + 1))
    if rule == "maximum":
        acc = np.zeros(cc.shape[:-1])
        for k in range(nlev - 1, -1, -1):
            acc = np.maximum(acc, cc[..., k])
            out[..., k] = acc
        return out

    clear = np.ones(cc.shape[:-1])
    for k in range(nlev - 1, -1, -1):
        c = cc[..., k]
        if rule == "random" or k == nlev - 1:
            clear = clear * (1.0 - c)
        else:
            above = cc[..., k + 1]
            # When the level above is overcast the clear fraction is already 0,
            # so the ratio's value does not matter; use 1 to avoid 0/0.
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = np.where(above < 1.0, (1.0 - np.maximum(c, above)) / (1.0 - above), 1.0)
            clear = clear * ratio
        out[..., k] = 1.0 - clear
    return np.clip(out, 0.0, 1.0)  # removes only floating-point round-off (|excess| < 1e-15)


def _suffix_cover_exp_random(cc: np.ndarray, z: np.ndarray, L: float) -> np.ndarray:
    """``suffix_cover`` under exponential-random overlap (formula in the module docstring).

    α only matters where both levels of a pair are cloudy: with one clear level the
    pair cover is the other level's fraction whatever α is. So only those pairs
    need a height difference, and one that is not finite and > 0 raises.
    """
    nlev = cc.shape[-1]
    out = np.zeros((*cc.shape[:-1], nlev + 1))
    if nlev == 0:
        return out  # no levels: no cover, as for the other rules
    z = np.broadcast_to(z, cc.shape)
    with np.errstate(invalid="ignore"):
        dz = z[..., 1:] - z[..., :-1]  # (..., nlev − 1): pair i is levels i (lower), i + 1
        both = (cc[..., 1:] > 0.0) & (cc[..., :-1] > 0.0)
        bad = both & ~(np.isfinite(dz) & (dz > 0.0))
    if bad.any():
        raise ValueError(
            f"rule 'exp-random': {int(bad.sum())} pair(s) of cloudy neighbouring levels "
            "have a height difference that is not finite and > 0 (heights must increase)"
        )
    with np.errstate(over="ignore", invalid="ignore"):
        alpha = np.where(both, np.exp(-np.where(both, dz, 0.0) / L), 0.0)

    clear = 1.0 - cc[..., nlev - 1]
    out[..., nlev - 1] = cc[..., nlev - 1]
    for k in range(nlev - 2, -1, -1):
        c = cc[..., k]
        above = cc[..., k + 1]
        a = alpha[..., k]
        pair = a * np.maximum(c, above) + (1.0 - a) * (c + above - c * above)
        # When the level above is overcast the clear fraction is already 0 (ecRad
        # sets it to 0 there); use 1 to avoid 0/0, as max-random does.
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(above < 1.0, (1.0 - pair) / (1.0 - above), 1.0)
        clear = clear * ratio
        out[..., k] = 1.0 - clear
    return np.clip(out, 0.0, 1.0)  # removes only floating-point round-off (|excess| < 1e-15)


def cloud_cover_above(
    h: np.ndarray,
    cc: np.ndarray,
    z_m: np.ndarray,
    level_valid: np.ndarray | None = None,
    rule: str = DEFAULT_OVERLAP_RULE,
    qc: QCCounts | None = None,
    decorrelation_length_m: float | None = None,
) -> np.ndarray:
    """C(h): cover of all valid levels with Z ≥ h, shape (..., nh).

    Parameters
    ----------
    h
        Heights (m), shape (nh,) or (..., nh).
    cc, z_m, level_valid
        Level arrays (..., nlev), bottom → top; ``z_m`` must increase.
    rule
        One of ``OVERLAP_RULES``; the default stays ``max-random`` (D6).
    decorrelation_length_m
        ``exp-random`` only: L in metres, default ``DEFAULT_DECORRELATION_LENGTH_M``.
        Refused (``ValueError``) with any other rule, and when not finite and > 0.
    """
    resolve_decorrelation_length(rule, decorrelation_length_m)  # refuse before counting into qc
    ccc = clean_cloud_fraction(cc, level_valid, qc)
    z = np.asarray(z_m, dtype=np.float64)
    cover = suffix_cover(ccc, rule, z_m=z, decorrelation_length_m=decorrelation_length_m)
    # Invalid levels already have zero cover. Give each one the height of the
    # nearest valid level below it (running maximum), so the level count below
    # stays correct even when an invalid level sits mid-column.
    ok = np.isfinite(z)
    if level_valid is not None:
        ok &= np.asarray(level_valid, bool)
    zz = np.maximum.accumulate(np.where(ok, z, -np.inf), axis=-1)
    hh = np.asarray(h, dtype=np.float64)
    # k*(h) = number of levels strictly below h (levels are sorted by height).
    kstar = np.sum(zz[..., None, :] < hh[..., :, None], axis=-1)  # (..., nh)
    return np.take_along_axis(cover, kstar, axis=-1)
