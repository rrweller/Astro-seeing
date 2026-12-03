# Roadmap: status, work order and session prompts

**This is the single source for what runs next, where it runs, and the prompt that starts it.** It is a living document: every session updates it as it starts and finishes, following [`docs/agents/session-handoff.md`](agents/session-handoff.md). **It lists only unfinished work:** when an item's PR merges, its entry is deleted (D70). Status changes and those deletions are committed straight to `dev` (D67, D70); everything else changes through pull requests.

- Decisions live in `docs/decisions.md`. Finished work is there and in the merged PRs, the closed tickets and git history.
- Ticket discussions live in GitHub issues under the two maps:
  - [Map #6: the way to Gate 1](https://github.com/rrweller/Astro-seeing/issues/6) (historical track)
  - [Map #20: the way to F1](https://github.com/rrweller/Astro-seeing/issues/20) (forecast track)

## How to use it

1. Look at the **status board** below (or the colored diagram). Anything `ready` can start now. Items in the same wave can run at the same time.
2. Open the item's section under **Prompts**. Start a new cloud session on `rrweller/Astro-seeing` (`cloud` items) or a Claude Code session on CT 350 (`CT` items). Paste the whole prompt as your first message. Many prompts begin with a slash command such as `/mattpocock-skills:implement`. Keep it as the very first thing in the message: that's what starts the skill, and the rest of the prompt goes to it as its instructions.
3. The session marks the item `in-progress`, then `review` when its PR is open. After you merge the PR, it **deletes the item from this file** (board line, diagram node and arrows, table rows, prompt) and moves the items that were waiting only on it to `ready`. If a session ends early, the next session's sweep catches up.
4. `needs-you` means the item is waiting on you: a merge, a login, an approval, or being at home.

## Status board

Each line: ID · **state** · where it runs · item · tickets and PRs. Sessions edit only the state word and the link, or delete the whole entry once the item is finished, per `docs/agents/session-handoff.md`; the blank lines between entries are deliberate.

- `C10` · **needs-you** · cloud · Reproduction spec and CT tickets (needs your approval) · needs you: merge PR [#116](https://github.com/rrweller/Astro-seeing/pull/116) · spec [#107](https://github.com/rrweller/Astro-seeing/issues/107)

- `C12` · **needs-you** · cloud · Experiment spec and CT tickets (needs your approval) · needs you: merge [PR #144](https://github.com/rrweller/Astro-seeing/pull/144) · spec [#128](https://github.com/rrweller/Astro-seeing/issues/128)

- `C13` · **ready** · cloud · F1 coordinator, reusable: one run takes up to 5 ready F1 cloud tickets (you answer questions) · waits for: F1-19 needs C8 (ESO fetcher) merged; F1-20 needs F1-19 · ticket: none

- `C14` · **ready** · cloud · Fix the map page's flaky cell-click browser tests · ticket: none yet

- `C15` · **ready** · cloud · Calibration matching: hour values, matched hours, Nights, counts and reasons · [#117](https://github.com/rrweller/Astro-seeing/issues/117)

- `C16` · **ready** · cloud · Site model series: the product estimator and its height table · [#118](https://github.com/rrweller/Astro-seeing/issues/118)

- `C17` · **blocked** · cloud · The committed split file and the fit (you merge its PR) · [#119](https://github.com/rrweller/Astro-seeing/issues/119)

- `C18` · **blocked** · cloud · Cross-validation, scoring, freeze file, held-out run guards, report tables · [#120](https://github.com/rrweller/Astro-seeing/issues/120)

- `C19` · **blocked** · cloud · Point fetcher: 2 m temperature, total cloud, boundary-layer height, at the grid points around each site · [#129](https://github.com/rrweller/Astro-seeing/issues/129)

- `C20` · **blocked** · cloud · Terrain tiles for a list of sites, and site heights · [#130](https://github.com/rrweller/Astro-seeing/issues/130)

- `C21` · **blocked** · cloud · The exponential-random overlap rule · [#131](https://github.com/rrweller/Astro-seeing/issues/131)

- `C22` · **blocked** · cloud · ESO fetcher: the averaged sky-temperature table · [#132](https://github.com/rrweller/Astro-seeing/issues/132)

- `C23` · **blocked** · cloud · Cloud at a site, on the site model series · [#134](https://github.com/rrweller/Astro-seeing/issues/134)

- `C24` · **blocked** · cloud · Experiment tools: thinning, good-night counts, cloud scores · [#133](https://github.com/rrweller/Astro-seeing/issues/133)

- `C25` · **blocked** · cloud · The W71 ground-layer series for calibration stage 2 · [#135](https://github.com/rrweller/Astro-seeing/issues/135)

- `F1-19` · **ready** · cloud · Paranal scoring: hourly ESO values, matched hours, statistics · waits also for C8's ticket · [#68](https://github.com/rrweller/Astro-seeing/issues/68)

- `F1-20` · **blocked** · cloud · Paranal check end to end: ESO fetch, nights, panel, weekly report · [#69](https://github.com/rrweller/Astro-seeing/issues/69)

- `F1-21` · **blocked** · CT · CT: install the service and page, live trials, alerts once · [#70](https://github.com/rrweller/Astro-seeing/issues/70)

- `F1-22` · **blocked** · CT · CT: the 28-night run, size report and reports/f1.md · [#71](https://github.com/rrweller/Astro-seeing/issues/71)

- `K1` · **needs-you** · CT · Recover the ntfy URL; pull `dev` and restart the notify watcher · needs you: be at home

- `K2` · **in-progress** · CT · TMT ERA5 download finishing (~28–29 Nov), then survey the stores · download running

- `K3` · **needs-you** · CT · TMT login · [#14](https://github.com/rrweller/Astro-seeing/issues/14)

- `K4` · **blocked** · CT · One model-level (ERA5 complete) test request · [#16](https://github.com/rrweller/Astro-seeing/issues/16)

- `K5` · **ready** · CT · Fetch surface pressure at the 8 Haslebacher sites · ticket: none yet

- `K6` · **ready** · CT · Surface-request cost check, then the raw GRIB archive move · ticket: none yet

- `K7` · **blocked** · CT · First pilot request: 1–16 June 2023, global, ~104 GB · ticket: none yet

- `K8` · **ready** · CT · ESO DIMM/MASS fetch for 2021–2025 · ticket: none yet

- `K9a` · **blocked** · CT · Haslebacher (a): their code vs ours at Paranal · [#109](https://github.com/rrweller/Astro-seeing/issues/109)

- `K9b` · **blocked** · CT · Priyatikanto at Timau: the 48-variant grid · [#110](https://github.com/rrweller/Astro-seeing/issues/110)

- `K9c` · **blocked** · CT · Bi at 7 sites: one variant judged across all sites · [#111](https://github.com/rrweller/Astro-seeing/issues/111)

- `K9d` · **blocked** · CT · Osborn & Sarazin at Paranal: the agreed emulation · [#112](https://github.com/rrweller/Astro-seeing/issues/112)

- `K9e` · **blocked** · CT · Haslebacher (b): Table 4 starting levels from surface pressure · [#113](https://github.com/rrweller/Astro-seeing/issues/113)

- `K9f` · **blocked** · CT · Haslebacher (a) at Mauna Kea and San Pedro Mártir · [#114](https://github.com/rrweller/Astro-seeing/issues/114)

- `K9g` · **blocked** · CT · Haslebacher (c): the written account · [#115](https://github.com/rrweller/Astro-seeing/issues/115)

- `K10a` · **blocked** · CT · Fetch surface pressure, 2 m temperature, total cloud and boundary-layer height at the Chile sites, 2021–2025 · [#136](https://github.com/rrweller/Astro-seeing/issues/136)

- `K10b` · **blocked** · CT · GLO-30 tiles and site heights for the experiment sites · [#137](https://github.com/rrweller/Astro-seeing/issues/137)

- `K10c` · **blocked** · CT · ESO sky-temperature rows for 2021, 2023, 2025 and the cloud flag (asks you if its check fails) · [#138](https://github.com/rrweller/Astro-seeing/issues/138)

- `K10d` · **blocked** · CT · Experiment: which overlap rule matches ERA5's total cloud; it ends with a question for you · [#139](https://github.com/rrweller/Astro-seeing/issues/139)

- `K10e` · **blocked** · CT · Experiment: hourly versus 3-hourly profiles · [#140](https://github.com/rrweller/Astro-seeing/issues/140)

- `K10f` · **blocked** · CT · Experiment: terrain-aware versus cell-average seeing · [#141](https://github.com/rrweller/Astro-seeing/issues/141)

- `K10g` · **blocked** · CT · Experiment: cloud above Paranal's height versus total cloud, against the cloud flag · [#142](https://github.com/rrweller/Astro-seeing/issues/142)

- `K10h` · **blocked** · CT · Experiment: pressure levels versus model levels at Paranal 2023 (after K11) · [#143](https://github.com/rrweller/Astro-seeing/issues/143)

- `K11` · **blocked** · CT · Model-level download, Paranal 2023 (~1.70 M fields, after K4 and your [ASK]) · ticket: none yet

- `K12` · **blocked** · CT · TMT DIMM/MASS fetcher and first-data checks (after the TMT login, K3) · [#121](https://github.com/rrweller/Astro-seeing/issues/121)

- `K13` · **blocked** · CT · Calibration stage 1: K on MASS seeing at the fit sites · [#122](https://github.com/rrweller/Astro-seeing/issues/122)

- `K14` · **blocked** · CT · Calibration stage 2 = the ground-layer experiment; it ends with a question for you on [#124](https://github.com/rrweller/Astro-seeing/issues/124) · [#123](https://github.com/rrweller/Astro-seeing/issues/123)

- `K15` · **blocked** · CT · The freeze: after your ground-layer choice ([#124](https://github.com/rrweller/Astro-seeing/issues/124)), the reproductions and the terrain experiment; you merge its PR · [#125](https://github.com/rrweller/Astro-seeing/issues/125)

- `K16` · **blocked** · CT · The single held-out run and reports/calibration.md · [#126](https://github.com/rrweller/Astro-seeing/issues/126)

## Dependency diagram

Colors show each item's state (legend at the bottom). The arrows show what has to finish first.

```mermaid
flowchart LR
  subgraph cloud["Cloud"]
    C10["C10 · Reproduction spec"]
    C12["C12 · Experiment spec"]
    C13["C13 · F1 coordinator (reusable)"]
    C14["C14 · Map-page test fix"]
    C15["C15 · Calibration matching #117"]
    C16["C16 · Site model series #118"]
    C17["C17 · Split file and fit #119"]
    C18["C18 · Scoring, freeze file, guards #120"]
    C19["C19 · Point fetcher, four variables #129"]
    C20["C20 · Terrain tiles, site heights #130"]
    C21["C21 · Exponential-random overlap #131"]
    C22["C22 · ESO sky-temperature table #132"]
    C23["C23 · Cloud at a site #134"]
    C24["C24 · Experiment tools #133"]
    C25["C25 · W71 series #135"]
    F1_19["F1-19 · Paranal scoring #68"]
    F1_20["F1-20 · Paranal check #69"]
  end
  subgraph ct["CT, at home"]
    K1["K1 · ntfy URL, restart watcher"]
    K2["K2 · TMT download, survey"]
    K3["K3 · TMT login #14"]
    K4["K4 · Model-level test #16"]
    K5["K5 · Fetch surface pressure"]
    K6["K6 · Cost check, archive move"]
    K7["K7 · First 104 GB pilot request"]
    K8["K8 · ESO 2021–2025 fetch"]
    K9a["K9a · Haslebacher (a) Paranal #109"]
    K9b["K9b · Priyatikanto, Timau #110"]
    K9c["K9c · Bi, 7 sites #111"]
    K9d["K9d · O&S, Paranal #112"]
    K9e["K9e · Haslebacher (b) levels #113"]
    K9f["K9f · Haslebacher (a) MK, SPM #114"]
    K9g["K9g · Haslebacher (c) account #115"]
    K10a["K10a · Point fetch, Chile #136"]
    K10b["K10b · GLO-30 tiles, heights #137"]
    K10c["K10c · ESO rows, cloud flag #138"]
    K10d["K10d · Overlap check #139"]
    K10e["K10e · Hourly vs 3-hourly #140"]
    K10f["K10f · Terrain experiment #141"]
    K10g["K10g · Cloud vs observations #142"]
    K10h["K10h · Levels experiment #143"]
    K11["K11 · Model-level download"]
    K12["K12 · TMT fetch, first-data checks #121"]
    K13["K13 · Calibration stage 1 #122"]
    K14["K14 · Stage 2, ground-layer experiment #123"]
    K15["K15 · Freeze #125"]
    K16["K16 · Held-out run, calibration report #126"]
    F1_21["F1-21 · CT install, live trials #70"]
    F1_22["F1-22 · 28-night run, F1 report #71"]
  end
  F1_19 --> F1_20
  F1_19 --> F1_21
  F1_20 --> F1_21
  F1_21 --> F1_22
  K2 --> K4 --> K7
  K6 --> K7
  C10 --> K9a --> K9b --> K9c --> K9d
  C10 --> K9e
  K5 --> K9e
  K9a --> K9f
  K2 --> K9f
  K9a --> K9g
  K9e --> K9g
  K9f --> K9g
  C12 --> C19
  C12 --> C20
  C12 --> C21
  C12 --> C22
  C12 --> C24
  C16 --> C23
  C21 --> C23
  C23 --> C25
  C19 --> K10a
  C20 --> K10b
  C22 --> K10c
  C23 --> K10d
  C24 --> K10d
  K2 --> K10d
  C23 --> K10e
  C24 --> K10e
  K10b --> K10e
  K2 --> K10e
  K10b --> K10f
  C23 --> K10f
  C24 --> K10f
  K13 --> K10f
  K10a --> K10g
  K10b --> K10g
  K10c --> K10g
  K10d --> K10g
  C23 --> K10g
  C24 --> K10g
  K13 --> K10h
  K11 --> K10h
  C23 --> K10h
  C24 --> K10h
  K4 --> K11
  K7 --> K11
  C15 --> C17 --> C18
  K3 --> K12
  C16 --> K13
  C18 --> K13
  K12 --> K13
  K8 --> K13
  K2 --> K13
  K13 --> K14
  K10a --> K14
  C25 --> K14
  K14 --> K15
  K9d --> K15
  K9g --> K15
  K10f --> K15
  K15 --> K16
  subgraph legend["Legend"]
    direction LR
    Lreview["review"]:::review
    Lprog["in-progress"]:::inprogress
    Lready["ready"]:::ready
    Lyou["needs-you"]:::needsyou
    Lblock["blocked"]:::blocked
  end
  style cloud fill:#f6f8fa,stroke:#d0d7de,color:#1f2328
  style ct fill:#f6f8fa,stroke:#d0d7de,color:#1f2328
  style legend fill:#ffffff,stroke:#d0d7de,color:#1f2328
  classDef review fill:#8250df,stroke:#6639ba,color:#ffffff
  classDef inprogress fill:#0969da,stroke:#0550ae,color:#ffffff
  classDef ready fill:#fff8c5,stroke:#9a6700,color:#1f2328
  classDef needsyou fill:#fb8f44,stroke:#bc4c00,color:#1f2328
  classDef blocked fill:#ffebe9,stroke:#cf222e,color:#1f2328
  %% Status lines: one per item, each followed by a `%% ---` spacer. Sessions change only the last word.
  class C10 needsyou
  %% ---
  class C12 needsyou
  %% ---
  class C13 ready
  %% ---
  class C14 ready
  %% ---
  class C15 ready
  %% ---
  class C16 ready
  %% ---
  class C17 blocked
  %% ---
  class C18 blocked
  %% ---
  class C19 blocked
  %% ---
  class C20 blocked
  %% ---
  class C21 blocked
  %% ---
  class C22 blocked
  %% ---
  class C23 blocked
  %% ---
  class C24 blocked
  %% ---
  class C25 blocked
  %% ---
  class F1_19 ready
  %% ---
  class F1_20 blocked
  %% ---
  class F1_21 blocked
  %% ---
  class F1_22 blocked
  %% ---
  class K1 needsyou
  %% ---
  class K2 inprogress
  %% ---
  class K3 needsyou
  %% ---
  class K4 blocked
  %% ---
  class K5 ready
  %% ---
  class K6 ready
  %% ---
  class K7 blocked
  %% ---
  class K8 ready
  %% ---
  class K9a blocked
  %% ---
  class K9b blocked
  %% ---
  class K9c blocked
  %% ---
  class K9d blocked
  %% ---
  class K9e blocked
  %% ---
  class K9f blocked
  %% ---
  class K9g blocked
  %% ---
  class K10a blocked
  %% ---
  class K10b blocked
  %% ---
  class K10c blocked
  %% ---
  class K10d blocked
  %% ---
  class K10e blocked
  %% ---
  class K10f blocked
  %% ---
  class K10g blocked
  %% ---
  class K10h blocked
  %% ---
  class K11 blocked
  %% ---
  class K12 blocked
  %% ---
  class K13 blocked
  %% ---
  class K14 blocked
  %% ---
  class K15 blocked
  %% ---
  class K16 blocked
  %% ---
```

In the diagram, the class names are `review`, `inprogress`, `ready`, `needsyou` and `blocked`. There's no `done`: finished items are deleted. Mermaid class names can't contain hyphens, so `in-progress` is written `inprogress` and `needs-you` is written `needsyou`. Node IDs can't either, so item `F1-7` is the node `F1_7` (its edges and its `class F1_7 …` line).

## Work order

### Cloud waves

Items in a wave can run at the same time. A later wave usually depends on an earlier one, or is simply lower priority.

**F1 tickets (waves 4–9):** their "Touches" column and each ticket's "Can run alongside:" line show which can run at the same time; one-line additions to `cli.py` and the forecast config don't count as overlap. F1-1 to F1-3 are the first working slice (one forecast model, one place, the page shows data).

**Practical limit:** you can answer only one grilling session at a time. Coding sessions run on their own, but keep to about three at once so their PRs don't conflict much. The "Touches" column shows which ones overlap.

| Wave | ID | Needs you? | Touches |
|---|---|---|---|
| 3 | C10 | yes: approve | issues, this file |
| 3 | C12 | yes: approve | issues, this file |
| 4+ | C13 | yes: answer the helpers' questions | runs the ready F1 cloud tickets, up to 5 per run (see their rows) |
| 1 | C14 | no | `tests/test_forecast_map_page.py`; `web/forecast/` only if the page itself is at fault |
| 4 | C15 | no | new `calibration/` package: matching |
| 4 | C16 | no | `calibration/` site model series (reads `repro/` and `physics/`, changes neither) |
| 5 | C17 | yes: merge (it commits the split file) | `calibration/` split file and fit |
| 6 | C18 | no | `calibration/` cross-validation, scoring, freeze file, held-out run |
| 4 | C19 | no | `download/` point fetcher, `configs/timeseries.yaml`, `cli.py` |
| 4 | C20 | no | new shared terrain module; `forecast/places/` (code moves, behaviour unchanged), `cli.py` |
| 4 | C21 | no | `physics/cloud.py` |
| 4 | C22 | no | ESO fetcher, `configs/eso.yaml`, `tests/fixtures/eso/` |
| 5 | C23 | no | `calibration/` site model series (after C16 and C21) |
| 4 | C24 | no | new experiment tools (pure functions) |
| 6 | C25 | no | `calibration/` W71 series (after C23) |
| 5 | F1-19 | no | `forecast/` paranal scoring |
| 8 | F1-20 | no | `forecast/` paranal, column (relocation), tick, `web/forecast/` Paranal panel, `cli.py` |

### CT order

Copernicus allows **one job at a time per account** (D39). So the items that use it run strictly one after another:

1. K2 (the TMT queue, running now);
2. K4;
3. K7;
4. K11 (only after your [ASK] on K4's numbers, D59).

F1-21 and F1-22 (the forecast's live trials and its 28-night run) don't use it either. Items that don't use that slot can run alongside them: K5 uses its own time-series slot, and K6's cost estimates submit nothing. K10a to K10c (the time-series product in its own slot, GLO-30 tiles from AWS, ESO rows) don't use it either, and the experiments K10d to K10h read stores that are already on the NAS. Nor do K12 to K16: K12 talks only to TMT's server, and the calibration runs read stores that are already on the NAS.

| ID | Depends on | Uses the CDS slot? |
|---|---|---|
| K1 | — | no |
| K2 | — | yes (running now) |
| K3 | — | no |
| K4 | K2 | **yes** |
| K5 | — | own slot |
| K6 | — | estimates only |
| K7 | K4, K6 | **yes** |
| K8 | — | no |
| K9a | C10 | no |
| K9b | K9a | no |
| K9c | K9b | no |
| K9d | K9c | no |
| K9e | C10, K5 | no |
| K9f | K9a, K2 (the TMT stores verified) | no |
| K9g | K9a, K9e, K9f | no |
| K10a | C19 | own slot (time-series product) |
| K10b | C20 | no (AWS only) |
| K10c | C22 | no (ESO only) |
| K10d | C21, C23, C24, K2 (the TMT stores verified) | no |
| K10e | C23, C24, K10b, K2 (the TMT stores verified) | no |
| K10f | K10b, C23, C24, K13 (stage 1's matched tables and fit) | no |
| K10g | K10a, K10b, K10c, K10d, C23, C24 | no |
| K10h | K11, K13, C23, C24 | no (the download is K11's) |
| K11 | K4, K7, and your [ASK] on the size | **yes** |
| K12 | K3 (the TMT login, #14) | no (TMT's server only) |
| K13 | C16, C18 (and through it C15, C17), K12, K8, K2 (the TMT stores verified) | no |
| K14 | K13, K10a (the point fetch at the Chile sites), C25 (the W71 series) | no |
| K15 | K14, your ground-layer choice (#124), K9a–K9g (every reproduction landed), K10f (the terrain experiment) | no |
| K16 | K15 (your merge of its PR is the freeze) | no |
| F1-21 | F1-19, F1-20 | no |
| F1-22 | F1-21 | no |

## Reserved D-numbers

Parallel sessions would otherwise take the same number.

| D-number | Item |
|---|---|
| D61 | C10 |
| D69 | C12 |
| D94 | C13 |
| D96 | C14 |
| D97–D103 | K9a to K9g, in order |
| D104–D107 | C15 to C18, in order |
| D108–D112 | K12 to K16, in order |
| D113–D119 | C19 to C25, in order |
| D120–D127 | K10a to K10h, in order |
| D89–D92 | F1-19 to F1-22, in order (F1-n takes D70+n) |

- D67 is this roadmap process; D70 is deleting finished items; D93 is agents merging into `dev` and the coordinator.
- When an item is deleted, its row here goes too: its number is then on `dev`.
- A session needing more than one number adds letters (D62a, D62b, …).
- New items take the next free number after the highest on `dev`, in open PRs, and in this table, and add it to this table in their PR.

---

## Prompts

Every prompt has the same first sentence, which loads the session protocol. Most put a slash command in front of it on the same line, which starts that item's main skill. Copy everything inside the box and send it as one message. If a session ever shows the skill without the rest of the prompt (it shouldn't), send the prompt again without the slash command as the next message.

### C10. Reproduction spec and CT tickets

Needs your approval. Once you've approved the spec, the session asks you to send `/mattpocock-skills:to-tickets #<spec issue>` as your next message.

```text
/mattpocock-skills:to-spec Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C10.

Skills: this message starts to-spec. Write the reproduction spec in its template and check its seams with Riley. A session can't start to-tickets itself, so once Riley approves the spec, ask Riley to send "/mattpocock-skills:to-tickets #<spec issue number>" as the next message. Then cut the tickets with it, using the extra ticket lines below. Use mattpocock-skills:grilling for the open question about missed tolerances, mattpocock-skills:domain-modeling for terms and the decision entry, and mattpocock-skills:writing-for-agents when writing the per-ticket prompts for docs/roadmap.md.

You are a cloud session on rrweller/Astro-seeing. Work from origin/dev. Read:
- AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, docs/roadmap.md, docs/RESEARCH.md in full;
- decisions D19, D27, D28, D35, D57, D58 and D59;
- the research notes on branches research/os2018-nights and research/bi2023-altitudes;
- the merged code from roadmap items C9 (site reader) and C5 (surface-pressure fetcher).

Task: write the reproduction spec as an issue under map #6, then its tickets (follow docs/agents/issue-tracker.md).
- Create one runs-on:ct ticket per paper, in D57's order: Haslebacher (a) Paranal, Priyatikanto, Bi, O&S. Add Haslebacher (b) (Table 4 levels) and Haslebacher (c) (the written account).
- Each ticket states:
  - the variant grid fixed before running. Priyatikanto's grid includes both readings of the cubic step in pressure, `PriyatikantoCubic(cubic_to="native")` and `PriyatikantoCubic(cubic_to="target")`, crossed with D57 item 10's variants (Riley, 2026-11-28; D66 item 6). O&S masks underground levels with the bilinearly blended orography, as `read_site` does (Riley, 2026-11-28; D66 item 7);
  - the gating variant and its tolerance (D19);
  - the input store ids;
  - the outputs: notebook, reports/repro_<paper>.md, golden JSON;
  - "Suggested skills: start with /mattpocock-skills:implement; mattpocock-skills:diagnosing-bugs if a result misses its tolerance; mattpocock-skills:research for the written account".
- Reuse existing tickets rather than duplicating them.
- Include what happens when a reproduction misses its tolerance, as an open question for Riley with a recommendation (map #6 lists it as unspecified).

Show Riley the outline and ticket list for approval (C10 to needs-you while you wait). Record decisions as D61. In a PR into dev, replace roadmap item K9 with one item per ticket (K9a, K9b, …), each with a board line, diagram node, edges, a class line followed by a %% --- spacer, and a short prompt. The prompt starts with "/mattpocock-skills:implement" followed on the same line by this prompt's standard first sentence (with the new ID), then has a "Skills:" line.

The Blocked by line in each ticket body is the source of truth (docs/agents/issue-tracker.md). Don't close or change map #6 except to add the spec and tickets as sub-issues.
```

### C12. Experiment spec and CT tickets

Needs your approval. Like C10: the prompt starts with `/mattpocock-skills:to-spec`, and once you've approved the spec, the session asks you to send `/mattpocock-skills:to-tickets #<spec issue>` as your next message.

```text
/mattpocock-skills:to-spec Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C12.

Skills: this message starts to-spec. Write the experiment spec in its template and check its seams with Riley. A session can't start to-tickets itself, so once Riley approves the spec, ask Riley to send "/mattpocock-skills:to-tickets #<spec issue number>" as the next message. Use mattpocock-skills:codebase-design for the new fetchers' interfaces, mattpocock-skills:domain-modeling for terms (CONTEXT.md: Switch rule, Overlap rule) and the decision entry, and mattpocock-skills:writing-for-agents for the per-ticket prompts.

You are a cloud session on rrweller/Astro-seeing. Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, docs/roadmap.md and docs/RESEARCH.md in full; decisions D5, D6, D7, D19, D57, D58 and D59; src/astroseeing/physics/ (cloud.py, groundlayer.py, integrate.py); and the merged code from C5 (point fetcher), C8 (ESO fetcher) and C9 (site reader).

Task: write the spec for the five experiments of D59 as an issue under map #6, then its tickets (follow docs/agents/issue-tracker.md). Each experiment's ticket states D59's sites, periods, metric and switch rule, its input store ids, and its outputs (notebook, reports/exp_<name>.md). At least:
- runs-on:cloud: extend C5's point fetcher from sp to sp, 2t and tcc (D59 item 5), against a fake backend, with tests;
- runs-on:cloud: a GLO-30 tile fetcher for a list of sites (public AWS bucket, anonymous; checksums; missing-tile check; RESEARCH §7), with tests;
- runs-on:cloud: the exponential-random overlap rule with a decorrelation length, added to physics/cloud.py with known-answer and property tests (D59 item 6);
- runs-on:ct: fetch sp, 2t, tcc at the Chile sites 2021–2025 (time-series slot); fetch the GLO-30 tiles;
- runs-on:ct: ESO LHATPRO IR rows for 2021, 2023, 2025 and the clear/cloudy flag research step (it must reproduce Kerber et al. 2014's ~60% cloud-free nights first);
- runs-on:ct, one per experiment: D6 overlap check; hourly vs 3-hourly; terrain-aware vs cell average; ground layer (shared with C11's stage-2 ticket: reuse it if it exists, never duplicate); cloud above height vs observations; pressure vs model levels (blocked by K11).
Put D59 item 8's order into the Blocked by lines.

Show Riley the outline and ticket list for approval (C12 to needs-you while you wait). Record any decisions as D69. In a PR into dev, replace roadmap item K10 with one item per CT ticket (K10a, K10b, …), each with a board line, diagram node, edges, a class line followed by a %% --- spacer, and a short prompt starting with "/mattpocock-skills:implement" followed on the same line by this prompt's standard first sentence (with the new ID), then a "Skills:" line. Add the cloud tickets as cloud roadmap items (next free C numbers) the same way.

The Blocked by line in each ticket body is the source of truth (docs/agents/issue-tracker.md). Don't close or change map #6 except to add the spec and tickets as sub-issues.
```

### C13. F1 coordinator (reusable)

Paste this prompt into a new chat each time C13 is `ready`. One run takes the F1 cloud tickets that are ready, up to 5, each with its own helper agent, and you answer the helpers' questions in that one chat. It merges each PR itself under D93 and keeps the roadmap current. At the end it sets C13 up for the next run (`ready`, naming the tickets), sets it `blocked` with the reason, or deletes it when no F1 cloud tickets are left. Tickets it can't run (the two CT tickets, or one waiting on something outside F1) it names, so you can start them with their own prompts. It has no slash command, because a coordinator can't pass one on (D93); each helper loads the tdd and code-review skills itself.

```text
Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C13.

Skills: you coordinate and write no feature code yourself. Each helper agent loads mattpocock-skills:tdd and mattpocock-skills:code-review with its own Skill tool (the helper brief below says so). The implement skill can't be loaded by an agent; tdd, then code-review, then commit is the same work.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access), coordinating one run of F1 build tickets. Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, docs/roadmap.md, the F1 spec #47, and D93 in docs/decisions.md. If pixi is missing, install it (curl -fsSL https://pixi.sh/install.sh | sh), then run pixi install --locked. Riley allows this session and its helpers to push one new branch per ticket and the handoff's direct commits to dev, whatever branch the session was given.

The run: the frontier is every F1 item with `runs-on:cloud` whose roadmap state is `ready` and whose ticket's Blocked by line has only closed issues (a line naming a roadmap item in words, like F1-19's "roadmap item C8", waits until that item is gone from the roadmap). Take tickets from the frontier in roadmap order, at most 3 helpers at once, up to 5 tickets per run; a merge may add new tickets to the frontier mid-run. Claim C13 at the start (ready → in-progress).

For each ticket you take:
1. Claim it: the roadmap status commit (<ID> ready → in-progress) and the ticket claim in docs/agents/issue-tracker.md.
2. Start one helper with the Agent tool: subagent_type general-purpose, run_in_background true, isolation "worktree", with the helper brief below filled in.
3. A helper that returns a question for Riley: put it to Riley here in plain language (CLAUDE.md, "Asking Riley questions"), naming the ticket, and pass his answer back with SendMessage. Riley answers; you relay.
4. A helper that returns a PR: status commit <ID> in-progress → review with the PR link, and subscribe to the PR. Merge it yourself (you're authorized under D93) once every condition in docs/agents/session-handoff.md "Merging into dev" holds. A red check or a serious review finding goes back to that helper with SendMessage; once fixed, re-check.
5. After each merge: close the ticket with a comment linking the PR, delete the item from the roadmap and sweep (the handoff), tell Riley in one line what merged, then fill free helper slots from the frontier until the run has taken 5 tickets.

Helper brief (fill in <ID>, <N>, <D>; F1-n's D-number is D70+n):
"You implement roadmap item <ID>, ticket #<N>, on rrweller/Astro-seeing, in your own worktree on a new branch from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, ticket #<N> with its comments, the F1 spec #47, and the decisions and research notes the ticket names. First load mattpocock-skills:tdd with your Skill tool and build test-first at the ticket's seams. Run single test files as you go, and pixi run lint and pixi run test at the end. Then load mattpocock-skills:code-review, review your branch against origin/dev, and fix what it finds. Load any other skill the ticket's Suggested skills line names that your Skill tool offers. Log non-trivial choices as <D>. Commit, push the branch, and open a PR into dev: the description says it completes <ID> and closes #<N>, marks each acceptance criterion met or not (with why), and lists the review's findings and what you did about each. Leave docs/roadmap.md, the ticket's state and the merge to the coordinator. A choice that belongs to Riley (an ambiguous rule, an [ASK] in AGENTS.md, anything the ticket says to ask) ends your turn: return the question with the options and your recommendation. Return: the PR number, the lint and test results, review findings fixed and left open, and any question."

Pacing: helpers notify you when they finish, and PR events (the check, reviews) wake you. While a helper runs and nothing else is pending, keep one send_later check-in about every 30 min.

The run is done when its tickets are merged, closed and gone from the roadmap (or a blocker only Riley can clear is stated), and no helper is still running. Then set up the next run with one status commit to dev:
- F1 cloud tickets are on the frontier now: C13 → ready, with "next run: <IDs>" on its board line;
- F1 cloud tickets remain, but none is on the frontier: C13 → blocked, with "waits for: <what each needs>" on its board line;
- no F1 cloud tickets remain: delete C13 per the handoff ("roadmap: remove C13 (finished: F1 cloud tickets merged)").
Report to Riley here:
- each PR and what it delivered, and anything left open;
- screenshots from any page ticket;
- what the next run will take, or why there's no next run yet;
- for every F1 ticket a coordinator can't run (runs-on:ct, or waiting on something outside F1), tell Riley to start it in its own chat with its roadmap prompt once its wait is over, naming the ticket and the wait.
Then clean up the helpers' worktrees.
```

### C14. Fix the map page's flaky cell-click browser tests

Doesn't need you, and waits for nothing: ready now. It's worth running soon: until it's fixed, the map-page tests turn any PR's `tests` check red now and then, and agents may only merge on green (D93).

```text
Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C14.

Skills: mattpocock-skills:diagnosing-bugs to find the cause, then mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, docs/agents/issue-tracker.md, decisions D73, D87 and D93, tests/test_forecast_map_page.py, tests/page_browser.py, tests/browser/driver.cjs, web/forecast/js/mapview.js, web/forecast/style.css and .github/workflows/tests.yml, and the comment on PR #94 that describes the failure (https://github.com/rrweller/Astro-seeing/pull/94#issuecomment-7218758964).

Task: the map page's browser tests that click a map cell fail now and then in CI: `click_cell` times out waiting for the cell card to show the clicked row and column. It failed twice on PR #94's head (test_the_dark_hours_layer_shows_the_minutes_left_and_none_as_its_own_colour) and once on dev at 1075a88 in a hand-started run (Actions run 46004749902, test_clicking_elsewhere_opens_the_cell_card_with_that_cells_layer_values), while the same dev commit passed on its push run. Locally, with Playwright's bundled Chromium, the tests passed every time; CI uses Google Chrome (PAGE_TEST_BROWSER_CHANNEL=chrome). First create a ticket under map #20 (labels runs-on:cloud, wayfinder:task), unless one exists, claim it, and put its link on your roadmap board line.

Likely cause, to confirm or rule out: the first click opens the cell card; `.map-body:has(.cell-card[hidden])` in web/forecast/style.css then gives the card a grid column, so the map container narrows, and MapLibre resizes a moment later. `cell_point` can read the map's coordinates before that resize, so the next click lands on another cell.

Requirements:
- Find the cause and fix it at its source: in the tests (for example, wait until the map has settled after the layout change before working out where to click), or in the page if a real user's click during that moment would pick the wrong cell too.
- Never skip, disable, quarantine or retry a test until it passes, and don't fix it by raising timeouts alone.
- Reproduce the failure before the fix if you can (for example a forced delay before the map's resize, a slower CPU, or Chrome instead of Chromium), show it passing after, and say in the PR how you checked.
- Leave the map's behaviour for users unchanged unless the cause is in the page; if it is, say what changes for a user.

Log non-trivial choices as D96 (reserved for this item). Run the full test suite and ruff, then open a PR into dev. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close the ticket with a comment linking the PR, and do the handoff's after-merge steps.
```

### C15. Calibration matching: hour values, matched hours, Nights, counts and reasons

Ticket [#117](https://github.com/rrweller/Astro-seeing/issues/117). Doesn't need you, and waits for nothing: ready now. Can run alongside C16.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C15.

Skills: this message starts implement, and ticket #117 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #117 with its comments, and the decisions the ticket names (D58 and D68 above all). Also read the ESO fetcher from roadmap item C8 and the solar module.

Task: work ticket #117. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D104 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #117. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #117 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C16. Site model series: the product estimator and its height table

Ticket [#118](https://github.com/rrweller/Astro-seeing/issues/118). Doesn't need you, and waits for nothing: ready now. Can run alongside C15 and C17.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C16.

Skills: this message starts implement, and ticket #118 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #118 with its comments, and the decisions the ticket names (D58 and D68 above all). Also read docs/RESEARCH.md §5, the site reader from roadmap item C9 (src/astroseeing/repro/) and src/astroseeing/physics/ (profile, integrate, groundlayer).

Task: work ticket #118. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D105 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #118. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #118 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C17. The committed split file and the fit

Ticket [#119](https://github.com/rrweller/Astro-seeing/issues/119). **You merge its PR:** it commits the split file, which fixes for good which nights may be used for fitting and which are held back. Depends on C15. Can run alongside C16.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C17.

Skills: this message starts implement, and ticket #119 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #119 with its comments, and the decisions the ticket names (D58 and D68 above all). Also read the matching code from roadmap item C15 and src/astroseeing/physics/calibration.py, whose helpers are reused, not duplicated.

Task: work ticket #119. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D106 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #119, with the split file shown in its description beside D58 item 4's wording. Riley merges this PR, because it commits the split file: set C17 to needs-you for the merge.
```

### C18. Cross-validation, scoring, freeze file, held-out run guards, report tables

Ticket [#120](https://github.com/rrweller/Astro-seeing/issues/120). Doesn't need you. Depends on C17. Can run alongside C16 and K12.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C18.

Skills: this message starts implement, and ticket #120 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #120 with its comments, and the decisions the ticket names (D58 and D68 above all). Also read the calibration package from roadmap items C15 and C17, D19 and D59 item 5, and tests/git_repo.py (the throwaway git repository the guard tests use).

Task: work ticket #120. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D107 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #120. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #120 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C19. Point fetcher: 2 m temperature, total cloud and boundary-layer height, at the grid points around each site

Ticket [#129](https://github.com/rrweller/Astro-seeing/issues/129). Doesn't need you. Depends on C12 (its PR, which records D69). Can run alongside C20, C21, C22 and C24.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C19.

Skills: this message starts implement, and ticket #129 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #129 with its comments, and the decisions the ticket names (D59 and D69 above all). Also read D62, the point fetcher from roadmap item C5 (src/astroseeing/download/timeseries.py, configs/timeseries.yaml) and its tests with the fake backend.

Task: work ticket #129. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. The existing surface-pressure setting, command and stores stay exactly as they are. Log non-trivial choices as D113 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #129. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #129 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C20. Terrain tiles for a list of sites, and site heights

Ticket [#130](https://github.com/rrweller/Astro-seeing/issues/130). Doesn't need you. Depends on C12 (its PR, which records D69). Can run alongside C19, C21, C22 and C24.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C20.

Skills: this message starts implement, and ticket #130 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #130 with its comments, and the decisions the ticket names (D59 and D69 above all). Also read D75, docs/RESEARCH.md §7, the forecast's place-height lookup (src/astroseeing/forecast/places/) and its tests with the fake web server and synthetic tiles.

Task: work ticket #130. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Move the shared download and tile reader first, with the forecast's place-height tests green before and after, then build on them. Log non-trivial choices as D114 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #130. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #130 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C21. The exponential-random overlap rule

Ticket [#131](https://github.com/rrweller/Astro-seeing/issues/131). Doesn't need you. Depends on C12 (its PR, which records D69). Can run alongside C19, C20, C22 and C24.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C21.

Skills: this message starts implement, and ticket #131 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #131 with its comments, and the decisions the ticket names (D59 and D69 above all). Also read D6, docs/RESEARCH.md §5, src/astroseeing/physics/cloud.py and its known-answer and property tests.

Task: work ticket #131. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Check the formula against the IFS documentation D59 cites before coding, and say in the PR what it states about the decorrelation length. The default overlap rule does not change. Log non-trivial choices as D115 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #131. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #131 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C22. ESO fetcher: the averaged sky-temperature table

Ticket [#132](https://github.com/rrweller/Astro-seeing/issues/132). Doesn't need you. Depends on C12 (its PR, which records D69). Can run alongside C19, C20, C21 and C24.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C22.

Skills: this message starts implement, and ticket #132 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #132 with its comments, and the decisions the ticket names (D59 and D69 above all). Also read D28, D65, the ESO fetcher from roadmap item C8, configs/eso.yaml and tests/fixtures/eso/.

Task: work ticket #132. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. The ticket's live test is one or two small anonymous queries to ESO's archive with a generic client name. If the archive can't be reached from this session, build both paths (qualifier and split by ID) against the fake web server, say so in the PR, and leave the live answer to K10c. Log non-trivial choices as D116 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #132. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #132 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C23. Cloud at a site, on the site model series

Ticket [#134](https://github.com/rrweller/Astro-seeing/issues/134). Doesn't need you. Depends on C16 (the site model series, [#118](https://github.com/rrweller/Astro-seeing/issues/118)) and C21. Can run alongside C19, C20, C22 and C24.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C23.

Skills: this message starts implement, and ticket #134 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #134 with its comments, and the decisions the ticket names (D59 and D69 above all). Also read D58, D66, D68, docs/RESEARCH.md §5, the site model series from roadmap item C16 (src/astroseeing/calibration/), the site reader (src/astroseeing/repro/), the point fetcher's stores (D62) and src/astroseeing/physics/cloud.py.

Task: work ticket #134. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. J for the existing settings stays bit-identical: C16's tests pass unchanged. Log non-trivial choices as D117 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #134. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #134 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C24. Experiment tools: thinning, good-night counts, cloud scores

Ticket [#133](https://github.com/rrweller/Astro-seeing/issues/133). Doesn't need you. Depends on C12 (its PR, which records D69). Can run alongside C19, C20, C21 and C22.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C24.

Skills: this message starts implement, and ticket #133 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #133 with its comments, and the decisions the ticket names (D59 and D69 above all). Also read D58, D68, docs/RESEARCH.md §5, src/astroseeing/solar/ and, where they are on dev, the calibration's fit and scoring (roadmap items C17 and C18), which this ticket calls and does not rewrite.

Task: work ticket #133. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Seeing is never interpolated: the thinning functions take J and C only. Log non-trivial choices as D118 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #133. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #133 with a comment linking the PR, and do the handoff's after-merge steps.
```

### C25. The W71 ground-layer series for calibration stage 2

Ticket [#135](https://github.com/rrweller/Astro-seeing/issues/135). Doesn't need you. Depends on C23. Can run alongside K10a, K10b and K10c.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C25.

Skills: this message starts implement, and ticket #135 is its spec. Build test-first with mattpocock-skills:tdd at the seams the ticket names, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #135 with its comments, and the decisions the ticket names (D59 and D69 above all). Also read D7, D58, D68, docs/RESEARCH.md §4.7, src/astroseeing/physics/groundlayer.py, the site model series' `relocation` and `constant` series (src/astroseeing/calibration/) and ticket #123, which calls this.

Task: work ticket #135. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. The heat-flux sign is an input with no default, and the result records it. Log non-trivial choices as D119 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #135. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #135 with a comment linking the PR, and do the handoff's after-merge steps.
```

### F1-19. Paranal scoring: hourly ESO values, matched hours, statistics

Ticket [#68](https://github.com/rrweller/Astro-seeing/issues/68). The coordinator (C13) can run this ticket; paste this prompt yourself only when it can't, or you'd rather run it alone.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is F1-19.

Skills: this message starts implement, and ticket #68 is its spec. Build test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the F1 spec #47, and the decisions ticket #68 names. Also read the merged ESO fetcher from roadmap item C8.

Task: work ticket #68. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D89 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #68. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #68 with a comment linking the PR, and do the handoff's after-merge steps.
```

### F1-20. Paranal check end to end: ESO fetch, nights, panel, weekly report

Ticket [#69](https://github.com/rrweller/Astro-seeing/issues/69). Depends on F1-19. The coordinator (C13) can run this ticket; paste this prompt yourself only when it can't, or you'd rather run it alone.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is F1-20.

Skills: this message starts implement, and ticket #69 is its spec. Build test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before opening the PR, and fix what it finds. Use any other skill the ticket's "Suggested skills:" line names. Implement ends with a commit; this item still ends with the PR and status steps.

You are a cloud session on rrweller/Astro-seeing (no /data, CDS or CT access). Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, the F1 spec #47, and the decisions ticket #69 names. Also read the merged ESO fetcher from roadmap item C8.

Task: work ticket #69. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D90 (reserved for this item; add letters for more). Run the full test suite and ruff, then open a PR into dev that closes #69. You may merge it yourself (D93): once the `tests` check is green on its head commit and code review left nothing serious, squash-merge it into dev, close ticket #69 with a comment linking the PR, and do the handoff's after-merge steps.
```

### F1-21. CT: install the service and page, live trials, alerts once

Ticket [#70](https://github.com/rrweller/Astro-seeing/issues/70). Depends on F1-19, F1-20.

```text
Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is F1-21.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, /staging, the manifest and CDS access. Read AGENTS.md, CLAUDE.md, docs/ct_runbook.md, docs/agents/issue-tracker.md and the F1 spec #47. Run git fetch origin and check out dev at origin/dev. Check `pixi run astro status` and `systemctl status astro-boxes`: the historical downloads keep running, at most 5 worker processes in total, and nothing may bypass the one-CDS-job gate (D39).

Skills: mattpocock-skills:wizard for Riley's Nginx Proxy Manager step; mattpocock-skills:diagnosing-bugs if a live trial fails.

Task: work ticket #70. Claim it as docs/agents/issue-tracker.md describes. Follow its acceptance criteria. Data-safety rules apply in full:
- never overwrite or delete under /data without asking Riley;
- verify before deleting raw files;
- write the reports the ticket names, with the numbers and what is uncertain;
- log non-trivial decisions as D91 (reserved for this item).
Set this item to needs-you while Riley sets up the proxy host. Open a PR into dev when done.
```

### F1-22. CT: the 28-night run, size report and reports/f1.md

Ticket [#71](https://github.com/rrweller/Astro-seeing/issues/71). Depends on F1-21.

```text
Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is F1-22.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, /staging, the manifest and CDS access. Read AGENTS.md, CLAUDE.md, docs/ct_runbook.md, docs/agents/issue-tracker.md and the F1 spec #47. Run git fetch origin and check out dev at origin/dev. Check `pixi run astro status` and `systemctl status astro-boxes`: the historical downloads keep running, at most 5 worker processes in total, and nothing may bypass the one-CDS-job gate (D39).

Skills: mattpocock-skills:research for writing up the measured numbers; mattpocock-skills:diagnosing-bugs if a statistic looks wrong.

Task: work ticket #71. Claim it as docs/agents/issue-tracker.md describes. Follow its acceptance criteria. Data-safety rules apply in full:
- never overwrite or delete under /data without asking Riley;
- verify before deleting raw files;
- write the reports the ticket names, with the numbers and what is uncertain;
- log non-trivial decisions as D92 (reserved for this item).
This item stays in-progress for the whole run (about 4 weeks). Open a PR into dev when done.
```

### K9a. Haslebacher (a): their code vs ours at Paranal

Ticket [#109](https://github.com/rrweller/Astro-seeing/issues/109). Doesn't need you unless the ticket raises an [ASK]; you merge its PR. Depends on C10 (its PR, which records D61).

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K9a.

Skills: this message starts implement, and ticket #109 is its spec. Build test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. If a result misses its tolerance, use mattpocock-skills:diagnosing-bugs and follow the ticket's "If a result misses its tolerance" steps. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, papers/ and external/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the reproduction spec #107, and ticket #109 with its comments. Run git fetch origin and branch from origin/dev. This work only reads the stores: it submits nothing to the CDS and writes nothing under /data.

Task: work ticket #109. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D97 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #109 and states the outcome: passed; missed, explained; or missed, waiting on Riley.
```

### K9b. Priyatikanto at Timau: the 48-variant grid

Ticket [#110](https://github.com/rrweller/Astro-seeing/issues/110). Doesn't need you unless the ticket raises an [ASK]; you merge its PR. Depends on K9a.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K9b.

Skills: this message starts implement, and ticket #110 is its spec. Build test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. If a result misses its tolerance, use mattpocock-skills:diagnosing-bugs and follow the ticket's "If a result misses its tolerance" steps. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, papers/ and external/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the reproduction spec #107, and ticket #110 with its comments. Run git fetch origin and branch from origin/dev. This work only reads the stores: it submits nothing to the CDS and writes nothing under /data.

Task: work ticket #110. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D98 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #110 and states the outcome: passed; missed, explained; or missed, waiting on Riley.
```

### K9c. Bi at 7 sites: one variant judged across all sites

Ticket [#111](https://github.com/rrweller/Astro-seeing/issues/111). Doesn't need you unless the ticket raises an [ASK]; you merge its PR. Depends on K9b.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K9c.

Skills: this message starts implement, and ticket #111 is its spec. Build test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. If a result misses its tolerance, use mattpocock-skills:diagnosing-bugs and follow the ticket's "If a result misses its tolerance" steps. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, papers/ and external/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the reproduction spec #107, and ticket #111 with its comments. Run git fetch origin and branch from origin/dev. This work only reads the stores: it submits nothing to the CDS and writes nothing under /data.

Task: work ticket #111. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D99 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #111 and states the outcome: passed; missed, explained; or missed, waiting on Riley.
```

### K9d. Osborn & Sarazin at Paranal: the agreed emulation

Ticket [#112](https://github.com/rrweller/Astro-seeing/issues/112). Doesn't need you unless the ticket raises an [ASK]; you merge its PR. Depends on K9c.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K9d.

Skills: this message starts implement, and ticket #112 is its spec. Build test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. If a result misses its tolerance, use mattpocock-skills:diagnosing-bugs and follow the ticket's "If a result misses its tolerance" steps. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, papers/ and external/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the reproduction spec #107, and ticket #112 with its comments. Run git fetch origin and branch from origin/dev. This work only reads the stores: it submits nothing to the CDS and writes nothing under /data.

Task: work ticket #112. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D100 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #112 and states the outcome: passed; missed, explained; or missed, waiting on Riley.
```

### K9e. Haslebacher (b): Table 4 starting levels from surface pressure

Ticket [#113](https://github.com/rrweller/Astro-seeing/issues/113). Doesn't need you unless the ticket raises an [ASK]; you merge its PR. Depends on C10 (its PR) and K5 (the surface-pressure fetch).

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K9e.

Skills: this message starts implement, and ticket #113 is its spec. Build test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. If a result misses its tolerance, use mattpocock-skills:diagnosing-bugs and follow the ticket's "If a result misses its tolerance" steps. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, papers/ and external/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the reproduction spec #107, and ticket #113 with its comments. Run git fetch origin and branch from origin/dev. This work only reads the stores: it submits nothing to the CDS and writes nothing under /data.

Task: work ticket #113. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D101 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #113 and states the outcome: passed; missed, explained; or missed, waiting on Riley.
```

### K9f. Haslebacher (a) at Mauna Kea and San Pedro Mártir

Ticket [#114](https://github.com/rrweller/Astro-seeing/issues/114). Doesn't need you unless the ticket raises an [ASK]; you merge its PR. Depends on K9a and K2 (the TMT stores, verified).

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K9f.

Skills: this message starts implement, and ticket #114 is its spec. Build test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. If a result misses its tolerance, use mattpocock-skills:diagnosing-bugs and follow the ticket's "If a result misses its tolerance" steps. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, papers/ and external/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the reproduction spec #107, and ticket #114 with its comments. Run git fetch origin and branch from origin/dev. This work only reads the stores: it submits nothing to the CDS and writes nothing under /data.

Task: work ticket #114. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D102 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #114 and states the outcome: passed; missed, explained; or missed, waiting on Riley.
```

### K9g. Haslebacher (c): the written account

Ticket [#115](https://github.com/rrweller/Astro-seeing/issues/115). Doesn't need you unless the ticket raises an [ASK]; you merge its PR. Depends on K9a, K9e and K9f.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K9g.

Skills: this message starts implement, and ticket #115 is its spec. Use mattpocock-skills:research for the account: every claim checked against the paper in papers/ or their code in external/haslebacher, every link verified. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, papers/ and external/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the reproduction spec #107, and ticket #115 with its comments. Run git fetch origin and branch from origin/dev. This work only reads the stores: it submits nothing to the CDS and writes nothing under /data.

Task: work ticket #115. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Log non-trivial choices as D103 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #115 and states the outcome: passed; missed, explained; or missed, waiting on Riley.
```

### CT prompt template (K2, K4–K8, K11)

Replace `<ID>`, the skills line and the task line. Delete `<slash command>`: no item that still uses this template starts a skill. K9a–K9g have their own prompts above, and K10a–K10h theirs below.

Skills by item: K1 and K3 `mattpocock-skills:wizard` (a step-by-step script for you); K4, K7 and K11 `mattpocock-skills:research` (write up what was measured); the others none. Whether the Matt Pocock plugin is installed on the CT hasn't been checked: if a slash command answers "unknown command" there, it needs installing.

K6's task line: "Roadmap item K6: first the surface-request cost check in `docs/ct_runbook.md` §9 (`astro cost-check`, which submits nothing; D63). If it passes as defined in D63 item 7, set `request.default_months_per_request.sl` to 3 in `configs/era5.yaml` (Riley, 2026-11-27) and record the answer in a short report; otherwise stop and ask Riley. Then the raw GRIB archive move with C7's command (`docs/ct_runbook.md` §10), dry run first."

K8's task line: "Roadmap item K8, D65: ESO's DIMM and MASS rows for 2021–2025. Run `pixi run astro eso bulk --from 2021-01 --to 2025-12` (Paranal DIMM, Paranal MASS, La Silla DIMM: 180 monthly requests at least 5 s apart, about 30–40 min, roughly 150 MB of raw CSVs written once under /data/astro/validation/eso-asm/; under `tmux`, logging to logs/). A failure stops it; run the same command again, which skips the months already stored. Report per table the files, rows and values left out (from the manifest's `eso_fetches`), months with no rows, and columns that are always empty (La Silla's airmass was empty in January 2021)."

K11's task line: "Roadmap item K11, D59 item 2: the model-level (ERA5 complete) download for the Paranal 5×5 box, 2023, 23–11 UTC, levels 49–137 of t, q, u, v plus lnsp and z on level 1. Before planning anything, check that Riley has approved the size in an [ASK] (asked on ticket #16 once K4 reports, with the size recomputed from K4's measurements); if not, stop and set K11 to needs-you. Plan requests at the cost limit K4 measured, queue them behind K7 under the D39 gate, verify and ingest as validation-box stores."

```text
<slash command> Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is <ID>.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data, /staging, the manifest and CDS access. Read AGENTS.md, CLAUDE.md, docs/ct_runbook.md and docs/handoff_pivot.md §1. Run git fetch origin and check out dev at origin/dev. Check `pixi run astro status` and `systemctl status astro-boxes`: only one CDS job may be queued or running per account (D39), and nothing may bypass that gate.

Skills: <the skills listed above for this item, or "none">.

Task: <the item's line from the status board, or "work ticket #N">. Follow the ticket's acceptance test if there is one. Data-safety rules apply in full:
- never overwrite or delete under /data without asking Riley;
- verify before deleting raw files;
- write a short report in reports/ with the numbers and what is uncertain;
- log non-trivial decisions as the next free D-number.
Open a PR into dev when done.
```

### K10a. Fetch four surface variables at the Chile sites, 2021–2025

Ticket [#136](https://github.com/rrweller/Astro-seeing/issues/136). Depends on C19. Doesn't need you unless the live product's names or units differ in a way a setting can't fix; you merge its PR. Can run alongside K10b and K10c.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K10a.

Skills: this message starts implement, and ticket #136 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #136 with its comments, and the decisions the ticket names (D59 and D69 above all). Run git fetch origin and branch from origin/dev. This work uses only the CDS time-series product's own slot, one job at a time: check `pixi run astro status` first and leave the main slot and its gate (D39) alone. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #136. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Send the first request alone and check what it returns before queuing the rest. A changed name or units string is a settings commit; anything else that differs is a question for Riley. Log non-trivial choices as D120 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #136. Riley merges it.
```

### K10b. GLO-30 tiles and site heights for the experiment sites

Ticket [#137](https://github.com/rrweller/Astro-seeing/issues/137). Depends on C20. Needs you only if a tile is missing or a height is more than 50 m from the published one; you merge its PR. Can run alongside K10a and K10c.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K10b.

Skills: this message starts implement, and ticket #137 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #137 with its comments, and the decisions the ticket names (D59 and D69 above all). Run git fetch origin and branch from origin/dev. This work talks only to the public AWS bucket, anonymously: it submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #137. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. A missing tile or a flagged height stops that site only: report it and put the options to Riley in plain language (CLAUDE.md, "Asking Riley questions"). Log non-trivial choices as D121 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #137. Riley merges it.
```

### K10c. ESO sky-temperature rows and the cloud flag

Ticket [#138](https://github.com/rrweller/Astro-seeing/issues/138). Depends on C22. **Needs you if its check fails:** the flag must put 50–70% of nights as cloud-free before anything is scored against it. You merge its PR. Can run alongside K10a, K10b, K10d and K10e.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K10c.

Skills: this message starts implement, and ticket #138 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Use mattpocock-skills:research for the flag's sources and the note in docs/research/. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #138 with its comments, and the decisions the ticket names (D59 and D69 above all). Run git fetch origin and branch from origin/dev. This work talks only to ESO's archive, anonymously and with a generic client name: it submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #138. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Set the flag's thresholds on odd-numbered days from the data's own structure, and run the 50–70% check on even-numbered days; look at no model cloud value in this ticket. If the check fails, stop, set K10c to needs-you and ask Riley in plain language (CLAUDE.md, "Asking Riley questions"); the once-a-second table needs his OK before any fetch. Log non-trivial choices as D122 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #138. Riley merges it.
```

### K10d. Experiment: which overlap rule matches ERA5's total cloud

Ticket [#139](https://github.com/rrweller/Astro-seeing/issues/139). Depends on C21, C23, C24 and K2 (the TMT stores, verified). **It ends with a question for you:** which overlap rule the product uses. You merge its PR. Can run alongside K10c and K10e.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K10d.

Skills: this message starts implement, and ticket #139 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #139 with its comments, and the decisions the ticket names (D59 and D69 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #139. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. The rule's result is a recommendation: the default overlap rule in the code stays as it is. Put the recommendation to Riley in plain language in the PR (CLAUDE.md, "Asking Riley questions") and set K10d to needs-you for his answer and the merge. Log non-trivial choices as D123 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #139. Riley merges it.
```

### K10e. Experiment: hourly versus 3-hourly profiles

Ticket [#140](https://github.com/rrweller/Astro-seeing/issues/140). Depends on C23, C24, K10b and K2 (the TMT stores, verified). Doesn't need you; you merge its PR. Its result is a recommendation for gate 2. Can run alongside K10c and K10d.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K10e.

Skills: this message starts implement, and ticket #140 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #140 with its comments, and the decisions the ticket names (D59 and D69 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #140. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Interpolate J and C only, never seeing. Sites without cloud fraction carry the label "dark and good seeing" wherever their counts appear. Log non-trivial choices as D124 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #140. Riley merges it.
```

### K10f. Experiment: terrain-aware versus cell-average seeing

Ticket [#141](https://github.com/rrweller/Astro-seeing/issues/141). Depends on K10b, C23, C24 and K13 (stage 1's matched tables and fit). Needs you only if the blended method doesn't reduce the site-to-site spread; you merge its PR. The freeze (K15) waits for it. Can run alongside K10g and K14.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K10f.

Skills: this message starts implement, and ticket #141 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #141 with its comments, and the decisions the ticket names (D59 and D69 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #141. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Held-out Nights stay untouched: every call goes through the committed split file, and no measurement from San Pedro Mártir or Mauna Kea 13N is read. If the switch rule says the blended estimator does not help, change nothing, set K10f to needs-you and ask Riley in plain language (CLAUDE.md, "Asking Riley questions"). Log non-trivial choices as D125 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #141. Riley merges it.
```

### K10g. Experiment: cloud above Paranal's height versus total cloud

Ticket [#142](https://github.com/rrweller/Astro-seeing/issues/142). Depends on K10a, K10b, K10c, K10d, C23 and C24. Needs you only if cloud above the site's height doesn't beat total cloud; you merge its PR. Can run alongside K10f.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K10g.

Skills: this message starts implement, and ticket #142 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #142 with its comments, and the decisions the ticket names (D59 and D69 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #142. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. If cloud above the site's height does not beat total cloud by the ticket's rule, change nothing, set K10g to needs-you and ask Riley in plain language (CLAUDE.md, "Asking Riley questions"). Log non-trivial choices as D126 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #142. Riley merges it.
```

### K10h. Experiment: pressure levels versus model levels at Paranal 2023

Ticket [#143](https://github.com/rrweller/Astro-seeing/issues/143). Depends on K11 (the model-level download, which needs your approval of its size), K13, C23 and C24. Needs you only if model levels win by the rule; you merge its PR. It doesn't hold up the freeze.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K10h.

Skills: this message starts implement, and ticket #143 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the experiment spec #128, ticket #143 with its comments, and the decisions the ticket names (D59 and D69 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS: the download is K11's, so read K11's report for what the model-level stores hold. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #143. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Every call goes through the committed split file; Paranal 2023 is a fit-set year. If the switch rule is met, cost a model-level option for each track and put it to Riley in plain language (CLAUDE.md, "Asking Riley questions"), with K10h set to needs-you. Log non-trivial choices as D127 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #143. Riley merges it.
```

### K12. TMT DIMM/MASS fetcher and first-data checks

Ticket [#121](https://github.com/rrweller/Astro-seeing/issues/121). Depends on the TMT login (K3, [#14](https://github.com/rrweller/Astro-seeing/issues/14)). Needs you only if a check fails: more than 20% of a site's hours dropped by the 10-sample rule, or usage terms that differ from the ones you approved. You merge its PR.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K12.

Skills: this message starts implement, and ticket #121 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/, and the TMT login in the env file ticket #14 names. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #121 with its comments, and the decisions the ticket names (D58 and D68 above all). Run git fetch origin and branch from origin/dev. This work talks only to TMT's server: it submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #121. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. The login is never printed, logged, committed or pasted anywhere. San Pedro Mártir and Mauna Kea 13N are held-out: look at their rows only as counts and timestamps. If the 10-sample rule would drop more than 20% of a site's hours with data, or the terms shown after login differ from D36's, stop, set K12 to needs-you and ask Riley in plain language. Log non-trivial choices as D108 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #121. Riley merges it.
```

### K13. Calibration stage 1: K on MASS seeing at the fit sites

Ticket [#122](https://github.com/rrweller/Astro-seeing/issues/122). Depends on C16, C18 (and through it C15 and C17), K12, K8 (the ESO rows) and K2 (the TMT stores, verified). Doesn't need you unless the ticket raises a question; you merge its PR. If you decide to calibrate without the TMT rows, say so on the ticket: that is the fallback D58 allows, and it removes K12 from the list.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K13.

Skills: this message starts implement, and ticket #122 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #122 with its comments, and the decisions the ticket names (D58 and D68 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #122. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Held-out Nights stay untouched: every call goes through the committed split file, and held-out measurements are looked at only as counts and timestamps. Anything that would change a method or constant (a filter, another estimator, a different split height) is a question for Riley, not a choice made here. Log non-trivial choices as D109 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #122. Riley merges it.
```

### K14. Calibration stage 2 = the ground-layer experiment

Ticket [#123](https://github.com/rrweller/Astro-seeing/issues/123). Depends on K13, on K10a ([#136](https://github.com/rrweller/Astro-seeing/issues/136): the fetch of surface pressure, 2 m temperature, total cloud and boundary-layer height at the Chile sites for 2021–2025) and on C25 ([#135](https://github.com/rrweller/Astro-seeing/issues/135): the W71 series). This is one ticket for two things: calibration's stage 2 and the experiment spec's ground-layer experiment. **It ends with a question for you** on [#124](https://github.com/rrweller/Astro-seeing/issues/124): which ground-layer option the calibration freezes. You merge its PR.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K14.

Skills: this message starts implement, and ticket #123 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #123 with its comments, and the decisions the ticket names (D58 and D68 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #123. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Held-out Nights stay untouched: every call goes through the committed split file, and held-out measurements are looked at only as counts and timestamps. The rule's result is a recommendation: post it with its evidence on ticket #124 in plain language (CLAUDE.md, "Asking Riley questions"), then set K14 to needs-you until Riley has answered there. Log non-trivial choices as D110 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #123. Riley merges it.
```

### K15. The freeze

Ticket [#125](https://github.com/rrweller/Astro-seeing/issues/125). Depends on K14, your answer on [#124](https://github.com/rrweller/Astro-seeing/issues/124), every reproduction having landed (K9a–K9g; tickets #109–#115), and the terrain experiment (K10f, [#141](https://github.com/rrweller/Astro-seeing/issues/141)). **You merge its PR, and that merge is the freeze:** after it, the calibration numbers can't change without a new decision.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K15.

Skills: this message starts implement, and ticket #125 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #125 with its comments, and the decisions the ticket names (D58 and D68 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #125. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Held-out Nights stay untouched: every call goes through the committed split file, and held-out measurements are looked at only as counts and timestamps. The rehearsal runs on fit Nights only. If the refit differs from stage 1 or stage 2 in a way that would change the recommended ground-layer option, a reproduction has neither passed nor had its miss accepted, or the terrain experiment hasn't reported, stop, set K15 to needs-you and ask Riley in plain language. Record the frozen numbers and Riley's ground-layer choice in the decision entry. Log non-trivial choices as D111 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #125. Riley merges it, and that merge is the freeze: set K15 to needs-you for the merge, and leave the held-out run to K16.
```

### K16. The single held-out run and reports/calibration.md

Ticket [#126](https://github.com/rrweller/Astro-seeing/issues/126). Depends on K15 (your merge of its PR). It scores the held-out sites and years once and writes the calibration report for gate 1. **Needs you if a check fails:** the options then come to you, and nothing is refitted. You merge its PR.

```text
/mattpocock-skills:implement Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is K16.

Skills: this message starts implement, and ticket #126 is its spec. Build any new code test-first with mattpocock-skills:tdd, then run mattpocock-skills:code-review on your branch against origin/dev before the PR and fix what it finds. If the run crashes, use mattpocock-skills:diagnosing-bugs. Implement ends with a commit; this item still ends with the PR and status steps.

You are a Claude Code session on CT 350 (/home/astro-seeing), with /data and papers/. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/ct_runbook.md, docs/agents/issue-tracker.md, the calibration spec #108, ticket #126 with its comments, and the decisions the ticket names (D58 and D68 above all). Run git fetch origin and branch from origin/dev. This work submits nothing to the CDS. Under /data it writes new files only, once each, and never overwrites or deletes.

Task: work ticket #126. Claim it as docs/agents/issue-tracker.md describes. Its acceptance criteria are the bar: every box ticked, or the gap stated in the PR. Start only when ticket #125 is closed and its PR is merged into dev; check out that dev, clean. The held-out run happens once: the code's guards decide whether it may start, and you work with them, never around them. A crash before any held-out statistic is written is not the run; fix it, start again, and say so in the report. After a held-out statistic has been seen, change nothing. If a gated check fails, refit nothing: report it, set K16 to needs-you and put the options to Riley in plain language. Log non-trivial choices as D112 (reserved for this item; add letters for more). Run the full test suite, including the data tests, and ruff, then open a PR into dev that closes #126. Riley merges it.
```
