# Server

The server remains the product brain.

Runnable server code lives in this tree. Client apps should capture input and
render returned state; product rules and side effects belong here.

- `assistant_api/`: HTTP, websocket, and API composition root
- `reasoning/`: hosted/local model, speech, and transcription adapter boundaries
- `auth/`: users, sessions, devices, and provider identities
- `billing/`: Stripe, subscriptions, entitlements, and usage
- `connectors/`: external service integrations
- `realtime/`: websocket/SSE streaming, presence, and live status
- `workers/`: background jobs and queue consumers
- `workflows/`: durable multi-step automations and approvals

Do not split these into separately deployed services until one boundary has a
measured scaling, ownership, reliability, or deployment reason.
