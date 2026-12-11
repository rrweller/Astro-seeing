# Hourly against 3-hourly profiles: how many good nights change

Roadmap item K10e, ticket #140, spec #128 experiment 12. Decisions: D59 item 3, D69 item 9, D118, D124 (this run's choices). Notebook: `notebooks/exp_cadence.ipynb`. Numbers: `reports/exp_cadence.json`. Every table row: `reports/exp_cadence_tables.md`. Golden results: `tests/golden/exp_cadence.json`. Code: `astroseeing.experiments.cadence`.

**Sites without cloud fraction (Tibet's four Bi et al. sites and Timau) count "dark and good seeing"**: the cloud condition is left out, so their numbers are not good nights. They are marked so in every table and figure.

## In short

- **The question.** Phase 3's download is three times smaller if the profiles are 3-hourly instead of hourly. If we keep only 00, 03, …, 21 UTC and fill the hours between by linear interpolation of J (the turbulence integral) and C (cloud cover above the site), how many good nights a year change?
- **By the switch rule fixed before the run, the recommendation is hourly.** 223 of the 416 cases (13 sites × 2 turbulence models × 16 threshold sets) change by more than 3 nights a year or more than 5 %. The case furthest past its limit is **San Pedro Mártir, Osborn–Sarazin, ε₀ 0.8″ / c₀ 0.1 / N₀ 2: 297.6 good nights a year hourly, 282.6 3-hourly (−15.0 nights, −5.05 %)**, five times the 3-night limit.
- **All eight sites with cloud fraction fail; the five without pass.** At the six Chile sites the largest change is 4.2 to 9.2 nights a year (1.3–3.0 %), at San Pedro Mártir 14.5–15.0, at Mauna Kea 13N 10.5. Tibet and Timau ("dark and good seeing") change by at most 1.3 nights a year.
- **The change is almost all cloud, and almost all one way.** 270 of the 274 non-zero changes are losses. The clear-night fraction falls by up to 4.0 points (San Pedro Mártir); nightly median seeing hardly moves (at most 0.0014″ in the median of nightly medians; per Night the median change is 0.0004–0.003″).
- **Filling with the nearest sample instead of interpolating changes far less** (18 of 416 cases fail, the worst −5.0 nights a year at San Pedro Mártir, −2.0 %), and the other two offsets and the `nearest-surface` estimator fail like the headline.
- **Caveat that matters for gate 2:** without calibration the models' seeing is far better than measured (median 0.29–0.52″), so the seeing threshold hardly binds and these counts mostly test the cloud condition. See "What is uncertain".

## What was fixed before the run (D59 item 3, D69 item 9)

Quoted from D59 item 3:

> **Method:** keep 00, 03, …, 21 UTC and interpolate J(h) and C(h) linearly in time to the hours between. Seeing is never interpolated.
> Sensitivities: nearest sample, and the other two 3-hour offsets (01, 04, … and 02, 05, …).
> Chile's store ends at 11 UTC, so dark hours after 09 UTC take the nearest sample, counted.
> **Metric:** the change in good nights per year per site, over a grid of candidate thresholds: ε₀ 0.6, 0.8, 1.0 and 1.2″; c₀ 0.1 and 0.2; N₀ 2 or 4 good hours. None of these is a chosen threshold; the change in clear-night fraction and in nightly median seeing.
> **Switch rule:** recommend 3-hourly to gate 2 if |Δ good nights| is **≤ 5% and ≤ 3 nights a year** at every site for every threshold set. Otherwise recommend hourly. Gate 2 re-checks on the global pilot year (D55).

and from D69 item 9:

> **Good-night count for the cadence experiment:** an hour is good when it lies in dark time, C ≤ c₀ and seeing ≤ ε₀; a Night counts with at least 2 h of dark time and at least N₀ good hours (RESEARCH §5's placeholder). Stores without cloud fraction leave the cloud condition out and are labelled "dark and good seeing". Timau's every-4th-day counts are scaled to a year for the "≤ 3 nights" test.

Ticket #140 adds the `nearest-surface` estimator as a third sensitivity and both Cₙ² models with their published constants, no calibration.

**How the rule was applied (D124 item 6):** a case is a site, a Cₙ² model and a threshold set; it meets the rule when |Δ| ≤ 3 nights a year and |Δ| ≤ 5 % of its hourly count. The headline (product estimator, offset 0, linear fill) decides; the sensitivities are judged the same way and only reported. **The rule was not met: 223 of 416 cases fail, so the recommendation is hourly.**

## Data and method

| Area | Sites | Period | Stored hours | Cloud fraction | Nights counted per site | Stores |
|---|---|---|---|---|---|---|
| Chile | Paranal, La Silla, Cerro Tololo, Cerro Armazones, Cerro Tolar, Cerro Tolonchar | 2021–2025 | 23–11 UTC | yes | 1,825 | 60 pressure-level + static |
| Tibet | Ali, Daocheng, Muztagh-ata, Lenghu (Bi et al.'s four DIMM sites) | 2017-03 to 2020-12 | all | **no** | 1,401–1,402 | 92 + static |
| Timau | Timau | 2002–2021, every 4th day | all, days 1, 5, … 29 | **no** | 1,905 | 240 (37 levels) + static |
| TMT SPM | San Pedro Mártir | 2006–2007 | 02–14 UTC | yes | 729 | 24 + static |
| TMT MK | Mauna Kea 13N | 2006–2007 | 04–16 UTC | yes | 729 | 24 + static |

- **Sites** are the thirteen of `configs/terrain.yaml`, at the observatories' own positions (D121) and their committed GLO-30 heights (`configs/site_heights.yaml`; Paranal 2636.0 m, Cerro Tolonchar 4474.6 m, Ali 5046.6 m, Timau 1316.9 m).
- **J and C** come from the site model series (`calibration.site_model_series`): the `product` estimator (four cells read at the site's height and blended in J and in C), C with the code's default overlap rule, maximum-random (D6; K10d's winner, random, is not the default until K10g). J is above the observer, with no ground-layer term. Osborn–Sarazin takes its published constant 6.0, Tatarskii + HMNSP99 is as printed (D124 item 3).
- **Thinning** (`experiments.thinning`, `cadence.thin_site_series`): within each stored night window, the hours whose UTC hour is the offset modulo 3 are kept and the others filled by linear interpolation in time (or by the nearest kept sample). Hours before a window's first kept sample or after its last take the nearest sample and are counted. Seeing is computed from the filled J (500 nm, zenith, 0.98 λ/r₀). Thinning the site's J equals thinning each cell's J(h): every later step is linear in J (D124 item 1).
- **Nights counted** are the evenings whose every dark hour is stored (D124 item 4): 1 per area is dropped at the end of the period, and Timau's non-stored days (5,400) are not Nights of the store.
- **Good nights a year** = count / Nights counted × 365.25, at every site (D124 item 5): this is the "scaled to a full year" the ticket asks for Timau, applied the same way to Tibet's part first year and to all others.
- One process, 55.6 minutes on the CT (the final run; a first run before the review gave the same numbers). No CDS request, no measurement, no calibration. Nothing was written under `/data`.

## Good nights a year, headline

Per site and Cₙ² model, the threshold set with the largest change. Every one of the 416 rows is in `reports/exp_cadence_tables.md`.

| Site | Count | Model | Worst set ε₀/c₀/N₀ | Hourly /yr | 3-hourly /yr | Δ /yr | Δ % | Sets failing |
|---|---|---|---|---|---|---|---|---|
| paranal | good nights | osborn_sarazin | 0.6″/0.1/2 | 329.0 | 323.8 | -5.20 | -1.6 | 9 of 16 |
| paranal | good nights | tatarskii_hmnsp99 | 0.6″/0.1/2 | 334.2 | 329.4 | -4.80 | -1.4 | 8 of 16 |
| la_silla | good nights | osborn_sarazin | 0.8″/0.1/4 | 299.4 | 293.2 | -6.20 | -2.1 | 14 of 16 |
| la_silla | good nights | tatarskii_hmnsp99 | 0.6″/0.1/4 | 301.8 | 295.6 | -6.20 | -2.1 | 16 of 16 |
| cerro_tololo | good nights | osborn_sarazin | 0.8″/0.1/2 | 306.8 | 299.6 | -7.20 | -2.3 | 12 of 16 |
| cerro_tololo | good nights | tatarskii_hmnsp99 | 0.6″/0.1/2 | 310.2 | 303.0 | -7.20 | -2.3 | 12 of 16 |
| cerro_armazones | good nights | osborn_sarazin | 0.8″/0.1/2 | 329.6 | 325.2 | -4.40 | -1.3 | 12 of 16 |
| cerro_armazones | good nights | tatarskii_hmnsp99 | 0.6″/0.1/2 | 329.8 | 325.6 | -4.20 | -1.3 | 12 of 16 |
| cerro_tolar | good nights | osborn_sarazin | 0.6″/0.1/4 | 284.2 | 276.6 | -7.61 | -2.7 | 16 of 16 |
| cerro_tolar | good nights | tatarskii_hmnsp99 | 0.6″/0.1/4 | 286.2 | 278.6 | -7.61 | -2.7 | 16 of 16 |
| cerro_tolonchar | good nights | osborn_sarazin | 0.8″/0.1/2 | 310.0 | 300.8 | -9.21 | -3.0 | 16 of 16 |
| cerro_tolonchar | good nights | tatarskii_hmnsp99 | 0.6″/0.1/2 | 310.2 | 301.0 | -9.21 | -3.0 | 16 of 16 |
| san_pedro_martir | good nights | osborn_sarazin | 0.8″/0.1/2 | 297.6 | 282.6 | -15.03 | -5.1 | 16 of 16 |
| san_pedro_martir | good nights | tatarskii_hmnsp99 | 0.6″/0.1/2 | 299.6 | 285.1 | -14.53 | -4.8 | 16 of 16 |
| mauna_kea_13n | good nights | osborn_sarazin | 0.8″/0.2/2 | 294.1 | 283.6 | -10.52 | -3.6 | 16 of 16 |
| mauna_kea_13n | good nights | tatarskii_hmnsp99 | 0.6″/0.2/2 | 294.1 | 283.6 | -10.52 | -3.6 | 16 of 16 |
| ali | dark and good seeing | osborn_sarazin | 0.6″/0.1/4 | 352.0 | 351.4 | -0.52 | -0.1 | 0 of 16 |
| ali | dark and good seeing | tatarskii_hmnsp99 | 0.6″/0.1/2 | 365.2 | 365.2 | +0.00 | +0.0 | 0 of 16 |
| daocheng | dark and good seeing | osborn_sarazin | 0.6″/0.1/2 | 327.5 | 326.2 | -1.30 | -0.4 | 0 of 16 |
| daocheng | dark and good seeing | tatarskii_hmnsp99 | 0.6″/0.1/2 | 365.2 | 365.2 | +0.00 | +0.0 | 0 of 16 |
| muztagh_ata | dark and good seeing | osborn_sarazin | 0.6″/0.1/2 | 361.3 | 361.1 | -0.26 | -0.1 | 0 of 16 |
| muztagh_ata | dark and good seeing | tatarskii_hmnsp99 | 0.6″/0.1/2 | 365.2 | 365.2 | +0.00 | +0.0 | 0 of 16 |
| lenghu | dark and good seeing | osborn_sarazin | 0.6″/0.1/4 | 363.2 | 362.9 | -0.26 | -0.1 | 0 of 16 |
| lenghu | dark and good seeing | tatarskii_hmnsp99 | 0.6″/0.1/2 | 365.2 | 365.2 | +0.00 | +0.0 | 0 of 16 |
| timau | dark and good seeing | osborn_sarazin | 0.6″/0.1/4 | 361.4 | 360.5 | -0.96 | -0.3 | 0 of 16 |
| timau | dark and good seeing | tatarskii_hmnsp99 | 0.6″/0.1/2 | 365.2 | 365.2 | +0.00 | +0.0 | 0 of 16 |

![Largest change per site, model and comparison](figures/exp_cadence_max_change.png)

![Every headline case against the switch rule's band](figures/exp_cadence_band.png)

## The verdict, with the case that decides it

- **Cases:** 416; **failing:** 223; **met:** no; **recommend:** hourly.
- **Deciding case** (largest ratio of |Δ| to its nearer limit): San Pedro Mártir, Osborn–Sarazin, ε₀ 0.8″ / c₀ 0.1 / N₀ 2: hourly 297.6, 3-hourly 282.6 nights a year, Δ −15.03 (−5.05 %); ratio 5.01 (15.03 / 3).
- **Largest change in nights:** the same case. **Largest change in percent:** the same case (−5.05 %).
- Sites by failing cases (of 32: 16 sets × 2 models): Cerro Tolar, Cerro Tolonchar, San Pedro Mártir and Mauna Kea 13N 32; La Silla 30; Cerro Tololo and Cerro Armazones 24; Paranal 17; Ali, Daocheng, Muztagh-ata, Lenghu and Timau ("dark and good seeing") 0.

## Clear-night fraction and nightly median seeing

Clear-night fraction (Nights with ≥ N₀ clear dark hours / Nights), hourly → 3-hourly. It does not depend on the Cₙ² model or ε₀. Tibet and Timau have no cloud fraction and no clear nights.

| Site | c₀ 0.1, N₀ 2 | c₀ 0.1, N₀ 4 | c₀ 0.2, N₀ 2 | c₀ 0.2, N₀ 4 |
|---|---|---|---|---|
| paranal | 0.915 → 0.902 | 0.872 → 0.862 | 0.934 → 0.927 | 0.907 → 0.900 |
| la_silla | 0.872 → 0.858 | 0.826 → 0.809 | 0.904 → 0.890 | 0.864 → 0.855 |
| cerro_tololo | 0.850 → 0.831 | 0.793 → 0.779 | 0.883 → 0.868 | 0.836 → 0.830 |
| cerro_armazones | 0.903 → 0.892 | 0.862 → 0.852 | 0.925 → 0.918 | 0.899 → 0.889 |
| cerro_tolar | 0.839 → 0.819 | 0.784 → 0.763 | 0.878 → 0.862 | 0.829 → 0.816 |
| cerro_tolonchar | 0.849 → 0.824 | 0.795 → 0.782 | 0.886 → 0.869 | 0.843 → 0.830 |
| san_pedro_martir | 0.820 → 0.781 | 0.746 → 0.723 | 0.879 → 0.852 | 0.808 → 0.797 |
| mauna_kea_13n | 0.742 → 0.717 | 0.690 → 0.669 | 0.805 → 0.776 | 0.748 → 0.734 |

Largest change: San Pedro Mártir at c₀ 0.1, N₀ 2, −3.98 points.

Nightly median seeing (the median of the nightly medians, taken in J; arcsec), hourly → 3-hourly, and the paired per-Night change:

| Site | Count | Model | Hourly | 3-hourly | Δ | Per Night median abs Δ | Per Night max abs Δ |
|---|---|---|---|---|---|---|---|
| paranal | good nights | osborn_sarazin | 0.347 | 0.348 | +0.0012 | 0.0018 | 0.023 |
| paranal | good nights | tatarskii_hmnsp99 | 0.445 | 0.445 | +0.0002 | 0.0005 | 0.007 |
| la_silla | good nights | osborn_sarazin | 0.404 | 0.404 | +0.0005 | 0.0022 | 0.034 |
| la_silla | good nights | tatarskii_hmnsp99 | 0.462 | 0.463 | +0.0001 | 0.0007 | 0.013 |
| cerro_tololo | good nights | osborn_sarazin | 0.419 | 0.419 | -0.0004 | 0.0023 | 0.058 |
| cerro_tololo | good nights | tatarskii_hmnsp99 | 0.480 | 0.480 | -0.0001 | 0.0007 | 0.070 |
| cerro_armazones | good nights | osborn_sarazin | 0.341 | 0.342 | +0.0014 | 0.0018 | 0.031 |
| cerro_armazones | good nights | tatarskii_hmnsp99 | 0.424 | 0.425 | +0.0001 | 0.0005 | 0.007 |
| cerro_tolar | good nights | osborn_sarazin | 0.344 | 0.345 | +0.0010 | 0.0016 | 0.020 |
| cerro_tolar | good nights | tatarskii_hmnsp99 | 0.461 | 0.461 | +0.0000 | 0.0005 | 0.006 |
| cerro_tolonchar | good nights | osborn_sarazin | 0.314 | 0.314 | -0.0001 | 0.0018 | 0.039 |
| cerro_tolonchar | good nights | tatarskii_hmnsp99 | 0.371 | 0.371 | -0.0005 | 0.0006 | 0.009 |
| san_pedro_martir | good nights | osborn_sarazin | 0.319 | 0.319 | +0.0003 | 0.0030 | 0.059 |
| san_pedro_martir | good nights | tatarskii_hmnsp99 | 0.425 | 0.425 | +0.0002 | 0.0008 | 0.014 |
| mauna_kea_13n | good nights | osborn_sarazin | 0.286 | 0.287 | +0.0009 | 0.0023 | 0.029 |
| mauna_kea_13n | good nights | tatarskii_hmnsp99 | 0.383 | 0.383 | -0.0002 | 0.0006 | 0.009 |
| ali | dark and good seeing | osborn_sarazin | 0.325 | 0.327 | +0.0011 | 0.0021 | 0.064 |
| ali | dark and good seeing | tatarskii_hmnsp99 | 0.336 | 0.336 | -0.0002 | 0.0007 | 0.008 |
| daocheng | dark and good seeing | osborn_sarazin | 0.373 | 0.373 | -0.0000 | 0.0025 | 0.031 |
| daocheng | dark and good seeing | tatarskii_hmnsp99 | 0.362 | 0.362 | -0.0005 | 0.0007 | 0.010 |
| muztagh_ata | dark and good seeing | osborn_sarazin | 0.353 | 0.352 | -0.0005 | 0.0031 | 0.069 |
| muztagh_ata | dark and good seeing | tatarskii_hmnsp99 | 0.359 | 0.359 | -0.0004 | 0.0011 | 0.015 |
| lenghu | dark and good seeing | osborn_sarazin | 0.340 | 0.340 | -0.0002 | 0.0019 | 0.050 |
| lenghu | dark and good seeing | tatarskii_hmnsp99 | 0.379 | 0.378 | -0.0002 | 0.0006 | 0.010 |
| timau | dark and good seeing | osborn_sarazin | 0.380 | 0.381 | +0.0003 | 0.0020 | 0.028 |
| timau | dark and good seeing | tatarskii_hmnsp99 | 0.518 | 0.518 | -0.0001 | 0.0004 | 0.005 |

## The three sensitivities

Each judged by the same rule over the same 416 cases; none decides.

| Comparison | Failing | Deciding case | Hourly /yr | Δ /yr | Δ % | Largest clear-fraction change | Largest median-seeing change |
|---|---|---|---|---|---|---|---|
| **headline** (product, offset 0, linear) | **223** | San Pedro Mártir, O–S, 0.8″/0.1/2 | 297.6 | −15.03 | −5.05 | −3.98 points (SPM) | +0.0014″ (Armazones, O–S) |
| nearest sample (offset 0) | 18 | San Pedro Mártir, O–S, 0.6″/0.1/4 | 254.0 | −5.01 | −1.97 | −0.82 points (SPM) | −0.0058″ (Muztagh-ata [dark and good seeing], O–S) |
| offset 1 (01, 04, … UTC) | 226 | San Pedro Mártir, O–S, 0.6″/0.1/2 | 284.1 | −11.52 | −4.06 | −2.74 points (SPM) | +0.0023″ (Lenghu [dark and good seeing], O–S) |
| offset 2 (02, 05, … UTC) | 231 | Mauna Kea 13N, O–S, 0.6″/0.1/4 | 251.0 | −12.53 | −4.99 | −3.43 points (MK) | +0.0012″ (Lenghu [dark and good seeing], O–S) |
| `nearest-surface` estimator (offset 0, linear) | 239 | Mauna Kea 13N, O–S, 0.8″/0.1/2 | 191.4 | −19.04 | −9.95 | −5.21 points (MK) | −0.0036″ (MK, O–S) |

The `nearest-surface` comparison is hourly against 3-hourly, both from the nearest cell's own model ground; its larger change at Mauna Kea comes with lower hourly counts (more cloud above the cell's 0.2–1.5 km ground than above the 4 km summit).

## Hours filled by the nearest sample at the ends of stored night windows

Dark hours of the counted Nights that took the nearest kept sample because they lie before a window's first or after its last kept sample (headline, offset 0). These are site-hours, summed over the area's sites:

| Area | Before the first kept sample | After the last | Dark hours in all |
|---|---|---|---|
| Chile (windows 23–11 UTC; 10 and 11 UTC after 09) | 0 | 1,443 (1.4 %) | 100,850 |
| TMT SPM (02–14 UTC) | 0 | 146 | 6,519 |
| TMT MK (04–16 UTC; 04 and 05 UTC before 06) | 52 | 0 | 6,735 |
| Tibet (one continuous window) | 0 | 3 | 48,521 |
| Timau (each stored day 00–23 UTC) | 0 | 0 | 18,175 |

Over every stored hour (not only dark ones), offset 0 fills 1,825 Chile hours before the first kept sample (23 UTC) and 3,652 after the last (10 and 11 UTC). The per-site, per-comparison counts (offsets 1 and 2 shift them, e.g. offset 1 fills 23 and 00 UTC at Chile) are in the notebook and the JSON. One stored Chile hour (the last, 2025-12-31 23 UTC) has no kept sample in its window and stays NaN; it is no dark hour of a counted Night. C's own thinning (`cloud_fill_counts` in the JSON) has the same counts as J's at every site: no kept C value was NaN (`nan_from_kept` 0), and the same one Chile hour has no kept sample. The per-thinning log lines are in `logs/exp_cadence.log` on the CT (288 warnings, all that one hour).

## Masked levels and clipped cells

Counted in the site model series (product, Osborn–Sarazin; notebook for all): levels at or below a cell's model ground are masked (Paranal 648,097 of 2,753,608 level-hours; Ali 1,886,581 of 3,903,168). The site's height lies below a cell's model ground, so the observer is put on that ground, at La Silla only (2 of 4 cells). Unstable layers (Osborn–Sarazin's `zero` rule) fired in 0.02–1.2 % of layers. No cloud fraction was below 0 or above 1.

## What is uncertain

- **The seeing condition hardly binds.** Without calibration the models' median seeing is 0.29–0.52″ (Osborn–Sarazin with 6.0, Tatarskii + HMNSP99 as printed), well below measured medians (the ESO Paranal DIMM rows give yearly medians of 0.68–0.73″ for 2021–2025, `reports/eso_2021_2025.md`). So nearly every clear dark hour is also a good-seeing hour, and the changes measured here are mostly changes in the cloud condition. With a calibrated K (calibration stage 1, #122), more Nights sit near the seeing threshold, and the 3-hourly fill could change more of them, or fewer. Gate 2's re-check on the global pilot year should use the calibrated model. Tibet's and Timau's "dark and good seeing" counts (352–365 a year) say the same: at these seeing levels almost every dark Night passes.
- **Why interpolation loses clear nights is a reading, not a test.** Linear interpolation of C spreads cloud at a kept hour into the two neighbouring hours as partial cover, which at c₀ 0.1–0.2 often turns clear hours cloudy, while cloud at an unkept hour disappears. The losses (270 of 274 non-zero changes), the small change with the nearest-sample fill and the near-zero change at the sites without cloud fraction are all consistent with that, but it was not measured hour by hour.
- **The nearest-sample fill is a sensitivity, not a candidate.** D59 fixed linear interpolation as the method; whether a nearest-sample (or other) fill of C would pass the rule is a question for gate 2, not answered here. With it, 18 cases still fail.
- **The cloud is ERA5's own cloud fraction with the maximum-random rule** (D6's default; K10d found random closer to ERA5's total cloud). Neither is checked against the sky here.
- **The TMT boxes cover two years and 729 Nights each**, so their counts move in steps of 0.5 nights a year; one Night is 0.2 % of a site's year at Chile, 0.14 % at TMT.
- **Tibet and Timau have identical counts at both c₀** (no cloud condition), so 80 of the 416 cases repeat others; they are kept so every site has the same 32 cases, and they change no verdict.
- **Tibet's period starts in March 2017**, so per-Night scaling weights March–December slightly more than January–February (four of each against three). Its changes are below 1.3 nights a year in every case, so this does not touch the verdict.
- **No interval** is given: the switch rule is on point values, as D59 fixed it.
- **Δ % is undefined** when hourly has no good night; it never happened here (hourly counts are 191–365 a year).

## The recommendation (for gate 2)

By the rule fixed before the run: **hourly.** The rule is not met: 223 of 416 cases change by more than 3 nights or 5 %, all of them at the eight sites with cloud fraction, decided by San Pedro Mártir (−15.0 nights a year, −5.05 %). Gate 2 re-checks on the global pilot year (D55), ideally with a calibrated model, and may also ask whether a different fill of C (the nearest sample changed far less) would make 3-hourly acceptable. That would be a new rule for Riley, not this experiment's.

## The call the held-out run (#126) uses

"The hourly K applied to 3-hourly input" is `astroseeing.experiments.cadence.thin_site_series(series, offset=0, fill="linear")` on the site model series, then K applied to the thinned J as to the hourly J (K multiplies J, so the order does not matter).

## Provenance

- **Commit:** `6d87014394208deab0ec88a6c0286d1b70aba172` (clean: True); run 2026-12-11T17:07:53+00:00 on `astro-seeing`. Later commits on the branch change only this report and `docs/decisions.md`.
- **Settings hash** (SHA-256 of the canonical settings, `experiment_settings()`): `7f325d9af61a3c4b9f9b0ec3dfdbb0f399e53523b1de6f3536bdc9c1b4f3a70c`.
- **Software:** python 3.13.15, astroseeing 0.1.0, numpy 2.5.3, scipy 1.18.1, xarray 2026.7.0, zarr 3.4.0, numcodecs 0.16.5, eccodes 2.48.0, cfgrib 0.9.15.1, skyfield 1.54, cdsapi 0.7.7, ecmwf-datastores-client 0.5.3, eccodes-library 2.49.0.
- **Inputs:** 445 stores. Every one has a successful ingest row in the manifest whose content hash equals the store's own (`manifest_sha256_equal`).

| Store | Content SHA-256 | Manifest ingest id | Request id |
|---|---|---|---|
| `era5/pl/chile/2021-01.zarr` | `f50996b2fd94be0eae043f124d2efe17ce0f9db230dba1132875c294d9a0f508` | 75 | 255 |
| `era5/pl/chile/2021-02.zarr` | `766de859b9f59c078b60ed3c003385f96183e7717b903955af2bb35d2a17b65b` | 76 | 256 |
| `era5/pl/chile/2021-03.zarr` | `0874ec11e43d8308af4aae85478168efe3e036e2951e1fe1964a339ec88d09c6` | 77 | 257 |
| `era5/pl/chile/2021-04.zarr` | `c0f8899c76bdd2c621e0f1d845d70b34e5d39360ba9115f9aff2c8bcb3b0b47e` | 78 | 258 |
| `era5/pl/chile/2021-05.zarr` | `7fad1225aaba171af2c4cc545f0946e4a09042df9c07092f6da484b9d83abddc` | 79 | 259 |
| `era5/pl/chile/2021-06.zarr` | `17dccb858c9699e9f81df4cf520bf93f013bebfa99cb41d0170fb9f8d9c6a1e0` | 80 | 260 |
| `era5/pl/chile/2021-07.zarr` | `d5b67f74d6441b5d5e3a0e80f454a5ae378d8ca1cde9a37d08b301f4442603ba` | 81 | 261 |
| `era5/pl/chile/2021-08.zarr` | `af7b35f7ecad68d3161416260c4f2b64911e8f967e5396ce0ed01213b525cf05` | 82 | 262 |
| `era5/pl/chile/2021-09.zarr` | `2880d5d46a7c38275a76bff55daa52f40d7b95f6e2f21debea9cc4f85fdaf3f2` | 83 | 263 |
| `era5/pl/chile/2021-10.zarr` | `dc35f742da255b3f821d5bb985f73f7e88a5bfe971b73cfd2cee57ecd35669ec` | 84 | 264 |
| `era5/pl/chile/2021-11.zarr` | `64fd87cef6b8ec5141c3c9611638d0a10993b55bb0dbe7952dbd62e5771cd4d8` | 85 | 265 |
| `era5/pl/chile/2021-12.zarr` | `16e68907e2476feda523b1261afd0c5945b72ff6bc246b1b86a792ff313649fd` | 86 | 266 |
| `era5/pl/chile/2022-01.zarr` | `2a18a73b4ad397d5bc718523035ee3f15e92f5e4262877443c508f986975c18e` | 87 | 267 |
| `era5/pl/chile/2022-02.zarr` | `5f9cbda6281229c432edabed537bdeb9805b2e744c75d964e2218b2cdc0b7923` | 88 | 268 |
| `era5/pl/chile/2022-03.zarr` | `e56558a99813b5ca50c7514df1ad75815a90b43b03d322a9906c6fb1d2bf553e` | 89 | 269 |
| `era5/pl/chile/2022-04.zarr` | `4a1f4962a57b6570bc91f1d7c5681302e37616df504c29faed520ba9bedf9604` | 90 | 270 |
| `era5/pl/chile/2022-05.zarr` | `86933f74e4b5b6a29e07587069afdb04081bc336146b6ac84ca97ea5cb935cba` | 91 | 271 |
| `era5/pl/chile/2022-06.zarr` | `7bf9082043f9953fed5eb090ae033faa028c77c9d470eb3627412fb7c2e5019b` | 92 | 272 |
| `era5/pl/chile/2022-07.zarr` | `65da012c2b7ad8f91f513134cde31b125ba0c06142b6cca38a4044646c23896c` | 93 | 273 |
| `era5/pl/chile/2022-08.zarr` | `29fd42619d01bc8e0669ac20835d7ef679f200637c786ea4d0038ba3bc2e1746` | 94 | 274 |
| `era5/pl/chile/2022-09.zarr` | `bec913c7f9a7cd572bf6df893fc69987249e740eb5a8ef72c111598ac253f6a1` | 95 | 275 |
| `era5/pl/chile/2022-10.zarr` | `4ae3f9f54b29dfd06aac1e5fc0673f75cae06846be94e6aa19e9c034a022386b` | 96 | 276 |
| `era5/pl/chile/2022-11.zarr` | `b4785f5b7015a845257e58176245204bcda17c2a7e1c65af21a970fbc27d849e` | 97 | 277 |
| `era5/pl/chile/2022-12.zarr` | `5d9150eaba9b226810fbca6321fd214f3988359bad450b7dd9adf47982f2ce41` | 98 | 278 |
| `era5/pl/chile/2023-01.zarr` | `3c089029d057d49236099d190c900ecb0d594288b63f745dd51b0d3b6c17bfdb` | 99 | 279 |
| `era5/pl/chile/2023-02.zarr` | `2a79654b5cf2019f0bac9580427ae5a405d5c021bcb1261747f8b5beb012a988` | 100 | 280 |
| `era5/pl/chile/2023-03.zarr` | `e4122ae12ecec038ae7963c4cd40eff54956bd1bff1a06af56e5a90d2f1fdcdb` | 101 | 281 |
| `era5/pl/chile/2023-04.zarr` | `b3c78115ebec387e32749adc8977e357aec8bb0563c4a36d7c42e91fec715d6a` | 102 | 282 |
| `era5/pl/chile/2023-05.zarr` | `cb873038b9c8ccc5530bec130582060ad007d72a54ba316f88cf00d8a5e3f3e7` | 103 | 283 |
| `era5/pl/chile/2023-06.zarr` | `e20da3f207c292cd22f7fa83d432544408564a90dea1d8077ca3f25041da3b25` | 104 | 284 |
| `era5/pl/chile/2023-07.zarr` | `588bb1eb77e08b1b31957205739ff834137d9a687ba7aebba87e6a8bdecf4656` | 105 | 285 |
| `era5/pl/chile/2023-08.zarr` | `08c5355d6aff839f0f1f5e92cff3ea4657ecc958fee90d0e7888700244f8275c` | 106 | 286 |
| `era5/pl/chile/2023-09.zarr` | `77704be6b4e368c642bbdc57e14703b24de99fefcbc4a5033b219bf86fe975ca` | 107 | 287 |
| `era5/pl/chile/2023-10.zarr` | `e7621a529e371f3315972171cf528815c3fa8eeb3a9f31723f1105e4c4bc55d3` | 108 | 288 |
| `era5/pl/chile/2023-11.zarr` | `0d6c079cafe1045970901ada8dc5b48fde49b5b81ff3a16e93886661a1fe2071` | 109 | 289 |
| `era5/pl/chile/2023-12.zarr` | `4663181f3b43b200353522bb8c4ff47a3d28c48306920c369730806839527283` | 110 | 290 |
| `era5/pl/chile/2024-01.zarr` | `74d223963b086ddbf81c8864f8822e7f37c22cd1d13278c172e5046b0210f074` | 111 | 291 |
| `era5/pl/chile/2024-02.zarr` | `83379f0e54f4a9ada2e69f732bbcdafe5d8a9d5773c6c5e47db344cfafbc98a9` | 112 | 292 |
| `era5/pl/chile/2024-03.zarr` | `623b484ad66833e5c4f8f155579f0eb53ee54d2a3902e32800de7b5c9db07e4c` | 113 | 293 |
| `era5/pl/chile/2024-04.zarr` | `35630561427473d830aab25f30f6a726dd5bde98f96dfb6f7f2dc9cc77578e0f` | 114 | 294 |
| `era5/pl/chile/2024-05.zarr` | `2db9c4b4aff34f468bdd17e82395da9814ab646c288a6610c3c6a4bb50f1d959` | 115 | 295 |
| `era5/pl/chile/2024-06.zarr` | `3d600c2cdd3cf96d8f63d01c236b620e59fb539d4d849446d3b28ee5f3d501b7` | 116 | 296 |
| `era5/pl/chile/2024-07.zarr` | `c506e043a5dd2cbc54c79bdcb5d54a3998110e2d18a725a11d7ef55cf9cfc9aa` | 117 | 297 |
| `era5/pl/chile/2024-08.zarr` | `ce50f96924cb2c5686319af148b975b3f42b24e3e1cd7437ab2a9fc17ba8fb30` | 118 | 298 |
| `era5/pl/chile/2024-09.zarr` | `d66830d9412cc789a0303516832ca2f25f0cdd04df1ebe64ca83e6441b8cb15d` | 119 | 299 |
| `era5/pl/chile/2024-10.zarr` | `d1b091ecfd72a0796a1a672800f4144acfb5379e5bcb3f2c778bca366008bc02` | 120 | 300 |
| `era5/pl/chile/2024-11.zarr` | `89953366bd68d377ea38f54bd36cdb6f17de5483e911e6a266080ddff65dbdb4` | 121 | 301 |
| `era5/pl/chile/2024-12.zarr` | `09983006069e07f8b12960915a5b3ad87e7e6fc07efee2057075cfc91e42fd16` | 122 | 302 |
| `era5/pl/chile/2025-01.zarr` | `f30d726d25e0e0243c5dbfc2c40d9d5cc51a9a12e93bb3a29f9d140fecac9223` | 123 | 303 |
| `era5/pl/chile/2025-02.zarr` | `548e5718f90ff85e6b65bea61f10f39fb495e2a6490a64e88919cdf2471e9e1b` | 124 | 304 |
| `era5/pl/chile/2025-03.zarr` | `978680bd961003bdbe55ed2106ec490e643b39d3b0a72abf1a6b13c45fa90220` | 125 | 305 |
| `era5/pl/chile/2025-04.zarr` | `3f2d2be09ec81e49bd922cf4e878458beb49a6151021909f19aa516d21bd1117` | 126 | 306 |
| `era5/pl/chile/2025-05.zarr` | `a9ff96f5c14c2c7b9c1aef51b92e7527cf66abb0111c1798970b91bc86d83153` | 127 | 307 |
| `era5/pl/chile/2025-06.zarr` | `e37c9d3d6ef7a21e1fc6eb9d4fed2171ec803a682938eab25e19d715d66e5597` | 128 | 308 |
| `era5/pl/chile/2025-07.zarr` | `19153421eee511dfe5029d6795c4caaa114452f90e6aac23adc91407a1192acb` | 129 | 309 |
| `era5/pl/chile/2025-08.zarr` | `235bc201d779ebd39d22422ffeb552090cb6d9ed86a446f65054d431589c97d2` | 130 | 310 |
| `era5/pl/chile/2025-09.zarr` | `3562cac3d0a99241addac234b49de986153f28d4e24e558efa663d0d460071d5` | 131 | 311 |
| `era5/pl/chile/2025-10.zarr` | `380ef9203cb455dc7e90c637cbd9c5d008c27da4aad1cfac9d6b05bd8815c5a4` | 132 | 312 |
| `era5/pl/chile/2025-11.zarr` | `eb118bb523f384064c23e960793fce75ea291b7aa67ea1f2201bb1eb12187b6c` | 133 | 313 |
| `era5/pl/chile/2025-12.zarr` | `ce4b9855988ce89d27103360d12dab972768f3be8bace23465d7f76158bcc6ed` | 134 | 314 |
| `era5/static/chile/2023-01-01.zarr` | `0620e539664b32c2510ed23af211cf08c1644e0e266e1c1c7af3403c9fd006c6` | 70 | 250 |
| `era5/pl/tmt_spm/2006-01.zarr` | `6def02febd2b53b281702b398b83ab16846dcec72d31e4b67b7be7d19d077637` | 581 | 701 |
| `era5/pl/tmt_spm/2006-02.zarr` | `7b88c410da20e5f425d0e2733742e80af8b5195ce31e1a07e43aaa38477dd0bf` | 582 | 702 |
| `era5/pl/tmt_spm/2006-03.zarr` | `f3d87158593f5ab376141a6ba45592460f2db1908365149b2ba346743bd1f33b` | 583 | 703 |
| `era5/pl/tmt_spm/2006-04.zarr` | `c5ccb80e551ab1e41b1a9c04ce5fc685536d1429f2f0c611c4a529acefc0647e` | 584 | 704 |
| `era5/pl/tmt_spm/2006-05.zarr` | `c2b1052f81e6400dabc9584a399b46c1e8fd70eac0cec56889be4c33d436e96b` | 585 | 705 |
| `era5/pl/tmt_spm/2006-06.zarr` | `ccd45a25a76627b9cea5d3c2fbe8fb9a2317e1ab12d8e55d62f6a5a86518bf52` | 586 | 706 |
| `era5/pl/tmt_spm/2006-07.zarr` | `57ce323197de338c60f8932e94c7726e23b541d5d3e6709b42c37a86ebea01a2` | 587 | 707 |
| `era5/pl/tmt_spm/2006-08.zarr` | `df612fcbf6dd73fa722292c499ad8e5e057d4123c3a96f583172092c8d1af57b` | 588 | 708 |
| `era5/pl/tmt_spm/2006-09.zarr` | `3af79c75a90ec065e1addb256dfe61bea6499ab15744e8f13695f18c22232432` | 589 | 709 |
| `era5/pl/tmt_spm/2006-10.zarr` | `16b6774342683412ff6052cb84e620e1941742988b05465c73639cc74a73b414` | 590 | 710 |
| `era5/pl/tmt_spm/2006-11.zarr` | `e7e7dffe20ba2464414ac4eec7a61435ae86150930065bc93b8b5179e0684917` | 591 | 711 |
| `era5/pl/tmt_spm/2006-12.zarr` | `12367c2dc311e87ea76a5f28d95fd56cde920ebaab0dfb482ab678e37ff3832b` | 592 | 712 |
| `era5/pl/tmt_spm/2007-01.zarr` | `4c30faae4f14337bfbfb62dafd412828aad13e0887839eb1b9f6c40973bc10e7` | 593 | 713 |
| `era5/pl/tmt_spm/2007-02.zarr` | `4897d83bffa51d0dfd1c452520212d9129451558585f60032261df8d665a2bf4` | 594 | 714 |
| `era5/pl/tmt_spm/2007-03.zarr` | `222ba9dcc942433836a4312a01644ee3a1ef53da7df6ebdb837a89c8548c1174` | 595 | 715 |
| `era5/pl/tmt_spm/2007-04.zarr` | `afd09d1f83fec53229d1b8dde22b1ce8ec5ab13c7d75066fde0c8886841b2451` | 596 | 716 |
| `era5/pl/tmt_spm/2007-05.zarr` | `07fdc5b7c4d951102bfb5b100c16ae5d2566a720d77a85fc0146600046b8aac4` | 597 | 717 |
| `era5/pl/tmt_spm/2007-06.zarr` | `aa552779d9d0fbfd02b31357a72c287813030ff34e772a759411c55395ab996c` | 598 | 718 |
| `era5/pl/tmt_spm/2007-07.zarr` | `f4824dcbdc0d751e5f9fa59f27b77e12069a8c0381fc8a3bbb980512319a3121` | 599 | 719 |
| `era5/pl/tmt_spm/2007-08.zarr` | `9849023a6822d3306b2c4c7d0aa7493d7649e87692c2de1e12e07f8604e575b4` | 600 | 720 |
| `era5/pl/tmt_spm/2007-09.zarr` | `5bd3265ecca5e5db4da9d9d30f8d2b1e8848bb9016ff3779f9d8d78302829896` | 601 | 721 |
| `era5/pl/tmt_spm/2007-10.zarr` | `b990b346ea625f29b01b3392ec92e39a96ec10b712ef4c11fd26adcfc37bd3b5` | 602 | 722 |
| `era5/pl/tmt_spm/2007-11.zarr` | `05f10d0343d4b2bcc89a3aa4773e6d740ace78249ce5277996f745f8c97109e0` | 603 | 723 |
| `era5/pl/tmt_spm/2007-12.zarr` | `db102704d67aff770e7b8898328fd3ff4e1410ad7c0d90d7034ccfbdcebb8bdf` | 604 | 724 |
| `era5/static/tmt_spm/2023-01-01.zarr` | `b79d82c4f1e4493be59ddbc360f6b230ec839db0db3a1c1e099c9befec46c9b6` | 629 | 749 |
| `era5/pl/tmt_mauna_kea/2006-01.zarr` | `aade47936dddeb643478eb1021c8b60954883b75c468b6c1b9c2063784941110` | 630 | 750 |
| `era5/pl/tmt_mauna_kea/2006-02.zarr` | `3b998dc60c1ff804f221f6febc65a887f3f6ffed07cdde62ba3c8dde458a39a5` | 631 | 751 |
| `era5/pl/tmt_mauna_kea/2006-03.zarr` | `0aa8992cc8a56aa6d9bbe0cc3eb190bf8ed338f668c88c51ee46591115c22d11` | 632 | 752 |
| `era5/pl/tmt_mauna_kea/2006-04.zarr` | `df8e1361acda2173a97eced2ed3ca841471d08a0cd413bc66631cca08ca0b388` | 633 | 753 |
| `era5/pl/tmt_mauna_kea/2006-05.zarr` | `7bea04cb1f3225ef6e0181893f5be047b3a162274927dc5604c4d5268eb59215` | 634 | 754 |
| `era5/pl/tmt_mauna_kea/2006-06.zarr` | `ef3f8cf908d4237eee23ee86f185d1a8e248f085f336d6f7c848b91aefa47cd7` | 635 | 755 |
| `era5/pl/tmt_mauna_kea/2006-07.zarr` | `d8e26f7fa105696014e325a45d3cc7811ce5ce2b1a2d979d6e0b224c385999e8` | 636 | 756 |
| `era5/pl/tmt_mauna_kea/2006-08.zarr` | `c02f79cbe2a6adb68d5b50a7462d682492b8caa88c1b4a0f02814c69f9360b20` | 637 | 757 |
| `era5/pl/tmt_mauna_kea/2006-09.zarr` | `a744ba5249ecb54e764b51acafda5d25344f6d21bde3546b6178d6d5b826bee8` | 638 | 758 |
| `era5/pl/tmt_mauna_kea/2006-10.zarr` | `0e6546e5311b3c910813090658f8f3cb2ef50c1117e92109fdf4d748fd52c432` | 639 | 759 |
| `era5/pl/tmt_mauna_kea/2006-11.zarr` | `594669a09ccaa1645de2538eb603d2399be0b8194e27d1734e92c451bbef1160` | 640 | 760 |
| `era5/pl/tmt_mauna_kea/2006-12.zarr` | `df4137a637ff49a974de9efaf799cfdcae207d9870d223a9b87016560228f05e` | 641 | 761 |
| `era5/pl/tmt_mauna_kea/2007-01.zarr` | `5b6d06b2d5e6f55dbc54ba267af155e97d503eb4def8b2598d4fda42891cc7f7` | 642 | 762 |
| `era5/pl/tmt_mauna_kea/2007-02.zarr` | `b8e72cec2ddab307a1ebf1dd8af91ba72fce9c041807073021f582a67711c3da` | 643 | 763 |
| `era5/pl/tmt_mauna_kea/2007-03.zarr` | `cafe6b2b60326c46c47c2eb74e9f394c0d4823f4646288faf8c5f1d51e1437eb` | 644 | 764 |
| `era5/pl/tmt_mauna_kea/2007-04.zarr` | `719b24f37ff2dd7a29e8e73e7d89e258b8c3e56475d2e02dfbe1917cbf3c08dd` | 645 | 765 |
| `era5/pl/tmt_mauna_kea/2007-05.zarr` | `c030ba45f1047b8b34568ab9b21b720223d33031e9a9cb37bc04827d7555d347` | 646 | 766 |
| `era5/pl/tmt_mauna_kea/2007-06.zarr` | `7ccfe9003e85ea7c83835838f47c566a40a7c70f4bc34504cfc7ee64c4bd7fdc` | 647 | 767 |
| `era5/pl/tmt_mauna_kea/2007-07.zarr` | `8ff60d537b6e0455b140b33f5fc8ff6833abbe7dc1c16c9337beff79286ddc05` | 648 | 768 |
| `era5/pl/tmt_mauna_kea/2007-08.zarr` | `ad86fa253e43af0a30817a3a03ea05cfc2682ff06ef475821c6be0269d7987b7` | 649 | 769 |
| `era5/pl/tmt_mauna_kea/2007-09.zarr` | `18e341594d904d9abb8712dfe64071f1aa7202740741f9d788dde2cc66b8adb2` | 650 | 770 |
| `era5/pl/tmt_mauna_kea/2007-10.zarr` | `fb0a075ce37ec8a8bc069f2be6d890f24cc31fd4ad4749c101c06dc85f0d6d51` | 651 | 771 |
| `era5/pl/tmt_mauna_kea/2007-11.zarr` | `75ed93925f397ee897cbdd066c42c4f1f03fb1766e84471cfc9cb652c1ae9e30` | 652 | 772 |
| `era5/pl/tmt_mauna_kea/2007-12.zarr` | `1e6dd482da24a5695efb3a4ef62e145a2fe54dab1cb9fab071e0bef6d4358c3a` | 653 | 773 |
| `era5/static/tmt_mauna_kea/2023-01-01.zarr` | `8e31f18a296f3b35f934475aa1bdb3192be8cffa979c545ea6baceab0796213f` | 678 | 798 |
| `era5/pl/tibet/2017-03-01_2017-03-16.zarr` | `e47d1f118a3796dfdd80909348012577a7ffc4cd312407a0351470a81e3f33a5` | 375 | 555 |
| `era5/pl/tibet/2017-03-17_2017-03-31.zarr` | `6a7365d3d5cb6e94524ea63c398c08ed01de5784068550e7ea24011bb4025958` | 376 | 556 |
| `era5/pl/tibet/2017-04-01_2017-04-15.zarr` | `d10c6a7c55dc853a1f82e8deb60f37b6a3bdd44c0d622013bc6e422c6159a512` | 377 | 557 |
| `era5/pl/tibet/2017-04-16_2017-04-30.zarr` | `74f8de4f148c62c953ddee3c0df1deccd59dbf86784483ef982dc7aa2dbd3c8b` | 378 | 558 |
| `era5/pl/tibet/2017-05-01_2017-05-16.zarr` | `f3b5ad7a3b4200ac652f36181e4e935adbde39040e71663e9968ae94e3855eca` | 379 | 559 |
| `era5/pl/tibet/2017-05-17_2017-05-31.zarr` | `db62b6777f004d12b0b1e52eb87200b31faee2c878dca81b361bb4586ac589e6` | 380 | 560 |
| `era5/pl/tibet/2017-06-01_2017-06-15.zarr` | `1e9d04e5c67d86738ffa743e6141d7a908f992d71a5b2d0561652c332554dd72` | 381 | 561 |
| `era5/pl/tibet/2017-06-16_2017-06-30.zarr` | `bc5b4e1d2bd7bf3ce1e940ec0b7b52280613d66657f43ba1997a2ef3a76e13b5` | 382 | 562 |
| `era5/pl/tibet/2017-07-01_2017-07-16.zarr` | `acf6e730c0a5d1c0fdc52757e5fbc6420df9e7f58cb513c065029a2b55566787` | 383 | 563 |
| `era5/pl/tibet/2017-07-17_2017-07-31.zarr` | `1293a66681a78995fd7157f9df66b3dd6fda4fe8aaffc909e3007aaad5437219` | 384 | 564 |
| `era5/pl/tibet/2017-08-01_2017-08-16.zarr` | `34de5797ef9d2a38936e68f2e192fc790851d316e881676ef7e4ac1d6435f0fa` | 385 | 565 |
| `era5/pl/tibet/2017-08-17_2017-08-31.zarr` | `67aa73be92d5e4dad5f6bc485870859fd8667e36902b72fbe7e32fc8888b7980` | 386 | 566 |
| `era5/pl/tibet/2017-09-01_2017-09-15.zarr` | `52c42593cb3e86941f37416ddc3d0724cb3e2673c5521cf88af4b8292b6d6cf1` | 387 | 567 |
| `era5/pl/tibet/2017-09-16_2017-09-30.zarr` | `d0a38c4bf1433b96ca78bbfcc419a132596800f721332c4efc6d514bad71c10c` | 388 | 568 |
| `era5/pl/tibet/2017-10-01_2017-10-16.zarr` | `478e53d3c0c1c0e6fc5383abcd33ec041bec3f1a5ffd2ef707a14702dabaa1ff` | 389 | 569 |
| `era5/pl/tibet/2017-10-17_2017-10-31.zarr` | `2989d09dfa7e1686d5c79243a8c90d72e1f0ffa4bc5f3f26c8256bc5a492299f` | 390 | 570 |
| `era5/pl/tibet/2017-11-01_2017-11-15.zarr` | `5206cd9da43030c36cad3512daa84d7c5bde24f20a2e5e1a2cc06cdac6a6958d` | 391 | 571 |
| `era5/pl/tibet/2017-11-16_2017-11-30.zarr` | `cc31183f410018aae8254881bdcf024394c37e1d7db5cd4b23bf30a29021ab00` | 392 | 572 |
| `era5/pl/tibet/2017-12-01_2017-12-16.zarr` | `d716cc27d0f6b48acd85b1ba5f58a3a1440c6f7640e4e56a353b83223291732b` | 393 | 573 |
| `era5/pl/tibet/2017-12-17_2017-12-31.zarr` | `8658a4b2988448d346f716acfac9dcb31756be43126698d531444aa446e33e1d` | 394 | 574 |
| `era5/pl/tibet/2018-01-01_2018-01-16.zarr` | `c29223970725139b3d0815b0c1a979a48ee74da29566a1ebec870c29982a25e8` | 395 | 575 |
| `era5/pl/tibet/2018-01-17_2018-01-31.zarr` | `8affd04704f08e1db0008448488f819e04ba896ceb7ad8c654a3d6edbc8c1ff9` | 396 | 576 |
| `era5/pl/tibet/2018-02-01_2018-02-14.zarr` | `2f1459d6df22b5efef072300969db8d43b8b8697db1fc3fecb1ac311dda2c703` | 397 | 577 |
| `era5/pl/tibet/2018-02-15_2018-02-28.zarr` | `e95526f9bf8e8ff3b8de7688f73600729042a14b2bf42de6693efe588c63adc7` | 398 | 578 |
| `era5/pl/tibet/2018-03-01_2018-03-16.zarr` | `39c5fe08c7cb9a1c0b8b69429cb44f0b147ca09e1fd75d2825867eb5bd5892ab` | 399 | 579 |
| `era5/pl/tibet/2018-03-17_2018-03-31.zarr` | `eb624cb7716a06ff70fa0358377713ce9b155c200d7d47e1b947f31b7a841480` | 400 | 580 |
| `era5/pl/tibet/2018-04-01_2018-04-15.zarr` | `be58ae9ce757188e866de8585c10f37eb915c86a85ea5bc63eda628fb6936bc7` | 401 | 581 |
| `era5/pl/tibet/2018-04-16_2018-04-30.zarr` | `d56eba34457e0cc2856470fdf831756ae7c2eb6c3a7c82189b193b610b1f3c32` | 402 | 582 |
| `era5/pl/tibet/2018-05-01_2018-05-16.zarr` | `b130c4cd650686fac8d50843b0b206804bc1dfb98d82a1302db657ade6f7635d` | 403 | 583 |
| `era5/pl/tibet/2018-05-17_2018-05-31.zarr` | `ba92d689b1313cf798334357e90ada28f2b56ad38117693f8c8280f5a937f5f7` | 404 | 584 |
| `era5/pl/tibet/2018-06-01_2018-06-15.zarr` | `30f3ef7ffba9bdc64de1f3a50a5a3581f233cdc7059988a7929d788596a74c62` | 405 | 585 |
| `era5/pl/tibet/2018-06-16_2018-06-30.zarr` | `5fc6fcf313fa4f50a47ad9148f2be55d8444d6e66659cbc715480b560dc5af45` | 406 | 586 |
| `era5/pl/tibet/2018-07-01_2018-07-16.zarr` | `a9601b5ae7b725046dc71d9610e5c7873bc77173dd45766fdd8f02ce620ccbec` | 407 | 587 |
| `era5/pl/tibet/2018-07-17_2018-07-31.zarr` | `805a4ec3ec1258d8b870d220e3d8782ff405b6c19f12f12af212fa9f8c193200` | 408 | 588 |
| `era5/pl/tibet/2018-08-01_2018-08-16.zarr` | `a2e78d9572225a4d4545e54b2eb4462ccab34e22032089ec5bee0ab6f0494630` | 409 | 589 |
| `era5/pl/tibet/2018-08-17_2018-08-31.zarr` | `65991b858cd743393b63ae36c856483fe4a8d67bd9485309f1ba75872a129c37` | 410 | 590 |
| `era5/pl/tibet/2018-09-01_2018-09-15.zarr` | `679009c29581fd8decbfe6fc0ac033bbd32867398e604c1aad0dd0dc55c8def3` | 411 | 591 |
| `era5/pl/tibet/2018-09-16_2018-09-30.zarr` | `9638a30f7f9ffbfd43fdc361b070d71888b93173c22b8830ede7be7072b50589` | 412 | 592 |
| `era5/pl/tibet/2018-10-01_2018-10-16.zarr` | `3363aebdd495943b67506309d1a4c30d9cca54dfe99d31a635785c4a78351ea4` | 413 | 593 |
| `era5/pl/tibet/2018-10-17_2018-10-31.zarr` | `bc03d6548d0e7ec1f70715ae215a00406c2bfc799baa351cf5bc9dba5a584c88` | 414 | 594 |
| `era5/pl/tibet/2018-11-01_2018-11-15.zarr` | `5488f3a090c5b095d7e29391117449349f9a69758e08ee8047d0b22cbe3c2c11` | 415 | 595 |
| `era5/pl/tibet/2018-11-16_2018-11-30.zarr` | `c1129058101b0dd293df04995a8ca3243a299854e23e50f0f1ed165ed69ff33d` | 416 | 596 |
| `era5/pl/tibet/2018-12-01_2018-12-16.zarr` | `86c283b01729807a72d785110f11da6b99bad84d66b4e8022a2e7c194516b6f1` | 417 | 597 |
| `era5/pl/tibet/2018-12-17_2018-12-31.zarr` | `efc134ec6e853de9798e02acc79bd29f685d801e7325889125b77ab26453eab1` | 418 | 598 |
| `era5/pl/tibet/2019-01-01_2019-01-16.zarr` | `8f17d4b4ae798f046cc3c6bac9172c214c84f37ed6be6c43d2b4a58bf12c3105` | 419 | 599 |
| `era5/pl/tibet/2019-01-17_2019-01-31.zarr` | `29e6f61abc5c5f8e8b823aa90d2b5da4aac31dbf4cb99ad558cd1028c6e826f9` | 420 | 600 |
| `era5/pl/tibet/2019-02-01_2019-02-14.zarr` | `362226b2f8499b596f472a2c0b0bff7b25fd8fe321957a0b0f0ccb0b1aaead1c` | 421 | 601 |
| `era5/pl/tibet/2019-02-15_2019-02-28.zarr` | `5f71b3d3080d2ef3558e363efd8158fb51796630aa1058f16056422364eac9c8` | 422 | 602 |
| `era5/pl/tibet/2019-03-01_2019-03-16.zarr` | `fd91e51716f753dcb2136c3444b14372bc254263ea460d018a8633f219da0e40` | 423 | 603 |
| `era5/pl/tibet/2019-03-17_2019-03-31.zarr` | `565c39285db473dd7e890c12d1cbf3a711dc0317312e293b71d452055d646350` | 424 | 604 |
| `era5/pl/tibet/2019-04-01_2019-04-15.zarr` | `11ccedc156e7dbb34858f219b9f39aaacb2b570d5c1aa27d91182faf10406db6` | 425 | 605 |
| `era5/pl/tibet/2019-04-16_2019-04-30.zarr` | `d34eb0a0d7547be8df7bab945389fe399577e622f6d6ad117d87a67c5306a200` | 470 | 606 |
| `era5/pl/tibet/2019-05-01_2019-05-16.zarr` | `a77878e37e71417b680ef125cd2b83a4a579dff482e0f8d0a9f7e628654acfc2` | 471 | 607 |
| `era5/pl/tibet/2019-05-17_2019-05-31.zarr` | `2c05f8352d29a086c1379e34f6652dc49f7f0c0d7043fe0df3c4c411453d7b1b` | 472 | 608 |
| `era5/pl/tibet/2019-06-01_2019-06-15.zarr` | `e77e7b6178ace217d18ded023449d9d489ba59cd399258ce62ebe7987932edba` | 426 | 609 |
| `era5/pl/tibet/2019-06-16_2019-06-30.zarr` | `9949fae92e133149789969f045e5c78fd692c95dd099b285ae8be7e1351e00d2` | 427 | 610 |
| `era5/pl/tibet/2019-07-01_2019-07-16.zarr` | `e9df6bb2c59b79b202798c518cb1bfc37284228aa4d0298db21c6ff975556b32` | 428 | 611 |
| `era5/pl/tibet/2019-07-17_2019-07-31.zarr` | `e6351fdb301c4e207c1f2cd141a3d59fca41301d59e9091efaabcf596d46dc0c` | 429 | 612 |
| `era5/pl/tibet/2019-08-01_2019-08-16.zarr` | `3ca7aca3a353e2017be22cdc485feaaa4bfc7c399aabf4299699583264e786af` | 430 | 613 |
| `era5/pl/tibet/2019-08-17_2019-08-31.zarr` | `aa67704e1cd9c512f1cd0ce722950ba720414c62b69f853f55dd9181087be9ad` | 431 | 614 |
| `era5/pl/tibet/2019-09-01_2019-09-15.zarr` | `6a83deb6be86b8b11d43dbfa35005c029de2785203332cdeb64383cc0724e1a5` | 432 | 615 |
| `era5/pl/tibet/2019-09-16_2019-09-30.zarr` | `3f5afb55be6537688a801ad96dbb7ffb7c0f7aa754bebbcbbefe809f1d7c5498` | 433 | 616 |
| `era5/pl/tibet/2019-10-01_2019-10-16.zarr` | `88197ac00620bcf3537bb0099d304b5e2720447e2674103c41d4635a5b59c0e6` | 434 | 617 |
| `era5/pl/tibet/2019-10-17_2019-10-31.zarr` | `09ddfed75910e384e9b7094f0e835a1f811d74a575ffe2756a1f07a77dac3b7c` | 435 | 618 |
| `era5/pl/tibet/2019-11-01_2019-11-15.zarr` | `5db722ceb6dc815bea984d070cb6a2c0d00502d51d9d1a3ec8d665121142690c` | 436 | 619 |
| `era5/pl/tibet/2019-11-16_2019-11-30.zarr` | `d3069c6c7f3ef1a4bbcae17609e836bbf3e7918f27464b9431236e3bae96b216` | 437 | 620 |
| `era5/pl/tibet/2019-12-01_2019-12-16.zarr` | `a5441d2594f06206b5100605226c34181944f166e7b5b780d405d254c2084c35` | 438 | 621 |
| `era5/pl/tibet/2019-12-17_2019-12-31.zarr` | `68e462cdf3a8d0541729587c29a4be413d3fdaeefce236ed937f42cd85d2e7a3` | 439 | 622 |
| `era5/pl/tibet/2020-01-01_2020-01-16.zarr` | `f16a31b6dd6a21d8e5fece938078059d114dcbd5fac6a2a06c719351ba479147` | 440 | 623 |
| `era5/pl/tibet/2020-01-17_2020-01-31.zarr` | `2b153a7a2fbc3a9aaa25d1ffcc4fc73d7c88c05edf5a7ff2fbcfb7bd7ebe408a` | 441 | 624 |
| `era5/pl/tibet/2020-02-01_2020-02-15.zarr` | `1ca020b0813e3df6c209180cc28fbc86e5bc46fe80a58bbd2051c9e0a1c7708f` | 442 | 625 |
| `era5/pl/tibet/2020-02-16_2020-02-29.zarr` | `14cfef222a5bd8bdeca9e7f486e33bb3e730970377e3645f6c23b56239544bd1` | 443 | 626 |
| `era5/pl/tibet/2020-03-01_2020-03-16.zarr` | `f325a56a84d7e78dfdcc4302b3d874eb0ea75912efb58a53f091007f85d459c5` | 444 | 627 |
| `era5/pl/tibet/2020-03-17_2020-03-31.zarr` | `d5d2e730956b6ed2392495d7b0576c1b9e20e4868668e0ed999bb9b069ccce05` | 445 | 628 |
| `era5/pl/tibet/2020-04-01_2020-04-15.zarr` | `77593d88a92f30b74ac98deaf82c53eb6abd21cf731a35cfafad337e61bf6763` | 446 | 629 |
| `era5/pl/tibet/2020-04-16_2020-04-30.zarr` | `74fb20b416a3a0e25a6f1f516219260b699a7570a71ace6cb6568492a28ec9f7` | 447 | 630 |
| `era5/pl/tibet/2020-05-01_2020-05-16.zarr` | `ac6b8f17adee2a82f545c87751c5271235ef5b6f046b0a3137ef53b92acf2617` | 448 | 631 |
| `era5/pl/tibet/2020-05-17_2020-05-31.zarr` | `e233a497bef2c13a1d53670e85ede867c944774aafc67d273aabf8ba67efd259` | 449 | 632 |
| `era5/pl/tibet/2020-06-01_2020-06-15.zarr` | `10f03031bf156fd1550d7ef0efe5d92f310aa9d2fa54762888c0b4bfb6b81a9c` | 450 | 633 |
| `era5/pl/tibet/2020-06-16_2020-06-30.zarr` | `c5ef85de195931391580d2e637c78aa05d9d48be9668de1ac74a9e077a5c5886` | 451 | 634 |
| `era5/pl/tibet/2020-07-01_2020-07-16.zarr` | `b578dc2744c66d09a8d9562c38d4e2f17cf996bc2fe4cc9957d289e53d575fa4` | 452 | 635 |
| `era5/pl/tibet/2020-07-17_2020-07-31.zarr` | `c754bff85ddab3f4c75ac68aa22d589ce13c7b58b1456bba9b17cf2255f9b903` | 453 | 636 |
| `era5/pl/tibet/2020-08-01_2020-08-16.zarr` | `b2fde7fbf8e607f727ba7e13ece68ed107cd781d3f006272dbddb87251a36704` | 454 | 637 |
| `era5/pl/tibet/2020-08-17_2020-08-31.zarr` | `9c09c9a004ff0dcaced07109d192d92cde22397e5f9917c62bd751cea4aa6695` | 455 | 638 |
| `era5/pl/tibet/2020-09-01_2020-09-15.zarr` | `607859eb7fd4669e77aca98a4f5aa36756f4bc209b90900163216f6ff7f56fde` | 456 | 639 |
| `era5/pl/tibet/2020-09-16_2020-09-30.zarr` | `6e9b564870668508930ea35641b0ea1dfd7c9369b00eb7d0b363278749e41663` | 457 | 640 |
| `era5/pl/tibet/2020-10-01_2020-10-16.zarr` | `51f4cae8a570a9e34d1dba817e8d4f74422c718bbb17078be92537ed0ffd6c2c` | 458 | 641 |
| `era5/pl/tibet/2020-10-17_2020-10-31.zarr` | `2cbb1579b812742fbf666b31ce171ddeea2a104c94ca108b6d7f9747604d55f5` | 459 | 642 |
| `era5/pl/tibet/2020-11-01_2020-11-15.zarr` | `63e0d7463d616123b95b1764f0cb9578ae7a0e527ea1c39b355c9ee2e1c82016` | 460 | 643 |
| `era5/pl/tibet/2020-11-16_2020-11-30.zarr` | `b8a23e159c890878fa311a8871504483b296f5bcbbdc4bb7138242641d76e581` | 461 | 644 |
| `era5/pl/tibet/2020-12-01_2020-12-16.zarr` | `f7dd77dbfc6c3ec2d19a7ef028d8d584f31dc7ded74e0b06dfe1c3efe2f4a714` | 462 | 645 |
| `era5/pl/tibet/2020-12-17_2020-12-31.zarr` | `485ba4a6f26366850abba1d8af5469ade3cb5c6ab57d885e7590fe53b22be8b9` | 463 | 646 |
| `era5/static/tibet/2023-01-01.zarr` | `0d69c89e60f926168daf9fc3d9132b1d5959e841f1e146254f2dc8d7d2e322de` | 71 | 251 |
| `era5/pl/timau@every4d/2002-01-01_2002-01-29.zarr` | `ec6dad57a9b13395fc6a81c510b391841e7a1e2d7b9856ebf1154fe6d3f4f1c8` | 135 | 315 |
| `era5/pl/timau@every4d/2002-02-01_2002-02-25.zarr` | `ffd98e55f5c6b780facbc8a6d75535cec2df3b67146ef223c017b9b097f955e7` | 136 | 316 |
| `era5/pl/timau@every4d/2002-03-01_2002-03-29.zarr` | `afba34eb158d4330ae2e99440f9f37a4d04528973af649f3c98e00503a6b803e` | 137 | 317 |
| `era5/pl/timau@every4d/2002-04-01_2002-04-29.zarr` | `7095dd8bd10476430c520cc758c4ab7824a68572a5a150371ff32e29cc77789b` | 138 | 318 |
| `era5/pl/timau@every4d/2002-05-01_2002-05-29.zarr` | `1e83e19555509520b02cc5fe6c84e1dbee14f9e2c966153cc002bfd7294235c7` | 139 | 319 |
| `era5/pl/timau@every4d/2002-06-01_2002-06-29.zarr` | `441c1c1ed7deb2a6103de190afa8c18778b17ce943c06ed2d11df79de1954dff` | 140 | 320 |
| `era5/pl/timau@every4d/2002-07-01_2002-07-29.zarr` | `099dd46f52df6bc8203c87ed0c2123318d8549c4d69b4ae9749f5c222b4ede6d` | 141 | 321 |
| `era5/pl/timau@every4d/2002-08-01_2002-08-29.zarr` | `fad63e6aaf603c3f9445c7e2d6fdfb174f49966173252cebcdf040e44eed7156` | 142 | 322 |
| `era5/pl/timau@every4d/2002-09-01_2002-09-29.zarr` | `0b6838578517a55c41eddc676f79eeb9615a0d4ea947f85609e15b5901d88ab9` | 143 | 323 |
| `era5/pl/timau@every4d/2002-10-01_2002-10-29.zarr` | `4edd16048267d677e03d5434deeb02c09c1cb1f967cd274333308d56b22c424d` | 144 | 324 |
| `era5/pl/timau@every4d/2002-11-01_2002-11-29.zarr` | `6858b82e39a57b126be46dc264c7bdd375e2f9cc3c0e15ec36ed1a398a75d66c` | 145 | 325 |
| `era5/pl/timau@every4d/2002-12-01_2002-12-29.zarr` | `806612fe8d691a645271cd702c13782665420a62f5a2cd5ebf42592dbd593978` | 146 | 326 |
| `era5/pl/timau@every4d/2003-01-01_2003-01-29.zarr` | `640edbbdf5c6cc65ca1114d3271cf967841ec97003ab462e8bb876653838a85b` | 147 | 327 |
| `era5/pl/timau@every4d/2003-02-01_2003-02-25.zarr` | `c1f47b4f4d509c2e559ad579f4be53990ed497e05885e031a63d4084b9b0f931` | 148 | 328 |
| `era5/pl/timau@every4d/2003-03-01_2003-03-29.zarr` | `ca4fc3ede5be80eb8e7efa7faf08c081bcfa685616a89edaabf5dc7c60739945` | 149 | 329 |
| `era5/pl/timau@every4d/2003-04-01_2003-04-29.zarr` | `6330a31056312190f1ee4a2ae2fb969c4c0ac7858ab2702bc90c98846b5fba11` | 150 | 330 |
| `era5/pl/timau@every4d/2003-05-01_2003-05-29.zarr` | `2e261538f3e6ad6c4a6bb12fcaaf6738156dc8d3690e0ef55eaf05e5b2897b27` | 151 | 331 |
| `era5/pl/timau@every4d/2003-06-01_2003-06-29.zarr` | `c969fa4ea38d01633620f665545dc35c5e0c5c53dfb827decab24ebaf4d1d32f` | 152 | 332 |
| `era5/pl/timau@every4d/2003-07-01_2003-07-29.zarr` | `eb7a2ac2df9e000a172d0665d6195bef630e3d875ea0a8a82b71cb39e2916377` | 153 | 333 |
| `era5/pl/timau@every4d/2003-08-01_2003-08-29.zarr` | `92c4b22a7b034bfbd0e8078a985985ae40d4f341750def2d5d6e87605cd0e095` | 154 | 334 |
| `era5/pl/timau@every4d/2003-09-01_2003-09-29.zarr` | `533c7a8ec93e16cb1b638f705679ce85f1025b889c96ffa574c65f5de29af795` | 155 | 335 |
| `era5/pl/timau@every4d/2003-10-01_2003-10-29.zarr` | `55f2570d09f7d57d99443af126105d8e4ecfd74eaf1ed8703b2cf2846c4c4a4a` | 156 | 336 |
| `era5/pl/timau@every4d/2003-11-01_2003-11-29.zarr` | `2a9eaf8632617cfd82d10c19837682ca638a8bd45d4b652484020566c5d84cc2` | 157 | 337 |
| `era5/pl/timau@every4d/2003-12-01_2003-12-29.zarr` | `b1c679526aae230792953958c2868fe80c9820d6e09b348b578da1db54292019` | 158 | 338 |
| `era5/pl/timau@every4d/2004-01-01_2004-01-29.zarr` | `b98f10a3736639ff272ed42f0ae7ac4b5dca711f751d58f5d37df9b3ffecf891` | 159 | 339 |
| `era5/pl/timau@every4d/2004-02-01_2004-02-29.zarr` | `56bdafd772c72a40556ad0cfd6773268959b302486bb8717e926947eee5e5da0` | 160 | 340 |
| `era5/pl/timau@every4d/2004-03-01_2004-03-29.zarr` | `12bca5ac3981bacaed5db75a155cbf27b40670faf8e22ef3a35cca8563ea92ec` | 161 | 341 |
| `era5/pl/timau@every4d/2004-04-01_2004-04-29.zarr` | `4628059fb2ba180604d653a6105fcae1f6e7f4c7e5c132edf481d3601fa3b558` | 162 | 342 |
| `era5/pl/timau@every4d/2004-05-01_2004-05-29.zarr` | `a41e6cca97452aec1e937fd23490e3cb24c08ed47a1d22a5887a9150f0006f4d` | 163 | 343 |
| `era5/pl/timau@every4d/2004-06-01_2004-06-29.zarr` | `ef679b9d720495286253b421e31862dad7bb00088552a7360139eb9a74539f7a` | 164 | 344 |
| `era5/pl/timau@every4d/2004-07-01_2004-07-29.zarr` | `ad44ab533b29ddddfcd636f407efe66d5cb8d51ed937f509d6776038cd1f5713` | 165 | 345 |
| `era5/pl/timau@every4d/2004-08-01_2004-08-29.zarr` | `2cb493fa2a636f9f172a402e041d82283cc059ff64dfab84b8588c4c537df3c3` | 166 | 346 |
| `era5/pl/timau@every4d/2004-09-01_2004-09-29.zarr` | `28ae64336671b86abe36e9597a3f17af7c3d4e88680ecd5cba49186090554d98` | 167 | 347 |
| `era5/pl/timau@every4d/2004-10-01_2004-10-29.zarr` | `ccd70c9e8b3d41a26eee0859b533d28f3810c536628e23c8fa729badcc987f39` | 168 | 348 |
| `era5/pl/timau@every4d/2004-11-01_2004-11-29.zarr` | `982c5d4cabc24069a22ffa285f7e3ee8653bdc31e4483c34fa96cf093f40ed9f` | 169 | 349 |
| `era5/pl/timau@every4d/2004-12-01_2004-12-29.zarr` | `da18150ce75de361bfddf65ac077b60d774f7746edc11b074a51c40a91814dca` | 170 | 350 |
| `era5/pl/timau@every4d/2005-01-01_2005-01-29.zarr` | `30c6ad5ac8124f57db4dafd67cba0829fae4155a240046952fc35f65a70cf46b` | 171 | 351 |
| `era5/pl/timau@every4d/2005-02-01_2005-02-25.zarr` | `61136e0d9c1dc653ff09e7f6017715138d6e81ec04d80f792eab0ff476c4124d` | 172 | 352 |
| `era5/pl/timau@every4d/2005-03-01_2005-03-29.zarr` | `1f5a04e72e1e72f51fa81b5363826ae7c95cd226c28ce830103debe7fe64d01c` | 173 | 353 |
| `era5/pl/timau@every4d/2005-04-01_2005-04-29.zarr` | `8dec6e7c5aec8eb1fc433437f3036f3cc2821af152a710cef07ed6f438014927` | 174 | 354 |
| `era5/pl/timau@every4d/2005-05-01_2005-05-29.zarr` | `e85d0182d550d96dc3f9c821a4f39153a5753685945a7029b5c02f1a061ee708` | 175 | 355 |
| `era5/pl/timau@every4d/2005-06-01_2005-06-29.zarr` | `81f4de36652e57dfd0305fe44814dddc22a2f3f7e60aedeb30aec973ec119a81` | 176 | 356 |
| `era5/pl/timau@every4d/2005-07-01_2005-07-29.zarr` | `1883cd08955177165abd745903f81c14686f4e242aa6b49a94d80279a8e486d1` | 177 | 357 |
| `era5/pl/timau@every4d/2005-08-01_2005-08-29.zarr` | `f3bf10410762ebf04b396d64930ef886542224fa9f96b4ffdeb47b2fff79d703` | 178 | 358 |
| `era5/pl/timau@every4d/2005-09-01_2005-09-29.zarr` | `913ad1b8319f23fbb9a4be080190e81dc67a1ef2b5d1fda0d998760460d988a6` | 179 | 359 |
| `era5/pl/timau@every4d/2005-10-01_2005-10-29.zarr` | `1fa97ae5126befe77bd4b3945fa54c15603e9b222c7feae21086c617189ac865` | 180 | 360 |
| `era5/pl/timau@every4d/2005-11-01_2005-11-29.zarr` | `53196a773a7d0e588322fb6501fbd1b13bb716d8b5cad98c5b3e4867a53ef8e3` | 181 | 361 |
| `era5/pl/timau@every4d/2005-12-01_2005-12-29.zarr` | `d5a4445c4820992e1df50b73dd0cc7320c28a2d9200cc9a085f866f537ed519a` | 182 | 362 |
| `era5/pl/timau@every4d/2006-01-01_2006-01-29.zarr` | `22f5f6f4999538a6ac4c95969773a2314f43a2c2aab6d5021d308fe3df1f88e3` | 183 | 363 |
| `era5/pl/timau@every4d/2006-02-01_2006-02-25.zarr` | `0510f82e2f68640c7d4fb7029c9830fa4f6d9d5a787c06fd8738b410fbccbbc6` | 184 | 364 |
| `era5/pl/timau@every4d/2006-03-01_2006-03-29.zarr` | `2d52a968077b74cd496e114bd8ba12b91b6b8c5b283019b728b425dbe05549ec` | 185 | 365 |
| `era5/pl/timau@every4d/2006-04-01_2006-04-29.zarr` | `655e50086ec0d99599ab388ca476c7d65161b96e3424f8bf3e3d59ab190257fb` | 186 | 366 |
| `era5/pl/timau@every4d/2006-05-01_2006-05-29.zarr` | `3a6008a69bf6cee9ebc25ba15f689f6d1cf9c07aa9abd6a06d9d12dd160fe6d6` | 187 | 367 |
| `era5/pl/timau@every4d/2006-06-01_2006-06-29.zarr` | `115e176dc87e4ef34ed2044a9be805136b77c902060085206c4fec73e2e76661` | 188 | 368 |
| `era5/pl/timau@every4d/2006-07-01_2006-07-29.zarr` | `aae99fcc37c87dee95eaaf4b0e5b207551e13fe6b11d27e64609f262dda93c05` | 189 | 369 |
| `era5/pl/timau@every4d/2006-08-01_2006-08-29.zarr` | `4e53476c7542e5bf7c9a4d4919a7f0c38059e07f71ac7bbe4096655d3aede7e6` | 190 | 370 |
| `era5/pl/timau@every4d/2006-09-01_2006-09-29.zarr` | `fbb236235a7359700fbb49f05a9260a10c9b7021f3ed63fb430522c67fc30300` | 191 | 371 |
| `era5/pl/timau@every4d/2006-10-01_2006-10-29.zarr` | `e5f775467ad186232764b092d626b0a4ff16925484c92755cd11ee25f689c34e` | 192 | 372 |
| `era5/pl/timau@every4d/2006-11-01_2006-11-29.zarr` | `0fdab79bafae55cb1cebf4a8c99e3b28d18bf25638cff067ad5531f19d6ad25e` | 193 | 373 |
| `era5/pl/timau@every4d/2006-12-01_2006-12-29.zarr` | `d14842a871a3182cca587ff93cbb4d9d4c0b6816f741fde16282fc141a8fd443` | 194 | 374 |
| `era5/pl/timau@every4d/2007-01-01_2007-01-29.zarr` | `d288a26d5351edb3e72f7e64682754ea11b462325c03a7fbc989206e998c2da4` | 195 | 375 |
| `era5/pl/timau@every4d/2007-02-01_2007-02-25.zarr` | `21685ebb8d88b194861f672a010c92a8b26188615bd54eaccae982d23102ffc7` | 196 | 376 |
| `era5/pl/timau@every4d/2007-03-01_2007-03-29.zarr` | `fcb5f5f7556921b40a6dd0b3b57ea2c74334039ef8b17036f5f02e6e70e15f5d` | 197 | 377 |
| `era5/pl/timau@every4d/2007-04-01_2007-04-29.zarr` | `76f378787e7b62109b20c8a4e7f2d1927e6c7f8d93738b1e17a6c0f19164d044` | 198 | 378 |
| `era5/pl/timau@every4d/2007-05-01_2007-05-29.zarr` | `281b73b0d21538fb63d8de1095a6d9d67d17c95f0e76d3f7683f8cbd2ff738d9` | 199 | 379 |
| `era5/pl/timau@every4d/2007-06-01_2007-06-29.zarr` | `ac273f65350fc52bc0ea62f3ede8d351ced51c392d055cbbe07f40230526d46a` | 200 | 380 |
| `era5/pl/timau@every4d/2007-07-01_2007-07-29.zarr` | `1ae99fdb40fe438c3610de71464c57b70e3b6faf16b3ace3daab13ba2d716355` | 201 | 381 |
| `era5/pl/timau@every4d/2007-08-01_2007-08-29.zarr` | `1e28f2ddc36c4a68cdd5412b0cb6897a93f293bccc7c9a30dd648dc77948b208` | 202 | 382 |
| `era5/pl/timau@every4d/2007-09-01_2007-09-29.zarr` | `212c52563bdb0a5736512ed64ae3829de57f2c025a75114b6861a83c6df460a7` | 203 | 383 |
| `era5/pl/timau@every4d/2007-10-01_2007-10-29.zarr` | `4a0c662acc266461f4a6169322a6a64309a2edca2ae60fe58dc1eccfda7a6155` | 204 | 384 |
| `era5/pl/timau@every4d/2007-11-01_2007-11-29.zarr` | `ea4346ca13b58516da0e721b8dd6fce6e81ac7f4e8d37138c0e18e152b001293` | 205 | 385 |
| `era5/pl/timau@every4d/2007-12-01_2007-12-29.zarr` | `b045fca407c8ece794c30c059770ff15b0b00c37c824e49e1811bc736cf457f1` | 206 | 386 |
| `era5/pl/timau@every4d/2008-01-01_2008-01-29.zarr` | `7609d4e3c213934708dfb04ae1f2dd07efe2a14748c5aedd6eb746bd0de55f57` | 207 | 387 |
| `era5/pl/timau@every4d/2008-02-01_2008-02-29.zarr` | `4cda79ac314cf8e84aedccc13654813636cfafbd32c498a15aff7db40433a92f` | 208 | 388 |
| `era5/pl/timau@every4d/2008-03-01_2008-03-29.zarr` | `a1f110cd9a622bc7cdca627541e9094a351a21e46ccf8eb0a28f3cff987bde4a` | 209 | 389 |
| `era5/pl/timau@every4d/2008-04-01_2008-04-29.zarr` | `16cc3572199bc51cb038a77ea939df8107c4ecb7e3a3d92671efdc4e1705a68f` | 210 | 390 |
| `era5/pl/timau@every4d/2008-05-01_2008-05-29.zarr` | `080ec8489da50233a14bcc7ea04c34a57cfb3d786fcdadb34a320252773fd3fe` | 211 | 391 |
| `era5/pl/timau@every4d/2008-06-01_2008-06-29.zarr` | `7023cfcbdd48bc655096f55156c1d2325911af8e0915b36a0b3163f049cb4f7d` | 212 | 392 |
| `era5/pl/timau@every4d/2008-07-01_2008-07-29.zarr` | `c0688d0efa2f9e5012cd5f40fec4b76fbe863246f25b145d72704755418c4588` | 213 | 393 |
| `era5/pl/timau@every4d/2008-08-01_2008-08-29.zarr` | `e21ad0b91d28b8ade15afa288b5b7d9cacc8aaa3e304bf96cc3c90be747b8a7d` | 214 | 394 |
| `era5/pl/timau@every4d/2008-09-01_2008-09-29.zarr` | `fdcadfd97ffc7c8055ac5bbff6c91063da613de5dd4ad6770b1439a6c49f584f` | 215 | 395 |
| `era5/pl/timau@every4d/2008-10-01_2008-10-29.zarr` | `ea154fe01c6260558a86c01d167fdcb9500bb6dc87e7187082acc4ab1591fa44` | 216 | 396 |
| `era5/pl/timau@every4d/2008-11-01_2008-11-29.zarr` | `14bcb30928cec66b63f6098970f151f16d5890ac9a3ea539fbb1ffb06a5c6601` | 217 | 397 |
| `era5/pl/timau@every4d/2008-12-01_2008-12-29.zarr` | `3406c558fdbcf72127555d78e8d6c5c274b4c9828608e8d0a50731b7aa99139d` | 218 | 398 |
| `era5/pl/timau@every4d/2009-01-01_2009-01-29.zarr` | `47f751a65ae2bf281a593b739cf5d7a870b270b969cdf2adbffc51ac47473ecc` | 219 | 399 |
| `era5/pl/timau@every4d/2009-02-01_2009-02-25.zarr` | `94ef8ee67958810f7962e23435910a186b3c39826372eba6e062b85020faa34c` | 220 | 400 |
| `era5/pl/timau@every4d/2009-03-01_2009-03-29.zarr` | `90c489570470999c8ce0924fa18c61270b56ee7e6cff17f030ae5212b3ebcde6` | 221 | 401 |
| `era5/pl/timau@every4d/2009-04-01_2009-04-29.zarr` | `9f0858c8fae22e8eef366fd8851ddba844ea252fa5458e6b4fed9f30c036749c` | 222 | 402 |
| `era5/pl/timau@every4d/2009-05-01_2009-05-29.zarr` | `10fa2a69748ac3b8cc1afb67f4b6f63804e2a58b2467aae0bdc586083abb1556` | 223 | 403 |
| `era5/pl/timau@every4d/2009-06-01_2009-06-29.zarr` | `6314b5fa71c6a904234b856ef62f545b64de9b60574d707f2fff001eeb51746b` | 224 | 404 |
| `era5/pl/timau@every4d/2009-07-01_2009-07-29.zarr` | `51b44f255fab1671137d6d521ef7100e97be468ffb26cb67e803b328f20aecae` | 225 | 405 |
| `era5/pl/timau@every4d/2009-08-01_2009-08-29.zarr` | `9c1f30d380537d0c28d8b47f43d3b14d851e0d843b8b7e809ce355135cd07a0d` | 226 | 406 |
| `era5/pl/timau@every4d/2009-09-01_2009-09-29.zarr` | `5c5a6a2ac6567b6cc1318da2bb8524e3f834cfb09230ce5c70a963ee88c7b6c0` | 227 | 407 |
| `era5/pl/timau@every4d/2009-10-01_2009-10-29.zarr` | `999a578744477773fd42254062a90b53add47bc5c8ecbe54a6b96654bc8fc90a` | 228 | 408 |
| `era5/pl/timau@every4d/2009-11-01_2009-11-29.zarr` | `f885ead0428893d5ce92298c59eb17afad182f8d48b395e0f738f18438039f3e` | 229 | 409 |
| `era5/pl/timau@every4d/2009-12-01_2009-12-29.zarr` | `231542d894913f1ef408de882b6907abe2c7483b72716366afff03a4a2198c1a` | 230 | 410 |
| `era5/pl/timau@every4d/2010-01-01_2010-01-29.zarr` | `69154220682077187e7223943b44d905c5bb60a58bd307302c3174204973c730` | 231 | 411 |
| `era5/pl/timau@every4d/2010-02-01_2010-02-25.zarr` | `f114a2a19c841df66caa6825adea01cf0f1b02fd70cdf512ddf4d3bd4ade604f` | 232 | 412 |
| `era5/pl/timau@every4d/2010-03-01_2010-03-29.zarr` | `14d907ece44837210c63bb56e9b95cb4010794c07563bd40457241a24aa17c2b` | 233 | 413 |
| `era5/pl/timau@every4d/2010-04-01_2010-04-29.zarr` | `01ea990617d416eff6879d7ec7ad6997fc0bb4bc2a5f96b7f8c27b208a84d3c3` | 234 | 414 |
| `era5/pl/timau@every4d/2010-05-01_2010-05-29.zarr` | `3c1104318f84db268df9e0e944bb895ac9fa9b6f85e18b34a9501bc72e09c7b9` | 235 | 415 |
| `era5/pl/timau@every4d/2010-06-01_2010-06-29.zarr` | `9f1a5d8488913a3d1d000ec061eb99e7e9e4639df5172702aaf2767580888c65` | 236 | 416 |
| `era5/pl/timau@every4d/2010-07-01_2010-07-29.zarr` | `cfefd7ec491d3bb7050be28ad03992e5cfd35beb13b14d5c81eafd713e88da05` | 237 | 417 |
| `era5/pl/timau@every4d/2010-08-01_2010-08-29.zarr` | `9379a45a72653734d1ce1db63993f5fc1742b9402bc47988cf480a65287d6dd3` | 238 | 418 |
| `era5/pl/timau@every4d/2010-09-01_2010-09-29.zarr` | `631a56285bec1ebac8d65f88c4363dd0ca1a77f29662b95a89c06c7bbde152fb` | 239 | 419 |
| `era5/pl/timau@every4d/2010-10-01_2010-10-29.zarr` | `6f035e14917f3d7eda47c2c139a5a6286ae0044480008c1447ec3fb7b25fc45a` | 240 | 420 |
| `era5/pl/timau@every4d/2010-11-01_2010-11-29.zarr` | `773eaa0d2a1ca082a31078ece6ebddc4c4ca0b873cbfc206fe5ae25b268c0336` | 241 | 421 |
| `era5/pl/timau@every4d/2010-12-01_2010-12-29.zarr` | `44b3d0e819d8e004cfafc8b4f745ce310f92a7f4c5bb94d5a408e0acff03f9ed` | 242 | 422 |
| `era5/pl/timau@every4d/2011-01-01_2011-01-29.zarr` | `266cafcc9cb18bd615b5fac31bd8799edda1a6476e31a6b01e70aeca78b50aa9` | 243 | 423 |
| `era5/pl/timau@every4d/2011-02-01_2011-02-25.zarr` | `24b4d90ca21ac0edc09598b95e93408a8d648f495ac15a4463e4047c5287fcd6` | 244 | 424 |
| `era5/pl/timau@every4d/2011-03-01_2011-03-29.zarr` | `bfe3be0ba81846f4d1fb4d17a2c33ea6f969d0054730af31a7dce943e4db28fb` | 245 | 425 |
| `era5/pl/timau@every4d/2011-04-01_2011-04-29.zarr` | `dec05ab95e90d388499252dd6a0bb68b967446ebc07bed837fc9ca08cf320341` | 246 | 426 |
| `era5/pl/timau@every4d/2011-05-01_2011-05-29.zarr` | `86a601a341ba48a8af1239d6dd1f68452a2c7868750aaafd7ed8f5e0a8189534` | 247 | 427 |
| `era5/pl/timau@every4d/2011-06-01_2011-06-29.zarr` | `406f4f852fb2edd11a9d681f215a25b5479401ec0b969c10e833a3776a8ca90b` | 248 | 428 |
| `era5/pl/timau@every4d/2011-07-01_2011-07-29.zarr` | `8c0e0da125d0c87497efa5d535243537ce62558ea26f870f9ac889bcd57c8fdc` | 249 | 429 |
| `era5/pl/timau@every4d/2011-08-01_2011-08-29.zarr` | `42ccf24623992ea3d239d70d15c330ca4a2f09f4987278f2b2d5bbdae71c6dc6` | 250 | 430 |
| `era5/pl/timau@every4d/2011-09-01_2011-09-29.zarr` | `ef5ae8bf560a5a29f5bbaf2913b157d7f525b2a3c93434934256c55559aef89b` | 251 | 431 |
| `era5/pl/timau@every4d/2011-10-01_2011-10-29.zarr` | `8931fbb22a6fa7404e49b05449a3ed2e022e8d86249214fc91938840600f0e75` | 252 | 432 |
| `era5/pl/timau@every4d/2011-11-01_2011-11-29.zarr` | `4ab389d88b600fc6c5a684a444add40a56777073ee27cf731de8e8484b2fede3` | 253 | 433 |
| `era5/pl/timau@every4d/2011-12-01_2011-12-29.zarr` | `13bff5879034e865669dec6c2a257c144b184864367de37cc654af52497efbaa` | 254 | 434 |
| `era5/pl/timau@every4d/2012-01-01_2012-01-29.zarr` | `3d1bb87d398624d01cf0679d0c978417b71dde1b63327ca3e35e0196a663ad1b` | 255 | 435 |
| `era5/pl/timau@every4d/2012-02-01_2012-02-29.zarr` | `263b9ecf5b298a79e8c5350786897a9d9127f36d0efaf98af36cb95a21f8ac27` | 256 | 436 |
| `era5/pl/timau@every4d/2012-03-01_2012-03-29.zarr` | `49f73315f8d2fabc8f01c705bfac2c3c294a6bac9cf2e60b45c27b83ca726537` | 257 | 437 |
| `era5/pl/timau@every4d/2012-04-01_2012-04-29.zarr` | `2067c8a154ea55d19ba960db8968a2eec95f6d45ef08636ab131087bef9063de` | 258 | 438 |
| `era5/pl/timau@every4d/2012-05-01_2012-05-29.zarr` | `5538dfd91bf9a2f43fa4111e906ed7547bc3fa218f67e138c2b5fd39ca6526bc` | 259 | 439 |
| `era5/pl/timau@every4d/2012-06-01_2012-06-29.zarr` | `9ff854b62fc2d3e96206558212bfba5b5de70fbde78fb42e8f3f025e2350b15f` | 260 | 440 |
| `era5/pl/timau@every4d/2012-07-01_2012-07-29.zarr` | `5a730756ab2235b47b327c5c0dbcf44f2c5ecd60af368626a9c25f92ae2e7448` | 261 | 441 |
| `era5/pl/timau@every4d/2012-08-01_2012-08-29.zarr` | `dbae8ad0c174f346a771ce92c4c0c991e459d06f524ba78ca69fe38d642a9a7c` | 262 | 442 |
| `era5/pl/timau@every4d/2012-09-01_2012-09-29.zarr` | `e1e8a08f887e9cc00d778faef72ae4a18dc324c1b308d77a214d43eebb7956c5` | 263 | 443 |
| `era5/pl/timau@every4d/2012-10-01_2012-10-29.zarr` | `12d10481be452c2d0f36359cfc7074f5e5b36319cb946687cb6085a0fda9a925` | 264 | 444 |
| `era5/pl/timau@every4d/2012-11-01_2012-11-29.zarr` | `e7a46a5a66b02235ab2eca54fe72224479bbe87c7ae808c26bac49ac4c14365d` | 265 | 445 |
| `era5/pl/timau@every4d/2012-12-01_2012-12-29.zarr` | `cbc68aad44c98612c0291b8263defed2e5539d2908544bc0966c232c3d4bc243` | 266 | 446 |
| `era5/pl/timau@every4d/2013-01-01_2013-01-29.zarr` | `eb2b65474a07014403336459c9a6cf83829200aeed510a54c2f6e37a4b2f34c2` | 267 | 447 |
| `era5/pl/timau@every4d/2013-02-01_2013-02-25.zarr` | `e0f918df42757f7beb4dc5a0fed1b2994c7b9e8c8a99a33e453881a2cbebc4a7` | 268 | 448 |
| `era5/pl/timau@every4d/2013-03-01_2013-03-29.zarr` | `1b6b792f52b4844fd206475c2a0f2d0275425343911bbb91f08cdd7ebc349902` | 269 | 449 |
| `era5/pl/timau@every4d/2013-04-01_2013-04-29.zarr` | `7b2228ef2cffdf60dfb05eeac016d0d368ca7d22e7a7dee208791858cd95ec0b` | 270 | 450 |
| `era5/pl/timau@every4d/2013-05-01_2013-05-29.zarr` | `c0531880f63c85fa206bd8b6f0e1fa69fc4658f9df3422dfa7157aa0714d03e6` | 271 | 451 |
| `era5/pl/timau@every4d/2013-06-01_2013-06-29.zarr` | `4f32aa327cd879883c064e30735d5e91a6e36dff79cd779f17807d35306991b2` | 272 | 452 |
| `era5/pl/timau@every4d/2013-07-01_2013-07-29.zarr` | `ab034e072585c47cfea3a4898f23345becc6f534755ba956544f1164a217b932` | 273 | 453 |
| `era5/pl/timau@every4d/2013-08-01_2013-08-29.zarr` | `c68a5444251e91716a5f748013ae6e565491f7426d8dd8a3004fba1741202c68` | 274 | 454 |
| `era5/pl/timau@every4d/2013-09-01_2013-09-29.zarr` | `72af785c53005d71007647425277f5a8d5dfec967404770a89cd09fd81d6edd5` | 275 | 455 |
| `era5/pl/timau@every4d/2013-10-01_2013-10-29.zarr` | `52262668a39e3bea750230143b5bc39ce1818969750a1ca1886e8686f82fb1d9` | 276 | 456 |
| `era5/pl/timau@every4d/2013-11-01_2013-11-29.zarr` | `8b7f885ab2556613b021bdb2682cc528c7bb2abdd08007acf72788cf68d523f9` | 277 | 457 |
| `era5/pl/timau@every4d/2013-12-01_2013-12-29.zarr` | `d5db833774651f5d5ca5bf7db092bca74035522e538077bf4b10d925a7aaf85e` | 278 | 458 |
| `era5/pl/timau@every4d/2014-01-01_2014-01-29.zarr` | `6c1329907924f239d59784ae5aea561b9f19403897dea761eca8fbcb7ff24446` | 279 | 459 |
| `era5/pl/timau@every4d/2014-02-01_2014-02-25.zarr` | `440955c9ee9e642f7a3b1287aa12f11db07c68753c6e3e2007dae5f0d0725f03` | 280 | 460 |
| `era5/pl/timau@every4d/2014-03-01_2014-03-29.zarr` | `581f40318d39c056302e1607d13df24b3f4fffe82f8d3a9c820b36176e939ec2` | 281 | 461 |
| `era5/pl/timau@every4d/2014-04-01_2014-04-29.zarr` | `883bf84a567c6f8469ced658152951787ac5ca0443c10a264a79c2f727c37fb5` | 282 | 462 |
| `era5/pl/timau@every4d/2014-05-01_2014-05-29.zarr` | `bf7cca9e3c135793938c32184e973fa7e2a06bc00b89f4bb4b3546e41b03be35` | 283 | 463 |
| `era5/pl/timau@every4d/2014-06-01_2014-06-29.zarr` | `ad7d09e631983f0ae39172d6498a93ca5e48f648fe7af59ce95b16dd9a7e2e39` | 284 | 464 |
| `era5/pl/timau@every4d/2014-07-01_2014-07-29.zarr` | `1cba20fa22cbb1ba78460e825715246948b48fdfe2122478a19f1a2bdc15efb4` | 285 | 465 |
| `era5/pl/timau@every4d/2014-08-01_2014-08-29.zarr` | `4df89a09814bd93477c00b665eeabe63e6dcbdd92e27962ea8f48382af1c7128` | 286 | 466 |
| `era5/pl/timau@every4d/2014-09-01_2014-09-29.zarr` | `0f5d93493eee620b8ca5998cdf893bbb863ee4ac455d77952bfd11c71c99ad1b` | 287 | 467 |
| `era5/pl/timau@every4d/2014-10-01_2014-10-29.zarr` | `9a5022c0ef860ae604fe23995fdf8454a739ee62fd0a40b794d7e3fcfc9cfbcd` | 288 | 468 |
| `era5/pl/timau@every4d/2014-11-01_2014-11-29.zarr` | `7d0ccc4f399dc9abb700ff7b3fc9621a3d8bc67cea3d75c3356ab7269020e92d` | 289 | 469 |
| `era5/pl/timau@every4d/2014-12-01_2014-12-29.zarr` | `423ff0069e6158eec7773d301f5dceeccca6cc214b27f1793aa44b111854bb78` | 290 | 470 |
| `era5/pl/timau@every4d/2015-01-01_2015-01-29.zarr` | `7600a479d48fd640f8209fc256b6a7b342c36bf51a9267c43da5fc9524e3679e` | 291 | 471 |
| `era5/pl/timau@every4d/2015-02-01_2015-02-25.zarr` | `337e36699c9e30ebae25697a81975e480efade9bd875994fdfca1c48e58c65c7` | 292 | 472 |
| `era5/pl/timau@every4d/2015-03-01_2015-03-29.zarr` | `fa1e7e447064c00490937ed99c4bef47922ff3cb551c201566e96dbd56cd1df3` | 293 | 473 |
| `era5/pl/timau@every4d/2015-04-01_2015-04-29.zarr` | `4b3a8a00acdd5ad10a1d773e3103aabb020c47a72485a38beed1b4e72643a2a1` | 294 | 474 |
| `era5/pl/timau@every4d/2015-05-01_2015-05-29.zarr` | `e565e81f744b075702546a45a4c2b8abf61341e45d96b148904e8a079a0a9143` | 295 | 475 |
| `era5/pl/timau@every4d/2015-06-01_2015-06-29.zarr` | `62db3ca5f9773925ab82bee68bf9bc6b10f22a872ea20e49890b18fe1014e3a2` | 296 | 476 |
| `era5/pl/timau@every4d/2015-07-01_2015-07-29.zarr` | `a6b65a01650749d37d1488a0665ee303868ae55538a5050011eb52b262c5c6b5` | 297 | 477 |
| `era5/pl/timau@every4d/2015-08-01_2015-08-29.zarr` | `2646b73e7fcbf4691ddc7315ad8fc014354fc7fd8386d85c6d81d8b034b86213` | 298 | 478 |
| `era5/pl/timau@every4d/2015-09-01_2015-09-29.zarr` | `70e9d606a02fd850c2a1448e7dd66745acb4186346a8c4c46fc2bd0d17c8bfce` | 299 | 479 |
| `era5/pl/timau@every4d/2015-10-01_2015-10-29.zarr` | `e350d80f5d4608a275e55db9b2b6e3ac373a7f06a32ba9d934ae5cf45e22c08a` | 300 | 480 |
| `era5/pl/timau@every4d/2015-11-01_2015-11-29.zarr` | `de4c4105da69f26ef69ef0b75a913d29f520ce0b68de57472c279915d340342c` | 301 | 481 |
| `era5/pl/timau@every4d/2015-12-01_2015-12-29.zarr` | `ba4945c46cc5005f5c5336a9fee1679b99a8c8688447f539d9aa9091ec88c46e` | 302 | 482 |
| `era5/pl/timau@every4d/2016-01-01_2016-01-29.zarr` | `54345adf2fa73cefe0364f78de9cbf044e02d1ad964ac85b91c85414663fa654` | 303 | 483 |
| `era5/pl/timau@every4d/2016-02-01_2016-02-29.zarr` | `b50a3e5abbcc432e4f98a408697457057b239a24f1676472f10f78e36c60b86d` | 304 | 484 |
| `era5/pl/timau@every4d/2016-03-01_2016-03-29.zarr` | `5768a9c9b625f5cd7d99a547da4e5e8f3c8fcbbbb1830a799fa2b77cd02bf677` | 305 | 485 |
| `era5/pl/timau@every4d/2016-04-01_2016-04-29.zarr` | `f1804570ab8b0676bacc1a58b28b1f5719cf592e615a38f502d96ff5d8514dcd` | 306 | 486 |
| `era5/pl/timau@every4d/2016-05-01_2016-05-29.zarr` | `d2d2bac080cb4ccdce5d53b64bd14814aea3ae66cb9dbe2e64655a47bf0de874` | 307 | 487 |
| `era5/pl/timau@every4d/2016-06-01_2016-06-29.zarr` | `3eaa9eb1355adb8a5a51d027bd929773c6dd007cb0c99cf6fbae92defeb5fc5f` | 308 | 488 |
| `era5/pl/timau@every4d/2016-07-01_2016-07-29.zarr` | `d3939dfcbcb332a24e3c78d57eedda6e54914bf83171edecd0e987a59c543b36` | 309 | 489 |
| `era5/pl/timau@every4d/2016-08-01_2016-08-29.zarr` | `6fdc19e2a71f6a8496cc1b43057878b7d92eb3bbda94e49182829089a5cf6996` | 310 | 490 |
| `era5/pl/timau@every4d/2016-09-01_2016-09-29.zarr` | `b69e5b582a08f462baab68e17e7e86f63f27104a82a190626f8f3d7a5d9a1451` | 311 | 491 |
| `era5/pl/timau@every4d/2016-10-01_2016-10-29.zarr` | `aa08667254cdce477678894c9444a4fe32b0563d7926bff8ea0a49a97f2cdabc` | 312 | 492 |
| `era5/pl/timau@every4d/2016-11-01_2016-11-29.zarr` | `8a12b8f63661033028bbf41a143e3689a06dd4bfef1bc80efd64e820f3f62abd` | 313 | 493 |
| `era5/pl/timau@every4d/2016-12-01_2016-12-29.zarr` | `6a78ff2f982834090d9a03e2ab1cdd38308d40c5042140d40a13a221836c9987` | 314 | 494 |
| `era5/pl/timau@every4d/2017-01-01_2017-01-29.zarr` | `6d1788fba1078db3ee178835255f82588fe10617737079bac4c94f1ddbbd529a` | 315 | 495 |
| `era5/pl/timau@every4d/2017-02-01_2017-02-25.zarr` | `0fc39602767eb4cf1383c610fe4502063a669d960f6a1dff227855f6fe3996c7` | 316 | 496 |
| `era5/pl/timau@every4d/2017-03-01_2017-03-29.zarr` | `707a7d9b6e504a9a18644a74c25545224b0f34b33ca5f0eef2a88c0db8a834ff` | 317 | 497 |
| `era5/pl/timau@every4d/2017-04-01_2017-04-29.zarr` | `8aa027187d5d61319a347fd69b2b08ca1b552dcb6178e9acd0c467307fe961bd` | 318 | 498 |
| `era5/pl/timau@every4d/2017-05-01_2017-05-29.zarr` | `1161779687cd06ef0f5f816667d9d0aed569fc9174cc67fd386a81830dbe4a57` | 319 | 499 |
| `era5/pl/timau@every4d/2017-06-01_2017-06-29.zarr` | `338b814ded337a2bb95558823dd1d742c88e920257a43f23d62a516db1f0a95c` | 320 | 500 |
| `era5/pl/timau@every4d/2017-07-01_2017-07-29.zarr` | `45044d4056f45ab9227f2af8cf7adae876c3eeb53d9656f5dc4c513c6087d681` | 321 | 501 |
| `era5/pl/timau@every4d/2017-08-01_2017-08-29.zarr` | `1f73550a9a324d36fa7fe49f6902d90f8252500ef539cc4de5d898214fec1ba1` | 322 | 502 |
| `era5/pl/timau@every4d/2017-09-01_2017-09-29.zarr` | `b31dbeca03372559af8d0b3266701b4217537fafc1fd06cc6d343f7fd65583f2` | 323 | 503 |
| `era5/pl/timau@every4d/2017-10-01_2017-10-29.zarr` | `bacfbf6121adb098ecbaad25274f949f7adf3aec5ec54589bc3f4d2f58572f69` | 324 | 504 |
| `era5/pl/timau@every4d/2017-11-01_2017-11-29.zarr` | `6bc30e7606beb894db081a3bd79ab2d2256d30b55aec077f73ebb8f334b6e706` | 325 | 505 |
| `era5/pl/timau@every4d/2017-12-01_2017-12-29.zarr` | `5736e5715726a05e60ce2ba12421f052f37b699f9f58cb41970d93833b2cbac3` | 326 | 506 |
| `era5/pl/timau@every4d/2018-01-01_2018-01-29.zarr` | `8381672d6fcbb8c2547999e56c5c1ecc37b221c1e531b4db3947c9e15d85fbf6` | 331 | 507 |
| `era5/pl/timau@every4d/2018-02-01_2018-02-25.zarr` | `114f8020e25beca63de32be45dba6f6d33207ba65cdf4589fe908a992ca29060` | 327 | 508 |
| `era5/pl/timau@every4d/2018-03-01_2018-03-29.zarr` | `5a521b8f5f18ea8c6906d5873fc9c331b770ad84e5400ce29dc5c496ee0f48a3` | 328 | 509 |
| `era5/pl/timau@every4d/2018-04-01_2018-04-29.zarr` | `6ad57b69b7e362d13b80089df3f21ad25480a89b4fe73ea53a76c90b59d11293` | 329 | 510 |
| `era5/pl/timau@every4d/2018-05-01_2018-05-29.zarr` | `7f810990b934e4d37d660025f063c3d7296f6fe10b8648209bc2ddcee3d00cbc` | 330 | 511 |
| `era5/pl/timau@every4d/2018-06-01_2018-06-29.zarr` | `3e458c1d6b04917e5a05b53ccbd186dbba49a1eb41200afec6c52b3ac2dfc096` | 332 | 512 |
| `era5/pl/timau@every4d/2018-07-01_2018-07-29.zarr` | `aa1013ce9da73b6be9af1f3c83c0b8886af4ed019f0e7744f0ee11753c6be613` | 333 | 513 |
| `era5/pl/timau@every4d/2018-08-01_2018-08-29.zarr` | `b77de382ac528ec8846c7f0acb9a6d773b875e42ff15fddbe8e42b88bc81caa6` | 334 | 514 |
| `era5/pl/timau@every4d/2018-09-01_2018-09-29.zarr` | `cc430922c5a6c14140a9595d5edcbfcbdd3bbd05a504c668c8c1b64535dd2e77` | 335 | 515 |
| `era5/pl/timau@every4d/2018-10-01_2018-10-29.zarr` | `6833b9c0c59dea9960ca9c2b465aebeb64753bac348e67f1d3529aa9430b80a6` | 336 | 516 |
| `era5/pl/timau@every4d/2018-11-01_2018-11-29.zarr` | `2e94b7fc270ec4a03673f47a7c8569a7a59622798091bf55f4e92c29523ef297` | 337 | 517 |
| `era5/pl/timau@every4d/2018-12-01_2018-12-29.zarr` | `0583e82b2977a3feceb140686753be42c8dcb1b4c918d0b423d1dfe5278a2399` | 338 | 518 |
| `era5/pl/timau@every4d/2019-01-01_2019-01-29.zarr` | `40c2e1f109b55ca25bfc98ff666be7beaec38197c7e50963a39291ce36545e14` | 339 | 519 |
| `era5/pl/timau@every4d/2019-02-01_2019-02-25.zarr` | `a3eaf6cc7b64927e3ced3e7bb71f99ed1557ea6988d1c70cbaff745c33267af9` | 340 | 520 |
| `era5/pl/timau@every4d/2019-03-01_2019-03-29.zarr` | `fdf348f0dcdd33ea3ffcd3b924346748b7fdb85476c7338bfc96f595d50c1137` | 341 | 521 |
| `era5/pl/timau@every4d/2019-04-01_2019-04-29.zarr` | `1b95c7b2bc77d309e17024f06b4d4c7a2d15d838ba369ebced91c4374ac58aa4` | 342 | 522 |
| `era5/pl/timau@every4d/2019-05-01_2019-05-29.zarr` | `fc7eb45413828b36dac66831b2d371bc08f244cd3d815c861cf27e9efac344c2` | 343 | 523 |
| `era5/pl/timau@every4d/2019-06-01_2019-06-29.zarr` | `d972f4a17eb9ee898655fcecf88c77cd79ca949b50f4964e555dfe21af5563a7` | 344 | 524 |
| `era5/pl/timau@every4d/2019-07-01_2019-07-29.zarr` | `19b5c0aaa98cc2d464cf8216df2af02fcfb3302d9780f9259e8673059d290d60` | 345 | 525 |
| `era5/pl/timau@every4d/2019-08-01_2019-08-29.zarr` | `93a92870a24d0c485fe8ff9079e940a8b61fd591408de5b8cf9b6a3d9d385d28` | 346 | 526 |
| `era5/pl/timau@every4d/2019-09-01_2019-09-29.zarr` | `72f14026f7bdcb16a31a1abad89d9997cc5796bdf15adc0501a5d9e58177f84a` | 347 | 527 |
| `era5/pl/timau@every4d/2019-10-01_2019-10-29.zarr` | `d546bbcbb6057f6a51a3951922f385d7616187198c47d2ce5c645b8bf07c3604` | 348 | 528 |
| `era5/pl/timau@every4d/2019-11-01_2019-11-29.zarr` | `75ffa06578e5a17621051b4f0e00e61ee81f3ad6235ff9b8985c7514868fa83d` | 349 | 529 |
| `era5/pl/timau@every4d/2019-12-01_2019-12-29.zarr` | `e8bff51927d7bbe02a64b85267e4f9748356377cb7bb80bedbf6e686dda3b7f7` | 350 | 530 |
| `era5/pl/timau@every4d/2020-01-01_2020-01-29.zarr` | `f4ccf9b4eb5ca55d7d670790be0e974ea22735f75068547f0222a57004219a50` | 351 | 531 |
| `era5/pl/timau@every4d/2020-02-01_2020-02-29.zarr` | `5d8203745eaf3d8a818472ad23bf757f9d16b740755c477d3b04f899350eba9d` | 352 | 532 |
| `era5/pl/timau@every4d/2020-03-01_2020-03-29.zarr` | `d26b413c40d859219f06e547fa5ced95494f17f97baffcace80aa39b3888503c` | 353 | 533 |
| `era5/pl/timau@every4d/2020-04-01_2020-04-29.zarr` | `2802fdb9acbf5c82010b2453adeb440aea2a872ee87590c2a02718ec98b576f5` | 354 | 534 |
| `era5/pl/timau@every4d/2020-05-01_2020-05-29.zarr` | `593f3301c94ed6c8ee6d58ec856dfe38215a0b09f5fe0c8e45ec74c9cebeb65a` | 355 | 535 |
| `era5/pl/timau@every4d/2020-06-01_2020-06-29.zarr` | `acafab85e9380f5f2c4cb9b64041e88eb75a61dbf18558d61b7eadabfa520cf9` | 356 | 536 |
| `era5/pl/timau@every4d/2020-07-01_2020-07-29.zarr` | `fed953c5df0f5b89749fee025364253e7715bbbf0ce248c58f09eb7c3dcd2461` | 357 | 537 |
| `era5/pl/timau@every4d/2020-08-01_2020-08-29.zarr` | `7978fa418c73133ecfa9ddeded42db0a7b429f953140498826f6148df4f85e35` | 358 | 538 |
| `era5/pl/timau@every4d/2020-09-01_2020-09-29.zarr` | `48822b7ac92d6904381d2b0ff86a1d3de5a1ba0faf138512eb2129fee399e3f6` | 359 | 539 |
| `era5/pl/timau@every4d/2020-10-01_2020-10-29.zarr` | `1f7722b96a7bf70c4d13087c7b90ce9e3a451b4a5bf3b7cbc32c07f8a900685e` | 360 | 540 |
| `era5/pl/timau@every4d/2020-11-01_2020-11-29.zarr` | `db7fbfca5279ab6300c2f4e18e615dcf766db4ae017ece53a5c1ba02e233731e` | 361 | 541 |
| `era5/pl/timau@every4d/2020-12-01_2020-12-29.zarr` | `27d462ca2e444066145519bf90d2c56554ba7e61091e9355781e40bcf63feb2f` | 362 | 542 |
| `era5/pl/timau@every4d/2021-01-01_2021-01-29.zarr` | `f3c00e3a1fa05b3f467640999dfb1ae8853e531c8b6eb2d82ae4928c174db73a` | 363 | 543 |
| `era5/pl/timau@every4d/2021-02-01_2021-02-25.zarr` | `159f55794bafed8090b95525dfd85ac09dec772088213512125fc25ffdcdacfb` | 364 | 544 |
| `era5/pl/timau@every4d/2021-03-01_2021-03-29.zarr` | `0d7dbcc53264f298124a5e4fe67f4271787de7dfc4c74603ff52181333bff370` | 365 | 545 |
| `era5/pl/timau@every4d/2021-04-01_2021-04-29.zarr` | `7069ea5041e60fad25d39bce7de49c86576f5442eb0023835d5ff686549b69cc` | 366 | 546 |
| `era5/pl/timau@every4d/2021-05-01_2021-05-29.zarr` | `81ba143ac64457e94a3cf883ac1b77fbaf800b17f766f86e79f179e06f0157c3` | 367 | 547 |
| `era5/pl/timau@every4d/2021-06-01_2021-06-29.zarr` | `8f127af1dfcb563545638c24bdeb6a2502f8858547825de3f3db2301250ba6ef` | 368 | 548 |
| `era5/pl/timau@every4d/2021-07-01_2021-07-29.zarr` | `f4cb607e80c946335420b2e93fd2306529fdc0d66188b8040319f8dd7a5a5d4d` | 369 | 549 |
| `era5/pl/timau@every4d/2021-08-01_2021-08-29.zarr` | `cdf0a416222799e049a1a1fa865eab4841e03397c1564993760acb811b6865e5` | 370 | 550 |
| `era5/pl/timau@every4d/2021-09-01_2021-09-29.zarr` | `130c5d5eb192893ffbdea535aab319a4937300c4677e9c6cd3e06e06a54f835d` | 371 | 551 |
| `era5/pl/timau@every4d/2021-10-01_2021-10-29.zarr` | `5c93b8e57f8199a70efb28022ef164b67a1534d73703241f3342c3c85c93c208` | 372 | 552 |
| `era5/pl/timau@every4d/2021-11-01_2021-11-29.zarr` | `885fcee7b082e74b3dc8c4b315d7c3bb4f49c0f569eae0979d896ff0b2d6913f` | 373 | 553 |
| `era5/pl/timau@every4d/2021-12-01_2021-12-29.zarr` | `59541ad3b928564deed242e0684eba95d01a5113b42ce5129cf4599c3268f3eb` | 374 | 554 |
| `era5/static/timau/2023-01-01.zarr` | `92e3867418c7ce545a52da1a6d2795a3fd65a6e1e1e0878256387deca826983b` | 72 | 252 |
