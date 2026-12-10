"""The committed split file and its loader (ticket #119; D58 item 4, D68, D106).

The expected roles below are written out by hand from D58 item 4's wording, year by
year, not read back from the file.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

import pytest

from astroseeing.calibration.split import (
    SPLIT_FILE,
    SplitFileError,
    load_split,
)

YEARS = range(2000, 2031)

# D58 item 4, the full plan: "Fit set: ESO Paranal and La Silla in 2021, 2023 and 2025;
# TMT Armazones, Tolar and Tolonchar, 2006–2007. Held-out set: ESO Paranal and La Silla
# in 2022 and 2024; TMT San Pedro Mártir and Mauna Kea 13N, both years."
FULL = {
    "paranal": {2021: "fit", 2023: "fit", 2025: "fit", 2022: "held_out", 2024: "held_out"},
    "la_silla": {2021: "fit", 2023: "fit", 2025: "fit", 2022: "held_out", 2024: "held_out"},
    "cerro_armazones": {2006: "fit", 2007: "fit"},
    "cerro_tolar": {2006: "fit", 2007: "fit"},
    "cerro_tolonchar": {2006: "fit", 2007: "fit"},
    "san_pedro_martir": {2006: "held_out", 2007: "held_out"},
    "mauna_kea_13n": {2006: "held_out", 2007: "held_out"},
}
# D58 item 4, the fallback: "fit set = Paranal 2021, 2023 and 2025 for both stages;
# held-out set = Paranal 2022 and 2024 ... and all of La Silla's available nights
# 2021–2025".
NO_TMT = {
    "paranal": {2021: "fit", 2023: "fit", 2025: "fit", 2022: "held_out", 2024: "held_out"},
    "la_silla": dict.fromkeys(range(2021, 2026), "held_out"),
}
SOURCES = {
    "paranal": "eso",
    "la_silla": "eso",
    "cerro_armazones": "tmt",
    "cerro_tolar": "tmt",
    "cerro_tolonchar": "tmt",
    "san_pedro_martir": "tmt",
    "mauna_kea_13n": "tmt",
}


def nights_of(year: int) -> list[dt.date]:
    """The Nights that test a year's edges and its middle (by evening date)."""
    return [dt.date(year, 1, 1), dt.date(year, 6, 15), dt.date(year, 12, 31)]


def check_plan(split, expected: dict[str, dict[int, str]]) -> None:
    for site in SOURCES:
        for year in YEARS:
            want = expected.get(site, {}).get(year)
            for night in nights_of(year):
                assert split.role(site, night) == want, (site, night)


def test_the_committed_file_matches_d58_item_4_year_by_year():
    split = load_split()
    assert split.plan == "full"
    check_plan(split, FULL)
    assert dict(split.sources) == SOURCES


def test_the_committed_fallback_plan_matches_d58_item_4_year_by_year(tmp_path):
    check_plan(load_split(with_plan(tmp_path, "no_tmt")), NO_TMT)


def test_a_site_the_file_does_not_name_has_no_role():
    assert load_split().role("la_palma", dt.date(2023, 6, 15)) is None


def test_the_hash_is_the_sha256_of_the_file_bytes():
    split = load_split()
    assert split.path == SPLIT_FILE
    assert split.sha256 == hashlib.sha256(SPLIT_FILE.read_bytes()).hexdigest()


def test_the_split_describes_itself_for_results():
    d = load_split().as_dict()
    assert d["plan"] == "full"
    assert d["sha256"] == hashlib.sha256(SPLIT_FILE.read_bytes()).hexdigest()
    assert d["path"].endswith("configs/calibration_split.yaml")


def with_plan(tmp_path: Path, plan: str) -> Path:
    """A copy of the committed file with only its plan line changed."""
    text = SPLIT_FILE.read_text()
    assert text.count("\nin_force: full\n") == 1
    path = tmp_path / "split.yaml"
    path.write_text(text.replace("\nin_force: full\n", f"\nin_force: {plan}\n"))
    return path


def write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "split.yaml"
    path.write_text(body)
    return path


VALID = """\
in_force: a
sites:
  s1: {source: eso}
  s2: {source: tmt}
plans:
  a:
    fit: {s1: [2021], s2: all}
    held_out: {s1: [2022]}
  b:
    fit: {s1: [2021]}
    held_out: {s1: [2022, 2023]}
"""


def test_all_nights_means_every_year(tmp_path):
    split = load_split(write(tmp_path, VALID))
    assert split.role("s2", dt.date(1950, 3, 1)) == "fit"
    assert split.role("s2", dt.date(2099, 3, 1)) == "fit"
    assert split.role("s1", dt.date(2023, 3, 1)) is None


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (("in_force: a", "in_force: c"), "in force"),
        (("held_out: {s1: [2022]}", "held_out: {s1: [2021]}"), "both"),
        (("held_out: {s1: [2022]}", "held_out: {s2: [2022]}"), "both"),
        (("held_out: {s1: [2022]}", "held_out: {s3: [2022]}"), "s3"),
        (("held_out: {s1: [2022]}", "held_out: {s1: [2022, 2022]}"), "twice"),
        (("held_out: {s1: [2022]}", "held_out: {s1: [twenty]}"), "year"),
        (("held_out: {s1: [2022]}", "spare: {s1: [2022]}"), "role"),
        (("s2: {source: tmt}", "s2: {source: ftp}"), "source"),
        (("held_out: {s1: [2022]}", "held_out:"), "at least one site"),
        (("    held_out: {s1: [2022]}\n", ""), "at least one site"),
    ],
)
def test_a_malformed_split_is_refused(tmp_path, change, match):
    old, new = change
    assert old in VALID
    with pytest.raises(SplitFileError, match=match):
        load_split(write(tmp_path, VALID.replace(old, new, 1)))
