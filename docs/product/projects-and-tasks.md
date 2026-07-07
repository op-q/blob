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

The first implementation form is a task capsule: one compact current-objective
record with objective, scope, status, next action, blocker, budget, and recent
run log. This is the local prototype substrate for Blob continuing work without
asking the user to rebuild context after every small step.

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
