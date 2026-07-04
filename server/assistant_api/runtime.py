from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
import os
import re
import sys

from server.autopilot import (
    AutopilotLoopState,
    DEFAULT_LOOP_NEXT_ACTION,
    DEFAULT_LOOP_SCOPE,
    is_autopilot_start_phrase,
    is_autopilot_stop_phrase,
    is_autopilot_summary_phrase,
    read_repo_backlog,
    requested_permission_for_autopilot,
    select_autopilot_candidate,
)
from server.storage.repositories import (
    AutopilotActivityRecord,
    AutopilotActivityRepository,
    AutopilotPermissionRepository,
    ConnectorDefinitionRecord,
    ConnectorRepository,
    MemoryRepository,
    ProjectNoteRecord,
    ProjectNoteRepository,
    ProjectRecord,
    ProjectRepository,
    TaskCapsuleRecord,
    TaskRepository,
    TaskRunEntryRecord,
    UserRepository,
)
from server.reasoning.models import (
    ConversationMessage,
    MessageRole,
    OfflineReasoningProvider,
    ReasoningProvider,
    ReasoningRequest,
    ReasoningResponse,
    best_effort_response,
)
from server.connectors.builtin import default_connectors
from server.connectors.execution import (
    ApprovalRequest,
    ConnectorExecution,
    ConnectorExecutionStatus,
    ConnectorExecutor,
    ConnectorPolicyGate,
)
from server.connectors.mcp import (
    McpConnector,
    McpDiscoveryError,
    McpDiscoveryResult,
    discover_mcp_stdio,
    service_actions_from_mcp_tools,
)
from server.connectors.policy import (
    ConnectorAdmissionDecision,
    ConnectorAdmissionRequest,
    ConnectorAdmissionStatus,
    evaluate_connector_candidate,
    parse_connector_candidate,
    parse_mcp_candidate,
    validate_docs_url,
)
from server.connectors.services import (
    ServiceAction,
    ServiceActivityEvent,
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
from .memory import MemoryBook, MemoryNotesStore, parse_manual_memory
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
EMPTY_REASONING_MARKERS = (
    "returned an empty response",
    "ollama returned an empty response",
    "model returned an empty response",
)
MAX_CACHED_REPLIES_PER_PROMPT = 4


@dataclass(frozen=True)
class CachedReply:
    face_state: FaceState
    caption: str
    speech: str


@dataclass
class AssistantRuntime:
    reasoning_provider: ReasoningProvider = field(default_factory=OfflineReasoningProvider)
    service_registry: ServiceRegistry = field(default_factory=ServiceRegistry)
    memory_repository: MemoryRepository | None = None
    memory_user_id: str | None = None
    connector_repository: ConnectorRepository | None = None
    connector_user_id: str | None = None
    task_repository: TaskRepository | None = None
    task_user_id: str | None = None
    user_repository: UserRepository | None = None
    project_repository: ProjectRepository | None = None
    project_note_repository: ProjectNoteRepository | None = None
    project_user_id: str | None = None
    autopilot_activity_repository: AutopilotActivityRepository | None = None
    autopilot_activity_user_id: str | None = None
    autopilot_permission_repository: AutopilotPermissionRepository | None = None
    autopilot_permission_user_id: str | None = None
    autopilot_repo_root: str = "."
    connected_services: set[str] = field(default_factory=set)
    component_registry: ComponentRegistry = field(init=False)
    history: list[ConversationMessage] = field(default_factory=list)
    reflex_state: ConversationReflexState = field(default_factory=ConversationReflexState)
    memory_book: MemoryBook = field(default_factory=MemoryBook)
    reply_cache: dict[str, list[CachedReply]] = field(default_factory=dict)
    seen_speech_counts: dict[str, int] = field(default_factory=dict)
    pending_approvals: dict[str, ServiceRequest] = field(default_factory=dict)
    activity_events: list[ServiceActivityEvent] = field(default_factory=list)
    current_project_id: str | None = None
    idle_nudge_count: int = 0
    pending_mcp_server_names: dict[str, str] = field(default_factory=dict)
    autopilot_loop: AutopilotLoopState = field(default_factory=AutopilotLoopState)
    # The latest successful Codex answer, kept so "open a PR" can turn the
    # proposed change into a GitHub branch + pull request without re-asking.
    last_codex_answer: str = ""

    def __post_init__(self) -> None:
        if self.memory_repository is not None and self.memory_user_id is not None:
            self.memory_book.bind(self.memory_repository, self.memory_user_id)

        if not self.service_registry.names():
            for connector in default_connectors(
                notes_store=MemoryNotesStore(self.memory_book)
            ):
                self.service_registry.register(connector)

        self.hydrate_mcp_connectors()

        self.component_registry = build_component_registry(self.service_registry)

    def hydrate_mcp_connectors(self) -> None:
        if self.connector_repository is None:
            return

        for definition in self.connector_repository.list_definitions():
            if (
                definition.source_type != "mcp"
                or definition.status != "accepted"
                or not definition.source_locator.strip()
            ):
                continue

            self.service_registry.register(
                McpConnector(
                    name=definition.name,
                    command_line=definition.source_locator,
                    actions=tuple(
                        self.connector_repository.actions_for(definition.name)
                    ),
                    server_name=self.pending_mcp_server_names.get(definition.name, ""),
                )
            )

    def respond(self, message: TerminalMessage) -> AssistantResponse:
        text = message.text.strip()
        command = text.lower()

        component_response = self.respond_to_component_command(text, command)
        if component_response is not None:
            return component_response

        # Meet-and-remember runs before other reflexes: capturing the name beats
        # the connect/codex captures, and asking on a first greeting beats the
        # plain greeting ladder.
        name_response = self.respond_to_name_flow(text, command)
        if name_response is not None:
            return self.finalize_response(text, command, name_response)

        # Weather is a real global connector, so route weather requests straight
        # to it (and capture a follow-up location) before the old "routine draft"
        # reflex can intercept them with a canned over-explanation.
        weather_response = self.respond_to_weather_intent(text, command)
        if weather_response is not None:
            return self.finalize_response(text, command, weather_response)

        autopilot_response = self.respond_to_autopilot_conversation(text, command)
        if autopilot_response is not None:
            return self.finalize_response(
                text,
                command,
                autopilot_response,
                source="server-reflex",
            )

        intent = analyze_intent(text, self.service_registry.names())
        memory_lines = self.memory_book.brief_for(text)
        reflex_response = respond_to_conversation_reflex(
            text=text,
            command=command,
            intent=intent,
            state=self.reflex_state,
        )
        if reflex_response is not None:
            if isinstance(reflex_response, AssistantResponse):
                return self.finalize_response(
                    text,
                    command,
                    reflex_response,
                    source="server-reflex",
                )

            directed_response = self.respond_to_directive(
                text=text,
                directive=reflex_response,
                intent_lines=[
                    *intent.context_lines(),
                    *memory_context_lines(memory_lines),
                    *time_context_lines(),
                    *task_context_lines(self.current_task()),
                    *project_context_lines(self.current_project()),
                ],
            )
            return self.finalize_response(
                text,
                command,
                directed_response,
                source=f"directed-model:{self.reasoning_provider.name}",
            )

        # If we asked the user for a Codex task last turn, capture this message as
        # that task before anything else can claim it (coding tasks often contain
        # words like "connect", which would otherwise be read as a connect request).
        codex_capture = self.capture_codex_prompt(text, command)
        if codex_capture is not None:
            return self.finalize_response(text, command, codex_capture)

        github_repo_capture = self.capture_github_pr_repo(text, command)
        if github_repo_capture is not None:
            return self.finalize_response(text, command, github_repo_capture)

        connector_status_response = self.respond_to_connector_status_question(
            text,
            command,
        )
        if connector_status_response is not None:
            return self.finalize_response(text, command, connector_status_response)

        connect_response = self.respond_to_connect_intent(text, command)
        if connect_response is not None:
            return self.finalize_response(text, command, connect_response)

        codex_response = self.respond_to_codex_intent(text, command)
        if codex_response is not None:
            return self.finalize_response(text, command, codex_response)

        github_pr_response = self.respond_to_github_pr_intent(text, command)
        if github_pr_response is not None:
            return self.finalize_response(text, command, github_pr_response)

        request = ReasoningRequest(
            messages=[
                ConversationMessage(
                    role=MessageRole.SYSTEM,
                    content="\n\n".join(
                            [
                                PERSONALITY_PROMPT,
                                "Server intent analysis:",
                                *intent.context_lines(),
                                *memory_context_lines(memory_lines),
                                *self.identity_context_lines(),
                                *time_context_lines(),
                                *task_context_lines(self.current_task()),
                                *project_context_lines(self.current_project()),
                                "The server owns connector execution and approval policy.",
                                *self.connector_grounding_lines(),
                            RESPONSE_STYLE_PROMPT,
                            WORK_MODEL_PROMPT,
                        ]
                    ),
                ),
                *self.history[-MAX_REASONING_HISTORY_MESSAGES:],
                ConversationMessage(role=MessageRole.USER, content=text),
            ],
            available_services=self.service_registry.names(),
            likely_services=list(intent.likely_services),
            wants_personality_design=intent.wants_personality_design,
            work_scope=intent.work_scope.value,
            explicit_work_capture=intent.explicit_work_capture,
        )
        model_response = self.generate_with_offline_fallback(request)
        speech = guard_product_boundary_speech(
            guard_generic_dead_end_speech(
                guard_unsupported_tool_claim(
                    compact_conversation_speech(model_response.speech)
                ),
                user_text=text,
                history=self.history,
            ),
            user_text=text,
        )

        return self.finalize_response(
            text,
            command,
            AssistantResponse(
                face_state=coerce_face_state(model_response.suggested_face_state),
                caption=caption_for(model_response.suggested_face_state),
                speech=speech,
            ),
            source=f"model:{self.reasoning_provider.name}",
        )

    def respond_to_idle_nudge(self) -> AssistantResponse:
        self.idle_nudge_count += 1
        intent_lines = [
            *self.identity_context_lines(),
            *time_context_lines(),
            *task_context_lines(self.current_task()),
            *project_context_lines(self.current_project()),
        ]
        request = ReasoningRequest(
            messages=[
                ConversationMessage(
                    role=MessageRole.SYSTEM,
                    content=idle_nudge_prompt(intent_lines, self.idle_nudge_count),
                ),
                *self.history[-MAX_REASONING_HISTORY_MESSAGES:],
                ConversationMessage(
                    role=MessageRole.USER,
                    content=(
                        "The user has gone quiet. Speak first with a brief, useful "
                        "check-in based on the current context."
                    ),
                ),
            ],
            available_services=self.service_registry.names(),
        )
        model_response = self.generate_directive_response(
            request,
            ConversationDirective(
                face_state=FaceState.LISTENING,
                caption="Checking in",
                situation="idle proactive nudge",
                instruction="",
                fallback_speech=idle_nudge_fallback(
                    self.idle_nudge_count,
                    self.current_project(),
                ),
            ),
        )
        speech = sanitize_directed_blob_speech(
            model_response.speech,
            fallback=idle_nudge_fallback(self.idle_nudge_count, self.current_project()),
        )
        response = AssistantResponse(
            face_state=FaceState.LISTENING,
            caption="Checking in",
            speech=speech,
        )
        return self.finalize_proactive_response(
            response,
            source=f"proactive-model:{self.reasoning_provider.name}",
        )

    def identity_context_lines(self) -> list[str]:
        name = self.memory_book.recall_name()
        if not name:
            return []
        return [
            f"The user's name is {name}. Use it naturally when it fits, not every line."
        ]

    def respond_to_name_flow(self, text: str, command: str) -> AssistantResponse | None:
        """Ask for the user's name on first meeting, then remember it.

        Capture (`awaiting_name`) runs before other reflexes so a one-word name
        like "yes" or "connect" is not misread as an action.
        """
        state = self.reflex_state

        if state.awaiting_name:
            state.awaiting_name = False
            name = extract_user_name(text)
            if name is None:
                return AssistantResponse(
                    face_state=FaceState.IDLE,
                    caption="Hello",
                    speech="No name then. That's fine. I'll keep a slot open.",
                )
            self.memory_book.remember_name(name)
            return AssistantResponse(
                face_state=FaceState.HAPPY,
                caption="Hello",
                speech=f"{name}. Filed under people I know. Hi.",
            )

        if (
            is_greeting(command)
            and not state.asked_name
            and self.memory_repository is not None
            and self.memory_user_id is not None
            and self.memory_book.recall_name() is None
        ):
            state.asked_name = True
            state.awaiting_name = True
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Hello",
                speech="Mn. Hi. Don't think we've met yet — what should I call you?",
            )

        return None

    def respond_to_directive(
        self,
        text: str,
        directive: ConversationDirective,
        intent_lines: list[str],
    ) -> AssistantResponse:
        request = ReasoningRequest(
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
        model_response = self.generate_directive_response(request, directive)
        speech = sanitize_directed_blob_speech(
            model_response.speech,
            fallback=directive.fallback_speech,
        )

        return AssistantResponse(
            face_state=directive.face_state,
            caption=directive.caption,
            speech=speech,
        )

    def generate_with_offline_fallback(
        self,
        request: ReasoningRequest,
    ) -> ReasoningResponse:
        if isinstance(self.reasoning_provider, OfflineReasoningProvider):
            return self.reasoning_provider.generate(request)

        try:
            response = self.reasoning_provider.generate(request)
        except Exception as exc:
            return self._on_model_failure(
                repr(exc), OfflineReasoningProvider().generate(request)
            )

        if is_unusable_reasoning_speech(response.speech):
            return self._on_model_failure(
                f"unusable output {response.speech[:80]!r}",
                OfflineReasoningProvider().generate(request),
            )

        return response

    def _on_model_failure(
        self,
        reason: str,
        offline_response: ReasoningResponse,
    ) -> ReasoningResponse:
        """Surface model failures instead of silently hiding them behind canned speech.

        Always logs to stderr so whoever runs the server sees the real cause. When
        BLOB_DEV is set, the failure is also shown in Blob's reply so a dead brain
        can never masquerade as a polished answer during development.
        """
        print(f"[blob] reasoning provider failed: {reason}", file=sys.stderr, flush=True)
        if _dev_loud_errors():
            return ReasoningResponse(speech=f"[brain unavailable — {reason}]")
        return offline_response

    def generate_directive_response(
        self,
        request: ReasoningRequest,
        directive: ConversationDirective,
    ) -> ReasoningResponse:
        if isinstance(self.reasoning_provider, OfflineReasoningProvider):
            return ReasoningResponse(
                speech=directive.fallback_speech,
                suggested_face_state=directive.face_state,
            )

        directive_fallback = ReasoningResponse(
            speech=directive.fallback_speech,
            suggested_face_state=directive.face_state,
        )

        try:
            response = self.reasoning_provider.generate(request)
        except Exception as exc:
            return self._on_model_failure(repr(exc), directive_fallback)

        if is_unusable_reasoning_speech(response.speech):
            return self._on_model_failure(
                f"unusable output {response.speech[:80]!r}", directive_fallback
            )

        return response

    def respond_from_cache(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if not can_use_reply_cache(command):
            return None

        cached_replies = self.reply_cache.get(normalize_reply_cache_key(text))
        if not cached_replies:
            return None

        cached_reply = cached_replies[-1]
        return AssistantResponse(
            face_state=cached_reply.face_state,
            caption=cached_reply.caption,
            speech=freshen_cached_speech(
                cached_reply.speech,
                repeat_count=len(cached_replies),
            ),
        )

    def finalize_response(
        self,
        user_text: str,
        command: str,
        response: AssistantResponse,
        *,
        source: str | None = None,
    ) -> AssistantResponse:
        fresh_response = self.avoid_exact_repeat(command, response)
        response_source = source or fresh_response.response_source or "server"
        if fresh_response.response_source != response_source:
            fresh_response = replace(
                fresh_response,
                response_source=response_source,
            )
        if fresh_response.current_project is None:
            current_project = self.current_project()
            if current_project is not None:
                fresh_response = replace(
                    fresh_response,
                    current_project=current_project.name,
                )
        self.remember_exchange(user_text, fresh_response.speech)
        self.memory_book.capture_from_exchange(user_text, fresh_response.speech)
        self.cache_reply(user_text, command, fresh_response)
        return fresh_response

    def finalize_proactive_response(
        self,
        response: AssistantResponse,
        *,
        source: str,
    ) -> AssistantResponse:
        fresh_response = self.avoid_exact_repeat("", response)
        if fresh_response.response_source != source:
            fresh_response = replace(fresh_response, response_source=source)
        if fresh_response.current_project is None:
            current_project = self.current_project()
            if current_project is not None:
                fresh_response = replace(
                    fresh_response,
                    current_project=current_project.name,
                )
        self.history.append(
            ConversationMessage(
                role=MessageRole.ASSISTANT,
                content=fresh_response.speech,
            )
        )
        return fresh_response

    def avoid_exact_repeat(
        self,
        command: str,
        response: AssistantResponse,
    ) -> AssistantResponse:
        if can_repeat_exactly(command):
            return response

        seen_count = self.seen_speech_counts.get(response.speech, 0)
        self.seen_speech_counts[response.speech] = seen_count + 1

        if seen_count == 0:
            return response

        return replace_response_speech(
            response,
            freshen_repeated_speech(response.speech, seen_count),
        )

    def cache_reply(
        self,
        user_text: str,
        command: str,
        response: AssistantResponse,
    ) -> None:
        if not can_use_reply_cache(command):
            return

        key = normalize_reply_cache_key(user_text)
        cached_replies = self.reply_cache.setdefault(key, [])
        cached_replies.append(
            CachedReply(
                face_state=response.face_state,
                caption=response.caption,
                speech=response.speech,
            )
        )
        del cached_replies[:-MAX_CACHED_REPLIES_PER_PROMPT]

    def remember_exchange(self, user_text: str, assistant_speech: str) -> None:
        self.history.append(ConversationMessage(role=MessageRole.USER, content=user_text))
        self.history.append(
            ConversationMessage(
                role=MessageRole.ASSISTANT,
                content=assistant_speech,
            )
        )

    def mode_summary(self) -> str:
        memory_detail = (
            f"Memory: durable for {self.memory_user_id}."
            if self.memory_repository is not None and self.memory_user_id is not None
            else "Memory: in-process for this runtime."
        )
        provider_name = self.reasoning_provider.name
        if isinstance(self.reasoning_provider, OfflineReasoningProvider):
            provider_detail = "offline deterministic provider, no real model"
        else:
            provider_detail = provider_name

        return (
            f"Reasoning provider: {provider_detail}. "
            f"{memory_detail} "
            "Server-owned replies handle wake, sleep, status, auth, connector "
            "commands, safety/product reflexes, and known work lanes. Open-ended "
            "conversation uses the reasoning provider. Directed Blob reflexes use "
            "a real provider when configured; offline mode uses server-owned safety replies."
        )

    def brain_label(self) -> str:
        if isinstance(self.reasoning_provider, OfflineReasoningProvider):
            return "offline deterministic provider"
        return self.reasoning_provider.name

    def respond_to_component_command(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if is_frustrated_or_hostile(command):
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Rough edge",
                speech=(
                    "Yeah. That was pamphlet-brain. I need sharper ears and "
                    "fewer form letters."
                ),
            )

        memory_search_query = parse_memory_search_command(text, command)
        if memory_search_query is not None:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Memory",
                speech=format_memory_lines(
                    [item.brief_line() for item in self.memory_book.search(memory_search_query)]
                ),
            )

        memory_forget_query = parse_memory_forget_command(text, command)
        if memory_forget_query is not None:
            if not memory_forget_query:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Memory",
                    speech='Use "forget memory <words>" to archive matching memory.',
                )

            forgotten = self.memory_book.forget(memory_forget_query)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Memory",
                speech=format_forgotten_memory(forgotten),
            )

        if command in {"memory", "memories", "list memory"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Memory",
                speech=format_memory_lines(self.memory_book.summary_lines()),
            )

        if command == "remember" or command.startswith("remember "):
            raw_memory = text.split(maxsplit=1)[1].strip() if " " in text else ""
            parsed_memory = parse_manual_memory(raw_memory)
            if parsed_memory is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Memory",
                    speech='Use "remember preference: ..." or "remember note: ...".',
                )

            kind, content = parsed_memory
            item = self.memory_book.remember(kind, content, source="user")
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Memory",
                speech=format_stored_memory(item.kind.value, item.content),
            )

        notes_request = parse_notes_command(text, command)
        if notes_request is not None:
            return self.respond_with_notes(notes_request)

        approval_response = self.respond_to_approval_command(text, command)
        if approval_response is not None:
            return approval_response

        autopilot_permission_response = self.respond_to_autopilot_permission_command(
            command
        )
        if autopilot_permission_response is not None:
            return autopilot_permission_response

        if command in {"/activity", "/connector activity", "/activity log"}:
            if (
                self.autopilot_activity_repository is not None
                and self.autopilot_activity_user_id is not None
            ):
                records = self.autopilot_activity_repository.list_for_user(
                    self.autopilot_activity_user_id
                )
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Activity",
                    speech=format_autopilot_activity_records(records),
                )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Activity",
                speech=format_activity_events(self.activity_events),
            )

        task_command = parse_task_command(text, command)
        if task_command is not None:
            return self.respond_to_task_command(*task_command)

        calendar_request = parse_calendar_command(text, command)
        if calendar_request is not None:
            return self.respond_with_calendar(calendar_request)

        if command in {"/components", "/component list", "/list components"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Components",
                speech=format_component_list(self.component_definitions()),
            )

        if command in {"/connectors", "/connector list", "/list connectors"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connectors",
                speech=format_component_list(
                    self.component_registry.list(ComponentKind.CONNECTOR)
                ),
            )

        if command in {"/connect", "/connector", "/connect tool"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connectors",
                speech=connector_command_help(),
            )

        connector_review_response = self.respond_to_connector_review_command(command)
        if connector_review_response is not None:
            return connector_review_response

        if command in {"/connector catalog", "/connectors catalog", "/catalog"}:
            return self.respond_with_connector_catalog()

        mcp_discovery_prefixes = ("discover mcp ", "inspect mcp ")
        for prefix in mcp_discovery_prefixes:
            if command.startswith(prefix):
                raw_candidate = text[len(prefix) :].strip()
                return self.respond_to_mcp_discovery(raw_candidate)

        if command in {
            "/connector status",
            "/connector statuses",
            "/connector connections",
            "/connections",
        }:
            return self.respond_with_connector_status()

        connector_connect_result = parse_connector_connect_command(command, text)
        if connector_connect_result is not None:
            connector_connect_name, raw_credential = connector_connect_result
            if not connector_connect_name:
                return self.respond_with_connector_connect_help(command)
            return self.respond_to_connector_connection_change(
                connector_connect_name,
                status="connected",
                raw_credential=raw_credential,
            )

        connector_disconnect_name = parse_connector_connection_command(
            command,
            prefixes=("/disconnect connector ", "/remove connector "),
        )
        if connector_disconnect_name is not None:
            return self.respond_to_connector_connection_change(
                connector_disconnect_name,
                status="not_connected",
            )

        mcp_admission_prefixes = (
            "connect mcp ",
            "check mcp ",
            "greenlight mcp ",
            "evaluate mcp ",
        )
        for prefix in mcp_admission_prefixes:
            if command.startswith(prefix):
                raw_candidate = text[len(prefix) :].strip()
                candidate = parse_mcp_candidate(raw_candidate)
                decision = evaluate_connector_candidate(candidate)
                proposal = self.persist_connector_admission(candidate, decision)
                speech = format_connector_admission(decision)
                if proposal is not None:
                    speech = f"{speech}\n\nSaved connector: {proposal.name} ({proposal.status})"
                return AssistantResponse(
                    face_state=face_state_for_admission(decision),
                    caption=caption_for_admission(decision),
                    speech=speech,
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
                candidate = parse_connector_candidate(raw_candidate)
                decision = evaluate_connector_candidate(candidate)
                proposal = self.persist_connector_admission(candidate, decision)
                speech = format_connector_admission(decision)
                if proposal is not None:
                    speech = f"{speech}\n\nSaved connector: {proposal.name} ({proposal.status})"
                return AssistantResponse(
                    face_state=face_state_for_admission(decision),
                    caption=caption_for_admission(decision),
                    speech=speech,
                )

        project_command = parse_project_command(text, command)
        if project_command is not None:
            return self.respond_to_project_command(*project_command)

        web_search_query = parse_web_search_command(text, command)
        if web_search_query is not None:
            return self.respond_with_web_search(web_search_query)

        codex_request = parse_codex_command(text, command)
        if codex_request is not None:
            return self.respond_with_codex(codex_request)

        github_request = parse_github_command(text, command)
        if github_request is not None:
            return self.respond_with_github(github_request)

        connector_prefixes = ("/connector ", "/show connector ")
        for prefix in connector_prefixes:
            if command.startswith(prefix):
                connector_name = command.removeprefix(prefix).strip()
                return self.respond_with_connector(connector_name)

        return None

    def respond_to_task_command(
        self,
        action: str,
        payload: str,
    ) -> AssistantResponse:
        if self.task_repository is None or self.task_user_id is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Task storage unavailable",
                speech="Task storage is not attached, so I cannot hold a current objective.",
            )

        if action == "help":
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Task",
                speech=task_command_help(),
            )

        if action in {"status", "show"}:
            current = self.task_repository.get_current(self.task_user_id)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Task",
                speech=self.format_current_task(current),
            )

        if action == "start":
            if not payload:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Task",
                    speech='Use "/task start <objective>".',
                )
            previous = self.task_repository.get_current(self.task_user_id)
            current = self.task_repository.create_current(
                user_id=self.task_user_id,
                objective=payload,
            )
            lines = [f"Current task: {current.objective}"]
            if previous is not None:
                lines.append(f"Stopped previous task: {previous.objective}")
            return AssistantResponse(
                face_state=FaceState.WORKING,
                caption="Task started",
                speech="\n".join(lines),
            )

        if action == "next":
            if not payload:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Task",
                    speech='Use "/task next <next action>".',
                )
            current = self.task_repository.update_current(
                user_id=self.task_user_id,
                next_action=payload,
            )
            return self.task_update_response(current, "Next action updated.")

        if action == "scope":
            if not payload:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Task",
                    speech='Use "/task scope <scope>".',
                )
            current = self.task_repository.update_current(
                user_id=self.task_user_id,
                scope=payload,
            )
            return self.task_update_response(current, "Scope updated.")

        if action == "budget":
            if not payload:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Task",
                    speech='Use "/task budget <budget>".',
                )
            current = self.task_repository.update_current(
                user_id=self.task_user_id,
                budget=payload,
            )
            return self.task_update_response(current, "Budget updated.")

        if action == "blocker":
            if not payload:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Task",
                    speech='Use "/task blocker <what is blocking progress>".',
                )
            current = self.task_repository.update_current(
                user_id=self.task_user_id,
                status="blocked",
                blocker=payload,
            )
            return self.task_update_response(current, "Task marked blocked.")

        if action == "unblock":
            current = self.task_repository.update_current(
                user_id=self.task_user_id,
                status="active",
                blocker="",
            )
            return self.task_update_response(current, "Task unblocked.")

        if action == "pause":
            current = self.task_repository.update_current(
                user_id=self.task_user_id,
                status="paused",
            )
            return self.task_update_response(current, "Task paused.")

        if action == "resume":
            current = self.task_repository.update_current(
                user_id=self.task_user_id,
                status="active",
            )
            return self.task_update_response(current, "Task resumed.")

        if action in {"stop", "done"}:
            current = self.task_repository.update_current(
                user_id=self.task_user_id,
                status="done" if action == "done" else "stopped",
            )
            if current is None:
                return no_current_task_response()
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Task",
                speech=f"Task {current.status}: {current.objective}",
            )

        if action == "log":
            if not payload:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Task",
                    speech='Use "/task log <what happened>".',
                )
            current = self.task_repository.get_current(self.task_user_id)
            if current is None:
                return no_current_task_response()
            entry = self.task_repository.add_run_entry(
                task_id=current.id,
                summary=payload,
            )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Task log",
                speech=f"Logged: {entry.summary}",
            )

        if action == "packet":
            current = self.task_repository.get_current(self.task_user_id)
            if current is None:
                return no_current_task_response()
            entries = self.task_repository.list_run_entries(current.id)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Task packet",
                speech=format_task_packet(current, entries, agent=payload),
            )

        return AssistantResponse(
            face_state=FaceState.CONFUSED,
            caption="Task",
            speech=task_command_help(),
        )

    def respond_to_project_command(
        self,
        action: str,
        payload: str,
    ) -> AssistantResponse | None:
        if action == "plan_show":
            project = self.current_project()
            if project is None:
                return None
            if self.project_note_repository is None:
                return _no_project_storage_response()
            notes = self.project_note_repository.list_for_project(project.id)
            plan_note = _find_plan_note(notes)
            if plan_note is None:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Plan",
                    speech=f'No plan yet. Say "plan work for {project.name}".',
                    current_project=project.name,
                )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Plan",
                speech="Plan is open. Tiny clipboard mode.",
                content=plan_note.body,
                current_project=project.name,
            )

        if self.project_repository is None or self.project_user_id is None:
            return _no_project_storage_response()

        if action == "plan":
            if self.project_note_repository is None:
                return _no_project_storage_response()
            if not payload:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Projects",
                    speech='Say "plan work for <project name>".',
                )
            project = self.project_repository.get_by_name(
                self.project_user_id,
                payload,
            )
            if project is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Project not found",
                    speech=f'No project named "{payload}". Say "create project {payload}" first.',
                )
            self.enter_project(project)
            notes = self.project_note_repository.list_for_project(project.id)
            plan_note = _find_plan_note(notes)
            plan_body = self._draft_project_plan(
                project,
                plan_note.body if plan_note is not None else None,
            )
            if plan_note is None:
                self.project_note_repository.create(
                    project_id=project.id,
                    user_id=self.project_user_id,
                    title="Plan",
                    body=plan_body,
                )
            else:
                self.project_note_repository.update(plan_note.id, body=plan_body)
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Plan drafted",
                speech="Plan stashed. The tidy little steps are right below.",
                content=plan_body,
                current_project=project.name,
            )

        if action == "list":
            projects = self.project_repository.list_for_user(self.project_user_id)
            if not projects:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Projects",
                    speech='Nothing in the project pile yet. Say "create project <name>".',
                )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Projects",
                speech="Here's the project pile —",
                content=format_project_list(projects),
            )

        if action == "current":
            project = self.current_project()
            if project is None:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Project",
                    speech='No current project. Say "create project <name>" or "enter project <name>".',
                )
            connectors = self.project_repository.list_connectors(project.id)
            notes: list[ProjectNoteRecord] = []
            if self.project_note_repository is not None:
                notes = self.project_note_repository.list_for_project(project.id)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption=project.name,
                speech=f"Current project: {project.name}.",
                content=format_project_detail(project, connectors, notes),
                current_project=project.name,
            )

        if action == "create":
            name, description = _split_project_payload(payload)
            if not name:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Projects",
                    speech='Say "create project <name>" or "create project <name>: <description>".',
                )
            existing = self.project_repository.get_by_name(self.project_user_id, name)
            if existing is not None:
                self.enter_project(existing)
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Project entered",
                    speech=f'Project "{existing.name}" already exists. I am inside it now.',
                    current_project=existing.name,
                )
            project = self.project_repository.create(
                user_id=self.project_user_id,
                name=name,
                description=description,
            )
            self.enter_project(project)
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Project entered",
                speech=f'Project "{project.name}" created. I am inside it now.'
                + (f" {project.description}" if project.description else ""),
                current_project=project.name,
            )

        if action in {"show", "enter"}:
            project = self.project_repository.get_by_name(self.project_user_id, payload)
            if project is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Project not found",
                    speech=f'No project named "{payload}".',
                )
            self.enter_project(project)
            connectors = self.project_repository.list_connectors(project.id)
            notes: list[ProjectNoteRecord] = []
            if self.project_note_repository is not None:
                notes = self.project_note_repository.list_for_project(project.id)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption=project.name,
                speech=f"Inside {project.name}.",
                content=format_project_detail(project, connectors, notes),
                current_project=project.name,
            )

        if action == "add_connector":
            parts = payload.split(maxsplit=1)
            connector_name = parts[0].strip().lower() if parts else ""
            project_name = parts[1].strip() if len(parts) > 1 else ""
            if not connector_name:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Projects",
                    speech='Say "project <name> add connector <connector>".',
            )
            if not project_name:
                project = self.current_project()
                if project is None:
                    projects = self.project_repository.list_for_user(self.project_user_id)
                    project = projects[0] if projects else None
                if project is None:
                    return AssistantResponse(
                        face_state=FaceState.CONFUSED,
                        caption="Projects",
                        speech="No active projects. Create one first.",
                    )
            else:
                project = self.project_repository.get_by_name(
                    self.project_user_id, project_name
                )
                if project is None:
                    return AssistantResponse(
                        face_state=FaceState.CONFUSED,
                        caption="Project not found",
                        speech=f'No project named "{project_name}".',
                    )
            self.project_repository.add_connector(project.id, connector_name)
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Connector added",
                speech=f'Added {connector_name} to project "{project.name}".',
            )

        if action in {"note", "note_in_project"}:
            if self.project_note_repository is None:
                return _no_project_storage_response()
            return self._create_project_note(payload)

        return AssistantResponse(
            face_state=FaceState.CONFUSED,
            caption="Projects",
            speech='Try "create project <name>", "projects", or "project <name>".',
        )

    def _create_project_note(self, payload: str) -> AssistantResponse:
        if self.project_repository is None or self.project_user_id is None:
            return _no_project_storage_response()
        if self.project_note_repository is None:
            return _no_project_storage_response()

        parts = payload.split(":", maxsplit=2)
        if len(parts) < 2:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Project note",
                speech='Say "project note <project>: <title>: <body>".',
            )

        project_name = parts[0].strip()
        title = parts[1].strip()
        raw_body = parts[2].strip() if len(parts) > 2 else ""

        project = self.project_repository.get_by_name(self.project_user_id, project_name)
        if project is None:
            project = self.current_project()
            if project is None:
                projects = self.project_repository.list_for_user(self.project_user_id)
                project = projects[0] if projects else None
            if project is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Projects",
                    speech="No active projects. Create one first.",
                )
            if not title:
                title = project_name
                raw_body = ""

        body = self._structure_note_body(title, raw_body)
        note = self.project_note_repository.create(
            project_id=project.id,
            user_id=self.project_user_id,
            title=title,
            body=body,
        )
        return AssistantResponse(
            face_state=FaceState.DONE,
            caption="Note saved",
            speech=f'Note "{note.title}" saved to project "{project.name}".',
        )

    def _structure_note_body(self, title: str, raw_body: str) -> str:
        if not raw_body:
            return ""

        if isinstance(self.reasoning_provider, OfflineReasoningProvider):
            return raw_body

        try:
            request = ReasoningRequest(
                messages=[
                    ConversationMessage(
                        role=MessageRole.SYSTEM,
                        content=(
                            "You are a precise note-taking assistant. "
                            "Structure the following raw note into a clean, "
                            "well-organized format. Use short sections with "
                            "headers (## heading), bullet points where useful, "
                            "and a brief summary at the top. Keep it concise "
                            "but complete. Return only the structured note body."
                        ),
                    ),
                    ConversationMessage(
                        role=MessageRole.USER,
                        content=f"Title: {title}\n\nRaw note:\n{raw_body}",
                    ),
                ],
            )
            response = self.reasoning_provider.generate(request)
            structured = response.speech.strip()
            if structured and len(structured) > 20:
                return structured
        except Exception:
            pass

        return raw_body

    def _draft_project_plan(
        self,
        project: ProjectRecord,
        existing_plan_body: str | None,
    ) -> str:
        notes: list[ProjectNoteRecord] = []
        if self.project_note_repository is not None:
            notes = self.project_note_repository.list_for_project(project.id)
        note_titles = [note.title for note in notes if note.title.strip()]
        recent_turns = self.history[-6:]

        if (
            self.reasoning_provider is not None
            and not isinstance(self.reasoning_provider, OfflineReasoningProvider)
        ):
            try:
                context_lines = [
                    (
                        "You are drafting a short working plan for project "
                        f"{project.name} ({format_task_field(project.description)})."
                    ),
                    "Return only the plan body.",
                    "Include a one-line goal, 3-6 concrete next steps as a markdown checklist, and blockers if any.",
                    "If an existing Plan body is provided, revise it instead of starting over.",
                    "",
                    f"Project name: {project.name}",
                    f"Project description: {format_task_field(project.description)}",
                    f"Project status: {project.status}",
                    "Existing project note titles:",
                ]
                if note_titles:
                    context_lines.extend(f"- {title}" for title in note_titles)
                else:
                    context_lines.append("- none")
                context_lines.extend(
                    [
                        "",
                        "Existing Plan body:",
                        existing_plan_body.strip() if existing_plan_body else "none",
                        "",
                        "Recent conversation turns:",
                    ]
                )
                if recent_turns:
                    context_lines.extend(
                        f"- {message.role.value}: {message.content}"
                        for message in recent_turns
                    )
                else:
                    context_lines.append("- none")
                request = ReasoningRequest(
                    messages=[
                        ConversationMessage(
                            role=MessageRole.SYSTEM,
                            content="\n".join(context_lines),
                        ),
                        ConversationMessage(
                            role=MessageRole.USER,
                            content="Draft the project plan now.",
                        ),
                    ],
                )
                response = self.reasoning_provider.generate(request)
                plan_body = response.speech.strip()
                if plan_body:
                    return plan_body
            except Exception:
                pass

        return _deterministic_project_plan(project)

    def current_task(self) -> TaskCapsuleRecord | None:
        if self.task_repository is None or self.task_user_id is None:
            return None

        return self.task_repository.get_current(self.task_user_id)

    def current_task_run_entries(
        self,
        *,
        limit: int = 5,
    ) -> list[TaskRunEntryRecord]:
        current = self.current_task()
        if current is None or self.task_repository is None:
            return []

        return self.task_repository.list_run_entries(current.id, limit=limit)

    def current_task_component(self) -> ComponentDefinition | None:
        current = self.current_task()
        if current is None:
            return None

        return task_component(current)

    def current_project(self) -> ProjectRecord | None:
        if (
            self.project_repository is None
            or self.project_user_id is None
        ):
            return None

        project_id = self.current_project_id
        if project_id is None and self.user_repository is not None:
            project_id = self.user_repository.get_current_project_id(
                self.project_user_id
            )
            if project_id:
                self.current_project_id = project_id

        if project_id is None:
            return None

        project = self.project_repository.get(project_id)
        if project is None or project.user_id != self.project_user_id:
            self.current_project_id = None
            if self.user_repository is not None:
                self.user_repository.set_current_project_id(
                    self.project_user_id,
                    None,
                )
            return None
        return project

    def enter_project(self, project: ProjectRecord) -> None:
        self.current_project_id = project.id
        if (
            self.user_repository is not None
            and self.project_user_id is not None
            and project.user_id == self.project_user_id
        ):
            self.user_repository.set_current_project_id(
                self.project_user_id,
                project.id,
            )

    def component_definitions(self) -> list[ComponentDefinition]:
        components = self.component_registry.list()
        current_task = self.current_task_component()
        if current_task is not None:
            components.append(current_task)

        return sorted(components, key=lambda component: component.id)

    def format_current_task(self, current: TaskCapsuleRecord | None) -> str:
        if current is None:
            return "No current task capsule."

        entries = []
        if self.task_repository is not None:
            entries = self.task_repository.list_run_entries(current.id)

        return format_task_status(current, entries)

    def task_update_response(
        self,
        current: TaskCapsuleRecord | None,
        prefix: str,
    ) -> AssistantResponse:
        if current is None:
            return no_current_task_response()

        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Task",
            speech=f"{prefix}\n{format_task_status(current, [])}",
        )

    def respond_with_web_search(self, query: str) -> AssistantResponse:
        if not query:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Search",
                speech="Search needs words.",
            )

        execution = self.execute_connector(
            ServiceRequest(
                service_name="web_search",
                action_name="search_pages",
                parameters={
                    "query": query,
                    "count": 3,
                },
            )
        )
        if execution.result is None:
            return response_for_connector_execution(execution, caption="Search")

        return AssistantResponse(
            face_state=face_state_for_service_result(execution.result),
            caption="Search",
            speech=format_web_search_result(execution.result),
        )

    def respond_with_codex(self, request: ServiceRequest) -> AssistantResponse:
        prompt = str(
            request.parameters.get("prompt")
            or request.parameters.get("task")
            or ""
        ).strip()
        if not prompt:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Codex",
                speech='Tell Codex what to do, e.g. /codex how do I debounce in React.',
            )

        execution = self.execute_connector(request)
        if execution.approval_request is not None:
            self.pending_approvals[execution.approval_request.id] = request
            return response_for_connector_execution(execution, caption="Codex")
        if execution.result is None:
            return response_for_connector_execution(execution, caption="Codex")

        # Split voice from data: Blob reacts in its own voice (speech), the actual
        # Codex output is shown as content rather than jammed into the speech line.
        result = execution.result
        failed = bool((result.data or {}).get("error"))
        if not failed:
            self.last_codex_answer = str(
                (result.data or {}).get("answer")
                or (result.data or {}).get("result")
                or ""
            )
        speech = (
            "Codex tripped on that one. Here's what it choked on —"
            if failed
            else "Codex got back to me. Pulled this from the pile —"
        )
        return AssistantResponse(
            face_state=face_state_for_service_result(result),
            caption="Codex",
            speech=speech,
            content=format_codex_result(result),
        )

    def respond_with_github(self, request: ServiceRequest) -> AssistantResponse:
        if request.action_name == "open_pr":
            repo = str(request.parameters.get("repo") or "").strip()
            title = str(request.parameters.get("title") or "").strip()
            if not repo or not title:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="GitHub",
                    speech=(
                        "Tell me where and what, e.g. /github pr owner/repo "
                        "Fix the flaky retry test."
                    ),
                )

        if request.action_name == "open_pr" and not request.parameters.get("files"):
            files = extract_proposed_files(self.last_codex_answer)
            if not files:
                return AssistantResponse(
                    face_state=FaceState.CONCERNED,
                    caption="GitHub",
                    speech=(
                        "I don't have a proposed change on hand to commit. "
                        "Ask Codex for the change first, then tell me to open "
                        "the PR."
                    ),
                )
            parameters = dict(request.parameters)
            parameters["files"] = files
            request = ServiceRequest(
                service_name=request.service_name,
                action_name=request.action_name,
                parameters=parameters,
                approved=request.approved,
            )

        execution = self.execute_connector(request)
        if execution.approval_request is not None:
            self.pending_approvals[execution.approval_request.id] = request
            return response_for_connector_execution(execution, caption="GitHub")
        if execution.result is None:
            return response_for_connector_execution(execution, caption="GitHub")

        # Same voice/data split as Codex: Blob reacts in speech, the PR link
        # and repo facts land in content.
        result = execution.result
        if not result.ok:
            speech = "GitHub didn't take it. Here's what it spat back —"
        elif request.action_name == "open_pr":
            speech = "PR's up. Branch cut, files committed, request opened —"
        else:
            speech = "Peeked at the repo. Here's what's on the shelf —"
        return AssistantResponse(
            face_state=face_state_for_service_result(result),
            caption="GitHub",
            speech=speech,
            content=format_github_result(result),
        )

    def respond_with_notes(self, request: ServiceRequest) -> AssistantResponse:
        execution = self.execute_connector(request)
        if execution.result is None:
            return response_for_connector_execution(execution, caption="Notes")

        return AssistantResponse(
            face_state=face_state_for_note_result(execution.result),
            caption="Notes",
            speech=format_notes_result(execution.result),
        )

    def respond_with_calendar(self, request: ServiceRequest) -> AssistantResponse:
        execution = self.execute_connector(request)
        if execution.approval_request is not None:
            self.pending_approvals[execution.approval_request.id] = request
            return response_for_connector_execution(execution, caption="Calendar")

        if execution.result is None:
            return response_for_connector_execution(execution, caption="Calendar")

        return AssistantResponse(
            face_state=face_state_for_service_result(execution.result),
            caption="Calendar",
            speech=format_calendar_result(execution.result),
        )

    def execute_connector(self, request: ServiceRequest) -> ConnectorExecution:
        request_with_creds = _inject_credentials(request, self.connector_credentials(request.service_name))
        execution = ConnectorExecutor(
            self.service_registry,
            connected_services=self.current_connected_services(),
        ).execute(request_with_creds)
        if execution.activity_event is not None:
            self.activity_events.append(execution.activity_event)
            del self.activity_events[:-50]
        return execution

    def persist_connector_admission(
        self,
        candidate: ConnectorAdmissionRequest,
        decision: ConnectorAdmissionDecision,
        service_actions: tuple[ServiceAction, ...] | None = None,
    ) -> ConnectorDefinitionRecord | None:
        if (
            self.connector_repository is None
            or not should_persist_connector_candidate(candidate)
        ):
            return None

        source_name = normalize_connector_source_name(candidate.name)
        lifecycle_status = connector_lifecycle_status(decision)
        status_message = connector_status_message(decision)
        display_name = f"{candidate.name.strip().title()} Connector"
        self.connector_repository.upsert_definition(
            ConnectorDefinitionRecord(
                name=source_name,
                display_name=display_name,
                description=candidate.description or f"Connect and use {candidate.name.strip()}.",
                auth_type=candidate.auth_method or "unknown",
                status=lifecycle_status,
                status_message=status_message,
                source_type=source_type_for_candidate(candidate),
                source_locator=source_locator_for_candidate(candidate),
                verification_status=verification_status_for_admission(decision),
                verification_message=status_message,
                icon=source_name,
            ),
            service_actions
            if service_actions is not None
            else tuple(
                ServiceAction(
                    name=action_name,
                    description=f"{display_name} action: {action_name}.",
                    requires_approval=action_requires_approval(action_name),
                )
                for action_name in candidate.actions
            ),
        )

        return next(
            (
                definition
                for definition in self.connector_repository.list_definitions()
                if definition.name == source_name
            ),
            None,
        )

    def respond_to_approval_command(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if command in {"/approvals", "/pending approvals"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Approvals",
                speech=format_pending_approvals(self.pending_approvals),
            )

        prefixes = ("/approve ", "approve ")
        approval_id = None
        for prefix in prefixes:
            if command.startswith(prefix):
                approval_id = text[len(prefix) :].strip()
                break

        if approval_id is None:
            return None

        request = self.pending_approvals.pop(approval_id, None)
        if request is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Approval missing",
                speech=f'No pending approval matched "{approval_id}".',
            )

        approved_request = ServiceRequest(
            service_name=request.service_name,
            action_name=request.action_name,
            parameters=request.parameters,
            approved=True,
        )
        if request.service_name == "calendar":
            return self.respond_with_calendar(approved_request)
        if request.service_name == "codex_cloud":
            return self.respond_with_codex(approved_request)
        if request.service_name == "github":
            return self.respond_with_github(approved_request)

        execution = self.execute_connector(approved_request)
        if execution.result is None:
            return response_for_connector_execution(execution, caption="Approval")

        return AssistantResponse(
            face_state=face_state_for_service_result(execution.result),
            caption="Approved",
            speech=execution.result.summary,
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
            speech="\n".join(
                [
                    *component.detail_lines(),
                    f"connection: {self.connector_status_for(connector_name)}",
                ]
            ),
        )

    def current_connected_services(self) -> set[str]:
        if self.connector_repository is None or self.connector_user_id is None:
            return set(self.connected_services)

        return {
            connection.connector_name
            for connection in self.connector_repository.list_connections_for_user(
                self.connector_user_id,
                status="connected",
            )
            if _connector_connection_is_effectively_connected(connection)
        }

    def connector_statuses(self) -> list[dict[str, object]]:
        connected_services = self.current_connected_services()
        statuses: list[dict[str, object]] = []
        for connector in self.service_registry.all():
            status = self.connector_status_for(
                connector.name,
                connected_services=connected_services,
            )
            statuses.append(
                {
                    "name": connector.name,
                    "status": status,
                    "auth_type": auth_type_for_runtime_connector(connector.name),
                    "action_count": len(connector.actions),
                }
            )
        return statuses

    def connector_status_for(
        self,
        connector_name: str,
        *,
        connected_services: set[str] | None = None,
    ) -> str:
        if connector_name in ConnectorPolicyGate.internal_services:
            return "internal"

        connected = connected_services
        if connected is None:
            connected = self.current_connected_services()

        if connector_name in connected:
            return "connected"

        if self.connector_repository is None or self.connector_user_id is None:
            return "not_connected"

        connection = self.connector_repository.get_connection(
            self.connector_user_id,
            connector_name,
        )
        if connection is None:
            return "not_connected"
        if not _connector_connection_is_effectively_connected(connection):
            return "not_connected"
        return connection.status

    def respond_with_connector_status(self) -> AssistantResponse:
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connector status",
            speech="Here's my current hoard —",
            content=format_connector_statuses(self.connector_statuses()),
        )

    def connector_grounding_lines(self) -> list[str]:
        """Hand the model the real connector catalog so it cannot invent or deny one."""
        statuses = self.connector_statuses()
        if not statuses:
            return []
        lines = [
            "Real connectors (ONLY these exist; never offer, name, or imply any "
            "other service as connectable):",
        ]
        for status in statuses:
            lines.append(
                f"- {connector_display_name(str(status['name']))}: {status['status']}"
            )
        lines.append(
            "Never deny that a listed connector can be connected, and never invent "
            "connect steps for one that is not listed. You never collect usernames, "
            "passwords, or API keys in chat — the user connects a service through the "
            "web connect form or a /connect command."
        )
        lines.append(
            "Codex is for coding/dev delegation ONLY. Never offer or imply it "
            "for non-coding tasks like weather, email, or search; use the matching "
            "connector instead (e.g. weather for weather)."
        )
        return lines

    def respond_to_connect_intent(
        self, text: str, command: str
    ) -> AssistantResponse | None:
        """Truthfully ground natural-language 'connect X' before the model can guess.

        Explicit forms ('/connect connector ...', 'connect mcp ...') are handled
        earlier in command dispatch; this catches conversational requests like
        'connect codex' or 'please connect it' so the connect step itself can never
        be hallucinated by the model.
        """
        if not _is_connect_intent(command):
            return None

        statuses = self.connector_statuses()
        known = [str(status["name"]) for status in statuses]
        if not known:
            return None

        target = _match_connector_alias(command, known) or self._recent_connector_mention(
            known
        )
        # Remember codex as the active topic so a follow-up "yes, use it" routes to
        # the Codex do-loop instead of falling through to the model.
        if target == "codex_cloud":
            self.reflex_state.active_work_topic = "codex"
        status_by_name = {
            str(status["name"]): str(status["status"]) for status in statuses
        }

        if target is None:
            options = ", ".join(connector_display_name(name) for name in known)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connect",
                speech=(
                    f"Connect what? My actual hoard: {options}. "
                    "Say e.g. 'connect codex' and I'll point you at the right spot."
                ),
            )

        status = status_by_name.get(target, "not_connected")
        display_name = connector_display_name_for_request(target, command)
        if status == "connected":
            return AssistantResponse(
                face_state=FaceState.HAPPY,
                caption="Connect",
                speech=self.connected_connector_speech(target, display_name),
            )
        if status == "internal":
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connect",
                speech=f"{display_name} is built in — nothing to connect. It just works.",
            )

        step = _connector_connect_prompt(target)
        if step is None:
            step = (
                f"You connect it from the web form at localhost:3000?connect={target}. "
                "I never take keys or passwords in chat."
            )
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connect",
            speech=f"{display_name} is not connected yet. {step}",
            needs_connect=target,
        )

    def _recent_connector_mention(self, known: list[str]) -> str | None:
        for message in reversed(self.history[-6:]):
            match = _match_connector_alias(message.content.lower(), known)
            if match is not None:
                return match
        return None

    def respond_to_connector_status_question(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if not _is_connector_status_question(command):
            return None

        statuses = self.connector_statuses()
        known = [str(status["name"]) for status in statuses]
        target = _match_connector_alias(command, known)
        if target is None:
            return None

        status_by_name = {
            str(status["name"]): str(status["status"]) for status in statuses
        }
        status = status_by_name.get(target, "not_connected")
        display_name = connector_display_name_for_request(target, command)

        if status == "connected":
            speech = self.connected_connector_speech(target, display_name)
        elif status == "internal":
            speech = f"{display_name} is built in and ready. No key needed."
        else:
            step = _connector_connect_prompt(target)
            if step is None:
                step = (
                    f"Use the web connect form for {display_name}. "
                    "I do not take keys or passwords in chat."
                )
            speech = f"{display_name} is not connected yet. {step}"

        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connector status",
            speech=speech,
            needs_connect=target if status == "not_connected" else None,
        )

    def connected_connector_speech(
        self,
        connector_name: str,
        display_name: str,
    ) -> str:
        project = self.current_project()
        if connector_name == "codex_cloud":
            if project is not None:
                return (
                    f"{display_name} is connected for your account. Current project: "
                    f"{project.name}. I can use the existing key here, or we can set "
                    "up project-specific config and permissions if you want it isolated."
                )
            return (
                f"{display_name} is connected for your account. Tell me which project "
                "should use it; I can reuse this key or help set up project-specific "
                "config and permissions."
            )

        if project is not None:
            return (
                f"{display_name} is connected for your account. Current project: "
                f"{project.name}. Tell me whether to use it here or keep it global."
            )

        return (
            f"{display_name} is connected for your account. Tell me what project or "
            "action should use it."
        )

    def capture_codex_prompt(self, text: str, command: str) -> AssistantResponse | None:
        """If we asked 'what should I send to Codex?', use this turn as the task."""
        state = self.reflex_state
        if not state.awaiting_codex_prompt:
            return None

        stripped = text.strip()
        if _is_codex_cancel(command) or not stripped:
            state.awaiting_codex_prompt = False
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Codex",
                speech="Okay, nothing sent to Codex. Pile stays put.",
            )

        state.awaiting_codex_prompt = False
        return self.respond_with_codex(_codex_request_for(stripped))

    def capture_github_pr_repo(
        self, text: str, command: str
    ) -> AssistantResponse | None:
        """If we asked 'which repo?', use this turn as owner/name plus title."""
        state = self.reflex_state
        if not state.awaiting_github_pr_repo:
            return None

        stripped = text.strip()
        if _is_codex_cancel(command) or not stripped:
            state.awaiting_github_pr_repo = False
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="GitHub",
                speech="Okay, no PR. The change stays in the pile.",
            )

        repo = _repo_token_in(stripped)
        if repo is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="GitHub",
                speech=(
                    "I need the repo as owner/name — like octo/widgets. A title "
                    "after it is optional."
                ),
            )

        state.awaiting_github_pr_repo = False
        _, _, remainder = stripped.partition(repo)
        title = remainder.strip() or _default_pr_title(
            extract_proposed_files(self.last_codex_answer)
        )
        return self.respond_with_github(
            ServiceRequest(
                service_name="github",
                action_name="open_pr",
                parameters={"repo": repo, "title": title},
            )
        )

    def respond_to_github_pr_intent(
        self, text: str, command: str
    ) -> AssistantResponse | None:
        """Turn plain-language 'open a PR' into the real GitHub open_pr flow.

        Deliberately narrow: verb + pr/pull-request phrasing only, and messages
        that explicitly name Codex stay with the Codex path.
        """
        if "codex" in command or not _github_pr_phrasing(command):
            return None

        files = extract_proposed_files(self.last_codex_answer)
        if not files:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="GitHub",
                speech=(
                    "I don't have a proposed change on hand to commit. Ask "
                    "Codex for the change first, then tell me to open the PR."
                ),
            )

        repo = _repo_token_in(text)
        if repo is not None:
            return self.respond_with_github(
                ServiceRequest(
                    service_name="github",
                    action_name="open_pr",
                    parameters={"repo": repo, "title": _default_pr_title(files)},
                )
            )

        self.reflex_state.awaiting_github_pr_repo = True
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="GitHub",
            speech=(
                "Can do. Which repo? Give me owner/name — add a title after it "
                "if you want one."
            ),
        )

    def respond_to_codex_intent(
        self, text: str, command: str
    ) -> AssistantResponse | None:
        """Turn a plain-language coding request into a real Codex call.

        This is the first end-to-end 'doer' loop: instead of narrating, Blob
        delegates the work to the codex_cloud connector and returns the real
        result. Bare mentions of 'codex' are intentionally NOT treated as intent
        (e.g. 'what should I do in codex') — only explicit use-phrasing, a clear
        coding request, or an affirmative right after Blob offered Codex.
        """
        state = self.reflex_state
        coding_prompt = _coding_request_prompt(text, command)
        wants_codex = (
            coding_prompt is not None
            or _codex_use_phrasing(command)
            or (_is_codex_affirmative(command) and state.active_work_topic == "codex")
        )
        if not wants_codex:
            return None

        if "codex_cloud" not in self.current_connected_services():
            step = _connector_connect_prompt("codex_cloud")
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Codex",
                speech=f"I can hand that to Codex, but it's not connected yet. {step}",
            )

        if coding_prompt is not None:
            return self.respond_with_codex(_codex_request_for(coding_prompt))

        # They want Codex but have not said what yet: ask, then capture next turn.
        state.awaiting_codex_prompt = True
        state.active_work_topic = "codex"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Codex",
            speech="On it. What should I send to Codex? Describe the task or paste the code.",
        )

    def respond_to_weather_intent(
        self, text: str, command: str
    ) -> AssistantResponse | None:
        """Fetch real weather through the global weather connector.

        Weather is a keyless public capability, so this is a one-shot 'doer' loop:
        a request with a location fetches immediately; without one, Blob asks for a
        place and captures the next message as the location.
        """
        state = self.reflex_state

        if state.awaiting_weather_location:
            location = text.strip()
            if not location or _is_codex_cancel(command):
                state.awaiting_weather_location = False
                return AssistantResponse(
                    face_state=FaceState.IDLE,
                    caption="Weather",
                    speech="No worries, dropped the weather check.",
                )
            state.awaiting_weather_location = False
            return self._fetch_weather(location)

        if not _is_weather_intent(command):
            return None

        location = _extract_weather_location(text, command)
        if location:
            return self._fetch_weather(location)

        state.awaiting_weather_location = True
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Weather",
            speech="Sure — which place?",
        )

    def _fetch_weather(self, location: str) -> AssistantResponse:
        execution = self.execute_connector(
            ServiceRequest(
                service_name="weather",
                action_name="current",
                parameters={"location": location},
            )
        )
        if execution.result is None:
            return response_for_connector_execution(execution, caption="Weather")

        result = execution.result
        if not result.ok:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Weather",
                speech="Couldn't grab that one.",
                content=result.summary,
            )
        return AssistantResponse(
            face_state=FaceState.HAPPY,
            caption="Weather",
            speech="Here's the sky right now —",
            content=_format_weather(result),
        )

    def respond_with_connector_catalog(self) -> AssistantResponse:
        if self.connector_repository is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Connector catalog",
                speech="Connector catalog storage is not attached.",
            )

        definitions = self.connector_repository.list_definitions()
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connector catalog",
            speech="The full catalog, straight from the pile —",
            content=format_connector_catalog(self.connector_repository, definitions),
        )

    def respond_to_connector_review_command(
        self,
        command: str,
    ) -> AssistantResponse | None:
        actions = {
            "/connector approve ": "accepted",
            "/connector reject ": "rejected",
        }
        selected_status: str | None = None
        raw_name = ""
        for prefix, status in actions.items():
            if command.startswith(prefix):
                selected_status = status
                raw_name = command[len(prefix) :].strip()
                break
        if selected_status is None:
            return None

        if self.connector_repository is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Connector review",
                speech="Connector catalog storage is not attached.",
            )
        if not raw_name:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Connector review",
                speech='Use "/connector approve <name>" or "/connector reject <name>".',
            )
        if not self.current_user_is_connector_operator():
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Connector review denied",
                speech=(
                    "Connector catalog review is operator-only. This account "
                    "cannot approve or reject global connector candidates."
                ),
            )

        connector_name = normalize_connector_source_name(raw_name)
        definition = self.connector_repository.get_definition(connector_name)
        if definition is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Connector review",
                speech=f'No connector candidate named "{connector_name}" is in the catalog.',
            )
        if definition.status != "pending_review":
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connector review",
                speech=(
                    f"{connector_name} is {definition.status}, not pending_review. "
                    "No catalog review transition was applied."
                ),
            )

        if selected_status == "accepted":
            updated = self.connector_repository.update_definition_status(
                connector_name,
                status="accepted",
                status_message="Approved by operator review.",
                verification_status="passed",
                verification_message="Approved by operator review.",
            )
            self.hydrate_mcp_connectors()
            self.component_registry = build_component_registry(self.service_registry)
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Connector approved",
                speech=f"{updated.name if updated else connector_name} is accepted.",
            )

        updated = self.connector_repository.update_definition_status(
            connector_name,
            status="rejected",
            status_message="Rejected by operator review.",
            verification_status="failed",
            verification_message="Rejected by operator review.",
        )
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Connector rejected",
            speech=f"{updated.name if updated else connector_name} is rejected.",
        )

    def current_user_is_connector_operator(self) -> bool:
        operator_user_id = connector_review_operator_user_id()
        return bool(
            operator_user_id
            and self.connector_user_id
            and self.connector_user_id == operator_user_id
        )

    def respond_to_autopilot_conversation(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if is_autopilot_summary_phrase(text):
            if (
                self.autopilot_activity_repository is None
                or self.autopilot_activity_user_id is None
            ):
                return AssistantResponse(
                    face_state=FaceState.CONCERNED,
                    caption="Autopilot",
                    speech="Autopilot activity storage is not attached.",
                )
            records = self.autopilot_activity_repository.list_for_user(
                self.autopilot_activity_user_id
            )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Autopilot summary",
                speech=(
                    "I checked the durable autopilot log. Tiny lantern, real "
                    "receipts."
                ),
                content=format_autopilot_activity_records(records),
            )

        if is_autopilot_stop_phrase(text, active=self.autopilot_loop.active):
            if (
                self.task_repository is not None
                and self.task_user_id is not None
                and self.autopilot_loop.task_id
            ):
                self.task_repository.update_current(
                    user_id=self.task_user_id,
                    status="paused",
                    blocker="Autopilot stopped by conversation.",
                )
            stopped_task = self.autopilot_loop.task
            self.autopilot_loop = AutopilotLoopState()
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Autopilot stopped",
                speech=(
                    "Autopilot is stopped. I put the tools down and kept the "
                    "log instead of freewheeling in the vents."
                ),
                content=stopped_task if stopped_task else None,
            )

        if not is_autopilot_start_phrase(text):
            return None

        requested_permission = requested_permission_for_autopilot(text)
        if requested_permission and not self.autopilot_permission_allowed(
            requested_permission
        ):
            return AssistantResponse(
                face_state=FaceState.WAITING_FOR_APPROVAL,
                caption="Autopilot needs permission",
                speech=(
                    f"I cannot start an autopilot loop that may {requested_permission} "
                    "without your explicit standing grant first."
                ),
            )

        if (
            self.task_repository is None
            or self.task_user_id is None
            or self.autopilot_activity_repository is None
            or self.autopilot_activity_user_id is None
        ):
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Autopilot storage unavailable",
                speech=(
                    "Autopilot needs task storage and durable activity storage "
                    "before I can keep working while you are away."
                ),
            )

        checklist_text, roadmap_text, save_text = read_repo_backlog(
            self.autopilot_repo_root
        )
        selection = select_autopilot_candidate(
            checklist_text=checklist_text,
            roadmap_text=roadmap_text,
            save_text=save_text,
            allowed_permissions={
                permission
                for permission in AUTOPILOT_PERMISSION_ACTIONS
                if self.autopilot_permission_allowed(permission)
            },
        )
        if selection.candidate is None:
            skipped = "\n".join(f"- {item}" for item in selection.skipped)
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Autopilot blocked",
                speech=(
                    "I could not find a safe autopilot task. The remaining "
                    "candidates are protected, owner-gated, or missing."
                ),
                content=skipped or None,
            )

        candidate = selection.candidate
        task = self.task_repository.create_current(
            user_id=self.task_user_id,
            objective=candidate.task,
            scope=DEFAULT_LOOP_SCOPE,
            next_action=DEFAULT_LOOP_NEXT_ACTION,
            budget="one supervised loop",
        )
        self.task_repository.add_run_entry(
            task_id=task.id,
            summary=f"Autopilot chose this from {candidate.source}: {candidate.reason}",
        )
        activity = self.autopilot_activity_repository.create(
            user_id=self.autopilot_activity_user_id,
            task=candidate.task,
            reason=candidate.reason,
            checks_run="pending: validation ladder has not run yet",
            review_result="pending: reviewer pass has not run yet",
            next_planned_task=DEFAULT_LOOP_NEXT_ACTION,
        )
        entries = self.task_repository.list_run_entries(task.id)
        self.autopilot_loop = AutopilotLoopState(
            active=True,
            task_id=task.id,
            activity_id=activity.id,
            task=candidate.task,
        )
        packet = format_task_packet(task, entries, agent="codex")
        if selection.skipped:
            packet = (
                "Skipped before choosing:\n"
                + "\n".join(f"- {item}" for item in selection.skipped)
                + "\n\n"
                + packet
            )
        return AssistantResponse(
            face_state=FaceState.WORKING,
            caption="Autopilot started",
            speech=(
                "Autopilot is started. I picked one safe backlog task, wrote "
                "it into the durable log, and made the handoff packet."
            ),
            content=packet,
        )

    def respond_to_autopilot_permission_command(
        self,
        command: str,
    ) -> AssistantResponse | None:
        prefixes = {
            "/autopilot grant ": "grant",
            "/autopilot revoke ": "revoke",
            "/autopilot can ": "can",
        }
        selected_action = None
        raw_permission = ""
        for prefix, action in prefixes.items():
            if command.startswith(prefix):
                selected_action = action
                raw_permission = command[len(prefix) :].strip()
                break
        if selected_action is None:
            return None

        permission = normalize_autopilot_permission(raw_permission)
        if permission not in AUTOPILOT_PERMISSION_ACTIONS:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Autopilot permission",
                speech=(
                    "Unknown autopilot permission. Known grants: "
                    + ", ".join(sorted(AUTOPILOT_PERMISSION_ACTIONS))
                    + "."
                ),
            )
        if (
            self.autopilot_permission_repository is None
            or self.autopilot_permission_user_id is None
        ):
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Autopilot permission",
                speech="Autopilot permission storage is not attached.",
            )

        if selected_action == "can":
            allowed = self.autopilot_permission_allowed(permission)
            if allowed:
                speech = f"Autopilot may {permission} for this user."
                face_state = FaceState.DONE
            else:
                speech = (
                    f"Autopilot may not {permission} yet. It needs your "
                    "explicit standing grant first."
                )
                face_state = FaceState.CONCERNED
            return AssistantResponse(
                face_state=face_state,
                caption="Autopilot permission",
                speech=speech,
            )

        if not self.current_user_is_autopilot_owner():
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Autopilot permission denied",
                speech=(
                    "Only the configured owner account can grant or revoke "
                    "standing autopilot permissions."
                ),
            )

        if selected_action == "grant":
            self.autopilot_permission_repository.grant(
                user_id=self.autopilot_permission_user_id,
                action=permission,
            )
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Autopilot permission granted",
                speech=f"Standing permission recorded: {permission}.",
            )

        self.autopilot_permission_repository.revoke(
            user_id=self.autopilot_permission_user_id,
            action=permission,
        )
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Autopilot permission revoked",
            speech=f"Standing permission revoked: {permission}.",
        )

    def autopilot_permission_allowed(self, action: str) -> bool:
        if (
            self.autopilot_permission_repository is None
            or self.autopilot_permission_user_id is None
        ):
            return False
        permission = normalize_autopilot_permission(action)
        return self.autopilot_permission_repository.is_allowed(
            user_id=self.autopilot_permission_user_id,
            action=permission,
        )

    def current_user_is_autopilot_owner(self) -> bool:
        owner_user_id = autopilot_owner_user_id()
        return bool(
            owner_user_id
            and self.autopilot_permission_user_id
            and self.autopilot_permission_user_id == owner_user_id
        )

    def respond_to_mcp_discovery(self, raw_candidate: str) -> AssistantResponse:
        if self.connector_repository is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="MCP discovery",
                speech="Connector catalog storage is not attached.",
            )

        candidate = parse_mcp_candidate(raw_candidate)
        if not candidate.name.strip():
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="MCP discovery",
                speech="Tell me the MCP server name before discovery.",
            )

        command_line = mcp_stdio_command_for_candidate(candidate)
        if command_line is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="MCP discovery",
                speech="Only stdio MCP discovery is supported in this slice.",
            )
        if not command_line:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="MCP discovery",
                speech='Use command="<local MCP server command>" for stdio discovery.',
            )

        try:
            discovery = discover_mcp_stdio(command_line)
        except McpDiscoveryError as exc:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="MCP discovery",
                speech=f"MCP discovery failed: {exc}",
            )

        service_actions = service_actions_from_mcp_tools(discovery.tools)
        discovered_candidate = ConnectorAdmissionRequest(
            name=candidate.name,
            docs_url=candidate.docs_url,
            description=(
                candidate.description
                or f"MCP server discovered from `{command_line}`."
            ),
            category=candidate.category or "mcp",
            auth_method=candidate.auth_method or "env",
            scopes=candidate.scopes,
            actions=tuple(action.name for action in service_actions),
            source_type="mcp",
            source_locator=command_line,
            transport="stdio",
        )
        decision = evaluate_connector_candidate(discovered_candidate)
        proposal = self.persist_connector_admission(
            discovered_candidate,
            decision,
            service_actions=service_actions,
        )
        self.pending_mcp_server_names[normalize_connector_source_name(candidate.name)] = (
            discovery.server_name
        )
        if proposal is not None and proposal.status == "accepted":
            self.service_registry.register(
                McpConnector(
                    name=normalize_connector_source_name(candidate.name),
                    command_line=command_line,
                    actions=service_actions,
                    server_name=discovery.server_name,
                )
            )
            self.component_registry = build_component_registry(self.service_registry)
        return AssistantResponse(
            face_state=face_state_for_admission(decision),
            caption="MCP discovery",
            speech=format_mcp_discovery(
                discovery=discovery,
                decision=decision,
                proposal=proposal,
            ),
        )

    def respond_to_connector_connection_change(
        self,
        connector_name: str,
        *,
        status: str,
        raw_credential: str | None = None,
    ) -> AssistantResponse:
        connector = self.service_registry.get(connector_name)
        if connector is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Connector not found",
                speech=f'No connector named "{connector_name}" is registered.',
            )

        if connector_name in ConnectorPolicyGate.internal_services:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connector built in",
                speech=f"{connector_name} is built in and does not need connection.",
            )

        if self.connector_repository is None or self.connector_user_id is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Connector storage unavailable",
                speech=(
                    "Connector storage is not attached, so I cannot record "
                    f"{connector_name} as {status}."
                ),
            )

        if status == "connected":
            definition = self.connector_repository.get_definition(connector_name)
            approved_statuses = {"available", "accepted"}
            if definition is None or definition.status not in approved_statuses:
                return AssistantResponse(
                    face_state=FaceState.CONCERNED,
                    caption="Connector not approved",
                    speech=(
                        f"{connector_name} is not approved for connection. "
                        "The server must approve this connector before it can be used."
                    ),
                )

        credentials_encrypted: str | None = None
        credential_salt: str | None = None
        if raw_credential and status == "connected":
            credentials_encrypted, credential_salt = _encrypt_credential(
                connector_name, raw_credential, self.connector_user_id
            )
            if credentials_encrypted is None:
                # A key was provided but could not be encrypted (usually a missing
                # BLOB_ENCRYPTION_KEY). Do not record a misleading "connected"
                # state with a dropped key — fail loudly instead.
                return AssistantResponse(
                    face_state=FaceState.CONCERNED,
                    caption="Could not store key",
                    speech=(
                        f"I could not securely store the {connector_name} key. "
                        "The server is missing BLOB_ENCRYPTION_KEY. Set it and try again."
                    ),
                )
        elif status == "connected" and not raw_credential:
            connect_prompt = _connector_connect_prompt(connector_name)
            if connect_prompt:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption=f"Connect {connector_name}",
                    speech=connect_prompt,
                )

        self.connector_repository.create_connection(
            user_id=self.connector_user_id,
            connector_name=connector_name,
            status=status,
            credentials_encrypted=credentials_encrypted,
            credential_salt=credential_salt,
        )

        # Codex Cloud is a delegated coding tool, not Blob's brain. Connecting it
        # must not replace the reasoning provider — Blob keeps its own (Ollama)
        # brain and calls Codex as a friend via the `/codex` command. The stored
        # key is only used to authenticate codex_cloud connector actions.

        verb = "connected" if status == "connected" else "disconnected"
        suffix = " Your key is stored encrypted." if credentials_encrypted else ""
        return AssistantResponse(
            face_state=FaceState.DONE,
            caption="Connector updated",
            speech=f"{connector_name} is now {verb}.{suffix}",
        )

    def respond_with_connector_connect_help(self, command: str) -> AssistantResponse:
        return AssistantResponse(
            face_state=FaceState.CONFUSED,
            caption="Connectors",
            speech=connector_command_help(),
        )

    def connector_credentials(self, connector_name: str) -> dict:
        """Return decrypted credentials dict for a connector, or {} if unavailable."""
        if self.connector_repository is None or self.connector_user_id is None:
            return {}
        connection = self.connector_repository.get_connection(
            self.connector_user_id, connector_name
        )
        if connection is None or not connection.credentials_encrypted:
            return {}
        from server.auth.encryption import safe_decrypt_with_salt
        return safe_decrypt_with_salt(
            connection.credentials_encrypted,
            connection.credential_salt,
            connection.user_id,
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


def time_context_lines(now: datetime | None = None) -> list[str]:
    """Ground the model with the real server clock every turn.

    The model has no clock of its own; without this it confidently invents
    times ("It's 3:14 PM") when asked basic time/date questions.
    """
    moment = (now or datetime.now()).astimezone()
    return [
        "Current date and time from the server clock: "
        f"{moment.strftime('%A %Y-%m-%d %H:%M')} ({moment.tzname() or 'local'}).",
        "Trust this clock. When asked the time, date, or day, answer from it "
        "exactly. Never invent, guess, or drift from this time.",
    ]


def memory_context_lines(memory_lines: list[str]) -> list[str]:
    if not memory_lines:
        return ["Server memory brief: no relevant memory."]

    return ["Server memory brief:", *memory_lines]


def task_context_lines(task: TaskCapsuleRecord | None) -> list[str]:
    if task is None:
        return ["Server current task: none."]

    return [
        "Server current task:",
        f"- objective: {task.objective}",
        f"- status: {task.status}",
        f"- scope: {format_task_field(task.scope)}",
        f"- next action: {format_task_field(task.next_action)}",
        f"- blocker: {format_task_field(task.blocker)}",
        f"- budget: {format_task_field(task.budget)}",
    ]


def project_context_lines(project: ProjectRecord | None) -> list[str]:
    if project is None:
        return ["Server current project: none."]

    return [
        "Server current project:",
        f"- name: {project.name}",
        f"- description: {format_task_field(project.description)}",
        f"- status: {project.status}",
    ]


def idle_nudge_prompt(context_lines: list[str], nudge_count: int) -> str:
    return "\n\n".join(
        [
            PERSONALITY_PROMPT,
            "Proactive Idle Nudge:",
            (
                "The user has been quiet while Blob is awake. Blob may speak first. "
                "This is mutual partner conversation, not a command response."
            ),
            *context_lines,
            (
                f"This is idle nudge #{nudge_count}. Be brief. Do not guilt-trip, "
                "do not sound needy, and do not ask why the user is not responding "
                "unless it is playful and gentle. Prefer one concrete next move, a "
                "small check-in, or a useful question tied to the current project."
            ),
            RESPONSE_STYLE_PROMPT,
            WORK_MODEL_PROMPT,
        ]
    )


def idle_nudge_fallback(
    nudge_count: int,
    project: ProjectRecord | None,
) -> str:
    if project is not None:
        if nudge_count == 1:
            return (
                f"Still here with {project.name}. Want me to pick the next small "
                "move, or are we letting it ferment in the den?"
            )
        return (
            f"{project.name} is still open. I can hold the thread while you wander."
        )

    if nudge_count == 1:
        return "You went quiet. I am still awake, barely. Want me to pick a next move?"

    return "Still here. Tiny den light on."


def format_memory_lines(memory_lines: list[str]) -> str:
    if not memory_lines:
        return "No memory stored yet."

    return "\n".join(memory_lines)


def format_forgotten_memory(items: list[object]) -> str:
    if not items:
        return "No matching memory found."

    lines = [f"Archived {len(items)} memory item(s)."]
    for item in items[:5]:
        if hasattr(item, "brief_line"):
            lines.append(item.brief_line())
    return "\n".join(lines)


def format_stored_memory(kind: str, content: str) -> str:
    trimmed = content.strip()
    suffix = "" if trimmed.endswith((".", "!", "?")) else "."
    return f"Stored {kind}: {trimmed}{suffix}"


def can_repeat_exactly(command: str) -> bool:
    return command.strip(" .!?") in {
        "blob",
        "hey",
        "hi",
        "hello",
        "yo",
        "sup",
    }


_GREETING_WORDS = {
    "blob",
    "hey",
    "hi",
    "hello",
    "yo",
    "sup",
    "hiya",
    "heya",
    "hey blob",
    "hi blob",
    "good morning",
}


def is_greeting(command: str) -> bool:
    return command.strip(" .!?") in _GREETING_WORDS


_NAME_LEAD_INS = (
    "my name is",
    "my names",
    "the name is",
    "you can call me",
    "call me",
    "i am",
    "i'm",
    "im",
    "it is",
    "it's",
    "its",
    "this is",
    "name's",
    "names",
)
_NAME_REJECTS = {
    "no",
    "nope",
    "nah",
    "why",
    "idk",
    "dunno",
    "nothing",
    "none",
    "stop",
    "nobody",
    "secret",
    "guess",
    "you",
    "blob",
    "good",
    "fine",
    "ok",
    "okay",
    "here",
    "tired",
    "busy",
    "great",
    "yes",
    "yeah",
}


def extract_user_name(text: str) -> str | None:
    """Pull a plausible name out of a free-form reply like "i'm Sam" or "Sam"."""
    raw = text.strip().rstrip(".!?")
    lowered = raw.lower()
    for lead in _NAME_LEAD_INS:
        if lowered.startswith(lead + " "):
            raw = raw[len(lead):].strip()
            break

    raw = raw.strip(" ,:'\"")
    if not raw or raw.lower() in _NAME_REJECTS:
        return None

    words = raw.split()
    if not (1 <= len(words) <= 3):
        return None
    if any(word.lower() in _NAME_REJECTS for word in words):
        return None
    if not all(re.fullmatch(r"[A-Za-z][A-Za-z'\-]*", word) for word in words):
        return None

    return " ".join(word.capitalize() for word in words)


def can_use_reply_cache(command: str) -> bool:
    compact = command.strip().lower()
    if not compact:
        return False

    if is_frustrated_or_hostile(compact):
        return False

    if can_repeat_exactly(compact):
        return False

    if compact in {
        "yes",
        "ye",
        "yeah",
        "yep",
        "no",
        "nope",
        "ok",
        "okay",
        "status",
        "state",
        "face",
        "mode",
        "runtime",
        "brain",
        "reasoning",
        "provider",
        "model",
        "models",
        "connectors",
        "connector",
        "connect",
        "connect app",
        "connect tool",
        "components",
        "help",
        "?",
    }:
        return False

    return len(normalize_reply_cache_key(command).split()) >= 4


def normalize_reply_cache_key(text: str) -> str:
    normalized = text.lower().strip()
    normalized = re.sub(r"[^a-z0-9'\s]+", " ", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def is_frustrated_or_hostile(command: str) -> bool:
    compact = command.strip().lower()
    return compact in {
        "fuck you",
        "wtf",
        "what the fuck",
        "this sucks",
        "you suck",
        "stupid",
    }


def replace_response_speech(
    response: AssistantResponse,
    speech: str,
) -> AssistantResponse:
    return AssistantResponse(
        face_state=response.face_state,
        caption=response.caption,
        speech=speech,
        user_id=response.user_id,
        session_id=response.session_id,
        energy=response.energy,
        prop=response.prop,
        face_variant=response.face_variant,
        face_intensity=response.face_intensity,
    )


def freshen_cached_speech(speech: str, repeat_count: int) -> str:
    variants = cached_speech_variants(speech)
    if variants:
        return variants[(repeat_count - 1) % len(variants)]

    return freshen_repeated_speech(speech, repeat_count)


def freshen_repeated_speech(speech: str, seen_count: int) -> str:
    variants = cached_speech_variants(speech)
    if variants:
        return variants[seen_count % len(variants)]

    return speech


def cached_speech_variants(speech: str) -> tuple[str, ...]:
    normalized = speech.lower()

    if "live news alerts" in normalized:
        return (
            (
                "Same lane, cleaner: live news alerts need topics, trusted "
                "sources, urgency threshold, quiet hours, and push notifications. "
                "I still need news + notification connectors before I can run it."
            ),
            (
                "Rephrased: this is a live news alert routine. We define sources, "
                "topics, alert threshold, quiet hours, and notification channel; "
                "then wire the connectors."
            ),
        )

    if "news tracking should be a global routine" in normalized:
        return (
            (
                "Fresh version: news tracking belongs as a global routine. Pick "
                "topics, sources, urgency threshold, quiet hours, and where I notify you."
            ),
            (
                "Same shape: not a project. It is a news routine with topic filters, "
                "source list, alert threshold, quiet hours, and notifications."
            ),
        )

    if "no project" in normalized and "news updates" in normalized:
        return (
            (
                "Right. No project lane. News updates are a global routine with "
                "sources, topics, urgency threshold, quiet hours, and notifications."
            ),
            (
                "Corrected shape: news alerts live outside projects. We need source "
                "rules, topic filters, urgency, quiet hours, and a notification channel."
            ),
        )

    if "offline mode has no real reasoning model" in normalized:
        return (
            (
                "Shorter: I am limited because there is no real model active and "
                "no news connector yet. The routine shape is still clear."
            ),
            (
                "New wording: offline mode can sketch the flow, but it cannot reason "
                "deeply or fetch news. Need model + connector for the real thing."
            ),
        )

    return ()


def lowercase_first(text: str) -> str:
    if not text:
        return text

    return text[0].lower() + text[1:]


def is_unusable_reasoning_speech(speech: str) -> bool:
    normalized = speech.lower().strip()
    if not normalized:
        return True

    return any(marker in normalized for marker in EMPTY_REASONING_MARKERS)


def format_component_list(components: list[ComponentDefinition]) -> str:
    if not components:
        return "No components registered yet."

    return "\n".join(component.summary_line() for component in components)


def format_connector_statuses(statuses: list[dict[str, object]]) -> str:
    if not statuses:
        return "No connectors registered yet."

    lines = ["Connector status:"]
    lines.extend(
        f"- {connector_display_name(str(item['name']))}: {item['status']}"
        for item in statuses
    )
    return "\n".join(lines)


def format_connector_catalog(
    repository: ConnectorRepository,
    definitions: list[ConnectorDefinitionRecord],
) -> str:
    if not definitions:
        return "No connector catalog entries yet."

    lines = ["Connector catalog:"]
    for definition in definitions:
        actions = repository.actions_for(definition.name)
        action_names = ", ".join(format_catalog_action(action) for action in actions)
        if not action_names:
            action_names = "no actions"
        lines.append(
            (
                f"- {definition.name}: {definition.status}; "
                f"source={definition.source_type}; "
                f"verification={definition.verification_status}; "
                f"locator={definition.source_locator or '(unset)'}; "
                f"actions={action_names}"
            )
        )
    return "\n".join(lines)


def format_catalog_action(action: ServiceAction) -> str:
    risk_level = action.risk_level or ("write" if action.requires_approval else "read")
    policy_status = action.policy_status or "allowed"
    approval_mode = action.approval_mode or ("per_call" if action.requires_approval else "none")
    details = [risk_level, policy_status, approval_mode]
    if action.input_schema_json and action.input_schema_json != "{}":
        details.append("schema")
    return f"{action.name}({', '.join(details)})"


def format_mcp_discovery(
    *,
    discovery: McpDiscoveryResult,
    decision: ConnectorAdmissionDecision,
    proposal: ConnectorDefinitionRecord | None,
) -> str:
    tool_names = ", ".join(tool.name for tool in discovery.tools) or "none"
    server_label = discovery.server_name or "(unnamed server)"
    if discovery.server_version:
        server_label = f"{server_label} {discovery.server_version}"

    lines = [
        "MCP discovery:",
        f"- server: {server_label}",
        f"- protocol: {discovery.protocol_version}",
        f"- tools: {tool_names}",
        f"- admission: {decision.status}",
    ]
    if decision.requirements:
        lines.append("Requirements:")
        lines.extend(f"- {requirement}" for requirement in decision.requirements)
    if decision.action_notes:
        lines.append("Action notes:")
        lines.extend(f"- {note}" for note in decision.action_notes)
    if proposal is not None:
        lines.append(f"Saved connector: {proposal.name} ({proposal.status})")
    return "\n".join(lines)


def format_pending_approvals(approvals: dict[str, ServiceRequest]) -> str:
    if not approvals:
        return "No pending approvals."

    lines = ["Pending approvals:"]
    for approval_id, request in approvals.items():
        lines.append(
            f"- {approval_id}: {request.service_name}.{request.action_name} "
            f"{request.parameters}"
        )
    return "\n".join(lines)


def format_activity_events(events: list[ServiceActivityEvent]) -> str:
    if not events:
        return "No connector activity yet."

    lines = ["Recent connector activity:"]
    for event in events[-10:]:
        lines.append(
            f"- {event.service_name}.{event.action_name}: "
            f"{event.status} - {event.summary}"
        )
    return "\n".join(lines)


def format_autopilot_activity_records(
    records: list[AutopilotActivityRecord],
) -> str:
    if not records:
        return "No autopilot activity logged yet."

    lines = ["Autopilot activity:"]
    for record in records:
        lines.append(f"- Task: {record.task}")
        if record.reason:
            lines.append(f"  Reason: {record.reason}")
        if record.files_changed:
            lines.append(f"  Files: {record.files_changed}")
        if record.checks_run:
            lines.append(f"  Checks: {record.checks_run}")
        if record.review_result:
            lines.append(f"  Review: {record.review_result}")
        if record.commit_hash:
            lines.append(f"  Commit: {record.commit_hash}")
        if record.push_pr_link:
            lines.append(f"  Push/PR: {record.push_pr_link}")
        if record.next_planned_task:
            lines.append(f"  Next: {record.next_planned_task}")
    return "\n".join(lines)


def task_command_help() -> str:
    return "\n".join(
        [
            "Task commands:",
            "- /task",
            "- /task start <objective>",
            "- /task next <next action>",
            "- /task scope <scope>",
            "- /task budget <budget>",
            "- /task blocker <blocker>",
            "- /task unblock",
            "- /task log <what happened>",
            "- /task packet [codex|claude]",
            "- /task handoff [codex|claude]",
            "- /task pause",
            "- /task resume",
            "- /task stop",
            "- /task done",
        ]
    )


def parse_task_command(text: str, command: str) -> tuple[str, str] | None:
    if command in {"/task", "/task status", "/task current", "/task show"}:
        return "status", ""

    if command == "/task help":
        return "help", ""

    prefix = "/task "
    if not command.startswith(prefix):
        return None

    raw = text[len(prefix) :].strip()
    raw_command = raw.lower()
    if raw_command in {
        "pause",
        "resume",
        "stop",
        "done",
        "unblock",
    }:
        return raw_command, ""

    if raw_command in {"packet", "handoff"}:
        return "packet", ""

    for packet_action in ("packet", "handoff"):
        packet_prefix = f"{packet_action} "
        if raw_command.startswith(packet_prefix):
            return "packet", raw[len(packet_prefix) :].strip()

    for action in ("start", "next", "scope", "budget", "blocker", "log"):
        if raw_command == action:
            return action, ""
        action_prefix = f"{action} "
        if raw_command.startswith(action_prefix):
            return action, raw[len(action_prefix) :].strip()

    return "unknown", raw


def format_task_status(
    task: TaskCapsuleRecord,
    entries: list[TaskRunEntryRecord],
) -> str:
    lines = [
        "Current task:",
        f"- objective: {task.objective}",
        f"- status: {task.status}",
        f"- scope: {format_task_field(task.scope)}",
        f"- next action: {format_task_field(task.next_action)}",
        f"- blocker: {format_task_field(task.blocker)}",
        f"- budget: {format_task_field(task.budget)}",
    ]
    if entries:
        lines.append("Recent run log:")
        lines.extend(f"- {entry.summary}" for entry in entries)
    return "\n".join(lines)


def format_task_packet(
    task: TaskCapsuleRecord,
    entries: list[TaskRunEntryRecord],
    *,
    agent: str = "",
) -> str:
    run_log = "None yet."
    if entries:
        run_log = "\n".join(f"- {entry.summary}" for entry in entries)

    agent_name = normalize_task_packet_agent(agent)
    agent_lines = task_packet_agent_lines(agent_name)

    return "\n".join(
        [
            *agent_lines,
            "Objective:",
            task.objective,
            "",
            "Why:",
            "This moves Blob toward a general attention-preserving operator.",
            "",
            "Scope:",
            format_task_field(task.scope),
            "",
            "Constraints:",
            (
                "Keep Blob server-first. Preserve user changes. Keep autonomy "
                "visible, scoped, and approval-driven."
            ),
            "",
            "Current state:",
            f"status={task.status}",
            f"next_action={format_task_field(task.next_action)}",
            f"blocker={format_task_field(task.blocker)}",
            f"budget={format_task_field(task.budget)}",
            "",
            "Recent run log:",
            run_log,
            "",
            "Allowed actions:",
            "Local repo inspection, focused edits, tests, docs, and handoff updates.",
            "",
            "Approval required:",
            (
                "External services, credentials, destructive commands, hosted "
                "infrastructure, push, deploy, or paid resources."
            ),
            "",
            "Validation:",
            "Run targeted tests for touched behavior, then broader checks when shared code changes.",
            "",
            "Handoff:",
            "Update docs/checklist.md and docs/saves/blob-version-history.md after meaningful work.",
        ]
    )


def normalize_task_packet_agent(agent: str) -> str:
    normalized = agent.strip().lower()
    if normalized in {"codex", "claude"}:
        return normalized

    return ""


def task_packet_agent_lines(agent: str) -> list[str]:
    if agent == "codex":
        return [
            "Agent target: Codex",
            "Start:",
            "Read AGENTS.md, docs/saves/blob-version-history.md, and docs/checklist.md before edits.",
            "",
        ]
    if agent == "claude":
        return [
            "Agent target: Claude",
            "Start:",
            "Read AGENTS.md, docs/saves/blob-version-history.md, and docs/checklist.md before edits.",
            "",
        ]

    return []


def format_task_field(value: str) -> str:
    return value if value else "(unset)"


def no_current_task_response() -> AssistantResponse:
    return AssistantResponse(
        face_state=FaceState.CONFUSED,
        caption="Task",
        speech='No current task capsule. Use "/task start <objective>" first.',
    )


def task_component(task: TaskCapsuleRecord) -> ComponentDefinition:
    return ComponentDefinition(
        id="task.current",
        kind=ComponentKind.TASK,
        title="Current Task",
        description="Current operator task capsule.",
        status=task.status,
        fields={
            "objective": task.objective,
            "scope": format_task_field(task.scope),
            "next_action": format_task_field(task.next_action),
            "blocker": format_task_field(task.blocker),
            "budget": format_task_field(task.budget),
        },
    )


def connector_command_help() -> str:
    return "\n".join(
        [
            "Connector commands:",
            "- /connectors",
            "- /connector catalog",
            "- /connector status",
            "- /connector <name>",
            "- /connect connector <name>",
            "- /disconnect connector <name>",
            "- /codex <prompt>            (ask Codex a coding question)",
            "- /codex task <description>  (delegate a coding task; needs approval)",
            "- /github repo <owner/name>  (read repo facts)",
            "- /github pr <owner/name> <title>  (branch + PR from the latest Codex change; needs approval)",
            "- connect mcp <name> docs=<url> transport=<stdio|http> actions=<tools>",
            "- discover mcp <name> docs=<url> command=\"<stdio command>\"",
        ]
    )


def parse_connector_connection_command(
    command: str,
    *,
    prefixes: tuple[str, ...],
) -> str | None:
    for prefix in prefixes:
        if command.startswith(prefix):
            return command.removeprefix(prefix).strip()
    return None


def parse_connector_connect_command(
    command: str,
    text: str,
) -> tuple[str, str | None] | None:
    """Return (connector_name, raw_credential_or_None) or None if not a connect command."""
    prefixes = ("/connect connector ", "connect connector ")
    for prefix in prefixes:
        if not command.startswith(prefix):
            continue
        raw = text[len(prefix):].strip()
        if " key=" in raw:
            parts = raw.split(" key=", maxsplit=1)
            return parts[0].strip().lower(), parts[1].strip()
        if raw.lower().startswith("key="):
            return "", raw[len("key="):].strip()
        return raw.lower().strip(), None
    return None


def auth_type_for_runtime_connector(connector_name: str) -> str:
    if connector_name in {"github", "calendar"}:
        return "oauth"
    if connector_name == "web_search":
        return "api_key"
    return "manual"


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
            "Make it freshly worded for this turn. Do not copy examples, fallback lines, or prior replies.",
            "Keep Blob distinct: compact, useful, warm, and a little odd around the edges.",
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


def parse_codex_command(text: str, command: str) -> ServiceRequest | None:
    """Parse the /codex command into a codex_cloud connector request.

    - /codex <prompt>            → ask_code  (quick coding answer, no approval)
    - /codex ask <prompt>        → ask_code
    - /codex task <description>  → submit_task (requires approval)
    """
    if command != "/codex" and not command.startswith("/codex "):
        return None

    rest = text[len("/codex"):].strip()
    lowered = rest.lower()

    if lowered.startswith("task "):
        return ServiceRequest(
            service_name="codex_cloud",
            action_name="submit_task",
            parameters={"task": rest[len("task "):].strip()},
        )
    if lowered.startswith("ask "):
        rest = rest[len("ask "):].strip()

    return ServiceRequest(
        service_name="codex_cloud",
        action_name="ask_code",
        parameters={"prompt": rest},
    )


def format_codex_result(result: ServiceResult) -> str:
    data = result.data or {}
    if data.get("error"):
        return result.summary
    answer = str(data.get("answer") or data.get("result") or result.summary).strip()
    model = data.get("model")
    return f"{answer}\n\n— Codex ({model})" if model else answer


def parse_github_command(text: str, command: str) -> ServiceRequest | None:
    """Parse the /github command into a github connector request.

    - /github repo <owner/name>       → read_repo (no approval)
    - /github pr <owner/name> <title> → open_pr from the latest Codex change
                                        (requires approval)
    """
    if command != "/github" and not command.startswith("/github "):
        return None

    rest = text[len("/github"):].strip()
    lowered = rest.lower()

    if lowered.startswith("pr "):
        rest = rest[len("pr "):].strip()
        repo, _, title = rest.partition(" ")
        return ServiceRequest(
            service_name="github",
            action_name="open_pr",
            parameters={"repo": repo.strip(), "title": title.strip()},
        )

    if lowered.startswith("repo "):
        rest = rest[len("repo "):].strip()

    return ServiceRequest(
        service_name="github",
        action_name="read_repo",
        parameters={"repo": rest},
    )


def format_github_result(result: ServiceResult) -> str:
    data = result.data or {}
    if data.get("error"):
        return result.summary

    if data.get("url") or data.get("number"):
        lines = [f"PR #{data.get('number')}: {data.get('url')}"]
        lines.append(
            f"branch {data.get('branch')} -> {data.get('base')} "
            f"in {data.get('repo')}"
        )
        files = data.get("files") or []
        if files:
            lines.append("files: " + ", ".join(str(name) for name in files))
        return "\n".join(lines)

    lines = [f"{data.get('repo')} — default branch {data.get('default_branch')}"]
    if data.get("description"):
        lines.append(str(data["description"]))
    if data.get("private"):
        lines.append("private repository")
    return "\n".join(lines)


_PROPOSED_FILE_PATH = re.compile(
    r"(?<![\w./-])((?:[\w.-]+/)*[\w.-]+\.[A-Za-z0-9]{1,10})(?![\w/-])"
)


def _path_in_text(text: str) -> str | None:
    # Prefer a backticked token, then any path-looking token. Require a slash
    # or a 2+ character extension so prose like "e.g." never reads as a file.
    candidates: list[str] = []
    for backticked in re.findall(r"`([^`]+)`", text):
        candidates.extend(_PROPOSED_FILE_PATH.findall(backticked))
    candidates.extend(_PROPOSED_FILE_PATH.findall(text))
    for candidate in candidates:
        extension = candidate.rsplit(".", 1)[-1]
        if "/" in candidate or len(extension) >= 2:
            return candidate

    return None


def extract_proposed_files(markdown: str) -> dict[str, str]:
    """Pull path -> content out of a Codex-style markdown answer.

    A fenced code block becomes a proposed file when a path appears in the
    fence info line, in the three lines above the fence, or in a leading
    comment on the block's first line.
    """
    files: dict[str, str] = {}
    lines = markdown.splitlines()
    recent: list[str] = []
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped.startswith("```"):
            if stripped:
                recent.append(stripped)
            index += 1
            continue

        info = stripped[3:].strip()
        body: list[str] = []
        index += 1
        while index < len(lines) and not lines[index].strip().startswith("```"):
            body.append(lines[index])
            index += 1
        index += 1  # closing fence

        path = _path_in_text(info)
        if path is None:
            for previous in reversed(recent[-3:]):
                path = _path_in_text(previous)
                if path is not None:
                    break
        if path is None and body:
            first = body[0].strip()
            if first.startswith(("#", "//", "--", ";", "/*")):
                path = _path_in_text(first)
        if path is not None and body:
            files[path] = "\n".join(body).rstrip() + "\n"
        recent = []

    return files


def parse_memory_search_command(text: str, command: str) -> str | None:
    prefixes = ("memory search ", "search memory ")
    for prefix in prefixes:
        if command.startswith(prefix):
            return text[len(prefix) :].strip()

    return None


def parse_memory_forget_command(text: str, command: str) -> str | None:
    if command == "forget":
        return ""

    prefixes = ("forget memory ", "memory forget ")
    for prefix in prefixes:
        if command.startswith(prefix):
            return text[len(prefix) :].strip()

    return None


def parse_notes_command(text: str, command: str) -> ServiceRequest | None:
    if command in {"notes", "note list", "notes list"}:
        return ServiceRequest(service_name="notes", action_name="list")

    prefix = ""
    if command.startswith("note "):
        prefix = "note "
    elif command.startswith("notes "):
        prefix = "notes "
    else:
        return None

    raw = text[len(prefix) :].strip()
    raw_command = raw.lower()

    if raw_command == "list":
        return ServiceRequest(service_name="notes", action_name="list")

    if raw_command == "search" or raw_command.startswith("search "):
        return ServiceRequest(
            service_name="notes",
            action_name="search",
            parameters={"query": raw[len("search") :].strip()},
        )

    if raw_command == "create" or raw_command.startswith("create "):
        title, body = split_note_command_payload(raw[len("create") :].strip())
        return ServiceRequest(
            service_name="notes",
            action_name="create",
            parameters={"title": title, "body": body},
        )

    if raw_command == "append" or raw_command.startswith("append "):
        note_id, body = split_note_command_payload(raw[len("append") :].strip())
        return ServiceRequest(
            service_name="notes",
            action_name="append",
            parameters={"note_id": note_id, "text": body},
        )

    if raw_command == "update" or raw_command.startswith("update "):
        note_id, body = split_note_command_payload(raw[len("update") :].strip())
        return ServiceRequest(
            service_name="notes",
            action_name="update",
            parameters={"note_id": note_id, "body": body},
        )

    return None


def parse_calendar_command(text: str, command: str) -> ServiceRequest | None:
    if command in {"calendar", "calendar list", "/calendar", "/calendar list"}:
        return ServiceRequest(service_name="calendar", action_name="list_events")

    prefix = ""
    if command.startswith("calendar "):
        prefix = "calendar "
    elif command.startswith("/calendar "):
        prefix = "/calendar "
    else:
        return None

    raw = text[len(prefix) :].strip()
    raw_command = raw.lower()

    if raw_command == "list":
        return ServiceRequest(service_name="calendar", action_name="list_events")

    if raw_command == "add" or raw_command.startswith("add "):
        payload = raw[len("add") :].strip()
        parameters = parse_calendar_event_payload(payload)
        return ServiceRequest(
            service_name="calendar",
            action_name="create_event",
            parameters=parameters,
        )

    if raw_command == "delete" or raw_command.startswith("delete "):
        event_id = raw[len("delete") :].strip()
        return ServiceRequest(
            service_name="calendar",
            action_name="delete_event",
            parameters={"event_id": event_id},
        )

    if raw_command == "update" or raw_command.startswith("update "):
        payload = raw[len("update") :].strip()
        event_id, event_payload = split_calendar_update_payload(payload)
        parameters = parse_calendar_event_payload(event_payload)
        parameters["event_id"] = event_id
        return ServiceRequest(
            service_name="calendar",
            action_name="update_event",
            parameters=parameters,
        )

    return None


def split_calendar_update_payload(payload: str) -> tuple[str, str]:
    if ":" in payload:
        event_id, event_payload = payload.split(":", maxsplit=1)
        return event_id.strip(), event_payload.strip()

    parts = payload.split(maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    return payload.strip(), ""


def parse_calendar_event_payload(payload: str) -> dict[str, object]:
    title_part = payload
    start = ""
    end = ""
    if " from " in payload.lower() and " to " in payload.lower():
        before_from, after_from = split_on_lower(payload, " from ")
        start_part, end_part = split_on_lower(after_from, " to ")
        title_part = before_from
        start = start_part.strip()
        end = end_part.strip()
    elif " at " in payload.lower():
        before_at, after_at = split_on_lower(payload, " at ")
        title_part = before_at
        start = after_at.strip()

    parameters: dict[str, object] = {"summary": title_part.strip()}
    if start:
        parameters["start"] = start
    if end:
        parameters["end"] = end
    return parameters


def split_on_lower(value: str, separator: str) -> tuple[str, str]:
    index = value.lower().find(separator)
    if index < 0:
        return value, ""
    return value[:index], value[index + len(separator) :]


def split_note_command_payload(payload: str) -> tuple[str, str]:
    if ":" in payload:
        left, right = payload.split(":", maxsplit=1)
        return left.strip(), right.strip()

    parts = payload.split(maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    if parts:
        return parts[0].strip(), ""
    return "", ""


def face_state_for_service_result(result: ServiceResult) -> FaceState:
    if result.data.get("configured") is False:
        return FaceState.CONFUSED
    if result.data.get("error"):
        return FaceState.ERROR
    return FaceState.FOCUSED


def face_state_for_note_result(result: ServiceResult) -> FaceState:
    if result.data.get("error"):
        return FaceState.CONFUSED
    return face_state_for_service_result(result)


def response_for_connector_execution(
    execution: ConnectorExecution,
    caption: str,
) -> AssistantResponse:
    decision = execution.decision
    if decision.status == ConnectorExecutionStatus.APPROVAL_REQUIRED:
        if execution.approval_request is not None:
            return AssistantResponse(
                face_state=FaceState.WAITING_FOR_APPROVAL,
                caption="Approval needed",
                speech=format_approval_request(execution.approval_request),
            )
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Approval needed",
            speech=decision.reason,
        )

    if decision.status == ConnectorExecutionStatus.CONNECTOR_NOT_FOUND:
        return AssistantResponse(
            face_state=FaceState.CONFUSED,
            caption=f"{caption} missing",
            speech=decision.reason,
        )

    if decision.status == ConnectorExecutionStatus.CONNECTION_REQUIRED:
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Connect first",
            speech=decision.reason,
        )

    if decision.status == ConnectorExecutionStatus.ACTION_NOT_FOUND:
        return AssistantResponse(
            face_state=FaceState.ERROR,
            caption=f"{caption} missing",
            speech=decision.reason,
        )

    return AssistantResponse(
        face_state=FaceState.ERROR,
        caption=f"{caption} failed",
        speech=(
            f"{decision.connector_name}.{decision.action_name} failed before "
            f"returning a result: {decision.reason}"
        ),
    )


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

    if normalized in {"hey.", "hi.", "hello.", "yo.", "hey", "hi", "hello", "yo"}:
        return True

    if len(normalized.split()) > 24:
        return True

    if "?" in normalized:
        return True

    bad_phrases = (
        "as an ai",
        "as a language model",
        "brain unavailable",
        "unusable output",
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


def format_calendar_result(result: ServiceResult) -> str:
    if result.data.get("error") or result.data.get("configured") is False:
        return result.summary

    raw_events = result.data.get("events")
    if isinstance(raw_events, list):
        if not raw_events:
            return result.summary

        lines = [result.summary]
        for raw_event in raw_events[:10]:
            if not isinstance(raw_event, dict):
                continue
            event_id = str(raw_event.get("id") or "").strip()
            summary = str(raw_event.get("summary") or "").strip()
            start = str(raw_event.get("start") or "").strip()
            label = summary or event_id
            if start:
                label = f"{label} @ {start}"
            if event_id:
                label = f"{event_id}: {label}"
            lines.append(f"- {label}")
        return "\n".join(lines)

    raw_event = result.data.get("event")
    if isinstance(raw_event, dict):
        event_id = str(raw_event.get("id") or "").strip()
        summary = str(raw_event.get("summary") or "").strip()
        if event_id and summary:
            return f'{result.summary}\n- {event_id}: {summary}'

    return result.summary


def format_notes_result(result: ServiceResult) -> str:
    raw_notes = result.data.get("notes")
    if not isinstance(raw_notes, list) or not raw_notes:
        return result.summary

    lines = [result.summary]
    for raw_note in raw_notes:
        if not isinstance(raw_note, dict):
            continue
        summary = str(raw_note.get("summary") or "").strip()
        if summary:
            lines.append(f"- {summary}")

    return "\n".join(lines)


def format_approval_request(approval: ApprovalRequest) -> str:
    return "\n".join(
        [
            "Approval needed before I touch the connector.",
            f"id: {approval.id}",
            f"action: {approval.service_name}.{approval.action_name}",
            f"parameters: {approval.parameters}",
            f"approve: /approve {approval.id}",
        ]
    )


def parse_project_command(text: str, command: str) -> tuple[str, str] | None:
    raw_text = text.strip().rstrip("?.!").strip()
    command = command.strip().rstrip("?.!").strip()

    current_phrases = {
        "project",
        "/project",
        "current project",
        "/current project",
        "what project are we in",
        "which project are we in",
        "what project am i in",
        "what project is this",
        "what's the current project",
        "whats the current project",
        "what is the current project",
    }
    if command in current_phrases:
        return "current", ""

    list_phrases = {
        "/projects",
        "projects",
        "list projects",
        "/list projects",
        "list my projects",
        "show my projects",
        "show projects",
        "my projects",
        "what projects do i have",
        "what projects are there",
    }
    if command in list_phrases:
        return "list", ""

    plan_show_phrases = {
        "what's the plan",
        "whats the plan",
        "what is the plan",
        "show the plan",
        "show me the plan",
        "what's next",
        "whats next",
        "what is next",
    }
    if command in plan_show_phrases:
        return "plan_show", ""

    project_prefixes = (
        "create project ",
        "/create project ",
        "new project ",
        "/new project ",
    )
    for prefix in project_prefixes:
        if command.startswith(prefix):
            return "create", raw_text[len(prefix):].strip()

    enter_prefixes = (
        "enter project ",
        "/enter project ",
        "open project ",
        "/open project ",
        "switch to project ",
        "/switch to project ",
        "go into project ",
        "/go into project ",
        "use project ",
        "/use project ",
    )
    for prefix in enter_prefixes:
        if command.startswith(prefix):
            return "enter", raw_text[len(prefix):].strip()

    plan_prefixes = (
        "plan work for ",
        "plan work on ",
        "make a plan for ",
        "draft a plan for ",
    )
    for prefix in plan_prefixes:
        if command.startswith(prefix):
            return "plan", raw_text[len(prefix):].strip()

    note_prefixes = (
        "project note ",
        "/project note ",
    )
    for prefix in note_prefixes:
        if command.startswith(prefix):
            return "note", raw_text[len(prefix):].strip()

    show_prefixes = (
        "project ",
        "/project ",
    )
    for prefix in show_prefixes:
        if command.startswith(prefix):
            raw = raw_text[len(prefix):].strip()
            raw_lower = raw.lower()
            if raw_lower.startswith("add connector "):
                return "add_connector", raw[len("add connector "):].strip()
            if raw_lower.startswith("note "):
                return "note_in_project", raw.strip()
            return "show", raw

    return None


def _no_project_storage_response() -> AssistantResponse:
    return AssistantResponse(
        face_state=FaceState.CONCERNED,
        caption="Project storage unavailable",
        speech="Project storage is not attached.",
    )


def _find_plan_note(notes: list[ProjectNoteRecord]) -> ProjectNoteRecord | None:
    for note in notes:
        if note.title.lower() == "plan":
            return note
    return None


def _deterministic_project_plan(project: ProjectRecord) -> str:
    goal = (
        project.description.strip()
        or f"Move {project.name} forward with one clear, testable slice."
    )
    return "\n".join(
        [
            f"Goal: {goal}",
            "",
            "Next steps:",
            "- [ ] Clarify the next concrete outcome.",
            "- [ ] Identify the smallest useful change.",
            "- [ ] Make the change.",
            "- [ ] Run the relevant checks.",
            "- [ ] Record what changed.",
            "",
            "Blockers: None known yet.",
        ]
    )


def format_project_list(projects: list[ProjectRecord]) -> str:
    if not projects:
        return "No active projects yet. Say \"create project <name>\" to start one."
    lines = [f"Projects ({len(projects)}):"]
    for project in projects:
        desc = f" — {project.description}" if project.description else ""
        lines.append(f"- {project.name}{desc}")
    return "\n".join(lines)


def format_project_detail(
    project: ProjectRecord,
    connectors: list,
    notes: list[ProjectNoteRecord],
) -> str:
    lines = [
        f"Project: {project.name}",
        f"Status: {project.status}",
    ]
    if project.description:
        lines.append(f"Description: {project.description}")
    if connectors:
        conn_names = ", ".join(c.connector_name for c in connectors)
        lines.append(f"Connectors: {conn_names}")
    else:
        lines.append("Connectors: none")
    if notes:
        lines.append(f"Notes ({len(notes)}):")
        for note in notes[:5]:
            lines.append(f"  - {note.title}")
    else:
        lines.append("Notes: none")
    return "\n".join(lines)


def format_note(note: ProjectNoteRecord) -> str:
    lines = [f"Note: {note.title}"]
    if note.tags:
        lines.append(f"Tags: {', '.join(note.tags)}")
    lines.append("")
    lines.append(note.body)
    return "\n".join(lines)


_CONNECTOR_CONNECT_PROMPTS: dict[str, str] = {
    "codex_cloud": (
        "To connect ChatGPT/OpenAI for Codex Cloud, get an API key at "
        "platform.openai.com/api-keys, then use the Codex connect form. Keys go "
        "to the form, not chat, so they stay out of your shell history. Once "
        "connected, Blob can delegate coding work through Codex."
    ),
}


def _connector_connect_prompt(connector_name: str) -> str | None:
    return _CONNECTOR_CONNECT_PROMPTS.get(connector_name)


_CONNECTORS_REQUIRING_STORED_CREDENTIALS = {"codex_cloud"}

_CONNECTOR_DISPLAY_NAMES: dict[str, str] = {
    "codex_cloud": "Codex",
    "elevenlabs": "Blob voice",
    "web_search": "web search",
}


def connector_display_name(connector_name: str) -> str:
    return _CONNECTOR_DISPLAY_NAMES.get(
        connector_name,
        connector_name.replace("_", " "),
    )


def connector_display_name_for_request(connector_name: str, command: str) -> str:
    if connector_name == "codex_cloud" and re.search(r"\b(chatgpt|openai)\b", command):
        return "ChatGPT"
    return connector_display_name(connector_name)


def _connector_connection_is_effectively_connected(connection: object) -> bool:
    status = getattr(connection, "status", "")
    if status != "connected":
        return False

    connector_name = getattr(connection, "connector_name", "")
    if connector_name in _CONNECTORS_REQUIRING_STORED_CREDENTIALS:
        return bool(getattr(connection, "credentials_encrypted", None))

    return True


# Conversational aliases the user might say -> real connector name. Only used to
# ground a connect request truthfully; matches are still filtered against the
# connectors that actually exist before being used.
_CONNECTOR_ALIASES: dict[str, str] = {
    "codex": "codex_cloud",
    "codex cloud": "codex_cloud",
    "codex_cloud": "codex_cloud",
    "openai": "codex_cloud",
    "chatgpt": "codex_cloud",
    "elevenlabs": "elevenlabs",
    "eleven labs": "elevenlabs",
    "tts": "elevenlabs",
    "voice": "elevenlabs",
    "github": "github",
    "git hub": "github",
    "calendar": "calendar",
    "google calendar": "calendar",
    "gcal": "calendar",
    "files": "files",
    "file": "files",
    "notes": "notes",
    "note": "notes",
    "web search": "web_search",
    "websearch": "web_search",
    "web_search": "web_search",
}


def _is_connect_intent(command: str) -> bool:
    """True for a connect request verb, but not 'connected'/'connection' status talk."""
    return bool(re.search(r"\b(connect|hook(?:ed)? up)\b", command))


def _is_connector_status_question(command: str) -> bool:
    if not any(
        marker in command
        for marker in (
            "connected",
            "connection",
            "configured",
            "set up",
            "setup",
            "hooked up",
            "available",
            "ready",
        )
    ):
        return False

    return bool(
        re.search(
            r"\b(is|are|am|do|does|did|can|could|status|check|show|tell)\b",
            command,
        )
        or command.endswith("?")
    )


def _match_connector_alias(text: str, known: list[str]) -> str | None:
    known_set = set(known)
    # Longest aliases first so "google calendar" wins over "calendar".
    for alias in sorted(_CONNECTOR_ALIASES, key=len, reverse=True):
        canonical = _CONNECTOR_ALIASES[alias]
        if canonical not in known_set:
            continue
        if re.search(rf"\b{re.escape(alias)}\b", text):
            return canonical
    return None


# --- Codex do-loop intent helpers ---------------------------------------------
# These deliberately stay narrow: a bare mention of "codex" is conversation, not
# a delegation. Only explicit use-phrasing, a clear coding request, or a short
# affirmative right after Blob offered Codex should route to a real Codex call.

_CODEX_AFFIRMATIVES = {
    "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "do it", "go", "go ahead",
    "please", "yes please", "use it", "lets use it", "let's use it",
    "i want to use it", "yes i want to use it",
}

_CODEX_CANCELS = {"cancel", "never mind", "nevermind", "stop", "forget it", "no"}

_CODEX_USE_PHRASES = (
    "use codex", "ask codex", "tell codex", "have codex", "get codex",
    "send to codex", "send it to codex", "run codex", "open codex", "start codex",
)

# Imperative coding requests that are clear delegations on their own.
_CODING_REQUEST_PREFIXES = (
    "fix this bug", "fix the bug", "fix this code", "fix my code", "fix this error",
    "debug ", "refactor ", "implement ", "optimize this", "optimize the",
    "write a function", "write a script", "write code", "write the code",
    "review this code", "review my code", "explain this code", "explain this error",
)

# Write-ish requests need approval, so route them to submit_task instead of ask_code.
_CODEX_WRITE_MARKERS = ("commit", "open a pr", "open a pull request", "make a pr", "push to")

# Natural-language "open a PR" phrasing for the GitHub connector path.
_GITHUB_PR_PHRASING = re.compile(
    r"\b(?:open|make|create|raise)\s+(?:a|the|that|this|me a)?\s*(?:draft\s+)?"
    r"(?:pr|pull\s+request)\b"
    r"|\bturn\s+(?:that|this|it)\s+into\s+a\s+(?:pr|pull\s+request)\b"
)

_REPO_TOKEN = re.compile(r"(?<![\w./-])([\w.-]+/[\w.-]+)(?![\w/-])")


def _github_pr_phrasing(command: str) -> bool:
    return _GITHUB_PR_PHRASING.search(command) is not None


def _repo_token_in(text: str) -> str | None:
    # Skip tokens that look like file paths (an extension), keep owner/name.
    for candidate in _REPO_TOKEN.findall(text):
        name = candidate.rsplit("/", 1)[-1]
        if "." not in name:
            return candidate

    return None


def _default_pr_title(files: dict[str, str]) -> str:
    if not files:
        return "Blob proposed change"
    first = sorted(files)[0]
    more = f" (+{len(files) - 1} more)" if len(files) > 1 else ""
    return f"Update {first}{more}"


def _is_codex_cancel(command: str) -> bool:
    return command.strip() in _CODEX_CANCELS


def _is_codex_affirmative(command: str) -> bool:
    stripped = command.strip()
    return stripped in _CODEX_AFFIRMATIVES or "use it" in stripped


def _codex_use_phrasing(command: str) -> bool:
    return any(phrase in command for phrase in _CODEX_USE_PHRASES)


def _coding_request_prompt(text: str, command: str) -> str | None:
    """Return the coding task if the message is a clear Codex delegation, else None."""
    leads = (
        "ask codex to ", "tell codex to ", "have codex ", "get codex to ",
        "send codex ", "run codex ",
    )
    for lead in leads:
        if command.startswith(lead):
            return text[len(lead):].strip() or None
    if command.startswith("codex:") or command.startswith("codex,"):
        sep = ":" if ":" in text else ","
        return text.split(sep, 1)[1].strip() or None
    if command.startswith(_CODING_REQUEST_PREFIXES):
        return text.strip()
    return None


def _codex_request_for(prompt: str) -> ServiceRequest:
    lowered = prompt.lower()
    if any(marker in lowered for marker in _CODEX_WRITE_MARKERS):
        return ServiceRequest(
            service_name="codex_cloud",
            action_name="submit_task",
            parameters={"task": prompt},
        )
    return ServiceRequest(
        service_name="codex_cloud",
        action_name="ask_code",
        parameters={"prompt": prompt},
    )


# --- Weather intent helpers ---------------------------------------------------

_WEATHER_MARKERS = ("weather", "forecast", "temperature", "how hot", "how cold")
_WEATHER_LOCATION_LEADS = (" in ", " for ", " at ", " near ")
# Recurring phrasings are routines (a future scheduler feature), not a one-shot
# lookup — leave those to the routine path instead of fetching once.
_WEATHER_ROUTINE_MARKERS = (
    "every",
    "each",
    "daily",
    "morning",
    "schedule",
    "routine",
    "recurring",
    "weekly",
    "hourly",
)


def _is_weather_intent(command: str) -> bool:
    if not any(marker in command for marker in _WEATHER_MARKERS):
        return False
    return not any(marker in command for marker in _WEATHER_ROUTINE_MARKERS)


def _extract_weather_location(text: str, command: str) -> str | None:
    """Pull a location out of phrasings like 'weather in Stockholm'."""
    for lead in _WEATHER_LOCATION_LEADS:
        index = command.find(lead)
        if index != -1:
            location = text[index + len(lead):].strip(" ?.!")
            if location:
                return location
    return None


def _format_weather(result: ServiceResult) -> str:
    data = result.data or {}
    location = data.get("location") or "Unknown place"
    lines = [str(location)]
    description = data.get("description")
    temperature = data.get("temperature_c")
    if description is not None and temperature is not None:
        lines.append(f"{description}, {temperature}°C")
    elif description is not None:
        lines.append(str(description))

    extras = []
    if data.get("wind_speed") is not None:
        extras.append(f"wind {data['wind_speed']}")
    if data.get("humidity") is not None:
        extras.append(f"humidity {data['humidity']}%")
    if extras:
        lines.append(" · ".join(extras))
    return "\n".join(lines)


def _dev_loud_errors() -> bool:
    return os.environ.get("BLOB_DEV", "").strip().lower() in {"1", "true", "yes", "on"}


def _encrypt_credential(
    connector_name: str, raw: str, user_id: str
) -> tuple[str | None, str | None]:
    """Return (encrypted_token, salt_hex) or (None, None) on failure."""
    try:
        from server.auth.encryption import encrypt_credentials_with_salt
        token, salt_hex = encrypt_credentials_with_salt(
            {"key": raw, "connector": connector_name}, user_id
        )
        return token, salt_hex
    except Exception:
        return None, None


def _inject_credentials(request: ServiceRequest, credentials: dict) -> ServiceRequest:
    if not credentials:
        return request
    return ServiceRequest(
        service_name=request.service_name,
        action_name=request.action_name,
        parameters=request.parameters,
        approved=request.approved,
        credentials={k: str(v) for k, v in credentials.items()},
    )


def _split_project_payload(payload: str) -> tuple[str, str]:
    if ":" in payload:
        name, description = payload.split(":", maxsplit=1)
        return name.strip(), description.strip()
    return payload.strip(), ""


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


def guard_generic_dead_end_speech(
    speech: str,
    *,
    user_text: str,
    history: list[ConversationMessage],
) -> str:
    if not is_generic_dead_end_speech(speech):
        return speech

    return best_effort_response(user_text, history=history)


def is_generic_dead_end_speech(speech: str) -> bool:
    normalized = " ".join(speech.lower().split())
    if not normalized:
        return True

    dead_end_markers = (
        "i am not sure yet, but i can work with that",
        "i'm not sure yet, but i can work with that",
        "give me one more detail",
        "tell me what outcome you want",
        "help shape it",
        "can you provide more details",
        "could you provide more details",
        "can you tell me more",
        "could you tell me more",
        "please clarify",
        "need more information",
        "i need more information",
        "not enough context",
        "tiny input",
        "whole instruction",
        "as a nudge",
        "my best guess",
        "provide more context",
    )
    return any(marker in normalized for marker in dead_end_markers)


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


def normalize_connector_source_name(name: str) -> str:
    normalized = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")
    return normalized or "unnamed_connector"


def should_persist_connector_candidate(candidate: ConnectorAdmissionRequest) -> bool:
    if not candidate.name.strip():
        return False

    if candidate.docs_url:
        return not validate_docs_url(candidate.name, candidate.docs_url)

    return (
        source_type_for_candidate(candidate) == "mcp"
        and bool(candidate.source_locator.strip())
    )


def connector_lifecycle_status(decision: ConnectorAdmissionDecision) -> str:
    if decision.status == ConnectorAdmissionStatus.GREENLIT:
        return "pending_review"
    if decision.status == ConnectorAdmissionStatus.BLOCKED:
        return "rejected"
    return "pending"


def verification_status_for_admission(decision: ConnectorAdmissionDecision) -> str:
    if decision.status == ConnectorAdmissionStatus.GREENLIT:
        return "passed"
    if decision.status == ConnectorAdmissionStatus.BLOCKED:
        return "failed"
    return "unverified"


def connector_status_message(decision: ConnectorAdmissionDecision) -> str:
    details = decision.reasons or decision.requirements or (decision.title,)
    return " ".join(details)


def connector_review_operator_user_id() -> str:
    return (
        os.environ.get("BLOB_CONNECTOR_OPERATOR_USER_ID", "").strip()
        or os.environ.get("ASSISTANT_OPERATOR_USER_ID", "").strip()
    )


AUTOPILOT_PERMISSION_ACTIONS = frozenset({"push", "open_draft_pr"})


def normalize_autopilot_permission(action: str) -> str:
    normalized = action.strip().lower().replace("-", "_").replace(" ", "_")
    if normalized in {"draft_pr", "open_pr", "pr"}:
        return "open_draft_pr"
    return normalized


def autopilot_owner_user_id() -> str:
    return (
        os.environ.get("BLOB_AUTOPILOT_OWNER_USER_ID", "").strip()
        or os.environ.get("ASSISTANT_OPERATOR_USER_ID", "").strip()
    )


def action_requires_approval(action_name: str) -> bool:
    normalized = action_name.lower().replace("_", " ")
    write_markers = (
        "assign",
        "change",
        "comment",
        "create",
        "delete",
        "deploy",
        "insert",
        "invite",
        "merge",
        "message",
        "overwrite",
        "post",
        "publish",
        "send",
        "update",
        "write",
    )
    return any(marker in normalized for marker in write_markers)


def source_type_for_candidate(candidate: ConnectorAdmissionRequest) -> str:
    if candidate.source_type:
        return candidate.source_type

    if candidate.category.lower() == "mcp" or candidate.transport:
        return "mcp"

    docs_url = (candidate.docs_url or "").lower()
    if "mcp" in docs_url:
        return "mcp"
    if "openapi" in docs_url or "discovery" in docs_url:
        return "openapi"
    return "discovery"


def source_locator_for_candidate(candidate: ConnectorAdmissionRequest) -> str:
    if candidate.source_locator:
        return candidate.source_locator

    return candidate.docs_url or ""


def mcp_stdio_command_for_candidate(
    candidate: ConnectorAdmissionRequest,
) -> str | None:
    transport = candidate.transport or "stdio"
    if transport != "stdio":
        return None

    locator = candidate.source_locator.strip()
    if locator.startswith("http://") or locator.startswith("https://"):
        return ""
    return locator
