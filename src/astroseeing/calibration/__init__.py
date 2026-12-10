"""The historical track's seeing calibration (spec #108, D58, D68).

- ``matching``: from a source's measured samples and a model J series to scored
  Nights, with every unscored hour counted with its reason (ticket #117, D104).
  Imported by name.
- ``site_series``: :func:`site_model_series`, the model's J at a site computed the
  way the map computes it for a pixel (the product estimator), with the unit
  ground-layer series the fit needs (ticket #118, D105), with cloud above the site's
  height, surface values at the same cells and a level subset (ticket #134, D117).
  Also exported here.
- ``w71``: :class:`W71Inputs` (instrument height and heat-flux sign, neither with a
  default) and the ``w71`` option's unit series, which :func:`site_model_series`
  computes per cell and blends when given them (ticket #135, D119). ``W71Inputs`` is
  exported here.
- ``split``: :func:`load_split`, the committed split file (``configs/
  calibration_split.yaml``): the role of any site-night and the file's SHA-256 (ticket
  #119, D106). Imported by name.
- ``fit``: :func:`fit_k` (stage 1), :func:`fit_ground_layer` (stage 2) and
  :func:`evaluate` (the bias at given numbers; how ``none`` is evaluated), each refusing
  any Night the split doesn't give to the fit set (ticket #119, D106). Imported by name.
- ``crossval``: :func:`cross_validate` (leave-one-site-out and leave-one-year-out
  inside the fit set) and :func:`recommend_ground_layer` (D59 item 5's rule; applies
  nothing) (ticket #120, D107). Imported by name.
- ``scoring``: :func:`calibrate` (frozen or fold numbers applied to a matched set),
  :func:`score_set` (every reported statistic), :func:`baseline_constants` and
  :func:`gate` (the seven or three gated checks) (ticket #120, D107). Imported by name.
- ``store``: tables written atomically and once, with provenance (ticket #120, D107).
- ``freeze``: the freeze file, written once from the fit results (ticket #120, D107).
- ``heldout``: :func:`held_out_run` behind its guards, and :func:`rehearse` (ticket
  #120, D107). Imported by name.
- ``report``: the Markdown tables of ``reports/calibration.md`` (ticket #120, D107).
"""

from astroseeing.calibration.site_series import (
    CN2_MODELS,
    ESTIMATORS,
    CellUse,
    SiteModelSeries,
    SurfaceValues,
    level_subset,
    site_model_series,
)
from astroseeing.calibration.w71 import W71Inputs

__all__ = [
    "CN2_MODELS",
    "ESTIMATORS",
    "CellUse",
    "SiteModelSeries",
    "SurfaceValues",
    "W71Inputs",
    "level_subset",
    "site_model_series",
]
