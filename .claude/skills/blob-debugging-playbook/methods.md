# Proof Methods — how hunches become diagnoses here

Four recipes, each with the worked example from this repo's history. The
standard: one mechanism must explain ALL observations (including the negatives),
and your hypothesis must predict something checkable BEFORE you check it.

## Recipe A — Same symptom ≠ same cause (per-turn discrimination)

**When:** a vague quality complaint ("Blob feels stupid", "it's worse today").

1. Reproduce one bad turn live; note the exact user text.
2. Open the newest chat log (`ls -t logs/chats/*.jsonl | head -1`) and find the
   turn. Record: `response_source`, `face_state`, `speech`, `content`, latency
   (timestamps between user turn and response events).
3. Classify the turn: `server-reflex` → the model never ran, investigate the
   reflex router; model source + healthy latency → the model ran fine,
   investigate what the prompt contained; error/stderr → provider failure.
4. Repeat for 3–5 bad turns. Only claim a cause when it explains every turn.

**Worked example (2026-07-02, commit `6c87efa`):** complaint identical to the
2026-06-29 dead-brain incident. Logs showed gpt-oss:120b answering 200 OK in
~1.5s — brain healthy. Per-turn: the time question failed because no prompt
contained a clock (grounding gap); the reminder failed in a canned reflex
(capability lie). Two fixes, neither of which was "swap the model". Without
the per-turn split, the obvious-but-wrong fix was another brain change.

## Recipe B — Hypothesis predicts numbers before running

**When:** output quality/length/emptiness issues; any tuning change.

1. Write the hypothesis with a number: "if empty cloud replies are caused by
   the output budget being consumed by thinking tokens, then raising
   num_predict from 56 to ≥512 produces non-empty `message.content`, and 56
   with thinking disabled would too."
2. Run the minimal probe (one live turn or one provider-level call).
3. Compare against the prediction. A fix that "seems better" without the
   predicted number moving is not confirmed.

**Worked example (2026-07-02, save row line 134):** empty gpt-oss:120b replies.
Hypothesis: `OLLAMA_NUM_PREDICT=56` (stale `.env`) eaten by `message.thinking`.
Prediction: 512 → real content. Verified live (`directed-model:ollama:gpt-oss:120b`
turn returned text). Fix hardened in code as a floor the env cannot undercut
(`ollama_provider.py:151-155,193-196`) — because the same class of bug had
already recurred once via a stale `.env`.

## Recipe C — Isolate layers with fakes

**When:** you can't tell whether the pipeline or the provider is at fault.

1. Reproduce in a unit test using the fake providers in `tests/test_runtime.py`
   (~lines 37–88): `FixedReasoningProvider` (always same output),
   `SequenceReasoningProvider`, `BrokenReasoningProvider` (raises),
   `CountingReasoningProvider` (call counter).
2. If the fake reproduces the bug → the bug is in runtime/guards/serialization.
   If not → the bug is in the provider or its request building.
3. Same trick at other layers: fake HTTP transports for connectors
   (`tests/test_github_connector.py`, `test_web_search_connector.py`), fake
   stdio MCP server (`tests/test_connector_policy.py`), fake `subprocess.run`
   for ffmpeg (`tests/test_audio_effects.py`).

**Worked example:** the connector-lying bug (commit `ecc795e`) was proven to be
request-building, not model behavior: the provider's `_build_body` dropped the
services list — verifiable without any live model by inspecting what the
provider sends. The regression tests (`ConnectorGroundingTests`) pin it.

## Recipe D — Verify external state, never trust reports

**When:** any claim about hosted/external systems (Supabase, Fly, EAS,
ElevenLabs) — including claims made by a previous agent session or the save file.

1. Find the authoritative read-only probe:
   - Hosted DB migrations: `npx --yes supabase migration list` +
     `supabase db push --dry-run` (expect "Remote database is up to date").
   - Hosted API: `curl -s https://blob-api.fly.dev/health` (or api.blob.lifbom.com).
   - Local container parity: `docker build -t blob-api . && docker run -p 8080:8080 blob-api`
     then `curl -s localhost:8080/health`.
2. State what you verified vs what you assumed, explicitly.

**Worked example (2026-06-26, save row line 108):** a concurrent session
claimed the Supabase push was done. Instead of trusting it, the agent ran
doctor + `migration list` + `db push --dry-run` and confirmed local/remote
matched through 0006. That verification habit is the norm here — the save file
itself distinguishes verified rows from claims.

## The evidence bar (applies to all recipes)

- A diagnosis must explain the negatives too (why terminal worked when mobile
  didn't; why only cloud replies were empty while local ones were merely short).
- Prefer a discriminating experiment (one observation that splits two
  hypotheses) over accumulating consistent-but-weak evidence.
- Fixes land with a regression test (see `blob-validation-and-qa`) and a
  save-file row (see `blob-change-control`), or they will be re-litigated.
