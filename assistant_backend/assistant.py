from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

WAKE_WORD = "blob"

if TYPE_CHECKING:
    from .personality import VoiceProfile
    from .runtime import AssistantRuntime


class FaceState(StrEnum):
    SLEEPING = "sleeping"
    WAKING = "waking"
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    HAPPY = "happy"
    CONFUSED = "confused"
    CONCERNED = "concerned"
    FOCUSED = "focused"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    WORKING = "working"
    ERROR = "error"
    DONE = "done"


@dataclass(frozen=True)
class AssistantResponse:
    face_state: FaceState
    caption: str
    speech: str


@dataclass(frozen=True)
class TerminalMessage:
    text: str
    mode: str = "text"


@dataclass
class AssistantSession:
    awake: bool = False
    face_state: FaceState = FaceState.SLEEPING
    runtime: "AssistantRuntime | None" = None
    voice_profile: "VoiceProfile | None" = None

    def opening_response(self) -> AssistantResponse:
        return self._voice(
            AssistantResponse(
                face_state=FaceState.SLEEPING,
                caption="Sleeping",
                speech=f'Assistant is sleeping. Type "{WAKE_WORD}" to wake it.',
            )
        )

    def respond(self, message: TerminalMessage) -> AssistantResponse:
        text = message.text.strip()
        command = text.lower()

        if not self.awake:
            return self._respond_while_sleeping(command)

        if command in {"sleep", "go to sleep", "goodnight"}:
            self.awake = False
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.SLEEPING,
                    caption="Sleeping",
                    speech="Going quiet.",
                )
            )

        if command in {"status", "state", "face"}:
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Status",
                    speech=f"Current face state: {self.face_state.value}.",
                )
            )

        if command in {"help", "?"}:
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.IDLE,
                    caption="Ready",
                    speech='Try a normal message, "status", "sleep", or "quit".',
                )
            )

        if command == "":
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.LISTENING,
                    caption="Listening",
                    speech="I am listening.",
                )
            )

        if includes_any(command, ["why", "how", "what", "think"]):
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.THINKING,
                    caption="Thinking",
                    speech="I am thinking about that. For now, this backend loop is the basic prototype.",
                )
            )

        if includes_any(command, ["thanks", "thank you", "nice", "cool"]):
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.HAPPY,
                    caption="Happy",
                    speech="Happy to be here.",
                )
            )

        if self.runtime is not None:
            return self._remember(self.runtime.respond(message))

        caption = "Voice received" if message.mode == "voice" else "Text received"
        return self._remember(
            AssistantResponse(
                face_state=FaceState.SPEAKING,
                caption=caption,
                speech=f"I heard: {text}",
            )
        )

    def _respond_while_sleeping(self, command: str) -> AssistantResponse:
        if command == WAKE_WORD:
            self.awake = True
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.WAKING,
                    caption="Waking",
                    speech="I am awake.",
                )
            )

        return self._remember(
            AssistantResponse(
                face_state=FaceState.SLEEPING,
                caption="Sleeping",
                speech=f'Zzz. Type "{WAKE_WORD}" when you want me.',
            )
        )

    def _remember(self, response: AssistantResponse) -> AssistantResponse:
        voiced_response = self._voice(response)
        self.face_state = voiced_response.face_state
        return voiced_response

    def _voice(self, response: AssistantResponse) -> AssistantResponse:
        if self.voice_profile is None:
            return response

        return self.voice_profile.shape(response)


def parse_terminal_message(raw_input: str) -> TerminalMessage:
    text = raw_input.strip()
    voice_prefix = "voice:"

    if text.lower().startswith(voice_prefix):
        return TerminalMessage(text=text[len(voice_prefix) :].strip(), mode="voice")

    return TerminalMessage(text=raw_input, mode="text")


def includes_any(value: str, needles: list[str]) -> bool:
    return any(needle in value for needle in needles)
