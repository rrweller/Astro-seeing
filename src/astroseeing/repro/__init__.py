"""Shared code for the paper reproductions (roadmap C9, D57, D66).

The four reproduction notebooks (Haslebacher, Priyatikanto, Bi, Osborn & Sarazin)
call this package on the CT:

* :func:`read_site`: a site's hourly z, T, u, v (and cc) from the ERA5 stores, in
  time order, checked, by the paper's site-value rule, with underground levels
  masked by the static orography (or not, as a variant), masked counts returned;
* :func:`site_stencil`: the grid points a rule would use at a site, read from the
  stores' coordinates only (the calibration's product estimator uses it);
* :func:`read_surface`: single-level values at one grid point from the area's
  single-level stores or the point-fetch stores, with the same hour checks (#134);
* rules :class:`Nearest`, :class:`Bilinear`, :class:`PriyatikantoCubic`;
* hour sets :func:`all_hours`, :func:`night_mask`, :func:`dark_time`,
  :func:`solar_time_window`;
* golden results: :func:`summary_statistics`, :class:`GoldenResult`,
  :func:`write_golden`, :func:`load_golden`, :func:`check_golden`, :func:`meets_target`.
"""

from astroseeing.repro.golden import (
    GoldenResult,
    check_golden,
    load_golden,
    meets_target,
    summary_statistics,
    write_golden,
)
from astroseeing.repro.hours import all_hours, dark_time, night_mask, solar_time_window
from astroseeing.repro.reader import (
    HourGrid,
    SiteColumns,
    SiteReadError,
    StoreRef,
    SurfaceSeries,
    read_site,
    read_surface,
    site_stencil,
)
from astroseeing.repro.rules import Bilinear, Nearest, PriyatikantoCubic

__all__ = [
    "Bilinear",
    "GoldenResult",
    "HourGrid",
    "Nearest",
    "PriyatikantoCubic",
    "SiteColumns",
    "SiteReadError",
    "StoreRef",
    "SurfaceSeries",
    "all_hours",
    "check_golden",
    "dark_time",
    "load_golden",
    "meets_target",
    "night_mask",
    "read_site",
    "read_surface",
    "site_stencil",
    "solar_time_window",
    "summary_statistics",
    "write_golden",
]
