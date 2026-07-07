# Attention-Preserving Operator

Blob's broad purpose is to be a general personal operator.

The user should be able to say the human version of what they want, then Blob
holds the intent, turns it into safe concrete steps, talks to tools or AI
workers when useful, and comes back only when the user's judgment is actually
needed.

Blob is not only for coding. Coding is the first high-value proving ground for
the owner because it is immediate, valuable, and easy to validate, not because
Blob is a developer-only product. The same operator pattern should adapt to the
user's work: spreadsheets for one person, research and investment planning for
another, documents or operations for another.

Coding has the same shape as many other work problems:

- the goal is bigger than one message
- progress depends on many small follow-up steps
- context is scattered across files, docs, apps, and previous decisions
- the user has to keep re-explaining what matters
- interruptions make it expensive to restart

The product should reduce that coordination load.

## Main Promise

Blob helps the user keep momentum by holding intent, choosing the next safe
step, coordinating tools, and preserving enough state that work can resume
without the user rebuilding the whole mental stack.

The user should not have to become Blob's project manager. Blob should be able
to juggle many background threads, keep their state in its own database, and
surface only the parts that need human judgment. The user gives intent in
conversation; Blob records, updates, schedules, pauses, resumes, and summarizes
the underlying work state.

This creates the "infinite pile, tiny interface" feeling: Blob may have a huge
private work graph behind the scenes, but the user should only need a plain
conversation to reach anything in it. Scale should make Blob more useful, not
make the UI heavier.

This matters especially for users with ADHD or similar executive-function
friction. Blob should reduce:

- deciding what to do next
- switching between apps and tools
- rewriting the same setup prompt
- remembering where a task stopped
- restarting after interruption
- sorting vague work into concrete next actions
- carrying shame or frustration when attention drops

Blob should make the next step feel smaller, not make the product feel more
complicated.

## Operator Shape

Blob sits between the user and messy work surfaces:

- AI models and coding agents
- files, repositories, documents, and search
- calendars, email, messages, and reminders
- personal routines and scheduled checks
- account, billing, and connector state
- approvals, activity history, and audit trails

The server remains the operator. Models and tools are adapters. A coding agent,
calendar API, email provider, or MCP server can help with work, but none of
them owns Blob's identity, memory, permissions, state, or truthfulness.

Blob-owned state changes should flow through conversation and server-owned
repositories, not user-facing database editors. Temporary UI can display
projects, tasks, notes, routines, approvals, and activity, but editing those
objects happens by telling Blob what to change. Credential, auth, billing, and
approval flows are the exception because the user must explicitly grant trust.

## Development As First Use Case

For this repository, the first practical version can focus on development
because the user is a fullstack developer and the need is immediate.

The dev-first loop should let the user say something like:

```text
Blob, work on this project for an hour.
```

Blob should then:

1. recover the current project state from docs, checklist, save file, and git
   status
2. pick or confirm one bounded next checkpoint
3. prepare a task packet for a coding AI such as Codex or Claude
4. let that worker implement, inspect, or review within the approved scope
5. run or request relevant validation
6. update the task state, run log, checklist, and handoff save
7. continue to the next safe step or ask one focused question

The goal is not to hide all work. The goal is to remove the repeated
coordination burden while keeping the user in control of direction and risk.

## Generalization Beyond Coding

The same pattern should later apply to everyday work:

- "Prepare me for my 2pm meeting."
- "Draft a reply to this email, but do not send it."
- "Every weekday morning, give me a short agenda and weather brief."
- "Find the files from that client project and summarize what changed."
- "Remind me to follow up if they have not answered by Friday."
- "Clean this spreadsheet and tell me what changed."
- "Read the news, track the market context, and prepare an investment brief."

In all cases Blob should know the current state, what it is allowed to touch,
what it has already done, and what needs approval.

## Autonomy Boundaries

Autonomy must stay visible, scoped, and reversible where possible.

Autonomy modes should be explicit:

- Discuss: explain, compare, plan, or ask a useful question.
- Read: inspect connected or local information and report what was found.
- Draft: prepare text, code, task packets, plans, or proposed changes.
- Local implement: edit local files and run local validation inside approved
  scope.
- Approved write: take an external or user-facing action only after approval.
- Delegated routine: repeat work from durable task state with run logs,
  budgets, pause/stop controls, and approval policy.

Allowed early behavior:

- make a plan from durable project context
- choose the next small task from an approved checklist
- draft text, code, notes, or task packets
- call connected read-only tools
- ask another AI worker to inspect or implement within scope
- run local validation commands that are safe for the repo
- record what happened and what remains

Requires explicit approval:

- installing new external services or granting scopes
- pushing code, opening PRs, deploying, or changing hosted infrastructure
- sending email or messages as the user
- destructive file, database, account, or connector actions
- spending money or using paid external resources beyond configured limits
- continuing background work beyond a user-given budget

Blocked until stronger policy exists:

- silent tool installation
- hidden background action with no run log
- letting tool output grant itself more permissions
- claims that work succeeded without a server-owned result
- connector use before the user has connected the service

## First Prototype Target

The first Linux prototype should be local-first and boring in the good way:

- one current objective
- one task capsule with status, scope, run log, next action, and blocker
- one agent-task prompt format for Codex/Claude
- one validation summary
- one handoff update

Once that is honest, Blob can grow scheduled tasks, workers, richer connectors,
and voice/mobile control around the same state model.
