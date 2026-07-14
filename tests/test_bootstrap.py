import unittest
from unittest.mock import patch

from server.assistant_api.bootstrap import build_runtime_from_environment


class BootstrapTests(unittest.TestCase):
    def test_runtime_prefers_ollama_when_both_model_sources_are_configured(self) -> None:
        with (
            patch.dict(
                "os.environ",
                {
                    "OLLAMA_MODEL": "llama3.2:3b",
                    "OPENAI_API_KEY": "test-key",
                    "ASSISTANT_MODEL": "hosted-model",
                },
                clear=True,
            ),
            patch(
                "server.assistant_api.bootstrap.build_local_repositories_from_environment",
                return_value=(
                    None, None, None, None, None, None,
                    None, None, None, None, None, None, None,
                ),
            ),
        ):
            runtime = build_runtime_from_environment()

        self.assertEqual(runtime.reasoning_provider.name, "ollama:llama3.2:3b")

    def test_runtime_uses_openai_only_when_ollama_is_not_configured(self) -> None:
        with (
            patch.dict(
                "os.environ",
                {"OPENAI_API_KEY": "test-key", "ASSISTANT_MODEL": "hosted-model"},
                clear=True,
            ),
            patch(
                "server.assistant_api.bootstrap.build_local_repositories_from_environment",
                return_value=(
                    None, None, None, None, None, None,
                    None, None, None, None, None, None, None,
                ),
            ),
        ):
            runtime = build_runtime_from_environment()

        self.assertEqual(runtime.reasoning_provider.name, "openai:hosted-model")

    def test_autopilot_reviewer_uses_the_selected_online_brain(self) -> None:
        with (
            patch.dict(
                "os.environ",
                {
                    "OLLAMA_MODEL": "llama3.2:3b",
                    "BLOB_AUTOPILOT_CODEX_CMD": "delegate",
                },
                clear=True,
            ),
            patch(
                "server.assistant_api.bootstrap.build_local_repositories_from_environment",
                return_value=(
                    None, None, None, None, None, None,
                    None, None, None, None, None, None, None,
                ),
            ),
        ):
            runtime = build_runtime_from_environment()

        self.assertIsNotNone(runtime.autopilot_executor)
        reviewer = runtime.autopilot_executor.reviewer
        self.assertIsNotNone(reviewer)
        self.assertIs(reviewer.provider, runtime.reasoning_provider)

    def test_offline_brain_does_not_count_as_an_autopilot_reviewer(self) -> None:
        with (
            patch.dict(
                "os.environ",
                {"BLOB_AUTOPILOT_CODEX_CMD": "delegate"},
                clear=True,
            ),
            patch(
                "server.assistant_api.bootstrap.build_local_repositories_from_environment",
                return_value=(
                    None, None, None, None, None, None,
                    None, None, None, None, None, None, None,
                ),
            ),
        ):
            runtime = build_runtime_from_environment()

        self.assertEqual(runtime.reasoning_provider.name, "offline")
        self.assertIsNotNone(runtime.autopilot_executor)
        self.assertIsNone(runtime.autopilot_executor.reviewer)


if __name__ == "__main__":
    unittest.main()
