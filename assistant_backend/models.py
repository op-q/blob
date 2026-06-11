from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from .assistant import FaceState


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
class ModelRequest:
    messages: list[ConversationMessage]
    available_services: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ModelResponse:
    speech: str
    suggested_face_state: FaceState = FaceState.SPEAKING
    requested_service: str | None = None
    requested_action: str | None = None


class LanguageModelProvider(Protocol):
    name: str

    def generate(self, request: ModelRequest) -> ModelResponse:
        """Generate an assistant response without owning application behavior."""


class OfflineModelProvider:
    name = "offline"

    def generate(self, request: ModelRequest) -> ModelResponse:
        latest_user_message = next(
            (
                message.content
                for message in reversed(request.messages)
                if message.role == MessageRole.USER
            ),
            "",
        )

        if not latest_user_message:
            return ModelResponse(
                speech="I am listening.",
                suggested_face_state=FaceState.LISTENING,
            )

        return ModelResponse(
            speech=f"I heard: {latest_user_message}",
            suggested_face_state=FaceState.SPEAKING,
        )
