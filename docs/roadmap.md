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

- `C10` · **needs-you** · cloud · Reproduction spec and CT tickets (needs your approval) · needs you: send `/mattpocock-skills:to-tickets #107` in the C10 chat · spec [#107](https://github.com/rrweller/Astro-seeing/issues/107)

- `C11` · **in-progress** · cloud · Calibration spec and CT tickets (needs your approval) · ticket: none yet

- `C12` · **in-progress** · cloud · Experiment spec and CT tickets (needs your approval) · ticket: none yet

- `C13` · **ready** · cloud · F1 coordinator, reusable: one run takes up to 5 ready F1 cloud tickets (you answer questions) · waits for: F1-19 needs C8 (ESO fetcher) merged; F1-20 needs F1-19 · ticket: none

- `C14` · **ready** · cloud · Fix the map page's flaky cell-click browser tests · ticket: none yet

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

- `K10` · **blocked** · CT · Experiment notebooks, one per experiment (C12 lists them) · ticket: none yet

- `K11` · **blocked** · CT · Model-level download, Paranal 2023 (~1.70 M fields, after K4 and your [ASK]) · ticket: none yet

## Dependency diagram

Colors show each item's state (legend at the bottom). The arrows show what has to finish first.

```mermaid
flowchart LR
  subgraph cloud["Cloud"]
    C10["C10 · Reproduction spec"]
    C11["C11 · Calibration spec"]
    C12["C12 · Experiment spec"]
    C13["C13 · F1 coordinator (reusable)"]
    C14["C14 · Map-page test fix"]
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
    K10["K10 · Experiment notebooks"]
    K11["K11 · Model-level download"]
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
  C12 --> K10
  C11 --> K10
  K4 --> K11
  K7 --> K11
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
  class C11 inprogress
  %% ---
  class C12 inprogress
  %% ---
  class C13 ready
  %% ---
  class C14 ready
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
  class K10 blocked
  %% ---
  class K11 blocked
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
| 3 | C11 | yes: approve | issues, this file |
| 3 | C12 | yes: approve | issues, this file |
| 4+ | C13 | yes: answer the helpers' questions | runs the ready F1 cloud tickets, up to 5 per run (see their rows) |
| 1 | C14 | no | `tests/test_forecast_map_page.py`; `web/forecast/` only if the page itself is at fault |
| 5 | F1-19 | no | `forecast/` paranal scoring |
| 8 | F1-20 | no | `forecast/` paranal, column (relocation), tick, `web/forecast/` Paranal panel, `cli.py` |

### CT order

Copernicus allows **one job at a time per account** (D39). So the items that use it run strictly one after another:

1. K2 (the TMT queue, running now);
2. K4;
3. K7;
4. K11 (only after your [ASK] on K4's numbers, D59).

F1-21 and F1-22 (the forecast's live trials and its 28-night run) don't use it either. Items that don't use that slot can run alongside them: K5 uses its own time-series slot, and K6's cost estimates submit nothing. K10's small fetches (the time-series product, GLO-30 tiles from AWS, ESO rows) don't use it either.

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
| K10 | C12, C11 (stage 1, for the ground-layer part) | no (time-series slot, AWS, ESO only) |
| K11 | K4, K7, and your [ASK] on the size | **yes** |
| F1-21 | F1-19, F1-20 | no |
| F1-22 | F1-21 | no |

## Reserved D-numbers

Parallel sessions would otherwise take the same number.

| D-number | Item |
|---|---|
| D61 | C10 |
| D68 | C11 |
| D69 | C12 |
| D94 | C13 |
| D96 | C14 |
| D97–D103 | K9a to K9g, in order |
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

### C11. Calibration spec and CT tickets

Needs your approval. Like C10: the prompt starts with `/mattpocock-skills:to-spec`, and once you've approved the spec, the session asks you to send `/mattpocock-skills:to-tickets #<spec issue>` as your next message.

```text
/mattpocock-skills:to-spec Read docs/agents/session-handoff.md on origin/dev first and follow it for this whole session. Your roadmap item is C11.

Skills: this message starts to-spec. Write the calibration spec in its template and check its seams with Riley. A session can't start to-tickets itself, so once Riley approves the spec, ask Riley to send "/mattpocock-skills:to-tickets #<spec issue number>" as the next message. Use mattpocock-skills:codebase-design for the fit module's interface, mattpocock-skills:domain-modeling for terms (CONTEXT.md: Fit set, Held-out set, Freeze, Matched hour, MASS seeing, Ground-layer term) and the decision entry, and mattpocock-skills:writing-for-agents for the per-ticket prompts.

You are a cloud session on rrweller/Astro-seeing. Work from origin/dev. Read AGENTS.md, CLAUDE.md, CONTEXT.md, docs/agents/issue-tracker.md, docs/roadmap.md and docs/RESEARCH.md in full; decisions D19, D54, D57, D58 and D59; src/astroseeing/physics/calibration.py; and the merged code from C8 (ESO fetcher) and C9 (site reader).

Task: write the calibration spec (D58) as an issue under map #6, then its tickets (follow docs/agents/issue-tracker.md). At least:
- a runs-on:cloud ticket for the matching code (D58 item 6: hour medians, matched hours, nightly medians, counts and reasons), against synthetic data;
- a runs-on:cloud ticket for the committed split file and the fit (items 4–5: equal-site-weight zero-bias root find, G >= 0 logged, 7-night block bootstrap, the refusal of held-out nights with its unit test);
- a runs-on:ct ticket for the TMT fetcher and first-data checks (cadence, time standard, normalisation, instrument heights; the 20% rule), blocked by #14;
- runs-on:ct tickets for the stage-1 fit, the stage-2 fits per ground-layer option with cross-validation (shared with #17's ground-layer experiment; reuse its ticket if one exists), and the single held-out run after the freeze, which is blocked by the four reproduction tickets and by Riley's ground-layer [ASK];
- reports/calibration.md's contents (item 8's gated checks and reported statistics).

Show Riley the outline and ticket list for approval (C11 to needs-you while you wait). Record any decisions as D68. In a PR into dev, add one roadmap item per CT ticket (next free K numbers), each with a board line, diagram node, edges, a class line followed by a %% --- spacer, and a short prompt starting with "/mattpocock-skills:implement" followed on the same line by this prompt's standard first sentence (with the new ID), then a "Skills:" line.

The Blocked by line in each ticket body is the source of truth (docs/agents/issue-tracker.md). Don't close or change map #6 except to add the spec and tickets as sub-issues.
```

### C12. Experiment spec and CT tickets

Needs your approval. Like C10 and C11: the prompt starts with `/mattpocock-skills:to-spec`, and once you've approved the spec, the session asks you to send `/mattpocock-skills:to-tickets #<spec issue>` as your next message.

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

### CT prompt template (K2, K4–K8, K10, K11)

Replace `<ID>`, the skills line and the task line. Replace `<slash command>` with `/mattpocock-skills:implement` for K10's tickets, and delete it for the other items. K9a–K9g have their own prompts above.

Skills by item: K1 and K3 `mattpocock-skills:wizard` (a step-by-step script for you); K4, K7 and K11 `mattpocock-skills:research` (write up what was measured); K10 `mattpocock-skills:research` for the LHATPRO clear flag; the others none. Whether the Matt Pocock plugin is installed on the CT hasn't been checked: if a slash command answers "unknown command" there, it needs installing.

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
