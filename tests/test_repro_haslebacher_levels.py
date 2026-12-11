"""Haslebacher et al. 2022 (b): Table 4's start levels from ERA5 surface pressure
(ticket #113, roadmap K9e, D101).

The level pick is tested on known answers worked by hand from their level list and
their tie rule (``calc_model_seeing_values.py`` at commit 1da3712: the list runs
1000 → 50 hPa and Python's ``min`` keeps the first of equally close levels, so an exact
tie goes to the higher pressure). The golden results are tested on synthetic
point-fetch stores written through the real store writer (``tests/repro_stores.py``).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from astroseeing.config import load_config
from astroseeing.download.timeseries import nearest_grid_point
from astroseeing.repro import SiteReadError, check_golden, load_golden, meets_target, write_golden
from astroseeing.repro.haslebacher import (
    LEVEL_SITES,
    LEVEL_VARIANT_GRID,
    LEVEL_VARIANTS_ADDED,
    SP_GROUP,
    THEIR_SITE_TABLE_COORDS,
    LevelSite,
    LevelVariant,
    level_results,
    pick_level,
)

from repro_stores import hourly, write_point_store

# --- the level pick ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mean_hpa", "level"),
    [
        (897.58, 900.0),  # Paranal's 1979–2020 mean (K5)
        (787.74, 800.0),  # 12.26 from 800, 12.74 from 775
        (999.16, 1000.0),
        (959.49, 950.0),
        (30.0, 50.0),  # above the top of the list
        (1030.0, 1000.0),  # below its bottom
        (330.0, 350.0),  # a 50 hPa gap between 300 and 350
    ],
)
def test_the_closest_of_their_levels_is_picked(mean_hpa, level):
    assert pick_level(mean_hpa).level_hpa == level


@pytest.mark.parametrize(
    ("mean_hpa", "level"),
    [(987.5, 1000.0), (812.5, 825.0), (762.5, 775.0), (75.0, 100.0), (325.0, 350.0)],
)
def test_an_exact_tie_goes_to_the_higher_pressure_level_as_in_their_code(mean_hpa, level):
    # 987.5 is 12.5 hPa from 975 and from 1000; their list is scanned from 1000 down,
    # and min() keeps the first of equal keys.
    assert pick_level(mean_hpa).level_hpa == level


def test_the_two_nearest_levels_and_their_distances_are_reported():
    p = pick_level(787.74)
    assert (p.level_hpa, p.second_level_hpa) == (800.0, 775.0)
    assert p.distance_hpa == pytest.approx(12.26)
    assert p.second_distance_hpa == pytest.approx(12.74)
    assert p.margin_hpa == pytest.approx(0.48)


def test_a_tie_has_zero_margin_and_names_the_other_level_second():
    p = pick_level(987.5)
    assert (p.level_hpa, p.second_level_hpa, p.margin_hpa) == (1000.0, 975.0, 0.0)


@given(st.floats(0.0, 1100.0), st.floats(0.0, 1100.0))
def test_a_higher_mean_pressure_never_picks_a_higher_level(a, b):
    lo, hi = sorted((a, b))
    assert pick_level(hi).level_hpa >= pick_level(lo).level_hpa


def test_a_mean_that_is_not_finite_is_refused():
    with pytest.raises(ValueError, match="finite"):
        pick_level(float("nan"))


# --- the golden results, on synthetic point-fetch stores ---------------------------------

TEST_SITE = LevelSite(
    site="testsite",
    lon=-155.47,
    lat=19.82,
    era5_point=(-155.50, 19.75),
    table4_level_hpa=800.0,
    site_table_level_hpa=775.0,
    period=("2001-01-01", "2001-01-02"),
    code_period=("2001-01-02", "2001-01-02"),
)


def _store(root: Path, site: LevelSite, hpa_per_hour, name: str | None = None) -> Path:
    times = hourly(f"{site.period[0]}T00:00", len(hpa_per_hour))
    first, last = (d.replace("-", "") for d in site.period)
    return write_point_store(
        root
        / "era5"
        / "sl_timeseries"
        / SP_GROUP
        / site.site
        / (name or f"sp_{first}-{last}.zarr"),
        times=times,
        values=np.asarray(hpa_per_hour, float) * 100.0,
        point=site.era5_point,
    )


def test_each_site_gets_a_gating_level_and_the_informational_checks(tmp_path):
    # Day 1 at 790 hPa, day 2 at 786 hPa: the 48-hour mean 788 is closest to 800
    # (12 vs 13 hPa); day 2 alone, the code period here, is closest to 775 (11 vs 14).
    _store(tmp_path, TEST_SITE, [790.0] * 24 + [786.0] * 24)

    by = {r.variant: r for r in level_results([TEST_SITE], data_root=tmp_path)}

    assert set(by) == {"table4_level", "table4_level_code_period", "site_table_level"}
    gate = by["table4_level"]
    assert (gate.site, gate.status) == ("testsite", "gating")
    assert gate.statistics["hours"] == 48
    assert gate.statistics["mean_sp_hpa"] == pytest.approx(788.0)
    assert gate.statistics["level_hpa"] == 800.0
    assert gate.statistics["second_level_hpa"] == 775.0
    assert gate.statistics["margin_hpa"] == pytest.approx(1.0)
    assert gate.target == {"level_hpa": 800.0}
    assert gate.tolerance == {"abs": 0, "on": ["level_hpa"]}
    assert meets_target(gate) is True
    assert gate.settings["era5_point"] == {"lon": -155.5, "lat": 19.75}
    assert [i["store"] for i in gate.inputs] == [
        "era5/sl_timeseries/haslebacher2022/testsite/sp_20010101-20010102.zarr"
    ]

    code = by["table4_level_code_period"]
    assert code.status == "informational"
    assert code.statistics["hours"] == 24
    assert code.statistics["level_hpa"] == 775.0
    assert meets_target(code) is False

    # Their site table's level differs from Table 4's here, so it gets its own result.
    table = by["site_table_level"]
    assert table.status == "informational"
    assert table.target == {"level_hpa": 775.0}
    assert table.statistics["level_hpa"] == 800.0
    assert meets_target(table) is False


def test_a_site_whose_tables_agree_and_with_no_code_period_gets_only_the_gating_result(
    tmp_path,
):
    site = LevelSite(
        site="plain", lon=20.81, lat=-32.38, era5_point=(20.75, -32.50),
        table4_level_hpa=850.0, site_table_level_hpa=850.0,
        period=("2001-01-01", "2001-01-01"), code_period=None,
    )  # fmt: skip
    _store(tmp_path, site, [855.0] * 24)

    results = level_results([site], data_root=tmp_path)

    assert [(r.variant, r.status) for r in results] == [("table4_level", "gating")]


def test_only_the_store_for_the_sites_period_is_read(tmp_path):
    # Another fetch may leave a shorter store for some of the same hours in the site's
    # directory (K10a's check month did at Paranal); it must not be read twice.
    _store(tmp_path, TEST_SITE, [790.0] * 24 + [786.0] * 24)
    _store(tmp_path, TEST_SITE, [500.0] * 24, name="sp_20010101-20010101.zarr")

    gate = next(r for r in level_results([TEST_SITE], data_root=tmp_path) if r.status == "gating")

    assert gate.statistics["mean_sp_hpa"] == pytest.approx(788.0)
    assert [i["store"] for i in gate.inputs] == [
        "era5/sl_timeseries/haslebacher2022/testsite/sp_20010101-20010102.zarr"
    ]


def test_a_site_without_its_store_is_refused(tmp_path):
    _store(tmp_path, TEST_SITE, [790.0] * 24, name="sp_20010101-20010101.zarr")
    with pytest.raises(FileNotFoundError, match=r"sp_20010101-20010102\.zarr"):
        level_results([TEST_SITE], data_root=tmp_path)


def test_a_missing_hour_is_refused_by_the_reader(tmp_path):
    _store(tmp_path, TEST_SITE, [790.0] * 47)
    with pytest.raises(SiteReadError, match="surface_pressure"):
        level_results([TEST_SITE], data_root=tmp_path)


def test_a_non_finite_surface_pressure_is_refused_not_dropped(tmp_path):
    _store(tmp_path, TEST_SITE, [790.0] * 47 + [float("nan")])
    with pytest.raises(ValueError, match="1 non-finite"):
        level_results([TEST_SITE], data_root=tmp_path)


def test_a_variant_added_after_the_fact_runs_only_where_its_period_is_set(tmp_path):
    # Days 1–3 at 790, 790, 760 hPa: all three average 780 → 775; the "download
    # period" set to days 1–2 averages 790 → 800.
    site = LevelSite(
        site="dl", lon=-155.47, lat=19.82, era5_point=(-155.50, 19.75),
        table4_level_hpa=800.0, site_table_level_hpa=800.0,
        period=("2001-01-01", "2001-01-03"), code_period=None,
    )  # fmt: skip
    _store(tmp_path, site, [790.0] * 48 + [760.0] * 24)
    periods = {"dl": ("2001-01-01", "2001-01-02")}

    by = {r.variant: r for r in level_results([site], data_root=tmp_path, added_periods=periods)}

    (added,) = LEVEL_VARIANTS_ADDED
    r = by[added.name]
    assert r.status == "informational"
    assert "added after the fact" in r.settings["variant"]["description"]
    assert (r.statistics["hours"], r.statistics["level_hpa"]) == (48, 800.0)
    assert by["table4_level"].statistics["level_hpa"] == 775.0
    assert added.name not in {
        x.variant for x in level_results([site], data_root=tmp_path, added_periods={})
    }


def test_a_misspelt_variant_setting_is_refused():
    with pytest.raises(ValueError, match="period"):
        LevelVariant("x", "informational", "ful", "table4", "typo")


# --- the committed grid ------------------------------------------------------------------


def test_the_grid_is_the_one_the_ticket_fixed():
    assert [(v.name, v.status, v.period, v.target) for v in LEVEL_VARIANT_GRID] == [
        ("table4_level", "gating", "full", "table4"),
        ("table4_level_code_period", "informational", "code", "table4"),
        ("site_table_level", "informational", "full", "site_table"),
    ]
    # Table 4 of the paper, ERA5 seeing model (read from papers/haslebacher2022.pdf).
    assert {s.site: s.table4_level_hpa for s in LEVEL_SITES} == {
        "mauna_kea": 800.0, "paranal": 900.0, "la_silla": 825.0, "cerro_tololo": 825.0,
        "la_palma": 1000.0, "siding_spring": 950.0, "sutherland": 850.0,
        "san_pedro_martir": 850.0,
    }  # fmt: skip
    # Only La Palma's site-table level differs (975 hPa).
    assert {s.site: s.site_table_level_hpa for s in LEVEL_SITES if
            s.site_table_level_hpa != s.table4_level_hpa} == {"la_palma": 975.0}  # fmt: skip
    assert all(s.period == ("1979-01-01", "2020-12-31") for s in LEVEL_SITES)


def test_the_sites_are_configs_sites_and_the_grid_point_is_the_one_their_code_takes():
    cfg = load_config("sites")["haslebacher2022"]
    assert [s.site for s in LEVEL_SITES] == list(cfg)
    for s in LEVEL_SITES:
        c = cfg[s.site]
        assert (s.lon, s.lat) == (c["lon"], c["lat"])
        assert s.era5_point == tuple(c["era5_point"])
        assert s.table4_level_hpa == c["seeing_lower_level_hpa"]
        # Their code selects the nearest point to its own site table's coordinates.
        assert nearest_grid_point(*THEIR_SITE_TABLE_COORDS[s.site]) == s.era5_point
        assert nearest_grid_point(s.lon, s.lat) == s.era5_point


# --- the golden file (CT only) ------------------------------------------------------------

GOLDEN = Path(__file__).parent / "golden" / "haslebacher2022.json"
LEVEL_VARIANTS = {v.name for v in LEVEL_VARIANT_GRID + LEVEL_VARIANTS_ADDED}


@pytest.mark.data
def test_the_start_levels_in_the_golden_file_recompute_from_the_nas_stores(tmp_path):
    paper, recorded = load_golden(GOLDEN)
    mine = [r for r in recorded if r.variant in LEVEL_VARIANTS]
    assert sorted(r.site for r in mine if r.status == "gating") == sorted(
        s.site for s in LEVEL_SITES
    )
    # check_golden wants every recorded result recomputed: compare (b) on its own copy
    # (the full file, (a) included, is checked in test_repro_haslebacher.py).
    subset = write_golden(tmp_path / "levels.json", paper, mine)
    assert check_golden(subset, level_results()) == []
