"""A cell's height table: J above each height of a fixed grid (RESEARCH §5, D68, D105).

The terrain-aware method stores, per ERA5 cell and hour, J(h) = ∫ₕ^top Cₙ² dz on a
fixed grid of absolute heights, and gives a point its value by reading the table at
the point's terrain height. Two functions do that, and both the calibration (the
product estimator, #118) and phase 2's map product call them, so that what is
calibrated is what the map shows:

* :func:`build_height_table`: the exact J above every grid height, from a profile;
* :func:`read_height_table`: the table read at an elevation, linear in J between
  grid heights. An elevation below the cell's model ground (its surface) reads the
  surface, and is reported as clipped (RESEARCH §5 step 1); nothing is extrapolated off the grid.

On a grid height the read equals the exact integral. Between grid heights it is
linear in J, so inside a 50 m bin that holds a model level it differs from the exact
(piecewise-linear) integral by up to 12.5 m (a quarter of the bin) times the largest
change in Cₙ² across a level in the bin.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from astroseeing.physics.profile import ProfileResult

#: Absolute heights (m above mean sea level), every 50 m from −500 m to 9000 m (D68).
HEIGHT_GRID_M = np.arange(-500.0, 9000.0 + 1.0, 50.0)


def height_grid_settings(heights_m: np.ndarray = HEIGHT_GRID_M) -> dict[str, float]:
    """The grid as recorded in a product's settings: first, last and step (m)."""
    h = np.asarray(heights_m, dtype=np.float64)
    steps = np.unique(np.diff(h))
    if steps.size != 1:
        raise ValueError("the grid is not evenly spaced")
    return {"first": float(h[0]), "last": float(h[-1]), "step": float(steps[0])}


@dataclass(frozen=True)
class HeightTable:
    """J above each grid height for one or many columns.

    ``j`` has shape (..., nh): the columns' shape, then one value per grid height.
    """

    heights_m: np.ndarray  # (nh,), strictly increasing
    j: np.ndarray  # (..., nh), m^(1/3)


def build_height_table(
    profile: ProfileResult, heights_m: np.ndarray = HEIGHT_GRID_M
) -> HeightTable:
    """The exact J above each height in ``heights_m``, for every column of ``profile``."""
    h = np.asarray(heights_m, dtype=np.float64)
    if h.ndim != 1 or h.size < 2 or not np.all(np.diff(h) > 0):
        raise ValueError("heights_m must be a strictly increasing 1-D grid of 2 or more")
    return HeightTable(heights_m=h, j=profile.j_above(h))


def read_height_table(
    table: HeightTable,
    elevation_m: float | np.ndarray,
    surface_m: float | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """J at ``elevation_m``, linear in J between grid heights.

    ``elevation_m`` and ``surface_m`` broadcast against the table's column shape
    (``table.j.shape[:-1]``). An elevation below ``surface_m`` is read at the surface.

    Returns
    -------
    (j, clipped)
        ``j``: the values, shape of the broadcast columns; ``clipped``: bool, True
        where the elevation was below the surface. Callers count the clipped values.

    Raises
    ------
    ValueError
        If any height read (after clipping) lies outside the grid.
    """
    hgrid = table.heights_m
    cols = table.j.shape[:-1]
    elev = np.asarray(elevation_m, dtype=np.float64)
    surf = np.asarray(surface_m, dtype=np.float64)
    shape = np.broadcast_shapes(cols, elev.shape, surf.shape)
    elev = np.broadcast_to(elev, shape)
    surf = np.broadcast_to(surf, shape)
    if not (np.all(np.isfinite(elev)) and np.all(np.isfinite(surf))):
        raise ValueError("elevations and surfaces must be finite")
    clipped = elev < surf
    h = np.where(clipped, surf, elev)
    outside = (h < hgrid[0]) | (h > hgrid[-1])
    if outside.any():
        first = float(h[outside].ravel()[0])
        raise ValueError(
            f"height {first} m is outside the height grid {hgrid[0]}–{hgrid[-1]} m "
            f"({int(outside.sum())} values)"
        )
    lo = np.clip(np.searchsorted(hgrid, h, side="right") - 1, 0, hgrid.size - 2)
    w = (h - hgrid[lo]) / (hgrid[lo + 1] - hgrid[lo])
    j = np.broadcast_to(table.j, (*shape, hgrid.size))
    j_lo = np.take_along_axis(j, lo[..., None], axis=-1)[..., 0]
    j_hi = np.take_along_axis(j, (lo + 1)[..., None], axis=-1)[..., 0]
    return j_lo + w * (j_hi - j_lo), clipped
