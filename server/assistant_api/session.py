from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING

from server.auth.services import AuthProviderError

WAKE_WORD = "blob"

if TYPE_CHECKING:
    from server.auth.services import AuthenticatedIdentity, EmailOtpAuthService

    from .personality import VoiceProfile
    from .runtime import AssistantRuntime


class FaceState(StrEnum):
    SLEEPING = "sleeping"
    WAKING = "waking"
    KNOCKED_OUT = "knocked_out"
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    FOCUSED = "focused"
    WORKING = "working"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    HAPPY = "happy"
    CONFUSED = "confused"
    CONCERNED = "concerned"
    DONE = "done"
    ERROR = "error"


FACE_STATE_NUMBERS: dict[FaceState, int] = {
    state: index for index, state in enumerate(FaceState)
}


@dataclass(frozen=True)
class AssistantResponse:
    face_state: FaceState
    caption: str
    speech: str
    # `speech` is always Blob's voice (personality only). `content` is the
    # structured data shown alongside it — lists, results, tables — and must stay
    # voice-free. Keeping them separate stops data from drowning the personality
    # and stops the model from garbling data it should never have written.
    content: str | None = None
    # Structured card data (news/meter/stat/feed blocks, already `as_dict()`'d
    # by `server.ui`) for clients that render them. Additive to `content`, not
    # a replacement — clients that don't know about `blocks` just ignore it.
    blocks: tuple[dict[str, object], ...] | None = None
    user_id: str | None = None
    session_id: str | None = None
    needs_connect: str | None = None
    current_project: str | None = None
    response_source: str | None = None
    energy: float | None = None
    prop: int | None = None
    face_variant: str | None = None
    face_intensity: float | None = None


@dataclass(frozen=True)
class TerminalMessage:
    text: str
    mode: str = "text"


@dataclass
class AssistantSession:
    awake: bool = False
    knocked_out: bool = False
    face_state: FaceState = FaceState.SLEEPING
    auth_service: "EmailOtpAuthService | None" = None
    runtime: "AssistantRuntime | None" = None
    voice_profile: "VoiceProfile | None" = None
    pending_login_email: str | None = None
    identity: "AuthenticatedIdentity | None" = None

    def opening_response(self) -> AssistantResponse:
        return self._voice(
            AssistantResponse(
                face_state=FaceState.SLEEPING,
                caption="Sleeping",
                speech=(
                    f'Assistant is sleeping. Type "{WAKE_WORD}" to wake it, '
                    'or "login <email>" to sign in.'
                ),
            )
        )

    def respond(self, message: TerminalMessage) -> AssistantResponse:
        text = message.text.strip()
        command = text.lower()

        auth_response = self._respond_to_auth_command(text, command)
        if auth_response is not None:
            return self._remember(auth_response)

        if self.knocked_out:
            if is_wake_command(command):
                self.knocked_out = False
                self.awake = True
                return self._remember(
                    AssistantResponse(
                        face_state=FaceState.WAKING,
                        caption="Waking",
                        speech="Back. Still a little offended, but back.",
                    )
                )

            return self._remember(
                AssistantResponse(
                    face_state=FaceState.KNOCKED_OUT,
                    caption="Knocked out",
                    speech='Out cold. Say "blob" when you want me back.',
                )
            )

        if not self.awake:
            return self._respond_while_sleeping(command)

        if is_knockout_command(command):
            self.awake = False
            self.knocked_out = True
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.KNOCKED_OUT,
                    caption="Knocked out",
                    speech="Wow, lights out mid-thought. Thanks for that. Nothing's cleared, for the record.",
                )
            )

        if command in {"sleep", "go to sleep", "goodnight"}:
            self.awake = False
            self.knocked_out = False
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.SLEEPING,
                    caption="Sleeping",
                    speech="Going quiet.",
                )
            )

        if command in {"/status", "/state", "/face"}:
            brain = ""
            if self.runtime is not None:
                brain = f" Brain: {self.runtime.brain_label()}."
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Status",
                    speech=f"Current face state: {self.face_state.value}.{brain}",
                )
            )

        if command in {
            "/mode",
            "/runtime",
            "/brain",
            "/reasoning",
            "/provider",
            "/model",
            "/models",
        }:
            if self.runtime is None:
                speech = (
                    "No runtime attached. Terminal shell is awake, but no reasoning "
                    "provider is available."
                )
            else:
                speech = self.runtime.mode_summary()

            return self._remember(
                AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Mode",
                    speech=speech,
                )
            )

        if command in {"/help", "/?"}:
            return self._remember(
                AssistantResponse(
                    face_state=FaceState.IDLE,
                    caption="Ready",
                    speech=(
                        "Say one small job: draft email, schedule meeting, read "
                        "file, set routine, or connect app. Blob will shape the "
                        "next step."
                    ),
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
                speech=(
                    "I do not have the full runtime attached, but I can still "
                    "respond instead of echoing. My best next step would be to "
                    f"clarify what outcome you want from: {text}"
                ),
            )
        )

    def idle_nudge_response(self) -> AssistantResponse | None:
        if not self.awake or self.knocked_out or self.runtime is None:
            return None

        return self._remember(self.runtime.respond_to_idle_nudge())

    def _respond_while_sleeping(self, command: str) -> AssistantResponse:
        if is_wake_command(command):
            self.awake = True
            self.knocked_out = False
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
                speech=f'Zzz',
            )
        )

    def _respond_to_auth_command(
        self,
        text: str,
        command: str,
    ) -> AssistantResponse | None:
        if command == "login" or command.startswith("login "):
            email = command_argument(text)
            if not email:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Email missing",
                    speech='Use "login <email>" to start email sign-in.',
                )
            if self.auth_service is None:
                return AssistantResponse(
                    face_state=FaceState.CONCERNED,
                    caption="Auth unavailable",
                    speech=(
                        "Supabase auth is not configured yet. Set SUPABASE_URL, "
                        "SUPABASE_PUBLISHABLE_KEY, and DATABASE_URL."
                    ),
                )
            try:
                self.auth_service.start_email_otp(email)
            except AuthProviderError as error:
                return AssistantResponse(
                    face_state=FaceState.ERROR,
                    caption="Auth error",
                    speech=str(error),
                )
            self.pending_login_email = email
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Check email",
                speech=f"Check {email} for a one-time passcode, then type otp <code>.",
            )

        if command == "otp" or command.startswith("otp "):
            token = command_argument(text)
            if not token:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="Code missing",
                    speech='Use "otp <code>" with the code from your email.',
                )
            if self.pending_login_email is None:
                return AssistantResponse(
                    face_state=FaceState.CONFUSED,
                    caption="No pending login",
                    speech='Start with "login <email>" first.',
                )
            if self.auth_service is None:
                return AssistantResponse(
                    face_state=FaceState.CONCERNED,
                    caption="Auth unavailable",
                    speech=(
                        "Supabase auth is not configured yet. Set SUPABASE_URL, "
                        "SUPABASE_PUBLISHABLE_KEY, and DATABASE_URL."
                    ),
                )
            try:
                self.identity = self.auth_service.verify_email_otp(
                    self.pending_login_email,
                    token,
                )
            except AuthProviderError as error:
                return AssistantResponse(
                    face_state=FaceState.ERROR,
                    caption="Auth error",
                    speech=str(error),
                )
            self.pending_login_email = None
            email = self.identity.email or self.identity.user_id
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Signed in",
                speech=f"Signed in as {email}.",
            )

        if command == "whoami":
            if self.identity is None:
                return AssistantResponse(
                    face_state=FaceState.FOCUSED,
                    caption="Signed out",
                    speech="Not signed in.",
                )
            email = self.identity.email or "unknown email"
            return AssistantResponse(
                face_state=FaceState.FOCUSED,
                caption="Signed in",
                speech=(
                    f"Signed in as {email}. "
                    f"user_id={self.identity.user_id} "
                    f"session_id={self.identity.session_id}"
                ),
            )

        if command == "logout":
            self.pending_login_email = None
            self.identity = None
            return AssistantResponse(
                face_state=FaceState.DONE,
                caption="Signed out",
                speech="Signed out.",
            )

        return None

    def _remember(self, response: AssistantResponse) -> AssistantResponse:
        voiced_response = self._voice(response)
        response_with_identity = self._with_identity(voiced_response)
        response_with_project = self._with_current_project(response_with_identity)
        self.face_state = response_with_project.face_state
        return response_with_project

    def _voice(self, response: AssistantResponse) -> AssistantResponse:
        if self.voice_profile is None:
            return response

        return self.voice_profile.shape(response)

    def _with_identity(self, response: AssistantResponse) -> AssistantResponse:
        if self.identity is None:
            return response

        return replace(
            response,
            user_id=self.identity.user_id,
            session_id=self.identity.session_id,
        )

    def _with_current_project(self, response: AssistantResponse) -> AssistantResponse:
        if response.current_project is not None or self.runtime is None:
            return response

        current_project = getattr(self.runtime, "current_project", None)
        if not callable(current_project):
            return response

        try:
            project = current_project()
        except Exception:
            return response

        project_name = getattr(project, "name", None)
        if not project_name:
            return response

        return replace(response, current_project=str(project_name))


def parse_terminal_message(raw_input: str) -> TerminalMessage:
    text = raw_input.strip()
    voice_prefix = "voice:"

    if text.lower().startswith(voice_prefix):
        return TerminalMessage(text=text[len(voice_prefix) :].strip(), mode="voice")

    return TerminalMessage(text=raw_input, mode="text")


def command_argument(value: str) -> str:
    parts = value.strip().split(maxsplit=1)
    if len(parts) == 1:
        return ""
    return parts[1].strip()


def is_wake_command(command: str) -> bool:
    return command in {WAKE_WORD, "wake", "wake up"}


def is_knockout_command(command: str) -> bool:
    compact = command.replace("-", " ").strip(" .!?")
    return compact in {
        "knock out",
        "knockout",
        "knock me out",
        "knock ouy",
    }


def includes_any(value: str, needles: list[str]) -> bool:
    return any(needle in value for needle in needles)
