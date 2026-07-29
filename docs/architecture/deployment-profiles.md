# Deployment Profiles

Last checked: 2026-07-20

Blob is one server-first product with three supported deployment profiles. The
profile chooses identity, storage, and billing posture. It does not choose the
reasoning brain or coding worker.

| Profile | Intended surface | Identity and access | Product state | Billing |
|---|---|---|---|---|
| `local` | Blob on the owner's computer | One local user; no bearer token; bind to loopback by default | SQLite on that computer | Never checked |
| `hosted` | Mobile app backed by the owner's cloud API | Supabase bearer identity | Postgres/Supabase plus configured server storage | Existing role/trial/subscription entitlement |
| `self_hosted` | Blob on an owner-operated server | One required high-entropy bearer token | SQLite on that server | Never checked |

Reasoning remains independently selectable with `BLOB_BRAIN_PROVIDER`.
Local CLI workers also remain independently configured, but can only see files
on the machine running the Blob server.

## Local Computer

Use this for Blob as a coding assistant over projects on the same computer:

```bash
export BLOB_MODE=local
export ASSISTANT_API_HOST=127.0.0.1
export ASSISTANT_DB_PATH=data/assistant.sqlite3
export BLOB_ALLOWED_ROOTS=/home/you/code
python3 -m server.assistant_api.doctor
python3 -m server.assistant_api
```

Local mode does not attach Supabase authentication even when old Supabase
variables are present. Do not expose this mode on a public interface; it has no
remote caller authentication.

## Mobile Cloud

The current Fly deployment plus the Expo mobile application is the `hosted`
profile:

```bash
export BLOB_MODE=hosted
export SUPABASE_URL=https://your-project.supabase.co
export SUPABASE_PUBLISHABLE_KEY=...
export DATABASE_URL=postgresql://...
```

Hosted HTTP and WebSocket callers must present a valid Supabase bearer token.
Blob then evaluates the existing database-owned entitlement rule. For the
current one-person operation, keep public signup closed in Supabase and set the
owner's `public.account_access.role` to `admin`; `admin` and `comped` roles
bypass subscription checks. Do not remove the trial/subscription branches:
they are the future commercial path.

The production mobile profiles already point at `https://api.blob.lifbom.com`, and
`fly.toml` explicitly selects `BLOB_MODE=hosted`. Deployment, secret changes,
Supabase administration, and DNS remain owner-only operations.

## Owner Self-Hosted Server

Use this for a private server without Supabase or subscription dependencies:

```bash
export BLOB_MODE=self_hosted
export BLOB_SELF_HOSTED_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
export ASSISTANT_DB_PATH=/var/lib/blob/assistant.sqlite3
export ASSISTANT_API_HOST=127.0.0.1
python3 -m server.assistant_api.doctor
python3 -m server.assistant_api.http
```

Store the generated token in the server's secret manager, not in Git. Every
non-health HTTP request and WebSocket session must send:

```text
Authorization: Bearer <BLOB_SELF_HOSTED_TOKEN>
```

Missing token configuration returns `503`; missing or wrong caller tokens
return `401`. Blob compares tokens in constant time and maps the accepted
caller to `ASSISTANT_LOCAL_USER_ID`. Supabase auth and subscription checks stay
off in this profile.

Keep the API behind HTTPS when it leaves loopback or a trusted private network.
Use a reverse proxy or private overlay network, configure strict
`ASSISTANT_ALLOWED_ORIGINS`, restrict inbound network access, back up the
SQLite file, and rotate the token if it may have leaked. CORS and the optional
internal API header are defense-in-depth; neither replaces the owner bearer
token.

The current mobile app signs in through Supabase and therefore targets the
`hosted` profile. Pointing a client at `self_hosted` also requires that client
to support the owner token; no token-entry UI is added to the one-person mobile
surface in this slice.

## Continuity Is Not Implemented Yet

These profiles run the same Blob code, but they are separate installations:

- Their memory, projects, tasks, approvals, connector credentials, activity,
  and SQLite/Postgres rows do not synchronize.
- A worker on the local computer can access only approved local roots. A Fly or
  self-hosted worker sees only repositories mounted on that server.
- A cloud Blob cannot silently reach files on the owner's computer.

The next continuity layer should synchronize selected Blob-owned state under
owner control. Project-file access needs an explicit paired local agent or
repository workflow, never an implicit remote filesystem path.
