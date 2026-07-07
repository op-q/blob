---
name: blob-research-frontier
description: >
  Load when choosing what to build beyond the current sprint, evaluating a
  novel idea, or asked "what would make Blob state-of-the-art". Owns the two
  owner-chosen frontier tracks (the companion feel: one personality-stable
  conversation over many background workers; self-building connectors with a
  reviewer-AI gate), the evidence bar for claiming results, and the idea
  lifecycle. Triggers: "research", "frontier", "novel", "state of the art",
  "is this idea worth building", "reviewer AI", "self-building connectors",
  "companion feel".
---

# Blob Research Frontier

Where this project can advance the state of the art, per the owner
(2026-07-03): **the companion feel** and **self-building connectors**. Plus
the methodology that turns a hunch into an accepted result here. Everything
in this skill is `open` by definition — nothing here is shipped doctrine.

## When NOT to use this skill

- Current sprint execution → `blob-autopilot-campaign` / `docs/product/mvp-demo.md`
- Settled architecture questions → `blob-architecture-contract`
- Proving a bug hypothesis → `blob-debugging-playbook` methods.md

## Track 1 — The companion feel ("infinite pile, tiny interface")

**Claim to beat:** assistants expose scale as UI (dashboards, threads, agent
panels). Blob's bet: millions of notes/connectors/tasks behind ONE
personality-stable conversation (`docs/product/companion-thesis.md`;
`AGENTS.md` Product Thesis).

**Why current SOTA fails:** multi-agent products leak coordination into the
user's lap (pick an agent, watch a queue); character products have no real
operator capability; operator products have no character. Nobody holds
personality-stable truthful voice UNDER concurrent background work.

**This repo's specific assets:** server-owned response contract with
`speech`/`content` split (personality never garbles data); post-model
truthfulness guards; `response_source` observability; the background work
lane; task capsules; a personality with engineering rules around it
(`blob-personality-voice`).

**First three steps in this repo:**
1. Extend the two-lane loop so Blob TALKS while work runs: today the ack is
   canned and runs are serialized (`server/assistant_api/background_work.py`
   global lock) — measure turn latency while a work run is active, then
   remove the lock for read-only runs (checklist M10 "durable queued tasks"
   is the bigger sibling).
2. Render `content` + work-run status on mobile (checklist M8 open box) —
   the feel does not exist until a phone shows it.
3. Add the proactive follow-up ("your PR went green") from a watched work
   run (M10 box), through the existing nudge path so it stays voice-safe.

**You have a result when:** a phone demo sustains ≥3 concurrent background
threads while the user holds an uninterrupted conversation, and a blind
reviewer of the chat log cannot find one untruthful or out-of-character
turn — measured over a scripted 10-minute session, not vibed.

## Track 2 — Self-building connectors (demand → research → reviewer gate → catalog)

**Claim to beat:** integration catalogs grow by vendor engineering. Blob's
bet (`docs/product/roadmap.md` Phase 7; checklist M9): user demand makes Blob
RESEARCH real API/MCP/OpenAPI docs, draft a catalog candidate, and a
**reviewer AI separate from Blob's brain** audits it (docs realness, action
sanity, risk tier) on top of — never instead of — deterministic admission
checks; approved connectors serve ALL users.

**Why current SOTA fails:** agent tool-use either trusts arbitrary tools
(prompt-injection surface) or requires hand-written adapters. The
missing piece is a GATED growth loop with provenance and risk tiers.

**This repo's specific assets:** the global connector catalog with
source/verification metadata and admission statuses (migrations 0004+);
first-pass docs-URL realness checks (save row 2026-06-26); MCP stdio
discovery normalizing tool schemas + auto risk classification
(`server/connectors/mcp.py`); `ConnectorExecutor` policy/approval spine that
discovered tools already flow through.

**First three steps in this repo:**
1. Expose approved MCP execution on a real surface (terminal command) — M9's
   first box; everything downstream is untestable without it.
2. Build the research step: gap detected → fetch candidate docs → draft a
   catalog row with provenance (extends the existing admission flow;
   `web_search` connector is the fetch tool).
3. Add the reviewer gate as a SECOND reasoning call with a different system
   contract and no conversation state, emitting a structured
   approve/reject + reasons persisted onto the candidate row
   (`status_message`/`verification_*` columns exist).

**You have a result when:** a service Blob has never seen goes from a user
request to an approved, policy-gated first action in one conversation with
zero new server code, and the reviewer gate demonstrably REJECTS a planted
bad candidate (fake docs URL, over-broad write action) in the same run.

## The evidence bar (methodology — applies to both tracks)

1. **Hypothesis predicts numbers first.** Write the measurable prediction
   before running (precedent: the num_predict diagnosis — see
   `blob-debugging-playbook` methods.md recipe B).
2. **One mechanism must explain ALL observations, including negatives.**
3. **Adversarial refutation before adoption:** every claimed result gets an
   assigned attempt to break it (the reviewer-gate planted-candidate test is
   this pattern; for feel claims, the blind log review is).
4. **Idea lifecycle:** experiment behind an env flag (`blob-config-catalog`
   add-a-var checklist, class `experimental`) → measured against a stated
   threshold → adopted (flag becomes default + docs + save row) or retired
   (flag removed + failure-log entry in `blob-debugging-playbook` so it isn't
   re-proposed). Precedent for retirement done right: the canned-reflex
   removal and the Quiet Keeper replacement are both logged, not just deleted.
5. **Where good ideas came from historically** (save-file evidence): live user
   frustration turned into instruments (`response_source`, chat logs), and
   owner product statements turned into specs the same day (autopilot.md,
   mvp-demo.md). Watch those two channels, not conference papers.

## Provenance and maintenance

- Owner frontier choice: this file, stated 2026-07-03 (re-ask if the sprint
  or roadmap End Goal changes).
- Phase 7 pipeline text: `grep -n -B2 -A10 "reviewer AI" docs/product/roadmap.md`
- M9/M10 boxes: `grep -n -A8 "Self-building pipeline\|Multi-step work" docs/checklist.md`
- Background-lane lock still global? `grep -n "_execution_lock" server/assistant_api/background_work.py`
