import unittest

from server.assistant_api.runtime import (
    AssistantRuntime,
    _is_codex_key_health_question,
)
from server.assistant_api.session import TerminalMessage
from server.connectors.services import (
    ServiceAction,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)
from server.reasoning.models import ReasoningResponse


class FixedReasoningProvider:
    name = "fixed"

    def __init__(self, response: ReasoningResponse) -> None:
        self.response = response
        self.last_request = None

    def generate(self, request):
        self.last_request = request
        return self.response


class FakeCodexHealthConnector:
    name = "codex_cloud"
    actions = (
        ServiceAction(name="check_key", description="Check the stored key."),
    )

    def __init__(self, result: ServiceResult) -> None:
        self.result = result
        self.last_request: ServiceRequest | None = None

    def run(self, request: ServiceRequest) -> ServiceResult:
        self.last_request = request
        return self.result


class CodexKeyHealthMatcherTests(unittest.TestCase):
    def test_health_phrases_match(self) -> None:
        for phrase in (
            "is my codex key live still?",
            "ping my codex api for me",
            "check my codex key",
            "test my openai token",
            "verify my chatgpt api key",
            "is my openai key still working",
            "is codex working?",
            "is codex still alive",
        ):
            with self.subTest(phrase=phrase):
                self.assertTrue(_is_codex_key_health_question(phrase.lower()))

    def test_non_health_phrases_do_not_match(self) -> None:
        for phrase in (
            "ask codex to check my api key handling code",
            "is codex working on the task",
            "what connectors do i have",
            "is github connected yet?",
            "fix this bug",
        ):
            with self.subTest(phrase=phrase):
                self.assertFalse(_is_codex_key_health_question(phrase.lower()))


class CodexKeyHealthRoutingTests(unittest.TestCase):
    def _runtime(self, result: ServiceResult | None = None, connected: bool = True):
        registry = ServiceRegistry()
        connector = FakeCodexHealthConnector(
            result
            or ServiceResult(
                summary="Codex key is live.",
                data={"ok": True, "status": 200, "models": 3},
            )
        )
        registry.register(connector)
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(
            service_registry=registry,
            connected_services={"codex_cloud"} if connected else set(),
            reasoning_provider=provider,
        )
        return runtime, connector, provider

    def test_unconnected_key_question_is_truthful_and_never_reaches_model(self) -> None:
        runtime, connector, provider = self._runtime(connected=False)

        response = runtime.respond(
            TerminalMessage(text="is my codex key live still?")
        )

        self.assertIsNone(provider.last_request)
        self.assertIsNone(connector.last_request)
        self.assertIn("not connected yet", response.speech)
        self.assertNotIn("codex_cloud", response.speech)
        self.assertEqual(response.needs_connect, "codex_cloud")

    def test_connected_key_question_runs_real_probe(self) -> None:
        runtime, connector, provider = self._runtime()

        response = runtime.respond(TerminalMessage(text="ping my codex api for me"))

        self.assertIsNone(provider.last_request)
        self.assertIsNotNone(connector.last_request)
        self.assertEqual(connector.last_request.action_name, "check_key")
        self.assertIn("live", response.speech)
        self.assertIn("Codex key is live.", response.content or "")

    def test_failed_probe_is_reported_truthfully(self) -> None:
        failed = ServiceResult(
            summary="Codex key check failed: HTTP 401. The stored key was rejected.",
            data={"ok": False, "status": 401},
        )
        runtime, connector, provider = self._runtime(result=failed)

        response = runtime.respond(TerminalMessage(text="check my codex key"))

        self.assertIsNone(provider.last_request)
        self.assertIn("did not pass", response.speech)
        self.assertIn("rejected", response.content or "")

    def test_chatgpt_wording_uses_chatgpt_display_name(self) -> None:
        runtime, _connector, _provider = self._runtime(connected=False)

        response = runtime.respond(TerminalMessage(text="is my chatgpt key ok"))

        self.assertIn("ChatGPT", response.speech)
        self.assertEqual(response.needs_connect, "codex_cloud")


class ConnectorSpeechLeakTests(unittest.TestCase):
    def test_slash_codex_unconnected_speaks_blob_voice(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="/codex say hello"))

        self.assertNotIn("codex_cloud", response.speech)
        self.assertNotIn("The user must click", response.speech)
        self.assertIn("Codex is not connected yet", response.speech)
        self.assertEqual(response.needs_connect, "codex_cloud")

    def test_slash_connector_codex_resolves_alias(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="MODEL SPOKE"))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="/connector codex"))

        self.assertNotIn("No connector component exists", response.speech)


if __name__ == "__main__":
    unittest.main()
