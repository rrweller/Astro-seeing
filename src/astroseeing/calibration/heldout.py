"""The held-out run, its guards and its rehearsal (ticket #120; D58 items 4 and 9, D68
items 3 and 5, D107; spec #108 Implementation Decisions 7 and 8).

**One call.** :func:`held_out_run` scores the held-out set once with the frozen
numbers. Before it reads anything it checks, in this order, and refuses with
:class:`HeldOutRunRefused` naming what failed:

1. the freeze file is in the current commit (read from the commit's objects, not the
   working tree);
2. the working tree is clean (``git status --porcelain``, untracked files included);
3. the current commit is on the remote (a remote-tracking branch of ``remote``
   contains it; fetch first);
4. the split file in the commit is the one the freeze was fitted under (same SHA-256);
5. no results exist for this freeze (``results/<freeze sha256>/``);
6. a rehearsal of this freeze has finished (its marker in ``scratch/<freeze
   sha256>/``).

Only then does it call ``load("held_out")`` for its inputs, build the held-out matched
sets itself (``matching.build_matched_set`` with the split's role lookup), apply the
frozen numbers (``scoring.calibrate``), score them (``scoring.score_set``, with the
freeze's baselines) and judge the gated checks (``scoring.gate``, under the split's
plan). Everything is first written into a temp folder beside the final one, then the
folder is renamed into place in one step: a crash leaves no results, and is not a run
(D68 item 5). The results record the commit, the freeze's and the split's SHA-256,
the inputs' store ids and raw-file checksums, and each matched table's SHA-256.

**The rehearsal.** :func:`rehearse` is the same code path with the role set to
``fit``, writing under ``scratch/<freeze sha256>/`` and never into the results; it
runs guards 1–4. When it finishes it writes the marker guard 6 needs.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from astroseeing.calibration.fit import DEFAULT_SEED
from astroseeing.calibration.freeze import FREEZE_FILE, Freeze, parse_freeze
from astroseeing.calibration.matching import (
    MeasuredSamples,
    ModelSeries,
    SitePosition,
    build_matched_set,
)
from astroseeing.calibration.scoring import (
    RESAMPLES,
    calibrate,
    gate,
    quantity_kind,
    score_set,
)
from astroseeing.calibration.split import Split, load_split
from astroseeing.calibration.store import dumps, store_matched_set, write_bytes_once
from astroseeing.provenance import config_hash, software_versions
from astroseeing.solar.sun import SunTable

log = logging.getLogger(__name__)

SPLIT_REL = "configs/calibration_split.yaml"
RESULTS_FILE = "results.json"
REHEARSAL_MARKER = "rehearsal.json"


class HeldOutRunRefused(RuntimeError):
    """A guard stopped the run before any held-out Night was read."""


@dataclass(frozen=True)
class RunInput:
    """What the run needs for one Cₙ² model, quantity and site: the measured samples,
    the model's b series for that quantity (J above observer + the split height for
    MASS seeing; for total seeing, J above the observer, or the relocation base when
    the frozen option is ``relocation``), the option's unit series g (``relocation``,
    ``w71``), the Nights, and the inputs' store ids and raw-file checksums."""

    cn2_model: str
    quantity: str
    site: SitePosition
    nights: Sequence[dt.date]
    samples: MeasuredSamples
    model: ModelSeries
    unit: ModelSeries | None = None
    store_ids: Sequence[str] = ()
    raw_checksums: Mapping[str, str] = field(default_factory=dict)


#: Given the role (``fit`` for the rehearsal, ``held_out`` for the run), the inputs.
Loader = Callable[[str], Sequence[RunInput]]


@dataclass(frozen=True)
class RunRecord:
    path: Path  # the folder holding results.json and the matched tables
    results: Mapping[str, Any]


# --- the guards -------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, timeout=60)


def _commit_file(repo: Path, rel: str) -> bytes | None:
    r = _git(repo, "cat-file", "blob", f"HEAD:{rel}")
    return r.stdout if r.returncode == 0 else None


@dataclass(frozen=True)
class _Checked:
    commit: str
    freeze: Freeze
    split: Split


def _guards(repo: Path, freeze_rel: str, split_rel: str, remote: str) -> _Checked:
    head = _git(repo, "rev-parse", "--verify", "HEAD^{commit}")
    if head.returncode != 0:
        raise HeldOutRunRefused(f"{repo} has no commit: no freeze file in the current commit")
    commit = head.stdout.decode().strip()
    data = _commit_file(repo, freeze_rel)
    if data is None:
        raise HeldOutRunRefused(f"no freeze file {freeze_rel} in the current commit {commit}")
    status = _git(repo, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0 or status.stdout.strip():
        raise HeldOutRunRefused(
            f"the working tree of {repo} is not clean: commit or remove these first:\n"
            + status.stdout.decode()
        )
    on = _git(
        repo, "for-each-ref", "--contains", commit, "--format=%(refname)", f"refs/remotes/{remote}"
    )
    if on.returncode != 0 or not on.stdout.strip():
        raise HeldOutRunRefused(
            f"commit {commit} is not on the remote {remote!r} (push it, then fetch)"
        )
    freeze = parse_freeze(data)
    split_bytes = _commit_file(repo, split_rel)
    if split_bytes is None:
        raise HeldOutRunRefused(f"no split file {split_rel} in the current commit")
    split = load_split(repo / split_rel)  # the tree is clean: these are the commit's bytes
    if split.sha256 != freeze.split["sha256"]:
        raise HeldOutRunRefused(
            f"the split file {split_rel} ({split.sha256[:12]}) is not the one the freeze "
            f"was fitted under ({freeze.split['sha256'][:12]})"
        )
    return _Checked(commit=commit, freeze=freeze, split=split)


def _apart(scratch: Path, results: Path) -> None:
    a, b = Path(scratch).resolve(), Path(results).resolve()
    if a == b or a in b.parents or b in a.parents:
        raise HeldOutRunRefused(
            f"the scratch folder {scratch} and the results folder {results} must be apart"
        )


# --- the calls --------------------------------------------------------------------------


def held_out_run(
    *,
    repo: Path,
    results: Path,
    scratch: Path,
    load: Loader,
    freeze: str = FREEZE_FILE,
    split_file: str = SPLIT_REL,
    remote: str = "origin",
    sun: SunTable | None = None,
    resamples: int = RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> RunRecord:
    """Score the held-out set once with the frozen numbers, behind every guard."""
    repo, results, scratch = Path(repo), Path(results), Path(scratch)
    _apart(scratch, results)
    checked = _guards(repo, freeze, split_file, remote)
    final = results / checked.freeze.sha256
    if final.exists():
        raise HeldOutRunRefused(
            f"results for this freeze exist already ({final}): the held-out set is scored once"
        )
    marker = scratch / checked.freeze.sha256 / REHEARSAL_MARKER
    if not _finished(marker, checked.freeze.sha256):
        raise HeldOutRunRefused(f"no finished rehearsal of this freeze ({marker} is missing)")
    log.info("held-out run: every guard passed at %s; reading the held-out inputs", checked.commit)
    return _run(checked, "held_out", final, load, freeze, sun, resamples, seed)


def rehearse(
    *,
    repo: Path,
    scratch: Path,
    load: Loader,
    freeze: str = FREEZE_FILE,
    split_file: str = SPLIT_REL,
    remote: str = "origin",
    results: Path | None = None,
    sun: SunTable | None = None,
    resamples: int = RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> RunRecord:
    """The held-out run's code path on the fit set, writing only under ``scratch``;
    ``results`` (the real results folder, if given) is checked to be apart from it."""
    repo, scratch = Path(repo), Path(scratch)
    if results is not None:
        _apart(scratch, Path(results))
    checked = _guards(repo, freeze, split_file, remote)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S%fZ")
    folder = scratch / checked.freeze.sha256
    record = _run(checked, "fit", folder / f"rehearsal-{stamp}", load, freeze, sun, resamples, seed)
    marker = {
        "status": "finished",
        "freeze_sha256": checked.freeze.sha256,
        "commit": checked.commit,
        "path": str(record.path),
        "finished_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    tmp = folder / f".{REHEARSAL_MARKER}.tmp-{os.getpid()}"
    tmp.write_bytes(dumps(marker))
    os.replace(tmp, folder / REHEARSAL_MARKER)  # a later rehearsal may replace it
    log.info("rehearsal finished: %s", record.path)
    return record


def _finished(marker: Path, freeze_sha256: str) -> bool:
    try:
        doc = json.loads(marker.read_text())
    except (OSError, ValueError):
        return False
    return doc.get("status") == "finished" and doc.get("freeze_sha256") == freeze_sha256


def _run(
    checked: _Checked,
    role: str,
    final: Path,
    load: Loader,
    freeze_rel: str,
    sun: SunTable | None,
    resamples: int,
    seed: int,
) -> RunRecord:
    freeze, split = checked.freeze, checked.split
    settings = {"role": role, "resamples": resamples, "seed": seed, "plan": split.plan}
    inputs = list(load(role))
    seen: set[tuple[str, str, str]] = set()
    for inp in inputs:
        key = (inp.cn2_model, inp.site.name, inp.quantity)
        if key in seen:
            raise ValueError(f"{key} is given twice")
        seen.add(key)
        if inp.cn2_model not in freeze.models:
            raise ValueError(f"{inp.cn2_model} has no frozen numbers in this freeze")
        quantity_kind(inp.quantity)
    final.parent.mkdir(parents=True, exist_ok=True)
    work = final.parent / f".{final.name}.partial-{os.getpid()}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()
    try:
        models: dict[str, Any] = {}
        tables: dict[str, str] = {}
        for name, frozen in sorted(freeze.models.items()):
            calibrated, scores = [], []
            for inp in (i for i in inputs if i.cn2_model == name):
                ms = build_matched_set(
                    inp.samples,
                    inp.model,
                    site=inp.site,
                    nights=list(inp.nights),
                    roles=split.role,
                    role=role,
                    sun=sun,
                )
                stored = store_matched_set(
                    ms,
                    work,
                    split=split,
                    store_ids=inp.store_ids,
                    raw_checksums=inp.raw_checksums,
                    label=name,
                    extra={"freeze_sha256": freeze.sha256},
                )
                tables[stored.path.name] = stored.sha256
                if quantity_kind(inp.quantity) == "mass":
                    cs = calibrate(ms, k=frozen.k)
                else:
                    cs = calibrate(ms, k=frozen.k, option=frozen.option, x=frozen.x, unit=inp.unit)
                calibrated.append(cs)
                scores.append(score_set(cs, baseline=freeze.baseline.get(inp.quantity)))
            judged = gate(
                calibrated, plan=split.plan, sources=split.sources, resamples=resamples, seed=seed
            )
            models[name] = {
                "numbers": frozen.as_dict(),
                "scores": scores,
                "gate": judged.as_dict(),
            }
            log.info(
                "%s run, %s: gate %s%s",
                role,
                name,
                "passed" if judged.passed else "failed",
                " (provisional)" if judged.provisional else "",
            )
        results = {
            "role": role,
            "freeze": freeze.as_dict(),
            "models": models,
            "provenance": {
                "commit": checked.commit,
                "freeze_file": freeze_rel,
                "freeze_sha256": freeze.sha256,
                "split": split.as_dict(),
                "matched_tables": tables,
                "inputs": [
                    {
                        "cn2_model": i.cn2_model,
                        "site": i.site.name,
                        "quantity": i.quantity,
                        "store_ids": list(i.store_ids),
                        "raw_file_checksums": dict(sorted(i.raw_checksums.items())),
                    }
                    for i in inputs
                ],
                "settings": settings,
                "settings_hash": config_hash(settings),
                "software": software_versions(),
                "created_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            },
        }
        write_bytes_once(work / RESULTS_FILE, dumps(results))
        if final.exists():
            raise HeldOutRunRefused(f"results for this freeze appeared meanwhile: {final}")
        os.rename(work, final)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    log.info("%s results written once to %s", role, final)
    return RunRecord(path=final, results=results)


__all__ = [
    "HeldOutRunRefused",
    "Loader",
    "RunInput",
    "RunRecord",
    "held_out_run",
    "rehearse",
]
