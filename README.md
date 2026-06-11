# Assistant Backend

This is a backend-first AI operator prototype. The backend owns conversation state, wake/sleep behavior, face status, activity, approvals, service connections, and future tool execution. User interfaces should be thin clients that render backend responses.

The first runnable surface is a terminal chat:

```bash
python3 -m assistant_backend
```

The assistant starts asleep. Type `blob` to wake it.

## Why Python

This project is starting in Python because the early product is mostly backend orchestration:

- conversation state
- face-state decisions
- voice and text message handling
- approvals and audit trails
- LLM and tool routing
- future FastAPI endpoints
- future workers for background jobs

Rust or .NET can still be added later for narrow services if they earn their place, but the core backend starts as a Python modular monolith.

## Project Shape

```text
assistant_backend/
  assistant.py   Face states, terminal message parsing, session responses
  runtime.py     Model/provider orchestration and backend response control
  models.py      Provider-agnostic language model port
  services.py    Connector registry for external services
  components.py  Terminal-renderable component definitions
  personality.py Deterministic voice profile and future model prompt
  terminal.py    First local chat surface
docs/
  product/       Product behavior and UX notes
  architecture/  Backend architecture notes
tests/
  test_*.py      Backend behavior tests
```

## Development

No external runtime dependencies are required for the current prototype.

```bash
python3 -m assistant_backend
python3 -m unittest discover -s tests
```

For editable installs and the console command:

```bash
python3 -m pip install -e .
assistant-backend
```

## Current Contract

Every assistant response includes:

- `face_state`: what face a UI should render
- `caption`: a short status label
- `speech`: the assistant response text

The terminal is only the first client. Future mobile, web, or voice clients should consume the same backend-owned response contract.

## Terminal Commands

After waking the assistant with `blob`, try:

```text
connectors
components
connector calendar
connector files
connector github
```

Connector components are declarative backend definitions. They describe available connector actions in a way the terminal can print now and a future UI can render later.

## Personality Without An LLM

The terminal currently uses a deterministic `VoiceProfile`. Backend logic decides the result first, then the voice profile shapes the speech line.

That means personality can change without letting a model invent behavior:

```python
VoiceProfile(
    acknowledgement="Got it.",
    uncertainty_prefix="I cannot see that yet.",
    wake_line="Back with you.",
)
```

This is the right place for early personality: short wake lines, acknowledgements, uncertainty language, and status-specific phrasing. A future LLM can reuse the same personality direction, but it does not need to exist for the assistant to have a voice.

## Not A Model Wrapper

The language model is replaceable. It is a provider behind `LanguageModelProvider`, and the backend decides what it may influence.

The backend owns:

- wake and sleep behavior
- allowed face states
- service connector registry
- approval rules
- activity and audit events
- which provider is active

The model can suggest speech, mood, and possible service intent. It should not directly execute services or bypass backend policy.
