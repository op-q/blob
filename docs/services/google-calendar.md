# Google Calendar Service

Last checked: 2026-07-10

## Official Docs

- Calendar API create events: https://developers.google.com/workspace/calendar/api/guides/create-events
- Events insert reference: https://developers.google.com/workspace/calendar/api/v3/reference/events/insert
- Events update reference: https://developers.google.com/workspace/calendar/api/v3/reference/events/update
- Events patch reference: https://developers.google.com/workspace/calendar/api/v3/reference/events/patch
- Events delete reference: https://developers.google.com/workspace/calendar/api/v3/reference/events/delete
- OAuth for desktop apps: https://developers.google.com/identity/protocols/oauth2/native-app
- Calendar API scopes: https://developers.google.com/workspace/calendar/api/auth

## Env Vars

- `GOOGLE_CALENDAR_ACCESS_TOKEN`: temporary local development token for direct API calls.
- Future: `GOOGLE_CALENDAR_CLIENT_ID`, `GOOGLE_CALENDAR_CLIENT_SECRET`, and a server-owned encrypted token store.

## Boundaries

- Blob owns intent parsing, approval policy, activity records, result formatting,
  and final user-facing speech.
- Google owns calendar data, OAuth consent, token issuance, Calendar API
  behavior, quota, and provider errors.
- The reasoning model may suggest calendar intent, but the server must create
  the connector request and enforce approval before writes.

## Tool Parameters

- `calendar.list_events`: optional `calendar_id` and `max_results`.
- `calendar.create_event`: required `summary`, `start`, and `end`; optional
  `calendar_id`, `location`, `description`, and `time_zone`.
- `calendar.update_event`: required `event_id`; optional `calendar_id` and any
  changed event field (`summary`, `start`, `end`, `location`, `description`,
  `time_zone`).
- `calendar.delete_event`: required `event_id`; optional `calendar_id`.

## Security Rules

- External connector. The user must connect Google Calendar before Blob can read
  or write calendar data.
- Read action: `calendar.list_events`.
- Write actions requiring explicit approval: `calendar.create_event`,
  `calendar.update_event`, and `calendar.delete_event`.
- Google documents that event creation requires Calendar edit scope
  `https://www.googleapis.com/auth/calendar`.
- OAuth tokens are server-only and must never be exposed to mobile or web
  clients.
- Production tokens must be encrypted at rest and revocable through the account
  connector surface.
- Calendar writes must produce visible activity events.
- Delete is destructive and always requires approval, even in future delegated
  routines.

## Failure Modes

- Missing connector connection: policy gate blocks execution.
- Missing OAuth token/config: connector returns `needs_config`.
- Missing event fields: connector returns `missing_input`.
- Google HTTP/provider error: connector returns structured `failed`.
- Bad provider response: connector returns structured `failed`.

## Validation

```bash
python3 -m unittest tests.test_calendar_connector
python3 -m unittest tests.test_runtime
```

Without OAuth config, Calendar should fail closed with `needs_config`. Write
commands should create approval requests before execution.

## Status

Prototype connector scaffold. Direct API calls are implemented behind a
temporary local token path, but production OAuth connect/refresh/revoke is not
implemented yet.
