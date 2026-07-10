---
name: blob-docs-and-writing
description: >
  Load when creating or editing any doc in the Blob repo: which doc owns which
  fact, the save-file (current-handoff.md) update duty, service-doc
  template, checklist/roadmap sync, house style, and the KNOWN-STALE doc list
  (minimal-db.md, discussion-behavior.md). Triggers: "update the docs",
  "where do I document X", "save file", "handoff", "service doc",
  "checklist.md", "which doc is authoritative", "doc contradicts code".
---

# Blob Docs and Writing

The docs ARE the project's memory across agent sessions — the save file exists
because work hops between Codex, Claude, and future agents when tokens run
out. Verified 2026-07-03.

## When NOT to use this skill

- Whether the change itself is allowed → `blob-change-control`
- Personality doc content rules → `blob-personality-voice`
- Service-doc content for a NEW connector → `blob-connector-authoring` (it
  owns the workflow; this skill owns the template/authority map)

## Authority map (one home per fact)

Precedence: `AGENTS.md` (canonical engineering contract) → domain
source-of-truth docs → `docs/saves/current-handoff.md` (running state;
often AHEAD of the durable docs).

| Fact domain | Authoritative doc |
|---|---|
| Engineering contract, rules, commands | `AGENTS.md` (`CLAUDE.md` just points here) |
| Autonomy/safety, never-touch list | `docs/product/autopilot.md` |
| Connector safety, autonomy levels, draft-vs-act | `docs/product/connector-ground-rules.md` |
| Architecture rules | `docs/architecture/server-first.md` |
| Current sprint | `docs/product/mvp-demo.md` + `docs/checklist.md` top section |
| Phase narrative / end goal | `docs/product/roadmap.md` (checklist = tactical mirror; keep aligned) |
| Personality | `docs/personality/blob.md` |
| Visual/face/Rive | `docs/product/blob-face-language.md` |
| Interaction model (wake/sleep/knockout) | `docs/product/interaction-model.md` |
| Per-service facts | `docs/services/<name>.md` |
| Recent work state, decisions | `docs/saves/current-handoff.md` |
| Doc directory map + cleanup tracker | `docs/README.md` |

Milestone↔Phase numbering DIFFERS: checklist M8=roadmap Phase 6, M9=7,
M10=8, M11=9, M12=10. No doc states this mapping — cite both numbers when
writing about either.

## The save-file duty (the most important habit)

After meaningful work, append a `Recent Message Log` row to
`docs/saves/current-handoff.md` (date | what was asked/done | result with
test counts and commit hashes), and update `Current Save` if focus changed
(file's own "Update Rules"). Keep rows compact — the file is read under tight
token budgets. Skipping this is how work gets lost: commit `4682abf` has no
row and had to be rediscovered from git.

Also update `docs/checklist.md` boxes in the same change (`AGENTS.md` Coding
Rules), and the roadmap "Current Focus" if the sprint shifts.

## Service-doc template (`docs/rules/SERVICE_DOCS.md`)

Required sections, in order: **Last checked** date · Official docs links ·
Env var NAMES (never values) · Source-of-truth boundaries · Security rules ·
Failure modes · Validation steps · Current implementation status. All 7
existing service docs conform. Approval requirements must be named for any
write/send/delete/publish action.

## House style (observed across docs/)

- Kebab-case filenames (known cleanup: `CODEX_COMMANDS.md` and
  `SERVICE_DOCS.md` are SHOUTING_CASE legacy — rename only with a full
  reference sweep, per `docs/README.md` Known Cleanup).
- Plain declarative Markdown; short sections; hard rules stated as rules, not
  suggestions; date-stamp volatile facts ("Last checked: YYYY-MM-DD"; "Stated
  by the owner on ...").
- Keep docs in sync with behavior IN THE SAME CHANGE.
- Don't duplicate long-lived guidance into `CLAUDE.md` — it defers to AGENTS.md.

## KNOWN-STALE docs (as of 2026-07-03 — fix or don't trust)

| Doc | Problem | Severity |
|---|---|---|
| `docs/architecture/minimal-db.md` | Covers migrations only through 0006; falsely claims NO write RLS policies exist (0007/0008 add many); omits projects tables + credential columns | HIGH — will mislead schema work. Trust `supabase/migrations/` files instead |
| `docs/product/discussion-behavior.md` (~line 52) | Still says Blob "can't wire Codex by itself" — the Codex do-loop landed 2026-06-29. Flagged in the save file, still unfixed | MEDIUM |
| Pricing currency | `INIT.md`/`onboarding-billing.md` say USD 20/mo; `apps/web/README.md` says EUR 20/mo — unreconciled | LOW (owner decision, `open`) |
| `INIT.md` "First MVP Scope" | Describes the OLD mock-response MVP; the live sprint authority is `mvp-demo.md`. INIT.md is vision history, not current plan | MEDIUM if mistaken for current |
| Public domain naming | api.ponchii.com vs blob.lifbom.com vs `<blob-site>` placeholder — no canonical statement | LOW, `open` |
| `docs/dev/mobile-rive-dev-build.md` | Oldest freshness stamp (2026-06-16); content still appears valid | LOW |

Fixing any of these = normal doc change on `dev` or a topic branch + save-file row. Do NOT copy
their wrong claims into new docs or skills.

## Provenance and maintenance

- Cleanup tracker: `grep -n -A5 "Known Cleanup" docs/README.md`
- Stale claim #1 still stale? `grep -n "select-only\|0007" docs/architecture/minimal-db.md`
- Stale claim #2: `grep -n "wire Codex" docs/product/discussion-behavior.md`
- Save-file rules: `grep -n -A6 "Update Rules" docs/saves/current-handoff.md`
- Service-doc shape: `cat docs/rules/SERVICE_DOCS.md`
