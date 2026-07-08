# Blob Mobile-First MVP Plan

Status: active
Created by: Claude/Fable plan mode, recovered by Codex
Last updated: 2026-07-07

This is the full recovered plan. Keep it in `docs/plans/` and update every
completed item from `[ ]` to `[x]`. Do not rely on the original chat for
continuation.

## Progress Checkpoint

- [x] Phase 1a: server-informed, auth-type-aware connector card.
- [x] Phase 1b: MCP input component and structured admission route.
- [x] Phase 2: response/content rendering parity and one mobile render path.
- [x] Phase 3 server half: clean audio-route errors and honest background-work
  failure marking.
- [ ] Phase 3 phone rehearsal: physical-phone LAN check.
- [x] Phase 4 code path: self-hosted local TTS adapter and provider selection.
- [x] Phase 4 live proof (server side, 2026-07-07): Piper 1.4.2 installed in
  `.venv` with the real `en_US-lessac-medium` voice
  (`~/.local/share/blob/tts/`); `synthesize_speech_audio` through the real
  runtime seam selected `local_tts` keyless-first and produced playable 3.0s
  `audio/wav` (`status=ready`, `/v1/audio/replies/<id>`). On-phone playback of
  that WAV folds into the Phase 3 LAN rehearsal. Owner step: add
  `BLOB_LOCAL_TTS_MODEL=/home/user/.local/share/blob/tts/en_US-lessac-medium.onnx`
  to `.env` (owner-gated file).
- [x] Phase 5 code + policy (2026-07-07): mascot fallback flag and REST visual
  parity landed; docs updated in the same change. Still open inside Phase 5:
  test `.riv` placeholder wired on an EAS dev build (needs owner/designer
  art + device).
- [x] Phase 6 (2026-07-08): web connector setup removed — `connect-panel.tsx`
  deleted, `?connect=` param flow and connect branch removed from
  `blob-web-app.tsx`, panel CSS removed from `globals.css`; connector status
  row + disconnect-all kept. Copy swept: AGENTS.md connect-intent note
  (owner-gated file — flagged for review), `.env.example`
  `BLOB_ENCRYPTION_KEY` comment, connector-authoring skill (both `.claude`
  and `.codex` mirrors). Server speech already pointed at the connector UI /
  `/connect` (mobile-prompts commit), so no server copy changed. Scope note:
  the owner chose to land Phase 6 ahead of the Phase 3 phone rehearsal, so
  the "Phases 1-3 proven on a physical phone" precondition was waived; the
  rehearsal remains the last open phase.

## Recovery Notes

- The original plan was pasted back from a Claude/Fable chat after the session
  ran out of tokens.
- Codex checked the plan against the worktree on 2026-07-07.
- Validation during recovery:
  - Focused backend tests:
    `.venv/bin/python -m unittest tests.test_http_api tests.test_background_work tests.test_runtime tests.test_local_tts`
    - 165 tests OK.
  - Mobile typecheck:
    `/home/user/.local/bin/npm run mobile:typecheck`
    - passed.
  - Full repo check:
    `/home/user/.local/bin/npm run check`
    - 415 server tests OK, 24 skipped.
    - mobile, desktop, and web typechecks passed.
- Recovery fix: Phase 4 added `local_tts` as a default connector, so
  `tests/test_storage.py` needed its expected seeded connector list updated.

## Context

Mobile becomes the main MVP surface. Web stops owning connector setup; users
enter API keys and MCP inputs directly in the mobile app through safe connector
components. Rive stays the canonical animated presence and the server-owned
`face_state` contract stays authoritative; pixel-art Blob is allowed only as a
static, product-approved mascot/fallback asset, never a code-drawn face
system. Voice must work end to end, and TTS should move toward self-hosted so
Blob does not depend on paid provider voice.

Original plan note: plan only, no code in that session.

## Current State Verified Against Source

**Mobile chat/message flow: largely built.**

- Dual-modal already:
  - `BlobTextComposer` -> `POST /v1/message`
    (`apps/mobile/src/features/assistant/blobApi.ts`).
  - Voice -> multipart `POST /v1/audio/message`.
- `parseTurnResult` maps the full contract:
  - `face_state`
  - `speech`
  - `content`
  - `response_source`
  - `current_project`
  - `needs_connect`
  - `work_run` polled via `GET /v1/work/{id}`
  - `speech_audio`
- `useBlobSession.ts` orchestrates:
  - turns
  - work polling
  - idle nudges through `/v1/nudge`
  - prompts
  - sleep/wake/press
  - 15-minute background sleep
- `BlobTurnPanel` renders the latest turn:
  - user text
  - Blob speech
  - content
  - work status
  - response source
  - capped scroll view
- Dead code identified in the original plan:
  - `AssistantSurface`
  - `AssistantComponentRenderer`
  - `TextComponent`
  - `StatusComponent`
  - `ActionPromptComponent`
  - `ComposerBar`

**Mobile connector prompt: exists but was shallow.**

- `ConnectPrompt.tsx` was a titled card driven by `needs_connect`, with one
  secure API-key field, posting `{key}` to
  `POST /v1/connectors/{name}/connect` through `connectConnector`.
- Labels were hardcoded in the client.
- It had no auth-type awareness, key-help link, OAuth/manual handling, or MCP
  fields.
- Server drift found:
  - `GET /v1/connectors` already returned `auth_type`.
  - `auth_type_for_runtime_connector` was wrong:
    - `github` -> `oauth`, but GitHub uses a PAT.
    - `codex_cloud` -> `manual`, but Codex uses an API key.
  - `supabase/seed.sql` already had GitHub as `api_key`.

**MCP input: server-side only, text-command driven.**

- Stdio discovery/admission/execution existed in `server/connectors/mcp.py`.
- Admission phrases were routed in `respond_to_component_command`.
- It was reachable over HTTP only as natural-language text through
  `/v1/message`.
- There was no structured JSON MCP endpoint and nothing in mobile.
- Remote HTTP/SSE MCP transports were not built; stdio only, running on the
  server host.

**Voice: loop exists end to end; polish and error paths remained.**

- Record path:
  - Expo audio with metering/silence detection.
  - `.m4a` upload.
  - Server STT uses the user's stored `codex_cloud` key or `OPENAI_API_KEY`
    Whisper.
  - Falls back to keyless local faster-whisper through
    `server/reasoning/local_stt.py`.
  - Local STT was live-verified on m4a.
- Speak path:
  - `attach_speech_audio` -> `synthesize_speech_audio`.
  - `synthesize_speech_audio` executes the `elevenlabs` connector through
    `ConnectorExecutor`.
  - It caches MP3 in memory and serves `/v1/audio/replies/{id}`.
  - Mobile plays generated audio or falls back to `expo-speech`, then reopens
    the mic.
- ElevenLabs currently 401s because there are no credits; `expo-speech` is the
  working demo voice.
- Original open items:
  - clean Blob-shaped errors for malformed `/v1/audio/message` uploads
  - mark background work failed on failure
  - physical-phone rehearsal

**Rive/face: contract wired, no asset.**

- `BlobFaceSurface` chooses renderer `rive` or `none` from env.
- `BlobRiveFace` drives:
  - `face_state` 0-14
  - `is_speaking`
  - `voice_level`
  - `energy`
  - `prop`
  - `mood_intensity`
  - `blink`
  - `quirk`
- All Rive inputs are try/catch guarded.
- No `.riv` URL or load failure -> empty reserved `320x224` view.
- No `.riv` file exists in the repo.
- Server can send:
  - `energy`
  - `prop`
  - `face_variant`
  - `face_intensity`
- Mobile applies visuals from live WebSocket payloads.
- REST-turn visual fields are parsed but under-used: this is a parity gap for
  Phase 5.

**Pixel-art/mascot: nothing yet.**

- The only image in the repo is
  `apps/mobile/assets/images/app-artwork.png`, a black-and-white cat-in-a-pot
  line art on the login panel.
- There is no pixel-art Blob asset.
- There is no app icon/splash in `app.json`.
- The pixel mascot is an asset that still needs to be produced and
  product-approved.

**Web connector setup: still alive.**

- `apps/web/src/components/connect-panel.tsx` exists.
- `?connect=` param flow exists in `blob-web-app.tsx`.
- It has its own hardcoded client catalog, including a `claude_ai` entry the
  server does not seed.
- It stores local server URL in localStorage.
- Web also owns auth/account/downloads/pricing and connector-status row with
  disconnect-all. Those stay.

## MVP Target: The One Screen

One screen, conversation-first, exactly as `docs/product/mobile-app.md`
prescribes. Top to bottom:

1. **Face dock fixed top**
   - Rive Blob when a real `.riv` is configured.
   - Otherwise reserved blank space.
   - Optionally approved static pixel mascot, per Phase 5 policy.
   - Tap = wake/knockout.
   - Long-press = sleep.
   - Tiny top-left logout escape hatch exists.

2. **Signed-out**
   - Current `LoginPanel` email -> OTP flow exists.
   - Keep it.

3. **Turn panel**
   - Latest user words, typed or transcript.
   - Blob's speech.
   - `content` rendered as readable pre-formatted block.
   - Work-run status line while background work runs.
   - Current project line, server-owned.

4. **Connector component, temporary and server-summoned**
   - Appears on `needs_connect`.
   - Title and reason.
   - Per server `auth_type`:
     - `api_key`: masked key field + Connect.
     - `mcp`: name + stdio command / URL fields -> structured admission call.
     - `oauth` / `manual`: truthful "not self-serve yet" copy, no fake form.

5. **Composer**
   - Text input + send exists.
   - Mic loop runs continuously when enabled.

No tabs, no settings page, no dashboard. Everything below the face is
temporary or minimal.

## Rive + Mascot Policy

- **Rive stays canonical.**
  - The server-owned `face_state` + visual-field contract and the
    `Blob`/`BlobFace` Rive contract are unchanged.
  - No code-drawn SVG/canvas face is ever reintroduced.
- **Render Rive** when:
  - `EXPO_PUBLIC_BLOB_FACE_RENDERER=rive`
  - a real `.riv` URL is configured and loads.
- **Reserve blank space** when:
  - renderer is `none`
  - URL is missing
  - Rive fails
  - This remains the default fallback.
- **Static pixel mascot** is allowed only as an explicit, product-approved
  asset fallback:
  - new opt-in env: `EXPO_PUBLIC_BLOB_FACE_FALLBACK=mascot`
  - renders one checked-in static image inside the same reserved face space
    via plain `<Image>`
  - no animation
  - no face-state mapping
  - no per-state sprites
  - default remains blank
  - until the owner approves an actual pixel-art Blob asset, nothing ships
  - cat artwork stays login-only
- Doc duty:
  - update `AGENTS.md` so the Rive-only rule gains the approved static-asset
    exception
  - update `docs/product/blob-face-language.md`
  - update `docs/product/mobile-app.md`
  - do these in the same change that implements the flag

## Implementation Phases

### Phase 1 — Mobile Connector Components: API Key + MCP Inputs

#### 1a. Server-informed, auth-type-aware connector card

- [x] Fix `auth_type_for_runtime_connector`:
  - `codex_cloud`, `github`, `web_search` -> `api_key`
  - `calendar` -> `oauth`
  - internal services -> `manual`
  - MCP-sourced catalog connectors -> `mcp`
  - align with `seed.sql`
- [x] Add display metadata to `connector_statuses()` rows:
  - `label`, for example `Codex`, `GitHub`
  - optional `key_hint` / `key_url`
  - metadata is server-owned and replaces mobile/web hardcoded label maps
- [x] Mobile: on `needs_connect`, fetch `GET /v1/connectors`, find the
  connector, render by `auth_type`.
- [x] Delete mobile `CONNECTOR_LABELS`.

#### 1b. MCP input component + structured admission route

- [x] Add `POST /v1/connectors/mcp/admit` in `http.py`.
- [x] Wrap the existing:
  - `parse_mcp_candidate`
  - `evaluate_connector_candidate`
  - `persist_connector_admission`
- [x] Admission only. Execution stays policy-gated and per-call approved.
- [x] Use same Supabase auth gate as connect.
- [x] Mobile `ConnectPrompt` gains an `mcp` mode:
  - server name
  - command / URL fields
  - posts to the new route
  - shows admission verdict truthfully

**Files**

- `server/assistant_api/runtime.py`
- `server/assistant_api/http.py`
- `apps/mobile/src/components/assistant/ConnectPrompt.tsx`
- `apps/mobile/src/features/assistant/blobApi.ts`
- `apps/mobile/src/features/assistant/useBlobSession.ts`
- `apps/mobile/src/types/blob.ts`
- `tests/test_http_api.py`
- `tests/test_runtime.py`
- `supabase/seed.sql` only if catalog rows change

**Risks**

- Phone-entered stdio commands describe processes that run on the server host.
  Keep admission-only and clearly labeled.
- Auth-gate the new route exactly like connect.
- Do not break existing `needs_connect` -> key card flow.
- `auth_type` fix changes `/v1/connectors` output that other surfaces read.
  Web panel has its own map, so no expected break, but tests should check it.

**Tests/commands**

- `.venv/bin/python -m unittest discover -s tests`
- `npm run mobile:typecheck`
- `npm run check`

**Manual phone checks**

- Say "connect github".
- Card titled GitHub appears with PAT field.
- Paste key.
- `/v1/connectors` shows connected.
- Ask Blob "what connectors do I have" and see agreement.
- Try an OAuth connector: truthful copy, no fake field.
- Admit a known-good stdio MCP candidate from the phone.

**Acceptance**

- Keys and MCP inputs are entered only in mobile safe components.
- Labels/auth types come from the server.
- No credential ever passes through chat.
- Suite green.

### Phase 2 — Response/Content Rendering Parity

- [x] Render `content` as a monospaced, pre-formatted block in
  `BlobTurnPanel`.
- [x] Client does not reformat server-formatted strings.
- [x] Show voice transcript for audio turns. `transcript` is already returned;
  verify it is parsed and displayed as the user line.
- [x] Keep work-run status lines.
- [x] Surface `current_project` consistently.
- [x] Delete orphaned `AssistantSurface` / `ComposerBar` cluster so there is
  one rendering path.

**Files**

- `BlobTurnPanel.tsx`
- `blobApi.ts`
- `useBlobSession.ts`
- deletions under `src/components/assistant/`
- deletions under `src/components/composer/`

**Risks**

- Monospace blocks on small screens. Keep horizontal scroll.
- Deleting dead code that something quietly imports. Typecheck catches it.

**Tests**

- `npm run mobile:typecheck`
- Server untouched.

**Phone checks**

- "list my notes"
- "what connectors do I have"
- "show the project"
- Content should be readable without truncation.
- Voice turn shows what STT heard.

**Acceptance**

- Terminal and mobile show the same `content` for the same turn.
- One component path.

### Phase 3 — Voice Loop Completion

- [x] Server: return clean Blob-shaped errors from `/v1/audio/message` for
  missing multipart support / malformed uploads.
- [x] Server: mark background work failed when the final response or connector
  result failed.
- [ ] Mobile: verify mic reopen after both audio paths:
  - generated MP3 / server audio
  - `expo-speech`
- [ ] Mobile: verify STT-failure turns render a truthful error rather than
  silence.

**Files**

- `server/assistant_api/http.py`
- `tests/test_http_api.py`
- possibly `useBlobVoice.ts` touch-ups

**Risks**

- Audio-mode reset regressions. The mic-reopen bug was fixed once; do not
  reintroduce it.
- Silence-detection thresholds vary by device.

**Tests**

- unittest suite
- existing STT fallback tests

**Phone checks**

Run over LAN with `ASSISTANT_API_HOST=0.0.0.0`.

- Full loop with no OpenAI key:
  - local faster-whisper
  - expo-speech
- Speak -> transcript -> reply -> spoken -> mic reopens.
- Repeat 5+ turns.
- Background the app -> mic closes.

**Acceptance**

- Keyless voice loop is reliable on a physical phone.
- Error paths speak truthfully.
- Checklist item 11 audio boxes checked.

### Phase 4 — Self-Hosted TTS Adapter

- [x] Add local TTS connector.
  - Recommended first engine: Piper.
  - CPU-fast, small voices, no GPU.
  - Kokoro later if quality demands.
  - Internal service like ElevenLabs.
  - `server/connectors/local_tts.py` with one `synthesize_speech` action.
  - Returns `audio_bytes` + `mime_type`.
- [x] Generalize the hardcoded TTS seam.
  - `synthesize_speech_audio` previously pinned `service_name="elevenlabs"`.
  - Add server-owned provider selection.
  - `BLOB_TTS_PROVIDER` env or default order:
    - local TTS if available
    - ElevenLabs if configured
    - none
  - Client keeps `expo-speech` fallback.
  - Match keyless-local-first credentials policy in
    `docs/architecture/server-first.md`.

**Files**

- `server/connectors/local_tts.py`
- `server/reasoning/local_tts.py`
- `server/assistant_api/http.py`
- `server/connectors/builtin.py`
- `server/connectors/execution.py`
- `.env.example`
- `docs/services/local-tts.md`
- `pyproject.toml`
- `tests/test_local_tts.py`
- `tests/test_http_api.py`
- `tests/test_storage.py`

**Risks**

- CPU latency per sentence.
  - Pre-warm like faster-whisper if needed.
  - Keep replies short; this is already enforced.
- Audio format.
  - Piper emits WAV.
  - Confirm `expo-audio` playback or transcode.
- Model files are an install/ops step.
  - Keep optional extra.
  - Degrade to `expo-speech`.

**Tests**

- Fake-connector unit tests for provider selection and fallback order.
- Suite green without Piper installed.

**Phone checks**

- [ ] With Piper installed and no ElevenLabs key, a turn plays
  server-generated audio.
- [ ] Uninstall/disable local TTS -> `expo-speech` still works.

**Server-side live proof (done 2026-07-07)**

- Piper 1.4.2 installed via `.venv/bin/python -m pip install -e ".[local-tts]"`.
- Voice `en_US-lessac-medium` downloaded with
  `python -m piper.download_voices` to `~/.local/share/blob/tts/`.
- With `BLOB_LOCAL_TTS_MODEL` set, `speech_audio_provider()` selected
  `local_tts` with no `BLOB_TTS_PROVIDER` override, and
  `synthesize_speech_audio` (the exact `/v1/message` turn path, real runtime,
  real `ConnectorExecutor`) returned `status=ready`, `provider=local_tts`,
  `mime_type=audio/wav`, and a cached `/v1/audio/replies/<id>` URL; the WAV
  decodes as 3.02s at 22050 Hz. No dev server was started.
- Remaining for the box above: the phone playing that WAV over LAN (joins the
  Phase 3 rehearsal) and the `.env` line, which is owner-gated:
  `BLOB_LOCAL_TTS_MODEL=/home/user/.local/share/blob/tts/en_US-lessac-medium.onnx`.

**Acceptance**

- Blob has a working voice with zero paid keys.
- Provider order is server-owned and truthful in status.

### Phase 5 — Rive / Pixel-Art Presence Polish

- [x] Implement mascot policy (2026-07-07):
  - `EXPO_PUBLIC_BLOB_FACE_FALLBACK=mascot` read in `BlobFaceSurface`
  - approved static asset only: the `MASCOT_ASSET` slot in
    `BlobFaceSurface.tsx` stays `null` until the owner approves art, so the
    flag renders blank today (no unapproved asset ships)
  - reserved face space, plain `Image`, no states, default stays blank
- [x] Close REST visual parity gap (2026-07-07):
  - `faceVisualsFromPayload` moved to `types/blob.ts` as the one shared
    payload→visuals mapping; `parseTurnResult` now parses `energy`, `prop`,
    `face_intensity`, and `face_variant` into `BlobTurnResult.faceVisuals`;
    `showTurnResult` applies them, so text turns, voice turns, work-run
    finals, and idle nudges drive the face even if the socket drops
- [ ] Wire a test `.riv` placeholder honoring the input contract end to end
  on the dev build before final art. (Open: needs a `.riv` authored in the
  Rive editor and an EAS dev build on a device — owner/designer step.)
- [x] Update docs in the same change (2026-07-07):
  - `AGENTS.md` (Rive-only rule gained the approved static-mascot exception —
    flagged for owner review; AGENTS.md edits are owner-gated)
  - `docs/product/mobile-app.md`
  - `docs/product/blob-face-language.md` (new Static Mascot Fallback Policy)
  - plus `apps/mobile/.env.example`, `env.d.ts`, and both config-catalog
    skill references

**Files**

- `BlobFaceSurface.tsx`
- `BlobRiveFace.tsx`
- `useBlobSession.ts`
- `.env.example` mobile vars
- `AGENTS.md`
- `docs/product/mobile-app.md`
- `docs/product/blob-face-language.md`
- new approved asset under `apps/mobile/assets/images/`

**Risks**

- Mascot creep.
  - The flag must never grow per-state variants.
- Rive native module needs an EAS dev build to test.
  - Expo Go cannot test it.

**Tests**

- `npm run mobile:typecheck`
- manual contract check per `docs/dev/mobile-rive-dev-build.md`

**Phone checks**

- No `.riv` -> blank space.
- Flag on -> static mascot.
- Test `.riv` -> `face_state` transitions on real turns.

**Acceptance**

- Three render modes behave exactly per policy.
- Docs updated.
- No code-drawn face anywhere.

### Phase 6 — Deprecate Web Connector Setup

Precondition: Phases 1-3 proven on a physical phone. (Waived by the owner
2026-07-08 — landed ahead of the rehearsal.)

- [x] Remove `apps/web/src/components/connect-panel.tsx`.
- [x] Remove `?connect=` param flow in `blob-web-app.tsx`.
- [x] Keep connector status row + disconnect-all. That remains an account
  surface duty.
- [x] Sweep remaining "web connect form" copy (2026-07-08):
  - server speech/prompts — already clean (mobile-prompts commit)
  - docs — `.env.example` comment updated; `apps/web/README.md` already
    describes only status/disconnect-all
  - `docs/services/*` — no references found
  - validation docs — dated historical records, left as-is by design
  - `AGENTS.md` command notes — connect-intent line updated (owner-gated,
    flagged for review)
  - `.codex/skills` references — connector-authoring skill updated in both
    `.claude` and `.codex` mirrors; debugging-playbook incident history
    left as historical record

**Files**

- web components listed above
- docs and skill references found by grep for:
  - `?connect=`
  - `connect form`

**Risks**

- Desktop/terminal flows that still point users at the web form.
- Grep before deleting.

**Tests**

- `pnpm --dir apps/web typecheck`
- `pnpm --dir apps/web build`
- server suite for copy-assert tests

**Phone/web checks**

- Web shows status + disconnect-all only.
- Asking Blob to connect something points at the mobile connector prompt.

**Acceptance**

- Mobile is the only key-entry surface.
- Web builds clean.
- No stale copy anywhere.

## Recommended First Task From Original Plan

Original recommendation: **Phase 1a: make the mobile connector card
server-informed and truthful.**

This is now complete.

Original first task summary:

- Fix `auth_type_for_runtime_connector`:
  - `github` / `codex_cloud` / `web_search` -> `api_key`
  - `calendar` -> `oauth`
- Add server-owned `label` and optional `key_url` to `connector_statuses()`.
- Mobile fetches `GET /v1/connectors` when a `needs_connect` prompt appears.
- `api_key` renders existing key form with server label.
- Other auth types render truthful "not self-serve yet" copy.
- Delete hardcoded mobile `CONNECTOR_LABELS`.
- Tests for auth-type mapping and connector route payload.
- Mobile typecheck.

## Exact Codex Prompt From Original Plan

```text
Read AGENTS.md, then docs/saves/current-handoff.md. Work on the dev
branch only; do not create branches, do not push, do not start dev servers.

Task: make the mobile connector prompt server-informed and truthful.

Server (Python, stdlib style, tests required):
1. In server/assistant_api/runtime.py, fix auth_type_for_runtime_connector:
   codex_cloud, github, and web_search are "api_key" (github uses a PAT);
   calendar is "oauth"; internal services (notes, files, elevenlabs, weather)
   are "manual". Keep the function total (unknown -> "manual").
2. In AssistantRuntime.connector_statuses (runtime.py ~L2122), add a
   server-owned "label" to each row: codex_cloud -> "Codex", github ->
   "GitHub", web_search -> "Web Search", calendar -> "Calendar", elevenlabs ->
   "Voice", notes -> "Notes", files -> "Files"; default to the name with
   underscores replaced and title-cased. Add an optional "key_url" only for
   api_key connectors where a real docs URL exists (OpenAI API keys page for
   codex_cloud, GitHub tokens page for github; omit otherwise).
3. Update/extend tests in tests/test_runtime.py and tests/test_http_api.py:
   auth_type values per connector, label present on every /v1/connectors row,
   key_url only on api_key rows.

Mobile (Expo/React Native, thin client):
4. In apps/mobile/src/features/assistant/blobApi.ts add
   fetchConnectorInfo(apiUrl, name, accessToken): GET /v1/connectors, find the
   row, return { name, status, authType, label, keyUrl } or null on any error.
5. In apps/mobile/src/features/assistant/useBlobSession.ts, when
   applyResultPrompt sets a connect prompt, fetch connector info and store it
   on the prompt state (extend the BlobPrompt "connect" variant in
   src/types/blob.ts with optional authType/label/keyUrl).
6. In apps/mobile/src/components/assistant/ConnectPrompt.tsx, delete the
   hardcoded CONNECTOR_LABELS map. Use the server label for the title. If
   authType is "api_key" (or unknown/unfetched), keep the current masked key
   field + Connect button, and when keyUrl exists show a small "where to get
   the key" link (open with Linking). If authType is "oauth" or "manual",
   render the card with truthful copy instead of a key field: "This one
   doesn't take a pasted key yet. Blob will walk you through it when that
   path is built." No fake forms.
7. Keep the palette/typography from src/theme/theme.ts; no new colors.

Validation: .venv/bin/python -m unittest discover -s tests (expect the full
suite green; it was 395 OK), npm run mobile:typecheck, npm run check.

Docs: check the connector-prompt boxes / add a row in docs/checklist.md
(Current Sprint item 10 area) and append a Recent Message Log row to
docs/saves/current-handoff.md describing the change and test counts.
Do not touch .env files, migrations, or AGENTS.md. Do not commit unless the
owner asks.
```

## Verification Rules From Original Plan

- After each phase:
  - full server suite: `python3 -m unittest discover -s tests`
  - `npm run mobile:typecheck`
  - `npm run check`
- Web phases add:
  - `pnpm --dir apps/web typecheck`
  - `pnpm --dir apps/web build`
- Physical-phone LAN checks per phase:
  - server with `ASSISTANT_API_HOST=0.0.0.0`
  - mobile `EXPO_PUBLIC_BLOB_API_URL=http://<lan-ip>:8000`
- Keyless path is the canonical demo check:
  - no OpenAI key
  - no ElevenLabs key
  - voice loop still works with local STT + device/self-hosted TTS
- Update `docs/checklist.md` and `docs/saves/current-handoff.md` after
  each landed phase.
