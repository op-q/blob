# Interaction Model

The server has one permanent interaction model: conversation controls state.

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

## Face Position

The face starts large and central.

When a temporary component opens, the face moves upward, becomes smaller, and remains visible. The component appears below it and disappears when the interaction is finished.

## Components

Components are summoned by intent. They are not destinations.

Examples:

- Activity card
- Approval card
- Billing card
- Connected app card
- Task card
- Voice card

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
