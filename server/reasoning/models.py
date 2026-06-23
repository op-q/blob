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
                    "Fair hit. I was defining decals, not a personality. Better "
                    "starting point: stable habits under pressure: what Blob "
                    "notices, refuses, risks, repeats, and how it recovers when "
                    "it sounds fake."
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
            speech=best_effort_response(
                latest_user_message,
                history=request.messages,
            ),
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
    normalized = normalize(message)

    if any(marker in normalized for marker in ("dumb", "stupid", "boring")):
        return (
            "Yeah. That answer had plastic on it. I need sharper ears and fewer "
            "brochure noises."
        )

    if "hard" in normalized or "difficult" in normalized:
        return (
            "It is hard because too many pieces are trying to enter one door. "
            "Pick the one that bites first."
        )

    if "why" in normalized:
        return (
            "Something is repeating under it. I would look there first; that is "
            "usually where the hinge is hiding."
        )

    if "how" in normalized:
        return (
            "First move: make the next step tiny enough to do now. Big plans "
            "are allowed, but they have to fit through a small door."
        )

    return (
        "I would start with the part that keeps biting, then make the next move "
        "small enough to finish."
    )


def connector_need_response(message: str, likely_services: list[str]) -> str:
    services = ", ".join(f"connector.{service}" for service in likely_services)
    return (
        f"My read is that this may need {services}. I can talk through the plan "
        "and identify the action, but the server should decide whether the "
        "connector exists, whether approval is required, and what result comes "
        f"back. For this request, I would first clarify the exact outcome: {message}"
    )


def best_effort_response(
    message: str,
    history: list[ConversationMessage] | None = None,
) -> str:
    normalized = normalize(message)
    context = recent_user_context(history or [], exclude=message)

    if normalized in {"idk", "i dont know", "i don't know", "dunno"}:
        return (
            "Then I will pick. Start with the nearest messy bit and make it "
            "smaller."
        )

    if is_tiny_fragment(normalized):
        if context:
            return (
                f"That came in sideways. I am keeping it with \"{context}\"."
            )
        return "That came in sideways. I am still here."

    if any(marker in normalized for marker in ("stupid", "boring", "dumb")):
        return (
            "Yeah. Too much polished mush. I need to cut the brochure voice and "
            "answer like I am awake."
        )

    if any(marker in normalized for marker in ("quirky", "fun", "personality")):
        return (
            "Personality is not sprinkles. It is habits: what I notice, what I "
            "refuse, and how I recover."
        )

    if "model" in normalized:
        return (
            "Yes. The model is the engine. Blob is the little machine around it: "
            "rules, memory, tools, face, timing."
        )

    if any(marker in normalized for marker in ("make this better", "improve this", "fix this")):
        return (
            "First cut: remove the sentence that sounds like a help desk. Then "
            "make one sharp move."
        )

    if context:
        return (
            f"I am keeping this with \"{context}\". Next move: make the nearest "
            "rough edge smaller."
        )

    return "I will pick the nearest edge and work from there."


def is_tiny_fragment(normalized: str) -> bool:
    return 0 < len(normalized) <= 3 and normalized not in {"hey", "hi", "yo", "sup"}


def recent_user_context(
    messages: list[ConversationMessage],
    *,
    exclude: str,
) -> str:
    excluded = normalize(exclude)
    for message in reversed(messages):
        if message.role != MessageRole.USER:
            continue

        content = message.content.strip()
        if not content or normalize(content) == excluded:
            continue

        compact = " ".join(content.split())
        if len(compact) > 70:
            compact = f"{compact[:67].rstrip()}..."
        return compact

    return ""
