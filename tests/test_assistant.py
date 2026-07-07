import unittest

from server.auth.services import AuthenticatedIdentity, AuthProviderError
from server.assistant_api.personality import VoiceProfile
from server.assistant_api.session import (
    AssistantResponse,
    AssistantSession,
    FACE_STATE_NUMBERS,
    FaceState,
    parse_terminal_message,
)
from server.assistant_api.terminal import terminal_context_lines


class AssistantSessionTests(unittest.TestCase):
    def test_face_state_numbers_match_rive_contract_order(self) -> None:
        expected_order = [
            FaceState.SLEEPING,
            FaceState.WAKING,
            FaceState.KNOCKED_OUT,
            FaceState.IDLE,
            FaceState.LISTENING,
            FaceState.THINKING,
            FaceState.SPEAKING,
            FaceState.FOCUSED,
            FaceState.WORKING,
            FaceState.WAITING_FOR_APPROVAL,
            FaceState.HAPPY,
            FaceState.CONFUSED,
            FaceState.CONCERNED,
            FaceState.DONE,
            FaceState.ERROR,
        ]

        self.assertEqual(list(FaceState), expected_order)
        self.assertEqual(
            FACE_STATE_NUMBERS,
            {state: number for number, state in enumerate(expected_order)},
        )

    def test_assistant_starts_sleeping(self) -> None:
        session = AssistantSession()

        response = session.opening_response()

        self.assertFalse(session.awake)
        self.assertEqual(response.face_state, FaceState.SLEEPING)

    def test_assistant_ignores_non_wake_messages_while_sleeping(self) -> None:
        session = AssistantSession()

        response = session.respond(parse_terminal_message("hello"))

        self.assertFalse(session.awake)
        self.assertEqual(response.face_state, FaceState.SLEEPING)

    def test_assistant_wakes_on_wake_word(self) -> None:
        session = AssistantSession()

        response = session.respond(parse_terminal_message("blob"))

        self.assertTrue(session.awake)
        self.assertEqual(response.face_state, FaceState.WAKING)

    def test_status_reports_previous_face_state(self) -> None:
        session = AssistantSession()
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("/status"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("waking", response.speech)

    def test_session_owned_replies_include_current_project(self) -> None:
        session = AssistantSession(runtime=FakeRuntime(current_project_name="ponchii"))
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("/status"))

        self.assertEqual(response.current_project, "ponchii")

    def test_terminal_context_line_shows_current_project(self) -> None:
        response = AssistantResponse(
            face_state=FaceState.FOCUSED,
            caption="Project",
            speech="Inside.",
            current_project="ponchii",
        )

        lines = terminal_context_lines(response, width=40)

        self.assertEqual(len(lines), 1)
        self.assertIn("inside project: ponchii", lines[0])

    def test_mode_reports_offline_runtime_provider(self) -> None:
        from server.assistant_api.runtime import AssistantRuntime

        session = AssistantSession(runtime=AssistantRuntime())
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("/mode"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertEqual(response.caption, "Mode")
        self.assertIn("offline deterministic provider", response.speech)
        self.assertIn("Open-ended conversation uses the reasoning provider", response.speech)

    def test_slash_model_reports_runtime_provider(self) -> None:
        from server.assistant_api.runtime import AssistantRuntime

        session = AssistantSession(runtime=AssistantRuntime())
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("/model"))

        self.assertEqual(response.caption, "Mode")
        self.assertIn("offline deterministic provider", response.speech)

    def test_mode_reports_missing_runtime(self) -> None:
        session = AssistantSession()
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("/mode"))

        self.assertEqual(response.caption, "Mode")
        self.assertIn("No runtime attached", response.speech)

    def test_voice_prefix_sets_message_mode(self) -> None:
        message = parse_terminal_message("voice: hey assistant")

        self.assertEqual(message.mode, "voice")
        self.assertEqual(message.text, "hey assistant")

    def test_sleep_command_returns_to_sleeping(self) -> None:
        session = AssistantSession()
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("sleep"))

        self.assertFalse(session.awake)
        self.assertEqual(response.face_state, FaceState.SLEEPING)

    def test_knockout_is_distinct_from_sleep(self) -> None:
        session = AssistantSession()
        session.respond(parse_terminal_message("blob"))

        knocked_out = session.respond(parse_terminal_message("knock out"))
        ignored = session.respond(parse_terminal_message("yo"))
        waking = session.respond(parse_terminal_message("blob"))

        self.assertFalse(session.knocked_out)
        self.assertTrue(session.awake)
        self.assertEqual(knocked_out.face_state, FaceState.KNOCKED_OUT)
        self.assertIn("Nothing's cleared", knocked_out.speech)
        self.assertEqual(ignored.face_state, FaceState.KNOCKED_OUT)
        self.assertIn("Out cold", ignored.speech)
        self.assertEqual(waking.face_state, FaceState.WAKING)

    def test_knockout_accepts_common_typo(self) -> None:
        session = AssistantSession()
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("knock ouy"))

        self.assertEqual(response.face_state, FaceState.KNOCKED_OUT)

    def test_awake_session_routes_connector_commands_to_runtime(self) -> None:
        from server.assistant_api.runtime import AssistantRuntime

        session = AssistantSession(runtime=AssistantRuntime())
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("/connectors"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("connector.calendar", response.speech)

    def test_awake_session_routes_open_discussion_to_runtime(self) -> None:
        session = AssistantSession(runtime=FakeRuntime())
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("why should we do this?"))

        self.assertEqual(response.speech, "Runtime response.")
        self.assertEqual(response.face_state, FaceState.SPEAKING)

    def test_help_guides_new_user_to_small_jobs(self) -> None:
        session = AssistantSession(runtime=FakeRuntime())
        session.respond(parse_terminal_message("blob"))

        response = session.respond(parse_terminal_message("/help"))

        self.assertEqual(response.face_state, FaceState.IDLE)
        self.assertIn("draft email", response.speech)
        self.assertIn("schedule meeting", response.speech)
        self.assertIn("connect app", response.speech)

    def test_session_can_shape_speech_with_voice_profile(self) -> None:
        session = AssistantSession(voice_profile=VoiceProfile(wake_line="Back with you."))

        response = session.respond(parse_terminal_message("blob"))

        self.assertEqual(response.face_state, FaceState.WAKING)
        self.assertEqual(response.speech, "Back with you.")

    def test_login_sends_otp_before_waking(self) -> None:
        auth_service = FakeAuthService()
        session = AssistantSession(auth_service=auth_service)

        response = session.respond(parse_terminal_message("login o@example.com"))

        self.assertFalse(session.awake)
        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertEqual(session.pending_login_email, "o@example.com")
        self.assertEqual(auth_service.started_email, "o@example.com")
        self.assertIn("Check o@example.com", response.speech)

    def test_otp_verifies_pending_login_and_adds_identity_to_response(self) -> None:
        auth_service = FakeAuthService()
        session = AssistantSession(auth_service=auth_service)
        session.respond(parse_terminal_message("login o@example.com"))

        response = session.respond(parse_terminal_message("otp 123456"))

        self.assertIsNone(session.pending_login_email)
        self.assertEqual(auth_service.verified, ("o@example.com", "123456"))
        self.assertEqual(response.face_state, FaceState.DONE)
        self.assertEqual(response.user_id, "user-1")
        self.assertEqual(response.session_id, "session-1")
        self.assertIn("Signed in as o@example.com", response.speech)

    def test_whoami_reports_signed_in_identity(self) -> None:
        session = AssistantSession(auth_service=FakeAuthService())
        session.respond(parse_terminal_message("login o@example.com"))
        session.respond(parse_terminal_message("otp 123456"))

        response = session.respond(parse_terminal_message("whoami"))

        self.assertEqual(response.face_state, FaceState.FOCUSED)
        self.assertIn("user_id=user-1", response.speech)
        self.assertIn("session_id=session-1", response.speech)

    def test_logout_clears_identity(self) -> None:
        session = AssistantSession(auth_service=FakeAuthService())
        session.respond(parse_terminal_message("login o@example.com"))
        session.respond(parse_terminal_message("otp 123456"))

        response = session.respond(parse_terminal_message("logout"))

        self.assertEqual(response.face_state, FaceState.DONE)
        self.assertIsNone(session.identity)
        self.assertIsNone(response.user_id)
        self.assertIsNone(response.session_id)

    def test_login_without_auth_service_reports_configuration_need(self) -> None:
        session = AssistantSession()

        response = session.respond(parse_terminal_message("login o@example.com"))

        self.assertEqual(response.face_state, FaceState.CONCERNED)
        self.assertIn("SUPABASE_URL", response.speech)

    def test_auth_errors_return_error_response(self) -> None:
        session = AssistantSession(auth_service=FakeAuthService(raise_error=True))

        response = session.respond(parse_terminal_message("login o@example.com"))

        self.assertEqual(response.face_state, FaceState.ERROR)
        self.assertIn("failed", response.speech)


class FakeProject:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeRuntime:
    def __init__(self, current_project_name: str | None = None) -> None:
        self.current_project_name = current_project_name

    def respond(self, message):  # type: ignore[no-untyped-def]
        return AssistantResponse(
            face_state=FaceState.SPEAKING,
            caption="Runtime",
            speech="Runtime response.",
        )

    def brain_label(self) -> str:
        return "fake"

    def current_project(self):  # type: ignore[no-untyped-def]
        if self.current_project_name is None:
            return None
        return FakeProject(self.current_project_name)


class FakeAuthService:
    def __init__(self, raise_error: bool = False) -> None:
        self.raise_error = raise_error
        self.started_email: str | None = None
        self.verified: tuple[str, str] | None = None

    def start_email_otp(self, email: str) -> None:
        if self.raise_error:
            raise AuthProviderError("failed to send OTP")
        self.started_email = email

    def verify_email_otp(self, email: str, token: str) -> AuthenticatedIdentity:
        if self.raise_error:
            raise AuthProviderError("failed to verify OTP")
        self.verified = (email, token)
        return AuthenticatedIdentity(
            user_id="user-1",
            email=email,
            session_id="session-1",
        )


if __name__ == "__main__":
    unittest.main()
