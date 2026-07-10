# Mobile App

The mobile app should be as basic as possible.

Blob is the product, not a navigation system. The app should have one permanent
view. Everything else is a temporary component shown below Blob when the server
decides it is useful.

## Permanent Shape

The app has one screen.

On launch:

1. Show a logo loader.
2. Check auth cookies or session state.
3. Show the single Blob screen.

Blob always sits fixed at the top of the screen. When the user scrolls, Blob
stays there. Work, cards, approvals, drafts, and other components appear below
Blob.

After sign-in, the only always-available controls should be Blob itself and a
tiny top-left logout icon. Logout is an escape hatch and must stay usable even
if Blob is slow, busy, offline, or knocked out. Connector Connect buttons may
appear inside temporary connector prompts. Do not add a permanent Sleep button
or settings page to the main surface.

The logout icon should not become a menu of product links. Do not add permanent
privacy, terms, help, billing, docs, or settings links to the signed-in Blob
screen. Those live on the web product surface or appear as temporary
Blob-summoned reference components when the user asks.

An expired trial is a narrow account-access exception, not permanent
navigation. The server forces Blob asleep and the app shows one temporary
subscription-required card, disables the mic and composer, and rechecks access
when the app returns to the foreground. Store builds do not include an external
payment link or checkout call to action unless the owner has enrolled in the
applicable storefront program and implemented its required APIs.

## Visual Mode

The mobile app is light-mode only for now. It should not offer a dark-mode
toggle, follow system dark mode, or maintain two color palettes while the core
conversation loop is still being shaped.

Use a very small palette:

- pure white app background (`#FFFFFF`)
- one dark muted grey card/action surface
- one soft grey field/action surface
- one dark muted grey text color
- one light text color for dark cards
- one quiet border color only where a real divider or boundary is needed
- one red danger color

Do not add extra accent colors to normal mobile chrome. If a connector later
needs visual identity, the server can send a restrained connector accent from
connector metadata. Graph or chart colors should be scoped to those data
visualizations, not added to the base UI palette. The face should remain crisp
on the light background without feeling harsh. Revisit dark mode only after the
one-screen assistant loop, voice timing, and component vocabulary are stable.

## Signed-Out State

Blob is visible and sleeping at the top.

Below Blob:

- email input
- rounded continue button
- email code input after the email is submitted

The same email code flow signs in existing users and creates new users. After a
successful code verification, the auth form disappears. There are no passwords.

Blob stays locked asleep until the auth session is verified.

## Signed-In State

Blob remains fixed at the top.

The user can wake Blob by:

- pressing Blob
- saying the wake word

Waking is one-way for the active app session. Once Blob is awake, he should stay
awake and keep returning to listening until the user exits the app or explicitly
forces a protected sleep transition. Pressing Blob while awake should knock him
out, not put him fully to sleep.

There is one extra presence mode between awake and sleeping: knockout. Knockout
is a user-controlled quiet pause. It closes the mic immediately but keeps Blob,
the transcript, and any temporary component visible. This is for moments when
the user is with other people, wants privacy, or wants to keep reading a card
without Blob listening.

Knockout should not clear the current surface. It should feel like Blob is out
for a moment, not like the app reset. The normal signed-in tap model is:

- Tap Blob while sleeping or knocked out: wake.
- Tap Blob while awake: knock out.

Leaving knockout happens by pressing Blob or typing a wake intent. Wake-word
recovery should only be added later if the team intentionally builds a separate
privacy-safe wake listener.

There should not be a permanent signed-in Sleep button. Sleep is mostly a
lifecycle state: exiting the app, logging out, session expiry, or remaining in
the background long enough. The client must close the mic immediately whenever
the app is backgrounded or no longer visible. If the app stays backgrounded for
about 15 minutes, the server should mark Blob asleep.

Avoid casual spoken sleep commands. A live mic may hear someone say "sleep" in
the room, so one transcript match should not end the active session. If voice
sleep control exists later, it should require a safer confirmation path. In the
foreground, idle timeout should prefer knockout first and only sleep after a
longer quiet period.

Voice is the primary workflow. Text input is deferred until it can fit the
Blob-first experience without becoming a generic chat box.

The first implementation may use device text-to-speech so the team can tune
timing and personality quickly. A higher quality generated voice can replace it
once the interaction rhythm feels right.

Blob's face language is documented in
[`blob-face-language.md`](./blob-face-language.md). The mobile face should stay
asymmetric and characterful: tall vertical left eye, flat horizontal right eye,
wide spacing, and a high mouth. The code-driven SVG prototype is removed from
the app. The intended animation path is Rive once the face direction is ready
for art-directed motion.

The first implementation supports `rive` and `none` only. Use `none` when the
face is distracting or no real `.riv` file exists, and `rive` once a real Rive
file is available. The app should not show a broken or half-designed character
just because a renderer exists.

When the face space would otherwise be blank (renderer `none`, missing `.riv`,
or Rive failure), `EXPO_PUBLIC_BLOB_FACE_FALLBACK=mascot` may show one
product-approved static mascot image in the reserved space: a plain image, no
animation, no face-state mapping, no per-state sprites. The default stays
blank, and nothing ships until the owner approves the actual mascot asset. See
[`blob-face-language.md`](./blob-face-language.md) for the full policy.

## Interaction Rule

Blob is always the anchor. Everything else is temporary.

The app should not start with tabs, sidebars, dashboards, settings pages, or a
chat-history-first layout. Those may exist later only if the product need is
proven and the one-view model cannot support it.

The app is conversation-first, not button-first. After sign-in, buttons should
be rare. The default rule is:

- Blob shows information in temporary read-only components.
- The user edits, revises, schedules, searches, or asks for actions by talking
  or typing to Blob.
- Settings are temporary Blob-summoned components, not a permanent page.
- Privacy, terms, help, and similar references are temporary Blob-summoned
  components in the app, with canonical full pages on the web.
- External services require a Connect button before Blob can use them.
- Blob-owned features, such as memory and notes, can work conversationally
  without an external connection button.
- Do not add a permanent Sleep button to the main surface; use app lifecycle
  and protected server state instead.

## Temporary Components

Components appear below Blob when summoned by server intent or workflow state.
When the conversation moves on, Blob should remove stale components. The default
signed-in state is just Blob, not a feed.

Login is the strict exception: the signed-out email and OTP form may be owned by
the app shell because auth needs a narrower, safer flow.

After sign-in, content below Blob should be dynamically rendered from
server-owned component definitions. Each reusable UI component should live in
its own file so Blob can choose from a small, explicit component vocabulary
instead of relying on ad hoc screens.

Examples:

- connector card
- task card
- project card
- schedule card
- activity result
- draft preview
- file summary
- code task status
- auth or permission prompt
- subscription-required access prompt

Temporary components that accept user input, files, drafts, or approvals must
be lossless. They should track dirty/saving/error state, retry failed saves with
backoff, preserve recoverable local drafts across app background/reload, compare
draft timestamps against the latest server update before restoring, and strip
client-only fields before persisting. If a user might lose work by leaving a
component, Blob or the client must warn before the surface disappears.

Components should feel like things Blob is showing the user, not destinations
the user navigated to.

The connector prompt is the main button-bearing component. It should have a
clear title, a short reason, key entry when the connector uses API-key auth, and
one Connect action. Normal information cards should not accumulate edit/action
buttons.

Settings components may show current preferences, pending changes, or the
result of a change. They should be summoned by Blob when useful and dismissed
when stale. They should not grow into a settings screen with tabs, toggles, and
manual configuration paths.

Reference components for privacy, terms, help, and product information should
behave the same way: Blob pulls them up when asked, shows the relevant read-only
content, then dismisses them when stale. They should not become permanent app
navigation.

## Blob Presence

Blob should feel alive and situated.

Blob's default face is intentionally asymmetric. The left eye stands vertically,
the right eye lies horizontally, the eyes sit far apart, and the mouth sits
higher than a normal human face. This makes Blob recognizable without adding a
head shape or decorative mascot body.

The face should have many expressions and states, including:

- sleeping
- waking
- knocked out
- idle
- listening
- thinking
- focused
- working
- waiting for approval
- pleased
- confused
- concerned
- done
- error

Tapping Blob should feel like getting Blob's attention, not pressing a generic
feature button.

When Blob is knocked out, tapping Blob wakes him back into the same visible
context. The client should not treat this as a navigation reset. When Blob is
awake, tapping Blob knocks him out and closes the mic without clearing content.

## Anti-Goals

- Do not build a generic AI chat app.
- Do not make a productivity dashboard first.
- Do not make the UI explain itself with marketing copy.
- Do not hide Blob behind cards, tabs, or menus.
- Do not let mobile own business logic that belongs to the server.
