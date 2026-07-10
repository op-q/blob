# Blob Failure Archaeology — the chronicle

Every major investigation, dead end, rejected fix, and replacement, so nobody
re-fights a settled battle. Status legend: **FIXED-verified** = fix confirmed
present in code on `dev` as of 2026-07-03; **recorded-only** = documented in
the save file (`docs/saves/current-handoff.md`) but the claim is external/
runtime state not verifiable from the repo.

Primary sources: the save file Recent Message Log; `git log` on `dev` (41 commits);
direct code reads. Key commits: `61d4f26` (Sleepy Collector + local brain +
model-first flip), `71c46be` (connect flow hardening + /codex), `ecc795e`
(connector grounding), `8e46d09` (Ollama Cloud + gremlin tone), `6c87efa`
(clock grounding), `ad7f7e0` (backend-first pivot).

## Incidents

### 1. Dead brain masked by canned fallbacks ("Blob feels stupid", 2026-06-29)
- **Symptom:** every reply was generic reflex sludge; product felt braindead.
- **Root cause:** both local Ollama models 500-crashed on the dev machine's
  broken CUDA (`device kernel image is invalid`); every model call threw and
  the runtime silently fell back to canned reflex speech. The failure was
  INVISIBLE — that's the expensive part.
- **Fix:** CPU-mode Ollama (`scripts/ollama-cpu.sh`, `CUDA_VISIBLE_DEVICES=""`);
  default brain `llama3.2:3b` (qwen3:4b ~2.5× slower on CPU and leaks
  chain-of-thought); failures made LOUD: `_on_model_failure`
  (`server/assistant_api/runtime.py:454`) always logs stderr, and `BLOB_DEV=1`
  surfaces `[brain unavailable — <reason>]` in-reply.
- **Evidence:** commits `61d4f26`, `71c46be`; script exists; save row 2026-06-29.
- **Status:** FIXED-verified (code). Whether a given machine needs CPU mode is
  machine state — recorded-only.
- **Lesson:** silent fallbacks convert infrastructure failures into product
  mysteries. Any new fallback path must log loudly.

### 2. Silent key-drop + `[object Object]` connect errors (2026-06-29)
- **Symptom A:** web connect form failed with `[object Object]`.
- **Root cause A:** handler param typed `request: Any` → FastAPI treated
  `request` as a query param → 422 validation array. With
  `from __future__ import annotations`, type hints resolve against module
  globals, so `Request` must be imported at module level to be seen.
- **Symptom B:** connect reported "connected" but no key was stored.
- **Root cause B:** `http.py` never loaded `.env`, so `BLOB_ENCRYPTION_KEY`
  was missing; encryption returned nothing and the code still recorded success.
- **Fix:** module-level `from fastapi import Request` + typed handlers
  (`http.py` top comment explains it); `load_dotenv` moved into
  `bootstrap.py` and called from BOTH terminal and http mains; runtime returns
  a loud CONCERNED "missing BLOB_ENCRYPTION_KEY" response instead of faking
  success (`runtime.py:~2210`); connect route returns 403/400 on decline.
- **Evidence:** commit `71c46be`; save row 2026-06-29 (line 117).
- **Status:** FIXED-verified.
- **Lesson:** every new server entry point must call `bootstrap.load_dotenv()`;
  every "success" record needs a hard precondition check.

### 3. num_predict starvation → empty/boring replies (two waves)
- **Wave 1 (2026-06-29):** `num_predict=56` + temp 0.7 starved the 3B model;
  replies short, repetitive, parroting few-shot examples.
- **Wave 2 (2026-07-02):** direct Ollama Cloud `gpt-oss:120b` returned EMPTY
  replies — the model spends budget in `message.thinking` before
  `message.content`, so 56 tokens produced nothing. The stale local `.env`
  still carried 56 even after the code default changed.
- **Fix:** `DEFAULT_OLLAMA_NUM_PREDICT = 120`, `DEFAULT_OLLAMA_CLOUD_NUM_PREDICT
  = 512`; `effective_num_predict()` enforces the 512 floor for
  `https://ollama.com` and env values are coerced UP to it
  (`server/reasoning/ollama_provider.py:25-26,151-155,193-196`); test coverage
  in `tests/test_reasoning_ollama_provider.py`.
- **Evidence:** commits `61d4f26`, `8e46d09`; save rows 2026-06-29 (line 122),
  2026-07-02 (line 134).
- **Status:** FIXED-verified.
- **Lessons:** (a) a fixed code default does not fix a stale `.env`; always
  check the running config, not the repo default. (b) Thinking-token models
  need output floors, not just defaults.

### 4. Blob lying about connectors (2026-06-29)
- **Symptom:** Blob denied `codex_cloud` existed; invented a fake GitHub
  username/password connect flow; earlier also hallucinated a fake "Lost
  Pages" Codex feature.
- **Root cause:** the Ollama provider's request builder dropped
  `available_services`/`likely_services` — the model literally never saw the
  connector catalog, so it guessed.
- **Fix:** `connector_grounding_lines()` (`runtime.py:1692`) injects the real
  catalog + statuses + hard rules (never deny a listed connector, never invent
  one, never collect credentials in chat) into EVERY model turn;
  `respond_to_connect_intent()` (`:1718`) answers "connect X" deterministically
  before the model can guess. 7-test `ConnectorGroundingTests` added.
- **Evidence:** commit `ecc795e`; save row 2026-06-29 (line 127).
- **Status:** FIXED-verified. Residual (open, cosmetic): connect replies
  "lightly canned".
- **Lesson:** model honesty is a data-plumbing problem before it is a prompt
  problem. When Blob lies about capabilities, first check what the prompt
  actually contained.

### 5. Healthy brain, wrong behavior: clock + reminder dead-end (2026-07-02)
- **Symptom:** "Blob feels really stupid" (again). Asked the time → confident
  hallucination "3:14 PM". "Remind me at 6pm" → generic routine reflex that
  faked agreement, leaked internal taxonomy ("global routine, not a project"),
  did nothing.
- **Diagnosis method (the important part):** chat logs + live probes showed the
  brain was healthy (gpt-oss:120b, 200 OK, ~1.5s) — same symptom as incident
  #1, entirely different mechanism.
- **Root causes:** (a) the server never grounded a clock; (b) the routine
  reflex asserted a capability (scheduler) that does not exist.
- **Fix:** `time_context_lines()` (`runtime.py:2306`; its docstring cites the
  3:14 PM failure) injects the real server clock + "never invent a time" into
  every model/directive/nudge prompt; the routine reflex now truthfully says
  there is no scheduler yet and offers a note or a routine spec.
- **Evidence:** commit `6c87efa`; save row 2026-07-02 (line 148).
- **Status:** FIXED-verified.
- **Lesson:** "Blob feels stupid" is a symptom class, not a diagnosis. Always
  split it per-turn with the chat log before touching anything.

### 6. Few-shot parroting + repetition (2026-06-29)
- **Symptom:** Blob repeated itself, reused example wording verbatim, opened
  the same way every time.
- **Root cause:** copyable example lines in the prompt (a 3B model parrots
  them) + starved sampling (see #3).
- **Fix:** replaced examples with non-copyable character-writer DIRECTION plus
  a hard anti-repetition rule; Ollama tuning (temp 0.9, repeat_penalty 1.3,
  top_p 0.92); `compact_conversation_speech` trims to 2 sentences;
  `close_dangling_speech` drops mid-word truncations. `docs/personality/examples.md`
  was DELETED (`f8a798f`) because it contradicted the no-examples rule.
- **Evidence:** save rows 2026-06-29 (line 122), 2026-06-30 (line 130).
- **Status:** FIXED-verified (prompt structure + guards in `personality.py`).
- **Lesson:** never add verbatim example replies to any Blob prompt. Direction,
  not examples.

### 7. Stage directions in voice output (2026-06-29)
- **Symptom:** `*yawn*`, `*checks the pile*` in speech — unspeakable for TTS.
- **Fix:** `strip_stage_directions` (`personality.py:265`) inside the standard
  speech-cleaning path.
- **Status:** FIXED-verified.

### 8. Mobile scripted-feel opacity (2026-07-02)
- **Symptom:** mobile Blob felt worse than terminal; impossible to tell WHY
  from the phone.
- **Fix:** `response_source` added to the response contract and shown in the
  mobile latest-turn panel, making fallback/scripted paths visible.
- **Evidence:** save row 2026-07-02 (line 132).
- **Status:** FIXED-verified (contract field exists in `session.py`).

## Replaced approaches / dead ends (do not re-propose)

| Dead end | What replaced it | Evidence |
|---|---|---|
| TypeScript pnpm monorepo (packages/contracts, TS server) | Python backend-first `server/` | `ad7f7e0` deleted 49 files (−7738 lines) |
| `assistant_backend/` package layout | `server/assistant_api/` | `c85587d` |
| "The Quiet Keeper" personality (first pass) | "The Sleepy Collector" — user-authored facet-by-facet, same day | save rows 2026-06-29 (lines 120–121); Quiet Keeper never shipped as live code |
| ~24 canned conversational reflexes (agenda/stuck/bored/identity/…) | Model-first routing: only truthfulness guards, cheap presence, and real-action state machines intercept; 36 reflex tests deleted | `61d4f26`; save row 2026-06-29 (line 124). ~20 dead helpers still sit in `reflexes.py` — cleanup open |
| Mobile SVG code-drawn face fallback | Rive-only; blank space if no `.riv` | `57936b1` deleted `BlobFace.tsx`; `AGENTS.md` rule |
| Service-specific Calendar backend as the pattern | Dynamic connector catalog spine; Calendar demoted to "prototype probe" | save row 2026-06-24 (line 95) |
| Personality example-lines doc | Direction-only prompt writing | `f8a798f` deleted `docs/personality/examples.md` |
| Reasoning-provider swap on codex connect (Blob's brain replaced by OpenAI when Codex connected) | Blob keeps its own brain; Codex is a delegated tool only | save row 2026-06-29 (line 118) |
| Built-in "product owner mode" framing | No owner code path; access = connector credentials | `b003273`, `88d9e2d`; `docs/product/autopilot.md` Ownership Model |
| Tracked egg-info at repo root | `setup.cfg` redirects to `.build/` | `ea2aacb` |
| Committed worktree gitlinks | Untracked `.claude/`; delete temp branches immediately | `547ba03` |

## Known-open items carried from the save file (not incidents)

Live-validate `/github pr` with a real PAT; CI→staging→prod continuation;
speech/content split on notes/calendar/memory + non-terminal clients;
project-scoped connectors; greeting latency (cheap greetings still round-trip
the model); mainstream approval UX; SQLite→Postgres switch;
`discussion-behavior.md` staleness (see `blob-docs-and-writing`).

## Recorded-only claims (do not treat as verified)

Test counts quoted in save rows (they drift — re-run); live-turn observations
("14:09 CEST correct"); local `.env` contents; hosted Supabase push state
beyond migration 0006 (rows claim 0001–0008 pushed; 0009–0010 status unknown);
ElevenLabs account credit state; Fly deploy state (pending owner as of
2026-07-03).
