from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
import json
import os
import re
import sys
from threading import RLock

from server.autopilot import (
    AutopilotExecutor,
    AutopilotLoopState,
    CycleResult,
    DEFAULT_LOOP_NEXT_ACTION,
    DEFAULT_LOOP_SCOPE,
    is_affirmative,
    is_autopilot_grant_request,
    is_autopilot_grants_list_phrase,
    is_autopilot_revoke_request,
    is_autopilot_start_phrase,
    is_autopilot_stop_phrase,
    is_autopilot_summary_phrase,
    is_negative,
    read_repo_backlog,
    requested_permission_for_autopilot,
    select_autopilot_candidate,
)
from server.storage.repositories import (
    AutopilotActivityRecord,
    AutopilotActivityRepository,
    AutopilotPermissionRepository,
    ConnectorConnectionRecord,
    ConnectorDefinitionRecord,
    ConnectorRepository,
    MemoryRepository,
    PendingDeliveryRecord,
    PendingDeliveryRepository,
    ProjectNoteRecord,
    ProjectNoteRepository,
    ProjectRecord,
    ProjectRepository,
    QueuedTaskRecord,
    QueuedTaskRepository,
    ScheduledItemRecord,
    ScheduledItemRepository,
    TaskCapsuleRecord,
    TaskRepository,
    TaskRunEntryRecord,
    UserRepository,
)
from server.ui import ChoiceItem, ChoiceListBlock, FeedBlock, StatBlock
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
    ServiceResultStatus,
)

from .components import (
    ComponentDefinition,
    ComponentKind,
    ComponentRegistry,
    build_component_registry,
)
from .briefing import (
    BRIEFING_SOURCE_NAMES,
    briefing_feed,
    briefing_inputs_from_context,
    curate_briefing,
    is_briefing_request,
)
from .brain_commands import respond_to_brain_command
from .intent import analyze_intent
from .memory import (
    MemoryBook,
    MemoryItem,
    MemoryKind,
    MemoryNotesStore,
    parse_manual_memory,
)
from .personality import (
    PERSONALITY_PROMPT,
    RESPONSE_STYLE_PROMPT,
    TOOL_CALL_PROMPT,
    WORK_MODEL_PROMPT,
    compact_conversation_speech,
)
from .reflexes import (
    ConversationDirective,
    ConversationReflexState,
    asks_about_capability,
    respond_to_conversation_reflex,
)
from .session import AssistantResponse, FaceState, TerminalMessage
from .worker_commands import WorkerCommandHandler
from .schedule_intent import (
    ScheduleDraft,
    ScheduleParseError,
    banked_tasks_schedule_capture_text,
    format_absolute_time,
    format_schedule_confirmation,
    format_scheduled_item,
    is_schedule_cancel_request,
    is_banked_tasks_ping_request,
    is_schedule_capture_request,
    is_schedule_confirmation,
    is_schedule_list_request,
    is_schedule_rejection,
    parse_schedule_draft,
    schedule_capture_interrupted,
    server_local_timezone_name,
)
from .tool_calls import ToolCall, parse_tool_call, tool_call_proposal_count
from .task_queue import (
    format_queued_task,
    format_task_queue,
    is_banked_tasks_request,
    parse_banked_task_run_request,
    parse_queue_command,
    parse_task_schedule_request,
    queued_task_matches,
    split_task_payload,
    task_queue_blocks,
    task_schedule_capture_text,
)

# 20 messages = 10 exchanges of context for the model. 8 was the old value and
# the main reason Blob "forgot" anything said more than four turns ago; small
# local models still handle 20 short messages comfortably.
MAX_REASONING_HISTORY_MESSAGES = 20
EMPTY_REASONING_MARKERS = (
    "returned an empty response",
    "ollama returned an empty response",
    "model returned an empty response",
)
MAX_CACHED_REPLIES_PER_PROMPT = 4
USER_PROFILE_MEMORY_CONTENT = (
    "User profile: No stable profile details stored yet."
)
USER_PROFILE_PREFIX = "User profile:"
PROJECT_OVERVIEW_NOTE_TITLE = "Overview"
_CURRENT_PROJECT_CONTEXT = object()


@dataclass(frozen=True)
class CachedReply:
    face_state: FaceState
    caption: str
    speech: str


@dataclass(frozen=True)
class ChoiceOption:
    """One numbered option offered to the user. `command` is the canonical
    text the server routes when this option is picked."""

    label: str
    command: str
    detail: str | None = None
    status: str | None = None


@dataclass(frozen=True)
class PendingChoice:
    kind: str
    options: tuple[ChoiceOption, ...]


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
    queued_task_repository: QueuedTaskRepository | None = None
    queued_task_user_id: str | None = None
    scheduled_item_repository: ScheduledItemRepository | None = None
    pending_delivery_repository: PendingDeliveryRepository | None = None
    schedule_user_id: str | None = None
    schedule_timezone: str | None = None
    schedule_clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    user_repository: UserRepository | None = None
    project_repository: ProjectRepository | None = None
    project_note_repository: ProjectNoteRepository | None = None
    project_user_id: str | None = None
    autopilot_activity_repository: AutopilotActivityRepository | None = None
    autopilot_activity_user_id: str | None = None
    autopilot_permission_repository: AutopilotPermissionRepository | None = None
    autopilot_permission_user_id: str | None = None
    autopilot_repo_root: str = "."
    # When attached, the autopilot loop actually delegates → validates → commits
    # a chosen task through the guarded executor. When None, the loop stays in
    # packet-only mode (chooses a task and writes the handoff packet, but never
    # executes) — the safe default until a delegate is configured.
    autopilot_executor: AutopilotExecutor | None = None
    operating_mode: str = "local"
    brain_provider_selection: str = ""
    worker_command_handler: WorkerCommandHandler | None = None
    # The API composition root injects BackgroundWorkManager.start_with_progress.
    # Terminal and direct runtimes leave this unset and keep inline behavior.
    background_dispatch: Callable[..., object] | None = None
    connected_services: set[str] = field(default_factory=set)
    component_registry: ComponentRegistry = field(init=False)
    history: list[ConversationMessage] = field(default_factory=list)
    reflex_state: ConversationReflexState = field(default_factory=ConversationReflexState)
    memory_book: MemoryBook = field(default_factory=MemoryBook)
    reply_cache: dict[str, list[CachedReply]] = field(default_factory=dict)
    seen_speech_counts: dict[str, int] = field(default_factory=dict)
    pending_approvals: dict[str, ServiceRequest] = field(default_factory=dict)
    pending_approval_project_ids: dict[str, str | None] = field(default_factory=dict)
    pending_tool_approval_ids: set[str] = field(default_factory=set)
    activity_events: list[ServiceActivityEvent] = field(default_factory=list)
    current_project_id: str | None = None
    idle_nudge_count: int = 0
    pending_mcp_server_names: dict[str, str] = field(default_factory=dict)
    pending_connector_scope_name: str | None = None
    pending_connector_scope_project_id: str | None = None
    pending_connector_scope_status: str = "connected"
    pending_connector_scope_credential: str | None = None
    pending_connector_scope_connect_immediately: bool = False
    pending_connector_scope_attempts: int = 0
    pending_mcp_candidate: ConnectorAdmissionRequest | None = None
    prepared_connector_scopes: dict[str, str | None] = field(default_factory=dict)
    autopilot_loop: AutopilotLoopState = field(default_factory=AutopilotLoopState)
    _autopilot_loop_lock: RLock = field(
        default_factory=RLock,
        init=False,
        repr=False,
    )
    # The latest successful Codex answer, kept so "open a PR" can turn the
    # proposed change into a GitHub branch + pull request without re-asking.
    last_codex_answer: str = ""
    pending_schedule_draft: ScheduleDraft | None = None
    pending_task_due_id: str | None = None
    pending_banked_task_ids: tuple[str, ...] = ()
    # Server-owned destructive-action confirmation: project ids awaiting a
    # yes/no before deletion. Anything other than a clear yes cancels.
    pending_project_deletion_ids: tuple[str, ...] = ()
    # Server-owned numbered choice offered last turn (connector list, scope
    # question). A digit or exact label answer resolves to a canonical command.
    pending_choice: PendingChoice | None = None

    def __post_init__(self) -> None:
        if self.memory_repository is not None and self.memory_user_id is not None:
            self.memory_book.bind(self.memory_repository, self.memory_user_id)
        self.ensure_user_profile_memory()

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

        # A numbered-choice answer rewrites the turn into the picked option's
        # canonical command, then flows through the normal pipeline. Any other
        # input drops the offer and routes normally.
        routed_choice = self.resolve_pending_choice(command)
        if routed_choice is not None:
            text = routed_choice
            command = routed_choice.lower()

        # Destructive actions confirm before anything else can hijack the
        # yes/no. A non-answer cancels the deletion and routes normally.
        deletion_response = self.respond_to_pending_project_deletion(command)
        if deletion_response is not None:
            return self.finalize_response(
                text,
                command,
                deletion_response,
                source="server",
            )

        # A pending scope question owns scope-shaped answers ("project-1 only",
        # "project", "globally") before generic command dispatch can hijack
        # them. Everything else still routes normally and the catch-all scope
        # stage below re-asks.
        if self.is_scope_shaped_answer(command):
            connector_scope_response = self.respond_to_connector_scope_answer(
                text,
                command,
            )
            if connector_scope_response is not None:
                return self.finalize_response(
                    text,
                    command,
                    connector_scope_response,
                    source="server",
                )

        # A scope-shaped answer with no question open gets a truthful server
        # reply — never the model, which is tempted to invent the action the
        # answer sounds like it belongs to.
        if (
            self.pending_connector_scope_name is None
            and _ORPHAN_SCOPE_ANSWER_RE.match(command)
        ):
            return self.finalize_response(
                text,
                command,
                AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="No question open",
                    speech=(
                        "No scope question is open right now, so there's "
                        'nothing to apply that to. Say "connect <service>" '
                        "if you want to set one up."
                    ),
                ),
                source="server",
            )

        schedule_response = self.respond_to_schedule_intent(text, command)
        if schedule_response is not None:
            if self.pending_task_due_id is not None and schedule_capture_interrupted(text):
                self.pending_task_due_id = None
            return self.finalize_response(
                text,
                command,
                schedule_response,
                source="server-schedule",
            )

        task_due_response = self.respond_to_pending_task_due(text, command)
        if task_due_response is not None:
            return self.finalize_response(
                text,
                command,
                task_due_response,
                source="server-task-due",
            )

        banked_response = self.respond_to_banked_tasks_intent(text, command)
        if banked_response is not None:
            return self.finalize_response(
                text,
                command,
                banked_response,
                source="server-banked-tasks",
            )

        queue_response = self.respond_to_queue_intent(text)
        if queue_response is not None:
            return self.finalize_response(
                text,
                command,
                queue_response,
                source="server-queue",
            )

        component_response = self.respond_to_component_command(text, command)
        if component_response is not None:
            return self.finalize_response(
                text,
                command,
                component_response,
                source="server",
            )

        briefing_response = self.respond_to_briefing_intent(text)
        if briefing_response is not None:
            return self.finalize_response(
                text,
                command,
                briefing_response,
                source="server-briefing",
            )

        connector_scope_response = self.respond_to_connector_scope_answer(
            text,
            command,
        )
        if connector_scope_response is not None:
            return self.finalize_response(
                text,
                command,
                connector_scope_response,
                source="server",
            )

        # Meet-and-remember runs before other reflexes: capturing the name beats
        # the connect/codex captures, and asking on a first greeting beats the
        # plain greeting ladder.
        name_response = self.respond_to_name_flow(text, command)
        if name_response is not None:
            return self.finalize_response(text, command, name_response)

        autopilot_response = self.respond_to_autopilot_conversation(text, command)
        if autopilot_response is not None:
            return self.finalize_response(
                text,
                command,
                autopilot_response,
                source="server-reflex",
            )

        # Capability questions get a live answer composed from real connector
        # state instead of the model or a hardcoded script.
        if asks_about_capability(command):
            return self.finalize_response(
                text,
                command,
                self.respond_with_live_capabilities(),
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
                    *self.user_profile_context_lines(),
                    *memory_context_lines(memory_lines),
                    *time_context_lines(),
                    *task_context_lines(self.current_task()),
                    *self.current_project_context_lines(),
                ],
            )
            return self.finalize_response(
                text,
                command,
                directed_response,
                source=f"directed-model:{self.reasoning_provider.name}",
            )

        # If we asked the user for a Codex task last turn, capture this message
        # as that task before the connect/status intents below can claim it
        # (coding tasks often contain words like "connect"). Note the earlier
        # intercepts above — commands, name flow, reflexes — still run
        # first by design.
        codex_capture = self.capture_codex_prompt(text, command)
        if codex_capture is not None:
            return self.finalize_response(text, command, codex_capture)

        github_repo_capture = self.capture_github_pr_repo(text, command)
        if github_repo_capture is not None:
            return self.finalize_response(text, command, github_repo_capture)

        codex_key_health_response = self.respond_to_codex_key_health_question(
            text,
            command,
        )
        if codex_key_health_response is not None:
            return self.finalize_response(text, command, codex_key_health_response)

        connector_status_response = self.respond_to_connector_status_question(
            text,
            command,
        )
        if connector_status_response is not None:
            return self.finalize_response(text, command, connector_status_response)

        disconnect_response = self.respond_to_disconnect_intent(text, command)
        if disconnect_response is not None:
            return self.finalize_response(text, command, disconnect_response)

        connect_response = self.respond_to_connect_intent(text, command)
        if connect_response is not None:
            return self.finalize_response(text, command, connect_response)

        claude_handoff_response = self.respond_to_claude_handoff_intent(text, command)
        if claude_handoff_response is not None:
            return self.finalize_response(text, command, claude_handoff_response)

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
                            *self.user_profile_context_lines(),
                            *memory_context_lines(memory_lines),
                            *self.identity_context_lines(),
                            *time_context_lines(),
                            *task_context_lines(self.current_task()),
                            *self.current_project_context_lines(),
                            "The server owns connector execution and approval policy.",
                            *self.connector_grounding_lines(),
                            *self.project_grounding_lines(),
                            *self.callable_tool_grounding_lines(),
                            TOOL_CALL_PROMPT,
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
        model_speech, tool_call = parse_tool_call(model_response.speech)
        if tool_call_proposal_count(model_response.speech) > 1:
            return self.finalize_response(
                text,
                command,
                AssistantResponse(
                    face_state=FaceState.CONCERNED,
                    caption="One tool at a time",
                    speech=(
                        "One thing at a time. I refused both tool calls, so nothing ran."
                    ),
                ),
                source=f"model-tool-refused:{self.reasoning_provider.name}",
            )
        if tool_call is not None:
            return self.finalize_response(
                text,
                command,
                self.respond_to_tool_call(tool_call),
                source=f"model-tool:{self.reasoning_provider.name}",
            )
        speech = guard_product_boundary_speech(
            guard_generic_dead_end_speech(
                guard_unsupported_tool_claim(
                    compact_conversation_speech(model_speech)
                ),
                user_text=text,
                history=self.history,
            ),
            user_text=text,
        )
        speech = self.guard_casual_connector_name_drop(speech, command)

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

    def respond_to_schedule_intent(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if self.pending_schedule_draft is not None:
            if is_schedule_confirmation(command):
                draft = self.pending_schedule_draft
                self.pending_schedule_draft = None
                if self.scheduled_item_repository is None or self.schedule_user_id is None:
                    return self._schedule_storage_unavailable()
                item = self.scheduled_item_repository.create(
                    user_id=self.schedule_user_id,
                    project_id=draft.project_id,
                    kind="scheduled_task" if draft.task_id else draft.kind,
                    spec_text=draft.spec_text,
                    schedule=draft.schedule,
                    timezone=draft.timezone,
                    next_fire_at=draft.next_fire_at,
                    action=(
                        {"type": "task_due", "task_id": draft.task_id}
                        if draft.task_id
                        else (
                            {"type": "banked_tasks"}
                            if draft.action_type == "banked_tasks"
                            else (
                                {"type": "briefing"}
                                if is_briefing_request(draft.action_text)
                                else {"type": "speak", "text": draft.action_text}
                            )
                        )
                    ),
                )
                if draft.task_id:
                    if (
                        self.queued_task_repository is None
                        or self.queued_task_user_id is None
                        or self.queued_task_repository.mark_scheduled(
                            user_id=self.queued_task_user_id,
                            task_id=draft.task_id,
                            scheduled_item_id=item.id,
                        )
                        is None
                    ):
                        self.scheduled_item_repository.cancel(
                            user_id=self.schedule_user_id,
                            item_id=item.id,
                        )
                        return AssistantResponse(
                            face_state=FaceState.CONCERNED,
                            caption="Task not scheduled",
                            speech=(
                                "That queue row changed before I could link the clock. "
                                "I cancelled the schedule, so nothing will fire."
                            ),
                        )
                return AssistantResponse(
                    face_state=FaceState.DONE,
                    caption="Scheduled",
                    speech="Locked in. Tiny clock acquired; no forms survived.",
                    content=format_scheduled_item(item),
                )
            if is_schedule_rejection(command):
                self.pending_schedule_draft = None
                return AssistantResponse(
                    face_state=FaceState.IDLE,
                    caption="Not scheduled",
                    speech="Nope. Draft dropped. Nothing will fire.",
                )
            if schedule_capture_interrupted(command):
                self.pending_schedule_draft = None
                return None
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Confirm schedule",
                speech="Need a yes or no on that resolved time before I write it.",
                content=format_schedule_confirmation(self.pending_schedule_draft),
            )

        if is_schedule_list_request(command):
            if self.scheduled_item_repository is None or self.schedule_user_id is None:
                return self._schedule_storage_unavailable()
            items = self.scheduled_item_repository.list_for_user(self.schedule_user_id)
            if not items:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Schedule",
                    speech="Nothing ticking in the pile right now.",
                )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Schedule",
                speech="Found the clocks. Suspicious little things —",
                content="\n".join(
                    f"{index}. {format_scheduled_item(item)}"
                    for index, item in enumerate(items, start=1)
                ),
            )

        if is_schedule_cancel_request(command):
            if self.scheduled_item_repository is None or self.schedule_user_id is None:
                return self._schedule_storage_unavailable()
            items = self.scheduled_item_repository.list_for_user(self.schedule_user_id)
            matches = schedule_cancel_matches(command, items)
            if not matches:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Schedule",
                    speech=(
                        "I couldn't match that to an active reminder. "
                        "Ask what's scheduled and point at one."
                    ),
                )
            if len(matches) > 1:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Which one?",
                    speech=(
                        "More than one clock matches. Tell me the reminder text "
                        "or exact time."
                    ),
                    content="\n".join(format_scheduled_item(item) for item in matches),
                )
            cancelled = self.scheduled_item_repository.cancel(
                user_id=self.schedule_user_id,
                item_id=matches[0].id,
            )
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Cancelled",
                speech="Clock disarmed. It won't fire.",
                content=format_scheduled_item(cancelled or matches[0]),
            )

        task_schedule = parse_task_schedule_request(text)
        if task_schedule is not None:
            if self.queued_task_repository is None or self.queued_task_user_id is None:
                return self._queue_storage_unavailable()
            reference, when = task_schedule
            tasks = self.queued_task_repository.list_for_user(
                self.queued_task_user_id,
            )
            matches = queued_task_matches(reference, tasks)
            if not matches:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Task schedule",
                    speech="I couldn't match that to an active queued task. Nothing was scheduled.",
                    content=format_task_queue(tasks),
                    blocks=task_queue_blocks(tasks),
                )
            if len(matches) > 1:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Which task?",
                    speech="More than one queued task matches. Use its queue number or full title.",
                    content=format_task_queue(matches),
                    blocks=task_queue_blocks(matches, title="Matching tasks"),
                )
            task = matches[0]
            if task.status == "scheduled":
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Task already scheduled",
                    speech=f'Task {tasks.index(task) + 1} already has a clock. Nothing changed.',
                    content=format_queued_task(task),
                    blocks=task_queue_blocks([task], title="Already scheduled"),
                )
            timezone_name = self.schedule_timezone or server_local_timezone_name()
            try:
                draft = parse_schedule_draft(
                    task_schedule_capture_text(task.title, when),
                    now=self.schedule_clock(),
                    timezone_name=timezone_name,
                )
            except ScheduleParseError as exc:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Need a time",
                    speech=str(exc),
                )
            if self.scheduled_item_repository is None or self.schedule_user_id is None:
                return self._schedule_storage_unavailable()
            self.pending_schedule_draft = replace(
                draft,
                kind="scheduled_task",
                spec_text=text.strip(),
                action_text=task.title,
                task_id=task.id,
                project_id=task.project_id,
            )
            return AssistantResponse(
                face_state=FaceState.WAITING_FOR_APPROVAL,
                caption="Confirm task schedule",
                speech="I resolved the due time. Check it before I attach the clock.",
                content=format_schedule_confirmation(self.pending_schedule_draft),
                blocks=task_queue_blocks([task], title="Task to schedule"),
            )

        banked_ping = is_banked_tasks_ping_request(text)
        if not banked_ping and not is_schedule_capture_request(command):
            return None

        timezone_name = self.schedule_timezone or server_local_timezone_name()
        try:
            draft = parse_schedule_draft(
                banked_tasks_schedule_capture_text(text) if banked_ping else text,
                now=self.schedule_clock(),
                timezone_name=timezone_name,
            )
        except ScheduleParseError as exc:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Need a time",
                speech=str(exc),
            )
        if self.scheduled_item_repository is None or self.schedule_user_id is None:
            return self._schedule_storage_unavailable()
        project = self.current_project()
        self.pending_schedule_draft = replace(
            draft,
            spec_text=text.strip(),
            action_text="banked tasks" if banked_ping else draft.action_text,
            action_type="banked_tasks" if banked_ping else "",
            project_id=project.id if project is not None else None,
        )
        return AssistantResponse(
            face_state=FaceState.WAITING_FOR_APPROVAL,
            caption="Confirm schedule",
            speech="I resolved the clock. Check it before I let the tiny tyrant loose.",
            content=format_schedule_confirmation(self.pending_schedule_draft),
        )

    def _schedule_storage_unavailable(self) -> AssistantResponse:
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Schedule unavailable",
            speech=(
                "Schedule storage is not attached, so I can't promise a reminder. "
                "Nothing was saved."
            ),
        )

    def respond_to_queue_intent(self, text: str) -> AssistantResponse | None:
        parsed = parse_queue_command(text)
        if parsed is None:
            return None
        if self.queued_task_repository is None or self.queued_task_user_id is None:
            return self._queue_storage_unavailable()

        action, payload = parsed
        if action == "add":
            title, detail = split_task_payload(payload)
            if not title:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Task queue",
                    speech="Give the queued task a title. I did not save an empty row.",
                )
            project = self.current_project()
            task = self.queued_task_repository.create(
                user_id=self.queued_task_user_id,
                project_id=project.id if project is not None else None,
                title=title,
                detail=detail,
            )
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Task queued",
                speech="Queued. One more useful thing in the pile.",
                content=format_queued_task(task),
                blocks=task_queue_blocks([task]),
                current_project=project.name if project is not None else None,
            )

        tasks = self.queued_task_repository.list_for_user(self.queued_task_user_id)
        if action == "list":
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Task queue",
                speech=(
                    "The queue is empty. Suspiciously tidy."
                    if not tasks
                    else "Here's the queue. I kept the order instead of rummaging."
                ),
                content=format_task_queue(tasks),
                blocks=task_queue_blocks(tasks),
            )

        matches = queued_task_matches(payload, tasks)
        if not matches:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Task queue",
                speech="I couldn't match that to an active queued task. Nothing changed.",
                content=format_task_queue(tasks),
                blocks=task_queue_blocks(tasks),
            )
        if len(matches) > 1:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Which task?",
                speech="More than one queued task matches. Use its queue number or full title.",
                content=format_task_queue(matches),
                blocks=task_queue_blocks(matches, title="Matching tasks"),
            )

        task = matches[0]
        schedule_cancelled = False
        if task.scheduled_item_id and self.scheduled_item_repository is not None:
            schedule_cancelled = self.scheduled_item_repository.cancel(
                user_id=self.queued_task_user_id,
                item_id=task.scheduled_item_id,
            ) is not None
        if action == "complete":
            changed = self.queued_task_repository.complete(
                user_id=self.queued_task_user_id,
                task_id=task.id,
            )
            caption = "Task completed"
            speech = (
                "Marked done. Its clock is disarmed too."
                if schedule_cancelled
                else "Marked done. No future queue work will run from this row."
            )
        else:
            changed = self.queued_task_repository.cancel(
                user_id=self.queued_task_user_id,
                task_id=task.id,
            )
            caption = "Task cancelled"
            speech = (
                "Cancelled, including its clock. The row stays as a receipt."
                if schedule_cancelled
                else "Cancelled. The queue row stays as a receipt, but it will not run."
            )
        if changed is None:
            current = self.queued_task_repository.get_for_user(
                self.queued_task_user_id,
                task.id,
            )
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Task changed",
                speech="That queue row changed before I could update it. I did not claim success.",
                content=format_queued_task(current) if current is not None else None,
                blocks=(
                    task_queue_blocks([current], title="Current task")
                    if current is not None
                    else task_queue_blocks([], title="Current task")
                ),
            )
        return AssistantResponse(
            face_state=FaceState.DONE,
            caption=caption,
            speech=speech,
            content=format_queued_task(changed),
            blocks=task_queue_blocks([changed], title="Changed task"),
        )

    def _queue_storage_unavailable(self) -> AssistantResponse:
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Task queue unavailable",
            speech="Task queue storage is not attached, so nothing was saved.",
        )

    def respond_to_idle_nudge(self) -> AssistantResponse:
        self.idle_nudge_count += 1
        intent_lines = [
            *self.user_profile_context_lines(),
            *self.identity_context_lines(),
            *time_context_lines(),
            *task_context_lines(self.current_task()),
            *self.current_project_context_lines(),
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

    def respond_to_scheduled_delivery(
        self,
        delivery: PendingDeliveryRecord,
        *,
        delivered_at: datetime,
    ) -> AssistantResponse:
        if delivered_at.tzinfo is None:
            raise ValueError("Scheduled delivery needs an aware clock.")
        payload = delivery.payload
        scheduled_for = datetime.fromisoformat(
            delivery.scheduled_for.replace("Z", "+00:00")
        )
        timezone_name = str(payload.get("timezone") or "UTC")
        scheduled_label = format_absolute_time(scheduled_for, timezone_name)
        lateness = scheduled_delivery_lateness(scheduled_for, delivered_at)
        outcome = str(payload.get("outcome") or "failed")
        action = payload.get("action")
        action_type = str(action.get("type") if isinstance(action, dict) else "")
        reminder_text = str(
            action.get("text") if isinstance(action, dict) else ""
        ).strip()
        if not reminder_text:
            reminder_text = str(payload.get("spec_text") or "scheduled item").strip()

        if outcome == "missed":
            response = AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Missed reminder",
                speech=(
                    f"I missed this one. It was set for {scheduled_label}; "
                    f"you're seeing it {lateness}. I did not pretend it fired."
                ),
                content=reminder_text,
            )
        elif outcome == "failed":
            error = str(payload.get("error") or delivery.last_error or "unknown failure")
            response = AssistantResponse(
                face_state=FaceState.ERROR,
                caption="Scheduled work failed",
                speech=(
                    f"That scheduled thing hit a wall. It was due {scheduled_label}; "
                    f"this notice is {lateness}. Nothing ran."
                ),
                content=f"{reminder_text}\nFailure: {error}",
            )
        elif (
            isinstance(action, dict)
            and action_type in {"briefing", "task_due", "banked_tasks"}
            and isinstance(payload.get("prepared_response"), dict)
        ):
            if action_type == "task_due":
                task_id = str(action.get("task_id") or "").strip()
                released = None
                if (
                    task_id
                    and self.queued_task_repository is not None
                    and self.queued_task_user_id is not None
                ):
                    released = self.queued_task_repository.release_due_schedule(
                        user_id=self.queued_task_user_id,
                        task_id=task_id,
                        scheduled_item_id=delivery.scheduled_item_id,
                    )
                self.pending_task_due_id = task_id if released is not None else None
            elif action_type == "banked_tasks":
                raw_ids = payload.get("banked_task_ids")
                self.pending_banked_task_ids = (
                    tuple(str(task_id) for task_id in raw_ids if str(task_id).strip())
                    if isinstance(raw_ids, list)
                    else ()
                )
            prepared = payload["prepared_response"]
            raw_blocks = prepared.get("blocks")
            blocks = (
                tuple(dict(block) for block in raw_blocks if isinstance(block, dict))
                if isinstance(raw_blocks, list)
                else None
            )
            try:
                face_state = FaceState(str(prepared.get("face_state") or "focused"))
            except ValueError:
                face_state = FaceState.FOCUSED
            base_speech = str(prepared.get("speech") or "Scheduled item prepared.").strip()
            response = AssistantResponse(
                face_state=face_state,
                caption=str(prepared.get("caption") or "Briefing"),
                speech=f"{base_speech.rstrip('.')} — delivered {lateness}.",
                content=(
                    str(prepared["content"])
                    if prepared.get("content") is not None
                    else None
                ),
                blocks=blocks,
                current_project=(
                    str(prepared["current_project"])
                    if prepared.get("current_project") is not None
                    else None
                ),
            )
        else:
            response = AssistantResponse(
                face_state=FaceState.SPEAKING,
                caption="Reminder",
                speech=f"Reminder, {lateness}: {reminder_text}",
                content=f"Scheduled for {scheduled_label}",
            )
        return self.finalize_proactive_response(
            response,
            source="server-schedule-delivery",
            inherit_current_project=False,
        )

    def respond_to_pending_task_due(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        task_id = self.pending_task_due_id
        if task_id is None:
            return None
        if (
            self.pending_banked_task_ids
            and parse_banked_task_run_request(text) is not None
        ):
            self.pending_task_due_id = None
            return None
        if schedule_capture_interrupted(text):
            self.pending_task_due_id = None
            return None
        if command.strip(".! ") in {"yes", "yep", "yeah", "sure", "start it", "run it", "do it", "please do"}:
            self.pending_task_due_id = None
            return self._dispatch_queued_task(task_id)
        if is_schedule_rejection(command):
            self.pending_task_due_id = None
            task = self._queued_task(task_id)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Task left queued",
                speech="Okay. I left it queued and sent nothing.",
                content=format_queued_task(task) if task is not None else None,
                blocks=(
                    task_queue_blocks([task], title="Still queued")
                    if task is not None
                    else None
                ),
            )
        task = self._queued_task(task_id)
        return AssistantResponse(
            face_state=FaceState.WAITING_FOR_APPROVAL,
            caption="Start due task?",
            speech="Need a yes or no before I hand that due task to Codex.",
            content=format_queued_task(task) if task is not None else None,
            blocks=(task_queue_blocks([task], title="Due task") if task is not None else None),
        )

    def _queued_task(self, task_id: str) -> QueuedTaskRecord | None:
        if self.queued_task_repository is None or self.queued_task_user_id is None:
            return None
        return self.queued_task_repository.get_for_user(
            self.queued_task_user_id,
            task_id,
        )

    def _dispatch_queued_task(self, task_id: str) -> AssistantResponse:
        task = self._queued_task(task_id)
        if task is None or task.status not in {"queued", "scheduled"}:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Task unavailable",
                speech="That queue row changed, so I sent nothing.",
            )
        prompt = task.title
        if task.detail:
            prompt = f"{prompt}\nDetails: {task.detail}"
        delegated = f"ask codex to {prompt}"
        response = self.respond_to_codex_intent(
            delegated,
            delegated.lower(),
            project_id=task.project_id,
            include_current_task=False,
        )
        if response is None:  # pragma: no cover - fixed prefix is a Codex intent
            return AssistantResponse(
                face_state=FaceState.ERROR,
                caption="Task dispatch failed",
                speech="I could not route that queued task, so nothing ran.",
            )
        return response

    def respond_to_briefing_intent(self, text: str) -> AssistantResponse | None:
        if not is_briefing_request(text):
            return None
        return self.build_briefing_response()

    def banked_tasks(self) -> list[QueuedTaskRecord]:
        if self.queued_task_repository is None or self.queued_task_user_id is None:
            return []
        return self.queued_task_repository.list_for_user(self.queued_task_user_id)

    def build_banked_tasks_response(
        self,
        *,
        tasks: list[QueuedTaskRecord] | None = None,
        scheduled: bool = False,
        remember: bool = True,
    ) -> AssistantResponse:
        rows = self.banked_tasks() if tasks is None else tasks
        if remember:
            self.pending_banked_task_ids = tuple(task.id for task in rows)
        return AssistantResponse(
            face_state=FaceState.WAITING_FOR_APPROVAL if rows else FaceState.FOCUSED,
            caption="Banked tasks",
            speech=(
                "Tokens should be back. Say yes to run task 1, or run task N "
                "to pick another."
                if scheduled and rows
                else "Here are the banked tasks. Say yes to run task 1, or run "
                "task N to pick another."
                if rows
                else "Nothing is banked right now. The pile is weirdly quiet."
            ),
            content=format_task_queue(rows),
            blocks=task_queue_blocks(rows, title="Banked tasks"),
        )

    def respond_to_banked_tasks_intent(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if is_banked_tasks_request(text):
            return self.build_banked_tasks_response()
        if not self.pending_banked_task_ids:
            return None

        selected_index = parse_banked_task_run_request(text)
        stripped = command.strip(".! ")
        if selected_index is None and stripped in {
            "yes", "yep", "yeah", "sure", "start it", "run it", "do it", "please do"
        }:
            selected_index = 1
        if selected_index is not None:
            task_ids = self.pending_banked_task_ids
            self.pending_banked_task_ids = ()
            if not 1 <= selected_index <= len(task_ids):
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Banked task missing",
                    speech="That number was not in the banked list. Nothing ran.",
                )
            self.pending_task_due_id = task_ids[selected_index - 1]
            task_id = self.pending_task_due_id
            self.pending_task_due_id = None
            return self._dispatch_queued_task(task_id)
        if is_schedule_rejection(command):
            self.pending_banked_task_ids = ()
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Banked tasks left alone",
                speech="Okay. I left the banked tasks where they were and sent nothing.",
            )
        return None

    def build_briefing_response(
        self,
        *,
        project_id: str | None = None,
        use_current_project: bool = True,
    ) -> AssistantResponse:
        project = self.current_project() if use_current_project else None
        if not use_current_project and project_id is not None:
            if self.project_repository is None or self.project_user_id is None:
                raise ValueError("scheduled project target storage is unavailable")
            project = self.project_repository.get(project_id)
            if project is None or project.user_id != self.project_user_id:
                raise ValueError("scheduled project target is unavailable")
        context_project_id = project.id if project is not None else None
        effective_connected = self.current_connected_services(context_project_id)
        if project is None:
            profile = self.ensure_user_profile_memory()
            context = profile.content if profile is not None else ""
            eligible = set(effective_connected)
            title = "Briefing"
        else:
            overview = self.project_overview_note(project)
            context = overview.body if overview is not None else ""
            project_sources = set(self.project_connector_names(project.id))
            eligible = project_sources.intersection(
                effective_connected.union(ConnectorPolicyGate.internal_services)
            )
            title = f"{project.name} briefing"

        inputs = briefing_inputs_from_context(context)
        if project is None and inputs.location:
            eligible.add("weather")
        eligible.intersection_update(BRIEFING_SOURCE_NAMES)

        weather: dict[str, object] | None = None
        calendar_events: list[dict[str, object]] = []
        news_items: list[dict[str, object]] = []
        calendar_was_empty = False
        rss_was_empty = False
        attempted = False

        if "weather" in eligible and inputs.location:
            attempted = True
            execution = self.execute_connector(
                ServiceRequest(
                    service_name="weather",
                    action_name="current",
                    parameters={"location": inputs.location},
                ),
                project_id=context_project_id,
            )
            if execution.result is not None and execution.result.ok:
                weather = dict(execution.result.data)

        if "calendar" in eligible:
            attempted = True
            execution = self.execute_connector(
                ServiceRequest(
                    service_name="calendar",
                    action_name="list_events",
                    parameters={"max_results": 8},
                ),
                project_id=context_project_id,
            )
            if execution.result is not None and execution.result.ok:
                raw_events = execution.result.data.get("events")
                calendar_events = (
                    [
                        dict(event)
                        for event in raw_events
                        if isinstance(event, dict)
                    ]
                    if isinstance(raw_events, list)
                    else []
                )
                calendar_was_empty = not calendar_events

        if "rss" in eligible and inputs.feed_urls:
            attempted = True
            rss_succeeded = False
            for url in inputs.feed_urls:
                execution = self.execute_connector(
                    ServiceRequest(
                        service_name="rss",
                        action_name="read_feed",
                        parameters={"url": url, "limit": 8},
                    ),
                    project_id=context_project_id,
                )
                if execution.result is None or not execution.result.ok:
                    continue
                rss_succeeded = True
                raw_items = execution.result.data.get("items")
                if isinstance(raw_items, list):
                    news_items.extend(
                        dict(item) for item in raw_items if isinstance(item, dict)
                    )
            rss_was_empty = rss_succeeded and not news_items

        has_source_result = bool(
            weather or calendar_events or calendar_was_empty or news_items or rss_was_empty
        )
        if not has_source_result:
            if attempted:
                speech = (
                    "The wired sources returned nothing usable, so I left the page "
                    "blank instead of making up breakfast facts."
                )
            elif (
                ("weather" in eligible and not inputs.location)
                or ("rss" in eligible and not inputs.feed_urls)
            ):
                speech = (
                    "A briefing source is connected but still needs its location or "
                    "feed; give me that detail and I'll wire the pile up."
                )
            else:
                speech = (
                    "Nothing is wired into this briefing yet; connect a source and "
                    "I'll sort the pile."
                )
            return AssistantResponse(
                face_state=FaceState.CONCERNED if attempted else FaceState.FOCUSED,
                caption=title,
                speech=speech,
                current_project=project.name if project is not None else None,
            )

        curation = curate_briefing(
            self.reasoning_provider,
            weather=weather,
            calendar_events=calendar_events,
            news_items=news_items,
        )
        feed = briefing_feed(
            title=title,
            weather=weather,
            calendar_events=calendar_events,
            news_items=news_items,
            curation=curation,
            calendar_was_empty=calendar_was_empty,
            rss_was_empty=rss_was_empty,
        )
        if feed is None:  # defensive: successful source results should make a block
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption=title,
                speech="The sources came back oddly empty, so I did not invent a pile.",
                current_project=project.name if project is not None else None,
            )
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption=title,
            speech="I sorted the useful bits into one small pile; my nap has been invoiced.",
            blocks=(feed.as_dict(),),
            current_project=project.name if project is not None else None,
        )

    def build_task_due_response(self, task_id: str) -> AssistantResponse:
        if self.queued_task_repository is None or self.queued_task_user_id is None:
            return self._queue_storage_unavailable()
        task = self.queued_task_repository.get_for_user(
            self.queued_task_user_id,
            task_id,
        )
        if task is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Scheduled task unavailable",
                speech="That scheduled queue row is gone. Nothing ran.",
            )

        project_name: str | None = None
        if task.project_id and self.project_repository is not None:
            project = self.project_repository.get(task.project_id)
            if project is not None and project.user_id == task.user_id:
                project_name = project.name
        if task.status not in {"queued", "scheduled"}:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Scheduled task changed",
                speech=f'Task "{task.title}" is already {task.status}. Nothing ran.',
                content=format_queued_task(task),
                blocks=task_queue_blocks([task], title="Due task"),
                current_project=project_name,
            )
        return AssistantResponse(
            face_state=FaceState.WAITING_FOR_APPROVAL,
            caption="Task due",
            speech=f'Task "{task.title}" is due — want me to start it?',
            content=format_queued_task(task),
            blocks=task_queue_blocks([task], title="Due task"),
            current_project=project_name,
        )

    def identity_context_lines(self) -> list[str]:
        name = self.memory_book.recall_name()
        if not name:
            return []
        return [
            f"The user's name is {name}. Use it naturally when it fits, not every line."
        ]

    def user_profile_memory(self) -> MemoryItem | None:
        profiles = [
            item
            for item in self.memory_book.items
            if item.kind == MemoryKind.PROFILE
        ]
        if not profiles:
            return None
        for duplicate in profiles[1:]:
            self.memory_book.forget(duplicate.id)
        return profiles[0]

    def ensure_user_profile_memory(self) -> MemoryItem | None:
        existing = self.user_profile_memory()
        if existing is not None:
            return existing
        return self.memory_book.remember(
            MemoryKind.PROFILE,
            USER_PROFILE_MEMORY_CONTENT,
            source="server",
        )

    def update_user_profile_memory(
        self,
        content: str,
        *,
        source: str = "user",
    ) -> MemoryItem | None:
        cleaned = normalize_user_profile_memory(content)
        for item in list(self.memory_book.items):
            if item.kind == MemoryKind.PROFILE:
                self.memory_book.forget(item.id)
        return self.memory_book.remember(
            MemoryKind.PROFILE,
            cleaned,
            source=source,
        )

    def user_profile_context_lines(self) -> list[str]:
        profile = self.ensure_user_profile_memory()
        if profile is None:
            return ["Server global user profile memory: unavailable."]

        return [
            "Server global user profile memory:",
            f"- {profile.content}",
        ]

    def respond_to_name_flow(self, text: str, command: str) -> AssistantResponse | None:
        """Ask for the user's name on first meeting, then remember it.

        Capture (`awaiting_name`) runs before other reflexes so a one-word name
        like "yes" or "connect" is not misread as an action.
        """
        state = self.reflex_state

        if state.awaiting_name:
            # A real question beats the name ritual: cancel the capture and let
            # the pipeline answer instead of eating the question as "no name".
            if _interrupts_name_capture(command):
                state.awaiting_name = False
                return None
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
        self.remember_exchange(
            user_text,
            fresh_response.speech,
            shown_content=fresh_response.content,
        )
        self.memory_book.capture_from_exchange(user_text, fresh_response.speech)
        self.cache_reply(user_text, command, fresh_response)
        return fresh_response

    def finalize_proactive_response(
        self,
        response: AssistantResponse,
        *,
        source: str,
        inherit_current_project: bool = True,
    ) -> AssistantResponse:
        fresh_response = self.avoid_exact_repeat("", response)
        if fresh_response.response_source != source:
            fresh_response = replace(fresh_response, response_source=source)
        if inherit_current_project and fresh_response.current_project is None:
            current_project = self.current_project()
            if current_project is not None:
                fresh_response = replace(
                    fresh_response,
                    current_project=current_project.name,
                )
        self.history.append(
            ConversationMessage(
                role=MessageRole.ASSISTANT,
                content=history_message_with_content(
                    fresh_response.speech,
                    fresh_response.content,
                ),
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

    def remember_exchange(
        self,
        user_text: str,
        assistant_speech: str,
        shown_content: str | None = None,
    ) -> None:
        self.history.append(ConversationMessage(role=MessageRole.USER, content=user_text))
        self.history.append(
            ConversationMessage(
                role=MessageRole.ASSISTANT,
                content=history_message_with_content(assistant_speech, shown_content),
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
            f"Operating mode: {self.operating_mode}. "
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
        brain_response = respond_to_brain_command(
            command,
            reasoning_provider=self.reasoning_provider,
            configured_selection=self.brain_provider_selection,
        )
        if brain_response is not None:
            return brain_response

        if self.worker_command_handler is not None:
            worker_approval = self.worker_command_handler.respond_to_approval(
                text,
                command,
            )
            if worker_approval is not None:
                return worker_approval
            worker_response = self.worker_command_handler.respond(text, command)
            if worker_response is not None:
                return worker_response

        if is_frustrated_or_hostile(command):
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Rough edge",
                speech=(
                    "Yeah. That was pamphlet-brain. I need sharper ears and "
                    "fewer form letters."
                ),
            )

        time_response = respond_to_time_question(command)
        if time_response is not None:
            return time_response

        if command.strip().rstrip("?.!").strip() in _CONNECTOR_INVENTORY_PHRASES:
            return self.respond_with_connector_status()

        memory_search_query = parse_memory_search_command(text, command)
        if memory_search_query is not None:
            matches = [
                item.brief_line()
                for item in self.memory_book.search(memory_search_query)
            ]
            if not matches:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Memory",
                    speech=format_memory_lines(matches),
                )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Memory",
                speech="Dug these out of the pile —",
                content=format_memory_lines(matches),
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
            summary_lines = self.memory_book.summary_lines()
            if not summary_lines:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Memory",
                    speech=format_memory_lines(summary_lines),
                )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Memory",
                speech="Here's what I'm keeping —",
                content=format_memory_lines(summary_lines),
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
            if kind == MemoryKind.PROFILE:
                item = self.update_user_profile_memory(content, source="user")
            else:
                item = self.memory_book.remember(kind, content, source="user")
            if item is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Memory",
                    speech='Use "remember preference: ..." or "remember note: ...".',
                )
            speech = format_stored_memory(item.kind.value, item.content)
            if memory_needs_no_reminder_notice(
                item.kind.value,
                item.content,
            ):
                speech = f"{speech} This is a note, not a scheduled reminder."
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Memory",
                speech=speech,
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
                speech="Everything on the shelf —",
                content=format_component_list(self.component_definitions()),
            )

        if command in {
            "/connectors",
            "/connector list",
            "/list connectors",
            "connectors",
            "list connectors",
            "list my connectors",
            "show connectors",
            "show me the connectors",
            "my connectors",
            "what connectors do i have",
        }:
            return self.respond_with_connector_choices(
                speech="The hoard, numbered. Pick one by number or name.",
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
            choice = connector_scope_choice(command)
            project = self.current_project()
            if choice == "project" and project is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Connector scope",
                    speech="No current project. Enter one first, or connect it globally.",
                )
            if project is not None and choice is None:
                return self.ask_connector_scope(
                    connector_connect_name,
                    raw_credential=raw_credential,
                    connect_immediately=True,
                )
            return self.respond_to_connector_connection_change(
                connector_connect_name,
                status="connected",
                raw_credential=raw_credential,
                project_id=project.id if choice == "project" else None,
            )

        connector_disconnect_name = parse_connector_connection_command(
            command,
            prefixes=("/disconnect connector ", "/remove connector "),
        )
        if connector_disconnect_name is not None:
            choice = connector_scope_choice(command)
            project = self.current_project()
            if choice == "project" and project is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Connector scope",
                    speech="No current project. Enter one first, or disconnect it globally.",
                )
            if project is not None and choice is None:
                return self.ask_connector_scope(
                    connector_disconnect_name,
                    status="not_connected",
                    connect_immediately=True,
                )
            return self.respond_to_connector_connection_change(
                connector_disconnect_name,
                status="not_connected",
                project_id=project.id if choice == "project" else None,
            )

        scope_stripped_command = remove_connector_scope_phrases(command)
        if scope_stripped_command in {
            "connect mcp",
            "connect an mcp server",
            "add mcp",
            "add mcp server",
            "add an mcp server",
        }:
            choice = connector_scope_choice(command)
            project = self.current_project()
            if project is not None and choice is None:
                return self.ask_connector_scope("mcp")
            if choice == "project" and project is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="MCP scope",
                    speech="No current project. Enter one first, or add it globally.",
                )
            return self.respond_with_mcp_connect_prompt(
                project_id=project.id if choice == "project" else None,
            )

        mcp_admission_prefixes = (
            "connect mcp ",
            "check mcp ",
            "greenlight mcp ",
            "evaluate mcp ",
        )
        for prefix in mcp_admission_prefixes:
            if command.startswith(prefix):
                raw_candidate = remove_connector_scope_phrases(
                    text[len(prefix) :].strip()
                )
                candidate = parse_mcp_candidate(raw_candidate)
                choice = connector_scope_choice(command)
                project = self.current_project()
                if project is not None and choice is None:
                    return self.ask_connector_scope(
                        "mcp",
                        mcp_candidate=candidate,
                    )
                if choice == "project" and project is None:
                    return AssistantResponse(
                        face_state=FaceState.CONFUSED,
                        caption="MCP scope",
                        speech="No current project. Enter one first, or add it globally.",
                    )
                _, admission_response = self.admit_mcp_candidate(
                    candidate,
                    project_id=project.id if choice == "project" else None,
                )
                return admission_response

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

        project_command = parse_project_command(
            text,
            command,
            known_projects=self._known_project_names(),
        )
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
            if current is None:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Task",
                    speech=self.format_current_task(None),
                )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Task",
                speech="Here's the task on the bench —",
                content=self.format_current_task(current),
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
                speech="Task pinned. I'm holding it —",
                content="\n".join(lines),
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
                speech="Packet's ready. Hand it to the worker —",
                content=format_task_packet(current, entries, agent=payload),
            )

        return AssistantResponse(
            face_state=FaceState.CONFUSED,
            caption="Task",
            speech=task_command_help(),
        )

    def resolve_pending_choice(self, command: str) -> str | None:
        pending = self.pending_choice
        if pending is None:
            return None
        self.pending_choice = None
        index = parse_choice_index(command)
        if index is not None and 1 <= index <= len(pending.options):
            return pending.options[index - 1].command
        normalized = " ".join(command.strip().rstrip("?.!").split())
        for option in pending.options:
            if normalized == option.label.lower():
                return option.command
        return None

    def offer_choice(
        self,
        response: AssistantResponse,
        *,
        kind: str,
        options: tuple[ChoiceOption, ...],
        title: str,
    ) -> AssistantResponse:
        """Attach a numbered choice list to a response and arm the pending
        choice so the next turn can answer with a number or option label."""
        self.pending_choice = PendingChoice(kind=kind, options=options)
        numbered = "\n".join(
            f"{index}. {option.label}"
            + (f" — {option.detail}" if option.detail else "")
            for index, option in enumerate(options, start=1)
        )
        content = f"{response.content}\n{numbered}" if response.content else numbered
        block = ChoiceListBlock(
            title=title,
            items=tuple(
                ChoiceItem(
                    id=str(index),
                    label=option.label,
                    detail=option.detail,
                    status=option.status,
                )
                for index, option in enumerate(options, start=1)
            ),
        )
        blocks = (*(response.blocks or ()), block.as_dict())
        return replace(response, content=content, blocks=blocks)

    def respond_to_pending_project_deletion(
        self,
        command: str,
    ) -> AssistantResponse | None:
        pending_ids = self.pending_project_deletion_ids
        if not pending_ids:
            return None
        self.pending_project_deletion_ids = ()
        if is_affirmative(command):
            return self.delete_projects_response(pending_ids)
        if is_negative(command):
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Deletion cancelled",
                speech="Okay. Nothing deleted — the pile stays as it was.",
            )
        # Anything else silently cancels the deletion and routes normally.
        return None

    def delete_projects_response(
        self,
        project_ids: tuple[str, ...],
    ) -> AssistantResponse:
        if self.project_repository is None or self.project_user_id is None:
            return _no_project_storage_response()
        deleted_names: list[str] = []
        for project_id in project_ids:
            project = self.project_repository.get(project_id)
            if project is None or project.status != "active":
                continue
            self.project_repository.set_status(project_id, "deleted")
            deleted_names.append(project.name)
            if self.current_project_id == project_id:
                self.current_project_id = None
                if self.user_repository is not None:
                    self.user_repository.set_current_project_id(
                        self.project_user_id,
                        None,
                    )
        if not deleted_names:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Projects",
                speech="Those projects were already gone. Nothing to delete.",
            )
        return AssistantResponse(
            face_state=FaceState.DONE,
            caption="Deleted",
            speech=(
                f"Done. {len(deleted_names)} project"
                f"{'s' if len(deleted_names) != 1 else ''} gone from the pile."
            ),
            content="Deleted:\n" + "\n".join(f"- {name}" for name in deleted_names),
        )

    def project_grounding_lines(self) -> list[str]:
        """Hand the model the real project actions and pile so it neither
        denies a real ability nor invents a fake one."""
        if self.project_repository is None or self.project_user_id is None:
            return []
        projects = self.project_repository.list_for_user(self.project_user_id)
        lines = [
            "Projects are server-owned. Real project actions the server already "
            "handles when the user asks in plain words: create, enter, exit, "
            "list, show, rename, and delete (deletion always asks the user to "
            "confirm first). Never claim a project action is impossible, and "
            "never invent project abilities beyond these.",
            "Never claim a project or connector action already happened. The "
            "server performs those and reports them itself; if no server "
            "confirmation appears in the conversation, it did not happen — "
            "say so instead of pretending.",
        ]
        if projects:
            lines.append(
                "Current project pile: "
                + ", ".join(project.name for project in projects)
            )
        else:
            lines.append("The project pile is empty right now.")
        return lines

    def respond_to_project_command(
        self,
        action: str,
        payload: str,
    ) -> AssistantResponse | None:
        if action == "status":
            project = self.current_project()
            if project is None:
                return None
            plan_body = ""
            if self.project_note_repository is not None:
                notes = self.project_note_repository.list_for_project(project.id)
                plan_note = _find_plan_note(notes)
                plan_body = plan_note.body.strip() if plan_note is not None else ""
            queue_available = (
                self.queued_task_repository is not None
                and self.queued_task_user_id is not None
            )
            queued_tasks = (
                self.queued_task_repository.list_for_project(
                    user_id=self.queued_task_user_id,
                    project_id=project.id,
                )
                if queue_available
                else []
            )
            current_task = self.current_task()
            codex_dispatches = self.codex_dispatch_count()
            queue_preview = (
                ", ".join(task.title for task in queued_tasks[:3])
                if queued_tasks
                else (
                    "No active queued tasks"
                    if queue_available
                    else "Queue storage unavailable"
                )
            )
            capsule_value = current_task.status if current_task is not None else "none"
            capsule_trend = (
                f"User-wide: {current_task.objective}"
                if current_task is not None
                else "User-wide capsule; none active"
            )
            blocks = FeedBlock(
                title=f"{project.name} status",
                children=(
                    StatBlock(
                        label="Project status",
                        value=project.status,
                        trend=project.description or "No description",
                    ),
                    StatBlock(
                        label="Task queue",
                        value=str(len(queued_tasks)) if queue_available else "unavailable",
                        trend=queue_preview,
                    ),
                    StatBlock(
                        label="Current capsule",
                        value=capsule_value,
                        trend=capsule_trend,
                    ),
                    StatBlock(
                        label="Codex dispatches",
                        value=str(codex_dispatches),
                        trend="Real runs retained in this runtime",
                    ),
                ),
            )
            content_lines = [
                f"Project: {project.name}",
                f"Status: {project.status}",
                f"Description: {format_task_field(project.description)}",
                "",
                "Plan:",
                plan_body or "No Plan note yet.",
                "",
                "Task queue:",
                (
                    format_task_queue(queued_tasks)
                    if queue_available
                    else "Task queue storage unavailable."
                ),
                "",
                "Current task capsule (user-wide):",
                self.format_current_task(current_task),
                "",
                f"Codex dispatches retained in this runtime: {codex_dispatches}",
            ]
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption=f"{project.name} status",
                speech="Project state is sorted. The queue and next work are below.",
                content="\n".join(content_lines),
                blocks=(blocks.as_dict(),),
                current_project=project.name,
            )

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

        if action == "exit":
            self.current_project_id = None
            self.reflex_state.awaiting_name = False
            if self.user_repository is not None:
                self.user_repository.set_current_project_id(
                    self.project_user_id,
                    None,
                )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Global",
                speech="Back to global — no current project.",
            )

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
            connectors = self.project_connector_names(project.id)
            notes: list[ProjectNoteRecord] = []
            if self.project_note_repository is not None:
                self.ensure_project_overview_note(project)
                notes = self.project_note_repository.list_for_project(project.id)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption=project.name,
                speech=f"Current project: {project.name}.",
                content=format_project_detail(project, connectors, notes),
                current_project=project.name,
            )

        if action == "enter_last":
            reference = self.reflex_state.last_project_name
            current = self.current_project()
            if not reference and current is not None:
                reference = current.name
            if not reference:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Projects",
                    speech='Which project? Say "enter project <name>".',
                )
            if current is not None and current.name.lower() == reference.lower():
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption=current.name,
                    speech=f"Already inside {current.name}.",
                    current_project=current.name,
                )
            return self.respond_to_project_command("enter", reference)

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

        if action == "delete":
            project = self.project_repository.get_by_name(self.project_user_id, payload)
            if project is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Project not found",
                    speech=f'No project named "{payload}" in the pile.',
                )
            self.pending_project_deletion_ids = (project.id,)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Delete project?",
                speech=(
                    f'Delete project "{project.name}"? That takes its notes and '
                    "queue off the pile. Say yes to confirm or no to keep it."
                ),
            )

        if action == "delete_current":
            project = self.current_project()
            if project is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Projects",
                    speech='No current project. Say "delete project <name>" instead.',
                )
            self.pending_project_deletion_ids = (project.id,)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Delete project?",
                speech=(
                    f'Delete the current project "{project.name}"? '
                    "Say yes to confirm or no to keep it."
                ),
                current_project=project.name,
            )

        if action == "delete_all":
            projects = self.project_repository.list_for_user(self.project_user_id)
            if not projects:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Projects",
                    speech="The project pile is already empty. Nothing to delete.",
                )
            self.pending_project_deletion_ids = tuple(
                project.id for project in projects
            )
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Delete all projects?",
                speech=(
                    f"That wipes all {len(projects)} project"
                    f"{'s' if len(projects) != 1 else ''} listed below. "
                    "Say yes to confirm or no to keep them."
                ),
                content="Will delete:\n"
                + "\n".join(f"- {project.name}" for project in projects),
            )

        if action == "rename":
            old_name, _, new_name = payload.partition("\n")
            old_name = old_name.strip()
            new_name = new_name.strip()
            if not new_name:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Projects",
                    speech='Say "rename project <name> to <new name>".',
                )
            if old_name:
                project = self.project_repository.get_by_name(
                    self.project_user_id, old_name
                )
                if project is None:
                    return AssistantResponse(
                        face_state=FaceState.CONFUSED,
                        caption="Project not found",
                        speech=f'No project named "{old_name}" in the pile.',
                    )
            else:
                project = self.current_project()
                if project is None:
                    return AssistantResponse(
                        face_state=FaceState.CONFUSED,
                        caption="Projects",
                        speech='No current project. Say "rename project <name> to <new name>".',
                    )
            existing = self.project_repository.get_by_name(
                self.project_user_id, new_name
            )
            if existing is not None and existing.id != project.id:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Name taken",
                    speech=f'There is already a project named "{existing.name}".',
                )
            renamed = self.project_repository.rename(project.id, new_name)
            renamed_name = renamed.name if renamed is not None else new_name
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Project renamed",
                speech=f'Renamed "{project.name}" to "{renamed_name}".',
                current_project=(
                    renamed_name
                    if self.current_project_id == project.id
                    else None
                ),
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
            connectors = self.project_connector_names(project.id)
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
        note: ProjectNoteRecord | None = None
        if title.strip().lower() == PROJECT_OVERVIEW_NOTE_TITLE.lower():
            note = self.ensure_project_overview_note(project)
            if note is not None:
                note = self.project_note_repository.update(note.id, body=body)
        if note is None:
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
            self.ensure_project_overview_note(project)
            notes = self.project_note_repository.list_for_project(project.id)
        overview_note = _find_project_overview_note(notes)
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
                    "Project Overview body:",
                    (
                        overview_note.body.strip()
                        if overview_note is not None and overview_note.body.strip()
                        else "none"
                    ),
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
        self.reflex_state.last_project_name = project.name
        self.ensure_project_overview_note(project)
        if (
            self.user_repository is not None
            and self.project_user_id is not None
            and project.user_id == self.project_user_id
        ):
            self.user_repository.set_current_project_id(
                self.project_user_id,
                project.id,
            )

    def project_connector_names(self, project_id: str) -> list[str]:
        names = {
            row.connector_name
            for row in (
                self.project_repository.list_connectors(project_id)
                if self.project_repository is not None
                else []
            )
            if row.status == "connected"
        }
        if self.connector_repository is not None and self.connector_user_id is not None:
            names.update(
                connection.connector_name
                for connection in self.connector_repository.list_connections_for_user(
                    self.connector_user_id,
                    status="connected",
                    project_id=project_id,
                )
            )
        return sorted(names)

    def project_overview_note(
        self,
        project: ProjectRecord,
    ) -> ProjectNoteRecord | None:
        if self.project_note_repository is None:
            return None

        notes = self.project_note_repository.list_for_project(project.id)
        return _find_project_overview_note(notes)

    def ensure_project_overview_note(
        self,
        project: ProjectRecord,
    ) -> ProjectNoteRecord | None:
        if (
            self.project_note_repository is None
            or self.project_user_id is None
            or project.user_id != self.project_user_id
        ):
            return None

        existing = self.project_overview_note(project)
        if existing is not None:
            return existing

        return self.project_note_repository.create(
            project_id=project.id,
            user_id=self.project_user_id,
            title=PROJECT_OVERVIEW_NOTE_TITLE,
            body=default_project_overview_body(project),
            tags=["overview"],
        )

    def current_project_context_lines(self) -> list[str]:
        project = self.current_project()
        if project is None:
            return project_context_lines(None)

        return project_context_lines(
            project,
            overview_note=self.ensure_project_overview_note(project),
        )

    def _known_project_names(self) -> tuple[str, ...]:
        if self.project_repository is None or self.project_user_id is None:
            return ()
        return tuple(
            project.name.lower()
            for project in self.project_repository.list_for_user(
                self.project_user_id
            )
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
            speech=prefix,
            content=format_task_status(current, []),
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

    def respond_with_codex(
        self,
        request: ServiceRequest,
        *,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> AssistantResponse:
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

        execution = self.execute_connector(request, project_id=project_id)
        if execution.approval_request is not None:
            self.pending_approvals[execution.approval_request.id] = request
            self.pending_approval_project_ids[execution.approval_request.id] = (
                self.project_id_for_context(project_id)
            )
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
        if not failed:
            proposed_files = extract_proposed_files(self.last_codex_answer)
            if proposed_files:
                count = len(proposed_files)
                plural = "s" if count != 1 else ""
                speech = (
                    f"{speech} Caught {count} proposed file{plural} — say "
                    '"open a PR" when you want them shipped.'
                )
        return AssistantResponse(
            face_state=face_state_for_service_result(result),
            caption="Codex",
            speech=speech,
            content=format_codex_result(result),
        )

    def respond_with_github(
        self,
        request: ServiceRequest,
        *,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> AssistantResponse:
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

        execution = self.execute_connector(request, project_id=project_id)
        if execution.approval_request is not None:
            self.pending_approvals[execution.approval_request.id] = request
            self.pending_approval_project_ids[execution.approval_request.id] = (
                self.project_id_for_context(project_id)
            )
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

        result = execution.result
        raw_notes = result.data.get("notes") if result.data else None
        has_rows = isinstance(raw_notes, list) and bool(raw_notes)
        if request.action_name in {"list", "search"} and has_rows:
            return AssistantResponse(
                face_state=face_state_for_note_result(result),
                caption="Notes",
                speech="Flipped through the notebook —",
                content=format_notes_result(result),
            )
        return AssistantResponse(
            face_state=face_state_for_note_result(result),
            caption="Notes",
            speech=format_notes_result(result),
        )

    def respond_with_calendar(
        self,
        request: ServiceRequest,
        *,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> AssistantResponse:
        execution = self.execute_connector(request, project_id=project_id)
        if execution.approval_request is not None:
            self.pending_approvals[execution.approval_request.id] = request
            self.pending_approval_project_ids[execution.approval_request.id] = (
                self.project_id_for_context(project_id)
            )
            return response_for_connector_execution(execution, caption="Calendar")

        if execution.result is None:
            return response_for_connector_execution(execution, caption="Calendar")

        return AssistantResponse(
            face_state=face_state_for_service_result(execution.result),
            caption="Calendar",
            speech=format_calendar_result(execution.result),
        )

    def execute_connector(
        self,
        request: ServiceRequest,
        *,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> ConnectorExecution:
        use_legacy_global_call = (
            project_id is _CURRENT_PROJECT_CONTEXT
            or (project_id is None and self.current_project() is None)
        )
        credentials = (
            self.connector_credentials(request.service_name)
            if use_legacy_global_call
            else self.connector_credentials(
                request.service_name,
                project_id=project_id,
            )
        )
        request_with_creds = _inject_credentials(request, credentials)
        execution = ConnectorExecutor(
            self.service_registry,
            connected_services=self.current_connected_services(project_id),
        ).execute(request_with_creds)
        if execution.decision.status == ConnectorExecutionStatus.CONNECTION_REQUIRED:
            reason = self.connector_scope_refusal(request.service_name, project_id)
            execution = replace(
                execution,
                decision=replace(execution.decision, reason=reason),
                activity_event=(
                    replace(execution.activity_event, summary=reason)
                    if execution.activity_event is not None
                    else None
                ),
            )
        if execution.activity_event is not None:
            self.activity_events.append(execution.activity_event)
            del self.activity_events[:-50]
        return execution

    def codex_dispatch_count(self) -> int:
        policy_only_statuses = {
            ConnectorExecutionStatus.ACTION_BLOCKED.value,
            ConnectorExecutionStatus.APPROVAL_REQUIRED.value,
            ConnectorExecutionStatus.ACTION_NOT_FOUND.value,
            ConnectorExecutionStatus.CONNECTOR_NOT_FOUND.value,
            ConnectorExecutionStatus.CONNECTION_REQUIRED.value,
        }
        return sum(
            1
            for event in self.activity_events
            if event.service_name == "codex_cloud"
            and event.action_name in {"ask_code", "submit_task"}
            and event.status not in policy_only_statuses
        )

    def respond_to_tool_call(self, tool_call: ToolCall) -> AssistantResponse:
        """Validate and execute one fresh model proposal through the server spine."""
        request = ServiceRequest(
            service_name=tool_call.connector,
            action_name=tool_call.action,
            parameters=dict(tool_call.parameters),
        )
        execution = self.execute_connector(request)
        if execution.approval_request is not None:
            self.pending_approvals[execution.approval_request.id] = request
            self.pending_approval_project_ids[execution.approval_request.id] = (
                self.project_id_for_context()
            )
            self.pending_tool_approval_ids.add(execution.approval_request.id)
        if execution.result is None:
            return response_for_tool_execution(
                execution,
                request,
            )

        return response_for_tool_result(
            request,
            execution.result,
            caption=connector_label(tool_call.connector),
        )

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
            self.pending_approval_project_ids.pop(approval_id, None)
            self.pending_tool_approval_ids.discard(approval_id)
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Approval missing",
                speech=f'No pending approval matched "{approval_id}".',
            )

        approval_project_id = self.pending_approval_project_ids.pop(
            approval_id,
            _CURRENT_PROJECT_CONTEXT,
        )
        approved_request = ServiceRequest(
            service_name=request.service_name,
            action_name=request.action_name,
            parameters=request.parameters,
            approved=True,
        )
        if approval_id in self.pending_tool_approval_ids:
            self.pending_tool_approval_ids.discard(approval_id)
            execution = self.execute_connector(
                approved_request,
                project_id=approval_project_id,
            )
            if execution.result is None:
                return response_for_connector_execution(execution, caption="Approval")
            return response_for_tool_result(
                approved_request,
                execution.result,
                caption=connector_label(approved_request.service_name),
            )
        if request.service_name == "calendar":
            return self.respond_with_calendar(
                approved_request,
                project_id=approval_project_id,
            )
        if request.service_name == "codex_cloud":
            return self.respond_with_codex(
                approved_request,
                project_id=approval_project_id,
            )
        if request.service_name == "github":
            return self.respond_with_github(
                approved_request,
                project_id=approval_project_id,
            )

        execution = self.execute_connector(
            approved_request,
            project_id=approval_project_id,
        )
        if execution.result is None:
            return response_for_connector_execution(execution, caption="Approval")

        return AssistantResponse(
            face_state=face_state_for_service_result(execution.result),
            caption="Approved",
            speech=execution.result.summary,
        )

    def respond_with_connector(self, connector_name: str) -> AssistantResponse:
        connector_name = _CONNECTOR_ALIASES.get(
            connector_name.strip().lower(),
            connector_name,
        )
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

    def project_for_context(
        self,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> ProjectRecord | None:
        if project_id is _CURRENT_PROJECT_CONTEXT:
            return self.current_project()
        if project_id is None or self.project_repository is None:
            return None
        project = self.project_repository.get(str(project_id))
        expected_user_id = self.project_user_id or self.queued_task_user_id
        if project is None or project.user_id != expected_user_id:
            return None
        return project

    def project_id_for_context(
        self,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> str | None:
        project = self.project_for_context(project_id)
        return project.id if project is not None else None

    def effective_connector_connections(
        self,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> dict[str, ConnectorConnectionRecord]:
        if self.connector_repository is None or self.connector_user_id is None:
            return {}

        connections = {
            connection.connector_name: connection
            for connection in self.connector_repository.list_connections_for_user(
                self.connector_user_id,
                status="connected",
            )
            if _connector_connection_is_effectively_connected(connection)
        }
        resolved_project_id = self.project_id_for_context(project_id)
        if resolved_project_id is None:
            return connections

        for connection in self.connector_repository.list_connections_for_user(
            self.connector_user_id,
            status="connected",
            project_id=resolved_project_id,
        ):
            if _connector_connection_is_effectively_connected(connection):
                connections[connection.connector_name] = connection
        return connections

    def current_connected_services(
        self,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> set[str]:
        if self.connector_repository is None or self.connector_user_id is None:
            return set(self.connected_services)
        return set(self.effective_connector_connections(project_id))

    def connector_scope_label(
        self,
        connector_name: str,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> str:
        if connector_name in ConnectorPolicyGate.internal_services:
            return "built-in"
        if self.connector_repository is None or self.connector_user_id is None:
            return "global" if connector_name in self.connected_services else "none"

        effective = self.effective_connector_connections(project_id).get(connector_name)
        if effective is not None:
            if effective.project_id is None:
                return "global"
            project = self.project_for_context(effective.project_id)
            return f"project {project.name}" if project is not None else "project"

        project_names = self.connector_project_scope_names(connector_name)
        if len(project_names) == 1:
            return f"project {project_names[0]} only"
        if project_names:
            return f"projects {', '.join(project_names)} only"
        return "none"

    def connector_project_scope_names(self, connector_name: str) -> list[str]:
        if (
            self.connector_repository is None
            or self.connector_user_id is None
            or self.project_repository is None
        ):
            return []
        names: list[str] = []
        for connection in self.connector_repository.list_project_connections_for_user(
            self.connector_user_id,
            status="connected",
        ):
            if (
                connection.connector_name != connector_name
                or not _connector_connection_is_effectively_connected(connection)
                or connection.project_id is None
            ):
                continue
            project = self.project_repository.get(connection.project_id)
            if project is not None and project.user_id == self.connector_user_id:
                names.append(project.name)
        return sorted(set(names), key=str.lower)

    def connector_scope_refusal(
        self,
        connector_name: str,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> str:
        display_name = connector_display_name(connector_name)
        project = self.project_for_context(project_id)
        requested_scope = (
            f"project {project.name}" if project is not None else "global mode"
        )
        project_names = self.connector_project_scope_names(connector_name)
        if len(project_names) == 1:
            return (
                f"{display_name} is connected to project {project_names[0]} only, "
                f"so it is unavailable in {requested_scope}."
            )
        if project_names:
            return (
                f"{display_name} is connected to projects "
                f"{', '.join(project_names)} only, so it is unavailable in "
                f"{requested_scope}."
            )
        if project is not None:
            return (
                f"{display_name} is not connected yet for project {project.name} "
                "or globally."
            )
        return f"{display_name} is not connected yet in global mode."

    def connector_statuses(
        self,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> list[dict[str, object]]:
        connected_services = self.current_connected_services(project_id)
        statuses: list[dict[str, object]] = []
        for connector in self.service_registry.all():
            status = self.connector_status_for(
                connector.name,
                connected_services=connected_services,
            )
            row: dict[str, object] = {
                "name": connector.name,
                "label": connector_label(connector.name),
                "status": status,
                "auth_type": auth_type_for_runtime_connector(connector.name),
                "action_count": len(connector.actions),
                "scope": self.connector_scope_label(connector.name, project_id),
            }
            key_url = connector_key_url(connector.name)
            if key_url is not None:
                row["key_url"] = key_url
            statuses.append(row)
        return statuses

    def connector_status_for(
        self,
        connector_name: str,
        *,
        connected_services: set[str] | None = None,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> str:
        if connector_name in ConnectorPolicyGate.internal_services:
            return "internal"

        connected = connected_services
        if connected is None:
            connected = self.current_connected_services(project_id)

        if connector_name in connected:
            return "connected"

        if self.connector_repository is None or self.connector_user_id is None:
            return "not_connected"

        return "not_connected"

    def connector_status_for_exact_scope(
        self,
        connector_name: str,
        *,
        project_id: str | None = None,
    ) -> str:
        """Return stored connection status for exactly one editable scope.

        Runtime execution normally wants the effective union of global and
        current-project connections. Connect and disconnect endpoints instead
        need to confirm the exact row they just edited so a global fallback
        cannot mask a failed project-scoped change.
        """
        if connector_name in ConnectorPolicyGate.internal_services:
            return "internal"
        if self.connector_repository is None or self.connector_user_id is None:
            return (
                "connected"
                if project_id is None and connector_name in self.connected_services
                else "not_connected"
            )
        connection = self.connector_repository.get_connection(
            self.connector_user_id,
            connector_name,
            project_id=project_id,
        )
        return (
            "connected"
            if connection is not None
            and _connector_connection_is_effectively_connected(connection)
            else "not_connected"
        )

    def respond_with_connector_status(self) -> AssistantResponse:
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connector status",
            speech="Here's my current hoard —",
            content=format_connector_statuses(self.connector_statuses()),
        )

    def respond_with_live_capabilities(self) -> AssistantResponse:
        """Answer "what can you do" from live state, not a hardcoded script."""
        statuses = self.connector_statuses()
        connected = [s for s in statuses if s.get("status") == "connected"]
        waiting = [
            s
            for s in statuses
            if s.get("status") not in {"connected", "internal"}
        ]
        connected_part = (
            f"{len(connected)} bigger tool{'s' if len(connected) != 1 else ''} wired in"
            if connected
            else "no bigger tools wired in yet"
        )
        speech = (
            "Wanna see the collection? I chat, keep memory, scribble notes, "
            "hold projects and tasks, and check the weather keyless. "
            f"Right now: {connected_part}, {len(waiting)} on the shelf "
            "waiting for keys. The pile's below."
        )
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Capabilities",
            speech=speech,
            content=format_connector_statuses(statuses),
        )

    def respond_with_connector_choices(
        self,
        *,
        speech: str,
        caption: str = "Connectors",
    ) -> AssistantResponse:
        """The connector catalog as a numbered pick-list: data in content and
        a choice_list block, personality in speech, selection by number."""
        statuses = self.connector_statuses()
        options: list[ChoiceOption] = []
        for status in statuses:
            name = str(status["name"])
            state = str(status["status"])
            scope = str(status.get("scope") or "")
            if state == "internal":
                detail = "built in"
                option_command = f"/connector {name}"
            elif state == "connected":
                detail = f"connected ({scope})" if scope else "connected"
                option_command = f"/connector {name}"
            else:
                detail = "not connected"
                option_command = f"connect {name}"
            options.append(
                ChoiceOption(
                    label=connector_display_name(name),
                    command=option_command,
                    detail=detail,
                    status=state,
                )
            )
        return self.offer_choice(
            AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption=caption,
                speech=speech,
            ),
            kind="connector",
            options=tuple(options),
            title="Connectors",
        )

    def connector_grounding_lines(self) -> list[str]:
        """Hand the model the real connector catalog so it cannot invent or deny one."""
        statuses = self.connector_statuses()
        if not statuses:
            return []
        lines = [
            "Real connectors are quiet inventory (ONLY these exist; never offer, "
            "name, or imply any other service as connectable):",
        ]
        for status in statuses:
            scope = str(status.get("scope") or "none")
            lines.append(
                f"- {connector_display_name(str(status['name']))}: "
                f"{status['status']} ({scope})"
            )
        lines.append(
            "Never deny that a listed connector can be connected, and never invent "
            "connect steps for one that is not listed. You never collect usernames, "
            "passwords, or API keys in chat — the user connects a service through the "
            "approved connector UI or a /connect command."
        )
        lines.append(
            "Do not volunteer connector names in casual conversation. Mention a "
            "specific connector only when the user asks about connectors/tools/status, "
            "asks for coding/tool advice, or the task clearly needs that service."
        )
        lines.append(
            "Codex is for coding/dev delegation ONLY. Never offer or imply it "
            "for non-coding tasks like weather, email, or search; use the matching "
            "connector instead (e.g. weather for weather)."
        )
        return lines

    def callable_tool_grounding_lines(self) -> list[str]:
        """Describe only actions the current user can ask the model to propose."""
        statuses = {
            str(status["name"]): str(status["status"])
            for status in self.connector_statuses()
        }
        lines = [
            "Callable tools (ONLY these connected or internal actions may be proposed):"
        ]
        for connector in self.service_registry.all():
            if statuses.get(connector.name) not in {"connected", "internal"}:
                continue
            for action in connector.actions:
                if action.policy_status != "allowed":
                    continue
                parameter_text = ", ".join(
                    (
                        f"{parameter.name}:{parameter.type} "
                        f"{'required' if parameter.required else 'optional'}"
                    )
                    for parameter in action.parameters
                ) or "no parameters"
                approval_mode = action.approval_mode or (
                    "per_call" if action.requires_approval else "none"
                )
                risk_level = action.risk_level or (
                    "write" if action.requires_approval else "read"
                )
                lines.append(
                    f"- {connector.name}.{action.name}({parameter_text}) — "
                    f"approval={approval_mode}; risk={risk_level}; "
                    f"{action.description}"
                )
        if len(lines) == 1:
            return []
        return lines

    def guard_casual_connector_name_drop(self, speech: str, command: str) -> str:
        if not should_keep_connectors_quiet(command):
            return speech

        if not mentions_known_connector_or_service(speech, self.service_registry.names()):
            return speech

        return (
            "I'm here, awake enough. Tell me the shape of the thing and I'll "
            "pull out the right part when it actually helps."
        )

    def ask_connector_scope(
        self,
        connector_name: str,
        *,
        status: str = "connected",
        raw_credential: str | None = None,
        connect_immediately: bool = False,
        mcp_candidate: ConnectorAdmissionRequest | None = None,
    ) -> AssistantResponse:
        project = self.current_project()
        if project is None:
            raise ValueError("a current project is required for a scope question")
        self.pending_connector_scope_name = connector_name
        self.pending_connector_scope_project_id = project.id
        self.pending_connector_scope_status = status
        self.pending_connector_scope_credential = raw_credential
        self.pending_connector_scope_connect_immediately = connect_immediately
        self.pending_connector_scope_attempts = 0
        self.pending_mcp_candidate = mcp_candidate
        action = "connect" if status == "connected" else "disconnect"
        display_name = (
            "this MCP server"
            if connector_name == "mcp"
            else connector_display_name(connector_name)
        )
        return self.offer_choice(
            AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connector scope",
                speech=(
                    f"Should I {action} {display_name} to project {project.name} "
                    "only, or globally? Pick a number or say which."
                ),
                current_project=project.name,
            ),
            kind="connector_scope",
            options=(
                ChoiceOption(
                    label=f"Project {project.name} only",
                    command="this project",
                ),
                ChoiceOption(label="Globally", command="globally"),
            ),
            title="Connector scope",
        )

    def clear_pending_connector_scope(self) -> None:
        self.pending_connector_scope_name = None
        self.pending_connector_scope_project_id = None
        self.pending_connector_scope_status = "connected"
        self.pending_connector_scope_credential = None
        self.pending_connector_scope_connect_immediately = False
        self.pending_connector_scope_attempts = 0
        self.pending_mcp_candidate = None

    def pending_scope_choice(self, command: str) -> str | None:
        """Scope answer parser that also accepts the pending project's actual
        name — the question suggests it, so the parser must take it."""
        choice = connector_scope_choice(command)
        if choice is not None:
            return choice
        normalized = " ".join(command.lower().strip().rstrip("?.!").split())
        if normalized in {"project", "the project", "this one", "current project"}:
            return "project"
        project = self.project_for_context(self.pending_connector_scope_project_id)
        if project is not None:
            name = project.name.lower()
            if normalized in {
                name,
                f"{name} only",
                f"project {name}",
                f"project {name} only",
                f"just {name}",
                f"only {name}",
                f"for {name}",
                f"to {name}",
            }:
                return "project"
        return None

    def is_scope_shaped_answer(self, command: str) -> bool:
        if self.pending_connector_scope_name is None:
            return False
        if command.strip(".! ") in {"cancel", "never mind", "nevermind", "stop"}:
            return True
        return self.pending_scope_choice(command) is not None

    def respond_to_connector_scope_answer(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        connector_name = self.pending_connector_scope_name
        if connector_name is None:
            return None
        if command.strip(".! ") in {"cancel", "never mind", "nevermind", "stop"}:
            self.clear_pending_connector_scope()
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connector scope cancelled",
                speech="Okay. I left the connector scopes alone.",
            )

        scope = self.pending_scope_choice(command)
        if scope is None:
            # A question or a fresh request is a topic change, not a bad
            # answer: drop the scope question and let normal routing carry it
            # (a repeated "connect X" re-asks the scope fresh).
            if _scope_answer_changes_topic(command):
                self.clear_pending_connector_scope()
                return None
            project = self.project_for_context(
                self.pending_connector_scope_project_id
            )
            project_name = project.name if project is not None else "that project"
            self.pending_connector_scope_attempts += 1
            if self.pending_connector_scope_attempts >= 2:
                self.clear_pending_connector_scope()
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Connector scope dropped",
                    speech=(
                        "I keep missing the scope, so I left the connector "
                        "alone. Ask to connect it again whenever."
                    ),
                    current_project=project.name if project is not None else None,
                )
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Connector scope",
                speech=(
                    f'One scope, two ways to say it: "{project_name} only" '
                    'or "globally". A 1 or 2 works too.'
                ),
                current_project=project.name if project is not None else None,
            )

        selected_project_id = (
            self.pending_connector_scope_project_id if scope == "project" else None
        )
        status = self.pending_connector_scope_status
        raw_credential = self.pending_connector_scope_credential
        connect_immediately = self.pending_connector_scope_connect_immediately
        mcp_candidate = self.pending_mcp_candidate
        self.clear_pending_connector_scope()

        if selected_project_id is not None and self.project_for_context(
            selected_project_id
        ) is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Project unavailable",
                speech="That project is gone, so I did not change any connector scope.",
            )

        self.prepared_connector_scopes[connector_name] = selected_project_id
        if connector_name == "mcp":
            if mcp_candidate is not None:
                return self.admit_mcp_candidate(
                    mcp_candidate,
                    project_id=selected_project_id,
                )[1]
            return self.respond_with_mcp_connect_prompt(
                project_id=selected_project_id,
            )
        if status == "not_connected" or connect_immediately:
            return self.respond_to_connector_connection_change(
                connector_name,
                status=status,
                raw_credential=raw_credential,
                project_id=selected_project_id,
            )
        return self.connector_connect_prompt_response(
            connector_name,
            project_id=selected_project_id,
        )

    def connector_connect_prompt_response(
        self,
        connector_name: str,
        *,
        project_id: str | None,
        display_name: str | None = None,
    ) -> AssistantResponse:
        display_name = display_name or connector_display_name(connector_name)
        if self.connector_status_for_exact_scope(
            connector_name,
            project_id=project_id,
        ) == "connected":
            scope = self.connector_scope_description(project_id)
            if project_id is None:
                speech = (
                    f"{display_name} is already connected for your account "
                    "(global)."
                )
            else:
                speech = f"{display_name} is already connected {scope}."
            return AssistantResponse(
                face_state=FaceState.HAPPY,
                caption="Connect",
                speech=speech,
            )

        step = _connector_connect_prompt(connector_name) or (
            f"Use the approved connector UI for {display_name}. "
            "I do not take keys or passwords in chat."
        )
        scope = self.connector_scope_description(project_id)
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connect",
            speech=(
                f"{display_name} is not connected {scope} yet. "
                f"This will connect it {scope}. {step}"
            ),
            needs_connect=connector_name,
            current_project=(
                self.project_for_context(project_id).name
                if project_id is not None
                and self.project_for_context(project_id) is not None
                else None
            ),
        )

    def connector_scope_description(self, project_id: str | None) -> str:
        project = self.project_for_context(project_id)
        if project is not None:
            return f"to project {project.name} only"
        return "globally"

    def prepared_connector_scope_payloads(self) -> dict[str, dict[str, object]]:
        payloads: dict[str, dict[str, object]] = {}
        connector_names = set(self.service_registry.names()).union({"mcp"})
        project = self.current_project()
        for connector_name in connector_names:
            if connector_name not in self.prepared_connector_scopes:
                payloads[connector_name] = (
                    {"scope": "global"}
                    if project is None
                    else {
                        "scope": "unselected",
                        "project_name": project.name,
                    }
                )
                continue
            project_id = self.prepared_connector_scopes[connector_name]
            if project_id is None:
                payloads[connector_name] = {"scope": "global"}
                continue
            project = self.project_for_context(project_id)
            if project is not None:
                payloads[connector_name] = {
                    "scope": "project",
                    "project_id": project.id,
                    "project_name": project.name,
                }
        return payloads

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
            return self.respond_with_connector_choices(
                speech=(
                    "Connect what? The hoard is numbered below — "
                    "pick a number or say the name."
                ),
                caption="Connect",
            )

        status = status_by_name.get(target, "not_connected")
        display_name = connector_display_name_for_request(target, command)
        if status == "internal":
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connect",
                speech=f"{display_name} is built in — nothing to connect. It just works.",
            )

        choice = connector_scope_choice(command)
        current_project = self.current_project()
        if choice == "project" and current_project is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Connector scope",
                speech="No current project. Enter one first, or say connect it globally.",
            )
        if current_project is not None and choice is None:
            return self.ask_connector_scope(target)

        project_id = current_project.id if choice == "project" else None
        self.prepared_connector_scopes[target] = project_id
        return self.connector_connect_prompt_response(
            target,
            project_id=project_id,
            display_name=display_name,
        )

    def _recent_connector_mention(self, known: list[str]) -> str | None:
        for message in reversed(self.history[-6:]):
            match = _match_connector_alias(message.content.lower(), known)
            if match is not None:
                return match
        return None

    def respond_to_codex_key_health_question(
        self, text: str, command: str
    ) -> AssistantResponse | None:
        """Answer Codex/OpenAI key-health questions with a real probe.

        "is my codex key live?" / "ping my codex api" must never reach the
        model: either the stored key is actually checked against OpenAI
        (check_key action, free models-list probe) or Blob says truthfully
        that nothing is connected yet.
        """
        if not _is_codex_key_health_question(command):
            return None

        display_name = connector_display_name_for_request("codex_cloud", command)
        if "codex_cloud" not in self.current_connected_services():
            step = _connector_connect_prompt("codex_cloud")
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Codex key",
                speech=(
                    f"There is no {display_name} key available in this scope. "
                    f"{self.connector_scope_refusal('codex_cloud')} {step}"
                ),
                needs_connect="codex_cloud",
            )

        execution = self.execute_connector(
            ServiceRequest(
                service_name="codex_cloud",
                action_name="check_key",
                parameters={},
            )
        )
        if execution.result is None:
            return response_for_connector_execution(execution, caption="Codex key")

        result = execution.result
        ok = bool((result.data or {}).get("ok"))
        speech = (
            f"Poked OpenAI with the stored key. It answered — the {display_name} "
            "key is live."
            if ok
            else (
                f"Poked OpenAI. The {display_name} key check did not pass — "
                "details below."
            )
        )
        return AssistantResponse(
            face_state=FaceState.DONE if ok else FaceState.CONCERNED,
            caption="Codex key",
            speech=speech,
            content=result.summary,
        )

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
                    f"Use the connector prompt for {display_name}. "
                    "I do not take keys or passwords in chat."
                )
            speech = f"{self.connector_scope_refusal(target)} {step}"

        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Connector status",
            speech=speech,
            needs_connect=target if status == "not_connected" else None,
        )

    def respond_to_disconnect_intent(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if not _is_disconnect_intent(command):
            return None
        known = [str(status["name"]) for status in self.connector_statuses()]
        target = _match_connector_alias(command, known)
        if target is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Disconnect",
                speech="Disconnect which connector? Name one from the connector list.",
            )
        if target in ConnectorPolicyGate.internal_services:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connector built in",
                speech=f"{connector_display_name(target)} is built in, so it has no connection to remove.",
            )

        choice = connector_scope_choice(command)
        project = self.current_project()
        if choice == "project" and project is None:
            return AssistantResponse(
                face_state=FaceState.CONFUSED,
                caption="Connector scope",
                speech="No current project. Enter one first, or disconnect it globally.",
            )
        if project is not None and choice is None:
            return self.ask_connector_scope(
                target,
                status="not_connected",
                connect_immediately=True,
            )
        return self.respond_to_connector_connection_change(
            target,
            status="not_connected",
            project_id=project.id if choice == "project" else None,
        )

    def connected_connector_speech(
        self,
        connector_name: str,
        display_name: str,
    ) -> str:
        project = self.current_project()
        scope = self.connector_scope_label(connector_name)
        if scope.startswith("project "):
            return f"{display_name} is connected to {scope}."
        if project is not None:
            return (
                f"{display_name} is connected for your account (global). "
                f"Current project: {project.name}; the global connection is "
                "available here."
            )

        return f"{display_name} is connected for your account (global)."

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
        return self.respond_with_codex(self._codex_request_with_context(stripped))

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
        self,
        text: str,
        command: str,
        *,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
        include_current_task: bool = True,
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

        if "codex_cloud" not in self.current_connected_services(project_id):
            step = _connector_connect_prompt("codex_cloud")
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Codex",
                speech=(
                    "I can hand that to Codex, but not from this scope. "
                    f"{self.connector_scope_refusal('codex_cloud', project_id)} {step}"
                ),
            )

        if coding_prompt is not None:
            return self.respond_with_codex(
                self._codex_request_with_context(
                    coding_prompt,
                    project_id=project_id,
                    include_current_task=include_current_task,
                ),
                project_id=project_id,
            )

        # "use codex for this task" from a live task capsule: dispatch the
        # task itself instead of asking what to send.
        if _CODEX_THIS_TASK_RE.search(command):
            task = self.current_task()
            if task is not None:
                prompt = task.objective
                next_action = format_task_field(task.next_action).strip()
                if next_action and next_action != "-":
                    prompt = f"{prompt}\nNext action: {next_action}"
                return self.respond_with_codex(
                    self._codex_request_with_context(prompt)
                )

        # They want Codex but have not said what yet: ask, then capture next turn.
        state.awaiting_codex_prompt = True
        state.active_work_topic = "codex"
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Codex",
            speech="On it. What should I send to Codex? Describe the task or paste the code.",
        )

    def _codex_request_with_context(
        self,
        prompt: str,
        *,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
        include_current_task: bool = True,
    ) -> ServiceRequest:
        """Scope a Codex dispatch to the current project and task.

        The connector only sees what the server chooses to send; this is where
        'Blob is inside a project' becomes real context on the wire instead of
        a claim in speech.
        """
        request = _codex_request_for(prompt)
        context_lines: list[str] = []
        profile = self.ensure_user_profile_memory()
        if profile is not None and user_profile_has_details(profile):
            context_lines.append(f"User profile:\n{profile.content.strip()[:600]}")
        project = self.project_for_context(project_id)
        if project is not None:
            line = f"Project: {project.name}"
            if project.description:
                line = f"{line} — {project.description}"
            context_lines.append(line)
            if self.project_note_repository is not None:
                overview_note = self.ensure_project_overview_note(project)
                notes = self.project_note_repository.list_for_project(project.id)
                if overview_note is None:
                    overview_note = _find_project_overview_note(notes)
                if overview_note is not None and overview_note.body.strip():
                    context_lines.append(
                        f"Overview:\n{overview_note.body.strip()[:600]}"
                    )
                plan_note = _find_plan_note(notes)
                if plan_note is not None and plan_note.body.strip():
                    context_lines.append(f"Plan:\n{plan_note.body.strip()[:600]}")
        task = self.current_task() if include_current_task else None
        if task is not None:
            context_lines.append(f"Current task: {task.objective}")
        if not context_lines:
            return request

        context = "\n".join(context_lines)
        parameters = dict(request.parameters)
        if request.action_name == "submit_task":
            parameters["context"] = context
        else:
            parameters["prompt"] = f"{parameters['prompt']}\n\nContext:\n{context}"
        return ServiceRequest(
            service_name=request.service_name,
            action_name=request.action_name,
            parameters=parameters,
        )

    def respond_to_claude_handoff_intent(
        self, text: str, command: str
    ) -> AssistantResponse | None:
        """Route "ask Claude / review with Claude" to a real task packet.

        There is no live Claude connector yet, so the honest move is to build
        the actual `/task packet claude` content and say plainly that the
        handoff is manual — never to pretend Claude was called.
        """
        if not _CLAUDE_HANDOFF_RE.search(command):
            return None

        if self.task_repository is None or self.task_user_id is None:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Claude handoff",
                speech=(
                    "No live Claude connector yet, and no task storage is "
                    "bound, so I cannot build a handoff packet here."
                ),
            )

        task = self.task_repository.get_current(self.task_user_id)
        if task is None:
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Claude handoff",
                speech=(
                    "No live Claude connector yet, and no active task to pack. "
                    'Start one with "/task start <objective>" and I will build '
                    "the Claude packet."
                ),
            )

        entries = self.task_repository.list_run_entries(task.id)
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Claude handoff",
            speech=(
                "No live Claude connector yet — I can't send this myself. "
                "Here's the real packet; paste it to Claude and bring me the "
                "result."
            ),
            content=format_task_packet(task, entries, agent="claude"),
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
        grant_response = self.respond_to_autopilot_grant_conversation(text)
        if grant_response is not None:
            return grant_response

        if is_autopilot_summary_phrase(text):
            if self.autopilot_owner_mismatch():
                return self._autopilot_owner_refusal("read the autopilot log")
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
            with self._autopilot_loop_lock:
                self.autopilot_loop.active = False
                cycle_in_flight = self.autopilot_loop.cycle_in_flight
                stopped_task = self.autopilot_loop.task
                if not cycle_in_flight:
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
                    restored_task = self._restore_preserved_autopilot_task()
                    self.autopilot_loop = AutopilotLoopState()
                else:
                    restored_task = None
            if cycle_in_flight:
                return AssistantResponse(
                    face_state=FaceState.WORKING,
                    caption="Autopilot stopping",
                    speech=(
                        "Stop is set. The in-flight cycle will finish, then I "
                        "will restore your task capsule and dispatch nothing else."
                    ),
                    content=stopped_task or None,
                )
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Autopilot stopped",
                speech=(
                    "Autopilot is stopped. I put the tools down and kept the "
                    "log instead of freewheeling in the vents."
                    + (
                        " Your task capsule is back exactly where I found it."
                        if restored_task is not None
                        else ""
                    )
                ),
                content=stopped_task if stopped_task else None,
            )

        if not is_autopilot_start_phrase(text):
            return None

        if self.autopilot_owner_mismatch():
            return self._autopilot_owner_refusal("start an autopilot loop")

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
        allowed_permissions = {
            permission
            for permission in AUTOPILOT_PERMISSION_ACTIONS
            if self.autopilot_permission_allowed(permission)
        }
        selection = select_autopilot_candidate(
            checklist_text=checklist_text,
            roadmap_text=roadmap_text,
            save_text=save_text,
            allowed_permissions=allowed_permissions,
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
        preserved_task_id, preserved_task_status = (
            self._autopilot_task_to_preserve()
        )
        task = self._create_autopilot_task(candidate)
        self.autopilot_loop = AutopilotLoopState(
            active=True,
            task_id=task.id,
            task=candidate.task,
            preserved_task_id=preserved_task_id,
            preserved_task_status=preserved_task_status,
        )

        # With a delegate attached the loop actually runs the choose → delegate
        # → validate → commit → log cycle; without one it stays honest about
        # only having chosen a task and written the handoff packet.
        if self.autopilot_executor is not None:
            if self.background_dispatch is not None:
                try:
                    run = self.background_dispatch(
                        f"Autopilot: {candidate.task}",
                        lambda emit: self.run_autopilot_cycles(
                            first_candidate=candidate,
                            first_task=task,
                            allowed_permissions=allowed_permissions,
                            skipped=selection.skipped,
                            emit_progress=emit,
                        ),
                        user_id=self.task_user_id,
                    )
                except Exception as exc:
                    self.task_repository.update_current(
                        user_id=self.task_user_id,
                        status="blocked",
                        blocker="Background autopilot dispatch failed.",
                    )
                    self._restore_preserved_autopilot_task()
                    self.autopilot_loop = AutopilotLoopState()
                    return AssistantResponse(
                        face_state=FaceState.ERROR,
                        caption="Autopilot failed",
                        speech=(
                            "I could not start the background loop. I restored "
                            "your task capsule and left the error in content."
                        ),
                        content=str(exc),
                        response_source="server-autopilot-failed",
                    )
                run_id = str(getattr(run, "id"))
                return AssistantResponse(
                    face_state=FaceState.WORKING,
                    caption="Autopilot running",
                    speech=(
                        "Autopilot is running in the background. Your task "
                        "capsule is kept safe and comes back when the loop "
                        "stops. Ask what happened while you were away, or "
                        "check the work status for live receipts."
                    ),
                    content=f"Task: {candidate.task}\nWork run: {run_id}",
                    response_source="server-autopilot-background-ack",
                )
            return self.run_autopilot_cycles(
                first_candidate=candidate,
                first_task=task,
                allowed_permissions=allowed_permissions,
                skipped=selection.skipped,
            )

        activity = self.autopilot_activity_repository.create(
            user_id=self.autopilot_activity_user_id,
            task=candidate.task,
            reason=candidate.reason,
            checks_run="pending: validation ladder has not run yet",
            review_result="pending: reviewer pass has not run yet",
            next_planned_task=DEFAULT_LOOP_NEXT_ACTION,
        )
        self.autopilot_loop.activity_id = activity.id
        entries = self.task_repository.list_run_entries(task.id)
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
                "it into the durable log, and made the handoff packet. Your "
                "task capsule is kept safe and comes back when autopilot stops."
            ),
            content=packet,
        )

    def _autopilot_task_to_preserve(self) -> tuple[str, str]:
        if self.task_repository is None or self.task_user_id is None:
            return "", ""
        current = self.task_repository.get_current(self.task_user_id)
        if current is None:
            return "", ""
        if (
            current.id == self.autopilot_loop.task_id
            or current.scope == DEFAULT_LOOP_SCOPE
        ):
            return "", ""
        return current.id, current.status

    def _restore_preserved_autopilot_task(self) -> TaskCapsuleRecord | None:
        if (
            self.task_repository is None
            or not self.autopilot_loop.preserved_task_id
            or not self.autopilot_loop.preserved_task_status
        ):
            return None
        return self.task_repository.restore_status(
            task_id=self.autopilot_loop.preserved_task_id,
            status=self.autopilot_loop.preserved_task_status,
        )

    def _create_autopilot_task(self, candidate) -> object:
        assert self.task_repository is not None and self.task_user_id is not None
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
        return task

    def run_autopilot_cycles(
        self,
        *,
        first_candidate,
        first_task,
        allowed_permissions: set[str] | None = None,
        skipped: tuple[str, ...] = (),
        emit_progress: Callable[[str], None] | None = None,
    ) -> AssistantResponse:
        try:
            return self._run_autopilot_cycles(
                first_candidate=first_candidate,
                first_task=first_task,
                allowed_permissions=allowed_permissions,
                skipped=skipped,
                emit_progress=emit_progress,
            )
        except Exception:
            with self._autopilot_loop_lock:
                self.autopilot_loop.cycle_in_flight = False
                self._restore_preserved_autopilot_task()
                self.autopilot_loop = AutopilotLoopState()
            raise

    def _run_autopilot_cycles(
        self,
        *,
        first_candidate,
        first_task,
        allowed_permissions: set[str] | None = None,
        skipped: tuple[str, ...] = (),
        emit_progress: Callable[[str], None] | None = None,
    ) -> AssistantResponse:
        """Run guarded delegate cycles until stop, failure, or budget.

        Each cycle builds the handoff packet, dispatches it through the guarded
        executor, records one durable activity row from the real result, and
        settles the task capsule. A committed cycle advances to the next
        unattempted backlog task; anything else stops the loop without thrash.
        A "stop" that lands while a cycle is in flight is honoured between
        cycles: the in-flight cycle finishes and nothing new dispatches.
        """
        assert self.autopilot_executor is not None
        assert (
            self.autopilot_activity_repository is not None
            and self.autopilot_activity_user_id is not None
            and self.task_repository is not None
        )
        checklist_text, roadmap_text, save_text = read_repo_backlog(
            self.autopilot_repo_root
        )
        max_cycles = autopilot_max_cycles()
        visited: set[str] = set()
        results: list[tuple[str, CycleResult]] = []
        candidate = first_candidate
        task = first_task
        stop_reason = ""
        cycles_run = 0
        preserved_task_id = self.autopilot_loop.preserved_task_id
        preserved_task_status = self.autopilot_loop.preserved_task_status

        while True:
            with self._autopilot_loop_lock:
                if not self.autopilot_loop.active:
                    stop_reason = "stopped by request"
                    break
                self.autopilot_loop.cycle_in_flight = True
            visited.add(candidate.task)
            next_selection = select_autopilot_candidate(
                checklist_text=checklist_text,
                roadmap_text=roadmap_text,
                save_text=save_text,
                allowed_permissions=allowed_permissions or set(),
                exclude=visited,
            )
            next_candidate = next_selection.candidate
            next_planned = next_candidate.task if next_candidate is not None else ""

            entries = self.task_repository.list_run_entries(task.id)
            packet = format_task_packet(task, entries, agent="codex")
            if emit_progress is not None:
                emit_progress(f"cycle started: {candidate.task}")
            result = self.autopilot_executor.run_cycle(
                task=candidate.task,
                reason=candidate.reason,
                packet=packet,
                next_planned_task=next_planned,
            )
            cycles_run += 1
            self._record_cycle_activity(candidate, result)
            self._settle_autopilot_task(result)
            results.append((candidate.task, result))
            with self._autopilot_loop_lock:
                self.autopilot_loop.cycle_in_flight = False
            if emit_progress is not None:
                if result.committed:
                    emit_progress(
                        f"cycle committed {result.commit_hash}: {candidate.task}"
                    )
                else:
                    emit_progress(
                        f"cycle failed: {candidate.task} "
                        f"({result.status}: {result.detail})"
                    )

            if not result.committed:
                stop_reason = f"{result.status}: {result.detail}".strip(": ")
                break
            if cycles_run >= max_cycles:
                stop_reason = "cycle budget reached"
                break
            # Honour a stop that arrived while this cycle was running before
            # dispatching anything new.
            with self._autopilot_loop_lock:
                loop_active = self.autopilot_loop.active
            if not loop_active:
                stop_reason = "stopped by request"
                break
            if next_candidate is None:
                stop_reason = "backlog exhausted"
                break
            candidate = next_candidate
            with self._autopilot_loop_lock:
                if not self.autopilot_loop.active:
                    stop_reason = "stopped by request"
                    break
                task = self._create_autopilot_task(candidate)
                self.autopilot_loop = AutopilotLoopState(
                    active=True,
                    task_id=task.id,
                    task=candidate.task,
                    preserved_task_id=preserved_task_id,
                    preserved_task_status=preserved_task_status,
                )

        # The loop is no longer running: leave no active state behind so a later
        # bare "stop" or restart reads a truthful, idle autopilot.
        with self._autopilot_loop_lock:
            restored_task = self._restore_preserved_autopilot_task()
            self.autopilot_loop = AutopilotLoopState()
        response = self._autopilot_cycle_summary(results, stop_reason, skipped)
        if restored_task is not None:
            response = replace(
                response,
                speech=(
                    response.speech
                    + " Your task capsule stayed safe and is back exactly where "
                    "I found it."
                ),
            )
        return response

    def _record_cycle_activity(self, candidate, result: CycleResult):
        assert (
            self.autopilot_activity_repository is not None
            and self.autopilot_activity_user_id is not None
        )
        review_result = result.review_result
        if not result.committed:
            # Truthful failure: no rubber-stamp review, say what went wrong and
            # that the tree was returned to a clean state. Preserve any actual
            # reviewer reasons instead of replacing them with the cycle status.
            failure_result = f"{result.status}: {result.detail}"
            review_result = (
                f"{review_result}; {failure_result}"
                if review_result
                else failure_result
            )
        return self.autopilot_activity_repository.create(
            user_id=self.autopilot_activity_user_id,
            task=result.task or candidate.task,
            reason=result.reason or candidate.reason,
            files_changed=", ".join(result.files_changed),
            checks_run=result.checks_run,
            review_result=review_result,
            commit_hash=result.commit_hash,
            next_planned_task=result.next_planned_task,
        )

    def _settle_autopilot_task(self, result: CycleResult) -> None:
        if self.task_repository is None or self.task_user_id is None:
            return
        if result.committed:
            self.task_repository.update_current(
                user_id=self.task_user_id,
                status="done",
                next_action=result.next_planned_task or "Autopilot loop complete.",
            )
        elif result.status == "no-changes":
            self.task_repository.update_current(
                user_id=self.task_user_id,
                status="paused",
                blocker="Delegate finished without changing any files.",
            )
        else:
            self.task_repository.update_current(
                user_id=self.task_user_id,
                status="blocked",
                blocker=result.detail or f"Autopilot cycle {result.status}.",
            )

    def _autopilot_cycle_summary(
        self,
        results: list[tuple[str, CycleResult]],
        stop_reason: str,
        skipped: tuple[str, ...] = (),
    ) -> AssistantResponse:
        committed = [task for task, result in results if result.committed]
        last = results[-1][1] if results else None
        content_lines: list[str] = []
        if skipped:
            content_lines.append("Skipped before choosing:")
            content_lines.extend(f"- {item}" for item in skipped)
            content_lines.append("")
        content_lines.append("Autopilot cycles:")
        for task, result in results:
            detail = result.commit_hash if result.committed else result.detail
            content_lines.append(f"- {result.status}: {task} ({detail})")
        content = "\n".join(content_lines)

        if last is not None and last.committed:
            speech = (
                f"Autopilot ran {len(results)} cycle(s) and committed "
                f"{len(committed)} on dev. Stopped: {stop_reason}. Receipts are "
                "in the durable log."
            )
            face_state = FaceState.DONE
        elif committed:
            speech = (
                f"Autopilot committed {len(committed)} task(s), then a later "
                f"cycle stopped ({stop_reason}). I reverted that one and kept "
                "the log honest."
            )
            face_state = FaceState.CONCERNED
        else:
            speech = (
                "Autopilot could not finish a clean cycle "
                f"({stop_reason}). Nothing was committed and I put the tree "
                "back the way I found it."
            )
            face_state = FaceState.CONCERNED
        response_source = (
            "server-autopilot-summary"
            if last is not None and last.committed
            else "server-autopilot-failed"
        )
        return AssistantResponse(
            face_state=face_state,
            caption="Autopilot ran",
            speech=speech,
            content=content,
            response_source=response_source,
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

    def autopilot_owner_mismatch(self) -> bool:
        """True only when an owner is configured and the caller is not it.

        Starting the loop and reading the away log are gated by this: with no
        owner configured the surface stays single-user (the long-standing loop
        behavior), but once an owner id is set every other account is refused.
        The stricter grant/revoke path still requires an explicit owner match
        via ``current_user_is_autopilot_owner`` regardless of this.
        """
        owner_user_id = autopilot_owner_user_id()
        if not owner_user_id:
            return False
        return self.autopilot_permission_user_id != owner_user_id

    def _autopilot_owner_refusal(self, attempted: str) -> AssistantResponse:
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Autopilot is owner-only",
            speech=(
                f"Only the configured owner can {attempted}. This account is "
                "not the autopilot owner, so I am leaving the tools where they "
                "are."
            ),
        )

    def respond_to_autopilot_grant_conversation(
        self,
        text: str,
    ) -> AssistantResponse | None:
        """Standing-permission lifecycle over plain conversation.

        The model never records a grant: a request is echoed back for the owner
        to confirm, and only the confirmation turn writes the row. Revoking is
        immediate (safe direction) and listing is read-only.
        """
        pending = self.reflex_state.awaiting_autopilot_grant
        if pending:
            self.reflex_state.awaiting_autopilot_grant = ""
            if is_affirmative(text):
                return self._commit_autopilot_grant(pending)
            if is_negative(text):
                return AssistantResponse(
                    face_state=FaceState.DONE,
                    caption="Autopilot permission",
                    speech=(
                        f"Okay — I did not record the {pending} grant. Autopilot "
                        "stays without it."
                    ),
                )
            # Neither yes nor no: drop the pending grant and let the message
            # route normally (or be re-read as a fresh grant/revoke below).

        list_requested = is_autopilot_grants_list_phrase(text)
        revoke_permission = is_autopilot_revoke_request(text)
        grant_permission = is_autopilot_grant_request(text)

        if revoke_permission is not None:
            if not self.current_user_is_autopilot_owner():
                return self._autopilot_owner_refusal("change autopilot grants")
            if (
                self.autopilot_permission_repository is None
                or self.autopilot_permission_user_id is None
            ):
                return self._autopilot_permission_storage_missing()
            self.autopilot_permission_repository.revoke(
                user_id=self.autopilot_permission_user_id,
                action=revoke_permission,
            )
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Autopilot permission revoked",
                speech=f"Standing permission revoked: {revoke_permission}.",
            )

        if grant_permission is not None:
            if not self.current_user_is_autopilot_owner():
                return self._autopilot_owner_refusal("grant autopilot permissions")
            if (
                self.autopilot_permission_repository is None
                or self.autopilot_permission_user_id is None
            ):
                return self._autopilot_permission_storage_missing()
            self.reflex_state.awaiting_autopilot_grant = grant_permission
            return AssistantResponse(
                face_state=FaceState.WAITING_FOR_APPROVAL,
                caption="Confirm autopilot grant",
                speech=(
                    f"You want to let autopilot {grant_permission} on its own. "
                    "That is a standing grant I keep until you revoke it. "
                    "Confirm and I will record it — yes or no?"
                ),
            )

        if list_requested:
            if self.autopilot_owner_mismatch():
                return self._autopilot_owner_refusal("read autopilot grants")
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Autopilot grants",
                speech="Here is what autopilot may do on its own right now.",
                content=self._format_autopilot_grants(),
            )

        return None

    def _commit_autopilot_grant(self, permission: str) -> AssistantResponse:
        if (
            self.autopilot_permission_repository is None
            or self.autopilot_permission_user_id is None
        ):
            return self._autopilot_permission_storage_missing()
        self.autopilot_permission_repository.grant(
            user_id=self.autopilot_permission_user_id,
            action=permission,
        )
        return AssistantResponse(
            face_state=FaceState.DONE,
            caption="Autopilot permission granted",
            speech=f"Standing permission recorded: {permission}.",
        )

    def _autopilot_permission_storage_missing(self) -> AssistantResponse:
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Autopilot permission",
            speech="Autopilot permission storage is not attached.",
        )

    def _format_autopilot_grants(self) -> str:
        active = [
            action
            for action in sorted(AUTOPILOT_PERMISSION_ACTIONS)
            if self.autopilot_permission_allowed(action)
        ]
        if not active:
            return (
                "No standing autopilot grants. It commits locally on dev only "
                "and asks before anything that leaves this machine."
            )
        lines = ["Standing autopilot grants:"]
        lines.extend(f"- {action}" for action in active)
        return "\n".join(lines)

    def respond_with_mcp_connect_prompt(
        self,
        *,
        project_id: str | None = None,
    ) -> AssistantResponse:
        """Summon the client MCP input card instead of collecting details in chat."""
        self.prepared_connector_scopes["mcp"] = project_id
        scope = self.connector_scope_description(project_id)
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="MCP",
            speech=(
                f"Adding an MCP server {scope} — nice, more tools for the pile. "
                "Fill in the card: a name, plus the stdio command or the "
                "server URL. I check it before anything runs."
            ),
            needs_connect="mcp",
        )

    def admit_mcp_candidate(
        self,
        candidate: ConnectorAdmissionRequest,
        *,
        project_id: str | None = None,
    ) -> tuple[ConnectorAdmissionDecision, AssistantResponse]:
        """Evaluate and persist one MCP candidate; shared by text and API paths.

        Admission only: a greenlit candidate lands in the catalog, but tool
        execution stays behind the connector policy gate and per-call approvals.
        """
        decision = evaluate_connector_candidate(candidate)
        proposal = self.persist_connector_admission(candidate, decision)
        content = format_connector_admission(decision)
        if proposal is not None:
            content = f"{content}\n\nSaved connector: {proposal.name} ({proposal.status})"
        if (
            decision.is_greenlit
            and proposal is not None
            and self.connector_repository is not None
            and self.connector_user_id is not None
        ):
            project = self.project_for_context(project_id)
            if project_id is not None and project is None:
                raise ValueError("MCP project scope is unavailable")
            self.connector_repository.create_connection(
                user_id=self.connector_user_id,
                connector_name=proposal.name,
                project_id=project_id,
                status="connected",
            )
            if project is not None and self.project_repository is not None:
                self.project_repository.add_connector(project.id, proposal.name)
            content = (
                f"{content}\nScope: {self.connector_scope_description(project_id)}"
            )
        self.prepared_connector_scopes.pop("mcp", None)
        return decision, AssistantResponse(
            face_state=face_state_for_admission(decision),
            caption=caption_for_admission(decision),
            speech="Checked it. The admission result and scope are below.",
            content=content,
            current_project=(
                self.project_for_context(project_id).name
                if project_id is not None
                and self.project_for_context(project_id) is not None
                else None
            ),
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
        project_id: str | None = None,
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

        project = self.project_for_context(project_id)
        if project_id is not None and project is None:
            return AssistantResponse(
                face_state=FaceState.CONCERNED,
                caption="Project unavailable",
                speech="That project is unavailable for this account, so nothing changed.",
            )

        existing = self.connector_repository.get_connection(
            self.connector_user_id,
            connector_name,
            project_id=project_id,
        )
        if status == "not_connected" and (
            existing is None or not _connector_connection_is_effectively_connected(existing)
        ):
            scope = self.connector_scope_description(project_id)
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Connector unchanged",
                speech=(
                    f"{connector_display_name(connector_name)} was not connected "
                    f"{scope}, so nothing changed."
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
            project_id=project_id,
            status=status,
            credentials_encrypted=credentials_encrypted,
            credential_salt=credential_salt,
        )
        if (
            status == "connected"
            and project is not None
            and self.project_repository is not None
        ):
            self.project_repository.add_connector(project.id, connector_name)
        self.prepared_connector_scopes.pop(connector_name, None)

        # Codex Cloud is a delegated coding tool, not Blob's brain. Connecting it
        # must not replace the reasoning provider — Blob keeps its own (Ollama)
        # brain and calls Codex as a friend via the `/codex` command. The stored
        # key is only used to authenticate codex_cloud connector actions.

        scope = self.connector_scope_description(project_id)
        suffix = " Your key is stored encrypted." if credentials_encrypted else ""
        if status == "connected":
            speech = f"{connector_name} is now connected {scope}.{suffix}"
        else:
            remaining = self.connector_remaining_scope_description(connector_name)
            speech = f"{connector_name} is now disconnected {scope}."
            if remaining:
                speech = f"{speech} It remains connected {remaining}."
        return AssistantResponse(
            face_state=FaceState.DONE,
            caption="Connector updated",
            speech=speech,
        )

    def connector_remaining_scope_description(self, connector_name: str) -> str:
        scopes: list[str] = []
        if self.connector_repository is None or self.connector_user_id is None:
            return ""
        global_connection = self.connector_repository.get_connection(
            self.connector_user_id,
            connector_name,
        )
        if global_connection is not None and _connector_connection_is_effectively_connected(
            global_connection
        ):
            scopes.append("globally")
        project_names = self.connector_project_scope_names(connector_name)
        scopes.extend(f"to project {name}" for name in project_names)
        return " and ".join(scopes)

    def respond_with_connector_connect_help(self, command: str) -> AssistantResponse:
        return AssistantResponse(
            face_state=FaceState.CONFUSED,
            caption="Connectors",
            speech=connector_command_help(),
        )

    def connector_credentials(
        self,
        connector_name: str,
        *,
        project_id: str | None | object = _CURRENT_PROJECT_CONTEXT,
    ) -> dict:
        """Return decrypted credentials dict for a connector, or {} if unavailable."""
        if self.connector_repository is None or self.connector_user_id is None:
            return {}
        connection = self.effective_connector_connections(project_id).get(connector_name)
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


def normalize_user_profile_memory(content: str) -> str:
    cleaned = " ".join(content.strip().split())
    if not cleaned:
        return USER_PROFILE_MEMORY_CONTENT
    if cleaned.lower().startswith(USER_PROFILE_PREFIX.lower()):
        return cleaned
    return f"{USER_PROFILE_PREFIX} {cleaned}"


def user_profile_has_details(profile: MemoryItem) -> bool:
    return normalize_user_profile_memory(profile.content) != USER_PROFILE_MEMORY_CONTENT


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


def project_context_lines(
    project: ProjectRecord | None,
    *,
    overview_note: ProjectNoteRecord | None = None,
) -> list[str]:
    if project is None:
        return ["Server current project: none."]

    lines = [
        "Server current project:",
        f"- name: {project.name}",
        f"- description: {format_task_field(project.description)}",
        f"- status: {project.status}",
    ]
    if overview_note is not None:
        lines.extend(
            [
                "Server project overview note:",
                f"- title: {overview_note.title}",
                f"- body: {format_task_field(overview_note.body)}",
            ]
        )
    return lines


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


def memory_needs_no_reminder_notice(kind: str, content: str) -> bool:
    if kind not in {"note", "routine"}:
        return False
    normalized = f" {content.lower()} "
    if re.search(r"\b(?:today|tomorrow|tonight|morning|afternoon|evening)\b", normalized):
        return True
    if re.search(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", normalized):
        return True
    if re.search(r"\b(?:at|by|before|after)\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b", normalized):
        return True
    return False


def schedule_cancel_matches(
    command: str,
    items: list[ScheduledItemRecord],
) -> list[ScheduledItemRecord]:
    if len(items) <= 1:
        return items
    query_words = {
        word
        for word in re.findall(r"[a-z0-9:]+", command.lower())
        if word not in {
            "cancel",
            "delete",
            "remove",
            "stop",
            "the",
            "a",
            "my",
            "reminder",
            "routine",
            "scheduled",
            "one",
        }
    }
    if not query_words:
        return items
    matches: list[ScheduledItemRecord] = []
    for item in items:
        haystack = " ".join(
            (
                item.spec_text,
                str(item.action.get("text") or ""),
                format_scheduled_item(item),
            )
        ).lower()
        if all(word in haystack for word in query_words):
            matches.append(item)
    return matches


def scheduled_delivery_lateness(
    scheduled_for: datetime,
    delivered_at: datetime,
) -> str:
    seconds = max(
        int(
            (
                delivered_at.astimezone(UTC) - scheduled_for.astimezone(UTC)
            ).total_seconds()
        ),
        0,
    )
    if seconds < 5:
        return "right on time"
    if seconds < 60:
        return f"{seconds} seconds late"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''} late"
    hours = minutes // 60
    remaining_minutes = minutes % 60
    if remaining_minutes:
        return (
            f"{hours} hour{'s' if hours != 1 else ''} and "
            f"{remaining_minutes} minute{'s' if remaining_minutes != 1 else ''} late"
        )
    return f"{hours} hour{'s' if hours != 1 else ''} late"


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


MAX_HISTORY_CONTENT_CHARS = 700


def history_message_with_content(speech: str, content: str | None) -> str:
    """Fold shown `content` into the history message so the model remembers
    what the user actually saw, not just the voice line. Bounded so a big
    listing cannot drown a small model's context."""
    if not content:
        return speech
    shown = content.strip()
    if len(shown) > MAX_HISTORY_CONTENT_CHARS:
        shown = shown[:MAX_HISTORY_CONTENT_CHARS].rstrip() + "\n… (truncated)"
    return f"{speech}\n[Shown to user]\n{shown}"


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
    # Keep every other contract field (content, needs_connect, current_project,
    # response_source, ...) — dropping them on a deduped repeat lied to clients.
    return replace(response, speech=speech)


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
        (
            f"- {connector_display_name(str(item['name']))}: {item['status']}"
            f" ({item.get('scope', 'none')})"
        )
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

    natural_status_phrases = {
        "what is my current task",
        "whats my current task",
        "what's my current task",
        "what am i working on",
        "what am i working on right now",
        "what are we working on",
        "current task",
        "my current task",
        "what task am i on",
        "what is the current task",
        "whats the current task",
        "what's the current task",
    }
    if command.strip().rstrip("?.!").strip() in natural_status_phrases:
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
            "Update docs/checklist.md and docs/saves/current-handoff.md after meaningful work.",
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
            "Read AGENTS.md, docs/saves/current-handoff.md, and docs/checklist.md before edits.",
            "",
        ]
    if agent == "claude":
        return [
            "Agent target: Claude",
            "Start:",
            "Read AGENTS.md, docs/saves/current-handoff.md, and docs/checklist.md before edits.",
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
            return remove_connector_scope_phrases(
                command.removeprefix(prefix).strip()
            )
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
            return (
                remove_connector_scope_phrases(parts[0].strip().lower()),
                parts[1].strip(),
            )
        if raw.lower().startswith("key="):
            return "", raw[len("key="):].strip()
        return remove_connector_scope_phrases(raw.lower().strip()), None
    return None


_CHOICE_INDEX_RE = re.compile(
    r"^(?:number\s+|option\s+|pick\s+|choose\s+|take\s+)?(\d{1,2})\s*\.?$"
)
_ORPHAN_SCOPE_ANSWER_RE = re.compile(
    r"^(?:[\w\-]{1,40}(?:\s+[\w\-]{1,40}){0,2}\s+only|globally|global)[.!?]?$",
    re.IGNORECASE,
)
_TOPIC_CHANGE_LEADS = (
    "what",
    "why",
    "how",
    "who",
    "when",
    "where",
    "wait",
    "actually",
    "hold on",
    "never mind that",
)


def _scope_answer_changes_topic(command: str) -> bool:
    normalized = " ".join(command.lower().strip().split())
    if not normalized:
        return False
    if normalized.endswith("?"):
        return True
    if any(
        normalized == lead or normalized.startswith(f"{lead} ")
        for lead in _TOPIC_CHANGE_LEADS
    ):
        return True
    if " connect " in f" {normalized} " or normalized.startswith("connect"):
        return True
    return len(normalized.split()) >= 7


def parse_choice_index(command: str) -> int | None:
    match = _CHOICE_INDEX_RE.match(command.strip())
    return int(match.group(1)) if match else None


def connector_scope_choice(command: str) -> str | None:
    normalized = " ".join(command.lower().strip().rstrip("?.!").split())
    project_phrases = {
        "this project",
        "project only",
        "just this project",
        "for this project",
        "to this project",
        "from this project",
        "in this project",
        "for the current project",
    }
    global_phrases = {
        "global",
        "globally",
        "for all projects",
        "everywhere",
    }
    if normalized in project_phrases or any(
        normalized.endswith(f" {phrase}") for phrase in project_phrases
    ):
        return "project"
    if normalized in global_phrases or any(
        normalized.endswith(f" {phrase}") for phrase in global_phrases
    ):
        return "global"
    return None


def _is_disconnect_intent(command: str) -> bool:
    normalized = " ".join(command.lower().strip().rstrip("?.!").split())
    return normalized.startswith("disconnect ") or (
        normalized.startswith("remove ") and " connector" in normalized
    )


def remove_connector_scope_phrases(value: str) -> str:
    cleaned = value.strip()
    lowered = cleaned.lower()
    suffixes = (
        " for the current project",
        " for this project",
        " from this project",
        " to this project",
        " in this project",
        " just this project",
        " project only",
        " for all projects",
        " globally",
        " global",
        " everywhere",
    )
    for suffix in suffixes:
        if lowered.endswith(suffix):
            return cleaned[: -len(suffix)].strip()
    return cleaned


def auth_type_for_runtime_connector(connector_name: str) -> str:
    # github connects with a personal access token, not an OAuth grant.
    if connector_name in {"codex_cloud", "github", "web_search"}:
        return "api_key"
    if connector_name == "calendar":
        return "oauth"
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
    if re.search(r"\b(?:list|show)\s+(?:my\s+)?notes?\b", command):
        return ServiceRequest(service_name="notes", action_name="list")

    if command in {
        "notes",
        "note list",
        "notes list",
        "list notes",
        "list note",
        "list my notes",
        "show notes",
        "show my notes",
        "my notes",
    }:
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
        display_name = connector_display_name(decision.connector_name)
        step = _connector_connect_prompt(decision.connector_name) or (
            f"Use the connector prompt for {display_name}. "
            "I do not take keys or passwords in chat."
        )
        return AssistantResponse(
            face_state=FaceState.CONCERNED,
            caption="Connect first",
            speech=f"{decision.reason} {step}",
            needs_connect=decision.connector_name,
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


def response_for_tool_result(
    request: ServiceRequest,
    result: ServiceResult,
    *,
    caption: str,
) -> AssistantResponse:
    return AssistantResponse(
        face_state=face_state_for_tool_result(result),
        caption=caption,
        speech=tool_result_voice_line(result),
        content=format_tool_result_content(request, result),
    )


def response_for_tool_execution(
    execution: ConnectorExecution,
    request: ServiceRequest,
) -> AssistantResponse:
    status = execution.decision.status
    if status in {
        ConnectorExecutionStatus.APPROVAL_REQUIRED,
        ConnectorExecutionStatus.CONNECTION_REQUIRED,
    }:
        return response_for_connector_execution(
            execution,
            caption=connector_label(request.service_name),
        )

    if status == ConnectorExecutionStatus.CONNECTOR_NOT_FOUND:
        speech = "That connector isn't in my real catalog. Nothing ran."
        face_state = FaceState.CONFUSED
    elif status == ConnectorExecutionStatus.ACTION_NOT_FOUND:
        speech = "That action isn't registered for this connector. Nothing ran."
        face_state = FaceState.CONFUSED
    elif status == ConnectorExecutionStatus.ACTION_BLOCKED:
        speech = "That action is blocked by server policy. Nothing ran."
        face_state = FaceState.CONCERNED
    else:
        speech = "That tool failed before it returned anything. The exact error's below."
        face_state = FaceState.ERROR

    return AssistantResponse(
        face_state=face_state,
        caption=connector_label(request.service_name),
        speech=speech,
        content=json.dumps(
            {
                "tool": f"{request.service_name}.{request.action_name}",
                "status": status.value,
                "reason": execution.decision.reason,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ),
    )


def tool_result_voice_line(result: ServiceResult) -> str:
    """Narrate only server-known state; exact connector data stays in content."""
    if result.status == ServiceResultStatus.SUCCESS:
        return "Done. The real result's below — one clean thing for the pile."
    if result.status == ServiceResultStatus.NO_RESULTS:
        return "Nothing came back. Kept the connector's exact answer below."
    if result.status == ServiceResultStatus.MISSING_INPUT:
        return "That tool needs one more piece before it can run. The exact gap's below."
    if result.status == ServiceResultStatus.NEEDS_CONFIG:
        return "That tool is missing server setup. The exact snag's below."
    if result.status == ServiceResultStatus.UNSUPPORTED_ACTION:
        return "That action isn't supported. Kept the connector's answer below."
    return "That tool failed. Kept the real error below; no decorative success noises."


def face_state_for_tool_result(result: ServiceResult) -> FaceState:
    if result.status == ServiceResultStatus.SUCCESS:
        return FaceState.DONE
    if result.status == ServiceResultStatus.NO_RESULTS:
        return FaceState.FOCUSED
    if result.status in {
        ServiceResultStatus.MISSING_INPUT,
        ServiceResultStatus.NEEDS_CONFIG,
        ServiceResultStatus.UNSUPPORTED_ACTION,
    }:
        return FaceState.CONFUSED
    return FaceState.ERROR


def format_tool_result_content(
    request: ServiceRequest,
    result: ServiceResult,
) -> str:
    return json.dumps(
        {
            "tool": f"{request.service_name}.{request.action_name}",
            "status": result.status.value,
            "summary": result.summary,
            "data": tool_content_value(result.data),
        },
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )


def tool_content_value(value: object) -> object:
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if isinstance(value, dict):
        return {str(key): tool_content_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [tool_content_value(item) for item in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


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


_NATURAL_CREATE_PROJECT_RE = re.compile(
    r"^(?:create|make|start)\s+(?:(?:a|another)\s+)?(?:new\s+)?project"
    r"(?:\s+(?:called|named))?\s+(.+)$",
    re.IGNORECASE,
)
_PRONOUN_ENTER_PROJECT_RE = re.compile(
    r"^(?:enter|open|go\s+into)\s+(?:it|that\s+one|that\s+project|the\s+project)$",
    re.IGNORECASE,
)
_BARE_ENTER_PROJECT_RE = re.compile(
    r"^(enter|open|go\s+into|switch\s+to|use)\s+(.+)$",
    re.IGNORECASE,
)
_RESERVED_PROJECT_WORDS = {"codex", "claude", "chatgpt", "github"}
_RENAME_PROJECT_RE = re.compile(
    r"^rename\s+(?:the\s+)?project(?:\s+(?P<old>.+?))?\s+to\s+(?P<new>.+)$",
    re.IGNORECASE,
)
_RENAME_CURRENT_PROJECT_RE = re.compile(
    r"^rename\s+(?:it|this|this\s+project|the\s+current\s+project)\s+to\s+(?P<new>.+)$",
    re.IGNORECASE,
)


def parse_project_command(
    text: str,
    command: str,
    known_projects: tuple[str, ...] = (),
) -> tuple[str, str] | None:
    raw_text = text.strip().rstrip("?.!").strip()
    command = command.strip().rstrip("?.!").strip()

    exit_phrases = {
        "leave project",
        "exit project",
        "leave the project",
        "close project",
        "go global",
        "back to global",
    }
    if command in exit_phrases:
        return "exit", ""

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
    }
    if command in plan_show_phrases:
        return "plan_show", ""

    status_phrases = {
        "how's it going",
        "hows it going",
        "how is it going",
        "how's the project going",
        "hows the project going",
        "how is the project going",
        "project status",
        "show project status",
        "what's next",
        "whats next",
        "what is next",
    }
    if command in status_phrases:
        return "status", ""

    delete_all_phrases = {
        "delete all",
        "delete everything",
        "delete all projects",
        "delete all my projects",
        "delete my projects",
        "remove all projects",
        "wipe all projects",
        "wipe the project pile",
    }
    if command in delete_all_phrases:
        return "delete_all", ""

    delete_current_phrases = {
        "delete it",
        "delete this project",
        "delete the project",
        "delete current project",
        "remove this project",
    }
    if command in delete_current_phrases:
        return "delete_current", ""

    delete_prefixes = (
        "delete project ",
        "/delete project ",
        "remove project ",
        "/remove project ",
        "delete the project ",
    )
    for prefix in delete_prefixes:
        if command.startswith(prefix):
            name = raw_text[len(prefix):].strip().strip("\"'").strip()
            return ("delete", name) if name else None

    rename_current_match = _RENAME_CURRENT_PROJECT_RE.match(raw_text)
    if rename_current_match:
        new_name = clean_project_name_payload(rename_current_match.group("new"))
        if new_name:
            return "rename", f"\n{new_name}"
    rename_match = _RENAME_PROJECT_RE.match(raw_text)
    if rename_match:
        old_name = (rename_match.group("old") or "").strip().strip("\"'").strip()
        new_name = clean_project_name_payload(rename_match.group("new"))
        if new_name:
            return "rename", f"{old_name}\n{new_name}"

    project_prefixes = (
        "create project ",
        "/create project ",
        "new project ",
        "/new project ",
    )
    for prefix in project_prefixes:
        if command.startswith(prefix):
            name = clean_project_name_payload(raw_text[len(prefix):].strip())
            return ("create", name) if name else None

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
            connector_marker = " add connector "
            if connector_marker in raw_lower:
                marker_index = raw_lower.index(connector_marker)
                project_name = raw[:marker_index].strip()
                connector_name = raw[marker_index + len(connector_marker):].strip()
                if project_name and connector_name:
                    return "add_connector", f"{connector_name} {project_name}"
            if raw_lower.startswith("note "):
                return "note_in_project", raw.strip()
            return "show", raw

    natural_create_match = _NATURAL_CREATE_PROJECT_RE.match(raw_text)
    if natural_create_match:
        name = clean_project_name_payload(natural_create_match.group(1))
        if name and name.lower() not in {"called", "named"}:
            return "create", name

    if _PRONOUN_ENTER_PROJECT_RE.match(command):
        return "enter_last", ""

    bare_enter_match = _BARE_ENTER_PROJECT_RE.match(raw_text)
    if bare_enter_match:
        verb = bare_enter_match.group(1).lower()
        name = bare_enter_match.group(2).strip()
        name_lower = name.lower()
        if name_lower in known_projects:
            if verb == "enter" or name_lower not in _RESERVED_PROJECT_WORDS:
                return "enter", name
        elif verb == "enter" and len(name.split()) <= 3:
            return "enter", name

    return None


def clean_project_name_payload(payload: str) -> str:
    name = payload.strip().strip("\"'").strip()
    lowered = name.lower()
    leads = (
        "that is called ",
        "that's called ",
        "thats called ",
        "it is called ",
        "it's called ",
        "its called ",
        "called ",
        "named ",
    )
    for lead in leads:
        if lowered.startswith(lead):
            return name[len(lead):].strip().strip("\"'").strip()
    if lowered in {"called", "named"}:
        return ""
    return name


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


def _find_project_overview_note(
    notes: list[ProjectNoteRecord],
) -> ProjectNoteRecord | None:
    for note in notes:
        if note.title.strip().lower() == PROJECT_OVERVIEW_NOTE_TITLE.lower():
            return note
        if any(tag.strip().lower() == "overview" for tag in note.tags):
            return note
    return None


def default_project_overview_body(project: ProjectRecord) -> str:
    purpose = project.description.strip() or "Not written yet."
    return "\n".join(
        [
            f"Project: {project.name}",
            f"Purpose: {purpose}",
            "What Blob should keep in mind: Not written yet.",
        ]
    )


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
    connectors: list[str],
    notes: list[ProjectNoteRecord],
) -> str:
    lines = [
        f"Project: {project.name}",
        f"Status: {project.status}",
    ]
    if project.description:
        lines.append(f"Description: {project.description}")
    overview_note = _find_project_overview_note(notes)
    if overview_note is not None and overview_note.body.strip():
        lines.append("Overview:")
        lines.extend(f"  {line}" for line in overview_note.body.strip().splitlines())
    if connectors:
        conn_names = ", ".join(connectors)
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
        "platform.openai.com/api-keys, then use the Codex connector prompt. Keys go "
        "to that prompt, not chat, so they stay out of your shell history. Once "
        "connected, Blob can delegate coding work through Codex."
    ),
}


def _connector_connect_prompt(connector_name: str) -> str | None:
    return _CONNECTOR_CONNECT_PROMPTS.get(connector_name)


_CONNECTORS_REQUIRING_STORED_CREDENTIALS = {"codex_cloud"}

_CONNECTOR_DISPLAY_NAMES: dict[str, str] = {
    "codex_cloud": "Codex",
    "elevenlabs": "Blob voice",
    "local_tts": "local voice",
    "rss": "RSS news",
    "web_search": "web search",
}

# Card-title labels for client connector components; distinct from the
# lowercase speech display names above.
_CONNECTOR_LABELS: dict[str, str] = {
    "codex_cloud": "Codex",
    "elevenlabs": "Voice",
    "github": "GitHub",
    "local_tts": "Local Voice",
    "rss": "RSS News",
    "web_search": "Web Search",
}

_CONNECTOR_KEY_URLS: dict[str, str] = {
    "codex_cloud": "https://platform.openai.com/api-keys",
    "github": "https://github.com/settings/tokens",
    "web_search": "https://brave.com/search/api/",
}


def connector_display_name(connector_name: str) -> str:
    return _CONNECTOR_DISPLAY_NAMES.get(
        connector_name,
        connector_name.replace("_", " "),
    )


def connector_label(connector_name: str) -> str:
    return _CONNECTOR_LABELS.get(
        connector_name,
        connector_name.replace("_", " ").title(),
    )


def connector_key_url(connector_name: str) -> str | None:
    if auth_type_for_runtime_connector(connector_name) != "api_key":
        return None
    return _CONNECTOR_KEY_URLS.get(connector_name)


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
    "rss": "rss",
    "rss news": "rss",
    "news feed": "rss",
    "web search": "web_search",
    "websearch": "web_search",
    "web_search": "web_search",
}


def _is_connect_intent(command: str) -> bool:
    """True for a connect request verb, but not 'connected'/'connection' status talk."""
    return bool(re.search(r"\b(connect|hook(?:ed)? up)\b", command))


_TIME_QUESTION_PHRASES = {
    "what time is it",
    "what's the time",
    "whats the time",
    "what is the time",
    "do you know what time it is",
    "got the time",
}
_DATE_QUESTION_PHRASES = {
    "what day is it",
    "what day is today",
    "what date is it",
    "what's the date",
    "whats the date",
    "what is the date",
    "what's the date today",
    "whats the date today",
    "what is today's date",
    "what's today's date",
    "whats todays date",
    "what is todays date",
}
_CONNECTOR_INVENTORY_PHRASES = {
    "what connectors do i have",
    "which connectors do i have",
    "what connectors are there",
    "what connectors do you have",
    "what connectors are connected",
    "list my connectors",
    "show my connectors",
    "my connectors",
    "what tools do i have",
    "what services do i have",
    "what can i connect",
    "what can you connect to",
}


def respond_to_time_question(
    command: str,
    now: datetime | None = None,
) -> AssistantResponse | None:
    """Answer time/date questions from the server clock, never the model."""
    normalized = command.strip().rstrip("?.!").strip()
    if normalized in _TIME_QUESTION_PHRASES:
        moment = now or datetime.now()
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Clock",
            speech=(
                f"It's {moment:%H:%M} on {moment:%A}, "
                f"{moment:%B} {moment.day}. Server clock, not a guess."
            ),
        )
    if normalized in _DATE_QUESTION_PHRASES:
        moment = now or datetime.now()
        return AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Calendar",
            speech=f"It's {moment:%A}, {moment:%B} {moment.day}, {moment.year}.",
        )
    return None


_NAME_CAPTURE_QUESTION_LEADS = {
    "what", "who", "why", "how", "when", "where", "which",
    "can", "could", "do", "does", "is", "are", "will", "would",
    "show", "list", "help",
}


def _interrupts_name_capture(command: str) -> bool:
    stripped = command.strip()
    if stripped.endswith("?"):
        return True
    first_word = stripped.split(" ", 1)[0].rstrip(",") if stripped else ""
    return first_word in _NAME_CAPTURE_QUESTION_LEADS


_CODEX_THIS_TASK_RE = re.compile(r"\b(?:this|the|current|my)\s+task\b")
_CLAUDE_HANDOFF_RE = re.compile(
    r"\b(?:ask|have|get|tell)\s+claude\b"
    r"|\breview\s+(?:this\s+|it\s+|that\s+)?with\s+claude\b"
    r"|\b(?:hand|send|give)\s+(?:this|it|that)\s+(?:over\s+)?to\s+claude\b"
    r"|\bclaude\s+(?:should\s+)?review\b"
)
_CODEX_KEY_HEALTH_ACTION_RE = re.compile(
    r"\b(?:ping|check|test|verify)\b.*\b(?:codex|chatgpt|openai)\b"
    r".*\b(?:key|api|token)\b"
)
_CODEX_KEY_HEALTH_STATE_RE = re.compile(
    r"\b(?:codex|chatgpt|openai)\b.*\b(?:key|api|token)\b.*"
    r"\b(?:live|alive|working|works|work|valid|ok|okay|good|dead|expired|broken)\b"
)
# Anchored at the end so "is codex working?" is a health question while
# "is codex working on the task" stays a conversation about the work.
_CODEX_UP_QUESTION_RE = re.compile(
    r"\b(?:codex|chatgpt|openai)\b\s+(?:still\s+)?"
    r"(?:working|works|up|alive|live|down|dead|broken)$"
)


def _is_codex_key_health_question(command: str) -> bool:
    command = command.strip().rstrip("?.!").strip()
    return bool(
        _CODEX_KEY_HEALTH_ACTION_RE.search(command)
        or _CODEX_KEY_HEALTH_STATE_RE.search(command)
        or _CODEX_UP_QUESTION_RE.search(command)
    )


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
                "Correction. That model reply did not create a routine or scheduled job. "
                "No persisted schedule result exists for it."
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
    # Generous on purpose: this matcher only decides that the user's message
    # is tool-adjacent, which switches OFF the casual name-drop guard. A false
    # positive here just lets the model answer normally.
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
        "search",
        "codex",
        "chatgpt",
        "openai",
        "notes",
        "note",
        "weather",
        "news",
        "rss",
        "voice",
        "tool",
        "tools",
        "mcp",
        "service",
    )
    return any(marker in normalized_text for marker in markers)


def should_keep_connectors_quiet(command: str) -> bool:
    normalized = " ".join(command.lower().split())
    if not normalized:
        return False
    if asks_about_capability(normalized) or mentions_connector_or_work_tool(normalized):
        return False
    if _coding_request_prompt(normalized, normalized) is not None:
        return False
    if _github_pr_phrasing(normalized):
        return False
    coding_context_markers = (
        "code",
        "coding",
        "repo",
        "repository",
        "pull request",
        " pr ",
        "commit",
        "branch",
        "bug",
        "test",
        "typescript",
        "python",
        "react",
    )
    if any(marker in f" {normalized} " for marker in coding_context_markers):
        return False
    return True


def mentions_known_connector_or_service(
    speech: str,
    service_names: list[str],
) -> bool:
    normalized = " ".join(speech.lower().split())
    if not normalized:
        return False
    generic_markers = (
        "connector",
        "connectors",
        "tool catalog",
        "tools like",
    )
    if any(marker in normalized for marker in generic_markers):
        return True

    proper_names = ("codex", "chatgpt", "openai", "github", "git hub", "elevenlabs")
    for name in proper_names:
        if re.search(rf"\b{re.escape(name)}\b", normalized):
            return True

    # Everyday service words (notes, files, weather, calendar, web search…)
    # only count as a name-drop next to connect-speak. A normal sentence like
    # "I kept notes on that" must never be treated as connector promotion.
    if "connect" not in normalized and "hook up" not in normalized:
        return False

    names = set(service_names)
    names.update(_CONNECTOR_ALIASES)
    names.update(connector_display_name(name).lower() for name in service_names)
    for name in names:
        label = str(name).replace("_", " ").lower().strip()
        if label and re.search(rf"\b{re.escape(label)}\b", normalized):
            return True
    return False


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


def autopilot_max_cycles() -> int:
    """How many task cycles one autopilot session may run.

    Defaults to 1 — a single supervised cycle — until trust in the loop grows.
    A non-positive or unparseable value falls back to 1 so the loop can never
    be silently disabled or set to churn forever.
    """
    raw = os.environ.get("BLOB_AUTOPILOT_MAX_CYCLES", "").strip()
    if not raw:
        return 1
    try:
        value = int(raw)
    except ValueError:
        return 1
    return value if value > 0 else 1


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
