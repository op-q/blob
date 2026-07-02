# Blob Desktop

Blob Desktop is the planned local desktop shell for Linux first, then Windows
and macOS.

Use one cross-platform app, not three separate apps. The first implementation
direction is React + Vite + Electron because the prototype needs practical
desktop control: a window, tray presence, local API coordination, notifications,
and eventually safe launching or monitoring of local worker processes.

Separate OS behavior should live behind small platform adapters inside the
desktop app, for example:

```text
apps/desktop/
  src/
    platform/
      linux/
      windows/
      macos/
```

Do not split into separate Linux, Windows, and macOS products unless the
desktop shell proves that a shared app cannot hold the behavior cleanly.

## Role

Desktop is a thin Blob client and local operator shell.

Its main UI is not a dashboard. It is a transparent always-on-top Blob face
that floats above the user's other programs, can be dragged around the screen,
and acts as the local listening/talking presence.

It may eventually:

- connect to the local Blob server
- render the Rive Blob face with a transparent background
- show only tiny state/caption affordances around the face
- expose system notifications
- provide tray presence and quick wake/knockout controls
- open the user's editor, terminal, or browser after explicit user intent
- coordinate local coding-agent handoff flows through server-owned task state

It must not become the assistant brain. The server still owns identity, state,
memory, connectors, approvals, execution policy, and the response contract.

## First Prototype Bias

Start with Linux because that is the user's current development environment.
Keep the app portable from the start:

- avoid Linux-only assumptions in shared React UI
- isolate shell, process, notification, and tray behavior behind adapters
- keep all external actions approval-aware
- prefer the face/listener overlay over status surfaces
- do not add hidden background execution without a task capsule and run log

The first useful desktop screen should be Blob himself: transparent window,
always on top, movable, listening-capable, and backed by the server response
contract.

## Rive Face

The renderer expects the final Rive asset at `/blob.riv` by default, with
artboard `Blob` and state machine `BlobFace`. Override it with:

```bash
VITE_BLOB_RIVE_URL=/path-or-url/to/blob.riv npm run desktop:dev
```

Until the production `.riv` exists, the Rive area may be blank. Do not replace
it with a permanent code-drawn face. Temporary local placeholders are allowed
only for development checks and should not become the product face.

The designer-authored `.riv` should expose the same inputs as mobile:
`face_state`, `is_speaking`, `voice_level`, `energy`, `prop`,
`mood_intensity`, plus `blink` and `quirk` triggers.

## Commands

Install root npm dependencies after the desktop workspace is added:

```bash
npm install
```

Run the renderer dev server:

```bash
npm run desktop:dev
```

Run Electron against a started renderer:

```bash
BLOB_DESKTOP_DEV_SERVER_URL=http://127.0.0.1:5174 npm --workspace apps/desktop run electron
```

Typecheck:

```bash
npm run desktop:typecheck
```

The desktop shell reads Blob API state from `BLOB_API_URL`, defaulting to
`http://127.0.0.1:8000`. Start the server separately with:

```bash
python3 -m server.assistant_api.http
```

Future public install shape:

```bash
curl -fsSL https://<blob-site>/install.sh | sh
```

Windows should use the matching PowerShell installer:

```powershell
irm https://<blob-site>/install.ps1 | iex
```
