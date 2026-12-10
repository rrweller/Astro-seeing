"""Shared calculations for the phase 1 experiments (spec #128 item 6, ticket #133, D118).

The notebooks on the CT call these and carry no formula of their own (D69 item 1):

- ``thinning``: hourly J(h) and C(h) thinned to 3-hourly and filled back
  (the cadence experiment, D59 item 3). Seeing is never interpolated.
- ``goodnights``: good Nights, clear Nights and nightly median seeing per site and
  year for a threshold set (RESEARCH §5's placeholder rule, D69 item 9).
- ``scores``: clear/cloudy 2×2 tables and their scores, and the site-to-site spread.
- ``bootstrap``: the difference of a statistic between two methods on the same Nights,
  with a 90 % paired block-bootstrap interval on the calibration's blocks (D68).

Bias, RMSE, the correlations and the IQR ratio are the calibration's scoring code
(ticket #120) and are not written here.
"""
