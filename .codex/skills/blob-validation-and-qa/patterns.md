# Test-writing patterns (verified anchors, 2026-07-03)

All unittest-style; discovery pattern `test*.py` under `tests/`. No pytest,
no network, no real models. NOTE: `tests/server/` lacks `__init__.py` and is
NOT discovered — run its modules explicitly (see SKILL.md discovery trap).

## 1. Fake reasoning providers (`tests/test_runtime.py:~37-88`)

Duck-typed classes standing in for the brain:

- `FixedReasoningProvider` — always returns the same speech; use to test
  pipeline/guards independent of model behavior.
- `SequenceReasoningProvider` — returns scripted outputs in order; use for
  multi-turn flows.
- `BrokenReasoningProvider` — raises; use to test loud-failure/fallback paths
  (expects the `[blob] reasoning provider failed` stderr line).
- `CountingReasoningProvider` — counts calls; use to prove a path did/didn't
  invoke the model (e.g. deterministic intercepts must NOT call it).

Pattern: construct `AssistantRuntime` with the fake injected, feed
`parse_terminal_message(...)` messages, assert on the `AssistantResponse`
fields (`speech`, `content`, `face_state`, `response_source`, `needs_connect`).

## 2. Transport/opener injection for HTTP connectors

Connectors accept their HTTP function/opener as a constructor arg so tests
substitute a recording fake — no monkeypatching:

- `tests/test_github_connector.py` (17 tests) — fake transport returns canned
  GitHub API JSON; asserts request sequence (base branch lookup → ref create →
  content commits → PR create) and honest failure on API errors.
- `tests/test_web_search_connector.py`, `tests/test_elevenlabs_connector.py`,
  `tests/test_calendar_connector.py`, `tests/test_supabase_auth.py` — same
  shape.
- Weather in runtime tests: a fake HTTP fn passed into the connector
  (`tests/test_runtime.py`, `_fake_weather_http`).

New connector tests MUST follow this pattern (see `blob-connector-authoring`
step 10).

## 3. The fake stdio MCP server (`tests/test_connector_policy.py:~347-390`)

`FAKE_MCP_SERVER_SOURCE` is a Python source STRING written to a temp file and
launched with `sys.executable` as a real subprocess speaking JSON-RPC over
stdin/stdout. It implements `initialize`, `tools/list`, `tools/call` with
tools `search_notes` (read), `create_note` (write), `explode` (returns
isError). Used by both `test_connector_policy.py` and `test_runtime.py` to
test discovery → admission → policy → execution end-to-end without any real
MCP server. Reuse it for MCP work; don't invent a second fake.

## 4. Subprocess stubbing (`tests/test_audio_effects.py`)

The ffmpeg robot-filter is tested by passing a fake `subprocess.run`-shaped
runner — covers both the filter path and the graceful fallback when ffmpeg is
missing, without ffmpeg installed.

## 5. Storage tests (`tests/test_storage.py`)

SQLite repositories tested against `:memory:` databases (supported by
`server/storage/database.py connect`). Postgres repos (`test_postgres_storage.py`)
are tested with fakes — no live DB.

## 6. Skip discipline

Exactly one legitimate skip exists: `tests/test_http_api.py:26`
`@unittest.skipUnless(find_spec("fastapi"), "FastAPI is optional")` — it
protects the zero-dependency path, and it is why system-python runs show 10
skips. Do not add feature skips casually; if your test needs an optional dep,
follow this exact pattern so the skip is visible and counted.

## 7. Regression-test naming convention

Incident fixes get a named test class tying back to the behavior, e.g.
`ConnectorGroundingTests` (7 tests, lying incident), `CodexDoLoopTests` (7),
`WeatherDoLoopTests`, `tests/test_name_flow.py` (6). Follow suit: a class per
behavior, docstring or test names that state the guarantee, so the pin shows
up in `git log` archaeology later.
