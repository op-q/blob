# Security Policy

BLOB is proprietary software owned by Ponchii OÜ. We take security reports
seriously and appreciate responsible disclosure.

## Reporting a Vulnerability

**Do not open a public GitHub issue for security problems.**

Report vulnerabilities privately to:

- **Email:** [hello@ponchii.com](mailto:hello@ponchii.com) (subject: `SECURITY: <short summary>`)

Include what you can:

- A description of the issue and its impact
- Steps to reproduce or a proof of concept
- Affected surface (see scope below) and any relevant versions/commits

You should receive an acknowledgement within 5 business days. Please give us a
reasonable window to investigate and fix the issue before any disclosure.

## Scope

- This repository (server, mobile, desktop, and web code)
- The hosted API at `api.ponchii.com`
- The web app at `blob.ponchii.com`

**Out of scope / rules of engagement:**

- No testing against production user data or other users' accounts
- No denial-of-service, spam, or social engineering
- No automated scanning that degrades the hosted services

## What Counts

Especially interesting: authentication/authorization bypass, entitlement-gate
bypass, secret or credential exposure, connector approval-gate bypass, RLS or
data-isolation failures, and anything that lets the assistant act without the
required user approval.

## Handling Secrets

If you find a leaked credential (in code, history, or logs), report it privately
and do not use it. Never commit secrets to this repository — see
`docs/services/` for each service's security rules.
