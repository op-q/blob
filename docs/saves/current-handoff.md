# Current Handoff

This is Blob's lightweight cross-agent handoff file. Its main job is to let the
user switch from Codex to Claude, or from one agent session to another, when
tokens run out.

Use this file after meaningful work sessions. Keep entries compact, factual,
and useful for the next agent. Do not turn it into a full changelog; the purpose
is continuity, not release history. Older message-log rows live in monthly
archives so this file stays cheap to read.

## Current Save

- Date: 2026-07-08 (Phase 6 web-connect removal landed — mobile is the only
  key-entry UI; autopilot-completion plan activated, Phases A+C done —
  Fable patch retired, sprint-first backlog ranking live)
- End goal (see `docs/product/roadmap.md` and `docs/checklist.md`): **Blob
  can use anything and help with anything**. Milestones 9–11 path there.
- Current focus: the showable mobile demo (`docs/product/mvp-demo.md`).
  Landed today: per-user runtime cache (HTTP turns finally share history/
  project/pending state — they rebuilt a fresh runtime per request before,
  which is why mobile felt dumber than terminal), natural-language projects
  with a restart-persistent current project and notes-as-plan ("plan work
  for blob" → model-drafted `Plan` note), mobile mic re-enabled with a
  scrollable un-truncated turn panel, and a keyless local STT fallback
  (faster-whisper) behind OpenAI Whisper — live-verified on wav and mobile
  m4a audio.
- Current small goal: the active handoff path is
  `docs/plans/mobile-first-mvp-plan-2026-07-07.md`. All code phases are now
  done: 1a/1b/2, the Phase 3 server half, the Phase 4 code path +
  server-side live proof, the Phase 5 code/policy work, and Phase 6
  web-connect removal (2026-07-08, landed ahead of the rehearsal on owner
  instruction). The only open plan item is the physical-phone LAN rehearsal
  (Phase 3, folds in Phase 4 on-phone playback) — needs the owner.
  Remaining item-11 HTTP trust boxes (auto-backgrounding, autopilot task
  clobbering) continue in parallel. The second active plan is
  `docs/plans/autopilot-completion-plan-2026-07-07.md` (Phases A+C done
  2026-07-08; Phase B loop→executor wiring landed 2026-07-08 — a cycle now
  delegates→validates→commits→logs when an executor is attached; remaining B
  slices: background-lane dispatch and executor output-only packet mode; Phase
  E owner-scoping + grant UX landed 2026-07-08). Owner decisions recorded:
  MAX_CYCLES=1, and the machine's default delegate is claude-under-a-grant (not
  output-only codex). Next plan phase: D reviewer pass, then F away-demo.
- For work beyond the sprint: `docs/plans/README.md` indexes the
  hard-problems plan library (written 2026-07-07) — eight full proposed
  plans (autopilot completion, scheduler/routines, companion concurrency,
  self-building connectors, token-aware delegation, Project Agent Kit,
  OAuth + remote MCP, Postgres/hosted switch), each resumable by a fresh
  agent and kept checkpointed while worked.
- Blob now has a proven keyless server voice: piper `local_tts` is installed
  live on this machine and the real turn seam returns playable `audio/wav`
  (owner step: add the `BLOB_LOCAL_TTS_MODEL` line to `.env`). ElevenLabs
  still 401s (no credits, owner) and is now the optional second provider;
  expo-speech stays the client fallback with no false offline pill.
- Decided: Blob is a full-body slime (not face-only, not humanoid) with the
  asymmetric face on the body, two arms, a bimodal `energy` axis, and a `prop`
  layer (glasses/book/magnifier/hat/cartridge/nightcap/dizzy).
- Next engineering checkpoint: phone rehearsal of the voice+projects demo,
  then the sprint's GitHub + Codex demo path (owner PAT/key connects) and
  the hosted Fly.io deploy (owner).

## Handoff Instructions For The Next Agent

1. Read `AGENTS.md` first. It is the canonical repo guide.
2. Read this file next to recover recent decisions and current working state.
3. Read `docs/product/blob-v1-goals.md` for the product target.
4. Read `docs/product/attention-operator.md` for the broad operator direction.
5. Read `docs/dev/autonomous-agent-workflow.md` for the dev-first autonomous
   workflow.
6. Read `docs/checklist.md` for the practical roadmap.
7. Before making changes, run `git status --short` and preserve user or other
   agent edits.
8. Before finishing, run the preflight gate and act on its report:
   `.venv/bin/python scripts/agent_preflight.py` (add `--full` when client
   code changed). It enforces the never-touch list on your diff, paired-file
   duties, and the test suite, and prints a line to paste into your save row.
   See `docs/dev/agent-preflight.md`.
9. After meaningful work, append a row to `Recent Message Log` and update
   `Current Save` if the focus or next checkpoint changed.

## Blob V1 Goal

Blob V1 should be a server-first helper with presence, memory, routines,
approval-aware actions, and thin clients that render the server-owned response
contract.

V1 is not "ChatGPT with a face" and not a generic connector wrapper. V1 is a
small, trustworthy operator that can hold context, explain what it is doing,
ask for approval before sensitive actions, and keep working state outside the
prompt.

## Small Goals

1. Keep the live loop truthful: server-owned face state, caption, speech,
   transcript, mic state, knockout, and guarded sleep behavior.
2. Persist connector connection status so terminal, API, web, and mobile agree
   about what Blob can access.
3. Persist approval request objects and activity events before giving
   connectors more power.
4. Add compact task/routine records so future scheduled work can resume without
   replaying huge chat history.
5. Build Calendar OAuth/token storage only after connector status, approvals,
   and activity are honest.

## Work History Archives

Older message-log rows are preserved by month:

- `archive/2026-06.md`
- `archive/2026-07.md`

Keep the current handoff short. When the recent log starts becoming expensive to
read, move older rows into the matching `archive/YYYY-MM.md` file without
rewriting their history.

## Recent Message Log

| Date | Message / Work | Result |
| --- | --- | --- |
| 2026-07-07 | Owner asked to make plan-mode plans durable so token-limited agents can continue cheaply. | Updated `AGENTS.md` Coding Rules: when Codex, Claude, or another agent creates a multi-step plan in plan mode, save the full plan in `docs/plans/<topic>-plan-YYYY-MM-DD.md`, keep progress checked off with `[x]`, record blockers/scope changes, mirror roadmap-level progress into `docs/checklist.md`, and link active handoff plans from this save file. Docs-only; no tests run. |
| 2026-07-07 | Recovered the lost Claude/Fable mobile-first MVP plan from pasted chat and checked it against the worktree. | Added `docs/plans/mobile-first-mvp-plan-2026-07-07.md` with full plan context plus checked progress: Phase 1a, 1b, 2, Phase 3 server half, and Phase 4 code path are done; Phase 3 phone rehearsal, Phase 4 live Piper proof, Phase 5 Rive/mascot policy, and Phase 6 web-connect removal remain. Found and fixed one validation gap from Phase 4 (`tests/test_storage.py` expected the old default connector list without `local_tts`). Updated checklist mirror. Validation: focused backend 165 OK; `npm run mobile:typecheck` OK; full `/home/user/.local/bin/npm run check` OK (415 server tests, 24 skipped, plus mobile/desktop/web typechecks). |
| 2026-07-07 | Owner clarified all AI plans should be saved in full under a dedicated plans folder and asked for durable user workflow memory. | Moved the recovered mobile MVP plan out of `docs/saves/` into full form under `docs/plans/`; added `docs/plans/docs-organization-plan-2026-07-07.md` for the larger docs/checklist split; added `docs/users/maintainer/memory.md`, `docs/users/README.md`, and a future dev-user memory template; updated `AGENTS.md`, `docs/README.md`, and `docs/checklist.md` to point at the new plan/user-memory structure. Docs-only beyond the earlier storage-test expectation fix; no tests rerun after doc-only edits. |
| 2026-07-07 | Fable session continued the mobile-first MVP plan: Phase 4 live proof (server side) + Phase 5 code/policy. | Installed piper-tts 1.4.2 (`.venv`, `.[local-tts]` extra) and the real `en_US-lessac-medium` voice at `~/.local/share/blob/tts/`; proved the exact turn seam (`speech_audio_provider` → `runtime.execute_connector(local_tts.synthesize_speech)`) selects `local_tts` keyless-first and returns `status=ready`, `audio/wav`, playable 3.0s WAV — no dev server started. Owner steps left for the box: add `BLOB_LOCAL_TTS_MODEL=/home/user/.local/share/blob/tts/en_US-lessac-medium.onnx` to `.env` (owner-gated), phone playback joins the LAN rehearsal. Phase 5: `faceVisualsFromPayload` moved to `types/blob.ts` as the one shared payload→visuals mapping; `parseTurnResult` returns `faceVisuals` and `showTurnResult` applies them, so REST text/voice/work-final/nudge turns drive the Rive face like WS events (parity gap closed). Added the static-mascot fallback flag `EXPO_PUBLIC_BLOB_FACE_FALLBACK=mascot` in `BlobFaceSurface` with a `null` `MASCOT_ASSET` slot — renders blank until the owner approves real art, default stays blank. Docs in the same change: AGENTS.md Rive-only exception (**owner-gated file — please review this edit**), `blob-face-language.md` new mascot policy section, `mobile-app.md`, `apps/mobile/.env.example`, `env.d.ts`, both config-catalog references, checklist + plan checkboxes, `local-tts.md` proof note. Validation: `.venv` suite 415 OK (0 skips); `npm run check` OK (415 tests, 24 expected skips, mobile/desktop/web typechecks). Still open in the plan: Phase 3 phone rehearsal, test `.riv` on an EAS dev build (owner/designer), Phase 6 web-connect removal. Uncommitted on dev — owner commits. Machine note: `/home/user/.local/bin/npm` no longer exists; npm is nvm-managed (`~/.nvm/versions/node/v24.12.0/bin/npm`) — use plain `npm`. |
| 2026-07-07 | Owner asked Fable (last hours of access) to spend remaining tokens writing full plans for the project's hardest problems, saved as md files agents must keep checkpointed. | Wrote the hard-problems plan library under `docs/plans/` (all follow the AGENTS.md plan contract: full text, phases with checkboxes, verified-context sections, risks, owner decisions, kickoff prompts): `autopilot-completion` (merge Fable patch intent, wire loop→executor, sprint-first ranking, reviewer pass, grants UX, away-demo DoD; flags the duplicate `0011_*` migration prefix as an owner decision), `scheduler-and-routines` (durable `scheduled_items`, confirm-before-persist capture, tick engine with claim-once + catch-up, honest late delivery, approval-aware fires), `companion-concurrency` (measure→unlock read-only parallel work runs, substantive acks, named threads, nudge-path follow-ups, blind-log-review evidence run), `self-building-connectors` (Phase 0 MCP execution surface first, research step with provenance, reviewer-AI second-call gate, planted adversarial candidates), `token-aware-delegation` (budget-signal capture, banked orders, dispatch-on-reset, kill switch), `oauth-and-remote-mcp` (OAuth token refresh spine + mobile-first connect flow + Calendar first actions; remote MCP Streamable HTTP with SSRF/injection guards — also fixes the `transport=http` help-text truthfulness gap), `postgres-switch-and-hosted-multiuser` (repository protocol, dual-backend matrix, migration tool, hosted hardening, cutover/rollback). Added `docs/plans/README.md` (plan contract + index + suggested order) and pointed `docs/README.md` at it. Verified against source while planning: loop does not call executor, backlog lacks sprint-first ranking, `_execution_lock` still global, no MCP exec surface, no routine storage. Docs-only; no tests run. |
| 2026-07-07 | Owner's final Fable request: leave something that helps less-capable future agents the most. | Built the agent preflight gate: `scripts/agent_preflight.py` (stdlib-only) extends the autopilot never-touch guard (`server/autopilot/guardrails.py` — reused directly, one home for the protected list) to EVERY agent session. Checks enforced in code, not prose: dev-branch/extra-branch/worktree hygiene (incident 547ba03), owner-gated paths in the working diff (FAIL unless `--owner-approved <path>` declares a named grant), paired-file duties as warnings (personality↔doc, migrations↔database.py, connectors↔service docs, behavior↔tests, diff↔save-row), venv suite with skip-trap awareness (~24 skips outside venv normal, 0 inside), `--full` for `npm run check` with a WARN when apps/ changed without it; ends with a paste-into-save-row line + the five incident-taught rules. Live-verified on this session's real diff: correctly FAILED on the modified AGENTS.md (exit 1), downgraded to WARN with `--owner-approved AGENTS.md` (exit 0), suite 415 OK inline. Wired into: save-file Handoff Instructions step 8, `docs/CODEX_COMMANDS.md` (first section), `docs/dev/agent-preflight.md` (+ docs/README.md index), and both change-control skill checklists. Philosophy: rules in prose only bind agents smart enough to load them; the mechanical floor is now executable. Uncommitted on dev — owner commits. |
| 2026-07-07 | Owner proposed that Blob should set up AGENTS-style docs and preflight rails for user coding projects before delegating Codex/Claude/GitHub work. | Added `docs/plans/project-agent-kit-plan-2026-07-07.md`: portable kit contract, repo inspector, project-specific `AGENTS.md`/plans/save/checklist/preflight generation, conversation confirmation flow, GitHub/Codex/Claude approval-gated setup, and non-Blob proof run. Mirrored checkpoints into Milestone 8 and indexed the plan in `docs/plans/README.md`. Docs-only; no behavior tests run. |
| 2026-07-07 | Owner clarified planning preference. | Recorded in `docs/users/maintainer/memory.md`: do not create full plan files for every small idea/task; use checklist checkpoints for small, obvious work and reserve `docs/plans/` for multi-phase, risky, cross-cutting, owner-gated, or handoff-heavy work. Docs-only; no behavior tests run. |
| 2026-07-07 | Owner asked what Codex would work on under full AI autonomy because they could not test manually right now. | Chose the fully AI-verifiable/high-leverage path: hardened `scripts/agent_preflight.py`, the repo's autonomous-agent safety gate. Fixes: git command failures now return preflight exit 2 instead of silent empty stdout; rename/copy status checks both old and new paths so protected deletions/renames are caught; `--owner-approved` uses the same repo-path normalization as the guard; unittest/npm timeouts become truthful FAIL rows instead of tracebacks; script changes count as behavior changes requiring tests; footer points at the debugging-playbook skill instead of a stale `.claude/` path. Added `tests/test_agent_preflight.py` (8 focused tests). Validation: `.venv/bin/python -m unittest tests.test_agent_preflight -v` passed (8 tests); `.venv/bin/python -m py_compile scripts/agent_preflight.py tests/test_agent_preflight.py` passed; `.venv/bin/python scripts/agent_preflight.py` passed with full backend suite `Ran 423 tests; OK`. |
| 2026-07-07 | Owner asked to re-check sibling repo patterns worth borrowing instead of creating a separate comparison doc. | Found `/home/code/ponchii` absent but `/home/user/code/ponchii` readable. Folded generalized lessons into existing Blob docs/checkpoints: live-session tokens/origin/rate/heartbeat/replay hardening, private/no-store vs immutable public cache rules, idempotent provider events, retryable cleanup/scheduled jobs, server-side access rechecks, future Stripe recovery rules, and lossless draft/autosave expectations for editable Blob-summoned components. Validation: preflight passed with 0 failures/2 docs-scope warnings, suite 423 OK; `npm run check` passed (423 OK, 24 expected skips + mobile/desktop/web typechecks). |
| 2026-07-07 | Owner said to fix the oversized version history after discussing whether to compress, split, or rename it. | Renamed the hot handoff to `docs/saves/current-handoff.md`, archived older rows in `docs/saves/archive/2026-06.md` and `docs/saves/archive/2026-07.md`, added `docs/saves/README.md`, swept docs/code/tests/skills from the old path, and updated autopilot/backlog/preflight readers. Owner grant: "go ahead then and fix it" covered path-only edits to `AGENTS.md` and `docs/product/autopilot.md`. Validation: targeted `.venv/bin/python -m unittest tests.test_agent_preflight tests.test_runtime tests.test_autopilot_loop -v` passed (146 tests); `.venv/bin/python -m unittest tests.test_autopilot_backlog -v` passed (3 tests); `.venv/bin/python scripts/agent_preflight.py --full --owner-approved AGENTS.md --owner-approved docs/product/autopilot.md` passed with 0 failures/2 owner-gated warnings, suite 423 OK, and `npm run check` passed. |
| 2026-07-08 | Owner picked "Phase 6: web-connect removal" from the offered next-task options (knowingly ahead of the Phase 3 phone-rehearsal precondition, which is waived). | Mobile is now the only key-entry UI. Removed `apps/web/src/components/connect-panel.tsx`, the `?connect=` param flow / connect branch / `readConnectParam` / `clearConnectTarget` in `blob-web-app.tsx` (connector status row + disconnect-all kept), and the `.connect-panel*` CSS block in `globals.css`. Copy sweep: server speech was already clean (mobile-prompts commit); updated `.env.example` `BLOB_ENCRYPTION_KEY` comment and `AGENTS.md` connect-intent bullet ("web connect form" → server-owned mobile connect prompt or `/connect`); connector-authoring skill updated in both `.claude` and `.codex` mirrors (credentials rule + step 7 now points at `_CONNECTOR_KEY_URLS`/`connector_key_url` instead of the deleted web catalog mirror); validation docs and debugging-playbook incidents left as dated history. Owner grants: this Phase 6 selection sanctioned the `AGENTS.md` and `.env.example` copy edits — **please review both**. Checklist item 10 web-connect box checked; plan Phase 6 checked with scope note. Validation: `pnpm --dir apps/web typecheck` and `pnpm --dir apps/web build` passed; `scripts/agent_preflight.py --full --owner-approved AGENTS.md` ran suite 423 OK + `npm run check` passed; rerun with both grants: 0 failures (no-tests-change warning is expected — pure removal, no server behavior change). Uncommitted on dev — owner commits. |
| 2026-07-08 | Owner asked for the best next piece and said to start it; agent picked autopilot-completion Phase B (loop→executor wiring, the plan's keystone). | Wired the loop to the executor so a cycle actually runs. `AssistantRuntime` gained an optional `autopilot_executor` seam; when attached, the start phrase runs the new `run_autopilot_cycles`: build packet → `AutopilotExecutor.run_cycle` → check-command gate → local `dev` commit → durable activity row (real files/checks/review/commit/next) → settle task capsule → pick the next unattempted backlog task (`select_autopilot_candidate` gained an `exclude` set) or stop after `BLOB_AUTOPILOT_MAX_CYCLES` (new env, default 1, non-positive→1). Truthful failure/blocked/no-changes stops the loop with no thrash and records the failure + revert; between-cycle "stop" is honored before dispatching the next cycle. When no executor is attached the loop stays in packet-only mode (unchanged). `bootstrap.py` attaches a real executor only when `BLOB_AUTOPILOT_CODEX_CMD` is set (off by default). Tests: extended `tests/test_autopilot_loop.py` with the 5 preserved patch cycle-intents (next-planned = next candidate; successive cycles to exhaustion; failed cycle stops without thrash + truthful fields; stop-mid-cycle halts before next; real-git end-to-end committed cycle). Exported `AutopilotExecutor`/`CycleResult` from `server.autopilot`. Docs: plan Phase B marked in-progress with remaining slices (background-lane dispatch, executor output-only mode); checklist M12 delegation/validation/commit boxes checked; config-catalog `.codex` reference gained `BLOB_AUTOPILOT_MAX_CYCLES` (NOTE: the `.claude` config-catalog mirror is missing all autopilot vars — pre-existing drift, left for the owner). Validation: 35 autopilot tests OK; full suite `Ran 436 tests; OK` (0 in-venv skips); preflight + `npm run check` pending below. Uncommitted on dev — owner commits. |
| 2026-07-08 | Owner asked how to go from "can't really do anything" to using many connectors and being a good tool for many people/jobs, then said to draft the missing keystone plan. | Diagnosed the real bottleneck: every natural-language "do" path is hand-wired per connector (`respond_to_codex_intent`/`_github_pr_intent`/`_weather_intent`/`_claude_handoff_intent`), so the ~9-connector catalog is inert in conversation — `ConnectorExecutor` exists but is only reachable via those bespoke intents or slash commands, and there is no way for the model to PROPOSE a tool call the server executes. `ServiceAction` has no parameter schema; grounding gives status only; MCP `tools/call` has no user-facing path (checklist M9). Wrote `docs/plans/general-tool-use-loop-plan-2026-07-08.md` (Status: proposed) following the plan contract: the general loop = model proposes a server-owned `blob-tool` call → server validates → existing `ConnectorExecutor` runs it (all statuses honest, approvals reused) → result narrated in Blob's voice with data in `content`. Phases 0–6: action param schemas + callable grounding; tool-call protocol + strict parser; general dispatcher; act→observe→speak; migrate weather off its bespoke intent (parity proof); MCP tools through the same loop (closes M9); safety hardening (injection, one-call budget) + talk-only multi-connector demo proven on the local Ollama brain. Owner decisions listed (grammar vs native function-calling — recommended grammar; first-use consent; max calls/turn; codex/github migration). Indexed it in `docs/plans/README.md` as the capability keystone and updated the suggested-order note. Docs-only; no code/tests changed. Recommended pivot: this serves the "good tool for many jobs" goal far more directly than finishing autopilot. |
| 2026-07-08 | Owner asked "what are the next steps", then chose Phase E (owner-scoping) and a claude-delegate-under-grant direction. | Landed autopilot Phase E and recorded the two owner decisions in the plan (MAX_CYCLES=1; default delegate = claude under an owner grant, output-only codex deprioritized). Owner-scoping: new `autopilot_owner_mismatch` gates the start phrase and away summary — refused for a non-owner when `BLOB_AUTOPILOT_OWNER_USER_ID` is set, single-user when it is not (preserves every existing loop test). Grant lifecycle over conversation: `respond_to_autopilot_grant_conversation` + `reflex_state.awaiting_autopilot_grant` — "you may push" → owner-only approval-style confirmation → recorded only on "yes"; "revoke push" immediate; "what can autopilot do" lists active grants; the model never records a grant, and grant/revoke keep the strict `current_user_is_autopilot_owner` check so the `/autopilot grant` command contract (refused with no owner configured, `test_runtime.py`) is unchanged. Phrase detectors added to `loop.py` (`is_autopilot_grant_request`/`_revoke_request`/`_grants_list_phrase`, `is_affirmative`/`is_negative`, space-anchored permission match) and exported. Tests: `AutopilotOwnerScopingTests` (7) — non-owner start refused + loop not started, configured owner can start, grant confirm→record, grant declined→nothing, non-owner grant refused, revoke removes grant, grants list shows active. Known sharp edge documented in the plan: the standalone push/pr keyword match can misfire on unrelated speech, contained by the confirmation gate + owner-scoping. Docs: plan Phase E checked (+ detailed boxes + owner-decisions), checklist M12 owner-scoping box checked. Validation: 21 autopilot-loop tests OK; preflight + full suite + `npm run check` below. Uncommitted on dev — owner commits. |
| 2026-07-08 | Owner said to continue working the plans library; agent picked `autopilot-completion-plan-2026-07-07.md` (suggested-order top) and ran Phases A + C. | Fable patch reconciled and RETIRED: deleted `docs/saves/fable-autopilot-2026-07-06.patch` + `fable-autopilot-demo-2026-07-06.log`. Intent accounting: (1) sprint-first ranking PORTED — `backlog.py` is now section-aware (Current Sprint items first even when the heading has a suffix and sits below milestones in the file; Milestone sections next; other sections ignored), joins multi-line checklist items, splits numbered save-file FOLLOW-UPS; (2) never-touch classification PORTED — `BacklogCandidate.protected` computed via `guardrails.is_protected_path` over path tokens (+ explicit AGENTS.md/.env/migrations mentions), chooser and `select_autopilot_candidate` both skip it, skip count recorded in the activity reason; (3) thread-based loop DROPPED in favor of dev's conversational shape — the patch's five cycle-execution test intents are preserved verbatim in the plan's Phase B section; (4) runtime/bootstrap wiring DROPPED (dev's kept) — the owner-gating start test intent is preserved in Phase E (dev has NO owner check on the start phrase yet). Tests: rewrote `tests/test_autopilot_backlog.py` (8 tests: suffixed-heading regression, continuation joining, section filtering, guardrails-backed protected classification, protected-leader skip, FOLLOW-UPS splitting, real-repo integration) and extended `tests/test_autopilot_loop.py` (+3 ported conversational tests: storage-less start is truthful, bare "stop" only intercepts while active, empty away-summary is truthful; fixtures now carry `## Current Sprint` headings for the section-aware parser). Plan status → active (Phases A+C checked), campaign-skill status block and plans README refreshed. Validation: 42 autopilot tests OK; Preflight 2026-07-08: passed (0 failures, 2 warnings — the declared Phase 6 AGENTS.md/.env.example grants); suite: Ran 431 tests; OK; `npm run check` passed. Uncommitted on dev — owner commits. |

## Update Rules

- Add a new row to `Recent Message Log` for each meaningful user message or
  work session that affects future context.
- If the current small goal changes, update `Current Save`.
- If V1 changes, update this file and `docs/product/blob-v1-goals.md`.
- Keep only recent, useful rows here. Preserve older rows in
  `archive/YYYY-MM.md` during periodic tidy passes.
