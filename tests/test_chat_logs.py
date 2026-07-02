import json
import tempfile
import unittest
from pathlib import Path

from server.assistant_api.chat_logs import (
    ChatSessionLogger,
    redact_sensitive_terminal_text,
)
from server.assistant_api.session import AssistantResponse, FaceState


class ChatSessionLoggerTests(unittest.TestCase):
    def test_writes_user_and_assistant_events_as_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "chat.jsonl"
            logger = ChatSessionLogger(path)

            logger.log_user("hello")
            logger.log_response(
                "assistant.response",
                AssistantResponse(
                    face_state=FaceState.HAPPY,
                    caption="Hey",
                    speech="Tiny stash acquired.",
                    content="debug content",
                    response_source="model:offline",
                ),
            )

            lines = [
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
            ]

        self.assertEqual(lines[0]["type"], "user.message")
        self.assertEqual(lines[0]["text"], "hello")
        self.assertEqual(lines[1]["type"], "assistant.response")
        self.assertEqual(lines[1]["response"]["face_state"], "happy")
        self.assertEqual(lines[1]["response"]["speech"], "Tiny stash acquired.")
        self.assertEqual(lines[1]["response"]["content"], "debug content")
        self.assertEqual(lines[1]["response"]["response_source"], "model:offline")

    def test_redacts_terminal_auth_codes(self) -> None:
        self.assertEqual(
            redact_sensitive_terminal_text("verify 123456"),
            "[redacted terminal auth code]",
        )
        self.assertEqual(
            redact_sensitive_terminal_text("otp 123456"),
            "[redacted terminal auth code]",
        )
        self.assertEqual(redact_sensitive_terminal_text("hello"), "hello")


if __name__ == "__main__":
    unittest.main()
