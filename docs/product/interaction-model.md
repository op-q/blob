# Interaction Model

The server has one permanent interaction model: conversation controls state.

Blob is not a button app. The user should normally change things by talking or
typing to Blob. UI components exist because Blob is showing useful state, not
because the user navigated to an editor.

Blob is also not a database app. The user should not manually maintain Blob's
projects, tasks, routines, memory, notes, or connector scope through forms. Blob
owns those records and changes them after conversation, clarification, and
policy checks. UI may collect credentials, auth, billing choices, and explicit
approvals because those require direct user trust.

The interface should feel tiny even when Blob's internal pile is enormous.
Millions of notes, many connectors, active projects, queued jobs, and background
routines should not produce permanent navigation or management screens. The
user asks Blob, Blob finds the right object or action, and temporary UI appears
only when seeing state, approving something, or entering trust-sensitive
information helps.

Future clients may have two permanent views:

1. Login
2. Main face view

The main face view is a client rendering of server state. It should not grow permanent tabs, sidebars, settings pages, or dashboards.

## Server Response Contract

Every response should include:

- Face state
- Short caption
- Speech or display text
- Optional authenticated user id
- Optional assistant session id
- Optional temporary component invocation

The UI decides how to draw the face, but the server decides what state the face is in.

## Permanent Controls

After sign-in, keep permanent interactables to the minimum:

- Blob itself
- a tiny top-left logout icon

Do not add a permanent Sleep button, settings tray, dashboard nav, or editing
controls to the main surface. External service Connect buttons may appear only
inside the relevant connector prompt.

Logout is a safety and account-control exception, not a normal workflow button.
It must stay available even when Blob is slow, busy, offline, or knocked out.
The user should not need to ask Blob for permission to leave the account.

The logout icon is not an account menu and not a hidden menu for the rest of the
product. Do not use it to add permanent privacy, terms, help, settings, billing,
or docs links to the signed-in Blob surface. Canonical privacy, legal, help,
download, and account-management pages belong on the web product surface.

## Face Position

The face starts large and central.

When a temporary component opens, the face moves upward, becomes smaller, and remains visible. The component appears below it and disappears when the interaction is finished.

## Wake, Sleep, And Knockout

Blob has three user-visible presence modes:

- Sleeping: Blob is inactive, the mic is closed, and the session is waiting for
  an explicit wake action.
- Awake: Blob is present, the mic can stay open, and the conversation loop can
  continue without one-message-at-a-time turns.
- Knocked out: Blob is temporarily muted. The mic is closed immediately, but
  the visible content stays where it is so the user can read, review, or return
  without losing the current surface.

Knockout is not the same as sleep. Sleep is a full rest state. Knockout is a
quiet pause for privacy, being around other people, or simply needing Blob to
stop listening while keeping the work in view.

Blob itself is the primary control:

- Tap while sleeping or knocked out: wake Blob.
- Tap while awake: knock Blob out.

This is safe because knockout is reversible and does not clear the current
surface. It is the everyday privacy pause.

The server owns this state. A client may make it feel playful, but it must
render the server-owned `face_state`, mic state, caption, and visible
components. Entering knockout should emit the same practical safety guarantee
as sleep for audio capture: the client closes the mic and stops streaming audio.

The user should be able to leave knockout by pressing Blob or typing a wake
intent. Wake-word recovery should only exist if the client has an explicit,
privacy-safe wake listener; the default assumption is that knockout means no
open mic.

Sleep should not need a permanent signed-in button. It is mainly a lifecycle
state:

- The app exits.
- The app is backgrounded long enough for the server to end active presence.
- The user logs out.
- The session expires or auth becomes invalid.

When the app goes into the background, the client must close the mic
immediately. If the app stays in the background for about 15 minutes, the server
should mark Blob asleep. Idle foreground sessions should prefer auto-knockout
first, then sleep only after a longer quiet period.

Do not let a single casually heard word like "sleep" end the session. Spoken
sleep intent should either become knockout or require stronger confirmation
than one live transcript match. A typed explicit sleep command may be accepted
for local testing and accessibility, but production voice should treat sleep as
a protected lifecycle transition.

## Components

Components are summoned by intent. They are not destinations.

Most components are read-only display surfaces. They may show status, summaries,
results, drafts, activity, or connection state. To edit, revise, schedule,
rename, append, or act on the information, the user talks to Blob.

This applies even when many background jobs exist. A component may show what
Blob is doing, what is queued, what is waiting, and what changed. It should not
become the main place where the user manually edits the work queue. The control
surface remains conversation.

Settings follow the same rule. There is no permanent settings page. Blob may
pull up a temporary settings component when the user asks to change something,
when a workflow needs confirmation, or when showing the current preference helps
the conversation. The user changes settings by talking or typing to Blob; the
component shows the state, proposed change, or result rather than becoming a
manual control panel.

Privacy, terms, help, and similar reference material follow the same component
rule inside Blob. The signed-in assistant surface should not carry permanent
links for them. If the user asks, Blob can pull up a temporary read-only
reference component backed by the canonical web content, summarize it, or show
the relevant section. The web surface remains the place for full public pages
and any legally required URLs.

The strict button exception is external service connection. If Blob needs access
to a user-owned external service, the client may render a clear Connect button.
Blob must not activate or use that service until the user clicks Connect and the
server records the connection. Blob-owned features, such as local memory and
notes, do not require that external-service connection step.

Examples:

- Activity card
- Approval card
- Billing card
- Connected app card
- Task card
- Voice card

Do not add edit buttons, dashboards, permanent menus, or action-heavy cards for
normal work. Conversation is the control surface.

## Composer

The composer is a small rich text input bar fixed near the bottom. It exists for accessibility, private situations, noisy environments, and precise commands.

Voice remains the primary interaction model.

## First Use

The first-use experience should be conversational, not a tutorial screen.

If the user asks how to start, Blob should offer a tiny set of real work lanes:
draft email, schedule meeting, read file, set routine, or connect app. The user
can answer with one word, and Blob should translate that into the next small
input needed.

This keeps onboarding inside the one-view model. Blob guides by doing, not by
explaining every feature.

## Mobile App

The mobile app should keep this model strict: one permanent view with Blob fixed
at the top. Auth, approvals, connector prompts, projects, task cards, and other
work surfaces appear below Blob as temporary components.

See `docs/product/mobile-app.md` for the detailed mobile product rules.

## Desktop App

The desktop app should be even smaller than mobile.

Blob Desktop is a transparent always-on-top face/listener overlay, not a
dashboard. The user should be able to move Blob around the screen and talk to
him while other programs remain visible underneath.

The core desktop UI is:

- a Rive Blob face on a transparent background
- minimal listening/speaking/blocked/offline state
- tiny hover-only controls for local window actions

Desktop may use tray presence, notifications, or temporary read-only surfaces
later, but the default signed-in state should remain just Blob. Do not turn the
desktop app into a project dashboard, chat history window, or manual control
panel.
