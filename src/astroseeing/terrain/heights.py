"""The historical track's site list and its committed heights file (ticket #130;
spec #128 Implementation Decision 2; D69 item 8; choices in D114).

- :func:`load_terrain_settings` reads ``configs/terrain.yaml``: the bucket, the NAS
  folder, the heights file, the 50 m flag and the site list, whose positions and
  published elevations come from ``configs/sites.yaml``.
- :func:`write_site_heights` (``astro terrain site-heights``) reads each site's height
  from its stored tile (``SiteTiles.height``) and writes it into the committed heights
  file with its provenance, as the forecast does for its saved places (D75). It logs
  each height's difference from the site's published elevation, flagged above the
  limit. A site whose height can't be read gets no entry (an earlier one is removed).
"""

from __future__ import annotations

import dataclasses
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

from astroseeing.config import config_dir, load_config
from astroseeing.forecast.store import write_atomic
from astroseeing.provenance import DEM_ATTRIBUTION, config_hash, git_state, software_versions
from astroseeing.terrain.sites import Site, SiteHeight, SiteTiles, TerrainError

log = logging.getLogger(__name__)

_HEADER = """\
# Site heights from Copernicus DEM GLO-30, written by `astro terrain site-heights`
# (ticket #130, D69 item 8, D114); don't edit by hand. Each entry: the height at the
# posting nearest the site (metres above the EGM2008 geoid; GLO-30 is a surface model,
# so it includes buildings and domes), the tile and its SHA-256 as stored on the NAS,
# the posting read, the site position used and its source (configs/sites.yaml: the
# observatory's own position where given, else the paper's), the published
# elevation and the difference, the Copernicus DEM attribution (RESEARCH §7), the
# tile's manifest row, and the checkout, settings hash and software that wrote it.
"""


@dataclass(frozen=True)
class TerrainSettings:
    dem_url: str
    tile_list: str  # the tile list's name under the bucket's URL
    store_dir: str  # under $ASTRO_DATA_ROOT
    heights_file: Path
    flag_published_difference_m: float
    sites: tuple[Site, ...]

    @property
    def tile_list_url(self) -> str:
        return f"{self.dem_url}/{self.tile_list}"

    def hash(self, site: Site) -> str:
        """The hash of what one site's height depends on, for provenance: the shared
        settings and that site (not the rest of the list, nor the heights file's path,
        which differs between checkouts)."""
        d = dataclasses.asdict(self)
        d.pop("heights_file")
        d["sites"] = [dataclasses.asdict(site)]
        return config_hash(d)


def load_terrain_settings(path: Path | None = None) -> TerrainSettings:
    """``configs/terrain.yaml`` (or ``path``), with each site resolved in
    ``configs/sites.yaml``. The heights file lies beside the settings file."""
    if path is None:
        raw, folder = load_config("terrain"), Path(str(config_dir()))
    else:
        raw, folder = yaml.safe_load(Path(path).read_text()), Path(path).parent
    known = load_config("sites")
    sites = []
    for key in raw["sites"]:
        group, _, name = key.partition("/")
        entry = known.get(group, {}).get(name)
        if entry is None:
            raise TerrainError(f"site {key!r} is not in configs/sites.yaml")
        sites.append(_site(key, entry))
    url = raw["dem"]["url"].rstrip("/")
    return TerrainSettings(
        dem_url=url,
        tile_list=raw["dem"]["tile_list"],
        store_dir=raw["store_dir"],
        heights_file=folder / raw["heights_file"],
        flag_published_difference_m=float(raw["flag_published_difference_m"]),
        sites=tuple(sites),
    )


def _site(key: str, entry: dict) -> Site:
    """A site at its observatory's own position and elevation where ``configs/sites.yaml``
    gives one (``observatory_position``, D121), else at the paper's. The paper's position
    stays in the entry for reproducing the paper."""
    obs = entry.get("observatory_position")
    if obs is None:
        return Site(key, float(entry["lat"]), float(entry["lon"]), entry.get("elevation"))
    if not obs.get("source"):
        raise TerrainError(f"site {key!r}: observatory_position has no source")
    if obs.get("elevation") is None:  # the paper's would compare unlike with unlike
        raise TerrainError(f"site {key!r}: observatory_position has no elevation")
    return Site(key, float(obs["lat"]), float(obs["lon"]), float(obs["elevation"]),
                position_source=str(obs["source"]))  # fmt: skip


@dataclass(frozen=True)
class HeightWritten:
    height: SiteHeight
    published_m: float | None
    difference_m: float | None  # GLO-30 minus published
    flagged: bool  # the difference is above the settings' limit


@dataclass(frozen=True)
class HeightsResult:
    written: list[HeightWritten]
    failed: dict[str, str]  # site -> why it has no height


def write_site_heights(settings: TerrainSettings, tiles: SiteTiles) -> HeightsResult:
    """Read every listed site's height and write the heights file (atomically, once).

    Entries already in the file for other sites are kept; a site whose height can't
    be read (its tile missing, not stored or refused) is listed in ``failed``, gets no
    entry, and loses any earlier one (logged), so the file never holds a height that
    can't be read now.
    """
    written, failed = [], {}
    for site in settings.sites:
        try:
            h = tiles.height(site)
        except TerrainError as e:
            failed[site.key] = str(e)
            log.error("%s: no height written: %s", site.key, e)
            continue
        written.append(_compare(site, h, settings.flag_published_difference_m))
    if written or (failed and settings.heights_file.exists()):
        _write(settings, written, failed)
    return HeightsResult(written, failed)


def _compare(site: Site, h: SiteHeight, limit: float) -> HeightWritten:
    metres = _float32(h.metres)
    log.info("%s: GLO-30 height %s m at posting (%d, %d) of %s, %.6f, %.6f (sha256 %s)",
             site.key, metres, h.row, h.col, h.tile, h.lat, h.lon, h.sha256)  # fmt: skip
    if site.published_m is None:
        log.info("%s: no published elevation to compare with", site.key)
        return HeightWritten(h, None, None, False)
    diff = metres - site.published_m
    flagged = abs(diff) > limit
    flag = f" (FLAG: more than {limit:g} m; GLO-30 is a surface model)" if flagged else ""
    log.log(logging.WARNING if flagged else logging.INFO,
            "%s: GLO-30 height minus the published %g m is %+.1f m%s", site.key,
            site.published_m, diff, flag)  # fmt: skip
    return HeightWritten(h, site.published_m, diff, flagged)


def _float32(x: float) -> float:
    """The shortest decimal that reads back as the same float32 (GLO-30's type)."""
    return float(np.format_float_positional(np.float32(x), unique=True, trim="0"))


def _entry(site: Site, w: HeightWritten, written_by: dict) -> dict:
    h = w.height
    return {
        "metres": _float32(h.metres),
        "source": "glo30",
        "tile": h.tile,
        "sha256": h.sha256,
        "posting": {"row": h.row, "col": h.col, "lat": h.lat, "lon": h.lon},
        "site_position": {"lat": site.lat, "lon": site.lon, "source": site.position_source},
        "published_m": w.published_m,
        "difference_m": None if w.difference_m is None else round(w.difference_m, 2),
        "attribution": DEM_ATTRIBUTION,
        "manifest": {"terrain_tiles_id": h.record_id},
        "written_by": written_by,
    }


def _written_by(settings: TerrainSettings, site: Site, git: dict, versions: dict) -> dict:
    """Provenance (AGENTS.md): the checkout, the settings' hash, the software."""
    return {
        "git": dict(git),  # a copy each, so YAML writes no anchors
        "config_hash": settings.hash(site),
        "software": {k: versions.get(k) for k in ("python", "astroseeing", "numpy")},
    }


def _write(settings: TerrainSettings, written: list[HeightWritten],
           failed: dict[str, str]) -> None:  # fmt: skip
    path = settings.heights_file
    old = (yaml.safe_load(path.read_text()) or {}).get("sites", {}) if path.exists() else {}
    by_key = {s.key: s for s in settings.sites}
    new = dict(old)
    for key in failed:  # a height that can't be read now is not kept from an earlier run
        if new.pop(key, None) is not None:
            log.warning("%s: earlier entry removed from %s; its height can't be read now",
                        key, path)  # fmt: skip
    git, versions = git_state(), software_versions()
    for w in written:
        site = by_key[w.height.site]
        new[site.key] = _entry(site, w, _written_by(settings, site, git, versions))
    # entries keep their place; sites new to the file follow, in the site list's order
    order = [k for k in old if k in new] + [
        s.key for s in settings.sites if s.key in new and s.key not in old
    ]
    body = yaml.safe_dump({"sites": {k: new[k] for k in order}}, sort_keys=False,
                          allow_unicode=True, width=100)  # fmt: skip
    text = _HEADER + body
    if yaml.safe_load(text)["sites"] != {k: new[k] for k in order}:  # read back
        raise TerrainError(f"{path}: the heights don't read back as written; nothing written")
    write_atomic(path, text.encode())
