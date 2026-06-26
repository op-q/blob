from __future__ import annotations

import os
from pathlib import Path

from .session import AssistantResponse, AssistantSession, FaceState, parse_terminal_message
from .bootstrap import build_auth_service_from_environment, build_runtime_from_environment
from .personality import DEFAULT_VOICE_PROFILE


def _load_dotenv() -> None:
    """Load .env from the repo root if present. No external dependencies."""
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def main() -> None:
    _load_dotenv()
    session = AssistantSession(
        auth_service=build_auth_service_from_environment(),
        runtime=build_runtime_from_environment(),
        voice_profile=DEFAULT_VOICE_PROFILE,
    )
    print_response(session.opening_response())

    while True:
        try:
            raw_input = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            print_response(done_response())
            return

        if raw_input.strip().lower() in {"quit", "exit"}:
            print_response(done_response())
            return

        print_response(session.respond(parse_terminal_message(raw_input)))


def done_response() -> AssistantResponse:
    return AssistantResponse(
        face_state=FaceState.DONE,
        caption="Done",
        speech="Bye.",
    )


def print_response(response: AssistantResponse) -> None:
    print(f"\n[{response.face_state.value}] {response.caption}")
    print(f"assistant> {response.speech}")
