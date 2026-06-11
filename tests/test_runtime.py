import unittest

from assistant_backend.assistant import FaceState, TerminalMessage
from assistant_backend.models import ModelRequest, ModelResponse
from assistant_backend.runtime import AssistantRuntime
from assistant_backend.services import ServiceAction, ServiceRegistry


class FixedModelProvider:
    name = "fixed"

    def __init__(self, response: ModelResponse) -> None:
        self.response = response
        self.last_request: ModelRequest | None = None

    def generate(self, request: ModelRequest) -> ModelResponse:
        self.last_request = request
        return self.response


class RuntimeTests(unittest.TestCase):
    def test_runtime_uses_model_provider_without_exposing_application_control(self) -> None:
        provider = FixedModelProvider(
            ModelResponse(
                speech="I can help with that.",
                suggested_face_state=FaceState.WAKING,
            )
        )
        runtime = AssistantRuntime(model_provider=provider)

        response = runtime.respond(TerminalMessage(text="help me plan"))

        self.assertEqual(response.speech, "I can help with that.")
        self.assertEqual(response.face_state, FaceState.SPEAKING)

    def test_runtime_passes_available_service_names_to_model(self) -> None:
        provider = FixedModelProvider(ModelResponse(speech="Ready."))
        registry = ServiceRegistry()
        registry.register(
            FakeConnector(
                name="calendar",
                actions=(
                    ServiceAction(
                        name="list_events",
                        description="List upcoming calendar events.",
                    ),
                ),
            )
        )
        runtime = AssistantRuntime(model_provider=provider, service_registry=registry)

        runtime.respond(TerminalMessage(text="what is on my calendar?"))

        self.assertIsNotNone(provider.last_request)
        self.assertEqual(provider.last_request.available_services, ["calendar"])

    def test_runtime_lists_connector_components(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="connectors"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("connector.calendar", response.speech)
        self.assertIn("connector.files", response.speech)
        self.assertIn("connector.github", response.speech)

    def test_runtime_shows_connector_component_detail(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="connector github"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("Github Connector", response.speech)
        self.assertIn("list_issues", response.speech)
        self.assertIn("create_issue", response.speech)
        self.assertIn("approval required", response.speech)

    def test_unknown_connector_component_returns_confused_state(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(TerminalMessage(text="connector slack"))

        self.assertEqual(response.face_state, FaceState.CONFUSED)
        self.assertIn("slack", response.speech)


class FakeConnector:
    def __init__(self, name: str, actions: tuple[ServiceAction, ...]) -> None:
        self.name = name
        self.actions = actions

    def run(self, request):  # type: ignore[no-untyped-def]
        raise NotImplementedError


if __name__ == "__main__":
    unittest.main()
