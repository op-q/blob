---
name: blob-skill-index
description: >
  The routing map for the Blob skill library. Load FIRST when starting any
  session on the Blob repo (server-first assistant operator, Python +
  Expo/Next/Electron), when unsure which skill applies, or when two skills
  seem to cover the same ground. Points every task type, symptom, and fact
  domain at exactly one owning skill. Triggers: "where do I start", "which
  skill", "new to this repo", "blob project overview".
---

# Blob Skill Index

Blob is a server-first assistant operator: the Python server owns state,
policy, approvals, and personality; a local Ollama model is the (replaceable)
brain; terminal/mobile/web/desktop are thin clients. Canonical repo contract:
`AGENTS.md` → then `docs/saves/current-handoff.md` for current state.
Library verified against the repo on 2026-07-03.

## Session start ritual (any task)

1. Read `AGENTS.md`, then the save file's `Current Save` + last ~5 Message
   Log rows.
2. `git -C <repo> status --short` and `git log origin/dev..dev --oneline`
   (preserve others' work; know what's unpushed).
3. Load the one skill below that owns your task. Before committing anything:
   `blob-change-control`.

## Route by task

| You are… | Load |
|---|---|
| Deciding if a change is allowed; committing; touching AGENTS.md/.env/migrations/policy | **blob-change-control** |
| Changing runtime routing, response contract, storage, FaceState; asking "where does this code live / why is X in-memory" | **blob-architecture-contract** |
| Facing a runtime misbehavior (canned replies, empty replies, lying, wrong time, connect failures) | **blob-debugging-playbook** (+ its failure-log.md before declaring anything "new") |
| Selecting/tuning/adding a reasoning provider; Ollama/OpenAI/cloud questions | **blob-reasoning-brains** |
| Editing character, tone, prompts, lifecycle lines; "Blob sounds wrong" | **blob-personality-voice** |
| Adding/changing a connector, action, approval, MCP source, connect flow | **blob-connector-authoring** |
| Asking what an env var does / adding one / auditing .env.example drift | **blob-config-catalog** |
| Setting up a fresh machine or fixing a broken environment | **blob-build-and-env** |
| Running any surface, deploying, EAS builds, Supabase push, finding logs/DB | **blob-run-and-operate** |
| Running/adding tests; claiming a change is validated; CI questions | **blob-validation-and-qa** |
| Writing/editing docs; save-file duty; "which doc is authoritative"; stale docs | **blob-docs-and-writing** |
| Building Milestone 12 (activity log, guardrails, task chooser, loop) | **blob-autopilot-campaign** |
| Choosing beyond-sprint work; evaluating novel ideas; reviewer-AI pipeline | **blob-research-frontier** |

## Route by symptom (fast path)

Blob "feels stupid" / scripted / repeats → **blob-debugging-playbook**.
Tests skip or counts differ → **blob-validation-and-qa** (skip trap).
`ModuleNotFoundError` / install failures → **blob-build-and-env**.
"Can I push / deploy / edit this file?" → **blob-change-control** (short
answer: push and deploys are owner-gated; work locally on the assigned `dev` or
topic-branch lane).

## One home per fact (authority table)

| Fact | Home skill | Others cross-reference only |
|---|---|---|
| Never-touch list, branch rules, commit style | blob-change-control | |
| Routing pipeline order, response contract fields, weak points | blob-architecture-contract | |
| Incident chronicle + dead ends | blob-debugging-playbook (failure-log.md) | |
| Provider selection + tuning values and WHY | blob-reasoning-brains | |
| Character rules + paired-file duty | blob-personality-voice | |
| Add-a-connector runbook + approval semantics | blob-connector-authoring | |
| Env var table + add-a-var checklist | blob-config-catalog (reference.md) | |
| Fresh-machine steps + version pins | blob-build-and-env | |
| Run/deploy commands, terminal command list, data locations | blob-run-and-operate | |
| Check ladder, expected test counts, test patterns, pin tests | blob-validation-and-qa | |
| Doc authority map, save-file duty, known-stale docs | blob-docs-and-writing | |
| M12 campaign phases and gates | blob-autopilot-campaign | |
| Frontier tracks + evidence bar | blob-research-frontier | |

Canonical facts that live in the REPO, not in any skill: the engineering
contract (`AGENTS.md`), autonomy safety (`docs/product/autopilot.md`),
sprint state (`docs/checklist.md`, `docs/product/mvp-demo.md`), personality
(`docs/personality/blob.md`). Skills tell you HOW to work with those; when a
skill and a repo doc disagree, the repo doc wins — then fix the skill.

## Library maintenance

After meaningful repo changes, re-run the "Provenance and maintenance"
one-liners at the bottom of the affected skill; fix drift in that skill only
(one home per fact). Line-number anchors into `server/assistant_api/runtime.py`
rot fastest (highest-churn file). Date-stamp any fact you update.
