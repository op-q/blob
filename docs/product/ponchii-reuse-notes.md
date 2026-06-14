# Ponchii Reuse Notes

Reviewed from `/home/user/code/ponchii.zip` on 2026-06-14 Europe/Stockholm.

The goal is not to turn Blob into Ponchii. Ponchii is useful as a mature codebase
reference for repo workflow, Supabase patterns, security gates, UI discipline,
scheduled jobs, realtime service design, and TTS planning.

## Strong Patterns To Reuse

### Repo Operating System

Ponchii has a useful docs workflow:

- `AGENTS.md` gives durable product and coding rules.
- `docs/README.md` maps where docs belong.
- `docs/CODEX_COMMANDS.md` defines short commands like `clean push`, `db push`,
  and `ship check`.
- `docs/rules/SERVICE_DOCS.md` defines how to document external services.
- Version folders and member checklists separate long-term context from active
  work.

Blob should reuse the shape, but keep it lighter. Blob probably needs short
commands and service docs before it needs a full member/version workflow.

### Service Documentation

Ponchii's service-doc rule is directly useful for Blob connectors. Every real
connector should have a compact service doc with:

- last checked date
- official docs links
- env var names without values
- source-of-truth boundaries
- security rules
- failure modes
- validation steps

This should become the rule for `web_search`, Supabase, future calendar/email
connectors, TTS, speech-to-text, hosting, and realtime.

### Auth And Abuse Guards

Ponchii web auth is the useful reference, not the old mobile password flow.

Reusable ideas:

- normalize and validate email before auth calls
- one route for sending OTP and one route for verifying OTP
- friendly mapped errors for Supabase auth edge cases
- rate limits by IP and email
- optional CAPTCHA escalation after suspicious repeated attempts
- verification failure counters that clear after success

Blob should use the same spirit for terminal and future mobile auth.

### API Security Gate

Ponchii's proxy/middleware has useful concepts:

- one global gate for session refresh, redirects, allowlists, and rate limits
- direct API access can be blocked unless it is a public route or has an
  internal server-only header
- different rate-limit buckets for auth, public APIs, proxy calls, and general
  traffic
- graceful local fallback when Redis is not configured

Blob should translate this into Python/FastAPI middleware once the mobile app
talks to the server.

### Supabase RPC And RLS Shape

Ponchii leans on migrations, RLS, strict grants, and `security definer` RPCs for
controlled mutations. Good ideas for Blob:

- clients should read/write through narrow server or RPC paths
- use RLS for user-owned state
- keep service-role operations server-only
- use advisory locks and explicit caps where duplicate work or abuse matters
- keep cleanup/job tables service-role controlled

Blob should apply this to profiles, assistant sessions, connectors, queued work,
scheduled routines, approvals, memory, and activity logs.

### Scheduled Jobs

Ponchii's digest and cleanup workers are a good model for Blob routines:

- timestamped job rows
- idempotent status transitions
- cron secret in the Authorization header
- explicit `processing`, `sent` or `failed` state
- `last_error` recorded for diagnosis
- local timezone handling for scheduled output

Blob's daily weather/news, routine checks, and cleanup jobs should follow this
shape.

### Realtime Contracts

The Rust chat service has useful future patterns:

- signed short-lived tokens for realtime connections
- origin allowlists
- connection and message rate limits
- recent-history replay on connect
- stable JSON event types and stable error codes
- heartbeat and idle timeout behavior

Blob does not need the Rust service now, but voice/realtime should reuse these
contract ideas when the terminal prototype becomes a live API.

### UI Discipline

Ponchii's visual identity should not be copied wholesale. The reusable part is
the design-system discipline:

- named theme tokens for colors, spacing, radius, shadows, and typography
- shared button/input primitives
- consistent loading, empty, and error states
- avoid random one-off values inside screens

Blob should keep its own minimal, voice-first identity, but use the same token
discipline for mobile and future web.

### TTS Planning

Ponchii's TTS plan maps well to Blob:

- one internal speech API
- provider adapters behind that API
- voice catalog as data, not hardcoded logic
- license/commercial-use metadata for voices
- generated audio and model binaries stay out of git
- cache/store generated audio outside the repo

Blob can start this in Python. Rust/native should wait until latency, local
audio, or provider tooling proves the need.

### CI And Validation

Ponchii's root scripts and GitHub Actions split validation by surface: web,
mobile, and Rust service. Blob should eventually mirror that:

- Python tests for server
- mobile lint/typecheck for React Native
- migration validation when Supabase grows
- later, realtime/audio service checks if those services exist

## Do Not Reuse Yet

- Ponchii mobile auth is old password auth and should not guide Blob.
- Stripe/payment implementation should stay out of Blob for now under the
  current connector safety rules.
- The full Next.js proxy architecture is too heavy until Blob has a web app.
- Rust microservices are not needed until a measured audio/realtime boundary
  appears.
- Ponchii's dark creative-platform styling should not become Blob's visual
  identity by default.

## Blob Follow-Ups

- Add a service-doc template before the first real connector.
- Add a `web_search` service doc when implementing search.
- Add auth abuse limits before mobile auth is public.
- Add an API security/rate-limit plan before FastAPI/mobile server work.
- Model scheduled routines after Ponchii's digest/job pattern.
- Model future realtime voice events after the chat service's stable JSON event
  contract.
