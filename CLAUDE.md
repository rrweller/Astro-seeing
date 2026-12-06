@AGENTS.md

## Agent skills

### Issue tracker

GitHub Issues on `rrweller/Astro-seeing`, used from both the cloud planning session and the CT. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context. The glossary is `CONTEXT.md` at the root, created when first needed. Decisions go in `docs/decisions.md` (D-numbers) only, never in `docs/adr/`. See `docs/agents/domain.md`.

### Roadmap and session handoff

`docs/roadmap.md` on `dev` is Riley's single source for what runs next, where, and with which prompt. Every session that works on a roadmap item, ticket or PR reads `docs/agents/session-handoff.md` first and follows it: claim the item at the start, keep its status current, and delete it from the roadmap when its PR merges (D67, D70).

### Merging

Agents squash-merge their own PRs into `dev`, never `main`, without waiting for Riley: Riley's standing instruction is "stop waiting for me to merge things. merge them yourself" (2026-12-06, D131). Merge once the `tests` check is green, code review left nothing serious, and the item needs nothing from Riley (an [ASK], a choice left to him, an `AGENTS.md` change, or a merge his prompt names as an approval). D93 and D131 apply; the conditions are in `docs/agents/session-handoff.md`, "Merging into `dev`".

### Asking Riley questions

Write every question, choice and recommendation to Riley in plain language (D60):

- Say what a thing is ("the summary rules", "the Paranal seeing check") instead of its decision or ticket number; add the number in brackets only as a pointer.
- Use everyday words for project terms, and explain any scientific or meteorological term in a sentence when the question needs it (for example, "seeing: how much the air blurs a star").
- Each question stands on its own: what is already decided, the options with their consequences, and your recommendation.
