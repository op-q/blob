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
from server.connectors.services import (
    ServiceAction,
    ServiceConnector,
    ServiceRegistry,
    ServiceRequest,
    ServiceResult,
)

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
from .reflexes import (
    ConversationDirective,
    ConversationReflexState,
    respond_to_conversation_reflex,
)
from .session import AssistantResponse, FaceState, TerminalMessage

MAX_REASONING_HISTORY_MESSAGES = 8


@dataclass
class AssistantRuntime:
    reasoning_provider: ReasoningProvider = field(default_factory=OfflineReasoningProvider)
    service_registry: ServiceRegistry = field(default_factory=ServiceRegistry)
    component_registry: ComponentRegistry = field(init=False)
    history: list[ConversationMessage] = field(default_factory=list)
    reflex_state: ConversationReflexState = field(default_factory=ConversationReflexState)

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
        reflex_response = respond_to_conversation_reflex(
            text=text,
            command=command,
            intent=intent,
            state=self.reflex_state,
        )
        if reflex_response is not None:
            if isinstance(reflex_response, AssistantResponse):
                self.remember_exchange(text, reflex_response.speech)
                return reflex_response

            directed_response = self.respond_to_directive(
                text=text,
                directive=reflex_response,
                intent_lines=intent.context_lines(),
            )
            self.remember_exchange(text, directed_response.speech)
            return directed_response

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
        speech = guard_product_boundary_speech(
            guard_unsupported_tool_claim(
                compact_conversation_speech(model_response.speech)
            ),
            user_text=text,
        )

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

    def respond_to_directive(
        self,
        text: str,
        directive: ConversationDirective,
        intent_lines: list[str],
    ) -> AssistantResponse:
        model_response = self.reasoning_provider.generate(
            ReasoningRequest(
                messages=[
                    ConversationMessage(
                        role=MessageRole.SYSTEM,
                        content=directed_conversation_prompt(directive, intent_lines),
                    ),
                    *self.history[-MAX_REASONING_HISTORY_MESSAGES:],
                    ConversationMessage(role=MessageRole.USER, content=text),
                ],
                available_services=self.service_registry.names(),
            )
        )
        speech = sanitize_directed_blob_speech(
            model_response.speech,
            fallback=directive.fallback_speech,
        )

        return AssistantResponse(
            face_state=directive.face_state,
            caption=directive.caption,
            speech=speech,
        )

    def remember_exchange(self, user_text: str, assistant_speech: str) -> None:
        self.history.append(ConversationMessage(role=MessageRole.USER, content=user_text))
        self.history.append(
            ConversationMessage(
                role=MessageRole.ASSISTANT,
                content=assistant_speech,
            )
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

        web_search_query = parse_web_search_command(text, command)
        if web_search_query is not None:
            return self.respond_with_web_search(web_search_query)

        connector_prefixes = ("connector ", "show connector ")
        for prefix in connector_prefixes:
            if command.startswith(prefix):
                connector_name = command.removeprefix(prefix).strip()
                return self.respond_with_connector(connector_name)

        return None

    def respond_with_web_search(self, query: str) -> AssistantResponse:
        if not query:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Search",
                speech="Search needs words.",
            )

        connector = self.service_registry.get("web_search")
        if connector is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Search missing",
                speech="web_search is not registered. No internet eyes yet.",
            )

        action = connector_action(connector, "search_pages")
        if action is None:
            return AssistantResponse(
                face_state=FaceState.ERROR,
                caption="Search missing",
                speech="web_search.search_pages is not registered.",
            )

        if action.requires_approval:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Approval needed",
                speech="web_search.search_pages needs approval before I can run it.",
            )

        try:
            result = connector.run(
                ServiceRequest(
                    service_name="web_search",
                    action_name="search_pages",
                    parameters={
                        "query": query,
                        "count": 3,
                    },
                )
            )
        except Exception as error:
            return AssistantResponse(
                face_state=FaceState.ERROR,
                caption="Search failed",
                speech=f"web_search failed before returning a result: {error}",
            )

        return AssistantResponse(
            face_state=face_state_for_service_result(result),
            caption="Search",
            speech=format_web_search_result(result),
        )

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


def directed_conversation_prompt(
    directive: ConversationDirective,
    intent_lines: list[str],
) -> str:
    return "\n\n".join(
        [
            PERSONALITY_PROMPT,
            RESPONSE_STYLE_PROMPT,
            "Directed Conversation Reflex:",
            f"Situation: {directive.situation}",
            f"Instruction: {directive.instruction}",
            "Server intent analysis:",
            *intent_lines,
            "Write one short Blob reply. Stay under 18 words. No lists. No generic closing question.",
        ]
    )


def parse_web_search_command(text: str, command: str) -> str | None:
    if command in {"search", "web search"}:
        return ""

    prefixes = ("web search ", "search ")
    for prefix in prefixes:
        if command.startswith(prefix):
            return text[len(prefix) :].strip()

    return None


def face_state_for_service_result(result: ServiceResult) -> FaceState:
    if result.data.get("configured") is False:
        return FaceState.CONFUSED
    if result.data.get("error"):
        return FaceState.ERROR
    return FaceState.FOCUSED


def connector_action(
    connector: ServiceConnector,
    action_name: str,
) -> ServiceAction | None:
    for action in connector.actions:
        if action.name == action_name:
            return action

    return None


def sanitize_directed_blob_speech(speech: str, fallback: str) -> str:
    cleaned = guard_unsupported_tool_claim(
        compact_conversation_speech(speech, max_sentences=2, max_chars=180)
    )
    if is_bad_directed_blob_speech(cleaned):
        return fallback

    return cleaned


def is_bad_directed_blob_speech(speech: str) -> bool:
    normalized = speech.lower().strip()
    if not normalized:
        return True

    if len(normalized.split()) > 24:
        return True

    if "?" in normalized:
        return True

    bad_phrases = (
        "as an ai",
        "as a language model",
        "what's on your mind",
        "whats on your mind",
        "what are we working on",
        "how can i help",
        "how can i be",
        "how can we",
        "can you tell me more",
        "want to talk about",
        "let's dive",
        "let us discuss",
        "let's think",
        "no need to apologize",
        "no judgments",
        "no judgement",
        "i'm here for you",
        "i am here for you",
        "that means a lot",
        "does that resonate",
        "great question",
        "i understand",
        "i guess",
        "i didn't quite",
        "i did not mean",
        "i am awkward",
        "i'm awkward",
        "kind of awkward",
        "quirky robot",
        "robot friend",
        "waiting for something to talk about",
        "something to talk about",
        "what brings you here",
        "would you like to start",
        "tell me what's been",
        "kind of work do you do",
        "for me, not you",
        "try a hobby",
        "got it!",
    )
    return any(phrase in normalized for phrase in bad_phrases)


def format_web_search_result(result: ServiceResult) -> str:
    if result.data.get("configured") is False or result.data.get("error"):
        return result.summary

    raw_results = result.data.get("results")
    if not isinstance(raw_results, list) or not raw_results:
        return result.summary

    lines = ["I searched. Top bits:"]
    for index, raw_result in enumerate(raw_results, start=1):
        if not isinstance(raw_result, dict):
            continue

        title = str(raw_result.get("title") or "").strip()
        url = str(raw_result.get("url") or "").strip()
        snippet = str(raw_result.get("snippet") or "").strip()
        source = str(raw_result.get("source") or "").strip()

        label = title
        if source:
            label = f"{label} ({source})"

        lines.append(f"{index}. {label}")
        if url:
            lines.append(f"   {url}")
        if snippet:
            lines.append(f"   {snippet}")

    return "\n".join(lines)


def guard_unsupported_tool_claim(speech: str) -> str:
    normalized = speech.lower()
    claim_markers = (
        "i found",
        "i've found",
        "i searched",
        "i'm searching",
        "i am searching",
        "i created",
        "i've created",
        "i set up",
        "i've set up",
        "will trigger",
        "according to my current info",
        "here's your daily forecast",
        "here is your daily forecast",
    )
    unsupported_domains = (
        "pinterest",
        "pin",
        "pins",
        "boards",
        "images",
        "pictures",
        "weather",
        "forecast",
        "routine",
        "scheduled job",
        "daily brief",
        "every morning",
    )

    if any(marker in normalized for marker in claim_markers) and any(
        domain in normalized for domain in unsupported_domains
    ):
        if any(
            domain in normalized
            for domain in ("routine", "scheduled job", "daily brief", "every morning")
        ):
            return (
                "Correction. I did not create a routine or scheduled job. "
                "No scheduler result yet."
            )

        return "Correction. I do not have a tool result for that yet. No fake searching."

    return speech


def guard_product_boundary_speech(speech: str, user_text: str) -> str:
    normalized_speech = speech.lower()
    normalized_text = user_text.lower()

    if not mentions_connector_or_work_tool(normalized_text):
        return speech

    denial_markers = (
        "don't have direct access",
        "do not have direct access",
        "can't directly access",
        "cannot directly access",
        "can't interact with external tools",
        "cannot interact with external tools",
        "physically interact with external tools",
        "not directly interacting with external tools",
        "i don't have the ability",
        "i do not have the ability",
        "my primary role is to assist",
    )
    if not any(marker in normalized_speech for marker in denial_markers):
        return speech

    return (
        "Blob can connect tools through server connectors. This one is not set "
        "up yet. First we need docs, scopes, and approval rules."
    )


def mentions_connector_or_work_tool(normalized_text: str) -> bool:
    markers = (
        "connect",
        "connector",
        "external tool",
        "external tools",
        "outlook",
        "excel",
        "spreadsheet",
        "sheet",
        "email",
        "calendar",
        "github",
        "file",
        "files",
        "read it",
        "send",
    )
    return any(marker in normalized_text for marker in markers)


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
