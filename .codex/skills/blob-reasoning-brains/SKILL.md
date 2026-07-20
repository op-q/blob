---
name: blob-reasoning-brains
description: >
  Load when working on Blob's reasoning layer: choosing/switching the brain
  (Ollama local, Ollama Cloud, OpenAI hosted, Anthropic hosted, offline), tuning model knobs
  (num_predict, temperature, repeat_penalty, top_p), adding a reasoning
  provider, understanding provider selection order, grounding/prompt assembly,
  small-model failure patterns (parroting, thinking-token budgets, chain-of-
  thought leaks), or the Codex-vs-brain distinction. Triggers: "OLLAMA_MODEL",
  "switch model", "provider selection", "gpt-oss", "qwen3", "llama3.2",
  "ReasoningProvider", "why is Codex not the brain".
---

# Blob Reasoning Brains

The domain knowledge a mid-level engineer lacks: how a small local model is
made trustworthy as an operator brain, and how the provider layer works.
Verified 2026-07-20.

## When NOT to use this skill

- Brain seems broken right now → `blob-debugging-playbook` (triage first)
- Character/tone/voice content → `blob-personality-voice`
- The env var table → `blob-config-catalog`
- Codex connector mechanics → `blob-connector-authoring`

## Core doctrine

1. **Blob's brain is local-first and replaceable.** The intended default is a
   local Ollama model with server-owned personality; hosted models are
   adapters, not identity (`AGENTS.md` Current Stack).
2. **Codex is NOT the brain.** `codex_cloud` is a delegated coding TOOL behind
   `ConnectorExecutor`. An earlier design that swapped Blob's reasoning
   provider to OpenAI when Codex connected was deliberately removed (save row
   2026-06-29) — do not reintroduce it.
3. **Truthfulness is engineered around the model**, not expected from it:
   grounding lines in, guards out (see pipeline in `blob-architecture-contract`).
   Small models WILL hallucinate capabilities, clocks, and connect flows if the
   server doesn't feed them ground truth.

## Provider selection

Built in `server/assistant_api/bootstrap.py` (`build_runtime_from_environment`):

`BLOB_BRAIN_PROVIDER=offline|ollama|openai|anthropic` is authoritative. An
explicit paid-provider selection with missing credentials/configuration raises
`BrainConfigurationError`; it never falls through to another paid provider.
When the selector is unset, the compatibility chain is:

| Priority | Provider | Trigger | Notes |
|---|---|---|---|
| 1 | `OllamaReasoningProvider` | `OLLAMA_MODEL` set | Local daemon by default (`OLLAMA_BASE_URL` default `http://localhost:11434`) |
| 2 | `OpenAIResponsesProvider` | `OPENAI_API_KEY` set | Model `ASSISTANT_MODEL`, default `gpt-5.4-mini` (`server/reasoning/openai_provider.py:21`) |
| 3 | `AnthropicMessagesProvider` | `ANTHROPIC_API_KEY` set | Model `ANTHROPIC_MODEL`, default `claude-sonnet-5` |
| 4 | `OfflineReasoningProvider` | nothing configured | Deterministic; zero-key path always works |

Contracts: `ReasoningProvider` protocol, `ReasoningRequest`/`ReasoningResponse`
in `server/reasoning/models.py`. Naming rule: `reasoning_provider` /
`server.reasoning`, never `server.ai` or provider-brand names (`AGENTS.md`).

Ollama Cloud (two ways, `.env.example` documents both):
- Local daemon offloading a cloud model: `OLLAMA_MODEL=gpt-oss:120b-cloud`.
- Direct API: `OLLAMA_BASE_URL=https://ollama.com` + `OLLAMA_API_KEY` +
  `OLLAMA_MODEL=gpt-oss:120b` (Bearer auth added by the provider).

## Tuning knobs and WHY they hold their values

All in `server/reasoning/ollama_provider.py`, env-overridable
(see `blob-config-catalog` for the full var table):

| Knob | Default | Why this value (incident-derived) |
|---|---|---|
| `num_predict` | 120 local | 56 starved variety and truncated replies (2026-06-29) |
| cloud floor | **512, enforced** | Thinking models (gpt-oss:120b) spend budget in `message.thinking` before `message.content`; 56 produced EMPTY replies. `effective_num_predict()` (`:151`) and the env reader (`:193`) coerce any lower value UP for `https://ollama.com` — a stale `.env` cannot reintroduce the bug |
| `temperature` | 0.9 | 0.7 + short budget made a 3B model repetitive |
| `repeat_penalty` | 1.3 | anti-parroting |
| `top_p` | 0.92 | variety without derailment |

Rule that goes with the knobs: **no copyable example lines in prompts** — 3B
models parrot them verbatim; write direction instead (failure-log.md #6 in
`blob-debugging-playbook`).

## Small-model failure patterns (what to expect from 3B–120B brains)

- **Capability hallucination:** denies real connectors / invents fake ones the
  moment the catalog isn't in the prompt. Countermeasure:
  `connector_grounding_lines()` every turn + deterministic connect-intent.
- **No world clock:** confidently invents times. Countermeasure:
  `time_context_lines()` in every prompt path — including any NEW prompt path
  you add (nudges and directives already include it).
- **Thinking-token leakage/starvation:** qwen3:4b leaks chain-of-thought (why
  llama3.2:3b was preferred on CPU); cloud reasoning models eat output budget.
- **Roleplay drift:** stage directions (`*yawn*`) — stripped post-model.
- **Verbosity:** `compact_conversation_speech` trims to 2 sentences;
  `close_dangling_speech` removes mid-word truncations.

Model choice history (recorded 2026-06-24/29): `llama3.2:3b` chosen over
`qwen3:4b` for CPU speed (~2.5×) and no CoT leak; current `.env` selection is
machine state — check `/mode` in the terminal or `OLLAMA_MODEL` at runtime.

## Adding a reasoning provider (checklist)

1. Implement the `ReasoningProvider` protocol (`server/reasoning/models.py`);
   accept a `ReasoningRequest` carrying the full system prompt + history.
2. **Pass the ENTIRE system prompt through.** The connector-lying incident was
   caused by a provider request-builder silently dropping the services context
   (failure-log.md #4). Diff your request body against the prompt assembly in
   `runtime.py` (stage 11 table in `blob-architecture-contract`).
3. Wire selection in `bootstrap.py` with an explicit selector value, required
   configuration, and compatibility-chain position.
4. Fail loudly: raise on unusable output so `_on_model_failure` can surface it;
   never return a fake success string.
5. Tests: mirror `tests/test_reasoning_ollama_provider.py` (env parsing,
   request-body content, failure paths) + a provider-selection test in
   `tests/test_bootstrap.py`.
6. Document env vars in `.env.example` (see `blob-config-catalog` add-a-var
   checklist) and README reasoning-modes section.

## Speech vs data discipline

The model's output is `speech` (voice, personality) — structured data goes in
`content`, written by the SERVER from real results, never by the model. This
protects personality AND prevents the model garbling data it shouldn't touch
(`AGENTS.md` Response Contract). If you find data formatted inside `speech`,
that's a bug.

## Provenance and maintenance

- Selection order: `grep -n "BLOB_BRAIN_PROVIDER\|ANTHROPIC_API_KEY\|OLLAMA_MODEL\|OPENAI_API_KEY\|Offline" server/assistant_api/bootstrap.py`
- Knob defaults: `grep -n "DEFAULT_OLLAMA" server/reasoning/ollama_provider.py`
- OpenAI default model: `grep -n "gpt-" server/reasoning/openai_provider.py`
- Codex-not-brain still true: `grep -rn "reasoning" server/connectors/codex_cloud.py | head -3` (should show no provider swap)
- Cloud floor test alive: `.venv/bin/python -m unittest tests.test_reasoning_ollama_provider -v`

Run everything from the repo root.
