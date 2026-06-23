# Blob V1 Goals

Blob V1 is the first version that should feel like a real helper rather than a
prototype surface.

## Main V1 Goal

Blob V1 is a server-first assistant operator that can hold context over time,
maintain an honest sense of its own state, help the user move work forward, and
act only through explicit server-owned permissions and approvals.

The reasoning model is replaceable. The server owns identity, memory, tasks,
routines, connectors, approvals, activity, wake/sleep behavior, face state, and
the response contract rendered by clients.

## What V1 Must Prove

- Blob can be awake, asleep, listening, speaking, busy, waiting, blocked, or
  knocked out through server-owned state.
- Blob can remember compact useful context without depending on long chat
  history.
- Blob can hold small projects, queued tasks, scheduled routines, and decisions.
- Blob can show what it has access to and what it did.
- Blob can ask for approval before writes, public actions, destructive actions,
  or anything that speaks as the user.
- Blob can use at least one low-risk local tool and one external read/draft
  connector through the same policy path.
- Terminal, mobile, and web remain thin surfaces over the server contract.

## What V1 Is Not

- Not a generic model wrapper.
- Not a permanent settings/control-panel app.
- Not a connector marketplace.
- Not an autonomous agent that silently acts as the user.
- Not dependent on a single hosted model provider.
- Not reliant on replaying huge chat histories to recover continuity.

## Small Near-Term Goals

1. **Live Truthfulness**
   Render server-owned face state, caption, speech, transcript, and mic state
   consistently across API and mobile.

2. **Safe State Transitions**
   Add guarded sleep handling, knockout presence events, and serialization tests
   for assistant responses and live events.

3. **Connector State**
   Keep connector connection status DB-backed during terminal and API flows,
   expose explicit connect/disconnect paths, then wire web connector status to
   that source of truth.

4. **Approvals And Activity**
   Add approval request objects, connector execution result types, and activity
   events for reads and writes.

5. **Task And Routine Core**
   Add compact queued-task and scheduled-routine records with objective, current
   state, relevant context pointers, run log, next action, and token budget.

6. **Calendar Connector**
   Build Calendar after connector state and approvals exist, starting with read
   and draft behavior before writes.

## Design Bias

When a feature could be implemented as either prompt behavior or server state,
prefer server state.

When a feature could be implemented as either a permanent UI control or a
conversation-owned temporary surface, prefer the temporary surface unless it is
an escape hatch such as logout or disconnect-all.

When a model wants to claim it did something, require a server result before
Blob says it happened.
