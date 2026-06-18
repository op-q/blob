# Mobile Rive Dev Build Setup

This is the repeatable setup path for a new computer. Use it when you want to
run the server, run the Expo app, or build the Android development client that
can render the native Rive face.

Last checked: 2026-06-16 Europe/Stockholm.

## What Runs Where

- Server: FastAPI/WebSocket process from the repo root.
- Mobile UI: Expo/React Native app in `apps/mobile`.
- Expo Go: useful only for blank-face layout checks.
- Development build: required for the Rive renderer because Rive uses native
  React Native code.
- EAS Build: cloud build service used to make an installable Android dev app.

Official references:

- Expo development builds: https://docs.expo.dev/develop/development-builds/create-a-build/
- EAS internal distribution: https://docs.expo.dev/build/internal-distribution/
- `eas.json` fields: https://docs.expo.dev/eas/json/

## Fresh Computer Checklist

From the repo root:

```bash
nvm use 22
python3 -m server.assistant_api.doctor
npm install
npm run mobile:typecheck
```

If `nvm use 22` says Node 22 is missing, install it with your normal Node
manager first. The repo `.nvmrc` and root `package.json` both expect Node 22.
EAS is also pinned to Node 22 in `apps/mobile/eas.json` so cloud builds match
local development.

Install from the repo root, not from `apps/mobile`. This is an npm workspace,
and Metro expects the workspace root `node_modules` folder to exist.

## Mobile Env

Create the local mobile env file:

```bash
cp apps/mobile/.env.example apps/mobile/.env.local
```

Typical local values:

```text
EXPO_PUBLIC_SUPABASE_URL=https://your-project-ref.supabase.co
EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
EXPO_PUBLIC_BLOB_API_URL=http://127.0.0.1:8000
EXPO_PUBLIC_BLOB_FACE_RENDERER=rive
EXPO_PUBLIC_BLOB_RIVE_URL=
EXPO_PUBLIC_BLOB_RIVE_ARTBOARD=Blob
EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE=BlobFace
```

For a physical phone, `127.0.0.1` means the phone itself, not the laptop. Use
your laptop LAN address instead:

```text
EXPO_PUBLIC_BLOB_API_URL=http://192.168.1.25:8000
```

Keep Supabase publishable keys in Expo env only. Do not put server-only keys
such as `DATABASE_URL`, `OPENAI_API_KEY`, or connector API keys in mobile env.

## Run The Server

For local terminal-only work:

```bash
python3 -m server.assistant_api
```

For mobile or WebSocket work on the same laptop:

```bash
python3 -m server.assistant_api.http
```

For a physical phone on the same Wi-Fi:

```bash
ASSISTANT_API_HOST=0.0.0.0 python3 -m server.assistant_api.http
```

The mobile app talks to:

```text
POST /v1/sessions
WS   /v1/sessions/{session_id}/stream
```

## Run With Expo Go

Use Expo Go only for blank-face checks. The mobile app no longer has an SVG
face fallback, and the Rive renderer requires a development build.

```bash
cd apps/mobile
npm run start
```

Open the Expo Go app and scan the QR code. This path is useful for layout,
auth, live-session state, and server contract work when the face is blank. It
cannot load the native Rive renderer.

## Build The Android Dev Client

Use this when you want to test the real Rive face on a phone.

```bash
cd apps/mobile
eas login
eas build --platform android --profile development
```

If EAS asks whether to generate a new Android keystore, choose yes for this
prototype/dev/internal stage. Keep an existing keystore only when this package
has already been published and you need upgrade continuity.

When the build finishes, install the APK from the EAS QR code or install link.
Open the installed Blob app, not Expo Go.

Then start the local dev server for that installed app:

```bash
cd apps/mobile
npx expo start --dev-client
```

The installed dev client can load JavaScript from your laptop while keeping the
native modules from the EAS build.

## When To Rebuild

You usually do not need a new EAS build for:

- TypeScript or React component edits.
- Styling changes.
- Server API changes.
- Rive state mapping changes in JavaScript.
- Changing the Rive URL in `.env.local`.

You usually do need a new EAS build for:

- Adding or removing native dependencies.
- Changing Expo config plugins.
- Changing Android/iOS permissions.
- Changing the app package, scheme, or native project config.
- Upgrading Expo, React Native, or `@rive-app/react-native`.

## Rive Renderer

Set:

```text
EXPO_PUBLIC_BLOB_FACE_RENDERER=rive
EXPO_PUBLIC_BLOB_RIVE_URL=https://example.com/blob.riv
EXPO_PUBLIC_BLOB_RIVE_ARTBOARD=Blob
EXPO_PUBLIC_BLOB_RIVE_STATE_MACHINE=BlobFace
```

The expected Rive file contract lives in
`docs/product/blob-face-language.md`.

If the face is blank:

- Confirm the installed app is a development build, not Expo Go.
- Confirm the `.riv` URL is reachable from the phone.
- Confirm the artboard is named `Blob`.
- Confirm the state machine is named `BlobFace`.
- Confirm the state machine inputs match the face-state contract.

## Useful Checks

Mobile typecheck:

```bash
npm run mobile:typecheck
```

Expo config check from the mobile directory:

```bash
cd apps/mobile
env HOME=/tmp EXPO_NO_TELEMETRY=1 npm exec expo config -- --type public
```

Whole-repo check:

```bash
npm run check
```

Server tests only:

```bash
python3 -m unittest discover -s tests
```

## Common Problems

### `No module named pip`

Install or enable Python packaging on that machine, then create or activate the
project virtualenv. The server can still run with the system Python if its
dependencies are present.

### `Failed to resolve plugin for module "expo-audio"`

Install dependencies from the repo root:

```bash
npm install
```

Then rerun the Expo or EAS command.

### `expo-dev-client` Is Missing

Install dependencies first. `expo-dev-client` is already listed in
`apps/mobile/package.json`.

```bash
npm install
```

### `ENOENT: no such file or directory, watch '/home/o/code/blob/node_modules'`

Metro detected the npm workspace and tried to watch the workspace root
`node_modules` folder. Install from the repo root:

```bash
npm install
```

### `Unable to resolve "react" from "apps/mobile/App.tsx"`

Metro is not resolving dependencies from the same folder npm used. Keep
`apps/mobile/metro.config.js` in place, install from the repo root, then restart
Metro with a clean cache:

```bash
npm install
cd apps/mobile
npx expo start --dev-client --clear
```

### `Unable to resolve "../../App" from "node_modules/expo/AppEntry.js"`

Metro resolved Expo's generic entry file from the wrong workspace location.
The mobile app should use its own explicit entry point:

```json
"main": "index.js"
```

`apps/mobile/index.js` registers `apps/mobile/App.tsx` directly, so Expo does
not need to infer the app file from `node_modules/expo/AppEntry.js`.

### `Expected version "22". Got "20..."`

Use Node 22 locally:

```bash
nvm use 22
```

For EAS cloud builds, keep `apps/mobile/eas.json` committed. The base build
profile pins Node 22 so the builder does not default to Node 20.

### Phone Cannot Reach The API

Use a LAN URL in `apps/mobile/.env.local`:

```text
EXPO_PUBLIC_BLOB_API_URL=http://192.168.1.25:8000
```

Start the API with:

```bash
ASSISTANT_API_HOST=0.0.0.0 python3 -m server.assistant_api.http
```

Make sure the laptop and phone are on the same network and that the laptop
firewall allows the port.

### Build Asks For Keystore

Generate a new keystore for dev/internal testing. Do not generate a new one for
an already-published production package unless you intentionally want a new app
identity.

### EAS Build Succeeds But App Does Not Update

For JavaScript changes, start the dev-client server again:

```bash
cd apps/mobile
npx expo start --dev-client
```

For native dependency or config changes, run a new EAS development build and
install the new APK.
