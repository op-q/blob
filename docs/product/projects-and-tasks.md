# Projects, Tasks, And Routines

Blob should help users work without requiring them to understand product
structure on day one.

Users should be able to talk naturally first. Blob can introduce projects only
when durable context would make the work easier to hold. Blob should not suggest
tasks unless the user asks to create, capture, queue, plan, or track work.

## Global User Profile Memory

Each user should have one global profile memory that Blob can use everywhere:
normal conversation, connector choice, project work, and delegated background
work. This profile is Blob's compact "who this user is" note: stable facts,
working style, preferences, recurring constraints, and useful context.

The profile should stay separate from ordinary notes so "list my notes" does
not become a dump of system context. Users can still update it by talking to
Blob, for example with `remember profile: ...`.

## Projects

A project is a durable work context.

Projects can contain:

- overview note
- goal
- people
- connected services
- files, repositories, documents, or links
- active queued tasks
- scheduled tasks
- decisions
- useful memory
- activity history

Examples:

- Build Blob.
- Launch the mobile app.
- Prepare a client proposal.
- Maintain a GitHub repository.
- Plan a hiring process.

## Project Guidance

Many users will not understand or want project structure at the start.

Blob should infer when a project would help and ask lightly:

> This sounds like something we might keep working on. Want me to make it a
> project so I can track tasks, files, and decisions around it?

Blob should translate product terms into plain language:

- project: something ongoing
- task: something to do
- routine: something repeated
- connector: a service Blob can use with permission

Blob should not recommend a project just because the user asks for a small
answer, a daily routine, a quick note, or a one-off reminder.

Every project should have one `Overview` note. It is Blob's compact project
brief: purpose, important assumptions, and what Blob should keep in mind when it
answers, plans, delegates to another worker, or resumes work later. The
overview is project-owned state and should travel with project-scoped work.

## Queued Tasks

A queued task is active workflow.

Queued tasks are things Blob or the user is working through now or soon.

Examples:

- Review this pull request.
- Draft the launch email.
- Prepare meeting notes.
- Find onboarding bugs.
- Update this document.
- Summarize the latest project activity.

Queued tasks can belong to a project, but they do not always have to.

Blob should create or suggest queued tasks only when the user asks for task
capture or when the user is explicitly planning work. It can still make a small
next-step statement in normal conversation without creating a task.

The first working-state form is a task capsule: one compact current-objective
record with objective, scope, status, next action, blocker, budget, and recent
run log. A separate durable `queued_tasks` collection now holds multiple pending
intents with optional project scope and `queued`, `scheduled`, `done`, or
`cancelled` status. Users add, list, complete, cancel, and schedule these rows by
talking to Blob; there is no task CRUD surface.

## Scheduled Tasks

A scheduled task is time-based or recurring.

Examples:

- Every weekday at 8, send a news brief.
- Before meetings, prepare a short briefing.
- Every Friday, summarize project progress.
- Check this repository each morning.
- Remind me to follow up tomorrow.

Scheduled tasks may belong to a project or may be standalone personal routines.

## Standalone Work

Not everything requires a project.

Examples that should not require a project:

- daily news brief
- one-off reminder
- simple timer
- quick question
- quick draft
- personal recurring routine

Blob should avoid forcing structure when the user only wants a small result.

## Global Routines

Some scheduled work belongs to the user globally rather than to a project.

Examples:

- daily weather
- daily news
- morning agenda
- one-off reminder
- weekly personal check-in

These can use Blob's own calendar or routine system without creating a project.

## Blob-Owned Calendar

Blob may have its own calendar for Blob-managed routines, reminders, scheduled
tasks, and internal work plans.

Blob may also connect to external calendars such as Google Calendar when the
user approves the connector and scopes.

Blob-owned calendar state and external calendar state should remain distinct.
Blob should be clear about whether something is on Blob's own schedule or on the
user's connected calendar.

## Current V1 Scheduling Slice

Blob can now hold user-owned one-shot reminders and narrow recurring routines
in its own durable schedule. The supported recurrence vocabulary is deliberately
small: one-shot `at`, `daily`, `weekdays`, and `weekly`. The user sets every
clock by talking; Blob never chooses a default time. It repeats the resolved
absolute time, timezone, and UTC offset and persists only after an explicit
confirmation.

The API process owns the scheduler tick. Fires are claimed once into durable,
retryable `pending_deliveries`. A connected live WebSocket receives a normal
Blob response event; otherwise the next message, nudge, or deliveries poll
drains the response and names any material lateness. A fire beyond the catch-up
window becomes an honest missed notice instead of pretending it ran on time.

Schedules capture the current project when one is active. Scheduled briefings
therefore build the stored project even if the user enters another project
before the fire. Scheduling a queued task links the queue row to the schedule;
its fire prepares a due prompt and asks whether to start, but does not execute
the task. Draining that prompt returns the row to the queue. Only a later
explicit yes/start-it turn sends the stored title, detail, and project context
through the normal Codex conversation path, including its existing connection
and approval gates; declining leaves the row queued.

A user may also set a normal confirmed banked-tasks ping by naming the clock in
conversation. Its fire lists active queued and scheduled tasks as cards and
waits for an explicit task number; on-demand "what's banked?" needs no schedule.
This is a user-set reminder, not token-budget detection or automatic reset-aware
dispatch.

This slice has explicit limits:

- OS push notifications are not implemented. If the app is closed, Blob cannot
  wake the phone; the durable delivery appears when the client reconnects or
  polls.
- Generic scheduled connector actions are not enabled. The prepare seam accepts
  reminder speech, read-only briefing construction, task-due prompts, and
  banked-task list prompts; every other action kind refuses and reports that
  nothing ran. Future scheduled writes must ask for approval at every fire.
- A due fire itself does not start Codex, a connector, or background work. A
  separate explicit conversational yes may use the existing Codex path. Real
  token-signal detection and reset-aware automatic dispatch remain separate,
  approval-aware milestones.
