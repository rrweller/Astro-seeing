"""The freeze file (ticket #120; D58 items 4 and 9, D68 item 3, D107; spec #108
Implementation Decision 7).

One committed JSON file per freeze, written from the fit results: per Cₙ² model, K
(with its interval), the ground-layer option and its number (with its interval and
whether the bound binds), the unstable-layer rule, the estimator and the height grid;
then the split file's SHA-256 and plan, the SHA-256 of each fit-set matched table, the
commit the fits ran at, and each quantity's constant baseline (the held-out run's
"error of always guessing the fit-set median", computed from fit Nights only).

The file is written once (``store.write_bytes_once``): a refit after a freeze is an
[ASK] with a new D-number and a new file (D58 item 4). Its SHA-256 names the freeze:
the held-out run's results and the rehearsal marker are filed under it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

from astroseeing.calibration.fit import OPTIONS, FitResult
from astroseeing.calibration.site_series import CN2_MODELS, ESTIMATORS, UNSTABLE_RULES
from astroseeing.calibration.split import Split
from astroseeing.calibration.store import dumps, write_bytes_once
from astroseeing.physics.heighttable import height_grid_settings

log = logging.getLogger(__name__)

SCHEMA = "astroseeing.calibration.freeze/1"
#: Where the freeze ticket commits it.
FREEZE_FILE = "configs/calibration_freeze.json"


class FreezeError(ValueError):
    """The freeze can't be written or read as it stands."""


def _interval(v: Any) -> tuple[float, float] | None:
    return None if v is None else (float(v[0]), float(v[1]))


@dataclass(frozen=True)
class FrozenModel:
    """One Cₙ² model's frozen numbers and the settings they hold for."""

    cn2_model: str
    k: float
    k_interval: tuple[float, float] | None
    option: str
    x: float
    x_interval: tuple[float, float] | None
    bound_binds: bool
    unstable: str
    estimator: str
    height_grid: Mapping[str, float] = field(
        default_factory=lambda: MappingProxyType(height_grid_settings())
    )
    fit_commit: str | None = None

    def __post_init__(self) -> None:
        if self.cn2_model not in CN2_MODELS:
            raise FreezeError(f"unknown Cₙ² model {self.cn2_model!r}")
        if self.option not in OPTIONS:
            raise FreezeError(f"unknown ground-layer option {self.option!r}")
        if self.unstable not in UNSTABLE_RULES or self.estimator not in ESTIMATORS:
            raise FreezeError(f"unknown unstable rule or estimator: {self}")
        for name in ("k", "x"):
            v = getattr(self, name)
            if not (isinstance(v, int | float) and math.isfinite(v) and v >= 0):
                raise FreezeError(f"{self.cn2_model}: {name} must be finite and >= 0, got {v!r}")
        if self.option == "none" and self.x != 0:
            raise FreezeError(f"{self.cn2_model}: the 'none' option has no number")
        object.__setattr__(self, "k", float(self.k))
        object.__setattr__(self, "x", float(self.x))
        object.__setattr__(self, "k_interval", _interval(self.k_interval))
        object.__setattr__(self, "x_interval", _interval(self.x_interval))
        object.__setattr__(self, "height_grid", MappingProxyType(dict(self.height_grid)))

    def as_dict(self) -> dict[str, Any]:
        return {
            "k": self.k,
            "k_interval": None if self.k_interval is None else list(self.k_interval),
            "k_over_6": self.k / 6.0 if self.cn2_model == "osborn_sarazin" else None,
            "option": self.option,
            "x": self.x,
            "x_interval": None if self.x_interval is None else list(self.x_interval),
            "bound_binds": self.bound_binds,
            "unstable": self.unstable,
            "estimator": self.estimator,
            "height_grid": dict(self.height_grid),
            "fit_commit": self.fit_commit,
        }


def _commit(fit: FitResult) -> str | None:
    git = fit.provenance.get("git") or {}
    if git.get("dirty"):
        log.warning("the %s fit ran on a dirty tree at %s", fit.quantity, git.get("commit"))
    return git.get("commit")


def frozen_model(
    cn2_model: str,
    stage1: FitResult,
    stage2: FitResult | None,
    *,
    unstable: str,
    estimator: str,
) -> FrozenModel:
    """A Cₙ² model's frozen numbers from its fits: stage 1's K, and stage 2's option
    and x (None: the ``none`` option, x = 0). Stage 2 must have been fitted with that
    K, under the same split, at the same commit."""
    if stage1.stage != 1:
        raise FreezeError("stage1 is not a stage-1 fit")
    commit = _commit(stage1)
    if stage2 is None:
        return FrozenModel(
            cn2_model=cn2_model,
            k=stage1.number,
            k_interval=stage1.interval,
            option="none",
            x=0.0,
            x_interval=None,
            bound_binds=False,
            unstable=unstable,
            estimator=estimator,
            fit_commit=commit,
        )
    if stage2.stage != 2:
        raise FreezeError("stage2 is not a stage-2 fit")
    if stage2.k != stage1.number:
        raise FreezeError(
            f"stage 2 was fitted with K = {stage2.k}, not stage 1's K = {stage1.number}"
        )
    if stage2.split["sha256"] != stage1.split["sha256"]:
        raise FreezeError("the two stages were fitted under different split files")
    if _commit(stage2) != commit:
        raise FreezeError(f"the stages ran at different commits ({commit}, {_commit(stage2)})")
    return FrozenModel(
        cn2_model=cn2_model,
        k=stage1.number,
        k_interval=stage1.interval,
        option=str(stage2.option),
        x=stage2.number,
        x_interval=stage2.interval,
        bound_binds=stage2.bound_binds,
        unstable=unstable,
        estimator=estimator,
        fit_commit=commit,
    )


@dataclass(frozen=True)
class Freeze:
    """A freeze file as read: its models, split, fit tables, fit commit, baselines,
    and the file's own SHA-256 (the freeze's name)."""

    models: Mapping[str, FrozenModel]
    split: Mapping[str, str]
    fit_tables: Mapping[str, str]
    fit_commit: str | None
    baseline: Mapping[str, float]
    sha256: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "models": {name: m.as_dict() for name, m in sorted(self.models.items())},
            "split": dict(self.split),
            "fit_tables": dict(sorted(self.fit_tables.items())),
            "fit_commit": self.fit_commit,
            "baseline": dict(sorted(self.baseline.items())),
        }


def write_freeze(
    path: Path,
    models: Sequence[FrozenModel],
    *,
    split: Split,
    fit_tables: Mapping[str, str],
    baseline: Mapping[str, float],
) -> Freeze:
    """Write the freeze file once and return it as read back."""
    names = [m.cn2_model for m in models]
    if not names or len(set(names)) != len(names):
        raise FreezeError(f"one frozen model per Cₙ² model, at least one: {names}")
    commits = {m.fit_commit for m in models}
    if len(commits) != 1:
        raise FreezeError(
            f"the models were fitted at different commits: {sorted(map(str, commits))}"
        )
    doc = {
        "schema": SCHEMA,
        "models": {m.cn2_model: m.as_dict() for m in sorted(models, key=lambda m: m.cn2_model)},
        "split": {"sha256": split.sha256, "plan": split.plan},
        "fit_tables": dict(sorted(fit_tables.items())),
        "fit_commit": commits.pop(),
        "baseline": {q: float(v) for q, v in sorted(baseline.items())},
    }
    write_bytes_once(Path(path), dumps(doc))
    return load_freeze(path)


def parse_freeze(data: bytes) -> Freeze:
    """A freeze from the file's bytes (as the held-out run reads it from the commit)."""
    try:
        doc = json.loads(data)
    except ValueError as e:
        raise FreezeError(f"the freeze file is not JSON: {e}") from e
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise FreezeError(f"the freeze file's schema is not {SCHEMA!r}")
    models = {}
    for name, m in doc["models"].items():
        m = dict(m)
        m.pop("k_over_6", None)
        models[name] = FrozenModel(cn2_model=name, **m)
    return Freeze(
        models=MappingProxyType(models),
        split=MappingProxyType(dict(doc["split"])),
        fit_tables=MappingProxyType(dict(doc["fit_tables"])),
        fit_commit=doc["fit_commit"],
        baseline=MappingProxyType({q: float(v) for q, v in doc["baseline"].items()}),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def load_freeze(path: Path | str) -> Freeze:
    return parse_freeze(Path(path).read_bytes())
