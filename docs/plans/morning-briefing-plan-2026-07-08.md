# Morning Briefing / Scrollable Content Feed — Plan (2026-07-08)

Status: ACTIVE — approved 2026-07-09. Phase 1 (Keystone) landed the same day.
Owner: L-Lifbom. Author: Claude (Opus 4.8).

## Decisions locked (2026-07-08 owner Q&A)

1. **Sources are user/goal-driven, not a fixed mix.** The briefing is composed
   from whatever a given user has set up for a specific need or goal. There is
   no hardcoded starter list — the builder assembles from the user's configured
   sources (global) or a project's connected services/goal (scoped). This
   pushes the design toward generic machinery + intent-driven composition.
2. **Scheduler: user/project-set trigger, never a hardcoded time** (revised
   2026-07-09 — the original "09:00 trigger" read was wrong). Blob's whole
   point is any user does whatever they want, whenever they want, so nothing
   fires on a fixed global clock. A briefing (or any scheduled task) only
   fires on a time/cadence a specific user or project actually set, by
   talking ("every morning around 8", "weekdays only"). Blob may gently
   *offer* to schedule it in conversation ("want this waiting for you every
   morning?") but never assumes a default. The on-demand path ("give me my
   briefing" any time) must work with zero schedule configured — scheduling
   is an optional convenience layered on top, not a precondition. Build just
   enough seam to hold one time/cadence per user or project target; do not
   build a general routine system yet.
3. **First client: mobile** — the shared block contract renders on the phone
   first (the "scroll each morning" vision is most natural there).
4. **News card = in-app expanded summary** — tapping a card shows Blob's own
   longer summary in-card; stays in Blob (on-thesis). A source link may come
   later but is not the primary path.

## One-line goal

Blob assembles a scrollable briefing — a stack of typed content cards (major
news you can expand, a Codex usage bar, weather, calendar, GitHub activity) —
curated by the brain, available on demand or on a schedule the user sets (no
hardcoded time), both **globally** and **scoped to a project** (e.g. an
"investing" project's market news).

## Demo acceptance scenarios (owner, 2026-07-08)

The feature must serve two show-off flows. These are the acceptance tests.

**Flow 1 — Morning briefing (global).** Open the app → Blob presents today's
scroll: weather, news, calendar for today. This is the core of this plan.

**Flow 2 — Dev project working session.** Enter the "dev" project → "how's it
going / what's next" (project state + plan) → add tasks to the **queue** →
**schedule** some tasks for later → if the owner's tokens run out, Blob **pings
when tokens are back** → headline outcome: Blob **creates a GitHub branch with
the tasks the owner scheduled for it**.

Flow 2 reaches well beyond the briefing UI. See "Flow 2 dependency map" below —
much of it is existing/partial sprint + Milestone 10 work, not this plan's
content vocabulary. This plan owns the *rendering + briefing*; Flow 2's
queue/scheduler/token-ping/banking pieces are tracked against the checklist.

## Flow 2 dependency map (what exists vs. net-new, 2026-07-08)

- Enter project + "how's it going / next steps" — **EXISTS** (checklist 6:
  list/enter/plan/current state, Overview note in context).
- "How's it going" as a *briefing-style card view* — **NET-NEW** (reuses this
  plan's block vocabulary; a project status card instead of a text dump).
- Add tasks to a real **queue** (plural) — **PARTIAL/GAP**: today there is one
  active *task capsule*, not a multi-item queue. Milestone 10 "durable queued
  task records" is unchecked.
- **Schedule** tasks for later — **GAP**: no scheduler worker yet (Milestone 7
  "scheduler worker for narrow local routines" unchecked). Same minimal-trigger
  need as the briefing's user-set schedule — build once, use for both.
- Tokens run out → **ping when tokens are back** — **GAP**: token-aware /
  reset-aware dispatch (Milestone 10, `docs/product/token-aware-delegation.md`)
  is unchecked, and a real push to the phone is needed for the ping.
- Banked scheduled tasks → **GitHub branch** — **PARTIAL**: GitHub connector
  (`read_repo` + approval-gated `open_pr`, branch from Codex diff) and the
  autopilot loop (`run_autopilot_cycles`) EXIST; the missing glue is
  *scheduling multiple banked tasks* and *firing them on token reset*.

## Product framing (the thesis guardrail)

This is **not** a persistent "News" tab or a browsing surface. Blob's thesis is
"infinite pile, tiny interface": the pile must not become navigation/dashboards.
So the feature is framed as **a briefing Blob brings you**, not a feed you go
browse:

- Blob reads the sources, ranks/dedups/summarizes, and hands you the scroll.
- The scroll is a temporary Blob-summoned component, dismissed after — not a
  permanent interactable (see AGENTS.md "permanent interactables should stay
  minimal").
- `speech` stays a one-line personality wrapper ("got up early, went through
  your sources, here's what's worth it"). All data lives in structured content,
  never in speech.

This is directly sanctioned by `docs/product/projects-and-tasks.md`, which
already lists "daily news brief", "daily news", and "morning agenda" as
standalone **Global Routines**, and lets **Projects** carry `scheduled tasks` +
`connected services` — so global + project-scoped is the existing model, not a
new concept.

## Current-state findings (grounded in the repo, 2026-07-08)

1. **`content` is a plain string.** `AssistantResponse.content: str | None`
   (`server/assistant_api/session.py:50`). Every `content=` in
   `runtime.py` is formatted text via `format_*` helpers. The contract's
   "structured data" is aspirational — today it's a string the terminal
   word-wraps (`terminal.py:255 format_content`).
2. **One card primitive exists.** `server/ui/primitives.py` has a single flat
   `UIBlock` (type/title/body/icon/buttons) built for the "Connect X" prompt.
   No expandable card, no meter/usage bar, no container, no feed.
3. **Connectors go through `ConnectorExecutor`** (AGENTS.md coding rules); a
   weather path already exists (`_format_weather`, `runtime.py:2773`) and
   `web_search` is a real connector — good precedent for news sources.
4. **No routine scheduler is wired yet.** Scheduled tasks / global routines are
   described in product docs but there is no running trigger of any kind; this
   plan must either add a minimal per-user/project scheduler or define the
   trigger seam.

## Architecture: three layers

### Layer 1 — Structured content vocabulary (the keystone, reusable)

Add a structured blocks channel to the response contract. This is the piece
everything else reuses; the briefing is just its first consumer.

- Extend `server/ui/primitives.py` with a small, closed set of block types:
  - `FeedBlock` / `SectionBlock` — container that stacks children into the scroll.
  - `NewsCard` — title, source, summary, `expanded_body` (the "read about it"
    detail), optional url/thumbnail, published-at.
  - `MeterBlock` — label + value + max (+ unit) for the Codex usage bar,
    storage, budget-left.
  - `StatBlock` — compact tile: label + value + optional trend ("3 PRs waiting").
  - Reuse existing `PillButton` for card actions.
  - Each block gets a stable `type` string and an `as_dict()` for the contract.
- Add a structured channel to `AssistantResponse`. **Do not repurpose the
  string `content`** (terminal + existing clients depend on it). Add e.g.
  `blocks: tuple[dict, ...] | None = None` (or `components`) alongside `content`,
  serialized in the HTTP/WebSocket response and the response contract doc.
- Backward-compat: string `content` keeps working; clients that don't render
  blocks degrade gracefully (ignore blocks / show speech + content string).

### Layer 2 — Sources (user/goal-driven, connectors, model-curated)

There is **no fixed source mix** (locked decision 1). The briefing is composed
from whatever the user set up for their goal. The builder is generic:

- A **briefing spec** describes what this user's (or project's) briefing should
  contain — set by talking to Blob ("put market news and my watchlist in my
  investing briefing"), not a settings form. Blob interprets intent → spec.
- The builder walks the spec, pulls from each referenced connected source via
  `ConnectorExecutor` (respecting approval gates), and produces raw items.
- **The brain curates**: the reasoning model ranks + dedups + summarizes the
  raw items into the day's important set and writes each `NewsCard` expanded
  summary. Data stays out of `speech`.
- Any real source (news/RSS, market data, etc.) needs a connector + a service
  doc per `docs/rules/SERVICE_DOCS.md` before it is enabled. Existing paths to
  lean on as proof-of-pattern: `web_search`, weather (`_format_weather`),
  and `codex_cloud` (for a read-only usage/quota meter).

### Layer 3 — The user-set trigger + scope

- Trigger: no hardcoded global time. Each user (or project) sets its own
  briefing schedule by talking to Blob — "bring me this every morning around
  8", "weekdays only" — stored as that target's own time/cadence, or left
  unset entirely (the briefing still works on demand: "give me my briefing"
  any time, built fresh). Blob may proactively offer to schedule it ("want
  this waiting for you every morning?") but never assumes one. Define
  whether this uses Blob's own calendar / routine system
  (`docs/product/projects-and-tasks.md` "Blob-Owned Calendar") or a minimal
  scheduler seam; keep Blob-owned vs external-calendar state distinct.
- Scope:
  - **Global briefing** (default): standalone global routine, user-wide sources.
  - **Project-scoped feed**: same builder, sources/filters drawn from a
    project's `connected services` + `Overview` note (e.g. "investing" →
    market news + watchlist). Selected via the project context Blob already
    tracks (`current_project`).
- Natural language, not CRUD: "give me my morning briefing", "make my investing
  project pull market news each morning" — Blob interprets and wires the
  routine; no settings screen.

## File touch-list (anticipated)

- `server/ui/primitives.py` — new block types.
- `server/assistant_api/session.py` — `AssistantResponse` structured channel.
- `server/assistant_api/runtime.py` — briefing builder, routing for "briefing"
  intent, project-scope resolution, emit blocks.
- `server/assistant_api/http.py` / terminal / mobile / web renderers — render
  the new block channel (thin).
- `server/connectors/` (+ `supabase/seed.sql`, service docs) — news source
  connector.
- A routine/scheduler seam (location TBD — Layer 3 open question).
- Tests + `docs/checklist.md` + `docs/saves/current-handoff.md` + this plan.

## Risks / watch-items

- **Thesis drift**: must stay "briefing Blob brings", not a persistent feed tab.
- **Contract break**: adding a channel must not break string-`content` clients.
- **Connector safety**: no real source used before Connect + approval; service
  doc first.
- **Scheduler scope creep**: keep the trigger minimal; don't build a full job
  system unless a boundary demands it.
- **Hardcoded-schedule drift**: never default to one global time — every
  schedule belongs to a specific user or project that set it (or nothing is
  scheduled), the same "no fixed mix" logic as decision 1, applied to *when*
  instead of *what*.
- **Personality**: speech stays a thin wrapper; verify no data leaks into speech.

## Validation

- `python3 -m unittest discover -s tests` (add tests for block serialization,
  briefing builder, scope resolution, string-content backward-compat).
- `npm run check`; client typechecks for whichever renderers are touched.
- End-to-end: drive a briefing request in terminal, confirm blocks render and
  degrade gracefully; confirm project-scoped vs global.

## Open questions for owner (remaining)

The four original forks are resolved (see "Decisions locked"). Still open:

1. **Briefing spec storage**: where does the per-user / per-project "what my
   briefing contains" spec live — a memory item, a note, or new project-owned
   state? (It is Blob-owned state the user edits by talking, per thesis.)
2. **First real source to ship**: which single source proves the end-to-end
   path first (news/RSS is the headline, but weather is the cheapest existing
   path to validate the block→routine→mobile pipeline)?
3. **Empty-briefing behavior**: if a user asks for a briefing (on demand, or
   via a schedule they set) with no sources configured, what happens — a
   gentle "nothing wired yet, want to set one up?" or silence?

## Timeline — target end of July (~2026-07-31)

Owner set the target on 2026-07-08: both demo flows (and "maybe more") done by
end of July. ~3.3 weeks. Full scope is in; nothing is cut, it is phased. The two
flows share a spine — the scheduler serves both the user-scheduled briefing and
"schedule tasks for later"; Layer 1 cards render the briefing, the project
status, and the task queue — so building the spine early unlocks both.

### Phase 1 — Keystone (Jul 8–14)

The block vocabulary + contract channel + mobile rendering. Unblocks everything.

- [x] Layer 1: block types in `primitives.py` (`NewsCard`, `MeterBlock`,
  `StatBlock`, `Feed`/`Section`) + `as_dict()` — landed 2026-07-09 as
  `NewsCard`, `MeterBlock`, `StatBlock`, `FeedBlock` (+ a `Block` Protocol so
  `FeedBlock.children` can hold any of them) in `server/ui/primitives.py`,
  exported from `server/ui/__init__.py`.
- [x] Layer 1: structured `blocks` channel on `AssistantResponse`, serialized in
  HTTP/WS, string-`content` backward-compat kept — landed 2026-07-09:
  `AssistantResponse.blocks: tuple[dict, ...] | None` in `session.py`,
  serialized in the single `assistant_response_to_dict` choke point in
  `http.py` that both HTTP and WS routes already call, always present as
  `None` when unused (mirrors `content`'s own null-when-absent shape).
  `AGENTS.md` Response Contract updated (**owner-gated file — please
  review this edit**).
- [x] Layer 1: mobile renders the block channel as cards (first real client) —
  landed 2026-07-09: `BlobBlock` union + `blocksFromPayload()` in
  `types/blob.ts`, threaded through `blobApi.ts` (`BlobTurnResult.blocks`)
  and `useBlobSession.ts` (`BlobLastTurn.blocks`), rendered by the new
  `BlobBlockFeed`/`BlobBlockCard` in `components/assistant/BlobBlocks.tsx`
  (wired into `BlobTurnPanel.tsx`). Read-only cards, no tap-to-expand yet —
  that needs a real news source (Phase 2). Nothing populates `blocks` for a
  real feature yet; this phase is plumbing only, as scoped.
- [x] Tests: block serialization + backward-compat — landed 2026-07-09:
  `tests/test_ui_primitives.py` (`ContentBlockTests`, 5 tests: each block
  type's `as_dict()`, optional-field defaults, recursive `FeedBlock`
  children) and `tests/test_http_api.py`
  (`test_response_serializer_blocks_channel_is_additive_to_content`: a
  string-only response is unchanged, a `blocks`-bearing response keeps
  `content` working alongside it). Validation: `.venv` suite 449 OK (0
  skips); `npm run check` OK (449 tests, 25 expected skips outside venv,
  mobile/desktop/web typechecks all clean).

### Phase 2 — Flow 1 demoable (Jul 15–21)

- [ ] Minimal user/project-set trigger, no hardcoded default time (shared
  scheduler seam — also powers Flow 2)
- [ ] News source connector + service doc + model curation builder
- [ ] Weather + calendar blocks wired into the briefing
- [ ] Briefing spec (conversation-set, per user/project) + global vs
  project-scoped resolution
- [ ] End-to-end: morning briefing renders weather + news + calendar on mobile

### Phase 3 — Flow 2 front half (Jul 22–28)

- [ ] Real multi-item task **queue** (add/list) rendered as cards
- [ ] **Schedule** tasks for later on the shared scheduler
- [ ] Project status/"how's it going + next" as cards (reuses Layer 1)
- [ ] Codex-usage `MeterBlock`

### Phase 4 — Flow 2 headline + polish + buffer (Jul 29–31)

- [ ] Token-reset ping (push-to-phone; honest fallback if push not ready)
- [ ] Bank scheduled tasks → GitHub branch glue (reuses existing GitHub
  connector + autopilot loop)
- [ ] End-to-end rehearsal of both flows on a real mobile build
- [ ] "Maybe more": project-scoped investing briefing, source-spec-by-talking
- [ ] Checklist + handoff + plan sync

### Cut-in-emergency order (if end-July slips)

Token-reset auto-fire → simplified to "tokens are back — run the 3 you
scheduled?" prompt. Then project-scoped briefing → global only. Then news
curation depth → simpler ranking. Flow 1 + project cards + task queue stay.
