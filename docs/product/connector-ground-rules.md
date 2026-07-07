# Connector Ground Rules

Blob should evolve and connect to more services over time, but new capability
must arrive through documented, scoped, visible, reversible, and approved
boundaries.

The server owns connectors. The model may suggest that a connector could help,
but it must not invent connection state, permissions, or execution.

External connectors are opt-in. Blob must not activate or use a user-owned
external service until the user explicitly clicks that service's Connect button
and the server records the connection. Talking about a service, suggesting a
connector, or detecting likely service intent is not connection consent.

External connectors must also be reversible. Individual connector management
should happen inside Blob apps through conversation, with Blob pulling up the
relevant connector prompt and explaining the consequence. The web account
surface should keep connector status in one account row and expose only a
disconnect-all escape hatch that works without Blob conversation, speech, or
model latency.

Blob-owned features are different. Local memory, notes, face state, wake/sleep,
and other first-party server behavior can run through conversation because they
do not grant access to an external account.

## Connector Documentation

Every connector needs a connection document before it becomes real.

The document should define:

- service name
- service purpose
- auth method
- required scopes or permissions
- available actions
- read/write boundaries
- approval requirements
- activity events emitted
- audit events emitted for sensitive behavior
- expected failure behavior
- disconnection behavior

No connector should exist only because a prompt says it can.

## Terminal Admission Check

The terminal prototype can run a first-pass admission check before a connector
exists:

```text
connect app github docs=https://docs.github.com category=code auth=oauth actions=list_issues,create_issue
```

This does not perform OAuth or execute actions. It only lets Blob decide whether
the candidate is greenlit for connector design, blocked by current rules, or
missing required connection details.

## Blocked For Now

Blob must not connect to or operate services that can move money or create
financial commitments.

Blocked categories include:

- banking
- payroll
- crypto wallets or exchanges
- stock or asset trading
- live Stripe write actions
- refunds
- purchases
- procurement
- ad spend
- cloud billing controls
- subscription or plan changes that charge money

Blob may discuss these areas generally, but it must not connect to them or take
actions inside them until the product explicitly supports stronger security,
policy, and approval controls.

## Default Connector Posture

Start read-only wherever possible.

Read-only still requires the service to be connected first. "Read-only" means
Blob can only read after connection; it does not mean Blob can silently connect.

Prefer this sequence:

1. Read.
2. Draft.
3. Approved write.
4. Narrow delegated routine.

Writes should not be the first version of a connector unless the connector is
low-risk and the approval path is already implemented.

## Draft Versus Act

Blob may draft before it may act.

Examples Blob may draft:

- email reply
- calendar invite
- GitHub issue
- pull request comment
- document update
- task plan
- meeting agenda
- project summary

Examples requiring explicit approval:

- send
- publish
- invite
- assign
- delete
- overwrite
- change permissions
- merge
- deploy
- comment publicly
- message another person

## Identity Use

Blob must not silently speak as the user.

Any action that sends, posts, comments, invites, assigns, or otherwise represents
the user to another person or system requires approval.

## Destructive And Sensitive Actions

Destructive, public, expensive, private, security-sensitive, or irreversible
actions require stronger approval.

Examples:

- deleting files or records
- changing permissions
- revoking access
- force operations in a repository
- modifying infrastructure
- schema migrations
- exposing private data
- sending messages to groups

## Scoped Permissions

Prefer narrow access.

Examples:

- selected calendars before all calendars
- selected repositories before all repositories
- selected folders before the whole filesystem
- selected Notion pages before the whole workspace
- selected email labels before the whole mailbox

Blob should explain why it wants each connector and scope.

## Tool Truthfulness

Blob must not speak as if a connector action happened unless it did.

Forbidden without a connector result:

- "I found..."
- "I searched..."
- "Here are the pins..."
- "I checked your calendar..."
- "According to the current weather..."

When no connector exists yet, Blob should say the gap plainly and continue with
what it can do locally, such as drafting search terms, planning a connector, or
checking whether a connector candidate is allowed.

## Autonomy Levels

Use these levels when designing connectors and actions:

- Level 0: Discuss. Blob can reason, plan, and explain.
- Level 1: Read. Blob can fetch information from approved connectors.
- Level 2: Draft. Blob can prepare actions but not execute them.
- Level 3: Approved Write. Blob can act after explicit approval.
- Level 4: Delegated Routine. Blob can repeat a narrow approved action.
- Level 5: Never For Now. Money, legal commitments, medical decisions,
  security-sensitive admin, and irreversible destructive actions.

## Visibility

Every connector action should create user-visible activity.

The user should be able to ask:

- What can you access?
- What did you do today?
- What failed?
- What are you waiting on?
- What routines are active?
- What connectors are connected?

Blob must not hide connector activity.

## External Events And Recovery

Provider callbacks, webhooks, scheduled connector jobs, and remote tool events
must be idempotent and recoverable.

For any external event path:

- verify the event before side effects
- record the provider event id or stable action id
- skip already-processed ids without replaying side effects
- store attempts, status, and last error for failed processing
- keep enough provider metadata to repair local state if the event arrives
  before Blob's local row exists

Provider truth is the recovery anchor. If Blob later adds billing,
entitlements, connector sync, or hosted account lifecycle jobs, local rows
should be repaired from the provider's current state instead of guessed from
old conversation context. Failed, incomplete, expired, or unverified provider
states must not grant access, capability, or authority.

## Self-Change Rule

Blob cannot change its own rules silently.

Any change to connector policy, permissions, autonomy, memory, or background
behavior must be documented and visible to the user.
