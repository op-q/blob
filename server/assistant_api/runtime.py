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
from server.connectors.policy import (
    ConnectorAdmissionDecision,
    ConnectorAdmissionStatus,
    evaluate_connector_candidate,
    parse_connector_candidate,
)
from server.connectors.services import ServiceRegistry

from .components import (
    ComponentDefinition,
    ComponentKind,
    ComponentRegistry,
    build_component_registry,
)
from .intent import analyze_intent
from .personality import (
    PERSONALITY_PROMPT,
    RESPONSE_STYLE_PROMPT,
    WORK_MODEL_PROMPT,
    compact_conversation_speech,
)
from .session import AssistantResponse, FaceState, TerminalMessage

MAX_REASONING_HISTORY_MESSAGES = 8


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

        component_response = self.respond_to_component_command(text, command)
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
                                RESPONSE_STYLE_PROMPT,
                                WORK_MODEL_PROMPT,
                            ]
                        ),
                    ),
                    *self.history[-MAX_REASONING_HISTORY_MESSAGES:],
                ],
                available_services=self.service_registry.names(),
                likely_services=list(intent.likely_services),
                wants_personality_design=intent.wants_personality_design,
                work_scope=intent.work_scope.value,
                explicit_work_capture=intent.explicit_work_capture,
            )
        )
        speech = compact_conversation_speech(model_response.speech)

        self.history.append(
            ConversationMessage(
                role=MessageRole.ASSISTANT,
                content=speech,
            )
        )

        return AssistantResponse(
            face_state=coerce_face_state(model_response.suggested_face_state),
            caption=caption_for(model_response.suggested_face_state),
            speech=speech,
        )

    def respond_to_component_command(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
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

        admission_prefixes = (
            "connect app ",
            "check app ",
            "greenlight app ",
            "evaluate app ",
        )
        for prefix in admission_prefixes:
            if command.startswith(prefix):
                raw_candidate = text[len(prefix) :].strip()
                decision = evaluate_connector_candidate(
                    parse_connector_candidate(raw_candidate)
                )
                return AssistantResponse(
                    face_state=face_state_for_admission(decision),
                    caption=caption_for_admission(decision),
                    speech=format_connector_admission(decision),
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


def face_state_for_admission(decision: ConnectorAdmissionDecision) -> FaceState:
    if decision.status == ConnectorAdmissionStatus.GREENLIT:
        return FaceState.DONE
    if decision.status == ConnectorAdmissionStatus.BLOCKED:
        return FaceState.CONCERNED
    return FaceState.FOCUSED


def caption_for_admission(decision: ConnectorAdmissionDecision) -> str:
    return decision.status.value.replace("_", " ").title()


def format_connector_admission(decision: ConnectorAdmissionDecision) -> str:
    lines = [
        decision.title,
        f"Status: {decision.status.value}",
        f"Allowed autonomy: {decision.allowed_autonomy}",
    ]

    if decision.reasons:
        lines.append("Reasons:")
        lines.extend(f"- {reason}" for reason in decision.reasons)

    if decision.requirements:
        lines.append("Requirements:")
        lines.extend(f"- {requirement}" for requirement in decision.requirements)

    if decision.action_notes:
        lines.append("Action notes:")
        lines.extend(f"- {note}" for note in decision.action_notes)

    return "\n".join(lines)
