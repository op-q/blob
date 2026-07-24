import unittest
from unittest.mock import patch

from server.assistant_api.bootstrap import (
    BrainConfigurationError,
    build_auth_service_from_environment,
    build_reasoning_provider_from_environment,
    build_runtime_from_environment,
)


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

    def test_explicit_brain_selection_wins_over_environment_priority(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "BLOB_BRAIN_PROVIDER": "anthropic",
                "OLLAMA_MODEL": "local-model",
                "OPENAI_API_KEY": "openai-key",
                "ANTHROPIC_API_KEY": "anthropic-key",
                "ANTHROPIC_MODEL": "claude-test",
            },
            clear=True,
        ):
            provider = build_reasoning_provider_from_environment()
        self.assertEqual(provider.name, "anthropic:claude-test")

    def test_explicit_provider_misconfiguration_never_falls_through(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "BLOB_BRAIN_PROVIDER": "anthropic",
                "OPENAI_API_KEY": "would-otherwise-work",
            },
            clear=True,
        ):
            with self.assertRaises(BrainConfigurationError) as raised:
                build_reasoning_provider_from_environment()
        self.assertIn("ANTHROPIC_API_KEY", str(raised.exception))
        self.assertIn("will not fall through", str(raised.exception))

    def test_unset_selector_preserves_priority_and_adds_anthropic_fallback(self) -> None:
        with patch.dict(
            "os.environ",
            {"ANTHROPIC_API_KEY": "key", "ANTHROPIC_MODEL": "claude-test"},
            clear=True,
        ):
            provider = build_reasoning_provider_from_environment()
        self.assertEqual(provider.name, "anthropic:claude-test")

    def test_explicit_offline_ignores_paid_provider_keys(self) -> None:
        with patch.dict(
            "os.environ",
            {"BLOB_BRAIN_PROVIDER": "offline", "OPENAI_API_KEY": "key"},
            clear=True,
        ):
            provider = build_reasoning_provider_from_environment()
        self.assertEqual(provider.name, "offline")

    def test_local_mode_never_requires_or_attaches_hosted_auth(self) -> None:
        with (
            patch.dict(
                "os.environ",
                {
                    "BLOB_MODE": "local",
                    "SUPABASE_URL": "https://example.supabase.co",
                    "SUPABASE_PUBLISHABLE_KEY": "key",
                    "DATABASE_URL": "postgres://example",
                },
                clear=True,
            ),
            patch("server.assistant_api.bootstrap.connect_postgres") as connect_postgres,
        ):
            service = build_auth_service_from_environment()
        self.assertIsNone(service)
        connect_postgres.assert_not_called()

    def test_self_hosted_mode_never_attaches_supabase_auth(self) -> None:
        with (
            patch.dict(
                "os.environ",
                {
                    "BLOB_MODE": "self_hosted",
                    "BLOB_SELF_HOSTED_TOKEN": "x" * 32,
                    "SUPABASE_URL": "https://example.supabase.co",
                    "SUPABASE_PUBLISHABLE_KEY": "key",
                    "DATABASE_URL": "postgres://example",
                },
                clear=True,
            ),
            patch("server.assistant_api.bootstrap.connect_postgres") as connect_postgres,
        ):
            service = build_auth_service_from_environment()
        self.assertIsNone(service)
        connect_postgres.assert_not_called()

    def test_hosted_mode_preserves_supabase_auth_path(self) -> None:
        with (
            patch.dict(
                "os.environ",
                {
                    "BLOB_MODE": "hosted",
                    "SUPABASE_URL": "https://example.supabase.co",
                    "SUPABASE_PUBLISHABLE_KEY": "key",
                    "DATABASE_URL": "postgres://example",
                },
                clear=True,
            ),
            patch(
                "server.assistant_api.bootstrap.connect_postgres",
                return_value=object(),
            ) as connect_postgres,
            patch(
                "server.assistant_api.bootstrap.PostgresAssistantRepository",
                return_value=object(),
            ),
        ):
            service = build_auth_service_from_environment()
        self.assertIsNotNone(service)
        connect_postgres.assert_called_once_with("postgres://example")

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
