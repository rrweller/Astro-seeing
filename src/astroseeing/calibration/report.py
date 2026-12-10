"""The Markdown tables of ``reports/calibration.md`` (ticket #120; spec #108's outline,
sections 1, 3 and 5–8; D107).

Each function turns stored results (the JSON-ready dicts the calibration calls return
and the CT stores) into Markdown, so the CT writes the prose and never types a number:

* :func:`summary_section` (1): the frozen numbers per Cₙ² model, each model's gated
  checks, the verdict, and "provisional" with its reason under the fallback;
* :func:`coverage_section` (3): per site, quantity and data set, the hours and Nights
  and every reason's count;
* :func:`stage1_section` (5): K with its interval and comparison values, and the
  per-site, per-season and per-year diagnostics;
* :func:`stage2_section` (6): per option, the number, bound and interval, the
  cross-validation folds, and the rule's recommendation;
* :func:`held_out_section` (7): the gated table again, with the statistics behind it;
* :func:`statistics_section` (8): every reported statistic per Cₙ² model × option ×
  site × quantity × data set (fit, cross-validation, held-out).

:func:`report_tables` renders them all from one bundle. Seeing is in arcseconds at
500 nm and zenith; a value that is undefined prints as "—".
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from astroseeing.calibration.fit import OPTIONS
from astroseeing.calibration.matching import REASONS
from astroseeing.calibration.scoring import THRESHOLDS

DASH = "—"
MODEL_NAMES = {"osborn_sarazin": "Osborn–Sarazin", "tatarskii_hmnsp99": "Tatarskii + HMNSP99"}
KIND_NAMES = {"mass": "MASS seeing", "total": "total seeing"}
PROVISIONAL = (
    "**Provisional:** judged under the no-TMT fallback (three checks; D58 item 4). "
    "Carrying MASS seeing over to other sites is untested."
)


def _num(v: Any, fmt: str) -> str:
    return DASH if v is None else format(v, fmt)


def _arc(v: Any) -> str:
    """Seeing or a bias in arcseconds, signed where it is a difference."""
    return _num(v, ".3f")


def _bias(v: Any) -> str:
    """A signed difference; a value that rounds to zero prints as +0.000."""
    return DASH if v is None else format(round(v, 3) + 0.0, "+.3f")


def _k(v: Any) -> str:
    return _num(v, ".4g")


def _x(v: Any, option: str) -> str:
    """A ground-layer number: G in m^(1/3) for ``constant``, a multiplier otherwise."""
    if v is None:
        return DASH
    return f"{v:.3e} m^(1/3)" if option == "constant" else f"{v:.4g}"


def _interval(v: Any, fmt: Any = _k) -> str:
    return DASH if v is None else f"{fmt(v[0])} to {fmt(v[1])}"


def _r(v: Any) -> str:
    return _num(v, ".2f")


def _frac(v: Any) -> str:
    return DASH if v is None else f"{100 * v:.0f}%"


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def _in_order(by_option: Mapping[str, Any]) -> list[tuple[str, Any]]:
    """Options simplest first (D59 item 5's order), any other after."""
    rank = {o: i for i, o in enumerate(OPTIONS)}
    return sorted(by_option.items(), key=lambda kv: (rank.get(kv[0], len(rank)), kv[0]))


def _model(name: str) -> str:
    return MODEL_NAMES.get(name, name)


# --- 1. Summary -------------------------------------------------------------------------


def frozen_numbers_table(freeze: Mapping[str, Any]) -> str:
    rows = []
    for name, m in sorted(freeze["models"].items()):
        rows.append(
            [
                _model(name),
                _k(m["k"]),
                _interval(m["k_interval"]),
                _k(m.get("k_over_6")),
                m["option"],
                _x(m["x"], m["option"]),
                _interval(m["x_interval"], lambda v, o=m["option"]: _x(v, o)),
                "yes" if m["bound_binds"] else "no",
            ]
        )
    return _table(
        [
            "Cₙ² model",
            "K",
            "K 90% interval",
            "K ÷ 6.0",
            "ground layer",
            "number",
            "number 90% interval",
            "bound binds",
        ],
        rows,
    )


def gated_table(gate: Mapping[str, Any]) -> str:
    rows = []
    for c in gate["checks"]:
        if c["status"] == "no_scored_nights":
            verdict = "fail (no scored Night)"
        else:
            verdict = "pass" if c["passed"] else "fail"
        rows.append(
            [
                f"{KIND_NAMES[c['kind']]}, {c['site']}",
                str(c["nights"]),
                _bias(c["bias"]),
                _interval(c["interval"], _bias),
                f"{c['limit']:.2f}",
                verdict,
                "interval crosses the limit" if c["crosses_limit"] else "",
            ]
        )
    return _table(
        [
            "check",
            "Nights",
            "bias (″)",
            "90% interval (″)",
            "limit on \\|bias\\| (″)",
            "result",
            "interval",
        ],
        rows,
    )


def _verdict(name: str, gate: Mapping[str, Any]) -> str:
    n = len(gate["checks"])
    passed = sum(c["passed"] for c in gate["checks"])
    word = "pass" if gate["passed"] else "fail"
    line = f"**{_model(name)}: {word}** ({passed} of {n} checks pass; all {n} must)."
    return line + (" " + PROVISIONAL if gate["provisional"] else "")


def summary_section(held_out: Mapping[str, Any]) -> str:
    parts = ["### Frozen numbers", "", frozen_numbers_table(held_out["freeze"])]
    for name, m in sorted(held_out["models"].items()):
        parts += ["", f"### Gated checks, {_model(name)}", "", gated_table(m["gate"]), ""]
        parts.append(_verdict(name, m["gate"]))
    return "\n".join(parts)


# --- 3. Matching and coverage -----------------------------------------------------------


def coverage_section(rows: Sequence[Mapping[str, Any]]) -> str:
    """``rows``: score dicts (``scoring.score_set``) with a ``data`` label added."""
    out = []
    for s in rows:
        c = s["coverage"]
        out.append(
            [
                s["site"],
                s["quantity"],
                s["data"],
                str(c["hours"]["dark"]),
                str(c["hours"]["with_samples"]),
                str(c["hours"]["matched"]),
                str(c["nights"]["scored"]),
                str(c["nights"]["too_few_matched_hours"]),
                *(str(c["hours"]["reasons"][r]) for r in REASONS),
            ]
        )
    return _table(
        [
            "site",
            "quantity",
            "data",
            "dark hours",
            "hours with samples",
            "matched hours",
            "Nights scored",
            "Nights under 4 matched hours",
            *REASONS,
        ],
        out,
    )


# --- 5. Stage 1 -------------------------------------------------------------------------


def _diagnostics(fit: Mapping[str, Any], fmt: Any) -> str:
    rows = []
    for kind in ("site", "season", "year"):
        for key, d in fit["diagnostics"].get(kind, {}).items():
            rows.append(
                [kind, key, str(d["nights"]), fmt(d["number"]), _interval(d["interval"], fmt)]
            )
    return _table(["by", "which", "Nights", "number", "90% interval"], rows)


def stage1_section(fits: Mapping[str, Mapping[str, Any]]) -> str:
    """``fits``: per Cₙ² model, the stage-1 ``FitResult.to_dict()``."""
    rows = []
    for name, f in sorted(fits.items()):
        rows.append(
            [
                _model(name),
                f["quantity"],
                _k(f["number"]),
                _interval(f["interval"]),
                _k(f["number"] / 6.0) if name == "osborn_sarazin" else DASH,
                _k(f["comparison"]["least_squares"]),
                _k(f["comparison"]["ratio_of_medians"]),
                ", ".join(f"{s} {n}" for s, n in f["nights_per_site"].items()),
            ]
        )
    parts = [
        _table(
            [
                "Cₙ² model",
                "quantity",
                "K",
                "90% interval",
                "K ÷ 6.0",
                "least squares (comparison)",
                "ratio of medians (comparison)",
                "Nights per site",
            ],
            rows,
        ),
    ]
    for name, f in sorted(fits.items()):
        parts += ["", f"Diagnostics only, {_model(name)} (never used):", "", _diagnostics(f, _k)]
    return "\n".join(parts)


# --- 6. Stage 2 -------------------------------------------------------------------------


def stage2_section(
    fits: Mapping[str, Mapping[str, Mapping[str, Any] | None]],
    cross_validation: Mapping[str, Mapping[str, Mapping[str, Any]]],
    recommendation: Mapping[str, Mapping[str, Any]],
) -> str:
    """Per Cₙ² model: ``fits[model][option]`` (``FitResult.to_dict()``; None for
    ``none``), ``cross_validation[model][option]`` (``CrossValidation.to_dict()``) and
    ``recommendation[model]`` (``Recommendation.as_dict()``)."""
    parts: list[str] = []
    for name in sorted(cross_validation):
        rows = []
        for option, cv in _in_order(cross_validation[name]):
            f = fits.get(name, {}).get(option)
            by_kind = cv["mean_abs_bias_by_kind"]
            rows.append(
                [
                    option,
                    DASH if f is None else _x(f["number"], option),
                    DASH if f is None else ("yes" if f["bound_binds"] else "no"),
                    DASH if f is None else _interval(f["interval"], lambda v, o=option: _x(v, o)),
                    DASH if f is None else _bias(f["bias"]),
                    _arc(by_kind.get("site")),
                    _arc(by_kind.get("year")),
                    _arc(cv["mean_abs_bias"]),
                ]
            )
        rec = recommendation[name]
        parts += [
            f"### {_model(name)}",
            "",
            _table(
                [
                    "option",
                    "number",
                    "bound binds",
                    "90% interval",
                    "fit-set bias (″)",
                    "CV mean \\|bias\\|, sites (″)",
                    "CV mean \\|bias\\|, years (″)",
                    "CV mean \\|bias\\|, all folds (″)",
                ],
                rows,
            ),
            "",
            f"The rule recommends **{rec['option']}** (lowest: {rec['lowest']}; a more "
            f"complex option must be better by at least {rec['margin']:.2f}″). "
            "Not applied: Riley chooses.",
            "",
            "Cross-validation folds:",
            "",
        ]
        fold_rows = []
        for option, cv in _in_order(cross_validation[name]):
            for fold in cv["folds"]:
                fold_rows.append(
                    [
                        option,
                        f"{fold['kind']} {fold['left_out']}",
                        _x(fold["number"], option) if option != "none" else DASH,
                        str(sum(fold["test_nights"].values())),
                        _bias(fold["bias"]),
                    ]
                )
            for key, why in cv["skipped"].items():
                fold_rows.append([option, key.replace(":", " "), DASH, DASH, f"skipped: {why}"])
        parts += [
            _table(["option", "left out", "number", "Nights left out", "bias (″)"], fold_rows),
            "",
        ]
    return "\n".join(parts).rstrip("\n")


# --- 7. Held-out results ----------------------------------------------------------------


def _stat_rows(scores: Sequence[Mapping[str, Any]], *, labels: bool) -> list[list[str]]:
    rows = []
    for s in scores:
        n, h = s["nightly"], s["hourly"]
        label = (
            [_model(s["cn2_model"]), s["numbers"].get("option", DASH), s["data"]] if labels else []
        )
        rows.append(
            [
                *label,
                s["site"],
                s["quantity"],
                str(s["nights"]),
                str(s["hours"]),
                _bias(n["bias"]),
                _arc(n["rmse"]),
                _r(n["pearson"]),
                _r(n["spearman"]),
                _bias(h["bias"]),
                _arc(h["rmse"]),
                _r(h["pearson"]),
                _r(h["spearman"]),
                _arc(n["baseline_rmse"]),
            ]
        )
    return rows


_STAT_HEADER = [
    "site",
    "quantity",
    "Nights",
    "hours",
    "bias (″)",
    "RMSE (″)",
    "r",
    "ρ",
    "hourly bias (″)",
    "hourly RMSE (″)",
    "hourly r",
    "hourly ρ",
    "baseline RMSE (″)",
]


def held_out_section(held_out: Mapping[str, Any]) -> str:
    parts: list[str] = []
    for name, m in sorted(held_out["models"].items()):
        parts += [f"### {_model(name)}", "", gated_table(m["gate"]), "", _verdict(name, m["gate"])]
        parts += ["", _table(_STAT_HEADER, _stat_rows(m["scores"], labels=False)), ""]
    return "\n".join(parts).rstrip("\n")


# --- 8. Reported statistics -------------------------------------------------------------


def statistics_section(rows: Sequence[Mapping[str, Any]]) -> str:
    """``rows``: score dicts with ``cn2_model`` and ``data`` labels added."""
    head = ["Cₙ² model", "option", "data"]
    spread = []
    by = []
    for s in rows:
        label = [_model(s["cn2_model"]), s["numbers"].get("option", DASH), s["data"]]
        fm, fo = s["model"]["fraction_below"], s["measured"]["fraction_below"]
        spread.append(
            [
                *label,
                s["site"],
                s["quantity"],
                " / ".join(_arc(q) for q in s["model"]["quartiles"]),
                " / ".join(_arc(q) for q in s["measured"]["quartiles"]),
                _r(s["iqr_ratio"]),
                *(f"{_frac(fm[f'{t:.1f}'])} vs {_frac(fo[f'{t:.1f}'])}" for t in THRESHOLDS),
            ]
        )
        by.append(
            [
                *label,
                s["site"],
                s["quantity"],
                ", ".join(f"{k} {_bias(v)}" for k, v in s["bias_by_season"].items()) or DASH,
                ", ".join(f"{k} {_bias(v)}" for k, v in s["bias_by_year"].items()) or DASH,
            ]
        )
    return "\n".join(
        [
            "Errors and correlation (nightly medians, then hours):",
            "",
            _table([*head, *_STAT_HEADER], _stat_rows(rows, labels=True)),
            "",
            "Spread and candidate limits (model vs measured; limits are evidence only):",
            "",
            _table(
                [
                    *head,
                    "site",
                    "quantity",
                    "model Q1 / median / Q3 (″)",
                    "measured Q1 / median / Q3 (″)",
                    "IQR ratio",
                    *(f"below {t:.1f}″" for t in THRESHOLDS),
                ],
                spread,
            ),
            "",
            "Bias by season and by year (″):",
            "",
            _table([*head, "site", "quantity", "by season", "by year"], by),
        ]
    )


# --- all of them ------------------------------------------------------------------------


def report_tables(bundle: Mapping[str, Any]) -> str:
    """Sections 1, 3 and 5–8 from one bundle: ``held_out`` (the run's results),
    ``reported`` (labelled score rows), ``stage1``, ``stage2``, ``cross_validation``
    and ``recommendation`` (as the section functions take them)."""
    return (
        "\n\n".join(
            [
                "## 1. Summary",
                summary_section(bundle["held_out"]),
                "## 3. Matching and coverage",
                coverage_section(bundle["reported"]),
                "## 5. Stage 1: K",
                stage1_section(bundle["stage1"]),
                "## 6. Stage 2: the ground layer",
                stage2_section(
                    bundle["stage2"], bundle["cross_validation"], bundle["recommendation"]
                ),
                "## 7. Held-out results",
                held_out_section(bundle["held_out"]),
                "## 8. Reported statistics, not gated",
                statistics_section(bundle["reported"]),
            ]
        )
        + "\n"
    )
