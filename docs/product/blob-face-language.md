# Blob Face Language

Blob's face is part of the product identity. It should be simple enough to feel
iconic, but specific enough that Blob is recognizable without text.

## Core Face Rules

- Blob has no head shape in the main mobile surface.
- Blob is only two eyes and one mouth.
- The left eye is vertical: tall height, small width.
- The right eye is horizontal: wide width, small height.
- The eyes sit far apart.
- The mouth sits high on the character, below the eyes but not in a normal
  human-face position.
- The default face is calm, friendly, and asymmetric.
- Keep the final app version clean and premium. The concept can be rough, but
  the product face should use crisp blocky rounded-rectangle shapes rather than
  scratchy marks or soft oval emoji eyes.

The asymmetry is intentional. It makes Blob feel a little misassembled in a
charming way, which fits the quiet awkward robot personality.

## Motion Rules

Blob should feel alive through small movement, not constant animation.

- Blink both eyes sometimes.
- Blink only one eye sometimes.
- Occasionally stagger the blink: one eye closes, then the other catches up.
- Use one-eye blinks more often in thinking, confused, and working states.
- Keep idle movement slow and subtle.
- Avoid hyperactive blinking or constant face switching.
- Make the primary pose for each state readable before adding variant motion.
  Blob should not need labels for `thinking`, `confused`, `approval`, `happy`,
  or `error` to feel different.

When Blob speaks, the mouth should move. The first version can use a local
mouth pulse; later versions should be driven by voice amplitude, word timing, or
visemes from the speech provider.

## Animation Tooling Direction

The production Blob face should move to Rive once the core visual identity is
clear enough to animate properly.

Rive is the preferred long-term tool because Blob is a character, not a static
icon. The face needs art-directed transitions, state machines, held poses,
blinks, micro-reactions, and mouth movement that can be tuned visually instead
of only through code constants.

The old React Native SVG prototype is removed from the mobile app. The app
should use Rive for the face, or draw no face when a real Rive file is missing
or broken. Do not reintroduce a code-driven face fallback just to avoid blank
space; a bad Blob face hurts the product more than an empty reserved area.

Expected Rive state machine inputs:

- `face_state`: broad server-owned state such as `sleeping`, `listening`,
  `thinking`, or `speaking`
- `is_speaking`: boolean for mouth movement
- `voice_level`: number for future audio-driven mouth intensity
- `blink`: trigger for intentional blink moments
- `quirk`: trigger for rare weird micro-expressions
- `mood_intensity`: number for small expression strength changes

Keep the server as the owner of business meaning. Rive owns the visual motion
inside those states.

## First Rive Contract

The first mobile implementation supports two face renderer modes:

- `rive`: production animation path.
- `none`: reserve Blob's space but draw no face.

Use these mobile environment variables:

```text
EXPO_PUBLIC_BLOB_FACE_RENDERER=rive
EXPO_PUBLIC_BLOB_RIVE_URL=https://example.com/blob.riv
EXPO_PUBLIC_BLOB_RIVE_ARTBOARD=Blob
EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE=BlobFace
```

Rive is a native React Native dependency, so it requires an Expo development
build. Expo Go can still be useful for blank-face layout checks, but it should
not be treated as the production Rive test surface.

The first `.riv` file should be built from vector shapes in Rive. It does not
need PNG image assets. Blob's face is graphic: two blocky eyes and one mouth.
Use referenced image assets only if a future direction proves they are needed;
the first character system should stay vector so it scales cleanly, transitions
smoothly, and remains easy to tune.

Recommended Rive setup:

- Artboard: `Blob`
- State machine: `BlobFace`
- Number input: `face_state`
- Boolean input: `is_speaking`
- Number input: `voice_level`
- Trigger input: `blink`
- Trigger input: `quirk`
- Number input: `mood_intensity`

The mobile app currently sends this `face_state` number mapping:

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

The state machine should make transitions smooth. Do not snap between unrelated
static faces. Blob should feel like one character changing expression, not like
the app is swapping stickers.

## Expression Variants

Each face state can have multiple variants. The server owns the broad state,
while the client can pick a small visual variant inside that state.

Examples:

- `listening`: curious wide eye, focused narrow eye
- `thinking`: tiny calculation, side-eye processing
- `happy`: small friend smile, bigger proud smile
- `confused`: tilted eye, uneven mouth
- `knocked_out`: dim flattened eyes, slumped asymmetric face

Future response shape may include:

```json
{
  "face_state": "thinking",
  "face_variant": "tiny_calculation",
  "face_intensity": 0.6
}
```

Until the server sends variants, the mobile client should render the primary
variant for each state. Do not randomly rotate variants during normal use; Blob
should feel like one stable character, not a face generator.

## State Guidance

- `sleeping`: reduced, quiet, still asymmetric, almost no motion.
- `waking`: one eye opens first, then the face collects itself.
- `knocked_out`: not sleep. Dim, paused, mic closed, current context preserved.
- `idle`: the recognizable default Blob face.
- `listening`: attentive, slightly larger left eye, right eye a little thicker.
- `thinking`: uneven and quirky; one-eye blinks are welcome.
- `speaking`: eyes mostly stable, mouth moves.
- `happy`: mouth can widen, but do not make Blob permanently grin.
- `confused`: tilt and asymmetry are useful, but stay kind.
- `concerned`: softer, lower energy, never melodramatic.
- `error`: clear but not scary.

## Design Cautions

- Do not center both eyes into a normal emoji face.
- Do not use soft oval eyes as the default. Blob's eyes should feel more like
  clean rounded blocks: graphic, minimal, and a little mechanical.
- Do not give Blob a generic round head unless the product direction changes.
- Do not make the mouth huge in every state; save the wide smile for moments.
- Do not over-animate. Blob should feel quietly alive, not like a mascot.
- Do not make the eyes drift inward. The far-apart vertical-left/horizontal-right
  eye spacing is part of Blob's silhouette.
- Do not let mobile invent business meaning. The server still owns face states.
