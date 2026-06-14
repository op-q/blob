# Mobile App

Expo/React Native mobile app for iOS and Android.

The app has one permanent view:

- Blob face fixed at the top
- email code auth below Blob when signed out
- temporary work components below Blob only when needed

Login is the strict shell-owned exception. After sign-in, content below Blob is
rendered from `AssistantComponent` definitions, so Blob/server responses decide
what appears there.

The face is code-driven SVG for now: two eyes and one mouth that reshape by
`face_state`. This keeps the first version flexible without waiting for final
animation assets.

## Component Rules

Reusable UI components live in their own files under `src/components/`.

- `ui/Input.tsx`: fat 52px pill input with a 3px border.
- `ui/Button.tsx`: fat 52px filled button with grey, green, or red tone.
- `assistant/*Component.tsx`: Blob-renderable dynamic components.
- `auth/LoginPanel.tsx`: strict login exception.
- `features/voice/useBlobVoice.ts`: first local mic permission and TTS layer.

The mobile app should keep rendering logic thin. When the Blob server API is
ready, it should return component definitions rather than asking the client to
invent UI state.

## Setup

Create `apps/mobile/.env.local` from `.env.example`:

```bash
EXPO_PUBLIC_SUPABASE_URL="https://your-project-ref.supabase.co"
EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY="sb_publishable_..."
```

Install and run:

```bash
cd apps/mobile
npm install
npm run start
```

Use Expo Go for a quick device test, or run the iOS/Android scripts when native
tooling is installed.

Voice dependencies:

```bash
npx expo install expo-audio expo-speech
```

## Notes

Supabase Auth works in React Native through `@supabase/supabase-js` and
AsyncStorage. The first mobile auth slice uses Supabase directly with the same
email-code idea as Ponchii web: request a code with `shouldCreateUser: true`,
then verify against both existing email login and signup OTP types. As the
server HTTP API comes online, the app should pass the Supabase access token to
Blob so the server can own assistant sessions, work state, approvals,
connectors, and activity.

For OTP entry, configure the hosted Supabase email template to include the token
with `{{ .Token }}`.

Blob's first voice uses device text-to-speech through `expo-speech`. This is a
temporary iteration layer for timing and personality; a premium generated voice
can replace it once the conversation loop feels right.
