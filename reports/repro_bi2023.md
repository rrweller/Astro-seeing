# Bi et al. 2023 at seven sites: the 32-variant grid against their ERA5 medians and quartiles

Roadmap item K9c, ticket #111, spec #107. Decisions: D19, D35, D57 items 1, 3 and 7, D61, D99, D99a.

**Outcome: missed, explained**, on Riley's answer to the question on #111 (option 2, 2026-12-15; D99a). The lowland sites are explained by a sized reading of one equation, the plateau sites only partly (below). No variant of the committed grid matches Bi et al.'s ERA5 column at any of the seven sites (0 of 7; the tolerance is ±0.05″ on the median, Q1 and Q3). Our seeing is about half of theirs everywhere: 0.58″ against 1.17″ at Haikou, 0.62″ against 1.23″ at Rongcheng, 0.32–0.40″ against 0.85–0.96″ on the Tibetan Plateau. The bug hunt (§6) found no bug: an independent re-implementation of their printed eqs. 4–7, reading the raw stores without our reader, agrees with ours to 2 × 10⁻⁶. Because fewer than 5 of 7 sites match, every difference has to be explained (`reports/phase1_plan.md` §5). One reading of their outer-scale equation, tried after the fact and outside the committed grid, reproduces both lowland balloon sites to within 0.02″ on all three statistics (§7). It doesn't fully explain the plateau sites, and it involves the shared Tatarskii + HMNSP99 physics, so under the ticket's rules (D61 item 4) it went to Riley as a question (§9). He chose to keep that reading as labelled after-the-fact results in the code and the golden file, informational and never gating, and to close the ticket as missed, explained. A match would only ever mean "consistent with" Bi's method, never proof (D57 item 7).

## 1. Settings, and the commit that fixed them

- **Grid, sensitivities and preference order fixed in commit `00d7e13`** (branch `k9c-bi`), pushed before the first real-data run. They are data in `src/astroseeing/repro/bi.py` (`VARIANT_GRID`, `SITES`, `gating_variant_index`, `NEAREST_CELL`, `HAIKOU_PERIOD`), and they didn't change afterwards. The first real-data run was `notebooks/bi2023.py` at that commit. Its numbers are in `tests/golden/bi2023.json` (commit `73cdb5f`).
- **Bi's constants** (AGENTS.md: each paper with its own first): Cₙ² = 2.8 [79×10⁻⁶ (P/T²)(∂T/∂h + γ)]² L₀^(4/3) with γ = 9.8×10⁻³ K m⁻¹ (their eq. 4, with the printed 9.8×10³ typo fixed); HMNSP99 L₀^(4/3) = 0.1^(4/3)·10^(0.362 + 16.728 S − 192.347 ∂T/∂h) in the troposphere and 0.1^(4/3)·10^(0.757 + 13.819 S − 57.784 ∂T/∂h) in the stratosphere (eq. 5); S from eq. 6; ε = 5.25 λ^(−1/5) [∫Cₙ² dh]^(3/5) at λ = 550 nm, zenith (eq. 7). Code: `physics.profile.BI2023_MODEL`, `constants.BI2023`. The physics, the site reader and the constants are unchanged. Only `BI2023`'s note text now says that the PDF was checked (D35).
- **Our choices where they print nothing:** troposphere or stratosphere by the WMO lapse-rate tropopause (docs/RESEARCH.md §4.4); T and P at each slab's midpoint (log-p for P), gradients by finite difference (D3); the quantile method is NumPy's linear one.
- **Column:** Bi's listed ERA5 grid point (Table 2; `Nearest` on that point), on our 29 pressure levels (1000–50 hPa). Our levels stop at 50 hPa, which matters by about 0.002″ (D35).
- **Input:** `era5/pl/tibet/` (92 half-month stores, 2017-03 to 2020-12; Ali, Daocheng, Muztagh-ata, Lenghu, Da Qaidam), `era5/pl/haikou/` (2018-03 to 2018-04), `era5/pl/rongcheng/` (2018-11), all 24 UTC hours, cells layout, plus each region's static store. Every store id and its `content_sha256` is in the golden file. The reader found no missing, duplicate or extra hour.
- **Sites, periods and altitudes** (the ticket's table): Ali, Daocheng and Muztagh-ata 2017-03 to 2019-02 (17,520 h each); Lenghu 2018-10 to 2020-12 (19,752 h); Da Qaidam 2020-08 (744 h); Haikou 2018-04 (720 h); Rongcheng 2018-11 (720 h).

| Site | Listed point | ERA5 model ground (m) | First level above it | Real altitude (m) |
|---|---|---|---|---|
| Ali | 80.00E 32.25N | 4789 | 550 hPa (~4970 m) | 5100 |
| Daocheng | 100.00E 29.00N | 4298 | 600 hPa (~4300 m) | 4750 |
| Muztagh-ata | 75.00E 38.25N | 4352 | 550 hPa (~4910 m) | 4526 |
| Lenghu | 94.00E 38.50N | 3092 | 700 hPa (~3130 m) | 4200 |
| Da Qaidam | 95.25E 37.75N | 3464 | 650 hPa (~3710 m) | 3200 |
| Haikou | 110.25E 20.00N | 23 | 1000 hPa (~100 m) | 15 |
| Rongcheng | 122.00E 36.50N | −1 | 1000 hPa (~200 m) | 80 |

## 2. The variant grid

Each variant combines three axes. The pass is judged on one variant across all seven sites (D61 item 3):

1. **The bottom of the column:**
   - `main`: the lowest valid level above the cell's model ground (D57 item 1);
   - `A`: unmasked, from 1000 hPa;
   - `B`: only the part of the `main` column above the real site altitude, including the partial slab;
   - `C`: from the first stored level above the real site altitude, whole slabs only. This one was **added before the grid was committed**, from Bi et al.'s later Lenghu paper (*MNRAS* 527, 4616, read on 2026-12-11). Its §3 says that because the grid point is ~3.2 km and the summit 4200 m, "we explore the site characteristics between about 600 hPa (∼4.2 km a.s.l.) and about 10 hPa". That paper uses a different, calibrated Cₙ² model and 500 nm, and states nothing about hours or level type (D99 item 1).
2. **DIMM-site hours** (Ali, Daocheng, Muztagh-ata, Lenghu): all hours, or the night mask (Sun below −12°, D8).
3. **Balloon-site hours** (Da Qaidam, Haikou, Rongcheng): all hours, the night mask, or local mean solar time 19–23 h or 04–07 h (D57 item 3).

That gives 4 × 2 × 4 = 32 variants, in this preference order (slowest axis first). Masked-level counts mean levels left out wholly: under `B` the levels between the model ground and the site still bound the partial slab, so `B` counts the same masked levels as `main`, while `C` also counts those up to the site. A site under `B` or `C` that sits below the model ground (Haikou, Da Qaidam) or below the first level (Rongcheng) gets the `main` column. The new maths has tests on synthetic stores: known answers (B − C is exactly the partial slab, worked by hand on an isothermal, windless column; A − main is exactly the underground slabs) and a property test (J above the site never increases as the site rises; C ≤ B ≤ main).

**Sensitivities (informational):** the grid point nearest the printed site coordinates. It is the same point as the listed one at all seven sites, so its values are identical and it tells us nothing new; a unit test checks that it does move when the printed coordinates fall in another cell. Also Haikou over March–April 2018 (0.586″ [0.567, 0.604], 1,464 h, against 0.581″ for April).

## 3. Results against the target

Target: Bi's Table 3 ERA5 column, median [Q1, Q3], 550 nm. Tolerance `{"abs": 0.05, "on": ["median", "q1", "q3"]}` (D19). Bi's values: Ali 0.87 [0.79, 1.00]; Daocheng 0.96 [0.85, 1.10]; Muztagh-ata 0.85 [0.78, 0.92]; Lenghu 0.96 [0.88, 1.07]; Da Qaidam 0.88 [0.85, 0.93]; Haikou 1.17 [1.15, 1.20]; Rongcheng 1.23 [1.17, 1.30].

Our median [Q1, Q3] per variant and site (arcsec; DIMM-site results repeat across the balloon axis and balloon-site results across the DIMM axis):

| # | variant | sites matched | ali | daocheng | muztagh_ata | lenghu | da_qaidam | haikou | rongcheng |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `bottom=main/dimm=all/balloon=all` **gating** | 0 | 0.32 [0.30, 0.36] | 0.36 [0.34, 0.40] | 0.34 [0.32, 0.37] | 0.40 [0.37, 0.43] | 0.36 [0.34, 0.38] | 0.58 [0.57, 0.60] | 0.62 [0.59, 0.64] |
| 2 | `bottom=main/dimm=all/balloon=night`  | 0 | 0.32 [0.30, 0.36] | 0.36 [0.34, 0.40] | 0.34 [0.32, 0.37] | 0.40 [0.37, 0.43] | 0.36 [0.34, 0.39] | 0.59 [0.57, 0.60] | 0.62 [0.59, 0.65] |
| 3 | `bottom=main/dimm=all/balloon=lmst_19_23`  | 0 | 0.32 [0.30, 0.36] | 0.36 [0.34, 0.40] | 0.34 [0.32, 0.37] | 0.40 [0.37, 0.43] | 0.35 [0.33, 0.38] | 0.59 [0.58, 0.60] | 0.61 [0.59, 0.64] |
| 4 | `bottom=main/dimm=all/balloon=lmst_04_07`  | 0 | 0.32 [0.30, 0.36] | 0.36 [0.34, 0.40] | 0.34 [0.32, 0.37] | 0.40 [0.37, 0.43] | 0.37 [0.36, 0.39] | 0.58 [0.57, 0.59] | 0.63 [0.61, 0.66] |
| 5 | `bottom=main/dimm=night/balloon=all`  | 0 | 0.33 [0.31, 0.36] | 0.37 [0.35, 0.41] | 0.35 [0.33, 0.37] | 0.41 [0.38, 0.44] | 0.36 [0.34, 0.38] | 0.58 [0.57, 0.60] | 0.62 [0.59, 0.64] |
| 6 | `bottom=main/dimm=night/balloon=night`  | 0 | 0.33 [0.31, 0.36] | 0.37 [0.35, 0.41] | 0.35 [0.33, 0.37] | 0.41 [0.38, 0.44] | 0.36 [0.34, 0.39] | 0.59 [0.57, 0.60] | 0.62 [0.59, 0.65] |
| 7 | `bottom=main/dimm=night/balloon=lmst_19_23`  | 0 | 0.33 [0.31, 0.36] | 0.37 [0.35, 0.41] | 0.35 [0.33, 0.37] | 0.41 [0.38, 0.44] | 0.35 [0.33, 0.38] | 0.59 [0.58, 0.60] | 0.61 [0.59, 0.64] |
| 8 | `bottom=main/dimm=night/balloon=lmst_04_07`  | 0 | 0.33 [0.31, 0.36] | 0.37 [0.35, 0.41] | 0.35 [0.33, 0.37] | 0.41 [0.38, 0.44] | 0.37 [0.36, 0.39] | 0.58 [0.57, 0.59] | 0.63 [0.61, 0.66] |
| 9 | `bottom=A/dimm=all/balloon=all`  | 0 | 0.56 [0.53, 0.59] | 0.57 [0.55, 0.60] | 0.57 [0.55, 0.60] | 0.57 [0.53, 0.60] | 0.52 [0.49, 0.56] | 0.58 [0.57, 0.60] | 0.62 [0.59, 0.64] |
| 10 | `bottom=A/dimm=all/balloon=night`  | 0 | 0.56 [0.53, 0.59] | 0.57 [0.55, 0.60] | 0.57 [0.55, 0.60] | 0.57 [0.53, 0.60] | 0.53 [0.50, 0.56] | 0.59 [0.57, 0.60] | 0.62 [0.59, 0.65] |
| 11 | `bottom=A/dimm=all/balloon=lmst_19_23`  | 0 | 0.56 [0.53, 0.59] | 0.57 [0.55, 0.60] | 0.57 [0.55, 0.60] | 0.57 [0.53, 0.60] | 0.52 [0.48, 0.56] | 0.59 [0.58, 0.60] | 0.61 [0.59, 0.64] |
| 12 | `bottom=A/dimm=all/balloon=lmst_04_07`  | 0 | 0.56 [0.53, 0.59] | 0.57 [0.55, 0.60] | 0.57 [0.55, 0.60] | 0.57 [0.53, 0.60] | 0.54 [0.52, 0.57] | 0.58 [0.57, 0.59] | 0.63 [0.61, 0.66] |
| 13 | `bottom=A/dimm=night/balloon=all`  | 0 | 0.57 [0.55, 0.60] | 0.58 [0.56, 0.61] | 0.58 [0.56, 0.60] | 0.58 [0.55, 0.61] | 0.52 [0.49, 0.56] | 0.58 [0.57, 0.60] | 0.62 [0.59, 0.64] |
| 14 | `bottom=A/dimm=night/balloon=night`  | 0 | 0.57 [0.55, 0.60] | 0.58 [0.56, 0.61] | 0.58 [0.56, 0.60] | 0.58 [0.55, 0.61] | 0.53 [0.50, 0.56] | 0.59 [0.57, 0.60] | 0.62 [0.59, 0.65] |
| 15 | `bottom=A/dimm=night/balloon=lmst_19_23`  | 0 | 0.57 [0.55, 0.60] | 0.58 [0.56, 0.61] | 0.58 [0.56, 0.60] | 0.58 [0.55, 0.61] | 0.52 [0.48, 0.56] | 0.59 [0.58, 0.60] | 0.61 [0.59, 0.64] |
| 16 | `bottom=A/dimm=night/balloon=lmst_04_07`  | 0 | 0.57 [0.55, 0.60] | 0.58 [0.56, 0.61] | 0.58 [0.56, 0.60] | 0.58 [0.55, 0.61] | 0.54 [0.52, 0.57] | 0.58 [0.57, 0.59] | 0.63 [0.61, 0.66] |
| 17 | `bottom=B/dimm=all/balloon=all`  | 0 | 0.32 [0.30, 0.35] | 0.35 [0.33, 0.39] | 0.34 [0.32, 0.36] | 0.37 [0.34, 0.39] | 0.36 [0.34, 0.38] | 0.58 [0.57, 0.60] | 0.62 [0.59, 0.64] |
| 18 | `bottom=B/dimm=all/balloon=night`  | 0 | 0.32 [0.30, 0.35] | 0.35 [0.33, 0.39] | 0.34 [0.32, 0.36] | 0.37 [0.34, 0.39] | 0.36 [0.34, 0.39] | 0.59 [0.57, 0.60] | 0.62 [0.59, 0.65] |
| 19 | `bottom=B/dimm=all/balloon=lmst_19_23`  | 0 | 0.32 [0.30, 0.35] | 0.35 [0.33, 0.39] | 0.34 [0.32, 0.36] | 0.37 [0.34, 0.39] | 0.35 [0.33, 0.38] | 0.59 [0.58, 0.60] | 0.61 [0.59, 0.64] |
| 20 | `bottom=B/dimm=all/balloon=lmst_04_07`  | 0 | 0.32 [0.30, 0.35] | 0.35 [0.33, 0.39] | 0.34 [0.32, 0.36] | 0.37 [0.34, 0.39] | 0.37 [0.36, 0.39] | 0.58 [0.57, 0.59] | 0.63 [0.61, 0.66] |
| 21 | `bottom=B/dimm=night/balloon=all`  | 0 | 0.33 [0.31, 0.36] | 0.36 [0.33, 0.39] | 0.35 [0.33, 0.37] | 0.37 [0.35, 0.39] | 0.36 [0.34, 0.38] | 0.58 [0.57, 0.60] | 0.62 [0.59, 0.64] |
| 22 | `bottom=B/dimm=night/balloon=night`  | 0 | 0.33 [0.31, 0.36] | 0.36 [0.33, 0.39] | 0.35 [0.33, 0.37] | 0.37 [0.35, 0.39] | 0.36 [0.34, 0.39] | 0.59 [0.57, 0.60] | 0.62 [0.59, 0.65] |
| 23 | `bottom=B/dimm=night/balloon=lmst_19_23`  | 0 | 0.33 [0.31, 0.36] | 0.36 [0.33, 0.39] | 0.35 [0.33, 0.37] | 0.37 [0.35, 0.39] | 0.35 [0.33, 0.38] | 0.59 [0.58, 0.60] | 0.61 [0.59, 0.64] |
| 24 | `bottom=B/dimm=night/balloon=lmst_04_07`  | 0 | 0.33 [0.31, 0.36] | 0.36 [0.33, 0.39] | 0.35 [0.33, 0.37] | 0.37 [0.35, 0.39] | 0.37 [0.36, 0.39] | 0.58 [0.57, 0.59] | 0.63 [0.61, 0.66] |
| 25 | `bottom=C/dimm=all/balloon=all`  | 0 | 0.31 [0.28, 0.34] | 0.34 [0.32, 0.38] | 0.33 [0.31, 0.35] | 0.36 [0.34, 0.39] | 0.36 [0.34, 0.38] | 0.58 [0.57, 0.60] | 0.62 [0.59, 0.64] |
| 26 | `bottom=C/dimm=all/balloon=night`  | 0 | 0.31 [0.28, 0.34] | 0.34 [0.32, 0.38] | 0.33 [0.31, 0.35] | 0.36 [0.34, 0.39] | 0.36 [0.34, 0.39] | 0.59 [0.57, 0.60] | 0.62 [0.59, 0.65] |
| 27 | `bottom=C/dimm=all/balloon=lmst_19_23`  | 0 | 0.31 [0.28, 0.34] | 0.34 [0.32, 0.38] | 0.33 [0.31, 0.35] | 0.36 [0.34, 0.39] | 0.35 [0.33, 0.38] | 0.59 [0.58, 0.60] | 0.61 [0.59, 0.64] |
| 28 | `bottom=C/dimm=all/balloon=lmst_04_07`  | 0 | 0.31 [0.28, 0.34] | 0.34 [0.32, 0.38] | 0.33 [0.31, 0.35] | 0.36 [0.34, 0.39] | 0.37 [0.36, 0.39] | 0.58 [0.57, 0.59] | 0.63 [0.61, 0.66] |
| 29 | `bottom=C/dimm=night/balloon=all`  | 0 | 0.31 [0.29, 0.34] | 0.35 [0.32, 0.38] | 0.34 [0.32, 0.36] | 0.36 [0.34, 0.39] | 0.36 [0.34, 0.38] | 0.58 [0.57, 0.60] | 0.62 [0.59, 0.64] |
| 30 | `bottom=C/dimm=night/balloon=night`  | 0 | 0.31 [0.29, 0.34] | 0.35 [0.32, 0.38] | 0.34 [0.32, 0.36] | 0.36 [0.34, 0.39] | 0.36 [0.34, 0.39] | 0.59 [0.57, 0.60] | 0.62 [0.59, 0.65] |
| 31 | `bottom=C/dimm=night/balloon=lmst_19_23`  | 0 | 0.31 [0.29, 0.34] | 0.35 [0.32, 0.38] | 0.34 [0.32, 0.36] | 0.36 [0.34, 0.39] | 0.35 [0.33, 0.38] | 0.59 [0.58, 0.60] | 0.61 [0.59, 0.64] |
| 32 | `bottom=C/dimm=night/balloon=lmst_04_07`  | 0 | 0.31 [0.29, 0.34] | 0.35 [0.32, 0.38] | 0.34 [0.32, 0.36] | 0.36 [0.34, 0.39] | 0.37 [0.36, 0.39] | 0.58 [0.57, 0.59] | 0.63 [0.61, 0.66] |


**Gating variant:** `bottom=main/dimm=all/balloon=all` (row 1). No variant matches any site, so all 32 tie at 0 and the preference order picks the first. Its seven results are `gating`; the other 225 results of the grid and the sensitivities are `informational`, and so are the 28 results added after the fact (§7): 253 informational results in all.

**Each site's best variant** (informational; the smallest worst deviation among median, Q1 and Q3, D99 item 5):

| Site | Best variant | Ours | Worst deviation |
|---|---|---|---|
| Ali | `bottom=A/dimm=night` | 0.572 [0.545, 0.600] | 0.400 |
| Daocheng | `bottom=A/dimm=night` | 0.581 [0.556, 0.609] | 0.491 |
| Muztagh-ata | `bottom=A/dimm=night` | 0.581 [0.562, 0.603] | 0.317 |
| Lenghu | `bottom=A/dimm=night` | 0.584 [0.553, 0.613] | 0.457 |
| Da Qaidam | `bottom=A/balloon=lmst_04_07` | 0.544 [0.519, 0.573] | 0.357 |
| Haikou | `bottom=main/balloon=lmst_19_23` | 0.589 [0.578, 0.600] | 0.600 |
| Rongcheng | `bottom=main/balloon=lmst_04_07` | 0.632 [0.606, 0.656] | 0.644 |

![Bi's ERA5 column against the four bottoms](figures/bi2023_sites.png)

How the axes move the median:
- **Bottom:** on the plateau, `A` (from 1000 hPa, through 4–5 km of extrapolated underground air) adds 0.17–0.24″ to `main`. `B` and `C` remove 0.00–0.04″. At the lowland sites nothing is underground, so all four are equal.
- **Hours:** the night mask adds at most 0.01″; the launch windows move the balloon sites by at most 0.02″.
- **Spread:** our IQR is narrow, like Bi's in relative terms (Haikou Q3/Q1: ours 1.055, theirs 1.043), so the gap is mostly a factor, not a shape.

## 4. Context the ticket asks for

- **DIMM wavelengths:** the Ali and NIAOT DIMMs measured at 500 nm and the French DIMM (Muztagh-ata's main source) at 550 nm, without wavelength scaling (Feng et al. 2020 Table 3; Cao et al. 2020 Table 2, from the Bi altitudes research note). Lenghu's DIMM reports at 550 nm (Deng et al. 2021). Bi label everything 550 nm. The difference is (550/500)^(−1/5) = 0.981, about 2% (~0.02″ at 1″). It concerns their "measured" column, not our target.
- **Bi's "measured" medians are not the campaign papers' numbers:** Ali 1.08″ and Muztagh-ata 0.82″ in Bi's Table 3, against 1.17″ and 0.90″ in Feng et al. 2020 Table 6 (two-year averages of monthly medians, a different statistic); Daocheng agrees at 1.01″. Context only: our target is Bi's ERA5 column.
- **The tropopause switch is ours** (WMO lapse-rate rule). A tropopause was found in every hour at every site. Share of contributing slabs on the stratosphere formula, for the gating variant (every variant's counts are in the appendix and the golden file): Ali 27%, Daocheng 18%, Muztagh-ata 37%, Lenghu 33%, Da Qaidam 13%, Haikou 7%, Rongcheng 23%.
- **`constants.py`'s Bi note** now says the PDF was checked (D35). No value changed.

## 5. Masked, non-finite and unstable-layer counts

All in the golden file for every result. Non-finite levels: 0 at every site. Hours dropped as non-finite: 0. Hours without a tropopause: 0. Masked levels (`main`, all hours): Ali 245,280 (14 of 29 levels per hour), Daocheng 229,780, Muztagh-ata 237,322, Lenghu 228,034, Da Qaidam 8,928 (12 per hour), Haikou 0, Rongcheng 0. Contributing slabs with ∂θ/∂z ≤ 0 (`main`, all hours): Ali 2,741, Daocheng 2,781, Muztagh-ata 1,338, Lenghu 3,055, Da Qaidam 324, Haikou 47, Rongcheng 407. The Tatarskii form squares M, so these slabs count with no special rule.

## 6. Bug hunt (spec #107 / D61 item 1; mattpocock-skills:diagnosing-bugs)

The feedback loop was a differential one: the paper module against a throwaway re-implementation of eqs. 4–7 written from the PDF text with plain NumPy. It reads the raw Zarr cells itself (not through `read_site`), has its own WMO tropopause search, and uses midpoint slabs. It was run on real stores.

| Check | How | Result |
|---|---|---|
| Physics and reader against the printed equations | the re-implementation at Haikou (April 2018, 720 h) and Ali (2017-03 to 2019-02, 17,520 h), bottoms `main` and `A` | Haikou 0.58122″ both; Ali 0.32339″ (main) and 0.56231″ (A) both; largest hourly relative difference in J 2.1 × 10⁻⁶ (float32 storage) |
| Constants against the PDF | `papers/bi2023_remotesensing.pdf`, text extracted with pypdf | 2.8; 79×10⁻⁶; γ printed 9.8×10³ (typo; 9.8×10⁻³ used); 0.1^(4/3) (printed "0.14/3"); 0.362, 16.728, −192.347 and 0.757, 13.819, −57.784; 5.25; 550 nm; Table 2's points and periods: all as coded |
| Units | the code path | P in hPa, T in K, heights in metres (Φ/g₀), S in s⁻¹, ε in radians × 206,264.806 |
| Inputs | median z, T and wind at the Haikou and Ali points | Haikou April: 1000 hPa at 103 m and 297 K; 200 hPa 12.4 km, 221 K, 22 m/s. Physically plausible |
| Store ids | the golden file's inputs | the expected stores, every hour present once |
| Known-answer tests | `tests/test_physics_known_answers.py`, `test_physics_properties.py`, `test_repro_*.py`, the new `test_repro_bi.py` | pass (full suite in the PR) |
| The reader's counts | golden statistics | no non-finite levels, a tropopause in every hour, no hour dropped |

**No bug found.** The throwaway scripts stay out of the repository (tagged `[DEBUG-k9c]`, in the session's scratch directory).

## 7. Differences and their causes: diagnostics added after the fact

**Added after the fact, informational only (D61 item 5):** these diagnostics were run after the grid missed, to size candidate explanations. They are never gating. The coarsening check stays a diagnostic outside the golden file. The `r1` reading is in the code and the golden file (D99a): `astroseeing.repro.bi.AFTER_THE_FACT_MODEL`, one result per site and bottom over all hours, named `after_the_fact:l0_whole_power/bottom=<b>/dimm=all/balloon=all`, each labelled in its note.

| Candidate | Size, measured | Explains? |
|---|---|---|
| Hours or bottom | the whole grid: at most +0.02″ from hours; the bottom moves the plateau by up to +0.24″ (`A`), still 0.3″ short | No |
| Haikou's period | March–April: +0.005″ | No |
| Vertical resolution (pressure levels against their "137 levels") | coarsening our 29 levels to every 2nd or 3rd level changes the median by ≤ 0.01″ (Haikou, Rongcheng, Ali, `A`) | Not by smoothing alone; finer model levels can't be sized without a download |
| **Reading eq. 5 as L₀ = 0.1·10^Y, then raising to 4/3** (that is, (0.1·10^Y)^(4/3) = 0.1^(4/3)·10^(4Y/3), every HMNSP99 coefficient × 4/3) | see the table below | **Lowland sites: yes, within 0.02″. Plateau: partly** |

Under that reading (`r1`), for each bottom, all hours. Since D99a these are the golden file's `after_the_fact:l0_whole_power/bottom=<b>/dimm=all/balloon=all` results, computed by `paper_results`; they equal the earlier throwaway diagnostic to the digits shown. ✓ marks a result within the ±0.05″ tolerance on all three statistics (never gating):

| Site | Bi | r1, main | r1, A | r1, B | r1, C |
|---|---|---|---|---|---|
| Ali | 0.87 [0.79, 1.00] | 0.674 [0.621, 0.747] | 1.144 [1.018, 1.238] | 0.671 [0.619, 0.742] | 0.634 [0.588, 0.702] |
| Daocheng | 0.96 [0.85, 1.10] | 0.748 [0.697, 0.829] | 1.151 [1.038, 1.248] | 0.727 [0.672, 0.806] | 0.710 [0.649, 0.789] |
| Muztagh-ata | 0.85 [0.78, 0.92] | 0.713 [0.659, 0.758] | 1.177 [1.117, 1.243] | 0.708 [0.656, 0.752] | 0.690 [0.643, 0.734] |
| Lenghu | 0.96 [0.88, 1.07] | 0.837 [0.772, 0.898] | 1.179 [1.076, 1.257] | 0.768 [0.719, 0.815] | 0.756 [0.708, 0.803] |
| Da Qaidam | 0.88 [0.85, 0.93] | 0.758 [0.720, 0.797] | 0.994 [0.922, 1.078] | same as main | same as main |
| Haikou | 1.17 [1.15, 1.20] | **1.164 [1.141, 1.202]** ✓ | same | same | same |
| Rongcheng | 1.23 [1.17, 1.30] | **1.222 [1.153, 1.284]** ✓ | same | same | same |

- **Hours and counts** of every `r1` result equal those of the grid result with the same bottom and all hours (appendix): the reading changes only L₀, never which levels or slabs count. For example Ali `main`: 17,520 h, 245,280 masked levels, 178,118 troposphere and 67,162 stratosphere slabs, 2,741 with ∂θ/∂z ≤ 0; no hour dropped, no non-finite level and a tropopause in every hour, at every site and bottom. The full table is printed by `notebooks/bi2023.py` and stored in the golden file.
- At the two lowland sites, where the bottom doesn't matter, `r1` reproduces all three statistics to within 0.01–0.02″. As printed, our seeing there is 0.497 and 0.501 of theirs, close to 10^(−0.3) = 0.501: a factor of about √10 in J. `r1` multiplies Cₙ² by 10^(Y/3), with Y about 1.5 near the ground, which is close to that.
- On the plateau, `r1` lands between our `main` (0.12–0.21″ low) and `A` (0.11–0.33″ high). This fits Bi integrating something under the first pressure level above the model ground, which `main` leaves out. On model levels (their text says "137 vertical levels from the surface"), the column runs down to the model surface with many levels in the lowest kilometre. That can't be tested on the stores we have.
- `r1` is a guess at their implementation, not what they printed. The printed eq. 5 is the standard HMNSP99 form (the same as Dewan et al.'s L₀^(4/3) = 0.1^(4/3)·10^Y), and our code follows it.

**Does our product depend on this?** The product's Cₙ² model and its calibration are separate decisions (D58). Calibration considers Tatarskii + HMNSP99 as one of two models, so the HMNSP99 reading is shared physics. That is one reason this went to Riley rather than closing as explained.

## 8. What the paper doesn't state, and how we read it

- **The hours** behind Table 3: all hours, the night mask and two launch windows were tried; none matters by more than 0.02″.
- **The lower limit:** eq. 7 runs "from 0", with h "height above ground". Four bottoms were tried.
- **The level type:** "137 vertical levels from the surface to 0.01 hPa" (model levels, §2.3; the introduction even says "137 vertical pressure levels") against Table 1's "1000 hPa to 1 hPa" (the pressure-level range). We have pressure levels only.
- **The tropopause switch:** not stated; ours is the WMO rule.
- **How eq. 5 was implemented:** see §7.
- **The slab convention and the quantile method:** not stated; ours as in §1.

## 9. What's uncertain, the question for Riley, and his answer

- **Uncertain:** whether Bi's code used `r1` (two sites match it closely, but two sites aren't proof); what Bi integrated below the first pressure level on the plateau; whether they used model levels.
- **Why it's a question (D61 item 4):** the miss points at the shared Tatarskii + HMNSP99 physics, and testing the explanations needs variants outside the committed grid (`r1`) or a new download (model levels at a Bi site). The question is on #111. The options are in the PR and on the ticket.
- **Riley's answer (2026-12-15, D99a): option 2.** `r1` is kept as labelled, informational results in the code and the golden file, and the ticket closes as **missed, explained**. Not done: a model-level download at a Bi site (option 3; the Paranal levels experiment, K10h, answers part of it) and asking Bi et al. for their code (option 4).
- **Checked while answering:** two other teams' papers print the same HMNSP99 form as Bi's eq. 5: Priyatikanto et al. 2026 eq. 4, and Quatresooz, Vanhoenacker-Janvier & Oestges 2022 (arXiv 2204.00349, eqs. 11–12). Priyatikanto's ERA5 median at Timau (0.79″) is close to what the printed form gives us there (0.741″, K9b). The original Dewan et al. 1993 report (DTIC ADA279399) refused automated downloads and is still unread. So the printed form stays our physics, and its overall level is the calibration's job (D58). Bi's own measured column (0.75–1.15″, Table 3) sits near their ERA5 column, 1.8 to 3.3 times the printed form's uncalibrated medians.

The golden file is written either way (D61 item 7): `tests/golden/bi2023.json`, 260 results (the 224 grid results, 8 sensitivities and 28 added after the fact), one gating result per site. `tests/test_repro_bi.py::test_the_golden_file_recomputes_from_the_nas_stores` recomputes all 260 from the NAS stores (marked `data`; skipped without `/data`).

## Appendix: every distinct result

A DIMM site's result depends only on the bottom and the DIMM hour set, a balloon site's only on the bottom and the balloon hour set; each of the 224 site-variant results in the golden file is one of these rows. Counts are summed over the hours used.

| Site | Bottom | Hours set | Median [Q1, Q3]″ | Hours | Masked levels | Troposphere slabs | Stratosphere slabs | Slabs ∂θ/∂z ≤ 0 |
|---|---|---|---|---|---|---|---|---|
| ali | A | all | 0.562 [0.535, 0.593] | 17520 | 0 | 423398 | 67162 | 2769 |
| ali | A | night | 0.572 [0.545, 0.600] | 7958 | 0 | 191290 | 31534 | 52 |
| ali | B | all | 0.322 [0.298, 0.354] | 17520 | 245280 | 178118 | 67162 | 2741 |
| ali | B | night | 0.330 [0.307, 0.360] | 7958 | 111412 | 79878 | 31534 | 30 |
| ali | C | all | 0.306 [0.284, 0.336] | 17520 | 261781 | 161617 | 67162 | 477 |
| ali | C | night | 0.311 [0.288, 0.339] | 7958 | 118971 | 72319 | 31534 | 21 |
| ali | main | all | 0.323 [0.298, 0.357] | 17520 | 245280 | 178118 | 67162 | 2741 |
| ali | main | night | 0.332 [0.308, 0.364] | 7958 | 111412 | 79878 | 31534 | 30 |
| da_qaidam | A | all | 0.523 [0.492, 0.559] | 744 | 0 | 19302 | 1530 | 324 |
| da_qaidam | A | lmst_04_07 | 0.544 [0.519, 0.573] | 93 | 0 | 2413 | 191 | 9 |
| da_qaidam | A | lmst_19_23 | 0.515 [0.485, 0.557] | 124 | 0 | 3223 | 249 | 9 |
| da_qaidam | A | night | 0.532 [0.501, 0.565] | 293 | 0 | 7614 | 590 | 23 |
| da_qaidam | B | all | 0.357 [0.339, 0.382] | 744 | 8928 | 10374 | 1530 | 324 |
| da_qaidam | B | lmst_04_07 | 0.374 [0.356, 0.391] | 93 | 1116 | 1297 | 191 | 9 |
| da_qaidam | B | lmst_19_23 | 0.350 [0.335, 0.384] | 124 | 1488 | 1735 | 249 | 9 |
| da_qaidam | B | night | 0.363 [0.342, 0.385] | 293 | 3516 | 4098 | 590 | 23 |
| da_qaidam | C | all | 0.357 [0.339, 0.382] | 744 | 8928 | 10374 | 1530 | 324 |
| da_qaidam | C | lmst_04_07 | 0.374 [0.356, 0.391] | 93 | 1116 | 1297 | 191 | 9 |
| da_qaidam | C | lmst_19_23 | 0.350 [0.335, 0.384] | 124 | 1488 | 1735 | 249 | 9 |
| da_qaidam | C | night | 0.363 [0.342, 0.385] | 293 | 3516 | 4098 | 590 | 23 |
| da_qaidam | main | all | 0.357 [0.339, 0.382] | 744 | 8928 | 10374 | 1530 | 324 |
| da_qaidam | main | lmst_04_07 | 0.374 [0.356, 0.391] | 93 | 1116 | 1297 | 191 | 9 |
| da_qaidam | main | lmst_19_23 | 0.350 [0.335, 0.384] | 124 | 1488 | 1735 | 249 | 9 |
| da_qaidam | main | night | 0.363 [0.342, 0.385] | 293 | 3516 | 4098 | 590 | 23 |
| daocheng | A | all | 0.570 [0.545, 0.600] | 17520 | 0 | 444886 | 45674 | 3049 |
| daocheng | A | night | 0.581 [0.556, 0.609] | 8049 | 0 | 204112 | 21260 | 80 |
| daocheng | B | all | 0.349 [0.326, 0.386] | 17520 | 229780 | 215106 | 45674 | 2781 |
| daocheng | B | night | 0.360 [0.332, 0.393] | 8049 | 105594 | 98518 | 21260 | 46 |
| daocheng | C | all | 0.341 [0.315, 0.377] | 17520 | 245280 | 199606 | 45674 | 211 |
| daocheng | C | night | 0.350 [0.318, 0.382] | 8049 | 112686 | 91426 | 21260 | 43 |
| daocheng | main | all | 0.359 [0.337, 0.396] | 17520 | 229780 | 215106 | 45674 | 2781 |
| daocheng | main | night | 0.372 [0.346, 0.406] | 8049 | 105594 | 98518 | 21260 | 46 |
| haikou | A | all | 0.581 [0.565, 0.596] | 720 | 0 | 18732 | 1428 | 47 |
| haikou | A | lmst_04_07 | 0.584 [0.571, 0.594] | 90 | 0 | 2340 | 180 | 0 |
| haikou | A | lmst_19_23 | 0.589 [0.578, 0.600] | 120 | 0 | 3123 | 237 | 1 |
| haikou | A | night | 0.587 [0.575, 0.599] | 316 | 0 | 8222 | 626 | 1 |
| haikou | B | all | 0.581 [0.565, 0.596] | 720 | 0 | 18732 | 1428 | 47 |
| haikou | B | lmst_04_07 | 0.584 [0.571, 0.594] | 90 | 0 | 2340 | 180 | 0 |
| haikou | B | lmst_19_23 | 0.589 [0.578, 0.600] | 120 | 0 | 3123 | 237 | 1 |
| haikou | B | night | 0.587 [0.575, 0.599] | 316 | 0 | 8222 | 626 | 1 |
| haikou | C | all | 0.581 [0.565, 0.596] | 720 | 0 | 18732 | 1428 | 47 |
| haikou | C | lmst_04_07 | 0.584 [0.571, 0.594] | 90 | 0 | 2340 | 180 | 0 |
| haikou | C | lmst_19_23 | 0.589 [0.578, 0.600] | 120 | 0 | 3123 | 237 | 1 |
| haikou | C | night | 0.587 [0.575, 0.599] | 316 | 0 | 8222 | 626 | 1 |
| haikou | main | all | 0.581 [0.565, 0.596] | 720 | 0 | 18732 | 1428 | 47 |
| haikou | main | lmst_04_07 | 0.584 [0.571, 0.594] | 90 | 0 | 2340 | 180 | 0 |
| haikou | main | lmst_19_23 | 0.589 [0.578, 0.600] | 120 | 0 | 3123 | 237 | 1 |
| haikou | main | night | 0.587 [0.575, 0.599] | 316 | 0 | 8222 | 626 | 1 |
| lenghu | A | all | 0.571 [0.534, 0.603] | 19752 | 0 | 444995 | 108061 | 3074 |
| lenghu | A | night | 0.584 [0.553, 0.613] | 9043 | 0 | 201556 | 51648 | 55 |
| lenghu | B | all | 0.368 [0.345, 0.391] | 19752 | 228034 | 207514 | 108061 | 3029 |
| lenghu | B | night | 0.370 [0.347, 0.393] | 9043 | 104402 | 92803 | 51648 | 48 |
| lenghu | C | all | 0.363 [0.340, 0.386] | 19752 | 257233 | 187762 | 108061 | 795 |
| lenghu | C | night | 0.364 [0.341, 0.388] | 9043 | 117796 | 83760 | 51648 | 43 |
| lenghu | main | all | 0.399 [0.367, 0.430] | 19752 | 228034 | 216961 | 108061 | 3055 |
| lenghu | main | night | 0.408 [0.380, 0.435] | 9043 | 104402 | 97154 | 51648 | 49 |
| muztagh_ata | A | all | 0.574 [0.552, 0.598] | 17520 | 0 | 396859 | 93701 | 2378 |
| muztagh_ata | A | night | 0.581 [0.562, 0.603] | 7784 | 0 | 174405 | 43547 | 611 |
| muztagh_ata | B | all | 0.342 [0.320, 0.363] | 17520 | 237322 | 159537 | 93701 | 1338 |
| muztagh_ata | B | night | 0.347 [0.327, 0.367] | 7784 | 105643 | 68762 | 43547 | 75 |
| muztagh_ata | C | all | 0.334 [0.313, 0.354] | 17520 | 245280 | 151579 | 93701 | 1141 |
| muztagh_ata | C | night | 0.337 [0.318, 0.356] | 7784 | 108976 | 65429 | 43547 | 75 |
| muztagh_ata | main | all | 0.344 [0.321, 0.366] | 17520 | 237322 | 159537 | 93701 | 1338 |
| muztagh_ata | main | night | 0.350 [0.328, 0.370] | 7784 | 105643 | 68762 | 43547 | 75 |
| rongcheng | A | all | 0.616 [0.591, 0.645] | 720 | 0 | 15532 | 4628 | 407 |
| rongcheng | A | lmst_04_07 | 0.632 [0.606, 0.656] | 90 | 0 | 1916 | 604 | 28 |
| rongcheng | A | lmst_19_23 | 0.607 [0.588, 0.645] | 120 | 0 | 2598 | 762 | 56 |
| rongcheng | A | night | 0.621 [0.594, 0.649] | 376 | 0 | 8083 | 2445 | 142 |
| rongcheng | B | all | 0.616 [0.591, 0.645] | 720 | 0 | 15532 | 4628 | 407 |
| rongcheng | B | lmst_04_07 | 0.632 [0.606, 0.656] | 90 | 0 | 1916 | 604 | 28 |
| rongcheng | B | lmst_19_23 | 0.607 [0.588, 0.645] | 120 | 0 | 2598 | 762 | 56 |
| rongcheng | B | night | 0.621 [0.594, 0.649] | 376 | 0 | 8083 | 2445 | 142 |
| rongcheng | C | all | 0.616 [0.591, 0.645] | 720 | 0 | 15532 | 4628 | 407 |
| rongcheng | C | lmst_04_07 | 0.632 [0.606, 0.656] | 90 | 0 | 1916 | 604 | 28 |
| rongcheng | C | lmst_19_23 | 0.607 [0.588, 0.645] | 120 | 0 | 2598 | 762 | 56 |
| rongcheng | C | night | 0.621 [0.594, 0.649] | 376 | 0 | 8083 | 2445 | 142 |
| rongcheng | main | all | 0.616 [0.591, 0.645] | 720 | 0 | 15532 | 4628 | 407 |
| rongcheng | main | lmst_04_07 | 0.632 [0.606, 0.656] | 90 | 0 | 1916 | 604 | 28 |
| rongcheng | main | lmst_19_23 | 0.607 [0.588, 0.645] | 120 | 0 | 2598 | 762 | 56 |
| rongcheng | main | night | 0.621 [0.594, 0.649] | 376 | 0 | 8083 | 2445 | 142 |
