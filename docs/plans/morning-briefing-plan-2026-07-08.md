# Morning Briefing / Scrollable Content Feed — Plan (2026-07-08)

Status: ACTIVE — approved 2026-07-09. Server work orders A–D (Phases 1–4) are
complete locally; the real mobile rehearsals and optional persistent named
briefing specs remain.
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

### Fable architecture decision — Phase 2 orchestration (2026-07-13)

Reviewer: Claude Fable. Implementer: Codex Sol. Codex verifies every claim
below against the repo before building (per `AGENTS.md`); record material
deviations here.

**Codex verification (2026-07-13):** `0019` is free and the server has no
scheduler substrate or user timezone beyond server-local time. Material anchor
corrections: `test_storage.py` has no expected-table pin; the background-work
manager has no startup loop (it launches daemon threads per run); and the
current WebSocket is receive-driven, so work order A needs a notifier/wait seam
for immediate delivery. Phase 5 is still deferred: Phases 1-4 fire `speak`
actions only, which prevents scheduled connector writes from bypassing the
pinned per-fire approval rule.

Phase 2 splits into two work orders. **A (scheduler spine)** ships first —
it is the seam both demo flows share; **B (briefing builder)** is
independent (the on-demand path needs no scheduler) and follows.

**Work order A — the scheduler spine.** Execute
`docs/plans/scheduler-and-routines-plan-2026-07-07.md` Phases 1–4 at
reduced scope (that plan's schema, tick, and delivery design is adopted
as-is; its Phases 5–6 stay out of this sprint). Pinned decisions:

- Migration number **0019** (`ls supabase/migrations/` verified 2026-07-13;
  the duplicate-0011 issue no longer exists) + the SQLite mirror in
  `database.py` and the `test_storage.py` expected-table update.
- Recurrence vocabulary v1: `at` (one-shot) / `daily` / `weekdays` /
  `weekly`, structured JSON in `schedule` — no cron strings. Unparseable
  times get a truthful "give me a concrete time"; the model never invents a
  schedule.
- **No default time anywhere.** Unset schedule = on-demand only; Blob may
  offer to schedule, never assume (locked decision 2).
- Tick loop in `http.py` startup mirroring `BackgroundWorkManager`:
  `BLOB_SCHEDULER_TICK_SECONDS` default 30, claim-once UPDATE, catch-up
  window `BLOB_SCHEDULER_CATCHUP_MAX` default 6h, fire only the latest
  missed occurrence, lateness always named. Fake-clock tests only.
- Delivery v1: `pending_deliveries` claimed once; live WS gets an event,
  otherwise the next message/nudge poll drains it. OS push is out of scope.
- Scheduled **write** actions never auto-run: every fire asks (no standing
  approvals in v1). Read actions run and report through `ConnectorExecutor`.
- Timezone: store a per-item tz string (default server-local) and always
  repeat the resolved absolute time back in the confirmation — the
  confirm-before-persist step is the ambiguity guard. Codex: verify what
  user time context actually exists before choosing the default.

**Work order B — briefing builder + first sources.** On-demand
"give me my briefing" → builder walks the user's **connected** sources via
`ConnectorExecutor` → brain curates (rank/dedup/summarize) → `blocks`
(FeedBlock/NewsCard/StatBlock/MeterBlock) with a one-line personality
`speech`, data never in speech. Pinned decisions:

- **Spec v1 = derived from connected sources** (global) or the project's
  connected services + Overview (scoped, via `current_project`). The
  persistent conversation-set spec record is deferred — this plan already
  lists "source-spec-by-talking" under Phase 4 maybe-more. Memory items are
  free-text kinds, wrong shape for a structured spec; do not force it there.
- First sources: **weather + calendar** (cheapest existing connector paths)
  prove the pipeline; then a **keyless RSS news connector** (+ service doc
  per `docs/rules/SERVICE_DOCS.md`, seed.sql row, connect-gated like every
  source) for the headline NewsCard path.
- Empty briefing = truthful gentle offer ("nothing wired yet — want to set
  a source up?"), never silence, never invented content.
- Scheduled briefing = a `scheduled_items` row whose `action` is the
  briefing build; it rides work order A unchanged.

**Codex verification before work order B (2026-07-13):** the current response
contract already serializes `FeedBlock`, `NewsCard`, `StatBlock`, and
`MeterBlock`; calendar and weather already have read-only `ServiceConnector`
paths, and runtime connector calls already pass through `ConnectorExecutor`.
Calendar is account-connection gated. Weather is intentionally an internal,
keyless service in the current policy gate rather than an account connection,
so this work treats it as eligible only when existing derived context supplies
an explicit location; project scope additionally requires weather in that
project's connected-service list. There is no RSS connector, service doc, or
seed row yet.

Material input-shape correction: neither connected-service records nor the
current project schema hold a weather location or RSS feed URLs, and adding
such fields would require the forbidden migration or a new persistent settings
surface. Migration-free v1 therefore derives those source inputs from the
existing user profile text for a global briefing, or the project's existing
Overview note for a scoped briefing. Missing inputs skip that source and lead
to the truthful setup offer when nothing else is usable; no location, feed,
time, or briefing spec is invented or defaulted. This is context extraction,
not the deferred persistent conversation-set spec. The scheduler's durable
JSON `action` column can represent a read-only `briefing` action without a
schema change, but its current prepare seam accepts only `speak`; work order B
must extend that seam while keeping every connector-write action refused.

**Codex kickoff prompt (work order A):** see the scheduler plan's kickoff
prompt; it now reflects this scope.

**Codex kickoff prompt (review fixes + work order B), issued 2026-07-13:**

```text
Read AGENTS.md, docs/saves/current-handoff.md, then
docs/plans/scheduler-and-routines-plan-2026-07-07.md (especially "Fable
review — work order A") and the "Fable architecture decision" section of
docs/plans/morning-briefing-plan-2026-07-08.md. Verify every claim against
the current repo before building; record material deviations in the plans.

PART 1 — land the two confirmed review fixes first, as their own commit-
sized change:
1. DST-gap tick stall: wrap the per-item body of Scheduler.tick in
   try/except so one poisoned item writes a truthful last_result and is
   skipped or paused without aborting the loop; make recurrence candidates
   in next_occurrence and latest_occurrence_at_or_before treat a
   nonexistent local time as "no occurrence that day" (advance to the next
   day) instead of raising; keep the raise for one-shot capture only.
   Regression test: daily 02:30 Europe/Stockholm across the 2027-03-28
   spring-forward, fake clock, proving the tick keeps processing other due
   items and the item resumes after the gap day.
2. Cancel-detector overreach: is_schedule_cancel_request must require an
   explicit schedule noun (reminder/routine/scheduled/schedule) or a
   concrete time token; drop the bare "the "/" one" markers. Regression
   tests: "delete the note about milk", "cancel the codex task", "stop the
   current task", "remove the github connector" are NOT intercepted;
   "cancel the 6pm reminder" and "cancel my daily reminder" still are.
Do NOT act on review findings 3-5: the WS race is deferred, the RLS
tightening is an owner decision (do not edit migrations), and at-most-once
delivery is accepted.

PART 2 — work order B, the on-demand briefing (morning-briefing plan
Phase 2). Follow the pinned decisions exactly:
- "give me my briefing" (and close variants) -> deterministic intent ->
  builder walks the user's CONNECTED sources only, each read through
  ConnectorExecutor; the brain curates (rank/dedup/summarize); output goes
  in the blocks channel (FeedBlock/NewsCard/StatBlock/MeterBlock) with a
  one-line personality speech. Data never in speech.
- Prove the pipeline with weather + calendar blocks first, then add a
  keyless RSS news connector: ServiceConnector + service doc per
  docs/rules/SERVICE_DOCS.md + seed.sql catalog row, connect-gated like
  every source, read-only actions only.
- Scope: global briefing by default; project-scoped via current_project
  (project's connected services + Overview note). Spec v1 is derived from
  connected sources — do NOT build a persistent conversation-set spec or
  any settings surface.
- Empty briefing = truthful gentle offer to set up a source; never invented
  content, never silence.
- Scheduled briefing rides the work-order-A spine: a scheduled_items row
  whose action is a new read-only "briefing" action kind supported through
  the same prepare seam; scheduled connector WRITES stay refused (Phase 5
  contract unchanged). No hardcoded default time anywhere; Blob may offer
  to schedule, never assume.
Constraints: no new Supabase migration should be needed — if you conclude
one is, stop and surface it instead of writing it. Never start dev
servers. Work stays local on dev or a topic branch; never push; owner
commits. Validation: full venv suite + npm run check; scheduler tests use
fake clocks, no sleeps; drive one end-to-end briefing turn in the terminal
harness as proof. Run .venv/bin/python scripts/agent_preflight.py before
finishing (declare only the already-granted work-order-A paths if they
still show); update both plans' checkboxes, docs/checklist.md, the config
catalog if env vars change, and append a save-file Recent Message Log row.
```

**Work-order progress:**

- [x] A — scheduler spine, Phases 1–4: user-owned confirmed capture, migration
  `0019` + SQLite mirror, API tick, claim-once retryable fires, and durable
  delivery with lateness named. Completed locally 2026-07-13.
- [x] B — on-demand briefing builder + weather/calendar + RSS news source.
  Completed locally 2026-07-13 with deterministic intent, executor-gated reads,
  brain curation, typed blocks, truthful empty behavior, and scheduled briefing
  preparation.
- [x] C — durable multi-item task queue, confirmed due scheduling, project-
  targeted schedules/briefings, project status cards, and a truthful retained-
  runtime Codex dispatch stat. Completed locally 2026-07-13; scheduled task
  fires prepare a due prompt only and never dispatch work.
- [x] D — stable queue numbering, consent-gated task-due follow-through,
  confirmed banked-task pings/on-demand cards, and fake-connector plus terminal
  proof from scheduled task to Codex result to approval-gated GitHub PR request.
  Completed locally 2026-07-13; fires still make zero connector calls.

Work order C closes work order A's project-target deviation forward in migration
`0020`; migration `0019` remains unchanged. Generic scheduled connector action
kinds remain refused until out-of-scope Phase 5 supplies per-fire approval
handling. The read-only `briefing` action still routes source reads through
`ConnectorExecutor`, while `task_due` only prepares a stored-row prompt.

### Fable review — work order B + review fixes (2026-07-13)

Reviewer: Claude Fable. Independently re-ran the full suite (546 OK, 0
skips, matching the implementation report) and re-verified both work-order-A
fixes by repeating the original repros (closed; details in the scheduler
plan). Verdict for work order B: **approve — no blocking findings.**

Verified strengths:

- The RSS connector's SSRF posture is real, not decorative: http/https
  only, credentials banned in URLs, localhost/.local refused, resolved
  addresses must be globally routable, every redirect hop is re-validated
  (redirects handled manually, auto-follow disabled), 1 MB body cap,
  timeout, and the executor still requires an explicit Connect even though
  the connector is keyless (test-pinned).
- Curation is index-based: the model can only select, reorder, and
  summarize items the server supplied — it cannot inject items, URLs, or
  sources — and every model output field is schema-validated with a
  deterministic fallback when the brain misbehaves. The prompt marks the
  feed data untrusted.
- All source reads go through `ConnectorExecutor`; the scheduled `briefing`
  action is read-only and built fresh at fire time through the same
  prepare seam, which still refuses every other action kind — the Phase 5
  per-fire-approval contract is intact.
- Speech stays personality-only with data in `blocks`; the three empty/
  partial states are truthful (nothing wired / connected-but-missing-detail
  / sources returned nothing), and the no-sources path never calls the
  brain.

Non-blocking watch-items:

1. **Scheduled briefing scope drifts with `current_project`** (recorded
   deviation, accepted): the fire resolves the LIVE current project, so a
   briefing scheduled while inside a project builds whatever project is
   current at fire time. The capture confirmation makes no scope promise,
   so nothing lies — but Flow 2's durable project target should land
   before project-scoped scheduled briefings are demoed as a feature.
2. **DNS rebinding gap in the SSRF guard (low):** the URL is validated by
   resolving the host, then urllib re-resolves at fetch time — a malicious
   DNS server could answer differently twice. Acceptable for v1 local use;
   fix shape if hosted multi-user arrives: resolve once and connect to the
   pinned IP with a Host header.
3. **Cosmetic:** when weather is auto-eligible from a profile location but
   not actually connected, the empty-briefing speech says "the wired
   sources returned nothing usable" though the executor refused the read;
   the executor remains the enforcement point, so this is wording only.

### Phase 2 — Flow 1 demoable (Jul 15–21)

- [x] Minimal user/project-set trigger, no hardcoded default time (shared
  scheduler seam — also powers Flow 2)
  - [x] User-owned scheduler seam, with no default time.
  - [x] Read-only scheduled briefing action prepared through that seam.
  - [x] Project-target association and resolution.
- [x] News source connector + service doc + model curation builder
- [x] Weather + calendar blocks wired into the briefing
- [x] Derived connected-source spec with global vs live-current-project
  resolution; persistent conversation-set spec remains deliberately deferred.
- [x] End-to-end terminal-session briefing turn with weather + calendar blocks
- [ ] End-to-end: morning briefing renders weather + news + calendar on mobile

### Fable architecture decision — Phase 3 orchestration (2026-07-13)

Reviewer: Claude Fable. Implementer: Codex Sol. Codex verifies every pin
against the repo before building and records material deviations here.

Phase 3 is **work order C**. Pinned decisions:

1. **Durable task queue = new `queued_tasks` table** (SQLite mirror + the
   next free Supabase migration, expected **0020** — verify with
   `ls supabase/migrations/`): `id`, `user_id`, optional `project_id`,
   `title`, `detail`, `status` (`queued` | `scheduled` | `done` |
   `cancelled`), `scheduled_item_id` (nullable link), timestamps. Do NOT
   extend `task_capsules` — capsules hold one active working state, the
   queue holds many pending intents. Conversational add/list/complete/
   cancel only (Blob is the only writer); confirm-before-persist is NOT
   required for queue adds (low stakes, easy undo), but destructive
   cancel/complete must echo what changed.
2. **Scheduling a task never auto-executes it.** A scheduled task is a
   `scheduled_items` row with action `{"type": "task_due", "task_id": …}`
   prepared through the existing seam into a truthful delivery prompt
   ("your task X is due — want me to start it?"). No dispatch, no
   connector call, no Codex run at fire time — the Phase 5 per-fire
   approval contract and the token-delegation plan own auto-execution
   later.
3. **Schedules gain a durable project target.** Add nullable `project_id`
   to `scheduled_items` in the SAME 0020 migration (0019 is committed but
   not yet pushed to hosted, so amend forward, never rewrite 0019).
   Capture stores the current project at creation; scheduled briefings
   build THAT project's briefing (or global when null). This closes the
   review watch-item about fire-time `current_project` drift and the
   checklist's deferred project-association box.
4. **Project status as cards**: "how's it going / what's next" inside a
   project renders Layer 1 blocks — a `StatBlock` status summary, the
   task-queue preview, and the active capsule state — while keeping the
   existing text `content` so terminal and old clients lose nothing.
5. **Codex-usage meter must be truthful.** If no real usage/quota source
   exists on the `codex_cloud` connector (expected), render a `StatBlock`
   of real, locally-known dispatch counts instead of a fake quota
   `MeterBlock`, and record the deviation — never invent numbers.

**Codex verification before work order C (2026-07-13):**

- `0020` is the next free migration after `0019_scheduled_items.sql`.
  Neither SQLite nor Supabase has a `queued_tasks` table, and the existing
  `task_capsules` constraint still permits only one current working capsule
  per user. Pin 1 therefore fits the current storage boundary unchanged.
- The scheduler prepare seam currently accepts `speak` and the read-only
  `briefing` action, while its regression test refuses every other action
  kind with "nothing ran." A `task_due` preparation branch can stay inside
  that seam without enabling connector execution or weakening the refusal.
- `scheduled_items` has no `project_id`; confirmed capture stores no project
  target; and `prepare_runtime_delivery` calls `build_briefing_response()`
  against the runtime's live current project. Pin 3 is required to close the
  reproduced fire-time drift rather than duplicating an existing association.
- Project "what's next" currently returns only the `Plan` note, while "how's
  it going" is not a deterministic project route. Neither path emits blocks.
  The active task capsule is user-wide because `task_capsules` has no
  `project_id`; the new project card will label that capsule scope instead of
  implying it belongs to the project.
- `codex_cloud` exposes `ask_code`, `submit_task`, and `check_key`, but no
  quota or usage source. The runtime does retain up to 50 real connector
  activity events. Phase 3 therefore deliberately ships a `StatBlock` named
  `Codex dispatches` scoped to that retained runtime activity, not the
  originally sketched Codex `MeterBlock` or an invented maximum.
- For Supabase RLS, `queued_tasks` follows the server-owned-state pattern:
  owning users may read their rows, while Blob's service role is the only
  writer. This uses the existing read-only pattern from account-owned server
  state rather than copying the older client-write CRUD policies, which would
  contradict the pin that Blob is the only writer.

**Codex kickoff prompt (work order C), issued 2026-07-13:**

```text
Read AGENTS.md, docs/saves/current-handoff.md, then the "Fable architecture
decision — Phase 3 orchestration (2026-07-13)" section of
docs/plans/morning-briefing-plan-2026-07-08.md and the scheduler plan's
Fable review sections. Verify every pin against the current repo before
building; record material deviations in the plan.

Implement morning-briefing Phase 3 (work order C), in this order:
1. Durable queued_tasks storage per pin 1 (SQLite + Supabase migration
   0020 with RLS following the repo's existing pattern) plus repository
   round-trip/ordering/status tests.
2. Conversational queue: add/list/complete/cancel routed
   deterministically, results in content plus Layer 1 block cards; Blob is
   the only writer, no CRUD surface, destructive actions echo what
   changed. Guard against the cancel-detector overreach class fixed on
   2026-07-13 — reuse its regression phrases in your tests.
3. Scheduled tasks per pin 2: "schedule task N for tomorrow 9am" links the
   queue row to a scheduled_items row via the existing confirmed-capture
   flow; the fire delivers a truthful due prompt through the existing
   prepare seam and NEVER executes work. Unsupported action kinds must
   still refuse (keep that test green).
4. Project target per pin 3: nullable project_id on scheduled_items in the
   same 0020 migration; capture stores it; scheduled briefings build the
   stored project's briefing. Add a regression test proving a briefing
   scheduled inside project A still renders project A after the user
   switches to project B.
5. Project status cards per pin 4 and the truthful Codex meter per pin 5.
Constraints: work stays local on dev; never push; owner commits. Migration
0020 and any .env.example change are owner-gated — this work order is the
named grant; declare them to preflight. Never start dev servers. No sleeps
in tests; fake clocks for anything scheduled. Validation: full venv suite,
npm run check, and drive one end-to-end terminal turn each for queue add,
project status cards, and a scheduled-task fire. Run
.venv/bin/python scripts/agent_preflight.py before finishing; update this
plan's Phase 3 boxes, docs/checklist.md (Phase 3 mirror + Milestone 10
queued-task box), and append a save-file Recent Message Log row.
```

### Fable review — work order C (2026-07-13)

Reviewer: Claude Fable. Independently re-ran the full suite (556 OK, 0
skips, matching the implementation report). Verdict: **approve — one low
finding, nothing blocking.**

Verified against the pins:

- Migration 0020 follows the tightened RLS pattern (users read-only,
  service-role writes) — better than 0019, matching the earlier review
  recommendation. `project_id` lands on `scheduled_items` by amending
  forward; 0019 untouched. SQLite mirrors via `ensure_column` (pre-existing
  local DBs get the column without the FK — SQLite limitation, cosmetic).
- **Never-auto-execute holds**: `build_task_due_response` only reads the
  queue row and returns a WAITING_FOR_APPROVAL prompt; the prepare seam
  accepts exactly `speak`/`briefing`/`task_due` and the
  refusal test now uses a real connector-action payload and still refuses.
- **Project drift closed**: capture stores `project_id`; scheduled
  briefings build the stored project with `use_current_project=False` and
  validate project ownership;
  `test_scheduled_briefing_keeps_captured_project_after_context_switch`
  pins it. Deliveries no longer inherit the live current project
  (`inherit_current_project=False`).
- Queue conversation is CAS-honest: complete/cancel return the changed row
  or a truthful "row changed" refusal; scheduling a task links the queue
  row with a compensating schedule-cancel if the link fails; cancelling or
  completing a task disarms its linked clock and says so.
- The Codex meter is truthful: real retained-runtime dispatch counts
  excluding policy refusals, labeled as runtime-retained — no invented
  quota (pin 5 deviation path taken, recorded).
- The cancel-detector regression phrases are re-pinned in the new queue
  tests; queue patterns are start/end anchored.

Findings:

1. **LOW — numeric task references use two different numberings.** The
   visible queue list numbers `queued` + `scheduled` rows together
   (repository default), but "schedule task N for …" matches against a
   `queued`-only list. With a scheduled task sitting at position 1,
   "schedule task 2" points at the wrong offset and produces a confusing
   refusal (never a wrong-task action — match + confirm still gate). Fix
   shape: match schedule requests against the same default-status list and
   refuse already-scheduled rows explicitly ("task 1 already has a clock").
2. **Note — "queue …" as a leading verb is broad by design** ("queue up
   the song" becomes an add). Accepted: a leading "queue" verb IS queue
   intent; the add echoes what was saved and cancel is one phrase away.

### Phase 3 — Flow 2 front half (Jul 22–28)

- [x] Real multi-item task **queue** (add/list/complete/cancel) rendered as cards
- [x] **Schedule** tasks for later on the shared scheduler; the fire prompts
  truthfully and never executes the task
- [x] Project status/"how's it going + next" as cards (reuses Layer 1)
- [x] Truthful Codex dispatch `StatBlock` from retained runtime activity;
  no quota-backed `MeterBlock` exists

**Work order C validation (2026-07-13):** `.venv` discovery ran 556 tests,
all green with zero skips. `npm run check` passed the same backend suite,
mobile + desktop + web typechecks, and 39 web tests. An isolated terminal-
session probe exercised queue add (`server-queue` + cards), project status
(four stat cards), and a fake-clock scheduled-task fire
(`server-schedule-delivery`, due prompt, zero connector events). No dev server,
real-time sleep, connector dispatch, `.env.example` edit, commit, or push was
used. Preflight passed with the work order's named migration-`0020` grant:
0 failures, 1 owner-gated-path warning, 18 changed paths, and 556 tests green.

### Fable architecture decision — Phase 4 orchestration (2026-07-13)

Reviewer: Claude Fable. Implementer: Codex Sol. Codex verifies every pin
against the repo before building and records material deviations here.

Phase 4 is **work order D**. Pinned decisions:

1. **Fix the work-order-C LOW finding first**: "schedule task N" must match
   against the same default-status list the user saw numbered
   (queued + scheduled) and refuse an already-scheduled row explicitly
   ("task 1 already has a clock"), instead of silently matching a
   queued-only list.
2. **Task-due follow-through is the keystone.** After a `task_due`
   delivery is drained by a user's runtime, hold a pending-task-due state
   on that runtime (reuse the pending-confirmation reflex pattern —
   questions interrupt it, like schedule capture). "Yes"/"start it" routes
   the task title + detail + its stored project context into the EXISTING
   Codex do-loop (`respond_to_codex_intent` path) — read answers return
   directly, write-ish work stays behind the existing approval gate.
   "No" leaves the row queued with a truthful note. NOTHING new touches
   `ConnectorExecutor` policy; the follow-through is conversation-path
   dispatch, so every existing gate applies unchanged.
3. **Token-reset ping v1 = the plan's own cut-line shape, not detection.**
   Real budget-signal capture belongs to the token-aware-delegation plan
   and is OUT of this work order. Instead: the user may say "ping me when
   my tokens are back around 9" — a normal user-set scheduled item
   whose fire delivers a banked-tasks prompt ("tokens should be back —
   run the N you scheduled?") listing the user's scheduled/queued tasks as
   cards. Never assume a reset time; on-demand "what's banked?" works with
   nothing scheduled. On "yes", dispatch the first/selected banked task
   through pin 2's follow-through.
4. **GitHub branch glue reuses what exists**: the Codex diff →
   approval-gated GitHub branch/PR path. No new GitHub actions. The
   end-to-end proof runs with fake connectors in tests plus a terminal
   proof; the real-key GitHub run is an owner rehearsal, not an agent
   step.
5. **No OS push** (out of v1 per the scheduler plan), no new migration
   expected, no new env vars expected — if any of these look necessary,
   stop and surface it instead of building it.

**Codex verification before work order D (2026-07-13):**

- Pin 1 reproduces exactly: queue display uses the repository default
  `queued` + `scheduled` ordering, while task-schedule capture filters to
  `queued` before resolving a number. The fix can use the default list and
  reject a matched `scheduled` row before parsing or persisting a clock.
- The API runtime provider is cached per user and `DeliveryService` drains
  through that same runtime, so pending follow-through can remain an in-memory
  conversation reflex like the existing confirmation captures. The current
  due drain does not change the queue row from `scheduled`; to satisfy the
  pinned truthful decline state, drain must CAS that row back to `queued` and
  clear its spent schedule link before setting pending state. No schema change
  is needed.
- The Codex do-loop already centralizes connection checks, read-vs-write action
  selection, `ConnectorExecutor`, and approval storage. Its context helper
  currently reads the live project, however, so queued-task follow-through
  must pass the row's stored project explicitly (including an explicit global
  `None`) without switching the user's current project or weakening any gate.
- `scheduled_items.action` already carries arbitrary JSON, so a read-only
  `banked_tasks` preparation kind fits the existing seam without a migration.
  The schedule parser requires `at`; the pinned user phrase says `around 9`,
  so work order D narrowly normalizes that banked-ping phrase to the existing
  confirmed `at 9` parser. A ping without a user clock still gets the existing
  concrete-time refusal; no default is introduced.
- The Codex-result-to-GitHub path and fake connectors already exist in
  `tests/test_codex_github_flow.py`: Codex captures proposed files, `open_pr`
  creates an approval request, and only `/approve` executes GitHub. The Phase 4
  proof extends this path from schedule fire rather than adding GitHub actions
  or changing policy.
- Documentation wording asks for three Fable review sections in this plan, but
  the current file has two (`work order B` and `work order C`); the scheduler
  plan contains the separate `work order A` review. All three extant review
  sections were verified.

**Codex kickoff prompt (work order D), issued 2026-07-13:**

```text
Read AGENTS.md, docs/saves/current-handoff.md, then the "Fable architecture
decision — Phase 4 orchestration (2026-07-13)" section and the three Fable
review sections of docs/plans/morning-briefing-plan-2026-07-08.md, plus
the scheduler plan's review section. Verify every pin against the current
repo before building; record material deviations in the plan.

Implement morning-briefing Phase 4 (work order D), in this order:
1. Fix the recorded LOW finding: task-schedule references must match the
   same numbered list the user saw (queued + scheduled) and refuse an
   already-scheduled row by saying it already has a clock. Regression
   tests: a scheduled row at position 1 no longer shifts numbering, and
   re-scheduling it is refused truthfully.
2. Task-due follow-through per pin 2: draining a task_due delivery sets a
   pending-task-due state on that user's runtime; "yes"/"start it"
   dispatches the task (title, detail, stored project context) through the
   existing Codex intent path with all existing approval gates unchanged;
   "no" declines truthfully and the row stays queued; real questions
   interrupt the pending state like schedule capture does. Tests must
   prove: read-shaped task answers return directly, write-shaped work
   still requires approval, a declined prompt changes nothing, and no
   connector call happens without the yes.
3. Banked-tasks ping per pin 3: "ping me when my tokens are back around
   9" captures a normal user-set scheduled item (confirm-before-persist,
   no assumed time) whose fire delivers a banked-tasks prompt listing
   scheduled/queued tasks as cards; "run task N" flows into step 2's
   follow-through. On-demand "what's banked" works with zero schedule.
4. Headline proof per pin 4: an integration test with fake Codex + GitHub
   connectors driving schedule task -> fire -> yes -> Codex result ->
   approval -> branch/PR request, plus one isolated terminal proof of the
   same flow; assert zero connector events before the yes and that the
   write step emits an approval request, not an execution.
Constraints: no new migration, env var, or OS push — stop and surface if
one seems needed. Work stays local on dev; never push; owner commits.
Never start dev servers; fake clocks, no sleeps. Validation: full venv
suite + npm run check + the terminal proof. Run
.venv/bin/python scripts/agent_preflight.py before finishing; update this
plan's Phase 4 boxes, docs/checklist.md mirrors, and append a save-file
Recent Message Log row.
```

### Fable review — work order D (2026-07-13)

Reviewer: Claude Fable. Independently re-ran the full suite (564 OK, 0
skips). Verdict: **approve — one low finding, nothing blocking.** The
sprint's server side (Phases 1–4) is now complete.

Verified against the pins:

- **Numbering finding CLOSED**: task-schedule references match the same
  default-status list the user saw, and an already-scheduled row gets the
  explicit "already has a clock" refusal.
- **No connector call without the yes** — the headline integration test
  asserts empty Codex requests, empty GitHub requests, AND empty activity
  events at two checkpoints (after the fire, after the due prompt), then
  one Codex call after the yes, then the GitHub write halting as a pending
  `open_pr` approval with `approval_required` in the activity log. The
  fire-time path never dispatches
  (`test_scheduled_task_fire_prepares_due_prompt_and_never_dispatches`).
- **Consent state is armed safely**: the pending-task-due state is set
  only when `release_due_schedule` CAS-succeeds (task still linked to that
  exact scheduled item); the yes-vocabulary is a closed set; questions
  clear the state; any other reply re-prompts, so a later bare "yes"
  always directly follows a visible "need a yes or no" prompt. Decline
  leaves the row queued and sends nothing (test-pinned).
- **Dispatch reuses the existing path**: `_dispatch_queued_task` re-checks
  the row status, then routes "ask codex to …" through
  `respond_to_codex_intent` with the stored project id — zero
  `ConnectorExecutor` policy changes, read tasks answer directly, writes
  stop at the existing approval gate (both test-pinned).
- **Banked ping follows the cut-line pin**: a user-set confirmed schedule
  with no default time (test-pinned), the fire lists banked tasks as cards
  with the id snapshot carried in the payload (numbering stable against
  queue churn), "run task N" dispatches through the same follow-through,
  and on-demand "what's banked" works with zero schedule.
- No new migration, env var, or OS push. Fake clocks throughout.

Finding — **CLOSED 2026-07-14 in work order E slice 1**:

1. **LOW — bare "yes" after a banked list silently means "run task 1".**
   `respond_to_banked_tasks_intent` treats a plain "yes" as
   `selected_index = 1`, but neither banked prompt says so ("pick a task
   number" / "say run task N"). Contained: the numbered list is the
   immediately preceding turn, dispatch re-checks the row, and writes
   still gate on approval — but the consent wording and the behavior
   should agree. Fix shape: either drop the bare-yes default or change the
   prompt speech to "say yes to run task 1, or run task N for another."
   Same wording applies to the on-demand "what's banked" list, which also
   arms the run state.

   Resolution: kept the one-word resume behavior and updated both arming
   prompts to say that bare "yes" runs task 1 while "run task N" selects
   another. Focused tests pin both prompt variants, task-1/task-N dispatch,
   and unchanged decline/question handling.

### Phase 4 — Flow 2 headline + polish + buffer (Jul 29–31)

- [x] User-set token-back ping with an honest banked-task prompt fallback;
  on-demand banked cards work with no schedule. OS push and real token-budget
  detection remain deliberately out of scope.
- [x] Bank scheduled tasks → Codex result → approval-gated GitHub branch/PR
  request, reusing the existing connector paths with no new actions.
- [ ] End-to-end rehearsal of both flows on a real mobile build
- [ ] "Maybe more": persistent source-spec-by-talking for named briefing types
- [x] Checklist + handoff + plan sync

**Work order D validation (2026-07-13):** `.venv` discovery ran 564 tests,
all green with zero skips. `npm run check` passed the same backend suite,
mobile + desktop + web typechecks, and 39 web tests. An isolated awake terminal
session drove queue add → confirmed task schedule → fake-clock fire → yes →
fake Codex proposed file → GitHub `open_pr` approval request; connector activity
was empty before yes and GitHub executed zero calls. No dev server, sleep, new
migration/env/policy, OS push, commit, or remote action was used. Preflight
passed with the standing work-order-C grant for the still-uncommitted migration
`0020`: 0 failures, 1 warning, 19 changed paths, and 564 tests green.

### Cut-in-emergency order (if end-July slips)

Token-reset auto-fire → simplified to "tokens are back — run the 3 you
scheduled?" prompt. Then project-scoped briefing → global only. Then news
curation depth → simpler ranking. Flow 1 + project cards + task queue stay.
