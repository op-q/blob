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

## Signed-Out State

Blob is visible and sleeping at the top.

Below Blob:

- email input
- pill button to continue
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
forces him back to sleep. Pressing Blob while awake should not behave like a
power toggle.

Voice is the primary workflow. Text input is deferred until it can fit the
Blob-first experience without becoming a generic chat box.

The first implementation may use device text-to-speech so the team can tune
timing and personality quickly. A higher quality generated voice can replace it
once the interaction rhythm feels right.

## Interaction Rule

Blob is always the anchor. Everything else is temporary.

The app should not start with tabs, sidebars, dashboards, settings pages, or a
chat-history-first layout. Those may exist later only if the product need is
proven and the one-view model cannot support it.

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

- approval card
- connector card
- task card
- project card
- schedule card
- activity result
- draft preview
- file summary
- code task status
- auth or permission prompt

Components should feel like things Blob is showing the user, not destinations
the user navigated to.

## Blob Presence

Blob should feel alive and situated.

The face should have many expressions and states, including:

- sleeping
- waking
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

## Anti-Goals

- Do not build a generic AI chat app.
- Do not make a productivity dashboard first.
- Do not make the UI explain itself with marketing copy.
- Do not hide Blob behind cards, tabs, or menus.
- Do not let mobile own business logic that belongs to the server.
