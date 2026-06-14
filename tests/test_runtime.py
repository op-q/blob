import unittest

from server.reasoning.models import (
    ConversationMessage,
    MessageRole,
    OfflineReasoningProvider,
    ReasoningRequest,
    ReasoningResponse,
)
from server.assistant_api.runtime import AssistantRuntime
from server.assistant_api.session import FaceState, TerminalMessage
from server.connectors.services import ServiceAction, ServiceRegistry


class FixedReasoningProvider:
    name = "fixed"

    def __init__(self, response: ReasoningResponse) -> None:
        self.response = response
        self.last_request: ReasoningRequest | None = None

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        self.last_request = request
        return self.response


class RuntimeTests(unittest.TestCase):
    def test_runtime_uses_reasoning_provider_without_exposing_application_control(self) -> None:
        provider = FixedReasoningProvider(
            ReasoningResponse(
                speech="I can help with that.",
                suggested_face_state=FaceState.WAKING,
            )
        )
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="help me plan"))

        self.assertEqual(response.speech, "I can help with that.")
        self.assertEqual(response.face_state, FaceState.SPEAKING)

    def test_runtime_can_handle_open_ended_discussion(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Let us discuss it."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        response = runtime.respond(TerminalMessage(text="why is personality hard?"))

        self.assertEqual(response.speech, "Let us discuss it.")

    def test_runtime_passes_available_service_names_to_reasoning_provider(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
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
        runtime = AssistantRuntime(reasoning_provider=provider, service_registry=registry)

        runtime.respond(TerminalMessage(text="what is on my calendar?"))

        self.assertIsNotNone(provider.last_request)
        self.assertEqual(provider.last_request.available_services, ["calendar"])

    def test_runtime_passes_likely_connector_need_to_reasoning_provider(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="create a github issue for this"))

        self.assertIsNotNone(provider.last_request)
        self.assertEqual(provider.last_request.likely_services, ["github"])

    def test_runtime_passes_work_scope_to_reasoning_provider(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="give me the weather every morning"))

        self.assertIsNotNone(provider.last_request)
        self.assertEqual(provider.last_request.work_scope, "global_routine")
        self.assertFalse(provider.last_request.explicit_work_capture)

    def test_runtime_includes_work_model_rules_in_system_prompt(self) -> None:
        provider = FixedReasoningProvider(ReasoningResponse(speech="Ready."))
        runtime = AssistantRuntime(reasoning_provider=provider)

        runtime.respond(TerminalMessage(text="build the Blob app"))

        self.assertIsNotNone(provider.last_request)
        system_message = provider.last_request.messages[0].content
        self.assertIn("Do not suggest tasks unless the user asks", system_message)
        self.assertIn("Do not recommend a project every time", system_message)

    def test_offline_reasoning_always_answers_instead_of_echoing(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.USER, content="make this better"),
                ]
            )
        )

        self.assertIn("I am not sure yet", response.speech)
        self.assertNotEqual(response.speech, "make this better")

    def test_offline_reasoning_handles_greetings_naturally(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.USER, content="yo"),
                ]
            )
        )

        self.assertEqual(response.speech, "Hey. I am here. What are we working on?")

    def test_offline_reasoning_can_be_taught_word_meanings(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.USER, content="yo means hello"),
                ]
            )
        )

        self.assertEqual(response.speech, 'Got it. I will treat "yo" as meaning hello.')

    def test_offline_reasoning_uses_taught_word_meanings_from_history(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(role=MessageRole.USER, content="yo means hello"),
                    ConversationMessage(
                        role=MessageRole.ASSISTANT,
                        content='Got it. I will treat "yo" as meaning hello.',
                    ),
                    ConversationMessage(role=MessageRole.USER, content="do you know yo"),
                ]
            )
        )

        self.assertEqual(response.speech, 'Yes. In this conversation, "yo" means hello.')

    def test_offline_reasoning_explains_connector_need(self) -> None:
        provider = OfflineReasoningProvider()

        response = provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(
                        role=MessageRole.USER,
                        content="what is on my calendar?",
                    ),
                ],
                likely_services=["calendar"],
            )
        )

        self.assertIn("connector.calendar", response.speech)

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

    def test_runtime_greenlights_connector_candidate(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "connect app github docs=https://docs.github.com "
                    "category=code auth=oauth actions=list_issues,create_issue"
                )
            )
        )

        self.assertEqual(response.face_state, FaceState.DONE)
        self.assertIn("greenlit", response.speech)
        self.assertIn("approval required", response.speech)

    def test_runtime_blocks_money_connector_candidate(self) -> None:
        runtime = AssistantRuntime()

        response = runtime.respond(
            TerminalMessage(
                text=(
                    "connect app stripe docs=https://docs.stripe.com "
                    "category=billing auth=oauth actions=create_refund"
                )
            )
        )

        self.assertEqual(response.face_state, FaceState.CONCERNED)
        self.assertIn("blocked", response.speech)
        self.assertIn("Level 5", response.speech)


class FakeConnector:
    def __init__(self, name: str, actions: tuple[ServiceAction, ...]) -> None:
        self.name = name
        self.actions = actions

    def run(self, request):  # type: ignore[no-untyped-def]
        raise NotImplementedError


if __name__ == "__main__":
    unittest.main()
