"""The seeing calibration for the historical track (spec #108, D58, D68).

* :func:`site_model_series` (#118): the model's J at a site, computed the way the
  map computes it for a pixel (the product estimator), with the unit ground-layer
  series the fit needs.
"""

from astroseeing.calibration.site_series import (
    CN2_MODELS,
    ESTIMATORS,
    CellUse,
    SiteModelSeries,
    site_model_series,
)

__all__ = ["CN2_MODELS", "ESTIMATORS", "CellUse", "SiteModelSeries", "site_model_series"]
