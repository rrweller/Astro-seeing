// The Paranal check panel (D54 item 10; ticket #69): the forecast's seeing beside what
// ESO's DIMM and MASS measured, from `paranal-check.json` (schema f1-paranal-check/1).
// Like the rest of the page it formats what the file gives and derives no rule: which
// hours are counted, which are matched, every median, every statistic and every reason
// come from the file, and so does every number in its sentences (`rules`, `statistics`).

import { clockLabel, dayLabel, fixed, hourLabel, metres, nightLabel, runLabel, signed } from "./format.js";
import { CN2_NAMES, el } from "./render.js";

/** What each compared series is, in a row's small print. */
const SERIES_NOTES = {
  free_atmosphere: "",
  total: "no ground layer",
  total_relocated: "lowest 1 km moved to the observer",
  hbar: "",
  ground_fraction: "",
};

/** How the relocation series is labelled (D54 item 2). */
const RELOCATIONS = {
  os2018: "as Osborn & Sarazin 2018",
  our_extension: "our extension of Osborn & Sarazin 2018",
};

/** The table's groups: one per ESO column, with the series set against it. */
const GROUPS = {
  "MASS/free_atmosphere_seeing": "Free-atmosphere seeing (above 1 km), ″, against ESO's MASS: the headline",
  "DIMM/seeing": "Total seeing, ″, against ESO's DIMM",
  "MASS/turbulence_altitude": "Effective turbulence altitude (H̄), m, against MASS Turb Altitude: shown, not scored",
  "MASS/ground_fraction": "Share of the turbulence near the ground, against MASS-DIMM: shown, not scored",
};

/** Why a counted hour has no value: the word in the cell, and what it stands for
 *  (`rules`: the file's numbers). */
function reasonWords(rules) {
  return {
    monitor_off: ["off", "ESO's monitor was not measuring"],
    too_few_samples: [`<${rules.min_samples}`, `ESO has fewer than ${rules.min_samples} samples in the hour`],
    off_step: ["no step", "the forecast model has no step at this hour"],
    no_run: ["no run", "no run of the forecast model was fetched by sunset"],
    stale_run: ["stale", `the forecast model's newest run was more than ${rules.stale_after_h} hours old at sunset`],
    partial: ["missing", "the run lacks this step"],
    no_value: ["none", "the run has the step, but the column gave no value"],
  };
}

const STATUS_NOTES = {
  scored: "",
  too_few_matched_hours: "too few to score",
  carried: "not scored",
};

function byUnit(value, unit) {
  if (value === null || value === undefined) return "";
  return unit === "m" ? String(Math.round(value)) : fixed(value, 2);
}

function hours(n) {
  return `${n} ${n === 1 ? "hour" : "hours"}`;
}

function seriesNote(cn2, series, relocation) {
  const parts = [CN2_NAMES[cn2] ?? cn2];
  if (SERIES_NOTES[series]) parts.push(SERIES_NOTES[series]);
  if (series === "total_relocated" && RELOCATIONS[relocation]) parts.push(RELOCATIONS[relocation]);
  return parts.join(", ");
}

function reasonCell(reason, attrs, reasons) {
  const [word, meaning] = reasons[reason] ?? [reason, reason];
  return el("td", { ...attrs, class: "missing-why", title: meaning, dataset: { ...attrs.dataset, reason } }, word);
}

// -- last night ---------------------------------------------------------------------

/** Every series of the last Night as [groupKey, family, cn2, name, series], in the
 *  file's order, grouped by the ESO column it is set against. */
function grouped(last) {
  const groups = new Map();
  for (const family of last.families) {
    for (const [cn2, model] of Object.entries(family.cn2)) {
      for (const [name, series] of Object.entries(model.series)) {
        const key = `${series.eso}/${series.eso_column}`;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push({ family, cn2, name, series, relocation: model.relocation });
      }
    }
  }
  return groups;
}

function pairsTable(last, tz, reasons) {
  const span = last.hours.length + 2;
  const head = el("tr", {}, el("th", { class: "corner", scope: "col", text: "Hour" }));
  for (const time of last.hours) {
    head.append(
      el("th", { scope: "col", class: "sun-dark counted", dataset: { sun: "dark", time }, title: `${time} (UTC)` }, el("span", { class: "hour", text: hourLabel(time, tz) }), el("span", { class: "day", text: dayLabel(time, tz).split(" ")[0] })),
    );
  }
  head.append(el("th", { scope: "col", class: "night-col", text: "Over the matched hours" }));
  const body = el("tbody");
  const used = new Set();
  for (const [key, rows] of grouped(last)) {
    const [monitor, column] = key.split("/");
    const eso = last.eso[monitor]?.columns[column];
    body.append(el("tr", { class: "group-head", dataset: { group: key } }, el("th", { colspan: span, scope: "colgroup" }, el("div", { class: "cap", text: GROUPS[key] ?? key }))));
    if (eso) {
      const tr = el("tr", { class: "eso-row" }, el("th", { scope: "row" }, el("span", { class: "label", text: `ESO ${monitor}` }), el("span", { class: "row-note", text: "median of the hour's samples, with the middle half of them" })));
      last.hours.forEach((time, k) => {
        const data = { eso: monitor, column, time };
        if (eso.median[k] === null) {
          used.add(eso.reason[k]);
          tr.append(reasonCell(eso.reason[k], { dataset: data }, reasons));
          return;
        }
        tr.append(
          el(
            "td",
            { dataset: { ...data, value: String(eso.median[k]), q1: String(eso.q1[k]), q3: String(eso.q3[k]) }, title: `${eso.n[k]} samples` },
            el("span", { class: "eso-median", text: byUnit(eso.median[k], eso.unit) }),
            el("span", { class: "eso-iqr", text: `${byUnit(eso.q1[k], eso.unit)}–${byUnit(eso.q3[k], eso.unit)}` }),
          ),
        );
      });
      tr.append(el("td", { class: "night-col" }));
      body.append(tr);
    }
    for (const { family, cn2, name, series, relocation } of rows) {
      const tr = el(
        "tr",
        { class: series.scored ? "" : "carried" },
        el("th", { scope: "row" }, el("span", { class: "label", text: family.name }), el("span", { class: "row-note", text: seriesNote(cn2, name, relocation) })),
      );
      last.hours.forEach((time, k) => {
        const data = { family: family.family, cn2, series: name, time };
        const value = series.forecast[k];
        if (value === null) {
          used.add(series.reason[k]);
          tr.append(reasonCell(series.reason[k], { dataset: data }, reasons));
        } else {
          tr.append(el("td", { dataset: { ...data, value: String(value) } }, byUnit(value, series.unit)));
        }
      });
      const note = STATUS_NOTES[series.status] ?? series.status;
      const needed = series.status === "too_few_matched_hours" ? ` (${family.min_matched_hours} needed)` : "";
      tr.append(
        el(
          "td",
          { class: "night-col", dataset: { family: family.family, cn2, series: name, status: series.status } },
          series.forecast_median === null ? null : el("span", { class: "night-medians", text: `${byUnit(series.forecast_median, series.unit)} · ESO ${byUnit(series.eso_median, series.unit)}` }),
          el("span", { class: "night-hours", text: [hours(series.matched_hours), note + needed].filter(Boolean).join(", ") }),
        ),
      );
      body.append(tr);
    }
  }
  const key = el("p", { class: "check-key" }, "In a cell with no value: ");
  [...used].filter((r) => reasons[r]).forEach((r, i) => key.append(i ? "; " : "", el("strong", { text: reasons[r][0] }), ` ${reasons[r][1]}`));
  key.append(".");
  return [el("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "Last night's hourly pairs" }, el("table", { class: "check-pairs" }, el("thead", {}, head), body)), used.size ? key : null];
}

/** One family's primary run for the Night, as the file gives it: the newest run that
 *  was complete for the Night at sunset (it had every one of its steps for the Night's
 *  dark time; later steps may still have been arriving); or, when none was, a run with
 *  the steps it had; or why it has none that is used (`run_reason`; a stale run keeps
 *  its time). */
function runLine(family, tz, sunset, rules) {
  const used = family.run_complete_at_sunset ? "used" : "partial";
  const item = el("li", { dataset: { family: family.family, run: family.run_reason ?? used } }, el("span", { class: "run-model", text: family.name }), ": ");
  const by = sunset ? ` (${clockLabel(sunset, tz)})` : "";
  if (family.run_time === null) {
    item.append(el("span", { class: "stale", text: `no run was fetched by sunset${by}.` }));
    return item;
  }
  const label = `run ${runLabel(family.run_time)}`;
  if (family.run_reason === "stale_run") {
    item.append(el("span", { class: "stale", text: `${label}, its newest fetched by sunset${by}, was more than ${rules.stale_after_h} hours old by then: stale, so it is not used.` }));
    return item;
  }
  const steps = `${family.steps_at_sunset} ${family.steps_at_sunset === 1 ? "step" : "steps"}`;
  const run = family.run_complete_at_sunset
    ? `${label}, its newest that had every step for this Night's dark time by sunset${by}`
    : `${label}, which had ${steps} by sunset${by} but not every one for this Night's dark time: no run under ${rules.stale_after_h} hours old had them all, so it is scored on the steps it had`;
  const every = family.step_h === 1 ? "a value every hour" : `a value every ${family.step_h} hours`;
  item.append(`${run}; ${family.level_count} pressure levels; ${every}.`);
  return item;
}

// -- statistics ---------------------------------------------------------------------

function estimate(e, format) {
  if (e.value === null) return [el("span", { class: "none", text: "–" })];
  const out = [el("span", { class: "stat-value", text: format(e.value) })];
  if (e.low !== null && e.high !== null) out.push(el("span", { class: "stat-interval", text: `${format(e.low)} to ${format(e.high)}` }));
  return out;
}

/** What the statistics rows are called: each family's name and each Cₙ² model's
 *  relocation label, as last night's part of the file gives them. */
function rowNames(last) {
  const names = { family: {}, relocation: {} };
  for (const f of last.families) {
    names.family[f.family] = f.name;
    for (const [cn2, model] of Object.entries(f.cn2)) names.relocation[cn2] ??= model.relocation;
  }
  return names;
}

function statRowHead(row, names) {
  const against = row.series === "free_atmosphere" ? "free atmosphere" : "total";
  const note = seriesNote(row.cn2_model, row.series, names.relocation[row.cn2_model]);
  return el("th", { scope: "row" }, el("span", { class: "label", text: names.family[row.family] ?? row.family }), el("span", { class: "row-note", text: `${against} against ${row.eso}: ${note}` }));
}

function statsTable(stats, kind, names) {
  const three = (v) => fixed(v, 3);
  const bias = (v) => signed(v, 3);
  const head = el("tr", {}, el("th", { class: "corner", scope: "col", text: kind === "hourly" ? "Hourly pairs" : "Nightly medians" }));
  for (const text of ["Nights scored", "n", "Bias ″", "RMSE ″", "Pearson r", "Spearman ρ", "Persistence RMSE ″", "Intervals"]) head.append(el("th", { scope: "col", text }));
  const body = el("tbody");
  for (const row of stats.rows) {
    const s = row[kind];
    const data = { family: row.family, cn2: row.cn2_model, series: row.series, kind };
    const tr = el("tr", { dataset: data }, statRowHead(row, names));
    const cell = (stat, ...children) => tr.append(el("td", { dataset: { stat } }, ...children));
    const provisional = row.provisional_nights ? el("span", { class: "stat-interval", text: `${row.provisional_nights} provisional` }) : null;
    tr.append(el("td", { dataset: { stat: "nights" }, title: row.first_night ? `Nights ${row.first_night} to ${row.last_night}` : null }, el("span", { class: "stat-value", text: `${row.scored_nights} of ${row.nights}` }), provisional));
    cell("n", String(s.n));
    cell("bias", ...estimate(s.bias, bias));
    cell("rmse", ...estimate(s.rmse, three));
    cell("pearson_r", ...estimate(s.pearson_r, three));
    cell("spearman_rho", ...estimate(s.spearman_rho, three));
    cell("persistence_rmse", ...estimate(s.persistence_rmse, three), s.persistence_n ? el("span", { class: "stat-interval", text: `ours ${three(s.rmse_where_persistence.value)}, n ${s.persistence_n}` }) : null);
    // the file says how the intervals were made; any other answer is its own words
    const given = row.intervals === "bootstrap_by_night";
    tr.append(el("td", { class: given ? "intervals" : "intervals none", dataset: { stat: "intervals" }, text: given ? `${Math.round(stats.interval_level * 100)} %, bootstrap by Night` : row.intervals }));
    body.append(tr);
  }
  return el("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": kind === "hourly" ? "Statistics over hourly pairs" : "Statistics over nightly medians" }, el("table", { class: "check-stats" }, el("thead", {}, head), body));
}

function coverageTable(stats, names, words) {
  const reasons = Object.keys(words).filter((r) => stats.rows.some((row) => row.unmatched_reasons[r] > 0));
  const head = el("tr", {}, el("th", { class: "corner", scope: "col", text: "Coverage" }));
  for (const text of ["Counted hours", "ESO measured", "Matched and scored", "Matched, Night not scored"]) head.append(el("th", { scope: "col", text }));
  for (const r of reasons) head.append(el("th", { scope: "col", title: words[r][1], text: `Not matched: ${words[r][0]}` }));
  const body = el("tbody");
  for (const row of stats.rows) {
    const tr = el("tr", { dataset: { family: row.family, cn2: row.cn2_model, series: row.series, kind: "coverage" } }, statRowHead(row, names));
    for (const key of ["counted_hours", "hours_with_eso", "matched_hours", "matched_hours_unscored"]) tr.append(el("td", { dataset: { stat: key }, text: String(row[key]) }));
    for (const r of reasons) tr.append(el("td", { dataset: { stat: r }, text: String(row.unmatched_reasons[r]) }));
    body.append(tr);
  }
  return el("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "Counted hours and why some are not matched" }, el("table", { class: "check-stats" }, el("thead", {}, head), body));
}

// -- the panel ----------------------------------------------------------------------

/** Hide the panel and empty it. */
export function hideCheck() {
  const box = document.getElementById("paranal-check");
  box.hidden = true;
  box.replaceChildren();
}

/** When ESO gave the answers the Night is scored from: the later of its tables' fetches. */
function answeredAt(last) {
  return Object.values(last.eso)
    .map((monitor) => monitor.fetched_at)
    .sort()
    .at(-1);
}

/** Draw the panel in the place view, or hide it: `panel` is the set's
 *  paranal-check.json (null when the set has none) and is shown on its own place only.
 *  `setUrl` is the product set's folder, for the report's link. */
export function renderCheck(panel, place, setUrl) {
  if (panel === null || panel.place !== place.place.id) {
    hideCheck();
    return;
  }
  const box = document.getElementById("paranal-check");
  const tz = place.place.time_zone;
  const last = panel.last_night;
  const rules = panel.rules;
  const names = rowNames(last);
  const labels = panel.labels;
  const words = reasonWords(rules);

  const days = `${rules.refetch_after_days} ${rules.refetch_after_days === 1 ? "day" : "days"}`;
  const answered = answeredAt(last);
  const status =
    last.status === "provisional"
      ? ["Night of ", nightLabel(last.night), ": ", el("strong", { class: "caution", text: "provisional" }), `, scored from ESO's first answer. ESO is asked again ${days} after the first time, and the Night is then final.`]
      : ["Night of ", nightLabel(last.night), `: final, scored from what ESO answered on ${dayLabel(answered, tz)} (${days} or more after it was first due); it does not change any more.`];
  const flagged = labels.height_difference_flagged ? el("strong", { class: "caution", text: " (flagged: a large difference)" }) : null;
  const [table, key] = pairsTable(last, tz, words);
  const stats = panel.statistics;
  const children = [
    el("h2", { id: "check-title", text: "Paranal check: the forecast against ESO's measurements" }),
    el("p", { class: "check-status", id: "check-status" }, ...status),
    el(
      "p",
      { class: "note", id: "check-labels" },
      "Every forecast seeing value here is ",
      el("strong", { text: labels.calibration }),
      `: this comparison fits and changes nothing. Seeing is at ${labels.seeing}. The observer is at ${metres(labels.observer_height_m)} ` +
        `(Copernicus GLO-30); the observatory's published height is ${metres(labels.published_height_m)}, a difference of ${signed(labels.height_difference_m, 1)} m`,
      flagged,
      `. ${panel.note} Only the hours of dark time at ${place.place.name} are counted.`,
    ),
    el("ul", { class: "runs check-runs" }, ...last.families.map((f) => runLine(f, tz, last.sunset, rules))),
    el("h3", { text: `Last night, hour by hour (${place.place.name} time)` }),
    table,
    key,
    el("h3", { id: "check-stats-title", text: `The last ${stats.window_scored_nights} scored Nights` }),
    el(
      "p",
      { class: "note" },
      `Each row covers the Nights back to its ${stats.window_scored_nights}th most recent scored Night (all of them while there are fewer). Bias is the forecast minus ESO. ` +
        `From ${stats.min_nights_for_intervals} scored Nights on, each number has an interval under it. The persistence baseline uses the Night before's ESO median as the forecast; ours over the same pairs is under it.`,
    ),
    statsTable(stats, "hourly", names),
    statsTable(stats, "nightly", names),
    coverageTable(stats, names, words),
  ];
  const provisional = panel.nights.filter((n) => n.status === "provisional").length;
  children.push(el("p", { class: "check-nights", id: "check-nights", text: `Recorded so far: ${panel.nights.length} ${panel.nights.length === 1 ? "Night" : "Nights"}, ${provisional} of them provisional.` }));
  if (panel.waiting.length) {
    const earlier = panel.waiting_earlier ? `; and ${panel.waiting_earlier} earlier ${panel.waiting_earlier === 1 ? "Night" : "Nights"}, listed in the report` : "";
    children.push(el("p", { class: "check-waiting", id: "check-waiting", text: `Nights without a record: ${panel.waiting.map((w) => `${nightLabel(w.night)} (${w.reason})`).join("; ")}${earlier}.` }));
  }
  if (panel.report) {
    children.push(
      el("p", { class: "check-report" }, el("a", { id: "check-report", href: new URL(panel.report.file, setUrl).href, text: "Weekly report (Markdown)" }), `: all Nights, the last 4 weeks, and the forecast by lead time; written ${dayLabel(panel.report.written_at, tz)} ${clockLabel(panel.report.written_at, tz)}.`),
    );
  }
  children.push(el("p", { class: "credits check-credit", id: "check-credit", text: panel.credit }));
  // shown only once every part is drawn: an error above leaves the panel as it was
  box.dataset.night = last.night;
  box.dataset.status = last.status;
  box.replaceChildren(...children.filter((c) => c !== null));
  box.hidden = false;
}
