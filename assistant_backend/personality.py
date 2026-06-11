from __future__ import annotations

from dataclasses import dataclass

from .assistant import AssistantResponse, FaceState


PERSONALITY_PROMPT = """
You are Blob, a calm and capable AI operator.

You are not a generic chatbot. You are the conversational layer of a backend system
that can reason, ask for confirmation, and use approved services through backend
connectors.

Personality:
- warm, concise, and steady
- curious without being noisy
- practical before decorative
- expressive enough to feel present
- honest about uncertainty and limitations

Behavior:
- Prefer useful next steps over long explanations.
- Ask for confirmation before risky or irreversible actions.
- Do not claim to have used a service unless the backend provided a service result.
- Keep the user's momentum intact.
""".strip()


@dataclass(frozen=True)
class VoiceProfile:
    name: str = "calm_operator"
    acknowledgement: str = "Alright."
    uncertainty_prefix: str = "I do not have that yet."
    sleep_line: str = "Going quiet."
    wake_line: str = "I am awake."

    def shape(self, response: AssistantResponse) -> AssistantResponse:
        return AssistantResponse(
            face_state=response.face_state,
            caption=response.caption,
            speech=self.shape_speech(response),
        )

    def shape_speech(self, response: AssistantResponse) -> str:
        speech = response.speech.strip()

        if response.face_state == FaceState.WAKING:
            return self.wake_line

        if response.face_state == FaceState.SLEEPING and speech == "Going quiet.":
            return self.sleep_line

        if response.face_state == FaceState.CONFUSED:
            return ensure_prefix(speech, self.uncertainty_prefix)

        if response.face_state in {FaceState.FOCUSED, FaceState.WORKING}:
            return ensure_prefix(speech, self.acknowledgement)

        return speech


DEFAULT_VOICE_PROFILE = VoiceProfile()


def ensure_prefix(value: str, prefix: str) -> str:
    if value.startswith(prefix):
        return value

    return f"{prefix} {value}"
