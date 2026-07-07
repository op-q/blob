---
name: blob-validation-and-qa
description: >
  Load before claiming any Blob change is done, when writing tests, or when
  test results look odd. Covers: the check ladder (unittest, npm run check,
  doctor, typechecks), exact expected test counts, the skip trap, CI parity
  (what CI does NOT cover), test-writing patterns (fake providers, fake MCP
  server, transport injection), the pin/golden tests that break on drift, and
  acceptance discipline. Triggers: "run the tests", "is this validated",
  "add a test", "tests pass but", "skipped tests", "npm run check", "CI".
---

# Blob Validation and QA

What counts as evidence in this repo, and how to produce it. Verified
2026-07-03 by running the suite. Test-writing patterns with snippets:
`patterns.md`.

## When NOT to use this skill

- Whether a change NEEDS a gate at all → `blob-change-control`
- Installing missing prereqs → `blob-build-and-env`
- A test failure you don't understand → `blob-debugging-playbook`

## The check ladder (with expected output, 2026-07-03)

| # | Command (repo root) | Expected NOW | Meaning |
|---|---|---|---|
| 1 | `.venv/bin/python -m unittest discover -s tests` | `Ran 280 tests ... OK` (0 skips) | Full backend suite |
| 1b | `python3 -m unittest discover -s tests` (system) | `Ran 280 tests ... OK (skipped=10)` | **Skip trap:** FastAPI not importable → whole `tests/test_http_api.py` class skips (`:26` skipUnless). 10 silent skips = HTTP layer NOT validated |
| 2 | `python3 -m server.assistant_api.doctor` | Setup report, exit 0 | Env/keys/DB readiness |
| 3 | `npm run mobile:typecheck` | tsc exit 0 | Mobile types |
| 4 | `npm run desktop:typecheck` | tsc exit 0 | Desktop types (NOT in CI — manual duty) |
| 5 | `pnpm --dir apps/web typecheck && pnpm --dir apps/web build` | build completes | Web |
| all | `npm run check` | All legs green | server:test (system python — carries the skip trap) + mobile + desktop + web typechecks |

Counts DRIFT — the suite grew 196→283 function-level tests across June 2026
(save file rows). Always re-run; never quote a stale count as current.
Stderr lines like `[blob] reasoning provider failed: ...` during the run are
EXPECTED (loud-failure tests), not failures — trust the final `OK`.

Run one module fast: `.venv/bin/python -m unittest tests.test_runtime -v`.

**Discovery trap (verified 2026-07-03):** `tests/server/` has no
`__init__.py`, so `discover -s tests` does NOT run
`tests/server/test_platform_structure.py` (3 tests, incl. the connector
registry pin). Run it explicitly:
`.venv/bin/python -m unittest tests.server.test_platform_structure`.
The 280 count above EXCLUDES these 3.

## When tests are REQUIRED

- Any behavior change: "Add tests for behavior changes" (`AGENTS.md` Coding
  Rules). Bug fixes ship with a regression test — every incident in
  `blob-debugging-playbook` failure-log did.
- Autopilot standing permissions assume unittest/typecheck/build pass before
  any commit (`docs/product/autopilot.md`).

## CI parity (.github/workflows/ci.yml)

Triggers: `pull_request` and `push` to **main only**. Consequences:
- Local `dev` commits are NOT CI-covered until a PR or a main push — your
  local ladder IS the gate for day-to-day work.
- Jobs: server (pip install -e ., doctor, unittest — venv-equivalent, so no
  skip trap), mobile (npm ci + typecheck), web (pnpm frozen-lockfile +
  typecheck + build). **No desktop job** and no deploy job.

## Pin / golden tests (they break on drift BY DESIGN)

| Test | Pins | When you must update it |
|---|---|---|
| `tests/server/test_platform_structure.py` | The sorted 8-name connector registry | Adding/removing a connector. **Not in the discover run** — invoke directly (see discovery trap above) |
| `tests/test_assistant.py::test_face_state_numbers_match_rive_contract_order` (`:15`) | FaceState enum order ↔ Rive 0–14 mapping | Any FaceState change |
| `tests/test_personality.py` (14 tests) | Personality/voice guard behavior | Personality edits (`blob-personality-voice`) |
| `tests/test_reasoning_ollama_provider.py` | num_predict cloud floor + env parsing | Provider knob changes |

If one of these fails after your change, the test is doing its job — update it
consciously WITH the paired duties (registry → seed.sql/service doc; FaceState
→ Rive docs), never just to make it green.

## Acceptance discipline ("measured, not vibed")

- The roadmap End Goal defines 3 measurable acceptance criteria
  (`docs/product/roadmap.md`); the MVP has a 10-step demo flow + DoD
  (`docs/product/mvp-demo.md`); milestones carry "Done when" clauses
  (`docs/checklist.md` M9–M12). Fit your claims to those, not to impressions.
- Never claim work happened without a server/test result — the Tool
  Truthfulness rule applies to engineers too
  (`docs/product/connector-ground-rules.md`).
- Live-behavior claims need a chat-log citation (`logs/chats/*.jsonl`) or a
  reproducible probe, per `blob-debugging-playbook` methods.

## Adding tests here (summary — snippets in patterns.md)

unittest only (no pytest). Isolate layers with the repo's existing fakes:
fake reasoning providers (`tests/test_runtime.py:37-88`), transport/opener
injection for HTTP connectors, the fake stdio MCP server
(`tests/test_connector_policy.py`), fake `subprocess.run` for ffmpeg,
`:memory:` SQLite for storage. Tests must not hit the network or a real model.

## Provenance and maintenance

- Current counts: run ladder step 1 and 1b, compare skips.
- CI triggers: `grep -n -A4 "^on:" .github/workflows/ci.yml`
- Pin tests alive: `grep -n "codex_cloud" tests/server/test_platform_structure.py; grep -n "rive_contract_order" tests/test_assistant.py`
- Required-tests rule: `grep -n "Add tests" AGENTS.md`
