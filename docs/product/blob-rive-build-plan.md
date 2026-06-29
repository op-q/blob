# Blob Rive Build Plan (Pixel-Art Starter)

Beginner-friendly, step-by-step plan to build the first `blob.riv` from scratch in
the Rive editor. This is the prototype: a blocky pixel-feel Blob that wires into
the app today. The premium clean-vector version comes later — the contract
([`blob-face-language.md`](./blob-face-language.md)) does not change.

Rule of thumb: **build 5 states well before building 15.** Get idle → sleep →
listen → think → speak readable and transitioning smoothly, ship it into the app,
then add the rest.

## 0. Setup (once)

- [ ] Make a free Rive account, open the editor (web is fine).
- [ ] New file → new **Artboard**. Name it exactly `Blob`. Size 512×512.
- [ ] Drag a guide so the blob sits centered with headroom for props/Z's above.
- [ ] Pixel feel: draw with **rectangle shapes** (vector squares), not the pen
      tool. Keep corners square-ish. Snap to a coarse grid so edges look blocky.
      This keeps it pure vector (no PNG), so it scales and stays a clean `.riv`.
      (If you'd rather draw real pixels in Aseprite and import the PNG, you can —
      but vector blocks are simpler and match the "no image assets" note.)

## 1. Draw the pieces (Design mode)

Draw each piece as its own shape, then name and group it. Order matters for
layering (later items draw on top).

- [ ] **Body** — one rounded-rectangle slime. Slightly wider than tall. Group → `Body`.
- [ ] **LeftEye** — a *tall narrow* rectangle. Place it left, high.
- [ ] **RightEye** — a *wide short* rectangle. Place it right, high. Far apart.
- [ ] **Mouth** — a small rectangle, placed **high** (not centered low). Group the
      three under `Face`.
- [ ] **ArmL / ArmR** — two short stub rectangles on the body sides. Group each so
      you can rotate from the shoulder (set the group's origin at the shoulder).
- [ ] **Props** group (start empty/hidden): `Nightcap`, `Glasses`, `Magnifier`,
      `Hat`, `Cartridge`. Draw them small, set opacity 0 by default.
- [ ] **Effects** group (hidden): `Zzz` text/shapes for sleep, `Dizzy` spiral for
      knocked_out/error.

Final hierarchy:

```text
Blob (artboard)
└─ Root (group — squash/stretch the whole blob here)
   ├─ Effects (Zzz, Dizzy)        ← top
   ├─ Props (Nightcap, Glasses, Magnifier, Hat, Cartridge)
   ├─ Face (LeftEye, RightEye, Mouth)
   ├─ ArmL
   ├─ ArmR
   └─ Body                        ← bottom
```

Put everything under one `Root` group so a single squash/stretch animates the
whole creature (key the energy axis here later).

## 2. First animations (Animate mode → Timelines)

Make each as its own timeline. Keep them short (~1s) and **loop the idle ones**.
For pixel snappiness, select keyframes and set interpolation to **Hold (stepped)**
for poses, and snap positions to whole pixels — avoid smooth cubic tweens.

- [ ] **idle** (loop) — Body scales 100%→101%→100% (slow breathe). One slow blink
      every couple seconds (LeftEye + RightEye height → 0 → back). Mid energy.
- [ ] **sleep** (loop) — Body squashes into a puddle (wide/short), eyes held shut,
      `Nightcap` opacity 1, `Zzz` floats up and fades, loop.
- [ ] **listen** — Body perks up (slightly taller), leans a few px toward viewer,
      LeftEye a touch bigger. Short, settles into a gentle hold.
- [ ] **think** — Look up/side (shift Face up a few px), one-eye blinks,
      `Magnifier` fades in. A little uneven.
- [ ] **speak** — Mouth opens/closes in a small loop. (The app will drive intensity
      via `is_speaking` / `voice_level` — for now just author a believable loop.)
- [ ] **blink** (one-shot, ~6 frames) — both eyes height → 0 → back. Used by the
      `blink` trigger.

Do not build all 15 yet. These five + blink prove the pipeline.

## 3. State machine `BlobFace`

- [ ] In the state machine, create the inputs **exactly** (names + types matter —
      the app sends these):
  - `face_state` — Number
  - `is_speaking` — Boolean
  - `voice_level` — Number
  - `energy` — Number
  - `prop` — Number
  - `mood_intensity` — Number
  - `blink` — Trigger
  - `quirk` — Trigger
- [ ] **Layer 1 — States.** Drop each timeline (idle/sleep/listen/think/speak) as a
      state. Add transitions from **Any State** into each, with condition
      `face_state == N`:
  - `0` sleep, `3` idle, `4` listen, `5` think, `6` speak (the five you built).
      Leave the other numbers mapping to `idle` for now so nothing breaks.
- [ ] Set the **default/entry** state to `idle` (or `sleep` — your call; the server
      starts Blob sleeping, so `sleep` matches reality).
- [ ] Give transitions a short duration (~120ms) so states blend, not snap-cut.
- [ ] **Layer 2 — Blink.** Separate layer: Any State → `blink` timeline on the
      `blink` trigger, back to exit. Layers play on top, so blinks work in any state.
- [ ] **Layer 3 — Mouth (later).** When you're ready, drive mouth open amount from
      `voice_level` with a 1D blend, gated by `is_speaking`.

`face_state` number → state (full map for later; only 0/3/4/5/6 need real states
now):

```text
0 sleeping  1 waking   2 knocked_out  3 idle    4 listening
5 thinking  6 speaking 7 focused      8 working  9 waiting_for_approval
10 happy    11 confused 12 concerned   13 done    14 error
```

`prop` enum (for later, driven by `prop` number):
`0 none, 1 glasses, 2 book, 3 magnifier, 4 hat, 5 cartridge, 6 nightcap, 7 dizzy`.

## 4. Export and wire into the app

- [ ] In Rive: **Export → `.riv` (for runtime)**. Save as `blob.riv`.
- [ ] Host it somewhere the device can reach (any static URL works for testing).
- [ ] Set the mobile env (Expo dev build required — Rive is a native dep):

```text
EXPO_PUBLIC_BLOB_FACE_RENDERER=rive
EXPO_PUBLIC_BLOB_RIVE_URL=<url to blob.riv>
EXPO_PUBLIC_BLOB_RIVE_ARTBOARD=Blob
EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE=BlobFace
```

- [ ] Run the mobile dev build. Talk to Blob; watch the face change as the server
      sends `face_state` (sleep on launch → wake → listen/think/speak in a turn).
- [ ] If the `.riv` is missing or fails to load, the app renders reserved blank
      space on purpose — no code-drawn face. So a blank box means "fix the URL /
      input names," not "the renderer is broken."

## 5. Common beginner gotchas

- Input **names and types must match exactly** — a typo means the app sets nothing
  and Blob just sits in the entry state.
- If a transition never fires, check it's coming from **Any State** and the
  condition is `face_state == N` (number compare, not a trigger).
- Keep origins right: rotate arms from the shoulder, squash the body from `Root`,
  or pieces fly off.
- Snap to whole pixels and use **Hold** interpolation to keep the pixel look; cubic
  easing makes it feel smooth/soft, which fights the pixel feel.
- Build **pose-readable first**: each state should be recognizable as a still frame
  before you add motion or props.

## 6. After the starter works

Add states in this order (cheapest payoff first): `waking (1)`, `done (13)`,
`happy (10)`, `working (8)`, `focused (7)`, then `waiting_for_approval (9)`,
`confused (11)`, `concerned (12)`, `knocked_out (2)`, `error (14)`. Wire `energy`
as a real axis (puddle↔stretch) and `prop` once a few states feel alive.
