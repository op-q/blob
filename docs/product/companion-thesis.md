# Companion Thesis

Blob is an ever-evolving working companion.

The product should feel like a normal-person way to work with an assistant that
can eventually help across almost any job: scheduling, email, projects, code,
documents, reminders, research, and recurring background work.

Blob is not a vertical tool. It should adapt to the work-shape of the person
using it. For one user that may mean coordinating coding agents from a phone.
For another it may mean sorting spreadsheet data, reading news and market
signals, planning investments, handling documents, or running an operations
workflow. The product boundary is the one conversation and the server-owned
operator behind it, not any single domain.

Blob is not the model. Blob is the operator.

Hosted models, local models, Codex-like coding agents, and future specialized
systems are replaceable reasoning or execution adapters. Blob owns the product
identity, state, permissions, projects, tasks, routines, connectors, approvals,
activity history, and user-facing behavior.

Blob-owned state is not a manual workspace for the user. The user should not
open CRUD screens to maintain projects, tasks, memory, routines, notes, or
connector scope. They talk to Blob, and Blob reads/writes its own database
through server-owned policies. The product may ask the user for keys, auth,
billing confirmation, or explicit approval, but normal work state is operated by
Blob.

The desired feel is "infinite pile, tiny interface." Blob may eventually hold
huge amounts of state: notes, memories, connectors, projects, routines, tasks,
files, drafts, and background work. The user should not feel that size as UI
complexity. They should feel like anything in the pile is easy to reach because
they can just ask Blob.

## Position

Blob should be more mainstream than technical agent gateways.

Existing products prove parts of the direction:

- chat assistants can reason and talk
- automation products can connect many apps
- scheduling and email assistants can handle narrow workflows
- coding agents can work in repositories
- self-hosted agent gateways can connect tools and models

Blob should combine the useful parts without becoming a dashboard, a generic
chatbot, or an unsafe autonomous tool runner.

## Product Shape

The main product promise:

> Talk to Blob from your phone, connect the tools you trust, and let Blob help
> move work forward while staying visible, scoped, and approval-driven.

Blob should eventually support:

- Blob-owned calendar items and routines
- external calendars such as Google Calendar
- email and messaging connectors
- project workspaces
- queued active tasks
- scheduled recurring tasks
- code work through Codex-like adapters
- local reasoning through Ollama or another local model
- hosted reasoning for harder tasks when allowed
- activity history for what Blob read, drafted, changed, or failed to do
- a conversation-only control model where Blob can manage many background
  threads while the user stays in one conversation
- a tiny surface over a huge personal work graph: no dashboard tax, no manual
  filing tax, no hunting through app chrome

## Key Difference

Blob's connected apps are limbs, not the soul.

The model may provide reasoning, drafting, speech, planning, or code work. The
server decides what is connected, what is allowed, what requires approval, what
is remembered, what is executed, and what the user sees.

This lets Blob evolve without letting any single model or connector become the
architecture.

## Product Values

- One companion, many tools.
- Mobile-first, voice-first, text-capable.
- Server-owned safety and state.
- Thin clients that render Blob and temporary work components.
- No hidden autonomy.
- No boring generic AI assistant voice.
- No connection without scope, documentation, and user control.
- No irreversible or sensitive action without approval.
