# INIT.md

## Project Vision

This project is a backend-first voice/text AI operator with a future minimal animated face interface.

The user should feel like they are talking to one capable personality, not using a dashboard, chatbot, or workflow builder.

Future visual clients should have only two permanent views:

1. Login
2. Main face view

Everything else appears only when needed as temporary components inside the main face view.

The backend is the product brain. The face is the primary client rendering.

## Product Concept

The assistant has:

* two expressive eyes
* a moving mouth
* emotional states
* a name/wake word
* future tap-to-talk activation
* optional text input for accessibility and private/noisy situations
* dynamic components that appear only when needed
* approval gates for sensitive or irreversible actions

The app should eventually be able to connect to tools such as:

* calendar
* email
* tasks
* GitHub
* code agents
* remote servers
* cron workers
* billing
* files
* browser automation
* custom AI agents
* third-party APIs

But the UI should remain simple.

## Core UX Principle

Conversation is navigation.

The user should not need to find settings, tabs, dashboards, workflows, or menus.

Examples:

* "Change your voice" opens a voice component.
* "Show billing" opens a billing component.
* "Delete my account" opens an account deletion confirmation component.
* "Connect GitHub" opens a connection component.
* "Show running tasks" opens an activity component.
* "Review the code changes" opens a diff component.

Components are summoned by intent, then disappear.

## Onboarding and Access

Authentication is email-only.

Flow:

1. User enters their email.
2. The backend sends a one-time passcode to that email.
3. User enters the passcode.
4. If the email is new, this creates the account.
5. If the email already exists, this signs the user in.

There are no passwords.

Every new account gets 24 hours of free full-feature access starting after first successful passcode verification.

After the 24-hour trial ends:

* The backend sends an email telling the user they need to subscribe to continue.
* The subscription is USD 20 per month.
* Subscription checkout and billing management happen on the website.
* The app should show account status and subscription-required states when needed.

Do not describe this internally as bypassing Apple or Google requirements. Treat website billing as a compliance-sensitive web subscription flow. Before app store release, review Apple App Store and Google Play requirements for external links, calls to action, consumption-only access, eligible regions, and required entitlements or alternative billing programs.

## Future Main Screen

Default state:

```text
        eyes
        mouth

     Assistant

   tap face to talk

   type instead
```

The face starts large and central.

When a component opens, the face should animate upward and become smaller, while remaining visible. The component appears below the face. Closing the component returns the face to the large central default state.

The text input should not be the primary UI. It exists for:

* accessibility
* people who cannot speak
* noisy places
* private situations
* precise commands

The input should be a small rich text editor bar at the bottom of the main view. It can support formatting controls, but it should not become a permanent chat timeline or dashboard.

When the keyboard appears, the input must move above the keyboard. Keep the face visible if possible.

## Face Behavior

The face should have clear states:

* sleeping
* waking
* idle
* listening
* thinking
* speaking
* happy
* confused
* concerned
* focused
* waiting for approval
* working in background
* error
* done

When inactive, the face can sleep with closed eyes.

The user can wake it by:

* saying its name
* tapping the face

After waking, it should stay awake for a natural conversation window so the user does not need to tap repeatedly.

Pressing the face while active can stop listening/speaking.

## Personality

The assistant should feel:

* calm
* capable
* friendly
* concise
* trustworthy
* slightly expressive, not childish
* proactive only when useful

Avoid making it feel like a toy. It should feel simple enough for consumers but powerful enough for work.

## Dynamic Components

The app should support temporary components such as:

* confirmation cards
* permission cards
* billing cards
* account deletion cards
* connected apps cards
* task/activity cards
* calendar picker
* file picker
* code diff viewer
* deployment approval card
* GitHub issue list
* server/job status card
* chart/table card
* document preview card

Components should slide up or appear around the face without replacing the assistant identity.

Each component should be designed as a focused temporary surface. Do not create full pages for billing, GitHub, settings, activity, or approvals unless explicitly requested. Conversation summons the component; the component completes the interaction; then it disappears.

## Safety and Approval Rules

Never silently perform high-risk actions.

Always require explicit confirmation UI for:

* deleting accounts
* deleting data
* billing changes
* purchases
* sending emails/messages to others
* posting publicly
* deploying code
* merging pull requests
* pushing to production
* modifying permissions
* connecting/disconnecting important integrations
* creating or rotating API keys
* running expensive jobs
* changing security settings

For low-risk settings, conversational confirmation is okay.

Example:

User: "Use dark mode."
Assistant: "Done."

## Architecture Direction

Start as a Python modular monolith.

Recommended stack:

* Backend: Python
* API: FastAPI when HTTP is needed
* Database: Postgres
* Realtime: WebSockets
* Queue/workers: Celery, Dramatiq, or Temporal
* Cache/queue: Redis
* Storage: S3-compatible storage
* Auth: Supabase, Clerk, or custom auth
* Billing: Stripe
* AI: OpenAI/LLM provider abstraction
* Voice: realtime speech-to-text/text-to-speech provider abstraction
* Mobile: future thin client, likely React Native + Expo

Do not start with microservices unless there is a clear need.

## Suggested Repository Structure

```text
/
  assistant_backend/
    auth/
    users/
    billing/
    conversations/
    voice/
    face_state/
    components/
    agents/
    tools/
    integrations/
    permissions/
    jobs/
    activity/
  docs/
    product/
    architecture/
    prompts/
```

## Backend Concepts

Important entities:

* User
* AssistantProfile
* Conversation
* Message
* VoiceSession
* FaceState
* ComponentInvocation
* ToolConnection
* PermissionGrant
* AgentJob
* ActivityEvent
* ApprovalRequest
* AuditLog

Every meaningful action should create an activity event.

Every risky action should create an approval request.

## AI/Agent Design

The assistant should not directly execute arbitrary actions.

Use a tool router:

1. User intent
2. Plan
3. Permission check
4. Tool/component selection
5. Execution or approval request
6. Result
7. Activity log

The model can suggest actions, but the system decides what is allowed.

## Component Invocation Contract

The backend should be able to tell the app:

```json
{
  "type": "component.open",
  "component": "billing.manage_subscription",
  "props": {
    "reason": "User asked to manage billing"
  }
}
```

The app renders the component.

The component returns structured user decisions.

```json
{
  "type": "component.result",
  "component": "billing.manage_subscription",
  "result": {
    "action": "cancel",
    "confirmed": false
  }
}
```

## Face State Contract

The backend or local voice session can emit:

```json
{
  "faceState": "listening",
  "caption": "Listening..."
}
```

Supported states should be typed and centralized.

Do not scatter animation states across the app.

## First MVP Scope

Build only:

1. Login screen
2. Main face screen
3. Large central face that compacts upward when a component opens
4. Tap-to-talk placeholder
5. Small rich text input bar
6. Face states
7. Component system
8. Activity card
9. Approval card
10. Mock assistant responses
11. Basic backend API

Do not build every integration first.

The MVP should prove the interaction model.

## MVP Interactions

Support these commands first:

* "Change your name"
* "Change your voice"
* "Show activity"
* "Show billing"
* "Delete my account"
* "Connect GitHub"
* "Create a task"
* "What can you do?"
* "Stop"

Most can be mocked initially.

## Design Rules

Keep the screen calm.

Avoid:

* permanent sidebar
* settings gear
* dashboard
* tab bar
* visible workflow builder
* agent marketplace
* complex menus
* permanent chat history as the main UI

Prefer:

* face-first interaction
* temporary components
* short captions
* clear confirmations
* smooth transitions
* strong empty state
* obvious stop/cancel behavior

## Accessibility Requirements

Even though the app is voice-first, it must support:

* text input
* screen readers
* large text
* reduced motion
* captions/transcripts
* haptic feedback controls
* tap targets large enough for mobile
* no voice-only critical path

Account deletion, billing, and safety controls must be accessible without voice.

A text command like "delete my account" or "show billing" is acceptable.

## Engineering Rules for Codex

When working on this repo:

* Prefer small, high-confidence changes.
* Keep code modular.
* Do not add unnecessary dependencies.
* Do not introduce microservices.
* Do not build a dashboard unless explicitly requested.
* Preserve the face-first product philosophy.
* For risky flows, add explicit approval UI.
* Add types for all component and face-state contracts.
* Add tests for permission/approval logic.
* Keep UI simple and readable.
* Ask before making major architectural changes.

## Definition of Done

A feature is done when:

* it works on iOS and Android
* it handles loading/error states
* it supports text fallback where relevant
* it updates face state correctly
* risky actions require confirmation
* activity is logged
* types are updated
* tests are added where appropriate
* the UI does not add unnecessary permanent navigation

## Product North Star

The user should think:

"I just ask the assistant."

Not:

"I need to find the right page, setting, app, integration, workflow, or agent."

The assistant should feel like one simple presence that can pull up the right tool at the right moment.
