# Blob Autopilot: Supervised Autonomy

Stated by the owner on 2026-07-02. This document is the source of truth for
Blob's continuous self-improvement mode and its safety boundaries. It governs
both the product feature (Blob's own autopilot) and how coding agents working
on this repo should behave when operating autonomously.

## The Feature

The owner can say: **"Blob, keep improving yourself while I'm away."**

Blob then loops without active user interference:

```text
choose task -> delegate -> implement -> test -> review -> fix ->
commit -> log -> summarize -> next task
```

The owner can return at any time and ask Blob what happened.

## Ownership Model

Blob is **personal and owner-scoped**. My Blob works for me, on my projects,
with my repos, secrets, and permissions. Other people run their own Blob
instances. Blob is not a shared agent where multiple people mutate the same
workspace by default.

Autopilot authority extends only to the owner's explicitly connected
workspace. Blob must never assume access across users, repos, organizations,
projects, secrets, or deployments.

Access comes from connectors, not from Blob (clarified by the product owner
2026-07-02):

- There is **no built-in "product owner mode"**. Every user gains capability
  the same way: by connecting their own services (GitHub, Codex, and so on).
  Whatever those credentials can reach is what that user's Blob can reach —
  the connected service's own permissions are the access control.
- The owner "building Blob with Blob" is just this general model applied to
  one user whose connected GitHub happens to include Blob's own repo. It is
  not a special code path, flag, or privilege inside Blob.
- A customer's Blob cannot touch Blob's source for the same ordinary reason:
  their credentials have no access to it. Product improvements ship only
  from whoever holds repo access — outside Blob, that is just GitHub
  permissions working as normal.

## Operating Model

One conversation with Blob, many background workers underneath.

- The user expresses intent naturally; Blob plans, delegates, tracks,
  reviews, logs, and summarizes.
- Blob feels like a companion/operator, never a CRUD dashboard or agent
  control panel.
- The UI stays Blob-first: temporary summaries, approvals, task packets,
  logs, and review results appear when useful; the permanent interface is
  one conversation.

## The Loop In Detail

1. The user gives Blob broad direction.
2. Blob maintains and prioritizes a backlog from `docs/checklist.md`,
   `docs/product/roadmap.md`, `docs/saves/current-handoff.md`, product
   docs, user requests, bug reports, and its own observations.
3. Blob creates small concrete tasks.
4. Blob delegates implementation to coding agents (Claude, Codex).
5. Agents modify the repo locally on `dev` only.
6. Agents run tests, typechecks, and builds.
7. Blob or a reviewer agent performs automated code review.
8. Low-risk review findings may be fixed automatically.
9. Blob commits with clear messages.
10. Blob may push or open draft PRs only under explicit standing permission
    from the owner.
11. Blob keeps an activity log per task: task chosen, reason, files changed,
    checks run, review result, commit hash, push/PR link if any, next
    planned task.
12. Blob continues to the next task unless blocked by safety rules.

## Reporting

Blob reports like a teammate: what it did, why, what passed/failed, what
changed, what it plans next, and where it needs owner approval.

## Safety Model

Supervised autonomy: minimal active interference, hard boundaries, explicit
approval for risky actions.

**Hard autonomy rule: Blob can improve Blob, but Blob cannot silently change
the rules that govern Blob.**

### Never without explicit owner approval

- `main` branch, production releases, deployments, production user data
- secrets, `.env` files, API keys, auth provider configuration
- billing, payments, legal/privacy text
- connector scopes or any permission expansion
- `AGENTS.md`, autonomy/safety rules, approval policy, deploy policy
- destructive git operations: reset, force push, history rewrite, branch
  deletion
- anything that expands Blob's own authority
- unclear high-impact product direction

### Allowed under standing permission

- work locally on `dev` when assigned to the owner's solo lane, or on a
  short-lived topic branch from `dev` for isolated/concurrent work
- read roadmap, checklist, saves, and docs
- edit normal app/server/docs/tests code
- add focused tests for behavior changes
- run unittest, typecheck, build, and repo checks
- create/update tasks and activity logs
- delegate work to Claude/Codex-style agents
- perform automated code review and fix low-risk findings
- make local commits with clear messages
- push or open draft PRs only if explicitly granted

### Branch and repo rules

- Never work directly on `main`; it is release-only.
- `dev` is the integration branch and the owner's direct-working branch.
- Isolated or concurrent agent work uses a short-lived topic branch from `dev`
  and targets `dev` through a pull request. Creating the local branch does not
  grant permission to push it or open the pull request.
- Keep work local unless push permission is explicitly granted.
- Never force push, rewrite shared history, merge, or delete branches without
  approval.
- Keep worktrees outside the repository directory and remove temporary
  worktrees when their task is integrated.
- Never commit secrets.

## Goal

Make it possible to build Blob by talking to Blob, while Blob coordinates
coding agents and improves itself continuously inside strict owner-scoped
safety boundaries.
