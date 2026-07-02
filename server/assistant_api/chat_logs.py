from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .session import AssistantResponse

DEFAULT_CHAT_LOG_DIR = Path("logs/chats")


class ChatSessionLogger:
    def __init__(self, path: Path | None) -> None:
        self.path = path

    @classmethod
    def from_environment(cls) -> "ChatSessionLogger":
        enabled = os.environ.get("ASSISTANT_CHAT_LOG", "1").strip().lower()
        if enabled in {"0", "false", "no", "off"}:
            return cls(None)

        log_dir = Path(
            os.environ.get("ASSISTANT_CHAT_LOG_DIR", str(DEFAULT_CHAT_LOG_DIR))
        )
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return cls(None)

        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path = log_dir / f"blob-chat-{stamp}-{os.getpid()}.jsonl"
        return cls(path)

    def log_user(self, text: str) -> None:
        self._write(
            {
                "type": "user.message",
                "text": redact_sensitive_terminal_text(text),
            }
        )

    def log_response(self, event_type: str, response: AssistantResponse) -> None:
        payload = asdict(response)
        payload["face_state"] = response.face_state.value
        self._write(
            {
                "type": event_type,
                "response": payload,
            }
        )

    def log_http_payload(self, event_type: str, payload: dict[str, Any]) -> None:
        self._write(
            {
                "type": event_type,
                "response": payload,
            }
        )

    def _write(self, payload: dict[str, Any]) -> None:
        if self.path is None:
            return

        event = {
            "timestamp": datetime.now(UTC).isoformat(),
            **payload,
        }
        try:
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(event, ensure_ascii=True) + "\n")
        except OSError:
            self.path = None


def redact_sensitive_terminal_text(text: str) -> str:
    command = text.strip().lower()
    if command.startswith("verify ") or command.startswith("otp "):
        return "[redacted terminal auth code]"
    return text
