# Paranal cloud flag (LHATPRO IRT): source notes

Compiled 2026-12-10 by a research agent. Every web page below was loaded on 2026-12-10 (WebFetch and/or `curl`). Quotes are verbatim. For the Kerber et al. PDF they come from a text extraction that broke some words with spaces; those spaces have been removed and nothing else was changed. Each source says whether it loaded and whether it says what is cited.

Legend: **Loaded** = the URL returned the page. **Says it** = the quoted text is on that page.

---

## 1. Kerber, Querel & Hanuschik (2014): the IR camera on LHATPRO and DFA cloud detection

- Local PDF: `/home/astro-seeing/papers/kerber2014_lhatpro_irt.pdf` (sha256 `52ffa889…6b64b`, byte-identical to `/root/k10c-dl/kerber2014.pdf`). Text: `/root/k10c-dl/kerber2014.txt`.
- arXiv record: https://arxiv.org/abs/1408.1752. **Loaded: yes. Says it: yes.**
  - Title: "Quantifying photometric observing conditions on Paranal using an IR camera". Authors: Florian Kerber, Richard R. Querel, Reinhard Hanuschik. v1 submitted "Fri, 8 Aug 2014".
  - Comments: "12 pages, 10 figures, 1 table. Presented at SPIE Astronomical Telescopes + Instrumentation 2014 (Observatory Operations: Strategies, Processes, and Systems V, 9149-22). To be published in Proceedings of SPIE Vol. 9149"
  - No journal-ref field. The arXiv DOI is 10.48550/arXiv.1408.1752, and the page links the related DOI **10.1117/12.2055168**. A search result gives the SPIE article number as **91490M** (URL `…/9149/91490M/…/10.1117/12.2055168.full`). I did not open the SPIE page, so treat "91490M" as unverified until someone loads it.
- Citation as used: Kerber F., Querel R. R., Hanuschik R., 2014, Proc. SPIE 9149, 91490M (article number unverified), doi:10.1117/12.2055168.

**Quotes from the paper (local PDF):**

| Topic | Verbatim quote | Location |
|---|---|---|
| Wavelength, range, thin cirrus | "the instrument also contains an IR camera measuring sky brightness temperature at 10.5 μm. Due to its extended operating range down to -100 °C it is capable of detecting very cold and very thin, even sub-visual, cirrus clouds." | Abstract |
| Same, §1.1 | "ESO's LHATPRO is equipped with an IR radiometer (10.5 μm) to measure sky brightness temperature (IRT) down to -100° C. This allows for detection of high altitude clouds, e.g. cirrus, that consist of ice crystals but contain practically no liquid water." | §1.1 |
| Microwave beam | "The spatial resolution is given by the size of the radiometer beam (1.4° FWHM)." The paper gives this for the **microwave** radiometer and states **no** IR field of view. | §1.1 |
| Robust to PWV (main finding) | "the method is highly sensitive to the presence of even very thin clouds but robust against variations of sky brightness caused by effects other than clouds such as variations of precipitable water vapour." | Abstract |
| Cloud-free share | "About 60 % of nights are free of clouds on Paranal." | Abstract |
| Median PWV | "Paranal is a very dry site with a median PWV of ~2.4 mm" | §1 |
| Scan schedule | "2-D all-sky scan: step size of 12° azimuth, 12.5° elevation (duration 6 min, repeated every 6 h; 1.7% of day)"; "Cone scan at 30° elevation (Hovmöller): step size 6° (duration 2.5 min, repeated every 15 min; 16.7% of day)"; "Routine observations set to zenith-staring mode (81.6% of day)" | §1.1 |
| Zenith only | "For the current analysis we have used only zenith-staring observations" | §1.1 |
| ESO sky classes (2014) | "Photometric: No visible clouds; transparency variations under 2%." / "Clear: Less than 10% of the sky above 2 air masses covered by clouds; transparency variations less than 10%." / "Variable, thin cirrus: Transparency variations between 10% and 20%." / "Variable, thick cirrus: Large transparency variations possible, equivalent to no constraint on the transparency conditions." | §1.3 |
| 1 h blocks | "observation blocks (OB) with a maximum length of 1 h" … "Note that the definition of "Clear" does not require a cloudless sky." | §1.3 |
| DFA fit range | "The α-values (slopes) for each DFA data set in the analysis that follows has been determined from the best-fit line over the τ-interval from 60–300 seconds." | §2 |
| Clear-night example | Fig. 6: "The IRT variability is low (within 1 °C) and the DFA derived alpha parameter is 0.05." | Fig. 6 |
| Fig. 7: IRT level drifts on a clear night | "In this figure the IRT from the night of September 9, 2013 varies by nearly 5 °C and shows a pronounced feature that has negligible effect on the calculated alpha value." | Fig. 7 |
| Robust to PWV (§3.4) | "One important result is that DFA is robust with respect to variations in the IRT resulting from effects other than clouds, e.g. variations in PWV, see Fig 7." | §3.4 |
| Data length needed | "it is not possible to use 5 minutes of data and characterize the sky. However, for example, by including the recent three hours of past data that time series can be lengthened sufficiently" | §3.5 |
| Threshold (§3.5) | "a very large fraction of nights with α < 0.10 indicating cloudless conditions (Fig. 10, Table 1)" | §3.5 |
| Sample | Fig. 10: "Histogram and cumulative distribution showing all alpha values for 880 nights (00:00 to 08:00 UT). A peak at 0.05 showing nearly 40% of nights on Paranal as being extremely clear conditions for the whole night." | Fig. 10 |
| Table 1 | "Percentiles of the distribution across the alpha values." 10 → 0.045; 25 → 0.050; 50 → 0.083; 75 → 0.338; 90 → 0.561 | Table 1 |
| Threshold (Summary) | "For cloudless skies we find α ≤ 0.10." | §5 |
| Thin cirrus | "very thin cirrus – the most common form of clouds over Paranal" | §5 |
| IRT level not yet used | "A classification of clouds based on alpha will require a more in-depth analysis and the use of other available parameters, for instance the IRT directly." | §5 |
| Data period | "taken over the past two years" | Abstract |

Relevance: this is the only peer-reviewed (SPIE proceedings) analysis of the LHATPRO IR channel that I found. It works on **fluctuations** (DFA α over 60–300 s, on full nights of about 8 h), not on the IRT **level**. Fig. 7 warns that IRT can drift by about 5 °C on a clear night, so a level-versus-PWV envelope must allow for that.

Uncertainties and flags:
- The paper writes the threshold two ways: "α < 0.10" (§3.5) and "α ≤ 0.10" (§5).
- The extracted text reads "For Gaussian white noise, α = 0". In the usual DFA convention (Peng et al. 1994), white noise gives α = 0.5. Either the paper uses a different normalisation or this is a typo or extraction error. I have not checked the rendered PDF. Don't reuse its α numbers with a standard DFA implementation without checking.
- "60 % of nights are free of clouds" appears only in the abstract. The body gives Table 1 and "nearly 40%" extremely clear. With median α = 0.083 and the 0.10 threshold, roughly 55–60% is consistent, but the paper does not show that calculation.
- The analysis uses a single unit (before the 2020 units), whole nights 00–08 UT, and 1 s zenith IRT (the sampling cadence isn't stated explicitly in the extracted text).

---

## 2. ESO query form `lhatpro_paranal` (block-averaged zenith table)

URL: https://archive.eso.org/wdb/wdb/asm/lhatpro_paranal/form. **Loaded: yes** (WebFetch and the raw HTML by curl). **Says it: yes.**

- Title: "LHATPRO Query Form", "Low Humidity And Temperature Profiling".
- Intro: "This query form provides access to the measurements of infrared temperature, precipitable water vapour, and liquid water path at VLT zenith taken by the LHATPRO (Low Humidity And Temperature PROfiling) microwave radiometer (publicly available since April 2015)."
- "The radiometer, manufactured by Radiometer Physics GmbH (RPG), is used to monitor sky conditions over ESO's Paranal observatory in support of VLT science operations. The unit measures several channels across the strong water vapour emission line at 183 GHz, necessary for resolving the low levels of precipitable water vapour (PWV) that are prevalent on Paranal (median ~2.4 mm). The instrument consists of a humidity profiler (183-191 GHz), a temperature profiler (51-58 GHz), and an infrared camera (~10 micrometers) for cloud detection. Several radiometers (identified by their LHATPRO ID) are currently available at different locations named Platform A, B and C."
- Fields (label, then help text from the HTML `abbr title` and inline text):
  - Platform: "platform: It indicates the position where a radiometer is located." Options: Any, A, B, C.
  - Date time: "start_date: The date time(UTC) when the data measurement has started." Inline text: "Define an interval e.g. 2026-04-10..2026-04-11 for a 1-day interval".
  - Integration time [s]: "Timespan used for measurement of ambient data sample". This is off in the default output; it must be ticked to be returned.
  - LHATPRO ID: "identifies the radiometer used in each platform".
  - IR temperature [Celsius]: "IR temperature at zenith" (column `irt0`).
  - Liquid water path [g/m\*\*2]: "Liquid water path at zenith" (`lwp0`).
  - Precipitable Water Vapour [mm]: "Precipitable Water Vapour at zenith" (`pwv0`).
  - Telescope Elevation [deg]: "alt: Telescope Elevation" (no further text). Telescope Azimuth [deg]: no help text.
  - Target RA [deg] / Target DEC [deg]: "Right ascension of the target" / "Declination of the target".
- Limits: "the query interface will internally limit to 15000 the number of records returned when you are using a web browser … If instead the request is for a "download" mode (e.g. Output preferences: ascii csv/download), or if the query is sent not using a browser (using e.g. curl, or wget) then the maximum number of returned records can be pushed up to ten million records."
- Footer: "wdb 3.3 - 19-JUN-2024".
- **Not on the form:** the word "average" or "block", the length of the averaging block, any data-validity or quality flags, and any licence.

Relevance: this gives the units (IRT in °C, PWV in mm, LWP in g/m²) and says the timestamp is the **start** time. "Block-averaged" is our own description. ESO's form doesn't use it, but the help page (§4b) speaks of "calculated averages" for PWV0.

---

## 3. ESO query form `lhatpro_irt_paranal` (IR-only table)

URL: https://archive.eso.org/wdb/wdb/asm/lhatpro_irt_paranal/form. **Loaded: yes. Says it: yes.**

- Title: "LHATPRO Infrared Temperature Query Form".
- "This query form provides access to the measurements of infrared temperature along the light of sight to given target coordinates taken by the LHATPRO (Low Humidity And Temperature PROfiling) microwave radiometer (publicly available since April 2015)." The rest of the intro is the same as §2.
- Fields: Platform, Date time, Integration time [s] ("Timespan used for measurement of ambient data sample"), LHATPRO ID, "IR Temperature [Celsius] … Measured infrared sky brightness temperature", Telescope Elevation/Azimuth [deg], Target RA/DEC [deg]. Sort options: "Date Time", "IR Temperature (low first)".
- **Not on the form:** any sampling rate. "Once a second" is **not** stated here. The table covers every pointing (line of sight), not only zenith, so you need to filter on Telescope Elevation ≈ 90 to get zenith samples.

---

## 4. ESO ambient pages: coverage dates and the help page

### 4a. Paranal ambient query forms page

URL: https://www.eso.org/cms/eso-data/ambient-conditions/paranal-ambient-query-forms.html. **Loaded: yes. Says it: yes.** "Last Update: 21.04.26".

- Table entries: "LHATPRO (Low Humidity And Temperature PROfiling microwave radiometter) IR temperature at zenith Liquid water path at zenith Precipitable Water Vapour at zenith"; "LHATPRO IR temperature IR sky brightness temperature".
- "LHATPRO: The Low Humidity And Temperature PROfiling microwave radiometer resolves the low levels of precipitable water vapour (PWV) that are prevalent on Paranal (median ~2.4 mm). The instrument consists of a humidity profiler (183-191 GHz), a temperature profiler (51-58 GHz), and an infrared camera (~10 micrometers) for cloud detection. Three radiometers (identified by their LHATPRO ID) are currently available at different locations named Platform A, B and C. Time coverage: 2016-APR-04 onwards for LHATPRO ID = 1; 2020-FEB-13 onwards for LHATPRO ID = 2 and 2020-FEB-28 for LHATPRO ID = 3."

### 4b. Paranal ambient help page

URL: https://archive.eso.org/wdb/help/eso/ambient_paranal.html (the HELP link on both forms). **Loaded: yes (curl). Says it: yes.** "Last update: June 25, 2021 - Version 1.0".

- "The Low Humidity and Temperature Profiling (LHATPRO) microwave radiometer … and an infrared camera (10.5 μm) for cloud detection. Three radiometers (identified by their LHATPRO ID) are currently available at different locations named Platform A, B and C."
- **Detailed time coverage, which differs from 4a:** "Time coverage: 2014-JAN-01 12:00:00 UTC onwards (LHATPRO ID = 1) / 2020-FEB-13 12:00:00 UTC onwards (LHATPRO ID = 2) / 2020-FEB-20 12:00:00 UTC onwards (LHATPRO ID = 3)". The summary at the top of the same help page repeats 4a's dates (2016-APR-04, 2020-FEB-13, 2020-FEB-28).
- "As of 2020-Aug-28, some parameters have been updated:"
  - "periodic 'peaks' which affected the PWV0 (Precipitable Water Vapour at zenith) since the start of measurements have been corrected; previously, the calculated averages included values obtained while the radiometer was not pointing at zenith. (LHATPRO)"
  - "altitude values for all entries in the IR temperature tables are now forced not to be larger than 90.0 deg, without significant loss of accuracy. Previously, since the IR channel has an independent axis, value slightly larger than 90.0 deg were present. (LHATPRO IR temperature)"
  - "available IR temperature values for all entries in the IR temperature tables back to January 2014 have been ingested. (LHATPRO IR temperature)"
  - The azimuth convention ("0 deg = South, 90 deg = West") and ICRS RA/DEC.
- Platform: "indicates the position where a radiometer is located: Platform A lat: -24 37 35.95 lon: -70 24 11.93 / Platform B lat: -24 37 36.48 lon: -70 24 11.82 / Platform C lat: -24 37 36.34 lon: -70 24 12.34". The three platforms are about 10–20 m apart.
- LHATPRO ID: "An integer used to identify a specific radiometer, which could be installed on different platforms, or even sites (e.g. moved from Paranal to Armazones), at different times."
- IRT at zenith: "Measured infrared (10.5 μm) sky brightness temperature at zenith [Celsius]. (LHATPRO)". IRT: "… at target coordinates [Celsius]. (LHATPRO IR temperature)".
- PWV0: "Measured Precipitable Water Vapor (using the 183 GHz emission line) at zenith [mm]."
- Date time: "The date time (UTC) when the data measurement has started (aka, start time)." Integration time: "Timespan [s] used for measurement of ambient data sample." Monitor: "each point on the graph corresponds to the mid-point of the measurement (= start time + 0.5 * integration time)."

Relevance:
- The wording "the calculated averages … not pointing at zenith" is the only ESO statement I found that the zenith table holds **averages**. It doesn't give the averaging block length or method.
- Rows before 2020-08-28 may have been reprocessed.
- Coverage dates for ID 1 (2014 vs 2016) and ID 3 (Feb 20 vs Feb 28) **differ between ESO pages**. Check them against the data.
- A unit can move between platforms, so key on (ID, platform).

### 4c. ASM Data User Manual

URL: https://archive.eso.org/cms/eso-data/ambient-conditions/Astronomical_Site_Monitor_Data_User_Manual_v20181026.pdf, linked from 4b as "(v3.0)". **Loaded: yes** (curl; text pulled out with a small zlib/Tj parser, because no PDF tools are installed). The document is "ESO-281474", "Document Version: 3.2", 36 pp; the release date is blank.

- §3.2 repeats the form text ("… an infrared camera (~10 micrometers) for cloud detection.").
- Table 1 "ASM Operational Limits": LHATPRO "n/a" for every limit.
- §5 "LHATPRO": "IR temperature Measured infrared sky brightness temperature in Kelvin at Zenith." **This conflicts with the forms and help page, which say Celsius.** Check the data: values near −100…+20 point to °C.
- Appendix §12.5.2 (abstract of Kerber et al. 2012, SPIE 8446, 84463N): "The RPG radiometer has been validated across the range 0.5 – 9 mm demonstrating an accuracy of better than 0.1 mm. The saturation limit of the radiometer is about 20 mm."
- Nothing on IR calibration, offsets between units, or a licence.

---

## 5. ESO Paranal astroclimate and instrument pages

### 5a. ASM Instruments

URL: https://www.eso.org/sci/facilities/paranal/astroclimate/asm-instruments.html. **Loaded: yes. Says it: yes.** "Last Update: 03.08.24".

- "LHATPRO radiometer The instrument measures the amount of Precipitable Water Vapor (PWV) via probing the atmosphere in two frequency ranges focusing on two prominent emission features: an H20 line (183 GHz) and an O2 band (51-58 GHz), using 6 and 7 channels, respectively. The radiometer retrieves the profile of humidity and temperature up to an altitude of about 12 km [8]. The radiometer is designed and built for continuous operations without human interaction and can be controlled remotely. An IR sensor is also part of the instrument package, providing measurements of the brightness temperature of the sky down to -100 C. This specific model detects not only water-bearing clouds, which are considerably warmer, but also cold high-altitude clouds. The statistical analysis of the variability in the IR temperature of the sky, measured at 13 pointing directions (6 at 30 degrees elevations, 6 at 60 degrees elevation, 1 at zenith) allows for an estimation of the sky transparency, i.e. whether it is photometric, clear, or whether there are thin or thick cirrus clouds (see plot that shows an example of sky condition at Paranal). The assessment of the sky trasnparency is based on the statistical analysis of IR measurements of the sky in periods of 30 minutes."
- The page links "Presentation on Operational aspects of the LHATPRO radiometers" at https://sciops.pl.eso.org/wiki/images/1/1c/Radiometer_operations.pdf. **Loaded: no.** The host doesn't resolve; it is an ESO-internal wiki.

Relevance: ESO's operational transparency product uses IRT **variability** over 13 directions in 30-minute windows. That product isn't in the public archive tables I found.

### 5b. Sky transparency conditions

URL: https://www.eso.org/sci/facilities/paranal/astroclimate/Obsconditions.html. **Loaded: yes. Says it: yes.** "Last Update: 10.09.25".

- "The sky transparency is assessed at various times per night, both visually and by observations of photometric standard stars with the Omegacam instrument (VST) or FORS2 (UT1)."
- "Photometric: no visible clouds above 30 degrees from horizon, transparency variations across the sky less than +- 2%"; "Clear: no visible clouds above 30 degrees from horizon, transparency variations across the sky less than 10%"; "Thin clouds: thin cirrus with transparency variations >10%".
- "The long-term (2014-2024) of the Photometric + Clear fraction at the Paranal Observatory is 77%. And the usable time fraction is 90%. The long-term average of the fraction of clear skies is 75% for the winter semester April-September, and 80% for the summer semester October-March."
- Loaded again 2026-12-14 (page updated 13.12.26): "The long-term (2014-2026) of the Photometric + Clear fraction at the Paranal Observatory is 76%. And the usable time fraction is 90%."

Relevance: an independent ESO climatology to sanity-check our clear-hour fraction. Its definitions differ from the 2014 classes in §1.

### 5c. Other pages

- https://www.eso.org/sci/facilities/paranal/astroclimate.html. **Loaded: yes.** It is only a link hub, with no LHATPRO text.
- https://www.eso.org/sci/facilities/paranal/astroclimate/climatology/lhatpro.html. **Loaded: yes.** "LHATPRO WVR PWV statistics by year from 2014 to 2023, classified by DAY and NIGHT"; "Last Update: 24.04.26". Nothing on the IR channel.
- **Not found anywhere:**
  - the IR field of view (only the 1.4° microwave beam is given, in §1);
  - why there are three radiometers;
  - known IRT offsets between units;
  - IR calibration procedure;
  - a public "IRT cloud" or photometric-flag product.

---

## 6. Using the IRT level against PWV as a clear-sky reference

There's no ESO or RPG document saying this. I found two peer-reviewed papers from other sites (6 fetches or searches used).

1. **Ahn, Han, Won & Morris 2015**, "A cloud detection algorithm using the downwelling infrared radiance measured by an infrared pyrometer of the ground-based microwave radiometer", *Atmos. Meas. Tech.* 8, 553–566, doi:10.5194/amt-8-553-2015. URL https://amt.copernicus.org/articles/8/553/2015/. **Loaded: yes. Says it: yes.**
   - "The measured Tb is first compared with a predicted clear-sky Tb obtained by an empirical formula as a function of surface air temperature and water vapor pressure."
   - "For the temporal test, the temporal variability of the measured Tb during one minute compares with a dynamic threshold value, representing the variability of clear-sky conditions."
   - "validated by comparison with the collocated ceilometer data for six months, from January to June 2013."
   - "The overall proportion of correctness is about 88.3% and the probability of detection is 90.8%." Per cloud class: "93.8, 90.3, and 82.8% for low, mid, and high clouds, respectively."
   - Relevance: the closest published precedent for our design (a clear-sky level test plus a short-term variability test, using the IR pyrometer on a microwave radiometer). Its clear-sky predictor uses **surface** air temperature and vapour pressure, **not** PWV. The abstract doesn't name the manufacturer, wavelength or site; I didn't read the full text.
2. **Kelsey, Riley & Minschwaner 2022**, "Atmospheric precipitable water vapor and its correlation with clear-sky infrared temperature observations", *Atmos. Meas. Tech.* 15, 1563–1576, doi:10.5194/amt-15-1563-2022. URL https://amt.copernicus.org/articles/15/1563/2022/. **Loaded: yes. Says it: yes.**
   - "Our results show that an exponential relationship between PWV and zenith sky temperature holds for the Desert Southwest, but with parameters that are different than those obtained previously elsewhere."
   - "Model simulations can accurately reproduce the observed relationship between PWV and temperature"
   - §2.2: "We screen and exclude any observations contaminated by clouds, regardless of cloud-base height." The screening was "based upon subjective visual observations".
   - Relevance: peer-reviewed support that clear-sky zenith IR temperature is a tight, **site-specific** exponential function of PWV. This supports fitting our own Paranal envelope rather than borrowing coefficients. I did not check which IR instrument or band they used; it is not LHATPRO.

**Bottom line:** the PWV-dependent clear-sky IRT envelope is our own method, supported by analogues (items 1 and 2) but not validated at Paranal by any source I found. Kerber et al. 2014 deliberately used fluctuations (DFA) instead, and showed the IRT level drifts by about 5 °C on a clear night (Fig. 7).

---

## 7. ESO data licence and credit

- Data Access Policy: https://archive.eso.org/cms/eso-data-access-policy.html. **Loaded: yes. Says it: yes.** "Last Update: 07.11.22".
  - "All data in the ESO archive retain ESO's copyright, and are distributed according to the terms of the Creative Commons Attribution 4.0 International license (CC BY 4.0)."
  - "ESO data files (both raw and processed data) may be distributed by third parties, and disseminated via other services, according to the terms of the Creative Commons Attribution 4.0 International license. Credit to the ESO provenance of the data must be acknowledged, and the file headers preserved."
  - "All users of the ESO SAF are required to acknowledge the source of the data with an appropriate citation in their publications."
  - Wordings given: raw data: "Based on observations collected at the European Southern Observatory under ESO programme(s) TP.C-NNNN(R) or PPP.AAAA.nnn". Processed: "Based on data obtained from the ESO Science Archive Facility with DOI(s): https://doi.org/10.18727/archive/NNN". By request: "Based on data obtained from the ESO Science Archive Facility under request number <request_number>."
- Publication acknowledgment: https://archive.eso.org/cms/publication-acknowledgment.html. **Loaded: yes.** "Last Update: 14.04.15". "Based on data obtained from the ESO Science Archive Facility under request number <name><number>".
- **Uncertain:**
  - No page I loaded mentions ambient or ASM data specifically. The wdb forms, the help page and the ASM manual carry no licence or credit text.
  - That CC BY 4.0 covers the ambient database is an inference from "All data in the ESO archive"; it is not stated for the ambient database.
  - None of the given wordings fits ambient queries exactly: there is no programme ID, DOI or request number.
  - A reasonable credit would be something like "Paranal LHATPRO ambient data courtesy of ESO, obtained from the ESO Science Archive Facility (archive.eso.org), CC BY 4.0", but that is my suggestion, not ESO wording. Riley may want to confirm with the ESO archive helpdesk.

---

## Load log (2026-12-10)

| URL | Loaded | Says what's cited |
|---|---|---|
| https://arxiv.org/abs/1408.1752 | yes | yes |
| https://archive.eso.org/wdb/wdb/asm/lhatpro_paranal/form | yes | yes |
| https://archive.eso.org/wdb/wdb/asm/lhatpro_irt_paranal/form | yes | yes |
| https://www.eso.org/cms/eso-data/ambient-conditions/paranal-ambient-query-forms.html | yes | yes |
| https://archive.eso.org/wdb/help/eso/ambient_paranal.html | yes | yes |
| https://archive.eso.org/cms/eso-data/ambient-conditions/Astronomical_Site_Monitor_Data_User_Manual_v20181026.pdf | yes | yes (crude text extraction) |
| https://www.eso.org/sci/facilities/paranal/astroclimate/asm-instruments.html | yes | yes |
| https://www.eso.org/sci/facilities/paranal/astroclimate/Obsconditions.html | yes | yes |
| https://www.eso.org/sci/facilities/paranal/astroclimate.html | yes | link hub only |
| https://www.eso.org/sci/facilities/paranal/astroclimate/climatology/lhatpro.html | yes | PWV stats only |
| https://sciops.pl.eso.org/wiki/images/1/1c/Radiometer_operations.pdf | **no** (DNS; internal) | n/a |
| https://archive.eso.org/cms/eso-data-access-policy.html | yes | yes |
| https://archive.eso.org/cms/publication-acknowledgment.html | yes | yes |
| https://amt.copernicus.org/articles/8/553/2015/ | yes | yes |
| https://amt.copernicus.org/articles/15/1563/2022/ | yes | yes |
| SPIE page for doi:10.1117/12.2055168 | not opened | the 91490M article number comes from a search-result URL only |
