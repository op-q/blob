# Service Docs Rule

Every real connector or external service must have a compact service doc before
production auth or execution is enabled.

## Required Sections

- Last checked date.
- Official docs links.
- Environment variable names without values.
- Source-of-truth boundaries.
- Security rules.
- Failure modes.
- Validation steps.
- Current implementation status.

## Rules

- Never commit secrets.
- Prefer official docs links over blog posts.
- Record whether a service is optional or required for the zero-key local path.
- Name approval requirements for write, send, delete, publish, invite, or
  user-representing actions.
- Keep service docs updated when env vars, scopes, actions, or failure modes
  change.

## Template

```md
# <Service Name>

Last checked: YYYY-MM-DD

## Official Docs

- <link>

## Env Vars

- `EXAMPLE_KEY`: purpose, server-only/client-safe.

## Boundaries

- What Blob owns.
- What the external service owns.

## Security Rules

- Auth/scopes.
- Approval requirements.
- Storage rules.

## Failure Modes

- Missing configuration.
- Provider/network failure.
- Bad response or rate limit.

## Validation

- Local command/test.
- Expected safe failure when unconfigured.

## Status

- Prototype/ready/blocked.
```
