import unittest

from server.assistant_api.brain_commands import respond_to_brain_command
from server.reasoning.models import OfflineReasoningProvider


class BrainCommandTests(unittest.TestCase):
    def test_status_reports_active_and_configured_provider_truthfully(self) -> None:
        response = respond_to_brain_command(
            "/brain status",
            reasoning_provider=OfflineReasoningProvider(),
            configured_selection="offline",
        )
        self.assertIn("Active provider: offline", response.content)
        self.assertIn("Configured selection: offline", response.content)

    def test_switch_command_requires_restart_and_does_not_fake_success(self) -> None:
        response = respond_to_brain_command(
            "/brain anthropic",
            reasoning_provider=OfflineReasoningProvider(),
            configured_selection="offline",
        )
        self.assertIn("I have not switched", response.speech)
        self.assertIn("BLOB_BRAIN_PROVIDER=anthropic", response.speech)
        self.assertIn("restart", response.speech.lower())

    def test_unknown_provider_is_rejected(self) -> None:
        response = respond_to_brain_command(
            "/brain mystery",
            reasoning_provider=OfflineReasoningProvider(),
            configured_selection="",
        )
        self.assertIn("Unknown", response.speech)


if __name__ == "__main__":
    unittest.main()
