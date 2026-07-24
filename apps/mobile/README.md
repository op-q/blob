# Mobile App

Expo/React Native mobile app for iOS and Android.

The app has one permanent view:

- Blob face fixed at the top
- tiny top-left logout icon
- email code auth below Blob when signed out
- temporary work components below Blob only when needed

Login is the strict shell-owned exception. After sign-in, content below Blob is
rendered from `AssistantComponent` definitions, so Blob/server responses decide
what appears there.

There is no permanent settings page. Settings appear as temporary
Blob-summoned components when useful, and the user changes them by talking or
typing to Blob. Logout is the direct escape hatch and should stay available even
if Blob is slow, busy, offline, or knocked out.

There are no permanent privacy, terms, help, billing, docs, or settings links
inside the signed-in Blob surface. Those live on the web product surface. If the
user asks, Blob can pull up a temporary read-only reference component backed by
that web content.

When the server returns `response_source=server-access-gate`, the app keeps
Blob asleep, closes the mic, hides the composer, and shows a temporary
subscription-required card. The card has no external checkout link by default;
Play-distributed builds must not steer to website payment without enrollment in
the applicable Google Play program. Returning the app to the foreground clears
the local card long enough to recheck the server, so a subscription activated
elsewhere takes effect without signing out.

The app is light-mode only for now. `app.json` pins `userInterfaceStyle` to
`light`, and `src/theme/theme.ts` is the single light palette. Keep it aligned
with the web account surface: pure white background, `#252525` for dark cards
and primary actions, `#EFEFEF` for soft fields/actions, muted grey body text,
light text for dark cards, one quiet border color, and red for danger.
Connector accents can come from connector metadata later; do not add them to
the base app palette. Do not add dark mode, system theme switching, or a theme
toggle until the core Blob loop is stable.

The face renderer is Rive-only. If a Rive file is not configured or cannot
render, the app reserves Blob's layout space and draws no face. Do not re-add a
code-driven SVG fallback; no face is better than showing a bad character.

Typography is Space Grotesk across the app. Mobile uses the five static `.ttf`
files under `assets/fonts/space-grotesk/` and embeds them through the
`expo-font` config plugin. Because this is native config, changing those files
or plugin entries requires a new development build.

The mobile app now has a small face renderer boundary:

- `EXPO_PUBLIC_BLOB_FACE_RENDERER=none` keeps Blob's layout space empty.
- `EXPO_PUBLIC_BLOB_FACE_RENDERER=rive` loads a `.riv` file from
  `EXPO_PUBLIC_BLOB_RIVE_URL`.

The expected first Rive file uses artboard `Blob`, state machine `BlobFace`, and
the inputs documented in `docs/product/blob-face-language.md`.

## Component Rules

Reusable UI components live in their own files under `src/components/`.

- `ui/Input.tsx`: soft grey rounded input using the shared mobile/web light
  styling language.
- `ui/Button.tsx`: rounded action button; current transport tones map visually
  to soft grey, dark filled, or danger.
- `assistant/*Component.tsx`: Blob-renderable dynamic components.
- `auth/LoginPanel.tsx`: strict login exception.
- `features/voice/useBlobVoice.ts`: first local mic permission and TTS layer.

The mobile app should keep rendering logic thin. When the Blob server API is
ready, it should return component definitions rather than asking the client to
invent UI state.

## Live Server Target

The mobile conversation target is a continuous WebSocket session:

```text
POST /v1/sessions
WS   /v1/sessions/{session_id}/stream
```

When Blob wakes, the app should open the mic and stream live events. When the
server emits `listening.stopped` or `mic_open: false`, the app should close the
mic immediately. Speech-to-text is not wired yet; the first stream accepts audio
chunks and final transcript events separately.

The mobile app should also support the planned knockout state. Knockout closes
the mic immediately but keeps Blob, the transcript, and any temporary component
visible. It is a quiet pause, not sleep and not a reset. The main signed-in tap
model is tap-to-wake when sleeping or knocked out, and tap-to-knockout when
awake.

Do not add a permanent signed-in Sleep button. The app should close the mic as
soon as it is backgrounded or no longer visible, then let the server mark Blob
asleep after about 15 minutes in the background. A casual spoken "sleep" from
the live mic should not end the session.

Blob speech playback should send `assistant.speech.started` and
`assistant.speech.ended`. While Blob is speaking, the app can keep sending
partial transcripts; the server may answer with `backchannel.accepted`,
`assistant.speech.duck`, or `assistant.speech.cancel` so overlap feels
conversational instead of jumpy.

## Setup

For the full fresh-computer path, Android dev builds, Rive, and troubleshooting,
see `../../docs/dev/mobile-rive-dev-build.md`.

Create `apps/mobile/.env.local` from `.env.example`:

```bash
EXPO_PUBLIC_SUPABASE_URL="https://your-project-ref.supabase.co"
EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY="sb_publishable_..."
EXPO_PUBLIC_BLOB_API_URL="http://127.0.0.1:8000"
EXPO_PUBLIC_BLOB_FACE_RENDERER="rive"
EXPO_PUBLIC_BLOB_RIVE_URL=""
EXPO_PUBLIC_BLOB_RIVE_ARTBOARD="Blob"
EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE="BlobFace"
```

For a physical phone, use your computer's LAN address for
`EXPO_PUBLIC_BLOB_API_URL`, for example `http://192.168.1.25:8000`. Start the
server with a network-visible host:

```bash
ASSISTANT_API_HOST=0.0.0.0 python3 -m server.assistant_api.http
```

The server log should say `Uvicorn running on http://0.0.0.0:8000`. Before
debugging the app, open `http://<your-lan-ip>:8000/health` in the phone browser;
if that does not load, the app cannot reach Blob either. Android development
builds allow local HTTP through `android.usesCleartextTraffic` in `app.json`,
but changing that native setting requires a new development build.

For Blob's custom spoken voice, configure ElevenLabs on the server with
`ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`. Optional server overrides are
`ELEVENLABS_MODEL_ID` and `ELEVENLABS_OUTPUT_FORMAT`. Users do not connect
ElevenLabs themselves; it is Blob-owned infrastructure. If ElevenLabs is not
configured or TTS fails, the app falls back to on-device `expo-speech` so the
loop still completes.

Install and run:

```bash
npm install
npm run mobile:typecheck
cd apps/mobile
npm run start
```

Use Expo Go for a quick device test, or run the iOS/Android scripts when native
tooling is installed.

Rive uses native code, so the Rive renderer needs a development build instead
of Expo Go:

```bash
cd apps/mobile
eas build --platform android --profile development
npx expo start --dev-client
```

Use the installed development client, not Expo Go, after the build finishes.
Use `npx expo run:ios` for local iOS builds when the iOS native toolchain is
available.

Voice dependencies are already listed in `package.json`. If Expo cannot resolve
`expo-audio`, install dependencies again from the repo root:

```bash
npm install
```

## Notes

Supabase Auth works in React Native through `@supabase/supabase-js` and
AsyncStorage. The first mobile auth slice uses Supabase directly with the same
email-code flow as the Blob account website: request a code with `shouldCreateUser: true`,
then verify against both existing email login and signup OTP types. As the
server HTTP API comes online, the app should pass the Supabase access token to
Blob so the server can own assistant sessions, work state, approvals,
connectors, and activity.

For OTP entry, configure the hosted Supabase email template to include the token
with `{{ .Token }}`.

Blob's preferred voice path is server-generated ElevenLabs audio for the
assistant `speech` text. Device text-to-speech through `expo-speech` remains the
fallback so timing and mic reopening do not depend on the provider.
