from __future__ import annotations

from dataclasses import dataclass, field

from .assistant import AssistantResponse, FaceState, TerminalMessage
from .builtin_connectors import default_connectors
from .components import (
    ComponentDefinition,
    ComponentKind,
    ComponentRegistry,
    build_component_registry,
)
from .models import (
    ConversationMessage,
    LanguageModelProvider,
    MessageRole,
    ModelRequest,
    OfflineModelProvider,
)
from .personality import PERSONALITY_PROMPT
from .services import ServiceRegistry


@dataclass
class AssistantRuntime:
    model_provider: LanguageModelProvider = field(default_factory=OfflineModelProvider)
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

        self.history.append(ConversationMessage(role=MessageRole.USER, content=text))

        model_response = self.model_provider.generate(
            ModelRequest(
                messages=[
                    ConversationMessage(
                        role=MessageRole.SYSTEM,
                        content=PERSONALITY_PROMPT,
                    ),
                    *self.history,
                ],
                available_services=self.service_registry.names(),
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
