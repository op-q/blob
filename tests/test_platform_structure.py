import unittest

from server.assistant_api import AssistantRuntime, TerminalMessage
from server.assistant_api.app import ApiApplication, create_app
from server.assistant_api.live import LiveSessionManager
from server.connectors import ServiceRegistry, default_connectors
from server.reasoning import OfflineReasoningProvider, ReasoningRequest, ReasoningResponse


class PlatformStructureTests(unittest.TestCase):
    def test_api_composition_root_uses_assistant_runtime(self) -> None:
        app = create_app()

        self.assertIsInstance(app, ApiApplication)
        self.assertEqual(app.name, "assistant-api")
        self.assertIsInstance(app.runtime, AssistantRuntime)
        self.assertIsInstance(app.live_sessions, LiveSessionManager)

    def test_future_import_paths_expose_current_contracts(self) -> None:
        runtime = AssistantRuntime()
        response = runtime.respond(TerminalMessage(text="/connectors"))

        self.assertIn("connector.calendar", response.speech)

    def test_connector_and_reasoning_boundaries_are_importable(self) -> None:
        registry = ServiceRegistry()
        for connector in default_connectors():
            registry.register(connector)

        provider = OfflineReasoningProvider()
        model_response = provider.generate(ReasoningRequest(messages=[]))

        self.assertEqual(
            registry.names(),
            [
                "calendar",
                "codex_cloud",
                "elevenlabs",
                "files",
                "github",
                "local_tts",
                "notes",
                "rss",
                "weather",
                "web_search",
            ],
        )
        self.assertIsInstance(model_response, ReasoningResponse)


if __name__ == "__main__":
    unittest.main()
