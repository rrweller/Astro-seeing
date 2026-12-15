"""The committed site heights reproduce from the tiles stored on the NAS (ticket #137).

`configs/site_heights.yaml` is the historical track's record of each experiment site's
GLO-30 height (D114). Calibration stage 1 (#122) and the terrain experiments read the
same tiles with the same reader and nearest posting, and must get identical heights
(D69 item 8). This golden test re-reads every committed entry from its stored tile, so
a change to the reader, the posting rule or a stored tile shows up here first.

Each height is read at the site's position as `configs/sites.yaml` resolves it: the
observatory's own position where one is given, else the paper's (Riley, D121).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pytest
import yaml

from astroseeing.paths import Paths
from astroseeing.terrain.glo30 import TileId, read_height
from astroseeing.terrain.heights import load_terrain_settings

HEIGHTS = Path(__file__).resolve().parents[1] / "configs" / "site_heights.yaml"


def _entries() -> dict:
    return yaml.safe_load(HEIGHTS.read_text())["sites"]


@pytest.mark.data
@pytest.mark.parametrize("site", sorted(_entries()))
def test_committed_height_reproduces_from_the_stored_tile(site):
    entry = _entries()[site]
    store = Paths.from_env().data_root / load_terrain_settings().store_dir

    def tile_file(tile: TileId) -> Path:
        return store / f"{tile.name}.tif"

    pos = entry["site_position"]
    [site_now] = [s for s in load_terrain_settings().sites if s.key == site]
    # read where configs/sites.yaml puts the site now, so an edited position shows up
    assert (pos["lat"], pos["lon"], pos["source"]) == (
        site_now.lat, site_now.lon, site_now.position_source)  # fmt: skip
    assert entry["published_m"] == site_now.published_m
    r = read_height(pos["lat"], pos["lon"], tile_file)

    assert r.tile.name == entry["tile"]
    assert (r.row, r.col) == (entry["posting"]["row"], entry["posting"]["col"])
    assert (r.lat, r.lon) == (entry["posting"]["lat"], entry["posting"]["lon"])
    # GLO-30 stores float32; the file holds the shortest decimal of that float32
    assert np.float32(r.metres) == np.float32(entry["metres"])
    assert hashlib.sha256(r.path.read_bytes()).hexdigest() == entry["sha256"]


def test_committed_heights_cover_the_experiment_sites():
    """Every site the terrain settings list has a committed height (spec #128 fetch 9)."""
    assert sorted(_entries()) == sorted(s.key for s in load_terrain_settings().sites)
