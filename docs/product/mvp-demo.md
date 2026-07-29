# Next-Week MVP: A Showable Blob

Stated by the owner on 2026-07-02. Target: a demo-ready Blob within one week
(by ~2026-07-09). This is the current sprint's source of truth; the tactical
cut-list lives at the top of `docs/checklist.md`.

The goal is not a perfect platform. The goal is a working Blob the owner can
show people: a personal AI operator you talk to, that can plan work,
understand projects, use connected tools, and coordinate coding agents while
keeping the interface simple and alive.

## Core Demo Promise

I talk to Blob. Blob plans, acts, delegates, reports back, and keeps one
conversation as the main interface.

## Task Model

Blob holds two kinds of task records:

- **Queued tasks**: concrete work items Blob picks up in order (or by
  priority) and drives to done.
- **Scheduled tasks**: time-triggered work (routines) that fire on a
  schedule without a user message.

Multiple background workers can run at once, each talking to a different
part (a repo task, a research task, a routine) while the user still has one
conversation with Blob. Blob is the coordinator; workers never talk to the
user directly.

## What The MVP Must Show

- **GitHub**: read repo context, prepare changes, open draft PRs (or at
  least produce PR-ready work) under approval.
- **Codex**: delegate coding tasks, get implementation help, return results
  into Blob's conversation.
- **No-local-computer Codex path**: Codex web/cloud can work on a connected
  GitHub repository in a hosted container and open a PR without the user's
  computer being present. Blob's MVP job is to make this path feel like one
  project conversation: current project -> bounded task -> Codex result ->
  GitHub PR under approval.
- **Claude**: a supported coding/review/autopilot worker path — a documented
  handoff/task-packet workflow is enough for v1 (full API integration can
  come later).
- **Supabase**: real auth/session/account backing and hosted database where
  applicable.
- **Projects**: list projects, enter a project, plan inside it, keep project
  notes/context, report current project state.
- **Planning**: maintain a task plan/checklist; say what it is doing, what
  is next, what is blocked.
- **Autopilot (foundation)**: the start of "keep improving yourself while
  I'm away" — task selection, delegation packet, validation/review
  expectations, activity log, strict never-touch rules
  (`docs/product/autopilot.md`). Not fully infinite yet; the direction must
  be clearly visible.

## Demo Flow

1. Open the mobile app from a real build (no Metro, no dev server).
2. Blob appears with a polished-enough face/visual presence.
3. Sign in if needed.
4. "What project are we in?" — Blob answers from server state.
5. Blob can list or enter a project.
6. "Plan work for Blob." — Blob shows a project/task plan.
7. "Use Codex for this task." — Blob uses the current project to produce or
   dispatch a bounded Codex task and tracks the result.
8. Blob turns the real Codex result/diff into GitHub PR-ready work under
   approval, or explains the exact missing piece.
9. "Ask Claude to review it" — Blob produces the Claude handoff/review packet
   or truthfully says a manual handoff is required.
10. Blob explains what happened, what changed, what passed, what is next.
11. "Keep improving yourself while I'm away." — Blob demonstrates the
    autopilot loop foundation, still supervised.

## Hosting / Build Goals

- Host the Blob API on Fly.io.
- Route the API through `https://api.blob.lifbom.com`.
- Real Android build for Google Play/internal testing — no Metro, no Expo
  dev server, no local terminal server.
- Production mobile builds use
  `EXPO_PUBLIC_BLOB_API_URL=https://api.blob.lifbom.com`.

## Mobile / Product Goals

As nice as reasonably possible by next week:

- First real Blob face via Rive if possible; if not ready, reserved blank
  space — never a bad fallback face.
- Voice input: speak → record → send audio to the hosted API.
- Voice output: server-owned ElevenLabs audio preferred, expo-speech
  fallback.
- Face state changes with Blob's state.
- Render useful server-owned content/components, not just speech.
- One-screen Blob-first UX. No dashboard, no settings CRUD, no generic
  chatbot feel.

## Technical Priorities (in order)

1. Hosted API on Fly.io at api.blob.lifbom.com.
2. Production Android build pointed at the hosted API.
3. Fix all build blockers.
4. Supabase auth/session path working in the real app.
5. Text turn working against the hosted API.
6. Voice input/output working against the hosted API.
7. Project list/enter/plan surfaced clearly.
8. GitHub + Codex paths working enough for demo, including the hosted
   Codex-web/cloud path where no local computer is required after GitHub and
   repository environment setup.
9. Claude task-packet/review workflow documented and callable from Blob if
   possible.
10. Autopilot foundation: activity log, task chooser/delegation packet,
    validation/review/commit rules.
11. Polish the mobile UI as much as feasible.

## Rules For This Sprint

- Work on `dev` only. Keep clients thin. Keep Blob server-first.
- Do not turn Blob into a dashboard. Do not commit secrets.
- Update `docs/checklist.md` and `docs/saves/current-handoff.md` after
  meaningful work.
- Prefer small working slices over big incomplete architecture.
- The autopilot hard rule and never-touch list in `docs/product/autopilot.md`
  apply throughout.

## Definition Of Done

I can show someone a real installed Android Blob app talking to a hosted
Blob API. Blob can speak/listen (or at minimum text reliably), show a nice
enough presence, understand the current project, plan work, interact with
the GitHub/Codex/Claude workflow, use Supabase-backed auth/state where
needed, and demonstrate the beginning of supervised autopilot. The coding
demo must not depend on the owner's local computer being awake when the chosen
path is Codex web/cloud plus GitHub.
