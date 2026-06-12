import unittest
from unittest.mock import patch

from server.reasoning.models import ConversationMessage, MessageRole, ReasoningRequest
from server.reasoning.openai_provider import OpenAIResponsesProvider, extract_response_text


class OpenAIProviderTests(unittest.TestCase):
    def test_provider_builds_responses_payload_with_system_instructions(self) -> None:
        provider = OpenAIResponsesProvider(api_key="test-key", model="test-model")

        payload = provider._build_body(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.SYSTEM, content="Be steady."),
                    ConversationMessage(role=MessageRole.USER, content="Discuss this."),
                ]
            )
        )

        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["instructions"], "Be steady.")
        self.assertEqual(payload["input"], [{"role": "user", "content": "Discuss this."}])

    def test_provider_can_be_created_from_environment(self) -> None:
        with patch.dict(
            "os.environ",
            {"OPENAI_API_KEY": "test-key", "ASSISTANT_MODEL": "test-model"},
            clear=True,
        ):
            provider = OpenAIResponsesProvider.from_environment()

        self.assertIsNotNone(provider)
        self.assertEqual(provider.api_key, "test-key")
        self.assertEqual(provider.model, "test-model")

    def test_extract_response_text_prefers_output_text(self) -> None:
        self.assertEqual(
            extract_response_text({"output_text": "  Hello there.  "}),
            "Hello there.",
        )

    def test_extract_response_text_reads_nested_message_content(self) -> None:
        payload = {
            "output": [
                {
                    "content": [
                        {
                            "type": "output_text",
                            "text": "Nested hello.",
                        }
                    ]
                }
            ]
        }

        self.assertEqual(extract_response_text(payload), "Nested hello.")


if __name__ == "__main__":
    unittest.main()
