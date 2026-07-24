from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import time
from typing import TYPE_CHECKING
from uuid import uuid4

from .personality import DEFAULT_VOICE_PROFILE, VoiceProfile
from .runtime import AssistantRuntime
from .session import AssistantResponse, AssistantSession, FaceState, TerminalMessage
from .turns import TurnAction, TurnDecision, TurnManager

if TYPE_CHECKING:
    from server.auth.services import EmailOtpAuthService


@dataclass(frozen=True)
class LiveServerEvent:
    type: str
    payload: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "type": self.type,
            "payload": self.payload,
        }


@dataclass
class LiveConversationSession:
    id: str
    assistant_session: AssistantSession
    user_id: str | None = None
    turn_manager: TurnManager = field(default_factory=TurnManager)

    @property
    def mic_open(self) -> bool:
        return self.assistant_session.awake

    def opening_events(self) -> list[LiveServerEvent]:
        response = self.assistant_session.opening_response()
        return [
            self._event("session.created", awake=False, mic_open=False),
            self._face_event(response),
            self._response_event(response),
        ]

    def status_events(self) -> list[LiveServerEvent]:
        return [
            self._event(
                "session.status",
                awake=self.assistant_session.awake,
                mic_open=self.mic_open,
                face_state=self.assistant_session.face_state.value,
            )
        ]

    def proactive_response_events(
        self,
        response: AssistantResponse,
    ) -> list[LiveServerEvent]:
        return [
            self._face_event(response),
            self._response_event(response),
        ]

    def handle_client_event(
        self,
        raw_event: dict[str, object],
    ) -> list[LiveServerEvent]:
        event_type = event_type_from(raw_event)

        if event_type in {"ping", "session.status"}:
            return self.status_events()

        if event_type in {"session.wake", "wake"}:
            return self.wake()

        if event_type in {"session.sleep", "sleep"}:
            return self.sleep()

        if event_type == "audio.chunk":
            return self.accept_audio_chunk(raw_event)

        if event_type == "assistant.speech.started":
            return self.assistant_speech_started()

        if event_type in {"assistant.speech.ended", "assistant.speech.cancelled"}:
            return self.assistant_speech_ended()

        if event_type == "transcript.partial":
            return self.handle_partial_transcript(raw_event)

        if event_type == "transcript.final":
            return self.handle_final_transcript(raw_event)

        if event_type == "user.text":
            return self.respond_to_text(extract_text(raw_event), mode="text")

        return [
            self._event(
                "error",
                code="unknown_event",
                message=f'Unknown live event type "{event_type}".',
            )
        ]

    def wake(self) -> list[LiveServerEvent]:
        if self.assistant_session.awake:
            return [
                *self.status_events(),
                self._event("listening.started", mic_open=True),
            ]

        response = self.assistant_session.respond(TerminalMessage(text="blob"))
        return [
            self._event("session.awake", awake=True, mic_open=True),
            self._face_event(response),
            self._event("listening.started", mic_open=True),
            self._response_event(response),
        ]

    def sleep(self) -> list[LiveServerEvent]:
        if not self.assistant_session.awake:
            return [
                *self.status_events(),
                self._event("listening.stopped", mic_open=False),
            ]

        response = self.assistant_session.respond(TerminalMessage(text="sleep"))
        self.turn_manager.mark_assistant_finished()
        return [
            self._event("session.sleeping", awake=False, mic_open=False),
            self._face_event(response),
            self._event("listening.stopped", mic_open=False),
            self._response_event(response),
        ]

    def respond_to_text(self, text: str, mode: str) -> list[LiveServerEvent]:
        if not text.strip():
            return [
                self._event(
                    "error",
                    code="empty_text",
                    message="A live transcript event needs text.",
                )
            ]

        if not self.assistant_session.awake:
            return [
                self._event(
                    "error",
                    code="session_sleeping",
                    message="Blob is sleeping. Wake the session before sending speech.",
                ),
                self._event("listening.stopped", mic_open=False),
            ]

        response = self.assistant_session.respond(
            TerminalMessage(text=text.strip(), mode=mode)
        )
        events = [
            self._event("transcript.accepted", text=text.strip(), mode=mode),
            self._event(
                "face_state.changed",
                face_state=FaceState.THINKING.value,
                caption="Thinking",
                mic_open=True,
            ),
            self._face_event(response),
            self._response_event(response),
        ]

        if self.mic_open:
            events.append(self._event("listening.started", mic_open=True))
        else:
            events.append(self._event("session.sleeping", awake=False, mic_open=False))
            events.append(self._event("listening.stopped", mic_open=False))

        return events

    def assistant_speech_started(self) -> list[LiveServerEvent]:
        self.turn_manager.mark_assistant_speaking()
        return [
            self._event(
                "assistant.speech.started",
                floor="assistant",
                mic_open=self.mic_open,
                overlap_allowed=True,
            )
        ]

    def assistant_speech_ended(self) -> list[LiveServerEvent]:
        self.turn_manager.mark_assistant_finished()
        events = [
            self._event(
                "assistant.speech.ended",
                floor="open" if self.mic_open else "none",
                mic_open=self.mic_open,
            )
        ]
        if self.mic_open:
            events.append(self._event("listening.started", mic_open=True))

        return events

    def handle_partial_transcript(
        self,
        raw_event: dict[str, object],
    ) -> list[LiveServerEvent]:
        text = extract_text(raw_event)
        if not self.assistant_session.awake:
            return self.sleeping_error_events()

        decision = self.turn_manager.decide_transcript(
            text,
            duration_ms=extract_duration_ms(raw_event),
            is_final=False,
        )
        return self.turn_decision_events(
            decision,
            text=text,
            duration_ms=extract_duration_ms(raw_event),
            is_final=False,
        )

    def handle_final_transcript(
        self,
        raw_event: dict[str, object],
    ) -> list[LiveServerEvent]:
        text = extract_text(raw_event)
        if not text.strip():
            return [
                self._event(
                    "error",
                    code="empty_text",
                    message="A live transcript event needs text.",
                )
            ]

        if not self.assistant_session.awake:
            return self.sleeping_error_events()

        duration_ms = extract_duration_ms(raw_event)
        decision = self.turn_manager.decide_transcript(
            text,
            duration_ms=duration_ms,
            is_final=True,
        )
        events = self.turn_decision_events(
            decision,
            text=text,
            duration_ms=duration_ms,
            is_final=True,
        )

        if decision.route_to_runtime:
            events.extend(self.respond_to_text(text, mode="voice"))
        elif self.mic_open:
            events.append(self._event("listening.started", mic_open=True))

        return events

    def turn_decision_events(
        self,
        decision: TurnDecision,
        *,
        text: str,
        duration_ms: int,
        is_final: bool,
    ) -> list[LiveServerEvent]:
        payload = {
            "text": text.strip(),
            "duration_ms": duration_ms,
            "final": is_final,
            "reason": decision.reason,
            "mic_open": self.mic_open,
        }

        if decision.action == TurnAction.ACCEPT:
            if is_final:
                return []

            return [
                self._event(
                    "transcript.partial.accepted",
                    floor="user",
                    **payload,
                )
            ]

        if decision.action == TurnAction.BACKCHANNEL:
            return [
                self._event(
                    "backchannel.accepted",
                    floor="assistant",
                    assistant_action="continue",
                    **payload,
                )
            ]

        if decision.action == TurnAction.CANDIDATE:
            return [
                self._event(
                    "barge_in.candidate",
                    floor="assistant",
                    assistant_action="continue",
                    **payload,
                )
            ]

        if decision.action == TurnAction.DUCK:
            return [
                self._event(
                    "barge_in.candidate",
                    floor="assistant",
                    assistant_action="duck",
                    **payload,
                ),
                self._event(
                    "assistant.speech.duck",
                    floor="assistant",
                    **payload,
                ),
            ]

        if decision.action == TurnAction.YIELD:
            events = [
                self._event(
                    "barge_in.confirmed",
                    floor="user",
                    assistant_action="cancel",
                    **payload,
                )
            ]
            if decision.cancel_assistant_speech:
                events.append(
                    self._event(
                        "assistant.speech.cancel",
                        floor="user",
                        **payload,
                    )
                )

            return events

        return []

    def accept_audio_chunk(self, raw_event: dict[str, object]) -> list[LiveServerEvent]:
        if not self.mic_open:
            return [
                self._event(
                    "audio.ignored",
                    reason="session_sleeping",
                    mic_open=False,
                ),
                self._event("listening.stopped", mic_open=False),
            ]

        return [
            self._event(
                "audio.chunk.received",
                bytes=audio_chunk_size(raw_event),
                stt_status="not_configured",
                mic_open=True,
            )
        ]

    def sleeping_error_events(self) -> list[LiveServerEvent]:
        return [
            self._event(
                "error",
                code="session_sleeping",
                message="Blob is sleeping. Wake the session before sending speech.",
            ),
            self._event("listening.stopped", mic_open=False),
        ]

    def _event(self, event_type: str, **payload: object) -> LiveServerEvent:
        payload.setdefault("session_id", self.id)
        return LiveServerEvent(event_type, payload)

    def _face_event(self, response: AssistantResponse) -> LiveServerEvent:
        return self._event(
            "face_state.changed",
            **assistant_face_payload(response),
            mic_open=self.mic_open,
        )

    def _response_event(self, response: AssistantResponse) -> LiveServerEvent:
        return self._event(
            "assistant.response",
            **assistant_response_payload(response, fallback_session_id=self.id),
            mic_open=self.mic_open,
        )


@dataclass
class LiveSessionManager:
    runtime_factory: Callable[[], AssistantRuntime] = AssistantRuntime
    auth_service_factory: Callable[[], "EmailOtpAuthService | None"] | None = None
    voice_profile: VoiceProfile | None = DEFAULT_VOICE_PROFILE
    ttl_seconds: float = 60 * 60
    max_sessions: int = 256
    clock: Callable[[], float] = time.monotonic
    sessions: dict[str, LiveConversationSession] = field(default_factory=dict)
    touched_at: dict[str, float] = field(default_factory=dict)

    def create(
        self,
        session_id: str | None = None,
        *,
        runtime_factory: Callable[[], AssistantRuntime] | None = None,
        user_id: str | None = None,
    ) -> LiveConversationSession:
        self.prune_expired()
        live_session_id = session_id or str(uuid4())
        if live_session_id in self.sessions:
            raise ValueError(f'Live session "{live_session_id}" already exists.')
        if len(self.sessions) >= self.max_sessions:
            self.discard_oldest()

        auth_service = (
            self.auth_service_factory() if self.auth_service_factory is not None else None
        )
        session = LiveConversationSession(
            id=live_session_id,
            assistant_session=AssistantSession(
                auth_service=auth_service,
                runtime=(runtime_factory or self.runtime_factory)(),
                voice_profile=self.voice_profile,
            ),
            user_id=user_id,
        )
        self.sessions[live_session_id] = session
        self.touched_at[live_session_id] = self.clock()
        return session

    def get(self, session_id: str) -> LiveConversationSession | None:
        self.prune_expired()
        session = self.sessions.get(session_id)
        if session is not None:
            self.touched_at[session_id] = self.clock()
        return session

    def discard(self, session_id: str) -> None:
        self.sessions.pop(session_id, None)
        self.touched_at.pop(session_id, None)

    def prune_expired(self) -> None:
        if self.ttl_seconds <= 0:
            return

        cutoff = self.clock() - self.ttl_seconds
        expired = [
            session_id
            for session_id, touched_at in self.touched_at.items()
            if touched_at < cutoff
        ]
        for session_id in expired:
            self.discard(session_id)

    def discard_oldest(self) -> None:
        if not self.touched_at:
            return

        oldest_session_id = min(
            self.touched_at,
            key=lambda session_id: self.touched_at[session_id],
        )
        self.discard(oldest_session_id)


def event_type_from(raw_event: dict[str, object]) -> str:
    value = raw_event.get("type")
    if isinstance(value, str) and value.strip():
        return value.strip()

    return "unknown"


def extract_text(raw_event: dict[str, object]) -> str:
    direct_text = raw_event.get("text")
    if isinstance(direct_text, str):
        return direct_text

    payload = raw_event.get("payload")
    if isinstance(payload, dict):
        payload_text = payload.get("text") or payload.get("transcript")
        if isinstance(payload_text, str):
            return payload_text

    return ""


def audio_chunk_size(raw_event: dict[str, object]) -> int:
    payload = raw_event.get("payload")
    value = raw_event.get("audio") or raw_event.get("pcm") or raw_event.get("chunk")
    if value is None and isinstance(payload, dict):
        value = payload.get("audio") or payload.get("pcm") or payload.get("chunk")

    if isinstance(value, (str, bytes, list)):
        return len(value)

    return 0


def extract_duration_ms(raw_event: dict[str, object]) -> int:
    duration = raw_event.get("duration_ms")
    payload = raw_event.get("payload")
    if duration is None and isinstance(payload, dict):
        duration = payload.get("duration_ms")

    if isinstance(duration, int):
        return max(duration, 0)

    if isinstance(duration, float):
        return max(int(duration), 0)

    return 0


def assistant_response_payload(
    response: AssistantResponse,
    fallback_session_id: str,
) -> dict[str, object]:
    payload = {
        "face_state": response.face_state.value,
        "caption": response.caption,
        "speech": response.speech,
        "content": response.content,
        "blocks": response.blocks,
        "user_id": response.user_id,
        "session_id": response.session_id or fallback_session_id,
        "needs_connect": response.needs_connect,
        "current_project": response.current_project,
        "response_source": response.response_source,
    }
    add_visual_response_fields(payload, response)
    return payload


def assistant_face_payload(response: AssistantResponse) -> dict[str, object]:
    payload: dict[str, object] = {
        "face_state": response.face_state.value,
        "caption": response.caption,
    }
    add_visual_response_fields(payload, response)
    return payload


def add_visual_response_fields(
    payload: dict[str, object],
    response: AssistantResponse,
) -> None:
    optional_fields = (
        "energy",
        "prop",
        "face_variant",
        "face_intensity",
    )
    for field_name in optional_fields:
        value = getattr(response, field_name)
        if value is not None:
            payload[field_name] = value
