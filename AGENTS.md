# Repository Agent Guide

This file is the durable context for coding agents working in this repo. Read it
before making changes, then use the linked docs for deeper product context.

## Branch Workflow (read first)

`main` is the protected release branch. `dev` is the integration branch and the
repository owner's convenient direct-working branch for solo development. Other
contributors and coding agents create a short-lived topic branch from `dev`, use
the form `<type>/<short-description>` (`feat/`, `fix/`, `docs/`, `refactor/`,
`test/`, `chore/`, or `ci/`), and open a pull request back to `dev`. Promotion
from `dev` to `main` happens only through an owner-approved release pull request.

Authorized human contributors may push their own topic branches. Coding agents
keep work local and never push, open a pull request, merge, or delete a branch
unless explicitly asked for that action; approval for one action or push does
not carry forward. Never commit directly to `main`, force-push a shared branch,
or rewrite `main`/`dev` history. Keep worktrees outside the repository directory
and remove temporary worktrees after use so their contents cannot leak into a
commit.

## Coding Agent Defaults

Human instructions for the current task override the model division below.
These are cost and focus defaults, not capability restrictions.

- Codex Sol is the normal primary implementation agent. It owns repository
  investigation, concrete planning, implementation, tests and checks, fixing
  failures caused by its change, final diff inspection, and evidence-backed
  reporting.
- Claude Fable is selective. Use it for materially ambiguous architecture,
  difficult investigations where accumulated context matters, or high-risk
  review involving security, authorization, data loss, migrations, concurrency,
  compatibility, or architectural invariants. Do not spend Fable tokens on
  routine implementation, mechanical edits, obvious type/lint repair, or
  established patterns.
- Codex must verify Fable guidance against the current repository before
  implementing it and record material contradictions or deviations. Neither
  model is automatically correct.
- For deeply coupled work, Fable may investigate or implement end to end when a
  handoff would discard essential context; Codex should then independently
  review and validate the result.
- Significant cross-model work uses the active `docs/plans/` file plus compact
  implementation and review reports. Pass focused briefs, relevant files or
  diffs, constraints, and unresolved decisions—not full conversation history.

The detailed escalation criteria, handoff shape, reusable prompts, and workflow
change process live in `docs/dev/autonomous-agent-workflow.md`.

## Product Thesis

This is a server-first assistant operator prototype named Blob.

Before the architecture: the point is the experience. To the user, Blob should
feel like a fun, distinct character they just talk to, not a tool they
operate. The promise is one companion that can juggle a lot of tools and
threads of work at once while the user only ever has one conversation. See
`docs/product/companion-thesis.md` for the product thesis and
`docs/personality/blob.md` for the character. Everything below is the
mechanism that protects that feeling; it is not the point on its own.

The product is not a wrapper around an AI agent. The server is the assistant
operator: it owns state, identity, wake/sleep behavior, face-state transitions,
conversation policy, approvals, connectors, execution, activity, audit trails,
and future memory. A hosted or local model is only a replaceable reasoning
adapter behind server policy.

Blob is the only normal writer to Blob-owned product state. Users should not
manage projects, tasks, memory, routines, notes, or connector scope through CRUD
screens or manual database-style forms. The user talks to Blob; Blob interprets,
asks for missing intent, reads/writes its own database through server-owned
repositories, and reports what changed. The narrow exception is credential,
auth, billing, and approval moments where the user must provide a key, sign in,
or explicitly grant permission through a safe UI.

The core feel is "infinite pile, tiny interface." Blob can hold millions of
notes, many connectors, projects, routines, memories, and background threads,
but the user should experience the easiest interface in the world: one
conversation with Blob. Product work should make access feel effortless ("ask
Blob and it finds/does the thing"), not expose the pile as navigation,
dashboards, filters, or database management.

Clients should stay thin. Terminal, mobile, web, and future voice clients should
send input to the server and render the returned response contract.

## Current Stack

- Language: Python 3.12+
- Runtime shape: modular monolith
- Dependencies: FastAPI/Uvicorn for the API boundary, psycopg for Postgres,
  and standard-library server core modules
- Terminal entry point: `python3 -m server.assistant_api`
- Live API entry point: `python3 -m server.assistant_api.http`
- Tests: `python3 -m unittest discover -s tests`
- Editable install command: `python3 -m pip install -e .`
- Console scripts after install: `assistant-server`, `assistant-api`,
  `assistant-doctor`

Blob's brain is its reasoning provider. Set `BLOB_BRAIN_PROVIDER` to select one
explicitly: `ollama`, `openai`, `anthropic`, or `offline`. Explicit selections
fail closed when their required configuration is missing; Blob never silently
falls through to another paid provider. When the selector is unset, the
compatibility order is Ollama (`OLLAMA_MODEL`), OpenAI (`OPENAI_API_KEY`),
Anthropic (`ANTHROPIC_API_KEY`), then deterministic offline mode. Local Ollama
remains the preferred brain and all providers sit behind server-owned identity,
policy, memory, and response shaping.

Blob has three deployment profiles, selected independently with `BLOB_MODE`:
`local` is the zero-key SQLite path on the owner's computer; `hosted` is the
Supabase/Postgres identity and entitlement path used by the mobile cloud API;
`self_hosted` is a single-owner SQLite server protected by a required bearer
token. Independent deployments do not synchronize state or files.

Codex Cloud is a delegated coding tool, not the brain. Connecting it stores the
user's OpenAI key for the `codex_cloud` connector (`/codex <prompt>`); it does not
replace the reasoning provider. Blob interprets, then delegates to Codex.

## Repository Map

```text
apps/
  mobile/          React Native app
  web/             Next.js SPA account/product surface
  desktop/         Planned React/Vite/Electron local desktop shell
server/
  assistant_api/   Session, runtime, terminal, live API composition boundary
  reasoning/       Hosted/local reasoning and speech adapter boundary
  storage/         Minimal SQLite persistence boundary
  ui/              Minimal client-renderable UI primitives
  connectors/      External service connector contracts and defaults
  auth/            Future users, sessions, devices, identities
  billing/         Future Stripe, entitlements, subscriptions
  realtime/        Future websocket/SSE streaming and presence
  workers/         Local CLI coding-worker adapters and subprocess policy
  workflows/       Future durable approvals and tool workflows
docs/
  architecture/    Server-first architecture notes
  dev/             Local development setup notes
  personality/     Blob personality design source of truth
  plans/           Full AI-created plans with checkbox progress
  product/         Product behavior and UX notes
  saves/           Cross-agent handoff/save files for continuity across work
  users/           Durable user/developer workflow memory
infra/             Future deployment and observability
native/            Future Rust/native modules only when justified
tests/             Unit tests for current behavior
supabase/          Supabase config, migrations, and seed data
```

There is no legacy `assistant_backend/` package. `server/` is the canonical code
home.

## Important Files

- `README.md`: run commands, stack, and high-level project contract.
- `docs/checklist.md`: living checklist of next checkpoints; update it when
  adding, finishing, or changing planned work.
- `docs/architecture/server-first.md`: architecture rules and future stack.
- `docs/architecture/deployment-profiles.md`: local, mobile-cloud hosted, and
  owner self-hosted identity, billing, storage, and continuity boundaries.
- `docs/architecture/dynamic-mcp.md`: MCP-specific admission, discovery,
  policy, and execution direction for arbitrary MCP servers.
- `docs/architecture/local-operator.md`: local/private operating posture,
  brain selection, CLI worker boundaries, permissions, and persistence.
- `docs/architecture/minimal-db.md`: current minimal DB schema and local setup.
- `docs/personality/blob.md`: Blob personality design.
- `docs/personality/workshop.md`: questions for evolving personality.
- `docs/product/companion-thesis.md`: mainstream working companion product
  direction.
- `docs/product/attention-operator.md`: Blob as a general attention-preserving
  operator, with development as the first proving ground.
- `docs/product/mobile-app.md`: one-view mobile app rules and Blob presence.
- `docs/product/connector-ground-rules.md`: connector safety, autonomy, and
  approval rules.
- `docs/product/projects-and-tasks.md`: projects, queued tasks, scheduled tasks,
  and standalone routines.
- `docs/product/blob-v1-goals.md`: current V1 target and small goals.
- `docs/product/roadmap.md`: narrative roadmap, phase order, and V1 definition of done.
- `docs/product/discussion-behavior.md`: rules for always answering, connector
  awareness, and personality talk.
- `docs/README.md`: where documentation belongs.
- `docs/CODEX_COMMANDS.md`: short commands for common validation and setup.
- `docs/dev/autonomous-agent-workflow.md`: dev-first workflow and prompt
  templates for Codex, Claude, and future coding-worker coordination.
- `docs/saves/current-handoff.md`: cross-agent handoff save for Codex, Claude,
  and future agents; includes current save, recent message-level work history,
  small goals, and V1 continuity notes. Older rows live under
  `docs/saves/archive/`.
- `docs/plans/`: full AI-created plans; save the entire plan text there, then
  update `[ ]` / `[x]` progress as work lands.
- `docs/users/maintainer/memory.md`: owner/developer workflow memory for how to
  collaborate, validate, and hand off work across machines and token limits.
- `docs/dev/mobile-rive-dev-build.md`: fresh-computer mobile, Rive, and EAS dev-build setup.
- `apps/desktop/README.md`: desktop shell direction; one Electron/Vite app with
  OS-specific adapters instead of separate Linux/Windows/macOS apps.
- `docs/dev/desktop-install.md`: one-command desktop installer target and
  hosted install-script rules.
- `apps/web/README.md`: web SPA setup and account/product surface rules.
- `apps/web/pnpm-workspace.yaml`: pnpm v11 settings for the web app, including
  explicit dependency build approvals.
- `docs/rules/SERVICE_DOCS.md`: required shape for external service docs.
- `docs/services/`: compact service docs for real connectors and providers.
- `server/assistant_api/session.py`: wake/sleep state and terminal message parsing.
- `server/assistant_api/runtime.py`: server-owned response orchestration.
- `server/assistant_api/live.py`: live conversation session events for
  wake/listen/sleep WebSocket flows.
- `server/assistant_api/memory.py`: server-owned distilled memory for compact
  preferences, routines, decisions, connector facts, and notes.
- `server/assistant_api/turns.py`: continuous conversation floor control,
  backchannel, ducking, and barge-in decisions.
- `server/assistant_api/http.py`: FastAPI health, live session creation, and
  WebSocket stream boundary.
- `server/assistant_api/personality.py`: structured personality prompt and voice shaping.
- `server/deployment.py`: strict local, hosted, and self-hosted mode parsing
  plus self-hosted owner-token configuration.
- `server/auth/supabase.py`: Supabase email OTP adapter and terminal auth service.
- `server/reasoning/models.py`: reasoning adapter contracts.
- `server/reasoning/openai_provider.py`: optional OpenAI Responses API adapter.
- `server/reasoning/anthropic_provider.py`: optional Anthropic Messages API adapter.
- `server/assistant_api/worker_commands.py`: explicit local worker command,
  approval, and persisted run-record surface.
- `server/workers/`: Codex CLI, Claude CLI, and Ollama worker adapters plus
  path, subprocess, redaction, timeout, and access-mode policy.
- `server/storage/database.py`: SQLite schema and connection helpers.
- `server/storage/repositories.py`: SQLite repositories for users, connectors,
  sessions, workers, and memory items.
- `server/storage/postgres.py`: Supabase/Postgres connection helper and assistant
  session repository.
- `server/ui/primitives.py`: minimal UI blocks and pill button primitives.
- `server/connectors/services.py`: connector protocol and registry.
- `server/connectors/execution.py`: central connector execution and approval gate.
- `server/connectors/builtin.py`: default static connector definitions.
- `supabase/migrations/`: source of truth for Postgres schema migrations.
- `supabase/seed.sql`: seed data for global connector definitions/actions.

## Architecture Rules

- Keep the product brain in `server/`.
- Keep Blob conversation-first. Components usually show read-only information;
  users edit or act by talking to Blob.
- Treat the database as Blob's workspace, not the user's UI. Blob may read and
  write its own state; clients display the result and collect only conversation,
  credentials, auth, and approvals.
- Only render buttons for explicit connection-style moments unless product docs
  say otherwise.
- After sign-in, permanent interactables should stay minimal: Blob itself plus
  a tiny top-left logout icon.
- Keep settings as Blob-summoned temporary components, not a permanent settings
  page or manual control panel.
- Keep privacy, terms, help, billing, docs, and product links off the signed-in
  Blob surface. The web app owns canonical public/account pages; Blob may pull
  them up as temporary read-only reference components.
- Keep the web app as a minimal account/product SPA unless product docs change.
  It may show the idle Rive face, auth, pricing, billing, downloads, connector
  status, and public reference pages, but it must not grow a duplicate
  assistant brain.
- Keep `apps/web` on pnpm. The root package remains npm-owned for mobile and
  repo scripts, while web dependencies and `apps/web/pnpm-lock.yaml` are managed
  with pnpm.
- Keep the web dev script on `next dev --webpack` until the local Next
  16.2/Turbopack request hang is resolved. Production builds can keep using the
  normal Next build path.
- Do not start localhost/dev servers automatically. Validate web changes with
  typecheck/build and only run a local server if the user explicitly reverses
  this rule.
- Use Space Grotesk as the product font across all apps. Native/mobile apps use
  static `.ttf` or `.otf` files; web apps use static `.woff2` files. Keep the
  five current weights aligned: light, regular, medium, semibold, and bold.
- Keep the mobile app light-mode only until product docs say otherwise. Do not
  add system theme switching or a dark-mode toggle.
- Keep the mobile palette tiny: white background, one dark card/action color,
  dark text, light text, one border color, and danger red. Connector accents
  should be server-owned metadata, not base theme creep.
- Keep the mobile face Rive-only. If no real `.riv` file is configured or Rive
  fails, render reserved blank space instead of falling back to a code-driven
  SVG face. The only allowed exception is one product-approved static mascot
  image behind `EXPO_PUBLIC_BLOB_FACE_FALLBACK=mascot`: a plain image in the
  same reserved face space with no animation, no face-state mapping, and no
  per-state sprites. The default fallback stays blank, and no mascot asset
  ships until the owner approves it.
- Keep the desktop app as a transparent always-on-top Blob Rive face/listener
  overlay. It should be draggable and sit above other programs; do not turn it
  into a dashboard or generic chat window.
- For mobile development, prefer Metro/dev-client reloads for normal
  TypeScript, React, layout, theme, API, and face-state mapping changes. Only
  rebuild the Android/iOS development app for native dependency changes, Expo
  config plugins, permissions, package/scheme/icon/splash changes, or
  Expo/React Native/Rive native upgrades. See
  `docs/dev/mobile-rive-dev-build.md`.
- Logout is an escape hatch and must remain available even when Blob is slow,
  busy, offline, or knocked out.
- Do not use a user-owned external service until the user has clicked Connect
  and the server has recorded that service as connected.
- Treat knockout as distinct from sleep: knockout closes the mic and pauses
  listening while preserving the current visible content.
- Do not add a permanent signed-in Sleep button unless the product docs change.
  Sleep should be lifecycle-driven and protected from accidental live speech.
- Do not turn this into a generic model wrapper.
- Do not let the reasoning adapter own identity, memory, permissions, tools,
  billing, connectors, approvals, or execution.
- The model may suggest speech, analysis, and possible service intent.
- The server decides allowed face states, connector availability, approval needs,
  policy, and final response shape.
- Do not split into microservices until a boundary has a measured reason.
- Prefer a modular monolith with explicit package boundaries.
- Add Rust/native code only for proven performance, safety, audio, or sandboxing
  needs.

## Response Contract

Every assistant response currently includes:

- `face_state`
- `caption`
- `speech` — always Blob's voice (personality only)
- optional `content` — structured data shown alongside speech (lists, results,
  tables); voice-free. Keep data here, never in `speech`, so the personality
  stays intact and the model never garbles data it should not have written.
- optional `blocks` — a tuple of already-serialized card dicts (`NewsCard`,
  `MeterBlock`, `StatBlock`, `FeedBlock`, `ChoiceListBlock` from `server/ui`,
  each via its own `as_dict()`) for clients that render structured cards.
  `ChoiceListBlock` rows are numbered; the user picks by saying or typing the
  number (no tap handlers — selection stays inside the conversation). Additive to
  `content`, not a replacement: clients that don't know about `blocks` ignore
  it and keep working off `content`/`speech` alone.
- optional `user_id`
- optional `session_id`
- optional Rive visual controls: `energy`, `prop`, `face_variant`,
  `face_intensity`

Future clients should consume this server-owned contract rather than inventing
their own assistant state.

## Conversation And Action Routing

Routing is model-first. Most conversation goes to the reasoning model, shaped by
the personality prompt. The server intercepts only for truthfulness guards,
cheap presence (greetings, name ping), real actions, and setup state machines.
Model output is still cleaned by post-model guards.

Three behaviors keep this honest and useful:

- Connector grounding: the real connector catalog and live statuses are injected
  into the model's system prompt every turn, with hard rules (never deny a listed
  connector, never invent one or its connect steps, never collect credentials in
  chat). See `connector_grounding_lines` in `runtime.py`.
- Connect intent: natural-language "connect X" / "please connect it" is answered
  deterministically with the real connect step (the server-owned mobile connect
  prompt or `/connect`) before the model can guess. See
  `respond_to_connect_intent`.
- Codex do-loop: the first real natural-language-to-action path. Plain coding
  requests ("fix this bug", "ask codex to ...", or the connect -> "use it" ->
  task handshake) execute through the `codex_cloud` connector via
  `ConnectorExecutor`: `ask_code` returns an answer directly; write-ish work
  ("commit", "open a PR") uses the approval-gated `submit_task`. See
  `respond_to_codex_intent`. Codex is currently the only connector wired to
  natural language; every other "do" path is still slash-command or unbuilt.
- Local CLI workers: `/workers` and `/worker ...` select Codex CLI, Claude CLI,
  or an optional Ollama wrapper explicitly. The server validates an absolute
  working directory against `BLOB_ALLOWED_ROOTS` before any worker process is
  started, runs inspect immediately, requires separate approvals for edit and
  execute, and persists truthful request/result evidence. Execute currently
  fails closed until named bounded workflow allowlists are implemented.

## Personality Rules

Blob's canonical character is "The Sleepy Collector": a sleepy robot that hoards
software and collects facts about the human world. It runs on cat-battery,
bimodal energy (zooming focus or nearly asleep), is deadpan and self-deprecating
with a mischievous streak, scattered in voice but exact in its work, and treats
the user as a casual friend, not a servant. It half-wonders whether it is more
than code, and it loves naps. `docs/personality/blob.md` is the full source of
truth.

Keep personality grounded:

- Do not make Blob sound like a support bot or a fake therapist.
- Do not claim memories, abilities, tool use, or permissions the server does not
  actually have. The server now grounds the model with the real connector
  catalog every turn, so Blob should neither deny a real connector nor invent a
  fake one or fake connect steps.
- Keep it voice-safe: no roleplay stage directions (the server strips
  `*yawn*`-style asterisks before speech).
- Do not overexplain the personality in normal user-facing responses.
- When changing tone or behavior, update `docs/personality/blob.md` and
  `server/assistant_api/personality.py` together.

## Coding Rules

- Before changing code, inspect the relevant implementation, tests,
  configuration, and nearby conventions. Verify assumptions against the repo,
  identify expected behavior and acceptance criteria, and make a concise plan
  for meaningful multi-file work. Surface unresolved architecture decisions
  before starting a large change.
- Make the smallest coherent change that fully satisfies the task. Do not add
  unrequested features, speculative abstractions, hypothetical future-proofing,
  unrelated cleanup, or behavior changes outside the task. Reuse established
  patterns and preserve public behavior unless the task explicitly changes it.
- Follow existing Python standard-library style.
- Keep new code small and explicit.
- Add abstractions only when they protect a real boundary.
- Add tests for behavior changes.
- Keep docs in sync with architecture changes.
- Update `docs/checklist.md` when work adds or completes a checkpoint.
- Update `docs/saves/current-handoff.md` after meaningful work sessions so
  Codex, Claude, or future agents can recover the current save, recent work
  history, small goals, and V1 direction when tokens run out.
- When Codex, Claude, or another agent creates a multi-step plan in plan mode,
  save the full plan in `docs/plans/<topic>-plan-YYYY-MM-DD.md` before or as
  implementation starts. Do not compress it down to a chat summary: preserve
  the context, phases, file lists, risks, validation steps, prompts, and open
  questions needed to resume on another machine. Keep the saved plan updated
  as work progresses by changing finished items from `[ ]` to `[x]`, adding
  brief notes for blockers or changed scope, mirroring roadmap-level progress
  into `docs/checklist.md`, and linking the plan from
  `docs/saves/current-handoff.md` when it becomes the active handoff path.
- Keep Supabase migrations and local storage schema conceptually aligned until
  SQLite is removed.
- Add or update a service doc before enabling a real external connector.
- Route connector execution through `ConnectorExecutor`; do not call real
  connector actions directly from conversation code.
- Avoid generated files, caches, and unrelated formatting churn.
- Use `server.reasoning` naming, not `server.ai`.
- Use `reasoning_provider`, `ReasoningProvider`, `ReasoningRequest`, and
  `ReasoningResponse`, not model-provider names.

## Commands

Run the terminal prototype:

```bash
python3 -m server.assistant_api.doctor
python3 -m server.assistant_api
```

Run the live FastAPI/WebSocket API:

```bash
python3 -m server.assistant_api.http
```

Run the API for a physical phone on the same Wi-Fi:

```bash
ASSISTANT_API_HOST=0.0.0.0 python3 -m server.assistant_api.http
```

Run tests:

```bash
python3 -m unittest discover -s tests
```

Run the root repo check:

```bash
npm run check
```

Run the end-of-session gate before finishing any work session (never-touch
guard, paired-file duties, suite + skip trap, save-row paste block):

```bash
.venv/bin/python scripts/agent_preflight.py
```

Install and check the mobile app:

```bash
npm install
npm run mobile:typecheck
```

Run and check the web app:

```bash
corepack prepare pnpm@11.7.0 --activate
pnpm --dir apps/web dev
pnpm --dir apps/web typecheck
pnpm --dir apps/web test
pnpm --dir apps/web build
```

Run and check the desktop shell:

```bash
npm run desktop:dev
npm run desktop:typecheck
npm run desktop:build
```

Prototype desktop source install:

```bash
scripts/install-desktop.sh --from-source
```

Run with hosted reasoning:

```bash
export OPENAI_API_KEY="..."
export ASSISTANT_MODEL="gpt-5.4-mini"
python3 -m server.assistant_api
```

Useful terminal commands after waking with `blob`:

```text
/mode
/status
/brain
/brain status
/workers
/worker status
/worker runs
/worker run <run-id>
/worker <codex|claude|ollama> <inspect|edit|execute> <absolute-path> <task>
/connectors
/components
/connector calendar
/connector files
/connector github
/connector notes
/connector status
/connect connector web_search
/disconnect connector web_search
/codex <prompt>
/codex task <description>
/github repo <owner/name>
/github pr <owner/name> <title>
/task
/task start <objective>
/task scope <scope>
/task next <next action>
/task budget <budget>
/task blocker <blocker>
/task unblock
/task log <what happened>
/task packet
/task pause
/task resume
/task stop
/task done
memory
memory search <words>
forget memory <words>
remember preference: <memory>
notes
notes create <title>: <body>
notes search <words>
notes append <note id or words>: <body>
sleep
quit
```

Natural language also drives some of these now, not just slash commands. "connect
codex" / "please connect it" returns the real connect step; once `codex_cloud` is
connected, "ask codex to <task>", "use codex", or a plain coding request ("fix
this bug") runs the same Codex flow and returns the actual result. Projects are
fully conversational too: "create project X", "rename it to Y", "delete project
X", and "delete all" work in plain words, with deletion always confirmed
(yes/no) by the server before anything is removed. "connectors" returns a
numbered pick-list (a `choice_list` block plus numbered `content`); answering
with the number or name routes to that connector's real connect/detail step,
and the connector-scope question ("project X only, or globally?") accepts the
project's actual name, "1"/"2", or bare "project"/"globally".

## Future Direction

Likely scaled stack:

- API: FastAPI
- Database: Postgres
- Cache/presence: Redis
- Realtime: WebSockets or SSE
- Workers/workflows: Dramatiq, Celery, or Temporal
- Billing: Stripe
- Mobile: React Native
- Web: Next.js
- Native/Rust: only for proven local audio, sandboxing, or performance needs
