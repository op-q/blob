import unittest
from unittest.mock import patch

from server.reasoning.models import ConversationMessage, MessageRole, ReasoningRequest
from server.reasoning.ollama_provider import (
    OllamaReasoningProvider,
    extract_ollama_message_text,
    strip_thinking,
)


class OllamaProviderTests(unittest.TestCase):
    def test_provider_builds_chat_payload(self) -> None:
        provider = OllamaReasoningProvider(
            model="llama3.2:3b",
            base_url="http://localhost:11434",
        )

        payload = provider._build_body(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.SYSTEM, content="Be Blob."),
                    ConversationMessage(role=MessageRole.USER, content="Hey."),
                ]
            )
        )

        self.assertEqual(payload["model"], "llama3.2:3b")
        self.assertEqual(payload["stream"], False)
        self.assertEqual(payload["options"]["num_predict"], 120)
        self.assertEqual(payload["options"]["temperature"], 0.9)
        self.assertEqual(payload["options"]["repeat_penalty"], 1.3)
        self.assertFalse(payload["think"])
        self.assertEqual(
            payload["messages"],
            [
                {"role": "system", "content": "Be Blob."},
                {"role": "user", "content": "Hey."},
            ],
        )

    def test_provider_can_be_created_from_environment(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "OLLAMA_MODEL": "llama3.2:3b",
                "OLLAMA_BASE_URL": "http://ollama.local:11434",
                "OLLAMA_NUM_PREDICT": "48",
                "OLLAMA_TEMPERATURE": "0.4",
            },
            clear=True,
        ):
            provider = OllamaReasoningProvider.from_environment()

        self.assertIsNotNone(provider)
        self.assertEqual(provider.model, "llama3.2:3b")
        self.assertEqual(provider.base_url, "http://ollama.local:11434")
        self.assertEqual(provider.num_predict, 48)
        self.assertEqual(provider.temperature, 0.4)

    def test_extract_ollama_message_text(self) -> None:
        self.assertEqual(
            extract_ollama_message_text(
                {"message": {"role": "assistant", "content": "  Hello.  "}}
            ),
            "Hello.",
        )

    def test_strip_thinking_removes_qwen_think_blocks(self) -> None:
        self.assertEqual(
            strip_thinking("<think>private scratchpad</think>\nVisible answer."),
            "Visible answer.",
        )


if __name__ == "__main__":
    unittest.main()
