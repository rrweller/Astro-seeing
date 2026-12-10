"""Stored tables, the freeze file, and the held-out run with its guards and rehearsal
(ticket #120; D58 items 4 and 9, D68 items 3 and 5, D107; spec #108 Implementation
Decisions 7 and 8).

The guards are tested in a throwaway git repository with a bare repository as its
remote (``tests/git_repo.py``, as the page-deploy tests use). The end-to-end test runs
matching → fit → cross-validation → freeze → rehearsal → held-out run on synthetic
samples with K and the ground-layer number planted.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pytest
from calibration_world import POSITIONS, evenings, matched_set, night_of
from git_repo import commit_files, git, new_repo

from astroseeing.calibration.crossval import cross_validate
from astroseeing.calibration.fit import FitSettings, fit_ground_layer, fit_k
from astroseeing.calibration.freeze import (
    FreezeError,
    frozen_model,
    load_freeze,
    write_freeze,
)
from astroseeing.calibration.heldout import (
    HeldOutRunRefused,
    RunInput,
    held_out_run,
    rehearse,
)
from astroseeing.calibration.matching import (
    MeasuredSamples,
    ModelSeries,
    build_matched_set,
)
from astroseeing.calibration.scoring import baseline_constants
from astroseeing.calibration.split import SPLIT_FILE, load_split
from astroseeing.calibration.store import (
    StoredTableExists,
    store_matched_set,
    write_once,
)
from astroseeing.physics.optics import seeing_arcsec

J1 = 1e-13
FAST = FitSettings(resamples=20)

# --- stored tables ----------------------------------------------------------------------


def test_a_second_write_is_refused_and_the_first_file_is_unchanged(tmp_path):
    path = tmp_path / "t.json"
    sha = write_once(path, {"a": 1}, provenance={"commit": "abc"})
    before = path.read_bytes()
    with pytest.raises(StoredTableExists):
        write_once(path, {"a": 2}, provenance={"commit": "def"})
    assert path.read_bytes() == before
    import hashlib

    assert hashlib.sha256(before).hexdigest() == sha
    assert json.loads(before) == {"provenance": {"commit": "abc"}, "table": {"a": 1}}
    assert [p.name for p in tmp_path.iterdir()] == ["t.json"]  # no temp file left


def test_a_matched_table_carries_its_provenance(tmp_path):
    split = load_split()
    ms = matched_set("paranal", [night_of(dt.date(2023, 5, 1), [J1] * 4, [J1] * 4)], "total_seeing")
    stored = store_matched_set(
        ms,
        tmp_path,
        split=split,
        store_ids=["era5-chile-2023"],
        raw_checksums={"dimm_paranal_2023-05.csv": "ab" * 32},
    )
    doc = json.loads(stored.path.read_text())
    p = doc["provenance"]
    assert p["split_sha256"] == split.sha256
    assert p["input_store_ids"] == ["era5-chile-2023"]
    assert p["raw_file_checksums"] == {"dimm_paranal_2023-05.csv": "ab" * 32}
    assert {"git", "config_hash", "software"} <= set(p)
    assert doc["table"]["site"]["name"] == "paranal"
    with pytest.raises(StoredTableExists):
        store_matched_set(ms, tmp_path, split=split, store_ids=[], raw_checksums={})


# --- the freeze file --------------------------------------------------------------------


def stage_results(rng_seed=1):
    from calibration_world import planted

    rng = np.random.default_rng(rng_seed)
    mass, _ = planted("paranal", rng, k=3.0, nights=evenings(2023, 10), quantity="mass_seeing_1km")
    total, _ = planted(
        "paranal",
        rng,
        k=3.0,
        x=0.2 * J1,
        unit=np.ones((10, 6)),
        nights=evenings(2023, 10),
        quantity="total_seeing",
    )
    split = load_split()
    s1 = fit_k([mass], split=split, settings=FAST)
    s2 = fit_ground_layer([total], option="constant", k=s1.number, split=split, settings=FAST)
    return s1, s2, split, [mass, total]


def test_the_freeze_file_holds_what_the_held_out_run_needs(tmp_path):
    s1, s2, split, sets = stage_results()
    model = frozen_model("osborn_sarazin", s1, s2, unstable="zero", estimator="product")
    path = tmp_path / "freeze.json"
    freeze = write_freeze(
        path,
        [model],
        split=split,
        fit_tables={"paranal_total_seeing_fit.json": "cd" * 32},
        baseline=baseline_constants(sets),
    )
    again = load_freeze(path)
    assert again == freeze
    m = again.models["osborn_sarazin"]
    assert (m.k, m.option, m.x) == (s1.number, "constant", s2.number)
    assert m.k_interval == s1.interval and m.x_interval == s2.interval
    assert m.unstable == "zero" and m.estimator == "product"
    assert dict(m.height_grid) == {"first": -500.0, "last": 9000.0, "step": 50.0}
    assert again.split == {"sha256": split.sha256, "plan": split.plan}
    assert again.fit_tables == {"paranal_total_seeing_fit.json": "cd" * 32}
    assert again.fit_commit == s1.provenance["git"]["commit"]
    assert set(again.baseline) == {"mass_seeing_1km", "total_seeing"}
    with pytest.raises(StoredTableExists):  # a freeze is written once
        write_freeze(path, [model], split=split, fit_tables={}, baseline={})


def test_a_freeze_refuses_a_stage_2_fitted_with_another_k(tmp_path):
    s1, s2, _, _ = stage_results()
    import dataclasses

    other = dataclasses.replace(s2, k=s1.number * 1.01)
    with pytest.raises(FreezeError, match="K"):
        frozen_model("osborn_sarazin", s1, other, unstable="zero", estimator="product")
    # 'none' has no stage-2 fit: x is 0
    m = frozen_model("osborn_sarazin", s1, None, unstable="zero", estimator="product")
    assert (m.option, m.x, m.x_interval) == ("none", 0.0, None)


# --- the throwaway repository -----------------------------------------------------------

FREEZE = "configs/calibration_freeze.json"
SPLIT_REL = "configs/calibration_split.yaml"


def no_tmt_split_text() -> str:
    return SPLIT_FILE.read_text().replace("\nin_force: full\n", "\nin_force: no_tmt\n")


def repo_with_remote(tmp_path: Path) -> Path:
    remote = tmp_path / "remote.git"
    remote.mkdir()
    git(remote, "init", "-q", "--bare", "-b", "main")
    repo = new_repo(tmp_path / "repo")
    git(repo, "remote", "add", "origin", str(remote))
    return repo


def publish(repo: Path) -> None:
    git(repo, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(repo, "fetch", "-q", "origin")


def freeze_into(repo: Path, split_text: str, *, k=3.0, x=0.2 * J1, option="constant") -> None:
    """Write a split file and a freeze for it into the repository (not committed)."""
    (repo / "configs").mkdir(parents=True, exist_ok=True)
    (repo / SPLIT_REL).write_text(split_text)
    split = load_split(repo / SPLIT_REL)
    from astroseeing.calibration.freeze import FrozenModel

    model = FrozenModel(
        cn2_model="osborn_sarazin",
        k=k,
        k_interval=(k, k),
        option=option,
        x=x,
        x_interval=(x, x),
        bound_binds=False,
        unstable="zero",
        estimator="product",
        fit_commit="0" * 40,
    )
    write_freeze(
        repo / FREEZE,
        [model],
        split=split,
        fit_tables={},
        baseline={"mass_seeing_1km": 1.0, "total_seeing": 1.0},
    )


class Loader:
    """A loader that remembers whether it was asked for anything."""

    def __init__(self, inputs=()):
        self.inputs = list(inputs)
        self.calls: list[str] = []

    def __call__(self, role: str):
        self.calls.append(role)
        return self.inputs


def ready_repo(tmp_path: Path) -> Path:
    """Freeze committed and pushed, tree clean: every guard but the rehearsal passes."""
    repo = repo_with_remote(tmp_path)
    freeze_into(repo, no_tmt_split_text())
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "freeze")
    publish(repo)
    return repo


def run(repo, tmp_path, loader, **kw):
    return held_out_run(
        repo=repo,
        freeze=FREEZE,
        results=tmp_path / "results",
        scratch=tmp_path / "scratch",
        load=loader,
        **kw,
    )


def test_no_freeze_file_in_the_commit_stops_the_run(tmp_path):
    repo = repo_with_remote(tmp_path)
    commit_files(repo, {SPLIT_REL: no_tmt_split_text()})
    publish(repo)
    loader = Loader()
    with pytest.raises(HeldOutRunRefused, match="freeze file"):
        run(repo, tmp_path, loader)
    # written but not committed: still no freeze in the commit
    freeze_into(repo, no_tmt_split_text())
    with pytest.raises(HeldOutRunRefused, match="freeze file"):
        run(repo, tmp_path, loader)
    assert loader.calls == []


def test_a_dirty_tree_stops_the_run(tmp_path):
    repo = ready_repo(tmp_path)
    (repo / "notes.txt").write_text("an untracked file")
    loader = Loader()
    with pytest.raises(HeldOutRunRefused, match="working tree"):
        run(repo, tmp_path, loader)
    (repo / "notes.txt").unlink()
    (repo / SPLIT_REL).write_text(no_tmt_split_text() + "# edited\n")
    with pytest.raises(HeldOutRunRefused, match="working tree"):
        run(repo, tmp_path, loader)
    assert loader.calls == []


def test_an_unpushed_commit_stops_the_run(tmp_path):
    repo = ready_repo(tmp_path)
    commit_files(repo, {"README": "one more commit"})
    loader = Loader()
    with pytest.raises(HeldOutRunRefused, match="remote"):
        run(repo, tmp_path, loader)
    assert loader.calls == []


def test_no_rehearsal_marker_stops_the_run(tmp_path):
    repo = ready_repo(tmp_path)
    loader = Loader()
    with pytest.raises(HeldOutRunRefused, match="rehearsal"):
        run(repo, tmp_path, loader)
    assert loader.calls == []


def test_an_existing_results_file_stops_the_run(tmp_path):
    repo = ready_repo(tmp_path)
    rehearse(repo=repo, freeze=FREEZE, scratch=tmp_path / "scratch", load=Loader())
    freeze_id = load_freeze(repo / FREEZE).sha256
    (tmp_path / "results" / freeze_id).mkdir(parents=True)
    loader = Loader()
    with pytest.raises(HeldOutRunRefused, match="results"):
        run(repo, tmp_path, loader)
    assert loader.calls == []


def test_a_split_file_that_is_not_the_frozen_one_stops_the_run(tmp_path):
    repo = ready_repo(tmp_path)
    rehearse(repo=repo, freeze=FREEZE, scratch=tmp_path / "scratch", load=Loader())
    commit_files(repo, {SPLIT_REL: no_tmt_split_text() + "# a comment is a new hash\n"})
    publish(repo)
    loader = Loader()
    with pytest.raises(HeldOutRunRefused, match="split"):
        run(repo, tmp_path, loader)
    assert loader.calls == []


def test_a_rehearsal_writes_nothing_into_the_real_results(tmp_path):
    repo = ready_repo(tmp_path)
    results = tmp_path / "results"
    results.mkdir()
    loader = Loader()
    record = rehearse(repo=repo, freeze=FREEZE, scratch=tmp_path / "scratch", load=loader)
    assert loader.calls == ["fit"]
    assert list(results.iterdir()) == []
    assert (tmp_path / "scratch") in record.path.parents
    with pytest.raises(HeldOutRunRefused, match="scratch"):
        rehearse(repo=repo, freeze=FREEZE, scratch=results, load=loader, results=results)


# --- end to end ---------------------------------------------------------------------------

K, G = 4.4, 0.25 * J1  # planted: K on Cₙ², G the constant ground-layer term (m^(1/3))
HOURS = 6


def hours_of_night(evening: dt.date) -> list[np.datetime64]:
    nxt = evening + dt.timedelta(days=1)
    return [np.datetime64(f"{nxt.isoformat()}T{3 + i:02d}:00:00", "s") for i in range(HOURS)]


def synthetic(site: str, quantity: str, nights: list[dt.date], rng) -> RunInput:
    """Model J (b) at each hour and 12 measured samples per hour of K·b (+ G for total)."""
    times, b, s_times, s_values = [], [], [], []
    for d in nights:
        for t in hours_of_night(d):
            j = J1 * rng.lognormal(0.0, 0.5)
            times.append(t)
            b.append(j)
            truth = K * j + (G if quantity == "total_seeing" else 0.0)
            for i in range(12):
                s_times.append(t + np.timedelta64(-25 * 60 + 240 * i, "s"))
                s_values.append(float(seeing_arcsec(truth)))
    return RunInput(
        cn2_model="osborn_sarazin",
        quantity=quantity,
        site=POSITIONS[site],
        nights=tuple(nights),
        samples=MeasuredSamples(site, quantity, "synthetic", np.array(s_times), np.array(s_values)),
        model=ModelSeries(site, np.array(times), np.array(b)),
        store_ids=(f"synthetic-{site}",),
        raw_checksums={f"{site}-{quantity}.csv": "ef" * 32},
    )


def winter(year: int) -> list[dt.date]:
    return evenings(year, 5, month=6, step=5)


def test_end_to_end_planted_numbers_and_a_zero_held_out_bias(tmp_path, sun_table_2021_2025):
    rng = np.random.default_rng(11)
    repo = repo_with_remote(tmp_path)
    (repo / "configs").mkdir()
    (repo / SPLIT_REL).write_text(no_tmt_split_text())
    split = load_split(repo / SPLIT_REL)
    years = range(2021, 2026)
    inputs = [
        synthetic("paranal", "mass_seeing_1km", [d for y in years for d in winter(y)], rng),
        synthetic("paranal", "total_seeing", [d for y in years for d in winter(y)], rng),
        synthetic("la_silla", "total_seeing", [d for y in years for d in winter(y)], rng),
    ]

    def matched(inp: RunInput, role: str):
        return build_matched_set(
            inp.samples,
            inp.model,
            site=inp.site,
            nights=inp.nights,
            roles=split.role,
            role=role,
            sun=sun_table_2021_2025,
        )

    # stage 1 and stage 2 on the fit set (Paranal 2021, 2023, 2025 under the fallback)
    mass_fit, total_fit = matched(inputs[0], "fit"), matched(inputs[1], "fit")
    assert len(mass_fit.scored_nights) == 15
    s1 = fit_k([mass_fit], split=split, settings=FAST)
    assert s1.number == pytest.approx(K, rel=1e-6)
    cv = cross_validate([total_fit], split=split, option="constant", k=s1.number)
    assert [f.left_out for f in cv.folds] == ["2021", "2023", "2025"]
    assert cv.mean_abs_bias < 1e-9
    s2 = fit_ground_layer([total_fit], option="constant", k=s1.number, split=split, settings=FAST)
    assert s2.number == pytest.approx(G, rel=1e-6)

    # the freeze, committed and pushed
    tables = tmp_path / "tables"
    stored = [
        store_matched_set(ms, tables, split=split, store_ids=inp.store_ids, raw_checksums={})
        for ms, inp in ((mass_fit, inputs[0]), (total_fit, inputs[1]))
    ]
    write_freeze(
        repo / FREEZE,
        [frozen_model("osborn_sarazin", s1, s2, unstable="zero", estimator="product")],
        split=split,
        fit_tables={s.path.name: s.sha256 for s in stored},
        baseline=baseline_constants([mass_fit, total_fit]),
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "freeze")
    publish(repo)

    loader = Loader(inputs)
    kw = dict(repo=repo, freeze=FREEZE, load=loader, sun=sun_table_2021_2025, resamples=50)
    rehearsal = rehearse(scratch=tmp_path / "scratch", **kw)
    assert rehearsal.results["role"] == "fit"
    done = held_out_run(results=tmp_path / "results", scratch=tmp_path / "scratch", **kw)
    assert loader.calls == ["fit", "held_out"]

    r = done.results
    assert r["role"] == "held_out"
    assert r["provenance"]["commit"] == git(repo, "rev-parse", "HEAD")
    assert r["provenance"]["freeze_sha256"] == load_freeze(repo / FREEZE).sha256
    assert r["provenance"]["settings"]["resamples"] == 50
    assert len(r["provenance"]["settings_hash"]) == 64
    assert r["provenance"]["inputs"][0]["store_ids"] == ["synthetic-paranal"]
    gate = r["models"]["osborn_sarazin"]["gate"]
    assert gate["plan"] == "no_tmt" and gate["provisional"] is True and gate["passed"] is True
    assert [(c["site"], c["kind"]) for c in gate["checks"]] == [
        ("paranal", "mass"),
        ("paranal", "total"),
        ("la_silla", "total"),
    ]
    for c in gate["checks"]:
        assert abs(c["bias"]) < 1e-9
        assert c["nights"] == (10 if c["site"] == "paranal" else 25)
    scores = r["models"]["osborn_sarazin"]["scores"]
    assert {(s["site"], s["quantity"]) for s in scores} == {
        ("paranal", "mass_seeing_1km"),
        ("paranal", "total_seeing"),
        ("la_silla", "total_seeing"),
    }
    for s in scores:
        assert abs(s["nightly"]["bias"]) < 1e-9 and abs(s["hourly"]["bias"]) < 1e-9
    # written once, with its matched tables
    assert done.path == tmp_path / "results" / load_freeze(repo / FREEZE).sha256
    assert sorted(p.name for p in done.path.iterdir()) == [
        "osborn_sarazin_la_silla_total_seeing_held_out.json",
        "osborn_sarazin_paranal_mass_seeing_1km_held_out.json",
        "osborn_sarazin_paranal_total_seeing_held_out.json",
        "results.json",
    ]
    with pytest.raises(HeldOutRunRefused, match="results"):
        held_out_run(results=tmp_path / "results", scratch=tmp_path / "scratch", **kw)
