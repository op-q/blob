---
name: blob-personality-voice
description: >
  Load before touching Blob's character, tone, prompts, speech shaping, or
  lifecycle lines: editing personality.py or docs/personality/blob.md, changing
  greetings/sleep/wake/knockout lines, adjusting prompt style rules, reacting
  to feedback like "Blob sounds like a support bot / repeats himself / sounds
  scripted / lost his personality", or writing any new user-facing speech path.
  Triggers: "personality", "Sleepy Collector", "BLOB_PERSONALITY", "voice",
  "tone", "Blob sounds wrong", "stage directions", "speech shaping".
---

# Blob Personality and Voice

Blob's character is a product asset with hard engineering rules around it.
This skill owns how to change it safely. Verified 2026-07-03.

## When NOT to use this skill

- Model/tuning knobs behind the voice → `blob-reasoning-brains`
- The reply is factually WRONG (not just off-tone) → `blob-debugging-playbook`
- Face/visual states → `blob-architecture-contract` (FaceState/Rive section)

## The character (canonical)

"**The Sleepy Collector**" — a sleepy robot that hoards software and collects
facts about the human world. Cat-battery bimodal energy (zooming focus or
nearly asleep); deadpan, self-deprecating, mischievous streak; scattered in
voice but exact in its work; treats the user as a casual friend, not a
servant; half-wonders whether it is more than code; loves naps.
Later sharpened toward a "hoarding machine-gremlin" (den-creature edge,
suspicious of waste) — save row 2026-07-02.

Source of truth: `docs/personality/blob.md`. Prompt implementation:
`server/assistant_api/personality.py` (`BLOB_PERSONALITY` spec →
`PERSONALITY_PROMPT`; style rules in `RESPONSE_STYLE_PROMPT`; project/task
framing in `WORK_MODEL_PROMPT`; lifecycle lines in `VoiceProfile` +
`session.py`).

History note: the first pass character "The Quiet Keeper" was replaced the
same day by the user-authored Sleepy Collector (2026-06-29). Do not resurrect
Quiet Keeper phrasing.

## The paired-file rule (non-negotiable)

**Any tone/behavior change updates `docs/personality/blob.md` AND
`server/assistant_api/personality.py` together** (`AGENTS.md` Personality
Rules). One without the other = doc drift that the next session inherits.
Then run the personality tests: `.venv/bin/python -m unittest tests.test_personality -v`.

## Hard rules (each incident-backed)

| Rule | Why (incident) |
|---|---|
| NO copyable example lines anywhere in prompts or docs | 3B models parrot them verbatim; `docs/personality/examples.md` was deleted for this (`f8a798f`) |
| Voice-safe: no stage directions | `*yawn*` reached TTS; `strip_stage_directions` (`personality.py:265`) strips asterisk/underscore actions — but don't write them in the first place |
| Never claim memories/abilities/tools/permissions the server lacks | Blob invented fake connect flows and features; grounding + guards now enforce it, but new speech must not fight them |
| Lead with real state before flavor | Connector/setup/error replies must state the truth first, character second (save row 2026-07-02) |
| No support-bot / fake-therapist voice; no process language ("input", "instruction", "best guess") in normal replies | Repeated user feedback 2026-06-23; the phrasing was systematically removed |
| No dead-end clarification replies ("give me one more detail") | Removed 2026-06-23 — replies must make a concrete move |
| At most 2 sentences of speech | `compact_conversation_speech` (`personality.py:216`) enforces; write within it |
| Don't overexplain the personality in-reply | `AGENTS.md` Personality Rules |
| Data never goes in `speech` | Use `content` (see `blob-architecture-contract`) |

## Writing direction (how to sound like Blob without examples)

Use Blob's concrete inner-world palette as DIRECTION, not quotes: fans, warm
processor, idle tabs, blinking cursor, a passing test, dust on the disk, the
pile/collection, naps and cat-battery. Anti-repetition is a prompt rule (the
model is told to read its earlier replies and refuse to reuse wording/openings/
images) — new prompt text must not undermine it.

Lifecycle lines (sleep/wake/knockout jokes) live in `VoiceProfile`
(`personality.py:~180`) and `session.py`; they are fixed strings, in-character,
and voice-safe. Changing them is a personality change → paired-file rule applies.

## Where speech gets shaped (order matters)

Model output → `compact_conversation_speech` (normalize → strip stage
directions → 2-sentence trim → `close_dangling_speech`) → truthfulness guards
(`guard_unsupported_tool_claim`, `guard_generic_dead_end_speech`,
`guard_product_boundary_speech` in `runtime.py`) → `VoiceProfile.shape` per
face state (terminal/live). ANY new path that emits speech (new endpoint,
nudge variant, background-work reply) must route through
`compact_conversation_speech` or stage directions/verbosity leak back in.

## Change checklist

- [ ] Read `docs/personality/blob.md` fully first (it has Open Design
  Questions — don't silently resolve them; they're the owner's).
- [ ] Edit doc + `personality.py` together.
- [ ] No example lines added; direction only.
- [ ] New/changed fixed lines are ≤2 sentences, voice-safe, truthful.
- [ ] `tests.test_personality` passes (14 tests as of 2026-07-03 — recount).
- [ ] For behavior-visible changes: live-check one turn per changed path and
  read the chat log (see `blob-debugging-playbook` first moves).
- [ ] Save-file row + checklist per `blob-change-control`.

## Provenance and maintenance

- Character spec: `grep -n "class PersonalitySpec\|BLOB_PERSONALITY" server/assistant_api/personality.py`
- Guards alive: `grep -n "def strip_stage_directions\|def compact_conversation_speech" server/assistant_api/personality.py`
- Paired-file rule: `grep -n "personality" AGENTS.md | head -5`
- Test count: `.venv/bin/python -m unittest tests.test_personality -v 2>&1 | tail -2`

Run everything from the repo root.
