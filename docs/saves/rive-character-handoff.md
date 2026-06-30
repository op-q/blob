# Handoff: Blob Rive Character (Claude → Codex)

You are continuing work on **Blob**, a server-first assistant. Claude ran out of
tokens mid-project; pick up here.

## Read first (in order)
1. `AGENTS.md` — canonical repo guide.
2. `docs/saves/blob-version-history.md` — current save + full message log of this session.
3. `docs/personality/blob.md` — Blob's character: **The Sleepy Collector**.
4. `docs/product/blob-face-language.md` — the visual design source of truth
   (rewritten this session; the full state catalog + Rive contract live here).

## Context (what just happened)
- Brain = local Ollama `llama3.2:3b` in **CPU mode** (this machine's CUDA is
  broken; run `scripts/ollama-cpu.sh` or `CUDA_VISIBLE_DEVICES="" ollama serve`).
- Personality locked as the Sleepy Collector and tuned (model-first routing,
  no roleplay asterisks, in-character capability). 201 tests pass.
- Visual form DECIDED: Blob is a **full-body slime** — rounded squashy body + the
  asymmetric face (tall-left / wide-right eyes) + two little arms + mood props.
  NOT face-only, NOT humanoid.

## The task: wire up the Rive character

Blob has 15 server-owned states (`FaceState` in
`server/assistant_api/session.py`): sleeping, waking, knocked_out, idle,
listening, thinking, speaking, focused, working, waiting_for_approval, happy,
confused, concerned, done, error. Mobile already drives a Rive contract
(`apps/mobile/src/components/BlobRiveFace.tsx`): artboard `Blob`, state machine
`BlobFace`, inputs `face_state` (0–14), `is_speaking`, `voice_level`.

Per-state body/face/prop/motion is fully specified in
`docs/product/blob-face-language.md` — follow it exactly.

### Code work for you (Codex)
1. **Extend the response contract** (server-owned) to optionally carry
   `energy` (0–1 cat-battery axis), `prop` (enum 0–7: none/glasses/book/
   magnifier/hat/cartridge/nightcap/dizzy), and optional `face_variant` /
   `face_intensity`. Keep `face_state` as the required field. Update
   `AssistantResponse` and the serializers in `server/assistant_api/http.py`.
   Default `energy`/`prop` per state can live client-side in the `.riv` for v1, so
   make the server fields OPTIONAL and additive — do not break existing clients.
2. **Add the new Rive inputs** to the mobile renderer
   (`BlobRiveFace.tsx` / `BlobFaceSurface.tsx`): `energy`, `prop`,
   `mood_intensity`, and the `blink` / `quirk` triggers. Derive sensible defaults
   per `face_state` from the doc's State Catalog when the server omits them.
3. **Desktop**: the desktop overlay (`apps/desktop`) should render the same Rive
   character driven by the same contract. Wire it to the live face_state.
4. **Keep the `face_state` number mapping in sync** with the `FaceState` enum
   (0 sleeping … 14 error). Add a test that the mapping and the enum agree so they
   never drift.
5. **Placeholder `.riv`**: provide wiring + a minimal placeholder artboard path so
   the integration is testable before final art lands. If no real `.riv` is
   configured or it fails, render reserved BLANK space — never a code-driven face
   fallback (existing rule).

### Art work (NOT code — flag for the human/designer)
The actual `.riv` (slime body, poses, blinks, prop layer, transitions) is authored
in the **Rive editor** exposing the inputs above. Vector shapes, no PNGs. The
state machine must transition smoothly (one creature changing, not sticker swaps).

## Validation
- `python3 -m unittest discover -s tests` (expect ~201 passing; add tests for the
  contract + mapping).
- `npm run mobile:typecheck` and `npm run desktop:typecheck`.
- Don't start dev servers automatically (repo rule).

## Then update
- Append a row to `saves/blob-version-history.md` Message Log and update the
  Current Save if focus changes.

## Open follow-ups after Rive (from the personality session)
- Ask + store the user's name on first meeting (storage + first-run flow).
- Optionally model-vary the fixed lifecycle lines.
