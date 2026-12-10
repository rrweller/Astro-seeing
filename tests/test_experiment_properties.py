"""Property tests for the experiment tools (ticket #133; AGENTS.md: every equation gets
known-answer and property tests)."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from astroseeing.calibration.matching import SitePosition, dark_hours, night_hours
from astroseeing.experiments.bootstrap import night_blocks
from astroseeing.experiments.goodnights import ThresholdSet, count_good_nights
from astroseeing.experiments.scores import ClearCloudyTable
from astroseeing.experiments.thinning import CloudSeries, JSeries, thin
from astroseeing.physics.optics import j_from_seeing
from astroseeing.solar.sun import SunTable

FRACTION = st.floats(0.0, 1.0, allow_nan=False)


@given(
    start=st.integers(0, 23),
    values=st.lists(FRACTION, min_size=1, max_size=40),
    offset=st.sampled_from([0, 1, 2]),
    fill=st.sampled_from(["linear", "nearest"]),
)
def test_thinning_keeps_kept_samples_and_stays_within_their_range(start, values, offset, fill):
    t = np.datetime64("2023-01-01T00:00", "s") + (start + np.arange(len(values))) * np.timedelta64(
        3600, "s"
    )
    v = np.array(values)
    out = thin(CloudSeries(t, v), offset=offset, fill=fill)
    kept = ((start + np.arange(v.size)) % 24) % 3 == offset
    np.testing.assert_array_equal(out.series.values[kept], v[kept])
    assert sum(out.counts.values()) == v.size
    if kept.any():
        lo, hi = v[kept].min(), v[kept].max()
        assert ((out.series.values >= lo - 1e-15) & (out.series.values <= hi + 1e-15)).all()
    else:
        assert np.isnan(out.series.values).all()


@given(st.tuples(*[st.integers(0, 30)] * 4))
def test_heidke_is_undefined_only_when_its_denominator_is_zero(abcd):
    a, b, c, d = abcd
    method = ["clear"] * (a + b) + ["cloudy"] * (c + d)
    observed = ["clear"] * a + ["cloudy"] * b + ["clear"] * c + ["cloudy"] * d
    s = ClearCloudyTable.from_labels(method, observed).scores()
    den = (a + c) * (c + d) + (a + b) * (b + d)
    assert (s["heidke"] is None) == (den == 0)
    if s["heidke"] is not None:
        assert -1.0 - 1e-12 <= s["heidke"] <= 1.0 + 1e-12
    if s["agreement"] is not None:
        assert 0.0 <= s["agreement"] <= 1.0


@given(
    st.lists(
        st.tuples(st.sampled_from(["P", "L", "T"]), st.integers(0, 3 * 365)),
        min_size=1,
        max_size=200,
    )
)
def test_blocks_partition_the_rows_and_never_cross_a_site_or_year(rows):
    sites = [s for s, _ in rows]
    ev = [dt.date(2021, 1, 1) + dt.timedelta(days=d) for _, d in rows]
    blocks = night_blocks(sites, ev)
    seen = np.concatenate([b.rows for b in blocks])
    assert sorted(seen.tolist()) == list(range(len(rows)))
    for b in blocks:
        assert {sites[i] for i in b.rows} == {b.site}
        assert {ev[i].year for i in b.rows} == {b.year}
        assert all(0 <= (ev[i] - b.first).days < 7 for i in b.rows)


PARANAL = SitePosition("Paranal", -24.6272, -70.4044)
NIGHT = dt.date(2023, 9, 20)


@pytest.fixture(scope="module")
def sun(ephemeris):
    eph, ts = ephemeris
    return SunTable.build(
        dt.datetime(2023, 9, 19, tzinfo=dt.UTC), dt.datetime(2023, 9, 23, tzinfo=dt.UTC), eph, ts
    )


@settings(max_examples=30, deadline=None)
@given(
    seeing=st.lists(st.floats(0.2, 3.0), min_size=24, max_size=24),
    cloud=st.lists(FRACTION, min_size=24, max_size=24),
)
def test_good_never_exceeds_clear_and_never_falls_as_thresholds_loosen(sun, seeing, cloud):
    hours = night_hours(NIGHT, PARANAL.lon_deg)
    assert len(dark_hours(PARANAL, NIGHT, sun)) > 2
    t = np.array([np.datetime64(h.replace(tzinfo=None), "s") for h in hours])
    sets = [ThresholdSet(e, c, n) for e in (0.6, 1.0, 1.4) for c in (0.1, 0.5) for n in (1, 3)]
    (night,) = count_good_nights(
        PARANAL,
        JSeries(t, j_from_seeing(np.array(seeing))),
        CloudSeries(t, np.array(cloud)),
        [NIGHT],
        threshold_sets=sets,
        sun=sun,
    ).nights
    for ts in sets:
        assert night.good_hours[ts] <= night.clear_dark_hours[ts]
        assert night.good[ts] <= night.clear[ts]
        looser = ThresholdSet(ts.seeing_arcsec + 0.4, ts.cloud, ts.good_hours)
        if looser in night.good_hours:
            assert night.good_hours[looser] >= night.good_hours[ts]
        wider = ThresholdSet(ts.seeing_arcsec, 0.5, ts.good_hours)
        assert night.good_hours[wider] >= night.good_hours[ts]
