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


if __name__ == "__main__":
    unittest.main()
