# Paranal hourly cloud flag from ESO's LHATPRO radiometers

Research note for roadmap item K10c (ticket #138). Decisions are in `docs/decisions.md` D122; numbers and plots are in `reports/cloud_flag_paranal.md`.

Every web page below was loaded on 2026-12-10 or 2026-12-11, and each quote was checked on the page. Quotes from Kerber et al. (2014) come from the local PDF (`papers/kerber2014_lhatpro_irt.pdf`, not committed). In the extracted text, spaces inside words were removed and nothing else was changed.

## Question

Can ESO's public LHATPRO archive give an hourly clear/cloudy label at Paranal for 2021, 2023 and 2025, good enough to check ERA5's cloud fields against? And does a label built from the data's own structure give 50–70% of Nights without a cloudy hour between 00 and 08 UT, as #138 expects?

## Sources

### Kerber, Querel & Hanuschik (2014)

"Quantifying photometric observing conditions on Paranal using an IR camera". SPIE Astronomical Telescopes + Instrumentation 2014, Proc. SPIE 9149, doi:10.1117/12.2055168, arXiv:1408.1752 (https://arxiv.org/abs/1408.1752, loaded). The SPIE article number (91490M) comes from a search result only and wasn't checked.

- Instrument: "an IR camera measuring sky brightness temperature at 10.5 μm. Due to its extended operating range down to -100 °C it is capable of detecting very cold and very thin, even sub-visual, cirrus clouds." (abstract).
- Only zenith data was used: "For the current analysis we have used only zenith-staring observations" (§1.1). In 2014, zenith staring took "81.6% of day" (§1.1).
- Method: detrended fluctuation analysis (DFA, after Peng et al.). Each piece of length τ "is fit with a line … and then has that local trend subtracted from itself" (§2). The slope α is "determined from the best-fit line over the τ-interval from 60–300 seconds" (§2).
- Threshold: "a very large fraction of nights with α < 0.10 indicating cloudless conditions" (§3.5); "For cloudless skies we find α ≤ 0.10" (§5).
- Sample: "all alpha values for 880 nights (00:00 to 08:00 UT)" (Fig. 10). Table 1 percentiles: 10th 0.045, 25th 0.050, 50th 0.083, 75th 0.338, 90th 0.561.
- Result: "About 60 % of nights are free of clouds on Paranal." (abstract only; the body shows Table 1 and Fig. 10, and doesn't show this calculation).
- Robust to water vapour: "DFA is robust with respect to variations in the IRT resulting from effects other than clouds, e.g. variations in PWV, see Fig 7" (§3.4). Fig. 7 shows a clear night whose IRT "varies by nearly 5 °C".
- Data length: "it is not possible to use 5 minutes of data and characterize the sky" (§3.5).

**DFA convention.** The paper says "For Gaussian white noise, α = 0" and "At α = 0.5, the next step, increase or decrease, is equally probable" (§2). In Peng et al.'s usual convention, the series is integrated (cumulative sum) before the boxes are fitted, and white noise gives 0.5. Kerber et al.'s statements and numbers only fit the reading where the lines are fitted to the **raw** samples. Then white noise gives α = 0 and a random walk gives 0.5, and a clear sky (nearly white instrument noise) gives the paper's 0.05 peak. Under Peng's convention a clear sky would sit near 0.5, and the 0.10 threshold would make no sense. We use the raw-sample reading (D122) and test it (white noise near 0, random walk near 0.5). The paper doesn't say how gaps are handled or how many boxes are needed; our choices are in D122.

### ESO archive forms and help page

- Block table `lhatpro_paranal` (https://archive.eso.org/wdb/wdb/asm/lhatpro_paranal/form, loaded): "measurements of infrared temperature, precipitable water vapour, and liquid water path at VLT zenith". Units: IR temperature [Celsius], PWV [mm], LWP [g/m\*\*2]. "Several radiometers (identified by their LHATPRO ID) are currently available at different locations named Platform A, B and C."
- IR table `lhatpro_irt_paranal` (https://archive.eso.org/wdb/wdb/asm/lhatpro_irt_paranal/form, loaded): "measurements of infrared temperature along the light of sight to given target coordinates". It covers every pointing, so zenith rows are chosen by Telescope Elevation. The form doesn't state a sampling rate. The rows we fetched are about 1 s apart with an integration time of about 1 s.
- Help page (https://archive.eso.org/wdb/help/eso/ambient_paranal.html, loaded 2026-12-11):
  - Date time is "The date time (UTC) when the data measurement has started (aka, start time)". The monitor plots "the mid-point of the measurement (= start time + 0.5 * integration time)". We use the mid-point too.
  - "Measured infrared (10.5 μm) sky brightness temperature at zenith [Celsius]."
  - "As of 2020-Aug-28 … the calculated averages included values obtained while the radiometer was not pointing at zenith" has been corrected for PWV0. This is the only ESO statement that the block table holds averages; the block length isn't given.
  - "altitude values for all entries in the IR temperature tables are now forced not to be larger than 90.0 deg". So the zenith range filter `89.5..90` catches every zenith row.
  - Coverage: "2014-JAN-01 12:00:00 UTC onwards (LHATPRO ID = 1) / 2020-FEB-13 … (ID = 2) / 2020-FEB-20 … (ID = 3)". The page's own summary, and the ambient forms page, give other dates (2016-APR-04 for ID 1, 2020-FEB-28 for ID 3). Our years start after all of them.
- ASM Data User Manual v3.2 (ESO-281474) gives IR temperature "in Kelvin". The forms and help page say Celsius, and the data (about −100 to +20) is in °C.

### ESO observing-conditions pages

- ASM instruments (https://www.eso.org/sci/facilities/paranal/astroclimate/asm-instruments.html, loaded): ESO's own transparency estimate uses "statistical analysis of the variability in the IR temperature of the sky, measured at 13 pointing directions … in periods of 30 minutes". That product isn't in the public archive.
- Sky transparency (https://www.eso.org/sci/facilities/paranal/astroclimate/Obsconditions.html, loaded again 2026-12-14; the page was updated on 13.12.26): "The long-term (2014-2026) of the Photometric + Clear fraction at the Paranal Observatory is 76%." (On 2026-12-11 it read "(2014-2024) … 77%".) Its definition: "Clear: no visible clouds above 30 degrees from horizon, transparency variations across the sky less than 10%". "Clear" there allows transparency variations up to 10% and is judged visually and from standard stars. It is a time fraction, not a share of whole cloud-free Nights.

### Clear-sky IR level against water vapour (other sites)

No ESO or RPG document describes a clear-sky IR level as a function of PWV. Two peer-reviewed papers from other sites support the idea:

- Ahn et al. (2015), *Atmos. Meas. Tech.* 8, 553–566, doi:10.5194/amt-8-553-2015 (loaded). They compare the measured brightness temperature "with a predicted clear-sky Tb obtained by an empirical formula as a function of surface air temperature and water vapor pressure", plus a one-minute variability test. They report 88.3% correct against a ceilometer.
- Kelsey, Riley & Minschwaner (2022), *Atmos. Meas. Tech.* 15, 1563–1576, doi:10.5194/amt-15-1563-2022 (loaded): "an exponential relationship between PWV and zenith sky temperature holds for the Desert Southwest, but with parameters that are different than those obtained previously elsewhere." So the relation is site-specific and has to be fitted locally.

### Licence and credit

ESO Data Access Policy (https://archive.eso.org/cms/eso-data-access-policy.html, loaded): "All data in the ESO archive retain ESO's copyright, and are distributed according to the terms of the Creative Commons Attribution 4.0 International license (CC BY 4.0)." "Credit to the ESO provenance of the data must be acknowledged". No page names the ambient database specifically, so applying this to it is our inference. ESO gives no credit wording that fits ambient queries. Our credit text is in D122.

## What we built (summary; details in D122)

1. **Hourly flag from the block table (level and spread).**
   - For each radiometer and year, fit a clear-sky baseline T_clear = a_N + b·PWV.
   - b is one slope per radiometer-year. The offset a_N for each Night comes from the half-sample mode of odd-Night rows within ±7 Nights.
   - An hour is cloudy if its median excess over the baseline is above 3σ, or the spread of its rows is above a threshold taken from the clear odd-Night hours.
   - Hours in Nights with a disturbed baseline get no label.
   - The three radiometers are combined: if they agree, that label; if only one has a label, that one; if they disagree, no label.
2. **Kerber et al.'s DFA on the once-a-second zenith rows** of radiometer 1, 00–08 UT, with the paper's threshold α < 0.10.
3. **The reference (Riley's option 1, D122d):** Kerber et al.'s nightly label, plus radiometer 1's hourly flag at 00–08 UTC of the Nights where the two agree.

## Findings

Details and tables are in `reports/cloud_flag_paranal.md`.

- **The hourly flag fails the check.** 77.4% of even-numbered Nights are cloud-free (362 of 468), against 50–70%. Moving the level threshold by −2 °C gives 61.6%, but choosing that would be tuning towards the target, which the rule forbids.
- **Kerber et al.'s method passes it.** On radiometer 1's once-a-second rows, 64.3% of even Nights are cloud-free (151 of 235), and 61.7–67.2% for alpha limits from 0.05 to 0.20. It scores no Night of 2025.
- **Where the hourly flag goes wrong.** It agrees with Kerber et al.'s method on 96% of the Nights both score, so its hours are mostly right. But it can't score many cloudy Nights (a disturbed baseline, too few labelled hours), and combining radiometers drops cloudy hours where they disagree.
- **The reference (Riley's choice, D122d):** Kerber et al.'s nightly label first, then radiometer 1's hourly flag on the 375 Nights where the two agree. The hourly part leans clear (73.6% of its even Nights are cloud-free), so K10g scores the nightly label first.

## Open questions

- The paper's "60%" is an abstract-level figure for 2012–2014 with a single radiometer; our period and instruments differ.
- The radiometers' zenith time changes a lot from night to night (radiometers 2 and 3 visit zenith for about 70 s every ~20 min). This limits how many Nights DFA can score.
- The licence's scope for ambient data is inferred, not stated by ESO.
