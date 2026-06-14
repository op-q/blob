from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import re
from typing import Protocol

from server.assistant_api.session import FaceState


class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


@dataclass(frozen=True)
class ConversationMessage:
    role: MessageRole
    content: str


@dataclass(frozen=True)
class ReasoningRequest:
    messages: list[ConversationMessage]
    available_services: list[str] = field(default_factory=list)
    likely_services: list[str] = field(default_factory=list)
    wants_personality_design: bool = False
    work_scope: str = "none"
    explicit_work_capture: bool = False


@dataclass(frozen=True)
class ReasoningResponse:
    speech: str
    suggested_face_state: FaceState = FaceState.SPEAKING
    requested_service: str | None = None
    requested_action: str | None = None


class ReasoningProvider(Protocol):
    name: str

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        """Suggest assistant speech without owning product behavior."""


class OfflineReasoningProvider:
    name = "offline"

    def generate(self, request: ReasoningRequest) -> ReasoningResponse:
        latest_user_message = next(
            (
                message.content
                for message in reversed(request.messages)
                if message.role == MessageRole.USER
            ),
            "",
        )

        if not latest_user_message:
            return ReasoningResponse(
                speech="I am listening.",
                suggested_face_state=FaceState.LISTENING,
            )

        learned_meaning = parse_meaning_statement(latest_user_message)
        if learned_meaning is not None:
            term, meaning = learned_meaning
            return ReasoningResponse(
                speech=f"Got it. I will treat \"{term}\" as meaning {meaning}.",
                suggested_face_state=FaceState.HAPPY,
            )

        known_term = parse_do_you_know(latest_user_message)
        if known_term is not None:
            meaning = meaning_from_history(known_term, request.messages)
            if meaning is not None:
                return ReasoningResponse(
                    speech=f"Yes. In this conversation, \"{known_term}\" means {meaning}.",
                    suggested_face_state=FaceState.SPEAKING,
                )

            return ReasoningResponse(
                speech=(
                    f"I might, but I do not have a stored meaning for \"{known_term}\" "
                    "yet. Tell me what you mean by it and I will use that in this conversation."
                ),
                suggested_face_state=FaceState.SPEAKING,
            )

        if is_greeting(latest_user_message):
            return ReasoningResponse(
                speech="Hey. I am here. What are we working on?",
                suggested_face_state=FaceState.HAPPY,
            )

        if request.wants_personality_design or asks_about_personality(latest_user_message):
            return ReasoningResponse(
                speech=(
                    "Yes. You can talk to me directly about my personality, and the "
                    "server will keep those decisions in the personality docs and "
                    "prompt spec. I would design it in layers: temperament, warmth, "
                    "directness, humor, disagreement style, uncertainty, boundaries, "
                    "and how I should shift between exploring with you and helping "
                    "you execute."
                ),
                suggested_face_state=FaceState.FOCUSED,
            )

        if request.likely_services:
            return ReasoningResponse(
                speech=connector_need_response(
                    latest_user_message,
                    request.likely_services,
                ),
                suggested_face_state=FaceState.FOCUSED,
            )

        if asks_open_question(latest_user_message):
            return ReasoningResponse(
                speech=discussion_response(latest_user_message),
                suggested_face_state=FaceState.THINKING,
            )

        return ReasoningResponse(
            speech=best_effort_response(latest_user_message),
            suggested_face_state=FaceState.SPEAKING,
        )


def asks_open_question(message: str) -> bool:
    normalized = message.lower()
    return normalized.endswith("?") or any(
        marker in normalized
        for marker in (
            "what do you think",
            "how should",
            "why",
            "discuss",
            "talk through",
            "help me think",
        )
    )


def asks_about_personality(message: str) -> bool:
    normalized = message.lower()
    return any(
        marker in normalized
        for marker in (
            "personality",
            "voice",
            "tone",
            "character",
            "temperament",
        )
    )


def is_greeting(message: str) -> bool:
    normalized = normalize(message)
    return normalized in {
        "hey",
        "hi",
        "hello",
        "yo",
        "sup",
        "what's up",
        "whats up",
    }


def parse_do_you_know(message: str) -> str | None:
    normalized = normalize(message)
    match = re.fullmatch(r"do you know (?P<term>.+)", normalized)
    if match is None:
        return None

    return match.group("term").strip()


def parse_meaning_statement(message: str) -> tuple[str, str] | None:
    normalized = normalize(message)
    match = re.fullmatch(r"(?P<term>.+?) means (?P<meaning>.+)", normalized)
    if match is None:
        return None

    return match.group("term").strip(), match.group("meaning").strip()


def meaning_from_history(
    term: str,
    messages: list[ConversationMessage],
) -> str | None:
    for message in reversed(messages):
        if message.role != MessageRole.USER:
            continue

        parsed = parse_meaning_statement(message.content)
        if parsed is None:
            continue

        known_term, meaning = parsed
        if known_term == term:
            return meaning

    return None


def normalize(message: str) -> str:
    return " ".join(message.lower().strip().rstrip(".!?").split())


def discussion_response(message: str) -> str:
    return (
        "I can discuss that with you. Locally, I am still using the offline "
        "discussion provider, so I can structure the conversation but not reason "
        "with a hosted model yet. My first take: separate the decision into "
        "what you want, what constraints matter, and what would make the answer "
        f"feel right in practice. For this: {message}"
    )


def connector_need_response(message: str, likely_services: list[str]) -> str:
    services = ", ".join(f"connector.{service}" for service in likely_services)
    return (
        f"My read is that this may need {services}. I can talk through the plan "
        "and identify the action, but the server should decide whether the "
        "connector exists, whether approval is required, and what result comes "
        f"back. For this request, I would first clarify the exact outcome: {message}"
    )


def best_effort_response(message: str) -> str:
    return (
        "I am not sure yet, but I can work with that. Give me one more detail "
        "or tell me what outcome you want, and I will help shape it."
    )
