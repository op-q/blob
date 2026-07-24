import io
import json
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from server.reasoning.anthropic_provider import (
    AnthropicMessagesProvider,
    AnthropicProviderError,
    extract_anthropic_text,
)
from server.reasoning.models import ConversationMessage, MessageRole, ReasoningRequest


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class AnthropicProviderTests(unittest.TestCase):
    def test_provider_builds_messages_payload_with_top_level_system(self) -> None:
        provider = AnthropicMessagesProvider(api_key="test-key", model="test-model")
        payload = provider._build_body(
            ReasoningRequest(
                messages=[
                    ConversationMessage(MessageRole.SYSTEM, "Be Blob."),
                    ConversationMessage(MessageRole.USER, "Hello"),
                    ConversationMessage(MessageRole.ASSISTANT, "Hi"),
                    ConversationMessage(MessageRole.TOOL, "Tool evidence"),
                ]
            )
        )
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["system"], "Be Blob.")
        self.assertEqual(
            payload["messages"],
            [
                {"role": "user", "content": "Hello"},
                {"role": "assistant", "content": "Hi"},
                {"role": "user", "content": "Tool evidence"},
            ],
        )

    def test_provider_uses_messages_api_headers_and_parses_text(self) -> None:
        provider = AnthropicMessagesProvider(api_key="secret", model="test-model")
        with patch(
            "server.reasoning.anthropic_provider.request.urlopen",
            return_value=FakeResponse(
                {"content": [{"type": "text", "text": "Hello from Claude."}]}
            ),
        ) as mocked:
            response = provider.generate(
                ReasoningRequest(
                    messages=[ConversationMessage(MessageRole.USER, "Hello")]
                )
            )
        self.assertEqual(response.speech, "Hello from Claude.")
        http_request = mocked.call_args.args[0]
        self.assertEqual(http_request.get_header("X-api-key"), "secret")
        self.assertEqual(http_request.get_header("Anthropic-version"), "2023-06-01")

    def test_environment_requires_key_and_accepts_model_override(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(AnthropicMessagesProvider.from_environment())
        with patch.dict(
            "os.environ",
            {"ANTHROPIC_API_KEY": "key", "ANTHROPIC_MODEL": "custom"},
            clear=True,
        ):
            provider = AnthropicMessagesProvider.from_environment()
        self.assertEqual(provider.model, "custom")

    def test_extract_text_ignores_non_text_blocks(self) -> None:
        self.assertEqual(
            extract_anthropic_text(
                {
                    "content": [
                        {"type": "thinking", "thinking": "hidden"},
                        {"type": "text", "text": "one"},
                        {"type": "text", "text": "two"},
                    ]
                }
            ),
            "one\ntwo",
        )

    def test_rejected_credentials_raise_clear_error_without_key(self) -> None:
        provider = AnthropicMessagesProvider(api_key="do-not-print")
        http_error = HTTPError(
            provider.base_url,
            401,
            "unauthorized",
            {},
            io.BytesIO(b'{"error":"bad key"}'),
        )
        with patch(
            "server.reasoning.anthropic_provider.request.urlopen",
            side_effect=http_error,
        ):
            with self.assertRaises(AnthropicProviderError) as raised:
                provider.generate(
                    ReasoningRequest(
                        messages=[ConversationMessage(MessageRole.USER, "Hello")]
                    )
                )
        self.assertIn("ANTHROPIC_API_KEY", str(raised.exception))
        self.assertNotIn("do-not-print", str(raised.exception))

    def test_timeout_is_reported_clearly(self) -> None:
        provider = AnthropicMessagesProvider(api_key="do-not-print", timeout_seconds=7)
        with patch(
            "server.reasoning.anthropic_provider.request.urlopen",
            side_effect=TimeoutError(),
        ):
            with self.assertRaises(AnthropicProviderError) as raised:
                provider.generate(
                    ReasoningRequest(
                        messages=[ConversationMessage(MessageRole.USER, "Hello")]
                    )
                )
        self.assertIn("timed out after 7s", str(raised.exception))
        self.assertNotIn("do-not-print", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
