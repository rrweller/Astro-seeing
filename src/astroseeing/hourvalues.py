"""The hour-value rule both tracks share (D54 item 5 as amended, D58 item 6, D104).

An hour value is the median of a source's seeing samples in the window
[hh-0:30, hh+0:30) around hh:00, **taken in J** (each sample converted with the exact
500 nm zenith form of ``physics.optics``), kept with its sample count and quartiles. An
hour with fewer than ``MIN_SAMPLES`` samples has no hour value (``CONTEXT.md``, "Hour
value").

The forecast track's Paranal check (``forecast.paranal.hours``) and the historical
track's calibration matching (``calibration.matching``) both call these, so the window's
edges, the 10-sample rule and the median in J cannot drift apart between them.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence

import numpy as np

from astroseeing.physics.optics import j_from_seeing, seeing_arcsec

#: D54 item 5 and D58 item 6: an hour with fewer samples than this has no hour value.
MIN_SAMPLES = 10
#: The unit of every seeing value here: arcseconds at 500 nm and zenith.
SEEING_UNIT = "arcsec"
#: The window of hour hh:00, as recorded with results.
HOUR_WINDOW = "[hh-0:30, hh+0:30)"
HALF_HOUR = np.timedelta64(30, "m")


def quartiles_j(seeing: Sequence[float] | np.ndarray) -> tuple[float, float, float]:
    """Q1, the median and Q3 of seeing values (arcsec, 500 nm, zenith), taken in J and
    returned in J (m^(1/3)); see ``quartiles_in_j``."""
    values = np.asarray(seeing, np.float64)
    if values.ndim != 1 or values.size == 0 or not (np.isfinite(values) & (values >= 0)).all():
        raise ValueError(f"a median in J needs seeing values of zero or above, got {seeing!r}")
    q1, median, q3 = (float(q) for q in np.quantile(j_from_seeing(values), [0.25, 0.5, 0.75]))
    return q1, median, q3


def quartiles_in_j(seeing: Sequence[float] | np.ndarray) -> tuple[float, float, float]:
    """Q1, the median and Q3 of seeing values (arcsec, 500 nm, zenith), taken in J.

    The values are converted to J with the exact form of ``physics.optics``, the
    quartiles are numpy's default there (linear interpolation between order statistics,
    so the median of an even count is the mean of its two middle J's), and the results
    are converted back to seeing. Middle values 0.6 and 0.9″ give 0.760″, not 0.750″.
    """
    q1, median, q3 = (float(q) for q in seeing_arcsec(np.array(quartiles_j(seeing))))
    return q1, median, q3


def median_in_j(seeing: Sequence[float] | np.ndarray) -> float:
    """The median of seeing values, taken in J (see ``quartiles_in_j``)."""
    return quartiles_in_j(seeing)[1]


def hour_index(times: np.ndarray, hours: Sequence[dt.datetime]) -> np.ndarray:
    """The hour each sample belongs to: ``k`` when the time lies in
    [hours[k] - 0:30, hours[k] + 0:30), -1 when it lies in no hour's window. ``times``
    is ``datetime64[s]`` (UTC); ``hours`` are consecutive hh:00 UTC hours.

    So a sample at exactly hh-0:30 belongs to hh, and one at exactly hh+0:30 to the
    next hour.
    """
    first = np.datetime64(hours[0].astimezone(dt.UTC).replace(tzinfo=None), "s") - HALF_HOUR
    k = np.floor((times - first) / np.timedelta64(1, "h")).astype(np.int64)
    return np.where((k >= 0) & (k < len(hours)), k, -1)
