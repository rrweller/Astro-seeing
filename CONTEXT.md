# astro-seeing

Astronomical observing conditions from weather models and terrain, in two products on one shared physics engine: a forecast of tonight's cloud and seeing for any place, and a climatology of how many good viewing nights a year each land location gets, both validated against published papers and observatory measurements.

## Language

### Products

**Forecast track**:
The product that shows Tonight's cloud and seeing, forecast model by forecast model, for a place the user picks.
_Avoid_: next-night forecast, Tonight (as a product name)

**Historical track**:
The product that shows the climatology of good nights, dark time, cloud and seeing for every land location, computed from ERA5 reanalysis.
_Avoid_: global run, climatology app

### Time

**Night**:
The span from local mean solar noon to the next local mean solar noon, named by the date of its evening.
_Avoid_: day, date (for this span)

**Tonight**:
The Night that has not yet reached its sunrise; from sunrise on, the Night that begins at the coming sunset.
_Avoid_: next night, coming night

**Dark time**:
The part of a night when the Sun is more than 18° below the horizon (astronomical darkness).
_Avoid_: night hours, darkness hours

**Counted hours**:
The hours of Tonight the verdict counts: its dark time from the current hour on or, if Tonight has no dark time at all, the hours with the Sun below −12°, then below the horizon.
_Avoid_: clear hours, night hours

**Night mask**:
The rule that decides which ERA5 hours are kept at ingest: an hour is kept if the Sun is below −12° at any minute within 30 minutes of it.
_Avoid_: night hours, night filter

**Night window**:
A fixed set of UTC hours downloaded for a validation area whose comparisons all happen at night (for example 23–11 UTC for Chile).
_Avoid_: night hours, night-only hours

### Forecasts

**Forecast model**:
One numerical weather-prediction family whose open output we use, such as GFS, ECMWF IFS or ICON. A regional version and its global parent (ICON-EU and ICON) are one forecast model, and each place uses the finest version that covers it; the members of an ensemble are not separate forecast models either.
_Avoid_: model (alone), source, provider

**Regional-only model**:
A forecast model with no global version, such as MEPS: shown for the places it covers, but not counted in model agreement.
_Avoid_: local model, extra model

**Run**:
One forecast model started at one time, for example IFS from 00 UTC on 5 November.
_Avoid_: cycle, forecast (for this)

**Total cloud**:
The fraction of the sky covered by cloud at any height, as a forecast model reports it. It is not the sum of low, mid and high cloud, because layers overlap.
_Avoid_: cloud cover (unqualified), tcc (outside code)

**Overlap rule**:
How the cloud fractions on separate levels are combined into the cloud cover above a height, for example maximum-random or exponential-random overlap.
_Avoid_: overlap assumption, cloud scheme

**Decorrelation length**:
The height difference over which two cloud layers stop lining up, in the exponential-random overlap rule: layers much closer than it overlap as fully as they can, layers much further apart overlap as if by chance.
_Avoid_: overlap length, scale height

**Cloud class**:
One of clear, some cloud or cloudy, given to one forecast model's hour from its total cloud.
_Avoid_: cloud category, sky state

**Model ground**:
The ground height a forecast model assumes at a place, smoothed over its grid; it can lie well above or below the real ground.
_Avoid_: model terrain, orography (outside code), surface (alone)

**Fog signal**:
A forecast model's own output that indicates fog or very low cloud at a place, such as its fog fraction or near-surface visibility; shown for information, never counted in model agreement.
_Avoid_: fog forecast, fog risk

**Model agreement**:
How many of the global forecast models put an hour in the same cloud class.
_Avoid_: consensus, ensemble agreement

**Mostly clear**:
Said of an hour that more than half of the global forecast models with a value for it put in the clear class, with at least two such models.
_Avoid_: consensus, clear (for the combined call)

**Incomplete hour**:
A counted hour that fewer than two global forecast models have a value for; it counts as neither clear nor not clear.
_Avoid_: missing hour, gap

**Stale run**:
A forecast model's latest run whose run time is more than 24 hours old: shown, but left out of model agreement.
_Avoid_: old forecast, expired run

**Saved place**:
A place listed in the forecast's configuration (Kongsberg, Paranal) that gets the full view: the hourly table, the verdict, and seeing at its real ground height, raised to each forecast model's ground where that is higher. Every place is treated the same way; Kongsberg is only the first.
_Avoid_: site (for this), location, favourite

**Cell card**:
The short summary a click on a map point that is not a saved place opens: that map cell's Tonight values, worked out at each forecast model's ground.
_Avoid_: popup, point forecast

**Map grid**:
The one regular lat-lon grid an area's map layers use so that forecast models can be compared spot by spot: every multiple of the area's `map_grid_deg` inside its box (0.0625° at Kongsberg). Each model's value on a map cell is that of its nearest grid point or native cell, never an average or interpolation.
_Avoid_: common grid, regrid, tiles

**Sunset map**:
The Tonight map as it stood at sunset at the default saved place, the one version of each night's map that is kept for looking back.
_Avoid_: daily map, snapshot (alone), archive map

**Verdict**:
The short summary of Tonight at a place: how many counted hours are mostly clear, and the range of seeing across the global forecast models.
_Avoid_: summary, score, rating

### Paranal check

**Paranal check**:
The nightly comparison of the forecast's seeing at Paranal with ESO's DIMM and MASS measurements; it scores the forecast and never fits or changes a constant.
_Avoid_: validation (for this), calibration, verification

**Primary run**:
The run of a forecast model that the Paranal check scores for a Night: the newest run that was complete for the Night at sunset at Paranal and not stale; only when there is none, the newest one, not stale, with a step on a counted hour of the Night fetched by sunset, with the steps it had by then; failing that, the newest one with any step fetched by sunset, as it stood, which may be stale and then scores nothing.
_Avoid_: latest run (for this), best run

**Complete for a Night**:
Said of a run that had, by sunset at Paranal, every one of its steps that falls on a counted hour of that Night. A step missing elsewhere does not count against it, and the run's later steps may still have been arriving: it is not said of a run as a whole.
_Avoid_: whole run, finished run (for this)

**Lead time**:
The hours from a run's start time to the hour it forecasts.
_Avoid_: forecast age, horizon

**Night record**:
What the Paranal check keeps for one Night: ESO's hour values, every stored run's values, and the matched hours with the reason for each counted hour that is not matched.
_Avoid_: score file, matched table (for the whole record)

**Provisional Night**:
A Night scored from ESO's first answer, fetched the afternoon after it; shown as provisional until its final Night replaces it.
_Avoid_: preliminary, draft

**Final Night**:
A Night scored from an answer ESO gave at least three days after the first was due, normally its second: written once and never changed.
_Avoid_: confirmed, verified (for this)

**Closed Night**:
A Night that still has no final record 30 days after its first ESO fetch was due: left as it is, never asked of ESO again, and not reopened.
_Avoid_: abandoned, expired, given up

**Refused answer**:
An answer from ESO that is not in the layout the reader knows, so nothing from it is stored: that Night's table is not asked for again until ESO has given an answer for that table that the reader accepts.
_Avoid_: bad answer, format error (in prose)

**Behind**:
Said of the Paranal check while a finished Night lacks ESO's data a full day after its download was due, or a Night's record cannot be written: what the "Paranal check behind" alert stands for.
_Avoid_: late (for the whole check), failing

### Turbulence

**Cₙ² model**:
A formula that gives the refractive-index structure constant Cₙ² from a temperature and wind profile, such as Osborn–Sarazin or Tatarskii + HMNSP99.
_Avoid_: model (alone), seeing model, turbulence model

**Free-atmosphere seeing**:
The seeing caused by turbulence more than 1 km above the observer; the rest of the column is the ground layer.
_Avoid_: upper seeing, high-altitude seeing

**Effective turbulence altitude**:
The height above the observer of the turbulence, averaged with each layer weighted by its Cₙ² and by height to the 5/3 power (written H̄); the height that sets the isoplanatic angle.
_Avoid_: most turbulent layer, turbulence height, jet-stream layer

**MASS seeing**:
The seeing a MASS instrument reports, compared with our seeing above the observer plus the split height that source states (1 km for ESO, 0.5 km for TMT). Only at a 1 km split is it free-atmosphere seeing.
_Avoid_: free-atmosphere seeing (for a TMT value), MASS free atmosphere

**Ground-layer term**:
The part of the calibrated turbulence integral added on top of the calibrated model column, set by the chosen ground-layer option; it does not change with the observer's height within a cell.
_Avoid_: ground-layer correction, boundary-layer term

**Ground-layer option**:
One of the four ways of forming the ground-layer term: none, a constant, the model's own lowest kilometre rescaled (the relocation), or the W71 surface-layer formula.
_Avoid_: ground-layer model, ground-layer method

**Product estimator**:
The way the map works out the turbulence integral at a point: each of the four surrounding cells' height tables read at the point's terrain height, then blended in J. Calibration uses the same one at the sites.
_Avoid_: site estimator, interpolation (alone)

### Reproductions

**Variant**:
One fixed combination of settings under which a paper reproduction is computed, such as one equation form, wavelength, mask and hour set.
_Avoid_: run, configuration, case

**Variant grid**:
Every variant of one paper reproduction, listed and committed before the first run on real data, so the results can't be tuned to the paper's target.
_Avoid_: parameter sweep, sensitivity set

**Gating variant**:
The one variant whose result is judged against the paper's target and tolerance; every other variant is informational.
_Avoid_: best variant, primary (when the gating one is meant)

**Preference order**:
The order of preference among a paper's variants, fixed with the variant grid, used to choose the gating variant where any variant may pass. Each paper's spec says how: usually the first variant that meets the tolerance (else the first in the order); where one variant is judged across several sites, the variant matching the most sites, with the order breaking ties.
_Avoid_: ranking, priority

**Explained miss**:
A reproduction that misses its tolerance with no bug found, accepted because a concrete, sized difference between the paper's inputs and ours accounts for it and our product doesn't share that difference.
_Avoid_: known difference, acceptable miss

### Calibration

**Fit set**:
The site-nights whose measurements may set a calibration number or choose between options.
_Avoid_: training set, calibration data (alone)

**Held-out set**:
The site-nights never used to fit or choose anything, scored once after the freeze.
_Avoid_: test set, validation set (validation already names the paper checks and validation boxes)

**Split file**:
The committed file that names, before any fit, which site-nights are in the fit set and which in the held-out set, under the full plan and the no-TMT fallback, with one line saying which plan is in force; its hash goes into every result.
_Avoid_: split config, partition

**Freeze**:
Committing the calibration numbers and the chosen options before the held-out set is scored.
_Avoid_: lock, final fit

**Calibration number**:
A number fitted on the fit set and then frozen: K, the factor on a Cₙ² model's turbulence, or the chosen ground-layer option's one number.
_Avoid_: coefficient, tuning parameter, scale factor

**Hour value**:
The median of a source's seeing samples in the hour window around hh:00, taken in J; it exists only when the window holds enough samples.
_Avoid_: hourly mean, hourly seeing

**Matched hour**:
An hour that has both a model value and a measured hour value with enough samples in its window; only matched hours are scored.
_Avoid_: paired hour, valid hour

**Matched set**:
The matched hours and Nights of one site, one measured quantity and one role of the split, with a reason for every dark hour that is not matched and every count, as the fit reads it and the CT stores it.
_Avoid_: matched table (for the whole set), paired data

**Rehearsal**:
A full run of the held-out scoring on fit-set Nights, finished before the freeze, so that the one held-out run can't fail on a bug.
_Avoid_: dry run, test run

**External check**:
A published site median compared with the calibrated product for information: never fitted, never gated.
_Avoid_: external validation, independent test

### Experiments

**Switch rule**:
The result, written down before an experiment runs, that would make it recommend a change of method; the recommendation still goes to Riley.
_Avoid_: success criterion, threshold (alone)

**Site estimator**:
The rule that turns ERA5 cells into a value at a site: the nearest cell from its own surface, the nearest cell at the site's height, or the product's blend of the four surrounding cells at the site's height.
_Avoid_: downscaling method, interpolation (alone)

**Threshold set**:
One trial combination of a seeing limit, a cloud limit and a number of good hours, used to count good nights in an experiment before any threshold has been chosen.
_Avoid_: thresholds (for a trial set), good-night definition

**Cloud flag**:
An hourly label of clear, cloudy or no data at a site, built from a sky measurement and never from a weather model.
_Avoid_: cloud mask, cloud class (that is a forecast model's hour)
