"""The map grid (F1 spec Module 4, D60 item 2): each map cell takes its family's nearest
grid point (fixed south-west tie rule); nothing is averaged or interpolated, and seeing is
always computed from J after assignment.

Ticket #51 adds the two pieces the first slice needs: :func:`map_grid` (the grid
``latest.json`` describes) and :func:`nearest_point` (the grid point a saved place
takes). Ticket #65 (F1-16) adds :func:`to_map_grid`, which assigns whole fields of a
regular source grid (GFS, IFS) to the map grid by the same rule, each axis on
its own: a map cell centre exactly halfway between two source points takes the
southern row and the western column (D86).

Since DWD stopped publishing ICON-EU on a regular grid (D129, ticket #152), its values
come on the model's own triangular cells, held as one row of N cell centres. A map block
takes the cell whose centre is nearest on the sphere (an exact tie going to the southern,
then the western cell, as for a place on any non-regular grid), and the map grid itself is
our own regular lattice (``Area.map_grid_deg``), not any model's. Nothing is interpolated.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from astroseeing.forecast.settings import Area


@dataclass(frozen=True)
class MapGrid:
    """A regular lat-lon grid, row-major, north to south, west to east."""

    lat_north: float
    lon_west: float
    dlat: float
    dlon: float
    nlat: int
    nlon: int

    @property
    def lats(self) -> np.ndarray:
        """The cell-centre latitudes, north to south."""
        return self.lat_north - self.dlat * np.arange(self.nlat)

    @property
    def lons(self) -> np.ndarray:
        """The cell-centre longitudes, west to east."""
        return self.lon_west + self.dlon * np.arange(self.nlon)


@dataclass(frozen=True, eq=False)
class SourceGrid:
    """A source grid. Regular (``cells`` False): its rows' latitudes and its columns'
    longitudes, in the source's own order (rows may run either way). Native cells
    (``cells`` True, ICON-EU, D129): ``lats`` and ``lons`` are the N cell centres, and the
    values come as one row, ``(..., 1, N)``."""

    lats: np.ndarray
    lons: np.ndarray
    cells: bool = False

    @classmethod
    def from_fields(cls, lat: np.ndarray, lon: np.ndarray) -> SourceGrid:
        """From an adapter's 2-D ``lat`` and ``lon``: a regular grid, or one row of native
        cells (a single row whose latitudes differ). Refuses a turned (projected) grid,
        which has no rows of one latitude (MEPS is not on the map, D60 item 2)."""
        lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
        if lat.ndim != 2 or lat.shape != lon.shape:
            raise ValueError(f"need 2-D lat and lon of one shape, got {lat.shape}, {lon.shape}")
        if np.all(lat == lat[:, :1]) and np.all(lon == lon[:1, :]):
            return cls(lat[:, 0].copy(), lon[0, :].copy())
        if lat.shape[0] == 1:
            return cls(lat[0].copy(), lon[0].copy(), cells=True)
        raise ValueError("the map grid takes values from a regular lat-lon grid only")


def map_grid(area: Area) -> MapGrid:
    """The area's map grid: every whole multiple of ``area.map_grid_deg`` inside its box.

    GFS's and IFS's 0.25° points lie on whole multiples of 0.0625° too, so each is a map
    point of a 0.0625° map (D60 item 2; since D129 the map's lattice is our own, not the
    points of any model)."""
    d, box = area.map_grid_deg, area.box
    north = math.floor(box.north / d + 1e-9) * d
    south = math.ceil(box.south / d - 1e-9) * d
    west = math.ceil(box.west / d - 1e-9) * d
    east = math.floor(box.east / d + 1e-9) * d
    return MapGrid(north, west, d, d, round((north - south) / d) + 1, round((east - west) / d) + 1)


def to_map_grid(values: np.ndarray, source: SourceGrid, grid: MapGrid) -> np.ndarray:
    """``values`` (``(..., rows, columns)`` on ``source``) assigned to the map grid:
    ``(..., grid.nlat, grid.nlon)``, north to south, west to east.

    Each map cell takes the value of its nearest source point, each axis on its own;
    exactly halfway between two points, the southern row and the western column win
    (spec Module 4's tie rule, the same as :func:`nearest_point`). Nothing is averaged,
    interpolated or filled: every value is one of the source's own, NaN included. A map
    cell farther than half a source spacing from the source's outermost point is not
    covered by it, and is refused rather than given the edge value.
    """
    values = np.asarray(values)
    if source.cells:
        return _cells_to_map_grid(values, source, grid)
    if values.shape[-2:] != (source.lats.size, source.lons.size):
        raise ValueError(f"values of shape {values.shape} don't fit the source grid "
                         f"{source.lats.size} × {source.lons.size}")  # fmt: skip
    rows = _nearest_on_axis(source.lats, grid.lats, "latitude", wrap=False)
    cols = _nearest_on_axis(source.lons, grid.lons, "longitude", wrap=True)
    return values[..., rows[:, None], cols[None, :]]


def _cells_to_map_grid(values: np.ndarray, source: SourceGrid, grid: MapGrid) -> np.ndarray:
    """``to_map_grid`` for native cells: ``values`` ``(..., 1, N)`` → ``(..., nlat, nlon)``."""
    n = source.lats.size
    if values.shape[-2:] != (1, n):
        raise ValueError(f"values of shape {values.shape} don't fit the {n} native cells "
                         f"(expected (..., 1, {n}))")  # fmt: skip
    lat, lon = np.meshgrid(grid.lats, grid.lons, indexing="ij")
    idx = nearest_cells(source.lats, source.lons, lat.ravel(), lon.ravel())
    return values[..., 0, idx].reshape(*values.shape[:-2], grid.nlat, grid.nlon)


#: A map block farther than this many typical cell spacings (the median distance from a
#: cell to its nearest neighbour) from every native cell isn't covered by them.
_COVER_SPACINGS = 2.0
_EARTH_RADIUS_KM = 6371.0


def _unit(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)


def nearest_cells(
    cell_lat: np.ndarray, cell_lon: np.ndarray, at_lat: np.ndarray, at_lon: np.ndarray
) -> np.ndarray:
    """For each point, the index of the native cell whose centre is nearest on the sphere
    (smallest chord); among equally near cells the southernmost, then the westernmost.

    A point farther than two typical cell spacings from every cell is not covered by them
    and is refused, never given the edge cell (the box's cut keeps a margin, so no point of
    the area is near that limit)."""
    cell_lat, cell_lon = np.asarray(cell_lat, float), np.asarray(cell_lon, float)
    if cell_lat.size < 3:
        raise ValueError("native cells need at least three cells")
    xyz = _unit(cell_lat, cell_lon)
    tree = cKDTree(xyz)
    spacing = float(np.median(tree.query(xyz, k=2)[0][:, 1]))
    at_lat, at_lon = (
        np.atleast_1d(np.asarray(at_lat, float)),
        np.atleast_1d(np.asarray(at_lon, float)),
    )
    want = _unit(at_lat, at_lon)
    dist, near = tree.query(want, k=min(4, cell_lat.size))
    far = dist[:, 0] > _COVER_SPACINGS * spacing
    if far.any():
        k = int(np.flatnonzero(far)[0])
        raise ValueError(f"the native cells do not cover {int(far.sum())} point(s), the first at "
                         f"{at_lat[k]:g}° N {at_lon[k]:g}° E: its nearest cell is "
                         f"{dist[k, 0] * _EARTH_RADIUS_KM:.1f} km away, over "
                         f"{_COVER_SPACINGS:g} cell spacings of "
                         f"{spacing * _EARTH_RADIUS_KM:.1f} km")  # fmt: skip
    out = near[:, 0].copy()
    tied = np.flatnonzero(np.sum(dist - dist[:, :1] <= _TIE_CHORD, axis=1) > 1)
    for k in tied:  # an exact tie: the southernmost, then the westernmost
        cand = near[k][dist[k] - dist[k, 0] <= _TIE_CHORD]
        out[k] = min(cand, key=lambda c: (cell_lat[c], (cell_lon[c] - at_lon[k] + 180.0) % 360.0))
    return out


#: Chords this close (unit sphere, ~6 µm) count as equal, as in ``_nearest_on_sphere``.
_TIE_CHORD = 1e-12


def _nearest_on_axis(src: np.ndarray, want: np.ndarray, name: str, wrap: bool) -> np.ndarray:
    """For each ``want`` coordinate, the index of the nearest ``src`` coordinate; among
    equally near ones the southern (western) one. Longitudes are compared on the circle."""
    if src.size < 2:
        raise ValueError(f"a source grid needs at least two points along {name}")
    diff = want[:, None] - src[None, :]
    if wrap:
        diff = (diff + 180.0) % 360.0 - 180.0
    dist = np.abs(diff)
    spacing = np.min(np.abs(np.diff(np.sort(src))))
    best = dist.min(axis=1)
    far = best > spacing / 2 + _TIE_DEG
    if far.any():
        raise ValueError(f"the source grid does not cover map {name}s {want[far].tolist()}: "
                         f"its nearest point is more than half a spacing away")  # fmt: skip
    out = np.empty(want.size, dtype=np.intp)
    for k in range(want.size):
        ties = np.flatnonzero(np.abs(dist[k] - best[k]) <= _TIE_DEG)
        # the southern (western) point lies below ``want``: the most negative offset
        out[k] = min(ties, key=lambda i: -diff[k, i])
    return out


#: Coordinates this close (degrees) count as equal, as in :func:`nearest_point`.
_TIE_DEG = 1e-9


def nearest_point(
    lat: np.ndarray, lon: np.ndarray, at_lat: float, at_lon: float
) -> tuple[int, int]:
    """Index (row, column) of the grid point nearest to (``at_lat``, ``at_lon``) (2-D
    ``lat``, ``lon``). Exactly halfway between points, the point to the south-west wins
    (spec Module 4's tie rule).

    On a regular grid (rows of one latitude, columns of one longitude) each axis is
    taken on its own. On a projected grid (MEPS's Lambert) it is the point nearest on
    the sphere (smallest chord), ties going to the southernmost, then westernmost point.
    """
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    regular = np.all(lat == lat[:, :1]) and np.all(lon == lon[:1, :])
    if not regular:
        return _nearest_on_sphere(lat, lon, at_lat, at_lon)
    lats, lons = lat[:, 0], lon[0, :]
    dlat = np.abs(lats - at_lat)
    dlon = np.abs((lons - at_lon + 180.0) % 360.0 - 180.0)
    # among equally near points take the southernmost row and the westernmost column
    i = min(np.flatnonzero(np.isclose(dlat, dlat.min(), rtol=0, atol=1e-9)), key=lambda k: lats[k])
    j = min(
        np.flatnonzero(np.isclose(dlon, dlon.min(), rtol=0, atol=1e-9)),
        key=lambda k: (lons[k] - at_lon + 180.0) % 360.0 - 180.0,
    )
    return int(i), int(j)


def _nearest_on_sphere(lat, lon, at_lat: float, at_lon: float) -> tuple[int, int]:
    def unit(la, lo):
        la, lo = np.radians(la), np.radians(lo)
        return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)

    chord = np.linalg.norm(unit(lat, lon) - unit(at_lat, at_lon), axis=-1)
    ties = np.argwhere(np.isclose(chord, chord.min(), rtol=0, atol=1e-12))
    i, j = min(ties, key=lambda ij: (lat[tuple(ij)], (lon[tuple(ij)] - at_lon + 180.0) % 360.0))
    return int(i), int(j)
