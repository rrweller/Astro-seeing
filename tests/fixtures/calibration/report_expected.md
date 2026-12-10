## 1. Summary

### Frozen numbers

| Cₙ² model | K | K 90% interval | K ÷ 6.0 | ground layer | number | number 90% interval | bound binds |
|---|---|---|---|---|---|---|---|
| Osborn–Sarazin | 3.357 | 3.221 to 3.484 | 0.5596 | constant | 3.359e-15 m^(1/3) | 0.000e+00 m^(1/3) to 9.779e-15 m^(1/3) | no |

### Gated checks, Osborn–Sarazin

| check | Nights | bias (″) | 90% interval (″) | limit on \|bias\| (″) | result | interval |
|---|---|---|---|---|---|---|
| MASS seeing, paranal | 12 | +0.051 | +0.014 to +0.078 | 0.10 | pass |  |
| MASS seeing, san_pedro_martir | 0 | — | — | 0.10 | fail (no scored Night) |  |
| MASS seeing, mauna_kea_13n | 0 | — | — | 0.10 | fail (no scored Night) |  |
| total seeing, paranal | 12 | +0.003 | -0.030 to +0.046 | 0.15 | pass |  |
| total seeing, la_silla | 12 | -0.015 | -0.050 to +0.013 | 0.15 | pass |  |
| total seeing, san_pedro_martir | 0 | — | — | 0.15 | fail (no scored Night) |  |
| total seeing, mauna_kea_13n | 0 | — | — | 0.15 | fail (no scored Night) |  |

**Osborn–Sarazin: fail** (3 of 7 checks pass; all 7 must).

## 3. Matching and coverage

| site | quantity | data | dark hours | hours with samples | matched hours | Nights scored | Nights under 4 matched hours | not_stored | no_model_value | no_samples | source_invalid | too_few_samples |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| paranal | mass_seeing_1km | fit | 111 | 111 | 111 | 18 | 1 | 0 | 0 | 0 | 0 | 0 |
| paranal | total_seeing | fit | 111 | 111 | 111 | 18 | 1 | 0 | 0 | 0 | 0 | 0 |
| la_silla | total_seeing | fit | 111 | 111 | 111 | 18 | 1 | 0 | 0 | 0 | 0 | 0 |
| paranal | total_seeing | cross-validation (years) | 111 | 111 | 111 | 18 | 1 | 0 | 0 | 0 | 0 | 0 |
| la_silla | total_seeing | cross-validation (years) | 111 | 111 | 111 | 18 | 1 | 0 | 0 | 0 | 0 | 0 |
| paranal | mass_seeing_1km | held-out | 75 | 75 | 75 | 12 | 1 | 0 | 0 | 0 | 0 | 0 |
| paranal | total_seeing | held-out | 75 | 75 | 75 | 12 | 1 | 0 | 0 | 0 | 0 | 0 |
| la_silla | total_seeing | held-out | 75 | 75 | 75 | 12 | 1 | 0 | 0 | 0 | 0 | 0 |

## 5. Stage 1: K

| Cₙ² model | quantity | K | 90% interval | K ÷ 6.0 | least squares (comparison) | ratio of medians (comparison) | Nights per site |
|---|---|---|---|---|---|---|---|
| Osborn–Sarazin | mass_seeing_1km | 3.357 | 3.221 to 3.484 | 0.5596 | 3.351 | 3.244 | cerro_tolar 12, paranal 18 |

Diagnostics only, Osborn–Sarazin (never used):

| by | which | Nights | number | 90% interval |
|---|---|---|---|---|
| site | cerro_tolar | 12 | 3.666 | 3.405 to 3.976 |
| site | paranal | 18 | 3.063 | 2.849 to 3.193 |
| season | MAM | 30 | 3.357 | 3.221 to 3.484 |
| year | 2006 | 6 | 3.858 | 3.838 to 3.879 |
| year | 2007 | 6 | 3.493 | 3.092 to 3.948 |
| year | 2021 | 6 | 3.026 | 2.847 to 3.219 |
| year | 2023 | 6 | 2.846 | 2.602 to 3.132 |
| year | 2025 | 6 | 3.345 | 3.096 to 3.568 |

## 6. Stage 2: the ground layer

### Osborn–Sarazin

| option | number | bound binds | 90% interval | fit-set bias (″) | CV mean \|bias\|, sites (″) | CV mean \|bias\|, years (″) | CV mean \|bias\|, all folds (″) |
|---|---|---|---|---|---|---|---|
| none | — | — | — | — | 0.006 | 0.009 | 0.008 |
| constant | 3.359e-15 m^(1/3) | no | 0.000e+00 m^(1/3) to 9.779e-15 m^(1/3) | +0.000 | 0.012 | 0.012 | 0.012 |

The rule recommends **none** (lowest: none; a more complex option must be better by at least 0.03″). Not applied: Riley chooses.

Cross-validation folds:

| option | left out | number | Nights left out | bias (″) |
|---|---|---|---|---|
| none | site paranal | — | 19 | -0.010 |
| none | site la_silla | — | 19 | +0.003 |
| none | year 2021 | — | 14 | -0.006 |
| none | year 2023 | — | 12 | -0.014 |
| none | year 2025 | — | 12 | +0.008 |
| constant | site paranal | 0.000e+00 m^(1/3) | 19 | -0.010 |
| constant | site la_silla | 8.755e-15 m^(1/3) | 19 | +0.013 |
| constant | year 2021 | 2.464e-15 m^(1/3) | 14 | -0.003 |
| constant | year 2023 | 0.000e+00 m^(1/3) | 12 | -0.014 |
| constant | year 2025 | 8.388e-15 m^(1/3) | 12 | +0.018 |

## 7. Held-out results

### Osborn–Sarazin

| check | Nights | bias (″) | 90% interval (″) | limit on \|bias\| (″) | result | interval |
|---|---|---|---|---|---|---|
| MASS seeing, paranal | 12 | +0.051 | +0.014 to +0.078 | 0.10 | pass |  |
| MASS seeing, san_pedro_martir | 0 | — | — | 0.10 | fail (no scored Night) |  |
| MASS seeing, mauna_kea_13n | 0 | — | — | 0.10 | fail (no scored Night) |  |
| total seeing, paranal | 12 | +0.003 | -0.030 to +0.046 | 0.15 | pass |  |
| total seeing, la_silla | 12 | -0.015 | -0.050 to +0.013 | 0.15 | pass |  |
| total seeing, san_pedro_martir | 0 | — | — | 0.15 | fail (no scored Night) |  |
| total seeing, mauna_kea_13n | 0 | — | — | 0.15 | fail (no scored Night) |  |

**Osborn–Sarazin: fail** (3 of 7 checks pass; all 7 must).

| site | quantity | Nights | hours | bias (″) | RMSE (″) | r | ρ | hourly bias (″) | hourly RMSE (″) | hourly r | hourly ρ | baseline RMSE (″) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| paranal | mass_seeing_1km | 12 | 72 | +0.051 | 0.081 | 0.82 | 0.78 | +0.053 | 0.153 | 0.83 | 0.84 | 0.109 |
| paranal | total_seeing | 12 | 72 | +0.003 | 0.063 | 0.56 | 0.57 | -0.017 | 0.128 | 0.75 | 0.77 | 0.074 |
| la_silla | total_seeing | 12 | 72 | -0.015 | 0.064 | 0.85 | 0.81 | -0.018 | 0.134 | 0.80 | 0.81 | 0.117 |

## 8. Reported statistics, not gated

Errors and correlation (nightly medians, then hours):

| Cₙ² model | option | data | site | quantity | Nights | hours | bias (″) | RMSE (″) | r | ρ | hourly bias (″) | hourly RMSE (″) | hourly r | hourly ρ | baseline RMSE (″) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Osborn–Sarazin | none | fit | paranal | mass_seeing_1km | 18 | 108 | +0.035 | 0.074 | 0.77 | 0.67 | +0.034 | 0.118 | 0.78 | 0.80 | 0.107 |
| Osborn–Sarazin | constant | fit | paranal | total_seeing | 18 | 108 | -0.006 | 0.069 | 0.67 | 0.68 | -0.008 | 0.123 | 0.85 | 0.82 | 0.089 |
| Osborn–Sarazin | constant | fit | la_silla | total_seeing | 18 | 108 | +0.006 | 0.067 | 0.77 | 0.81 | -0.002 | 0.140 | 0.80 | 0.80 | 0.093 |
| Osborn–Sarazin | constant | cross-validation (years) | paranal | total_seeing | 18 | 108 | -0.006 | 0.070 | 0.67 | 0.68 | -0.008 | 0.123 | 0.85 | 0.81 | 0.089 |
| Osborn–Sarazin | constant | cross-validation (years) | la_silla | total_seeing | 18 | 108 | +0.006 | 0.067 | 0.77 | 0.81 | -0.002 | 0.140 | 0.80 | 0.80 | 0.093 |
| Osborn–Sarazin | none | held-out | paranal | mass_seeing_1km | 12 | 72 | +0.051 | 0.081 | 0.82 | 0.78 | +0.053 | 0.153 | 0.83 | 0.84 | 0.109 |
| Osborn–Sarazin | constant | held-out | paranal | total_seeing | 12 | 72 | +0.003 | 0.063 | 0.56 | 0.57 | -0.017 | 0.128 | 0.75 | 0.77 | 0.074 |
| Osborn–Sarazin | constant | held-out | la_silla | total_seeing | 12 | 72 | -0.015 | 0.064 | 0.85 | 0.81 | -0.018 | 0.134 | 0.80 | 0.81 | 0.117 |

Spread and candidate limits (model vs measured; limits are evidence only):

| Cₙ² model | option | data | site | quantity | model Q1 / median / Q3 (″) | measured Q1 / median / Q3 (″) | IQR ratio | below 0.6″ | below 0.8″ | below 1.0″ |
|---|---|---|---|---|---|---|---|---|---|---|
| Osborn–Sarazin | none | fit | paranal | mass_seeing_1km | 0.598 / 0.675 / 0.702 | 0.574 / 0.611 / 0.655 | 1.28 | 28% vs 44% | 94% vs 94% | 100% vs 100% |
| Osborn–Sarazin | constant | fit | paranal | total_seeing | 0.617 / 0.655 / 0.687 | 0.591 / 0.634 / 0.719 | 0.54 | 17% vs 33% | 94% vs 89% | 100% vs 100% |
| Osborn–Sarazin | constant | fit | la_silla | total_seeing | 0.588 / 0.669 / 0.718 | 0.607 / 0.656 / 0.737 | 1.00 | 28% vs 22% | 94% vs 89% | 100% vs 100% |
| Osborn–Sarazin | constant | cross-validation (years) | paranal | total_seeing | 0.621 / 0.661 / 0.685 | 0.591 / 0.634 / 0.719 | 0.50 | 22% vs 33% | 94% vs 89% | 100% vs 100% |
| Osborn–Sarazin | constant | cross-validation (years) | la_silla | total_seeing | 0.588 / 0.668 / 0.722 | 0.607 / 0.656 / 0.737 | 1.03 | 28% vs 22% | 94% vs 89% | 100% vs 100% |
| Osborn–Sarazin | none | held-out | paranal | mass_seeing_1km | 0.645 / 0.663 / 0.707 | 0.552 / 0.627 / 0.707 | 0.40 | 17% vs 33% | 92% vs 100% | 100% vs 100% |
| Osborn–Sarazin | constant | held-out | paranal | total_seeing | 0.616 / 0.649 / 0.690 | 0.592 / 0.666 / 0.722 | 0.57 | 8% vs 33% | 100% vs 100% | 100% vs 100% |
| Osborn–Sarazin | constant | held-out | la_silla | total_seeing | 0.583 / 0.675 / 0.700 | 0.593 / 0.652 / 0.704 | 1.05 | 33% vs 33% | 92% vs 83% | 100% vs 100% |

Bias by season and by year (″):

| Cₙ² model | option | data | site | quantity | by season | by year |
|---|---|---|---|---|---|---|
| Osborn–Sarazin | none | fit | paranal | mass_seeing_1km | MAM +0.035 | 2021 +0.042, 2023 +0.062, 2025 +0.001 |
| Osborn–Sarazin | constant | fit | paranal | total_seeing | MAM -0.006 | 2021 +0.003, 2023 -0.021, 2025 -0.001 |
| Osborn–Sarazin | constant | fit | la_silla | total_seeing | MAM +0.006 | 2021 -0.007, 2023 +0.001, 2025 +0.025 |
| Osborn–Sarazin | constant | cross-validation (years) | paranal | total_seeing | MAM -0.006 | 2021 +0.002, 2023 -0.025, 2025 +0.005 |
| Osborn–Sarazin | constant | cross-validation (years) | la_silla | total_seeing | MAM +0.006 | 2021 -0.008, 2023 -0.003, 2025 +0.030 |
| Osborn–Sarazin | none | held-out | paranal | mass_seeing_1km | MAM +0.051 | 2022 +0.048, 2024 +0.054 |
| Osborn–Sarazin | constant | held-out | paranal | total_seeing | MAM +0.003 | 2022 +0.006, 2024 +0.000 |
| Osborn–Sarazin | constant | held-out | la_silla | total_seeing | MAM -0.015 | 2022 -0.034, 2024 +0.004 |
