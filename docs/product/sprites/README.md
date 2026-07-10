# Blob Sprite Prompts (pixel art)

This folder holds ready-to-paste image-generator prompts for Blob's pixel-art
sprites, one doc per `face_state`, with a prompt per variant of that state.

- Canonical look and motion rules: [`../blob-face-language.md`](../blob-face-language.md)
- Personality: [`../../personality/blob.md`](../../personality/blob.md)
- Seed artwork: [`../../../apps/web/public/images/logo.png`](../../../apps/web/public/images/logo.png)

Every per-variant prompt in these docs is **self-contained** — it already embeds
the character definition, the global art rules, and the palette — so you can copy
one fenced block straight into an image generator. This README is the reference;
you do not need to paste it.

## Who Blob is (visual)

Blob is a **red-panda slime**: a rounded rust/chestnut slime body with two red
panda ears, red panda face markings (cream muzzle, tear-track streaks), and two
stubby arms. Mostly a soft sleepy critter with only tiny robot tells (faint
eye-glow status light, an optional tiny vented hat). Signature asymmetry is one
**sleepy half-lidded eye**. Pixel-art, cozy, deadpan — not a gadget, not a
humanoid robot.

## Palette (fixed across every sprite)

- Body: warm **rust / chestnut** slime
- Face patches and muzzle: **cream**
- Outline, ear-tips, nose, tear-track streaks, lower body/arms: **dark brown**
- No other colors. Energy may warm/cool it slightly (embers asleep, brighter
  zooming) but the rust/cream/dark identity stays fixed.

## Shared prompt header (baked into every variant prompt)

For reference, every prompt below opens with this header and then adds one
state/variant-specific line. You do not need to assemble it yourself.

```
Pixel-art game sprite of "Blob", a cute sleepy red-panda slime companion. Body: one rounded, slightly wobbly rust/chestnut slime with two short stubby arms and two pointed dark-tipped red panda ears on top. Face markings: cream muzzle patch, small dark-brown nose, cheek fluff, and rust tear-track streaks running down under each eye. Eyes are soft and rounded (never mechanical blocks) with a faint inner glow that acts as a status light; the left eye sits half-lidded and sleepy while the right eye is more open (signature lopsided look). Mostly a soft critter — only tiny robot tells. Strict palette: rust/chestnut body, cream face patches, dark-brown outline and markings, nothing else. Crisp pixel art, chunky visible pixels, no anti-aliasing, no blur, no smoothing, clean dark-brown outline around the whole silhouette. One character only, centered, fully transparent background — no scene, no floor, no UI, no text, no glow or shadow behind the character. 256x256 transparent PNG, character fills ~70-85% of the canvas with even padding. Keep the same body silhouette, ear shape/position, arm style, face layout and palette as every other Blob sprite.
```

## Global art requirements (all sprites)

- crisp **pixel art**, chunky visible pixels, **no anti-aliasing**, no blur, no smoothing
- build on a small pixel grid (~48–64px) then scale up nearest-neighbor
- one character only, centered, ~70–85% of the canvas, even transparent padding
- transparent background — no scene, no floor, no UI, no text, no glow/shadow behind Blob
- clean **dark-brown outline** on the whole silhouette
- **256×256 transparent PNG**
- **same** body silhouette, ear shape/position, eye positions, face layout, arm
  style, scale, and palette across every state. Only posture, ear tilt, eye
  expression, mouth shape, slight arm position, and mood energy change.

## Consistency workflow

Image models drift across separate calls. Generate the **idle / regular** sprite
(`03-idle.md`) first, then reuse it as a **reference image** while generating the
others so the body, ears, and palette stay identical. Keep `face_variant 0`
(the "regular"/default) of each state locked before making the fancier variants.

## State + variant index

`face_state` is the server-owned state. `face_variant 0` is always the default.

| state | face_state | variants (face_variant order) | doc |
|---|---|---|---|
| sleeping | 0 | regular, snoring, dreaming | [00-sleeping.md](00-sleeping.md) |
| waking | 1 | regular, one-eye-crack, big-stretch | [01-waking.md](01-waking.md) |
| knocked_out | 2 | regular, dizzy-spiral, reboot-glitch | [02-knocked-out.md](02-knocked-out.md) |
| idle | 3 | regular, drowsy-droop, curious-glance | [03-idle.md](03-idle.md) |
| listening | 4 | regular, leaning-in, ear-cupped | [04-listening.md](04-listening.md) |
| thinking | 5 | regular, lightbulb, searching, loading | [05-thinking.md](05-thinking.md) |
| speaking | 6 | regular, explaining, deadpan, excited | [06-speaking.md](06-speaking.md) |
| focused | 7 | regular, deep-lock | [07-focused.md](07-focused.md) |
| working | 8 | regular, tool-slotting, sleeves-up | [08-working.md](08-working.md) |
| waiting_for_approval | 9 | regular, hopeful, pleading | [09-waiting-for-approval.md](09-waiting-for-approval.md) |
| happy | 10 | regular, bounce, party-hat | [10-happy.md](10-happy.md) |
| confused | 11 | regular, head-scratch, shrug | [11-confused.md](11-confused.md) |
| concerned | 12 | regular, worried-lean | [12-concerned.md](12-concerned.md) |
| done | 13 | regular, hat-tip, proud-puff | [13-done.md](13-done.md) |
| error | 14 | regular, glitch-shudder, dizzy-spiral | [14-error.md](14-error.md) |

Filename convention: `<state>_<variant>.png` (e.g. `sleeping_quiet.png`), placed
in the matching per-state folder under `assets/mascot/` (e.g.
`assets/mascot/00-sleeping/sleeping_quiet.png`).

## Global negative prompt (append to any generation)

```
background, scene, floor, shadow behind or outside the character, gradient background, glow behind character, text, labels, watermark, multiple characters, 3D render, smooth vector art, emoji style, chibi humanoid, robot with legs, antenna, mechanical block eyes, symmetric wide-awake face, extra random props, too much detail, inconsistent body or face between states, different character per state, blurry pixels, anti-aliased edges, tiny unreadable sprite
```
