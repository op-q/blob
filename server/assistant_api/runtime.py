from __future__ import annotations

from dataclasses import dataclass, field

from server.reasoning.models import (
    ConversationMessage,
    MessageRole,
    OfflineReasoningProvider,
    ReasoningProvider,
    ReasoningRequest,
)
from server.connectors.builtin import default_connectors
from server.connectors.services import ServiceRegistry

from .components import (
    ComponentDefinition,
    ComponentKind,
    ComponentRegistry,
    build_component_registry,
)
from .intent import analyze_intent
from .personality import PERSONALITY_PROMPT
from .session import AssistantResponse, FaceState, TerminalMessage


@dataclass
class AssistantRuntime:
    reasoning_provider: ReasoningProvider = field(default_factory=OfflineReasoningProvider)
    service_registry: ServiceRegistry = field(default_factory=ServiceRegistry)
    component_registry: ComponentRegistry = field(init=False)
    history: list[ConversationMessage] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.service_registry.names():
            for connector in default_connectors():
                self.service_registry.register(connector)

        self.component_registry = build_component_registry(self.service_registry)

    def respond(self, message: TerminalMessage) -> AssistantResponse:
        text = message.text.strip()
        command = text.lower()

        component_response = self.respond_to_component_command(command)
        if component_response is not None:
            return component_response

        intent = analyze_intent(text, self.service_registry.names())
        self.history.append(ConversationMessage(role=MessageRole.USER, content=text))

        model_response = self.reasoning_provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(
                        role=MessageRole.SYSTEM,
                        content="\n\n".join(
                            [
                                PERSONALITY_PROMPT,
                                "Server intent analysis:",
                                *intent.context_lines(),
                                "The server owns connector execution and approval policy.",
                            ]
                        ),
                    ),
                    *self.history,
                ],
                available_services=self.service_registry.names(),
                likely_services=list(intent.likely_services),
                wants_personality_design=intent.wants_personality_design,
            )
        )

        self.history.append(
            ConversationMessage(
                role=MessageRole.ASSISTANT,
                content=model_response.speech,
            )
        )

        return AssistantResponse(
            face_state=coerce_face_state(model_response.suggested_face_state),
            caption=caption_for(model_response.suggested_face_state),
            speech=model_response.speech,
        )

    def respond_to_component_command(self, command: str) -> AssistantResponse | None:
        if command in {"components", "component list", "list components"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Components",
                speech=format_component_list(self.component_registry.list()),
            )

        if command in {"connectors", "connector list", "list connectors"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connectors",
                speech=format_component_list(
                    self.component_registry.list(ComponentKind.CONNECTOR)
                ),
            )

        connector_prefixes = ("connector ", "show connector ")
        for prefix in connector_prefixes:
            if command.startswith(prefix):
                connector_name = command.removeprefix(prefix).strip()
                return self.respond_with_connector(connector_name)

        return None

    def respond_with_connector(self, connector_name: str) -> AssistantResponse:
        component_id = f"connector.{connector_name}"
        component = self.component_registry.get(component_id)

        if component is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Connector not found",
                speech=f'No connector component exists for "{connector_name}".',
            )

        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption=component.title,
            speech="\n".join(component.detail_lines()),
        )


def coerce_face_state(face_state: FaceState) -> FaceState:
    allowed_model_states = {
        FaceState.LISTENING,
        FaceState.THINKING,
        FaceState.SPEAKING,
        FaceState.HAPPY,
        FaceState.CONFUSED,
        FaceState.CONCERNED,
        FaceState.FOCUSED,
        FaceState.WORKING,
        FaceState.ERROR,
        FaceState.DONE,
    }

    if face_state in allowed_model_states:
        return face_state

    return FaceState.SPEAKING


def caption_for(face_state: FaceState) -> str:
    return face_state.value.replace("_", " ").title()


def format_component_list(components: list[ComponentDefinition]) -> str:
    if not components:
        return "No components registered yet."

    return "\n".join(component.summary_line() for component in components)
