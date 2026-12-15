"""Haslebacher et al. 2022 (a): their code vs ours, month by month (ticket #109, D97).

Every test goes through ``astroseeing.repro.haslebacher.site_results`` on synthetic
Zarr stores written by the real ingest writer (``tests/repro_stores.py``). Tests that
call their code itself skip when ``external/haslebacher`` is absent (cloud CI).
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from astroseeing.constants import ARCSEC_PER_RAD
from astroseeing.repro import HourGrid, check_golden, load_golden, meets_target
from astroseeing.repro.haslebacher import (
    CERRO_TOLOLO,
    LA_SILLA,
    MAUNA_KEA,
    PARANAL,
    SAN_PEDRO_MARTIR,
    SITES,
    THEIR_LEVELS_HPA,
    VARIANT_GRID,
    SiteSetup,
    default_their_code_dir,
    paper_results,
    site_results,
)
from astroseeing.synthetic import std_atmosphere_height

from repro_stores import axis, hourly, write_pl_store, write_static_store

LAT = axis(-24.0, 5, -0.25)  # -24.00 … -25.00, north → south
LON = axis(-71.0, 5, 0.25)  # -71.00 … -70.00

HAVE_THEIR_CODE = (default_their_code_dir() / "climxa.py").exists()
needs_their_code = pytest.mark.skipif(
    not HAVE_THEIR_CODE, reason="their code (external/haslebacher) is not here"
)


def _setup(first="2023-01", last="2023-02", start_level=900.0) -> SiteSetup:
    return SiteSetup(
        site="testsite",
        lat=-24.63,
        lon=-70.40,
        region="testbox",
        static_region="testbox",
        start_level_hpa=start_level,
        first_month=first,
        last_month=last,
        hours=HourGrid(),
    )


def _write_box(root: Path, *, times, orography_m=0.0, fields=None) -> None:
    """Two-month box: stores split at the month boundary, like the downloads."""
    times = np.asarray(times, "datetime64[s]")
    pl = root / "era5" / "pl" / "testbox"
    cut = np.datetime64("2023-02-01T00:00", "s")
    for name, sel in (("2023-01.zarr", times < cut), ("2023-02.zarr", times >= cut)):
        if sel.any():
            write_pl_store(pl / name, times=times[sel], lat=LAT, lon=LON, fields=fields)
    write_static_store(
        root / "era5" / "static" / "testbox" / "2023-01-01.zarr",
        lat=LAT,
        lon=LON,
        orography_m=orography_m,
    )


def _fake_theirs(value_per_hour):
    """Stand-in for their code: hourly seeing from a function of the hour index."""

    def theirs(cols, levels_desc):
        return np.asarray(value_per_hour(np.arange(cols.times.size)), dtype=np.float64)

    theirs.settings = {"function": "fake"}
    return theirs


# --- with their code -------------------------------------------------------------------


@needs_their_code
def test_their_code_and_ours_agree_month_by_month_to_the_arcsec_constant(tmp_path):
    # January and February 2023, every hour: 744 and 672 hours.
    _write_box(tmp_path, times=hourly("2023-01-01T00:00", 744 + 672))

    results = site_results(_setup(), data_root=tmp_path)

    gating = [r for r in results if r.status == "gating"]
    assert [r.variant for r in gating] == ["code_vs_code/2023-01", "code_vs_code/2023-02"]
    assert [r.statistics["hours"] for r in gating] == [744, 672]
    for r in gating:
        assert meets_target(r) is True
        # Their rad→arcsec constant is 206265, ours the exact 206264.806...; every
        # other step is the same arithmetic, so the hourly ratio is that constant.
        assert r.statistics["max_rel_diff_hourly"] == pytest.approx(
            206265.0 / ARCSEC_PER_RAD - 1.0, abs=1e-12
        )
        assert r.settings["their_code"]["commit"] == "1da37124f6dd41b9e4d1b24f4b289c02b4aaa760"
        assert r.settings["levels_hpa"][0] == 900.0 and r.settings["levels_hpa"][-1] == 50.0
        assert 70.0 not in r.settings["levels_hpa"]
        assert r.settings["site"] == {"lat": -24.63, "lon": -70.40}


@needs_their_code
def test_a_night_window_store_is_read_and_agrees_at_the_800_hpa_start(tmp_path):
    # The TMT boxes store a 13-hour Night window a day (Mauna Kea 4–16 UTC, D58), and Mauna
    # Kea starts at 800 hPa: January 2023 is 31 × 13 = 403 hours on 20 levels.
    night = np.concatenate([hourly(f"2023-01-{d:02d}T04:00", 13) for d in range(1, 32)])
    _write_box(tmp_path, times=night)
    setup = dataclasses.replace(
        _setup(last="2023-01", start_level=800.0), hours=HourGrid(utc_hours=tuple(range(4, 17)))
    )

    results = site_results(setup, data_root=tmp_path)

    (gating,) = [r for r in results if r.status == "gating"]
    assert gating.statistics["hours"] == 403
    assert gating.settings["levels_hpa"][0] == 800.0 and len(gating.settings["levels_hpa"]) == 20
    assert meets_target(gating) is True
    assert gating.statistics["max_rel_diff_hourly"] == pytest.approx(
        206265.0 / ARCSEC_PER_RAD - 1.0, abs=1e-12
    )
    assert gating.settings["statistic"] == (
        "mean seeing over the stored UTC hours 04–16 of every day of the month"
    )


# --- the underground mask (CI: a stand-in for their code) -------------------------------

STD_Z_900 = float(std_atmosphere_height(np.array(900.0)))  # 988.5 m


def _z_dips_first_100_hours(t, p, la, lo):
    """Standard-atmosphere heights, 50 m lower in the first 100 hours of January 2023
    and 50 m higher afterwards."""
    t0 = np.datetime64("2023-01-01T00:00", "s").astype(np.int64)
    offset = np.where(t < t0 + 100 * 3600, -50.0, 50.0)
    return std_atmosphere_height(np.broadcast_to(p, np.broadcast_shapes(t.shape, p.shape))) + (
        offset + 0.0 * la + 0.0 * lo
    )


def test_hours_with_the_start_level_underground_are_counted_and_masked(tmp_path):
    # Orography 1000 m: 900 hPa sits at 938.5 m (underground) in the first 100 hours
    # and at 1038.5 m afterwards; 875 hPa (~1220 m) is always above ground.
    assert 950.0 < STD_Z_900 < 1000.0
    _write_box(
        tmp_path,
        times=hourly("2023-01-01T00:00", 744 + 672),
        orography_m=1000.0,
        fields={"z": _z_dips_first_100_hours},
    )

    results = site_results(
        _setup(), data_root=tmp_path, their_code=_fake_theirs(lambda i: 0.2 + 0.0 * i)
    )

    by = {r.variant: r for r in results}
    assert by["code_vs_code/2023-01"].statistics["hours_start_level_underground"] == 100
    assert by["code_vs_code/2023-02"].statistics["hours_start_level_underground"] == 0
    assert by["code_vs_code/2023-01"].statistics["masked_levels"] == 0
    assert by["ours_masked/2023-01"].statistics["masked_levels"] == 100
    assert by["ours_masked/2023-02"].statistics["masked_levels"] == 0
    assert by["ours_masked/2023-01"].status == "informational"
    # The target is their code's monthly mean, whatever our variant.
    assert by["ours_masked/2023-01"].target == {"mean_seeing": pytest.approx(0.2)}
    # In February nothing is masked, so the two variants agree exactly.
    assert by["ours_masked/2023-02"].statistics["mean_seeing"] == pytest.approx(
        by["code_vs_code/2023-02"].statistics["mean_seeing"], rel=1e-12
    )


@pytest.fixture(scope="module")
def january_box(tmp_path_factory):
    root = tmp_path_factory.mktemp("jan")
    _write_box(root, times=hourly("2023-01-01T00:00", 744), fields={"z": _z_dips_first_100_hours})
    return root


@settings(
    max_examples=8, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(oro=st.lists(st.floats(0.0, 2500.0), min_size=2, max_size=2, unique=True))
def test_masking_never_raises_seeing_and_a_higher_ground_hides_no_fewer_hours(january_box, oro):
    lo, hi = sorted(oro)
    out = {}
    for name, h in (("lo", lo), ("hi", hi)):
        region = f"oro-{h!r}"
        write_static_store(
            january_box / "era5" / "static" / region / "2023-01-01.zarr", lat=LAT, lon=LON,
            orography_m=h,
        )  # fmt: skip
        setup = dataclasses.replace(_setup(last="2023-01"), static_region=region)
        res = site_results(
            setup, data_root=january_box, their_code=_fake_theirs(lambda i: 0.2 + 0 * i)
        )
        out[name] = {r.settings["variant"]["name"]: r.statistics for r in res}

    for s in out.values():
        # Cₙ² ≥ 0 in every slab, so dropping underground slabs never adds turbulence.
        assert s["ours_masked"]["mean_seeing"] <= s["code_vs_code"]["mean_seeing"] * (1 + 1e-12)
    assert (
        out["hi"]["code_vs_code"]["hours_start_level_underground"]
        >= (out["lo"]["code_vs_code"]["hours_start_level_underground"])
    )
    assert out["hi"]["ours_masked"]["masked_levels"] >= out["lo"]["ours_masked"]["masked_levels"]


def test_the_target_is_their_codes_monthly_mean(tmp_path):
    _write_box(tmp_path, times=hourly("2023-01-01T00:00", 744))
    # A stand-in whose hours run 1, 2, …, 744 arcsec: mean 372.5.
    results = site_results(
        _setup(last="2023-01"), data_root=tmp_path, their_code=_fake_theirs(lambda i: i + 1.0)
    )
    assert [r.target for r in results] == [{"mean_seeing": 372.5}] * 2
    assert all(meets_target(r) is False for r in results)


def test_the_paranal_grid_is_the_one_the_ticket_fixed():
    assert PARANAL.months[0] == "2016-04" and PARANAL.months[-1] == "2018-01"
    assert len(PARANAL.months) == 22
    assert (PARANAL.lat, PARANAL.lon, PARANAL.start_level_hpa) == (-24.63, -70.40, 900.0)
    assert PARANAL.levels_hpa()[0] == 900.0 and PARANAL.levels_hpa()[-1] == 50.0
    assert len(THEIR_LEVELS_HPA) == 28 and 70 not in THEIR_LEVELS_HPA
    assert [(v.name, v.status, v.mask_underground) for v in VARIANT_GRID] == [
        ("code_vs_code", "gating", False),
        ("ours_masked", "informational", True),
    ]


REPO = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("setup", "key", "region", "start_level", "utc_hours"),
    [
        # Ticket #114: Table 4's start levels, the TMT boxes, their Night windows
        # (SPM 2–14, MK 4–16 UTC, D58).
        (MAUNA_KEA, "mauna_kea", "tmt_mauna_kea", 800.0, range(4, 17)),
        (SAN_PEDRO_MARTIR, "san_pedro_martir", "tmt_spm", 850.0, range(2, 15)),
        # Ticket #115 (D103a): Table 4's 825 hPa, the Chile box, its Night window 23–11 UTC.
        (LA_SILLA, "la_silla", "chile", 825.0, (*range(12), 23)),
        (CERRO_TOLOLO, "cerro_tololo", "chile", 825.0, (*range(12), 23)),
    ],
)
def test_the_tmt_and_chile_grids_match_the_tickets_and_sites_yaml(
    setup, key, region, start_level, utc_hours
):
    import yaml

    from astroseeing.repro.rules import Nearest

    table1 = yaml.safe_load((REPO / "configs" / "sites.yaml").read_text())["haslebacher2022"][key]
    assert setup.site == key
    assert (setup.lat, setup.lon) == (table1["lat"], table1["lon"])
    assert (setup.region, setup.static_region) == (region, region)
    assert setup.start_level_hpa == start_level
    assert setup.months[0] == "2006-01" and setup.months[-1] == "2007-12"
    assert len(setup.months) == 24
    assert setup.hours == HourGrid(utc_hours=tuple(utc_hours))
    assert setup.levels_hpa()[0] == start_level and setup.levels_hpa()[-1] == 50.0
    # The nearest 0.25° point (our Nearest rule, the rule their code uses) is the
    # era5_point configs/sites.yaml records.
    grid = np.arange(-180.0, 180.0, 0.25)
    stencil = Nearest().stencil(np.arange(-90.0, 90.25, 0.25), grid - setup.lon, setup.lat)
    assert [float(setup.lon + stencil.dlon[0]), float(stencil.lat[0])] == pytest.approx(
        table1["era5_point"], abs=1e-6
    )


def test_every_site_with_stores_is_run():
    assert [s.site for s in SITES] == [
        "paranal", "mauna_kea", "san_pedro_martir", "la_silla", "cerro_tololo",
    ]  # fmt: skip


def test_the_statistic_names_the_hours_including_a_window_across_midnight():
    from astroseeing.repro.haslebacher import _statistic_label

    assert _statistic_label(HourGrid()) == "mean seeing over all hours of the month"
    assert _statistic_label(MAUNA_KEA.hours) == (
        "mean seeing over the stored UTC hours 04–16 of every day of the month"
    )
    assert _statistic_label(LA_SILLA.hours) == (
        "mean seeing over the stored UTC hours 23–11, across midnight, of every day of the month"
    )
    with pytest.raises(ValueError, match="no label"):
        _statistic_label(HourGrid(utc_hours=(1, 3)))
    with pytest.raises(ValueError, match="no label"):
        _statistic_label(HourGrid(utc_hours=(*range(12), 23), day_step=4))


def test_their_code_must_be_unmodified(tmp_path):
    import subprocess

    from astroseeing.repro.haslebacher import their_code_commit

    def git(*a):
        subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "climxa.py").write_text("x = 1\n")
    git("add", "climxa.py")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c")
    assert len(their_code_commit(tmp_path)) == 40
    (tmp_path / "climxa.py").write_text("x = 2\n")
    with pytest.raises(RuntimeError, match="modified"):
        their_code_commit(tmp_path)


# --- the golden file (CT only) ----------------------------------------------------------

GOLDEN = Path(__file__).parent / "golden" / "haslebacher2022.json"


@pytest.mark.data
@needs_their_code
def test_the_golden_file_recomputes_from_the_nas_stores():
    paper, recorded = load_golden(GOLDEN)
    assert paper == "haslebacher2022"
    # Part (a)'s gating results are the code-vs-code months at each site; part (b)'s (one
    # per site, Table 4's level) are checked in test_repro_haslebacher_levels.py. Both
    # are recomputed here.
    gating = sorted(
        (r.site, r.variant)
        for r in recorded
        if r.status == "gating" and r.variant.startswith("code_vs_code/")
    )
    assert gating == sorted((s.site, f"code_vs_code/{m}") for s in SITES for m in s.months)
    assert len(gating) == 22 + 24 + 24 + 24 + 24  # Paranal, MK, SPM, La Silla, Tololo
    assert check_golden(GOLDEN, paper_results()) == []
