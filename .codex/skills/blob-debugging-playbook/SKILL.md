---
name: blob-debugging-playbook
description: >
  Load when Blob misbehaves at runtime. Symptoms this covers: Blob gives
  canned/scripted/repetitive replies or "feels stupid"; empty or truncated
  replies (especially Ollama cloud); "[object Object]" or 422 on the web
  connect form; connect reports success but the key vanished; Blob denies a
  real connector or invents a fake one; Blob states a wrong time or fakes an
  ability; *yawn*-style junk in speech; test counts differ between machines /
  unexpected skips; mobile feels dumber than terminal. Also the home of the
  incident chronicle (failure-log.md) and proof methods (methods.md).
---

# Blob Debugging Playbook

Symptom → triage for this project's real failure modes. Every trap here cost
real time once; don't pay twice. Verified 2026-07-03.

## When NOT to use this skill

- Design questions ("why is X in-memory") → `blob-architecture-contract`
- Env setup failures on a fresh machine → `blob-build-and-env`
- Provider/tuning semantics → `blob-reasoning-brains`
- Personality sounds off but is *functionally* fine → `blob-personality-voice`

## First moves (always, before theorizing)

1. **Read the chat log** for the failing turn: `ls -t logs/chats/*.jsonl | head -1`
   then inspect the JSONL (user turns, full response dicts, nudges). Logging is
   on by default (`ASSISTANT_CHAT_LOG=1`; dir override `ASSISTANT_CHAT_LOG_DIR`).
2. **Check `response_source`** on the bad response: `server-reflex` = a canned
   path answered (the model was never asked); `directed-model:<provider>:<model>`
   = a directive round-trip; plain model source = normal path. Wrong-source is
   half of all past diagnoses.
3. **Probe the brain directly** with `BLOB_DEV=1` set: model failures then
   appear in-reply as `[brain unavailable — <reason>]` instead of hiding behind
   canned lines (`_on_model_failure`, `server/assistant_api/runtime.py:454` —
   it always prints to stderr regardless).
4. **Run the doctor**: `python3 -m server.assistant_api.doctor` (setup/keys/DB
   readiness report).

## Symptom → triage table

| Symptom | First check | Likely cause | Fix / next step |
|---|---|---|---|
| Every reply is canned sludge; Blob "feels stupid" | stderr for `reasoning provider failed`; `BLOB_DEV=1` | Brain is DEAD and silently falling back. Historic cause: Ollama 500s on broken CUDA (`device kernel image is invalid`) | Run Ollama in CPU mode: `scripts/ollama-cpu.sh` (sets `CUDA_VISIBLE_DEVICES=""`). failure-log.md #1 |
| Blob feels stupid but brain probes return 200 OK fast | chat logs: WHAT is wrong per turn | NOT the brain. Historic: no clock grounding (hallucinated "3:14 PM"), reflex faking agreement | Distinguish per-turn: grounding gap vs lying reflex. failure-log.md #5; methods.md recipe A |
| Empty reply from Ollama **cloud** (gpt-oss:120b etc.) | `OLLAMA_NUM_PREDICT` value | Budget spent in `message.thinking` before `message.content` | Code now enforces cloud minimum 512 (`server/reasoning/ollama_provider.py:151-155,193-196`). If you see this, the guard regressed — check those lines. failure-log.md #3 |
| Short/truncated/boring/repetitive replies (local model) | Ollama knobs; repeated wording across turns | Starved sampling and/or few-shot parroting | Defaults now: num_predict 120, temp 0.9, repeat_penalty 1.3, top_p 0.92 (env-overridable). NEVER add copyable example lines to prompts — 3B models parrot them verbatim. failure-log.md #6 |
| Web connect form shows `[object Object]` | FastAPI response = 422 array? | Route param typed loosely → FastAPI reads `request` as a query param. Subtlety: `from __future__ import annotations` resolves hints against module globals, so `Request` must be imported at module level | Pattern is fixed in `http.py` (module-level `from fastapi import Request`, typed handlers). Copy that pattern for new routes. failure-log.md #4a |
| Connect says "connected" but the key is gone | Was `BLOB_ENCRYPTION_KEY` loaded? | Entry point didn't load `.env`; encryption silently no-op'd | Fixed: `load_dotenv` lives in `bootstrap.py`, called by BOTH terminal and http mains; runtime now errors loudly (`runtime.py:~2210`) and connect returns 4xx. If adding a new entry point, call `bootstrap.load_dotenv()` or you reintroduce this. failure-log.md #4b |
| Blob denies a real connector / invents one / asks for credentials in chat | Is `connector_grounding_lines` in the system prompt? | Provider prompt once dropped the connector catalog; model guessed | Grounding injected every turn (`runtime.py:1692`); connect intent answered deterministically (`:1718`). If it recurs, check a new provider's request builder passes the full system prompt. failure-log.md #4c |
| Wrong time/date in speech | — | Model has no clock | `time_context_lines()` (`runtime.py:2306`, docstring cites the incident) injects the server clock into every prompt path. New prompt paths must include it. |
| `*yawn*` / stage directions in speech | — | Model roleplay | `strip_stage_directions` (`server/assistant_api/personality.py:265`) strips it. New speech paths must route through `compact_conversation_speech`. |
| Test suite shows "OK (skipped=10)" | Which python ran it? | System python3 lacks FastAPI → entire `tests/test_http_api.py` class skips (`skipUnless`, `:26`) | Use `.venv/bin/python -m unittest discover -s tests` for full coverage. Verified 2026-07-03: system python3 = 280 tests, 10 skipped. See `blob-validation-and-qa` for expected counts |
| Mobile feels scripted / dumber than terminal | Mobile latest-turn panel | Weak-brain or fallback path invisible on mobile | `response_source` is surfaced in the mobile latest-turn panel exactly for this (save row 2026-07-02) |
| Voice reply silent on phone | ElevenLabs config/credits | `ELEVENLABS_API_KEY` unset, or account 401s (out of credits — owner item) | `expo-speech` fallback should still speak; if not, that's the real bug |

## Discriminating experiments (do these, don't stare at code)

- **Brain dead vs brain misguided:** send one live turn, read the chat log. If
  `response_source` is a model source with sane latency, the brain is fine —
  look at prompt grounding or reflex routing instead. This one distinction
  separated the two "Blob feels stupid" incidents (failure-log.md #1 vs #5).
- **Provider vs pipeline:** unit-test the runtime with a
  `FixedReasoningProvider` (see `tests/test_runtime.py:~37-88` fakes). If the
  fake behaves, the bug is in the provider layer.
- **Config vs code:** compare the env default in code against `.env.example`
  and your shell. Historic bug lived in an old `.env` overriding a fixed
  default (failure-log.md #3). Never assume the code default is what runs.

## Deeper files in this skill

- `failure-log.md` — the full chronicle: every incident and replaced approach
  as symptom → root cause → fix → evidence → status. Open it before declaring
  a "new" bug or re-proposing an old design (e.g. SVG face fallback, canned
  reflexes, example-line prompts — all deliberately removed).
- `methods.md` — proof recipes with worked examples from this repo's history.
  Open it when you have a hypothesis and need to prove it instead of vibing.

## Provenance and maintenance

- Loud-failure path alive: `grep -n "_on_model_failure\|brain unavailable" server/assistant_api/runtime.py | head -3`
- Cloud floor alive: `grep -n "DEFAULT_OLLAMA_CLOUD_NUM_PREDICT" server/reasoning/ollama_provider.py`
- Grounding alive: `grep -n "def connector_grounding_lines\|def time_context_lines" server/assistant_api/runtime.py`
- dotenv in both entrypoints: `grep -rn "load_dotenv" server/assistant_api/{bootstrap,http,terminal}.py`
- Skip trap: `grep -n "skipUnless" tests/test_http_api.py`
- Chat logging defaults: `grep -n "ASSISTANT_CHAT_LOG" server/assistant_api/chat_logs.py`

Run everything from the repo root.
