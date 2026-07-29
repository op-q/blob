# Blob Milestone Roadmap

This is the living checklist for Blob. Keep it practical: small checkpoints,
clear done criteria, and server-first behavior over roadmap theater.

The end goal (see `docs/product/roadmap.md` → End Goal): **Blob can use
anything and help with anything** — any granted tool becomes usable through
one conversation under server-owned policy, any plain-language goal gets real
background work or a truthful gap report, and the interface stays one
companion. Milestones 1–8 build the operator; milestones 9–11 close the gap
to that end state; milestone 12 makes Blob build Blob (supervised autopilot,
see `docs/product/autopilot.md`).

For the phase narrative and definition of done, read
`docs/product/roadmap.md`. This file is the tactical checklist.

Use it like this:

- Check items off with `[x]` when done.
- Add new checkpoints under the milestone they unlock.
- Move work forward only when it fits the product thesis.
- Keep docs, tests, and server-owned contracts in sync with behavior changes.
- Full AI-created plans live in `docs/plans/`; keep this checklist as the
  tactical mirror, not the only copy of a detailed plan.

## Open-Source Release

- [x] Replace the proprietary repository license and package metadata with an
  open-source license; Blob now uses Apache-2.0.
- [x] Add third-party font notices, a trademark policy, public contribution
  guidance, issue forms, and an open-source security policy.
- [x] Remove the tracked runtime database, ignore nested runtime databases,
  and remove internal dashboard/account identifiers from the public README.
- [x] Add a public privacy route and align stale trial, price, contact, and
  production-origin copy.
- [x] Patch known npm/pnpm production advisories and add Dependabot plus
  CodeQL configuration.
- [ ] Have the hosted terms and privacy notice reviewed by qualified counsel
  before treating them as legal compliance advice **(owner)**.
- [x] Decide whether the Gmail author/committer address embedded in 109 of the
  repository's original 110 commits may become public: the owner chose to
  replace it with GitHub noreply before publication.
- [x] Prepare, execute, and independently verify the one-time history rewrite
  that replaces the private email and bookmark identifiers and removes the
  historical runtime database.
- [x] Publish the sanitized repository and verify its public refs, Git object
  database, GitHub secret-scanning alerts, and community profile.
- [x] Remove exception details and credential-derived ElevenLabs fingerprints
  from public responses and diagnostics, with regression coverage.
- [x] Protect `main` against deletion and force pushes, require release pull
  requests and passing checks, and make it the default branch.
- [x] Separate Blob from the maintainer's company and adopt `op-q`, `hello@lifbom.com`,
  `blob.lifbom.com`, and `api.blob.lifbom.com` across active project surfaces.
- [ ] Tag the first public release after CI and CodeQL pass on GitHub
  **(owner)**.

## Current Sprint: Next-Week MVP Demo (target ~2026-07-09)

Goal: a showable Blob — real Android build talking to a hosted API, one
alive conversation that plans, delegates, and reports. Spec:
`docs/product/mvp-demo.md`. Items marked **(owner)** need the owner's
account, key, or approval and cannot be finished by an agent alone.

1. Hosted API:
   - [x] Fly.io deploy scaffolding: Dockerfile, fly.toml, PORT/host
     handling, prod CORS (boot-verified `/health` under container env).
   - [ ] Deploy to Fly.io **(owner: `fly auth` + app create + secrets)**.
   - [ ] Route `https://api.blob.lifbom.com` **(owner: DNS + cert)**.
2. Real Android build:
   - [x] EAS `preview` (sideloadable APK) and `production` (Play AAB)
     profiles pinned to `EXPO_PUBLIC_BLOB_API_URL=https://api.blob.lifbom.com`.
   - [ ] Run the builds **(owner: EAS account/build)**.
   - [ ] Fix all build blockers.
3. [ ] Supabase auth/session working in the real app against the hosted API.
4. Text turn reliable:
   - [x] Per-user runtime cache for the HTTP API so conversation history,
     current project, and pending flows survive across requests (they were
     rebuilt per request before — mobile Blob had no memory at all).
   - [ ] Validate against the hosted API once deployed **(owner)**.
5. Voice in/out (hosted-API validation still open):
   - [x] Mobile mic re-enabled (`EXPO_PUBLIC_BLOB_MIC=off` kill-switch) with
     the recorder audio-mode reset so the mic reopens after generated audio.
   - [x] Local keyless STT fallback: `server.reasoning.local_stt`
     (faster-whisper, `local-stt` extra) behind connected-key/env OpenAI
     Whisper, live-verified on wav and mobile m4a audio.
   - [ ] ElevenLabs voice needs credits **(owner)**; expo-speech fallback is
     the demo voice and no longer shows a false offline pill.
6. [x] Projects surfaced in conversation: list, enter, plan, current state.
   - [x] Give every project a single `Overview` note and include it in
     project display, model prompt context, plan drafting, and Codex dispatch
     context.
7. [ ] GitHub + Codex demo path: repo context read, task delegated, PR-ready
   work under approval **(owner: PAT + OpenAI key connect for the live run)**.
   - [x] Route "use Codex for this task" from a current project to a
     project-scoped task packet or real Codex dispatch (project name,
     description, plan, and current task travel with the dispatch;
     integration-tested in `tests/test_codex_github_flow.py`).
   - [x] Keep Codex user-facing speech on "Codex", not internal
     `codex_cloud` (policy-gate denials are Blob-voiced too).
   - [x] Accept a real Codex result/diff into Blob state so GitHub can open a
     PR from it (`last_codex_answer` + `extract_proposed_files`; capture is
     announced truthfully; still in-memory only — persistence is open).
   - [x] Route "open a PR" through GitHub only when a real proposed diff is on
     hand and approval is satisfied (success/failure honesty both tested).
   - [ ] Document and demo the no-local-computer path: Codex web/cloud can
     edit a connected GitHub repo in a hosted container and open a PR
     **(owner)**.
8. [x] Claude worker path documented as a task-packet handoff callable from
   Blob (`/task packet claude` exists; Blob offers it naturally).
   - [x] Route "ask Claude/review with Claude" to the real Claude task packet
     in `content` plus a truthful manual-handoff line (no fake Claude calls).
9. Autopilot foundation:
   - [x] Persistent activity log (task, reason, files, checks, review,
     commit, next).
   - [x] Task chooser + delegation packet from the backlog docs.
   - [x] "Keep improving yourself while I'm away" starts a supervised loop
     demo; never-touch list at minimum strongly documented, enforced where
     feasible.
   - [x] Executor-backed API loops dispatch as background work runs with
     per-cycle progress, truthful failed status, and conversation-reachable
     stop between cycles; direct runtimes without the seam remain inline.
10. [ ] Mobile polish pass: face presence (Rive if ready, blank reserve if
    not), content rendering, one-screen feel.
    - [x] Server-informed connector card: `/v1/connectors` rows carry
      server-owned `label`, corrected `auth_type` (codex_cloud/github/
      web_search are api_key, calendar oauth), and `key_url` for api_key
      connectors; mobile `ConnectPrompt` renders the key field only for
      api_key auth, truthful "not self-serve yet" copy otherwise, plus a
      "where to get the key" link.
    - [x] Mobile MCP input card: bare "connect mcp"/"add an MCP server"
      summons a structured card (`needs_connect="mcp"`); it posts to the new
      `POST /v1/connectors/mcp/admit` route, which runs the same
      evaluate/persist admission as `connect mcp ...` text commands.
      Admission only — execution stays policy-gated with per-call approvals.
    - [x] Content rendering parity: mobile renders server-formatted `content`
      as a monospaced, horizontally scrollable pre-formatted block (client
      never reformats); voice turns show the STT transcript as the user
      line. Removed the orphaned `AssistantSurface`/`ComposerBar` legacy
      component cluster so the turn panel is the one rendering path.
    - [x] Self-hosted TTS adapter code path: `local_tts` internal connector
      (Piper), `BLOB_TTS_PROVIDER` provider selection, optional `local-tts`
      extra, service doc, and tests. Server-side live proof done 2026-07-07:
      Piper 1.4.2 + `en_US-lessac-medium` installed; the real turn seam
      selected `local_tts` keyless-first and produced playable `audio/wav`.
      Phone playback joins the LAN rehearsal; the `.env`
      `BLOB_LOCAL_TTS_MODEL` line is an owner step.
    - [ ] Physical-phone LAN rehearsal: keyless local STT, TTS fallback/local
      TTS if configured, repeated mic reopen, and app-background mic close.
    - [x] Rive/static mascot policy: keep Rive canonical, blank fallback by
      default, and only allow an approved static mascot asset behind an
      explicit opt-in flag. Landed 2026-07-07: `EXPO_PUBLIC_BLOB_FACE_FALLBACK`
      flag + policy docs (AGENTS.md exception flagged for owner review); the
      mascot asset slot stays empty until the owner approves real art. REST
      turn responses now drive the Rive visual fields (`energy`, `prop`,
      `face_intensity`, `face_variant`) through the same shared mapping as
      WebSocket events. Still open: test `.riv` contract check on an EAS dev
      build (owner/designer).
    - [x] Remove the old web `?connect=` connector setup flow; keep web
      account/status/disconnect-all. Landed 2026-07-08: `connect-panel.tsx`,
      the `?connect=` param flow, and the panel CSS removed; copy swept in
      AGENTS.md/.env.example/connector-authoring skills. Owner chose to land
      this ahead of the Phase 3 phone rehearsal (plan precondition waived).
11. API trust repair from `docs/validation/server-api-shakeout-001-2026-07-04.md`
   (terminal retest evidence: `docs/validation/terminal-chat-shakeout-002-2026-07-07.md`):
   - [x] Keep user-connected Codex keys from becoming Blob's reasoning brain
     (bootstrap stored-key fallback removed).
   - [ ] Stop auto-backgrounding slash commands unless explicitly requested.
   - [x] Mark background work failed when the final response or connector
     result failed (error-face or needs_connect final responses now finish
     as `failed` with a truthful error, never `succeeded`).
   - [x] Replace hardcoded capability speech with live connector-derived
     status (`respond_with_live_capabilities`).
   - [x] Add deterministic server-owned date/time replies
     (`respond_to_time_question`).
   - [x] Expand server-owned project intent routing for common phrases like
     "create a project called X", "enter it", and "enter X"; never let the
     model claim project create/enter success without server state.
   - [x] Strip "called/named" from explicit project-create commands
     (`create project called X`) and route natural note-list requests
     (`list notes`, `show my notes`) to the notes connector instead of the
     model.
   - [x] Add deterministic Codex/key-health handling for "is my Codex key
     live?" and "ping my Codex API" (real free probe via the new
     `codex_cloud.check_key` action, truthful when unconnected).
   - [x] Route "what connectors do I have?" to real connector catalog/status
     instead of the model.
   - [x] Route natural current-task questions to task state.
   - [x] Make `/v1/audio/message` return clean Blob-shaped errors when upload
     parsing is unavailable or malformed (form-parse failures and missing
     audio fields return error/face/speech payloads, not bare 4xx/500).
   - [x] Let capability/status/tool questions interrupt the pending-name flow.
   - [x] Keep autopilot from silently replacing the user's active task
     (preserve id/status before the autopilot capsule, restore the exact prior
     active/paused/blocked state on every loop end).
   - [x] Move memory/notes/task result rows out of `speech` and into
     `content` (also fixed repeat-dedup dropping contract fields).
   - [x] Add an AI manual-test logging checklist so future validation records
     response source, state fields, persisted state, and exact evidence.
   - [x] Scripted terminal regression runner + probe lanes
     (`scripts/terminal_shakeout.py`, `docs/validation/probes/`).
   - [x] Conversation core upgrade from the 2026-07-17 live-log failures:
     history now carries shown `content` to the model (no more "delete all"
     amnesia), real project delete/rename with server-owned yes/no
     confirmation and model grounding, `choice_list` numbered pick-lists for
     connectors and scope questions (terminal numbers + mobile scrollable
     rows), scope answers accept the project's actual name / "1"/"2" / bare
     "project", and `/connectors`+`/components` data moved out of `speech`
     into `content` (plan:
     `docs/plans/conversation-core-upgrade-plan-2026-07-17.md`).
12. Docs organization:
   - [x] Create `docs/plans/` for full AI-created plans and move the recovered
     mobile-first MVP plan there.
   - [x] Create `docs/users/maintainer/memory.md` for durable maintainer
     workflow memory.
   - [x] Rename the oversized save/version-history file to
     `docs/saves/current-handoff.md` and move older message-log rows into
     monthly archives under `docs/saves/archive/`.
   - [ ] Split this checklist into smaller milestone files per
     `docs/plans/docs-organization-plan-2026-07-07.md`.

## Next Sprint: Morning Briefing + Dev Project Flows (target ~2026-07-31)

Owner-set 2026-07-08: two show-off flows done by end of July. Full plan +
phased schedule: `docs/plans/morning-briefing-plan-2026-07-08.md` (this is the
detailed home; keep the boxes below as the tactical mirror). Flow 1 = a
scrollable morning briefing (weather/news/calendar) Blob brings you. Flow 2 =
enter the dev project, ask status/next, queue + schedule tasks, get a token-back
ping, and have Blob open a GitHub branch from the scheduled tasks. The two
flows share a spine: one scheduler + one card vocabulary.

1. Phase 1 — Keystone (Jul 8–14) — done 2026-07-09:
   - [x] Structured content block vocabulary in `server/ui/primitives.py`
     (`NewsCard`, `MeterBlock`, `StatBlock`, `Feed`/`Section`).
   - [x] `blocks` channel on `AssistantResponse` serialized in HTTP/WS, with
     string-`content` backward-compat and tests.
   - [x] Mobile renders the block channel as cards (first real client).
2. Phase 2 — Flow 1 demoable (Jul 15–21):
   - [x] Minimal user/project-set trigger, no hardcoded default time (shared
     scheduler seam; also powers Flow 2).
     - [x] User-owned scheduler spine: confirmed capture, durable records,
       API tick, claim-once jobs, and honest pending delivery.
     - [x] Read-only scheduled briefing action uses the same prepare/delivery
       seam, with no default time.
     - [x] Associate schedules with a project target during briefing/task
       integration.
   - [x] Keyless, connect-gated RSS news connector + service doc + model
     rank/dedup/summarize curation builder.
   - [x] Weather + calendar blocks in the briefing; source set derived from
     connected services globally or the live project's services + Overview.
     Persistent conversation-set specs remain deferred.
   - [x] Deterministic on-demand briefing turn proven through the terminal
     session harness; data stays in `blocks`, never `speech`.
3. Phase 3 — Flow 2 front half (Jul 22–28):
   - [x] Real multi-item task queue (add/list/complete/cancel) rendered as cards.
   - [x] Schedule tasks for later on the shared scheduler; fires deliver a due
     prompt and never execute work.
   - [x] Project status ("how's it going + next") as cards; truthful retained-
     runtime Codex dispatch stat (no quota-backed meter exists).
4. Phase 4 — Headline + polish (Jul 29–31):
   - [x] User-set token-back ping with confirm-before-persist and an honest
     banked-task prompt fallback; on-demand "what's banked" works without a
     schedule. OS push and real budget-signal detection remain out of scope.
   - [x] Task-due consent dispatches stored task/project context through the
     existing Codex gates; Codex proposed files flow into the approval-gated
     GitHub branch/PR request with zero connector activity before consent.
   - [ ] Both flows rehearsed end-to-end on a real mobile build.
5. Work order F — project-scoped keys/MCP
   (`docs/plans/project-scoped-connectors-plan-2026-07-14.md`):
   - [x] Phase 0 bug slice: exit-to-global phrases (intercepted before name
     capture), `project <name> add connector <x>` parse matches its help
     text, honest connect speech (no unbuilt isolation promise).
   - [x] Scope column on `user_connector_connections` (SQLite + Supabase
     0021, NULL = global; existing rows unchanged).
   - [x] Effective-scope execution gate: global ∪ active-project
     connections; project keys invisible elsewhere with truthful refusals;
     scheduled/queued fires use the captured project; grounding shows scope.
   - [x] Connect flows ask the scope question (never a silent default);
     MCP admit accepts an optional validated project scope.

## Milestone 1: Baseline Stabilization

Goal: make the current prototype understandable, runnable, and honest about
which brain is active.

- [x] Keep the project server-first, not an AI-agent wrapper.
- [x] Move canonical code into `server/`.
- [x] Add durable agent context in `AGENTS.md`.
- [x] Add structured personality docs and prompt rules.
- [x] Add a reasoning adapter boundary in `server/reasoning/`.
- [x] Add FastAPI health, session creation, and live WebSocket endpoints.
- [x] Add a terminal `/mode` command that explains provider routing.
- [x] Make terminal `/status` show face state plus the active brain.
- [x] Document offline, OpenAI hosted, and Ollama modes in `README.md`.
- [x] Define the zero-key local server path and optional-key policy.
- [x] Add a server doctor command for local DB, optional keys, and Supabase push readiness.
- [x] Add root monorepo scripts for server checks and mobile typecheck.
- [x] Add GitHub Actions split validation for server and mobile.
- [x] Add a minimal Next.js web SPA for account, pricing, subscription
  management, and idle Rive face.
- [x] Add web typecheck/build commands and CI validation.
- [x] Move the web SPA to pnpm while keeping mobile on npm.
- [x] Keep the web SPA to one account view with profile upload, subscription
  card, connector status, downloads, and a clear collapsed policy row.
- [x] Add a small web delete-account flow with email-code verification and a
  server-only Supabase Admin route.
- [x] Add Framer Motion transitions for email, code, and signed-in account shifts.
- [x] Add shared service-doc rules and first service docs.
- [x] Add Blob V1 goals and a lightweight Codex-to-Claude handoff save file for
  continuity.
- [x] Fall back to offline reasoning when hosted/local model output is unusable.
- [ ] Add request timeout handling with a friendly server-owned response.
- [ ] Add OpenAI provider HTTP failure tests.
- [x] Add provider-selection tests for `OPENAI_API_KEY` and `OLLAMA_MODEL`.
- [x] Install local Ollama on the fresh Ubuntu machine and pull small local
  models for no-token reasoning work, with `llama3.2:3b` as today's default.
- [x] Keep Ollama thinking/scratchpad output out of Blob's visible speech.
- [ ] Add a simple transcript/history view command for local testing.
- [ ] Install Supabase CLI locally before the first hosted DB push.
- [ ] Push Supabase migrations and seed changes to the hosted project when ready.
- [x] Clean up Stripe on web account deletion: the delete route cancels the
  subscription and deletes the Stripe customer before the auth user is
  removed (remaining paid time forfeited, no refund — stated in `/terms`,
  the purchase modal, and the delete form), idempotent when Stripe objects
  are already gone.
- [ ] Define remaining account deletion cleanup for connector grants, memory,
  notes, and audit retention.
- [x] Add the dormant-account purge job promised in `/terms`: the
  `/api/cron/purge-dormant` web route warns via Postmark template at ~11
  months lapsed and purges (Stripe teardown, then auth user) at 12 months
  with a 30-day minimum notice; rule in `lib/server/dormancy.ts`, state in
  `account_access.dormancy_warned_at` (migration 0018 + SQLite mirror).
  Owner steps before live (see `docs/services/postmark.md`): create the
  Postmark server/sender/template, set the four secrets, push migration
  0018, schedule the pg_cron job.

## Milestone 2: Durable Memory + Notes

Goal: make Blob remember useful facts/preferences and give it one low-risk tool
that proves connector execution without external auth.

- [x] Add `memory_items` to SQLite and Supabase migrations.
- [x] Add a memory repository with upsert, list, search, use tracking, and archive.
- [x] Wire runtime memory to the SQLite repository for local terminal sessions.
- [x] Keep memory retrieval small by injecting only relevant memory lines.
- [x] Add manual memory commands: `remember`, `memory`, `memory search`, and `forget memory`.
- [x] Add first auto-captured memories for repeated wording, project-framing preference, live news, and Ollama cloud.
- [x] Add one global user profile memory slot and ground model turns in it;
  `remember profile: ...` updates the profile instead of creating duplicates.
- [x] Add a real `notes` connector with create, search, list, append, and update actions.
- [x] Back runtime notes with memory notes so they can flow through the same durable path.
- [x] Add tests for durable memory, memory correction, and Notes connector actions.
- [ ] Add explicit memory consent language before syncing memory to hosted user accounts.
- [ ] Add semantic memory retrieval beyond keyword/relevance scoring.
- [ ] Add a small memory correction UI contract for future mobile/web clients.

## Milestone 3: Continuous Conversation Runtime

Goal: make Blob feel continuous instead of one-message-at-a-time.

- [x] Add live session events for wake, sleep, mic open/close, listening, and face-state changes.
- [x] Add server-owned turn manager for backchannels, ducking, and barge-in.
- [x] Add WebSocket events for `assistant.speech.started`, `assistant.speech.ended`, duck, cancel, transcript partial, and transcript final.
- [x] Add tests for natural interruption thresholds.
- [x] Add local live-session TTL and max-session pruning.
- [x] Document knockout as a mic-closed quiet pause that preserves visible content.
- [x] Document sleep as lifecycle-driven instead of a permanent button.
- [ ] Add production live-session hardening: signed session/user binding,
  exact origin allow-lists, connection attempt/active-session caps,
  heartbeat/idle timeout, stable WebSocket error codes, and bounded replay.
- [x] Add a first background work lane so Blob can acknowledge immediately,
  then expose queued/running/succeeded status and a final response while the
  client keeps the conversation surface alive.
- [x] Codify the conversation-only operator rule: Blob owns normal DB/state
  writes for projects, tasks, routines, memory, notes, and connector scope;
  users talk, approve, sign in, and provide keys rather than manually editing
  Blob's workspace.
- [ ] Add server-owned knockout presence events and response state.
- [ ] Add guarded sleep-transition handling so one live transcript word cannot end a session.
- [ ] Add API serialization tests for assistant responses and live events.
- [ ] Move live-session presence/state to Redis or Postgres before multi-worker deploys.
- [ ] Add realtime events for streamed speech/reasoning progress.
- [ ] Add a speech-to-text adapter for live audio chunks.
- [ ] Tune turn thresholds with real device audio.
- [ ] Add echo-cancellation guidance or adapter before production voice.

## Milestone 4: Mobile First Loop

Goal: connect the one-view mobile app to the server-owned live session.

- [x] Document the one-view mobile app direction.
- [x] Design the first Blob face-state set for mobile.
- [x] Add first asymmetric Blob face language with state variants, blinking, and speaking mouth movement.
- [x] Define mobile auth session check behavior.
- [x] Define wake-by-tap lock behavior.
- [x] Add first local TTS wake response and persistent listening-loop notes.
- [x] Define tap-to-wake and tap-to-knockout as the main mobile control.
- [x] Remove the permanent signed-in Sleep button from the mobile vision.
- [x] Define settings as Blob-summoned components instead of a settings page.
- [x] Keep a dedicated logout icon available independent of Blob speed/state.
- [x] Define privacy/legal/help as web-owned and Blob-summoned in the app.
- [x] Lock the mobile app direction to light mode only.
- [x] Reduce the mobile base palette to a small fixed set of colors.
- [x] Adopt Space Grotesk across mobile and web with native TTF and web WOFF2 assets.
- [x] Add an opt-in Rive face renderer boundary and face-state contract.
- [x] Remove the mobile SVG face fallback; missing Rive now renders blank space.
- [x] Document fresh-computer mobile, Rive, and EAS dev-build setup.
- [x] Wire React Native wake/listen/sleep state to the live WebSocket API.
- [x] Render the knocked-out face state with mic closed and content preserved.
- [x] Close the mic immediately on app background and sleep after about 15 minutes backgrounded.
- [x] Add the first mobile audio-turn loop: record an utterance, POST it to
  `/v1/audio/message`, speak Blob's reply, then reopen the mic.
- [x] Play server-generated ElevenLabs speech audio when available, with
  on-device `expo-speech` fallback.
- [ ] Render server-owned face state, caption, speech, transcript, and mic state.
- [ ] Create and export the first production Blob `.riv` artboard/state machine.
- [x] Send mobile TTS playback events as `assistant.speech.started` and `assistant.speech.ended`.
- [ ] Add wake-word audio capture only after tap-to-wake works well.

## Milestone 5: Connector Safety + Calendar

Goal: add more useful tools without letting model text bypass policy.

- [x] Document connector ground rules and autonomy levels.
- [x] Add connector admission checks for new app candidates.
- [x] Add a first read-only `web_search` connector.
- [x] Add first GitHub/Codex/MCP connector setup guidance.
- [x] Add server guard against fake connector/tool result claims.
- [x] Add central connector executor/policy gate for registered actions and approvals.
- [x] Require external connectors to be connected before execution.
- [x] Keep connector UI prompts connect-only; normal edits happen through conversation.
- [x] Document that external connectors must be directly reversible from the account surface.
- [x] Add one web account connector status row with a disconnect-all escape hatch.
- [x] Add server-owned ElevenLabs TTS for Blob's custom voice.
- [ ] Define connector permission levels.
- [ ] Define connector approval requirements.
- [x] Add connector execution result types.
- [x] Add a policy gate before connector actions currently executed by runtime.
- [x] Add activity events for connector reads and writes.
- [x] Add approval request objects for connector writes.
- [ ] Persist activity events and approval requests in SQLite/Postgres instead
  of keeping them only in the active runtime.
- [ ] Add idempotent external event records for provider callbacks, webhooks,
  scheduled connector fires, and remote tool events before any side effects.
- [ ] Add approval expiration, cancellation, and replay protection.
- [ ] Encrypt external connector tokens at rest before production OAuth.
- [ ] Add connector token refresh and revoke paths.
- [x] Store connector connection status in the DB during terminal/API flows.
- [x] Add explicit terminal/API connect and disconnect handlers backed by stored
  connector connection status.
- [x] Add API connector status, connect, and disconnect routes.
- [ ] Wire the web connector status row to DB-backed connection status and disconnect-all.
- [x] Add Google Calendar service doc with scopes, actions, approvals, and
  failure modes.
- [x] Scaffold Calendar as the second real connector after Notes.
- [x] Document the dynamic connector runtime direction so Blob does not grow one
  bespoke backend API per service.
- [x] Add source/provenance metadata for built-in, MCP, OpenAPI/discovery, and
  thin-adapter connectors onto the global connector catalog.
- [x] Add action schema and risk metadata onto the global connector action rows.
- [x] Store dynamic admission state on the global connector catalog before any
  dynamic source can run.
- [x] Dedupe dynamic connector candidates through the global connector catalog.
- [x] Add accepted, rejected, and pending status messages to global connector
  definitions and source provenance records.
- [x] Keep user-specific connector state in `user_connector_connections`, not in
  the global available connector catalog.
- [x] Add first-pass realness checks for connector docs URLs before accepting a
  dynamic connector candidate.
- [x] Add a dynamic connector listing command for the global catalog, statuses,
  source metadata, and action risk/schema metadata.
- [ ] Add production Google OAuth connect, refresh, and disconnect flow.
- [x] Add Calendar read command backed by the Google Calendar connector boundary.
- [x] Add Calendar create/update/delete commands backed by approval requests.
- [ ] Replace temporary `GOOGLE_CALENDAR_ACCESS_TOKEN` auth with stored connected-account auth.
- [ ] Rework Calendar onto a dynamic MCP or Google discovery-doc source instead
  of a permanent service-specific runtime path.
- [ ] Add Calendar natural-language date parsing with server-owned validation.
- [ ] Add Calendar conflict checks before approved writes.

## Milestone 6: ChatGPT / MCP Bridge

Goal: let Blob gain power from external AI/tool surfaces without becoming a
wrapper around them.

- [x] Decide that ChatGPT/MCP is a connector path, not Blob's core brain.
- [x] Document that models are replaceable reasoning adapters behind server policy.
- [x] Define MCP connector docs, scopes, actions, and approval rules.
- [x] Decide that the first bridge should be dynamic MCP/OpenAPI-style connector
  ingestion before more hand-written service APIs.
- [x] Prevent reasoning output from directly triggering connector execution:
  the model can only propose one fenced `blob-tool` call; the server parses,
  validates, and executes it through `ConnectorExecutor`.
- [ ] Add audit log objects for future security-sensitive bridge behavior.
- [x] Add first-pass MCP connector admission rules for local, remote, authenticated, and
  untrusted servers.
- [x] Add MCP candidate admission into the global connector catalog with source
  metadata and declared tools.
- [x] Add stdio MCP discovery for `initialize` and `tools/list`.
- [x] Normalize discovered MCP tool schemas into `connector_actions`.
- [x] Add MCP tool allowlists and per-tool approval requirements.
- [x] Route approved MCP tool calls through `ConnectorExecutor`.
- [ ] Add sandboxing rules for connector-provided code, files, and tool output.
- [ ] Add connector-result provenance so Blob can cite which MCP/API produced a
  result.

## Milestone 7: Autonomy + Routines

Goal: make Blob able to keep working over time without silently exceeding user
permission.

- [x] Define Blob as a general attention-preserving operator, with development
  as the first proving ground rather than the product boundary.
- [x] Add a dev-first autonomous agent workflow for Codex/Claude task packets,
  review prompts, validation, and handoff updates.
- [x] Add a durable task capsule model for one active objective with scope,
  status, next action, blocker, run log, and budget.
- [x] Add terminal commands to show, update, pause, and stop the current task
  capsule.
- [x] Add a command that drafts a bounded Codex/Claude task packet from the
  current objective and repo docs.
- [x] Define autonomy modes for discuss, read, draft, approved write, and
  delegated routine.
- [x] Decide on one cross-platform desktop shell under `apps/desktop`, starting
  Linux-first with React, Vite, Electron, and OS-specific adapters.
- [x] Inject the current task capsule into reasoning context so Blob can answer
  with the active objective in view.
- [x] Expose the current task capsule through `/v1/task` and `task.current`
  component serialization for future clients.
- [x] Scaffold the minimal `apps/desktop` Electron/Vite shell after the server
  task/component contract is stable enough to render.
- [x] Pivot the desktop shell to a transparent always-on-top draggable Rive face
  overlay instead of a dashboard.
- [x] Define the public one-command installer shape for Linux/macOS curl and
  Windows PowerShell.
- [ ] Add signed release artifacts and checksum verification behind the hosted
  desktop installer.
- [x] Add the first local worker boundary: typed Codex CLI, Claude CLI, and
  optional Ollama adapters behind path admission, subprocess timeouts,
  redacted evidence, explicit inspect/edit/execute modes, and persisted runs.
  Inspect is immediate, edit needs approval, and execute fails closed until a
  named bounded workflow allowlist exists.
- [x] Define and enforce all three owner deployment profiles: keyless local
  computer, Supabase/Postgres mobile cloud with the owner `admin` billing
  bypass, and token-protected SQLite self-hosted server. Cross-deployment state
  and project-file continuity remain a separate follow-up.
- [ ] Add durable task/routine records with owner, objective, scope, status,
  schedule, approval policy, and recent run log.
- [x] Add a scheduler worker for narrow local routines.
- [ ] Add budget and rate limits per routine and connector.
- [ ] Add user-visible "what are you doing / waiting on" activity summaries.
- [ ] Add stop/pause controls for any autonomous routine.
- [x] Make background/scheduled jobs claim-once and retryable with persisted
  `status`, `attempts`, `run_after`, and `last_error`.
- [ ] Add audit retention rules for connector reads, writes, approvals, and
  routine runs.
- [ ] Add prompt-injection handling for connector/tool results before MCP or web
  content can influence actions.

## Milestone 8: Real Doer Loop (talk -> shipped work)

Goal: make Blob actually *do* things from plain conversation, not just talk
about them. The headline path is talk-to-Blob -> Codex -> GitHub branch/PR ->
CI -> staging -> manual prod, with Blob keeping its own local brain.

- [x] Keep Blob's brain local (Ollama) and treat Codex Cloud as a delegated
  coding tool, not the reasoning provider.
- [x] Add the Codex do-loop: plain-language coding requests run through the
  `codex_cloud` connector (`ask_code` for answers, approval-gated `submit_task`
  for write-ish work).
- [x] Ground the model in the real connector catalog every turn so Blob neither
  denies a real connector nor invents fake ones or fake connect steps.
- [x] Split the response contract into `speech` (voice only) and `content`
  (voice-free data shown alongside).
- [x] Add a global keyless weather connector (Open-Meteo) with one-shot fetch.
- [x] Ask and store the user's name on first meeting; remember it durably and
  ground the model with it afterward.
- [ ] Roll the speech/content split through notes, calendar, and memory results.
- [ ] Render server-owned `content` in mobile, desktop, and web, not just
  terminal (mobile done 2026-07-07; desktop and web still open).
- [x] Add project-scoped vs global connectors with `[global]` / `[project:X]`
  context selection.
- [x] Add a GitHub connector that turns a Blob/Codex diff into a branch and PR
  (`read_repo` + approval-gated `open_pr`; files extracted from the latest
  Codex answer).
- [ ] Add a Project Agent Kit setup flow so Blob can make a user's coding repo
  ready for Codex/Claude work before substantial delegation
  (`docs/plans/project-agent-kit-plan-2026-07-07.md`).
  - [ ] Inspect the target repo and infer stack, validation commands, branch
    rules, protected paths, and existing agent docs without writing files.
  - [ ] Generate project-specific `AGENTS.md`, plan/save docs, checklist, and a
    stack-aware preflight script after explicit approval.
  - [ ] Route the setup through existing local-diff/commit/PR approval gates,
    never copying Blob-specific rules wholesale.
- [ ] Add lossless draft/autosave/recovery semantics to any editable
  Blob-summoned component before it holds substantial user work.
- [ ] Take the Blob -> Codex -> GitHub PR through CI to a staging deploy, with
  manual promotion to prod.
- [ ] Widen coding-intent detection (e.g. bare "build X") and add a goal router
  so non-Codex actions (image gen, search, email) have real backends.
- [ ] Serve cheap greetings/name-pings from the built-in pool instead of
  round-tripping the local model.
- [ ] Make approval UX mainstream-friendly instead of `/approve <id>`.
- [ ] Switch local storage from SQLite to Postgres (separate track).

## Milestone 9: Use Anything (Universal Connector Fabric)

Goal: adding a capability is a conversation, not a code change. A new service
goes from URL/grant to an approved first action with no bespoke server code.

Dynamic sources:

- [x] Expose approved MCP tool execution through the talk-driven general tool
  loop shared by terminal and API clients, not just direct executor tests;
  stdio `tools/call` preserves connection, policy, per-call approval, activity,
  result-content, and provenance gates.
- [ ] Add remote MCP transports (HTTP/SSE) behind the existing admission
  rules, including authenticated servers.
- [ ] Add OpenAPI/discovery-doc ingestion as the second dynamic connector
  source, normalized into the same global catalog.
- [ ] Rework Calendar onto a dynamic source (MCP or Google discovery doc)
  as proof that service-specific runtime paths can retire.
- [ ] Add a conversation-owned admission flow: Blob proposes a discovered
  candidate, the user approves, the catalog records who admitted it and why.

Auth and secrets:

- [ ] Build an OAuth broker (Google first): connect, stored grant, refresh,
  revoke, all server-owned.
- [ ] Encrypt all connector tokens at rest (extend the credential-salt path
  to every stored secret).
- [ ] Add scoped grants per connector (read-only vs write scopes recorded and
  enforced).
- [ ] Keep every key/grant entry in safe UI surfaces (mobile connector prompt
  first), never chat.

Safety rails (required before wide execution):

- [ ] Sandbox connector-provided code, files, and tool output.
- [x] Add prompt-injection handling so MCP/web content cannot steer actions:
  only the fresh model turn is parsed, tool result `content` never re-enters
  conversation history, and planted generic + fake-MCP `blob-tool` blocks are
  regression-tested as inert data.
- [ ] Enforce per-connector budgets and rate limits in `ConnectorExecutor`.
- [ ] Attach provenance to every result so Blob can cite which connector
  produced it.
- [ ] Persist activity events and approval requests to durable storage.
- [ ] Add approval expiration, cancellation, and replay protection.
- [ ] Apply private/no-store cache rules to account, connector, approval,
  signed-URL, and user-state responses; cache only versioned public assets for
  long lifetimes.

Scope:

- [x] Add project-scoped vs global connectors with `[global]` /
  `[project:X]` context selection.
- [ ] Add per-project connector autonomy levels (safe by default, tunable by
  talking to Blob).
- [ ] Add user/context-based connector relevance ranking so a huge catalog stays
  quiet until current project, task, memory, or repeated choices point to a
  likely service.

Self-building pipeline (see roadmap Phase 7):

- [ ] Add a research step: when a user wants an unavailable service, Blob
  finds real API/MCP/OpenAPI docs and drafts a candidate into the global
  catalog instead of just reporting the gap.
- [ ] Add a reviewer-AI gate, separate from Blob's brain, that audits
  candidates (docs realness, action sanity, risk tier) and
  approves/rejects on top of — never instead of — the deterministic
  admission checks.
- [ ] Share approved connectors through the global catalog so one user's
  request grows capability for everyone.
- [ ] Feed usage results (failures, successes) back into connector
  definitions and policies.

Done when: a brand-new MCP or OpenAPI service reaches an approved first
action in one conversation, with policy, approval, provenance, and audit all
applied and no new server code written.

## Milestone 10: Help With Anything (Goal Router + Background Operator)

Goal: any plain-language goal gets real work or a truthful gap report.

Routing:

- [ ] Build the universal goal router: every intent maps to a real backend, a
  clarifying question, or an honest "can't yet — connect X".
- [ ] Widen coding-intent detection (bare "build X") as the router's first
  proving case.
- [ ] Add the connector-gap reply: name the missing capability and offer the
  real connect step instead of narrating fake help.
- [ ] Route at least three non-code domains end to end (e.g. search+summarize,
  calendar draft, email draft) through the same policy path.

Multi-step work:

- [ ] Compose multi-step plans across connectors: read -> draft -> approve ->
  write, with each step visible.
- [x] Add durable conversational queued task records that survive restarts,
  support project scope, and link to confirmed schedules.
- [x] Let a drained task-due prompt resume stored queue work only after an
  explicit yes, through the existing Codex connection and approval gates; the
  fire itself never executes and a decline leaves the row queued.
- [ ] Grow the background work lane so execution can resume autonomously from
  stored queue state; current due follow-through is conversational and
  consent-gated.
- [ ] Add scheduled routines that run from records with owner, schedule,
  approval policy, and run log.
- [ ] Add proactive follow-ups when watched work changes state ("your PR went
  green").
- [ ] Add budget and rate limits per routine.
- [ ] Add per-connector token-budget records (window kind, `reset_at`
  estimate, learned-from) fed by real signals only: 429s, rate-limit
  headers, user-stated plans (`docs/product/token-aware-delegation.md`).
- [ ] Add the reset-aware dispatcher: banked work orders × available service
  budget → existing delegation paths, one activity row per dispatch, no
  speculative token spending.
- [x] Add delegation adapters for owner-machine coding workers (`codex exec`,
  Claude CLI, optional Ollama wrapper) behind a dedicated local-worker policy
  boundary with explicit selection, allowlisted roots, approval gates, and
  durable run evidence. This is intentionally separate from connector
  credentials and remote connector execution.
- [ ] Prove the loop: bank two coding tasks in the evening, Blob spends the
  overnight Codex reset, truthful morning summary from the activity log.

Trust surface:

- [ ] Make approval UX mainstream: voice-friendly yes/no moments with clear
  stakes, not `/approve <id>`.
- [ ] Keep "what are you doing / what are you waiting on" answerable at any
  moment from server state.
- [ ] Add stop/pause for any background task or routine by just saying so.
- [ ] Require a server result before Blob claims any work happened (extend the
  existing truthfulness guard to background lanes).

Done when: a goal in any connected domain goes from one spoken sentence to
finished background work plus an honest report — and a goal in an unconnected
domain gets a truthful gap answer with a connect offer.

## Milestone 11: Anywhere (Surfaces + Scale)

Goal: the same companion everywhere the user is, ready for more users than one.

- [ ] Switch primary storage from SQLite to Postgres.
- [ ] Move live-session presence/state to Redis or Postgres for multi-worker
  deploys.
- [ ] Render the full response contract (content, work runs, approvals,
  activity) on mobile, desktop, and web — not just terminal.
- [ ] Ship the production full-body slime `.riv` with the complete state
  contract.
- [ ] Polish the ElevenLabs voice path: latency, interruption, barge-in with
  real device audio.
- [ ] Add hosted deployment with observability and audit retention.
- [x] Wire billing/entitlements to real accounts: Stripe SetupIntent +
  subscription checkout, Customer Portal, and webhook now write
  `profiles.subscription_status` (see `docs/services/stripe.md`). Remaining:
  set real Stripe keys/price id, verify webhook delivery against a live
  endpoint, and decide on 3DS/SCA handling for the initial subscribe call.
- [x] Enforce the 3-day free trial + role access in the database: new
  `account_access(role, trial_started_at, trial_ends_at)` table (Supabase
  0014/0016 + SQLite) and the
  `public.is_entitled(uid)` rule function (Supabase 0015) as the single source
  of truth. Hardened 2026-07-10: the three days start at first verified email,
  authenticated entitlement failures fail closed, every mobile work/voice/live
  route is gated, and Android renders a sleeping subscription-required card
  with mic/composer disabled and no unapproved outside-payment steering. See
  `docs/plans/trial-access-gate-plan-2026-07-09.md`. Follow-ups: full physical
  RLS enforcement (server connects under the user's role); unify the duplicated
  3-day trial length across web display config and the migration; a DB-backed
  integration test for the SQL rule; owner push of 0016 + live expiry and paid-
  recovery rehearsal.
- [ ] Validate the full loop end to end on terminal, API, mobile, and web with
  one shared account.

Done when: one account gives one continuous Blob across phone, desktop,
terminal, and web, and a stranger can sign up, connect a service, and get
real help the same day.

## Milestone 12: Autopilot (Supervised Autonomy)

Goal: the owner says "keep improving yourself while I'm away", leaves, and
returns to a truthful teammate report — commits on `dev`, activity log, next
plan — with nothing on the never-touch list touched.
`docs/product/autopilot.md` is the safety and behavior source of truth.

Spec and rails:

- [x] Write `docs/product/autopilot.md`: loop, ownership model, hard
  never-touch list, standing permissions, branch rules.
- [x] Enforce the never-touch list in code, not just prompts: protected
  paths (`.env*`, `AGENTS.md`, secrets, migrations, deploy/billing/auth
  config) rejected by the autopilot executor before any agent write.
- [x] Add a standing-permission registry (server-owned, per owner): push,
  draft PRs, and future grants stored and checked, never assumed.
- [x] Owner-scoping: the loop start and away summary refuse a non-owner when
  `BLOB_AUTOPILOT_OWNER_USER_ID` is configured; standing grants are owner-only
  and confirmed over conversation (Phase E, 2026-07-08). Still open: scoping
  actions to explicitly connected repos/workspaces (arrives with the live
  delegate action).

The loop:

- [x] Durable backlog: Blob derives and prioritizes candidate tasks from
  the checklist, roadmap, saves, product docs, user requests, bug reports,
  and its own observations.
- [x] Task chooser that records the task and the reason it was chosen.
- [x] Delegation adapter: hand a bounded task packet to a Claude/Codex-style
  coding agent and collect the diff/result (grow from `/task packet`). Loop →
  executor wired 2026-07-08 (`run_autopilot_cycles`); runs when an executor is
  attached (`BLOB_AUTOPILOT_CODEX_CMD`). Output-only "return files as fenced
  blocks" mode for the broken-bubblewrap machine is still open.
- [x] Validation gate: unittest, typecheck, build, and repo checks must pass
  before commit; failures loop back or block with a truthful report. (Executor
  runs the check command and reverts on red; the loop stops without thrash.)
- [x] Reviewer pass: one strict review-only reasoning call sees the full staged
  diff after checks and before commit; malformed/partial/reject verdicts fail
  closed, revert, and keep reasons in the activity row. The protected-path
  guard runs first. V1 has no automatic fix/retry loop (Phase D, 2026-07-14).
- [x] Commit step: clear messages, `dev`-only guard, never force/rewrite.
  (Executor branch guard + git denylist; local `dev` commit only.)
- [x] Activity log records per task: task, reason, files changed, checks
  run, review result, commit hash, push/PR link, next planned task —
  persisted, not in-memory.
- [x] "What happened while I was away" conversation summary generated from
  the activity log.
- [x] Start/stop by conversation: "keep improving yourself" immediately
  acknowledges an executor-backed background work run; "stop"/"pause" lets an
  in-flight cycle finish but prevents the next dispatch, and blocked/failed
  states report truthfully through the work run.

Done when: a full away-session produces N completed tasks on `dev` with
passing checks, an honest activity log, zero never-touch violations, and a
readable teammate summary on return.

## Standing Hygiene

- [ ] Keep `docs/saves/current-handoff.md` updated after meaningful work sessions
  and periodically archive older rows so Codex-to-Claude handoff stays cheap.
- [ ] Keep `docs/product/blob-v1-goals.md` aligned with roadmap changes.
- [ ] Keep `AGENTS.md` updated when architecture or commands change.
- [ ] Keep `README.md` focused on running and understanding the project.
- [ ] Keep personality decisions in `docs/personality/blob.md`.
- [ ] Keep architecture decisions in `docs/architecture/server-first.md`.
