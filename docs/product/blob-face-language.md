# Blob Character & Face Language

Blob's body and face are core product identity. This document is the source of
truth for how Blob looks and moves. Code should reflect it; change it when the
desired character changes.

Blob's personality is **The Sleepy Collector** (see
[`../personality/blob.md`](../personality/blob.md)): a sleepy software-hoarding
little robot, self-deprecating and deadpan, curious about the human world, runs
on cat-battery (zoomies or asleep). The visual character must express that.

## Form: Red-Panda Slime (decided direction)

Blob is a small rounded **slime/blob body** with **red panda characteristics** —
red panda ears on top and red panda fur markings on its face — plus two little
stubby arms. Not a floating face; not a humanoid robot; not a plain slime either.
A slime that happens to be a sleepy little red panda.

The seed of this is the hand-drawn logo
([`../../apps/web/public/images/logo.png`](../../apps/web/public/images/logo.png)):
a red panda face pouring out into a swirl of slime/tentacles, wearing a tiny
vented hat. Blob keeps that soul — the red panda face and markings — on a simpler,
animatable slime body.

Why a body, not just a face: the personality is physical. Blob naps (melts into a
puddle), hoards (sits on its little pile, hugs a tool), pulls props out of itself
by mood, stretches tall in a zoomie and melts when sleepy, and fidgets its arms
when awkward. A face alone cannot show any of that.

- One rounded, slightly wobbly slime body. It can squash, stretch, droop, and
  puddle. The silhouette is the brand.
- Two red panda ears on top (pointed, fur-tufted, dark-edged). They tilt, flick,
  and droop with mood/energy, so they read as part of the slime, not a hat.
- Two short arms that can hold props, gesture, fidget, shrug, and rub eyes.
- The red panda face sits on the body (see Face below) and stays the recognizable
  signature.
- **Mostly creature, tiny tells.** Blob reads as a soft critter first; its
  robot-ness shows only in small tells (the little vented hat, faintly-lit eyes).
  Cozy over sci-fi — WALL-E warmth, not a gadget.
- Premium and clean: crisp rounded-vector shapes with a slight hand-drawn line
  quality carried from the logo, not scratchy and not emoji-soft.

## Palette

The red panda merge sets the color, so Blob is not a random slime color.

- Body: warm **rust / chestnut** slime.
- Face patches and muzzle: **cream**.
- Ear-tips, tear-track streaks, arms/lower body, and nose: **dark brown**.
- Energy can warm or cool this slightly (embers when asleep, brighter when
  zooming) but the rust/cream/dark identity stays fixed.

## Face (sits on the body)

- A red panda face: two eyes, cream muzzle, small dark nose, cheek fluff, and the
  rust **tear-track streaks** running down from the eyes. The mouth sits fairly
  high on the muzzle.
- Signature asymmetry lives in the eyes: the left eye tends to sit **half-lidded /
  sleepy** while the right stays open, so Blob always looks a touch drowsy and a
  touch lopsided. Never drift both eyes into a symmetric, wide-awake emoji face.
- Eyes are soft and rounded (not mechanical blocks), but may carry a **faint inner
  light** as a quiet robot tell.
- Default face is calm, friendly, and a touch sleepy.

## Energy axis (bimodal: cat-battery)

A single `energy` value drives the body between two poles. This is central to the
character, so build it as a real axis, not a state.

- Low energy: melts, droops, eyelids heavy, puddle posture, slow.
- High energy: stretches tall, leans in, quick small bounces, wide eyes.
- Most of the time it sits low-to-mid and drifts toward sleep.

## Props (pulled from the body by mood)

Blob reaches into itself and pulls out a prop. Props are a layer, driven by a
`prop` input, defaulting per state but later server-controllable.

- `none` — default
- `glasses` — focused / working / reading carefully
- `book` — curious about humans / explaining something it learned
- `magnifier` — thinking / searching
- `hat` (tiny) — happy / done / playful
- `cartridge` — a software "treasure": collector joy on a new tool, and the thing
  it holds out during waiting_for_approval
- `nightcap` — sleeping (with floating Z's)
- `dizzy` — spiral/dazed overlay for knocked_out and error

Keep props rare and meaningful. Blob is not a prop machine; a prop is a small
delight, not constant.

## Rive Contract

Server owns business meaning (the state). Rive owns the visual motion inside it.

- Artboard: `Blob`
- State machine: `BlobFace`
- Number input `face_state`: 0–14 (mapping below) — the broad server-owned state.
- Boolean input `is_speaking`: mouth movement.
- Number input `voice_level`: 0–1 audio-driven mouth intensity.
- Number input `energy`: 0–1 cat-battery axis (asleep/puddle → zoomie/stretched).
- Number input `prop`: which prop is out (enum below).
- Number input `mood_intensity`: 0–1 expression strength.
- Trigger `blink`: intentional blink.
- Trigger `quirk`: rare weird micro-expression (a hiccup, a tool peeks out, a
  half-yawn).

`prop` enum: `0 none, 1 glasses, 2 book, 3 magnifier, 4 hat, 5 cartridge,
6 nightcap, 7 dizzy`.

`face_state` mapping (what the mobile app already sends):

```text
0  sleeping
1  waking
2  knocked_out
3  idle
4  listening
5  thinking
6  speaking
7  focused
8  working
9  waiting_for_approval
10 happy
11 confused
12 concerned
13 done
14 error
```

v1: the server always sends `face_state` and may optionally send `energy`,
`prop`, `face_variant`, and `face_intensity` in the response contract. Clients
derive default `energy`, `prop`, and `mood_intensity` per state from the table
below when those optional fields are absent.

## State Catalog (face + body + prop + motion)

Each state is one character changing, never a swapped sticker. Transitions must be
smooth.

- **sleeping (0)** — body puddled/curled, nightcap, floating Z's, eyes shut.
  energy ~0. Almost no motion, slow breathing rise/fall.
- **waking (1)** — one eye cracks open first, body slowly inflates from puddle,
  a tired stretch. Low energy rising. Grumpy good-morning beat.
- **knocked_out (2)** — slumped to one side, dizzy spiral overlay, eyes flat/dim,
  arms limp. energy ~0, but distinct from sleep (no nightcap, no Z's; dazed).
- **idle (3)** — recognizable default Blob, gently awake, low-mid energy, slow
  blink, occasional tiny droop toward sleep.
- **listening (4)** — leans in, slightly larger left eye, body perked, an arm
  maybe cupped. mid energy.
- **thinking (5)** — uneven quirky face, one-eye blinks, looks up/side, often
  pulls the `magnifier`. mid energy.
- **speaking (6)** — eyes mostly stable, mouth moves with `is_speaking` /
  `voice_level`, small arm gestures.
- **focused (7)** — pulls `glasses`, narrows eyes, body still and upright,
  mood_intensity up. The "locked in" pose.
- **working (8)** — sleeves-up energy, maybe `glasses`, small busy bounce, a tool
  cartridge being slotted; arms active.
- **waiting_for_approval (9)** — holds a `cartridge`/treasure out toward the user
  with both arms, hopeful tilt, waiting. The "can I? please?" pose.
- **happy (10)** — body bounces, brief wide mouth (not a permanent grin), maybe a
  tiny `hat`, high energy flicker.
- **confused (11)** — head/body tilt, uneven mouth, one arm scratching, a small
  shrug. Stay kind, not distressed.
- **concerned (12)** — softer, lower, leans back a touch, arms drawn in. Never
  melodramatic.
- **done (13)** — satisfied little settle, brief `hat` tip or a proud small puff,
  then drifts back toward idle/sleepy.
- **error (14)** — `dizzy` overlay, a small recoil/glitch shudder, flat eyes.
  Clear but not scary; can self-deprecate ("ugh, that's on me").

## Lifecycle Mapping (ties to personality)

- Going to sleep → sleeping pose; "Finally. Going back to sleep."
- Waking from sleep → waking; grumpy good-morning.
- Knocked out → knocked_out; deadpan "thanks for that."
- Waking from knockout → brief knocked_out → idle; "still a little offended."
- New tool connected (collector joy) → happy flicker holding a `cartridge`.

## Motion & Caution Rules

- Alive through small movement, not constant animation. Slow idle, subtle drift.
- Blink both eyes, sometimes one; stagger blinks; one-eye blinks more in thinking,
  confused, working.
- Make each state's primary pose readable without a label before adding variants.
- Do not over-animate or swap stickers; Blob is one creature changing.
- Do not center the eyes into an emoji face or drift them inward.
- Keep the wide mouth for moments; default mouth is small.
- Props are rare delights, never constant.
- The app must not invent business meaning; the server owns `face_state`.
- If no real `.riv` is configured or it fails, render reserved blank space — never
  a code-driven fallback face. The only allowed exception is the approved static
  mascot fallback below.

## Renderer Modes (mobile)

```text
EXPO_PUBLIC_BLOB_FACE_RENDERER=rive   # or "none" to reserve space with no face
EXPO_PUBLIC_BLOB_FACE_FALLBACK=       # "mascot" for the approved static image; blank default
EXPO_PUBLIC_BLOB_RIVE_URL=https://example.com/blob.riv
EXPO_PUBLIC_BLOB_RIVE_ARTBOARD=Blob
EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE=BlobFace
```

### Static Mascot Fallback Policy

Rive stays canonical; the server-owned `face_state` + visual-field contract is
unchanged. When Rive is off, unconfigured, or fails, the reserved face space is
blank by default. Setting `EXPO_PUBLIC_BLOB_FACE_FALLBACK=mascot` may render
exactly one product-approved static mascot image (a plain image inside the same
reserved space) instead:

- No animation, no face-state mapping, no per-state sprites — the flag must
  never grow variants.
- Until the owner approves an actual pixel-art Blob asset and it is checked in
  under `apps/mobile/assets/images/`, the mascot slot stays empty and the
  fallback renders blank even with the flag on.
- The login cat artwork stays login-only; it is not the mascot.

Rive is a native dependency (Expo dev build required). The first `.riv` should be
built from vector shapes (no PNG assets) so it scales and transitions cleanly.

## Build Split (who does what)

- Ready-to-paste pixel-art image-generator prompts for every state and variant
  live in [`sprites/`](sprites/) (one doc per `face_state`, self-contained prompt
  per `face_variant`).
- The actual `.riv` artboard, poses, and animation are authored in the **Rive
  editor** (visual art work), exposing the inputs above.
- Code work (Codex): extend the response contract for `energy`/`prop`/variant,
  pass them through mobile/desktop renderers, keep the `face_state` mapping in
  sync with the `FaceState` enum, and provide a placeholder `.riv` wiring so the
  integration is testable before final art lands.
