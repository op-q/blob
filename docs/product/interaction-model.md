# Interaction Model

The backend has one permanent interaction model: conversation controls state.

Future clients may have two permanent views:

1. Login
2. Main face view

The main face view is a client rendering of backend state. It should not grow permanent tabs, sidebars, settings pages, or dashboards.

## Backend Response Contract

Every response should include:

- Face state
- Short caption
- Speech or display text
- Optional temporary component invocation

The UI decides how to draw the face, but the backend decides what state the face is in.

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
